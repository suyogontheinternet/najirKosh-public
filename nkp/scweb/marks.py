# -*- coding: utf-8 -*-
"""What to mark on the court's scanned pages: the laws and sections a judgement names, the precedents it cites, the questions
the bench set itself. Found in the text read by OCR with the same finders as an nkp.gov.np judgement,
then placed on the page through the words' positions (nkp/scweb/places.py). Nothing is written to the database."""
import difflib
import json
import os
import re
import sqlite3
from statistics import median

from .. import db
from ..extract import norm
from . import ocr, places, shown

_MARKS = re.compile("[\u200b-\u200d]|[^\\w\u0900-\u097f]+")


def _plain(t):
    return _MARKS.sub("", t) or t


def _align(tokens, words):
    """For each word of the stored text, the index of the same word on the page, or None where that isn't sure."""
    out = [None] * len(tokens)
    sm = difflib.SequenceMatcher(None, [_plain(t) for t in tokens], [_plain(w[0]) for w in words], autojunk=False)
    for op, a, b, c, d in sm.get_opcodes():
        n, m = b - a, d - c
        if op == "equal" or (op == "replace" and n == m and n <= 12):
            for k in range(n):
                out[a + k] = c + k
        elif op == "replace" and max(n, m) <= 8:          # a few words split or joined differently: near enough
            for k in range(n):
                out[a + k] = c + min(m - 1, k * m // n)
    return out


def _words(cid):
    """{page from 1: words with their places} for the pages looked at so far."""
    if not os.path.exists(places.DB):
        return {}
    con = sqlite3.connect("file:%s?mode=ro" % places.DB.replace("\\", "/"), uri=True, timeout=10)
    try:
        return {p + 1: json.loads(w) for p, w in con.execute("SELECT page, words FROM places WHERE doc_id=?", (cid - shown.OFFSET,))}
    except sqlite3.OperationalError:
        return {}
    finally:
        con.close()


def exact(cid):
    """True when (nearly) all its pages come from a PDF made on a computer, whose letters were read exactly (digital.py)."""
    ws = _words(cid)
    return bool(ws) and sum(bool(w) and len(w[0]) > 6 for w in ws.values()) >= 0.9 * len(ws)


def ready(cid):
    """How many of its pages have places so far."""
    return len(_words(cid))


_ENDS = re.compile(r"([।?:;-]\W*|\.{3,}\W*\S{0,4})$")       # a full stop, a question, or a party's row of dots and number
_ITEM = re.compile(r"\(?([\dकखगघङचछज]{1,2})\s*[.)।]")


def _margins(pages):
    """{(page, paragraph no.)} of the running heads, page numbers and stray specks at the top and foot of the pages: they
    would cut the sentence that runs from one page to the next. A running head is a short line its neighbours have too."""
    out, ends = set(), {}
    for p, ps in pages.items():
        ends[p] = [(i, x) for i, x in enumerate(ps) if i < 4 or i >= len(ps) - 6]
        for i, x in ends[p]:
            if len(re.sub("[^\\w\u0900-\u097f]", "", x)) < 7 or re.match(r"\W*पृ\S{1,4}\s*[\d०-९]{1,3}\W*$", x):
                out.add((p, i))
    for p, xs in ends.items():
        near = [y for q in (p - 2, p - 1, p + 1, p + 2) for j, y in ends.get(q, []) if (q, j) not in out and len(y) < 120]
        for i, x in xs:
            if len(x) < 120 and any(difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() > 0.65 for y in near):
                out.add((p, i))
    for p, ps in pages.items():        # only what stands at the very edge, not a like line further in
        first = next((i for i in range(len(ps)) if (p, i) not in out), len(ps))
        last = next((i for i in reversed(range(len(ps))) if (p, i) not in out), -1)
        out -= {(p, i) for i in range(first, last + 1)}
    return out


def _text(cid, use=None):
    """(lines, where): the paragraphs as the finders expect them, and for each its words' [(start, end, page, word no.)].
    A sentence running over to the next page is one line."""
    con = use or db.connect()
    rows = con.execute("SELECT page, text FROM sc_text WHERE id=? ORDER BY page", (cid,)).fetchall()
    if not use:
        con.close()
    pages, toks = {p: shown.paragraphs(t or "") for p, t in rows}, {p: (t or "").split() for p, t in rows}
    edge = _margins(pages)
    lines, where = [], []
    for p, ps in pages.items():
        k, fresh = 0, True
        for i, para in enumerate(ps):
            if (p, i) in edge:
                k += len(para.split())
                continue
            line, at = "", []
            for w in para.split():
                w = (norm(w) or w).replace("|", "।")
                line += " " if line else ""
                at.append((len(line), len(line) + len(w), p, k))
                line += w
                k += 1
            if (lines and where[-1][-1][2] in ((p, p - 1) if fresh else (p,)) and len(lines[-1]) > 40
                    and not _ENDS.search(lines[-1]) and not _ITEM.match(line)
                    and (len(line) > 30 or _ENDS.search(line))):        # a lone short line is a heading ("फैसला")
                off = len(lines[-1]) + 1               # the sentence goes on: a short printed line, or the page before
                lines[-1] += " " + line
                where[-1] += [(a + off, b + off, q, n) for a, b, q, n in at]
            else:
                lines.append(line)
                where.append(at)
            fresh = False
    # a speck read as a comma in "निर्णय , दिनुपर्ने" hides the sentence that puts the question (same length: places stay)
    lines = [re.sub(r"(?<=निर्णय)[ ,.'_-]+(?=दिनु|गर्नु)", lambda m: " " * len(m[0]), x) for x in lines]
    return lines, where, toks


def parts(lines):
    """pages.sections(); where the heading "फैसला" or "आदेश" was misread, the judgement is taken to start after the first lines."""
    from .. import pages as P
    secs = P.sections(lines)
    if not any(x[1] == "main" for x in secs) and len(lines) > 4:
        secs = P.sections(lines[:2] + ["फैसला"] + lines[2:])
        secs = [(i - (i > 2), k, None if k == "main" else lab, own) for i, k, lab, own in secs]
    return secs


def _unsure(t, seen):
    """Was this word perhaps misread? Yes when the second look at the page (places.py) read it otherwise or not at all, or it
    is no word the nkp.gov.np judgements use. English is judged by the word alone: the second look reads Nepali only."""
    if t == ocr.UNREAD:
        return True
    if not ocr.WORD.search(t):
        return False
    known = ocr._known(t) if os.path.exists(os.path.join(ocr.store.DIR, "vocab.txt")) else True
    if not known or re.search("[A-Za-z]", t):
        return not known
    return seen is None or _plain(seen) != _plain(t)


def words(cid, page):
    """The words of one page with their places in %, for selecting them (static/pdfnotes.js): [word, left, top, width, height,
    printed line, 1 if it may be misread], or [word] alone where its place isn't sure."""
    con = db.connect()
    r = con.execute("SELECT text FROM sc_text WHERE id=? AND page=?", (cid, page)).fetchone()
    con.close()
    return _placed(r[0] or "" if r else "", _words(cid).get(page))


def _placed(text, ws, check=True):
    """check: say which words may be misread (it takes most of the time, and Find has no use for it)."""
    if not text or not ws:
        return []
    toks, tall = text.split(), _heights(ws)
    out, used = [], set()
    for t, j in zip(toks, _align(toks, ws)):
        if j is None or j in used:
            out.append([t])
            continue
        used.add(j)
        w, (top, foot) = ws[j], tall[ws[j][5]]
        out.append([t, w[1] / 100, round(top / 100, 2), round((w[3] - w[1]) / 100, 2), round((foot - top) / 100, 2), w[5], int(check and len(w) < 7 and _unsure(t, w[0]))])       # a 7th: not read by OCR (digital.py)
    return out


_read = {}           # {(case, the database's date): its pages ready for searching}, the last few judgements


def find(cid, groups):
    """Where the search is on the scanned pages (static/scanfind.js, the map's case panel). groups: textfind.Form lists, one for
    each part. {"n": places, "together": all parts side by side, "pages": [{"p", "hits": [[[left, top, width, height] in %,
    one for each printed line], ...]}]}; a hit whose place on the page isn't known is an empty list."""
    from .. import spelling, textfind
    key = (cid, os.path.getmtime(db.DB_PATH))
    rows = _read.get(key)
    if rows is None:            # the next search in the same judgement answers at once
        con = db.connect()
        rows = []
        for p, text in con.execute("SELECT page, text FROM sc_text WHERE id=? ORDER BY page", (cid,)).fetchall():
            t = textfind.flat(text)
            f = spelling.fold(t)
            rows.append((p, text, t, f, f.replace(" ", "")))
        con.close()
        while len(_read) > 5:
            _read.pop(next(iter(_read)), None)
        _read[key] = rows
    got = []
    for p, text, t, f, solid in rows:
        if any(w.within(t, f, solid) for g in groups for w in g):        # the word-by-word look only where it is worth it
            sp, together = textfind.spans(textfind.Words(text), groups)
            if sp:
                got.append((p, text, sp, together))
    if any(x[3] for x in got):
        got = [x for x in got if x[3]]
    places_, out = _words(cid) if got else {}, []
    for p, text, sp, _ in got:
        ws, hits = _placed(text, places_.get(p), check=False), []
        for a, b in sp:
            by = {}
            for w in ws[a:b]:
                if len(w) > 1:
                    x = by.setdefault(w[5], [w[1], w[2], w[1] + w[3], w[4]])
                    x[0], x[2] = min(x[0], w[1]), max(x[2], w[1] + w[3])
            hits.append([[round(l, 2), t, round(r - l, 2), h] for l, t, r, h in by.values()])
        out.append({"p": p, "hits": hits})
    return {"n": sum(len(x["hits"]) for x in out), "together": all(x[3] for x in got), "pages": out}


def _heights(ws):
    """{printed line: (top, foot)}, the same for all its words"""
    by = {}
    for w in ws:
        by.setdefault(w[5], []).append(w)
    return {ln: (median(w[2] for w in v), median(w[4] for w in v)) for ln, v in by.items()}


def _contents(lines, where, secs, iss, n, place):
    """The judgement's parts for the Contents list, as in a text judgement (pages.sections): [{kind, page, top: % down the page
    or None, label: the judgement's own heading, or ne + en: NajirKosh's label}]"""
    from .. import pages as P

    def at(i, a=0):
        k = next((k for k in range(i, len(where)) if where[k]), None)
        if k is None:
            return None
        s = next((w for w in where[k] if w[1] > (a if k == i else 0)), where[k][0])
        got = place(k, s[0], s[1])
        return {"page": s[2], "top": round(got[0][1][1], 2) if got else None}

    out = []
    for i, kind, label, own in secs:
        x = at(i)
        if not x:
            continue
        if own and label:
            x["label"] = label
        else:
            x["ne"], x["en"] = (("फैसला", "Judgement") if kind == "main" else ("सहमति", "Concurrence")
                                if kind == "close" and x["page"] < n - 1 else P.SEC_LABELS[kind])
        out.append((i, dict(x, kind=kind)))
    if iss:
        x = at(iss[0][0], iss[0][1])
        if x:
            out.append((iss[0][0] + 0.5, dict(x, kind="issue", ne=P.SEC_LABELS["issue"][0], en=P.SEC_LABELS["issue"][1])))
    return [x for _, x in sorted(out, key=lambda y: y[0])]


def build(row, row_to_case):
    """{"pages": {page: [{"t": kind, "r": [[left, top, width, height] in % of the page], ...}]}, "questions", "contents",
    "poor": pages that didn't scan clearly}. A judgement whose words have no places yet has its contents only."""
    from .. import pages as P
    cid = row["id"]
    lines, where, toks = _text(cid)
    places_ = _words(cid)
    if not lines:
        return {"pages": {}, "ready": 0, "contents": []}
    secs = parts(lines)
    iss = P.issues(lines, secs)
    if not places_:
        return {"pages": {}, "ready": 0, "contents": _contents(lines, where, secs, iss, len(toks), lambda *a: [])}
    c = row_to_case({**dict(row), "full_text": "\n".join(lines)}, full=True)
    spot = {p: _align(toks[p], w) for p, w in places_.items() if p in toks}
    tall = {p: _heights(ws) for p, ws in places_.items()}

    def rects(i, a, b):
        """[(page, [left, top, width, height])]: one box for each printed line the passage runs over."""
        rows = []
        for s, e, p, k in where[i]:
            if s < b and e > a and p in spot:
                j = spot[p][k] if k < len(spot[p]) else None
                if j is None:
                    continue
                w = places_[p][j]
                if rows and rows[-1][0] == p and rows[-1][1] == w[5]:
                    rows[-1][2], rows[-1][3] = min(rows[-1][2], w[1]), max(rows[-1][3], w[3])
                else:
                    rows.append([p, w[5], w[1], w[3]])
        return [(p, [l / 100, tall[p][ln][0] / 100, (r - l) / 100, (tall[p][ln][1] - tall[p][ln][0]) / 100]) for p, ln, l, r in rows]

    out = {}

    def put(i, a, b, **m):
        by = {}
        for p, r in rects(i, a, b):
            by.setdefault(p, []).append([round(v, 2) for v in r])
        for p, rs in by.items():
            out.setdefault(p, []).append(dict(m, r=rs))
        return min(by) if by else None

    for x in c["marks"]["laws"]:
        if x.get("unclear"):
            put(x["line"], x["start"], x["end"], t="unclear", v=x["name"])
        else:
            put(x["line"], x["start"], x["end"], t="act" if x.get("kind") == "act" else "sec", v=x["name"], **({"g": x["guess"]} if x.get("guess") else {}))
    own = {int(n) for n in re.findall(r"\d+", " ".join(c.get("case_numbers") or []))}
    for x in c["marks"]["cites"]:
        if x.get("by") == "name":        # cited by the parties' names (nkp/namecites.py)
            put(x["line"], x["start"], x["end"], t="cite", dn=x["dn"], href=P.case_path(x["cid"]), id=x["cid"], by="name",
                **({} if x["sure"] else {"g": "name"}))
        elif x["dn"] not in own:
            ids = P.index()["by_dn"].get(x["dn"])      # id: the case whose card shows on hover (static/viewer.js); none when two share the number
            put(x["line"], x["start"], x["end"], t="cite", dn=x["dn"], href=P.dn_path(x["dn"]), **({"id": ids[0]} if ids and len(ids) == 1 else {}))
    qs = [{"page": put(i, a, b, t="q"), "text": lines[i][a:b].strip()} for i, a, b in iss]
    poor = []
    for p, to in spot.items():
        ws = [(t, places_[p][j][0] if j is not None else None) for t, j in zip(toks[p], to) if ocr.WORD.search(t) or t == ocr.UNREAD]
        if not any(len(w) > 6 for w in places_[p][:1]) and len(ws) > 20 and sum(_unsure(*w) for w in ws) > 0.35 * len(ws):
            poor.append(p)
    return {"pages": out, "ready": len(places_), "questions": qs[1:] or qs, "poor": poor,
            "contents": _contents(lines, where, secs, iss, len(toks), rects)}
