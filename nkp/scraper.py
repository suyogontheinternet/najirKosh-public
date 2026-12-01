"""Polite, resumable scraper for Nepal Kanoon Patrika (https://nkp.gov.np).

Site structure used:
  * /browse                                   -> list of BS edition years
  * /advance_search/?Submit=Yes&year=Y&month=M -> result listing (20 per page,
        paginate with &per_page=0,20,40...). Each result links /full_detail/<id>
  * same search + &mudda_type=1..7 / &faisala_type=N -> used to tag cases with the
        site's own case-type and outcome categories (not shown on detail pages)
  * /full_detail/<id>                         -> judgement page

Usage:
  python -m nkp.scraper --sample 200        # newest ~200 judgements (default)
  python -m nkp.scraper --years 2080 2079   # specific edition years (BS)
  python -m nkp.scraper --all               # whole archive (hours; resumable)
Re-running skips anything already fetched; Ctrl+C is safe.
"""
import argparse
import re
import sys
import time

import requests
from bs4 import BeautifulSoup

from . import db

BASE = "https://nkp.gov.np"
UA = "Mozilla/5.0 (compatible; najirKosh/0.1; personal legal research client)"
DELAY = 1.0
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

MUDDA_TYPES = {
    "1": "दुनियाबादी देवानी", "2": "सरकारबादी देवानी", "3": "दुनियावादी फौजदारी",
    "4": "सरकारवादी फौजदारी", "5": "रिट", "6": "निवेदन", "7": "विविध",
}
FAISALA_TYPES = {
    "1": "जारी", "2": "खारेज", "4": "सदर", "5": "उल्टी", "6": "बदर", "7": "१८८ को राय बदर",
    "8": "केही उल्टी", "9": "अन्य", "10": "विविध",
    "11": "भविश्यमा सरकारी जिम्मेवारीको पद नदिन लेखी पठाउने", "12": "सुरू सदर",
    "13": "पुनरावेदन अदालतमा फिर्ता", "14": "सुरू जिल्ला अदालतमा फिर्ता",
    "15": "निर्देशन जारी", "16": "सुरू कार्यालयमा पठाउने", "17": "रूलिङ कायम",
    "18": "डिभिजन वेञ्चमा पेस गर्नु",
}

_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept-Language": "ne,en;q=0.8"})
_last = [0.0]


def get(url, params=None, allow_redirects=True):
    """GET with ~1s spacing between requests and retry/backoff."""
    for attempt in range(5):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = _session.get(url, params=params, timeout=60, allow_redirects=allow_redirects)
            if r.status_code >= 500 or r.status_code == 429:
                raise requests.HTTPError("HTTP %s" % r.status_code)
            r.encoding = "utf-8"
            return r
        except (requests.RequestException, requests.HTTPError) as e:
            back = 5 * (2 ** attempt)
            print("  ! %s (%s); retry in %ss" % (url, e, back), file=sys.stderr)
            time.sleep(back)
    raise RuntimeError("giving up on %s" % url)


def to_int(s):
    s = (s or "").translate(DIGITS)
    m = re.search(r"\d+", s)
    return int(m.group()) if m else None


# ---------------------------------------------------------------- listings
def list_years():
    r = get(BASE + "/browse")
    years = sorted({int(y) for y in re.findall(r"browse_monthly/\?Submit=Yes&(?:amp;)?year=(\d{4})", r.text)},
                   reverse=True)
    return [y for y in years if y != 1111] + ([1111] if 1111 in years else [])


def search_pages(params):
    """Yield parsed result articles across all pages of an advance_search query."""
    offset = 0
    total = None
    while True:
        p = dict(params, Submit="Yes")
        if offset:
            p["per_page"] = offset
        r = get(BASE + "/advance_search/", params=p)
        soup = BeautifulSoup(r.text, "html.parser")
        if total is None:
            h2 = soup.find("h2", string=re.compile("खोजी नतिजा"))
            total = to_int(h2.get_text()) if h2 else 0
        arts = soup.select("div.main-listing article")
        if not arts:
            break
        for a in arts:
            link = a.select_one("h3.post-title a[href*=full_detail]")
            if not link:
                continue
            cid = int(re.search(r"full_detail/(\d+)", link["href"]).group(1))
            spans = a.select("div.type-details span")
            date = bench = None
            for s in spans:
                t = s.get_text(" ", strip=True)
                if "फैसला मिति" in t:
                    date = t.split(":", 1)[-1].strip()
                elif s.find("a") and not bench:
                    bench = s.get_text(strip=True)
            yield {"id": cid, "title": link.get_text(strip=True), "date": date, "bench": bench}
        offset += 20
        if total is not None and offset >= total:
            break


def list_month(con, year, month):
    key = "list:%d:%d" % (year, month)
    if con.execute("SELECT 1 FROM progress WHERE key=?", (key,)).fetchone():
        return con.execute("SELECT id FROM listing WHERE nkp_year=? AND nkp_month=? ORDER BY id DESC",
                           (year, month)).fetchall()
    rows = list(search_pages({"year": year, "month": month}))
    for x in rows:
        con.execute("INSERT OR REPLACE INTO listing(id,nkp_year,nkp_month,title,decision_date_bs,bench_tag)"
                    " VALUES (?,?,?,?,?,?)", (x["id"], year, month, x["title"], x["date"], x["bench"]))
    con.execute("INSERT OR REPLACE INTO progress(key) VALUES (?)", (key,))
    con.commit()
    print("  listed %d-%02d: %d judgements" % (year, month, len(rows)))
    return rows


def tag_year(con, year):
    """Record the site's own case type and outcome category for every case in a year."""
    for kind, table in (("mudda_type", MUDDA_TYPES), ("faisala_type", FAISALA_TYPES)):
        for code, label in table.items():
            key = "tag:%d:%s:%s" % (year, kind, code)
            if con.execute("SELECT 1 FROM progress WHERE key=?", (key,)).fetchone():
                continue
            n = 0
            for x in search_pages({"year": year, kind: code}):
                con.execute("INSERT OR REPLACE INTO site_tags(id,kind,value) VALUES (?,?,?)", (x["id"], kind, label))
                n += 1
            con.execute("INSERT OR REPLACE INTO progress(key) VALUES (?)", (key,))
            con.commit()
            if n:
                print("  tagged %d %s=%s: %d" % (year, kind, label, n))


# ---------------------------------------------------------------- details
def fetch_detail(con, cid):
    if con.execute("SELECT 1 FROM raw WHERE id=? AND status=200", (cid,)).fetchone():
        return False
    r = get("%s/full_detail/%d" % (BASE, cid), allow_redirects=False)
    html = ""
    if r.status_code == 200:
        soup = BeautifulSoup(r.text, "html.parser")
        art = soup.select_one("article.type-post")
        html = str(art) if art else r.text
    con.execute("INSERT OR REPLACE INTO raw(id,status,html) VALUES (?,?,?)", (cid, r.status_code, db.pack(html)))
    con.commit()
    return True


def fetch_by_decision_no(con, decision_no):
    """Find a judgement by its NKP decision number (निर्णय नं), download and extract it. Returns case ids."""
    from . import extract
    ids = [x["id"] for x in search_pages({"nirnaya_number": int(decision_no)})]
    for cid in ids:
        fetch_detail(con, cid)
    got = extract.extract_ids(con, ids)
    return [o["id"] for o in got if o.get("decision_no") == int(decision_no)] or [o["id"] for o in got]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--sample", type=int, default=200, help="newest N judgements (default 200)")
    g.add_argument("--years", type=int, nargs="+", help="edition years (BS) to scrape fully")
    g.add_argument("--all", action="store_true", help="scrape the full archive")
    ap.add_argument("--no-tags", action="store_true", help="skip site case-type/outcome tagging")
    ap.add_argument("--cited-precedents", type=int, metavar="MIN",
                    help="instead of listing by year, download older precedents that downloaded cases cite at least MIN times")
    ap.add_argument("--no-extract", action="store_true", help="don't run feature extraction afterwards")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1.0)")
    a = ap.parse_args(argv)
    global DELAY
    DELAY = max(0.5, a.delay)

    con = db.connect()
    if a.cited_precedents:
        import json
        from collections import Counter
        have = {d for (d,) in con.execute("SELECT decision_no FROM cases")}
        cnt = Counter(k["decision_no"] for (x,) in con.execute("SELECT cited FROM cases") for k in json.loads(x or "[]"))
        todo = [d for d, n in cnt.most_common() if n >= a.cited_precedents and d not in have]
        print("%d cited precedents to download (cited >= %d times)" % (len(todo), a.cited_precedents))
        for k, dn in enumerate(todo, 1):
            key = "prec:%d" % dn
            if con.execute("SELECT 1 FROM progress WHERE key=?", (key,)).fetchone():
                continue
            ids = [x["id"] for x in search_pages({"nirnaya_number": dn})]
            for cid in ids:
                fetch_detail(con, cid)
            if ids:  # only remember successes, so a re-run retries the misses
                con.execute("INSERT OR REPLACE INTO progress(key) VALUES (?)", (key,))
            con.commit()
            if k % 10 == 0 or k == len(todo):
                print("  %d/%d (नि.नं. %d -> %s)" % (k, len(todo), dn, ids))
        if not a.no_extract:
            from . import extract
            extract.run(con)
        return
    years = list_years()
    print("Site lists %d edition years (%s .. %s)" % (len(years), years[0], years[-2] if len(years) > 1 else ""))
    if a.years:
        years = [y for y in years if y in set(a.years)]
    limit = None if (a.all or a.years) else a.sample

    wanted, used_years = [], []
    for y in years:
        for m in range(12, 0, -1):
            rows = list_month(con, y, m)
            wanted.extend(r["id"] for r in rows)
            if limit and len(wanted) >= limit:
                break
        used_years.append(y)
        if limit and len(wanted) >= limit:
            break
    if limit:
        wanted = wanted[:limit]
    print("%d judgements selected from years %s" % (len(wanted), used_years))

    if not a.no_tags:
        for y in used_years:
            tag_year(con, y)

    todo = [i for i in wanted if not con.execute("SELECT 1 FROM raw WHERE id=? AND status=200", (i,)).fetchone()]
    print("%d detail pages to fetch (%d already stored)" % (len(todo), len(wanted) - len(todo)))
    for k, cid in enumerate(todo, 1):
        fetch_detail(con, cid)
        if k % 10 == 0 or k == len(todo):
            print("  fetched %d/%d (id %d)" % (k, len(todo), cid))

    if not a.no_extract:
        from . import extract
        extract.run(con)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted - progress saved; re-run the same command to resume.")
