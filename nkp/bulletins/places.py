"""Where each word of a summary is printed, so that links can be put on the court's own page (data/bulletins/word-places.sqlite3,
made by nkp/bulletins/placing.py). For a paragraph: its printed lines, and in each line where every word starts and ends. Used only
for a text that is letter for letter the one it was made from."""
import json
import os
import sqlite3
import struct
import zlib

from . import store

DB = os.path.join(os.path.dirname(store.PDF_DIR), "word-places.sqlite3")
STEP = 0.2         # % of the page's width: what one unit of a word's place is
HEAD = struct.Struct("<HHHHBB")       # pdf page, baseline (1/100 %), place in the paragraph, length, letter size (1/10 % of the height), words


def unpack(blob, body):
    """[[(pdf page, baseline %, letter size %, start, end, [(x0, x1, letters) in % of each word] or [(x0, x1, b"")] of the line, whole)]
    for each paragraph]. letters: a byte for each letter but the last: 1-255 = where it ends within the word, 0 = not known"""
    b, i, out = zlib.decompress(blob), 0, []
    for para in body:
        k, = struct.unpack_from("<H", b, i)
        i += 2
        rows = []
        for _ in range(k):
            n, y, start, size, high, count = HEAD.unpack_from(b, i)
            i += HEAD.size
            at, words = 0, []
            for w in range(count or (1 if size else 0)):          # a line without words has no places
                gap, wide = struct.unpack_from("<HB" if not w else "<BB", b, i)
                i += 3 if not w else 2
                words.append(((at + gap) * STEP, (at + gap + wide) * STEP, b""))
                at += gap + wide
            for w, t in enumerate(para[start:start + size].split() if count else ()):
                words[w] = words[w][:2] + (b[i:i + len(t) - 1],)
                i += len(t) - 1
            rows.append((n, y / 100, high / 10, start, start + size, words, not count))
        out.append(rows)
    return out


def of(bid, body):
    """unpack() for a summary, or None when there is none for this very text."""
    if not os.path.exists(DB):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    try:
        r = con.execute("SELECT crc, places FROM places WHERE entry=?", (bid,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return unpack(r[1], body) if r and r[0] == crc(body) else None


def crc(body):
    return zlib.crc32("\n".join(body).encode())


def share(letters, n, size):
    """How far into a word its first n letters reach (0-1); between the nearest known places when that one isn't known."""
    if n <= 0 or n >= size:
        return 0.0 if n <= 0 else 1.0
    known = [(0, 0.0)] + [(k, (v - 1) / 254) for k, v in enumerate(letters, 1) if v] + [(size, 1.0)]
    a, b = max(p for p in known if p[0] <= n), min(p for p in known if p[0] >= n)
    return a[1] if a[0] == b[0] else a[1] + (b[1] - a[1]) * (n - a[0]) / (b[0] - a[0])


def find(body, rows, line, start, end):
    """[(pdf page, x0, top, x1, bottom) in %]: where body[line][start:end] is printed, one box for each printed line."""
    out = []
    for n, y, size, a, z, words, whole in rows[line]:
        s, e = max(start, a), min(end, z)
        if s >= e:
            continue
        text = body[line][a:z]
        if whole:
            x0, x1, _ = words[0]
            wide = (x1 - x0) / max(1, z - a)
            s, e = x0 + (s - a) * wide, x0 + (e - a) * wide
        else:
            at, k, lo, hi = 0, 0, None, None
            for w in text.split():          # whole words, or a part of one
                at = text.index(w, at)
                x0, x1, letters = words[k]
                f, g = max(s - a, at), min(e - a, at + len(w))
                if f < g:
                    lo = x0 + (x1 - x0) * share(letters, f - at, len(w)) if lo is None else lo
                    hi = x0 + (x1 - x0) * share(letters, g - at, len(w))
                at += len(w)
                k += 1
            if lo is None:
                continue
            s, e = lo, hi
        out.append((n, s, y - 0.8 * size, e, y + 0.32 * size))
    return out
