"""The official texts of the treaties in nkp/treaty.py, and whether Nepal joined them (2026-12-17).

    python -m nkp.statutes.treaties              download what is missing and place every article on its page
    python -m nkp.statutes.treaties --check      where each article was found, and which weren't

Nepali isn't an official language of these treaties: the Law Commission's Nepali text is a translation, and is shown with
the UN's certified English text under it. Both are images of the published page, like the laws. An article whose number
can't be found on the page is "information unavailable" in that language, never guessed.
They have their own two tables (data/statutes.sqlite3), so nothing that matches Nepali laws ever sees them.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

from nkp import treaty
from . import store

LC = "https://giwmscdnone.gov.np/media/app/public/275/posts/"
PAGE = "https://lawcommission.gov.np/content/"
UN = "https://treaties.un.org/doc/Publication/UNTS/Volume%20{0}/volume-{0}-I-{1}-English.pdf"
UNTC = "https://treaties.un.org/pages/ViewDetails.aspx?src=TREATY&mtdsg_no={0}&chapter={1}&clang=_en"
LC_LABEL = "नेपाल कानून आयोग (Nepal Law Commission)"
TS_LABEL = "United Nations Treaty Series"

# key -> {language: how to read it}. pages: 0-based, the treaty's own text. style: how an article begins
SOURCES = {
    "iccpr": {"ne": dict(url=LC + "1719900855_74.pdf", page=PAGE + "12363/12363-international-covenant-on-civi/"),
              "en": dict(url=UN.format(999, 14668), pages=(1, 15))},
    "icescr": {"ne": dict(url=LC + "1719831050_24.pdf", page=PAGE + "12340/12340-international-covenant-on-econ/"),
               "en": dict(url=UN.format(993, 14531), pages=(1, 8))},
    "cedaw": {"ne": dict(url=LC + "1719901321_46.pdf", page=PAGE + "12366/12366-convention-on-the-elimination/"),
              "en": dict(url=UN.format(1249, 20378), pages=(1, 10))},
    "crc": {"ne": dict(url=LC + "1719901062_9.pdf"),
            "en": dict(url="https://treaties.un.org/doc/Treaties/1990/09/19900902%2003-14%20AM/Ch_IV_11p.pdf", pages=(30, 52),
                       label="UN certified true copy")},
    "cat": {"ne": dict(url=LC + "1719901873_95.pdf", page=PAGE + "12372/12372-convention-against-torture-and/"),
            "en": dict(url=UN.format(1465, 24841), pages=(1, 10))},
    "cerd": {"en": dict(url=UN.format(660, 9464), pages=(2, 17))},
    "vclt": {"en": dict(url="https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf", pages=(0, 30),
                        label="United Nations, Office of Legal Affairs")},
    "charter": {"ne": dict(url=LC + "1719903803_40.pdf", page=PAGE + "12381/12381-charter-of-the-united-nations/"),
                "en": dict(url="https://treaties.un.org/doc/Publication/CTC/uncharter.pdf", pages=(1, 19), columns=True,
                           label="United Nations, certified copy of the Charter")},
    "gc3": {"ne": dict(url=LC + "1719903151_50.pdf", page=PAGE + "12377/12377-geneva-convention-third-rela/"),
            "en": dict(url=UN.format(75, 972).replace("-English", "-English"), pages=(1, 54))},
    "gc4": {"ne": dict(url=LC + "1719903049_58.pdf", page=PAGE + "12376/12376-fourth-convention-relating-t/"),
            "en": dict(url=UN.format(75, 973), pages=(1, 53))},
    "rome": {"en": dict(url=UN.format(2187, 38544), pages=(0, 67))},
    "genocide": {"ne": dict(url=LC + "1719898798_49.pdf", page=PAGE + "12357/12357-convention-on-the-prevention-a/"),
                 "en": dict(url=UN.format(78, 1021), pages=(1, 5))},
    "udhr": {"en": dict(url="https://www.un.org/en/udhrbook/pdf/udhr_booklet_en_web.pdf", booklet=12,
                        label="United Nations, illustrated edition of the Declaration")},
}

AS_AT = "17 December 2026"
_NOT_TREATY = ("The UN General Assembly adopted it on 10 December 1948. States don't sign or ratify it, "
               "and it has no list of parties.")
# key -> (member: yes | no | signed | None, what the source says, source, its address)
STATUS = {
    "udhr": (None, _NOT_TREATY, None, None),
    "iccpr": ("yes", "Nepal joined by accession on 14 May 1991. The UN list also carries Nepal's notices of rights suspended in emergencies, from 2002.", "IV-4", 4),
    "icescr": ("yes", "Nepal joined by accession on 14 May 1991.", "IV-3", 4),
    "cedaw": ("yes", "Nepal signed on 5 February 1991 and ratified on 22 April 1991.", "IV-8", 4),
    "crc": ("yes", "Nepal signed on 26 January 1990 and ratified on 14 September 1990.", "IV-11", 4),
    "cat": ("yes", "Nepal joined by accession on 14 May 1991.", "IV-9", 4),
    "cerd": ("yes", "Nepal joined by accession on 30 January 1971, with a declaration on its Constitution and on how it reads articles 4 and 6, "
                    "and a reservation on article 22 (disputes).", "IV-2", 4),
    "crpd": ("yes", "Nepal signed on 3 January 2008 and ratified on 7 May 2010.", "IV-15", 4),
    "genocide": ("yes", "Nepal joined by accession on 17 January 1969.", "IV-1", 4),
    "vclt": ("signed", "Nepal signed on 23 May 1969. No ratification is listed.", "XXIII-1", 23),
    "rome": ("no", "Nepal isn't listed: it has neither signed nor joined.", "XVIII-10", 18),
    "uncac": ("yes", "Nepal signed on 10 December 2003 and ratified on 29 March 2011, with a reservation on article 66 (disputes).", "XVIII-14", 18),
    "fctc": ("yes", "Nepal signed on 3 December 2003 and ratified on 7 November 2006.", "IX-4", 9),
    "traffic": ("yes", "Nepal joined by accession on 10 December 2002.", "VII-11-a", 7),
    "pops": ("yes", "Nepal signed on 5 April 2002 and ratified on 6 March 2007.", "XXVII-15", 27),
    "cbd": ("yes", "Nepal signed on 12 June 1992 and ratified on 23 November 1993.", "XXVII-8", 27),
    "charter": ("yes", "Nepal became a member of the United Nations on 14 December 1955 (General Assembly resolution 995 (X)).", "I-2", 1),
    "gc4": ("yes", "The Law Commission's Nepali text says Nepal approved it on 7 February 1964.", None, LC + "1719903049_58.pdf"),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS treaty_docs (
    key TEXT, lang TEXT, url TEXT, page_url TEXT, label TEXT, file TEXT, sha256 TEXT, pages INTEGER, fetched_at TEXT, error TEXT,
    PRIMARY KEY (key, lang)
);
CREATE TABLE IF NOT EXISTS treaty_articles (
    key TEXT, lang TEXT, num INTEGER,      -- 0: what stands before article 1 (title and preamble)
    areas TEXT,                            -- JSON [[page, x0, y0, x1, y1], …] in points, in reading order
    how TEXT,                              -- read | between: its number is misprinted or misread, but it stands between its neighbours
    PRIMARY KEY (key, lang, num)
);
"""
_DIG = str.maketrans("!@#$%^&*()०१२३४५६७८९", "12345678900123456789")
_NE = re.compile(r"^(?:(?:wf)*w?f?/f|w/f|(?:धा){0,3}धारा(?:\s*रा){0,3})\s*[–-]?\s*([!@#$%^&*()]{1,12}|[०-९]{1,12}|\d{1,12})(?![!@#$%^&*()०-९\d])")
_EN = re.compile(r"^\W{0,2}(A\s?r\s?t\s?i\s?c\s?l\s?e)\s*(\d{1,3}|[IVXL]+)\b\s*(?=$|[.,:;\-–]|[A-Z(])", re.I)
_REF = re.compile(r"^Article \S+;$")          # a line of text that happens to start with "Article 136;"
_EN_ANY = re.compile(r"^\W{0,2}(?:ARTICLE|A\s?rticle)\b\s*(\S{0,4})")
# articles whose number the file's text layer garbles beyond reading, marked by eye: (page, y)
MARKS = {("cerd", "en"): {3: (4, 421)}}
_ROM = {"I": 1, "V": 5, "X": 10, "L": 50}


def _roman(s):
    t = 0
    for a, b in zip(s, s[1:] + " "):
        t += -_ROM[a] if _ROM.get(b, 0) > _ROM[a] else _ROM[a]
    return t


def _lines(doc, lang, src):
    """[(page, column, y, x, y1, x1, text)] of the treaty's own pages, in reading order."""
    out = []
    a, b = src.get("pages") or (0, len(doc) - 1)
    for n in range(a, min(b, len(doc) - 1) + 1):
        page = doc[n]
        if lang == "en" and not src.get("columns"):
            t = page.get_text()      # a bilingual volume: the French pages are left out
            if len(re.findall(r"\b(?:les|des|et|la|du|sont)\b", t, re.I)) * 2 >= len(re.findall(r"\b(?:the|and|of|shall)\b", t, re.I)):
                continue
        mid = page.rect.width / 2
        top, foot = (12 if src.get("columns") else 44, 40) if lang == "en" else (60, 62)
        seen = set()
        for bl in page.get_text("dict")["blocks"]:
            for ln in bl.get("lines", []):
                t = "".join(s["text"] for s in ln["spans"]).strip()
                x0, y0, x1, y1 = ln["bbox"]
                if not t or y1 < top or y0 > page.rect.height - foot or (round(y0 / 3), t) in seen:
                    continue
                seen.add((round(y0 / 3), t))       # bold printed four times over
                out.append((n, int(x0 >= mid - 12) if src.get("columns") else 0, y0, x0, y1, x1, t))
    return sorted(out, key=lambda r: (r[0], r[1], r[2], r[3]))


def _number(t, lang):
    if lang == "ne":
        m = _NE.match(t)
        if not m or len(t[m.end():].strip()) > 2:      # a heading stands alone; "धारा १२३ ले …" is a line of text
            return None
        d = m.group(1).translate(_DIG)
        d = re.sub(r"(\d)\1{3}", r"\1", d)          # "२२२२": a digit printed four times over
        return int(d) if len(d) <= 3 else -1
    m = _EN.match(t)
    if m and m.group(1)[0] == "A" and not _REF.match(t):
        g = m.group(2)
        return int(g) if g.isdigit() else _roman(g.upper())
    return -1 if _EN_ANY.match(t) and len(t) < 26 and not _REF.match(t) else None


def place(doc, key, lang, src):
    """{article number: (line index, how)} and the lines."""
    total = treaty.BY_KEY[key].articles
    lines = _lines(doc, lang, src)
    heads = [(i, _number(ln[6], lang)) for i, ln in enumerate(lines)]
    heads = [(i, n) for i, n in heads if n is not None]
    caps = [i for i, _ in heads if lines[i][6].lstrip().startswith("ARTICLE")]
    if len(caps) > len(heads) / 2:      # headings in capitals: "Article 98. Such amounts …" is a line of text
        heads = [(i, n) for i, n in heads if i in set(caps)]
    for n, (p, y) in MARKS.get((key, lang), {}).items():
        i = next(i for i, ln in enumerate(lines) if ln[0] == p and abs(ln[2] - y) < 3)
        heads = sorted([h for h in heads if h[0] != i] + [(i, n)])
    found, last, at = {}, 0, -1
    for j, (i, n) in enumerate(heads):
        if last < n <= min(last + 5, total) and not (n > last + 1 and any(m == last + 1 for _, m in heads[j + 1:j + 6])):
            found[n] = (i, "read")
            last, at = n, i
    # numbers misread by the scan ("ARTICLE II" for 11, "ARTICLE So" for 80): as many headings stand between the two
    # neighbours as there are articles missing there, so each is the one its place says
    n = 1
    while n <= total:
        if n in found:
            n += 1
            continue
        e = n
        while e <= total and e not in found:
            e += 1
        lo = found[n - 1][0] if n - 1 in found else -1
        hi = found[e][0] if e in found else len(lines)
        cand = [i for i, _ in heads if lo < i < hi]
        if len(cand) == e - n:
            for k, i in enumerate(cand):
                found[n + k] = (i, "between")
        n = e
    return lines, found


# a part, chapter or section heading between two articles ("PART III", "CHAPTER XVH" as scanned, "efu #", "kl/R5]b !", "v08 !"):
# an article's picture stops there, or the next part's heading shows under it (2026-12-21)
_PART = re.compile(r"^\W{0,2}(?:(?:PART|CHAPTER|SECTION)\s*[IVXLCDHWÏ\d]{0,6}\.?|(?:efu|v08|भाग|खण्ड)\s*[–-]?\s*[!@#$%^&*()०-९\d]{1,3}"
                   r"|(?:kl/R5\]?b?|परिच्छेद)\s*[–-]?\s*[!@#$%^&*()०-९\d]{0,4})\s*$")


def _areas(doc, lines, a, b, src):
    """The page areas from line a up to line b (b not included)."""
    out, groups = [], {}
    part, last = 0, None
    for ln in lines[a:b]:            # a blank stretch of the page (a title page, the space above a footnote) is left out
        part = part + 1 if last and last[:2] == ln[:2] and ln[2] - last[4] > 90 else part
        groups.setdefault((ln[0], ln[1], part), []).append(ln)
        last = ln
    for (p, col, _), ls in sorted(groups.items()):
        w = doc[p].rect.width
        if src.get("columns"):
            x0, x1 = (max(0, min(l[3] for l in lines if (l[0], l[1]) == (p, col)) - 10),
                      min(w, max(l[5] for l in lines if (l[0], l[1]) == (p, col)) + 10))
        else:
            x0, x1 = max(0, min(l[3] for l in lines if l[0] == p) - 14), min(w, max(l[5] for l in lines if l[0] == p) + 14)
        y0, y1 = min(l[2] for l in ls) - 1, max(l[4] for l in ls) + 2
        if ls and y1 - y0 > 6:
            out.append([p, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)])
    return out


def index(key, lang, src, path):
    import fitz
    doc = fitz.open(path)
    total = treaty.BY_KEY[key].articles
    rows = []
    if src.get("booklet"):           # one article to a page, its number drawn beside the text
        for n in range(1, total + 1):
            p = src["booklet"] + 2 * (n - 1)
            if "Article" not in doc[p].get_text():
                raise ValueError("page %d of the booklet isn't an article" % p)
            text = [b for b in doc[p].get_text("blocks") if b[4].strip() and b[3] < doc[p].rect.height - 60]
            rows.append((n, [[p, 60, 48, doc[p].rect.width - 40, round(max(170, max(b[3] for b in text) + 10), 1)]], "read"))
        return len(doc), rows
    lines, found = place(doc, key, lang, src)
    order = sorted((i, n, how) for n, (i, how) in found.items())
    if order:
        rows.append((0, _areas(doc, lines, 0, order[0][0], src)[-3:], "read"))
    for k, (i, n, how) in enumerate(order):
        if k + 1 < len(order):
            end, nxt = order[k + 1][0], order[k + 1][1]
        else:                        # the last article: to the end of its page
            end, nxt = next((j for j in range(i, len(lines)) if lines[j][0] != lines[i][0]), len(lines)), n + 1
        end = next((j for j in range(i + 1, end) if _PART.match(lines[j][6])), end)
        if nxt != n + 1:
            how = "runs-on"          # the next number wasn't found, so the next article's text follows in the same picture
        rows.append((n, _areas(doc, lines, i, end, src), how))
    return len(doc), rows


def connect():
    con = store.connect()
    con.executescript(SCHEMA)
    return con


def build(check=False):
    import datetime
    con = connect()
    for key, langs in SOURCES.items():
        for lang, src in langs.items():
            name = "treaty_%s_%s.pdf" % (key, lang)
            path = os.path.join(store.PDF_DIR, name)
            if not os.path.exists(path):
                req = urllib.request.Request(src["url"], headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                body = urllib.request.urlopen(req, timeout=120).read()
                if body[:4] != b"%PDF":
                    print("NOT A PDF", key, lang, src["url"])
                    continue
                with open(path, "wb") as f:
                    f.write(body)
            pages, rows = index(key, lang, src, path)
            got = {n: how for n, _, how in rows}
            total = treaty.BY_KEY[key].articles
            print("%-9s %s  %d of %d; missing %s; by place %s; runs on %s" % (
                key, lang, len([n for n in got if n]), total, [n for n in range(1, total + 1) if n not in got],
                [n for n in got if got[n] == "between"], [n for n in got if got[n] == "runs-on"]))
            if check:
                continue
            with open(path, "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            con.execute("INSERT OR REPLACE INTO treaty_docs VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                        (key, lang, src["url"], src.get("page"), src.get("label") or (LC_LABEL if lang == "ne" else TS_LABEL), name, sha, pages,
                         datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")))
            con.execute("DELETE FROM treaty_articles WHERE key=? AND lang=?", (key, lang))
            con.executemany("INSERT INTO treaty_articles VALUES (?,?,?,?,?)", [(key, lang, n, json.dumps(a), how) for n, a, how in rows])
            con.commit()
    con.close()


# ------------------------------------------------------------------ answers for the app
def status(t):
    s = STATUS.get(t.key)
    if not s:
        return {"member": None, "text": "Whether Nepal joined it: information unavailable.", "source": None, "url": None}
    member, text, no, ch = s
    if isinstance(ch, int):
        return {"member": member, "text": text, "source": "UN Treaty Collection, as at %s" % AS_AT, "url": UNTC.format(no, ch)}
    return {"member": member, "text": text, "source": LC_LABEL if ch else None, "url": ch}


def has_text(key):
    return key in SOURCES


def resolve(con, t, num, sub=""):
    """The article (num 0: title and preamble) in each language there is, with why not where there isn't."""
    con.executescript(SCHEMA)
    parts = []         # English first: for international law it is the text to read (Suyog, 2026-12-18)
    for lang, what in (("en", "English official text"), ("ne", "Nepali translation")):
        d = con.execute("SELECT * FROM treaty_docs WHERE key=? AND lang=?", (t.key, lang)).fetchone()
        p = {"lang": lang, "what": what, "areas": [], "reason": None}
        if t.key == "gc":
            p["reason"] = "there are four Geneva Conventions of 1949 and the judgement doesn't say which one"
        elif not d:
            p["reason"] = ("no official Nepali translation was found on the Law Commission's site" + (
                "; the UN Information Centre in Nepal lists one, but its file needs a sign-in" if t.key == "udhr" else "") if lang == "ne"
                           else "NajirKosh doesn't have this treaty's official text yet")
        else:
            p["doc"] = {"url": d["url"], "page_url": d["page_url"], "label": d["label"], "fetched_at": (d["fetched_at"] or "")[:10]}
            r = con.execute("SELECT * FROM treaty_articles WHERE key=? AND lang=? AND num=?", (t.key, lang, num)).fetchone()
            if r is None:
                p["reason"] = "the article's place in the official file couldn't be found" if num else "the opening of the file couldn't be found"
            else:
                a = json.loads(r["areas"])
                p["areas"] = [{"src": "/api/statute/treaty/%s/%s/%d/%d.png?v=%s" % (t.key, lang, num, i, hashlib.md5(("%s%s" % (d["sha256"], x)).encode()).hexdigest()[:6]), "page": x[0] + 1,
                               "w": round(x[3] - x[1]), "h": round(x[4] - x[2])} for i, x in enumerate(a)]
                p["how"] = r["how"]
        parts.append(p)
    found = any(p["areas"] for p in parts)
    # one language is enough: what the other lacks is said only when there is no text at all, and once
    parts = [p for p in parts if p["areas"]] if found else parts[:1]
    return {"status": "treaty", "found": found, "name": t.name, "en": t.en, "kind": t.kind, "num": num, "sub": sub,
            "nepal": status(t), "parts": parts}


def answer(con, prov):
    """For /api/statute: prov as shown ("… प्रतिज्ञापत्र, 1966 — धारा 2(3)") or a treaty's name. None when it isn't a treaty."""
    act, sep, sec = prov.partition(" — ")
    name = treaty.canonical(act)
    if not name:
        return None
    t = treaty.BY_NAME[name]
    if not sep:
        return resolve(con, t, 0)
    m = re.match(r"धारा\s*(\d+)\s*(.*)$", sec)
    if not m or not treaty.has_article(t, m.group(1)):
        r = resolve(con, t, 0)
        r.update(found=False, parts=[], problem="it has %d articles, and no %s" % (t.articles, sec))
        return r
    return resolve(con, t, int(m.group(1)), m.group(2))


def image(con, key, lang, num, i):
    import fitz
    d = con.execute("SELECT file, sha256 FROM treaty_docs WHERE key=? AND lang=?", (key, lang)).fetchone()
    r = con.execute("SELECT areas FROM treaty_articles WHERE key=? AND lang=? AND num=?", (key, lang, num)).fetchone()
    if not d or not r:
        return None
    areas = json.loads(r["areas"])
    if not 0 <= i < len(areas):
        return None
    p, x0, y0, x1, y1 = areas[i]
    path = os.path.join(store.IMG_DIR, "treaty_%s_%s_%d_%s.png" % (key, lang, num, hashlib.md5(("%s%s" % (d["sha256"], areas[i])).encode()).hexdigest()[:10]))
    if not os.path.exists(path):
        png = fitz.open(os.path.join(store.PDF_DIR, d["file"]))[p].get_pixmap(matrix=fitz.Matrix(2.4, 2.4), clip=fitz.Rect(x0, y0, x1, y1), alpha=False).tobytes("png")
        os.makedirs(store.IMG_DIR, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
    with open(path, "rb") as f:
        return f.read()


if __name__ == "__main__":
    build(check="--check" in sys.argv)
