"""What the welcome page shows: the case count, when the data was last updated, the "worth exploring" cards and
the "try one of these" suggestions (made by tools/make_home_suggestions.py into data/cache/home_suggestions.json).

Everything is worked out from the case index the app already has in memory, once per database version."""
import json
import os
import sqlite3
import threading
from collections import Counter
from datetime import date

from . import db, payload

LANDMARK_BENCHES = ("full bench", "special bench", "extended full bench")
SUGGESTIONS = os.path.join(os.path.dirname(db.DB_PATH), "cache", "home_suggestions.json")
# a copy kept with the code: a server or a fresh download has no data/cache file (it is wiped with new data)
SUGGESTIONS_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "home_suggestions.json")
_cache = {"key": None, "data": None}
_lock = threading.Lock()


def _card(kind, c, cites, **extra):
    d = {"kind": kind, "id": c["id"], "dn": c.get("decision_no"), "subject": c.get("subject") or "",
         "year": (c.get("decision_date_bs") or "")[:4], "bench": c.get("bench_type") or "", "cited": cites.get(c.get("decision_no"), 0),
         "nkp": "ने.का.प. %s" % c["nkp_year"] if c.get("nkp_year") else ""}
    d.update(extra)
    return d


def _latest_issue():
    """(year, month, its case ids) of the newest NKP issue, from nkp.gov.np's own listing."""
    con = db.connect()
    r = con.execute("SELECT nkp_year, nkp_month FROM listing WHERE nkp_month BETWEEN 1 AND 12 "
                    "ORDER BY nkp_year DESC, nkp_month DESC LIMIT 1").fetchone()
    if not r:
        return None, None, []
    ids = [x[0] for x in con.execute("SELECT id FROM listing WHERE nkp_year=? AND nkp_month=?", (r[0], r[1]))]
    return r[0], r[1], ids


def _updated():
    try:
        v = db.connect().execute("SELECT MAX(fetched_at) FROM raw").fetchone()[0]
        return (v or "")[:10]
    except Exception:
        return ""


def _bs_year(day=None):
    """The Bikram Sambat year now: it turns in mid-April."""
    day = day or date.today()
    return day.year + (57 if (day.month, day.day) >= (4, 14) else 56)


def _volumes(cases):
    """The shelf of years: how many judgements each year of Nepal Kanoon Patrika holds (as on /nkp), then the years after
    the last one, up to the current year, with the decisions the Supreme Court's website already has ("court")."""
    from . import pages
    n = Counter()
    for (y, _), v in pages.index()["issues"].items():
        n[y] += len(v["ids"])
    out = [{"y": y, "n": n[y]} for y in sorted(n)]
    now = _bs_year()
    later = Counter(str(c.get("decision_date_bs") or "")[:4] for c in cases)
    for y in range(max(n, default=now) + 1, now + 1):
        if later[str(y)]:
            out.append({"y": y, "n": later[str(y)], "court": True})
    return out


def _bulletins():
    """[{"y": year, "n": summaries, "issues": issues}] of the Supreme Court Bulletin, when this machine has them."""
    from .bulletins import store
    con = store.read()
    if con is None:
        return []
    try:
        return [{"y": y, "n": n, "issues": i} for y, i, n in con.execute(
            "SELECT i.year, COUNT(DISTINCT i.number), COUNT(DISTINCT e.id) FROM entries e JOIN issues i ON i.number = e.number GROUP BY i.year ORDER BY i.year")]
    except Exception:           # half-made file: as if there were none
        return []
    finally:
        con.close()


def _count(name, sql):
    """Rows of a query on one of the other databases, [] where this machine doesn't have it (or not that table)."""
    path = os.path.join(os.path.dirname(db.DB_PATH), name)
    if not os.path.exists(path):
        return []
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    try:
        return con.execute(sql).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _sources():
    """How many laws, dictionary words and treaties came from where (the judgements and bulletins are counted elsewhere)."""
    laws = {"lawcommission.gov.np": "commission", "moljpa.gov.np": "ministry", "supremecourt.gov.np": "court",
            "supplied": "commission"}       # (copies of the Law Commission's own files that its site no longer lists)
    out = Counter()
    for source, n in _count("statutes.sqlite3", "SELECT source, COUNT(DISTINCT title) FROM docs WHERE file IS NOT NULL GROUP BY source"):
        out[laws.get(source, "other")] += n
    for (n,) in _count("statutes.sqlite3", "SELECT COUNT(DISTINCT key) FROM treaty_docs WHERE lang = 'en' AND file IS NOT NULL"):
        out["treaties"] = n
    for (n,) in _count("dictionary.sqlite3", "SELECT COUNT(*) FROM entries"):
        out["words"] = n
    return dict(out)


def build(helpers):
    cases = payload.cases_list(helpers)
    cites = Counter(k["decision_no"] for c in cases for k in c["cited"])
    have = [c for c in cases if c.get("decision_no")]
    by_cites = sorted(have, key=lambda c: (-cites.get(c["decision_no"], 0), -(c.get("pub_order") or 0)))
    cards = []
    if by_cites:
        top = by_cites[0]
        cards.append(_card("most_cited", top, cites))
    year, month, ids = _latest_issue()
    if ids:
        idset = set(ids)
        recent = [c for c in cases if c["id"] in idset]
        if recent:
            pick = max(recent, key=lambda c: (c.get("bench_en") in LANDMARK_BENCHES, len(c.get("cited") or []), c["id"]))
            month_name = recent[0].get("nkp_month_name") or ""
            cards.append(_card("new", pick, cites, count=len(recent), issue="%s %s" % (month_name, year),
                               query="ने.का.प. %s अङ्क %s" % (year, month)))
    benches = [c for c in by_cites if c.get("bench_en") in LANDMARK_BENCHES]
    if benches:
        n = sum(1 for c in cases if c.get("bench_en") in LANDMARK_BENCHES)
        cards.append(_card("bench", benches[0], cites, count=n))
    pool = [c for c in by_cites[1:60] if not any(x["id"] == c["id"] for x in cards)]
    if pool:
        week = date.today().isocalendar()[1] + 53 * date.today().year
        cards.append(_card("week", pool[week % len(pool)], cites))
    return {"count": len(cases), "court": sum(1 for c in cases if c.get("sc")), "updated": _updated(), "cards": cards, "volumes": _volumes(cases),
            "years": [min((c["nkp_year"] for c in cases if c.get("nkp_year")), default=None),
                      max((c["nkp_year"] for c in cases if c.get("nkp_year")), default=None)]}


def suggestions():
    for path in (SUGGESTIONS, SUGGESTIONS_SHIPPED):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("rows"):      # (a file from before the rows by area of law is passed over)
            return d
    return None


def data(helpers):
    key = payload._db_key()
    with _lock:
        if _cache["key"] != key or _cache["data"] is None:
            _cache["data"] = build(helpers)
            _cache["key"] = key
        out = dict(_cache["data"])
    out["suggestions"] = suggestions()
    out["bulletins"] = _bulletins()
    out["sources"] = _sources()
    return out
