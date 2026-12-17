"""Parties and ratio decidendi for the case panel, worked out at request time from the stored text.

Nothing here writes to the database. Results are cached in memory and rebuilt when the database file changes.
"""
import json
import os
import re
from collections import defaultdict

from . import db, institutions
from .extract import norm, fix_party_line, nosep_party, PARTY_CONT_RX, PETITIONER_VARIANTS, RESPONDENT_VARIANTS, NEUTRAL_VARIANTS
from .extract import party_tail, SUBJECT_LINE_RX, AGAINST_WORD, PARTY_CONT_RX as _PCR

ROLE_RX = re.compile(r"^\s*((?:पुनरावेदक|निवेदक|रिट\s*निवेदक|वादी|प्रतिवादी|प्रत्यर्थी|विपक्षी|बिपक्षी|पुनरावलोकनकर्ता|"
                     r"उजुरीकर्ता|अपिलार्थी|प्रतिउत्तरकर्ता)[^:ः]{0,30})\s*[:ः]\s*(.*)$")
AGAINST = re.compile(r"^\s*(?:" + AGAINST_WORD + r")\s*$")
STOP_HEAD = re.compile(r"तर्फबाट|तर्फवाट|अवलम्बित|अवलम्वित|सम्बद्ध\s*कानून|^§|प्रकरण\s*नं|^फैसला$|^आदेश$|शुरु|सुरु|फैसला\s*गर्ने|तहमा|^मुद्दा|^विषय|^बिषय")
# a line that starts the bench or the judges' opinions, which comes after the parties (नि.नं. 8294)
BENCH_START = re.compile(
    r"^\s*(?:यस\s*अदालत\S*\s*राय|राय\s*बाझ|रायबाझ|मान्या\s*\.?\s*श्री|"
    r"मा\s*\.\s*(?:(?:का\s*\.\s*)?मु\s*\.\s*|जि\s*\.\s*|प्र\s*\.\s*)*न्या\s*\.?|(?:जि|प्र)\s*\.\s*न्या\s*\.|न्या\s*\.\s*श्री|"
    r"माननीय\s*(?:प्रधान\s*)?न्यायाधीश|"
    r"(?:यस\s*)?अघि\s*(?:मुद्दा\s*)?(?:निर्णय|आदेश|फैसला|छिन्ने)|(?:शुरु|शुरू|सुरु|सुरू|पुनरावेदन|पुनरावदेन)\S*\s*(?:निर्णय|आदेश|फैसला)|"
    r"[^:ःः।]{0,40}(?:आदेश|निर्णय|फैसला)\s*गर्ने\S*\s*(?:न्यायाधीश\S*\s*)?[:ःः]|"
    r"(?:संयुक्त|पूर्ण|विशेष|एकल|डिभिजन)\s*(?:इजलास|बेञ्च|बेन्च)|"
    r"[^:ःः।]{0,40}अदालत\S*(?:\s+[^\s:ःः।]+)?\s*(?:संयुक्त|पूर्ण|विशेष|एकल|डिभिजन)?\s*(?:इजलास\S*\s*)?[:ःः]"
    r"[\s:ःः–—-]*(?:$|मा\s*\.|जि\s*\.|न्या))")
GARBLED = re.compile(r"ाा|िि|ेे|््|ैै|ंं")
LEAKED = re.compile(r"बस्ने|वडा\s*नं|पुनरावेदक\s*/|प्रत्यर्थी\s*/|विपक्षी\s*[:：]|निवेदक\s*[:：]|जाहेरीले")
HOLDING_END = re.compile(r"(?:ठहर्छ|ठहर्दछ|मिल्दैन|मिल्ने\s*देखिँदैन|हुँदैन|हुन्छ|हुने|पर्दछ|पर्छ|पर्ने|देखिन्छ|मानिन्छ|नमिल्ने|सकिँदैन|सक्ने)\s*।?\s*$")
DISPOSITION = re.compile(r"सदर\s*हुने|उल्टी\s*हुने|खारेज\s*हुने|लगत\s*कट्टा|अभिलेख\s*शाखा|जानकारी\s*दिनू|पठाइदिनू|बुझाइदिनू|फैसला\s*मिलेकै")

_cache = {"mtime": None, "data": None}


# ---------------------------------------------------------------- helpers
def _bigrams(t):
    w = [x for x in re.findall(r"[ऀ-ॿ]+", t) if len(x) > 1]
    return {(w[i], w[i + 1]) for i in range(len(w) - 1)}


# Devanagari words found in many judgements are real Nepali even with no vowel signs (व्यक्त, प्रत्यक्ष, ग्रहण);
# filled in by _build from the whole corpus.
_vocab = {"words": set(), "common": set()}


def _bare(w):
    """a Devanagari 'word' of 5+ letters with no vowel signs at all - typical of Preeti-font English"""
    w = re.sub(r"[^ऀ-ॿ]", "", w)
    return len(w) >= 5 and not re.search("[ा-ौॢॣंँ]", w) and w not in _vocab["words"]


# The stock opening of a judgement ("… को फैसला उपर … पुनरावेदन पर्न आएको प्रस्तुत मुद्दाको संक्षिप्त तथ्य यस प्रकार छ")
STOCK_OPENING = re.compile(r"संक्षिप्त\s*(?:तथ्य|तथ्यगत|व्यहोरा|बेहोरा|ब्यहोरा)|यस\s*प्रकार\s*(?:छ|रहेको)|(?:पर्न|दायर\s*हुन|पेश\s*हुन)\s*आएको\s*प्रस्तुत")


def is_stock_opening(line):
    """procedural boilerplate, never a holding: the judge's opening sentence"""
    return len(line) < 600 and bool(STOCK_OPENING.search(line))


def shares(text_bg, win_bg, frac, floor):
    """Does a window repeat this text? Only word pairs that are not everyday legal boilerplate count
    (pairs found in more than 3% of judgements are ignored), so a shared stock sentence is not a quote."""
    common = _vocab["common"]
    need = max(floor, int(len(text_bg) * frac))
    return len((text_bg - common) & win_bg) >= need


RUN = 8


def _words(t):
    return [x for x in re.findall(r"[ऀ-ॿ]+", t) if len(x) > 1]


def runs(t):
    """every run of RUN consecutive words, for spotting a word-for-word quote"""
    w = _words(t)
    return {tuple(w[i:i + RUN]) for i in range(len(w) - RUN + 1)}


def verbatim(text, win_runs):
    """the window repeats RUN or more consecutive words of the text, and that run is not boilerplate
    (at least 4 of its word pairs are uncommon)"""
    common = _vocab["common"]
    for r in runs(text) & win_runs:
        if sum(1 for i in range(RUN - 1) if (r[i], r[i + 1]) not in common) >= 4:
            return True
    return False


def strip_garbled_parens(t):
    """'(उचभमष्अबतभ यााभलअभक)' is English set in a legacy font; drop such bracketed runs."""
    def fix(m):
        inner = m.group(1)
        words = inner.split()
        return "" if words and (GARBLED.search(inner) or sum(_bare(w) for w in words) >= max(1, len(words) // 2)) else m.group(0)
    return re.sub(r"\s*\(([^()]{3,80})\)", fix, t)


def _garbled(t):
    if GARBLED.search(t):
        return True
    words = t.split()
    return sum(_bare(w) for w in words) > max(3, 0.07 * len(words))


def _usable(t):
    return len(t) >= 30 and not _garbled(t) and not LEAKED.search(t[:200])


# ---------------------------------------------------------------- parties
# NKP party lines combine the appeal-stage role and the original-suit role, e.g.
#   "पुनरावेदक / प्रतिवादी : X"  (appellant, who was the defendant)  विरुद्ध  "प्रत्यर्थी / वादी : नेपाल सरकार"
APPELLANT = r"पुनरावेदक|पुनरावदेक|पुनरावेदिका|निवेदक|निवेदिका|रिट\s*निवेदक|पुनरावलोकनकर्ता|उजुरीकर्ता|अपिलार्थी|याचिकाकर्ता|" + PETITIONER_VARIANTS + r"|अपीलाट|अपिलाट|अपीलबाट|उजुरवाला|निबेदक|पुनरावेदन"
RESPONDENT = r"प्रत्यर्थी|विपक्षी|बिपक्षी|प्रतिउत्तरकर्ता|रेस्पो[ण्नडेन्टट]+|विपक्ष|" + RESPONDENT_VARIANTS
ORIGINAL = r"वादी|प्रतिवादी|पुनरावेदक\s*वादी"
ROLE_TOKEN = r"(?:%s|%s|प्रतिवादी|वादी|%s)" % (APPELLANT, RESPONDENT, NEUTRAL_VARIANTS)
# separator: ":" / visarga "ः", a dash ("निवेदक- …", older issues) or a mis-encoded "M" (some 2071 pages)
# a second label may be abbreviated: "निवेदक, प्र. :" (प्रतिवादी), "विपक्षी वा. :" (वादी) on 2018-2025 pages (93, 140)
# and a last label after "/" may be one the page misspells ("विपक्षी/प्रयर्थी", "विपक्षी/प्रतेवादी", "विपक्षी/वार्दी")
ROLE_LINE = re.compile(r"^\s*(%s(?:\s*[/,\\÷]?\s*(?:%s|प्र\.?(?=\s*[:ः])|वा\.)){0,2}(?:\s*/\s*[क-ह][ऀ-ॣ]{2,10}(?=\s*[:ःः]))?)\s*(?:[:ःः]|[-–]+(?=\s)|(?<=\s)M(?=\s))\s*(.*)$" % (ROLE_TOKEN, ROLE_TOKEN))
ROLE_ALONE = re.compile(r"^\s*(%s(?:\s*/\s*%s){0,2})\s*[।.\-–]?\s*$" % (ROLE_TOKEN, ROLE_TOKEN))   # "विपक्षी-" (6145)
ANY_SEP = re.compile(r"^([^:ः]{1,40}?)\s*[:ः]\s*(\S.*)$")
CASE_NO = re.compile(r"^\s*\d{2,4}\s*[-–]\s*[A-Za-zऀ-ॿ्]{2,5}\s*[-–]\s*\d{2,5}")


def split_role(role):
    """'पुनरावेदक / प्रतिवादी' -> ('पुनरावेदक', 'प्रतिवादी'); 'विपक्षी' -> ('विपक्षी', None); 'वादी' -> (None, 'वादी')."""
    toks = [t for t in re.split(r"\s*[/,\\÷]\s*|\s+", role.strip()) if t]
    appeal = next((t for t in toks if re.fullmatch(APPELLANT + "|" + RESPONDENT, t)), None)
    orig = next((t for t in toks if t in ("वादी", "प्रतिवादी")), None)
    return appeal, orig


def side_of(appeal, position):
    if appeal and re.fullmatch(APPELLANT, appeal):
        return "petitioner"
    if appeal and re.fullmatch(RESPONDENT, appeal):
        return "respondent"
    return position                    # plain वादी / प्रतिवादी: which side of "विरुद्ध" it is on


MORE_PARTY = re.compile(r"शाखा|पालिका|गा\.?\s*वि\.?\s*स|गा\.?\s*पं|संघ|संस्था|कम्पनी|प्रा\.|विश्वविद्यालय|अस्पताल|इकाई|महाशाखा")


def _more_party(l, need_end=True):
    """A line under a party that reads as another party (an office, an address, "श्री …"), not a headnote
    sentence, a heading or a bench line. need_end: it must also end with "।" (as one-per-line lists do)."""
    return ((l.endswith("।") or not need_end) and len(l) < 160 and (PARTY_CONT_RX.search(l) or MORE_PARTY.search(l))
            and not HOLDING_END.search(l) and not STOP_HEAD.search(l) and not ROLE_LINE.match(l)
            and not re.match(r"^[(§·\d]", l) and not SUBJECT_LINE_RX.match(l)
            and not re.search(r"फैसला|निर्णय\s*गर्ने|(?<![ऀ-ॿ])मिति|न्या\s*\.|न्यायाधीश|इजलास", l))


def _split_inline(ps):
    """Older pages list several parties on one line: "विपक्षी : X । : Y । : Z ।" -> X, Y, Z."""
    out = []
    for p in ps:
        parts = [x.strip(" ,") for x in re.split(r"\s*(?:।\s*[:ः]|[:ः](?=\s*श्री\s))\s*", p["name"]) if x.strip(" ,।")]
        if len(parts) > 1:
            out.extend(dict(p, name=x) for x in parts)
        else:
            out.append(p)
    return out


# Lines with no usable role label next to "विरुद्ध" (2026-12-09). The text before "विरुद्ध" is the petitioner side and
# the text after it the respondent side, so such a line is still read as a party when it reads like one.
COUNSEL_WORDS = re.compile(r"अधिवक्ता|विद्वान|वकिल|वकील|न्यायाधिवक्ता|अभिवक्ता|कानून\s*व्यवसायी")
BEHALF_LABEL = re.compile(r"^(%s)\s*तर्\S{0,3}फ\S*\s*[:ःः]\s*(\S.*)$" % ROLE_TOKEN)     # "निवेदक तर्फबाट : <party>" (1494)
MID_LABEL = re.compile(r"^([^:ःः]{2,60}?)\s+(निवेदक|निवेदिका|रिट\s*निवेदक|विपक्षी|प्रत्यर्थी)\s*[:ःः]\s*(\S.*)$")   # 8777, 8881, 8888
OTHER_LABEL = re.compile(r"^((?:[^:ःः/]{1,14}/)+[^:ःः/]{1,25}|[^:ःः]{1,20}(?:दक|दी|र्थी|क्षी|कर्ता|वाला))\s*[:ःः]\s*(\S.*)$")
NOT_PARTY = re.compile(r"(?<![ऀ-ॿ])मिति|सालको|माननीय|न्यायाधीश|इजलास|बेञ्च|फैसला|निर्णय\s*गर्ने|प्रकरण|प्र\s*\.\s*नं")
PARTYISH = re.compile(r"[बव]स्ने|जिल्ला|वडा\s*नं|वार्ड\s*नं|को\s*हकमा|समेत|सरकार|श्री\s*[5५]|आयोग|अदालत|कार्यालय|मन्त्रालय|विभाग|परिषद|समिति|बैं?ङ्?क|लिमिटेड|लि\.|"
                      r"प्रा\.|कम्पनी|संस्थान|संस्था|संघ|निगम|प्राधिकरण|पालिका|गा\.?\s*वि\.?\s*स")


def _looks_party(l):
    return (3 < len(l) < 300 and PARTYISH.search(l) and not NOT_PARTY.search(l) and not HOLDING_END.search(l)
            and not SUBJECT_LINE_RX.match(l) and not re.match(r"^[(§·\d]", l) and not CASE_NO.match(l)
            and not COUNSEL_WORDS.search(l) and not AGAINST.match(l) and not BENCH_START.match(l)
            and not re.search(r"अवलम्[बव]ित|सम्बद्ध\s*कानून", l) and l.count("।") <= 1)


def _unlabelled(l):
    """(role as written, party) for a line next to "विरुद्ध" that has no ordinary role label, else None."""
    if ROLE_LINE.match(l) or ROLE_ALONE.match(l):
        return None
    np_ = nosep_party(l)                 # "वादी जिल्ला बाँके … बस्ने X" (6208)
    if np_ and _looks_party(np_[1]):
        return np_
    m = BEHALF_LABEL.match(l)
    if m and not COUNSEL_WORDS.search(l):
        return m.group(1).strip(), m.group(2).strip()
    m = MID_LABEL.match(l)               # the label printed inside the line: "जिल्ला निवेदकः गोरखा, …"
    if m and _looks_party(m.group(1) + " " + m.group(3)):
        # the page's words in their reading order: a one-word tail ("… शिवचन्द्र पौडेल निवेदकः तनहूँ") is the district
        # that starts the address, otherwise the label only cut the line ("जिल्ला निवेदकः गोरखा, …")
        a, c = m.group(1).strip(), m.group(3).strip()
        return m.group(2), (c + " " + a if len(c.split()) <= 2 else a + " " + c)
    m = OTHER_LABEL.match(l)             # a label the page misspells or abbreviates: "पनुरावेदक/वादी :", "पु.वे./प्रतिवादी :"
    if m and not re.search(r"तर्\S{0,3}फ|\d", m.group(1)) and len(m.group(1).split()) <= 4 and _looks_party(m.group(2)):
        return m.group(1).strip(), m.group(2).strip()
    if _looks_party(l):
        return "", l
    return None


def _by_place(out):
    """Every block of a case needs a party on each side. Where the labels leave a side empty (the page labels both
    sides alike, "निवेदकः" … विरुद्ध … "निवेदकः", or a cross-appeal "पुनरावेदक/वादी" … विरुद्ध … "पुनरावेदक/प्रतिवादी"),
    the side is read from where the party stands: before "विरुद्ध" petitioner, after it respondent. Such a party is
    marked "placed". A respondent line that only repeats the petitioner's line word for word is a page error and dropped."""
    # where the labels alone already give both sides somewhere in the case, nothing labelled is moved: only the
    # unlabelled lines take their side from their place
    whole = {p["side"] for p in out if p["role"]} == {"petitioner", "respondent"}
    for b in {(p["block"], p["pair"]) for p in out}:
        ps = [p for p in out if (p["block"], p["pair"]) == b]
        if whole:
            for p in ps:
                if p["role"] == "":
                    p["side"], p["placed"] = p["pos"], True
            continue
        if {p["pos"] for p in ps} != {"petitioner", "respondent"}:
            # no "विरुद्ध" between them: "वादी : X" then "प्रतिवादी : Y" with no appeal role (329)
            if not any(p["appeal"] for p in ps) and [p["orig"] for p in ps][:1] == ["वादी"] \
                    and {p["side"] for p in ps} == {"petitioner"} and any(p["orig"] == "प्रतिवादी" for p in ps):
                for p in ps:
                    if p["orig"] == "प्रतिवादी":
                        p["side"] = "respondent"
            continue
        if {p["side"] for p in ps} == {"petitioner", "respondent"} and not any(p["role"] == "" for p in ps):
            continue
        for p in ps:
            if p["side"] != p["pos"] or p["role"] == "":
                p["side"], p["placed"] = p["pos"], True
        before = {(p["role"], p["name"]) for p in ps if p["pos"] == "petitioner"}
        for p in ps:
            if p["pos"] == "respondent" and (p["role"], p["name"]) in before:
                p["repeat"] = True
    return [p for p in out if not p.get("repeat")]


def parse_parties_from_text(text):
    """Read the party block from the opening of the judgement, keeping both roles and the side."""
    lines = [l.strip() for l in (text or "").split("\n")[:150]]   # past line 70 only while a party list runs on (6242)
    out, position, cur, block, pending = [], "petitioner", None, 0, None
    pair = 0                            # "X विरुद्ध Y" pairs within a block: some pages list several appeals in a row (8583)
    cur_lines = 0                       # lines read for the current side's party list (0: none open)
    against_next = False
    fresh = False                       # the line comes right after "विरुद्ध"

    def add(role, name, side, pos):
        appeal, orig = split_role(role) if role else (None, None)
        p = {"role": role, "appeal": appeal, "orig": orig, "name": name.strip(" ,").lstrip("-–— "), "side": side, "block": block,
             "pos": pos, "pair": pair}
        out.append(p)
        return p

    def against_ahead(li):
        nxt = [x for x in lines[li + 1:li + 4] if x][:1]
        return bool(nxt) and bool(AGAINST.match(nxt[0]))

    def answered():                     # the current pair already has a party after its "विरुद्ध"
        return any(p["block"] == block and p["pair"] == pair and p["pos"] == "respondent" for p in out)

    for li, l in enumerate(lines):
        if against_next:                # the previous party line ended with "विरुद्ध"
            position, cur, pending, cur_lines, against_next = "respondent", None, None, 0, False
            fresh = True
        if li >= 70 and not cur_lines and not fresh and not against_next:
            break
        if not l:
            continue
        was_fresh, fresh = fresh, False
        if SUBJECT_LINE_RX.match(l):    # "मुद्दाः– बन्दीप्रत्यक्षीकरण ।निवेदकः …" (8674): the party glued to the subject
            m = re.search(r"।\s*(?=%s\s*[:ःः])" % ROLE_TOKEN, l)
            if m:
                l = l[m.end():]
        l = re.sub(r"^(\S{2,20}\s*/)\s*\d(?=[ऀ-ॿ])", r"\1", l)   # "पुनरावेदक/7प्रतिवादीः" (6722): a stray digit
        l = fix_party_line(l)          # stray anusvara, font-garbled "स्"/"र", plural and glued role labels
        if not ROLE_LINE.match(l) and not ROLE_ALONE.match(l) and (pending or AGAINST.match(lines[li - 1] if li else "")
                                                                  or AGAINST.match(lines[li + 1] if li + 1 < len(lines) else "")):
            np_ = nosep_party(l)        # "निवेदक मोरङ जिल्ला …" right before/after "विरुद्ध" (no separator)
            if np_:
                l = np_[0] + ": " + np_[1]
        if cur_lines or ROLE_LINE.match(l):
            # "निवेदक : X, विरुद्ध" / "विपक्षी : Y, मुद्दा : हद फुकाई पाउँ" (नि.नं. 24), "वादी विरुद्ध" under a party
            l, against_next = party_tail(l)
            if not l:
                continue
        if AGAINST.match(l):
            if position == "respondent" and answered():
                pair += 1               # a second "विरुद्ध": the next appeal of the list (3488)
            if not any(p["block"] == block and p["pair"] == pair and p["pos"] == "petitioner" for p in out):
                # nothing labelled before "विरुद्ध": the lines just above it are the petitioner side (8777, 8441, 6208)
                back = []
                for j in range(li - 1, max(-1, li - 8), -1):
                    lj = fix_party_line(lines[j])
                    if not lj:
                        continue
                    u = _unlabelled(lj)
                    if not u or (back and u[0]):
                        break
                    back.insert(0, u)
                    if u[0]:                # a labelled line ("वादी जिल्ला …") heads the list
                        break
                for role, name in back:
                    add(role, name, "petitioner", "petitioner")
            position, cur, pending, cur_lines = "respondent", None, None, 0
            fresh = True
            continue
        ga = re.match(r"^\s*(?:" + AGAINST_WORD + r")\s*[/:ः]\s*", l)
        if ga:                          # "विरुद्ध/विपक्षी: …" glued on one line, or "विरुद्ध: <party>" (6016)
            position, cur, pending, cur_lines = "respondent", None, None, 0
            l = l[ga.end():]
            was_fresh = True
        alone = ROLE_ALONE.match(l)
        if alone:                       # "पुनरावेदक" alone on its line: the party's details follow on the next line
            r = alone.group(1).strip()
            ra = split_role(r)[0]
            if cur and not pending and cur["side"] == "respondent" and cur.get("appeal") and ra \
                    and re.fullmatch(APPELLANT, ra):
                # "पुनरावेदक" heading after a complete respondent: the next appeal pair starts (नि.नं. 7182)
                position, cur, cur_lines = "petitioner", None, 0
                block += 1
                pair = 0
            if cur is None or pending:
                pending = (pending + "/" if pending else "") + r
            elif cur.get("appeal") and ra and (bool(re.fullmatch(APPELLANT, cur["appeal"]))
                                               != bool(re.fullmatch(APPELLANT, ra))):
                pending, cur, cur_lines = r, None, 0   # "पुनरावेदक: X" then "प्रत्यर्थी": the other side's heading (6216)
            elif r not in cur["role"]:      # "पुनरावेदक: X" then "प्रतिवादी": a qualifier of that party's role
                cur["role"] += " / " + r
                cur["appeal"], cur["orig"] = split_role(cur["role"])
                cur["side"] = side_of(cur["appeal"], position)
            continue
        if pending and not ROLE_LINE.match(l):
            m = ANY_SEP.match(l)        # e.g. "पेटवोलीबाट वुझिएकोः <name>"
            if m and not re.search(r"तर्\S*फ", m.group(1)):
                l = pending + ": " + m.group(2)
        elif pending:
            m = ROLE_LINE.match(l)      # "प्रत्यर्थी" then "वादीः <name>"
            if not re.search(pending.split("/")[0], m.group(1)):
                l = pending + "/" + m.group(1).strip() + ": " + m.group(2)
        pending = None
        if CASE_NO.match(l):            # a new case number starts the next (cross-)appeal block
            if out:
                block += 1
            position, cur, pair = "petitioner", None, 0
            continue
        if was_fresh and position == "respondent" and cur is None and not ROLE_LINE.match(l):
            u = _unlabelled(l)          # no role label right after "विरुद्ध" (7459, 8470, 7735, 1494)
            if u:
                cur, cur_lines = add(u[0], u[1], "respondent", "respondent"), 1
                continue
        if cur and BENCH_START.match(l) and not ROLE_LINE.match(l):
            cur, cur_lines = None, 0    # the bench ("यस अदालतमा रायबाझी :", "मा.न्या.श्री …") is not part of a party
            continue
        if out and STOP_HEAD.search(l) and not ROLE_LINE.match(l):
            break                       # a party line may itself hold "तर्फबाट" ("… प्रा.लि.का तर्फबाट अधिकार प्राप्त …", नि.नं. 3665)
        m = ROLE_LINE.match(l)
        if m and not re.match(r"\S+का\s*तर्फ", l):      # counsel lines ("निवेदकका तर्फबाट :") are not parties
            ap = split_role(m.group(1))[0]
            if position == "respondent" and answered() and (against_next or against_ahead(li)) \
                    and ap and re.fullmatch(APPELLANT, ap):
                pair, position = pair + 1, "petitioner"     # "… विरुद्ध Y" then "पुनरावेदक: Z" "विरुद्ध" (8583, 8770)
            appeal, orig = split_role(m.group(1))
            cur = {"role": m.group(1).strip(), "appeal": appeal, "orig": orig, "name": m.group(2).strip(" ,").lstrip("-–— "),
                   "side": side_of(appeal, position), "block": block, "pos": position, "pair": pair}
            out.append(cur)
            cur_lines = 1
        elif cur and cur_lines and (_more_party(l) or (_more_party(l, False) and (
                cur["name"].rstrip().endswith("।") or re.match(r"^(?:श्री\s|ऐ\.?\s*ऐ|ऐ\.)", l)))):
            if cur["name"].rstrip().endswith("।") or re.match(r"^(?:श्री\s|ऐ\.?\s*ऐ|ऐ\.)", l):
                # the next party of the same side, one per line ("विपक्षी : भूमि सुधार कार्यालय सप्तरी ।"
                # then "सप्तरी जिल्ला … बस्ने चन्द्रकला कायस्तनी ।"; "श्री …" / "ऐ.ऐ बस्ने …" always start one)
                cur = dict(cur, name=l.strip(" ,"))
                out.append(cur)
            else:                       # a wrapped line that ends with "।" ("… वार्ड नं. 4" / "बस्ने नरबहादुर कुंवर ।")
                cur["name"] = (cur["name"] + " " + l).strip()
            cur_lines += 1
        elif position == "respondent" and answered() and against_ahead(li) and _unlabelled(l):
            u = _unlabelled(l)          # an unlabelled petitioner of the next pair ("… बस्ने अनिल श्रेष्ठ समेत" विरुद्ध, 8583)
            pair, position = pair + 1, "petitioner"
            cur, cur_lines = add(u[0], u[1], "petitioner", "petitioner"), 0
        elif cur and len(cur["name"]) < 400 and not re.match(r"^\d", l) and len(l) < 70 and "।" not in l                 and not STOP_HEAD.search(l) and not ROLE_LINE.match(l) and not re.search(r"प्र\.\s*नं?\.?\s*\d|प्र\.\s*नं|प्रकरण", l) \
                and not SUBJECT_LINE_RX.match(l):          # "मुद्धा : गुठी" under the last party (350)
            cur["name"] = (cur["name"] + " " + l).strip()   # wrapped continuation lines
        else:
            cur_lines = 0               # anything else (headnote, bench, heading) ends the party list
    both = {p["pos"] for p in out} == {"petitioner", "respondent"}
    out = _by_place(_split_inline(out))
    return out if both and out or any(p["side"] == "respondent" for p in out) or len(out) >= 2 else []


def parties_detail(case, short_party):
    """Parties for the case header: from the judgement text (both roles kept); the extracted list is the fallback."""
    from . import partycheck
    ps = parse_parties_from_text(case.get("full_text"))
    source = "text"
    if not ps and case.get("parties"):
        source = "extracted"
        ps = []
        for i, p in enumerate(case["parties"]):
            appeal, orig = split_role(p.get("role", ""))
            ps.append({"role": p["role"], "appeal": appeal, "orig": orig, "name": p["name"],
                       "side": p.get("side") or side_of(appeal, "petitioner" if i == 0 else "respondent"), "block": 0})
    if not ps:
        source = "none"
    # a role heading on its own ("पुनरावेदक", "विपक्षी") with the party's own line next ("प्रतिवादी: राजु खड्का"):
    # one party, its appeal role from the heading and its original role from its line
    merged = []
    for i, p in enumerate(ps):
        nxt = ps[i + 1] if i + 1 < len(ps) else None
        if not (p.get("name") or "").strip() and nxt and (nxt.get("name") or "").strip() and p.get("appeal") \
                and not nxt.get("appeal"):
            nxt["appeal"] = p["appeal"]
            nxt["side"] = p["side"]
            continue
        merged.append(p)
    ps = merged
    out = []
    for p in ps:
        p["name"] = re.sub(r"\s*।\s*(?=[^\s।])", ".", p["name"]).strip(" .")   # "प्रा ।लि" / "नं ।31": a danda used as a dot
        insts = institutions.extract([{"role": p["role"], "name": p["name"]}])
        inst = insts[0]["name"] if insts and insts[0]["name"] != "नेपाल सरकार" or (insts and "नेपाल सरकार" in p["name"][-20:]) else None
        short = short_party(p["name"], inst)
        # a party is a person or an organisation: a shortened name that is an address, a role word, representation
        # or bench text is re-read from the description, or shown as written and marked uncertain (nkp/partycheck.py)
        short, unsure = partycheck.settle(short, p["name"])
        if unsure:
            inst = None
        out.append({"role": p["role"], "appeal": p["appeal"], "orig": p["orig"], "side": p["side"], "block": p["block"],
                    "name": short, "detail": p["name"] if p["name"] != short else "", "inst": inst})
        if unsure:
            out[-1]["uncertain"] = unsure
        if p.get("placed"):            # side read from its place before/after "विरुद्ध", not from its label
            out[-1]["placed"] = True
    from nkp import partyid
    return partyid.mark(out), source


def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=।)\s+", t) if s.strip()]


def fallback_ratio(text):
    """No official headnote: pick the court's most holding-like sentence from the reasoning."""
    lines = (text or "").split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"^(?:प्र\.\s*)?न्या\.\s*\S[^:ः]{0,40}[:ः]", l)), 0)
    body = lines[start:]
    n = max(1, len(body))
    best, best_score = None, 0
    for i, l in enumerate(body):
        for s in _sentences(l):
            if len(s) < 70 or len(s) > 650 or not _usable(s):
                continue
            sc = 0
            if HOLDING_END.search(s):
                sc += 2
            if re.search(r"भन्ने\s*सिद्धान्त|सिद्धान्त\s*प्रतिपादित|प्रतिपादित\s*सिद्धान्त", s):
                sc += 3
            elif "सिद्धान्त" in s:
                sc += 1
            if re.search(r"कानूनी\s*व्यवस्था|कानूनको\s*मनसाय|व्याख्या", s):
                sc += 1
            if i > n * 0.45:
                sc += 1
            if DISPOSITION.search(s):
                sc -= 3
            if re.search(r"नि\.\s*नं\.|ने\.\s*का\.\s*प\.", s):
                sc -= 1      # usually quoting an earlier precedent rather than this court's own reasoning
            if re.search(r"भन्ने\s*(?:बेहोरा|जिकिर)|जिकिर\s*लिनुभयो|बहस\s*गर्नुभयो", s):
                sc -= 3      # submissions, not holdings
            if sc > best_score:
                best, best_score = re.sub(r"^\d{1,3}\s*[.)]\s*", "", s), sc
    return best if best_score >= 3 else None


from .brackets import GARBLED_NUMBERS     # noqa: E402


def clean_line(t, limit=150):
    t = re.sub(r"\s+", " ", GARBLED_NUMBERS.sub("", t)).strip()
    first = _sentences(t)[0] if _sentences(t) else t
    if len(first) <= limit:
        return first
    return first[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


# ---------------------------------------------------------------- build all (cached)
def _build():
    con = db.connect()
    rows = con.execute("SELECT id, decision_no, cited, principles, parties, full_text FROM cases").fetchall()
    _learn_vocab(rows)
    # passages in citing judgements around each citation of a decision number
    windows = defaultdict(list)
    for r in rows:
        t = r["full_text"] or ""
        for k in json.loads(r["cited"] or "[]"):
            dn = k["decision_no"]
            for m in re.finditer(r"(?:नि\.?\s*नं\.?|निर्णय\s*नं\.?)\s*%d(?!\d)" % dn, t):
                windows[dn].append(t[max(0, m.start() - 700):m.end() + 500])
    data = {}
    for r in rows:
        prins = json.loads(r["principles"] or "[]")
        items = []
        for i, p in enumerate(prins):
            txt = strip_garbled_parens(p.get("text") or "")
            if not _usable(txt):
                continue
            bg = _bigrams(txt)
            quoted = 0
            if bg:
                for w in windows.get(r["decision_no"], []):
                    if shares(bg, _bigrams(w), 0.18, 3) or verbatim(txt, runs(w)):
                        quoted += 1
            holding = 1 if HOLDING_END.search(_sentences(txt)[-1] if _sentences(txt) else txt) else 0
            items.append({"i": i, "text": txt, "paras": p.get("paras", ""), "quoted": quoted, "holding": holding})
        primary, source = None, None
        if items:
            primary = max(items, key=lambda x: (x["quoted"], x["holding"], -x["i"]))
            source = "headnote"
        else:
            fb = fallback_ratio(r["full_text"])
            if fb:
                primary, source = {"i": -1, "text": fb, "paras": "", "quoted": 0, "holding": 1}, "text"
        data[r["id"]] = {"principles": items, "primary": primary, "source": source}
    _cache["windows"] = windows
    return data


def _learn_vocab(rows):
    """Word and word-pair document frequencies over all judgements."""
    from collections import Counter
    wdf, bdf = Counter(), Counter()
    sample = rows[::4]          # word pairs: a quarter of the judgements is plenty to find the common ones
    for r in rows:
        wdf.update(set(re.findall(r"[ऀ-ॿ]{5,}", r["full_text"] or "")))
    for r in sample:
        bdf.update(_bigrams(r["full_text"] or ""))
    n = max(1, len(rows))
    _vocab["words"] = {w for w, k in wdf.items() if k >= max(20, n * 0.005)}
    _vocab["common"] = {b for b, k in bdf.items() if k > len(sample) * 0.03}


_build_lock = __import__("threading").Lock()


def all_ratios():
    """Ratio analysis for every case. Loaded from data/cache when the database hasn't changed (instant);
    otherwise built once (~10 s) and written there for next time."""
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]
    with _build_lock:
        if _cache["data"] is not None and _cache["mtime"] == mtime:
            return _cache["data"]
        cdir = os.path.join(os.path.dirname(db.DB_PATH), "cache")
        path = os.path.join(cdir, "ratio-v2-%d.json" % (mtime or 0))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            data = {int(k): v for k, v in saved["data"].items()}
            _vocab["words"] = set(saved["vocab_words"])
            _vocab["common"] = {tuple(b.split(" ")) for b in saved["vocab_common"]}
            _cache["windows"] = {int(k): v for k, v in saved["windows"].items()}
        else:
            data = _build()
            os.makedirs(cdir, exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"data": data, "windows": _cache.get("windows") or {},
                           "vocab_words": sorted(_vocab["words"]),
                           "vocab_common": [" ".join(b) for b in _vocab["common"]]}, f, ensure_ascii=False)
            os.replace(path + ".tmp", path)
            for fn in os.listdir(cdir):
                if fn.startswith("ratio-v") and fn != os.path.basename(path) and not fn.endswith(".tmp"):
                    try:
                        os.remove(os.path.join(cdir, fn))
                    except OSError:
                        pass
        _cache["data"] = data
        _cache["mtime"] = mtime
    return _cache["data"]


def carry_over(before, rows):
    """After a change that only added judgements without text (the court website's scans): the analysis of all the others
    is still right, so move it to the database's new date instead of rebuilding it (minutes). `before` = the date of the
    database before the change; rows = the new judgements, [{"id", "principles"}]."""
    cdir = os.path.join(os.path.dirname(db.DB_PATH), "cache")
    old = os.path.join(cdir, "ratio-v2-%d.json" % before)
    new = os.path.join(cdir, "ratio-v2-%d.json" % os.path.getmtime(db.DB_PATH))
    if old == new or not os.path.exists(old) or os.path.exists(new):
        return False
    with open(old, encoding="utf-8") as f:
        saved = json.load(f)
    for o in rows:
        items = [{"i": i, "text": p["text"], "paras": p.get("paras", ""), "quoted": 0, "holding": 0}
                 for i, p in enumerate(o["principles"])]
        saved["data"][str(o["id"])] = {"principles": items, "primary": items[0] if items else None, "source": "headnote" if items else None}
    with open(new + ".tmp", "w", encoding="utf-8") as f:
        json.dump(saved, f, ensure_ascii=False)
    os.replace(new + ".tmp", new)
    return True


def windows_for(decision_no):
    """Passages of later downloaded judgements around their citation of this decision number."""
    all_ratios()
    return (_cache.get("windows") or {}).get(decision_no, [])


def ratio_for(cid):
    return all_ratios().get(cid) or {"principles": [], "primary": None, "source": None}
