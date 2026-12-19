"""Find judgements by their own case number: दर्ता नं. / मुद्दा नं. (074-CI-0252), the older रिट नं., दे.पु.नं., फौ.पु.नं.
… (सम्वत् २०५० सालको रिट नं. ३१८९), and by the रजिष्ट्रेशन नं. / दर्ता नं. of a paper that a judgement's text mentions.
A typed र.नं. is the writ number, the same as रिट नं. (Suyog, 2026-12-17), although the texts themselves write र.नं.
for the registration number of a deed: those are found by typing रजिष्ट्रेशन नं.

Only for searching: what the page shows is the line as nkp.gov.np wrote it (found by its position in the text).
The index is read from cases.full_text in the background (nothing is written to the database) and kept in
data/cache/casenum-<version>-<db time>.pkl.
"""
import glob
import os
import pickle
import re
import threading

from . import db

VERSION = "c4"
_state = {"key": None, "d": None, "building": False}
_lock = threading.Lock()

DIGITS = str.maketrans("०१२३४५६७८९–—−‐‑", "0123456789-----", "\u200c\u200d\u200b\u00ad")

# ---------------------------------------------------------------- the pieces of a number
CODES = "CR CI WO WH NF WF WS RB CF RC DF WC RF MS FN RE AP".split()
# the same codes in pages whose old font was not turned into Unicode (071(ऋक्ष्(0304 is 071-CI-0304), and said in Nepali
GARBLED = {"ऋ": "C", "क्ष्": "I", "च्": "R", "ध्": "W", "इ": "O", "ज्": "H", "ल्": "N", "ँ": "F", "द्य": "B", "क्": "S", "म्": "D",
           "भ्": "E", "ब्": "A", "ए": "P", "ः": "M"}
SPOKEN = {"क्र्": "CR", "सिआर": "CR", "सीआर": "CR", "सि.आर.": "CR", "सी.आर.": "CR", "कि": "CI", "ची": "CI", "सिआई": "CI",
          "सीआई": "CI", "सि.आई.": "CI", "सी.आई.": "CI", "वो": "WO", "डब्लुओ": "WO", "डब्ल्युओ": "WO", "डब्लूओ": "WO",
          "डब्लुएच": "WH", "डब्ल्युएच": "WH"}
DEV_CODES = dict(SPOKEN)
for _c in CODES:
    _one = {v: k for k, v in GARBLED.items()}
    if all(x in _one for x in _c):
        DEV_CODES["".join(_one[x] for x in _c)] = _c
_CODE = "(?:" + "|".join([c for c in CODES] + [re.escape(k) for k in sorted(DEV_CODES, key=len, reverse=True)]) + ")"
_SEP = r"\s*[-(/_.]?\s*"
# 074-CI-0252, 2074 CI 252, 071(ऋक्ष्(0304
FULL = re.compile(r"(?<![\d.])(0\d\d|20\d\d|[4-9]\d)" + _SEP + "(" + _CODE + r")" + _SEP + r"(\d{1,5})(?!\d)", re.I)
# further numbers after the first: "585, 594", "0804, 0743", "3189 र 3190"
_MORE = r"((?:\s*(?:,|र|/|तथा|and|&)\s*\d{1,5}(?!\d))*)"

NO = r"(?:नं\s*\.?\s*म्बर|नंम्बर|नंवर|नंबर|नम्बर|नम्वर|नं|नँ|न(?=\s*[.:\d]))\s*\.?"
_LAB = r"[\u0900-\u0963\u0970-\u097f.\s()]"
# one line at the head of a judgement: [सम्वत् 2050 सालको] [रिट नं.] [067-CI-] 3189[, 3190]
HEAD = re.compile(
    r"^\W*(?:(?:(?:वि\.?\s*)?स[\u0900-\u097f]{1,6}\s*\.?\s*)?(0\d\d|20\d\d)\s*(?:साल)?\s*(?:को|का)?\s*)?[-.\s]*"
    r"(?:(" + _LAB + r"{1,40}?)\s*(" + NO + r"|(?=[\s.…-]*\d)))?[\s:.ः…=(-]*"
    r"(?:(?:(0\d\d|20\d\d|[4-9]\d)" + _SEP + ")?(" + _CODE + r")[\s)]*" + _SEP + r")?(\d{1,5})(?!\d)" + _MORE, re.I)
# numbers on those lines that are something else
NOT_OWN = re.compile(r"निर्णय|नि\s*\.\s*न|नि\s*\.?\s*नं|ने\s*\.?\s*का\s*\.?\s*प|नेकाप|प्रकरण|प्र\s*\.|पृ|वडा|कि\s*\.|दफा|धारा|अङ्क|अंक|भाग|बुँदा|मिति|च\s*\.\s*नं|"
                     r"वार्ड|प्रकार|प्रक|प्रतिवेदन|पेज|बुलेटिन|गा\s*\.\s*वि|ऐ\s*\.?\s*वा|ऐ\s*\.?\s*ऐ|[गन]\s*\.?\s*पं|का\s*\.\s*जि|नागरिकता|प्रमाण|कित्ता|इजलास\s*नं|फाँट|चलानी|कानून\s*पत्रिका")

# र.नं. 1915, रजिष्ट्रेशन नं. 8032(ग), दर्ता नम्बर 121 inside the text
REG = re.compile(r"(?<![\u0900-\u097f.])(र\s*[.।]\s*" + NO + r"|रजि(?:ष्|स्)ट(?:र|्रे)[\u0900-\u097f]*\s*" + NO
                 + r"|दर्ता\s*" + NO + r")[\s.:ः#-]*(\d{1,6})(?![\d।/]*[।/]\d)(?:\s*\(?([कखगघङ])(?![\u0900-\u097f])\)?)?")


def ascii_(s):
    return (s or "").translate(DIGITS)


def code_of(s):
    s = re.sub(r"[\s()/-]+", "", s or "")
    u = s.upper()
    return u if u in CODES else DEV_CODES.get(s)


def year_of(s):
    """74 / 074 / 2074 -> 2074"""
    if not s:
        return None
    n = int(s)
    return n if n >= 1900 else 2000 + n


def label_key(s):
    """The court's older abbreviations, spaces and spellings aside: रिट / रीट / रि. -> रि; दे. पू. नं. -> देपु."""
    s = re.sub(r"[\s.।()]+", " ", s or "").strip()
    for a, b in (("फौज्दारी", "फौ"), ("फौजदारी", "फौ"), ("देवानी", "दे"), ("दवानी", "दे"), ("पुनरावेदन", "पु"), ("निवेदन", ""), ("रिट", "रि"),
                 ("रीट", "रि"), ("फूल", "फु"), ("फुल", "फु"), ("बेञ्च", ""), ("बेन्च", ""), ("वेञ्च", ""), ("इजलास", ""), ("साधक", "सा"),
                 ("विविध", "वि"), ("ं", ""), ("ँ", ""), ("फै", "फौ"), ("फो", "फौ"), ("दै", "दे")):
        s = s.replace(a, b)
    return re.sub(r"[^\u0900-\u097f]", "", s).replace("ू", "ु").replace("ी", "ि").replace("ई", "इ")


WRIT_CODES = {"WO", "WH", "WF", "WS", "WC"}
# before and beside the codes the same registers were written out: "संवत् 2065 सालको रिट नं. 0149" is 065-WO-0149
SAME = {"WO": "रि", "CI": "देपु", "CR": "फौपु"}


def own_numbers(text, listed=()):
    """The judgement's own numbers: [(year or None, code or None, label key, number, the piece of text as it stands)]."""
    out, seen = [], set()

    def add(y, code, lab, num, piece):
        k = (y, code, lab, int(num))
        if int(num) and k not in seen:
            seen.add(k)
            out.append(k + (piece,))
    head = (text or "")[:6000].split("\n")
    for i, raw in enumerate(head[:60]):
        l = ascii_(raw)
        if len(l) > 170:
            if i > 12:
                break               # the headnotes have begun: numbers from here on belong to other cases
            continue
        # ("सम्वत् 2059 सालको नि.नं. 600" is the number of a petition, not a decision)
        if i < 25 and not NOT_OWN.search(re.sub(r"(साल\s*को\s*(?:रिट\s*)?)नि\s*\.\s*नं", r"\1", l)):
            m = HEAD.match(l)
            code = code_of(m.group(5)) if m else None
            lab = label_key(m.group(2)) if m else ""
            if m and not code and code_of(m.group(2)):      # "071(ऋक्ष्(0304": a code in an unconverted font
                code, lab = code_of(m.group(2)), ""
            # a line without "नं." counts only when it starts with the year ("सम्वत् 2031 सालको फौ.फु. 26")
            if m and (code or m.group(1) or (lab and m.group(3))) and lab not in ("र", "दर्ता") and len(lab) <= 14:
                y = year_of(m.group(4) or m.group(1))
                add(y, code, lab, m.group(6), raw[m.start():m.end()].strip())
                for n in re.findall(r"\d+", m.group(7) or ""):
                    add(y, code, lab, n, raw.strip()[:120])
                continue
        for m in FULL.finditer(l):  # several cases decided together: each has its number before its parties
            if m.start() <= 12 or "नं" in l[:m.start()]:
                add(year_of(m.group(1)), code_of(m.group(2)), "", m.group(3), raw[m.start():m.end()])
    for c in listed or ():
        m = FULL.match(ascii_(c))
        if m:
            add(year_of(m.group(1)), code_of(m.group(2)), "", m.group(3), c)
    return out


def scan(text, listed=()):
    """(own numbers, mentions) of one judgement. mentions: [(kind, year, code, number, letter, start, end)]."""
    own = own_numbers(text, listed)
    mine = {(o[0], o[1], o[3]) for o in own if o[1]}
    t = (text or "").translate(str.maketrans("०१२३४५६७८९–—−‐‑", "0123456789-----"))      # (same length: the positions stay true)
    men, seen = [], set()
    for m in FULL.finditer(t):
        k = (year_of(m.group(1)), code_of(m.group(2)), int(m.group(3)))
        if k not in mine and k not in seen and k[2]:
            seen.add(k)
            men.append(("case",) + k + (None, m.start(), m.end()))
    for m in REG.finditer(t):
        kind = "darta" if m.group(1).startswith("दर्ता") else "ranam"
        k = (kind, int(m.group(2)), m.group(3))
        if k not in seen:
            seen.add(k)
            men.append((kind, None, None, k[1], k[2], m.start(), m.end()))
    return own, men


# ---------------------------------------------------------------- the index
def _key():
    try:
        return int(os.path.getmtime(db.DB_PATH))
    except OSError:
        return None


def _path(key):
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "casenum-%s-%d.pkl" % (VERSION, key))


def build():
    """Load the index from its disk cache, or read it from the texts (once per database version)."""
    import json
    import sqlite3
    key = _key()
    with _lock:
        if key is None or _state["key"] == key or _state["building"]:
            return
        _state["building"] = True
    try:
        d = None
        try:
            with open(_path(key), "rb") as f:
                d = pickle.load(f)
        except Exception:
            d = None
        if d is None:
            d = {"own": {}, "men": {}}      # number -> [(case id, year, code, label, piece)] / [(case id, kind, …)]
            con = sqlite3.connect("file:%s?mode=ro" % db.DB_PATH.replace("\\", "/"), uri=True, timeout=60)
            try:
                for cid, cn, text in con.execute("SELECT id, case_numbers, full_text FROM cases"):
                    own, men = scan(text, json.loads(cn or "[]"))
                    for y, code, lab, num, piece in own:
                        d["own"].setdefault(num, []).append((cid, y, code, lab, piece))
                    for kind, y, code, num, let, a, b in men:
                        d["men"].setdefault(num, []).append((cid, kind, y, code, let, a, b))
            finally:
                con.close()
            if _key() != key:
                return
            try:
                os.makedirs(os.path.dirname(_path(key)), exist_ok=True)
                with open(_path(key) + ".tmp", "wb") as f:
                    pickle.dump(d, f, protocol=pickle.HIGHEST_PROTOCOL)
                os.replace(_path(key) + ".tmp", _path(key))
                for old in glob.glob(os.path.join(os.path.dirname(_path(key)), "casenum-*.pkl")):
                    if old != _path(key):
                        os.remove(old)
            except OSError:
                pass
        _state.update({"key": key, "d": d})
    finally:
        _state["building"] = False


def ready():
    """The index, or None while it is being made (the previous one serves until a changed database is read)."""
    if _state["key"] != _key():
        k = _key()
        if k is not None and os.path.exists(_path(k)):
            build()
        elif not _state["building"]:
            threading.Thread(target=build, daemon=True).start()
    return _state["d"]


# ---------------------------------------------------------------- reading what was typed
_Q_YEAR = r"(?:(?:(?:सम्वत्?|संवत्?|सम्बत्?|sam[bv]at|bs)\s*)?(0\d\d|20\d\d)\s*(?:साल|sal)?\s*(?:को|ko)?\s*[,-]?\s*)?"
_Q_NO = r"(?:नं|नँ|नम्बर|नम्वर|नंबर|न)\s*\.?|(?:no|num|nam|number|n)\b\s*\.?"
_Q_LABELS = [      # (kind, the ways of writing it)
    ("darta", r"दर्ता|darta|dartaa|registration|regd|reg"),
    ("ranam", r"रजि(?:ष्|स्)ट(?:र|्रे)[\u0900-\u097f]*"),
    ("mudda", r"मुद्दा|mudda|case"),
    ("writ", r"र|r|ra|रि|रिट|रीट|रिट\s*निवेदन|writ|rit|reet|ri"),
    ("old", r"(?:दे|फौ|रि|रिट|देवानी|फौजदारी|फौज्दारी|स)\s*\.?\s*(?:[\u0900-\u097f]{1,9}\s*\.?\s*){1,3}?"),
]
_Q = [(k, re.compile(r"^\W*" + _Q_YEAR + r"(" + lab + r")\s*\.?\s*(?:" + _Q_NO + r")\s*[:.#ः-]*\s*"
                     r"(?:(0\d\d|20\d\d)\s*[-/]\s*)?(\d{1,6})\s*\(?([कखगघङ])?\)?\s*(?:[,/(]\s*(0\d\d|20\d\d)\)?)?\W*$", re.I))
      for k, lab in _Q_LABELS]
_Q_LAB_ANY = re.compile(r"^\W*" + _Q_YEAR + r"(?:(?:" + "|".join(x for _, x in _Q_LABELS) + r")\s*\.?\s*(?:" + _Q_NO + r")\s*[:.#ः-]*\s*)?", re.I)
_Q_FULL = re.compile(r"^(0\d\d|20\d\d|[4-9]\d)" + _SEP + "(" + _CODE + ")" + _SEP + r"(\d{1,5})\W*$", re.I)
_Q_HALF = re.compile(r"^(" + _CODE + r")\s*-?\s*(\d{2,5})\W*$", re.I)


def parse(q):
    """{"kind", "year", "code", "num", "letter", "label"} for a line that is a case or registration number, else None.
    A plain number, नि.नं. and ने.का.प. stay decision numbers (roman.parse_number)."""
    s = re.sub(r"\s+", " ", ascii_(q).replace("।", ".")).strip()
    if not re.search(r"\d", s) or len(s) > 70:
        return None
    m0 = _Q_LAB_ANY.match(s)
    for at in dict.fromkeys([0, m0.end() if m0 else 0]):
        rest = s[at:]
        m = _Q_FULL.match(rest)
        if m and int(m.group(3)):
            return {"kind": "code", "year": year_of(m.group(1)), "code": code_of(m.group(2)), "num": int(m.group(3)), "letter": None, "label": ""}
        m = _Q_HALF.match(rest)
        if m and int(m.group(2)):
            y = year_of(m0.group(1)) if at and m0.group(1) else None
            return {"kind": "code", "year": y, "code": code_of(m.group(1)), "num": int(m.group(2)), "letter": None, "label": ""}
    for kind, rx in _Q:
        m = rx.match(s)
        if m and int(m.group(4)):
            y = year_of(m.group(1) or m.group(3) or m.group(6))
            return {"kind": kind, "year": y, "code": None, "num": int(m.group(4)), "letter": m.group(5),
                    "label": label_key(m.group(2)) if kind == "old" else ""}
    return None


def find(p):
    """{"own": [(case id, piece, sure)], "men": [(case id, kind, start, end)]}; None while the index is not there yet.
    sure is False where the page names the register in words and not by the code that was typed."""
    d = ready()
    if d is None:
        return None
    kind, own, men = p["kind"], {}, {}
    for cid, y, code, lab, piece in d["own"].get(p["num"], ()):
        if p["letter"] or (p["year"] and y and y != p["year"]):
            continue
        sure = True
        if kind == "code":
            if code != p["code"]:
                if code or not y or not p["year"] or SAME.get(p["code"]) != lab:
                    continue
                sure = False
            elif p["year"] and not y:
                sure = False
        elif kind == "ranam":
            continue
        elif kind == "writ":
            if not (lab == "रि" or code in WRIT_CODES):
                continue
        elif kind == "old" and lab != p["label"] and SAME.get(code) != p["label"]:
            continue
        if cid not in own or (sure and not own[cid][1]):
            own[cid] = (piece, sure)
    for cid, k, y, code, let, a, b in d["men"].get(p["num"], ()):
        if cid in own or cid in men:
            continue
        if (kind == "code" and k == "case" and code == p["code"] and (not p["year"] or y == p["year"])
                or kind == k and not p["year"] and (not p["letter"] or let == p["letter"])):
            men[cid] = (k, a, b)
    return {"own": [(c,) + v for c, v in own.items()], "men": [(c,) + v for c, v in men.items()]}


def result(q, order=None, show=8):
    """The answer to a case-number search, or None when q is not one (or the index is still being made):
    {"ids", "terms", "casenum": {"q", "kind", "own", "men", "rows": [{"id", "own", "sure", "kind", "as", "before", "after"}]}}.
    own / men: how many have it as their own number / only mention it. rows: the first few, each with the number as
    the page writes it (and, for a mention, the words around it)."""
    from . import verbatim
    p = parse(q)
    f = find(p) if p else None
    if f is None:
        return None
    order = order or {}
    newest = lambda x: (-(order.get(x[0]) or 0), -x[0])
    own = sorted(f["own"], key=lambda x: (not x[2],) + newest(x))
    men = sorted(f["men"], key=newest)
    con = db.connect()
    rows, terms = [], []
    text = {}
    want = [x[0] for x in own[:show]] + [x[0] for x in men[:40]]
    for k in range(0, len(want), 400):
        part = want[k:k + 400]
        text.update((r[0], r[1] or "") for r in con.execute(
            "SELECT id, full_text FROM cases WHERE id IN (%s)" % ",".join("?" * len(part)), part))

    def shown(cid, a, b):
        """[before, the number, after] as the page has them."""
        t = text.get(cid, "")
        ls = t.rfind("\n", 0, a) + 1
        le = t.find("\n", b)
        le = len(t) if le < 0 else le
        i, a, b = t.count("\n", 0, a), a - ls, min(b, le) - ls
        line = t[ls:le]
        x, y = max(0, a - 45), min(len(line), b + 35)
        while 0 < x < a and line[x - 1] != " ":
            x += 1
        while b < y < len(line) and line[y] != " ":
            y -= 1
        try:
            pg = verbatim.page(cid, t)
            if pg and pg.aligned and i < len(pg.clean) and pg.clean[i] == line:
                src = pg.lines[i]
                at, z = pg.pos(i, a), pg.end(i, b)
                return (("…" if x else "") + src[pg.pos(i, x):at], src[at:z], src[z:pg.end(i, y)] + ("…" if y < len(line) else ""))
        except Exception:
            pass
        return (("…" if x else "") + line[x:a], line[a:b], line[b:y] + ("…" if y < len(line) else ""))

    for cid, piece, sure in own:
        terms.append(piece)
        if len(rows) < show:
            a = text.get(cid, "").find(piece)
            rows.append({"id": cid, "own": True, "sure": sure, "kind": "case",
                         "as": shown(cid, a, a + len(piece))[1] if a >= 0 else piece, "before": "", "after": ""})
    room = max(show - len(rows), 3)
    for n, (cid, k, a, b) in enumerate(men):
        t = text.get(cid)
        if t is None or b > len(t):
            continue
        terms.append(t[a:b])
        if n < room:
            x, w, y = shown(cid, a, b)
            rows.append({"id": cid, "own": False, "sure": True, "kind": k, "as": w, "before": x, "after": y})
    con.close()
    from .extract import norm
    return {"ids": [x[0] for x in own] + [x[0] for x in men], "results": [],
            "terms": [list(dict.fromkeys(norm(t).lower() for t in terms if t.strip()))[:40]] if terms else [],
            "casenum": {"q": q, "kind": p["kind"], "own": len(own), "men": len(men), "rows": rows}}
