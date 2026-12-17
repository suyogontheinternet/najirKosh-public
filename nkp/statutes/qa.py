"""Checks on the section index of the official law files (data/statutes.sqlite3), run after every re-index.

Built 2026-12-08 after 25 files turned out to show the wrong text (their list of amendments had been read as
sections 1-12) and sections ran on into the next chapter. Each check catches one kind of misreading:

    no-sections      no section was found in the file
    not-from-one     the first section isn't 1 (the start of the law was missed)
    late-start       section 1 starts after the first 4 pages
    date-row         a section starts on a row that has a date at its right (an amendment list)
    heading-inside   a chapter or schedule heading lies inside a section's text
    out-of-order     a section number lower than the one before it
    duplicate        the same section number twice
    very-long        one section runs over more than 6 pages
    many-missing     fewer than half of the numbers up to the highest one were found

    python -m nkp.statutes.qa            all files -> docs/statute-checks.csv, summary printed
    python -m nkp.statutes.qa 786 430    only these files
check_docs() is also called by scrape.index_all() for the files it has just indexed.
"""
import csv
import os
import re
import sys

from . import store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "statute-checks.csv")
DEV = str.maketrans("०१२३४५६७८९", "0123456789")


def _num(label):
    m = re.match(r"(\d+)([^\d/]*)$", label or "")
    return (int(m.group(1)), m.group(2)) if m else None


def check_doc(con, d, with_pdf=True):
    """[(check, label or "", detail)] for one file (a docs row)."""
    import fitz
    from . import parse
    out = []
    rows = con.execute("SELECT label, page, y0, page_end, y_end FROM sections WHERE doc_id=? ORDER BY ord", (d["id"],)).fetchall()
    if not rows:
        return [("no-sections", "", "no section was found in the file")]
    nums = [(r, _num(r["label"])) for r in rows]
    nums = [(r, n) for r, n in nums if n]
    if not nums:
        return out
    if nums[0][1][0] != 1:
        out.append(("not-from-one", nums[0][0]["label"], "the first section found is %s" % nums[0][0]["label"]))
    one = next((r for r, n in nums if n == (1, "")), None)
    if one and one["page"] > 3:
        out.append(("late-start", "1", "section 1 starts on PDF page %d" % (one["page"] + 1)))
    seen = set()
    prev = None
    for r, n in nums:
        if r["label"] in seen:
            out.append(("duplicate", r["label"], "found twice"))
        seen.add(r["label"])
        if prev and n < prev:
            out.append(("out-of-order", r["label"], "after %d%s" % prev))
        prev = n
        if r["page_end"] - r["page"] > 6:
            out.append(("very-long", r["label"], "PDF pages %d-%d" % (r["page"] + 1, r["page_end"] + 1)))
    top = max(n[0] for _, n in nums)
    whole = {n[0] for _, n in nums}
    if top >= 10 and len(whole) < top / 2:
        out.append(("many-missing", "", "%d of the numbers 1-%d found" % (len(whole), top)))
    if not with_pdf or not d["file"]:
        return out
    path = os.path.join(store.PDF_DIR, d["file"])
    if not os.path.exists(path):
        return out
    doc = fitz.open(path)
    for pn in range(min(4, doc.page_count)):
        early = [r for r in rows if r["page"] == pn]
        if not early:
            continue
        page = doc[pn]
        dates = [ln[1] for ln in parse.page_lines(page) if ln[0] > page.rect.width * 0.5
                 and (parse.DATE_RE.search(ln[3]) or parse.PREETI_DATE.search(ln[3]))]
        for r in early:
            if any(abs(r["y0"] - y) < 9 for y in dates):
                out.append(("date-row", r["label"], "starts on a dated row on PDF page %d (an amendment list?)" % (pn + 1)))
    heads = parse.heads(doc, d["structure"])
    for r in rows:
        inside = [h for h in heads if (r["page"], r["y0"] + 3) < h < (r["page_end"], r["y_end"] - 3)]
        if inside:
            out.append(("heading-inside", r["label"], "a heading on PDF page %d is inside this section" % (inside[0][0] + 1)))
    return out


def check_docs(con, ids=None, with_pdf=True):
    """{doc id: [(check, label, detail)]} for the given files (all indexed files when ids is None)."""
    q = "SELECT * FROM docs WHERE file IS NOT NULL AND COALESCE(structure, '') NOT IN ('scanned', 'manual', 'original', 'mahal')"
    docs = con.execute(q).fetchall()
    if ids is not None:
        ids = set(ids)
        docs = [d for d in docs if d["id"] in ids]
    found = {}
    for d in docs:
        try:
            got = check_doc(con, d, with_pdf)
        except Exception as e:   # a broken file is itself worth a line
            got = [("error", "", str(e))]
        if got:
            found[d["id"]] = got
    return found


SERIOUS = {"no-sections", "date-row", "heading-inside", "late-start", "duplicate", "out-of-order", "error"}


def write(con, found, path=OUT):
    titles = {r["id"]: r["title"] for r in con.execute("SELECT id, title FROM docs")}
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["doc id", "law", "check", "serious", "section", "detail"])
        for doc_id, items in sorted(found.items()):
            for check, label, detail in items:
                w.writerow([doc_id, titles.get(doc_id, ""), check, "yes" if check in SERIOUS else "", label, detail])


def summary(found):
    from collections import Counter
    c = Counter(check for items in found.values() for check, _, _ in items)
    files = Counter(check for items in found.values() for check in {x[0] for x in items})
    return ["%-15s %5d in %d files%s" % (k, c[k], files[k], "  (serious)" if k in SERIOUS else "") for k, _ in c.most_common()]


def main(argv):
    ids = [int(a) for a in argv if a.isdigit()] or None
    con = store.connect()
    found = check_docs(con, ids)
    if ids is None:
        write(con, found)
        print("written", OUT)
    for line in summary(found):
        print(line)
    for doc_id, items in sorted(found.items()):
        if ids is not None:
            for x in items:
                print(doc_id, *x)
    serious = sum(1 for items in found.values() for x in items if x[0] in SERIOUS)
    print("serious findings:", serious)
    return 1 if serious else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
