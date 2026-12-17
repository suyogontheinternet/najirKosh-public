"""Judgements on nkp.gov.np where the round brackets came out as the digits 9 and 0 (about 45, mostly 2077-2080).

Their text was converted from an old Nepali font with the wrong table: "धारा १२(२)(च)" is printed there as "धारा १२९२०९च०"
and "फौजदारी कसुर (सजाय निर्धारण तथा कार्यान्वयन) ऐन" as "फौजदारी कसुर ९सजाय … ०ऐन". The stored text stays exactly as
on the site. reading() gives a copy with the brackets put back where they can be told from real digits: the law and
section finders read it, and the screen shows it (Suyog, 2026-12-16; verbatim.Page). It has the same length, so a
position in it is the same position in the text. Where the printed magazine has been compared (tools/printed_brackets.py,
nkp/printed_brackets.json) its brackets decide; the rules below are for the rest.
Built 2026-12-16; text here is already in ASCII digits (extract.norm).
"""
import functools
import hashlib
import json
import os
import re

DEV = "ऀ-ॣॱ-ॿ"
# what stood in the brackets: 1-89, one or two letters ("(ख)", "(कक)"), or a number with a letter ("(2क)")
PLAIN = r"9(?:[1-8]\d|[1-9]|[क-ह]{1,2})0"
GROUP = r"9(?:[1-8]\d|[1-9][क-ह]?|[क-ह]{1,2})0"
LETTERS_RX = re.compile(r"(?<![\d" + DEV + r"])9[क-ह]{1,2}0(?![\d" + DEV + r"])")
WORDS_RX = re.compile(r"(?<![\d" + DEV + r"])9(?=[" + DEV + r"])([^।0-9()\n]{2,90})(?<=[" + DEV + r"])0(?!\d)")
KIND = r"(?:दफा|धारा|नियम)"
# "धारा 12" + brackets; after "उपदफा", "खण्ड", "देहाय" the bracket may stand alone; "महलको 13930 नं"
SECTION_RX = re.compile(r"(?<!उप)(?<!उप )" + KIND + r"\s*-?\s*(\d[\dक-ह]*)(?![" + DEV + r"])")
SUB_RX = re.compile(r"(?:उप\s*(?:" + KIND + r"|विनियम)|खण्ड|देहाय|प्रकरण)\s*((?:" + GROUP + r")+)(?!\d)")
NUM_RX = re.compile(r"(?:महल(?:को)?|ऐ\s*[।.]?)\s*(\d[\dक-ह]*)(?=\s*(?:नं|नम्बर|न\s*[।.]))")
CHAIN_RX = re.compile(r"(?<![\d" + DEV + r"])(?:9(?:[1-8]\d|[1-9])0)*" + r"9[क-ह]{1,2}0" + r"(?:" + GROUP + r")*(?![\d" + DEV + r"])")   # "(2)(क)" on its own
# what may follow a section: "दफा 13 910", "133 920 930", "दफा 11920, 69ग0, 14 र 930"
MORE_RX = re.compile(r"(\s+|\s*(?:,|र|तथा|वा|एवं|एवम्)\s*)(\d[\dक-ह]*)(?![" + DEV + r"])")


def _split(tok):
    """Where the brackets start in "12920" (2), or None when it has none or can be read in two ways."""
    if re.fullmatch(r"(?:" + GROUP + r")+", tok):
        return None                    # "930980" is "(3)(8)" with no section before it
    for g in (PLAIN, GROUP):           # "499ख0" is 49(ख), not 4(9ख); "2992क0" can only be 29(2क)
        ways = [k for k in range(1, 5) if re.fullmatch(r"[1-9]\d{0,2}[क-ह]?", tok[:k]) and re.fullmatch(r"(?:" + g + r")+", tok[k:])]
        if ways:
            return ways[0] if len(ways) == 1 else None
    return None


def _put(out, start, tok):
    """Put the brackets back in a run of groups."""
    for m in re.finditer(GROUP, tok):
        out[start + m.start()] = "("
        out[start + m.end() - 1] = ")"


# a numbered point or a paragraph reference on a line of its own: "910 कुनै पनि …", "9प्रकरण नं। 120" = (प्रकरण नं. 12)
POINT_RX = re.compile(r"(?m)^(9(?:[1-8]\d|[1-9])0)(?=\s*[" + DEV + r"])")
PARA_RX = re.compile(r"(?m)^9(?=प्रकरण\s*नं)[^\n()]{6,60}\d0(?=\s*$)")
QUICK_RX = re.compile(r"9(?:[" + DEV + r"]|[1-8]\d0|[1-9]0)")      # every mark counted below has one: a quick first look


def affected(text):
    """Does this judgement have its brackets as 9 and 0? Several marks of it are needed, never one number."""
    if "9" not in text or len(QUICK_RX.findall(text)) < 4:
        return False
    letters, words = len(LETTERS_RX.findall(text)), len(WORDS_RX.findall(text))
    secs = sum(1 for rx in (SECTION_RX, NUM_RX) for m in rx.finditer(text) if _split(m.group(1)) is not None)
    secs += len(SUB_RX.findall(text))
    return letters + words + secs >= 4 and (secs >= 1 or letters >= 1 or words >= 8)


PRINTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "printed_brackets.json")


@functools.lru_cache(maxsize=1)
def printed():
    """{key(text): {"open", "close": positions of brackets the magazine prints, "digit": where the rules see one it doesn't}}"""
    try:
        with open(PRINTED, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


def key(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]


def reading(text):
    """The text with its brackets: as the printed magazine has them where compared, else by the rules."""
    if not text or not affected(text):
        return text
    out = list(guess(text))
    p = printed().get(key(text))
    if p:
        for i in p["open"]:
            out[i] = "("
        for i in p["close"]:
            out[i] = ")"
        for i in p["digit"]:
            out[i] = text[i]
    return "".join(out)


COLON_RX = re.compile(r"([^\s(]*)स्(?=[\s(]|$)", re.M)
REAL_WORD = re.compile("(?:पे[नण]्ट|(?<!आय)(?<!देखिय)ो|नु|नू|इ)$")       # "पेन्टस्", "नहोस्", "गरिदिनुस्", "थिइस्": the स् belongs to the word


def shown(text):
    """reading(), with the same pages' other lost marks put right for the screen: "(" for a hyphen, र between digits for
    a slash, स् ending a word for a colon. Compared with the magazine (2026-12-16): every र it could be checked for is a
    slash, every "(" a hyphen unless a ")" closes it. For स् the magazine decides where it was found (printed_brackets.json:
    "colon", "word"), else REAL_WORD. Same length as the text, so "स्" is a colon and a space."""
    if not text or not affected(text):
        return text
    out, waiting = list(reading(text)), []
    for i, ch in enumerate(text + "\n"):
        if ch == "(":
            waiting.append(i)
        elif ch == ")" and waiting:
            waiting.pop()
        elif ch == "\n":
            for k in waiting:
                out[k] = "-"
            waiting = []
    for m in re.finditer(r"(?<=\d)र(?=\d)", text):
        out[m.start()] = "/"
    p = printed().get(key(text)) or {}
    colon, word = set(p.get("colon", ())), set(p.get("word", ()))
    for m in COLON_RX.finditer(text):
        i = m.end(1)
        if i in word or (i not in colon and REAL_WORD.search(m.group(1))):
            continue
        out[i], out[i + 1] = ":", " "
        if out[i + 2:i + 3] == ["-"]:       # "छस्(" is "छ:-"
            out[i + 1], out[i + 2] = "-", " "
    return "".join(out)


# case numbers garbled and stuck to the front of a headnote: "071(ऋच्(0046 मनसाय…"
GARBLED_NUMBERS = re.compile(r"^\s*(?:9?\d{3}\([^\s\d(]{1,8}\(\s?\d{4}0?\s*)+")


def repairs(text):
    """[[start, end, what belongs there]]: the rest of the page's garbling, worked out by tools/printed_brackets.py."""
    return (printed().get(key(text)) or {}).get("edits") or []


def english(text):
    """The English (and case numbers) the page garbled, for the search text."""
    return " ".join(x for _, _, x in repairs(text) if re.search("[A-Za-z]{2}|[0-9०-९]{4}", x)) if text else ""


def guess(text):
    """By rules alone: what can be told from real digits without the magazine."""
    out = list(text)
    ends = []
    for rx in (SECTION_RX, NUM_RX):
        for m in rx.finditer(text):
            k = _split(m.group(1))
            if k is not None:
                _put(out, m.start(1) + k, m.group(1)[k:])
            ends.append(m.end(1))
    for m in SUB_RX.finditer(text):
        _put(out, m.start(1), m.group(1))
        ends.append(m.end(1))
    for e in ends:                     # "उपदफा (2), (3) र (4)"
        m = MORE_RX.match(text, e)
        while m:
            tok = m.group(2)
            if re.fullmatch(r"(?:" + GROUP + r")+", tok):
                _put(out, m.start(2), tok)
            elif not m.group(1).strip():
                break                  # "दफा 12 2075": a number after a space alone is another number
            else:
                k = _split(tok)
                if k is not None:
                    _put(out, m.start(2) + k, tok[k:])
            m = MORE_RX.match(text, m.end(2))
    if re.search(r"(?m)^910\s*[" + DEV + r"]", text):       # points count from (1)
        for m in POINT_RX.finditer(text):
            _put(out, m.start(1), m.group(1))
    for m in PARA_RX.finditer(text):
        out[m.start()], out[m.end() - 1] = "(", ")"
    for m in CHAIN_RX.finditer(text):
        _put(out, m.start(), m.group(0))
    for m in WORDS_RX.finditer(text):
        out[m.start()], out[m.end() - 1] = "(", ")"
    return "".join(out)
