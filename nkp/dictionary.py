"""Legal-dictionary lookup.

Answers only from data/dictionary.sqlite3, which nkp/dictionary_build.py makes from the Law Commission's कानूनी शब्दकोश.
An entry's text is returned exactly as stored, never reworded. How a word was matched is always said:
  exact    the selection is a headword (or one of its spellings, or its English term)
  phrase   a headword found inside a longer selection
  stemmed  found only after removing endings such as -को, -ले, -मा: uncertain, the app says so
  verb     found as another form of a verb the book lists (थुनेको, थुनिने, थुन्छ -> थुन्नु): uncertain, the app says so
  none     not in the dictionary; near spellings may be listed as "possibly", without a definition, and the entries whose
           text mentions the word are listed by name and page ("mentions"): where the book uses it, not its meaning
Romanized Nepali (adalat, nirnay) is never treated as an answer: roman_suggest() lists the headwords that sound like it
(the same phonetic key as search, nkp/roman.py), as names only, for the person to pick.
"""
import json
import os
import re
import sqlite3
import threading
import unicodedata

from nkp import roman
from nkp.db import ROOT

DB = os.path.join(ROOT, "data", "dictionary.sqlite3")
PDF = os.path.join(ROOT, "data", "lawcommission", "kanuni-shabdakosh-2082.pdf")
ZW = "‌‍"

# endings that attach to a Nepali word; removed one at a time, longest first, up to three deep (हरूलाई = हरू + लाई)
SUFFIXES = sorted(["हरू", "हरु", "को", "का", "की", "ले", "लाई", "मा", "बाट", "देखि", "सम्म", "सँग", "संग", "सित",
                   "द्वारा", "भन्दा", "तर्फ", "प्रति", "भित्र", "बाहिर", "माथि", "मुनि", "नै", "पनि", "मै", "कै", "चाहिँ"],
                  key=len, reverse=True)

_lock = threading.Lock()
_ix = None


def key(s):
    s = unicodedata.normalize("NFC", s or "")
    s = re.sub("[%s]" % ZW, "", s)
    s = re.sub(r"[\s ]+", " ", s)
    return s.strip(" .,;:।|'\"‘’“”()[]{}-–—?!").lower()


_LOOSE = str.maketrans({"ी": "ि", "ू": "ु", "ष": "स", "श": "स", "व": "ब", "ँ": "ं", "ण": "न", "ृ": "ि", "ङ": "न", "ञ": "न"})


def loose(k):
    """A rough spelling key, for 'possibly' suggestions only (ि/ी, ु/ू, श/ष/स, ब/व … treated alike)."""
    k = k.translate(_LOOSE)
    k = k.replace("्", "").replace("़", "").replace(" ", "")
    return k


def available():
    return os.path.exists(DB)


def _index():
    global _ix
    with _lock:
        if _ix is None or _ix["mtime"] != os.path.getmtime(DB):
            con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
            keys, loose_ix, heads = {}, {}, []
            for k, eid, kind in con.execute("SELECT key, entry_id, kind FROM keys"):
                keys.setdefault(k, []).append(eid)
                if kind == "head":
                    loose_ix.setdefault(loose(k), set()).add(eid)
            for eid, head in con.execute("SELECT id, head FROM entries ORDER BY id"):
                heads.append((key(head), head, eid))
            source = json.loads(con.execute("SELECT v FROM meta WHERE k='source'").fetchone()[0])
            # romanized keys of each headword and its slash spellings: (key without spaces, key, trigrams, entry, roman)
            rom, seen = [], set()
            first = {eid: h.split("/")[0] for _, h, eid in heads}
            for k, eid, kind in con.execute("SELECT key, entry_id, kind FROM keys WHERE kind='head'"):
                rk = roman.key(k)
                if not rk or (rk, eid) in seen:
                    continue
                seen.add((rk, eid))
                rn = rk.replace(" ", "")
                rom.append((rn, rk, roman.trigrams(rn), eid, roman.display(first.get(eid, k))))
            con.close()
            _ix = {"mtime": os.path.getmtime(DB), "keys": keys, "loose": loose_ix, "heads": heads, "source": source,
                   "maxwords": max(len(k.split()) for k in keys), "roman": rom}
        return _ix


def entries(ids):
    con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    con.row_factory = sqlite3.Row
    out = []
    for i in ids:
        r = con.execute("SELECT * FROM entries WHERE id=?", (i,)).fetchone()
        if r:
            out.append({"id": r["id"], "head": r["head"], "english": r["english"], "pos": r["pos"], "text": r["text"],
                        "page": r["page"], "page_end": r["page_end"], "unclear": bool(r["unclear"]),
                        "pdf_page": r["page"] + _index()["source"]["page_offset"]})
    con.close()
    return out


def _uniq(seq):
    return list(dict.fromkeys(seq))


def strip_endings(word):
    """Each (stem, removed endings) reachable by taking known endings off the end, shortest stem last."""
    out, todo = [], [(word, [])]
    while todo:
        w, gone = todo.pop(0)
        if len(gone) >= 3:
            continue
        for s in SUFFIXES:
            if w.endswith(s) and len(w) - len(s) >= 2:
                nxt = (w[:-len(s)], [s] + gone)
                out.append(nxt)
                todo.append(nxt)
    return out


# ---------------------------------------------------------------- verb forms
# The book lists a verb as its infinitive (थुन्नु, दबाउनु, ठेकिनु) or, for a few, as a participle (तोकिएको, आगो लगाउने). Its
# other forms are written out from that, by the four ways a Nepali stem joins its endings, so a form is only ever matched
# to a verb that really has it. ँ and ं are read alike (दबाउँछ / दबाउंछ).
_ON_VOWEL = ["एको", "एका", "एकी", "ए", "एर", "एन", "एनन्", "एछ", "एछन्", "ई", "इ", "ईकन", "ओस्", "ऊन्", "उन्", "औं", "एं"]
_MATRA = {"ए": "े", "ई": "ी", "इ": "ि", "ओ": "ो", "ऊ": "ू", "उ": "ु", "औ": "ौ"}
_ON_ANY = ["ने", "न", "नु", "ला", "लान्", "नाले", "नाको", "नुपर्ने", "नुपर्छ", "नुपर्दछ", "नुपरेको", "नुहुने", "नुहुन्छ", "नुभएको", "नुभयो"]
_PRESENT = ["छ", "छन्", "छु", "छौं", "थ्यो", "थे"]
_DA = ["दै", "दा", "दो", "दछ", "दछन्", "दैन", "दैनन्", "दैनथ्यो"]
_HUNU = ("भएको भएका भएकी भए भएर भएन भएनन् भयो भई भइ भएछ हुने हुन हुन्छ हुन्छन् हुन्न हुन्थ्यो हुंदै हुंदा हुंदो हुन्दै हुंदैन "
         "हुंदैनन् हुनेछ हुनेछन् होला होस् हुनुपर्ने हुनुपर्छ हुनुपर्दछ").split()
# forms that are words of their own: भागी (a partner), दरी (a rug)
_NOT_VERB = {"भागी", "भागि", "दरी", "दरि", "दरे", "माने", "डाम", "फांडी", "बकी", "बकि", "भिडियो"}     # भिडियो: a video


def _vkey(w):
    return w.replace("ँ", "ं")


def verb_forms(word):
    """Every form of the verb whose infinitive (or participle in -एको / -उने) is word; empty when it is no verb."""
    w = _vkey(word)
    if w == "हुनु":
        return set(_HUNU) - {word}
    if w.endswith("नु") and len(w) > 3:
        root = w[:-2]
    elif w.endswith("एको") and len(w) > 4:                     # तोकिएको -> तोकि, झुक्याएको -> झुक्याउ
        root = w[:-3]
        root += "" if root.endswith("ि") else "उ"
    elif w.endswith("उने") and len(w) > 4:                     # लगाउने -> लगाउ
        root = w[:-2]
    else:
        return set()

    def on_i(r):                                               # ठेकि-: ठेकिएको, ठेकिने, ठेकिन्छ, ठेकिंदै
        out = {r + x for x in _ON_VOWEL + _ON_ANY + ["यो"]} | {r + n + x for x in _PRESENT for n in ("न्",)}
        return out | {r + n + x for x in _DA for n in ("ं", "न्", "")}
    if root.endswith("्"):                                      # थुन्-: थुनेको, थुन्ने, थुन्छ, थुनिएको
        b = root[:-1]
        out = {b + _MATRA[x[0]] + x[1:] for x in _ON_VOWEL} | {root + x for x in _ON_ANY + _PRESENT + _DA + ["यो"]} | on_i(b + "ि")
    elif root.endswith("उ"):                                   # दबाउ-: दबाएको, दबाउने, दबाउंछ, दबाइएको
        b = root[:-1]
        out = {b + x for x in _ON_VOWEL + ["यो"]} | {root + x for x in _ON_ANY} | on_i(b + "इ")
        out |= {root + n + x for x in _PRESENT + _DA for n in ("ं", "", "न्")}
    elif root.endswith("ि"):
        out = on_i(root) | on_i(root + "इ")
    elif re.search("[क-ह]$", root):                            # पक्र-: पक्रेको, पक्रने, पक्रन्छ, पक्रिएको
        out = {root + _MATRA[x[0]] + x[1:] for x in _ON_VOWEL} | {root + x for x in _ON_ANY + ["्यो"]} | on_i(root + "ि")
        out |= {root + "न्" + x for x in _PRESENT} | {root + n + x for x in _DA for n in ("ं", "", "न्")}
    else:
        return set()
    out |= {f + x for f in (root + "ने",) for x in ("छ", "छन्", "छु")}     # थुन्नेछ
    return {f for f in out if len(f) > 2} - _NOT_VERB - {w}


def _verbs():
    """{form of the last word: [(words before it, the headword's key)]} for every verb the book lists."""
    ix = _index()
    if "verbs" not in ix:
        out = {}
        heads = {eid: h for _, h, eid in ix["heads"]}
        for k, ids in ix["keys"].items():
            before, _, last = k.rpartition(" ")
            if not before and " " in key(heads.get(ids[0], "").split("/")[0]):
                continue            # "टाट हुनु/उल्टनु": उल्टनु alone is not that entry's word
            if "/" in k:
                continue
            for f in verb_forms(last):
                out.setdefault(f, []).append((before, k))
        ix["verbs"] = out
    return ix["verbs"]


def verb_match(words):
    """Headword keys of the verb that the last of these words is a form of, the words before it being the same; with the
    case endings taken off after it (थुनिएकोमा) and न- in front (नथुनेको): (keys, endings taken off, negated)."""
    vs, before = _verbs(), " ".join(words[:-1])
    for w, gone in [(words[-1], [])] + strip_endings(words[-1]):
        w = _vkey(w)
        for f, neg in ((w, False), (w[1:], True)) if w.startswith("न") else ((w, False),):
            hits = _uniq([k for b, k in vs.get(f, ()) if b == before])
            if hits:
                return hits, gone, neg
    return [], [], False


def roman_suggest(q, limit=10):
    """Headwords that sound like a romanized query ("adalat" -> अदालत), best first: same sound, then headwords starting
    with it, then close spellings. Names only; the caller shows them as suggestions, never as the meaning."""
    if not roman.has_latin(q) or re.search("[ऀ-ॿ]", q):
        return []
    qk = roman.phon(q)
    qn = qk.replace(" ", "")
    if len(qn) < 2:
        return []
    ix = _index()
    heads = {eid: h for _, h, eid in ix["heads"]}
    qt = roman.trigrams(qn)
    hits = []
    for rn, rk, tg, eid, disp in ix["roman"]:
        if rn == qn:
            score = 3.0
        elif rn.startswith(qn) and (len(qn) >= 3 or len(re.sub("[^a-z]", "", q.lower())) >= 4):
            score = 2.0 - min(0.9, (len(rn) - len(qn)) / 20)
        else:
            if abs(len(rn) - len(qn)) > 3:
                continue
            score = len(qt & tg) / max(1, len(qt | tg))
            if score < 0.45:
                continue
        hits.append((-score, len(heads[eid]), eid, disp))
    hits.sort()
    out, seen = [], set()
    for _, _, eid, disp in hits:
        if eid in seen:
            continue
        seen.add(eid)
        out.append({"id": eid, "head": heads[eid], "roman": disp})
        if len(out) >= limit:
            break
    return out


def _texts():
    """Every entry's text, plain and lower case, read once and kept (a few MB): (id, head, page, text)."""
    ix = _index()
    if "texts" not in ix:
        con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        nfc = lambda t: t if unicodedata.is_normalized("NFC", t) else unicodedata.normalize("NFC", t)
        ix["texts"] = [(eid, head, page, nfc(text.replace(ZW[0], "").replace(ZW[1], "")).lower())
                       for eid, head, page, text in con.execute("SELECT id, head, page, text FROM entries ORDER BY id")]
        con.close()
    return ix["texts"]


def mentions(k, limit=8):
    """Entries whose text uses the word k (a key), in the book's order: ([{id, head, page}], how many in all).
    Whole words only; the word may carry endings there (परमादेशको). If the book never uses it as typed, its own endings
    are removed, the longest remaining word first."""
    if len(k) < 2 or not re.search(r"\w", k):
        return [], 0
    texts = _texts()
    for w in _uniq([k] + sorted((s for s, _ in strip_endings(k)), key=len, reverse=True)):
        rx = re.compile(r"(?<![\wऀ-ॣ])%s(?:%s){0,3}(?![\wऀ-ॣ])" % (r"\s+".join(map(re.escape, w.split())), "|".join(SUFFIXES)))
        first = w.split()[0]
        hits = [{"id": eid, "head": head, "page": page} for eid, head, page, text in texts if first in text and rx.search(text)]
        if hits:
            return hits[:limit], len(hits)
    return [], 0


def lookup(q):
    """The answer for q; when there is none, with the entries that mention it."""
    res = _lookup(q)
    if res["status"] == "none":
        res["mentions"], res["mentions_total"] = mentions(key(q))
        # the word without its endings, longest first: other titles to try in Wikipedia (static/dictionary.js)
        res["stems"] = _uniq(sorted((s for s, _ in strip_endings(key(q))), key=len, reverse=True))[:5]
    return res


def _lookup(q):
    ix = _index()
    keys = ix["keys"]
    k = key(q)
    res = {"query": q, "status": "none", "matches": [], "suggestions": [], "source": ix["source"]}
    if not k:
        return res
    if k in keys:
        res["status"] = "exact"
        res["matches"] = [{"how": "exact", "matched": k, "entries": entries(_uniq(keys[k]))}]
        return res

    words = k.split(" ")
    # headwords inside the selection, longest first, not overlapping; the last word of a phrase may carry endings
    # (परिवारका सदस्यहरूलाई -> परिवारका सदस्य), which makes that match uncertain
    used, found = set(), []
    for n in range(min(len(words), ix["maxwords"]), 0, -1):
        for i in range(len(words) - n + 1):
            span = set(range(i, i + n))
            if span & used:
                continue
            ph = " ".join(words[i:i + n])
            m = None
            if ph in keys and len(words) > 1:
                m = {"how": "phrase", "matched": ph}
            else:
                for stem, gone in strip_endings(words[i + n - 1]):
                    cand = " ".join(words[i:i + n - 1] + [stem])
                    if cand in keys:
                        m = {"how": "stemmed", "matched": cand, "from": " ".join(words[i:i + n]), "removed": gone}
                        break
            hits = []
            if not m:
                hits, gone, neg = verb_match(words[i:i + n])
                if hits:
                    m = {"how": "verb", "matched": " / ".join(hits), "from": " ".join(words[i:i + n]), "removed": gone, "negated": neg}
            if m:
                used |= span
                m["entries"] = entries(_uniq([e for k2 in hits or [m["matched"]] for e in keys[k2]]))
                found.append((i, m))
    if found:
        res["matches"] = [m for _, m in sorted(found, key=lambda x: x[0])]
        hows = {m["how"] for m in res["matches"]}
        res["status"] = next(h for h in ("phrase", "stemmed", "verb") if h in hows)
        return res

    # romanized Nepali: headwords that sound like it, as names only
    if roman.has_latin(k):
        res["roman"] = roman_suggest(k)
        return res

    # not found: near spellings, as names only
    sugg = []
    tries = [k] + [s for s, _ in strip_endings(k)]
    for t in tries:
        for eid in ix["loose"].get(loose(t), ()):
            sugg.append(eid)
    if len(k) >= 2:
        sugg += [eid for hk, _, eid in ix["heads"] if hk.startswith(k)][:8]
    heads = {eid: h for _, h, eid in ix["heads"]}
    res["suggestions"] = [{"id": e, "head": heads[e]} for e in _uniq(sugg)[:10]]
    return res


def complete(prefix, limit=12):
    """Headwords (and English terms) starting with what is typed, for the dictionary box."""
    ix = _index()
    p = key(prefix)
    if not p:
        return []
    out = [(h, eid) for hk, h, eid in ix["heads"] if hk.startswith(p)]
    if len(out) < limit and re.match("[a-z]", p):
        for k2, ids in ix["keys"].items():
            if k2.startswith(p):
                out += [(None, i) for i in ids]
    heads = {eid: h for _, h, eid in ix["heads"]}
    seen, res = set(), []
    # typed in Latin letters: English terms first (at most half the list), then Nepali headwords that sound like it
    eng_limit = limit // 2 if re.match("[a-z]", p) else limit
    for h, eid in out:
        if eid in seen:
            continue
        seen.add(eid)
        res.append({"id": eid, "head": heads[eid]})
        if len(res) >= eng_limit:
            break
    if re.match("[a-z]", p):
        for r in roman_suggest(p, limit):
            if r["id"] not in seen and len(res) < limit:
                seen.add(r["id"])
                res.append(r)
    return res


def register(bp):
    """Routes on the given blueprint (nkp/laws.py)."""
    from flask import abort, jsonify, request, send_file

    @bp.route("/api/dictionary")
    def dictionary_lookup():
        if not available():
            return jsonify({"status": "unavailable", "matches": [], "suggestions": []})
        q = (request.args.get("q") or "")[:200]
        return jsonify(lookup(q))

    @bp.route("/api/dictionary/has")
    def dictionary_has():
        """?q= -> the headwords found for it, without their text: for the hint under a search, which signed-out
        visitors on the hosted site see too. Only whole entries (exact, or a headword inside a phrase), never guesses."""
        if not available():
            return jsonify({"heads": []})
        r = _lookup((request.args.get("q") or "")[:200])       # every search asks this: no look through the texts
        heads, seen = [], set()
        for m in r["matches"] if r["status"] in ("exact", "phrase") else []:
            if m["how"] in ("exact", "phrase") and m["matched"] not in seen:
                seen.add(m["matched"])
                heads.append({"head": m["entries"][0]["head"] if m.get("entries") else m["matched"], "q": m["matched"]})
        return jsonify({"heads": heads[:3]})

    @bp.route("/api/dictionary/complete")
    def dictionary_complete():
        if not available():
            return jsonify([])
        return jsonify(complete((request.args.get("q") or "")[:100]))

    @bp.route("/api/dictionary/entry/<int:eid>")
    def dictionary_entry(eid):
        if not available():
            abort(404)
        es = entries([eid])
        if not es:
            abort(404)
        return jsonify({"query": es[0]["head"], "status": "exact", "suggestions": [], "source": _index()["source"],
                        "matches": [{"how": "exact", "matched": key(es[0]["head"]), "entries": es}]})

    @bp.route("/api/dictionary/pdf")
    def dictionary_pdf():
        """The official PDF, so the browser's viewer can open it at an entry's page (#page=N)."""
        if not os.path.exists(PDF):
            abort(404)
        return send_file(PDF, mimetype="application/pdf", conditional=True)
