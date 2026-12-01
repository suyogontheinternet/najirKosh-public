"""The exact nkp.gov.np wording of each judgement, for display.

The database holds cleaned text (Nepali digits turned into 0-9, invisible joiners dropped) because that is what search
and extraction need. What the user reads has to be the page as written, so this module reads the stored original pages
again and matches any cleaned piece of text back to the exact stretch of the original it came from. The database is
only read; the original lines are cached in data/cache/source.sqlite3 (safe to delete, rebuilt when needed)."""
import json
import os
import re
import sqlite3
import threading
import zlib

from . import db

CACHE = os.path.join(db.ROOT, "data", "cache", "source.sqlite3")
VERSION = 1
_ZW = "​‌‍﻿"
_SPACE = re.compile(r"[ \t\r\f\v\xa0]+")


def _tidy(s):
    """Only what a browser does when it shows the page: runs of white space are one space."""
    return _SPACE.sub(" ", s or "").strip()


def from_html(html):
    """{"title": h1 text, "lines": [original lines]}: split into lines exactly as extract.article_lines does."""
    from bs4 import BeautifulSoup
    from .extract import norm
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.select_one("h1.post-title")
    art = soup.find("div", id=re.compile(r"^faisala_detail"))
    lines, clean = [], []
    if art:
        for br in art.find_all("br"):
            br.replace_with("\n")
        for tag in art.find_all(["p", "div", "li", "tr", "h1", "h2", "h3", "h4", "table"]):
            tag.append("\n")
        for ln in art.get_text("").split("\n"):
            c = norm(ln)
            if not c:
                continue
            o = _tidy(ln)
            if clean and (re.fullmatch(r"[,.;:)(\-–।]+\s*\(?", c) or c[0] in ",;:)" or clean[-1].endswith(("(", ","))):
                clean[-1] = (clean[-1] + " " + c).replace(" ,", ",").replace("( ", "(")
                lines[-1] = (lines[-1] + " " + o).replace(" ,", ",").replace("( ", "(")
                continue
            clean.append(c)
            lines.append(o)
    return {"title": _tidy(h1.get_text(" ", strip=True)) if h1 else "", "lines": lines}


# ---------------------------------------------------------------- cache
_lock = threading.Lock()


def _cache():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    con = sqlite3.connect(CACHE, timeout=30)
    con.execute("CREATE TABLE IF NOT EXISTS src (id INTEGER PRIMARY KEY, v INTEGER, stamp TEXT, data BLOB)")
    return con


def get_many(ids):
    """{id: {"title", "lines"}} for the cases whose original page is stored; reads each page once."""
    ids = [int(i) for i in ids]
    out = {}
    main = db.connect()
    cache = _cache()
    try:
        for k in range(0, len(ids), 500):
            part = ids[k:k + 500]
            q = ",".join("?" * len(part))
            stamps = {r[0]: str(r[1]) for r in main.execute("SELECT id, fetched_at FROM raw WHERE id IN (%s)" % q, part)}
            for cid, v, stamp, blob in cache.execute("SELECT id, v, stamp, data FROM src WHERE id IN (%s)" % q, part):
                if v == VERSION and stamps.get(cid) == stamp:
                    out[cid] = json.loads(zlib.decompress(blob).decode("utf-8"))
            missing = [i for i in part if i in stamps and i not in out]
            if not missing:
                continue
            new = []
            for cid, html in main.execute("SELECT id, html FROM raw WHERE id IN (%s)" % ",".join("?" * len(missing)), missing):
                if not html:
                    continue
                d = from_html(zlib.decompress(html).decode("utf-8"))
                out[cid] = d
                new.append((cid, VERSION, stamps[cid], zlib.compress(json.dumps(d, ensure_ascii=False).encode("utf-8"))))
            with _lock:
                cache.executemany("INSERT OR REPLACE INTO src VALUES (?,?,?,?)", new)
                cache.commit()
    finally:
        cache.close()
        main.close()
    return out


def get(cid):
    return get_many([cid]).get(int(cid))


# ---------------------------------------------------------------- matching cleaned text back to the original
_SOLID = re.compile("[^\s" + _ZW + "]+")
# one character in, one out (positions must stay put): Nepali digits as 0-9, a danda as a full stop, A-Z lowered
_FOLD = str.maketrans("०१२३४५६७८९।" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789." + "abcdefghijklmnopqrstuvwxyz")


class Text:
    """An original text that can be searched with cleaned (or re-spaced) pieces of itself."""

    def __init__(self, original):
        self.original = original or ""
        chars, at = [], []
        for m in _SOLID.finditer(self.original):      # whole runs at a time: much quicker than letter by letter
            run = m.group(0)
            chars.append(run.translate(_FOLD))
            at.extend(range(m.start(), m.end()))
        self._loose, self._at = "".join(chars), at

    def _key(self, s):
        return "".join(m.group(0) for m in _SOLID.finditer(s)).translate(_FOLD)

    def span(self, piece, start=0):
        """(i, j) of `piece` in the original, ignoring digit script, spacing, joiners and . / ।; None if absent."""
        k = self._key(piece or "")
        if not k:
            return None
        lo = 0
        if start:
            import bisect
            lo = bisect.bisect_left(self._at, start)
        p = self._loose.find(k, lo)
        if p < 0:
            return None
        return self._at[p], self._at[p + len(k) - 1] + 1

    def exact(self, piece):
        """The original wording of `piece`, or None when it is not in the text. A leading/trailing "…" or " समेत"
        added by the app is kept out of the match and "…" put back."""
        if not piece:
            return None
        head, tail = "", ""
        body = piece
        if body.startswith("…"):
            head, body = "…", body[1:]
        if body.endswith("…"):
            tail, body = "…", body[:-1]
        s = self.span(body.strip())
        return head + self.original[s[0]:s[1]] + tail if s else None
