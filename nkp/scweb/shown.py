"""What the app shows for a judgement that comes from the Supreme Court's website: its source, the court's title and the
scanned pages themselves. Light: no OCR, no downloads."""
import os
import re
import threading

from .. import db

OFFSET = 1000000          # ids from here on are court-website judgements; nkp.gov.np's own ids are far below
ROOT = db.ROOT
PDF_DIR = os.path.join(ROOT, "data", "scweb", "pdf")
IMG_DIR = os.path.join(ROOT, "data", "cache", "scweb")
SITE = "supremecourt.gov.np"


def is_sc(cid):
    return int(cid) >= OFFSET


def _one(sql, args):
    con = db.connect()
    try:
        return con.execute(sql, args).fetchall()
    except Exception:          # a database from before this source was added
        return []
    finally:
        con.close()


def info(cid):
    """{"url", "title", "pages", "file": the PDF is on this machine} or None."""
    if not is_sc(cid):
        return None
    r = _one("SELECT url, title, pages, file, kind FROM sc_docs WHERE id=? AND moved_to IS NULL", (cid,))
    if not r:
        return None
    u, t, n, f, k = r[0]
    return {"url": u, "title": t, "pages": n, "kind": k, "local": bool(f and os.path.exists(os.path.join(PDF_DIR, f)))}


def text(cid):
    """The judgement as a program read it from the scans: [[paragraph, ...] for each page]."""
    return [paragraphs(r[0] or "") for r in _one("SELECT text FROM sc_text WHERE id=? ORDER BY page", (cid,))]


def paragraphs(t):
    """Printed lines joined into paragraphs: a line that runs to the right edge goes on in the next one,
    unless it ends in a row of dots and a number, as each party on the first pages does."""
    lines = [x.strip() for x in t.split("\n")]
    size = sorted(len(x) for x in lines if x)
    full = 0.78 * size[int(len(size) * 0.8)] if size else 0
    out, on = [], False
    for x in lines:
        if x and on:
            out[-1] += " " + x
        elif x:
            out.append(x)
        on = len(x) >= full and bool(x) and not re.search(r"[.…]{3,}(\s*\S{1,12}){0,2}$", x)
    return out


def urls():
    """{case id: the court's PDF}"""
    return {r[0]: r[1] for r in _one("SELECT id, url FROM sc_docs WHERE moved_to IS NULL", ())}


def links(cid):
    """The court's own PDF of a judgement nkp.gov.np also has."""
    return [r[0] for r in _one("SELECT url FROM sc_links WHERE case_id=?", (cid,))]


def moved(cid):
    r = _one("SELECT moved_to FROM sc_docs WHERE id=? AND moved_to IS NOT NULL", (cid,))
    return r[0][0] if r else None


def _file(cid):
    r = _one("SELECT file, pages FROM sc_docs WHERE id=?", (cid,))
    if not r or not re.fullmatch(r"\d+\.pdf", r[0][0] or ""):
        return None, 0
    p = os.path.join(PDF_DIR, r[0][0])
    return (p, r[0][1]) if os.path.exists(p) else (None, 0)


def page_image(cid, n):
    """Path of page n (from 1) as a picture, made once and kept in data/cache/scweb."""
    out = os.path.join(IMG_DIR, "%d-%d.jpg" % (cid, n))
    if os.path.exists(out):
        return out
    path, pages = _file(cid)
    if not path or not 1 <= n <= pages:
        return None
    import fitz
    os.makedirs(IMG_DIR, exist_ok=True)
    with fitz.open(path) as d:
        pg = d[n - 1]
        zoom = 1300 / max(1, pg.rect.width)
        data = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=72)
    tmp = out + ".%d.%d.tmp" % (os.getpid(), threading.get_ident())
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        os.replace(tmp, out)
    except PermissionError:         # Windows: the same page was drawn by another request, which is sending it now
        os.remove(tmp)
    return out


def register(app, row_to_case=None, terms=None):
    """terms(q, notes=…): a typed line as [[word forms], ...] (app.py)."""
    from flask import abort, jsonify, request, send_file

    kept = {}          # {case id: ((pages whose places are known, the database's date), marks)}

    @app.route("/api/court-marks/<int:cid>")
    def court_marks(cid):
        """The laws, sections, citations and questions to mark on the scanned pages (nkp/scweb/marks.py)."""
        from . import marks
        con = db.connect()
        row = con.execute("SELECT * FROM cases WHERE id=?", (cid,)).fetchone() if is_sc(cid) else None
        con.close()
        if row is None:
            abort(404)
        key = (marks.ready(cid), os.path.getmtime(db.DB_PATH))
        if kept.get(cid, (None,))[0] != key:
            if len(kept) > 60:
                kept.clear()
            kept[cid] = (key, marks.build(row, row_to_case))
        r = jsonify(kept[cid][1])
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.route("/api/court-words/<int:cid>/<int:n>")
    def court_words(cid, n):
        """Page n's words and where they are printed, so they can be selected on the scan."""
        from . import marks
        r = jsonify({"words": marks.words(cid, n) if is_sc(cid) else []})
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.route("/api/court-find/<int:cid>")
    def court_find(cid):
        """?q= a typed line (Nepali, romanized or English), or ?t=word|word the words the map searched: where they are on the
        scanned pages (marks.find), and what q was read as."""
        from .. import textfind
        from . import marks
        q, t = request.args.get("q", "").strip()[:120], request.args.get("t", "").strip()[:600]
        if not is_sc(cid):
            abort(404)
        notes, groups = [], []
        if t:
            groups = [[x for x in t.split("|") if len(x.strip()) > 1]]
        elif q:
            try:
                groups = terms(q, notes=notes)
            except Exception:
                groups = [[w] for w in q.split()]
        forms = textfind.make(groups)
        r = jsonify(dict(marks.find(cid, forms) if forms else {"n": 0, "pages": [], "together": True},
                         notes=[{"from": n["from"], "to": n["to"]} for n in notes],
                         forms=[w for alts in groups for w in alts][:12]))
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.route("/court-pdf/<int:cid>/<int:n>.jpg")
    def court_page(cid, n):
        p = page_image(cid, n) if is_sc(cid) else None
        if not p:
            abort(404)
        return send_file(p, mimetype="image/jpeg", max_age=86400 * 30)
