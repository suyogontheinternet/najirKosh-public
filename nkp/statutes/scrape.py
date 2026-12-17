"""Find every law on lawcommission.gov.np and download its official PDF.

    python -m nkp.statutes.scrape            list, download what's new, then index the files
    python -m nkp.statutes.scrape --index    only (re)index downloaded files
    python -m nkp.statutes.scrape --extra    only add the laws found on other government sites (extra.py)
    python -m nkp.statutes.scrape --moljpa   only add the Ministry of Law's copies of laws lawcommission.gov.np lacks

It is slow on purpose (one request at a time, a pause between them), resumable (files already downloaded are
skipped) and safe to run again: a file the site replaces gets a new row, so older versions are kept.
Runs on its own, outside the app; the app starts it at most once a month (see maybe_start_monthly).
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from html import unescape
from urllib.parse import unquote, urljoin

import requests

from . import store

SITE = "https://lawcommission.gov.np"
SOURCE = "lawcommission.gov.np"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NajirKosh-statutes"}
PAUSE = 1.5
LOCK = os.path.join(store.DATA, "scrape.lock")
LOG = os.path.join(store.DATA, "scrape.log")

# listings that hold laws, with what kind of law they list; the 17+ volume pages are read from the two indexes
FIXED = [("/category/1807/", "constitution", "संविधान"), ("/category/1809/", "ordinance", "अध्यादेश"),
         ("/category/1811/", "regulation", "नियमावली"), ("/category/2163/", "act", "हालसालैका ऐन"),
         ("/category/2166/", "act", "खण्ड बाहेकका ऐन"), ("/category/1757/", "act", "ऐन"),
         ("/category/repealed-law/", "repealed", "खारेज भएका कानून")]


def kind_of_title(t):
    """For the repealed-laws listing, which holds every kind."""
    if "संविधान" in t or "शासन विधान" in t:
        return "constitution"
    if "अध्यादेश" in t:
        return "ordinance"
    if "नियमावली" in t or "नियमहरु" in t or "नियमहरू" in t:
        return "regulation"
    return "act"
VOLUME_INDEXES = [("/pages/list-volume-act", "act"), ("/pages/list-volume-regulation/", "regulation")]

S = requests.Session()
S.headers.update(UA)


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(*a):
    line = "%s %s" % (now(), " ".join(str(x) for x in a))
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get(url, binary=False, tries=4):
    for i in range(tries):
        try:
            r = S.get(url, timeout=120)
            if r.status_code == 200:
                time.sleep(PAUSE)
                return r.content if binary else r.text
            if r.status_code == 404:
                return None
            log("HTTP", r.status_code, url)
        except Exception as e:  # any network trouble: wait and try again
            log("network:", type(e).__name__, url)
        time.sleep(PAUSE * (3 ** i))
    return None


def text_of(h):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def volume_listings():
    out = []
    for path, kind in VOLUME_INDEXES:
        t = get(SITE + path) or ""
        main = t[t.find("सूचनाको हक"):] if "सूचनाको हक" in t else t
        for href, label in re.findall(r'<a[^>]+href="([^"]*/category/[^"]+)"[^>]*>(.*?)</a>', main, re.S):
            href = href.strip()
            if not re.search(r"/category/(\d{4}|volume-[^/]+)/?$", href):
                continue
            if re.search(r"/category/(1757|1806|1807|1809|1811|1812|1817|1818|1845|2003|2163|2166)/?$", href):
                continue   # the site's menu, not a volume
            out.append((urljoin(SITE, href), kind, "खण्ड: " + text_of(label)))
    seen, res = set(), []
    for u, k, l in out:
        if u.rstrip("/") not in seen:
            seen.add(u.rstrip("/"))
            res.append((u, k, l))
    return res


def rows_of(html):
    """(title, uploaded, pdf_url, content_url) for each row of a listing table."""
    out = []
    for tr in re.findall(r"<tr.*?</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        pdf = re.search(r'href="\s*(https?://[^"]+?\.pdf)\s*"', tr, re.I)
        if len(tds) < 3 or not pdf:
            continue
        content = re.search(r'href="\s*(/content/[^"]+?)\s*"', tr)
        out.append((text_of(tds[1]), text_of(tds[2]), pdf.group(1), urljoin(SITE, content.group(1)) if content else None))
    return out


def crawl_listing(con, url, kind, label):
    n, page, seen_pdfs = 0, 1, set()
    while page < 60:
        html = get(url + ("?page=%d" % page if page > 1 else ""))
        if not html:
            break
        rows = [r for r in rows_of(html) if r[2] not in seen_pdfs]
        if not rows:
            break
        for title, uploaded, pdf, content in rows:
            seen_pdfs.add(pdf)
            repealed = kind == "repealed"
            k = kind_of_title(title) if repealed else kind
            cur = con.execute("SELECT id, kind FROM docs WHERE pdf_url=?", (pdf,)).fetchone()
            if cur:
                # a volume page is more specific than the general "ऐन" listing
                con.execute("UPDATE docs SET last_seen=?, title=?, uploaded=?, repealed=MAX(repealed, ?) WHERE id=?",
                            (now(), title, uploaded, int(repealed), cur["id"]))
            else:
                con.execute("INSERT INTO docs (title, kind, source, pdf_url, content_url, category, uploaded, first_seen, last_seen, repealed)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?)", (title, k, SOURCE, pdf, content, label, uploaded, now(), now(), int(repealed)))
                n += 1
        con.commit()
        pages = [int(x) for x in re.findall(r"\?page=(\d+)", html)]
        if not pages or page >= max(pages):
            break
        page += 1
    log("listing", label, "->", len(seen_pdfs), "files,", n, "new")


def list_all(con):
    lists = volume_listings() + [(SITE + p, k, l) for p, k, l in FIXED]
    log("listings to read:", len(lists))
    for url, kind, label in lists:
        crawl_listing(con, url, kind, label)
    crawl_moljpa(con)


# The Ministry of Law (moljpa.gov.np) keeps the laws in force too. Its copies are used only for a law that
# lawcommission.gov.np doesn't have, and are always labelled with their own source.
MOLJPA = "https://www.moljpa.gov.np"
MOLJPA_SOURCE = "moljpa.gov.np"
MOLJPA_LISTS = [("/prevailing-laws?categoryId=%d&take=5000" % c, 0) for c in (14, 1, 3, 2, 4)] +                [("/prevailing-laws/dismissed?categoryId=%d&take=5000" % c, 1) for c in (14, 1, 3, 2, 4)]
LAW_WORDS = ("ऐन", "नियमावली", "नियमहरु", "नियमहरू", "अध्यादेश", "संविधान", "संहिता")


def moljpa_rows(html):
    """(title, pdf_url) for each law card; the cards hold a title, the year, a PDF and a Word file."""
    out = []
    for card in html.split('class="notice__card"')[1:]:
        t = re.search(r'<h3[^>]*>([^<]+)</h3>', card)
        pdf = re.search(r"window\.open\('([^']+?\.pdf)'\)", card, re.I)
        if t and pdf:
            out.append((text_of(t.group(1)), pdf.group(1).strip()))
    return out


def crawl_moljpa(con):
    from .match import fold, norm
    have = {fold(norm(r["title"])) for r in con.execute("SELECT title FROM docs WHERE source=?", (SOURCE,))}
    n = seen = 0
    for path, repealed in MOLJPA_LISTS:
        for title, pdf in moljpa_rows(get(MOLJPA + path) or ""):
            if not any(w in title for w in LAW_WORDS) or fold(norm(title)) in have:
                continue   # a procedure or directive, or a law lawcommission.gov.np already has
            seen += 1
            cur = con.execute("SELECT id FROM docs WHERE pdf_url=?", (pdf,)).fetchone()
            if cur:
                con.execute("UPDATE docs SET last_seen=?, title=? WHERE id=?", (now(), title, cur["id"]))
            else:
                con.execute("INSERT INTO docs (title, kind, source, pdf_url, content_url, category, uploaded, first_seen, last_seen, repealed)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?)", (title, kind_of_title(title), MOLJPA_SOURCE, pdf, MOLJPA + path.split("?")[0],
                                                              "मौजुदा कानून" if not repealed else "खारेज कानून", None, now(), now(), repealed))
                n += 1
        con.commit()
    log("listing moljpa.gov.np ->", seen, "laws not on lawcommission.gov.np,", n, "new")


def safe_name(doc_id, url):
    base = unquote(url.rsplit("/", 1)[-1])
    base = re.sub(r'[\\/:*?"<>|\s]+', "_", base)[-80:]
    return "%05d_%s" % (doc_id, base if base.lower().endswith(".pdf") else base + ".pdf")


def download_all(con):
    todo = con.execute("SELECT id, pdf_url, title FROM docs WHERE file IS NULL AND NOT extra ORDER BY id").fetchall()
    log("files to download:", len(todo))
    for i, d in enumerate(todo, 1):
        data = get(d["pdf_url"], binary=True)
        if not data or not data.startswith(b"%PDF"):
            con.execute("UPDATE docs SET error=? WHERE id=?", ("download failed or not a PDF", d["id"]))
            con.commit()
            log("FAILED", d["id"], d["title"])
            continue
        name = safe_name(d["id"], d["pdf_url"])
        with open(os.path.join(store.PDF_DIR, name), "wb") as f:
            f.write(data)
        con.execute("UPDATE docs SET file=?, sha256=?, bytes=?, fetched_at=?, error=NULL WHERE id=?",
                    (name, hashlib.sha256(data).hexdigest(), len(data), now(), d["id"]))
        con.commit()
        if i % 20 == 0 or i == len(todo):
            log("downloaded %d/%d" % (i, len(todo)))


def index_all(con, again=False):
    from . import parse
    q = "SELECT id, file, kind, structure FROM docs WHERE file IS NOT NULL AND COALESCE(structure, '') NOT IN ('scanned', 'manual', 'original')" + ("" if again else " AND indexed_at IS NULL")
    todo = con.execute(q).fetchall()
    log("files to index:", len(todo))
    for d in todo:
        try:
            parse.index_doc(con, d["id"], os.path.join(store.PDF_DIR, d["file"]), d["kind"], d["structure"])
        except Exception as e:  # one bad file must not stop the rest
            con.execute("UPDATE docs SET error=?, indexed_at=? WHERE id=?", ("index: %s" % e, now(), d["id"]))
        con.commit()
    log("indexing done")
    if todo:   # misreadings to look at (nkp/statutes/qa.py); the list is rewritten in full by "python -m nkp.statutes.qa"
        from . import qa
        found = qa.check_docs(con, [d["id"] for d in todo])
        serious = [(i, x) for i, xs in found.items() for x in xs if x[0] in qa.SERIOUS]
        log("section checks: %d serious finding(s) in the files just indexed%s" % (
            len(serious), "; run python -m nkp.statutes.qa for the list" if serious else ""))


def running():
    try:
        pid = int(open(LOCK).read().strip())
    except (OSError, ValueError):
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main(argv):
    os.makedirs(store.DATA, exist_ok=True)
    if running():
        print("another download is already running")
        return
    with open(LOCK, "w") as f:
        f.write(str(os.getpid()))
    try:
        con = store.connect()
        if "--extra" in argv:
            from . import extra
            extra.add_all(con, again="--again" in argv)
            from . import missing
            missing.write_all()
            return
        if "--moljpa" in argv:   # only the Ministry's listing, then download and index what's new
            crawl_moljpa(con)
            download_all(con)
            index_all(con)
            from . import missing
            missing.write_all()
            return
        if "--index" in argv:
            index_all(con, again="--again" in argv)
            return
        log("start")
        list_all(con)
        con.execute("INSERT OR REPLACE INTO pages_seen VALUES ('listing', ?)", (now(),))
        con.commit()
        download_all(con)
        index_all(con)
        from . import extra, missing
        extra.add_all(con)
        missing.write_all()   # the list of laws still unavailable, kept current after every check
        c = con.execute("SELECT COUNT(*), SUM(file IS NOT NULL), SUM(bytes) FROM docs").fetchone()
        log("finished: %d laws listed, %d downloaded, %.0f MB" % (c[0], c[1] or 0, (c[2] or 0) / 1e6))
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass


def start_detached():
    """Start the download as its own process, so it keeps going when the app or the session closes."""
    os.makedirs(store.DATA, exist_ok=True)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    subprocess.Popen([sys.executable, "-m", "nkp.statutes.scrape"], cwd=root, creationflags=flags, env=env,
                     stdout=subprocess.DEVNULL, stderr=open(os.path.join(store.DATA, "scrape.err"), "a"), close_fds=True)


def maybe_start_monthly():
    """Called when the app starts: re-check the site if the last listing is over 30 days old (or never ran)."""
    try:
        if running():
            return
        con = store.connect()
        r = con.execute("SELECT fetched_at FROM pages_seen WHERE url='listing'").fetchone()
        con.close()
        if r and (datetime.datetime.now() - datetime.datetime.fromisoformat(r[0])).days < 30:
            return
        start_detached()
    except Exception:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
