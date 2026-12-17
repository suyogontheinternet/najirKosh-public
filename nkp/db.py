"""SQLite storage for NajirKosh."""
import os
import sqlite3
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("NKP_DB", os.path.join(ROOT, "data", "nkp.sqlite3"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS listing (
    id INTEGER PRIMARY KEY,          -- nkp.gov.np/full_detail/<id>
    nkp_year INTEGER,                -- edition year (BS) the case was listed under
    nkp_month INTEGER,               -- edition month/issue (1-12)
    title TEXT,
    decision_date_bs TEXT,
    bench_tag TEXT,
    listed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS site_tags (
    id INTEGER,
    kind TEXT,                       -- 'mudda_type' | 'faisala_type'
    value TEXT,
    PRIMARY KEY (id, kind)
);
CREATE TABLE IF NOT EXISTS raw (
    id INTEGER PRIMARY KEY,
    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
    status INTEGER,
    html BLOB                        -- zlib-compressed article HTML
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    decision_no INTEGER,             -- NKP निर्णय नं (ASCII digits)
    subject TEXT,
    nkp_volume INTEGER,              -- भाग
    nkp_year INTEGER,                -- साल
    nkp_month_name TEXT,             -- महिना
    nkp_issue INTEGER,               -- अंक
    pub_order INTEGER,               -- nkp_year*12 + issue, for recency
    decision_date_bs TEXT,
    decision_date_ad TEXT,
    views INTEGER,
    bench TEXT,                      -- Nepali as on site
    bench_en TEXT,                   -- single/joint/full/special/...
    case_numbers TEXT,               -- JSON list
    judges TEXT,                     -- JSON list
    parties TEXT,                    -- JSON list of {role, name}
    site_case_type TEXT,             -- मुद्दाको किसिम (from site search filter)
    site_outcome TEXT,               -- फैसलाको किसिम (from site search filter)
    categories TEXT,                 -- JSON list (rule-based)
    category_basis TEXT,             -- 'subject' | 'headnote' (uncertain guess) | NULL
    procedure TEXT,                  -- rule-based
    principles TEXT,                 -- JSON list of headnote paragraphs {text, paras}
    principle_tags TEXT,             -- JSON list of doctrine keywords
    acts TEXT,                       -- JSON list
    provisions TEXT,                 -- JSON list
    cited TEXT,                      -- JSON list of {year, issue, decision_no}
    institutions TEXT,               -- JSON list of {name, role, type}
    full_text TEXT,
    search_blob TEXT                 -- lowercased digits-normalised text used for search
);
CREATE TABLE IF NOT EXISTS progress (
    key TEXT PRIMARY KEY,
    done_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

# a search for a decision number or a year: without these every row is read (~5 s on the server when the table isn't in memory)
INDEXES = {"cases_decision_no": "cases(decision_no)", "cases_nkp_year": "cases(nkp_year)"}
_indexed = set()


def add_indexes(con, path):
    """Once per start, when missing. The file keeps its time: the text is the same, so the caches built from it stay good."""
    if path in _indexed:
        return
    _indexed.add(path)
    have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    missing = [n for n in INDEXES if n not in have]
    if not missing:
        return
    try:
        con.commit()
        con.execute("BEGIN IMMEDIATE")          # nobody else writes between reading the time and setting it back
        st = os.stat(path)
        for n in missing:
            con.execute("CREATE INDEX IF NOT EXISTS %s ON %s" % (n, INDEXES[n]))
        con.commit()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    except (sqlite3.OperationalError, OSError):     # being written to, or read-only: searches work without them
        con.rollback()


def connect(path=DB_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(cases)")}
    if "institutions" not in cols:  # databases made before institutions were added
        con.execute("ALTER TABLE cases ADD COLUMN institutions TEXT")
    if "category_basis" not in cols:  # 'subject' | 'headnote' (label only guessed, shown as uncertain) | NULL
        con.execute("ALTER TABLE cases ADD COLUMN category_basis TEXT")
    for col in ("record_flags", "subject_norm", "act_notes"):   # warnings, search-only aliases (nkp/flags.py),
        # act_notes: {law: {"wrote", "why", "versions"}} for a law whose year the judgement never wrote (nkp/lawfind.py)
        if col not in cols:
            con.execute("ALTER TABLE cases ADD COLUMN %s TEXT" % col)
    add_indexes(con, path)
    return con


def pack(s):
    return zlib.compress(s.encode("utf-8"))


def unpack(b):
    return zlib.decompress(b).decode("utf-8") if b else ""
