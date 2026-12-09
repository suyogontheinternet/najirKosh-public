"""Build the English -> Nepali search table: an English topic ("heinous crime", "estoppel") is searched as the
Nepali words the judgements use (जघन्य अपराध, जघन्य कसुर, विबन्धन).

    .venv\\Scripts\\python.exe -m nkp.english_build        # -> data/lawcommission/en_terms.json + en_terms-review.txt

Rerun it after a scrape or after the dictionary is rebuilt (about 3-5 minutes: it reads every judgement once).

Sources, each pair labelled with where it came from:
  list   the hand-made list already in the app (payload.english_map: tag glosses, categories, everyday words): sure
  court  the judgements' own pairing, a Nepali term followed by the English in brackets,
         "सम्पत्ति शुद्धीकरण (money laundering)": sure when written that way in 3+ judgements, else uncertain
  dict   the Law Commission's कानूनी शब्दकोश (data/dictionary.sqlite3), its English meaning column read backwards:
         sure for an entry's first two meanings, uncertain for a later one ("बापत": "In lieu of, ..., Crime")
The dictionary's English has some spelling slips ("Henious crime"): they are kept as written, and the search
matches a typed word one letter away from such a word (heinous -> henious) as uncertain. A Nepali term is kept only if the judgements use it (searching a word no judgement has adds nothing),
and a very short one (खत, वध) is left out, because the search finds words inside longer words (लिखत).

Nothing here changes a judgement: these are only extra words to search with. Corrections that must survive a
rebuild go in nkp/en_terms_fixes.json: {"drop": [["english", "नेपाली"], ...],
"add": [["english", "नेपाली"], ...], "related": [...]} (added pairs count as sure, source "fix"; related
terms, such as हातपात for rape, are searched too but marked uncertain).
"""
import collections
import glob
import json
import os
import re
import sqlite3
import sys
import time

from nkp.db import ROOT, DB_PATH
from nkp.spelling import fold

DATA = os.path.join(ROOT, "data")
OUT_DIR = os.path.join(DATA, "lawcommission")
OUT = os.path.join(OUT_DIR, "en_terms.json")
REVIEW = os.path.join(OUT_DIR, "en_terms-review.txt")
# English the judgements write in brackets too rarely (1-2 judgements) to be used on their own: a list to pick from,
# copying good pairs into nkp/en_terms_fixes.json
CANDIDATES = os.path.join(OUT_DIR, "en_terms-candidates.txt")
FIXES = os.path.join(ROOT, "nkp", "en_terms_fixes.json")
DICT = os.path.join(DATA, "dictionary.sqlite3")

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ZW = {0x200c: None, 0x200d: None, 0xfeff: None}
DEVA_WORD = re.compile(r"[ऀ-ॣॱ-ॿ]+")
LATIN_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
# a Nepali term, then the English in brackets: "सम्पत्ति शुद्धीकरण (money laundering)"
BRACKET = re.compile(r"((?:[ऀ-ॿ‌‍]+[ \t]+){0,5}[ऀ-ॿ‌‍]+)[ \t]*\(\s*([A-Za-z][A-Za-z \-']{2,60}?)\s*\)")
NE_STOP = {"रहेको", "रहेका", "लिएको", "गरी", "गरिएको", "छु", "छन्", "थियो", "र", "वा", "तथा", "पनि", "भने", "भनी", "भन्ने", "को", "का", "की", "मा", "ले", "लाई", "अर्थात्", "अर्थात",
           "यो", "त्यो", "यस", "उक्त", "सो", "एवं", "एवम्", "जस्तो", "जस्ता", "भएको", "गरेको", "गर्ने", "हुने", "छ", "हो"}
EN_STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "by", "with", "at", "as", "is", "be", "from"}
MIN_DF = 3          # a Nepali term in fewer judgements than this adds nothing worth the noise
MAX_PER_KEY = 4


def norm(s):
    s = (s or "").translate(DIGITS).translate(ZW).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def en_key(s):
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"[^a-z' \-]", " ", s).replace("-", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^(?:to|the|a|an) ", "", s)
    return s


def senses(english):
    """"Scene of  crime/event/incident; place" -> ["scene of crime", "scene of event", "scene of incident", "place"]"""
    out = []
    for part in re.split(r"[,;]", english or ""):
        if "/" in part:
            bits = [b.strip() for b in part.split("/")]
            first = bits[0]
            out.append(first)
            for b in bits[1:]:
                if not b:
                    continue
                if " " in b.strip():
                    out.append(b)
                else:
                    out.append(re.sub(r"\S+$", b, first.strip()) if first.strip() else b)
        else:
            out.append(part)
    keys = []
    for p in out:
        k = en_key(p)
        if k and len(k) > 2 and len(k.split()) <= 6 and k not in keys:
            keys.append(k)
    return keys


def scan(heads, maxn, t0):
    """Which headwords the judgements use (whole words), the English words they write, and every bracketed
    English term with the Nepali words just before it."""
    cache = os.path.join(DATA, "cache", "en-scan-%d-%d.json" % (int(os.path.getmtime(DB_PATH)), int(os.path.getmtime(DICT))))
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            d = json.load(f)
        return (collections.Counter(d["df"]), collections.Counter(d["latin"]),
                {k: v for k, v in d["br_occ"].items()}, {k: set(v) for k, v in d["br_cases"].items()})
    con = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True)
    df = collections.Counter()          # nepali term -> judgements with it as whole words
    latin = collections.Counter()       # english word -> judgements with it
    br_occ = collections.defaultdict(list)   # english key -> [list of preceding-word suffixes, per occurrence]
    br_cases = collections.defaultdict(set)
    n = 0
    for cid, ft in con.execute("SELECT id, full_text FROM cases"):
        n += 1
        t = norm(ft)
        ws = DEVA_WORD.findall(t)
        seen = set()
        for i in range(len(ws)):
            g = ws[i]
            for k in range(1, maxn + 1):
                if k > 1:
                    if i + k > len(ws):
                        break
                    g = g + " " + ws[i + k - 1]
                if g in heads:
                    seen.add(g)
        df.update(seen)
        latin.update(set(LATIN_WORD.findall(t)))
        for m in BRACKET.finditer(t):
            en = en_key(m.group(2))
            if not en or len(en) < 3 or en.split()[0] in ("ka", "kha", "ga", "gha", "a", "b", "c", "i", "ii", "iii"):
                continue
            words = DEVA_WORD.findall(m.group(1))
            if not words:
                continue
            br_occ[en].append([" ".join(words[-k:]) for k in range(1, min(4, len(words)) + 1)])
            br_cases[en].add(cid)
        if n % 2000 == 0:
            print("  read %d judgements (%.0f s)" % (n, time.time() - t0))
    con.close()
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    for old in glob.glob(os.path.join(DATA, "cache", "en-scan-*.json")):
        os.remove(old)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump({"df": df, "latin": latin, "br_occ": br_occ, "br_cases": {k: sorted(v) for k, v in br_cases.items()}},
                  f, ensure_ascii=False)
    return df, latin, br_occ, br_cases


def main():
    t0 = time.time()
    sys.stdout.reconfigure(encoding="utf-8")
    # ---- the dictionary, read backwards: English meaning -> Nepali headwords
    dct = sqlite3.connect("file:%s?mode=ro" % DICT, uri=True)
    dict_pairs = []       # (english key, nepali, sense position, original english)
    heads = set()
    for head, variants, english in dct.execute("SELECT head, variants, english FROM entries"):
        ss = senses(english)
        try:
            vs = json.loads(variants) or [head]
        except ValueError:
            vs = [head]
        for v in vs:
            v = norm(v)
            if not v or len(v.replace(" ", "")) < 3:
                continue
            heads.add(v)
            for i, k in enumerate(ss):
                dict_pairs.append((k, v, i, english))
    dct.close()
    print("dictionary: %d meanings for %d headwords" % (len(dict_pairs), len(heads)))
    maxn = max(len(h.split()) for h in heads)

    # ---- one pass over the judgements (kept in data/cache until the database or the dictionary changes)
    df, latin, br_occ, br_cases = scan(heads, maxn, t0)

    # ---- the court's own pairings, written in 3+ judgements: the Nepali words just before the bracket that most of
    # its occurrences share. The longest such ending is taken only if nearly every occurrence of its last word has
    # it ("सम्पत्ति शुद्धीकरण", not "र सम्पत्ति शुद्धीकरण"), and it has no more words than the English (leaving out of, the ...).
    court = {}            # english key -> [(nepali, judgements, share, sure-able)], best first
    for en, occs in br_occ.items():
        nc = len(br_cases[en])
        if nc < 3:
            continue
        # one count for every way of writing the same words (अन्यत्र स्थल / अन्यत्रस्थल, एलिबी / एलिवी / एलिवि: no
        # spaces, spellings folded as the search folds them), shown as the commonest; the search finds the others
        cnt, forms = collections.Counter(), collections.defaultdict(collections.Counter)
        for suf in occs:
            for x in {fold(x.replace(" ", "")): x for x in suf}.items():
                cnt[x[0]] += 1
                forms[x[0]][x[1]] += 1
        one = collections.Counter(fold(suf[0].replace(" ", "")) for suf in occs)
        size = max(1, len([w for w in en.split() if w not in EN_STOP]))
        picked = []
        for k, c in sorted(cnt.items(), key=lambda x: (-len(forms[x[0]].most_common(1)[0][0].split()), -x[1])):
            s = forms[k].most_common(1)[0][0]
            words = s.split()
            share = c / len(occs)
            if share < 0.1 or c < (3 if picked else 2) or len(words) > size + 1:
                continue
            if len(words) > size and re.search(r"(?:लाई|ले|को|का|की|मा|बाट|हरू|हरु|ने|एको|एका|दा)$", words[0]):
                continue    # one word more than the English only for a two-word name (अन्यत्र स्थल), not "उनीहरूलाई थिचोमिचो"
            if words[0] in NE_STOP or words[-1] in NE_STOP or len(k) < 3:
                continue
            if c < 0.4 * one.get(fold(words[-1]), 0):
                continue
            if any(k in fold(p[0].replace(" ", "")) or fold(p[0].replace(" ", "")) in k for p in picked):
                continue        # a part of one already taken (स्थल of अन्यत्र स्थल), or the same words again
            # the first one taken must be shared by most occurrences; the others are other ways the court writes it
            if not picked and share < 0.45 and c < 5:
                continue
            picked.append((s, nc, share, not picked))
            if len(picked) == 3:
                break
        if picked:
            court[en] = picked
            for s, _, _, _ in picked:
                df[s] = max(df.get(s, 0), nc)
    print("court pairings: %d" % len(court))
    dict_words = collections.Counter(w for k, _, _, _ in dict_pairs for w in k.split())

    # ---- the table
    table = collections.defaultdict(dict)     # key -> {nepali: (rank, src, sure, note)}

    def add(key, ne, rank, src, sure, note=""):
        if not key or not ne:
            return
        old = table[key].get(ne)
        if old is None or rank < old[0]:
            table[key][ne] = (rank, src, sure, note)

    from nkp import payload
    payload._ent_cache.pop("en", None)
    for k, vs in payload.english_map().items():
        for i, v in enumerate(vs):
            add(k, norm(v), 0 + i * 0.01, "list", True)
    listed = set(payload.english_map())
    for en, picks in court.items():
        if en in listed:
            continue
        for ne, nc, share, first in picks:
            # a phrase the court translates is its best source; for a single everyday word the dictionary comes first.
            # Sure only for the main one, if most occurrences agree and the Nepali is not shorter than the idea
            # ("rule of law" is not just शासन)
            content = len([w for w in en.split() if w not in EN_STOP])
            sure = first and (share >= 0.75 or (nc >= 5 and share >= 0.5)) and len(ne.split()) >= min(2, content)
            add(en, ne, 1 if " " in en else 2.2, "court", sure, "%d judgements, %d%% of them" % (nc, share * 100))
    for k, v, pos, original in dict_pairs:
        if df.get(v, 0) < MIN_DF:
            continue
        if k in listed and pos > 0:
            continue        # the word list was made by hand: only a headword whose first meaning it is joins it
        # a rare word is uncertain: the dictionary has no मृत्यु, so "death" would otherwise be just सेख (9 judgements)
        rare = df.get(v, 0) < 10
        add(k, v, 2 + min(pos, 3) * 0.5, "dict", pos < 2 and not rare,
            original if pos >= 2 else ("in %d judgements only" % df.get(v, 0) if rare else ""))
    fixes = {}
    if os.path.exists(FIXES):
        with open(FIXES, encoding="utf-8") as f:
            fixes = json.load(f)
    for en, ne in fixes.get("add", []):
        add(en_key(en), norm(ne), -1, "fix", True)
    for en, ne in fixes.get("related", []):
        # a related term, not the same idea: shown with a "?", whatever another source says
        table[en_key(en)][norm(ne)] = (5, "related", False, "")
    drops = {(en_key(en), norm(ne)) for en, ne in fixes.get("drop", [])}

    out, review = {}, []
    for key, d in table.items():
        items = [(ne,) + v for ne, v in d.items() if (key, ne) not in drops]
        if not items:
            continue
        # sure ones first, then by source rank, then by how many judgements use the Nepali term
        items.sort(key=lambda x: (not x[3], int(x[1]), -df.get(x[0], 0)))
        if any(x[3] for x in items):
            # an uncertain one only where nothing sure is known, except a related term added by hand
            items = [x for x in items if x[3]][:MAX_PER_KEY - 1] + [x for x in items if x[2] == "related"]
        items = items[:MAX_PER_KEY]
        out[key] = [[ne, src, 1 if sure else 0] for ne, rank, src, sure, note in items]
        for ne, rank, src, sure, note in items:
            if not sure:
                review.append("%s\t%s\t%s\t%s" % (key, ne, src, note))
    # English words (never read as romanized Nepali): the dictionary's meanings and the word list, not the court's
    # brackets, which also hold romanized names ("connie jo bronzich": "jo" is also जो)
    vocab = set(w for k in list(dict_words) + list(payload.english_map()) for w in k.split()
                if w not in EN_STOP and len(w) >= 3 and w.isalpha())
    res = {"version": int(time.time()), "built": time.strftime("%Y-%m-%d %H:%M"), "terms": out,
           "vocab": sorted(vocab), "stop": sorted(EN_STOP)}
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    cands = []
    for en, occs in br_occ.items():
        if en in out or len(br_cases[en]) > 2 or len(en) < 4:
            continue
        size = max(1, len([w for w in en.split() if w not in EN_STOP]))
        c = collections.Counter(x for suf in occs for x in suf[:size + 1]
                                if x.split()[0] not in NE_STOP and x.split()[-1] not in NE_STOP and len(x.replace(" ", "")) >= 3)
        if c:
            cands.append("%s\t%s\t%d judgement(s)" % (en, " | ".join(x for x, _ in c.most_common(3)), len(br_cases[en])))
    with open(CANDIDATES, "w", encoding="utf-8") as f:
        f.write("English written in brackets in only 1-2 judgements, with the Nepali just before it (not used in search).\n"
                "To use a pair, copy it into the \"add\" list of nkp/en_terms_fixes.json and rerun nkp.english_build.\n"
                "english\tnepali written before it (commonest first)\tjudgements\n" + "\n".join(sorted(cands)) + "\n")
    with open(REVIEW, "w", encoding="utf-8") as f:
        f.write("English -> Nepali search pairs marked uncertain (shown as uncertain on the search page).\n"
                "Fix one with nkp/en_terms_fixes.json, then rerun nkp.english_build.\n"
                "english\tnepali\tsource\tnote\n")
        f.write("\n".join(sorted(review)) + "\n")
    srcs = collections.Counter(p[1] for v in out.values() for p in v)
    print("wrote %d English terms (%s), %d uncertain pairs, in %.0f s" % (len(out), dict(srcs), len(review), time.time() - t0))


if __name__ == "__main__":
    main()
