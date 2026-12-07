"""The law texts, part of the free edition since 2026-12-06: the official statute text of a cited section
(nkp/statutes, shown as images of the official PDF page) and the Law Commission's कानूनी शब्दकोश (nkp/dictionary.py).

Each part appears only when its data is on this computer, so a fresh copy without the downloads shows neither:
  statutes    data/statutes.sqlite3 with downloaded files   .venv\\Scripts\\python.exe -m nkp.statutes.scrape
  dictionary  data/dictionary.sqlite3                       .venv\\Scripts\\python.exe -m nkp.dictionary_build
The routes always exist and answer "information unavailable" without the data.
"""
import os

from flask import Blueprint

from . import dictionary
from .statutes import store

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(HERE, "static")


_have = {}


def statutes_available():
    """At least one downloaded law with its sections found (an empty database, made by a stray request, isn't)."""
    try:
        mt = os.path.getmtime(store.DB_PATH)
    except OSError:
        return False
    if _have.get("mtime") != mt:
        import sqlite3
        try:
            con = sqlite3.connect("file:%s?mode=ro" % store.DB_PATH, uri=True)
            ok = con.execute("SELECT 1 FROM docs WHERE sections_found > 0 LIMIT 1").fetchone() is not None
            con.close()
        except sqlite3.Error:
            ok = False
        _have.update(mtime=mt, ok=ok)
    return _have["ok"]


def available():
    return {"statutes": statutes_available(), "dictionary": dictionary.available()}


def add_to_page(html, statutes=True, dictionary=True, locked=False):
    """The map page with the law-text scripts and styles, for the parts whose data is here.
    statutes / dictionary = False leaves a part out (the hosted site's switch, see hosted/tiers.py).
    locked: shown, but asking the visitor to create a free account instead of answering (hosted, signed out)."""
    have = available()
    names = [n for n, on in (("statutes", statutes), ("dictionary", dictionary)) if on and have[n]]
    if locked and names:
        html = html.replace("</head>", "<script>window.NAJIRKOSH_LAWS_LOCKED = true;</script>\n</head>", 1)

    def stamp(name):
        return "/static/%s?v=%d" % (name, os.path.getmtime(os.path.join(STATIC, name)))
    for n in names:
        html = html.replace("</head>", '<link rel="stylesheet" href="%s">\n</head>' % stamp(n + ".css"), 1)
    if "statutes" in names:          # app.js reads its hooks when it starts, so it loads first
        app_js = '<script defer src="/static/app.js'
        html = html.replace(app_js, '<script defer src="%s"></script>\n%s' % (stamp("statutes.js"), app_js), 1)
    if "dictionary" in names:        # the dictionary works on its own (any selected text), after the app
        html = html.replace("</body>", '<script defer src="%s"></script>\n</body>' % stamp("dictionary.js"), 1)
    return html


def register(app):
    from .statutes import routes
    bp = Blueprint("laws", __name__)
    routes.register(bp)
    dictionary.register(bp)
    app.register_blueprint(bp)


def start():
    """When the app starts: re-check lawcommission.gov.np for new or amended laws at most once a month, in its own
    process. Only where the laws were downloaded before; the first download (about 640 MB) is started by hand."""
    if not statutes_available():
        return
    from .statutes import scrape
    scrape.maybe_start_monthly()
