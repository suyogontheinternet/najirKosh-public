"""A reader's own highlights and margin notes in judgements (the viewer's "Highlight" and "Note"), and the My notes page.

A small database of its own (data/notes.sqlite3) that updates and re-extraction never touch. On the website each account
has its own file (hosted mode sets path_for), so notes follow the reader to any device; the local app uses the one file.

A highlight is a stretch of the judgement's text, kept as character offsets into the text as the viewer shows it
(static/reader.js counts the text of .fulltext, leaving out NajirKosh's own tags), with the words themselves (quote)
so that a highlight still lands on the right words if the page's text shifts a little. A note is a highlight with words
of the reader's own. Nothing here changes the judgement's text.
"""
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
    return con


def _row(r):
    return {k: r[k] for k in ("id", "case_id", "start", "end", "quote", "colour", "note", "created", "updated")}


def for_case(case_id):
    with _lock:
        con = _con()
        rows = [_row(r) for r in con.execute("SELECT * FROM notes WHERE case_id=? ORDER BY start", (case_id,))]
        con.close()
    return rows


def all_notes():
    with _lock:
        con = _con()
        rows = [_row(r) for r in con.execute("SELECT * FROM notes ORDER BY updated DESC")]
        con.close()
    return rows


def counts():
    """{case id: number of highlights} for every judgement with any."""
    with _lock:
        con = _con()
        out = dict(con.execute("SELECT case_id, COUNT(*) FROM notes GROUP BY case_id").fetchall())
        con.close()
    return out


def _clean(b):
    colour = b.get("colour") if b.get("colour") in COLOURS else "yellow"
    note = str(b.get("note") or "")[:MAX_NOTE]
    return colour, note


def add(case_id, b):
    try:
        start, end = int(b["start"]), int(b["end"])
    except (KeyError, TypeError, ValueError):
        return None
    quote = str(b.get("quote") or "")[:5000]
    if start < 0 or end <= start or end - start > 20000 or not quote.strip():
        return None
    colour, note = _clean(b)
    now = int(time.time())
    with _lock:
        con = _con()
        if con.execute("SELECT COUNT(*) FROM notes WHERE case_id=?", (case_id,)).fetchone()[0] >= MAX_PER_CASE:
            con.close()
            return None
        cur = con.execute("INSERT INTO notes (case_id, start, end, quote, colour, note, created, updated) VALUES (?,?,?,?,?,?,?,?)",
                          (case_id, start, end, quote, colour, note, now, now))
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
    /api/notes/case/<case id> (GET the judgement's highlights, POST a new one {start, end, quote, colour, note}),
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
