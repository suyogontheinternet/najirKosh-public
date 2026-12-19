"""The laws the cases cite whose sections show "information unavailable", ranked by citations.

    python -m nkp.statutes.missing

Writes docs/statutes-unavailable.csv (every law), docs/missing-laws.md and data/statutes/missing-laws.html
(the readable list, also at /missing-laws in the app). Re-run automatically after every check of the sites
(scrape.py) and whenever a source is added, so the list stays current.
"""
import collections
import csv
import datetime
import glob
import gzip
import html
import json
import os

from nkp.db import ROOT
from . import match, store, treaties

CSV = os.path.join(ROOT, "docs", "statutes-unavailable.csv")
MD = os.path.join(ROOT, "docs", "missing-laws.md")
HTML = os.path.join(store.DATA, "missing-laws.html")
NOT_ON_SITE = ("this law isn't", "the official sites have", "lawcommission.gov.np has", "it isn't clear")


def collect():
    files = sorted(glob.glob(os.path.join(ROOT, "data", "cache", "cases.json.gz-*")), key=os.path.getmtime)
    cases = json.loads(gzip.decompress(open(files[-1], "rb").read()).decode("utf-8"))
    con = store.connect()
    cites, case_ids, reasons, shown = collections.Counter(), collections.defaultdict(set), collections.defaultdict(collections.Counter), collections.Counter()
    memo, total, found = {}, 0, 0
    for c in cases:
        for p in c.get("provisions") or []:
            act = p.split(" — ")[0]
            inf = (c.get("const_inf") or {}).get(act)
            key = (p, c.get("decision_date_bs"), inf, c.get("decision_date_ad") if "अनिश्चित" in act else None)
            if key not in memo:
                t = treaties.answer(con, p)      # a treaty (nkp/treaty.py) has its own texts
                memo[key] = {"status": "found" if t["found"] else "unavailable",
                             "reason": "" if t["found"] else t.get("problem") or "this law isn't in NajirKosh: " + t["parts"][-1]["reason"]} if t else match.resolve(con, p, c.get("decision_date_bs"), inf, with_crops=False, decided_ad=c.get("decision_date_ad"))
            r = memo[key]
            total += 1
            if r["status"] == "found":
                shown[act] += 1
                found += 1
                continue
            cites[act] += 1
            case_ids[act].add(c["id"])
            reasons[act][r["reason"]] += 1
    docs = match.docs(con)
    rows = []
    for act, n in cites.most_common():
        name, year = match.split_act(act)
        f = match.fold(name)
        succ = sorted({d["row"]["title"] for d in docs if d["f"] == f and d["year"] != year})
        main = reasons[act].most_common(1)[0][0]
        on_site = not main.startswith(NOT_ON_SITE)
        rows.append({"law": act, "law_on_site": "yes (citation didn't match a section)" if on_site else "no", "unavailable_citations": n,
                     "cases": len(case_ids[act]), "shown_citations": shown.get(act, 0), "bare_constitution": "yes" if "अनिश्चित" in act else "",
                     "on_site_under_same_name": "; ".join(succ), "main_reason": main})
    con.close()
    return rows, total, found


def write_all():
    from . import sources
    with store.connect() as con:
        sources.write(con)
    rows, total, found = collect()
    with open(CSV, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    off = [r for r in rows if r["law_on_site"] == "no"]
    on = [r for r in rows if r["law_on_site"] != "no"]
    when = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    summary = ("Sections cited in the judgements: %d. Shown with official text: %d (%d%%). Laws with no official file found: %d "
               "(%d citations). Laws NajirKosh has whose cited section didn't match: %d (%d citations)." % (
                   total, found, round(100 * found / max(total, 1)), len(off), sum(r["unavailable_citations"] for r in off),
                   len(on), sum(r["unavailable_citations"] for r in on)))
    # markdown
    md = ["# Missing laws", "", "Updated %s. %s" % (when, summary), "",
          "Ranked by how many citations show \"information unavailable\". The full list is in statutes-unavailable.csv.", "",
          "## No official file found", "", "| # | Law | Citations | Cases | Why |", "|---|---|---|---|---|"]
    for i, r in enumerate(off[:150], 1):
        md.append("| %d | %s | %d | %d | %s |" % (i, r["law"], r["unavailable_citations"], r["cases"], r["main_reason"].replace("|", "/")))
    md += ["", "## In NajirKosh, but the cited section didn't match", "", "| # | Law | Citations | Why (most common) |", "|---|---|---|---|"]
    for i, r in enumerate(on[:50], 1):
        md.append("| %d | %s | %d | %s |" % (i, r["law"], r["unavailable_citations"], r["main_reason"].replace("|", "/")))
    with open(MD, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    # the same as a page for the app
    def table(rs, cols):
        head = "".join("<th>%s</th>" % c for c, _ in cols)
        body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(f(i, r))) for _, f in cols) for i, r in enumerate(rs, 1))
        return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, body)
    cols = [("#", lambda i, r: i), ("Law", lambda i, r: r["law"]), ("Citations", lambda i, r: r["unavailable_citations"]),
            ("Cases", lambda i, r: r["cases"]), ("Why", lambda i, r: r["main_reason"])]
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Missing laws · NajirKosh</title><style>
body{font:15px/1.5 "Noto Serif Devanagari",Georgia,serif;background:#f6f1e7;color:#2b2620;max-width:1000px;margin:2rem auto;padding:0 1rem}
@media (prefers-color-scheme:dark){body{background:#1d1b18;color:#e8e0d2}th{background:#2a2723!important}td,th{border-color:#3a362f!important}}
h1{font-size:1.6rem;margin:.2rem 0}h2{font-size:1.15rem;margin-top:2rem}p{max-width:70ch}
table{border-collapse:collapse;width:100%%;font-size:14px}th,td{border-bottom:1px solid #d8cfbf;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:#efe7d8}td:nth-child(3),td:nth-child(4),td:first-child{white-space:nowrap}
</style></head><body><h1>Missing laws</h1><p>Updated %s. %s</p>
<p>Ranked by how many citations show "information unavailable". Kept up to date after every check of the official sites.</p>
<h2>No official file found</h2>%s<h2>In NajirKosh, but the cited section didn't match</h2>%s</body></html>""" % (
        html.escape(when), html.escape(summary), table(off[:300], cols), table(on[:100], cols))
    os.makedirs(store.DATA, exist_ok=True)
    with open(HTML, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(summary)
    for r in off[:30]:
        print(r["unavailable_citations"], r["cases"], r["law"])
    return rows


if __name__ == "__main__":
    write_all()
