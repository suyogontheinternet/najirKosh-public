"""In-memory word index for the full-text search, so a query does not scan ~190 M characters of
judgement text in SQLite (4-17 s at 10,500 cases). Built in the background from cases.search_blob (about
15-50 s), kept in memory, rebuilt when the database changes. Nothing is written to the database.
The finished index is also saved to data/cache (words-<version>-<db time>.pkl, ~60 MB) and loaded from
there on the next start in about a second, so the first search no longer waits for a rebuild.

Matching keeps the old meaning: a search term matches any word that contains it (करणी matches करणीको);
a term with several words must appear as that phrase, which is checked on the candidate cases only.
"""
import glob
import os
import pickle
import re
import threading
from array import array

from . import db

SPLIT = re.compile(r"[\s।॥,.;:()\[\]{}\"'‘’“”!?/\\|<>=+*&^%$#@~`_–—-]+")
_state = {"key": None, "tokens": None, "post": None, "ready": False, "building": False}
_lock = threading.Lock()


VERSION = "w1"


def _cache_path(key):
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "words-%s-%d.pkl" % (VERSION, int(key)))


def _load_cached(key):
    try:
        with open(_cache_path(key), "rb") as f:
            tokens, post = pickle.load(f)
        return tokens, post
    except Exception:
        return None


def _save_cached(key, tokens, post):
    path = _cache_path(key)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump((tokens, post), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, path)
        for old in glob.glob(os.path.join(os.path.dirname(path), "words-*.pkl")):
            if old != path:
                try:
                    os.remove(old)
                except OSError:
                    pass
    except OSError:
        pass


def _key():
    try:
        return os.path.getmtime(db.DB_PATH)
    except OSError:
        return None


def build():
    key = _key()
    with _lock:
        if _state["building"] or (_state["ready"] and _state["key"] == key):
            return
        _state["building"] = True
    try:
        got = _load_cached(key) if key is not None else None
        if got:
            with _lock:
                _state.update({"key": key, "tokens": got[0], "post": got[1], "ready": True})
            return
        con = db.connect()
        post = {}
        for r in con.execute("SELECT id, search_blob FROM cases"):
            cid = r[0]
            for t in set(SPLIT.split(r[1] or "")):
                if t:
                    a = post.get(t)
                    if a is None:
                        post[t] = a = array("I")
                    a.append(cid)
        con.close()
        tokens = sorted(post)
        with _lock:
            _state.update({"key": key, "tokens": tokens, "post": post, "ready": True})
        if key is not None and _key() == key:     # the database did not change while it was being read
            _save_cached(key, tokens, post)
    finally:
        _state["building"] = False
    if ready():
        # the spelling-tolerant search's folded word list (~2 s), made now instead of on the first search
        from . import spelling
        threading.Thread(target=spelling._folded, daemon=True).start()


def ready():
    return _state["ready"] and _state["key"] == _key()


def wait(timeout=20):
    """For a search that arrives while the index is still loading: wait for it (about a second from the disk
    cache) instead of scanning every judgement in SQLite, which takes 10-25 s on a cold start."""
    import time
    end = time.time() + timeout
    while not ready() and time.time() < end:
        if _state["building"]:
            time.sleep(0.1)
        else:
            build()
    return ready()


def _ids_for_word(w):
    """Cases with a word containing w."""
    post, out = _state["post"], set()
    if w in post and len(w) > 12:
        return set(post[w])
    for t in _state["tokens"]:
        if w in t:
            out.update(post[t])
    return out


def candidates(alt):
    """Case ids that may contain alt (exact for one word; for a phrase, cases with all its words)."""
    words = [w for w in SPLIT.split(alt) if w]
    if not words:
        return set(), False
    ids = None
    for w in sorted(words, key=len, reverse=True):
        s = _ids_for_word(w)
        ids = s if ids is None else ids & s
        if not ids:
            break
    phrase = len(words) > 1 or SPLIT.search(alt) is not None
    return ids or set(), phrase


def search(groups, con):
    """groups: [[alt, alt...], ...] (AND of ORs). Returns the matching case ids."""
    result = None
    for alts in groups:
        got = set()
        for a in alts:
            ids, phrase = candidates(a)
            if phrase and ids:
                ids = verify(con, ids, a)
            got |= ids
        result = got if result is None else result & got
        if not result:
            return set()
    return result or set()


_verified = {}     # (database version, phrase) -> (case ids checked, those containing the phrase)


def verify(con, ids, phrase):
    """The candidates that really contain the phrase. Remembered per phrase: a search checks the same phrase
    twice (is it a phrase? which cases?), and "दफा ३" has ~9,000 candidates to read (~3 s each time)."""
    ids = set(ids)
    k = (_key(), phrase)
    got = _verified.get(k)
    if got and ids <= got[0]:
        return got[1] & ids
    res = {cid for cid, blob in blobs(con, ids) if phrase in blob}
    if len(_verified) > 200:
        _verified.clear()
    _verified[k] = (ids, res)
    return res


# ---------------------------------------------------------------- compact copy of the search text
# In the main database search_blob is stored after full_text, so reading one case's search text also walks
# through its whole judgement text: ranking 1,500 matches read ~50 MB and took 2-17 s on a busy PC. The same
# texts, compressed (~80 MB instead of ~950 MB), sit in data/cache/blobs-<version>-<db time>.sqlite3. Built once
# per database version in the background; until it is ready the main database is read as before.
import sqlite3
import zlib

BLOBS_VERSION = "b1"
_blobs = {"key": None, "path": None, "building": False}


def _blobs_path(key):
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "blobs-%s-%d.sqlite3" % (BLOBS_VERSION, int(key)))


def build_blobs():
    key = _key()
    with _lock:
        if key is None or _blobs["key"] == key or _blobs["building"]:
            return
        _blobs["building"] = True
    try:
        _build_blobs(key)
    finally:
        _blobs["building"] = False


def _read_only():
    """The main database opened read-only: reading the texts never waits on (or tries to change) the schema,
    so the copy still builds while another program is writing to the database."""
    con = sqlite3.connect("file:%s?mode=ro" % db.DB_PATH.replace("\\", "/"), uri=True, timeout=60)
    return con


def _build_blobs(key):
    path = _blobs_path(key)
    if not os.path.exists(path):
        tmp = path + ".tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(tmp):
                os.remove(tmp)
            out = sqlite3.connect(tmp)
            out.execute("CREATE TABLE b (id INTEGER PRIMARY KEY, z BLOB)")
            con = _read_only()
            rows = ((cid, zlib.compress((blob or "").encode("utf-8"), 6))
                    for cid, blob in con.execute("SELECT id, search_blob FROM cases"))
            out.executemany("INSERT INTO b VALUES (?, ?)", rows)
            out.commit()
            out.close()
            con.close()
            if _key() != key:             # the database changed while it was being read
                os.remove(tmp)
                return
            os.replace(tmp, path)
        except (OSError, sqlite3.Error):
            return
        for fn in glob.glob(os.path.join(os.path.dirname(path), "blobs-*.sqlite3")):
            if fn != path:
                try:
                    os.remove(fn)
                except OSError:
                    pass
    _blobs.update({"key": key, "path": path})


def blobs(con, ids):
    """(case id, search text) for the given cases: from the compact copy when it is ready, else the database."""
    ids = list(ids)
    use = _blobs["path"] if _blobs["key"] is not None and _blobs["key"] == _key() else None
    if use is None and not _blobs["building"]:
        # the database changed since the copy was made (or it was never made): until a new one is ready (about a
        # minute, in the background) the main database is read, which takes 5-30 s per search. Before, the copy
        # was only rebuilt when the app restarted, so every search stayed that slow after the data was updated.
        threading.Thread(target=build_blobs, daemon=True).start()
    src = sqlite3.connect(use) if use else None
    try:
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            marks = ",".join("?" * len(part))
            if src is not None:
                for cid, z in src.execute("SELECT id, z FROM b WHERE id IN (%s)" % marks, part):
                    yield cid, zlib.decompress(z).decode("utf-8")
            else:
                for r in con.execute("SELECT id, search_blob FROM cases WHERE id IN (%s)" % marks, part):
                    yield r[0], r[1] or ""
    finally:
        if src is not None:
            src.close()
