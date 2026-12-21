"""A reader's own highlights and margin notes in judgements (the viewer's "Highlight" and "Note"), and the My notes page.

A small database of its own (data/notes.sqlite3) that updates and re-extraction never touch. On the website each account
has its own file (hosted mode sets path_for), so notes follow the reader to any device; the local app uses the one file.

A highlight is a stretch of the judgement's text, kept as character offsets into the text as the viewer shows it
(static/reader.js counts the text of .fulltext, leaving out NajirKosh's own tags), with the words themselves (quote)
so that a highlight still lands on the right words if the page's text shifts a little. A note is a highlight with words
of the reader's own.

On a scanned judgement (static/pdfnotes.js) a highlight is kept as boxes on a page instead: page (from 1) and rects, a JSON
list of [left, top, width, height] in % of the page; one box with no width is a pin, a note on a spot. start then only
says where it stands in the judgement, for sorting. Nothing here changes the judgement's text.
"""
import json
import os
import sqlite3
import threading
import time

from . import db

PATH = os.path.join(os.path.dirname(db.DB_PATH), "notes.sqlite3")
_lock = threading.Lock()
path_for = None           # hosted mode: the signed-in account's own file (raises when signed out)
COLOURS = ("yellow", "green", "blue", "pink")
MAX_PER_CASE = 500
MAX_NOTE = 4000

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL,
    start INTEGER NOT NULL,
    end INTEGER NOT NULL,
    quote TEXT NOT NULL,
    colour TEXT NOT NULL DEFAULT 'yellow',
    note TEXT NOT NULL DEFAULT '',
    created INTEGER NOT NULL,
    updated INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS notes_case ON notes(case_id);
"""


def _con():
    con = sqlite3.connect((path_for and path_for()) or PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if "page" not in {r[1] for r in con.execute("PRAGMA table_info(notes)")}:      # a file from before notes on scanned pages
        con.execute("ALTER TABLE notes ADD COLUMN page INTEGER")
        con.execute("ALTER TABLE notes ADD COLUMN rects TEXT")
        con.commit()
    return con


def _row(r):
    out = {k: r[k] for k in ("id", "case_id", "start", "end", "quote", "colour", "note", "created", "updated")}
    if r["page"]:
        out.update(page=r["page"], rects=json.loads(r["rects"] or "[]"))
    return out


def _moved():
    """{scanned judgement: the nkp.gov.np one that has since replaced it}: its notes go along (nkp/scweb/carry.py
    places them in the new text where it can; static/reader.js lists the rest as not placed)."""
    try:
        from .scweb import carry
        return carry.moves()
    except Exception:
        return {}


def for_case(case_id):
    """The judgement's highlights and notes; with those made on the court's scan of it before nkp.gov.np published it
    (from_scan: the scan's id), each placed again in NKP's text where it can be (nkp/scweb/carry.py: anchor, or
    unplaced, which the viewer lists as kept but not placed). None is ever dropped."""
    old = [a for a, b in _moved().items() if b == case_id]
    ids = [case_id] + old
    with _lock:
        con = _con()
        rows = [_row(r) for r in con.execute("SELECT * FROM notes WHERE case_id IN (%s) ORDER BY start" % ",".join("?" * len(ids)), ids)]
        con.close()
    if old:
        for r in rows:
            if r["case_id"] != case_id:
                r["from_scan"] = r["case_id"]
        try:
            from .scweb import carry
            carry.place(rows, case_id)
        except Exception:                   # placing is a help: without it they are listed, never lost
            for r in rows:
                if r.get("from_scan"):
                    r.setdefault("unplaced", True)
    return rows


def all_notes():
    with _lock:
        con = _con()
        rows = [_row(r) for r in con.execute("SELECT * FROM notes ORDER BY updated DESC")]
        con.close()
    moved = _moved()
    for r in rows:
        if r["case_id"] in moved:
            r["from_scan"], r["case_id"] = r["case_id"], moved[r["case_id"]]
    return rows


def counts():
    """{case id: number of highlights} for every judgement with any."""
    with _lock:
        con = _con()
        rows = con.execute("SELECT case_id, COUNT(*) FROM notes GROUP BY case_id").fetchall()
        con.close()
    moved, out = _moved(), {}
    for cid, n in rows:
        cid = moved.get(cid, cid)
        out[cid] = out.get(cid, 0) + n
    return out


def _clean(b):
    colour = b.get("colour") if b.get("colour") in COLOURS else "yellow"
    note = str(b.get("note") or "")[:MAX_NOTE]
    return colour, note


def _spot(b):
    """(page, boxes) of a highlight or pin on a scanned page, checked; None when it makes no sense."""
    try:
        page = int(b["page"])
        rects = [[round(float(v), 2) for v in r] for r in b["rects"]]
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not 1 <= page <= 5000 or not 1 <= len(rects) <= 120 or any(len(r) != 4 or not all(0 <= v <= 100 for v in r) for r in rects):
        return None
    return page, rects


def add(case_id, b):
    page = rects = None
    quote = str(b.get("quote") or "")[:5000]
    colour, note = _clean(b)
    if "page" in b:
        spot = _spot(b)
        if not spot or not (quote.strip() or note.strip()):
            return None
        page, rects = spot
        start = page * 100000 + int(rects[0][1] * 100)
        end = start + 1
    else:
        try:
            start, end = int(b["start"]), int(b["end"])
        except (KeyError, TypeError, ValueError):
            return None
        if start < 0 or end <= start or end - start > 20000 or not quote.strip():
            return None
    now = int(time.time())
    with _lock:
        con = _con()
        if con.execute("SELECT COUNT(*) FROM notes WHERE case_id=?", (case_id,)).fetchone()[0] >= MAX_PER_CASE:
            con.close()
            return None
        cur = con.execute("INSERT INTO notes (case_id, start, end, quote, colour, note, created, updated, page, rects) VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (case_id, start, end, quote, colour, note, now, now, page, json.dumps(rects) if rects else None))
        con.commit()
        r = con.execute("SELECT * FROM notes WHERE id=?", (cur.lastrowid,)).fetchone()
        con.close()
    return _row(r)


def update(note_id, b):
    with _lock:
        con = _con()
        old = con.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        if not old:
            con.close()
            return None
        colour = b.get("colour") if b.get("colour") in COLOURS else old["colour"]
        note = str(b["note"])[:MAX_NOTE] if "note" in b else old["note"]
        con.execute("UPDATE notes SET colour=?, note=?, updated=? WHERE id=?", (colour, note, int(time.time()), note_id))
        con.commit()
        r = con.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        con.close()
    return _row(r)


def remove(note_id):
    with _lock:
        con = _con()
        con.execute("DELETE FROM notes WHERE id=?", (note_id,))
        con.commit()
        con.close()


def register(app, describe):
    """/api/notes (every note, newest first, each with its judgement's title, reference and link: the My notes page),
    /api/notes/case/<case id> (GET the judgement's highlights, POST a new one {start, end, quote, colour, note}, or on a
    scanned page {page, rects, quote, colour, note}),
    /api/notes/<note id> (PUT {colour, note}, DELETE)."""
    from flask import abort, jsonify, request

    def answer(x, status=200):
        resp = jsonify(x)
        resp.status_code = status
        resp.headers["Cache-Control"] = "no-store, private"
        return resp

    @app.route("/api/notes")
    def notes_all():
        rows = all_notes()
        info = describe(list({r["case_id"] for r in rows}))
        return answer({"items": [dict(r, **info[r["case_id"]]) for r in rows if r["case_id"] in info]})

    @app.route("/api/notes/case/<int:cid>", methods=["GET", "POST"])
    def notes_case(cid):
        if request.method == "GET":
            return answer({"items": for_case(cid)})
        if cid not in describe([cid], brief=True):
            abort(404)
        got = add(cid, request.get_json(silent=True) or {})
        if not got:
            return answer({"ok": False, "error": "That highlight could not be kept."}, 400)
        return answer({"item": got})

    @app.route("/api/notes/<int:nid>", methods=["PUT", "DELETE"])
    def notes_one(nid):
        if request.method == "DELETE":
            remove(nid)
            return answer({"ok": True})
        got = update(nid, request.get_json(silent=True) or {})
        if not got:
            abort(404)
        return answer({"item": got})
