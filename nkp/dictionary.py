"""Legal-dictionary lookup.

Answers only from data/dictionary.sqlite3, which nkp/dictionary_build.py makes from the Law Commission's कानूनी शब्दकोश.
An entry's text is returned exactly as stored, never reworded. How a word was matched is always said:
  exact    the selection is a headword (or one of its spellings, or its English term)
  phrase   a headword found inside a longer selection
  stemmed  found only after removing endings such as -को, -ले, -मा: uncertain, the app says so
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
            if m:
                used |= span
                m["entries"] = entries(_uniq(keys[m["matched"]]))
                found.append((i, m))
    if found:
        res["matches"] = [m for _, m in sorted(found, key=lambda x: x[0])]
        res["status"] = "phrase" if any(m["how"] == "phrase" for m in res["matches"]) else "stemmed"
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
