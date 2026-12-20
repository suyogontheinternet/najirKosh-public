"""Which constitution does a judgement mean when it just says "नेपालको संविधान" or "संविधान"?

"नेपालको संविधान" was the official name of both the 2019 and the 2072 constitution, and judgements often
say plain "संविधान" for whichever one they are talking about. This module reads each judgement's text once,
finds every mention of a constitution and decides which one it is:

  explicit   the text gives the year ("नेपालको संविधान, 2019")
  named      the name only fits one ("नेपालको अन्तरिम संविधान", "नेपाल अधिराज्यको संविधान" after 2047)
  inferred   worked out from context: a back-reference ("उक्त संविधान"), the constitution named just before,
             the same article cited with a year elsewhere in the judgement, or the one in force on the
             decision date when nothing points elsewhere
  uncertain  the signals disagree (e.g. filed under one constitution, decided under another, and the text
             doesn't say which) - shown as "संविधान (अनिश्चित)" rather than guessed

The result is cached in data/cache keyed on the database's modification time. Nothing here writes the DB.
"""
import json
import os
import re
import threading
from collections import Counter, defaultdict

from . import db

VERSION = "c6"
CACHE_DIR = os.path.join(os.path.dirname(db.DB_PATH), "cache")
UNCERTAIN = "संविधान (अनिश्चित)"

# key, canonical name (as acts are named elsewhere: "name, year"), English, in force from / until (AD), articles
CONSTITUTIONS = [
    ("1948", "नेपाल सरकार वैधानिक कानून, 2004", "Government of Nepal Act, 1948", None, None, 70),
    ("1951", "नेपालको अन्तरिम शासन विधान, 2007", "Interim Government of Nepal Act, 1951", "1951-04-11", "1959-02-12", 80),
    ("1959", "नेपाल अधिराज्यको संविधान, 2015", "Constitution of the Kingdom of Nepal, 1959", "1959-02-12", "1962-12-16", 77),
    ("1962", "नेपालको संविधान, 2019", "Constitution of Nepal, 1962", "1962-12-16", "1990-11-09", 97),
    ("1990", "नेपाल अधिराज्यको संविधान, 2047", "Constitution of the Kingdom of Nepal, 1990", "1990-11-09", "2007-01-15", 133),
    ("2007", "नेपालको अन्तरिम संविधान, 2063", "Interim Constitution of Nepal, 2007", "2007-01-15", "2015-09-20", 167),
    ("2015", "नेपालको संविधान, 2072", "Constitution of Nepal, 2015", "2015-09-20", None, 308),
]
BY_KEY = {c[0]: c for c in CONSTITUTIONS}
NAME = {c[0]: c[1] for c in CONSTITUTIONS}
KEY_OF_NAME = {c[1]: c[0] for c in CONSTITUTIONS}
CANON = set(NAME.values()) | {UNCERTAIN}
YEAR_KEY = {"2004": "1948", "2007": "1951", "2015": "1959", "2019": "1962", "2047": "1990", "2063": "2007", "2072": "2015"}
# the BS year a constitution came into force (used for filing years, which come without a day)
START_BS = [(2007, "1951"), (2015, "1959"), (2019, "1962"), (2047, "1990"), (2063, "2007"), (2072, "2015")]


def era_on(ad):
    """The constitution in force on an AD date (YYYY-MM-DD)."""
    if not ad:
        return None
    for k, _, _, start, end, _ in CONSTITUTIONS:
        if start and start <= ad and (end is None or ad < end):
            return k
    return None


def eras_of_bs_year(y):
    """Constitutions in force at some point during BS year y (two in a changeover year)."""
    out = []
    for i, (start, k) in enumerate(START_BS):
        nxt = START_BS[i + 1][0] if i + 1 < len(START_BS) else 9999
        if start <= y <= nxt:
            out.append(k)
    return out


def label(key):
    """Short Nepali + English label for a key."""
    c = BY_KEY.get(key)
    return "%s (%s)" % (c[1], c[2]) if c else UNCERTAIN


# ---------------------------------------------------------------- how a constitution is written
DEV = "ऀ-ॿ"
LEAD = (r"(?:उक्त|सो|सोही|ऐ\.?|यो|यस|प्रस्तुत|हालको|हाल|वर्तमान|विद्यमान|प्रचलित|साबिकको|साविकको|"
        r"साबिक|साविक|तत्कालीन|तत्कालिन|तत्काल\s*प्रचलित|पुरानो|अघिल्लो|नयाँ)")
PRE = (r"(?:नेपाल\s*(?:अधिराज्यको|अघिराज्यको|अधिराज्को)|अधिराज्यको|अघिराज्यको|अधिराज्को|नेपालको\s*अन्तरिम|"
       r"नेपाल\s*अन्तरिम|अन्तरिम|नेपालको|नेपाल)")
# another country's (or a party's, an association's) constitution
FOREIGN_RX = re.compile(r"(?:भारत|अमेरिका|अमेरिकी|त्यहाँ|अफ्रिका|जर्मनी|बेलायत|बेलायती|जापान|फ्रान्स|पाकिस्तान|श्रीलङ्का|"
                        r"श्रीलंका|बंगलादेश|बङ्गलादेश|क्यानडा|अष्ट्रेलिया|अस्ट्रेलिया|इटाली|आयरल्याण्ड|फिलिपिन्स|चीन|"
                        r"विदेश|विदेशी|अर्को|अन्य\s*मुलुक\S*|पार्टी|दल|संघ|संस्था|विश्वविद्यालय|बार|एसोसिएसन)\S{0,3}\s*$")
YEAR_BEFORE_RX = re.compile(r"(?:^|[^\d])(0?\d{2}|20\d{2})\s*सालको\s*$")
WORD = r"(?:संविधान|अन्तरिम\s*शासन\s*विधान|वैधानिक\s*कानू?ुन)"
YEAR = r"(?P<year>\s*[,(]?\s*(?:साल\s*)?(?P<y>\d{4})\)?)?"
NOT_AFTER = r"(?!\s*सभा|सभा|वाद|विद)"
# full pattern (for short strings such as extracted act names)
MENTION_RX = re.compile(r"(?P<lead>" + LEAD + r"\s+)?(?P<pre>" + PRE + r"\s*)?(?P<word>" + WORD + r")" + NOT_AFTER + YEAR)
# fast path for whole judgements: find the word, then look just behind / ahead of it
CORE_RX = re.compile(r"संविधान|शासन\s*विधान|वैधानिक\s*कानू?ुन")
BEHIND_RX = re.compile(r"(?P<lead>" + LEAD + r"\s+)?(?P<pre>" + PRE + r"\s*)?(?P<w2>अन्तरिम\s*)?$")
AHEAD_RX = re.compile(NOT_AFTER + YEAR)
ARTICLE_RX = re.compile(r"^[" + DEV + r"]{0,6}\s*(?:को|का|की|मा|ले)?\s*(?:प्रस्तावना\s*,?\s*)?(?:भाग\s*\d+\s*(?:को)?\s*)?धारा\s*-?\s*(\d{1,3})")
FILED_RX = re.compile(r"(\d{4})\s*सालको\s*(?:\S+\s*){0,3}?(?:नं|नम्बर)")
CASENO_RX = re.compile(r"^0?(\d{2})\s*[-–]")
BACK = ("उक्त", "सो", "सोही", "ऐ", "ऐ.", "यो", "यस", "प्रस्तुत")
NOW = ("हालको", "हाल", "वर्तमान", "विद्यमान", "प्रचलित", "नयाँ")
OLD = ("साबिकको", "साविकको", "साबिक", "साविक", "तत्कालीन", "तत्कालिन", "पुरानो", "अघिल्लो")


def _named_key(pre, word, y, decided):
    """Key when the wording itself says which constitution; (key, basis) or (None, None) for a bare mention."""
    pre = re.sub(r"\s+", "", pre or "")
    word = re.sub(r"\s+", "", word)
    if y in YEAR_KEY and not (word.endswith("शासनविधान") and y != "2007"):
        k = YEAR_KEY[y]
        # "अन्तरिम संविधान, 2066" and other slips: trust the name over the odd year
        if "अन्तरिम" in pre and k != "2007":
            return "2007", "named"
        return k, "explicit"
    if word.endswith("शासनविधान"):
        return "1951", "named"
    if word.startswith("वैधानिक"):
        return "1948", "named"
    if "अन्तरिम" in pre:
        return "2007", "named"
    if "अधिराज्य" in pre:
        # 1959 and 1990 share the name; after 1990 a bare one is nearly always the 1990 constitution
        return ("1990", "named") if (decided or "9999") >= "1990-11-09" else ("1959", "named")
    return None, None


def scan(text, decided, filed_years):
    """Every constitution mention in a judgement, resolved. Returns a list of dicts."""
    era = era_on(decided)
    filed = set()
    for y in filed_years:
        filed.update(eras_of_bs_year(y))
    mentions = []
    for c in CORE_RX.finditer(text):
        word = c.group(0)
        ah = AHEAD_RX.match(text, c.end())
        if not ah:
            continue
        if not word.startswith("संविधान"):
            back = text[max(0, c.start() - 30):c.start()]
            if word.startswith("शासन") and not re.search(r"अन्तरिम\s*$", back):
                continue
            if word.startswith("वैधानिक") and not (ah.group("y") == "2004" or re.search(r"सरकार\s*$", back)):
                continue
            word = "अन्तरिम " + word if word.startswith("शासन") else word
        if FOREIGN_RX.search(text, max(0, c.start() - 30), c.start()):
            continue
        bm = BEHIND_RX.search(text, max(0, c.start() - 45), c.start())
        lead = ((bm.group("lead") if bm else "") or "").strip()
        pre = (bm.group("pre") if bm else "") or ""
        y = ah.group("y")
        if not y and not (bm and bm.group("pre")):    # "2047 सालको संविधान", "047 सालको संविधान"
            yb = YEAR_BEFORE_RX.search(text, max(0, c.start() - 20), c.start())
            if yb:
                y = yb.group(1)
                y = y if len(y) == 4 else "20" + y[-2:]
        k, basis = _named_key(pre, word, y, decided)
        end = ah.end()
        am = ARTICLE_RX.match(text[end:end + 40])
        art = int(am.group(1)) if am else None
        form = re.sub(r"\s+", " ", (pre + word).strip())
        start = bm.start() if bm and bm.group(0) else c.start()
        mentions.append({"pos": c.start(), "start": start, "end": end, "form": form, "lead": lead, "art": art, "key": k, "basis": basis,
                         "text": re.sub(r"\s+", " ", text[start:end].strip()), "writ": None if k else _writ_key(text[end:end + 150])})
    breaks = [m.start() for m in re.finditer("[।\n]|\\.\\s", text)]
    import bisect
    for x in mentions:
        x["sent"] = bisect.bisect_left(breaks, x["pos"])
    # articles cited with an unambiguous constitution anywhere in the judgement
    art_keys = defaultdict(set)
    for x in mentions:
        if x["key"] and x["art"]:
            art_keys[x["art"]].add(x["key"])
    named_keys = Counter(x["key"] for x in mentions if x["key"])
    last = None
    for x in mentions:
        if x["key"]:
            last = x
            continue
        x["key"], x["basis"], x["why"] = _resolve_bare(x, last, era, filed, art_keys, named_keys)
        if x["key"] and x["basis"] != "uncertain":
            last = x
    return mentions


# The Supreme Court's writ power sits in a different article of each constitution, with the article on the right to a remedy:
# "संविधानको धारा 23/88(2) बमोजिम रिट निवेदन" can only be the one of 2047. Checked against the 2,600 places where judgements
# cite these with the constitution's year (2026-12-20): the year agrees in 99.8%, the rest being slips in the judgement.
WRIT = {71: "1962", 88: "1990", 107: "2007", 133: "2015"}
REMEDY = {16: "1962", 23: "1990", 32: "2007", 46: "2015"}
WRIT_LIST_RX = re.compile(r"^[" + DEV + r"]{0,6}\s*(?:को|का)?\s*धारा\s*-?\s*((?:\d{1,3}|\([^)]{1,6}\)|[\s,/।-]|र|तथा|एवं|को|मा|धारा|उपधारा)+)")
WRIT_WORD_RX = re.compile(r"रिट|उत्प्रेषण|परमादेश|बन्दी\s*प्रत्यक्षीकरण|प्रतिषेध|अधिकारपृच्छा|असाधारण\s*अधिकार")


def _writ_key(after):
    """The constitution whose writ article the words after a bare "संविधान" cite: the writ article with its remedy article
    ("धारा 16/71"), or the writ article and then the writ itself ("धारा 71 बमोजिम उत्प्रेषणको आदेश"). Else None."""
    m = WRIT_LIST_RX.match(after)
    if not m:
        return None
    arts = {int(x) for x in re.findall(r"\d{1,3}", re.sub(r"उपधारा\s*\(?\d+\)?|\([^)]*\)", " ", m.group(1)))}
    ks = {WRIT[a] for a in arts if a in WRIT}
    if len(ks) != 1:
        return None
    k = ks.pop()
    pair = any(REMEDY.get(a) == k for a in arts)
    return k if pair or WRIT_WORD_RX.search(after[m.end(1):m.end(1) + 60].split("।")[0]) else None


def _fits(k, art):
    return art is None or art <= BY_KEY[k][5]


def _resolve_bare(x, last, era, filed, art_keys, named_keys):
    """Resolve a bare mention only when the reading is near-certain; anything weaker is "uncertain".

    Kept as resolved:
      - the article number exists in only one constitution in force up to the decision date
      - "उक्त / सो / यस … संविधान" right after (within ~600 characters) a mention we are sure of
      - "हालको / वर्तमान / विद्यमान संविधान" = the one in force on the decision date
      - "नेपालको संविधान" (official name of the 2019 and the 2072 constitution) decided under one of those,
        when the judgement never names the other one
      - plain "संविधान" in a judgement that names only one constitution, the one in force on the decision
        date, and wasn't filed under another
    Everything else (nearest-mention, date-only and article cross-reference guesses) is uncertain."""
    art, lead, form = x["art"], x["lead"], x["form"]
    yr = lambda k: NAME[k].rsplit(", ", 1)[-1] + (" interim act" if k == "1951" else " constitution")
    named = set(named_keys)
    cands = sorted(k for k in ({era} | set(filed) | named) - {None} if _fits(k, art))
    unsure = lambda why: (None, "uncertain", why + ("; could be the " + " or the ".join(yr(k) for k in cands) if len(cands) > 1 else ""))
    # the article number alone settles it
    if art and era:
        upto = [k for k in BY_KEY if BY_KEY[k][3] and BY_KEY[k][3] <= BY_KEY[era][3] and _fits(k, art)]
        if len(upto) == 1:
            return upto[0], "inferred", "only the %s has a धारा %d" % (yr(upto[0]), art)
    # the writ article settles it, if that constitution was in force by the decision date
    w = x.get("writ")
    if w and (not era or BY_KEY[w][3] <= BY_KEY[era][3]) and not (lead in ("हालको", "हाल", "वर्तमान", "विद्यमान") and w != era):
        return w, "inferred", "धारा %d is the Supreme Court's writ power in the %s" % (
            next(a for a, k in WRIT.items() if k == w), yr(w))
    # "उक्त / सो / यस संविधान" right after a mention we are sure of
    if lead in BACK:
        if last and x["pos"] - last["pos"] < 600 and _fits(last["key"], art):
            return last["key"], "inferred", "\"%s संविधान\" refers back to the %s named just before" % (lead, yr(last["key"]))
        return unsure("\"%s संविधान\" but the constitution it refers back to is not named close by" % lead)
    if not era:
        return unsure("no decision date")
    # "हालको / वर्तमान संविधान": the one in force when decided
    if lead in ("हालको", "हाल", "वर्तमान", "विद्यमान") and _fits(era, art):
        return era, "inferred", "\"%s संविधान\" = the one in force on the decision date" % lead
    if lead:
        return unsure("\"%s संविधान\" does not say which constitution" % lead)
    # the official name "नेपालको संविधान"
    if form in ("नेपालको संविधान", "नेपाल संविधान"):
        other = {"1962": "2015", "2015": "1962"}.get(era)
        if other and _fits(era, art) and other not in named:
            return era, "inferred", "\"नेपालको संविधान\" is the official name of the %s, in force on the decision date" % yr(era)
        if other:
            return unsure("the judgement also names the %s, which had the same name" % yr(other))
        return unsure("\"नेपालको संविधान\" was not the name of the %s in force on the decision date" % yr(era))
    # plain "संविधान" in the same sentence as a mention we are sure of, with no other constitution between
    if last and last.get("sent") == x.get("sent") and x["pos"] - last["pos"] < 300 and _fits(last["key"], art):
        return last["key"], "inferred", "same sentence as the %s, named just before" % yr(last["key"])
    # plain "संविधान"
    if named == {era} and not (set(filed) - {era}) and _fits(era, art):
        return era, "inferred", "the judgement names only the %s, in force on the decision date" % yr(era)
    if len(named) > 1 or (named and named != {era}):
        return unsure("the judgement names more than one constitution and doesn't say which this is")
    if set(filed) - {era}:
        return unsure("filed under the %s, decided under the %s" % (" / ".join(yr(k) for k in sorted(set(filed) - {era})), yr(era)))
    return unsure("the judgement doesn't name any constitution; the date alone is not proof")


# ---------------------------------------------------------------- stored act / provision strings
def classify_name(a):
    """For an extracted act name: None if not a constitution, else (key or None for bare, basis)."""
    if "संविधान" not in a and "शासन विधान" not in a and "वैधानिक कानून" not in a:
        return None
    if re.search(r"संविधानसभा|संविधान\s+सभा|संवैधानिक", a):
        return None
    m = MENTION_RX.search(a)
    if not m:
        return None
    rest = (a[:m.start()] + " " + a[m.end():]).strip(" ,।")
    # glued junk ("ड्ड ", "मुलुकी ऐन अ.बं. 85, § ") in front is fine; an act that only mentions a constitution is not one
    if re.search(r"(ऐन|नियमावली|संहिता)\s*,?\s*\d{0,4}$", a[m.end():] or "") or re.search(r"(?:ऐन|नियमावली)\s*$", rest):
        return None
    return _named_key(m.group("pre"), m.group("word"), m.group("y"), "9999")


def _filed_years(case_numbers, head):
    ys = []
    for cn in case_numbers or []:
        m = CASENO_RX.match(cn)
        if m:
            ys.append(2000 + int(m.group(1)))
    if not ys:
        m = FILED_RX.search(head or "")
        if m and 2000 < int(m.group(1)) < 2100:
            ys.append(int(m.group(1)))
    return ys


def case_result(text, decided, case_numbers):
    """{"bare": {art or 0: key-or-None}, "notes": {canonical: note}} for one judgement."""
    ms = scan(text or "", decided, _filed_years(case_numbers, (text or "")[:3000]))
    bare = [x for x in ms if x["basis"] in ("inferred", "uncertain")]
    by_art = defaultdict(Counter)
    for x in bare:
        by_art[x["art"] or 0][x["key"]] += 1
    out_art = {}
    for art, cnt in by_art.items():
        ks = [k for k in cnt if k]
        if not ks:
            out_art[art] = None
        elif len(ks) == 1:
            out_art[art] = ks[0]
        else:   # the same bare "धारा N" read as two constitutions: say so rather than pick
            out_art[art] = None
    all_k = Counter(x["key"] for x in bare)
    known = [k for k in all_k if k]
    # a provision the scan didn't place gets a name only when every bare mention was read the same way
    default = known[0] if len(known) == 1 and not all_k.get(None) else None
    # a short note per canonical name: what the judgement wrote and why we read it so
    notes = {}
    for x in bare:
        name = NAME[x["key"]] if x["key"] else UNCERTAIN
        n = notes.setdefault(name, {"basis": x["basis"], "wrote": [], "why": []})
        if x["basis"] == "uncertain":
            n["basis"] = "uncertain"
        if x["text"] not in n["wrote"] and len(n["wrote"]) < 4:
            n["wrote"].append(x["text"])
        if x.get("why") and x["why"] not in n["why"] and len(n["why"]) < 3:
            n["why"].append(x["why"])
    return {"art": {str(k): v for k, v in out_art.items()}, "default": default, "notes": notes,
            "n_bare": len(bare), "n_uncertain": sum(1 for x in bare if not x["key"])}


# ---------------------------------------------------------------- all judgements, cached
_state = {"key": None, "map": None}
_lock = threading.Lock()


def _db_key():
    try:
        return "%d" % os.path.getmtime(db.DB_PATH)
    except OSError:
        return "0"


def all_results():
    """{case id: case_result} for every judgement (read from disk cache when the DB is unchanged)."""
    key = _db_key()
    if _state["key"] == key:
        return _state["map"]
    with _lock:
        if _state["key"] == key:
            return _state["map"]
        path = os.path.join(CACHE_DIR, "constitution-%s-%s.json" % (VERSION, key))
        res = None
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    res = {int(k): v for k, v in json.load(f).items()}
            except Exception:
                res = None
        if res is None:
            con = db.connect()
            res = {}
            for r in con.execute("SELECT id, decision_date_ad, case_numbers, full_text FROM cases"):
                res[r["id"]] = case_result(r["full_text"], r["decision_date_ad"], json.loads(r["case_numbers"] or "[]"))
            con.close()
            os.makedirs(CACHE_DIR, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False)
            os.replace(tmp, path)
            for fn in os.listdir(CACHE_DIR):      # results for older database versions are never read again
                if fn.startswith("constitution-") and fn != os.path.basename(path) and not fn.endswith(".tmp"):
                    try:
                        os.remove(os.path.join(CACHE_DIR, fn))
                    except OSError:
                        pass
        _state.update({"key": key, "map": res})
        return res


def _art_of(sec):
    m = re.match(r"धारा\s*(\d+)", sec)
    return m.group(1) if m else None


def resolve_laws(case_id, acts, provisions, decided=None, res=None):
    """Acts and provisions with every constitution under one clear name.

    Returns (acts, provisions, notes). notes = {canonical name: {basis, wrote, why}} for the names that came
    from a bare "संविधान" / "नेपालको संविधान" - the UI marks those as inferred (or uncertain)."""
    if res is None:
        res = all_results().get(case_id) or {}
    art_map = res.get("art", {})
    default = res.get("default")
    used = {}

    def bare_name(art):
        k = art_map.get(art) if art else None
        if k is None and art and art in art_map:
            return UNCERTAIN
        if k is None:
            k = default
        return NAME[k] if k else UNCERTAIN

    out_p = []
    for p in provisions:
        a, sep, sec = p.partition(" — ")
        cl = classify_name(a) if sep else None
        if cl is None:
            out_p.append(p)
            continue
        k, basis = cl
        if a == UNCERTAIN or a in (res.get("notes") or {}):   # as nkp/sections.py stores the reading of each mention
            name = a
            used[name] = True
        elif k:
            name = NAME[k]
        else:
            name = bare_name(_art_of(sec))
            used[name] = True
        out_p.append(name + " — " + sec)
    out_a = []
    for a in acts:
        cl = classify_name(a)
        if cl is None:
            out_a.append(a)
            continue
        k, basis = cl
        if k:
            out_a.append(NAME[k])
        else:   # a bare act name: every constitution its bare mentions were read as
            # (any mention that couldn't be settled adds "uncertain" too: never folded into a guess)
            names = [n for n in (res.get("notes") or {})] or [bare_name(None)]
            out_a.extend(names)
            for n in names:
                used[n] = True
    for p in out_p:   # a provision under a name the act list lacks
        n = p.partition(" — ")[0]
        if n in CANON and n not in out_a:
            out_a.append(n)
    explicit = set()
    for a in acts:
        cl = classify_name(a)
        if cl and cl[0]:
            explicit.add(NAME[cl[0]])
    for p in provisions:
        a = p.partition(" — ")[0]
        cl = classify_name(a)
        if cl and cl[0] and a not in used:
            explicit.add(NAME[cl[0]])
    notes = {}
    for n in used:
        if n in (res.get("notes") or {}):
            notes[n] = res["notes"][n]
        elif n == UNCERTAIN:
            notes[n] = {"basis": "uncertain", "wrote": ["संविधान"], "why": ["could not tell which constitution"]}
        else:
            notes[n] = {"basis": "inferred", "wrote": ["संविधान"], "why": ["the one in force on the decision date"]}
    # a name the judgement also writes out in full is not "inferred" as a whole
    for n in notes:
        notes[n] = dict(notes[n], explicit=n in explicit)
    return list(dict.fromkeys(out_a)), list(dict.fromkeys(out_p)), notes


def case_scan(case):
    """scan() for a case dict that carries full_text (for the reader and the "where cited" passages)."""
    text = case.get("full_text") or ""
    return scan(text, case.get("decision_date_ad"), _filed_years(case.get("case_numbers"), text[:3000]))


def line_spans(case, mentions=None):
    """[(line, start, end, canonical name, basis)] for every constitution mention, in line coordinates."""
    text = case.get("full_text") or ""
    mentions = case_scan(case) if mentions is None else mentions
    starts = [0] + [m.end() for m in re.finditer(chr(10), text)]
    import bisect
    out = []
    for x in mentions:
        ln = bisect.bisect_right(starts, x["start"]) - 1
        name = NAME[x["key"]] if x["key"] else UNCERTAIN
        out.append((ln, x["start"] - starts[ln], x["end"] - starts[ln], name, x["basis"], x))
    return out


AD_YEAR = {"1948": "1948", "1951": "1951", "1959": "1959", "1962": "1962", "1963": "1962", "1990": "1990",
           "2007": "2007", "2015": "2015"}


def query_names(q):
    """Constitution names a search means: "constitution 2015", "interim constitution", "संविधान २०४७",
    "sambidhan 2072", "kingdom constitution"... [] when the query isn't about a constitution."""
    ql = (q or "").lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    if not re.search(r"constitution|sa[mn]?[bv]idh?aa?n|संविधान|शासन\s*विधान|interim|antarim|अन्तरिम", ql):
        return []
    if re.search(r"interim|antarim|अन्तरिम", ql) and not re.search(r"constitution|sa[mn]?[bv]idh?aa?n|संविधान|शासन|विधान|government|shasan", ql):
        return []
    keys = [k for k in BY_KEY if k != "1948"]
    if re.search(r"interim|antarim|अन्तरिम", ql):
        keys = ["1951"] if re.search(r"शासन|government|shasan", ql) else ["2007"]
    if re.search(r"kingdom|adhiraj|अधिराज्य", ql):
        keys = [k for k in keys if k in ("1959", "1990")]
    years = re.findall(r"(?<!\d)(\d{4})(?!\d)", ql)
    if years:
        deva = bool(re.search(r"[ऀ-ॿ]", q))
        want = []
        for y in years:
            bs, ad = YEAR_KEY.get(y), AD_YEAR.get(y)
            want += [bs, ad] if deva else [ad, bs]
        keys = [k for k in dict.fromkeys(want) if k and k in keys]
    names = [NAME[k] for k in keys]
    if not years and len(keys) > 1:
        names.append(UNCERTAIN)
    return names


def stats():
    res = all_results()
    tot = sum(r["n_bare"] for r in res.values())
    unc = sum(r["n_uncertain"] for r in res.values())
    cases_unc = sum(1 for r in res.values() if r["n_uncertain"])
    cases_bare = sum(1 for r in res.values() if r["n_bare"])
    return {"bare_mentions": tot, "uncertain_mentions": unc, "cases_with_bare": cases_bare, "cases_with_uncertain": cases_unc}
