"""Where a reader got to in each judgement, so they can carry on later (the judgement viewer's "Continue reading").

A small database of its own (data/reading.sqlite3) that updates and re-extraction never touch. On the website each
account has its own file (hosted mode sets path_for), so the place follows the reader to any device they sign in on;
signed out, the viewer keeps it in the browser only. The local app and the free edition use the one file.

One row per judgement: how far down the text the reader is now (pos, 0..1), the furthest they have read (furthest),
the part of the judgement they are in (section, the outline's label) and when (updated, UTC seconds).
"""
import os
import sqlite3
import threading
import time

from . import db

PATH = os.path.join(os.path.dirname(db.DB_PATH), "reading.sqlite3")
_lock = threading.Lock()
path_for = None          # hosted mode: a function giving the signed-in account's own file (raises when signed out)
KEEP = 300               # the most judgements remembered; the oldest go first

SCHEMA = """
CREATE TABLE IF NOT EXISTS reading (
    case_id INTEGER PRIMARY KEY,
    pos REAL NOT NULL DEFAULT 0,
    furthest REAL NOT NULL DEFAULT 0,
    section TEXT DEFAULT '',
    updated INTEGER NOT NULL
);
"""


def _con():
    con = sqlite3.connect((path_for and path_for()) or PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def _row(r):
    return {"case_id": r["case_id"], "pos": r["pos"], "furthest": r["furthest"], "section": r["section"] or "",
            "updated": r["updated"]}


def _clip(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if x != x else max(0.0, min(1.0, x))


def _moves():
    """{court-website scan: the nkp.gov.np judgement that has replaced it}: a place kept on the scan (counted in pages)
    carries on in NKP's text at about the same point."""
    try:
        from .scweb import carry
        return carry.moves()
    except Exception:
        return {}


def get(case_id):
    old = [a for a, b in _moves().items() if b == case_id]
    with _lock:
        con = _con()
        r = con.execute("SELECT * FROM reading WHERE case_id=?", (case_id,)).fetchone()
        o = None if r or not old else con.execute(
            "SELECT * FROM reading WHERE case_id IN (%s) ORDER BY updated DESC" % ",".join("?" * len(old)), old).fetchone()
        con.close()
    if o:
        return dict(_row(o), case_id=case_id, from_scan=o["case_id"])
    return _row(r) if r else None


def recent(limit=20):
    with _lock:
        con = _con()
        rows = [_row(r) for r in con.execute("SELECT * FROM reading ORDER BY updated DESC LIMIT ?", (limit + 10,))]
        con.close()
    mv, out, seen = _moves(), [], set()
    for r in rows:                       # a scan NKP has since published: listed as NKP's judgement, once
        r["case_id"] = mv.get(r["case_id"], r["case_id"])
        if r["case_id"] not in seen:
            seen.add(r["case_id"])
            out.append(r)
    return out[:limit]


DONE = 0.985        # read to the end (the viewer counts the bottom of the page as the end)


def progress_map():
    """{case id: {"pct": furthest read in whole percent, "done": read to the end}} for every remembered judgement:
    the saved-cases lists show it beside each case."""
    with _lock:
        con = _con()
        rows = con.execute("SELECT case_id, furthest FROM reading").fetchall()
        con.close()
    mv, best = _moves(), {}
    for cid, far in rows:
        cid = mv.get(cid, cid)
        best[cid] = max(best.get(cid, 0), far)
    return {k: {"pct": int(round(v * 100)), "done": v >= DONE} for k, v in best.items()}


def save(case_id, pos, furthest=None, section="", updated=None):
    """Keep the newer of what is stored and what is sent (another device may have moved on since); the furthest
    point only ever grows."""
    pos = _clip(pos)
    furthest = max(pos, _clip(furthest if furthest is not None else pos))
    now = int(updated) if updated else int(time.time())
    now = min(now, int(time.time()) + 60)
    section = str(section or "")[:120]
    with _lock:
        con = _con()
        old = con.execute("SELECT * FROM reading WHERE case_id=?", (case_id,)).fetchone()
        if old and old["updated"] > now:          # stale: a later read from another device wins, but the furthest grows
            con.execute("UPDATE reading SET furthest=MAX(furthest, ?) WHERE case_id=?", (furthest, case_id))
        else:
            con.execute("INSERT INTO reading (case_id, pos, furthest, section, updated) VALUES (?, ?, ?, ?, ?) "
                        "ON CONFLICT(case_id) DO UPDATE SET pos=excluded.pos, furthest=MAX(reading.furthest, excluded.furthest), "
                        "section=excluded.section, updated=excluded.updated", (case_id, pos, furthest, section, now))
        con.execute("DELETE FROM reading WHERE case_id NOT IN (SELECT case_id FROM reading ORDER BY updated DESC LIMIT ?)", (KEEP,))
        con.commit()
        r = con.execute("SELECT * FROM reading WHERE case_id=?", (case_id,)).fetchone()
        con.close()
    return _row(r)


def forget(case_id):
    with _lock:
        con = _con()
        con.execute("DELETE FROM reading WHERE case_id=?", (case_id,))
        con.commit()
        con.close()


def register(app, describe):
    """/api/reading (the list, newest first, each with what a "Continue reading" row shows: describe(case_id) gives
    {case id: {title, ref, path}} for a list of ids), /api/reading/<case id> (GET, PUT {pos, furthest, section, updated}, DELETE)."""
    from flask import abort, jsonify, request

    def answer(x, status=200):
        resp = jsonify(x)
        resp.status_code = status
        resp.headers["Cache-Control"] = "no-store, private"
        return resp

    @app.route("/api/reading")
    def reading_list():
        if request.args.get("progress"):        # ?progress=1: how far each judgement has been read, for saved-case lists
            return answer({"progress": {str(k): v for k, v in progress_map().items()}})
        rows = recent(min(int(request.args["n"]), 100) if request.args.get("n", "").isdigit() else 20)
        info = describe([r["case_id"] for r in rows])
        return answer({"items": [dict(r, **info[r["case_id"]]) for r in rows if r["case_id"] in info]})

    @app.route("/api/reading/<int:cid>", methods=["GET", "PUT", "DELETE"])
    def reading_one(cid):
        if request.method == "GET":
            return answer({"item": get(cid)})
        if request.method == "DELETE":
            forget(cid)
            return answer({"ok": True})
        b = request.get_json(silent=True) or {}
        if "pos" not in b or cid not in describe([cid], brief=True):
            abort(400)
        return answer({"item": save(cid, b.get("pos"), b.get("furthest"), b.get("section"), b.get("updated"))})
