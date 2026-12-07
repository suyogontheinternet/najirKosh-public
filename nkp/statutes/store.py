"""data/statutes.sqlite3: the laws found on lawcommission.gov.np, the downloaded files and where each section is."""
import os
import sqlite3

from nkp.db import ROOT

DATA = os.path.join(ROOT, "data", "statutes")
PDF_DIR = os.path.join(DATA, "pdf")
IMG_DIR = os.path.join(DATA, "img")
DB_PATH = os.path.join(ROOT, "data", "statutes.sqlite3")

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (
    id INTEGER PRIMARY KEY,
    title TEXT,                 -- exactly as listed on lawcommission.gov.np
    kind TEXT,                  -- constitution | act | regulation | ordinance
    source TEXT,                -- lawcommission.gov.np
    pdf_url TEXT UNIQUE,        -- the official file
    content_url TEXT,           -- its page on the site
    category TEXT,              -- listing it was found under
    uploaded TEXT,              -- date and time the site shows for the file (BS, as written)
    first_seen TEXT,
    last_seen TEXT,
    file TEXT,                  -- local copy under data/statutes/pdf
    sha256 TEXT,
    bytes INTEGER,
    fetched_at TEXT,
    pages INTEGER,
    indexed_at TEXT,
    amend_dates TEXT,           -- JSON list of BS dates (YYYY-MM-DD) read from page 1: enactment, then amendments
    sections_found INTEGER,
    error TEXT
);
CREATE TABLE IF NOT EXISTS sections (
    doc_id INTEGER,
    label TEXT,                 -- section number with ASCII digits, e.g. '23', '3क'
    ord INTEGER,                -- order in the file
    page INTEGER, y0 REAL,      -- where the number is (0-based page, points from the top)
    page_end INTEGER, y_end REAL,  -- where the next section starts
    marks TEXT,                 -- JSON: amendment footnotes on this section, e.g. [{"year": 2075}]
    PRIMARY KEY (doc_id, ord)
);
CREATE INDEX IF NOT EXISTS sections_label ON sections (doc_id, label);
CREATE TABLE IF NOT EXISTS pages_seen (
    url TEXT PRIMARY KEY,
    fetched_at TEXT
);
"""


def connect():
    os.makedirs(PDF_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(docs)")}
    if "repealed" not in cols:   # listed under the site's खारेज कानून (repealed laws)
        con.execute("ALTER TABLE docs ADD COLUMN repealed INTEGER DEFAULT 0")
    for col, typ in (("extra", "INTEGER DEFAULT 0"),   # from another government site (nkp/statutes/extra.py)
                     ("structure", "TEXT"),            # NULL: numbered sections; 'mahal': मुलुकी ऐन; 'scanned': no text
                     ("sheet", "INTEGER DEFAULT 1"),   # 2: printed two pages to a sheet, stored split
                     ("source_label", "TEXT"), ("note", "TEXT")):
        if col not in cols:
            con.execute("ALTER TABLE docs ADD COLUMN %s %s" % (col, typ))
    if "note" not in {r[1] for r in con.execute("PRAGMA table_info(sections)")}:   # why a section's place or number is uncertain
        con.execute("ALTER TABLE sections ADD COLUMN note TEXT")
    return con
