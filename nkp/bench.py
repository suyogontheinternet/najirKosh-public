"""Bench types (इजलास) exactly as nkp.gov.np names them.

nkp.gov.np's advanced search has an इजलास filter with 11 bench types, and every judgement in its listings carries
one of them (stored word for word as listing.bench_tag). That tag is the bench type; the app reads it from there.
cases.bench keeps the bench line as printed in the judgement itself (often in another spelling or an older name).
cases.bench_en is only a broad family (single / joint / full / special / extended full), used for ranking.

    python -m nkp.bench            dry run: report what would change, write nothing
    python -m nkp.bench --apply    write it (bench_en, the search text and the warnings)
"""
import sys
from collections import Counter

from . import db

# the site's own wording (value order as on its search form) -> (English gloss, broad family)
SITE_BENCH = {
    "सिङ्गल बेञ्च इजलास": ("Single bench (older name)", "single bench"),
    "एक न्यायाधीशको इजलास": ("One-judge bench", "single bench"),
    "फूल बेन्च इजलास": ("Full bench (older name)", "full bench"),
    "डिभिजन वेन्च इजलास": ("Division bench", "joint bench"),
    "स्पेशल बेञ्च इजलास": ("Special bench (older name)", "special bench"),
    "तीन न्यायाधीशको इजलास": ("Three-judge bench", "full bench"),
    "एकल इजलास": ("Single bench", "single bench"),
    "संयुक्त इजलास": ("Joint bench", "joint bench"),
    "पूर्ण इजलास": ("Full bench", "full bench"),
    "विशेष इजलास": ("Special bench", "special bench"),
    "वृहद पूर्ण इजलास": ("Extended full bench", "extended full bench"),
}


def family(tag):
    return SITE_BENCH[tag][1] if tag in SITE_BENCH else None


def display(tag):
    """'संयुक्त इजलास / Joint bench': the site's words, then an English gloss."""
    if not tag:
        return None
    return "%s / %s" % (tag, SITE_BENCH[tag][0]) if tag in SITE_BENCH else tag


def tags(con):
    """{case id: nkp.gov.np's bench tag} - the listing table is small, so this is quick."""
    return {r[0]: r[1] for r in con.execute("SELECT id, bench_tag FROM listing") if r[1] in SITE_BENCH}


def conflict(tag, bench):
    """True when the judgement's own bench line names a different kind of bench than nkp.gov.np's tag."""
    from .extract import bench_label
    if (bench or "").lstrip().startswith("("):     # a note such as "(रूलिङ्ग बाझिएकोले डिभिजन बेञ्च ऊपर)", not the bench
        return False
    page = bench_label(bench)
    return bool(tag in SITE_BENCH and page and page != family(tag))


def main():
    """Report the bench types; with --apply, write bench_en, the search text and the warnings (via nkp/flags.py)."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    from . import flags
    con = db.connect()
    changes, _, rows = flags.plan(con)
    print("bench types (nkp.gov.np's tag):")
    for t, n in Counter(r["bench_tag"] for r in rows).most_common():
        print("   %5d  %s" % (n, display(t) if t else "(no tag)"))
    moved = Counter((r["bench_en"], changes[r["id"]]["bench_en"]) for r in rows if "bench_en" in changes.get(r["id"], {}))
    print("broad family changed:", dict(moved))
    print("search text gains the tag on %d cases" % sum("search_blob" in n for n in changes.values()))
    bad = [r for r in rows if conflict(r["bench_tag"], r["bench"])]
    print("%d cases whose own bench line names another kind of bench (marked uncertain):" % len(bad))
    for r in bad:
        print("   page %s: tag %s | judgement says %s" % (r["id"], r["bench_tag"], r["bench"]))
    if "--apply" in sys.argv:
        print("Applied to %d cases." % flags.apply(con, changes))


if __name__ == "__main__":
    main()
