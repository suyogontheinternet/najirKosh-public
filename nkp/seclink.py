"""Which law a section reference (दफा / धारा / नियम / अनुसूची) belongs to. Built 2026-12-07.

The old rule took the last law the app recognised, however far back, so in
"…आदिवासी जनजाति उत्थान प्रतिष्ठान ऐन, 2058 को दफा 2(क)" the दफा went to the constitution named earlier,
because that act is not on the app's list. Now a section goes to the law written closest before it in the same
sentence; when that law is one the app does not recognise, the section is left unlinked (never guessed).

    * "उक्त / सोही / ऐ. ऐनको दफा 5", or a bare "ऐनको दफा 5", refers back to the law named before (in any
      sentence); unlinked when that law was not recognised;
    * no law in the sentence: a section of the same kind just before ("धारा 16 …, धारा 18") passes its law on,
      else the law named last in the same paragraph (for a धारा, the constitution named last anywhere),
      as long as no unrecognised law came in between;
    * a law whose sections are not of this kind (a constitution's दफा, an ऐन's नियम) is not linked.
"""
import re

from . import treaty

DEV = "ऀ-ॿ"
# a law named in the text, recognised or not: the word that ends a law's name (with a case ending)
LAW_WORD_RX = re.compile(
    r"(?<![" + DEV + r"])(?:[" + DEV + r"]*(?:विनियमावली|नियमावली|संहिता|सवाल|संविधान|महासन्धि|अभिसन्धि)"
    r"|ऐन|नियमहरू|नियमहरु|शासन\s*विधान)(?!सभा|\s+सभा)"
    r"(?=(?:को|का|की|मा|ले|बाट|द्वारा|बमोजिम|अनुसार|अन्तर्गत|सँग)?(?:[^" + DEV + r"]|$))")
# words that, right before a law word, mean it names no law of its own: "उक्त ऐनको", "ऐ. ऐनको", "त्यसैगरी ऐनको"
# (not साविक / तत्कालीन / हालको / प्रचलित: "साविक ऐनको दफा" is another act than the one named before)
BARE_PREV = {"उक्त", "सोही", "सोहि", "सो", "यो", "यस", "यसै", "यही", "उल्लिखित", "उल्लेखित", "माथि", "माथिको", "उपरोक्त",
             "मूल", "ऐ.", "ऐ", "त्यसैगरी", "त्यसै", "त्यस्तै", "त्यही", "गरी", "आई", "पनि", "समेत", "नै", "वा", "र", "तथा",
             "एवम्", "एवं", "साथै", "भने", "मा", "को", "ले", "बमोजिम", "अनुसार", "सम्बद्ध", "प्रस्तुत"}
# right before the section: "उक्त ऐनको", "सोही नियमावलीको", "ऐ. को", "ऐ. दफा", "उल्लिखित विनियमावली, 2064 को"
REFER_RX = re.compile(
    r"(?<![" + DEV + r"])(?:(?:उक्त|सोह[िी]|यही|यसै|उल्लिखित|उल्लेखित|सो|मूल)\s*(?:ऐ\.?\s*)?|ऐ\.\s*|ऐ\s+)"
    r"(?:(?:ऐन|संहिता|नियमावली|विनियमावली|नियमहरू|नियमहरु|संविधान|विधान|महासन्धि)\s*(?:,?\s*\d{2,4})?)?"
    r"\s*(?:को|का|की)?\s*$")
# a word ending in a case ending or a verb form: what comes after it is not part of a law's name
# (not verb forms like "गर्ने": "…संशोधन गर्ने ऐन" is a name)
CASE_END_RX = re.compile(r"(?:को|का|की|ले|लाई|मा|बाट|उपर|लागि|सम्म|भएमा|द्वारा|अनुसार|बमोजिम)$")
SENT_END_RX = re.compile(r"(?<!\d)।|।(?!\d)|\n")      # "2064।2।30" is a date, not a sentence end
NOT_APPLIED_RX = re.compile(r"\s*(?:को|का)?\s*(?:प्रावधान|व्यवस्था)?\s*आकर्षित\s*(?:हुँदैन|हुदैन|नहुने|हुने\s*(?:होइन|देखिँदैन))")
REACH = 200          # how far back in the sentence the law may be named
CHAIN = 300          # how far back a same-kind section may pass its law on

# "उक्त ऐनको अनुसूची", "सोही नियमावलीको अनुसूची" (not a bare "सोही अनुसूची": the same schedule as before, of anything)
SCHED_REFER_RX = re.compile(r"(?<![" + DEV + r"])(?:उक्त|सोह[िी]|सो|यही|यसै|उल्लिखित|उल्लेखित|उपर्युक्त|उपरोक्त|ऐ\.?|ऐजन)\s*"
                            r"(?:ऐन|संहिता|नियमावली|विनियमावली|संविधान)\s*(?:,?\s*\d{2,4}\s*)?(?:को|का|की)\s*$")
# "नियम 91(4) र अनुसूची 12", "नियम 31 सँग सम्बन्धित अनुसूची 5": the schedule of the law whose section is right before it.
# "दफा 7 बमोजिम अनुसूची 3" isn't: an act's section is often carried out by a schedule of its नियमावली (2026-12-18)
_NUMS = r"^(?:[\s,()\d]|[क-ह](?=\))|(?<=\d)[क-ह](?![" + DEV + r"])|र(?=\s)|तथा(?=\s)|को\s*(?:उप\s*(?:दफा|नियम)|खण्ड))*?"
SCHED_JOIN_RX = re.compile(_NUMS + r"(?:\s(?:र|तथा|एवं|एवम्)|,|\s*स[ँं]+ग\s*(?:को\s*)?सम्बन्धित)\s*$")
SCHED_RULE_RX = re.compile(_NUMS + r"\s*[बव]मोजिम(?:को)?\s*$")
# between a law's name and its section: nothing but a year and "को" ("…नियमावली, 2050 को अनुसूची 2")
DIRECT_RX = re.compile(r"^\s*,?\s*(?:\(?\d{2,4}\)?)?\s*(?:को|का|की)?\s*$")
CONST_RX = re.compile(r"संविधान(?!\s*सभा)|शासन\s*विधान")
# what kind of law a name is, by the word that ends it ("संविधानसभा सदस्य निर्वाचन ऐन" is an act)
IS_CONST_RX = re.compile(r"(?:संविधान|शासन\s*विधान)\s*(?:\([^)]*\))?\s*(?:,\s*\d{2,4})?$")
RULES_RX = re.compile(r"(?:नियमावली|नियमहरू|नियमहरु)\s*(?:\([^)]*\))?\s*(?:,\s*\d{2,4})?$")


BYLAWS_RX = re.compile(r"विनियम\s*(?:,\s*\d{2,4})?$")


NO_DHARA_RX = re.compile(r"(?:अध्यादेश|निर्देशिका|कार्यविधि|आदेश)\s*(?:,\s*\d{2,4})?$")


def fits(law, kind):
    """Can this law have a section of this kind? (constitutions have धारा, acts दफा, rules नियम)"""
    if not law or kind == "अनुसूची":
        return bool(law)
    if law in treaty.BY_NAME:
        return kind == "धारा"
    if BYLAWS_RX.search(law):
        return kind in ("दफा", "नियम")       # "नेपाल खाद्य संस्थान विनियम, 2031": judgements number it in either
    if kind == "धारा" and NO_DHARA_RX.search(law):
        return False
    rules = bool(RULES_RX.search(law))
    if kind == "नियम":
        return rules
    if rules:
        return False
    if kind == "दफा" and IS_CONST_RX.search(law):
        return bool(re.search(r"शासन\s*विधान", law))   # the 2007 interim government act
    return True


class Linker:
    """Walk one text's section references in order.
    known: [(start, end, law name)] of recognised laws. const_bare: the name for a plain "संविधानको" the
    constitution reader left unplaced (None: leave it unrecognised)."""

    def __init__(self, text, known, const_bare=None, sibling=None):
        self.text = text
        self.refs = {}        # (start, end) of a "ref" law word -> (law word, word before it, bare without उक्त/सोही)
        self.sibling = sibling
        self.history = []     # (kind, section number, law) of every section linked so far
        self.num = None
        known = sorted(known)
        self.treaties = [(s, e, treaty.BY_NAME[n]) for s, e, n in known if n in treaty.BY_NAME]
        self.treaty, self.treaty_end = None, -1       # the treaty named last, kept apart from the law named last
        ev = []           # (start, end, "named" | "ref", name or None)
        for m in LAW_WORD_RX.finditer(text):
            ws, we = m.start(), m.end()
            cover = [k for k in known if k[0] <= ws and k[1] >= we]
            if cover:
                ev.append((cover[-1][0], cover[-1][1], "named", cover[-1][2]))
                continue
            sent = self._sentence_start(ws)
            prev = text[sent:ws].split()
            prev = prev[-1].strip("\"'“”‘’()[],;:-–—") if prev else ""
            bare = not prev or prev in BARE_PREV
            word = re.sub(r"^[" + DEV + r"]*(?=नियमावली$)", "", m.group(0))
            loose = False
            if not bare and word in ("ऐन", "नियमावली") and (CASE_END_RX.search(prev) or not re.search("[" + DEV + "]", prev)):
                # "…गरेको निर्णय उपर ऐनको दफा 35", "…मा ऐनको दफा 7": no name, the law under discussion (2026-12-12)
                bare = loose = True
            # a plain "…संविधानको" is Nepal's unless another country's or a party's is named ("भारतको संविधान")
            foreign = re.search(r"(?:को|का|की)$", prev) and prev not in ("नेपालको", "अधिराज्यको", "राज्यको")
            if CONST_RX.search(m.group(0)) and not foreign:
                ev.append((ws, we, "named", const_bare))
            elif bare:
                ev.append((ws, we, "ref", None))
                self.refs[(ws, we)] = (word, prev, loose)
            else:
                ev.append((ws, we, "named", None))      # a law the app does not recognise
        for s, e, name in known:                        # recognised names without a law word (rare)
            if not any(x[0] == s and x[1] == e for x in ev):
                ev.append((s, e, "named", name))
        self.events = sorted(set(ev))
        # an amendment act ("निजामती सेवा (दोस्रो संशोधन) ऐन, 2064") has only the few sections written right after its name; a
        # "दफा 18" later on is the amended law's, when the judgement names that too, else not linked (2026-12-18)
        from .lawfind import amends, principal
        names = {n for _, _, n in known if n}
        self.main = {n: principal(n, names) for n in names if amends(n)}
        self.i = 0
        self.last_law = None
        self.last_end = -1
        self.prev = None          # (end, kind, law) of the previous section reference
        self.guess = None

    def _sentence_start(self, pos):
        lo = max(0, pos - REACH)
        last = None
        for m in SENT_END_RX.finditer(self.text, lo, pos):
            last = m
        return last.end() if last else lo

    def _advance(self, pos):
        """Events that end before pos: update the law named last."""
        while self.i < len(self.events) and self.events[self.i][1] <= pos:
            s, e, typ, name = self.events[self.i]
            if typ == "named" and name in treaty.BY_NAME:
                self.treaty, self.treaty_end = name, e
            elif typ == "named":
                self.last_law = self.main.get(name, name)
                self.last_end = e
            self.i += 1

    def _named_before(self, pos, back=4000):
        """Recognised laws named before pos, nearest first: [(end, name)]."""
        out = []
        for s, e, typ, name in self.events[:self.i]:
            if typ == "named" and name and name not in treaty.BY_NAME and e <= pos and pos - e <= back \
                    and not NOT_APPLIED_RX.match(self.text, e):      # "औ.व्य.ऐन, 2018 आकर्षित हुँदैन … उक्त ऐनको" (नि.नं. 2908)
                if self.main.get(name, name):
                    out.append((e, self.main.get(name, name)))
        return out[::-1]

    def _ref_law(self, start, kind, refer_text, ev=None):
        """The law a "उक्त / सोही / ऐ. ऐनको", "ऐ. नियमावली, 2061 को" or bare "…मा ऐनको" section belongs to: the law
        of that kind named last (not just any law named last); "ऐ. नियमावली" after an act: that act's नियमावली.
        Sets self.guess when it is a reading: "ref-bare" (no उक्त/सोही), "ref-far" (named in an earlier
        paragraph), "ref-parent" (the act of a नियमावली, or the reverse, found by its name). 2026-12-12."""
        word, prev, loose = (None, "", False)
        if ev is not None:
            word, prev, loose = self.refs.get((ev[0], ev[1]), (None, "", False))
        elif refer_text:
            wm = re.search(r"(ऐन|संहिता|विनियमावली|नियमावली|नियमहरू|नियमहरु|संविधान|विधान|महासन्धि)", refer_text)
            word = wm.group(1) if wm else None
            prev = "ऐ." if re.match(r"\s*ऐ\.?\s", refer_text + " ") else ""
        if re.search(r"(?:^|\s)मूल\s", (refer_text or "") + " " + (prev or "") + " "):
            return None                 # "मूल ऐनको": the act an amendment named before amends; not worked out
        if word not in ("ऐन", "नियमावली", "विनियमावली", "नियमहरू", "नियमहरु", "संविधान"):
            if kind == "धारा" and self.treaty_end > self.last_end:
                # "ऐ. को धारा 14" after a treaty; from an earlier paragraph it can't be told (नि.नं. 9051)
                return self.treaty if "\n" not in self.text[self.treaty_end:start] else None
            return self.last_law        # "ऐ. को दफा 14", "उक्त सवालको दफा 110": the law named last, as before
        want = "rules" if "नियम" in word else "const" if word in ("संविधान", "विधान") else "act"
        def kind_of(name):
            return "rules" if RULES_RX.search(name) else "const" if IS_CONST_RX.search(name) else "act"
        named = self._named_before(start)
        def far(e):
            return "\n" in self.text[e:start]
        # "…ऐन, 2053 र ऐ. नियमावली, 2061 को नियम 38": the same act's नियमावली
        if prev in ("ऐ.", "ऐ") and named and kind_of(named[0][1]) != want and self.sibling:
            sib = self.sibling(named[0][1], want, self.text[start - 40:start])
            if sib:
                return sib
        named = [(e, n) for e, n in named if not (want == "act" and kind in ("दफा", "धारा") and n == "मुलुकी ऐन")]
        near = next(((e, n) for e, n in named if kind_of(n) == want), None)
        if near and self.num and (far(near[0]) or not any(l == near[1] for _, _, l in self.history)):
            # "उक्त ऐनको दफा 25(2)" paragraphs later, or after a law only mentioned in passing ("करार ऐन अन्तर्गत"):
            # the law whose दफा 25 was cited before, if there is one (2026-12-12, नि.नं. 8327)
            for k2, n2, law2 in reversed(self.history):
                if k2 == kind and n2 == self.num and law2 and kind_of(law2) == want:
                    if law2 != near[1] or far(near[0]) or loose:
                        self.guess = "ref-bare" if loose else "ref-far"
                    return law2
        for e, name in named:
            if kind_of(name) == want:
                if loose:
                    self.guess = "ref-bare"
                elif far(e):
                    self.guess = "ref-far"
                return name
        if named and self.sibling and want != "const":
            sib = self.sibling(named[0][1], want, self.text[start - 40:start])
            if sib:
                self.guess = "ref-parent"
                return sib
        return None

    def link(self, start, end, kind):
        """The law this section belongs to, or None when it is not clear. self.guess says when the law (or the
        kind of section) is NajirKosh's reading rather than what the text writes: None, "ref" (an अनुसूची of
        "उक्त ऐनको": the law named before, probably) or "word:<kind written>" (a नियमावली's "दफा 77ख": नियम)."""
        t = self.text
        first = self.i
        nm = re.search(r"\d+", t[start:end])
        self.num = nm.group(0) if nm else None
        self._advance(start)
        a = self._sentence_start(start)
        here = [x for x in self.events[:self.i] if x[1] > a and (kind == "धारा" or x[3] not in treaty.BY_NAME)]
        self.guess = None
        if kind == "धारा":
            # "यातना विरूद्धको महासन्धिको धारा 13", "सो घोषणापत्रको धारा 5": the instrument right before it, or nothing
            # when it is one NajirKosh doesn't know (nkp/treaty.py, 2026-12-17, नि.नं. 11494)
            got = treaty.article(t, start, self.treaties)
            if got is not None:
                law = got[0].name if got[0] and treaty.has_article(got[0], self.num) else None
                self.guess = "ref-treaty" if law and got[1] else None
                self.prev = (end, kind, law)
                self.history.append((kind, self.num, law))
                return law
        right_after = here and here[-1][2] == "named" and DIRECT_RX.match(t[here[-1][1]:start])
        if kind == "अनुसूची":
            # 2026-12-08 (नि.नं. 8153): "तलवमानको अनुसूची 2", "निर्णयको अनुसूची 2" are a government decision's
            # schedules, not the act named earlier in the paragraph. Linked only right after the law's own name;
            # after "उक्त / सोही ऐनको" to the law named before, as a guess; otherwise not linked.
            if right_after:
                law = here[-1][3]
            elif SCHED_REFER_RX.search(t[max(0, start - 40):start]) and self.last_law:
                # the law of that kind ("उक्त नियमावलीको": the last नियमावली, not the act or संविधान named since), as for a
                # दफा; a reading only when _ref_law says so (2026-12-18, नि.नं. 7793)
                refer = SCHED_REFER_RX.search(t[max(0, start - 40):start]).group(0)
                named = [(e, n) for e, n in self._named_before(start) if self.prev and e > self.prev[0]]
                if "नियमावली" in refer and self.prev and self.prev[2] and RULES_RX.search(self.prev[2]) and "\n" not in t[self.prev[0]:start] \
                        and not any(RULES_RX.search(n) or start - e <= 60 for e, n in named):
                    # the नियमावली whose नियम was cited last, though an act is mentioned since ("नियम 21 … सार्वजनिक सुरक्षा
                    # ऐन अन्तर्गत नजरबन्द … ऐ नियमावलीको अनुसूची 3": the कारागार नियमावली, नि.नं. 6914)
                    law = self.prev[2]
                else:
                    law = self._ref_law(start, kind, refer)
            elif self.prev and self.prev[2] and self.prev[1] in ("दफा", "नियम") and start - self.prev[0] <= 60 \
                    and not CONST_RX.search(self.prev[2]) and (SCHED_JOIN_RX.match(t[self.prev[0]:start])
                                                             or self.prev[1] == "नियम" and SCHED_RULE_RX.match(t[self.prev[0]:start])):
                law = self.prev[2]
            else:
                law = None
            self.prev = (end, kind, law)
            return law
        if right_after and here[-1][3] and not fits(here[-1][3], kind) and RULES_RX.search(here[-1][3]) and kind in ("दफा", "धारा"):
            # "निजामती सेवा नियमावली, 2050 को दफा 77ख.(2)": the law is written right there; a नियमावली is numbered
            # in नियम, so the judgement's "दफा" is read as नियम, and said to be a reading (2026-12-08, नि.नं. 11308)
            self.guess = "word:" + kind
            self.prev = (end, kind, here[-1][3])
            return here[-1][3]
        rm = REFER_RX.search(t[max(0, start - 40):start])
        if rm and not (here and here[-1][2] == "named" and start - here[-1][1] <= 12):
            law = self._ref_law(start, kind, rm.group(0))
        elif here:
            if here[-1][2] != "ref":
                law = here[-1][3]
                if law in self.main and not right_after and not (self.prev and self.prev[2] == law and start - self.prev[0] <= 25):
                    law = self.main[law]
            elif start - here[-1][1] <= 15:         # "उक्त ऐनको दफा 5": the law word is the section's own
                law = self._ref_law(start, kind, None, here[-1])
            else:                                   # "सोही ऐनको दफा 66 तथा नियम 145": as before
                law = self.last_law
        elif self.prev and self.prev[1] == kind and start - self.prev[0] <= CHAIN \
                and "\n" not in t[self.prev[0]:start] and self.i == first:
            law = self.prev[2]
        elif kind == "धारा" and self.treaty_end > self.last_end and "\n" not in t[self.treaty_end:start]:
            law = None              # a treaty was named since, in another sentence: whose धारा it is can't be told
        elif self.last_end >= 0 and "\n" not in t[self.last_end:start]:
            law = self.last_law
        elif kind == "धारा" and self.last_law and IS_CONST_RX.search(self.last_law):
            law = self.last_law     # a later paragraph's bare "धारा 88": the constitution under discussion
        else:
            law = None
        if law and kind == "धारा" and not right_after and law not in treaty.BY_NAME and not IS_CONST_RX.search(law):
            law = None              # an ऐन has दफा: "…ऐन, 2021 द्वारा प्रदत्त हक …, धारा 23" is another law's (नि.नं. 7483)
        if law and (not fits(law, kind) or law in treaty.BY_NAME and not treaty.has_article(treaty.BY_NAME[law], self.num)):
            law = None
        self.prev = (end, kind, law)
        self.history.append((kind, self.num, law))
        return law
