"""Search-only aliases and warnings for known problems in the records. Nothing the judgement says is changed.

    python -m nkp.flags            dry run: report what would change, write nothing
    python -m nkp.flags --apply    write it

Writes only:
  cases.record_flags  JSON warnings shown on the case: duplicate copies, a page that repeats another case's text,
                      a decision number used by two cases, a date or volume number that cannot be right
  cases.subject_norm  the मुद्दा line in its most common spelling, for search only (cases.subject is untouched)
  cases.search_blob   gets subject_norm and nkp.gov.np's इजलास tag appended
  cases.bench_en      the broad bench family, from nkp.gov.np's इजलास tag (nkp/bench.py); from the judgement's
                      bench line only when there is no tag and it was empty (cases.bench keeps the page's spelling)
Run it again after extracting or re-labelling cases, which rebuild the search text.
"""
import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date

from . import db
from .bench import SITE_BENCH, conflict, family
from .extract import bench_label, norm

SQUASH = re.compile(r"[\W_]+")


def _same_text(a, b):
    if a == b:
        return True
    short, long_ = sorted((len(a), len(b)))
    if not long_ or short / long_ < 0.97:
        return False
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sm.quick_ratio() > 0.98 and sm.ratio() > 0.97


def _header_no(text):
    """The decision number printed at the top of the judgement, if any."""
    m = re.search(r"(?:निर्णय\s*|नि\s*\.\s*)नं\s*\.?\s*[:ः\-–]?\s*([0-9]{3,5})", norm((text or "")[:400]))
    return int(m.group(1)) if m else None


def _add(flags, cid, key, value):
    flags.setdefault(cid, {}).setdefault(key, []).append(value)


def record_flags(rows):
    flags = {}
    by_no, by_text = defaultdict(list), defaultdict(list)
    for r in rows:
        if r["decision_no"]:
            by_no[r["decision_no"]].append(r)
        t = SQUASH.sub("", r["full_text"] or "")
        if t:
            by_text[t].append(r)
    ref = lambda r: {"id": r["id"], "no": r["decision_no"]}
    copies = set()
    # the same decision stored twice: same number and (nearly) the same text
    for group in by_no.values():
        kept = []
        for r in sorted(group, key=lambda r: r["id"]):
            first = next((k for k in kept if _same_text(norm(k["full_text"]), norm(r["full_text"]))), None)
            if first is None:
                kept.append(r)
            else:
                copies.add(r["id"])
                _add(flags, r["id"], "copy_of", ref(first))
                _add(flags, first["id"], "has_copy", ref(r))
        # different decisions under one number
        if len(kept) > 1:
            for r in kept:
                for other in kept:
                    if other is not r:
                        _add(flags, r["id"], "shared_no", ref(other))
    # different numbers, identical text: nkp.gov.np serves one judgement under two numbers
    for group in by_text.values():
        group = [r for r in group if r["id"] not in copies]
        if len({r["decision_no"] for r in group}) < 2:
            continue
        head = _header_no(group[0]["full_text"])
        owner = next((r for r in group if r["decision_no"] == head), None)
        for r in group:
            for other in group:
                if other is r:
                    continue
                if owner is None:
                    _add(flags, r["id"], "text_unclear", ref(other))
                elif r is owner:
                    _add(flags, r["id"], "text_repeated_at", ref(other))
                elif other is owner:
                    _add(flags, r["id"], "text_belongs_to", ref(other))
    # dates and volume numbers that cannot be right (shown as written, marked, and left out of the year filter)
    for r in rows:
        d = norm(r["decision_date_bs"] or "")
        m = re.match(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", d)
        if d and not (m and 2000 <= int(m[1]) <= date.today().year + 57 and 1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 32):
            flags.setdefault(r["id"], {})["date"] = "impossible"
        elif m and r["nkp_year"] and int(m[1]) > r["nkp_year"]:
            flags.setdefault(r["id"], {})["date"] = "after_publication"
        if r["nkp_volume"] and r["nkp_volume"] > 100:     # the journal has had fewer than 100 volumes
            flags.setdefault(r["id"], {})["volume"] = "impossible"
        # the judgement's own bench line names another kind of bench than nkp.gov.np's इजलास tag
        if conflict(r.get("bench_tag"), r["bench"]):
            flags.setdefault(r["id"], {})["bench"] = "page_differs"
    return flags


def subject_norms(rows):
    from .tags import _loose
    strip = lambda s: re.sub(r"\s+", " ", re.sub(r"^[\s\d०-९.\-–—:।)]+|[\s।.,:\-–—]+$", "", s or "")).strip()
    key = lambda s: _loose(re.sub(r"[‐-―/]", "", s))
    groups = defaultdict(Counter)
    for r in rows:
        s = strip(r["subject"])
        if s:
            groups[key(s)][s] += 1
    best = {k: c.most_common(1)[0][0] for k, c in groups.items()}
    return {r["id"]: best.get(key(strip(r["subject"]))) if strip(r["subject"]) else None for r in rows}


def plan(con):
    cols = {r[1] for r in con.execute("PRAGMA table_info(cases)")}
    extra = [c for c in ("record_flags", "subject_norm") if c in cols]
    rows = [dict(r) for r in con.execute(
        "SELECT id, decision_no, subject, nkp_year, nkp_volume, decision_date_bs, bench, bench_en, full_text, search_blob%s, "
        "(SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag "
        "FROM cases" % "".join(", " + c for c in extra))]
    flags, subs = record_flags(rows), subject_norms(rows)
    changes = {}
    for r in rows:
        new = {}
        f = json.dumps(flags[r["id"]], ensure_ascii=False, sort_keys=True) if r["id"] in flags else None
        if f != r.get("record_flags"):
            new["record_flags"] = f
        s = subs[r["id"]]
        if s != r.get("subject_norm"):
            new["subject_norm"] = s
        blob = r["search_blob"] or ""
        add = []
        tag = r["bench_tag"] if r["bench_tag"] in SITE_BENCH else None
        if tag:
            if family(tag) != r["bench_en"]:
                new["bench_en"] = family(tag)
            if norm(tag).lower() not in blob:
                add.append(norm(tag).lower())
            if family(tag) not in blob:
                add.append(family(tag))
        elif r["bench_en"] is None and bench_label(r["bench"]):
            new["bench_en"] = bench_label(r["bench"])
            add.append(new["bench_en"])
        if s and norm(s).lower() not in blob:
            add.append(norm(s).lower())
        if add:
            new["search_blob"] = " ".join([blob] + add)
        if new:
            changes[r["id"]] = new
    return changes, flags, rows


def apply(con, changes=None):
    if changes is None:
        changes = plan(con)[0]
    with con:          # one transaction: all or nothing
        for cid, new in changes.items():
            con.execute("UPDATE cases SET %s WHERE id=?" % ", ".join(k + "=?" for k in new), list(new.values()) + [cid])
    return len(changes)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    writing = "--apply" in sys.argv
    if writing:
        con = db.connect()               # adds the two columns when missing
    else:
        import sqlite3
        con = sqlite3.connect("file:%s?mode=ro" % db.DB_PATH.replace("\\", "/"), uri=True)
        con.row_factory = sqlite3.Row
    changes, flags, rows = plan(con)
    print("%d cases would change; by field: %s" % (len(changes), dict(Counter(k for n in changes.values() for k in n))))
    print("warnings:", dict(Counter(k for f in flags.values() for k in f)))
    print("bench family changed:", dict(Counter((r["bench_en"], changes[r["id"]]["bench_en"]) for r in rows
                                                 if "bench_en" in changes.get(r["id"], {}))))
    print("bench left empty:", dict(Counter(r["bench"] for r in rows if r["bench_en"] is None and "bench_en" not in changes.get(r["id"], {}))))
    if writing:
        print("Applied to %d cases." % apply(con, changes))
    return changes, flags


if __name__ == "__main__":
    main()
