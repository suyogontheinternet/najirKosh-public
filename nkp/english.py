"""English topics searched in Nepali: "heinous crime" -> जघन्य अपराध / जघन्य कसुर, "estoppel" -> विबन्धन.

The table is data/lawcommission/en_terms.json, built by nkp.english_build from the app's own word list, the
judgements' bracketed English and the Law Commission's dictionary. Each Nepali term carries its source and whether
it is sure; anything worked out here (another form of the word, a phrase put together word by word) is uncertain.
Without the table the app keeps its old word list (payload.english_map)."""
import itertools
import json
import os
import re

from .db import ROOT

PATH = os.path.join(ROOT, "data", "lawcommission", "en_terms.json")
_state = {"mtime": None, "terms": {}, "vocab": set(), "stop": set()}
SRC_LABEL = {"list": "word list", "court": "as the judgements write it", "dict": "Law Commission dictionary",
             "fix": "added by hand", "related": "a related term, added by hand", "form": "another form of the word", "spelling": "spelled differently in the source", "built": "put together word by word"}
DEFAULT_STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "by", "with", "at", "as", "is", "be", "from"}
# the small words of a question ("can a daughter claim partition through her mother"): never a word to look for in
# Nepali judgements, and never romanized Nepali ("can" is not चाचान)
QUESTION_WORDS = set("""can could may might shall should would must do does did has have had was were are been being am
    what when where which who whom whose why how whether if then than that this these those there it its he she him his
    her they them their our your you we my me not no nor but so such any some all each every either neither only also
    through during under over upon into onto between among within without against about before after above below until
    because while per via""".split())
FIXES = os.path.join(ROOT, "nkp", "en_terms_fixes.json")


def _load():
    try:
        mt = os.path.getmtime(PATH)
    except OSError:
        return _state
    if mt != _state["mtime"]:
        try:
            with open(PATH, encoding="utf-8") as f:
                d = json.load(f)
            _state.update({"mtime": mt, "terms": d.get("terms") or {}, "vocab": set(d.get("vocab") or ()),
                           "stop": set(d.get("stop") or DEFAULT_STOP) | QUESTION_WORDS})
            _apply_fixes()
        except (OSError, ValueError):
            pass
    return _state


def _apply_fixes():
    """The hand-made corrections (nkp/en_terms_fixes.json) on top of the table, so that a new pair works without
    building the table again (the same rules as nkp/english_build.py: an added pair is sure and comes first)."""
    try:
        with open(FIXES, encoding="utf-8") as f:
            fixes = json.load(f)
    except (OSError, ValueError):
        return
    terms = _state["terms"]
    for en, ne in fixes.get("drop", []):
        k = key(en)
        terms[k] = [it for it in terms.get(k, ()) if it[0] != ne]
        if not terms[k]:
            del terms[k]
    added = {}
    for en, ne in fixes.get("add", []):
        added.setdefault(key(en), []).append(ne)
        _state["vocab"].update(w for w in key(en).split() if len(w) >= 3)
    for k, nes in added.items():
        old = [it for it in terms.get(k, ()) if it[0] not in nes and (it[2] or it[1] == "related")]
        terms[k] = [[ne, "fix", 1] for ne in nes] + old


def ready():
    return bool(_load()["terms"])


def key(q):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z' ]", " ", (q or "").lower().replace("-", " "))).strip()


def is_stop(w):
    return w in (_load()["stop"] or DEFAULT_STOP)


def is_english(w):
    """A word the table knows as English (so it is never read as romanized Nepali: "crime" is not चरीमाया)."""
    st = _load()
    w = key(w)
    return w in st["vocab"] or w in st["terms"] or w in (st["stop"] or DEFAULT_STOP)


def _items(k):
    return [{"t": t, "src": s, "sure": bool(ok)} for t, s, ok in _load()["terms"].get(k, ())]


def lookup(q):
    """Nepali terms for an English word or phrase: [{"t", "src", "sure"}], best first; [] if unknown.
    Another form of a known word (crimes, forged, evicted) is tried too and marked uncertain."""
    k = key(q)
    if not k:
        return []
    got = _items(k)
    if got:
        return got
    from .payload import english_forms
    words = k.split()
    # the last word in another form: "heinous crimes" -> "heinous crime", "tenants" -> "tenant"
    if len(words[-1]) >= 4:
        for form in english_forms(words[-1]):
            got = _items(" ".join(words[:-1] + [form]))
            if got:
                # a plural is the same idea (crimes, offences, parties); other forms may not be (proportionality)
                plural = words[-1] in (form + "s", form + "es") or (words[-1].endswith("ies") and form == words[-1][:-3] + "y")
                return [dict(it, sure=it["sure"] and plural, src=it["src"] if plural else "form") for it in got]
    # a word one letter away from a word of the table ("heinous" is "Henious" in the dictionary)
    fixed = [w if (w in _load()["terms"] or is_stop(w) or len(w) < 6) else (near(w) or w) for w in words]
    if fixed != words:
        got = _items(" ".join(fixed))
        if got:
            return [dict(it, sure=False, src="spelling") for it in got]
    return []


def damerau1(a, b):
    """True if b is a with one letter changed, added or dropped, or two neighbouring letters swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l)))


_near = {}


def near(w):
    """The one word of the table (a word with Nepali of its own) a typed word is one letter away from, or None
    (none, or more than one)."""
    if w not in _near:
        c = [v for v in _load()["terms"] if " " not in v and abs(len(v) - len(w)) <= 1 and v[0] == w[0] and damerau1(w, v)]
        _near[w] = c[0] if len(c) == 1 else None
        if len(_near) > 5000:
            _near.clear()
    return _near.get(w)


# people of a family: in Nepali they are not put right before the next noun ("daughter partition" is छोरीको अंश or
# अंशमा छोरी, hardly ever "छोरी अंश"), so such a line is searched word by word
PEOPLE = {"daughter", "daughters", "son", "sons", "mother", "father", "parents", "husband", "wife", "wives", "widow",
          "sister", "sisters", "brother", "brothers", "girl", "woman", "child", "children", "grandmother", "granddaughter"}


def phrase(q, exists=None, limit=8):
    """A phrase not in the table, put together from its words ("heinous crime" -> जघन्य + अपराध/कसुर).
    exists(nepali phrase) -> bool keeps only phrases the judgements really use. Returns [{"t","src","sure"}]."""
    words = [w for w in key(q).split() if not is_stop(w)]
    if not 2 <= len(words) <= 3 or PEOPLE & set(words):
        return []
    per = []
    for w in words:
        its = [it["t"] for it in lookup(w)[:3]]
        if not its:
            return []
        per.append(its)
    out = []
    for combo in itertools.islice(itertools.product(*per), 27):
        p = " ".join(combo)
        if p in out:
            continue
        if exists is None or exists(p):
            out.append(p)
            if len(out) >= limit:
                break
    return [{"t": p, "src": "built", "sure": False} for p in out]


def label(it):
    return SRC_LABEL.get(it["src"], it["src"]) + ("" if it["sure"] else ", uncertain")
