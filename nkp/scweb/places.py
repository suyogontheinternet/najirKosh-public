# -*- coding: utf-8 -*-
"""Where each word sits on the scanned pages, so that laws, sections and the questions for decision can be marked on the
court's own pages (nkp/scweb/marks.py). ocr.py keeps the words but not their places; this is one quick extra look at each
page, used only for the places: the words themselves stay the ones ocr.py read.

  python -m nkp.scweb.places              # every judgement read by OCR whose places are not known yet
  python -m nkp.scweb.places --ids 3 17

Kept in data/scweb/places.sqlite3, apart from nkp.sqlite3: adding to it does not make the app rebuild its indexes.
"""
import argparse
import csv
import io
import json
import os
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import fitz

from . import ocr, store

DB = os.path.join(store.DIR, "places.sqlite3")
DPI = 150
WORKERS = max(1, (os.cpu_count() or 4) * 2 // 5)     # leaves the PC usable


def connect():
    con = sqlite3.connect(DB, timeout=60)
    # words: JSON [[word, left, top, right, bottom, printed line], ...]; the places in 1/10000 of the page's width and height
    con.execute("CREATE TABLE IF NOT EXISTS places (doc_id INTEGER, page INTEGER, words TEXT, PRIMARY KEY (doc_id, page))")
    return con


def look(path, n, want=0):
    """The words on page n. want: how many ocr.py read there; far fewer here, and the page is looked at the way that suits
    poor light (ocr.UNEVEN)."""
    out = _look(path, n)
    if len(out) < 0.6 * want:
        out = max(out, _look(path, n, ocr.UNEVEN), key=len)
    return out


def _look(path, n, more=()):
    with fitz.open(path) as d:
        pm = d[n].get_pixmap(dpi=DPI, colorspace=fitz.csGRAY)
    p = subprocess.run([ocr.EXE, "stdin", "stdout", "--tessdata-dir", ocr.DATA, "-l", "nep", "--psm", "3",
                        "-c", "tessedit_do_invert=0", "-c", "tessedit_create_tsv=1", *more], input=pm.tobytes("png"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, OMP_THREAD_LIMIT="1"),
                       creationflags=ocr.LOW, timeout=600)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:300])
    out, lines = [], {}
    for r in csv.DictReader(io.StringIO(p.stdout.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE):
        if r["level"] == "5" and (r["text"] or "").strip():
            x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
            ln = lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), len(lines))
            out.append([r["text"]] + [round(v * 10000 / s) for v, s in
                                      ((x, pm.width), (y, pm.height), (x + w, pm.width), (y + h, pm.height))] + [ln])
    return out


def run(ids=None):
    sw, con = store.connect(), connect()
    for d in sw.execute("SELECT * FROM docs WHERE status='ok' AND file LIKE '%.pdf' AND id IN (SELECT doc_id FROM ocr) ORDER BY id").fetchall():
        if ids and d["id"] not in ids:
            continue
        want = {p: len((t or "").split()) for p, t in sw.execute("SELECT page, text FROM ocr WHERE doc_id=?", (d["id"],))}
        done = {p for p, w in con.execute("SELECT page, words FROM places WHERE doc_id=?", (d["id"],))
                if want.get(p, 0) <= 20 or w.count("],[") + 1 >= 0.6 * want[p]}
        todo = [n for n in range(d["pages"]) if n not in done]
        if not todo:
            continue
        path, t0 = os.path.join(store.PDF_DIR, d["file"]), time.time()
        with ThreadPoolExecutor(WORKERS) as ex:
            for n, words in zip(todo, ex.map(lambda n: look(path, n, want.get(n, 0)), todo)):
                con.execute("INSERT OR REPLACE INTO places VALUES (?,?,?)", (d["id"], n, json.dumps(words, ensure_ascii=False, separators=(",", ":"))))
                con.commit()
        print("#%d %d pages in %ds" % (d["id"], len(todo), time.time() - t0), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ids", type=int, nargs="*")
    run(p.parse_args().ids)
