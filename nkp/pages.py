"""Plain, server-made pages that search engines can read (no JavaScript needed):

  /case/<नि.नं.>          the judgement viewer: one judgement, its headnotes and its whole text as nkp.gov.np
                          publishes it, with annotations (citations linked, acts and sections marked, headnote and
                          party lines, "quoted by N later cases") that a switch turns off. /case/<नि.नं.>-<id> when
                          two judgements share a number (then /case/<नि.नं.> lists both); /case/n-<id> when the
                          number is missing. /c/<id> and /case/१०००७ redirect to the one address.
  /nkp, /nkp/<year>, /nkp/<year>/<issue>   browse every Nepal Kanoon Patrika year and issue
  /sitemap.xml, /sitemaps/*.xml, /robots.txt
  /api/viewer/me          what this visitor may open (law texts, account), read by static/viewer.js

Every page is the same for every visitor (who is signed in is filled in by viewer.js), so a page is built once and
kept on disk, gzipped, in data/cache/pages until the database or the page code changes. Statute text and dictionary
entries are never written into a page: the viewer asks for them only when a signed-in reader clicks.
"""
import gzip
import html
import json
import os
import re
import shutil
import threading
import urllib.parse

from flask import Response, abort, jsonify, redirect, request

from . import db, laterbench

goodlaw, oldlaws = laterbench.part("goodlaw"), laterbench.part("oldlaws")      # not in the free edition

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(os.path.dirname(HERE), "static")
CACHE = os.path.join(os.path.dirname(db.DB_PATH), "cache", "pages")
VIEWER_ADDONS = []     # functions giving script URLs the judgement viewer loads (an add-on package appends here)
VERSION = "1"          # raise to rebuild every kept page after a change in how pages are made

NUM = str.maketrans("0123456789", "०१२३४५६७८९")
LATIN = str.maketrans("०१२३४५६७८९", "0123456789")
E = html.escape


def ne(x):
    return str(x if x is not None else "").translate(NUM)


def _q(s):
    return urllib.parse.quote(str(s), safe="")


# ---------------------------------------------------------------- the index every page needs (small, in memory)
_idx = {"key": None}
_lock = threading.Lock()


def _db_mtime():
    try:
        return int(os.path.getmtime(db.DB_PATH))
    except OSError:
        return 0


def index():
    """{id: row}, {नि.नं.: [ids]}, {नि.नं.: [ids of later judgements citing it]}, issues. Rebuilt when the database changes."""
    key = _db_mtime()
    if _idx["key"] == key:
        return _idx
    with _lock:
        if _idx["key"] == key:
            return _idx
        con = db.connect()
        rows = con.execute("SELECT id, decision_no, nkp_year, nkp_issue, nkp_month_name, nkp_volume, decision_date_bs, "
                           "decision_date_ad, pub_order, cited, acts, provisions FROM cases").fetchall()
        con.close()
        by_id, by_dn, citers, issues, by_law = {}, {}, {}, {}, {}
        for r in rows:
            cid, dn = r[0], r[1]
            laws = set(json.loads(r[10] or "[]")) | set(json.loads(r[11] or "[]"))
            by_id[cid] = {"id": cid, "dn": dn, "year": r[2], "issue": r[3], "month": r[4], "volume": r[5],
                          "bs": r[6], "ad": r[7], "order": r[8] or 0,
                          "cites": {x.get("decision_no") for x in json.loads(r[9] or "[]") if x.get("decision_no") not in (None, dn)},
                          "laws": laws}
            for a in laws:
                by_law.setdefault(a, []).append(cid)
            if dn is not None:
                by_dn.setdefault(dn, []).append(cid)
            for ref in json.loads(r[9] or "[]"):
                d = ref.get("decision_no")
                if d is not None and d != dn:
                    lst = citers.setdefault(d, [])
                    if cid not in lst:
                        lst.append(cid)
            if r[2] and r[3]:
                iss = issues.setdefault((r[2], r[3]), {"year": r[2], "issue": r[3], "month": r[4], "volume": r[5], "ids": []})
                iss["ids"].append(cid)
        for ids in by_dn.values():
            ids.sort()
        for lst in citers.values():
            lst.sort(key=lambda i: -by_id[i]["order"])
        _idx.update({"key": key, "by_id": by_id, "by_dn": by_dn, "citers": citers, "issues": issues, "by_law": by_law})
        return _idx


def case_path(cid, ix=None):
    ix = ix or index()
    c = ix["by_id"].get(cid)
    if not c:
        return None
    dn = c["dn"]
    if dn is None:
        return "/case/n-%d" % cid
    if len(ix["by_dn"].get(dn, [])) > 1:
        return "/case/%d-%d" % (dn, cid)
    return "/case/%d" % dn


def dn_path(dn):
    """The address for a cited नि.नं. (the list page when two judgements share it); None if NajirKosh hasn't it."""
    ids = index()["by_dn"].get(dn)
    if not ids:
        return None
    return "/case/%d" % dn if len(ids) > 1 else case_path(ids[0])


def subjects(ids):
    """The subject of each judgement in nkp.gov.np's own wording (the database's when the page can't be read)."""
    from . import verbatim
    out = {}
    if not ids:
        return out
    con = db.connect()
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for cid, s in con.execute("SELECT id, subject FROM cases WHERE id IN (%s)" % ",".join("?" * len(part)), part):
            out[cid] = s
    con.close()
    try:
        for cid, pg in verbatim.pages(list(ids)):
            out[cid] = pg.title_parts()[1] or out.get(cid)
    except Exception:
        pass
    return out


# case families, as the map colours them (static/app.js CAT_FAMILY)
_FAMILY = {"land": ["Land & property"], "fam": ["Partition", "Inheritance", "Divorce"],
           "com": ["Lending & debt", "Contract", "Company & commercial"],
           "vio": ["Murder", "Attempted murder", "Rape", "Robbery", "Assault", "Looting (lutpit)", "Kidnapping", "Human trafficking",
                   "Vehicle accident", "Arms & explosives", "Coercion (karkap)", "Marriage offences", "Domestic violence"],
           "fin": ["Forgery", "Corruption", "Narcotics", "Theft", "Fraud", "Banking offence", "Money laundering", "Forest & wildlife",
                   "Defamation", "Religious defilement", "Public offence", "Cyber crime"]}
_FAM_OF = {c: f for f, cs in _FAMILY.items() for c in cs}


def _family_of(cat):
    if not cat:
        return "none"
    return _FAM_OF.get(" / ".join(cat.split(" / ")[1:]), "pub")


def related(cid, n=5):
    """"Read next": the judgements closest to this one by what they rely on: precedents both cite (bibliographic
    coupling) and acts and sections both cite, each weighted by how rare it is (a precedent cited by five judgements
    says more than one cited by five hundred; मुलुकी ऐन says little). [(id, shared precedents, shared laws)]."""
    import math
    ix = index()
    me = ix["by_id"].get(cid)
    if not me:
        return []
    score, why_c, why_l = {}, {}, {}
    for d in me["cites"]:
        others = ix["citers"].get(d) or []
        w = 3.0 / math.log2(2 + len(others))
        for o in others:
            if o != cid:
                score[o] = score.get(o, 0) + w
                why_c[o] = why_c.get(o, 0) + 1
    for a in me["laws"]:
        others = ix["by_law"].get(a) or []
        if len(others) > 1500:
            continue                  # cited by almost everything: no sign of a shared question
        w = 1.0 / math.log2(2 + len(others))
        for o in others:
            if o != cid:
                score[o] = score.get(o, 0) + w
                why_l[o] = why_l.get(o, 0) + 1
    same = set(ix["by_dn"].get(me["dn"], [])) if me["dn"] is not None else set()
    ranked = sorted((o for o in score if o not in same and (why_c.get(o, 0) >= 1 or why_l.get(o, 0) >= 3)),
                    key=lambda o: (-score[o], -ix["by_id"][o]["order"]))
    return [(o, why_c.get(o, 0), why_l.get(o, 0)) for o in ranked[:n]]


def describe_cases(ids, brief=False):
    """{id: {title, ref, path}} for the "Continue reading" lists (nkp/reading.py); brief: only whether each exists."""
    by_id = index()["by_id"]
    ids = [i for i in ids if i in by_id]
    if brief:
        return {i: {} for i in ids}
    names = subjects(ids)
    out = {}
    for i in ids:
        r = by_id[i]
        ref = nkp_ref({"nkp_year": r["year"], "nkp_issue": r["issue"], "decision_no": r["dn"]}) if r["dn"] else "सर्वोच्च अदालतको वेबसाइट"
        out[i] = {"title": names.get(i) or "", "ref": ref, "path": case_path(i)}
        m = laterbench.mark(i) or oldlaws.mark(i)
        if m:                               # a later full or larger bench overruled it or disagreed with it
            out[i]["later"] = {"s": m["say"], "w": m["word"], "t": m["tip"]}
    return out


# ---------------------------------------------------------------- the disk cache
def _asset_v(name):
    try:
        return int(os.path.getmtime(os.path.join(STATIC, name)))
    except OSError:
        return 0


_hashes = {}


def _content(path):
    """A short fingerprint of a file's contents (re-read only when its time changes). File times alone would change
    with every release (a deploy unpacks every file anew), and every page would be made again for nothing."""
    import hashlib
    try:
        m = os.path.getmtime(path)
    except OSError:
        return "-"
    got = _hashes.get(path)
    if not got or got[0] != m:
        with open(path, "rb") as f:
            got = (m, hashlib.sha1(f.read()).hexdigest()[:12])
        _hashes[path] = got
    return got[1]


_CODE = {}


def _code(path):
    """A Python file's fingerprint as it was when this process first asked (about when it started)."""
    if path not in _CODE:
        _CODE[path] = _content(path)
    return _CODE[path]


def _cache_key():
    """Kept pages are made again when any of these change: the database, this file, app.py (which reads a case),
    the page's styles and script, the footer, or the site's address."""
    import hashlib
    root = os.path.dirname(HERE)
    # the code this process is running (fingerprinted when it started), not the files on disk now: a process still
    # running older code (one not restarted after an update) must not file its pages under the newer code's key
    parts = [VERSION, str(_db_mtime()), _code(__file__), _code(os.path.join(root, "app.py"))]
    parts += [_content(os.path.join(STATIC, n)) for n in ("viewer.css", "viewer.js", "garbled.js", "reader.css", "reader.js", "pdfnotes.js", "home.css", "donate.css")]
    parts += [_code(os.path.join(HERE, n)) for n in ("textmarks.py", "brackets.py", "garbled.py", "verbatim.py", "seclink.py", "partycheck.py", "mahal.py", "lawfind.py", "treaty.py", "citecontext.py", "constitution.py", "tags.py", os.path.join("scweb", "shown.py"), os.path.join("bulletins", "cite.py"), os.path.join("bulletins", "links.py"), os.path.join("bulletins", "shown.py"), "laterbench.py", "goodlaw.py", "oldlaws.py")]   # how sections and parties are read
    frame_bits = re.sub(r"\?v=\d+", "", CTX["footer"]() + CTX["donate"]())
    parts.append(hashlib.sha1(frame_bits.encode("utf-8")).hexdigest()[:12])
    parts.append(_content(os.path.join(HERE, "printed_brackets.json")))      # brackets read off the printed magazine
    parts.append(_content(os.path.join(HERE, "english_readings.json")))      # readings of garbled English (nkp/garbled.py)
    parts.append(_content(os.path.join(HERE, "later_bench.json")))           # later benches on the same question
    if oldlaws.FILE:
        parts.append(_content(oldlaws.FILE))                                     # laws since replaced
    if goodlaw.DB_PATH and os.path.exists(goodlaw.DB_PATH):
        parts.append(str(os.path.getmtime(goodlaw.DB_PATH)))                 # and how later judgements used a ruling
    if os.path.exists(laterbench.ADDED):
        parts.append(_content(laterbench.ADDED))                             # and those confirmed since
    parts.append(_content(os.path.join(HERE, "bulletins", "issues.json")))   # which bulletin PDF is which issue
    from .bulletins import store as _bs
    parts.append(_content(_bs.DB))                                           # and the summaries, which a judgement links to
    parts.append(site_url())
    if laterbench.ONLY_FOR:
        parts.append("warnings for the administrator only")
    return "|".join(parts)


_cache_state = {"key": None}


def _cache_dir():
    """The pages kept for this key: a folder of their own, so two processes running different code (the app not yet
    restarted after an update, beside a test copy) never mix their pages. Folders unused for a day are removed."""
    import hashlib
    import time
    key = _cache_key()
    d = os.path.join(CACHE, hashlib.sha1(key.encode("utf-8")).hexdigest()[:16])
    if _cache_state["key"] != key or not os.path.isdir(d):
        with _lock:
            os.makedirs(d, exist_ok=True)
            mark = os.path.join(d, "KEY")
            if not os.path.exists(mark):
                with open(mark, "w", encoding="utf-8") as f:
                    f.write(key)
            os.utime(mark)
            for x in os.listdir(CACHE):
                p = os.path.join(CACHE, x)
                try:
                    if p != d and (not os.path.isdir(p) or time.time() - os.path.getmtime(os.path.join(p, "KEY")) > 86400):
                        (shutil.rmtree if os.path.isdir(p) else os.remove)(p)
                except OSError:
                    if os.path.isdir(p) and not os.path.exists(os.path.join(p, "KEY")):
                        shutil.rmtree(p, ignore_errors=True)       # the old single folder's leftovers
            _cache_state["key"] = key
    return d


def cached(name, build):
    """The gzipped page kept under this name, made by build() the first time. On the website the administrator's pages,
    which carry the later-bench warnings, are kept apart from everyone else's."""
    if laterbench.ONLY_FOR and laterbench.visible():
        name += "-admin"
    path = os.path.join(_cache_dir(), name + ".html.gz")
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        pass
    data = gzip.compress(build().encode("utf-8"), 6)
    tmp = path + ".%d.tmp" % threading.get_ident()
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        os.replace(tmp, path)
    except PermissionError:         # Windows: somebody opening the same page at this moment holds the file
        try:
            os.remove(tmp)
        except OSError:
            pass
    return data


def send_page(gz, status=200):
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        resp = Response(gz, status=status, mimetype="text/html")
        resp.headers["Content-Encoding"] = "gzip"
    else:
        resp = Response(gzip.decompress(gz), status=status, mimetype="text/html")
    resp.headers["Vary"] = "Accept-Encoding"
    resp.headers["Cache-Control"] = _keep(300)
    return resp


def _keep(seconds):
    """How long a browser or a cache on the way may keep an answer: never one with the administrator's warnings in it."""
    return "private, no-store" if laterbench.ONLY_FOR and laterbench.visible() else "public, max-age=%d" % seconds


# ---------------------------------------------------------------- the frame every page shares
CTX = {"footer": lambda: "", "donate": lambda: "", "hosted": None}


def site_url():
    u = os.environ.get("NAJIRKOSH_SITE_URL")
    if u:
        return u.rstrip("/")
    try:
        return request.url_root.rstrip("/")
    except RuntimeError:
        return ""


FAVICON = ("data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Crect width=%2732%27 "
           "height=%2732%27 fill=%27%23ebe5d8%27/%3E%3Ctext x=%2716%27 y=%2725%27 font-size=%2726%27 text-anchor=%27middle%27 "
           "fill=%27%231b1a17%27 font-family=%27serif%27%3E%E0%A4%A8%3C/text%3E%3C/svg%3E")
COURT = {"@type": "GovernmentOrganization", "name": "Supreme Court of Nepal", "alternateName": "सर्वोच्च अदालत, नेपाल",
         "url": "https://supremecourt.gov.np/"}


def frame(path, title, description, body, crumbs=(), ld=(), robots=None, og_type="website"):
    """A whole page. crumbs: [(label, path or None)], the last one being this page. ld: JSON-LD objects."""
    base = site_url()
    url = base + path
    items = [{"@type": "ListItem", "position": i + 1, "name": lab, **({"item": base + p} if p else {})}
             for i, (lab, p) in enumerate([("NajirKosh", "/")] + list(crumbs))]
    lds = list(ld) + ([{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}] if crumbs else [])
    ld_html = "".join('<script type="application/ld+json">%s</script>\n' % json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
                      for x in lds)
    crumb_html = ""
    if crumbs:
        parts = ['<a href="/">NajirKosh</a>']
        for lab, p in crumbs:
            parts.append('<a href="%s">%s</a>' % (E(p), E(lab)) if p and p != path else '<span aria-current="page">%s</span>' % E(lab))
        crumb_html = '<nav class="crumbs" aria-label="Breadcrumb">%s</nav>' % '<span class="sep">›</span>'.join(parts)
    v = lambda n: "/static/%s?v=%d" % (n, _asset_v(n))
    return f"""<!doctype html>
<html lang="ne" data-theme="paper">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(description)}">
<link rel="canonical" href="{E(url)}">
{'<meta name="robots" content="%s">' % robots if robots else ''}
<meta property="og:site_name" content="NajirKosh नजिरकोश">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(description)}">
<meta property="og:url" content="{E(url)}">
<meta property="og:locale" content="ne_NP">
<link rel="icon" href="{FAVICON}">
<script>document.documentElement.dataset.theme = localStorage.getItem("nkp-theme") === "ink" ? "ink" : "paper";
if (+localStorage.getItem("najirkosh-fs")) document.documentElement.style.setProperty("--fs", localStorage.getItem("najirkosh-fs"));</script>
<link rel="preload" as="font" type="font/woff2" href="/static/fonts/NotoSerifDevanagari-nepali-400-devanagari-6f831a.woff2" crossorigin>
<link rel="stylesheet" href="/static/fonts/fonts.css?v=20261225">
<link rel="stylesheet" href="{v('home.css')}">
<link rel="stylesheet" href="{v('viewer.css')}">
<link rel="stylesheet" href="{v('reader.css')}">
{ld_html}</head>
<body class="site viewer">
<header class="site-head"><div class="wrap">
  <a class="logo" href="/" aria-label="NajirKosh home"><span class="en">NajirKosh</span><span class="dot">·</span><span class="ne">नजिरकोश</span></a>
  <form class="hd-search" action="/search" method="get" role="search"><input type="search" name="q" enterkeyhint="search" autocomplete="off"
    placeholder="नि.नं., पक्ष, विषय वा दफा… / Search" aria-label="Search judgements"><button type="submit" aria-label="Search">⌕</button></form>
  <nav class="site-nav" aria-label="Main">
    <a href="/search"><span lang="ne">खोज</span><span lang="en">Search</span></a>
    <a href="/nkp" class="hide-sm"><span lang="ne">ने.का.प. अङ्कहरू</span><span lang="en">NKP issues</span></a>
    <a href="/login" class="hidden signin" id="signin"><span lang="ne">साइन इन</span><span lang="en">Sign in</span></a>
    <a href="/account" class="hidden" id="acct"></a>
    <button class="iconbtn" id="themetoggle" title="Paper or ink" aria-label="Switch between light and dark">◐</button>
  </nav>
</div></header>
<main class="wrap vw">
<form class="vw-search" action="/search" method="get" role="search"><input type="search" name="q" enterkeyhint="search" autocomplete="off"
  placeholder="नि.नं., पक्ष, विषय वा दफा… / Search" aria-label="Search judgements"><button type="submit" aria-label="Search">⌕</button></form>
{crumb_html}
{body}
<a class="vw-totop" id="totop" href="#" hidden aria-label="Back to top">↑</a>
</main>
{CTX['footer']()}
{CTX['donate']()}
<script defer src="{v('viewer.js')}"></script>
<script defer src="{v('garbled.js')}"></script>
<script defer src="{v('reader.js')}"></script>
</body>
</html>
"""


def cut(text, n=155):
    """A description: the start of a passage as printed, cut at a word boundary."""
    t = re.sub(r"\s+", " ", text or "").strip()
    if len(t) <= n:
        return t
    t = t[:n].rsplit(" ", 1)[0]
    return t.rstrip(" ,।;:") + "…"


def nkp_ref(c):
    if c.get("sc"):                     # not published in NKP: the case number and date stand for it
        return " · ".join(x for x in ["मुद्दा नं. " + ", ".join(ne(n) for n in c["case_numbers"]) if c.get("case_numbers") else "",
                                      "मिति " + ne(c["decision_date_bs"]) if c.get("decision_date_bs") else ""] if x) or "सर्वोच्च अदालत"
    if not c.get("nkp_year"):
        return "नि.नं. %s" % ne(c.get("decision_no") or "")
    return "ने.का.प. %s, अङ्क %s, नि.नं. %s" % (ne(c["nkp_year"]), ne(c.get("nkp_issue") or ""), ne(c.get("decision_no") or ""))


# ---------------------------------------------------------------- parts of a judgement, for the reading outline
# Only places the judgement marks itself: its own heading lines (आदेश, फैसला, तथ्य खण्ड, ठहर खण्ड …), a justice's
# opinion opening "न्या.<name>:", the headnote paragraphs, the counsel lines, the signatures. A part the text gives no
# heading of its own gets NajirKosh's plain label (own=False), shown as such; the court's own words keep own=True.
_SEC_MAIN = re.compile(r"^(आदेश|फैसला|फैसलाः|फैसला\s*:|आदेशः|आदेश\s*:)$")
_SEC_SUB = re.compile(r"^(तथ्य\s*खण्ड|ठहर\s*खण्ड)\s*[:ः।]?$")
# the judgement's own part headings, each alone on its line (2026-12-21, नि.नं. 11494 "तथ्यगत विवरण", "ठहर / आदेश खण्ड",
# "तपसिल" were missed). Compared with the trailing ":", "ः", ":-", "।" taken off. Two levels: the big parts (facts, the
# court's finding, the तपसिल orders) and, under them, the pleadings and earlier orders the facts part recounts.
_SEC_TAIL = re.compile(r"[\s:ः।\-–—l]+$")
_SEC_FACTS = re.compile(r"^((मुद्दाको|रिट\s*निवेदनको|निवेदनको)\s*)?((सं|सङ्)क्षिप्त\s*)?तथ्य(\s*यस\s*प्रकार\s*छ)?$|^तथ्य\s*[-–]?\s*खण्ड$|"
                        r"^तथ्यगत\s*(बेहोरा|व्यहोरा|विवरण)$")
_SEC_FIND = re.compile(r"^(ठहर|आदेश|इन्साफ|निर्णय)(\s*/\s*(ठहर|आदेश|इन्साफ|निर्णय))?\s*[-–]?\s*खण्ड$|"
                       r"^(यस\s*)?अदालत(को|बाट\s*भएको)\s*(अन्तिम\s*)?(ठहर|आदेश|निर्णय|फैसला)$")
_SEC_TAPSIL = re.compile(r"^तप(सि|सी)ल(\s*खण्ड)?$")
# under them: "रिट निवेदनको बेहोरा", "कारण देखाउ आदेश", "… को लिखित जवाफ", "कानून व्यवसायीको बहस", "अभियोगपत्र", "3. अभियोग पत्रः"
_SEC_NUM = r"^([0-9०-९]{1,2}(\.[0-9०-९]{1,2})?\.?\s+)?"
_SEC_PLEAD = re.compile(_SEC_NUM + r"(निवेदक(को|हरूको|हरुको)\s*)?(रिट\s*)?निवेदन(पत्र)?(को)?\s*((सं|सङ्)क्षिप्त\s*)?(बेहोरा|व्यहोरा)?$|" +
                        _SEC_NUM + r"(यस\s*अदालत(को|बाट\s*(जारी\s*)?भएको|बाट\s*भएका)\s*)?(प्रारम्भिक|अन्तरिम|कारण\s*देखाउ|निर्देशनात्मक)\s*आदेश(हरू|हरु)?$|" +
                        _SEC_NUM + r"यस\s*अदालतबाट\s*भएका\s*आदेश(हरू|हरु)$|" +
                        _SEC_NUM + r"[^:ः।]{0,90}लिखित\s*जवाफ(को)?\s*(बेहोरा|व्यहोरा)?$|" +
                        _SEC_NUM + r"[^:ः।]{0,60}(बहस|बहस\s*जिकिर|बहस\s*जिकीर)$|" +
                        _SEC_NUM + r"[^:ः।]{0,60}(पुनरावेदन\s*पत्र|पुनरावेदनपत्र|पुनरावेदन\s*जिकिर|फिराद\s*पत्र|फिरादपत्र|फिराद|"
                        r"प्रतिउत्तर\s*पत्र|प्रतिउत्तरपत्र|प्रतिउत्तर|अभियोग\s*पत्र|अभियोगपत्र|जाहेरी)(को)?\s*(बेहोरा|व्यहोरा|दाबी|दावी)?$")
# an earlier order recounted, not the finding: "यस अदालतको आदेश" followed by "यसमा के कसो भएको हो ? …"
_SEC_ASKS_WHY = re.compile(r"^.{0,20}के\s*कसो")
# a separate opinion headed by the judge's name: "माननीय न्यायाधीश श्री कुमार रेग्मीको राय"
_SEC_OPIN2 = re.compile(r"^(माननीय\s*)?(सम्माननीय\s*)?(प्रधान\s*)?न्यायाधीश\s*(श्री\s*)?\S.{1,45}(को|का)\s*((सहमत|छुट्टै|फरक|अलग)\s*)?राय$")


def _sec_heading(s, nxt=""):
    """'sub' (a big part), 'sub2' (a pleading or earlier order under it), 'opinion', or None: the line's own heading."""
    if not s or len(s) > 110:
        return None
    h = _SEC_TAIL.sub("", s)
    if not h or len(h) > 100:
        return None
    if _SEC_SUB.match(s) or _SEC_FACTS.match(h) or _SEC_TAPSIL.match(h):
        return "sub"
    if _SEC_FIND.match(h):
        return "sub2" if _SEC_ASKS_WHY.match(nxt) else "sub"
    if _SEC_OPIN2.match(h):
        return "opinion"
    # not a paragraph that only reports one: "7. उक्त फैसलामा चित्त बुझेन भन्ने समेत वादीको पुनरावेदनपत्र ।"
    if _SEC_PLEAD.match(h) and not s.endswith("।") and not re.search(r"भन्ने|भनी|भने\s|चित्त", h):
        return "sub2"
    return None
_SEC_REFS = re.compile(r"^((निवेदक|पुनरावेदक|वादी|प्रतिवादी|विपक्षी|प्रत्यर्थी|प्रत्यथी|अपिलार्थी|प्रत्यर्थी)\S*\s*(का\s*)?तर्फबाट|अवलम्बित\s*नजि|सम्बद्ध\s*कानून|उल्लिखित\s*मुद्दा)")
_SEC_HN = re.compile(r"^\(\s*(प्रकरण\s*नं|प्र\.\s*नं)")
_SEC_OPIN = re.compile(r"^(न्या\.\s?[^\s:ः][^:ः]{1,38})\s*[:ःM]\s*\S")
_SEC_NAME = re.compile(r"^न्या\.\s?\S[^:ः]{1,38}$")
_SEC_CLOSE = re.compile(r"^((उक्त|उपरोक्त|उपर्युक्त|माथिको)\s*रायमा.{0,20}सहमत|इति\s*सम्?व?त्?|इतिसम्वत्|इतिसंवत्)")
# where the bench starts weighing the case: "… बहस सुनी / मिसिल अध्ययन गरी हेर्दा", "निर्णयतर्फ विचार गर्दा" …
_SEC_REASON = re.compile(r"(बहस.{0,60}सुनी|मिसिल.{0,60}अध्ययन|निर्णयतर्फ\s*विचार)")
_SEC_REASON2 = re.compile(r"(निर्णय\s*दिनुपर्ने|निर्णय\s*गर्नुपर्ने|हेर्नुपर्ने\s*देखिन)")
SEC_LABELS = {"open": ("प्रारम्भ", "Opening"), "heads": ("प्रकरण", "Headnotes"), "refs": ("बहस र सन्दर्भ", "Counsel & references"),
              "reason": ("विवेचना", "Court's reasoning"), "close": ("अन्त्य", "Signatures"),
              "issue": ("निर्णयका प्रश्न", "Questions for decision")}


def sections(lines, ratio_lines=(), party_lines=()):
    """[(line, kind, label, own)] in order. kind: open, heads, refs, main, sub, sub2 (a pleading or earlier order under a sub), opinion, reason, close."""
    st = [l.strip() for l in lines]
    n = len(st)
    out = [(0, "open", None, False)]
    main = next((i for i in range(2, n) if _SEC_MAIN.match(st[i])), None)
    end_front = main if main is not None else n
    # headnotes: the paragraphs before the first "(प्रकरण नं. …)", after the parties
    hn_mark = next((i for i in range(end_front) if _SEC_HN.match(st[i])), None)
    hn = None
    if ratio_lines:
        r0 = min(ratio_lines)
        if r0 < end_front:
            hn = r0
    if hn is None and hn_mark is not None:
        before = [i for i in party_lines if i < hn_mark]
        hn = (max(before) + 1) if before else hn_mark - 1
        while hn < hn_mark and not st[hn]:
            hn += 1
    if hn is not None and 0 < hn < end_front:
        out.append((hn, "heads", None, False))
    refs = next((i for i in range((hn or 1), end_front) if _SEC_REFS.match(st[i])), None)
    if refs is not None and refs > (hn or 0):
        out.append((refs, "refs", None, False))
    if main is None:
        return out
    out.append((main, "main", st[main], True))
    # opinions: "न्या.<name>: …" (or the name alone on the line right after the heading)
    nxt = [""] * n
    for i in range(n - 2, -1, -1):
        nxt[i] = st[i + 1] or nxt[i + 1]
    kinds = {i: _sec_heading(st[i], nxt[i]) for i in range(main + 1, n)}
    ops = []
    for i in range(main + 1, n):
        m = _SEC_OPIN.match(st[i])
        if m and len(st[i]) > 60:
            ops.append((i, m.group(1).strip()))
        elif i <= main + 2 and _SEC_NAME.match(st[i]):
            ops.append((i, st[i]))
        elif kinds[i] == "opinion":      # "माननीय न्यायाधीश श्री …को राय" alone on its line
            ops.append((i, _SEC_TAIL.sub("", st[i])))
    for k, (i, name) in enumerate(ops):
        if k == 0 and i <= main + 2:
            out[-1] = (main, "main", "%s · %s" % (st[main], name), True)
        else:
            out.append((i, "opinion", name, True))
    last_op = ops[-1][0] if ops else main
    for i in range(main + 1, n):
        if kinds[i] in ("sub", "sub2"):
            out.append((i, kinds[i], _SEC_TAIL.sub("", st[i]), True))
    # the signatures: "उक्त रायमा सहमत छु", a justice's name alone, or "इति संवत् …" after the last opinion's text
    close = None
    for i in range(last_op + 1, n):
        if st[i] and (_SEC_CLOSE.match(st[i]) or (_SEC_NAME.match(st[i]) and i > last_op + 2)):
            close = i
            break
    # the court's reasoning: the first long paragraph after the heading that starts weighing the case
    stop = close if close is not None else n
    # the leading judge's reasoning, not a later opinion's: stop at the second opinion, or at a "…को राय" one
    # (a referral may recount the divided opinions first: then the whole text is searched, as before)
    later = [x[0] for x in out if x[1] == "opinion"]
    full_stop = stop
    stop = min([stop] + later[1:] + [x[0] for x in out if x[1] == "opinion" and _SEC_OPIN2.match(x[2])])
    # a heading of the court's own finding ("ठहर खण्ड", "यस अदालतको आदेश") already shows where the reasoning starts
    has_sub = any(x[1] == "sub" and not _SEC_FACTS.match(x[2]) and not _SEC_TAPSIL.match(x[2]) for x in out)
    rsn = None
    # past the facts and the pleadings they recount ("… बहस सुनी" is in them too)
    start = max([main] + [x[0] for x in out if x[0] < stop and ((x[1] == "sub2" and "निर्देशनात्मक" not in x[2])
                                                                or (x[1] == "sub" and _SEC_FACTS.match(x[2])))]) + 1
    if not has_sub:
        for lo, hi in ((start, stop), (start, full_stop)):
            for rx in (_SEC_REASON, _SEC_REASON2):
                rsn = next((i for i in range(lo, hi) if len(st[i]) > 60 and rx.search(st[i][:300])), None)
                if rsn is not None:
                    break
            if rsn is not None or hi == stop == full_stop:
                break
    if rsn is not None and not any(x[0] == rsn for x in out):
        out.append((rsn, "reason", None, False))
    if close is not None and close > max(x[0] for x in out if x[1] not in ("sub", "sub2")):   # a तपसिल may follow the signatures
        out.append((close, "close", None, False))
    out.sort(key=lambda x: x[0])
    # one part per line, nothing empty
    clean = []
    for x in out:
        if clean and clean[-1][0] == x[0]:
            continue
        clean.append(x)
    return clean


# the bench's own statement of what it must decide: "… हो वा होइन भन्ने सम्बन्धमा निर्णय दिनुपर्ने देखियो ।",
# "देहायका प्रश्नहरूमा निर्णय दिनुपर्ने देखियो: (1) … (2) …", "निरूपण गर्नुपर्ने प्रश्न …"
_ISSUE = re.compile(r"(निर्णय|निरूपण|निरुपण|निरोपण)\s*(दिनु|गर्नु|हुनु|गरिनु)\s*पर्ने\s*(मुख्य\s*)?"
                    r"(देखि|हुन\s*आ|भएको|प्रश्न|विषय|कुरा)")
_ISSUE_ITEM = re.compile(r"^\(?\s*([0-9०-९]{1,2}|[कखगघङचछजझ])\s*[\).।:]\s*\S")   # (1) 1. 1) "1 ।" (क)
_SENT_END = re.compile(r"।(?![0-9०-९])")   # not "?" ("… हो होइन ? भन्ने सम्बन्धमा …" runs on), not a date's 2039।3।7
_ISSUE_LEAD = re.compile(r"(हेर्दा|गर्दा|देख्दा|सुनी)\s*,?\s+")      # "… बहस सुनी मिसिल अध्ययन गरी हेर्दा | <the question>"
# the question put as a question: "मिले नमिलेको", "हो होइन", "छ छैन", "जारी हुनुपर्ने हो वा होइन", "देहायका प्रश्न"
_ISSUE_ASKS = re.compile(r"(हो\s*[,?]?\s*(?:वा\s*|कि\s*|अथवा\s*)?होइन|छ\s*[,?]?\s*(?:वा\s*|कि\s*)?छैन|(?:वा|कि)\s*(?:न[\u0900-\u097f]|होइन|छैन)|"
                         r"मिले\s*[,-]?\s*(?:वा\s*)?न\s*मिले|[\u0900-\u097f]+ने\s*[,-]?\s*(?:वा\s*)?न[\u0900-\u097f]+ने|के\s*(?:कस्तो|कति|रहेछ|हो)|"
                         r"कसो|प्रश्न(?!लाई|ले)|\?|ने\s*(?:देखिने\s*)?हो(?![\u0900-\u097f])|[्]छ\s*(?:वा|कि)|कुन\s|"
                         r"(?:भन्ने|सो|सोही)\s*(?:समेतको?\s*|समेतका\s*|मुख्य\s*)?(?:सम्बन्धमा|सम्वन्धमा|विषयमा|नै\s*निर्णय|बारेमा|तर्फ|निर्णय))")
# someone else's words the judgement is only recounting, told by how the paragraph ends: "… भन्ने माननीय न्यायाधीश श्री …को राय ।",
# "… भन्ने यस अदालतको मिति … को आदेश ।", "… बहस गर्नुभयो ।" (2026-12-16, नि.नं. 8820: an earlier bench's opinion was taken)
_RECITED = re.compile(r"(?:भन्ने|भनी).{0,260}(?:राय|आदेश|फैसला|निर्णय)\s*[।.]?\s*$")
_RECITED_PLEA = re.compile(r"(?:भन्ने|भनी).{0,260}(?:जवाफ|जिकिर|जिकीर|निवेदन|निवेदनपत्र|फिराद|फिरादपत्र|पुनरावेदन|पुनरावेदनपत्र|"
                           r"प्रतिउत्तर|प्रतिउत्तरपत्र|अभियोगपत्र|अभियोग\s*पत्र|फिराद\s*पत्र|पुनरावेदन\s*पत्र|निवेदन\s*पत्र|प्रतिवेदन|दाबी|दावी|बहस)"
                           r"\s*(?:(?:समेत\s*)?(?:प्रस्तुत\s*)?गर्नु\s*(?:भयो|भएको\s*(?:छ|हो|थियो))|रहेछ|रहेको|रहेको\s*देखिन्छ|रहेको\s*छ)?\s*[।.]?\s*$")
# an order about when to hear the case ("छिटो निर्णय गर्नुपर्ने देखिँदा अग्राधिकार दिई पेश गर्नु"), not a question
_ISSUE_SPEED = re.compile(r"(चाँडो|चाडो|चांडो|छिटो|शीघ्र|शिघ्र|अग्राधिकार|पेसी\s*तोक|पेशी\s*तोक|(?:बृहत|वृहत|बृहद्|पूर्ण)\s*इजलास(?:बाट|मा)\s*(?:निर्णय|निरू|निरु|पेस|पेश))")
_ISSUE_BACK = re.compile(r"^\s*(सोही|सो|यसै|त्यसै|त्यस|उक्त|यसमा\s+सोही)\s")


def issues(lines, secs):
    """[(line, start, end)]: the sentence where the bench states the question(s) it will decide, and the numbered
    questions that follow it, if any. Only after the judgement's आदेश/फैसला heading and before the signatures; never
    a party's argument ("… भनी बहस …"), and never what the judgement is only recounting: an earlier bench's opinion
    or order, a pleading (_RECITED). The first statement that puts a question ("मिले नमिलेको", "हो होइन", numbered
    questions); with none, the first statement there is (later ones restate it)."""
    main = next((x[0] for x in secs if x[1] == "main"), None)
    if main is None:
        return []
    stop = next((x[0] for x in secs if x[1] == "close"), len(lines))
    weak = []
    for i in range(main + 1, stop):
        for m in _ISSUE.finditer(lines[i]):
            out = _issue_at(lines, i, m, stop)
            if not out:
                continue
            a, b = out[0][1], out[0][2]
            sent, tail = lines[i][a:b], lines[i][max(b - 1, len(lines[i]) - 420):]
            asks = len(out) > 1 or _ISSUE_ASKS.search(sent)
            if _ISSUE_SPEED.search(lines[i][max(a, m.start() - 60):b]) and not asks:
                continue
            if len(out) == 1 and (_RECITED.search(tail) or (not asks and _RECITED_PLEA.search(tail))):
                continue
            if asks:
                return out
            weak = weak or out
    return weak


def _issue_at(lines, i, m, stop):
    """issues() for one match of _ISSUE on line i: [(line, start, end), …], or None when it is someone's argument."""
    line = lines[i]
    a = 0
    for e in _SENT_END.finditer(line, 0, m.start()):
        a = e.end()
    nxt = _SENT_END.search(line, m.end())
    b = nxt.end() if nxt else len(line)
    colon = min([x for x in (line.find(c, m.end()) for c in (":", "ः", "–", " -", "यो-", "छ-")) if x != -1] or [-1])
    if colon != -1 and (not nxt or colon < nxt.start()):
        b = colon + 1
    if _ISSUE_BACK.match(line[a:]) and a > 0:      # "सोही विषयमा निर्णय …": the question is the sentence before
        prev = [e.end() for e in _SENT_END.finditer(line, 0, max(0, a - 2))]
        a = prev[-1] if prev else 0
    leads = [x.end() for x in _ISSUE_LEAD.finditer(line, a, m.start())]
    if leads and m.start() - leads[-1] >= 25:   # start at the question itself, after "… अध्ययन गरी हेर्दा"
        a = leads[-1]
    sent = line[a:b]
    if "भनी" in line[m.end():b] or "भन्ने जिकिर" in sent or "बहस" in line[m.end():b]:
        return None                              # someone's argument, not the bench's own question
    if len(sent.strip()) < 25:
        return None
    while a < b and line[a] == " ":
        a += 1
    out = [(i, a, b)]
    # numbered questions after "देहायका / निम्न … :" (on the lines below, or on the rest of this line)
    if sent.rstrip().endswith((":", "ः", "–", "-")) or re.search(r"(देहाय|निम्न|निम्नानुसार|तपसिल)", sent):
        rest = line[b:].strip()
        if rest:
            out = [(i, a, len(line))]
        j = i + 1
        while j < stop and len(out) < 9 and _ISSUE_ITEM.match(lines[j].strip()) and len(lines[j]) < 900:
            k = len(lines[j]) - len(lines[j].lstrip())
            out.append((j, k, len(lines[j].rstrip())))
            j += 1
    return out


# where the court takes up each numbered question ("पहिलो प्रश्नतर्फ विचार गर्दा", "प्रश्न नं. 2 को सम्बन्धमा") and its
# final order ("… फैसला सदर हुने ठहर्छ ।"): the "holding at a glance" box links to them. Found for about 45% of numbered
# questions; where it is not found the box says so, it never guesses.
_ORD = ["पहिलो", "दोस्रो|दोश्रो|दोस्त्रो", "तेस्रो|तेश्रो", "चौथो", "पाँचौं|पाँचौ|पाचौं|पाचौँ|पाँचौँ", "छैटौं|छैठौं|छैटौँ", "सातौं|सातौँ",
        "आठौं|आठौँ", "नवौं|नवौँ"]
_DEV = "०१२३४५६७८९"
_FINAL = re.compile(r"(ठहर्छ|ठहर्दछ|ठहर्‍याइएको\s*छ|ठहर्याइएको\s*छ|ठहर्‍याइदिएको\s*छ|आदेश\s*जारी\s*हुने|खारेज\s*हुने|सदर\s*हुने|"
                    r"उल्टी\s*हुने|बदर\s*हुने|जारी\s*गरिदिएको\s*छ|खारेज\s*गरिदिएको\s*छ|बदर\s*गरिदिएको\s*छ|"
                    r"ठर्हछ|ठहर्‍छ)")
# the same in other words ("… फैसला सदर हुन्छ", "परमादेश जारी गरिएको छ"): used when _FINAL finds no order of this bench's
# own, so that "… बदर हुने ठहर्छ । … परमादेश जारी गरिएको छ ।" still shows the decision and not the direction after it
_FINAL2 = re.compile(r"(?:सदर|बदर|उल्टी|खारेज)\s*(?:हुन्छ|गरिन्छ|गरिएको\s*छ|गरी\s*दिएको\s*छ)|जारी\s*(?:गरिएको|गरी\s*दिएको)\s*छ")
# weaker words that also close old judgements ("… ठहर्याएको मिलेको देखिएन", "दावी पुग्न सक्दैन"): used only when all that
# _FINAL and _FINAL2 find is another court's decision told again
_CLOSING = re.compile(r"(?:(?:मनासि[बव]|मुनासि[बव]|मिलेको|मिलेकै)\s*(?:नै\s*)?(?:छैन|छ(?![ऀ-ॿ])|देखिन्छ|देखिँदैन|देखिएन|देखियो)"
                      r"|(?:पुग्न|लाग्न)\s*(?:सक्दैन|सक्तैन|सकिएन|मिलेन|मिल्दैन|परेन|पर्दैन|देखिएन))")
# "… खारेज हुने ठहर्छ भन्ने समेत सप्तरी अपीलको फैसला ।", "… भन्ने मा.न्या.को राय ।": somebody else's words, whole sentence
_QUOTED_ON = re.compile(r"\s*(?:ठहर्छ|ठर्हछ|ठहर्दछ|ठहरी)?\s*[\"”’']?\s*(?:भन्ने|भनी|भनि)")
_TOLD_SENT = re.compile(r"(?:भन्ने|भनी|भनि).{0,400}(?:फैसला|आदेश|राय|निर्णय|इन्साफ|पर्चा)\s*(?:रहेछ|रहेको)?\s*[।.]?\s*$")
# the case comes before this bench: what the earlier courts decided is told before it
_HEARD = re.compile(r"(?:पे[शस]\s*(?:भई|भै|हुन\s*आए|भएको)|रोहवर|बहस\s*(?:समेत\s*)?सुनी|निर्णयतर्फ)")
# sent on for decision ("… संयुक्त इजलासमा पेश गर्नू ।"): an order too, when it comes after everything _FINAL finds
_SENT_ON = re.compile(r"इजलास(?:मा|समक्ष)\s*(?:नियमानुसार\s*)?पे[शस]\s*गर्नू?(?=\s*।)")
# "… केही उल्टी हुने ठहर भएको स्थितिमा", "… सदर हुने भनी": another court's decision told again (2026-12-16, नि.नं. 8820)
_TOLD_AGAIN = re.compile(r"\s*(?:ठहर\s*)?(?:गरी|गरि|भनी|भनि|भन्ने|गरेको|भएको|भई|भै|ठहर्याएको|ठहर्‍याएको|ठहराएको|ठहर्याई|ठहर्‍याई|ठहराई)")


def _answer_rx(k):
    if k >= len(_ORD):
        return None
    n = k + 1
    num = "(?:%d|%s)" % (n, _DEV[n])
    return re.compile(r"(?:(?:%s)\s*(?:नम्बरको\s*|नं\.?\s*को\s*)?प्रश्न|प्रश्न\s*नं\.?\s*%s(?![0-9०-९])|(?<![0-9०-९])%s\s*नं\.?\s*(?:को\s*)?प्रश्न)"
                      % (_ORD[k], num, num))


def _sentence_ends(line):
    """Where sentences end: after a "।" that is not an abbreviation's ("नं ।", "रू ।"), a date's (2039।3।7) or an
    amount's (10,000।–)."""
    out = []
    for m in re.finditer("।", line):
        nxt = line[m.end():m.end() + 1]
        if nxt and (nxt.isdigit() or nxt in "-–"):
            continue
        word = line[:m.start()].rstrip().rsplit(" ", 1)[-1]
        if 0 < len(word) <= 2:
            continue
        out.append(m.end())
    return out


def holding(lines, secs, iss):
    """{"answers": {question number (0-based): line where the court takes it up}, "order": (line, start, end) of the
    court's final order sentence or None}. iss is issues(): the statement, then the numbered questions."""
    stop = next((x[0] for x in secs if x[1] == "close"), len(lines))
    after = (iss[-1][0] + 1) if iss else next((x[0] for x in secs if x[1] == "main"), 0)
    answers = {}
    for k in range(max(0, len(iss) - 1)):
        rx = _answer_rx(k)
        if not rx:
            break
        j = next((j for j in range(after, stop) if rx.search(lines[j])), None)
        if j is not None:
            answers[k] = j
    def last(hits):
        """The last sentence, from the end of the judgement back, with a match of hits(line)."""
        for j in range(stop - 1, after - 1, -1):
            ms = hits(lines[j])
            if ms:
                m = ms[-1]
                ends = _sentence_ends(lines[j])
                a = max([x for x in ends if x <= m.start()], default=0)
                if a and re.match(r"\s*(?:देखि|हुँदा|हुंदा)", lines[j][a:]):     # a stray "।" inside the sentence
                    a = max([x for x in ends if x < a], default=0)
                b = min([x for x in ends if x > m.end()], default=len(lines[j]))
                while a < b and lines[j][a] == " ":
                    a += 1
                return (j, a, b)
        return None

    def told(l, m):
        """Is this match inside another court's (or a judge's) decision that the judgement only tells again?"""
        if _QUOTED_ON.match(l, m.end()):
            return True
        ends = _sentence_ends(l)
        s = max([x for x in ends if x <= m.start()], default=0)
        e = min([x for x in ends if x > m.end()], default=len(l))
        return bool(_TOLD_SENT.search(l[s:e]))

    order = last(lambda l: [m for m in _FINAL.finditer(l) if not told(l, m)])
    heard = next((j for j in range(stop - 1, after - 1, -1) if _HEARD.search(lines[j])), after)
    retold = last(lambda l: [m for m in _FINAL.finditer(l) if told(l, m)])
    own = last(lambda l: [m for m in _FINAL.finditer(l) if not told(l, m) and not _TOLD_AGAIN.match(l, m.end())])
    if order and own and own[0] == order[0]:
        order = own                      # the same paragraph also has the court's own words
    if not order or order[0] < heard or order != own:
        # nothing, or only what was decided before this bench heard the case: its own order comes after that, perhaps
        # in other words; when all there is is told again, no final order is shown (2026-12-16)
        for rx in (_FINAL2, _CLOSING):
            if rx is _CLOSING and not (retold and (not order or order < retold)) and not (order and order != own and order[0] < heard):
                break
            hit = last(lambda l: [m for m in rx.finditer(l) if not told(l, m) and not _TOLD_AGAIN.match(l, m.end())])
            if hit and (hit == order or (hit[0] >= heard and (not order or hit > order))):
                order = hit
                break
        else:
            order = None
    sent_on = last(lambda l: list(_SENT_ON.finditer(l)))
    if sent_on and (sent_on > order if order else retold):
        order = sent_on
    return {"answers": answers, "order": order}


# ---------------------------------------------------------------- the judgement viewer
def _annotated(c):
    """The judgement's text, line by line, with the same marks as the map's reading panel (static/app.js fullTextBlock)."""
    lines = (c.get("full_text") or "").split("\n")
    prin_texts = [p.get("text") or "" for p in (c.get("ratio") or {}).get("principles") or []]
    party_raw = [(p.get("detail") or p.get("name") or "") for p in c.get("parties_detail") or []]
    mk = c.get("marks") or {}
    by_line = {}
    for k, x in enumerate(mk.get("cites") or []):
        by_line.setdefault(x["line"], []).append(dict(x, type="cite", k=k))
    for k, x in enumerate(mk.get("laws") or []):
        by_line.setdefault(x["line"], []).append(dict(x, type="law", k=k))
    for x in mk.get("unnumbered") or []:
        by_line.setdefault(x["line"], []).append(dict(x, type="ref"))
    for x in mk.get("bulletins") or []:
        by_line.setdefault(x["line"], []).append(dict(x, type="bulletin"))
    for x in mk.get("garbled") or []:
        by_line.setdefault(x["line"], []).append(dict(x, type="garbled"))
    quoted = {q["line"]: q["n"] for q in mk.get("quoted") or []}
    first_cite, first_law = {}, {}
    whole = {}           # each garbled passage's stretch of the line: a link in it, or touching it, says which (static/garbled.js lists it)
    for x in mk.get("garbled") or []:
        a, b = whole.setdefault((x["line"], x["run"]), (x["start"], x["end"]))
        whole[x["line"], x["run"]] = (min(a, x["start"]), max(b, x["end"]))
    whole_by = {}
    for (i, k), (a, b) in whole.items():
        whole_by.setdefault(i, []).append((a, b, k))

    def in_run(i, sp):
        line = lines[i] if i < len(lines) else ""
        def near(p, q):         # only spaces or a bracket between
            return not line[min(p, q):max(p, q)].strip(" ()[],;") and abs(p - q) <= 3
        k = next((r for a, b, r in whole_by.get(i, []) if (a <= sp["start"] and sp["end"] <= b) or near(sp["end"], a) or near(b, sp["start"])), None)
        return "" if k is None else ' data-run="%d"' % k

    def mark(line, i, lo=0, hi=None):
        """The line's text from lo to hi with its marks (only marks wholly inside; issue_range() keeps cuts outside marks)."""
        hi = len(line) if hi is None else hi
        spans = sorted((x for x in by_line.get(i, []) if x["start"] >= lo and x["end"] <= hi),
                       key=lambda s: (s["start"], 0 if s["type"] == "cite" else 0.5 if s["type"] == "bulletin" else 1))
        out, pos = [], lo
        for sp in spans:
            if sp["start"] < pos:
                continue
            out.append(E(line[pos:sp["start"]]))
            txt = E(line[sp["start"]:sp["end"]])
            if sp["type"] == "ref":
                out.append('<span class="ft-cite ext nonum" title="A Nepal Kanoon Patrika reference without a decision number '
                           '(नि.नं.), so which judgement it means can\'t be told">%s</span>' % txt)
            elif sp["type"] == "bulletin":      # the court's fortnightly bulletin (nkp/bulletins/cite.py)
                if sp.get("url"):
                    out.append('<a class="ft-cite bul%s" href="%s"%s title="%s">%s</a>'
                               % (" guess" if sp.get("guess") else "", E(sp["path"]), in_run(i, sp), E(sp["title"]), txt))
                else:
                    out.append('<span class="ft-cite ext nonum" title="%s">%s</span>' % (E(sp["title"]), txt))
            elif sp["type"] == "garbled" and not re.search("[\u0900-\u097f]", line[sp["start"]:sp["end"]]):
                out.append(txt)                 # only a bracket or a comma left between two linked treaties: plain text
            elif sp["type"] == "garbled":       # English in Devanagari signs: as the page has it, its reading on tap (viewer.js)
                out.append('<span class="ft-garb" data-run="%d" data-en="%s"%s tabindex="0" role="button" title="Garbled English: click to read it">%s</span>'
                           % (sp["run"], E(sp["en"]), ' data-doubt="%s"' % E(" ".join(sp["doubt"])) if sp["doubt"] else "", txt))
            elif sp["type"] == "cite" and sp.get("by") == "name":       # cited by the parties' names (nkp/namecites.py)
                aid, unsure = "c-%d" % sp["k"], not sp["sure"]
                first_cite.setdefault(sp["dn"] or "id%d" % sp["cid"], aid)
                title = ("नि.नं. %s" % ne(sp["dn"]) if sp["dn"] else "") + (" (%s)" % ne(sp["bs"]) if sp["bs"] else "")
                title += (": uncertain. Only the parties' names match this judgement, please confirm" if unsure else
                          ": found by the parties' names")
                out.append('<a id="%s" class="ft-cite%s" href="%s" data-card="%d"%s title="%s">%s</a>'
                           % (aid, " guess" if unsure else "", case_path(sp["cid"]) or "#", sp["cid"], in_run(i, sp), E(title.strip()), txt))
            elif sp["type"] == "cite":
                dn = sp["dn"]
                aid = "c-%d" % sp["k"]
                first_cite.setdefault(dn, aid)
                href = dn_path(dn)
                if href:
                    out.append('<a id="%s" class="ft-cite" href="%s"%s title="नि.नं. %s">%s</a>' % (aid, href, in_run(i, sp), ne(dn), txt))
                else:
                    out.append('<span id="%s" class="ft-cite ext" title="नि.नं. %s: not in NajirKosh yet">%s</span>' % (aid, ne(dn), txt))
            elif sp.get("unclear"):
                out.append('<span class="ft-law sec unclear" title="%s: which law this belongs to is not clear, so it is not linked">%s</span>'
                           % (E(ne(sp["name"])), txt))
            else:
                lid = "l-%d" % sp["k"]
                first_law.setdefault(sp["name"], lid)
                kind = "act" if sp.get("kind") == "act" else "sec"
                g = sp.get("guess")   # NajirKosh's reading, not what the text writes (nkp/seclink.py): said so
                title = ne(sp["name"]) + (" (uncertain: NajirKosh's reading, please confirm)" if g else "")
                out.append('<span id="%s" class="ft-law %s%s" data-law="%s" data-v="%s"%s%s tabindex="0" role="button" title="%s">%s</span>'
                           % (lid, kind, " guess" if g else "", "act" if kind == "act" else "prov", E(sp["name"]),
                              ' data-guess="%s"' % E(g) if g else "", in_run(i, sp), E(title), txt))
            pos = sp["end"]
        out.append(E(line[pos:hi]))
        return "".join(out)

    def issue_range(i, a, b):
        """Widen a cut so no mark (a cited case, an act) is split by it."""
        for x in by_line.get(i, []):
            if x["start"] < a < x["end"]:
                a = x["start"]
            if x["start"] < b < x["end"]:
                b = x["end"]
        return a, b

    is_party_l = [len(l) > 8 and any(x and (x[:40] in l or l[:40] in x) for x in party_raw) for l in lines]
    hn_l = [next((k for k, t in enumerate(prin_texts) if len(l) > 25 and l[:60] in t), -1) for l in lines]
    secs = sections(lines, [i for i, h in enumerate(hn_l) if h >= 0], [i for i, p in enumerate(is_party_l) if p])
    # the questions the bench set itself to decide (issues()): marked in the text, and a bookmark under the part that
    # holds them in the outline; not a part of their own (they sit inside one), so never the "current part"
    iss = issues(lines, secs)
    iss_at = {}
    for (i, a, b) in iss:
        iss_at[i] = issue_range(i, a, b)
    iss_in = max((k for k, x in enumerate(secs) if x[0] <= iss[0][0]), default=None) if iss else None
    hold = holding(lines, secs, iss)
    ans_at = {}
    for k, j in hold["answers"].items():
        ans_at.setdefault(j, []).append(k)
    starts = {x[0]: k for k, x in enumerate(secs)}
    heads, rows = [], []
    for i, l in enumerate(lines):
        if i in iss_at:
            a, b = iss_at[i]
            tag = '<span class="ft-itag" id="q-issue" lang="en">question for decision</span>' if i == iss[0][0] else ""
            e = '%s<mark class="ft-issue">%s%s</mark>%s' % (mark(l, i, 0, a), tag, mark(l, i, a, b), mark(l, i, b))
        else:
            e = mark(l, i)
        if i in ans_at:
            e = "".join('<span class="ft-ans" id="ans-%d"></span>' % k for k in ans_at[i]) + e
        if hold["order"] and hold["order"][0] == i:
            e = '<span class="ft-ans" id="final-order"></span>' + e
        is_party = is_party_l[i]
        hn = hn_l[i]
        if i in starts:
            k = starts[i]
            if secs[k][1] in ("main", "sub", "sub2"):
                e = '<span class="ft-head">%s</span>' % e      # the judgement's own heading line, set a little stronger
            e = '<span class="ft-sec" id="s-%d" data-k="%d"></span>%s' % (k, k, e)
        q = quoted.get(i)
        tag = ('<span class="ft-qtag" lang="en">quoted by %d later case%s</span>' % (q, "s" if q > 1 else "")) if q else ""
        lid = "t-%d" % i
        if is_party:
            rows.append('<span id="%s" class="ft-party">%s</span>' % (lid, e))
        elif hn >= 0:
            heads.append((lid, hn + 1))
            rows.append('<span id="%s" class="ft-ratio%s">%s%s</span>' % (lid, " ft-quoted" if q else "", tag, e))
        elif q:
            rows.append('<span id="%s" class="ft-quoted">%s%s</span>' % (lid, tag, e))
        else:
            rows.append(e)
    chars = [sum(len(lines[j]) for j in range(x[0], secs[k + 1][0] if k + 1 < len(secs) else len(lines))) for k, x in enumerate(secs)]
    # for the "holding at a glance" box: the questions and the final order in the court's own words, as displayed
    def shown(j, a, b):
        return lines[j][a:b].strip()
    glance = {"questions": [shown(*x) for x in iss[1:]] or ([shown(*iss[0])] if iss else []),
              "answers": hold["answers"], "listed": len(iss) > 1,
              "order": shown(*hold["order"]) if hold["order"] else ""}
    _annotated.glance = glance
    return "\n".join(rows), first_cite, first_law, heads, [dict(line=x[0], kind=x[1], label=x[2], own=x[3], chars=chars[k], issue=(k == iss_in)) for k, x in enumerate(secs)]


def _glance_box(g, outcome):
    """"Holding at a glance": the outcome as nkp.gov.np lists it, the questions the court set itself and its final
    order, each in the court's own words, linked to where the text takes it up. Nothing here is NajirKosh's wording
    except the labels."""
    qs, order = g.get("questions") or [], g.get("order") or ""
    if not qs and not order:
        return ""
    rows = []
    if outcome:
        rows.append('<div class="gl-row"><span class="gl-k"><span lang="ne">परिणाम</span> <span class="en" lang="en">Outcome</span></span>'
                    '<span class="gl-v gl-out" lang="ne">%s</span></div>' % E(outcome))
    if qs:
        lis = []
        for k, q in enumerate(qs):
            if g.get("listed") and k in g["answers"]:
                go = '<a class="gl-go" href="#ans-%d" lang="en">where the court answers it ↓</a>' % k
            elif not g.get("listed") and order:
                go = '<a class="gl-go" href="#final-order" lang="en">the court\'s conclusion ↓</a>'
            else:
                go = '<span class="gl-go none" lang="en">where it is answered isn\'t marked</span>'
            lis.append('<li><span lang="ne">%s</span> %s</li>' % (E(q), go))
        rows.append('<div class="gl-row"><span class="gl-k"><span lang="ne">निर्णयका प्रश्न</span> <span class="en" lang="en">Questions for decision</span></span>'
                    '<ol class="gl-v gl-qs%s">%s</ol></div>' % ("" if g.get("listed") else " single", "".join(lis)))
    if order:
        rows.append('<div class="gl-row"><span class="gl-k"><span lang="ne">अन्तिम आदेश</span> <span class="en" lang="en">Final order</span></span>'
                    '<span class="gl-v"><span lang="ne">%s</span> <a class="gl-go" href="#final-order" lang="en">in the text ↓</a></span></div>' % E(order))
    return ('<details class="vw-glance" open><summary><span lang="ne">निर्णयको सार</span> <span class="en" lang="en">Holding at a glance</span></summary>'
            '%s<p class="gl-note meta" lang="en">The court\'s own words, as published; NajirKosh only finds them and links to where they are in the text.</p></details>'
            % "".join(rows))


def _fact(label_ne, label_en, value):
    if not value:
        return ""
    return '<div><dt><span lang="ne">%s</span> <span lang="en" class="en">%s</span></dt><dd>%s</dd></div>' % (label_ne, label_en, value)


def bulletin_fact(c):
    """The court's own short summary of this judgement in its bulletin, when there is one (nkp/bulletins)."""
    return _fact("बुलेटिन सारांश", "Court's summary", " · ".join(
        '<a href="%s">%s</a>' % (E(b["path"]), E(b["cite"])) for b in c.get("bulletins") or []))


def _uncertain(text):
    return ' <span class="unc" title="%s">uncertain</span>' % E(text)


def _parties_html(line):
    """The heading's party line with "वि." spelled out as विरुद्ध, a little smaller than the names.
    Only the page heading: the copied citation keeps the usual "वि."."""
    a, sep, b = line.partition(" वि. ")
    if not sep:
        return E(line)
    return '%s <span class="vs">विरुद्ध</span> %s' % (E(a), E(b))


# printed and saved-as-PDF judgements: a faint diagonal najirkosh.com on every page (viewer.css .vw-wm, print only).
# A picture (static/watermark.png), not text, so copying or searching the PDF finds only the judgement's own words.


def pdf_name(c):
    """The file name "Download as PDF" suggests (the page title while printing): NKP-2075-10027, ASCII for every phone."""
    bits = ["NKP"] + ([str(c["nkp_year"])] if c.get("nkp_year") else [])
    bits.append(str(c["decision_no"]) if c.get("decision_no") is not None else "case-%d" % c["id"])
    return "-".join(bits)


def _scan_citers(cid, ix):
    """[(cases.id, sure)] of later judgements citing this court-website judgement: a scan has no नि.नं., so only
    those citing it by the parties' names (nkp/namecites.py), newest first like a text judgement's list."""
    from . import db
    try:
        con = db.connect()
        rows = con.execute("SELECT case_id, MAX(sure) FROM name_cites WHERE target=? AND case_id<>? GROUP BY case_id", (cid, cid)).fetchall()
        con.close()
    except Exception:
        return []
    out = [(r[0], bool(r[1])) for r in rows if r[0] in ix["by_id"]]
    out.sort(key=lambda x: -ix["by_id"][x[0]]["order"])
    return out


def render_scan(c):
    """A judgement from the Supreme Court's website: the court's title, its scanned pages, and what links to it."""
    from nkp.scweb import marks, shown
    cid, sc, path, ref = c["id"], c["sc"], case_path(c["id"]), nkp_ref(c)
    ix = index()
    n = sc.get("pages") or 0
    date = E(ne(c["decision_date_bs"])) if c.get("decision_date_bs") else ""
    if date and c.get("decision_date_ad"):
        date += ' <span class="en" lang="en">(%s)</span>' % E(c["decision_date_ad"])
    machine = ' <span class="unc" title="Read by a program from the scanned pages, so some may be missing or wrong. Check the pages.">read by machine</span>'
    facts = "".join([
        _fact("मुद्दा नं.", "Case no.", ", ".join(E(ne(x)) for x in c.get("case_numbers") or [])),
        _fact("मिति", "Decided", date),
        _fact("न्यायाधीश", "Judges", ", ".join('<a href="/search?q=%s">%s</a>' % (_q(j), E(j)) for j in c["judges"]) + machine if c.get("judges") else ""),
        _fact("इजलास", "Bench", E(c["bench"]) + machine if c.get("bench") else ""),
        _fact("स्रोत", "Source", '<a href="%s" target="_blank" rel="noopener">supremecourt.gov.np</a> <span class="en" lang="en">(not in Nepal Kanoon Patrika as far as NajirKosh can tell, so it has no नि.नं.)</span>' % E(c["url"])),
        _fact("पृष्ठ", "Pages", ne(n) if n else ""),
        bulletin_fact(c),
    ])
    # the side lists, in the same order and look as a text judgement's (render_case): Precedents it cites, Later
    # judgements citing it, each with its count, year and (put in by static/viewer.js) a ↓ to where it is cited.
    # Laws it names and Questions for decision were dropped 2026-12-21 (Suyog: the Contents has the questions). A short line under a list says when a program found it (2026-12-21).
    from . import namecites
    refs = []
    for k in c.get("cited") or []:
        if ix["by_dn"].get(k["decision_no"]) and k["decision_no"] not in refs:
            refs.append(k["decision_no"])
    more = [x for x in namecites.targets(cid) if x[0] in ix["by_id"] and x[1] not in refs]     # uncertain, or without a नि.नं.
    citers = _scan_citers(cid, ix)
    names = subjects([ix["by_dn"][d][0] for d in refs] + [x[0] for x in more] + [x[0] for x in citers])

    def case_li(i, sure=True):
        r = ix["by_id"][i]
        y = ' <span class="meta">%s</span>' % E(ne(r["bs"][:4])) if r.get("bs") else ""
        return '<li><a href="%s" data-card="%d"><span class="nn">%s</span> %s</a>%s%s%s</li>' % (
            case_path(i), i, ne(r["dn"] if r["dn"] is not None else ""), E(names.get(i) or ""), _marks(i, ix), y,
            "" if sure else _uncertain("Only the parties' names match"))
    cites_li = [case_li(ix["by_dn"][d][0]) for d in refs] + [case_li(i, sure) for i, d, sure in more]
    citers_li = [case_li(i, sure) for i, sure in citers]
    by_machine = '<p class="meta vw-machine" lang="en">Found by a program in the scanned pages, so some may be missing or wrong.</p>'

    def block(ne_t, en_t, items, note=""):
        if not items:
            return ""
        return ('<section class="vw-list"><h2><span lang="ne">%s</span> <span class="en" lang="en">%s</span> <span class="count">%s</span></h2>'
                '<ul>%s</ul>%s</section>' % (ne_t, en_t, ne(len(items)), "".join(items), note))
    aside = (block("उद्धृत नजिरहरू", "Precedents it cites", cites_li, by_machine)
             + block("पछि उद्धृत गर्ने फैसलाहरू", "Later judgements citing it", citers_li))
    summ = (c.get("principles") or [{}])[0].get("text") or ""
    summ_html = ('<section class="vw-scsum"><h2><span lang="ne">अदालतको वेबसाइटमा लेखिएको सार</span> <span class="en" lang="en">The court website\'s own summary</span></h2>'
                 '<p lang="ne">%s</p></section>' % E(summ)) if summ else ""
    read = shown.text(cid)
    if sc.get("local"):
        pages_html = "".join('<figure id="p-%d"><div class="pg"><img loading="lazy" width="1300" height="1838" src="/court-pdf/%d/%d.jpg" alt="Page %d of the court\'s scanned judgement"></div>'
                             '<figcaption lang="ne">पृष्ठ %s / %s</figcaption></figure>' % (i, cid, i, i, ne(i), ne(n)) for i in range(1, n + 1))
    else:
        pages_html = '<p><a class="btn primary" href="%s" target="_blank" rel="noopener">Read the court\'s PDF ↗</a></p>' % E(c["url"])
    body = pages_html
    if any(read):
        text_html = "".join('<section class="st-page" id="t-%d"><h3 lang="ne">पृष्ठ %s</h3>%s</section>' % (
            i, ne(i), "".join("<p>%s</p>" % E(x) for x in ps) or '<p class="st-none" lang="en">No text could be read on this page.</p>')
            for i, ps in enumerate(read, 1))
        # the pages are here: the button swaps the two in place (static/viewer.js). Otherwise it opens the court's own PDF
        swap = ('<button class="btn primary" type="button" id="scanswap" aria-controls="scanpages scantext" hidden>Show the text</button>' if sc.get("local")
                else '<a class="btn primary" href="%s" target="_blank" rel="noopener">Show the PDF ↗</a>' % E(c["url"]))
        note = ("<b>Text taken from the court's own PDF by a program; it could have mistakes.</b> Quote only from the PDF. […] marks what could not be read." if marks.exact(cid)
                else "<b>Scanned text read by AI; it could be wrong.</b> Check it with the PDF before relying on it or quoting it. […] marks what could not be read.")
        # the pages come first (2026-12-17); static/viewer.js fetches what to mark on them from /api/court-marks
        body = ('<div class="st-bar" lang="en">%s<label class="pg-sw" id="pgsw" hidden title="Laws, sections, cited judgements and questions for decision marked on the pages"><input type="checkbox" id="pgmarks" checked> Highlights</label><span id="dict-slot"></span>%s<button class="btn small" type="button" id="pgtoc" hidden>Contents</button><span class="fs hidden" id="fs" role="group" aria-label="Text size"><button type="button" data-fs="-1" title="Smaller text" aria-label="Smaller text">A−</button><button type="button" data-fs="1" title="Larger text" aria-label="Larger text">A+</button></span></div>'
                '<div id="scantext"%s><p class="vw-note st-note" role="note" lang="en">%s</p><div class="scantext" lang="ne">%s</div></div>'
                '%s' % (swap, '<button class="btn small" type="button" id="pgfind" title="Find a word on the scanned pages (/)" hidden>⌕ Find</button>' if sc.get("local") else "", " hidden" if sc.get("local") else "", note, text_html, '<div id="scanpages">%s</div>' % pages_html if sc.get("local") else ""))
    cite_text = ((c.get("party_line") or "") + ", " if c.get("party_line") else "") + "सर्वोच्च अदालत, " + ref
    head = f"""<article class="judgement scan" data-case="{cid}" data-no="">
<header class="vw-head">
  <p class="eyebrow"><span lang="ne">सर्वोच्च अदालत, नेपाल</span> · <span lang="en">Supreme Court website</span></p>
  <h1>{E(c.get('subject') or '')}</h1>
  <p class="vw-cite">{E(ref)}</p>
  <div class="vw-actions">
    <a class="btn primary" href="{E(c['url'])}" target="_blank" rel="noopener"><span lang="ne">अदालतको PDF</span> <span lang="en" class="en">The court's PDF</span> ↗</a>
    <a class="btn" href="/search#focus=case:{cid}&amp;case={cid}"><span lang="ne">नक्सामा खोल्नुहोस्</span> <span lang="en" class="en">Open in the map</span></a>
    <button class="btn" type="button" id="copycite" data-cite="{E(cite_text)}" hidden><span lang="en">Copy citation</span></button>
  </div>
</header>
<dl class="vw-facts">{facts}</dl>
{summ_html}
<div class="vw-grid">
<section class="vw-text vw-scan" aria-labelledby="h-text">
  <h2 id="h-text"><span lang="ne">फैसला</span> <span class="en" lang="en">The judgement</span></h2>
  {body}
  <p class="vw-source" lang="en">The PDF is the one published by the Supreme Court of Nepal on <a href="{E(c['url'])}" target="_blank" rel="noopener">supremecourt.gov.np</a>. NajirKosh searches the scanned text; quote only from the PDF.</p>
</section>
<aside class="vw-side">{aside}</aside>
</div>
</article>
<script defer src="/static/pdfnotes.js?v={_asset_v('pdfnotes.js')}"></script>
<script defer src="/static/scanfind.js?v={_asset_v('scanfind.js')}"></script>"""
    desc = cut(summ or c.get("subject") or "")
    work = {"@context": "https://schema.org", "@type": "CreativeWork", "name": c.get("subject") or ref, "identifier": ref,
            "url": site_url() + path, "inLanguage": "ne", "author": COURT, "isBasedOn": c["url"]}
    return frame(path, "%s | %s | नजिरकोश NajirKosh" % (cut(c.get("party_line") or c.get("subject") or "", 70), ref), desc, head,
                 crumbs=[("सर्वोच्च अदालतको वेबसाइट", path)], ld=[work], og_type="article")


def _later_box(rows):
    """The warning that a later full or larger bench decided on this judgement's question (nkp/laterbench.py)."""
    if not rows:
        return ""
    subj, out = subjects([x["id"] for x in rows]), []
    for x in rows:
        quote = ('<blockquote lang="ne">%s <a class="gl-go" href="%s" lang="en">read it there ↗</a></blockquote>' % (E(x["quote"]), E(x["spot"]))) if x["quote"] else ""
        out.append('<li class="lb-%s"><p class="lb-what"><span lang="ne">%s</span> <span class="en" lang="en">%s</span>%s</p>'
                   '<p class="lb-case"><a href="%s" data-card="%d"><span class="nn">नि.नं. %s</span> %s</a> <span class="meta">%s</span></p>%s%s</li>' % (
                       x["say"], E(x["ne"]), E(x["en"]), _uncertain(x["note"]) if x["unsure"] else "",
                       E(x["path"]), x["id"], ne(x["no"]), E(subj.get(x["id"]) or ""), E(ne(x["date"] or "")), quote,
                       '<p class="lb-note" lang="en">%s</p>' % E(x["note"]) if x["note"] else ""))
    return '<aside class="vw-later" aria-label="Later bench on the same question"><ul>%s</ul></aside>\n' % "".join(out)


def _overrules_box(rows):
    """On the later judgement: the earlier rulings it overruled or disagreed with (nkp/laterbench.py)."""
    if not rows:
        return ""
    subj = subjects([x["id"] for x in rows])
    return '<aside class="vw-later vw-over" aria-label="Earlier rulings this judgement overruled"><ul>%s</ul></aside>\n' % "".join(
        '<li><p class="lb-what"><span lang="ne">%s</span> <span class="en" lang="en">%s</span></p><p class="lb-case"><a href="%s" data-card="%d">'
        '<span class="nn">नि.नं. %s</span> %s</a> <span class="meta">%s</span>%s</p></li>' % (
            E(x["ne"]), E(x["en"]), E(x["path"]), x["id"], ne(x["no"]), E(subj.get(x["id"]) or ""), E(ne(x["date"] or "")),
            ' <a class="gl-go" href="%s" lang="en">read where ↓</a>' % E(x["spot"]) if x["spot"] else "") for x in rows)


def _old_box(rows):
    """The laws its headnote names that were replaced since (nkp/oldlaws.py); a new law's name opens its official text."""
    if not rows:
        return ""
    many = len(rows) > 1
    return ('<aside class="vw-later vw-oldlaw" aria-label="Laws since replaced"><p class="lb-what"><span lang="ne">यस नजिरको सिद्धान्तमा उल्लेख भएको कानून पछि बदलिएको छ।</span> '
            '<span class="en" lang="en">The headnote names %s since been replaced. Check whether the rule is still the same.</span></p><ul>%s</ul></aside>\n') % (
        "laws that have" if many else "a law that has",
        "".join('<li title="%s"><b lang="ne">%s</b> <span lang="en">%s</span> %s%s</li>' % (
            E(ne(r["tip"])), E(r["law"]), E(r["en"]),
            ", ".join('<span class="ft-law act" role="button" tabindex="0" data-law="act" data-new="1" data-v="%s" lang="ne">%s</span>' % (E(b["v"]), E(b["t"])) for b in r["by"]),
            "" if r["sure"] else _uncertain(ne(r["tip"]))) for r in rows))


def _marks(cid, ix=None):
    """Beside a judgement in a list: overruled or disagreed with (red), and a law in its headnote since replaced (grey)."""
    return laterbench.mark_html(cid, ix) + ne(oldlaws.mark_html(cid))


def _cite_warn(cid):
    """Beside Copy citation, on a ruling a later bench overruled or disagreed with."""
    m = laterbench.mark(cid)
    return '<span class="citewarn lbm-%s" lang="en">Before citing: %s</span>' % (m["say"], E(ne(m["tip"][0].lower() + m["tip"][1:]))) if m else ""


def render_case(c, row_to_case=None):
    """The whole judgement viewer page for one full case record (app.row_to_case(..., full=True))."""
    if c.get("sc"):
        return render_scan(c)
    ix = index()
    cid, dn = c["id"], c.get("decision_no")
    path = case_path(cid)
    subject = c.get("subject") or ""
    ref = nkp_ref(c)
    flags = c.get("flags") or {}
    text_html, first_cite, first_law, heads, secs = _annotated(c)
    if c.get("brackets_fixed"):          # brackets.shown() writes a colon and a space for स्
        text_html = re.sub("([:-]) {2,}", r"\1 ", text_html)
    glance_html = _glance_box(_annotated.glance, c.get("site_outcome") or "")

    # headnote principles: not shown on this page (2026-12-08); still used for the page description below
    prins = c.get("principles") or []

    # facts
    date = ""
    if c.get("decision_date_bs"):
        date = E(ne(c["decision_date_bs"])) + (' <span class="en" lang="en">(%s)</span>' % E(c["decision_date_ad"]) if c.get("decision_date_ad") else "")
        if flags.get("date"):
            date += _uncertain("The decision date on the page looks wrong")
    bench = E(c.get("bench_type") or c.get("bench") or "")
    judges = ", ".join('<a href="/search?q=%s">%s</a>' % (_q(j), E(j)) for j in c.get("judges") or [])
    ctype = " · ".join(E(x) for x in [c.get("site_case_type"), c.get("procedure")] if x)
    if c.get("category_basis") == "uncertain":
        ctype += _uncertain("The case type is a guess from the headnote")
    nums = ", ".join(E(x) for x in c.get("case_numbers") or [])
    nkp = ""
    if c.get("nkp_year"):
        nkp = '<a href="/nkp/%d/%d">ने.का.प. %s, अङ्क %s%s</a>%s' % (
            c["nkp_year"], c.get("nkp_issue") or 0, ne(c["nkp_year"]), ne(c.get("nkp_issue") or ""),
            " (%s)" % E(c["nkp_month_name"]) if c.get("nkp_month_name") else "",
            ", भाग %s" % ne(c["nkp_volume"]) if c.get("nkp_volume") else "")
    shared = len(ix["by_dn"].get(dn, [])) > 1 if dn is not None else False
    dn_html = E(ne(dn)) if dn is not None else ""
    if shared:
        dn_html += _uncertain("Another judgement carries the same नि.नं.") + ' <a href="/case/%d">both</a>' % dn
    facts = "".join([
        _fact("नि.नं.", "Decision no.", dn_html),
        _fact("प्रकाशन", "Published in", nkp),
        _fact("फैसला मिति", "Decided", date),
        _fact("इजलास", "Bench", bench),
        _fact("न्यायाधीश", "Judges", judges),
        _fact("मुद्दा", "Case type", ctype),
        _fact("मुद्दा नं.", "Case no.", nums),
    ])
    facts += _fact("अदालतको प्रति", "Court's own copy", " · ".join(
        '<a href="%s" target="_blank" rel="noopener">PDF, supremecourt.gov.np ↗</a>' % E(u) for u in c.get("court_pdf") or []))
    facts += bulletin_fact(c)
    out = _fact("परिणाम", "Outcome", E(c.get("site_outcome") or ""))
    if out and 'gl-out' in glance_html:     # shown in "Holding at a glance" instead; still printed (that box isn't)
        out = out.replace("<div>", '<div class="fact-dup">', 1)
    facts += out

    # side lists: what it cites, who cites it, the laws it relies on
    cited_refs = []
    seen = set()
    for r in c.get("cited") or []:
        d = r.get("decision_no")
        if d is None or d in seen or d == dn:
            continue
        seen.add(d)
        cited_refs.append(d)
    citer_ids = ix["citers"].get(dn, []) if dn is not None else []
    names = subjects([i for d in cited_refs for i in ix["by_dn"].get(d, [])[:1]] + citer_ids[:200])

    def case_li(cid2, jump=None):
        r = ix["by_id"][cid2]
        y = ' <span class="meta">%s</span>' % E(ne(r["bs"][:4])) if r.get("bs") else ""
        j = ' <a class="jump" href="#%s" title="Where it is cited in this text">↓</a>' % jump if jump else ""
        return '<li><a href="%s" data-card="%d"><span class="nn">%s</span> %s</a>%s%s%s</li>' % (
            case_path(cid2), cid2, ne(r["dn"] if r["dn"] is not None else ""), E(names.get(cid2) or ""), _marks(cid2, ix), y, j)

    cites_li = []
    for d in cited_refs:
        ids = ix["by_dn"].get(d)
        if ids:
            cites_li.append(case_li(ids[0], first_cite.get(d)))
        else:
            cites_li.append('<li><span class="nn">%s</span> <span class="meta" lang="en">not in NajirKosh yet</span></li>' % ne(d))
    # cited by the parties' names, but not surely this judgement (or one without a नि.नं.): listed here, not counted
    for x in (c.get("marks") or {}).get("cites") or []:
        if x.get("by") == "name" and x["cid"] in ix["by_id"] and (x["dn"] or "id%d" % x["cid"]) not in seen:
            seen.add(x["dn"] or "id%d" % x["cid"])
            names.update(subjects([x["cid"]]))
            li = case_li(x["cid"], first_cite.get(x["dn"] or "id%d" % x["cid"]))
            if not x["sure"]:
                li = li.replace("</li>", _uncertain("Only the parties' names match") + "</li>")
            cites_li.append(li)
    used = c.get("used") or {"sum": [], "of": {}}      # how each later judgement used it (nkp/goodlaw.py)
    citers_li = []
    for i in citer_ids[:200]:
        u, li = used["of"].get(i), case_li(i)
        if u:
            li = li[:-5] + ' <button type="button" class="usedtag us-%s" data-used="%d/%d" title="%s" lang="en">%s</button></li>' % (u[0], dn, i, E(u[2]), E(u[1]))
        citers_li.append(li)
    used_html = ""
    if used["sum"]:
        left = len(citer_ids) - len(used["of"])
        used_html = ('<p class="usedsum" lang="en">Used by %s later judgement%s: %s%s. <span class="meta">Labels are made by a program from the wording. Click one to read the sentence.</span></p>' % (
            ne(len(citer_ids)), "" if len(citer_ids) == 1 else "s", ", ".join('<span class="us-%s">%s <b>%s</b></span>' % (k, E(en), ne(n)) for k, en, n in used["sum"]),
            ", scanned and not read <b>%s</b>" % ne(left) if left > 0 else ""))
    nxt = related(cid)
    next_html = ""
    if nxt:
        nn_names = subjects([o for o, _, _ in nxt])
        lis = []
        for o, nc, nl in nxt:
            r = ix["by_id"][o]
            why = []
            if nc:
                why.append("%d precedent%s both cite" % (nc, "s" if nc > 1 else ""))
            if nl:
                why.append("%d act%s and sections in common" % (nl, "s" if nl > 1 else ""))
            lis.append('<li><a href="%s" data-card="%d"><span class="nn">%s</span> %s</a>%s <span class="meta">%s</span>'
                       '<span class="why" lang="en">%s</span></li>'
                       % (case_path(o), o, ne(r["dn"] if r["dn"] is not None else ""), E(nn_names.get(o) or ""), _marks(o, ix),
                          E(ne((r["bs"] or "")[:4])), E(" · ".join(why))))
        next_html = ('<section class="vw-next" aria-labelledby="h-next"><h2 id="h-next"><span lang="ne">अब पढ्नुहोस्</span> '
                     '<span class="en" lang="en">Read next</span></h2><p class="meta" lang="en">Judgements that rely on the same '
                     'precedents and laws as this one.</p><ul>%s</ul></section>' % "".join(lis))
    more = len(citer_ids) - 200
    def block(ne_t, en_t, items, extra="", top=""):
        if not items:
            return ""
        return ('<section class="vw-list"><h2><span lang="ne">%s</span> <span class="en" lang="en">%s</span> <span class="count">%s</span></h2>'
                '%s<ul>%s</ul>%s</section>' % (ne_t, en_t, ne(len(items) + (max(more, 0) if extra else 0)), top, "".join(items), extra))
    more_html = ('<p class="meta"><a href="/search#case=%d">+%s more in the map</a></p>' % (cid, ne(more))) if more > 0 else ""
    # the reading outline: the judgement's parts, a click away; viewer.js shows it to readers whose plan has it
    # (Student, Pro, admins; the local app always), ticks the parts read and keeps the place
    toc = ""
    if len(secs) > 1:
        lis = []
        for k, x in enumerate(secs):
            if x["own"]:
                lab = '<span class="own" lang="ne">%s</span>' % E(ne(x["label"]))
            else:
                a, b = SEC_LABELS[x["kind"]]
                lab = '<span lang="ne">%s</span> <span class="en" lang="en">%s</span>' % (a, b)
            lis.append('<li class="k-%s" data-k="%d" data-chars="%d"><a href="#s-%d">%s</a></li>' % (x["kind"], k, x["chars"], k, lab))
            if x.get("issue"):
                lis.append('<li class="k-issue"><a href="#q-issue"><span lang="ne">निर्णयका प्रश्न</span> '
                           '<span class="en" lang="en">Questions for decision</span></a></li>')
        toc = ('<nav class="vw-toc" aria-labelledby="h-toc" hidden><h2 id="h-toc"><span lang="ne">विषयसूची</span> <span class="en" lang="en">Contents</span></h2>'
               '<ol>%s</ol><p class="vw-tocnote meta" lang="en">Parts with an English name are NajirKosh\'s labels; the rest are the judgement\'s own headings.</p></nav>') % "".join(lis)
    aside = (toc + block("उद्धृत नजिरहरू", "Precedents it cites", cites_li)
             + block("पछि उद्धृत गर्ने फैसलाहरू", "Later judgements citing it", citers_li, more_html, used_html))

    # jump links inside the text
    jumps = []
    if any(x.get("issue") for x in secs):
        jumps.append('<a href="#q-issue" class="j-issue">Questions for decision</a>')
    if heads:
        jumps.append(" · ".join('<a href="#%s">Headnote %s</a>' % (lid, ne(n)) for lid, n in heads))
    jump_html = '<p class="vw-jumps" lang="en">%s</p>' % " · ".join(jumps) if jumps else ""

    nv = ""
    if c.get("not_verbatim"):
        nv = ('<p class="vw-note" lang="en">This copy could not be matched word for word to nkp.gov.np\'s page; '
              'read the original for the exact wording.</p>')
    cite_text = ((c.get("party_line") or "") + ", " if c.get("party_line") else "") + ref
    cinf = (" data-const='%s'" % E(json.dumps(c["const_inf"], ensure_ascii=False))) if c.get("const_inf") else ""
    head = f"""<article class="judgement" data-case="{cid}" data-no="{E(str(dn if dn is not None else ''))}"{cinf}>
<header class="vw-head">
  <p class="eyebrow"><span lang="ne">सर्वोच्च अदालत, नेपाल</span> · <span lang="en">Supreme Court of Nepal</span></p>
  <h1>{E(subject)}</h1>
  <p class="vw-cite">{E(ref)} <span class="en" lang="en">(NKP {E(str(c.get('nkp_year') or ''))}{', Issue ' + E(str(c['nkp_issue'])) if c.get('nkp_issue') else ''}, Decision No. {E(str(dn if dn is not None else ''))})</span></p>
  {'<p class="vw-parties">%s</p>' % _parties_html(c['party_line']) if c.get('party_line') else ''}
  <div class="vw-actions">
    <a class="btn primary" href="{E(c['url'])}" target="_blank" rel="noopener"><span lang="ne">nkp.gov.np मा हेर्नुहोस्</span> <span lang="en" class="en">View on nkp.gov.np</span> ↗</a>
    <a class="btn" href="/search#focus=case:{cid}&amp;case={cid}"><span lang="ne">नक्सामा खोल्नुहोस्</span> <span lang="en" class="en">Open in the map</span></a>
    <button class="btn" type="button" id="copycite" data-cite="{E(cite_text)}" hidden><span lang="en">Copy citation</span></button>
    <button class="btn" type="button" id="pdfbtn" data-file="{E(pdf_name(c))}" hidden title="Opens your browser's print window: choose &quot;Save as PDF&quot;"><span lang="ne">PDF डाउनलोड</span> <span lang="en" class="en">Download as PDF</span></button>{_cite_warn(cid)}
  </div>
  <img class="vw-wm" alt="" aria-hidden="true" src="/static/watermark.png?v={_asset_v('watermark.png')}">
  <p class="vw-printsrc" lang="en">Text as published by the Supreme Court of Nepal on nkp.gov.np: {E(c['url'])}<br>NajirKosh: {E(site_url() + path)}</p>
</header>
{_later_box(c.get("later_bench"))}{_overrules_box(c.get("overrules"))}{_old_box(c.get("old_note"))}<dl class="vw-facts">{facts}</dl>
{glance_html}
<div class="vw-grid">
<section class="vw-text" aria-labelledby="h-text">
  <div class="vw-texthead">
    <h2 id="h-text"><span lang="ne">पूर्ण पाठ</span> <span class="en" lang="en">Full judgement</span></h2>
    <input type="checkbox" id="ann" class="ann-box" checked>
    <label for="ann" class="ann-switch" title="Links to cited judgements, marked acts and sections, headnote and party lines, and quoted-by tags"><span class="knob" aria-hidden="true"></span><span lang="en">Annotations</span></label>
    <script>if (localStorage.getItem("najirkosh-ann") === "off") document.getElementById("ann").checked = false;</script>
    <span class="vw-tools"><span id="dict-slot"></span><span class="fs hidden" id="fs" role="group" aria-label="Text size"><button type="button" data-fs="-1" title="Smaller text" aria-label="Smaller text">A−</button><button type="button" data-fs="1" title="Larger text" aria-label="Larger text">A+</button></span></span>
    {jump_html}
    <div class="fulltext">{text_html}</div>
  </div>
  {nv}
  <p class="vw-source" lang="en">Text as published by the Supreme Court of Nepal on <a href="{E(c['url'])}" target="_blank" rel="noopener">nkp.gov.np</a>{', with the English words and punctuation its page garbles put right' if c.get('brackets_fixed') else ''}.<span class="vw-annnote"> Annotations are NajirKosh's own aids, not the court's words.</span></p>
  {next_html}
</section>
<aside class="vw-side">{aside}</aside>
</div>
</article>"""

    first = prins[0].get("text") if prins and not prins[0].get("unmatched") else (c.get("key_principle") or "")
    desc = cut(first) if first else cut("%s। %s, सर्वोच्च अदालत, नेपाल।" % (c.get("party_line") or subject, ref))
    title = "%s | %s (NKP %s) | नजिरकोश NajirKosh" % (subject, ref, dn if dn is not None else "")
    work = {"@context": "https://schema.org", "@type": "CreativeWork", "name": subject, "headline": subject,
            "identifier": ref, "url": site_url() + path, "inLanguage": "ne", "author": COURT,
            "isBasedOn": c["url"], "isPartOf": {"@type": "PublicationIssue", "name": "नेपाल कानून पत्रिका (Nepal Kanoon Patrika)",
                                               **({"issueNumber": str(c["nkp_issue"])} if c.get("nkp_issue") else {})}}
    if c.get("decision_date_ad") and not flags.get("date"):
        work["dateCreated"] = c["decision_date_ad"]
    if first:
        work["abstract"] = first
    crumbs = [("ने.का.प.", "/nkp")]
    if c.get("nkp_year"):
        crumbs.append((ne(c["nkp_year"]), "/nkp/%d" % c["nkp_year"]))
        if c.get("nkp_issue"):
            crumbs.append(("अङ्क " + ne(c["nkp_issue"]), "/nkp/%d/%d" % (c["nkp_year"], c["nkp_issue"])))
    crumbs.append(("नि.नं. " + ne(dn if dn is not None else ""), path))
    return frame(path, title, desc, head, crumbs=crumbs, ld=[work], og_type="article")


def render_shared(dn):
    """/case/<नि.नं.> when two judgements carry the same number: both, each with its own page."""
    ix = index()
    ids = ix["by_dn"][dn]
    names = subjects(ids)
    lis = "".join('<li><a href="%s"><span class="nn">%s</span> %s</a>%s <span class="meta">%s</span></li>' % (
        case_path(i), ne(dn), E(names.get(i) or ""), _marks(i, ix), E(ne(ix["by_id"][i]["bs"] or ""))) for i in ids)
    body = ('<header class="vw-head"><h1>नि.नं. %s</h1><p class="vw-note" lang="en">nkp.gov.np lists %d judgements under this '
            'decision number. Pick one.</p></header><ul class="vw-cases">%s</ul>' % (ne(dn), len(ids), lis))
    return frame("/case/%d" % dn, "नि.नं. %s (NKP %d) | नजिरकोश NajirKosh" % (ne(dn), dn),
                 "Judgements published as नि.नं. %s in Nepal Kanoon Patrika." % ne(dn), body, robots="noindex, follow")


# ---------------------------------------------------------------- browse pages
def render_years():
    ix = index()
    years = {}
    for (y, i), iss in ix["issues"].items():
        years.setdefault(y, 0)
        years[y] += len(iss["ids"])
    lis = "".join('<li><a href="/nkp/%d"><b>%s</b> <span class="meta">%s फैसला</span></a></li>' % (y, ne(y), ne(n))
                  for y, n in sorted(years.items(), reverse=True))
    body = ('<header class="vw-head"><p class="eyebrow"><span lang="ne">सर्वोच्च अदालत, नेपाल</span> · <span lang="en">Supreme Court of Nepal</span></p>'
            '<h1>नेपाल कानून पत्रिका</h1><p class="vw-cite"><span lang="en">Nepal Kanoon Patrika: every year in NajirKosh, %d judgements of the '
            'Supreme Court of Nepal</span></p></header><ul class="vw-years">%s</ul>' % (len(ix["by_id"]), lis))
    return frame("/nkp", "नेपाल कानून पत्रिका: सबै वर्ष | Nepal Kanoon Patrika, Supreme Court of Nepal decisions | नजिरकोश NajirKosh",
                 "सर्वोच्च अदालतका नजिर, नेपाल कानून पत्रिका वर्ष र अङ्क अनुसार। Supreme Court of Nepal judgements published in Nepal Kanoon Patrika, by year and issue.",
                 body, crumbs=[("ने.का.प.", "/nkp")])


def render_year(y):
    ix = index()
    iss = sorted((v for (yy, i), v in ix["issues"].items() if yy == y), key=lambda v: v["issue"])
    if not iss:
        return None
    lis = "".join('<li><a href="/nkp/%d/%d"><b>अङ्क %s</b> <span class="meta">%s%s · %s फैसला</span></a></li>' % (
        y, v["issue"], ne(v["issue"]), E(v["month"] or ""), ", भाग %s" % ne(v["volume"]) if v.get("volume") else "", ne(len(v["ids"])))
        for v in iss)
    body = ('<header class="vw-head"><h1>नेपाल कानून पत्रिका %s</h1><p class="vw-cite"><span lang="en">Nepal Kanoon Patrika %d: %d issues, '
            'Supreme Court of Nepal decisions</span></p></header><ul class="vw-years">%s</ul>' % (ne(y), y, len(iss), lis))
    return frame("/nkp/%d" % y, "नेपाल कानून पत्रिका %s | NKP %d, Supreme Court of Nepal decisions | नजिरकोश NajirKosh" % (ne(y), y),
                 "ने.का.प. %s का सबै अङ्क र सर्वोच्च अदालतका फैसला। Nepal Kanoon Patrika %d: every issue and judgement." % (ne(y), y),
                 body, crumbs=[("ने.का.प.", "/nkp"), (ne(y), "/nkp/%d" % y)])


def render_issue(y, i):
    ix = index()
    v = ix["issues"].get((y, i))
    if not v:
        return None
    ids = sorted(v["ids"], key=lambda c: (ix["by_id"][c]["dn"] or 0))
    names = subjects(ids)
    lis = "".join('<li><a href="%s"><span class="nn">%s</span> %s</a>%s <span class="meta">%s</span></li>' % (
        case_path(c), ne(ix["by_id"][c]["dn"] if ix["by_id"][c]["dn"] is not None else ""), E(names.get(c) or ""), _marks(c, ix),
        E(ne(ix["by_id"][c]["bs"] or ""))) for c in ids)
    month = " (%s)" % v["month"] if v.get("month") else ""
    body = ('<header class="vw-head"><h1>नेपाल कानून पत्रिका %s, अङ्क %s%s</h1><p class="vw-cite"><span lang="en">Nepal Kanoon Patrika %d, '
            'Issue %d: %d Supreme Court of Nepal decisions</span></p></header><ul class="vw-cases">%s</ul>'
            % (ne(y), ne(i), E(month), y, i, len(ids), lis))
    return frame("/nkp/%d/%d" % (y, i),
                 "नेपाल कानून पत्रिका %s अङ्क %s | NKP %d Issue %d, Supreme Court of Nepal decisions | नजिरकोश NajirKosh" % (ne(y), ne(i), y, i),
                 "ने.का.प. %s, अङ्क %s%s मा प्रकाशित सर्वोच्च अदालतका %s फैसला। Nepal Kanoon Patrika %d, Issue %d." % (
                     ne(y), ne(i), month, ne(len(ids)), y, i),
                 body, crumbs=[("ने.का.प.", "/nkp"), (ne(y), "/nkp/%d" % y), ("अङ्क " + ne(i), "/nkp/%d/%d" % (y, i))])


# ---------------------------------------------------------------- the welcome page's head
def home_head(page_html):
    """The welcome page (/) as search engines should know the site: its one address, and who and what NajirKosh is
    (WebSite + Organization: Google takes the site's name in results from these)."""
    base = site_url()
    site = {"@context": "https://schema.org", "@type": "WebSite", "name": "NajirKosh",
            "alternateName": ["नजिरकोश", "Najir Kosh", "najirkosh.com"], "url": base + "/", "inLanguage": ["ne", "en"],
            "description": "Supreme Court of Nepal judgements published in Nepal Kanoon Patrika (नेपाल कानून पत्रिका), "
                           "searchable in Nepali, romanized Nepali and English, with the citations between them mapped.",
            "potentialAction": {"@type": "SearchAction", "target": base + "/search?q={q}", "query-input": "required name=q"}}
    org = {"@context": "https://schema.org", "@type": "Organization", "name": "NajirKosh", "alternateName": "नजिरकोश",
           "url": base + "/"}
    head = ('<link rel="canonical" href="%s/">\n<meta property="og:site_name" content="NajirKosh नजिरकोश">\n'
            '<meta property="og:type" content="website">\n<meta property="og:url" content="%s/">\n'
            '<meta property="og:title" content="नजिरकोश NajirKosh - सर्वोच्च अदालतका नजिर | Supreme Court of Nepal cases">\n'
            % (E(base), E(base)))
    head += "".join('<script type="application/ld+json">%s</script>\n' % json.dumps(x, ensure_ascii=False) for x in (site, org))
    return page_html.replace("</head>", head + "</head>", 1)


# ---------------------------------------------------------------- sitemap and robots
def sitemap_index():
    base = site_url()
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            '<sitemap><loc>%s/sitemaps/pages.xml</loc></sitemap>\n<sitemap><loc>%s/sitemaps/cases.xml</loc></sitemap>\n'
            '</sitemapindex>\n' % (base, base))


def _urlset(paths):
    base = site_url()
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join("<url><loc>%s%s</loc></url>\n" % (base, E(p)) for p in paths) + "</urlset>\n")


def sitemap_pages():
    ix = index()
    paths = ["/", "/about", "/manual", "/nkp"]
    paths += ["/nkp/%d" % y for y in sorted({y for y, i in ix["issues"]}, reverse=True)]
    paths += ["/nkp/%d/%d" % k for k in sorted(ix["issues"], reverse=True)]
    return _urlset(paths)


_sm = {"key": None}


def sitemap_cases():
    ix = index()
    key = (ix["key"], site_url())
    if _sm["key"] != key:
        ids = sorted(ix["by_id"], key=lambda c: -ix["by_id"][c]["order"])
        _sm.update({"key": key, "xml": gzip.compress(_urlset(case_path(c, ix) for c in ids).encode("utf-8"), 6)})
    return gzip.decompress(_sm["xml"])


PRIVATE = ("/api/", "/admin", "/pay/", "/bill/", "/student-id/")
NOINDEX = ("/search", "/notes", "/login", "/signup", "/forgot", "/reset/", "/verify/", "/account", "/missing-laws", "/logout")


def robots_txt():
    return ("User-agent: *\n" + "".join("Disallow: %s\n" % p for p in PRIVATE) + "Allow: /\n\nSitemap: %s/sitemap.xml\n" % site_url())


# ---------------------------------------------------------------- building every page ahead (the website)
def full_case(cid):
    con = db.connect()
    r = con.execute("SELECT *, (SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases WHERE id=?",
                    (cid,)).fetchone()
    con.close()
    return CTX["row_to_case"](r, full=True) if r else None


def build_all(pause=0.0):
    """Make every page not yet kept (python -m nkp.pages build). On the website it runs as its own low-priority
    process after the app has warmed up (start_prebuild), so a crawler reading thousands of pages gets kept files and
    searches are not slowed by pages being made. Returns how many pages it made."""
    import time
    import app as _app          # noqa: F401  (registers the routes and the frame's footer)
    ix = index()
    made = 0
    with _app.app.test_request_context("/"):
        d = _cache_dir()
        # one builder at a time (a restart while one runs would start a second): a lock file, taken over after 3 hours
        lock = os.path.join(d, "BUILDING")
        try:
            if time.time() - os.path.getmtime(lock) < 3 * 3600:
                print("another page build is running", flush=True)
                return 0
        except OSError:
            pass
        with open(lock, "w") as f:
            f.write(str(os.getpid()))
        try:
            return made + _build_jobs(ix, d, pause)
        finally:
            try:
                os.remove(lock)
            except OSError:
                pass


def _build_jobs(ix, d, pause):
    import time
    made = 0
    if True:
        def need(name):
            return not os.path.exists(os.path.join(d, name + ".html.gz"))
        jobs = [("nkp", render_years)]
        jobs += [("nkp-%d" % y, (lambda y=y: render_year(y))) for y in sorted({y for y, i in ix["issues"]})]
        jobs += [("nkp-%d-%d" % k, (lambda k=k: render_issue(*k))) for k in sorted(ix["issues"])]
        jobs += [("shared-%d" % dn, (lambda dn=dn: render_shared(dn))) for dn, ids in ix["by_dn"].items() if len(ids) > 1]
        order = sorted(ix["by_id"], key=lambda c: -ix["by_id"][c]["order"])
        jobs += [("case-%d" % c, (lambda c=c: render_case(full_case(c)))) for c in order]
        for name, fn in jobs:
            if _cache_dir() != d or _cache_state["key"] != _cache_key():
                break               # new data or code arrived meanwhile: the next start builds again
            if need(name):
                try:
                    cached(name, fn)
                    made += 1
                except Exception as e:
                    print("page %s: %s" % (name, e), flush=True)
                if pause:
                    time.sleep(pause)
    return made


def start_prebuild(delay_until_warm=True):
    """Start build_all in its own process at low priority, once the app's own background builds are done."""
    import subprocess
    import sys
    import time

    def run():
        if delay_until_warm:
            from . import payload
            for _ in range(1800):
                if payload._state.get("warm"):
                    break
                time.sleep(2)
        kw = {}
        if hasattr(os, "nice"):
            kw["preexec_fn"] = lambda: os.nice(15)
        root = os.path.dirname(HERE)
        try:
            subprocess.run([sys.executable, "-m", "nkp.pages", "build"], cwd=root, **kw)
        except Exception as e:
            print("page prebuild failed: %s" % e, flush=True)
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- routes
def _num(s):
    s = (s or "").strip().translate(LATIN)
    return int(s) if s.isdigit() else None


def register(app, row_to_case, footer=None, donate=None, hosted=None):
    CTX.update({"footer": footer or (lambda: ""), "donate": donate or (lambda: ""), "hosted": hosted,
                "row_to_case": row_to_case})

    @app.before_request
    def _www():
        host = request.host or ""
        if host.startswith("www."):
            u = request.url.replace("//" + host, "//" + host[4:], 1)
            site = os.environ.get("NAJIRKOSH_SITE_URL", "")
            if site.startswith("https://") and u.startswith("http://"):
                u = "https://" + u[len("http://"):]     # straight to https, not via a second redirect
            return redirect(u, 301)

    @app.after_request
    def _robots_header(resp):
        p = request.path
        if p.startswith(NOINDEX) or p.startswith(PRIVATE):
            resp.headers["X-Robots-Tag"] = "noindex, follow"
        return resp

    @app.route("/case/<slug>")
    def case_page(slug):
        ix = index()
        m = re.fullmatch(r"n-(\d+)", slug)
        if m:
            cid = int(m.group(1))
        else:
            m = re.fullmatch(r"([0-9०-९]+)(?:-(\d+))?", slug)
            if not m:
                abort(404)
            dn = _num(m.group(1))
            ids = ix["by_dn"].get(dn)
            if not ids:
                abort(404)
            if m.group(2):
                cid = int(m.group(2))
                if cid not in ids:
                    abort(404)
            elif len(ids) > 1:
                if slug != str(dn):
                    return redirect("/case/%d" % dn, 301)
                return send_page(cached("shared-%d" % dn, lambda: render_shared(dn)))
            else:
                cid = ids[0]
        want = case_path(cid)
        if not want:
            from .scweb import shown
            to = shown.moved(cid) if shown.is_sc(cid) else None      # NKP has published it since
            if to and case_path(to):
                return redirect(case_path(to), 301)
            abort(404)
        if request.path != want:
            return redirect(want, 301)
        return send_page(cached("case-%d" % cid, lambda: render_case(full_case(cid))))

    @app.route("/c/<int:cid>")
    def case_by_id(cid):
        p = case_path(cid)
        if not p:
            from .scweb import shown
            to = shown.moved(cid) if shown.is_sc(cid) else None      # NKP has published it since
            p = case_path(to) if to else None
        if not p:
            abort(404)
        q = request.query_string.decode("ascii", "ignore")      # ?hl=: the words to mark there
        return redirect(p + ("?" + q if q else ""), 301)

    @app.route("/notes")
    def my_notes():
        """My notes: every highlight and note the reader has made, by judgement (static/reader.js fills it in)."""
        body = ('<section class="mynotes"><h1><span lang="ne">मेरा टिप्पणी</span> <span class="en" lang="en">My notes</span></h1>'
                '<p class="meta" lang="en">Your highlights and notes in judgements, newest first. Select words in any '
                'judgement to highlight them or add a note.</p><div id="mynotes" class="mn-list"><p class="meta">Loading…</p></div></section>')
        html = frame("/notes", "My notes | नजिरकोश NajirKosh", "Your highlights and notes in judgements.", body,
                     crumbs=[("My notes", "/notes")], robots="noindex, nofollow")
        resp = Response(html, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-store, private"
        return resp

    @app.route("/case")
    def case_by_query():
        dn = _num(request.args.get("ni") or request.args.get("no"))
        p = dn_path(dn) if dn is not None else None
        if not p:
            abort(404)
        return redirect(p, 301)

    @app.route("/nkp")
    def nkp_years():
        return send_page(cached("nkp", render_years))

    @app.route("/nkp/<int:y>")
    def nkp_year(y):
        if not any(yy == y for yy, i in index()["issues"]):
            abort(404)
        return send_page(cached("nkp-%d" % y, lambda: render_year(y)))

    @app.route("/nkp/<int:y>/<int:i>")
    def nkp_issue(y, i):
        if (y, i) not in index()["issues"]:
            abort(404)
        return send_page(cached("nkp-%d-%d" % (y, i), lambda: render_issue(y, i)))

    def xml(body):
        resp = Response(body, mimetype="application/xml")
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/sitemap.xml")
    def sitemap():
        return xml(sitemap_index())

    @app.route("/sitemaps/pages.xml")
    def sitemap_p():
        return xml(sitemap_pages())

    @app.route("/sitemaps/cases.xml")
    def sitemap_c():
        return xml(sitemap_cases())

    @app.route("/robots.txt")
    def robots():
        resp = Response(robots_txt(), mimetype="text/plain")
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/api/viewer/card/<int:cid>")
    def viewer_card(cid):
        """What a case card shows when a precedent in the side list is hovered (static/viewer.js): the text as stored."""
        if cid not in index()["by_id"]:
            return jsonify({"error": "not found"}), 404
        con = db.connect()
        r = con.execute("SELECT *, (SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases WHERE id=?",
                        (cid,)).fetchone()
        con.close()
        c = CTX["row_to_case"](r, full=False)
        # the same parts as a card in the search page's list (static/app.js renderKeyList): number and subject,
        # the top "about" tags (area first, then issues, then the main law), reference · year · bench, parties, and
        # the key headnote line as shown there
        about = c.get("about") or []
        top = ([t for t in about if t.get("t") == "area"] + [t for t in about if t.get("t") in ("issue", "phrase")]
               + [t for t in about if t.get("t") == "law"])[:3]
        cat = (c.get("categories") or [""])[0] or ""
        out = {"dn": c.get("decision_no"), "subject": c.get("subject") or "", "ref": nkp_ref(c),
               "year": (c.get("decision_date_bs") or "")[:4], "bench": (c.get("bench_type") or "").split(" / ")[0] or c.get("bench_en") or "",
               "outcome": c.get("site_outcome") or "", "parties": c.get("party_line") or "",
               "tags": [{"t": t.get("t"), "l": t.get("l"), "en": t.get("en") or "", "s": t.get("s") or "", "u": bool(t.get("u")),
                         "law": t.get("f") == "prov" and "prov" or "act"} for t in top],
               "fam": _family_of(cat), "key": c.get("key_principle") or "",
               "later": laterbench.mark(cid), "old": oldlaws.mark(cid),
               "cited_by": len(index()["citers"].get(c.get("decision_no"), [])), "path": case_path(cid)}
        resp = jsonify({k: v for k, v in out.items() if k not in ("later", "old") or v})
        resp.headers["Cache-Control"] = _keep(3600)
        return resp

    @app.route("/api/viewer/me")
    def viewer_me():
        """What this visitor may open on a judgement page: law texts (on / locked behind an account / off) and who is signed in."""
        from . import laws
        have = laws.available()
        out = {"hosted": bool(hosted), "user": None, "admin": False}
        if hosted:
            opts = hosted.law_options()
            out["locked"] = bool(opts.get("locked"))
            out["statutes"] = bool(opts.get("statutes") and have["statutes"])
            out["dictionary"] = bool(opts.get("dictionary") and have["dictionary"])
            out["reader"] = hosted.reader_options()
            info = hosted.site_info()       # who is signed in (the website's own module; none in the free edition)
            if info.get("signed_in"):
                out["user"] = info.get("name") or "Account"
                out["admin"] = bool(info.get("admin"))
                out["token"] = info.get("token")
        else:
            out.update({"locked": False, "statutes": have["statutes"], "dictionary": have["dictionary"]})
            out["reader"] = {"resume": True, "progress": True, "notes": True}      # the local app and the free edition: everything
        out["addons"] = list(dict.fromkeys(u for u in (f() for f in VIEWER_ADDONS) if u))   # each once: "python app.py" loads app.py a second time (payload.py), which registers them again
        out["v"] = {n: _asset_v(n) for n in ("dictionary.js", "dictionary.css", "statutes.js", "statutes.css")}
        resp = jsonify(out)
        resp.headers["Cache-Control"] = "no-store, private"
        return resp


if __name__ == "__main__":
    import sys
    import time
    if sys.argv[1:2] == ["build"]:
        t = time.time()
        sys.path.insert(0, os.path.dirname(HERE))
        from nkp import pages as _self     # the imported module, which app.py registers (not this __main__ copy)
        n = _self.build_all(pause=float(sys.argv[2]) if len(sys.argv) > 2 else 0.0)
        print("made %d pages in %.0f s" % (n, time.time() - t), flush=True)
