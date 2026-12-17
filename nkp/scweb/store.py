"""data/scweb.sqlite3: one row per document listed on supremecourt.gov.np."""
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, "data", "scweb")
PDF_DIR = os.path.join(DIR, "pdf")
DB = os.environ.get("SCWEB_DB", os.path.join(ROOT, "data", "scweb.sqlite3"))      # the other name: for tests

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (
    id INTEGER PRIMARY KEY,
    url TEXT UNIQUE,
    kind TEXT,                -- 'faisala' (one judgement) | 'issue' (a whole NKP issue)
    listed_on TEXT,           -- the page the link was found on
    pos INTEGER,              -- its place on that page
    title TEXT,               -- the link's text exactly as the court wrote it
    case_numbers TEXT,        -- JSON list, digits in ASCII ("079-CR-0096"), read from the title
    decision_date_bs TEXT,    -- "2082-11-19", read from the title; NULL when the title has none
    match TEXT,               -- 'have' | 'new' | 'unclear' | NULL for issues
    match_ids TEXT,           -- JSON list of cases.id in nkp.sqlite3
    match_note TEXT,
    status TEXT,              -- NULL | 'ok' | 'error: ...'
    file TEXT, bytes INTEGER, sha256 TEXT, pages INTEGER,
    first_seen TEXT DEFAULT CURRENT_TIMESTAMP, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS ocr (
    doc_id INTEGER, page INTEGER, engine TEXT, text TEXT, conf REAL, seconds REAL,
    PRIMARY KEY (doc_id, page)
);
"""


def connect():
    os.makedirs(PDF_DIR, exist_ok=True)
    con = sqlite3.connect(DB, timeout=60)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
