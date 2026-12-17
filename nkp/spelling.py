"""Spelling-tolerant Devanagari search, for search only (the text shown is never changed).

nkp.gov.np writes the same word several ways: रजिष्ट्रेशन / रजिस्ट्रेसन, लागु / लागू औषध, बैंक / बैङ्क, जबरजस्ती /
जवरजस्ती, सम्बन्ध विच्छेद / सम्बन्धविच्छेद. A search used to find only the spelling typed. Here every word of the
search text is "folded" (व→ब, श/ष→स, ी→ि, ू→ु, ँ→ं, a nasal + ् before a consonant → ं, nukta dropped), and the
other spellings that fold the same way and are really written in the judgements are searched too. The page
names each one with how many more judgements it found, and any can be removed with ×.

"Did you mean" (nearest): a Devanagari word that finds almost nothing is compared with the common words of the
judgements; one letter different (after folding) is offered as a suggestion, never searched by itself.
"""
import threading
from . import searchindex

HAL = "्"
NASALS = set("ङञणनम")
MAP = {"व": "ब", "श": "स", "ष": "स", "ी": "ि", "ू": "ु", "ँ": "ं", "ई": "इ", "ऊ": "उ", "़": ""}
MIN_LEN = 4             # shorter words (वन, कर, बन) fold into too many unrelated words


def _cons(ch):
    return "क" <= ch <= "ह" or "क़" <= ch <= "य़"


def is_deva(s):
    return any("ऀ" <= ch <= "ॿ" for ch in s)


def fold_pos(s):
    """(folded text, [(start, end) in s for each folded character])."""
    out, pos, i, n = [], [], 0, len(s)
    while i < n:
        ch = s[i]
        if ch in NASALS and i + 2 < n and s[i + 1] == HAL and _cons(s[i + 2]):
            out.append("ं")
            pos.append((i, i + 2))
            i += 2
            continue
        m = MAP.get(ch, ch)
        if m:
            out.append(m)
            pos.append((i, i + 1))
        i += 1
    return "".join(out), pos


def fold(s):
    return fold_pos(s)[0]


_f = {"key": None, "folded": None, "freq": None}
_cache = {}
_lock = threading.Lock()


def _folded():
    """Folded copies of the word index's words, made once per index version (~1-2 s for ~400,000 words)."""
    st = searchindex._state
    with _lock:
        if _f["key"] != st.get("key") or _f["folded"] is None:
            _f.update({"key": st.get("key"), "folded": [fold(t) for t in st["tokens"]], "freq": None})
            _cache.clear()
    return _f["folded"]


ENDINGS = ("", "को", "का", "की", "ले", "मा", "लाई", "लाइ", "बाट", "सँग", "हरू", "हरु", "हरूको", "हरुको", "मै", "नै",
           "मा नै", "भन्दा", "द्वारा", "तर्फ")


def variants(w, limit=4):
    """Other spellings of w written in the judgements, with how many judgements each adds that w alone does not
    find: [(spelling, n)], most judgements first. [] for Latin text, numbers and short words.
    A spelling counts only where it is the whole word, or the word plus a case ending (मोहि, मोहिको), and is
    dropped when searching it would also catch other words that merely contain it (मोहि in मोहिनी, मोहित)."""
    w = (w or "").strip()
    fw = fold(w).replace(" ", "")
    if not searchindex.ready() or not is_deva(w) or len(fw) < MIN_LEN:
        return []
    folded = _folded()
    k = (_f["key"], w)
    if k in _cache:
        return _cache[k][:limit]
    tokens, post = searchindex._state["tokens"], searchindex._state["post"]
    by = {}
    for t, ft in zip(tokens, folded):
        if not ft.startswith(fw):
            continue
        _, pos = fold_pos(t)
        cut = pos[len(fw) - 1][1]
        v, rest = t[:cut], t[cut:]
        if rest in ENDINGS and v != w:
            by.setdefault(v, set()).update(post[t])
    base = searchindex._ids_for_word(w) if " " not in w else set()
    out = []
    for v, ids in by.items():
        found = searchindex._ids_for_word(v)          # what searching v really finds (any word containing it)
        if len(found) > len(ids) * 1.25 + 3:
            continue
        extra = len(found - base)
        if extra:
            out.append((v, extra, len(found)))
    out.sort(key=lambda x: (-x[1], -x[2]))
    res = [(v, n) for v, n, _ in out[:8]]
    if len(_cache) > 500:
        _cache.clear()
    _cache[k] = res
    return res[:limit]


def phrase_variants(phrase, con, limit=4):
    """Other spellings of a phrase of several words that are really written: each word's spellings combined
    (लागू औषध for लागु औषध), and the phrase written as one word (सम्बन्धविच्छेद). [(spelling, n)]."""
    words = phrase.split()
    if len(words) < 2 or not is_deva(phrase) or not searchindex.ready():
        return []
    k = (_f["key"], "p:" + phrase)
    if k in _cache:
        return _cache[k][:limit]
    # one word respelled at a time (spellings rarely differ in two words of one phrase), then all of them at once
    cand_ph = []
    alts = [[v for v, _ in variants(w, 3)] for w in words]
    for i, vs in enumerate(alts):
        cand_ph += [" ".join(words[:i] + [v] + words[i + 1:]) for v in vs]
    if sum(1 for vs in alts if vs) > 1:
        cand_ph.append(" ".join(vs[0] if vs else w for w, vs in zip(words, alts)))
    cid, _ = searchindex.candidates(phrase)
    base = searchindex.verify(con, cid, phrase) if cid else set()
    out = []
    for ph in cand_ph:
        ids, _ = searchindex.candidates(ph)
        ids = searchindex.verify(con, ids, ph) if ids else set()
        if ids - base:
            out.append((ph, len(ids - base)))
    joined = "".join(words)
    for v, n in [(joined, 0)] + variants(joined, 3):
        ids = searchindex._ids_for_word(v)
        if v == joined and len(fold(v)) < MIN_LEN:
            continue
        if ids - base:
            out.append((v, len(ids - base)))
    out = sorted(dict(out).items(), key=lambda x: -x[1])
    _cache[k] = out
    return out[:limit]


def _dist_le(a, b, k):
    """Levenshtein distance of a and b if it is at most k, else k + 1."""
    if abs(len(a) - len(b)) > k:
        return k + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        lo = i
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            lo = min(lo, cur[j])
        if lo > k:
            return k + 1
        prev = cur
    return prev[-1]


def nearest(w):
    """A common word of the judgements one letter (two for long words) away from w after folding:
    (word as written, judgements with it) or None. Only a word written in many more judgements than w."""
    w = (w or "").strip()
    fw = fold(w)
    if not searchindex.ready() or not is_deva(w) or " " in w or len(fw) < MIN_LEN:
        return None
    folded = _folded()
    tokens, post = searchindex._state["tokens"], searchindex._state["post"]
    if _f["freq"] is None:
        _f["freq"] = [i for i, t in enumerate(tokens) if len(post[t]) >= 5 and is_deva(t)]
    own = len(searchindex._ids_for_word(w))
    k = 1 if len(fw) < 9 else 2
    best = None
    for i in _f["freq"]:
        if folded[i] == fw:
            return None         # the word is common in another spelling: the spellings search finds it already
        ft = folded[i]
        if abs(len(ft) - len(fw)) > k or ft == fw or ft[0] != fw[0]:
            continue
        d = _dist_le(fw, ft, k)
        if d <= k:
            n = len(post[tokens[i]])
            if n >= max(5, 5 * own) and (best is None or (d, -n) < (best[2], -best[1])):
                best = (tokens[i], n, d)
    if not best:
        return None
    word = best[0]
    for e in sorted(ENDINGS, key=len, reverse=True):      # अपुतालीको -> अपुताली, when that is a word too
        if e and word.endswith(e) and word[:-len(e)] in post and len(fold(word[:-len(e)])) >= MIN_LEN:
            word = word[:-len(e)]
            break
    return word, len(searchindex._ids_for_word(word))

