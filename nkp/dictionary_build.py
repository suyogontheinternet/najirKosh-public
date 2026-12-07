"""Build the legal-dictionary table from the Law Commission's official PDF.

Source: नेपाल कानून आयोग, कानूनी शब्दकोश, first edition, 2082 असार (ISBN 9789937187602), downloaded from
https://lawcommission.gov.np/content/13529/law-dictionary/ and kept at data/lawcommission/kanuni-shabdakosh-2082.pdf.

    .venv\\Scripts\\python.exe -m nkp.dictionary_build      # PDF -> data/dictionary.sqlite3 + review list

The PDF's own characters are kept as they are, spaces included (PyMuPDF reads the PDF's space glyphs; nothing is
reworded, corrected or added). Only the layout is undone: the running header, page numbers and letter headings are
dropped, and the lines of a paragraph are put back together. Anything the parser is unsure of goes to
data/lawcommission/dictionary-review.txt for checking against the PDF.
"""
import collections
import json
import os
import re
import sqlite3
import sys
import unicodedata

from nkp.db import ROOT

DATA = os.path.join(ROOT, "data")
SRC_DIR = os.path.join(DATA, "lawcommission")
PDF = os.path.join(SRC_DIR, "kanuni-shabdakosh-2082.pdf")
OUT = os.path.join(DATA, "dictionary.sqlite3")
SOURCE = {
    "title": "कानूनी शब्दकोश",
    "publisher": "नेपाल कानून आयोग",
    "edition": "प्रथम संस्करण, २०८२ असार",
    "isbn": "9789937187602",
    "url": "https://lawcommission.gov.np/content/13529/law-dictionary/",
    "page_offset": 25,          # printed page = PDF page - 25
}
HEADERS = {"नेपाल कानून आयोग", "कानूनी शब्दकोश", "नेपाल कानून आयोग कानूनी शब्दकोश"}
ZW = "‌‍"
DEV = "ऀ-ॿ"
# word classes (the dictionary's own abbreviations); a run-on entry is accepted only when one of these, or "[", follows
POS = r"(?:ना|नाप|वि|क्रि|क्रिवि|क्रिप|सक्रि|अक्रि|नायो|संयो|सर्व|विप|विस्म|निपा|उप|प्रत्य|पद|पदा|ना/वि|वि/ना)(?:\s?/\s?(?:ना|नाप|वि|क्रि|क्रिवि|क्रिप))?\s?\."
HEAD = r"[^\s()\[\]।;:,\-–—0-9०-९.][^\[\]।;\n]{0,100}?"      # ":" allowed inside: it stands for visarga (पुन:स्थापना)
EN = r"(?P<en>[^()]*(?:\([^()]*\)[^()]*)*)"
ENTRY_SQ = re.compile(r"(?P<head>%s)\s*\[(?P<en>[A-Za-z][^\[\]]*(?:\([^()]*\)[^\[\]]*)*)\]\s*[-–—]\s*" % HEAD)
# "शब्द (English)- …" (an English term with a dash is enough), or without the dash when a word class or "[" follows
ENTRY = re.compile(r"(?P<head>%s)\s*\(%s\)\s*(?:[-–—]\s*(?=\S)|(?=%s|\[))" % (HEAD, EN, POS))
UNMAPPED = r"[\x00-\x08\x0b-\x1f\ufffd]"   # glyphs the PDF maps to no letter
ENTRY_NO_EN = re.compile(r"(?P<head>%s)\s*[-–—]\s*(?=%s)" % (HEAD, POS))
RUN_ON = re.compile(r"(?<=[।\]])\s*(?=[%s][^\[\]।;\n]{0,100}?\s*\([A-Za-z][^()]*(?:\([^()]*\)[^()]*)*\)\s*(?:[-–—]|%s|\[))" % (DEV, POS))


def key(s):
    """Lookup key: NFC, no invisible joiners, single spaces, no surrounding punctuation, lower-case English."""
    s = unicodedata.normalize("NFC", s or "")
    s = re.sub("[%s]" % ZW, "", s)
    s = re.sub(r"[\s ]+", " ", s)
    return s.strip(" .,;:।|'\"‘’“”()[]{}-–—").lower()


# ---------------------------------------------------------------------------------------------------------- reading
def page_rows(page):
    """The text rows of one PDF page, top to bottom; fragments on the same baseline are joined left to right."""
    frags = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"])
            if t:
                x0, y0, x1, y1 = l["bbox"]
                frags.append(((y0 + y1) / 2, x0, t))
    frags.sort()
    rows = []
    for c, x, t in frags:
        if rows and abs(rows[-1][0] - c) < 6:
            rows[-1][1].append((x, t))
        else:
            rows.append([c, [(x, t)]])
    out = []
    for _, fs in rows:
        t = "".join(t for _, t in sorted(fs))
        if t.strip() in HEADERS or re.fullmatch(r"\s*\d{1,3}\s*", t):
            continue
        out.append(t)
    return out


def paragraphs():
    """(page marks, paragraph) in reading order; marks are (offset, printed page) where each page's text starts.
    A row that ends without a space or hyphen ends a paragraph."""
    import fitz  # PyMuPDF
    doc = fitz.open(PDF)
    off = SOURCE["page_offset"]
    buf, marks = "", []
    for i in range(off, doc.page_count):
        rows = page_rows(doc[i])
        if any(re.search(r"सन्दर्भ\s*-\s*सामग्री\s*सूची", r) for r in rows):
            break
        printed = i + 1 - off
        for r in rows:
            if re.fullmatch(r"\s*[%s]{1,2}\s*" % DEV, r):       # letter heading (अ, आ …)
                continue
            if not marks or marks[-1][1] != printed:
                marks.append((len(buf), printed))
            buf += r
            if not (r.endswith(" ") or r.endswith("-")):
                yield marks, buf
                buf, marks = "", []
    if buf.strip():
        yield marks, buf


def page_at(marks, offset):
    return [p for o, p in marks if o <= offset][-1]


def parse():
    entries, review = [], []
    cur = None
    for marks, para in paragraphs():
        cuts = [0] + [m.start() for m in RUN_ON.finditer(para) if m.start() > 0]
        for a, b in zip(cuts, cuts[1:] + [len(para)]):
            part = para[a:b].strip()
            if not part:
                continue
            page, last = page_at(marks, a + len(para[a:b]) - len(para[a:b].lstrip())), page_at(marks, max(a, b - 1))
            m = ENTRY.match(part) or ENTRY_SQ.match(part) or ENTRY_NO_EN.match(part)
            if m:
                cur = {"head": m.group("head").strip(), "en": (m.groupdict().get("en") or "").strip(),
                       "text": part, "page": page, "page_end": last}
                entries.append(cur)
            elif cur:
                # a second sense on its own line ("वि. …") or a "[हे. …]" reference on the next line
                cur["text"] += ("" if cur["text"].endswith("-") else " ") + part
                cur["page_end"] = last
                if not re.match(r"(%s|\[|\()" % POS, part):
                    review.append((page, "joined to the entry before (check it is not a separate entry)", cur["head"], part[:160]))
            else:
                review.append((page, "text before the first entry", "", part[:160]))
    return entries, review


def check(e):
    """Signs that the PDF reading order went wrong inside this entry."""
    bad = []
    if re.search(r"(^|\s)[ा-ौॢॣ]", e["text"]):
        bad.append("a word starts with a vowel sign")
    if len(e["head"]) > 70:
        bad.append("very long headword")
    return bad


def build():
    if not os.path.exists(PDF):
        sys.exit("Missing %s - download it from %s" % (PDF, SOURCE["url"]))
    entries, review = parse()
    for e in entries:
        m = re.match(r".+?\)?\s*[-–—]?\s*(?P<pos>%s)" % POS, e["text"][len(e["head"]):len(e["head"]) + len(e["en"]) + 30])
        e["pos"] = m.group("pos") if m else ""
        e["variants"] = [h.strip() for h in re.split(r"\s*/\s*", e["head"]) if h.strip()]
        # justified-line padding: runs of spaces become one; a glyph the PDF gives no letter for is shown as [?]
        e["text"] = re.sub(" {2,}", " ", e["text"])
        e["unclear"] = len(re.findall(UNMAPPED, e["text"]))
        e["text"] = re.sub(UNMAPPED, "[?]", e["text"])
        if e["unclear"]:
            review.append((e["page"], "a character the PDF does not map to a letter (shown as [?])", e["head"], e["text"][:160]))
        for why in check(e):
            review.append((e["page"], why, e["head"], e["text"][:160]))

    tmp = OUT + ".new"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript("""
        CREATE TABLE entries(id INTEGER PRIMARY KEY, head TEXT, variants TEXT, english TEXT, pos TEXT,
                             text TEXT, page INTEGER, page_end INTEGER, unclear INTEGER);
        CREATE TABLE keys(key TEXT, entry_id INTEGER, kind TEXT);
        CREATE INDEX keys_key ON keys(key);
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    for i, e in enumerate(entries, 1):
        con.execute("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)",
                    (i, e["head"], json.dumps(e["variants"], ensure_ascii=False), e["en"], e["pos"], e["text"], e["page"], e["page_end"], e["unclear"]))
        ks = {(key(v), "head") for v in e["variants"]} | {(key(e["head"]), "head")}
        if e["en"]:
            ks |= {(key(x), "english") for x in re.split(r"\s*[,;/]\s*|\s+or\s+", e["en"]) if key(x)}
            ks.add((key(e["en"]), "english"))
        for k, kind in ks:
            if k:
                con.execute("INSERT INTO keys VALUES (?,?,?)", (k, i, kind))
    con.execute("INSERT INTO meta VALUES ('source', ?)", (json.dumps(SOURCE, ensure_ascii=False),))
    con.execute("INSERT INTO meta VALUES ('entries', ?)", (str(len(entries)),))
    con.commit()
    con.close()
    os.replace(tmp, OUT)

    with open(os.path.join(SRC_DIR, "dictionary-review.txt"), "w", encoding="utf-8") as f:
        f.write("Check these against the PDF (printed page, why, entry, text)\n")
        for r in review:
            f.write("p.%d\t%s\t%s\t%s\n" % r)
    per_page = collections.Counter(e["page"] for e in entries)
    whys = collections.Counter(r[1] for r in review)
    print("entries %d on %d pages; pages with no new entry: %s; review: %s"
          % (len(entries), len(per_page), [p for p in range(1, max(per_page) + 1) if p not in per_page], dict(whys)))


if __name__ == "__main__":
    build()
