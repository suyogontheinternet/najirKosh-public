"""Find where each numbered section starts in an official PDF, and which amendment footnotes touch it.

The PDFs' text layer has garbled letters but correct Devanagari digits, so only the numbers are trusted:
a section starts on a line at the left margin that begins with a number and a full stop ("२३.", "३क.").
Numbers must go up in order; a lower number (a schedule's own list) is ignored. Amendment marks are symbol
glyphs placed in the text; the footnote at the foot of the same page starts with the same glyph and ends
"... ऐन, २०७५ द्वारा संशोधित।", so the glyph tells which year amended that part.
"""
import datetime
import json
import re

import fitz  # PyMuPDF

DEV = str.maketrans("०१२३४५६७८९", "0123456789")
# files typed in the old Preeti font: ! @ # $ % ^ & * ( ) are the digits 1-9, 0, "=" the full stop, s v u 3 क ख ग घ
PREETI = str.maketrans("!@#$%^&*()", "1234567890")
PREETI_LETTER = {"s": "क", "v": "ख", "u": "ग", "3": "घ", "ª": "ङ", "r": "च", "": ""}
PREETI_RE = re.compile(r"^([!@#$%^&*()]{1,3})([svu3ªr]?)\s*=(?![!@#$%^&*()])")
PREETI_ALONE = re.compile(r"^([!@#$%^&*()]{1,3})([svu3ªr]?)$")   # the "=" left out: only taken as the next number
PREETI_YEAR = re.compile(r"(?<![!@#$%^&*()])[@!][!@#$%^&*()]{3}(?![!@#$%^&*()])")
# "@)^#÷!)÷!": Preeti's "÷" is the "/" between the parts of a date (2026-12-08: was "." only, so a 12-row list of
# amendments dated that way was read as sections 1-12, the अन्तरिम संविधान's "धारा 12" among them)
PREETI_DATE = re.compile(r"([@!][!@#$%^&*()]{3})\s*[.÷/]\s*([!@#$%^&*()]{1,2})\s*[.÷/]\s*([!@#$%^&*()]{1,2})")
# not a cross-reference that a wrapped line happens to start with: "१०घ.को उपदफा (२) बमोजिम…" (2026-12-08)
XREF = r"(?!\s*(?:को|का|की|मा|ले|बमोजिम|बमोशजम|बमोस्जम|बमोत्तजम|अनुसार|सम्म|देखि|वा|र|तथा)(?![ऀ-ॿ]))"
XREF_RX = re.compile(XREF.replace("(?!", "(?=", 1))   # a cross-reference ("२५. मा ...", "७. बमोजिम"), not a heading
SEC_RE = re.compile(r"^([0-9०-९]{1,3})([क-ह]?)\s*(?:\.|(?<=[0-9क-ह])=)(?![0-9०-९])")   # "1=": ASCII digits with Preeti's full stop
SEC_ALONE = re.compile(r"^([0-9०-९]{1,3})([क-ह]?)\s*\.?$")   # the number on a line of its own
LEAD_SYM = re.compile(r"^[^\wऀ-ॿ(!@#$%^&*)]+")
# In the garbled text layer ख (and झ) both come out as the vowel sign "ि": "२६ि." is दफा २६ख. Which letter it is
# follows from the order: the letter after the previous one of the same number (after a bare number: ख).
SEC_AMBIG = re.compile(r"^([0-9०-९]{1,3})ि\s*\.(?![0-9०-९])")
LETTERS = "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह"
SEC_LOOSE = re.compile(r"^([0-9०-९]{1,3})([क-ह]?)\s+[ऀ-ॣ॰-ॿ]")   # the full stop left out by mistake
# Devanagari digits, some typed as ASCII ("२०५०।0७।0३", the 0 an ASCII zero): 2026-12-08, Devanagari-only missed those
DATE_RE = re.compile(r"([०-९0-9]{4})\s*[।/.-]\s*([०-९0-9]{1,2})\s*[।/.-]\s*([०-९0-9]{1,2})")
YEAR_RE = re.compile(r"[०-९]{4}")
HEADER_Y = 50     # the "www.lawcommission.gov.np" line
MAIN_SIZE = 10.8  # footnotes are set at about 10pt, the text at 12


def is_mark(s):
    t = s.strip()
    return bool(t) and all("" <= ch <= "" or ch in "*✱⊕†‡§¤" for ch in t)


DINGBAT_FONT = re.compile(r"Dingbat|Wingding|Webding", re.I)   # amendment signs set as letters ("I" in ZapfDingbats)


def page_lines(page):
    """[(x0, y0, size, text, marks)] for each line, marks = symbol glyphs in it. Only text that starts on the
    page: a page cut from a two-page sheet still carries the other half's text, outside its edges."""
    out = []
    width = page.rect.width
    rot = page.rotation_matrix if page.rotation else None
    for b in page.get_text("dict", clip=page.rect)["blocks"]:
        for ln in b.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            mk = lambda s: is_mark(s["text"]) or (DINGBAT_FONT.search(s.get("font", "")) and len(s["text"].strip()) <= 2)
            marks = [s["text"].strip() for s in spans if mk(s)]
            text = "".join(s["text"] for s in ln["spans"] if not mk(s))
            size = max(s["size"] for s in spans if not mk(s)) if any(not mk(s) for s in spans) else spans[0]["size"]
            if rot is not None:   # a rotated page: the text comes in the unrotated page's coordinates
                boxes = [fitz.Rect(s["bbox"]) * rot for s in spans]
                x0, y0 = min(b.x0 for b in boxes), min(b.y0 for b in boxes)
            else:
                x0 = min(s["bbox"][0] for s in spans)
                y0 = min(s["bbox"][1] for s in spans)
            if x0 < -2 or x0 > width - 5:
                continue
            out.append((x0, y0, size, text.strip(), marks))
    out.sort(key=lambda r: (round(r[1] / 3), r[0]))
    return out


def main_size(doc, structure=None):
    """The size that separates the text from the footnotes. lawcommission.gov.np sets its text at 12pt; some
    files (the Ministry of Law's among them) at 10pt with 8pt footnotes; a 'numbered' file (see numbered_marks)
    at 14.5pt with 12pt footnotes."""
    key = (getattr(doc, "name", None), structure == "numbered")
    if key in _MAIN_CACHE:
        return _MAIN_CACHE[key]
    count = {}
    for pn in range(min(doc.page_count, 8)):
        for x, y, size, t, m in page_lines(doc[pn]):
            count[round(size)] = count.get(round(size), 0) + len(t)
    common = max(count, key=count.get) if count else 12
    out = MAIN_SIZE if common >= 11.5 and structure != "numbered" else common * 0.9
    _MAIN_CACHE[key] = out
    return out


_MAIN_CACHE = {}


REPEATED = re.compile(r"^([!@#$%^&*()]{1,3}[svu3ªr]?=)\1{2,}")


def once(t):
    """Bold made by printing the section number several times over, with its heading after it ("&=&=&=&=  lhNnf ...")."""
    return REPEATED.sub(r"\1", t)


def footnote_top(lines, height, main=MAIN_SIZE):
    # an amendment sign set small right before a section's number ("<sign>७.") is in the text, not the first footnote: it cut
    # the rest of the page off (न्याय प्रशासन ऐन २०४८ दफा ७ and ८, 2026-12-20). Only before a section's number: a footnote's
    # own words can be set as large as the text
    secs = [y for x, y, size, t, m in lines if size >= main and (SEC_RE.match(once(t)) or PREETI_RE.match(once(t)))]
    ys = [y for x, y, size, t, m in lines if size < main and y > height * 0.45 and (t or m)
          and (t or not any(abs(y - y2) < 4 for y2 in secs))]
    return min(ys) - 2 if ys else None


ORDINALS = [("पहिलो", 1), ("दोस्रो", 2), ("तेस्रो", 3), ("चौथो", 4), ("पाँचौ", 5), ("पाचौ", 5), ("छैटौ", 6), ("सातौ", 7),
            ("आठौ", 8), ("नवौ", 9), ("दशौ", 10)]


def footnotes(lines, top, main=MAIN_SIZE):
    """{glyph: (year, ordinal)} for this page's amendment footnotes; "दोस्रो संशोधनद्वारा ..." gives no year but
    the 2nd amendment, which the list on page 1 dates."""
    if top is None:
        return {}
    notes, cur = [], None
    for x, y, size, t, m in lines:
        if y < top or size >= main + 1:
            continue
        if m:
            cur = [m[0], t]
            notes.append(cur)
        elif cur is not None:
            cur[1] += " " + t
    out = {}
    for g, t in notes:
        years = [int(y.translate(DEV)) for y in YEAR_RE.findall(t)] or [int(y.translate(PREETI)) for y in PREETI_YEAR.findall(t)]
        ordinal = next((n for w, n in ORDINALS if w in t), None)
        out[g] = (years[-1] if years else None, ordinal)
    return out


# the same ordinals as typed in Preeti: पहिलो, दोस्रो, तेस्रो, चौथो, पाँचौं, छैठौं, सातौं, आठौं, नवौं, दशौं
PREETI_ORDINALS = [("klxnf", 1), ("bf];|f", 2), ("t];|f", 3), ("rf}yf", 4), ("kfFrf", 5), ("5}7f", 6), (";ftf", 7), ("cf7f", 8),
                   ("gjf}", 9), ("bzf}", 10), ("5f}7f", 6), ("P3f/f", 11)]   # "5f}7f": a typing slip for छैठौं in doc 761


def mark_pictures(page):
    """Footnote numbers drawn as small pictures, as boxes in reading order: (in the text, at the footnotes).
    A footnote's own number stands at the left edge with the small footnote text right after it."""
    h = page.rect.height
    if not page.get_images():
        return [], []
    boxes = [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    boxes = [b for b in boxes if HEADER_Y < b.y0 < h - 40 and b.height < 12 and b.width < 25]
    spans = [s for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"] if s["text"].strip()]
    # a few of the numbers (६ and २५२ in doc 761) are ordinary small text instead
    boxes += [fitz.Rect(s["bbox"]) for s in spans if s["font"].upper().startswith("FONTASY_") and s["size"] < 9.5
              and s["text"].strip().isdigit() and HEADER_Y < s["bbox"][1] < h - 40]
    notes = [(s["bbox"][1], s["bbox"][0]) for s in spans if s["size"] < 12.5 and s["bbox"][1] > h * 0.4]
    foot = [b for b in boxes if b.x0 < 115 and b.height < 8.5 and any(-2 < y - b.y0 < 6 and 5 < x - b.x0 < 50 for y, x in notes)]
    foot = [b for b in foot if not any(abs(a.y0 - b.y0) < 2 and a.x0 < b.x0 for a in foot)]   # one number a line; a blank picture may follow it
    end = min([b.y0 - 3 for b in foot] + [h - 105])   # lower down it is the page number or a blank picture
    text = [b for b in boxes if b not in foot and b.y0 < end]
    return sorted(text, key=lambda b: (round(b.y0 / 4), b.x0)), sorted(foot, key=lambda b: b.y0)


def numbered_marks(doc):
    """A file (supremecourt.gov.np's court rules, 2026-12-16) whose amendment footnotes are numbered १, २, ३ … through
    the whole file, each number drawn as a small picture, so the text layer has none of them. The n-th picture in the
    text belongs to the n-th footnote (a footnote may be printed on the page after its mark). Same shape as
    find_sections' page_marks; when the two counts differ no footnote can be trusted, and every mark stays undated."""
    per_page, notes = [], []
    for page in doc:
        text, foot = mark_pictures(page)
        per_page.append([b.y0 for b in text])
        rows = [(s["bbox"][1], s["text"]) for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
                if s["text"].strip() and s["size"] < 12.5]
        for i, b in enumerate(foot):
            end = foot[i + 1].y0 - 1 if i + 1 < len(foot) else page.rect.height - 70
            t = " ".join(x for y, x in sorted(rows) if b.y0 - 1 <= y < end)
            # "पहिलो संशोधनद्वारा थप भै चौथो संशोधनद्वारा संशोधित": the latest one is what dates the text
            notes.append(max((n for w, n in PREETI_ORDINALS if w in t), default=None))
    ok = sum(map(len, per_page)) == len(notes)
    out, k = [], 0
    for ys in per_page:
        out.append([(y, str(k + i + 1), None, notes[k + i] if ok else None) for i, y in enumerate(ys)])
        k += len(ys)
    return out


def amend_dates(first_page_text):
    out = []
    found = DATE_RE.findall(first_page_text)
    if not found:
        found = [tuple(x.translate(PREETI) for x in t) for t in PREETI_DATE.findall(first_page_text)]
    for y, m, d in found:
        try:
            x = "%04d-%02d-%02d" % (int(y.translate(DEV)), int(m.translate(DEV)), int(d.translate(DEV)))
        except ValueError:
            continue
        if not out or out[-1] != x:   # a bold line is printed several times over: one date, not four
            out.append(x)
    return out


def find_sections(doc, jumps=True, structure=None):
    starts, last = [], 0
    in_sched = False
    ambiguous = set()   # indexes of starts read from "Nि." (ख or झ, see SEC_AMBIG)
    main = main_size(doc, structure)
    page_marks = []   # per page: list of (y, glyph, year) for marks in the main text
    for pn, page in enumerate(doc):
        lines = page_lines(page)
        h = page.rect.height
        top = footnote_top(lines, h, main)
        notes = footnotes(lines, top, main)
        body = [r for r in lines if r[1] > HEADER_Y and (top is None or r[1] < top) and r[2] >= main
                and not (r[1] > h - 66 and re.fullmatch(r"[\d\s]+", r[3]))]   # not the page number
        pm = []
        for x, y, size, t, marks in body:
            for g in marks:
                pm.append((y, g) + notes.get(g, (None, None)))
        page_marks.append(pm)
        if not body:
            continue
        left = sorted(r[0] for r in body)[max(0, len(body) // 10)]
        # the list of amending acts on the first pages: numbered rows with a date at the right
        date_ys = [r[1] for r in lines if r[0] > page.rect.width * 0.5 and (DATE_RE.search(r[3]) or PREETI_DATE.search(r[3]))] if pn <= 3 else []
        for x, y, size, t, marks in body:
            if starts and x > left + 60 and len(t) <= 40 and SCHED_RX.match(LEAD_SYM.sub("", t).strip()):
                in_sched = True   # the schedules come after the last section: their numbered lists aren't sections
            if in_sched or x > left + 18:
                continue
            if any(abs(y - dy) < 9 for dy in date_ys):
                continue
            if any(abs(y - y2) < 4 and x2 < x - 2 for x2, y2, _, t2, _ in lines if t2.strip()):
                continue   # not the first thing on its line (a footnote number after "(क)", say)
            t = once(LEAD_SYM.sub("", t))   # an amendment sign set in an ordinary font ("™७.")
            rep = re.fullmatch(r"(.{2,6}?)\1+", t) if len(t) <= 24 else None
            if rep:   # bold made by printing the number several times over ("@=@=@=@=")
                t = rep.group(1)
            if re.match(r"^\d{1,3}[!@#$%^&*()]{1,3}[svu3ªr]?\s*=", t):
                t = re.sub(r"^\d+", "", t)   # a footnote number set in ASCII before a Preeti section number ("75##=")
            m = SEC_RE.match(t) or SEC_ALONE.match(t)
            amb = None if m else SEC_AMBIG.match(t)
            if amb:
                n_amb = amb.group(1).translate(DEV)
                prev = starts[-1][0] if starts else ""
                prev_letter = prev[len(n_amb):] if prev.startswith(n_amb) and not prev[len(n_amb):len(n_amb) + 1].isdigit() else None
                if prev_letter is None or (prev_letter and prev_letter not in LETTERS[:-1]):
                    guess = "ख"
                else:
                    guess = LETTERS[LETTERS.index(prev_letter) + 1] if prev_letter else "ख"
                if last <= int(n_amb) <= last + 12 and starts and starts[-1][0] != n_amb + guess:
                    starts.append((n_amb + guess, pn, y))
                    ambiguous.add(len(starts) - 1)
                    last = int(n_amb)
                continue
            pm = None if m else PREETI_RE.match(t)
            if not m and not pm:
                pa = PREETI_ALONE.match(t)
                if pa and (starts or pa.group(1) == "!") and int(pa.group(1).translate(PREETI)) == last + 1:   # "!" alone: section 1
                    pm = pa
            if not m and not pm:
                m = SEC_LOOSE.match(t)
                if not m or int(m.group(1).translate(DEV)) != last + 1 or not starts:
                    continue
            if pm:
                digits, letter = pm.group(1).translate(PREETI), PREETI_LETTER[pm.group(2)]
            else:
                digits, letter = m.group(1).translate(DEV), m.group(2)
            num = int(digits)
            if num == 1 and starts and len(starts) < 12 and pn <= 4:
                starts, last = [], 0   # that was the list of amending acts on the first page, not sections
                ambiguous = set()
            if not starts and num > 3:
                continue
            if starts and num > last + 12 and not (jumps and m and num <= last + 40 and re.search(r"[ःः:]", t[:90])):
                continue   # a big jump only for a full heading ("५२. समितिको गठनः"): the sections between were repealed
            if starts and num < last:
                continue
            if m and m.re is SEC_RE and XREF_RX.match(t, m.end()) and starts                     and not (num == last + 1 and not letter) and not (num == last and letter):
                continue   # out of order and followed by "मा/को/बमोजिम": a line-wrapped cross-reference
            label = digits + letter
            if starts and starts[-1][0] == label:
                continue
            starts.append((label, pn, y))
            last = num
    # a letter read from "Nि." is sure when the next section of that number has the letter after it
    # (१२क, १२ि, १२ग); otherwise it is marked as a reading NajirKosh couldn't confirm
    unsure = {}
    for i in ambiguous:
        lab = starts[i][0]
        nxt = starts[i + 1][0] if i + 1 < len(starts) else ""
        num, letter = lab[:-1], lab[-1]
        ok = nxt.startswith(num) and nxt[len(num):] == LETTERS[LETTERS.index(letter) + 1]
        if not ok:
            unsure[i] = ("The file's text shows this section's letter garbled (as \"%sि\"); NajirKosh read it as %s from the order "
                         "of the sections. Check the number on the page." % (num, lab))
    return [s + (unsure.get(i),) for i, s in enumerate(starts)], page_marks


MAHAL_HEAD = re.compile(r"^dxn\s*([!@#$%^&*()]{1,2})([svu3]?)=?\s*$")
MAHAL_SEC = re.compile(r"^([!@#$%^&*()]{1,3})([svu3]?)=?\s*g\+=")


def find_mahal(doc):
    """मुलुकी ऐन: numbered "N नं." inside each महल. Labels are "<महल key>/<N>", the key from the heading under
    "महल N" (Preeti), e.g. "ज्यान सम्बन्धीको" -> the same key as a judgement's "ज्यानको महल"."""
    from .match import mahal_key
    from .preeti import to_unicode
    starts, page_marks = [], []
    main = main_size(doc)
    key, last, pending = mahal_key("प्रारम्भिक कथनको"), 0, False
    for pn, page in enumerate(doc):
        lines = page_lines(page)
        h = page.rect.height
        top = footnote_top(lines, h, main)
        notes = footnotes(lines, top, main)
        body = [r for r in lines if r[1] > HEADER_Y and (top is None or r[1] < top) and r[2] >= main]
        page_marks.append([(y, g) + notes.get(g, (None, None)) for x, y, size, t, marks in body for g in marks])
        for x, y, size, t, marks in body:
            if size >= 16 and MAHAL_HEAD.match(t):
                pending = True
                continue
            if pending and t:
                key, last, pending = mahal_key(to_unicode(t)), 0, False
                continue
            m = MAHAL_SEC.match(t)
            if not m:
                continue
            num = int(m.group(1).translate(PREETI))
            if num < last or num > last + 15:
                continue
            label = "%s/%d%s" % (key, num, PREETI_LETTER[m.group(2)])
            if starts and starts[-1][0] == label:
                continue
            starts.append((label, pn, y, None))
            last = num
    return starts, page_marks


# a schedule's heading: "अनुसूची", "अनुसूची–१" (garbled "अिुसूची"), Preeti "cg'';"rL"
SCHED_RX = re.compile(r"^(?:अ\S{0,2}ुसू\S{0,2}|cg';\"rL)\s*[–\-—]*\s*[0-9०-९!@#$%^&*()]{0,3}\s*$")
# where a section's picture ends, also as some files write it: "अनुसूर्ी – १", "अनुसूची ̵१", "अनुसूची १ (क)", "अनुसूची-४क."
SCHED_END = re.compile(r"^(?:अ\S{0,2}ुसू\S{0,3}|cg';\"rL)\s*[–\-—\u0335\u200d…]*\s*[0-9०-९!@#$%^&*()]{0,3}\s*(?:\(\S{1,2}\)|[क-ह]\.?)?\s*$")
# a chapter heading on a line of its own, as the files write it: "पररच्छेर्द…१४", "परिच्छेद" with its number on the next line,
# "भाग" alone (2026-12-21: those weren't seen, so the next chapter's heading showed in the section before it)
CHAP_LINE = re.compile(r"^(?:प\S{0,3}च्\S{0,5}|kl/R5\]?b?|भाग|efu)\s*[–\-—\u0335\u200d…:]*\s*[0-9०-९!@#$%^&*()]{0,3}\s*$")


def heads(doc, structure=None):
    """[(page, y)] of chapter headings ("परिच्छेद–९", "भाग ३") and schedule headings ("अनुसूची–१"): a section
    ends at the next of these even when the next section comes later (2026-12-08: निजामती सेवा ऐन दफा ५८ ran on
    into परिच्छेद–९'s heading and title, the next section being the first of that chapter)."""
    from .match import CHAP_RX
    out = []
    main = main_size(doc, structure)
    for pn, page in enumerate(doc):
        lines = page_lines(page)
        top = footnote_top(lines, page.rect.height, main)
        body = [r for r in lines if r[1] > HEADER_Y and (top is None or r[1] < top) and r[2] >= main and r[3]]
        if not body:
            continue
        left = sorted(r[0] for r in body)[max(0, len(body) // 10)]
        for x, y, size, t, marks in body:
            t = LEAD_SYM.sub("", t).strip()
            if x > left + 60 and len(t) <= 40 and (CHAP_RX.match(t) or SCHED_RX.match(t)):
                out.append((pn, y))
            elif (x > left + 60 and len(t) <= 40 and (CHAP_LINE.match(t) or SCHED_END.match(t))
                  and not any(abs(y2 - y) < 4 and abs(x2 - x) > 3 for x2, y2, _, t2, _ in body if t2.strip())):
                out.append((pn, y))     # alone on its line: files that set each word apart have "पररच्छेद बमोजिम" in the text
    return sorted(set(out))


def index_doc(con, doc_id, path, kind=None, structure=None):
    doc = fitz.open(path)
    if structure == "mahal":
        starts, page_marks = find_mahal(doc)
        hs = []
    else:   # with and without big jumps over repealed sections; the reading that finds more wins
        starts, page_marks = max(find_sections(doc, True, structure), find_sections(doc, False, structure), key=lambda x: len(x[0]))
        hs = heads(doc, structure)
        pictures = numbered_marks(doc)
        if structure == "numbered":
            page_marks = pictures
        elif any(m[3] for pm in pictures for m in pm):   # dated: as many numbers in the text as footnotes
            # सर्वोच्च अदालत नियमावली २०४९ and जिल्ला अदालत नियमावली २०५२ (from page 27): the same picture numbers
            page_marks = [a + b for a, b in zip(page_marks, pictures)]
    con.execute("DELETE FROM sections WHERE doc_id=?", (doc_id,))
    n_pages = doc.page_count
    for i, (label, pn, y, note) in enumerate(starts):
        if i + 1 < len(starts):
            pe, ye = starts[i + 1][1], starts[i + 1][2]
        else:
            pe, ye = min(n_pages - 1, pn + 2), doc[min(n_pages - 1, pn + 2)].rect.height
        cut = next((h for h in hs if (pn, y + 3) < h < (pe, ye)), None)
        if cut:
            pe, ye = cut
        marks = []
        for p in range(pn, pe + 1):
            for my, g, yr, ordinal in page_marks[p]:
                if (p > pn or my >= y - 3) and (p < pe or my < ye - 3):
                    marks.append({"year": yr, "ord": ordinal})
        con.execute("INSERT INTO sections (doc_id, label, ord, page, y0, page_end, y_end, marks, note) VALUES (?,?,?,?,?,?,?,?,?)",
                    (doc_id, label, i, pn, y, pe, ye, json.dumps(marks), note))
    first = doc[0].get_text() if n_pages else ""
    con.execute("UPDATE docs SET pages=?, indexed_at=?, amend_dates=?, sections_found=?, error=NULL WHERE id=?",
                (n_pages, datetime.datetime.now().isoformat(timespec="seconds"), json.dumps(amend_dates(first)), len(starts), doc_id))
    return len(starts)
