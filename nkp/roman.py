"""Search help: romanized Nepali, English legal terms and every way of writing a decision number.

* translit(): a loose Devanagari -> Latin transliteration (कर्तव्य ज्यान -> kartavya jyaan).
* phon(): a phonetic key for Latin text, applied to both sides, so "jabarjasti karani", "jabarjasti karanee"
  and the transliteration of जबरजस्ती करणी all meet: aa/a, ee/i, oo/u, sh/s/ष, w/v/b, chh/ch, aspirates,
  inner schwas, nasals and doubled letters are folded away.
* An index of names and words (judges, acts, institutions, topics, tags, subjects, parties), built from the
  lean case index and cached until the database changes, answers fuzzy (trigram) lookups in a few ms.
* parse_number(): नि.नं. १०००७ / ni.no. 10007 / #10007 / ने.का.प. २०७५ अंक ५ नि.नं. १०००७ / nkp 2075 anka 5.
Nothing here touches the database.
"""
import re
import threading
from collections import Counter, defaultdict

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

V_IND = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ॐ": "om"}
MATRA = {"ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o"}
CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
        "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
        "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
        "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f"}
HALANT, NUKTA = "्", "़"


def translit(s):
    """Loose Devanagari -> Latin. Inherent 'a' after a consonant unless a vowel sign or halant follows;
    dropped at the end of a word (Nepali speech)."""
    s = (s or "").replace("ज्ञ", "ग्य").replace("‍", "").replace("‌", "")
    out, i, n = [], 0, len(s)
    while i < n:
        ch = s[i]
        if ch in CONS:
            out.append(CONS[ch])
            j = i + 1
            if j < n and s[j] == NUKTA:
                j += 1
            nxt = s[j] if j < n else ""
            if nxt in MATRA:
                out.append(MATRA[nxt]); j += 1
            elif nxt == HALANT:
                j += 1
            elif nxt and ("ऀ" <= nxt <= "ॿ") and nxt not in "।॥":
                out.append("a")
            elif i > 0 and s[i - 1] == HALANT:          # a conjunct at the end of a word keeps its vowel (कर्तव्य)
                out.append("a")
            i = j
            continue
        if ch in V_IND:
            out.append(V_IND[ch])
        elif ch in "ंँ":
            out.append("n")
        elif ch == "ः":
            out.append("h")
        elif ch in "।॥":
            out.append(" ")
        elif ch in MATRA:
            out.append(MATRA[ch])
        elif ch not in (HALANT, NUKTA, "ऽ"):
            out.append(ch)
        i += 1
    return re.sub(r"\s+", " ", "".join(out).translate(DIGITS)).strip()


_PH = [
    # a schwa after w is often written o in Nepali names: Bishweshwor, Ishwor, Bishwo (विश्वेश्वर, ईश्वर, विश्व)
    (r"wor(?=[^aeiou ])", "war"), (r"wor$", "war"), (r"wor(?= )", "war"), (r"wo(?=$| )", "wa"),
    (r"ksh", "ks"), (r"chh", "c"), (r"ch", "c"), (r"sh", "s"), (r"ph", "f"), (r"([kgjtdbr])h", r"\1"),
    (r"w", "b"), (r"v", "b"), (r"z", "j"), (r"q", "k"), (r"x", "ks"), (r"ee", "i"), (r"ii", "i"), (r"oo", "u"),
    (r"uu", "u"), (r"ou", "au"), (r"m(?=[bcdfghjklnpqrstvz])", "n"),
]
_PH = [(re.compile(a), b) for a, b in _PH]


def phon(s):
    """Phonetic key of Latin text: consonant skeleton + non-initial vowels other than 'a'."""
    s = re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())
    for rx, b in _PH:
        s = rx.sub(b, s)
    words = []
    for w in s.split():
        w = w[0] + re.sub(r"a", "", w[1:]) if len(w) > 1 else w     # inner and final schwas
        w = re.sub(r"(.)\1+", r"\1", w)                                  # doubled letters
        words.append(w)
    return " ".join(words)


def display(dev):
    """Readable romanization for suggestions (long vowels written once: jabarjasti karani)."""
    return re.sub(r"(aa|ii|uu)", lambda m: m.group(0)[0], translit(dev))


def key(dev):
    return phon(translit(dev))


def has_latin(s):
    return bool(re.search(r"[A-Za-z]", s or ""))


def trigrams(s):
    s = "  " + s + " "
    return {s[i:i + 3] for i in range(len(s) - 2)}


def sim(a, b):
    ta, tb = trigrams(a), trigrams(b)
    return len(ta & tb) / max(1, len(ta | tb))


# ---------------------------------------------------------------- decision numbers and NKP references
_NUM_PREFIX = re.compile(r"^\s*(?:#|नि\s*\.?\s*नं\s*\.?|नि\s*\.?\s*न\s*\.|निर्णय\s*(?:नं|नम्बर)\s*\.?|"
                         r"n\s*i\s*\.?\s*n\s*(?:o|um|am)?\s*\.?|ni\s*\.?\s*no\s*\.?|dec(?:ision)?\s*(?:no|number)?\s*\.?|no\s*\.)\s*(?=\d)", re.I)
# the ने.का.प. reference: "ने.का.प. २०६३, अङ्क ५", "NKP 2063 Vol 5", "N.K.P. 2063/5", "ne.ka.pa. 2063 anka 5"
_REF_PRE = r"(?:ने\s*\.?\s*का\s*\.?\s*प\s*\.?|(?<![a-z])n\s*\.?\s*k\s*\.?\s*p(?![a-z])\s*\.?|(?<![a-z])ne\s*\.?\s*ka\s*\.?\s*pa(?![a-z])\s*\.?)"
_ISSUE_KW = r"(?:अङ्क|अंक|(?<![a-z])(?:anka?|ank|issue|no|vol(?:ume)?|v)(?![a-z])\s*\.?)"
_REF = re.compile(_REF_PRE + r"\s*,?\s*((?:19|20)\d\d)(?!\d)(?:\s*(?:,|/|-)?\s*(?:" + _ISSUE_KW + r"\s*:?\s*)?(\d{1,2})(?!\d))?", re.I)
# a year and an issue without the ने.का.प. in front: "2063 ank 5", "२०६३ अंक ५"
_YEAR_ISSUE = re.compile(r"(?<!\d)((?:19|20)\d\d)\s*,?\s*(?:अङ्क|अंक|(?<![a-z])(?:anka?|ank|issue)(?![a-z])\s*\.?)\s*(\d{1,2})(?!\d)", re.I)
# the decision number anywhere in the query: नि.नं. ७६९४, निर्णय नं. 7694, nirnaya 7694, ni.n. 7694, D.N. 7694, #7694
_DN_IN = re.compile(r"(?:नि\s*\.?\s*नं\s*\.?|नि\s*\.\s*न\s*\.|निर्णय\s*(?:नं|नम्बर)?\s*\.?|"
                    r"(?<![a-z])(?:nirn?aya?(?:\s*(?:no|number|n)\.?)?|ni\s*\.?\s*n(?:o|um|am)?\s*\.?|d\s*\.?\s*n(?:o)?\s*\.?|"
                    r"dec(?:ision)?\s*(?:no|number)?\s*\.?)|#)\s*[:.]?\s*(\d{2,6})(?!\d)", re.I)
# after a ने.का.प. reference a lone "D 7694" or a trailing number also means the decision number
_DN_AFTER_REF = re.compile(r"^\s*[,;.]?\s*(?:(?<![a-z])d(?![a-z])\s*\.?\s*)?(\d{3,6})\s*\.?\s*$", re.I)


def parse_number(q):
    """{"dn": 10007} / {"year": 2075, "issue": 5, "dn": 10007?} / {"prefix": "100"} / None.
    A decision number written anywhere wins: "N.K.P. 2063, Vol 5, D.N. 7694" opens नि.नं. ७६९४ itself."""
    s = (q or "").translate(DIGITS).replace("।", ".").strip()
    m = _REF.search(s) or _YEAR_ISSUE.search(s)
    d = _DN_IN.search(s)
    if m:
        out = {"year": int(m.group(1))}
        if m.group(2) and 1 <= int(m.group(2)) <= 12:      # an issue (अङ्क) is 1-12; "Vol 48" is the भाग
            out["issue"] = int(m.group(2))
        if not d:
            d = _DN_AFTER_REF.match(s[m.end():])
        if d:
            out["dn"] = int(d.group(1))
        return out
    if d and not re.sub(r"[\s.,:;#]", "", s[:d.start()] + s[d.end():]):
        return {"dn": int(d.group(1)), "prefix": d.group(1)}
    t = _NUM_PREFIX.sub("", s).strip(" .,")
    if re.fullmatch(r"\d{2,6}", t):
        return {"dn": int(t), "prefix": t}
    return None


# ---------------------------------------------------------------- the romanized index
_idx = {"key": None, "items": [], "words": {}, "by_first": {}}
_lock = threading.Lock()
WORD = re.compile(r"[ऀ-ॣ०-ॿ]+")


def build_index(state_key, cases):
    """items: [{"type","v","n","k"(phon key),"r"(display romanization)}] and a Devanagari word lexicon."""
    with _lock:
        if _idx["key"] == state_key and _idx["items"]:
            return _idx
        items = []

        def add(typ, counter):
            for v, n in counter.most_common():
                items.append({"type": typ, "v": v, "n": n, "k": key(v.split(" / ")[0]), "r": display(v.split(" / ")[0])})
        add("judge", Counter(v for c in cases for v in set(c["judges"])))
        add("act", Counter(v for c in cases for v in set(c["acts"])))
        add("inst", Counter(v for c in cases for v in set(i["name"] for i in c["institutions"])))
        add("cat", Counter(v for c in cases for v in set(c["categories"])))
        add("tag", Counter(t["v"] for c in cases for t in c.get("about", []) if t.get("f") == "tag"))
        words = Counter()
        for c in cases:
            text = " ".join([c.get("subject") or "", c.get("party_line") or "", " ".join(c["categories"]),
                             " ".join(t["l"] for t in c.get("about", []))])
            words.update(WORD.findall(text))
        lex, by_first = {}, defaultdict(list)
        for w, n in words.items():
            if len(w) < 2:
                continue
            k = key(w)
            if not k:
                continue
            lex.setdefault(k, []).append((n, w))
        for k in lex:
            lex[k].sort(reverse=True)
            by_first[k[0]].append(k)
        _idx.update({"key": state_key, "items": items, "words": lex, "by_first": by_first})
        return _idx


def roman_entities(idx, q, limit=8):
    """Entities whose romanized key contains (or is close to) the query's key."""
    qk = phon(q)
    if len(qk) < 2:
        return []
    qn = qk.replace(" ", "")
    hits = []
    for it in idx["items"]:
        k = it["k"]
        kn = it.get("kn") or it.setdefault("kn", k.replace(" ", ""))
        if qk in k or qn in kn:
            score = 1.0 + (0.3 if k.startswith(qk) or (" " + qk) in k or kn.startswith(qn) else 0)
        else:
            if abs(len(kn) - len(qn)) > max(6, len(qn)):
                continue
            score = sim(qn, kn)
            if score < 0.42:
                continue
        hits.append((score, it["n"], it))
    hits.sort(key=lambda x: (-x[0], -x[1]))
    return [dict(h[2], score=round(h[0], 2)) for h in hits[:limit]]


def roman_words(idx, word, limit=4):
    """Devanagari words that sound like a romanized word (exact key first, then close keys)."""
    k = phon(word)
    if not k:
        return []
    out = [w for _, w in idx["words"].get(k, [])[:limit]]
    if len(out) < limit:
        cands = []
        for kk in idx["by_first"].get(k[0], []):
            if kk == k or abs(len(kk) - len(k)) > 2:
                continue
            s = sim(k, kk)
            if s >= 0.5:
                cands.append((s, idx["words"][kk][0][0], idx["words"][kk][0][1]))
        cands.sort(reverse=True)
        out += [w for _, _, w in cands[:limit - len(out)]]
    return out
