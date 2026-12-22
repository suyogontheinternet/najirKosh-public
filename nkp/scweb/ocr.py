"""Read the scanned pages with Tesseract (Nepali + English). The result is for search only: never shown as the court's words.

  python -m nkp.scweb.ocr                 # every downloaded judgement not read yet
  python -m nkp.scweb.ocr --ids 3 17      # these documents
"""
import argparse
import csv
import io
import os
import re
import sqlite3
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import fitz

from . import store

EXE = os.environ.get("TESSERACT", r"C:\Program Files\Tesseract-OCR\tesseract.exe")
DATA = os.path.join(store.DIR, "tessdata_fast")   # 10x faster than tessdata_best and as accurate on these scans (2026-12-16)
LANG = "nep+eng"
ENGINE = "tesseract 5.4 fast, re-read"      # pages with another engine name were read the older way: see run()
OWN_LETTERS = "the PDF's own letters"         # read exactly by digital.py (a PDF made on a computer): left alone here
GOOD = 0.93
UNREAD = "[…]"
UNEVEN = ("-c", "thresholding_method=2")     # black and white decided patch by patch: for pages photographed in poor light,
                       # where one level for the whole page turns the print into a blot (2026-12-17: 20% -> 80% of words read)
PSM_DOTS = 4           # one column: with the dots gone, the gaps they leave would otherwise look like columns
WORD = re.compile(r"[\u0900-\u0963\u0971-\u097f]+|[0-9\u0966-\u096f]+|[A-Za-z]+")
DPI = 200
WORKERS = max(1, (os.cpu_count() or 4) // 3)     # leaves the PC usable
LOW = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _words(png, lang, psm, more=()):
    """Every word on the page: {text, conf, line key, box}"""
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    p = subprocess.run([EXE, "stdin", "stdout", "--tessdata-dir", DATA, "-l", lang, "--psm", str(psm), "-c", "tessedit_create_tsv=1", *more],
                       input=png, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, creationflags=LOW, timeout=900)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:300])
    out = []
    for r in csv.DictReader(io.StringIO(p.stdout.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE):
        if r["level"] == "5" and (r["text"] or "").strip():
            x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
            out.append({"t": r["text"], "c": float(r["conf"]), "k": (r["block_num"], r["par_num"], r["line_num"]),
                        "b": (x, y, x + w, y + h)})
    return out


def _same_place(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return False
    return w > 0.6 * max(a[2] - a[0], b[2] - b[0]) and h > 0.5 * min(a[3] - a[1], b[3] - b[1])


_vocab = None


def _clean(s):
    return re.sub("[\u200b-\u200d]", "", s)


def vocab():
    """Words used at least three times in the nkp.gov.np judgements: what a right reading is likely to consist of."""
    global _vocab
    if _vocab is None:
        path = os.path.join(store.DIR, "vocab.txt")
        if not os.path.exists(path):
            from .. import db
            n, con = Counter(), sqlite3.connect("file:%s?mode=ro" % db.DB_PATH.replace("\\", "/"), uri=True)
            for (x,) in con.execute("SELECT full_text FROM cases WHERE id < 1000000"):
                n.update(WORD.findall(_clean(x or "")))
            con.close()
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write("\n".join(sorted(w for w, k in n.items() if k >= 3 and len(w) > 1)))
            os.replace(path + ".tmp", path)
        with open(path, encoding="utf-8") as f:
            _vocab = set(f.read().split("\n"))
    return _vocab


def _known(t):
    ws, v = WORD.findall(_clean(t)), vocab()
    return bool(ws) and all(w.isdigit() or len(w) < 2 or w in v for w in ws)


def _good(ws):
    """Share of the words on a page that were read surely and are real words."""
    ws = [w for w in ws if WORD.search(w["t"])]
    return sum(_known(w["t"]) and w["c"] >= 60 for w in ws) / len(ws) if ws else 0


def _much(ws):
    """How many words on a page were read surely and are real words."""
    return sum(bool(WORD.search(w["t"])) and _known(w["t"]) and w["c"] >= 60 for w in ws)


def _leaders(pm, ws):
    """Rows of dots running to a number ("काठमाडौं ......... १"), which the reader takes for digits and letters. In a printed
    line a dot is a separate speck no taller or wider than a fifth of the line; six in a row are a leader. Pixel boxes."""
    lines = {}
    for w in ws:
        x0, y0, x1, y1 = w["b"]
        b = lines.setdefault(w["k"], [x0, y0, x1, y1, []])
        b[:4] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
        b[4].append(y1 - y0)
    size = sorted(h for b in lines.values() for h in b[4])
    if not size:
        return []
    h = size[len(size) // 2]                # the height of a word on this page
    speck, gap = max(4, h // 4), max(10, h * 2 // 3)
    data, st, out = pm.samples, pm.stride, []
    for x0, y0, x1, y1, _ in lines.values():
        if x1 - x0 < 3 * h:
            continue
        mid, x0, x1 = (y0 + y1) // 2, max(0, x0 - h), min(pm.width, x1 + h)
        if y1 - y0 < h:                     # a line holding only dots is as low as they are: look at a full line's height
            y0, y1 = mid - h, mid + h // 2
        y0, y1 = max(0, y0), min(pm.height, y1)
        runs, top, bot, start = [], 0, 0, None
        for x in range(x0, x1 + 1):
            col = data[y0 * st + x:(y1 - 1) * st + x + 1:st] if x < x1 else b"\xff"
            if min(col) < 140:
                ink = [i for i, v in enumerate(col) if v < 140]
                if start is None:
                    start, top, bot = x, ink[0], ink[-1]
                else:
                    top, bot = min(top, ink[0]), max(bot, ink[-1])
            elif start is not None:
                runs.append((start, x, top, bot))
                start = None
        row = []
        for q in runs + [(x1 + 999, x1 + 999, 0, 999)]:
            dot = q[1] - q[0] <= speck and q[3] - q[2] < speck
            if dot and (not row or (q[0] - row[-1][1] <= gap and abs(q[3] - row[-1][3]) <= speck)):
                row.append(q)
                continue
            if len(row) >= 6:
                out.append((row[0][0] - 1, y0 + min(a[2] for a in row) - 2, row[-1][1] + 1, y0 + max(a[3] for a in row) + 3))
            row = [q] if dot else []
    return out


def _view(page, dpi, lean, lang, white=(), more=()):
    """One reading of the page. lean > 0 pushes slanted print upright first: the model can't read italics, and judgements
    set every quoted section of a law in italics. Word boxes come back in points of the page itself."""
    z = dpi / 72
    pm = page.get_pixmap(matrix=fitz.Matrix(z, 0, lean * z, z, 0, 0), colorspace=fitz.csGRAY)
    if more:
        pm.set_dpi(dpi, dpi)            # the size of the patches follows from it
    for x0, y0, x1, y1 in white or ():   # rows of dots, in points of the page: painted over before reading
        s = lean * (y0 + y1) / 2
        pm.set_rect(fitz.IRect(int((x0 + s) * z), int(y0 * z), int((x1 + s) * z) + 1, int(y1 * z) + 1), (255,))
    try:
        ws = _words(pm.tobytes("png"), lang, PSM_DOTS if white else 3, more)
    except RuntimeError:
        ws = _words(pm.tobytes("png"), lang, PSM_DOTS if white else 3, more)
    raw = _leaders(pm, ws) if white is None else []
    for w in ws:
        x0, y0, x1, y1 = w["b"]
        s = lean * (y0 + y1 + 2 * pm.y) / 2
        w["b"] = ((x0 + pm.x - s) / z, (y0 + pm.y) / z, (x1 + pm.x - s) / z, (y1 + pm.y) / z)
    if white is None:                   # the first look at a page: say where its rows of dots are
        return ws, [tuple((v + o) / z for v, o in zip(b, (pm.x, pm.y) * 2)) for b in raw]
    return ws


def _unread(ws):
    """Stamps, signatures and handwriting come out as stray Latin letters and digits. What was neither read surely nor is a
    word becomes one "[…]": marked as unread, not guessed. Doubtful Nepali words stay as read."""
    out = []
    for w in ws:
        t = w["t"]
        if w["c"] < 60 and not re.search("[\u0900-\u097f]", t) and not (len(t) > 3 and _known(t)):
            if out and out[-1]["t"] == UNREAD and out[-1]["k"] == w["k"]:
                continue
            w = dict(w, t=UNREAD)
        out.append(w)
    return out


def _with_dots(ws, dots):
    """Put each row of dots back where it stood, as a short one."""
    ws = list(ws)
    for x0, y0, x1, y1 in dots:
        y = (y0 + y1) / 2
        line = [i for i, w in enumerate(ws) if w["b"][1] <= y <= w["b"][3] + (w["b"][3] - w["b"][1]) * 0.3]
        before = [i for i in line if ws[i]["b"][0] < x0]
        if line:
            i = max(before, key=lambda i: ws[i]["b"][2]) if before else min(line, key=lambda i: ws[i]["b"][0])
            ws.insert(i + 1 if before else i, {"t": "........", "c": 100, "k": ws[i]["k"], "b": (x0, y0, x1, y1)})
    # one printed row of dots may have been found in pieces; what is read between two pieces is dots too
    out = []
    for i, w in enumerate(ws):
        last = out[-1] if out and out[-1]["k"] == w["k"] else None
        if last and re.fullmatch(r"\.{4,}", last["t"]):
            if re.fullmatch(r"[.…:;,]+", w["t"]):
                continue
            if w["t"] == UNREAD and any(v["k"] == w["k"] and v["t"].startswith("....") for v in ws[i + 1:i + 3]):
                continue
            if w["t"] in ("q", "9"):        # the number of people, at the end of the row: १ looks like both
                w = dict(w, t="१")
            elif re.fullmatch("[0-9a-zA-Z]{1,2}", w["t"]):
                w = dict(w, t=UNREAD)
        out.append(w)
    return out


def read_page(path, n):
    """(text, share of sure and real words 0-100). One reading where that is plainly good; otherwise the page is read
    again larger, as Nepali only and with slanted print straightened, and each doubtful word is taken from the reading
    that gives a real word. Checked against pages transcribed by eye, 2026-12-16."""
    with fitz.open(path) as d:
        page = d[n]
        first, dots = _view(page, DPI, 0, LANG, None)
        views = [_view(page, DPI, 0, LANG, dots) if dots else first]
        rank = _good
        if _good(views[0]) < 0.5:               # a blot, perhaps. The rows of dots were looked for on it: look again
            even, dots2 = _view(page, DPI, 0, LANG, None, UNEVEN)
            if _much(even) > 1.3 * _much(views[0]):
                rank, dots = _much, dots2       # a blot gives a few good words or none: count them, not their share
                views = [even, _view(page, DPI, 0.24, "nep", dots, UNEVEN)] + ([_view(page, DPI, 0, LANG, dots, UNEVEN)] if dots else [])
        if rank is _good and _good(views[0]) < GOOD:
            views += [_view(page, 300, 0, LANG, dots), _view(page, DPI, 0.24, "nep", dots)]
        if rank is _good and len(views) > 1 and max(map(_good, views)) < 0.8:
            views += [_view(page, DPI, 0.12, "nep", dots), _view(page, DPI, 0, "nep", dots)]
    views.sort(key=rank, reverse=True)
    ws, others = views[0], views[1:]
    for w in ws:
        if w["c"] >= 60 and _known(w["t"]):
            continue
        c = [v for o in others for v in o if _same_place(w["b"], v["b"])]
        if c:
            v = max(c, key=lambda v: (_known(v["t"]), v["c"]))
            if (_known(v["t"]), v["c"]) > (_known(w["t"]), w["c"]):
                w["t"], w["c"] = v["t"], v["c"]
    score = _good(ws)
    ws = _with_dots(_unread(ws), dots)
    lines, key = [], None
    for w in ws:
        if w["k"] != key:
            if key and w["k"][:2] != key[:2]:
                lines.append([])
            lines.append([])
            key = w["k"]
        lines[-1].append(w["t"])
    text = "\n".join(" ".join(x) for x in lines)
    # on a page numbered in Devanagari a lone "9" is the १ of these fonts, which looks like it
    if len(re.findall("[०-९]", text)) > 4 * len(re.findall("[0-9]", text)):
        text = re.sub(r"(?<![0-9A-Za-z])9(?![0-9A-Za-z])", "१", text)
    return text, 100 * score


def run(ids=None, weak=False):
    con = store.connect()
    q = "SELECT * FROM docs WHERE status='ok' AND file LIKE '%.pdf' AND "
    rows = con.execute(q + ("id IN (%s)" % ",".join(map(str, ids)) if ids else "kind='faisala'") + " ORDER BY id").fetchall()
    for r in rows:
        done = {x[0] for x in con.execute("SELECT page FROM ocr WHERE doc_id=? AND engine IN (?,?)" + (" AND conf>=70" if weak else ""), (r["id"], ENGINE, OWN_LETTERS))}
        todo = [n for n in range(r["pages"]) if n not in done]
        if not todo:
            continue
        path, t0 = os.path.join(store.PDF_DIR, r["file"]), time.time()

        def one(n):
            t = time.time()
            text, conf = read_page(path, n)
            return n, text, conf, time.time() - t
        with ThreadPoolExecutor(WORKERS) as ex:
            for n, text, conf, sec in ex.map(one, todo):
                con.execute("INSERT OR REPLACE INTO ocr VALUES (?,?,?,?,?,?)",
                            (r["id"], n, ENGINE, text, conf, sec))
                con.commit()
        print("#%d %d pages in %ds" % (r["id"], len(todo), time.time() - t0), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ids", type=int, nargs="*")
    p.add_argument("--weak", action="store_true", help="read the badly read pages again")
    a = p.parse_args()
    run(a.ids, a.weak)
