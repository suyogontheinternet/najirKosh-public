"""Citations of the Supreme Court Bulletin inside a judgement: "स.अ. बुलेटिन 2063, वर्ष 15, अङ्क 4, पूर्णाङ्क 334, पृष्ठ 13".

One is linked only when everything it writes points at one issue on the court's site; when its parts disagree, or the
issue is not online (the court has 2065 वैशाख, no. 379, onwards), it is left without a link and says why.
"""
import json
import os
import re
import urllib.parse

from .. import brackets

MONTHS = ["बैशाख|वैशाख", "जेठ|जेष्ठ|ज्येष्ठ", "असार|आषाढ", "साउन|श्रावण", "भदौ|भाद्र", "असोज|आश्विन", "कात्तिक|कार्तिक",
          "मंसिर|मङ्सिर|मार्ग", "पुस|पुष|पौष", "माघ", "फागुन|फाल्गुन", "चैत|चैत्र"]

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_M = "भदौं|" + "|".join(sorted((x for m in MONTHS for x in m.split("|")), key=len, reverse=True)) + "|आसार|मंसीर|मङ्सीर|मार्ग|फाल्गुण|कार्त्तिक|फागुण|श्रावन|जेष्ट|आश्वीन|अशोज|बैसाख|वैसाख|पौस|अषाढ|अश्विन|आसोज|भदौं|षौष"
_MNO = {x: k + 1 for k, m in enumerate(MONTHS) for x in m.split("|")}
_MNO.update({"आसार": 3, "मंसीर": 8, "मङ्सीर": 8, "फाल्गुण": 11, "कार्त्तिक": 7, "फागुण": 11, "श्रावन": 4, "जेष्ट": 2, "आश्वीन": 6,
             "अशोज": 6, "बैसाख": 1, "वैसाख": 1, "पौस": 9, "अषाढ": 3, "अश्विन": 6, "आसोज": 6, "भदौं": 5, "षौष": 9})
NAME = re.compile(r"(?:(?:सर्वोच्च|सर्बोच्च)\s*अदालत(?:को|बाट\s+प्रकाशित|द्वारा\s+प्रकाशित)?|स\s*\.?\s*अ\s*\.?)\s*[,–-]?\s*[बव][ुू]ले[टत][िी]?न")
SEP = r"[\s,.:;।\-–—/()]*"
NUM = r"(\d{1,4})(?!\d)"
DAYS = r"(1|16)\s*(?:[-–—(]|देखि)\s*(?:15|29|3[0-2])(?!\d)"          # "भदौ 16-31": which half of the month
PARTS = [("number", re.compile(r"(?:को\s*)?प[ुू]र्णा?(?:ङ्क|ंक|ङक|ङ|क|अङ्क|\s*अङ्क|\s*अंक)" + SEP + r"(?:नं\s*\.?\s*)?" + NUM)),
         ("volume", re.compile(r"(?:को\s*)?[वब]र्ष" + SEP + r"(\d{1,2})(?!\d)")),
         ("issue", re.compile(r"(?:को\s*)?(?:अङ्क|अंक|अङक|अं\s*\.)" + SEP + r"(\d{1,2})(?!\d)")),
         ("page", re.compile(r"(?:को\s*)?(?:पृष्ठ|पेज|पृ\s*\.?|पाना)\s*(?:संख्या|नं\s*\.?|न\s*\.)?" + SEP + r"(\d{1,3})(?!\d)")),
         ("month", re.compile(r"(?:को\s*)?(" + _M + r")(?:\s*महिना)?(?:" + SEP + r"(?:" + DAYS + r"|(\d{1,2})(?!\d)))?")),
         ("half", re.compile(DAYS)),
         ("year", re.compile(r"(?:साल\s*)?(20[4-9]\d|0[4-8]\d)(?!\d)(?:\s*साल)?"))]

with open(os.path.join(os.path.dirname(__file__), "issues.json"), encoding="utf-8") as _f:
    ISSUES = json.load(_f)       # made by nkp/bulletins/pages.py: number, year, month, volume, issue, url, offset
# Citations whose own numbers disagree or say too little. The case or the point they cite was looked up in the likely issues
# by eye on 2026-12-22 and is on that page: (what is written, a word near it) -> (पूर्णाङ्क, page, what doesn't fit)
FOUND = [
    ({"year": 2072, "month": 1, "half": 2, "number": 541, "page": 42}, "गणेश बम", 548, 42, "it gives पूर्णाङ्क 541, but the case it names is on this page of no. 548"),
    ({"year": 2068, "month": 5, "issue": 1, "page": 23}, "रोशन गुर", 459, 23, "it gives अङ्क 1, but the case it names is on this page of अङ्क 9, the first of भदौ"),
    ({"year": 2068, "month": 9}, "गोकुलबहादुर", 468, 29, "it gives no page or half of the month, but the case it names is on this page"),
    ({"year": 2069, "number": 470, "page": 27}, "", 470, 27, "it gives the year 2069, but no. 470 is of 2068; this page is on the same point"),
    ({"volume": 18, "number": 468, "page": 13}, "", 468, 13, "it gives वर्ष 18, but no. 468 is of वर्ष 20; this page is on the same point"),
]
FIRST = min(x["number"] for x in ISSUES)


def spans(lines):
    """[{"line", "start", "end", parts...}] for each bulletin named together with something that tells the issue."""
    lines = brackets.reading("\n".join(lines)).split("\n")
    out = []
    for i, line in enumerate(lines):
        if "ले" not in line:
            continue
        t = line.translate(DIGITS)
        for m in NAME.finditer(t):
            pos, got = m.end(), {}
            while True:
                gap = re.match(SEP + r"(?:को\s*)?" + SEP, t[pos:]).end()
                for k, rx in PARTS:
                    h = rx.match(t, pos + gap)
                    if h and k not in got:
                        break
                else:
                    break
                got[k] = h[1] if k == "month" else (1 if h[1] == "1" else 2) if k == "half" else int(h[1])
                pos = h.end()
                if k == "month" and h[3] and int(h[3]) > 2:         # "श्रावण-8": अङ्क 8, when that is an issue of that month
                    if (int(h[3]) + 1) // 2 == _MNO.get(h[1]):
                        got.setdefault("issue", int(h[3]))
                    else:
                        pos = h.end(1)
                elif k == "month" and (h[2] or h[3]):
                    got["half"] = int(h[3]) if h[3] else 1 if h[2] == "1" else 2
            if got and set(got) != {"page"} and set(got) != {"year"}:
                got["month"] = _MNO.get(got.get("month"))
                if got.get("year", 9999) < 1000:
                    got["year"] += 2000
                if t.count("(", m.start(), pos) > t.count(")", m.start(), pos) and t[pos:pos + 1] == ")":
                    pos += 1
                out.append(dict(got, line=i, start=m.start(), end=pos))
    return out


def issue_of(x):
    """(the issue on the court's site or None, why not)"""
    keys = [k for k in ("number", "volume", "issue", "year", "month") if x.get(k)]
    if x.get("number") and x["number"] < FIRST or x.get("year") and x["year"] < 2065 or x.get("volume") and x["volume"] < 17:
        return None, "older than the court's online bulletins, which start in 2065"
    def fits(s):
        return all(s[k] == x[k] for k in keys) and (not x.get("half") or (s["issue"] - 1) % 2 + 1 == x["half"])
    hits = [s for s in ISSUES if fits(s)]
    if len(hits) == 1 and hits[0].get("one_page"):
        return None, "the court's file for this issue holds only one page of it"
    if len(hits) == 1 and hits[0].get("wrong"):
        return None, "the court's site has another publication's file in this issue's place"
    if len(hits) == 1:
        return hits[0], None
    if hits:
        return None, "it does not say enough to tell which issue it means"
    return None, "no issue on the court's site has all the numbers it gives"


MONTH_NAMES = "वैशाख जेठ असार साउन भदौ असोज कात्तिक मङ्सिर पुस माघ फागुन चैत".split()         # as the bulletin prints them


def issue_name(year, month, issue):
    """"२०८२, माघ – २", as the bulletin names itself."""
    return ("%d, %s – %d" % (year, MONTH_NAMES[month - 1], (issue - 1) % 2 + 1)).translate(str.maketrans("0123456789", "०१२३४५६७८९"))


def marks(lines):
    """[{"line", "start", "end", "title", and "url" when it is linked}]"""
    out = []
    for x in spans(lines):
        s, why = issue_of(x)
        got = {k: v for k, v in x.items() if v and k not in ("line", "start", "end")}
        for want, near, number, page, note in FOUND if not s else []:
            if got == want and near in lines[x["line"]]:
                s, x = next(q for q in ISSUES if q["number"] == number), dict(x, page=page, note=note)
        d = {"line": x["line"], "start": x["start"], "end": x["end"]}
        if s:
            d.update(number=s["number"], url=s["url"], page=x.get("page"))
            how = "opens this issue"
            if x.get("page") and s.get("offset") is not None:
                p = x["page"] + s["offset"]
                if 1 <= p <= s["pages"]:
                    d["pdf_page"] = p
                    d["url"] += "#page=%d" % p
                    how = "opens page %d of this issue" % x["page"]
                else:
                    how += ", which has no page %d" % x["page"]
            d["path"] = "/bulletin/%d" % s["number"] + ("?page=%d" % x["page"] if d.get("pdf_page") else "")      # its page in NajirKosh
            d["title"] = "सर्वोच्च अदालत बुलेटिन %s: %s" % (issue_name(s["year"], s["month"], s["issue"]), how)
            if x.get("note"):
                d["guess"] = True
                d["title"] += ". Uncertain: " + x["note"]
        else:
            d["why"] = why
            d["title"] = "Supreme Court Bulletin, not linked: " + why
        out.append(d)
    return out
