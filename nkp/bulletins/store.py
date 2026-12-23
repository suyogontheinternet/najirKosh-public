"""data/bulletins.sqlite3: the court's list of bulletin issues, and the summaries read from those that were imported.
Kept apart from nkp.sqlite3 on purpose: these are summaries, not judgements, so nothing that counts judgements sees them."""
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PDF_DIR = os.path.join(ROOT, "data", "bulletins", "pdf")
IMG_DIR = os.path.join(ROOT, "data", "cache", "bulletins")
DB = os.environ.get("BULLETIN_DB", os.path.join(ROOT, "data", "bulletins.sqlite3"))      # the other name: for tests

SCHEMA = """
CREATE TABLE IF NOT EXISTS issues (
    url TEXT PRIMARY KEY,
    pos INTEGER,              -- its place in the court's list
    number INTEGER,           -- पूर्णाङ्क as the court lists it (a few numbers are listed twice)
    year INTEGER, month INTEGER, volume INTEGER, issue INTEGER,       -- साल, महिना (1-12), वर्ष, अङ्क
    listed TEXT,              -- the row exactly as the court wrote it
    status TEXT,              -- NULL | 'ok' | 'error: ...'
    file TEXT, bytes INTEGER, sha256 TEXT, pages INTEGER,
    offset INTEGER,           -- PDF page = printed page + offset; NULL when the printed numbers don't settle it
    fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY,
    number INTEGER, seq INTEGER,       -- पूर्णाङ्क and the summary's place in the issue
    page INTEGER,                      -- printed page it starts on
    no INTEGER,                        -- the number printed over it; until 2080 it starts again under every bench. NULL: none
    bench TEXT,                        -- the bench heading it stands under
    judges TEXT, case_numbers TEXT, subject TEXT, parties TEXT,   -- as printed; case_numbers a JSON list, digits in ASCII
    decided TEXT,                      -- "2080-06-19"
    head TEXT, body TEXT,              -- the summary's text, decoded from the PDF (JSON list of paragraphs)
    boxes TEXT,                        -- JSON [[pdf page, x0, y0, x1, y1], ...] in % of the page: where it is printed
    doubt TEXT,                        -- why part of the reading is unsure, or NULL
    UNIQUE (number, seq)
);
"""


def connect(path=None):
    os.makedirs(PDF_DIR, exist_ok=True)
    con = sqlite3.connect(path or DB, timeout=60)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if "no" not in [r[1] for r in con.execute("PRAGMA table_info(entries)")]:
        with con:
            con.execute("ALTER TABLE entries ADD COLUMN no INTEGER")
            con.execute("UPDATE entries SET no=seq")
    return con


def read():
    """Read-only, or None when there are no bulletins on this machine."""
    if not os.path.exists(DB):
        return None
    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    return con
