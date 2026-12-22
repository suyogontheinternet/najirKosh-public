# -*- coding: utf-8 -*-
"""Earlier cases a judgement cites by the parties' names instead of a decision number (नि.नं.):
"अनिता घिमिरे विरूद्ध नेपाल सरकारसमेत भएको विवादका सन्दर्भमा यस अदालतबाट …" (2026-12-20, Suyog, from नि.नं. 11494).

sync() reads each judgement's text once and stores what it finds in the table name_cites; the viewer only reads the table.
The text itself is never changed: a row is a place in it (line, start, end) and the judgement it leads to.

A name alone does not say which case is meant: the same person can have several cases, and many cases were never printed
in Nepal Kanoon Patrika. So a match is
  sure       both parties agree, exactly one judgement fits, and something else written there says it is that one: its
             decision date, its case number, its decision number elsewhere in the same judgement, or the passage quoted;
  uncertain  both parties agree and exactly one judgement fits, but nothing else confirms it;
and anything less is left as it is. A date or a number that contradicts the match also leaves it unlinked."""
import difflib
import json
import re
import sqlite3
from collections import defaultdict

from . import brackets, casenum, partyid

SCHEMA = """
CREATE TABLE IF NOT EXISTS case_names (id INTEGER PRIMARY KEY, names TEXT, nos TEXT);   -- keys for matching only, never shown
CREATE TABLE IF NOT EXISTS name_cites (
    case_id INTEGER, line INTEGER, start INTEGER, "end" INTEGER,
    text TEXT,                       -- the words at that place, to notice a text that has changed since
    target INTEGER,                  -- cases.id of the judgement meant
    sure INTEGER,                    -- 1 sure, 0 uncertain
    why TEXT,                        -- what confirms it: date | number | cited | quote | '' (names only)
    PRIMARY KEY (case_id, line, start)
);
"""
DIG = str.maketrans("०१२३४५६७८९", "0123456789")
VS = re.compile(r"(?:वि(?:रु|रू)(?:द्ध|द्द|द्व|ध्द)(?![\u0900-\u0963])|(?<![\u0900-\u097f.।])वि\s?[.।](?=\s))")
_SPLIT = re.compile(r"\s+")
_TITLE = (r"(?:पुनरावेदक|निवेदक|निवेदिका|रिट|वादी|प्रतिवादी|प्रत्यर्थी|विपक्षी|वरिष्ठ|विद्वान्?|अधिवक्ता|अधिवक्ताद्वय|श्रीमती|सुश्री|श्री(?!\s*[5५])|"
          r"डा\.?|प्रा\.?|सम्माननीय|माननीय|स्व\.?)")
TITLES = re.compile(r"^(?:%s[\s/,:–-]+)+" % _TITLE)
OFFICE = re.compile(r"सरकार|मन्त्रालय|मन्त्रिपरिषद|प्रधानमन्त्री|राष्ट्रपति|कार्यालय|अदालत|आयोग|विभाग|समिति|बैंक|बैङ्क|कम्पनी|लिमिटेड|लि\.|संस्थान|"
                    r"प्राधिकरण|परिषद|विश्वविद्यालय|निगम|सचिवालय|प्रहरी|पालिका|पञ्चायत|प्रतिष्ठान|संघ|सङ्घ|महासंघ|संस्था|गुठी|विद्यालय|न्यायाधिकरण|कोष|केन्द्र|बोर्ड|स्कूल|कलेज|मञ्च")
GOV = re.compile(r"नेपाल\s*सरकार|श्री\s*(?:5|५|पाँच)\s*को\s*सरकार|^\s*सरकार(?![\u0900-\u0963])")
CABINET = re.compile(r"प्रधानमन्त्र|प्रधानमन्त्रि|मन्त्रिपरिषद")
DATE = re.compile(r"(?<![\d।/.])((?:20|19)\d\d|0?\d\d)\s*[।./|-]\s*(\d{1,2})\s*[।./|-]\s*(\d{1,2})(?!\d)")
# "सम्वत् 2055 सालको रिट नं. 3306", "(2047 सालको रि.पु.इ.नं. 53"
OLD_NO = re.compile(r"(?:सं\s*[.।]?\s*)?((?:20)?\d\d\d?)\s*(?:साल)?\s*(?:को|,)?[^\d।()]{0,45}?नं\s*[.।]?\s*[:ः]?\s*(?:" + casenum._CODE + r"\s*[-/]?\s*)?(\d{1,5})(?!\d)")
POST = re.compile(r"(?:अध्यक्ष|निर्देशक|अधिवक्ता|सचिव|प्रबन्धक|सञ्चालक|संचालक|प्रमुख|सदस्य|संयोजक|प्रोप्राइटर)\s+((?:(?!को\s|का\s)\S+\s+){1,2}\S+)$")
SCANS = 1000000                      # ids from here on: scanned judgements from the Supreme Court's website (nkp/scweb)
CUE = re.compile(r"^[\s,)]*(?:(?:को|का|की|समेत(?:को)?|सम्बन्धित|भएको|रहेको|उक्त)[\s,]*){0,3}(?:रिट|विवाद|मुद्दा|निवेदन|प्रकरणमा)")


def key(s):
    return partyid.key(TITLES.sub("", re.sub(r"समेत(?:को|का|मा)?\s*$", "", (s or "").translate(DIG)).strip(" ,।.;:()“”\"'")))


def _people(name):
    """The names in one party entry, as separate parties: "वैद्यनाथप्रसाद कर्ण र कल्पना कर्ण"; "<संस्था>को तर्फबाट <व्यक्ति>"."""
    out = [name]
    out += re.split(r"को\s*(?:तर्फबाट|हकमा)\s*", name)
    out += re.split(r"\s+(?:र|तथा|एवं)\s+|,\s*", name)
    m = re.match(r"(.+?)को\s*(?:जाहेरी|प्रतिवेदन|उजुरी|पत्र)", name)
    if m:
        out.append(m.group(1))
    if not OFFICE.search(name):          # a post written before the name: "… समितिको सदस्य अधिवक्ता ओमप्रकाश अर्याल"
        w = re.sub(r"\s*समेत\s*$", "", name).split()
        out += [p for p in (" ".join(w[-n:]) for n in (2, 3) if len(w) > n) if len(TITLES.sub("", p).split()) >= 2]
    else:
        m = re.search(r"(?:अधिवक्ता|अध्यक्ष|सदस्य|निर्देशक|सचिव|महासचिव)\s+(\S+(?:\s+\S+){1,3})$", re.sub(r"\s*समेत\s*$", "", name))
        if m and not OFFICE.search(m.group(1)):
            out.append(m.group(1))
    return out


def numbers_of(row):
    """The judgement's own case numbers as [[year, number]]."""
    got = {(y, n) for y, _, _, n, _ in casenum.own_numbers(row["full_text"] or "", json.loads(row["case_numbers"] or "[]"))}
    got |= _numbers(" ; ".join(json.loads(row["case_numbers"] or "[]")))
    return sorted([y, n] for y, n in got if y)


def names_of(row, short_party):
    """{"p": [side, side]} where a side is [names as keys, government named, the whole entries as keys]."""
    from . import ratio
    pd, _ = ratio.parties_detail({"full_text": row["full_text"] or "", "parties": json.loads(row["parties"] or "[]")}, short_party)
    sides = {"petitioner": [set(), 0, []], "respondent": [set(), 0, []]}
    for p in pd:
        s = sides.get(p.get("side"))
        if s is None or p.get("uncertain"):
            continue
        raw = (p.get("detail") or p["name"]).translate(DIG)
        # "नीलहिरा समाजका कार्यकारी निर्देशक सुनिलबाबु पन्त": listed as the organisation, cited by the person's name
        m = POST.search(re.sub(r"[\s।.]*(?:समेत)?[\s।.]*$", "", raw))
        for n in _people(p["name"]) + ([m.group(1)] if m and not OFFICE.search(m.group(1)) else []):
            k = key(n)
            if len(k) >= 5 and k != "नेपाल" and not GOV.search(n.translate(DIG)):
                s[0].add(k)
        s[1] |= 1 if GOV.search(raw) or re.search(r"मन्त्रालय", raw) else 0
        s[1] |= 2 if CABINET.search(raw) else 0
        s[2].append(key(raw))
    return [[sorted(v[0]), v[1], v[2]] for v in (sides["petitioner"], sides["respondent"])]


def _numbers(text):
    """{(year, number)} of the case numbers written in a piece of text."""
    t = casenum.ascii_(text)
    out = {(casenum.year_of(m.group(1)), int(m.group(3))) for m in casenum.FULL.finditer(t)}
    out |= {(casenum.year_of(m.group(1)), int(m.group(2))) for m in OLD_NO.finditer(t)}
    return out


def _dates(text):
    out = set()
    for m in DATE.finditer((text or "").translate(DIG)):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y if y > 1000 else 2000 + y
        if 1 <= mo <= 12 and 1 <= d <= 32:
            out.add((y, mo, d))
    return out


def _grams(t, n=9):
    w = re.findall(r"[\u0900-\u0963\u0970-\u097f]{2,}", partyid._fold(t))
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


class Index:
    def __init__(self, con):
        self.con = con
        self.cases, self.by_name, self.by_date, self.by_no = {}, defaultdict(set), defaultdict(set), defaultdict(set)
        self._text = {}
        for r in con.execute("SELECT c.id, c.decision_no, c.decision_date_bs, n.nos, n.names FROM cases c "
                             "JOIN case_names n ON n.id = c.id"):
            d = sorted(_dates(r[2] or ""))
            c = {"id": r[0], "dn": r[1], "date": d[0] if d else None, "sides": json.loads(r[4]),
                 "nos": {tuple(x) for x in json.loads(r[3] or "[]")}}
            self.cases[r[0]] = c
            for x in c["nos"]:
                self.by_no[x].add(r[0])
            if c["date"]:
                self.by_date[c["date"]].add(r[0])
            for i, s in enumerate(c["sides"]):
                for k in s[0]:
                    self.by_name[k].add((r[0], i))

    def grams(self, cid):
        if cid not in self._text:
            if len(self._text) > 300:
                self._text.clear()
            r = self.con.execute("SELECT full_text FROM cases WHERE id=?", (cid,)).fetchone()
            if cid >= SCANS:
                r = [" ".join(x[0] or "" for x in self.con.execute("SELECT text FROM sc_text WHERE id=? ORDER BY page", (cid,)))]
            self._text[cid] = _grams(r[0] or "")
        return self._text[cid]


def _pieces(line, m):
    """The words before and after "विरुद्ध": [(key, start, end)], shortest first, up to nine words each way."""
    left = [w for w in re.finditer(r"\S+", line[max(0, m.start() - 130):m.start()])]
    base = max(0, m.start() - 130)
    before, after = [], []
    for k in range(1, min(9, len(left)) + 1):
        s = base + left[-k].start()
        if k > 1 and re.search(r"[।;”]$", line[base + left[-k].start():base + left[-k].end()]):
            break
        before.append((key(line[s:m.start()]), s, m.start()))
    words = list(re.finditer(r"\S+", line[m.end():m.end() + 170]))[:13]
    s0 = next((m.end() + w.start() for w in words if not re.fullmatch(_TITLE + r"[,:]?", w.group())), None)
    if s0 is not None:
        for w in words:
            e = m.end() + w.end()
            if e <= s0:
                continue
            piece = line[s0:e]
            if re.match(r"(?:भएको|भई|बीच|वीच)", w.group()):
                break
            after.append((key(re.sub(r"(?:को|का|मा|बीच|वीच)$", "", piece)), s0, e))
            after.append((key(piece), s0, e))
            if re.search(r"[।;)”]$|समेत(?:को|का|मा)?[,)]?$", w.group()):
                break
    return before, after


def _agree(pieces, side, raw):
    """How well the words on one side of "विरुद्ध" agree with one side of a case: (2 its own name | 1 only the
    government | 0 not, start, end)."""
    names, gov, whole = side
    best = (0, 0, 0)
    for k, s, e in pieces:
        if len(k) >= 5 and k in names:
            best = (2, s, e)
    if best[0]:
        return best
    for k, s, e in pieces:
        if len(k) >= 12 and "[" not in raw[s:e] and OFFICE.search(raw[s:e]) and not GOV.search(raw[s:e].translate(DIG)) and not CABINET.search(raw[s:e]) and any(k in w for w in whole):
            best = (2, s, e)
    if best[0]:
        return best
    if pieces:
        s, e = min(p[1] for p in pieces), max(p[2] for p in pieces)
        t = raw[s:e].translate(DIG)
        def near(g):                     # before "विरुद्ध" the government stands right by it, not somewhere earlier in the line
            return g and (pieces[0][2] != pieces[-1][2] or len(t) - g.end() <= 45)
        g = ([m for m in GOV.finditer(t) if near(m)] or [None])[-1 if pieces[0][2] == pieces[-1][2] else 0]
        if g and gov:
            return (1, s + g.start(), s + g.end())
        g = re.search(CABINET.pattern + r"\S*(?:\s+तथा\s+मन्त्रिपरिषद\S*)?(?:\s+कार्यालय\S*)?", t)
        if near(g) and gov & 2:
            return (1, s + g.start(), s + g.end())
    return best


def _close(pieces, side):
    """One side of a case spelled a little differently ("मधुसुधन" / "मधुसूदन"): only used when the date or the case
    number written there already points to that case."""
    best = (0, 0, 0)
    for k, s, e in pieces:
        for n in side[0]:
            if len(k) >= 6 and len(n) >= 6 and abs(len(k) - len(n)) < 4:
                r = difflib.SequenceMatcher(None, k, n, autojunk=False).ratio()
                if r >= 0.82 and r > best[0]:
                    best = (r, s, e)
    return (2,) + best[1:] if best[0] else best


def _fit(before, after, case, line, close=False):
    """(strength, start, end) of "A विरुद्ध B" against a case's parties, either way round; strength 4 both named,
    3 one named and the government, 0 no match."""
    best = (0, 0, 0)
    for p in (0, 1):
        a, b = _agree(before, case["sides"][p], line), _agree(after, case["sides"][1 - p], line)
        if close:
            a = a if a[0] == 2 else max(a, _close(before, case["sides"][p]), key=lambda x: x[0])
            b = b if b[0] == 2 else max(b, _close(after, case["sides"][1 - p]), key=lambda x: x[0])
        if a[0] and b[0] and a[0] + b[0] >= 3 and a[0] + b[0] > best[0]:
            best = (a[0] + b[0], a[1], b[2])
    return best


def read(row, ix, hide_numbers=False):
    """[{line, start, end, target, sure, why}] for one judgement. hide_numbers: for checking the matcher against
    citations that do give a number."""
    from . import textmarks
    text = row["full_text"] or ""
    if not text:
        return []
    lines = text.split("\n")
    me = ix.cases.get(row["id"]) or {}
    own = (sorted(_dates(row["decision_date_bs"] or "")) or [None])[0]
    spans = defaultdict(list)
    for x in textmarks.citation_spans(lines):
        spans[x["line"]].append(x)
    cited = {x["decision_no"] for x in json.loads(row["cited"] or "[]") if x.get("by") != "name"}
    if row["id"] >= SCANS:               # a number in a footnote or with its label misread ("ने,का.प. 2065 … नि.नं. 7958")
        cited |= {int(n) for n in re.findall(r"नि[\W_]{0,4}नं?[\W_]{0,4}(\d{3,5})(?!\d)", casenum.ascii_(text))}
    out, found = [], []
    for i, line in enumerate(lines):
        vs = list(VS.finditer(line))
        for j, m in enumerate(vs):
            before, after = _pieces(line, m)
            if not before or not after:
                continue
            lo = max(vs[j - 1].end() if j else 0, m.start() - 160)
            hi = min(vs[j + 1].start() if j + 1 < len(vs) else len(line), m.end() + 330)
            near = line[lo:hi]
            nums = [x for x in spans[i] if lo <= x["start"] < hi]
            follow = [x for x in nums if m.end() <= x["start"] <= m.end() + 200]
            cand = {}
            for k, s, e in before + after:
                if len(k) >= 5:
                    for cid, _ in ix.by_name.get(k, ()):
                        cand[cid] = None
            dates, nos = _dates(near), _numbers(near)
            pointed = {cid for d in dates for cid in ix.by_date.get(d, ())} | {cid for x in nos for cid in ix.by_no.get(x, ())}
            hits = []
            for cid in set(cand) | pointed:
                c = ix.cases[cid]
                if cid == row["id"] or (own and c["date"] and c["date"] > own) or (c["dn"] and c["dn"] == me.get("dn")):
                    continue
                names, s, e = _fit(before, after, c, line, cid in pointed)
                # one short word ("पासी", a surname) is not a name to go by
                if names and (cid in pointed or (len(key(line[s:m.start()])) >= 7 and len(key(line[m.end():e])) >= 7)):
                    hits.append((c, names, s, e))
            if not hits:
                continue
            mine = bool(me) and bool(_fit(before, after, me, line, row["id"] >= SCANS)[0])      # its own parties: usually its own history
            scored = []
            for c, names, s, e in hits:
                why = []
                if c["date"] and c["date"] in dates:
                    why.append("date")
                if c["nos"] & nos:
                    why.append("number")
                if c["dn"] and not hide_numbers and any(x["dn"] == c["dn"] for x in nums):
                    why.append("cited")
                elif c["dn"] and not hide_numbers and c["dn"] in cited:
                    why.append("cited")
                elif c["dn"] and row["id"] >= SCANS and re.search(r"(?:नि|ने|तिन|निर्णय)[^\d।]{0,14}0*%d(?!\d)" % c["dn"], casenum.ascii_(near)):
                    why.append("cited")      # "निर्णय ने. 4760": its number, in words the scan didn't give clearly
                scored.append([c, names, s, e, why])
            if mine:
                scored = [x for x in scored if set(x[4]) & {"date", "number"}]
                if not scored:
                    continue
            if not any(x[4] for x in scored) or len([x for x in scored if x[4]]) > 1:
                tail = "\n".join([line[max(0, m.start() - 900):m.start()], line[m.end():m.end() + 1500]] + lines[i + 1:i + 3])
                g = _grams(tail)
                if g:
                    n = sorted(((len(g & ix.grams(x[0]["id"])), k) for k, x in enumerate(scored)), reverse=True)
                    if n[0][0] >= 8 and (len(n) == 1 or n[0][0] >= 3 * n[1][0]):
                        scored[n[0][1]][4].append("quote")
            top = max(len(x[4]) for x in scored)
            best = [x for x in scored if len(x[4]) == top]
            if not top:                  # names only: the fuller agreement first
                n = max(x[1] for x in best)
                best = [x for x in best if x[1] == n]
            if len(best) != 1:
                continue
            c, names, s, e, why = best[0]
            # the number written right after the names says which case it is: never link the names to another one
            if not hide_numbers and follow and c["dn"] != follow[0]["dn"]:
                continue
            hard = set(why) & {"date", "number", "quote"}
            if not hard and not (not hide_numbers and follow):
                if c["date"] and any(d != c["date"] for d in dates) or (c["nos"] and nos):
                    continue             # another date or case number is written there
            hit = {"line": i, "start": s, "end": e, "target": c["id"], "sure": 1 if why else 0, "why": ",".join(why), "names": names}
            found.append((hit, m))
            # its number is written right there and already linked: only its short name later on is of use
            if hide_numbers or not any(x["dn"] == c["dn"] and c["dn"] for x in nums):
                out.append(hit)
    out += _later(lines, found, out, spans)
    out.sort(key=lambda x: (x["line"], -x["sure"], x["start"]))
    kept = []                        # "A विरुद्ध B विरुद्ध C": one mark over the same words, the surer one
    for x in out:
        if not any(k["line"] == x["line"] and k["start"] < x["end"] and x["start"] < k["end"] for k in kept[-20:]):
            kept.append(x)
    return sorted(kept, key=lambda x: (x["line"], x["start"]))


def _later(lines, found, out, spans):
    """"निवेदक ओमप्रकाश अर्याल सम्बन्धित विवादमा", "बालकृष्ण ढुङ्गेलको मुद्दामा": the same case by one party's name, after
    it was cited in full."""
    names = {}
    for hit, m in found:
        line = lines[hit["line"]]
        for piece in (line[hit["start"]:m.start()], line[m.end():hit["end"]]):
            piece = TITLES.sub("", re.sub(r"समेत\s*$", "", piece.strip())).strip(" ,।“”\"'()")
            if len(piece.split()) >= 2 and len(key(piece)) >= 8 and not OFFICE.search(piece) and not GOV.search(piece.translate(DIG)):
                names.setdefault(key(piece), [piece, set(), hit])[1].add(hit["target"])
    more = []
    for piece, targets, hit in names.values():
        if len(targets) != 1:
            continue                     # the same person in two cited cases: which one is meant can't be told
        rx = re.compile(r"(?<![\u0900-\u097f])" + r"\s*".join(re.escape(w) for w in piece.split()) + r"(?=\s|समेत|को|[,।])")
        for i in range(hit["line"], len(lines)):
            for m in rx.finditer(lines[i]):
                if i == hit["line"] and m.start() < hit["end"]:
                    continue
                if not CUE.match(lines[i][m.end():m.end() + 60]) or VS.search(lines[i][max(0, m.start() - 25):m.end() + 40]):
                    continue
                if any(x["line"] == i and x["start"] < m.end() and x["end"] > m.start() for x in out + more + spans.get(i, [])):
                    continue
                more.append({"line": i, "start": m.start(), "end": m.end(), "target": hit["target"], "sure": hit["sure"],
                             "why": "short", "names": 1})
    return more


def marks(cid, lines):
    """The stored citations of one judgement as marks on its lines (nkp/textmarks.py); none when its text has changed."""
    from . import db
    try:
        con = db.connect()
        rows = con.execute('SELECT n.line, n.start, n."end", n.text, n.target, n.sure, n.why, c.decision_no, c.decision_date_bs, '
                           'c.subject FROM name_cites n JOIN cases c ON c.id = n.target WHERE n.case_id=? ORDER BY n.line, n.start', (cid,)).fetchall()
        con.close()
    except sqlite3.OperationalError:         # a database from before this table
        return []
    return [{"line": r[0], "start": r[1], "end": r[2], "dn": r[7], "cid": r[4], "by": "name", "sure": r[5], "why": r[6],
             "bs": r[8] or "", "subject": r[9] or ""}
            for r in rows if r[0] < len(lines) and lines[r[0]][r[1]:r[2]] == r[3]]


def targets(cid):
    """[(cases.id, decision number, 1 sure | 0 uncertain)] for the judgements this one cites by name."""
    from . import db
    try:
        con = db.connect()
        rows = con.execute("SELECT n.target, c.decision_no, MAX(n.sure) FROM name_cites n JOIN cases c ON c.id = n.target "
                           "WHERE n.case_id=? GROUP BY n.target ORDER BY c.decision_no", (cid,)).fetchall()
        con.close()
    except sqlite3.OperationalError:
        return []
    return [tuple(r) for r in rows]


def _whole(r, con):
    """A cases row with the text to read: a scanned judgement's is what OCR read on its pages, line by line as
    nkp/scweb/marks.py sees it when it places the marks."""
    if r["id"] < SCANS:
        return r
    from .scweb import marks as scan
    return dict(dict(r), full_text="\n".join(scan._text(r["id"], con)[0]))


def sync(con, ids=None):
    """Find and store these judgements' citations by party name (None: all). The sure ones join cases.cited, marked
    "by": "name", so the map and the "cited by" counts have them too; uncertain ones never do.
    Returns {id: cases.cited as it was} for the judgements whose list changed."""
    con.executescript(SCHEMA)
    import app
    if ids is None:
        con.execute("DELETE FROM case_names")
        con.execute("DELETE FROM name_cites")
    else:
        con.executemany("DELETE FROM case_names WHERE id=?", [(i,) for i in ids])
    con.execute("DELETE FROM case_names WHERE id NOT IN (SELECT id FROM cases)")
    for (i,) in con.execute("SELECT id FROM cases WHERE id NOT IN (SELECT id FROM case_names)").fetchall():
        r = con.execute("SELECT full_text, parties, case_numbers FROM cases WHERE id=?", (i,)).fetchone()
        con.execute("INSERT INTO case_names VALUES (?,?,?)", (i, json.dumps(names_of(r, app.short_party), ensure_ascii=False),
                                                              json.dumps(numbers_of(r))))
    ix, old = Index(con), {}
    for i in ids if ids is not None else [r[0] for r in con.execute("SELECT id FROM cases").fetchall()]:
        r = con.execute("SELECT id, decision_no, decision_date_bs, full_text, cited FROM cases WHERE id=?", (i,)).fetchone()
        if not r:
            continue
        r = _whole(r, con)
        lines, found = (r["full_text"] or "").split("\n"), read(r, ix)
        con.execute("DELETE FROM name_cites WHERE case_id=?", (i,))
        con.executemany("INSERT INTO name_cites VALUES (?,?,?,?,?,?,?,?)",
                        [(i, h["line"], h["start"], h["end"], lines[h["line"]][h["start"]:h["end"]], h["target"], h["sure"], h["why"])
                         for h in found])
        was = json.loads(r["cited"] or "[]")
        cited = [x for x in was if x.get("by") != "name"]
        have = {x["decision_no"] for x in cited}
        for h in found:
            dn = ix.cases[h["target"]]["dn"]
            if h["sure"] and dn and dn not in have:
                have.add(dn)
                cited.append({"year": None, "issue": None, "decision_no": dn, "by": "name"})
        cited.sort(key=lambda x: x["decision_no"])
        if cited != was:
            old[i] = r["cited"]
            con.execute("UPDATE cases SET cited=? WHERE id=?", (json.dumps(cited, ensure_ascii=False), i))
    con.commit()
    from .bulletins import links
    links.sync(con, ix)              # the court's bulletin summaries name judgements the same way
    return old
