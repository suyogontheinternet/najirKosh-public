"""Check that a shortened party name names a party: a natural person or a legal person (an organisation, an office,
the government). Suyog's rule (2026-12-03): a place on its own, a leftover word ("समेत"), a role word ("प्रमुख"),
representation text ("…को तर्फबाट", "अख्तियार प्राप्त", "को हकमा"), an address or bench text is never a party.

issue(name) returns why a name fails, or None. settle() re-reads a failing name from the description, or shows the page's full wording
marked uncertain instead of guessing (used by ratio.parties_detail). Run as a script for a report over all cases:
    python -m nkp.partycheck
"""
import re

from .partyid import _DISTRICTS

DISTRICTS = set(_DISTRICTS) | {"काठमाडौँ", "काठमाण्डौं", "काठमाण्डौ", "काठमाण्डू", "काठमाण्डु", "मोरंग", "लमजुङ्ग",
                               "सुन्सरी", "काभ्रेपलाञ्चोक", "नवलपुर", "पाटन"}
ROLE_WORDS = {"प्रमुख", "अध्यक्ष", "सभापति", "सदस्य", "सचिव", "उपाध्यक्ष", "महाप्रबन्धक", "प्रबन्धक", "सञ्चालक",
              "कार्यकारी", "निर्देशक", "अधिकृत", "अधिवक्ता", "वरिष्ठ", "प्रोप्राइटर", "हकवाला", "मुद्दई", "वादी",
              "प्रतिवादी", "निवेदक", "विपक्षी", "पुनरावेदक", "प्रत्यर्थी", "श्रीमती", "श्री"}
CHECKS = [
    ("representation", re.compile(r"तर्फ[बव]ाट|अख्तियार\s*प्राप्त|अधिकार\s*प्राप्त|को\s*हकमा|मु\s*\.\s*स\s*\.\s*गर्ने|"
                                  r"^(?:साथै|र|तथा|एवं|एवम्|वा)\s|आफ्न[ोा]\s|आफ्नै|आफै|प्रो(?:प्रा?इटर|पाइटर)?\s*\.?\s|^कार्यरत")),
    ("address", re.compile(r"[बव](?:स्|स|स्ल)ने(?=\s|$)|वतन\s*भएक|घर\s*भ[ईइै]|वडा\s*नं|वार्ड\s*नं|स्थायी\s*ठेगाना|^ऐ\s*\.?\s*ऐ|थुनामा|कैदमा")),
    ("bench text", re.compile(r"रायबाझ|राय\s*बाझ|निर्णय\s*गर्ने|फैसला\s*गर्ने|आदेश\s*गर्ने|मुद्दा\s*छिन्ने|इजलास\s*[:ः]")),
    ("case text", re.compile(r"जाहेरीले|प्रतिवेदनले|पत्रले|निर्णयले|ठहर|मुद्दा\s*[:ः]|विरुद्ध|विरूद्ध|विरुद्व")),
]


def _words(s):
    return [w.strip(" .,।:ः-–") for w in s.split() if w.strip(" .,।:ः-–")]


def issue(name):
    """Why this shortened party name isn't a person or an organisation, or None when it can stand."""
    s = re.sub(r"\s*समेत\s*$", "", (name or "").replace("समेत", " समेत")).strip(" ,।.-–")
    s = re.sub(r"^श्री\s+(?!\d|[५३]\s)", "", s)
    if not s:
        return "empty"
    for why, rx in CHECKS:
        if rx.search(s):
            return why
    if re.search(r"\S\.\s*का\s*\.|प्र\.\s*जि\.\s*अ|जि\.\s*प्र|भू\.\s*सु|भु\.\s*सु|लो\.\s*से\.\s*आ|क्षे\.\s*अ|शाखा|कार्यालय|अदालत|पालिका", s):
        return None                     # an office written short ("भू.सु.का. सिराहा", "प्र.जि.अ. ललितपुर")
    w = _words(s)
    if all(x in DISTRICTS or x in ("जिल्ला", "जि", "अञ्चल") for x in w):
        return "place only"
    if len(w) == 2 and w[-1] in DISTRICTS and not re.search(r"पालिका|अदालत|कार्यालय|सरकार", s):
        return "place only"
    if all(x in ROLE_WORDS for x in w):
        return "role word only"
    if len(w) == 1 and len(s) <= 3:
        return "fragment"
    return None


# "<requester>को जाहेरीले नेपाल सरकार": Suyog 2026-12-08 (9166) - the government party is shown with whose report,
# complaint or letter brought the case: "अख्तियार … आयोगका तर्फबाट अनुसन्धान अधिकृत गंगाप्रसाद न्यौपानेको प्रतिवेदनले नेपाल सरकार"
GOV_BY = re.compile(r"((?:\S*(?:जाहेरी|प्रतिवेदन|उजुरी|पत्र|निवेदन|सूचना|निर्णय)\S*\s*){1,2}(?:वादी\s*)?"
                    r"(?:नेपाल\s*सरकार|श्री\s*[5५]\s*(?:को\s*)?सरकार))\s*(समेत)?\s*[।.]?\s*$")
GOV_LEAD = re.compile(r"^.*(?:[बव](?:स्|स|स्स)ने|(?:अव)?स्थित|रहेक[ोाी]|भएक[ोाी])(?=\s)|^[\s\-–—.,]+|^ऐ\s*\.\s*(?:ऐ\s*\.?)?")


def gov_by(s):
    """"<requester>को <report>ले नेपाल सरकार" with the requester's address dropped, or None."""
    s = re.sub(r"\s+", " ", s or "").strip()
    m = GOV_BY.search(s)
    if not m:
        return None
    req = s[:m.start()]
    for _ in range(3):
        req = GOV_LEAD.sub("", req).strip(" ,।")
    if not re.search(r"(?:को|का|की)$", req) or not re.search(r"[ऀ-ॿA-Za-z]{2}", req[:-2]):   # "........ को जाहेरीले": the name is withheld
        return None
    return req + " " + m.group(1).strip() + (" समेत" if m.group(2) else "")


GOV_TAIL = re.compile(r"(?:जाहेरी|प्रतिवेदन|पत्र|निर्णय|उजुरी)\S*ले\s*(?:वादी\s*)?(नेपाल\s*सरकार|श्री\s*5\s*(?:को\s*)?सरकार)")
# the words after which the party's own name follows: an address ("… बस्ने"), custody ("… थुनामा रहेका"),
# representation ("…को तर्फबाट अख्तियार प्राप्त", "आफ्नो हकमा समेत", "…को मु.स. गर्ने"), where an organisation
# is ("… स्थित <organisation>") and a sole proprietor ("<firm>का प्रोप्राइटर <person>"). One link at a time.
LEAD_IN = re.compile(
    r"^.*?(?:[बव](?:स्|स|स्ल|स्स)ने|वतन\s*भएक[ाोी]|घर\s*भएक[ाोी]|निवासी|घर\s*हुने|रहेक[ोाी]|घर\s*भ[ैईइ]|(?<=\s)भई|(?<=\s)भै|तर्फ[बव]ाट|हकमा|"
    r"मु\s*\.\s*स\s*\.\s*(?:गर्ने|गरी)|प्रो(?:प्रा?इटर|पाइटर)?\s*\.?(?=\s)|कार्यरत्?|(?:अख्तियार|अधिकार)\s*प्राप्त|संरक्षक\s*भई|"
    r"(?:अव)?स्थित)(?:\s*समेत(?:क[ोीा])?)?(?=\s)")
LEAD_WORDS = re.compile(r"^(?:(?:का|को|की|मा|तथा|र|साथै|निजक[ोी]\s+\S+|प्रबन्ध|प्रबन्धक|सञ्चालक|अध्यक्ष|तत्काली?न|"
                        r"तत्कालिन|हाल|(?:अख्तियार|अधिकार)\s*प्राप्त|अख्तियारप्राप्त|अधिकारप्राप्त|भएको|गर्ने|श्रीमती|"
                        r"श्रीमान्)\s+|[-–—]\s*|ऐ\s*\.\s*(?:ऐ\s*\.?)?\s*|ऐ\s+ऐ\s*\.?\s*|ऐ\s+(?=\S))+")
# "<organisation>का अध्यक्ष <person>": the organisation is the party (a sole proprietor is the exception, above)
ORG_HEAD = re.compile(r"\s*(?:का|को|की)\s+(?:तत्काली?न\s+|तत्कालिन\s+)?(?:अध्यक्ष|सञ्चालक|संचालक|प्रतिनिधि|प्रमुख|सदस्य|"
                      r"प्रबन्ध|महाप्रबन्धक|सचिव)\b.*$")
BEHALF = re.compile(r"(.+?)(को|का|की) तर्फबाट (.+)")
TWO_PEOPLE = re.compile(r"[बव]स्ने(?=\s)|कार्यरत")


def _clean(t, plus):
    t = LEAD_WORDS.sub("", t.strip(" ,।"))
    t = re.sub(r"\s*\([^)]*\d[^)]*\)\s*", " ", t)          # "(मोबाइल नं. 98…)"
    t = re.sub(r"\s*समेत\s*$", "", t).strip(" ,।")
    return (t + plus) if t else ""


def settle(short, full):
    """The name to show for a party, and why it is uncertain (None when it isn't).
    short: the app's shortened name; full: the page's whole description of the party."""
    if not issue(short):
        return short, None
    if short and gov_by(short) == short.strip():   # "<requester>को जाहेरीले नेपाल सरकार" (Suyog 2026-12-08)
        return short, None
    b = BEHALF.fullmatch((short or "").strip())
    if b:   # "<office>को तर्फबाट <person>" (Suyog 2026-12-08: show both): each part must stand on its own
        if not issue(b.group(1)) and not issue(b.group(3)):
            return short, None
        short = b.group(3)
        if not issue(short):
            return short, None
    f = re.sub(r"\s+", " ", (full or "").replace("समेत", " समेत")).strip(" ।")
    f = re.sub(r"\s*(?:विरुद्ध|विरूद्ध)\b.*$", "", f)        # "… विरुद्ध (साविक पेज नं. 738)" ran on from the next line
    plus = " समेत" if re.search(r"समेत\s*$", f) else ""
    m = GOV_TAIL.search(f)
    if m:
        return re.sub(r"\s+", " ", m.group(1)) + plus, None
    m = re.match(r"(नेपाल\s*सरकार|श्री\s*5\s*(?:को\s*)?सरकार)\s*\([^)]*(?:जाहेरी|प्रतिवेदन|पत्र)", f)
    if m:                                           # "श्री 5 को सरकार (X को जाहेरीले)"
        return re.sub(r"\s+", " ", m.group(1)) + plus, None
    if len(TWO_PEOPLE.findall(f)) >= 2 and not re.search(r"मु\s*\.\s*स|हकमा|तर्फ[बव]ाट|संरक्षक|वारिस", f):
        return (full or short), "two parties may be run together"
    # first the shortened name itself (it already picked the right part), then the whole description
    t = re.sub(r"\s*(?:विरुद्ध|विरूद्ध|विरुद्व)(?:\s.*)?$", "", re.sub(r"\s+", " ", short.replace("समेत", " समेत")))
    t = _reread(_clean(t, plus), f, plus)
    if t and not issue(t) and len(t.split()) >= 2:
        return t, None
    t = _reread(_clean(f, plus), f, plus)
    if t and not issue(t) and len(t.split()) >= 2:
        return t, None
    return (full or short), issue(short)


def _reread(t, f, plus):
    for _ in range(6):
        if t and not issue(t):
            break
        n = LEAD_IN.sub("", t, count=1)
        if n == t:
            break
        t = _clean(n, plus)
        if not issue(t) and ORG_HEAD.search(t) and not re.search(r"प्रो(?:प्रा?इटर|पाइटर)?\s*\.?\s", f[-len(t) - 15:]):
            t = ORG_HEAD.sub("", t) + (plus if not t.endswith(plus) else "")
    return t


def report():
    import json, os, sqlite3, collections, sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import app
    from . import ratio, db
    con = sqlite3.connect(db.DB_PATH)
    out, n = collections.defaultdict(list), 0
    for cid, dno, parties, ft in con.execute("SELECT id, decision_no, parties, full_text FROM cases"):
        pd, _ = ratio.parties_detail({"full_text": ft, "parties": json.loads(parties or "[]")}, app.short_party)
        for p in pd:
            n += 1
            if p.get("uncertain"):
                out[p["uncertain"]].append((dno, p["name"][:120]))
    print("%d parties checked" % n)
    for why, rows in sorted(out.items(), key=lambda x: -len(x[1])):
        print("\n%s: %d" % (why, len(rows)))
        for r in rows[:15]:
            print("  नि.नं. %s | %s" % r)


if __name__ == "__main__":
    report()
