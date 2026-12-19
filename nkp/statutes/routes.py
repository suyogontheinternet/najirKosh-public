"""The app's statute endpoints (added to the law-texts blueprint in nkp/laws.py)."""
from flask import Response, abort, jsonify, request

from nkp import db
from . import match, scrape, store, treaties


def _treaty(prov):
    """A treaty's answer (nkp/statutes/treaties.py), or None for a Nepali law."""
    con = store.connect()
    try:
        return treaties.answer(con, prov)
    finally:
        con.close()


def register(bp):
    @bp.route("/api/statute/treaty/<key>/<lang>/<int:num>/<int:i>.png")
    def treaty_img(key, lang, num, i):
        con = treaties.connect()
        try:
            png = treaties.image(con, key, lang, num, i)
        finally:
            con.close()
        if not png:
            abort(404)
        return Response(png, mimetype="image/png", headers={"Cache-Control": "max-age=86400"})

    @bp.route("/api/statute")
    def statute():
        """?case=<id>&prov=<as shown>&const=i|u -> where the section is in the official file, or why it can't be shown."""
        prov = (request.args.get("prov") or "").strip()
        if not prov:
            abort(400)
        got = _treaty(prov)
        if got:
            return jsonify(got)
        decided = decided_ad = text = None
        cid = request.args.get("case", type=int)
        if cid:
            con = db.connect()
            r = con.execute("SELECT decision_date_bs, decision_date_ad, full_text FROM cases WHERE id=?", (cid,)).fetchone()
            con.close()
            decided = r[0] if r else None
            decided_ad = r[1] if r else None
            text = r[2] if r else None
        con = store.connect()
        try:
            res = match.resolve(con, prov, decided, request.args.get("const"), general=not cid, decided_ad=decided_ad,
                                guess=request.args.get("guess"), text=text)
        finally:
            con.close()
        res["decided_bs"] = decided
        res["downloading"] = scrape.running()
        return jsonify(res)

    @bp.route("/api/statute/preamble")
    def statute_preamble():
        """?act=<as shown> -> where the act's प्रस्तावना is in the official file, or why it can't be shown."""
        act = (request.args.get("act") or "").strip()
        if not act:
            abort(400)
        got = _treaty(act)
        if got:
            return jsonify(got)
        con = store.connect()
        try:
            res = match.preamble(con, act)
        finally:
            con.close()
        res["downloading"] = scrape.running()
        return jsonify(res)

    @bp.route("/api/statute/has")
    def statute_has():
        """?act=<as shown> -> {"found": true} when NajirKosh has a readable official file of the act (no text): for the
        hint under a search, which signed-out visitors on the hosted site see too."""
        act = (request.args.get("act") or "").strip()[:300]
        if not act or "अनिश्चित" in act:
            return jsonify({"found": False})
        got = _treaty(act)
        if got:
            return jsonify({"found": got["found"], "treaty": True})
        con = store.connect()
        try:
            doc, _ = match.find_doc(con, act)
        finally:
            con.close()
        return jsonify({"found": bool(doc is not None and doc["row"]["structure"] != "scanned")})

    @bp.route("/api/statute/img/<int:doc_id>/<int:page>/<y0>/<y1>.png")
    def statute_img(doc_id, page, y0, y1):
        try:
            png = match.render(doc_id, page, float(y0), float(y1))
        except (ValueError, IndexError):
            abort(404)
        if not png:
            abort(404)
        return Response(png, mimetype="image/png", headers={"Cache-Control": "max-age=86400"})

    @bp.route("/api/statute/file/<int:doc_id>.pdf")
    def statute_file(doc_id):
        """A law's PDF that was supplied by hand (no web address to link to)."""
        import os
        from flask import send_file
        con = store.connect()
        r = con.execute("SELECT file, pdf_url FROM docs WHERE id=?", (doc_id,)).fetchone()
        con.close()
        if not r or not r["file"] or not (r["pdf_url"] or "").startswith("supplied:"):
            abort(404)
        return send_file(os.path.join(store.PDF_DIR, r["file"]), mimetype="application/pdf")

    @bp.route("/missing-laws")
    def missing_laws():
        """The readable list of laws still without an official file (written by missing.py)."""
        import os
        from . import missing
        if not os.path.exists(missing.HTML):
            abort(404)
        return Response(open(missing.HTML, encoding="utf-8").read(), mimetype="text/html", headers={"Cache-Control": "no-cache"})

    @bp.route("/api/statute/status")
    def statute_status():
        con = store.connect()
        r = con.execute("SELECT COUNT(*), SUM(file IS NOT NULL), SUM(sections_found > 0), MAX(fetched_at) FROM docs").fetchone()
        last = con.execute("SELECT fetched_at FROM pages_seen WHERE url='listing'").fetchone()
        con.close()
        return jsonify({"listed": r[0], "downloaded": r[1] or 0, "indexed": r[2] or 0, "last_listing": last[0] if last else None,
                        "running": scrape.running()})
