"""People named in the judgements' text (not only judges and parties): "विश्वेश्वरप्रसाद कोइराला", "पुष्पकमल दाहाल".

A name is one or two words followed by a surname. Surnames are the last words of judges' and parties' names
(those used by at least 3 names and not mostly by offices: कोइराला yes, कार्यालय no); the first word must be a
given name seen in those names, or a rare word (a name like पुष्पकमल). Kept when it appears in 3 or more
judgements. Each name gets a spelling-blind key (roman.key, spaces removed) so "bishweshwor prasad koirala",
"bishweshworprasad koirala" and "विश्वेश्वर प्रसाद कोइराला" all find it.

Reading every judgement takes about 1.5 minutes, so the list is built once per database version in the background
and kept on disk (data/cache/people-<version>-<db time>.json). Until it is ready, search works as before.
Nothing here writes to the database.
"""
import json
import os
import re
import threading
from collections import Counter, defaultdict

from . import db, roman

VERSION = "p4"
WORD = re.compile(r"[ऀ-ॣॱ-ॿ]+")
# a word of the text, or initials kept together as one word: के.पी. / के. पी. / के.पी (K.P. Sharma Oli, बी.पी. कोइराला)
INITIAL = r"(?:[क-ह][ािीुूेैोौ]?|ए[क-ह]?|आर)"
TOKEN = re.compile(r"(?<![ऀ-ॿ])(?:" + INITIAL + r"\s*\.\s*){1,3}(?:" + INITIAL + r"(?![ऀ-ॿ.]))?|[ऀ-ॣॱ-ॿ]+")
# abbreviations that look like initials but are not a person's
NOT_INITIALS = set("डा. ने.का.प. नि.नं. वि.सं. नं. ई. ई.सं. सि.नं. मु.नं. रि.नं. उ.नं. पृ. प्र. जि. जि.अ. म.न.पा. न.पा. "
                   "गा.वि.स. गा.पा. वडा. अ. मा. का. सं. स. पृ.सं. के.सी. बि.सी. बी.सी. वि.सी. बि.क. वि.क. डि.एस.पी. डी.एस.पी. एस.पी. नि.से.नि.".split())
# letters of titles and office abbreviations (डा.श्री., मा.न्या., भू.सु.का.): initials with one of them are not a name
TITLE_LETTERS = set("डा श्री मा का जि भू सु न्या प्र नं को".split())
# words after initials that are not a surname there (डि.एस.पी. अफिस, नि.से.नि. एवं)
NOT_AFTER_INITIALS = set("अफिस अफिसको एवं सी".split())
# the second half of a given name written as one word (रामप्रसाद = राम + प्रसाद): "rp" can stand for it
SECOND = ("प्रसाद बहादुर कुमारी कुमार राज मान लाल नाथ देवी चन्द्र नारायण बाबु जङ्ग जंग शंकर शङ्कर नन्द प्रताप भक्त "
          "ध्वज विक्रम रत्न दास कमल कान्त राम हरि मणि माया लक्ष्मी शमशेर शम्शेर सुन्दर देव दत्त कृष्ण गोपाल जीत धर "
          "ध्वज सिंह").split()
ENDING = re.compile(r"(?:को|का|की|ले|लाई|बाट|सँग|संग|जी)$")
STOP = set("र वा को का की ले मा लाई बाट श्री तथा समेत मिति सम्माननीय माननीय न्यायाधीश अधिवक्ता विद्वान वरिष्ठ "
           "प्रधानमन्त्री मन्त्री नेता जी नं भन्ने सो एक जना यस नाम".split())
NOT_SURNAME = set("वादी निज हक तथा जिल्ला सरकार समिति मन्त्रालय अधिकारी कारागार नेपाल प्रधान लि अधिकृत जम्मा "
                  "शाखा अदालत कार्यालय अञ्चल".split())

_state = {"key": None, "items": None, "by_key": None, "surnames": set(), "tokens": None, "building": False}
_lock = threading.Lock()


def _db_key():
    try:
        return "%d" % os.path.getmtime(db.DB_PATH)
    except OSError:
        return None


def _path(key):
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "people-%s-%s.json" % (VERSION, key))


def jkey(s):
    """Spelling-blind key with the spaces taken out (names are written joined and apart)."""
    from .payload import _pk
    k = roman.phon(s) if roman.has_latin(s) else roman.key(s)
    return _pk(k).replace(" ", "")


def is_initials(w):
    """के.पी. (two or more letters with dots)."""
    return w.count(".") >= 2 and bool(re.fullmatch(r"(?:" + INITIAL + r"\.)+", w))


def _first(dev):
    k = jkey(dev)
    return k[:1]


def name_parts(v):
    """Each word of a name as (sound key or None, {initials it stands for}, sound key of its first half or None,
    can it continue initials begun by the word before): के.पी. -> (None, {"kp"}, None, False);
    रामप्रसाद -> ("rmprsd", {"r", "rp"}, "rm", False); प्रसाद -> ("prsd", {"p"}, None, True)."""
    out = []
    for w in re.split(r"[\s,;:()]+", v):
        if is_initials(w):
            out.append((None, {"".join(_first(x) for x in w.split(".") if x)}, None, False))
            continue
        k = jkey(w)
        if not k:
            continue
        inis, half = {k[:1]}, None
        for s in SECOND:
            if w.endswith(s) and len(w) - len(s) >= 2:
                half = jkey(w[:-len(s)])
                if half:
                    inis.add(half[:1] + _first(s))
                break
        # a word that can carry on initials begun by the word before: खड्ग प्रसाद, के. पी.
        joins = w in SECOND or bool(re.fullmatch(INITIAL + r"\.", w))
        out.append((k, inis, half, joins))
    return out


def query_parts(q):
    """A typed name as [("i", "kp") for initials | ("w", sound key) for a word], or None when it has no initials
    and only one word. Initials: "kp", "k.p.", "k. p.", "k p" (letters typed apart), "KP"."""
    from .payload import _pk
    q = q.lower()
    if not roman.has_latin(q) or re.search(r"[ऀ-ॿ]", q):
        return None
    raw = re.findall(r"[a-z]+\.?", q)
    out, run = [], ""
    for t in raw:
        w = t.rstrip(".")
        if len(w) == 1 or (t.endswith(".") and len(w) <= 2):
            run += w                     # k. / k / kh.
            continue
        if run:
            out.append(("i", run)); run = ""
        if 2 <= len(w) <= 3 and not re.search(r"[aeiou]", w):
            out.append(("i", w))         # kp, bp, sb
        else:
            out.append(("w", _pk(roman.phon(w)).replace(" ", "")))
    if run:
        out.append(("i", run))
    out = [(t, "".join(roman.phon(c)[:1] for c in v) if t == "i" else v) for t, v in out]
    if len(out) < 2 or out[-1][0] != "w" or not any(t == "i" for t, _ in out):
        return None
    return out


def parts_match(qp, np, last_prefix=False, anywhere=False):
    """Does the typed name (query_parts) fit the name (name_parts)? The first typed part must be the name's first
    word(s), the last the surname (or, while typing, its start); one word of the name in between may be left out
    ("kp oli" fits के.पी. शर्मा ओली). Initials stand for one word or several (के.पी., खड्गप्रसाद, खड्ग प्रसाद).
    anywhere: the name may sit inside a longer line ("गृह मन्त्री खड्ग प्रसाद शर्मा ओली,गृह मन्त्रालय").
    Returns 2 when the name itself is written with those initials, 1 for a fit through full given names, 0 none."""
    if len(np) < 2:
        return 0
    lk = qp[-1][1]
    head = qp[:-1]
    ends = range(1, len(np)) if anywhere else [len(np) - 1]
    best = [0]

    def go(body, qi, ni, score, skipped):
        if qi == len(head):
            if len(body) - ni + skipped <= 1:       # at most one word left out (शर्मा)
                best[0] = max(best[0], score)
            return
        if ni >= len(body):
            return
        t, v = head[qi]
        if qi == 0:
            starts = range(len(body)) if anywhere else [0]
        else:
            starts = [x for x in (ni, ni + 1) if x < len(body) and x - ni + skipped <= 1]
        for s in starts:
            sk = skipped + (s - ni if qi else 0)
            k, inis, half, _ = body[s]
            if t == "w":
                if v and (v == k or v == half):
                    go(body, qi + 1, s + 1, score, sk)
                continue
            # initials: one or more words whose initials spell v
            spelled = [""]
            for e in range(s, len(body)):
                if e > s and not body[e][3]:
                    break
                spelled = [x + y for x in spelled for y in body[e][1]]
                if v in spelled:
                    go(body, qi + 1, e + 1, max(score, 2 if body[s][0] is None else 1), sk)
                if not any(v.startswith(x) for x in spelled):
                    break

    for L in ends:
        last = np[L][0]
        if last and (last == lk or (last_prefix and L == len(np) - 1 and len(lk) >= 2 and last.startswith(lk))):
            go(np[:L], 0, 0, 0, 0)
    return best[0]


def initials_match(q, limit=None, last_prefix=False):
    """People list names that a typed name with initials fits ("kp oli", "k.p. sharma oli", "bp koirala"),
    names written with those initials first, then the commonest. [] when q has no initials."""
    qp = query_parts(q)
    if not qp or not ready():
        return []
    parsed = _state.get("parsed")
    if parsed is None:
        parsed = _state["parsed"] = [(it, name_parts(it["v"])) for it in _state["items"]]
    hits = []
    for it, np in parsed:
        sc = parts_match(qp, np, last_prefix)
        if sc:
            hits.append((sc, it))
    hits.sort(key=lambda h: (-h[0], -h[1]["n"]))
    return [it for _, it in hits][:limit]


def ready():
    return _state["items"] is not None and _state["key"] == _db_key()


def _load(data, key):
    items = data["items"]
    _state["surnames"] = set(data.get("surnames") or [])
    _state["tokens"] = _token_keys()
    by_key = defaultdict(list)
    for it in items:
        by_key[it["k"]].append(it)
    _state.update({"key": key, "items": items, "by_key": dict(by_key), "parsed": None})


def build(helpers):
    """Load the list from disk, or read every judgement and write it (about 1.5 minutes)."""
    key = _db_key()
    with _lock:
        if key is None or _state["building"] or (_state["key"] == key and _state["items"] is not None):
            return
        _state["building"] = True
    try:
        try:
            with open(_path(key), encoding="utf-8") as f:
                _load(json.load(f), key)
            return
        except (OSError, ValueError):
            pass
        items = _scan(helpers)
        if _db_key() != key:
            return
        items = {"items": items, "surnames": sorted(_state.pop("_surnames", ()))}
        os.makedirs(os.path.dirname(_path(key)), exist_ok=True)
        tmp = _path(key) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)
        os.replace(tmp, _path(key))
        folder = os.path.dirname(_path(key))
        for fn in os.listdir(folder):
            if fn.startswith("people-") and fn != os.path.basename(_path(key)):
                try:
                    os.remove(os.path.join(folder, fn))
                except OSError:
                    pass
        _load(items, key)
    finally:
        _state["building"] = False


def build_in_background(helpers):
    if not ready() and not _state["building"]:
        threading.Thread(target=build, args=(helpers,), daemon=True).start()


def _scan(helpers):
    from . import payload, searchindex
    searchindex.wait(120)
    post = searchindex._state.get("post") or {}
    cases = payload.cases_list(helpers)
    names = [it["v"] for it in payload.party_index(helpers)] + [j for c in cases for j in c["judges"]]
    surn, given, inst = Counter(), Counter(), Counter()
    for v in names:
        w = WORD.findall(v)
        if 2 <= len(w) <= 4:
            surn[w[-1]] += 1
    for v in names:
        w = WORD.findall(v)
        if 2 <= len(w) <= 4 and surn[w[-1]] >= 3:
            given[w[0]] += 1
    for c in cases:
        for i in c["institutions"]:
            inst.update(set(WORD.findall(i["name"])))
    office = {w for w, n in inst.items() if n > surn[w]} | STOP
    surnames = {s for s, n in surn.items() if n >= 3 and len(s) >= 2 and s not in STOP}
    _state["_surnames"] = {s for s in surnames if s not in office and s not in NOT_SURNAME}
    df = lambda w: len(post.get(w, ()))      # noqa: E731

    def is_name(ws):
        if is_initials(ws[0]):
            # initials and a surname (के.पी. शर्मा ओली, बी.पी. कोइराला): the surname must be a real one
            # (a word between must itself be a surname: के.पी. शर्मा ओली yes, प्र.न्या. धनेन्द्रबहादुर सिंह no)
            return (ws[0] not in NOT_INITIALS and not TITLE_LETTERS & set(ws[0].split("."))
                    and surn[ws[-1]] >= 3 and ws[-1] not in NOT_SURNAME and ws[-1] not in office
                    and ws[-1] not in NOT_AFTER_INITIALS and len(ws[-1]) >= 2
                    and all(surn[w] >= 3 and w not in office and not is_initials(w) for w in ws[1:-1]))
        if surn[ws[-1]] < 3 or any(len(w) < 2 or w in office or is_initials(w) for w in ws[:-1]):
            return False
        if not (given[ws[0]] >= 2 or df(ws[0]) <= 60):
            return False
        if ws[-1] in NOT_SURNAME or ws[-1] in office:
            # नेपाल, अधिकारी are also everyday words: only after a rare given name (माधवकुमार नेपाल)
            return len(ws) == 2 and df(ws[0]) <= 100 and given[ws[0]] >= 2
        return True

    docs = defaultdict(set)
    con = db.connect()
    ids = [c["id"] for c in cases]
    for cid, blob in searchindex.blobs(con, ids):
        toks = [re.sub(r"\s+", "", t) for t in TOKEN.findall(blob)]
        toks = [t if "." not in t or t.endswith(".") else t + "." for t in toks]     # के.पी -> के.पी.
        toks = [t if "." not in t or is_initials(t) else t.replace(".", "") for t in toks]   # छ. -> छ
        for i, tk in enumerate(toks):
            base = ENDING.sub("", tk)
            if base not in surnames or i < 1:
                continue
            for n in (1, 2):
                if i - n < 0:
                    break
                pre = toks[i - n:i]
                if any(p in STOP for p in pre):
                    break
                docs[" ".join(pre + [base])].add(cid)
    out = []
    for ph, ds in docs.items():
        if len(ds) >= 3 and is_name(ph.split()):
            out.append({"v": ph, "n": len(ds), "k": jkey(ph)})
    out.sort(key=lambda it: -it["n"])
    return out


def exact(q):
    """Names spelled like the whole query: [{"v", "n", "k"}], commonest first."""
    if not ready():
        return []
    hits = sorted(_state["by_key"].get(jkey(q), []), key=lambda it: -it["n"])
    # a name with initials ("kp oli" -> के.पी. शर्मा ओली)
    return hits + [it for it in initials_match(q, 6) if it not in hits]


def prefix(q, limit=4):
    """Names the query is the start of, for suggestions while typing ("bishweshwor pra")."""
    if not ready():
        return []
    # a name with initials first ("kp oli", "k.p. sharma ol": के.पी. शर्मा ओली), then names that begin with q
    hits = initials_match(q, limit, last_prefix=True)
    if hits:
        return hits
    k = jkey(q)
    if len(k) < 5:
        return []
    hits = [it for kk, its in _state["by_key"].items() if kk.startswith(k) for it in its]
    # one entry per person: the commonest spelling of each key
    best = {}
    for it in hits:
        if it["k"] not in best or it["n"] > best[it["k"]]["n"]:
            best[it["k"]] = it
    return sorted(best.values(), key=lambda it: -it["n"])[:limit]


def _token_keys():
    """{spelling-blind key: [(judgements, word)]} for every word written in at least 2 judgements (~6 s)."""
    from . import searchindex
    from .payload import _pk
    searchindex.wait(120)
    post = searchindex._state.get("post") or {}
    m = defaultdict(list)
    for w, ids in post.items():
        if len(ids) >= 2 and not w.isascii():
            m[_pk(roman.key(w)).replace(" ", "")].append((len(ids), w))
    for k in m:
        m[k].sort(reverse=True)
    return dict(m)


LETTERS = {"a": "ए", "b": "बी", "c": "सी", "d": "डी", "g": "जी", "h": "एच", "j": "जे", "k": "के", "l": "एल", "m": "एम",
           "n": "एन", "p": "पी", "r": "आर", "s": "एस", "t": "टी", "v": "भी", "y": "वाई"}


def guess(q, con):
    """A romanized name not in the list ("sher bahadur deuba"): each word (or two words written together,
    शेरबहादुर) becomes the commonest judgement word that sounds like it, the last one must be a surname, and
    only spellings that really occur as a phrase are returned (at most 6, commonest first)."""
    from . import searchindex
    from .payload import _pk
    toks = _state.get("tokens")
    words = q.lower().split()
    if not toks or not 2 <= len(words) <= 4 or not all(roman.has_latin(w) for w in words):
        return []
    k = lambda w: _pk(roman.phon(w)).replace(" ", "")      # noqa: E731
    groups, i = [], 0
    while i < len(words):
        alts = []
        if i + 1 < len(words):
            alts = [w for _, w in toks.get(k(words[i] + words[i + 1]), [])[:2]]
            if alts:
                # written together (शेरबहादुर), or apart (शेर बहादुर) when that spelling occurs too
                apart = [toks.get(k(words[i]), [])[:1], toks.get(k(words[i + 1]), [])[:1]]
                if all(apart):
                    alts.append(apart[0][0][1] + " " + apart[1][0][1])
                groups.append(alts)
                i += 2
                continue
        if 2 <= len(words[i]) <= 3 and not re.search(r"[aeiou]", words[i]) and all(c in LETTERS for c in words[i]):
            # initials: kp -> के.पी. / केपी, bp -> बी.पी.
            ls = [LETTERS[c] for c in words[i]]
            groups.append([".".join(ls) + ".", "".join(ls), ". ".join(ls) + "."])
            i += 1
            continue
        alts = [w for _, w in toks.get(k(words[i]), [])[:2]]
        if not alts:
            return []
        groups.append(alts)
        i += 1
    if len(groups) < 2 or not any(ENDING.sub("", w) in _state["surnames"] for w in groups[-1]):
        return []
    phrases = [""]
    for g in groups:
        phrases = [(p + " " + w).strip() for p in phrases for w in g][:16]
    found = []
    for ph in phrases:
        # candidates from the longer words only (initials like के / पी are not in the word index)
        cand = None
        for w in WORD.findall(ph):
            if len(w) >= 3:
                ids = set(searchindex._state["post"].get(w, ()))
                cand = ids if cand is None else cand & ids
        cand = cand or set()
        hits = searchindex.verify(con, cand, ph) if cand else set()
        if hits:
            found.append((len(hits), ph))
    return [ph for _, ph in sorted(found, reverse=True)[:6]]
