# -*- coding: utf-8 -*-
"""A reader's highlights, notes and pins made on a court-website scan, placed again in nkp.gov.np's text once NKP has
published the judgement and its text has taken over (sc_docs.moved_to; nkp/notes.py calls this).

A highlight on a scan keeps the words read by OCR (its quote) and where it was on the page; a pin keeps only the spot.
The OCR words are not quite NKP's words (misread letters, Devanagari digits where NKP has 0-9, different line breaks), so
the words are looked for loosely: each word folded to a plain form, and the stretch of NKP's text where most of them
stand in the same order wins, the one nearest to where the note sat in the judgement when there is a choice. A pin is
placed by the words printed beside it on the scanned page (data/scweb/places.sqlite3, which the swap leaves alone).

What comes back is the stretch of NKP's own text (anchor) and how sure it is; nothing here changes the note itself, so
a note that can't be placed is kept as it was and the viewer lists it as not placed. Nothing is written anywhere.
"""
import json
import os
import re
import sqlite3
from collections import defaultdict

from .. import db
from . import shown, store

PLACES = os.path.join(store.DIR, "places.sqlite3")      # nkp/scweb/places.py DB (that module needs PyMuPDF)

_TOKEN = re.compile(r"\S+")
_STRIP = re.compile("[\u200b-\u200d\u093c\u0951-\u0954]|[^\\w\u0900-\u0963\u0966-\u097f]+")
_ASCII_NUMS = str.maketrans("०१२३४५६७८९", "0123456789")      # Devanagari digits as NKP writes them
# letters OCR and the two copies' spellings most often swap: folded to one so they still count as the same word
_FOLD = str.maketrans({"ब": "व", "ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ष": "स", "श": "स", "ँ": "न", "ं": "न", "ङ": "न", "ञ": "न",
                       "ण": "न", "ृ": "ि", "ऋ": "रि", "्": None})


def fold(t):
    return _STRIP.sub("", t.translate(_ASCII_NUMS)).translate(_FOLD).lower()


class Folded:
    """A text folded for matching: its words' plain letters run together (so a word OCR split in two, or two it joined,
    still lines up), and for each letter the word it came from."""
    def __init__(self, text):
        self.text, self.words, chars, of = text, [], [], []
        for m in _TOKEN.finditer(text):
            f = fold(m.group())
            if f:
                chars.append(f)
                of += [len(self.words)] * len(f)
                self.words.append((m.start(), m.end()))
        self.s, self.of = "".join(chars), of
        self._grams = None

    def grams(self, k):
        if self._grams is None or self._grams[0] != k:
            at = defaultdict(list)
            for i in range(len(self.s) - k + 1):
                at[self.s[i:i + k]].append(i)
            self._grams = (k, at)
        return self._grams[1]


SHARE = 0.7      # pieces of the words that must be found, in order (below, phrases common to many judgements
                 # land in the wrong one now and then)
K = 4            # letters in a piece: about a syllable and a half


def find(words, text, folded=None, expect=None):
    """Where the words (a list, OCR's reading) stand in text: (start, end, share of the words' pieces found) or None.
    expect: where in the text (0..1) the note sat, to choose between equally good places. Better none than a wrong one:
    over half the pieces must be found, in order, in a stretch about as long as the words."""
    q = "".join(fold(w) for w in words)
    ft = folded or Folded(text)
    if not q or not ft.s:
        return None
    if len(q) < 2 * K:              # a word or two: they must all be there as they are
        hits = [m.start() for m in re.finditer(re.escape(q), ft.s)]
        if not hits:
            return None
        i = min(hits, key=lambda h: abs(h / len(ft.s) - expect)) if expect is not None else hits[0]
        lo, hi = ft.of[i], ft.of[i + len(q) - 1]
        return ft.words[lo][0], ft.words[hi][1], 1.0
    at = ft.grams(K)
    n = len(q) - K + 1
    pairs = defaultdict(list)
    for qi in range(n):
        hits = at.get(q[qi:qi + K], ())
        if len(hits) > 400:            # a piece found everywhere says nothing about where
            continue
        for ti in hits:
            pairs[ti - qi].append((qi, ti))
    if not pairs:
        return None
    tol = 3 + len(q) // 12           # letters gained or lost on the way shift the rest a little
    ranked = sorted(pairs, key=lambda o: -len(pairs[o]))[:40]
    best, best_key = None, None
    for off in ranked:
        got = {}
        for d in range(-tol, tol + 1):
            for qi, ti in pairs.get(off + d, ()):
                got.setdefault(qi, ti)
        where = min(got.values()) / len(ft.s)
        key = (len(got), -abs(where - expect) if expect is not None else 0)
        if best_key is None or key > best_key:
            best, best_key = got, key
    share = len(best) / n
    lo, hi = min(best.values()), max(best.values()) + K - 1
    span = hi - lo + 1
    if share < SHARE or span > len(q) * 1.4 + 8 or span < len(q) * 0.7:
        return None
    a, b = ft.of[lo], ft.of[min(hi, len(ft.of) - 1)]
    return ft.words[a][0], ft.words[b][1], round(share, 2)


def pin_words(doc_id, page, rect, n=8):
    """The words printed beside a pin on the scanned page: the line it sits on, from the pin rightwards (or the whole
    line from the start when it was put in the margin), going on to the next line when that line runs out."""
    if not os.path.exists(PLACES):
        return []
    con = sqlite3.connect("file:%s?mode=ro" % PLACES.replace("\\", "/"), uri=True, timeout=10)
    try:
        r = con.execute("SELECT words FROM places WHERE doc_id=? AND page=?", (doc_id, page - 1)).fetchone()
    except sqlite3.OperationalError:
        r = None
    finally:
        con.close()
    ws = json.loads(r[0]) if r else []
    if not ws:
        return []
    x, y = rect[0] * 100, (rect[1] + rect[3] / 2) * 100          # % of the page → the places' hundredths of a %
    lines = defaultdict(list)
    for w in ws:
        lines[w[5]].append(w)
    order = sorted(lines, key=lambda k: sorted(w[2] for w in lines[k])[len(lines[k]) // 2])
    mid = lambda k: sorted((w[2] + w[4]) / 2 for w in lines[k])[len(lines[k]) // 2]
    li = min(range(len(order)), key=lambda i: abs(mid(order[i]) - y))
    out = []
    for k in order[li:]:
        row = sorted(lines[k], key=lambda w: w[1])
        if k == order[li]:
            right = [w for w in row if w[3] >= x]
            row = right if len(right) >= 3 else row[-3:] if right else row
        out += [w[0] for w in row]
        if len(out) >= n:
            break
    return out[:n]


_moves = (None, {})


def moves():
    """{court-website scan's id: the nkp.gov.np judgement that has replaced it} (sc_docs.moved_to), read again only
    when the database file has changed."""
    global _moves
    try:
        stamp = os.path.getmtime(db.DB_PATH)
    except OSError:
        return {}
    if _moves[0] != stamp:
        con = db.connect()
        try:
            got = dict(con.execute("SELECT id, moved_to FROM sc_docs WHERE moved_to IS NOT NULL").fetchall())
        except sqlite3.OperationalError:
            got = {}
        finally:
            con.close()
        _moves = (stamp, got)
    return _moves[1]


_cache = {}


def place(notes, new_id):
    """Each note from a scan that NKP's text (judgement new_id) has replaced gets anchor (NKP's own words where it now
    stands), frac (where in the text, 0..1) and placed ("words": the highlighted words found; "near": a pin, by the
    words beside it), or unplaced. The notes are changed in place and returned."""
    todo = [n for n in notes if n.get("from_scan")]
    if not todo:
        return notes
    con = db.connect()
    try:
        r = con.execute("SELECT full_text FROM cases WHERE id=?", (new_id,)).fetchone()
        pages = dict(con.execute("SELECT id, pages FROM sc_docs WHERE moved_to=?", (new_id,)).fetchall())
    finally:
        con.close()
    text = (r[0] if r else "") or ""
    folded = None
    for n in todo:
        key = (n["id"], n["updated"], new_id, len(text))
        if key not in _cache:
            if folded is None:
                folded = Folded(text)
            _cache[key] = _place_one(n, text, folded, pages.get(n["from_scan"]) or 0)
        n.update(_cache[key])
    if len(_cache) > 5000:
        _cache.clear()
    return notes


def _place_one(n, text, folded, pages):
    page, rects = n.get("page"), n.get("rects") or []
    expect = None
    if page and pages and rects:
        expect = min(1.0, (page - 1 + rects[0][1] / 100) / pages)
    got, how = None, None
    if n["quote"].strip():
        got, how = find(n["quote"].split(), text, folded, expect), "words"
    elif page and rects:
        near = pin_words(n["from_scan"] - shown.OFFSET, page, rects[0])
        got, how = find(near, text, folded, expect), "near"
    if not got or not text:
        return {"unplaced": True, "anchor": "", "frac": expect}
    s, e, share = got
    if how == "near":       # a pin: the start of the line it was put beside, not the whole stretch
        e = min(e, s + 60)
        sp = text.rfind(" ", s, e)
        e = sp if sp > s + 8 else e
    return {"unplaced": False, "anchor": text[s:e], "frac": round(s / len(text), 4), "placed": how, "share": share}
