# -*- coding: utf-8 -*-
"""Words of the judgements found by how they sound, for searches that found nothing.

A loanword typed in Nepali letters is spelled many ways (लिविङ / लिभिङ, ब्लकमैलिङ / ब्ल्याकमेलिङ), and a romanized
word may not be in the names list that romanized search uses ("sarbhowansatta" -> सार्वभौमसत्ता). Both sides are
turned into one loose sound key (v = bh = b, au = ow = o, ai = e, no y-glide, no inner a) and the commonest word of
the judgements with that key is offered. Only used when a search found nothing (app.py rescue())."""
import re
import threading

from nkp import roman, searchindex

_lock = threading.Lock()
_idx = {"key": None, "map": None}
_CONS = "bcdfghjklmnpqrstvwxyz"


def loose(w):
    """Loose sound key of a Devanagari or romanized word."""
    s = roman.translit(w) if not roman.has_latin(w) else (w or "").lower()
    s = re.sub(r"([%s])y" % _CONS, r"\1", s)            # ब्ल्याक / ब्लक, बल्यक
    s = s.replace("au", "o").replace("ow", "o").replace("ai", "e").replace("ei", "e")
    return re.sub(r"m(?=[^aeiou])", "n", roman.phon(s).replace(" ", ""))     # सार्वभौमसत्ता / sarbhowansatta


def _path(key):
    import os
    from nkp import db
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "sound-s1-%d.pkl" % int(key))


def _load(key):
    import pickle
    try:
        with open(_path(key), "rb") as f:
            m = pickle.load(f)
        return m if isinstance(m, dict) else None
    except Exception:
        return None


def _save(key, m):
    import glob
    import os
    import pickle
    path = _path(key)
    try:
        with open(path + ".tmp", "wb") as f:
            pickle.dump(m, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(path + ".tmp", path)
        for old in glob.glob(os.path.join(os.path.dirname(path), "sound-*.pkl")):
            if old != path:
                os.remove(old)
    except OSError:
        pass


def _index():
    """Kept on disk per database version (2026-12-12): building it takes ~15 s of the CPU, and at start-up that
    slowed the first search down by as much."""
    st = searchindex._state
    with _lock:
        if (_idx["key"] != st.get("key") or _idx["map"] is None) and st.get("key") is not None:
            m = _load(st["key"])
            if m is not None:
                _idx.update({"key": st.get("key"), "map": m})
        if _idx["key"] != st.get("key") or _idx["map"] is None:
            best = {}
            for t, ids in st["post"].items():
                n = len(ids)
                if len(t) < 3 or roman.has_latin(t) or not re.search(r"[क-ह]", t):
                    continue
                k = loose(t)
                if len(k) < 3:
                    continue
                if k not in best or n > best[k][1]:
                    best[k] = (t, n)
            _idx.update({"key": st.get("key"), "map": best})
            if st.get("key") is not None:
                _save(st["key"], best)
    return _idx["map"]


def warm():
    """Build the index in the background once the word index is loaded (~a few seconds)."""
    def run():
        if searchindex.wait(120):
            try:
                _index()
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def word(w):
    """(the judgements' word that sounds like w, judgements with it) or None."""
    if not searchindex.ready():
        return None
    k = loose(w)
    if len(k) < 4 or "." in w:
        return None             # too short to tell words apart, or initials (भी.एस.)
    hit = _index().get(k)
    if hit and hit[0] != w and (hit[1] >= 3 or len(k) >= 6):
        return hit              # (a word in only one or two judgements only when it is long: no stray typos)
    return None
