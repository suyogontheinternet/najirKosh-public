"""Bulletin summaries on screen: their pages (/bulletins, /bulletin/<पूर्णाङ्क>/<number>), their search, the printed page beside
them, and their link with the full judgement when NajirKosh has it. Everything here is quietly absent when the machine has no
data/bulletins.sqlite3. A summary is never counted or listed as a judgement."""
import glob
import html
import json
import os
import pickle
import re
import threading

from .. import casenum, db, spelling, textfind
from . import cite as cite_, links, store

DEV = str.maketrans("0123456789", "०१२३४५६७८९")
_lock, _state = threading.Lock(), {}
CAP = 300          # as many as one search sends to the page
E = html.escape


def ne(x):
    return str(x).translate(DEV)


def _stamp():
    return tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in (store.DB, db.DB_PATH))


def _date(s):
    m = re.match(r"\s*(\d{4})\D(\d{1,2})\D(\d{1,2})", casenum.ascii_(s))
    return tuple(int(x) for x in m.groups()) if m else None


_flat = textfind.flat


def _keys(numbers):
    out = set()
    for x in numbers:
        for m in casenum.FULL.finditer(casenum.ascii_(x)):
            out.add((casenum.year_of(m[1]), casenum.code_of(m[2]), int(m[3])))
    return out


def _load():
    """{"by": {id: summary}, "case_of": {summary id: [case id]}, "of_case": {case id: [summary id]}, "issues": {number: row}}"""
    key = _stamp()
    with _lock:
        if _state.get("key") == key:
            return _state["d"]
        d = {"by": {}, "case_of": {}, "of_case": {}, "issues": {}, "order": [], "numbers": {}, "marks": {}}
        con = store.read()
        if con is not None:
            try:
                for r in con.execute("SELECT * FROM issues WHERE number IN (SELECT DISTINCT number FROM entries) ORDER BY pos"):
                    d["issues"].setdefault(r["number"], dict(r))
                for r in con.execute("SELECT * FROM entries ORDER BY number DESC, seq"):
                    x = dict(r, body=json.loads(r["body"]), boxes=json.loads(r["boxes"]), case_numbers=json.loads(r["case_numbers"]))
                    d["by"][x["id"]] = x
                    d["order"].append(x["id"])
            except Exception:           # half-made file: as if there were none
                d["by"], d["order"] = {}, []
            con.close()
        if d["by"]:
            d["case_of"] = _full_judgements(d["by"], d["numbers"])
            for b, cs in d["case_of"].items():
                for c in cs:
                    d["of_case"].setdefault(c, []).append(b)
        _state.update(key=key, d=d)
        return d


def _texts():
    """{summary id: (heading, heading + text, both with every spelling of a word made one (spelling.fold), own case numbers,
    every case number in it)}, for searching. Takes seconds to make, so it is kept
    in data/cache until the summaries change."""
    d = _load()
    with _lock:
        if "text" not in d:
            f = os.path.join(db.ROOT, "data", "cache", "bulletin-text-3-%d.pkl" % int(_stamp()[0]))
            try:
                with open(f, "rb") as h:
                    d["text"] = pickle.load(h)
            except Exception:
                d["text"] = {}
                for b, x in d["by"].items():
                    h, t = _flat(x["head"]), _flat(" ".join(x["body"]))
                    w = h + " " + t
                    d["text"][b] = (h, w, spelling.fold(h), spelling.fold(w), _keys(x["case_numbers"]), _keys([w]))
                if d["by"]:
                    os.makedirs(os.path.dirname(f), exist_ok=True)
                    for old in glob.glob(os.path.join(os.path.dirname(f), "bulletin-text-*.pkl")):
                        try:
                            os.remove(old)
                        except OSError:
                            pass
                    with open(f + ".%d.tmp" % os.getpid(), "wb") as h:
                        pickle.dump(d["text"], h)
                    os.replace(f + ".%d.tmp" % os.getpid(), f)
        return d["text"]


def _full_judgements(by, numbers):
    """{summary id: [case id]}: the same case number and the same decision date. A number alone isn't enough (it can be misprinted).
    numbers is filled in: {case number: [case id]}."""
    ix = {}
    con = db.connect()
    try:
        for cid, nums, bs in con.execute("SELECT id, case_numbers, decision_date_bs FROM cases").fetchall():
            for k in _keys(json.loads(nums or "[]")):
                ix.setdefault((k, _date(bs)), []).append(cid)
                numbers.setdefault(k, []).append(cid)
    finally:
        con.close()
    out = {}
    for b in by.values():
        hit = sorted({c for k in _keys(b["case_numbers"]) if b["decided"] for c in ix.get((k, _date(b["decided"])), [])})
        if hit:
            out[b["id"]] = hit
    return out


def ready():
    return bool(_load()["by"])


def issue_name(i):
    """"२०८२, माघ – २", as the bulletin names itself."""
    return cite_.issue_name(i["year"], i["month"], i["issue"])


def cite(x, i):
    return "सअ बुलेटिन, %s, पृष्ठ %s" % (issue_name(i), ne(x["page"]))


def path(x):
    return "/bulletin/%d/%d" % (x["number"], x["seq"])


def court_url(x, i, n=None):
    p = n or (x["page"] + i["offset"] if i["offset"] is not None else None)
    return i["url"] + ("#page=%d" % p if p else "")


def brief(x, d=None):
    d = d or _load()
    i = d["issues"][x["number"]]
    return {"id": x["id"], "path": path(x), "cite": cite(x, i), "subject": x["subject"] or "", "parties": x["parties"] or "",
            "head": x["head"], "judges": x["judges"] or "", "bench": x["bench"] or "", "case_numbers": [ne(c) for c in x["case_numbers"]],
            "decided": ne(x["decided"].replace("-", "/")) if x["decided"] else "", "number": x["number"], "seq": x["seq"],
            "cases": d["case_of"].get(x["id"], []), "first": x["body"][0] if x["body"] else ""}


def for_case(cid):
    """The bulletin summaries of a judgement."""
    d = _load()
    return [brief(d["by"][b], d) for b in d["of_case"].get(cid, [])]


def judges():
    """{judge's name as the bulletins print it most: ids of the summaries}"""
    d = _load()
    if "judges" not in d:
        from .. import roman
        by, forms = {}, {}
        for x in d["by"].values():
            for j in _names(x["judges"]):
                k = roman.key(j).replace(" ", "")
                by.setdefault(k, set()).add(x["id"])
                forms.setdefault(k, {}).setdefault(j, 0)
                forms[k][j] += 1
        d["judges"] = {max(forms[k], key=forms[k].get): frozenset(v) for k, v in by.items()}
    return d["judges"]


def _names(line):
    """The judges of a heading without their titles: "मा.न्या.डा.श्री कुमार चुडाल र …"."""
    out = []
    for x in re.split(r"श्री", re.sub("[\u200b-\u200d]", "", line or ""))[1:]:
        x = re.split(r"\s+(?:र|एवं|तथा)(?:\s|$)|,|\(|[0-9०-९]", x)[0]
        x = re.sub(r"^\s*डा\.\s*", "", re.sub(r"\s+(?:मा|स|का)\.\S*$", "", x)).strip(" .-–।")
        if len(x) > 5:
            out.append(re.sub(r"\s+", " ", x))
    return out


def _judged(q):
    """Ids of the summaries by the judges q names, in any spelling or in English letters."""
    from .. import payload
    m = payload.judge_matches(None, q, among=judges()) or payload.judge_matches(None, q, loose=True, among=judges())
    return frozenset().union(*(x["ids"] for x in m)) if m else frozenset()


def _bound(s, last):
    """"2081" or "2081/4/2" as a date to compare with; last: the end of that year or month."""
    n = re.findall(r"\d+", casenum.ascii_(s or ""))[:3]
    if not n or len(n[0]) != 4:
        return None
    return "-".join([n[0]] + [x.zfill(2) for x in n[1:]] + (["99"] if last else ["00"]) * (3 - len(n)))


def find(groups_of, judge="", since="", until=""):
    """Ids of the summaries that have every part: groups_of = one list per part, of its alternatives; each is [[Form ...] ...]
    (every word, in any of its forms), a set of case-number keys, or a frozenset of ids (a judge's). judge, since, until: the
    filters. Those with the words in the heading (judges, case number, subject, parties) come first, then the newest issue."""
    d, texts = _load(), _texts()
    head, rest = [], []
    a, z, only = _bound(since, False), _bound(until, True), _judged(judge) if judge else None
    for b in d["order"]:
        if only is not None and b not in only:
            continue
        if a or z:
            day = d["by"][b]["decided"] or ""
            if not day or (a and day < a) or (z and day > z):
                continue
        h, whole, hf, wf, own, named = texts[b]
        in_head, ws = True, None
        for alts in groups_of:                  # each part of the search: any of its alternatives
            ok = top = False
            for g in alts:
                if isinstance(g, frozenset):
                    ok = top = b in g
                elif isinstance(g, set):        # a case number: its own, or one listed as decided the same way
                    ok, top = bool(g & own or g & named), bool(g & own)
                else:
                    ws = ws or wf.replace(" ", "")
                    ok = all(any(w.within(whole, wf, ws) for w in forms) for forms in g)
                    top = ok and all(any(w.within(h, hf, hf.replace(" ", "")) for w in forms) for forms in g)
                if ok:
                    break
            if not ok:
                break
            in_head = in_head and top
        else:
            (head if in_head else rest).append(b)
    return head + rest


def _any_issue(number):
    """An issue on the court's site, read into summaries or not."""
    return _load()["issues"].get(number) or next((x for x in cite_.ISSUES if x["number"] == number), None)


def _pdf(i):
    """The issue's PDF on this machine, or None."""
    f = re.search(r"/(\d+\.pdf)$", i["url"]) if i else None
    f = f and os.path.join(store.PDF_DIR, f[1])
    return f if f and os.path.exists(f) else None


def page_image(number, n):
    """Page n of an issue's PDF as a picture, when the PDF is on this machine."""
    out = os.path.join(store.IMG_DIR, "%d-%d.jpg" % (number, n))
    if os.path.exists(out):
        return out
    i = _any_issue(number)
    f = _pdf(i)
    if not f or not 1 <= n <= (i["pages"] or 0):
        return None
    import fitz
    os.makedirs(store.IMG_DIR, exist_ok=True)
    with fitz.open(f) as doc:
        pg = doc[n - 1]
        zoom = 1300 / max(1, pg.rect.width)
        data = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=76)
    tmp = out + ".%d-%d.tmp" % (os.getpid(), threading.get_ident())
    with open(tmp, "wb") as h:
        h.write(data)
    try:
        os.replace(tmp, out)
    except PermissionError:          # Windows: another reader asked for the same page at the same moment and has it open
        os.remove(tmp)
        if not os.path.exists(out):
            raise
    return out


# ---------------------------------------------------------------- pages
NOTE = ("The court's own short summary, printed in the Supreme Court Bulletin. It is not the full judgement and has no नि.नं.")


def _excerpt(x, groups_of):
    """Where the search is in the summary's text (not when it is only in the heading, which is shown anyway)."""
    forms = [f for alts in groups_of or [] for g in alts if isinstance(g, list) for f in g]
    return textfind.excerpt(x["body"], forms) if forms else None


def _li(x, d, quote=True, groups_of=None):
    b, hit = brief(x, d), None
    if groups_of:
        hit = _excerpt(x, groups_of)
    return ('<li><a href="%s"><span class="nn">%s</span> %s</a>%s<span class="bu-meta">%s</span>%s</li>'
            % (b["path"], ne(x["seq"]), E(b["subject"] or b["head"]), '<span class="bu-parties">%s</span>' % E(b["parties"]) if b["parties"] else "",
               E(" · ".join(v for v in (", ".join(b["case_numbers"]), b["decided"], b["cite"]) if v)),
               '<span class="bu-first bu-hit">%s</span>' % "".join("<mark>%s</mark>" % E(t) if on else E(t) for t, on in hit) if hit
               else '<span class="bu-first">%s</span>' % E(b["first"]) if quote and b["first"] else ""))


def _search_box(q="", judge="", since="", until=""):
    names = sorted((j for j in judges() if len(judges()[j]) > 1 or j == judge), key=lambda j: (-len(judges()[j]), j))
    years = sorted({x["decided"][:4] for x in _load()["by"].values() if x["decided"]})
    pick = lambda name, now, first, items: '<select name="%s" aria-label="%s"><option value="">%s</option>%s</select>' % (
        name, first, first, "".join('<option value="%s"%s>%s</option>' % (E(v), " selected" if v == now else "", E(t)) for v, t in items))
    return ('<form class="bu-search" action="/bulletins" method="get" role="search"><input type="search" name="q" value="%s" '
            'placeholder="विषय, पक्ष, न्यायाधीश वा मुद्दा नं.… / Search the summaries" aria-label="Search the bulletin summaries">'
            '<button class="btn" type="submit">Search</button><div class="bu-filters" lang="en">%s %s %s</div></form>'
            % (E(q), pick("judge", judge, "Any judge", [(j, "%s (%s)" % (j, ne(len(judges()[j])))) for j in names]),
               pick("from", since, "Decided from", [(y, ne(y)) for y in years]), pick("to", until, "Decided to", [(y, ne(y)) for y in years])))


def render_list(frame, q, ids, groups_of=None, judge="", since="", until=""):
    d = _load()
    if q or judge or since or until:
        n = len(ids)
        said = ("with “%s”" % E(q) if q else "") + (" by %s" % E(judge) if judge else "") + (" decided %s" % (
            "in %s" % ne(since) if since == until else "from %s to %s" % (ne(since), ne(until)) if since and until else "in %s or later" % ne(since) if since else "in %s or earlier" % ne(until)) if since or until else "")
        body = ('<p class="meta" lang="en"><b>%s</b> summar%s %s%s%s</p><ol class="bu-list">%s</ol>'
                % (ne(n), "y" if n == 1 else "ies", said.strip(), ", the first %s shown" % ne(CAP) if n > CAP else "",
                   ". Other spellings of the words are searched too." if q else "", "".join(_li(d["by"][b], d, groups_of=groups_of) for b in ids[:CAP])))
    else:
        by_year, count = {}, {}
        for x in d["by"].values():
            count[x["number"]] = count.get(x["number"], 0) + 1
        for n, i in sorted(d["issues"].items(), reverse=True):
            by_year.setdefault(i["year"], []).append('<li><a href="/bulletin/%d">%s</a> <span class="meta">पूर्णाङ्क %s · %s</span></li>'
                                                    % (n, E(issue_name(i)), ne(n), ne(count[n])))
        body = "".join('<section><h2>%s</h2><ul class="bu-issues">%s</ul></section>' % (ne(y), "".join(v)) for y, v in by_year.items())
    head = ('<header class="vw-head"><p class="eyebrow"><span lang="ne">सर्वोच्च अदालत बुलेटिन</span> · <span lang="en">Supreme Court Bulletin</span></p>'
            '<h1>बुलेटिन सारांश <span class="en" lang="en">Bulletin summaries</span></h1>'
            '<p class="meta" lang="en">%s summaries from %s issues. %s</p></header>'
            % (ne(len(d["by"])), ne(len(d["issues"])), "These are the court's own short summaries, not full judgements."))
    return frame("/bulletins", "बुलेटिन सारांश Bulletin summaries | NajirKosh", "Summaries from the Supreme Court Bulletin", head + _search_box(q, judge, since, until) + body,
                 crumbs=[("बुलेटिन", "/bulletins")], robots="noindex")


def render_leaf(frame, fact, number, page):
    """One printed page of an issue: where a judgement's citation of it leads. page is the printed number (None: the start)."""
    i = _any_issue(number)
    if not i:
        return None
    d, off, total = _load(), i.get("offset"), i["pages"] or 0
    n = page + off if page and off is not None else 1           # the PDF's own page
    if total and not 1 <= n <= total:
        page, n = None, 1
    def name(k):                                                # what is printed on it, when that is known
        return "पृष्ठ %s" % ne(k - off) if off is not None and k > off else "PDF पृष्ठ %s" % ne(k)
    def to(k):
        return "/bulletin/%d?page=%d" % (number, k - off) if off is not None and k > off else "/bulletin/%d?pdf=%d" % (number, k)
    word, have = not i["url"].endswith(".pdf"), _pdf(i)
    url = i["url"] + ("#page=%d" % n if page and not word else "")
    cite = "सअ बुलेटिन, %s" % issue_name(i) + (", पृष्ठ %s" % ne(page) if page else "")
    return i, n, total, name, to, word, have, url, cite, d


def leaf_page(frame, fact, number, page=None, pdf=None):
    got = render_leaf(frame, fact, number, page)
    if not got:
        return None
    i, n, total, name, to, word, have, url, cite, d = got
    if pdf and 1 <= pdf <= total:
        n, url = pdf, i["url"] + "#page=%d" % pdf
    here = sorted((x for x in d["by"].values() if x["number"] == number and any(b[0] == n for b in x["boxes"])), key=lambda x: x["seq"])
    if have:
        turn = ('<nav class="bu-turn" lang="en">%s<form method="get" action="/bulletin/%d"><label>Page <select name="pdf" onchange="this.form.submit()">%s</select></label>'
                '<noscript><button class="btn" type="submit">Go</button></noscript></form>%s</nav>'
                % ('<a href="%s">← Previous page</a>' % to(n - 1) if n > 1 else "<span></span>", number,
                   "".join('<option value="%d"%s>%s</option>' % (k, " selected" if k == n else "", name(k)) for k in range(1, total + 1)),
                   '<a href="%s">Next page →</a>' % to(n + 1) if n < total else "<span></span>"))
        leaf = ('<div class="bu-leaf">%s<div class="bu-page"><img src="/bulletin-page/%d/%d.jpg" alt="%s of the bulletin, as printed"></div>%s</div>'
                % (turn, number, n, name(n), turn))
    else:
        leaf = ('<p class="vw-note" lang="en">%s</p>' % ("The court has put this issue up only as a Word file, so its pages can't be shown here. Open the file to read it."
                                                      if word else "The printed page isn't stored here. Open the court's PDF to read it."))
    if here:
        leaf = '<section><h2><span lang="ne">यस पृष्ठका सारांश</span> <span class="en" lang="en">Summaries on this page</span></h2><ol class="bu-list">%s</ol></section>' % "".join(_li(x, d, quote=False) for x in here) + leaf
    facts = "".join([fact("साल, महिना", "Issue", E(issue_name(i))), fact("वर्ष, अङ्क", "Volume, number", "वर्ष %s, अङ्क %s" % (ne(i["volume"]), ne(i["issue"]))),
                     fact("पूर्णाङ्क", "Serial no.", ne(number)), fact("पृष्ठ", "Page", E(name(n)) if have else ne(page or ""))])
    body = f"""<article class="bu-one">
<header class="vw-head"><p class="eyebrow"><span lang="ne">सर्वोच्च अदालत बुलेटिन</span> · <span lang="en">Supreme Court Bulletin</span></p>
<h1>बुलेटिन {E(issue_name(i))}{", " + E(name(n)) if have and n > 1 else ""}</h1>
<div class="vw-actions"><a class="btn primary" href="{E(url)}" target="_blank" rel="noopener"><span lang="en">Open the court's {"Word file" if word else "PDF"}</span> ↗</a>
<button class="btn" type="button" id="copycite" data-cite="{E(cite)}" hidden><span lang="en">Copy citation</span></button></div></header>
<dl class="vw-facts">{facts}</dl>{leaf}</article>"""
    crumbs = ([("बुलेटिन", "/bulletins")] if d["by"] else []) + [(issue_name(i), "/bulletin/%d" % number)]
    return frame("/bulletin/%d" % number, "%s | NajirKosh" % cite, "Supreme Court Bulletin", body, crumbs=crumbs, robots="noindex")


def render_issue(frame, number):
    d = _load()
    i = d["issues"].get(number)
    if not i:
        return None
    body, bench = "", None
    for x in sorted((x for x in d["by"].values() if x["number"] == number), key=lambda x: x["seq"]):
        if x["bench"] != bench:
            body += ("</ol>" if body else "") + '<h2>%s</h2><ol class="bu-list">' % E(x["bench"] or "")
            bench = x["bench"]
        elif not body:
            body = '<ol class="bu-list">'
        body += _li(x, d, quote=False)
    head = ('<header class="vw-head"><p class="eyebrow"><span lang="ne">सर्वोच्च अदालत बुलेटिन</span> · <span lang="en">Supreme Court Bulletin</span></p>'
            '<h1>%s</h1><p class="vw-cite">वर्ष %s, अङ्क %s, पूर्णाङ्क %s</p><div class="vw-actions"><a class="btn" href="%s" target="_blank" rel="noopener">'
            '<span lang="en">The court\'s PDF</span> ↗</a></div></header>'
            % (E(issue_name(i)), ne(i["volume"]), ne(i["issue"]), ne(number), E(i["url"])))
    return frame("/bulletin/%d" % number, "बुलेटिन %s | NajirKosh" % issue_name(i), "Supreme Court Bulletin", head + _search_box() + body + "</ol>",
                 crumbs=[("बुलेटिन", "/bulletins"), (issue_name(i), "/bulletin/%d" % number)], robots="noindex")


def linked_text(x):
    """[[mark, ...] for each paragraph of the summary]: links.marks with where each leads and what it says when pointed at."""
    from .. import pages
    d = _load()
    if x["id"] in d["marks"]:
        return d["marks"][x["id"]]
    out = links.marks(x, d["case_of"].get(x["id"], []), d["numbers"], lambda c: _date(pages.index()["by_id"][c]["bs"]))
    told = pages.describe_cases({m["cid"] for row in out for m in row if m["t"] == "case"})
    for m in (m for row in out for m in row):
        if m["t"] == "dn":
            m["path"] = pages.dn_path(m["dn"])
            m["title"] = "नि.नं. " + ne(m["dn"]) + ("" if m["path"] else ": not in NajirKosh yet")
        elif m["t"] == "case":
            c = told.get(m["cid"]) or {"title": "", "ref": ""}
            m["path"] = pages.case_path(m["cid"])
            m["title"] = "%s, %s: %s" % (c["title"], c["ref"], ("found by its case number" if m["by"] == "number" else "found by the parties' names") if m["sure"]
                                         else "uncertain. Only the %s this judgement, please confirm" % ("case number matches" if m["by"] == "number" else "parties' names match"))
        elif m["t"] in ("act", "sec"):
            m["title"] = ne(m["v"]) + (": which law this belongs to is not clear, so it is not linked" if m.get("unclear")
                                       else " (uncertain: NajirKosh's reading, please confirm)" if m.get("guess") else "")
    d["marks"][x["id"]] = out
    return out


def _marked(p, row):
    """A paragraph of the summary with its links, as the judgement viewer writes them (nkp/pages.py _annotated)."""
    out, pos = [], 0
    for m in row:
        txt, tip = E(p[m["start"]:m["end"]]), E(m.get("title") or "")
        out.append(E(p[pos:m["start"]]))
        if m["t"] in ("act", "sec"):
            out.append('<span class="ft-law sec unclear" title="%s">%s</span>' % (tip, txt) if m.get("unclear") else
                       '<span class="ft-law %s%s" data-law="%s" data-v="%s"%s tabindex="0" role="button" title="%s">%s</span>'
                       % (m["t"], " guess" if m.get("guess") else "", "act" if m["t"] == "act" else "prov", E(m["v"]),
                          ' data-guess="%s"' % E(m["guess"]) if m.get("guess") else "", tip, txt))
        elif m.get("path"):
            unsure = m.get("guess") or (m["t"] == "case" and not m["sure"])
            out.append('<a class="ft-cite%s%s" href="%s" title="%s">%s</a>' % (" bul" if m["t"] == "bul" else "", " guess" if unsure else "", E(m["path"]), tip, txt))
        else:
            out.append('<span class="ft-cite ext" title="%s">%s</span>' % (tip, txt))
        pos = m["end"]
    return "".join(out) + E(p[pos:])


def printed(x):
    """The printed pages of a summary, with the summary outlined: [(pdf page, [box])]"""
    out = {}
    for n, *b in x["boxes"]:
        out.setdefault(n, []).append(b)
    return sorted(out.items())


def render_summary(frame, fact, number, seq, describe):
    d = _load()
    x = d["by"].get(number * 1000 + seq)
    if not x:
        return None
    i, b = d["issues"][number], brief(x, d)
    unsure = lambda t: ' <span class="unc" title="%s">uncertain</span>' % E(t)
    full = "".join('<a href="%s">%s</a>' % (E(c["path"]), E(c["label"])) for c in describe(b["cases"]))
    facts = "".join([
        fact("मुद्दा नं.", "Case no.", E(", ".join(b["case_numbers"]))),
        fact("फैसला मिति", "Decided", E(b["decided"])),
        fact("न्यायाधीश", "Judges", E(b["judges"])),
        fact("इजलास", "Bench", E(b["bench"])),
        fact("प्रकाशन", "Published in", '<a href="/bulletin/%d">सर्वोच्च अदालत बुलेटिन, %s</a> (पूर्णाङ्क %s)' % (number, E(issue_name(i)), ne(number))),
        fact("पूर्ण फैसला", "Full judgement", full or '<span class="en" lang="en">not in NajirKosh</span>'),
    ])
    paras = "".join('<p%s>%s</p>' % (' class="bu-same"' if p.startswith("▪") else "", _marked(p, row)) for p, row in zip(x["body"], linked_text(x)))
    have = i["file"] and os.path.exists(os.path.join(store.PDF_DIR, i["file"]))
    pages = ""
    for n, boxes in printed(x) if have else []:
        marks = "".join('<i style="left:%s%%;top:%s%%;width:%.2f%%;height:%.2f%%"></i>' % (v[0], v[1], v[2] - v[0], v[3] - v[1]) for v in boxes)
        pages += ('<figure><div class="bu-page"><img src="/bulletin-page/%d/%d.jpg" alt="Page %d of the bulletin as printed">%s</div>'
                  '<figcaption lang="en"><a href="%s" target="_blank" rel="noopener">Page %s in the court\'s PDF ↗</a></figcaption></figure>'
                  % (number, n, n - i["offset"], marks, E(court_url(x, i, n)), ne(n - i["offset"])))
    if pages:
        pages = '<section class="bu-pages"><h2><span lang="ne">छापिएको पृष्ठ</span> <span class="en" lang="en">As printed</span></h2>%s</section>' % pages
    prev, nxt = d["by"].get(x["id"] - 1), d["by"].get(x["id"] + 1)
    nav = "".join('<a href="%s">%s</a>' % (path(o), t) for o, t in ((prev, "← Previous summary"), (nxt, "Next summary →")) if o)
    title = b["subject"] or b["head"]
    warn = ""
    if x["doubt"] and any(k in x["doubt"] for k in ("parties", "heading", "judges")):
        warn = unsure("The court printed this heading incomplete or in an unusual form; it is shown as printed, so the parts below may be split wrongly")
    body = f"""<article class="bu-one">
<header class="vw-head">
  <p class="eyebrow"><span class="bu-tag" lang="en">Bulletin summary</span> <span lang="ne">सर्वोच्च अदालत बुलेटिन</span></p>
  <h1>{E(title)}{warn}</h1>
  <p class="vw-cite">{E(b['cite'])}</p>
  {'<p class="vw-parties">%s</p>' % E(b['parties']) if b['parties'] else ''}
  <div class="vw-actions">
    <a class="btn primary" href="{E(court_url(x, i))}" target="_blank" rel="noopener"><span lang="en">Open page {ne(x['page'])} in the court's PDF</span> ↗</a>
    <button class="btn" type="button" id="copycite" data-cite="{E(((b['parties'] + ', ') if b['parties'] else '') + b['cite'])}" hidden><span lang="en">Copy citation</span></button>
  </div>
  <p class="vw-note" lang="en">{NOTE}</p>
</header>
<dl class="vw-facts">{facts}</dl>
<div class="bu-grid"><section><h2><span lang="ne">सारांश</span> <span class="en" lang="en">Summary, as printed</span></h2>
<div class="fulltext bu-text"><p class="bu-head">{E(x['head'])}</p>{paras}</div>
<p class="vw-source" lang="en">Text read from the court's PDF; the links were added by NajirKosh{'' if not pages else '; the printed page is beside it to check against'}.</p></section>{pages}</div>
<nav class="bu-nav" lang="en">{nav}</nav></article>"""
    return frame(path(x), "%s | %s | NajirKosh" % (title[:70], b["cite"]), (x["body"] or [""])[0][:155], body,
                 crumbs=[("बुलेटिन", "/bulletins"), (issue_name(i), "/bulletin/%d" % number), (ne(seq), path(x))], robots="noindex")


def start():
    """When the app starts: get the search ready, so the first one doesn't wait."""
    threading.Timer(8, lambda: (_texts(), judges())).start()


def register(app, terms, frame, fact, describe):
    """terms(q): a typed line as [[word forms], ...]. frame, fact: nkp/pages.py's page and fact row. describe(ids): [{"path", "label"}]."""
    from flask import abort, jsonify, request, send_file

    def groups(q):
        q = q.strip()[:200]
        k = _keys([q]) if casenum.FULL.fullmatch(casenum.ascii_(q)) else None
        if k:
            return k
        try:
            return textfind.make(terms(q))
        except Exception:
            return textfind.make([[w] for w in q.split()])

    def parts(qs):
        """Each part of the search as its alternatives; one that names a judge stands for the summaries by them too."""
        out = []
        for q in qs:
            alts = []
            for a in q.split("||"):
                if a.strip():
                    g, by = groups(a), _judged(a)
                    alts += ([by] if by else []) + ([g] if g else [])
            if alts:
                out.append(alts)
        return out

    def filters():
        return {"judge": request.args.get("judge", "").strip()[:80], "since": request.args.get("from", "").strip()[:12],
                "until": request.args.get("to", "").strip()[:12]}

    @app.route("/api/bulletins")
    def bulletins_api():
        """?q=…&q=… (every one of them; "a||b" either), judge=, from=, to= (decision date): {"n", "rows"}. linked=1 adds the summaries of judgements NajirKosh has."""
        d = _load()
        ps, fs = parts(request.args.getlist("q")[:8]) if d["by"] else [], filters()
        ids = find(ps, **fs) if ps or fs["judge"] else []
        lim = min(CAP, max(1, request.args.get("limit", 40, type=int)))
        r = jsonify({"n": len(ids), "rows": [dict(brief(d["by"][b], d), hit=_excerpt(d["by"][b], ps)) for b in ids[:lim]], "ready": bool(d["by"]),
                     **({"linked": [brief(d["by"][b], d) for b in d["case_of"]]} if request.args.get("linked") else {})})
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.route("/api/bulletin/<int:bid>")
    def bulletin_api(bid):
        d = _load()
        x = d["by"].get(bid)
        if not x:
            abort(404)
        i = d["issues"][x["number"]]
        return jsonify(dict(brief(x, d), body=x["body"], marks=linked_text(x), url=court_url(x, i), page=ne(x["page"]), full=describe(d["case_of"].get(bid, []))))

    @app.route("/bulletins")
    def bulletins_page():
        if not ready():
            abort(404)
        q = request.args.get("q", "").strip()[:200]
        fs, ps = filters(), parts([q])
        return render_list(frame, q, find(ps, **fs) if ps or any(fs.values()) else [], ps, **fs)

    @app.route("/bulletin/<int:number>")
    def bulletin_issue(number):
        page, pdf = request.args.get("page", type=int), request.args.get("pdf", type=int)
        if not page and not pdf and number in _load()["issues"]:
            return render_issue(frame, number)
        return leaf_page(frame, fact, number, page, pdf) or abort(404)

    @app.route("/bulletin/<int:number>/<int:seq>")
    def bulletin_summary(number, seq):
        return render_summary(frame, fact, number, seq, describe) or abort(404)

    @app.route("/bulletin-page/<int:number>/<int:n>.jpg")
    def bulletin_page(number, n):
        p = page_image(number, n)
        if not p:
            abort(404)
        return send_file(p, mimetype="image/jpeg", max_age=86400 * 30)
