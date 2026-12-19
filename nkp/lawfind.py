"""Find the laws a judgement cites, with or without the year, and pick the version when the year is not written.

Built 2026-12-05 (plan: "find the laws cited in older judgements"). The old finder only matched a known law when
its year was written ("प्रधान न्यायालय ऐनको दफा 3" found nothing), and read only "दफा 39", never "ऐनको 39 दफा".

How a mention is read:
  * every law-ending word (ऐन, संहिता, नियमावली, सवाल …) is a candidate; the words before it are matched against
    the known laws by their spelling-blind key (extract.canon: ब/व, ि/ी, ु/ू, brackets, spaces), longest first;
  * a year written right after the name is taken as written ("…ऐन, 2048"), even for a version not on the list;
  * no year: a year written for the same law elsewhere in the judgement (nearest before, else the first after);
    else, when the law has dated versions, the version in force on the decision date (the latest one enacted
    in or before the decision year, BS), and that pick is recorded as a note so the UI can say "year inferred".

The known laws live in nkp/known_laws.json (python -m nkp.lawfind --build): the सम्बद्ध कानून lists of all
judgements, the extractor's seed list, names written with a year in at least 3 judgements, and the Rana-era
सवाल written in at least 2. Constitutions are left to nkp/constitution.py.
"""
import json
import os
import re
from collections import Counter, defaultdict

from . import lawnames, officerules, treaty
from .extract import canon, act_key, norm

HERE = os.path.dirname(os.path.abspath(__file__))
KNOWN_PATH = os.path.join(HERE, "known_laws.json")

# "…प्रशासनसम्बन्धी नियम, 2050": a नियमावली written "नियम" (only right before its year; 2026-12-12, नि.नं. 10715)
# 2026-12-17: ordinances, directives, procedures, treaties and "… (गठन) आदेश, 2077" too, when the list knows them
_OTHER_END = r"अध्यादेश|निर्देशिका|कार्यविधि|महासन्धि|प्रतिज्ञापत्र|घोषणापत्र|\(?गठन\)?\s*आदेश|विनियम(?!ावली)"
END_RX = re.compile(r"(?:विनियमावली|नियमावली|संहिता|ऐन|सवाल|संविधान)(?!सभा|\s+सभा)|" + _OTHER_END + r"|नियम(?=\s*,?\s*(?:19|20)\d{2}(?!\d))")
# "ऐन, 031" = 2031; "(कानून शिक्षा नियमावली), 2077": the bracket closes after the law word
YEAR_AFTER_RX = re.compile(r"^\s*\)?\s*,?\s*\(?\s*((?:19|20)\d{2}|0\d{2})(?!\d)\s*\)?")
# Abbreviated law names (2026-12-12). Each was checked by script: the judgements writing it list the full law
# in their सम्बद्ध कानून far more often than chance (भ्र.नि. ऐन: 157 of 192 list भ्रष्टाचार निवारण ऐन).
# Left out as not settled: भू.सु. (usually listed with भूमिसम्बन्धी ऐन), प्र.सु., रा.से.भ्र.नि., अ.दु.अ.आ.
ABBR = {
    "त्रि.वि": "त्रिभुवन विश्वविद्यालय", "त्रि.वि.वि": "त्रिभुवन विश्वविद्यालय",
    "भ्र.नि": "भ्रष्टाचार निवारण", "भू.सं": "भूमिसम्बन्धी", "भु.सं": "भूमिसम्बन्धी", "भू.स": "भूमिसम्बन्धी",
    "भु.स": "भूमिसम्बन्धी", "औ.व्य": "औद्योगिक व्यवसाय", "औं.व्य": "औद्योगिक व्यवसाय",
    "न्या.प्र.सु": "न्याय प्रशासन सुधार", "न्या.प्र": "न्याय प्रशासन", "नि.से": "निजामती सेवा",
    "स.अ": "सर्वोच्च अदालत", "न.पं": "नगर पञ्चायत", "गा.पं": "गाउँ पञ्चायत", "जि.पं": "जिल्ला पञ्चायत",
    "स.मु.स": "सरकारी मुद्दासम्बन्धी", "स.मु.सं": "सरकारी मुद्दासम्बन्धी", "सा.सु": "सार्वजनिक सुरक्षा",
    "गा.वि.स": "गाउँ विकास समिति", "जि.वि.स": "जिल्ला विकास समिति", "न.पा": "नगरपालिका", "मा.पो": "मालपोत",
    "क्षे.अ": "क्षेत्रीय अदालत", "पु.वे.अ": "पुनरावेदन अदालत", "वि.अ": "विशेष अदालत",
    "अ.दु.नि": "अख्तियार दुरुपयोग निवारण", "वा.बैं": "वाणिज्य बैंक",
}
_ABBR_RX = re.compile(r"(?:^|(?<=\.))(%s)\.?(?=(?:विनियमावली|नियमावली|नियम|संहिता|ऐन)?$)" % "|".join(
    re.escape(k) for k in sorted(ABBR, key=len, reverse=True)))


_ABBR_PART = re.compile(r"^(?:[ऀ-ॿ]{1,4}[.।])+$")


def expand_abbr(word):
    """(word with an abbreviated law name written out, offset in the word where the name starts)."""
    w = word.replace("।", ".")
    m = _ABBR_RX.search(w)
    if not m:
        return word, 0
    rest = w[m.end():]
    return ABBR[m.group(1)] + (" " + rest if rest else ""), m.start()


# Whole names written short (2026-12-17, Suyog): "नि.से.नि., 2021 को नियम 10.1", "भू.सु. ऐन, 2021", "जि.पं.ऐन, 2019".
# (the short form: "." also stands for "।", spaces and the last stop are free; the law; its versions; year): year=True
# reads it only with one of those years written, because the letters also mean something else (प्र.नि. = प्रहरी निरीक्षक).
# Checked in the judgements: every law here is also named in full with these years; भू.सु. ऐन: 181 of the 252
# judgements writing it also cite भूमिसम्बन्धी ऐन, and there is no other land act of 2021.
SHORT = [
    ("नि.से.न[िी]", "निजामती सेवा नियमावली", (2021, 2050), False),
    ("नि.से.ऐ", "निजामती सेवा ऐन", (2013, 2049), False),
    ("नि.से.नि.ऐन", "निजामती सेवा ऐन", (2013, 2049), True),
    ("भ[ूु].स[ुू].ऐन", "भूमिसम्बन्धी ऐन", (2021,), False),
    ("भ[ूु].स[ुू].(?:नियमावली|नियम)", "भूमिसम्बन्धी नियमावली", (2021,), False),
    ("भ[ूु].सं.(?:नियम|नि)", "भूमिसम्बन्धी नियमावली", (2021,), False),
    ("भ्र.नि.ऐ", "भ्रष्टाचार निवारण ऐन", (2017, 2059), False),
    ("(?:न्या.प्र.स[ुू]|न्या.प्र.सुधार|न्याय\\s+प्र.स[ुू]).ऐन?", "न्याय प्रशासन सुधार ऐन", (2031,), False),
    ("प्र.सु.ऐन", "न्याय प्रशासन सुधार ऐन", (2031,), True),
    ("अ.दु.नि.(?:आ.)?(?:नियमावली|नि)", "अख्तियार दुरुपयोग निवारण नियमावली", (2034,), False),
    ("अ.दु.अ.(?:आ|आयोग).ऐन", "अख्तियार दुरूपयोग अनुसन्धान आयोग ऐन", (2048,), False),
    ("स.अ.नि", "सर्वोच्च अदालत नियमावली", (2021, 2049, 2074), True),
    ("जि.अ.नि", "जिल्ला अदालत नियमावली", (2034, 2052, 2075), True),
    ("पु.वे.अ.(?:नियमावली|नि)", "पुनरावेदन अदालत नियमावली", (2048,), False),
    ("प्र.नि", "प्रहरी नियमावली", (2033, 2049, 2071), True),
    ("जि.पं.ऐन", "जिल्ला पञ्चायत ऐन", (2019,), False),
    ("न.प.ऐन", "नगर पञ्चायत ऐन", (2019,), True),
    ("न.पा.ऐन", "नगरपालिका ऐन", (2048,), False),
    ("गा.वि.स.ऐन", "गाउँ विकास समिति ऐन", (2048,), False),
    ("जि.वि.स.ऐन", "जिल्ला विकास समिति ऐन", (2048,), False),
    ("सा.सु.ऐन", "सार्वजनिक सुरक्षा ऐन", (2018, 2046), False),
    ("सा.सु.(?:नियमावली|नियम)", "सार्वजनिक सुरक्षा नियमावली", (2019,), False),
    ("शा.सु.ऐन", "शान्ति सुरक्षा ऐन", (2018,), True),
    ("स.म[ुू].स.ऐन", "सरकारी मुद्दासम्बन्धी ऐन", (2017, 2049), False),
    ("गु.सं.ऐन", "गुठी संस्थान ऐन", (2021, 2029, 2033), False),
    ("आ.क.ऐन", "आयकर ऐन", (2031,), True),
    ("वि.उ.ऐन", "विर्ता उन्मूलन ऐन", (2016,), True),
    ("ने.बै[ंँ]?.लि.(?:को\\s*)?कर्मचारी\\s*नियमावली", "नेपाल बैंक लिमिटेड कर्मचारी नियमावली", (2031, 2048), True),
    ("ने.वि.प्रा.ऐन", "नेपाल विद्युत् प्राधिकरण ऐन", (2041,), False),
    ("शा.ने.वा.नि.ऐन", "शाही नेपाल वायु सेवा निगम ऐन", (2019,), False),
    ("कृ.वि.बैंक.ऐन", "कृषि विकास बैंक ऐन", (2024,), False),
]
_SHORT_RX = [(re.compile(r"(?<![ऀ-ॣॱ-ॿ.])" + rx.replace(".", r"(?:\s*[.।]\s*|\s+)", ) +
                         r"(?![ऀ-ॣॱ-ॿ])(?!(?:\s*[.।])\s*(?:ऐन|नि\s*[.।]))"
                         r"|(?<![ऀ-ॣॱ-ॿ.])" + rx.replace(".", r"(?:\s*[.।]\s*|\s+)") +
                         r"(?=(?:को|का|मा|ले|बमोजिम|अनुसार)(?![ऀ-ॣॱ-ॿ]))"), name, years, need)
             for rx, name, years, need in SHORT]
# the letters a SHORT name starts with: only places where one stands before a stop are tried (30 patterns over the
# whole text took seven times as long as everything else here)
_SHORT_FIRST = {"नि", "भू", "भु", "भ्र", "न्या", "प्र", "अ", "स", "जि", "पु", "न", "गा", "सा", "शा", "गु", "आ", "वि", "ने", "कृ"}
_SHORT_HEAD = re.compile(r"(?:(न्याय\s+)|(?<![ऀ-ॣॱ-ॿ]))([ऀ-ॣॱ-ॿ]{1,5})\s*$")


def _short_starts(text):
    out = []
    for m in re.finditer("[.।]", text):
        a = max(0, m.start() - 14)
        h = _SHORT_HEAD.search(text[a:m.start()])
        if h and h.group(2) in _SHORT_FIRST:
            out.append(a + h.start())
            if h.group(1):
                out.append(a + h.start(2))
    return out


_ABBR_Q = re.compile(r"(?<![ऀ-ॣॱ-ॿ.])(%s)\s*[.।]?\s*(?=विनियमावली|नियमावली|संहिता|ऐन)" % "|".join(
    re.escape(k).replace(r"\.", r"\s*[.।]\s*") for k in sorted(ABBR, key=len, reverse=True)))


def write_out(q):
    """A typed search with the laws written short in it written out: "नि.से.नि. नियम 7.1" -> "निजामती सेवा नियमावली
    नियम 7.1", "भ्र.नि.ऐन दफा 17" -> "भ्रष्टाचार निवारण ऐन दफा 17" (2026-12-17)."""
    for rx, name, years, need in _SHORT_RX:
        for m in reversed(list(rx.finditer(q))):
            rest = re.sub(r"^\s*[.।]?\s*,?\s*", "", q[m.end():])
            y = re.match(r"(?:को\s*)?([०-९0-9]{3,4})(?![०-९0-9])", rest)
            yr = int(y.group(1)) if y else None
            if yr is not None and yr < 100:
                yr += 2000
            # letters that also mean something else (प्र.नि.) need one of the law's years or a section after them
            if need and yr not in years and not re.match(r"(?:को\s*)?(?:दफा|नियम)\s*[०-९0-9]", rest):
                continue
            q = (q[:m.start()] + name + " " + rest).strip()
    return _ABBR_Q.sub(lambda m: ABBR[re.sub(r"\s", "", m.group(1)).replace("।", ".")] + " ", q)


# "X (दोस्रो संशोधन) ऐन, 2064" is an act of its own; "X (संशोधन सहित) ऐन" is X itself as amended
AMENDED = ("विनियमावली", "नियमावली", "ऐन", "अध्यादेश")
_AMEND_RX = re.compile(r"\s*\(?\s*(?<![ऀ-ॣॱ-ॿ])(?:(%s)\s*)?संशोधन\s*(सहित(?:को)?|समेत(?:को)?)?\s*\)?\s*$" % officerules.ORD)
_BILL_RX = re.compile(r"\s*\)?\s*,?\s*(?:(?:19|20)\d{2})?\s*को\s*विधेयक")


def amends(name):
    """"निजामती सेवा ऐन" for "निजामती सेवा (दोस्रो संशोधन) ऐन, 2064"; None for a law that is no amendment."""
    m = re.match(r"^(.*?)\s*\([^()]*संशोधन\)\s*(%s)(?:,\s*\d{4})?$" % "|".join(AMENDED), name or "")
    return m.group(1) + " " + m.group(2) if m else None


def principal(name, names):
    """The law an amendment act amends, as named in this judgement; None when it isn't, or in more than one version."""
    k = canon(amends(name))
    got = {n for n in names if canon(split_year(n)[0]) == k}
    return got.pop() if len(got) == 1 else None


# what may stand between a law and the amendment of it
_OF_IT_RX = re.compile(r"^\s*(?:(?:मा|को|लाई|का)(?![ऀ-ॣॱ-ॿ]))?(?:\s*(?:भएको|भई|संशोधन|गर्न|गर्ने|गरी|आएको|बनेको|मिति|[\d।./]+))*[\s(]*$")

EDGE = "\"'“”‘’()[]{}।.,;:-–—§·*"
CONST_RX = re.compile(r"संविधान(?!\s*सभा)|शासन\s*विधान")
NO_DHARA_RX = re.compile(r"(?:नियमावली|विनियम|अध्यादेश|निर्देशिका|कार्यविधि|आदेश)\s*(?:,\s*\d{4})?$")
YEAR_KEY_RX = re.compile(r"^(.*?),\s*(\d{4})$")
# words that end a law's name when read backwards ("… भनी प्रमाण ऐन": the law is प्रमाण ऐन)
NOT_NAME = {"वा", "उक्त", "सोही", "ऐ.", "ऐ", "साबिकको", "साविकको", "तत्कालीन", "तत्कालिन", "प्रचलित", "सम्बन्धित",
            "यो", "यस", "यसै", "उल्लिखित", "माथि", "देहायको", "सो", "मा", "को", "ले", "बमोजिम", "अनुसार", "भनी",
            "भन्ने", "पनि", "समेत", "नै", "हो", "छ", "र", "तथा", "एवम्", "एवं", "साथै", "मूल", "नयाँ", "पुरानो"}


def split_year(name):
    m = YEAR_KEY_RX.match(name)
    return (m.group(1).strip(" ,"), int(m.group(2))) if m else (name.strip(" ,"), None)


_DEV_COMMITTEE = canon("विकास समिति ऐन")
_SOME_LAWS = canon("केही नेपाल ऐन")


class LawFinder:
    def __init__(self, known):
        """known: {law name (with ", YYYY" when dated): number of judgements naming it}."""
        spell = defaultdict(Counter)   # canon(base) -> spellings of the base
        self.years = defaultdict(set)  # canon(base) -> dated versions a missing year may be read as
        ycount = defaultdict(Counter)
        bare = Counter()               # judgements listing the law with no year at all
        from .extract import SEED_ACTS
        # constitutions are found too (so a धारा goes to the nearest law), but never given a guessed year:
        # nkp/constitution.py decides which constitution a bare name means
        consts = {act_key(a): 1 for a in SEED_ACTS if CONST_RX.search(a)}
        for name, n in list(known.items()) + list(consts.items()):
            base, y = split_year(act_key(name))
            if not base:
                continue
            k = canon(base)
            spell[k][base] += n
            if y and not CONST_RX.search(base):
                ycount[k][y] += n
            elif not y:
                bare[k] += n
        # a year seen only a few times next to a much commoner one is usually a slip ("न्याय प्रशासन ऐन, 2031"):
        # it is kept when written, but never picked for a judgement that gives no year
        for k, c in ycount.items():
            total = sum(c.values())
            if bare[k] >= total / 2:   # usually named without a year ("मुलुकी ऐन"): keep it that way
                continue
            self.years[k] = {y for y, n in c.items() if n >= max(3, 0.05 * total)} or {c.most_common(1)[0][0]}
        self.base = {k: c.most_common(1)[0][0] for k, c in spell.items()}
        # the laws of SHORT: their names may not be on the list, and all their versions count
        self.same = {canon(a): canon(b) for a, b in SAME.items() if canon(b) in self.base}
        for a, b in self.same.items():
            self.base.setdefault(a, self.base[b])
        for k, b in self.base.items():
            if re.match(r"आर्थिक\s+(?:ऐन|अध्यादेश)$", b):      # one every year: which one can't be told
                self.years[k] = set()
        # one name for each law (nkp/lawnames.py): every other way of writing it is read as that name
        had = set(self.base)
        for h in lawnames.HEADS:
            self.base[canon(h)] = h
        for a, h in lawnames.SAME.items():
            if canon(h) not in had:
                self.years[canon(h)] |= self.years.get(canon(a), set())
            self.same[canon(a)] = canon(h)
            self.base.setdefault(canon(a), h)
        for a, b in list(self.same.items()):
            self.same[a] = self.same.get(b, b)
        self.generic = {k for k, b in self.base.items() if "नियम" in b and officerules.generic(b)}
        for k in self.generic:
            self.years[k] = set()
        self.short = {canon(name): name for _, name, _, _ in _SHORT_RX}
        for _, name, years, _ in _SHORT_RX:
            self.years[canon(name)] |= set(years)
        self.maxw = max((len(b.split()) for b in self.base.values()), default=1)

    def mentions(self, text):
        """[(start, end, canon key, year written or None)] for every known law named in the text, in order."""
        out, bare = [], []
        for m in END_RX.finditer(text):
            s = max(0, m.end() - 160)
            raw = []        # (word, its start in text)
            for wm in re.finditer(r"\S+", text[s:m.end()]):
                w, ws = wm.group(0), s + wm.start()
                # "भ्र. नि. ऐन": a spaced abbreviation is read as one word
                if raw and _ABBR_PART.match(raw[-1][0]) and re.match(r"^[ऀ-ॿ]{1,4}[.।]", w):
                    raw[-1] = (raw[-1][0] + w, raw[-1][1])
                    continue
                raw.append((w, ws))
            am = _AMEND_RX.search(text[s:m.start()]) if m.group(0) in AMENDED else None
            if am:          # "निजामती सेवा (दोस्रो संशोधन) ऐन": the law is read without the bracket
                raw = [(w, ws) for w, ws in raw if ws < s + am.start()] + [(m.group(0), m.start())]
            words, offs = [], []
            for w, ws in raw:
                st = w.strip(EDGE)
                lead = len(w) - len(w.lstrip(EDGE))
                if st:      # "भ्र.नि. ऐन", "छ.भ्र.नि.ऐन": the abbreviated name written out (ABBR)
                    body = w[lead:].rstrip(EDGE.replace(".", ""))
                    ex, o = expand_abbr(body)
                    if ex != body:
                        st, lead = ex, lead + o
                words.append(st)
                offs.append((ws, lead))
            hit = None
            for i in range(max(0, len(words) - self.maxw - 1), len(words)):
                if not words[i] or words[i] in NOT_NAME:
                    continue
                name = " ".join(w for w in words[i:] if w)
                k = canon(name + ("ावली" if m.group(0) == "नियम" else ""))
                if k not in self.base and m.group(0) == "विनियम":
                    k = canon(name + "ावली")
                if k in self.base:
                    k = self.same.get(k, k)
                    hit = (i, k)
                    break
            amended = bool(am) and not am.group(2)
            if am and _BILL_RX.match(text, m.end()):
                continue            # "(छैठौं संशोधन) ऐन, 2068 को विधेयक": never became a law
            if not hit and amended:         # only "दोस्रो संशोधन ऐन, 2064": which law's, below
                bare.append((s + am.start() + len(am.group(0)) - len(am.group(0).lstrip()), m))
                continue
            if not hit:
                continue
            i, k = hit
            ws, lead = offs[i]
            start = ws
            for _ in range(lead):        # skip `lead` characters of the word, not counting spaces in it
                start += 1
                while start < m.end() and text[start] == " ":
                    start += 1
            ym = YEAR_AFTER_RX.match(text[m.end():m.end() + 14])
            end = m.end() + (ym.end() if ym else 0)
            yr = int(ym.group(1)) if ym else None
            if yr is not None and yr < 100:
                yr += 2000
            if k == _DEV_COMMITTEE and yr not in (None, 2013):
                continue        # "नगर विकास समिति ऐन, 2045": another law, of which only the end is known
            if amended:
                k = self._amendment(k, am.group(1), m.group(0))
            out.append((start if start >= 0 else m.start(), end, k, yr))
        for st, m in bare:
            hit = self._whose(text, st, m, out)
            if hit:
                out = [x for x in out if not (x[0] < hit[1] and x[1] > st)] + [hit]
        # every office's own staff and money rules, by their office (nkp/officerules.py)
        for s, e, t, y, sure in officerules.find(text):
            over = [x for x in out if x[0] < e and x[1] > s]
            if not sure and any(x[0] < s for x in over):
                continue        # "निजामती सेवा नियमावली, 2050"
            self.base[canon(t)] = t
            out = [x for x in out if x not in over] + [(s, e, canon(t), y)]
        # treaties (nkp/treaty.py) are read by their own list, whatever the judgement calls them (2026-12-17)
        named = treaty.find(text)
        if named:
            out = [x for x in out if not any(x[0] < e and x[1] > s for s, e, _ in named)]
            for s, e, t in named:
                base, y = split_year(t.name)
                self.base[canon(base)] = base
                out.append((s, e, canon(base), y))
        return sorted(out + self._short(text, out))

    def _amendment(self, k, ordinal, end):
        """The key of "X (दोस्रो संशोधन) ऐन", from X ऐन's."""
        base = re.sub(r"\s*(?:%s)$" % "|".join(AMENDED), "", lawnames.right(self.base[k]))
        base = re.sub(r"\s*\([^()]*संशोधन\)$", "", base)
        n = officerules.amendment((ordinal or "") + " संशोधन")
        name = "%s (%s) %s" % (base, (n + " संशोधन").strip(), end)
        self.base[canon(name)] = name
        return canon(name)

    def _whose(self, text, st, m, out):
        """"दोस्रो संशोधन ऐन, 2064" with no law's name: the only amendment of that number and year written in full in the
        judgement, or the law named right before it ("निजामती सेवा ऐन, 2049 मा भएको (दोस्रो संशोधन) ऐन, 2064")."""
        ym = YEAR_AFTER_RX.match(text[m.end():m.end() + 14])
        if not ym:
            return None
        end, yr = m.end() + ym.end(), int(ym.group(1))
        yr += 2000 if yr < 100 else 0
        n = officerules.amendment(text[st:m.start()])
        full = {k for _, _, k, y in out if y == yr and officerules.amendment(self.base[k]) == n and self.base[k].endswith(m.group(0))}
        if len(full) == 1:
            return (st, end, full.pop(), yr)
        prev = max((x for x in out if x[1] <= st and st - x[1] <= 60), key=lambda x: x[1], default=None)
        if prev and officerules.amendment(self.base[prev[2]]) is None and self.base[prev[2]].endswith(m.group(0)) \
                and _OF_IT_RX.match(text[prev[1]:st]) and (prev[3] or 0) <= yr:
            return (st, end, self._amendment(prev[2], (n or ""), m.group(0)), yr)
        return None

    def _short(self, text, found):
        """The laws written short as a whole (SHORT), where nothing else was read."""
        out = []
        starts = _short_starts(text)
        for rx, name, years, need in _SHORT_RX:
            for m in filter(None, (rx.match(text, p) for p in starts)):
                if "\n" in m.group(0) or any(s < m.end() and e > m.start() for s, e, _, _ in found + out):
                    continue
                stop = re.match(r"\s*[.।](?!\d)", text[m.end():m.end() + 4])
                end = m.end() + (stop.end() if stop else 0)
                ym = YEAR_AFTER_RX.match(re.sub(r"^[.।]", " ", text[end:end + 14]))
                yr = int(ym.group(1)) if ym else None
                if yr is not None and yr < 100:
                    yr += 2000
                if (yr is None and need) or (yr is not None and yr not in years):
                    continue
                out.append((m.start(), end + (ym.end() if ym else 0), canon(name), yr))
        return out

    def dated(self, y):
        """{"X ऐन, 2049": canon key} of the known laws with a version of year y."""
        if not hasattr(self, "_dated"):
            self._dated = defaultdict(dict)
            for k, ys in self.years.items():
                for v in ys:
                    n = lawnames.right("%s, %d" % (self.base[k], v)) if k in self.base else None
                    if n and not CONST_RX.search(n):
                        self._dated[v][n] = _bare(n)
        return self._dated.get(y, {})

    def like(self, k, kind):
        """[(name, key)] of the known laws a misspelt key may be: same beginning, about the same length."""
        if not hasattr(self, "_like"):
            self._like = defaultdict(set)
            for b in set(self.base.values()):
                if not CONST_RX.search(b) and not officerules.generic(b):
                    kb = _bare(b)
                    self._like[(kb[:2], _kind_end(b))].add((b, kb))
        return [x for x in self._like.get((k[:2], kind), ()) if abs(len(x[1]) - len(k)) <= 1]

    def scan(self, text, decided_year=None):
        return Scan(self, text, decided_year)


def _bare(name):
    """Canon key of a law's name without its last word and year: "निजामती सेवा ऐन, 2049" -> "निजामती सेवा"."""
    return canon(re.sub(r"\s*(?:ऐन|(?:वि)?नियमावली)$", "", split_year(name)[0]))


def _kind_end(name):
    return re.search(r"(?:ऐन|(?:वि)?नियमावली|\S+)$", split_year(name)[0]).group()


# "राष्ट्र बैंकले ऐन बमोजिम", "प्रहरी ऐन, नियमावली", "अन्तःशुल्क यो ऐन": no name ends so
_NOT_LAST = re.compile(r"(?:[^ऀ-ॿ]|[ऀ-ॿ])(?:ले|लाई|मा|बाट|को|का|ऐन|नियमावली)$|^(?:यो|र|तथा|वा|सो|ऐ)$")
# a law-like name nothing was read at
_UNREAD_RX = re.compile(r"(?P<kind>(?<![ऀ-ॿ])(?:ऐन|(?:वि)?नियमावली)|(?<=धी)ऐन)(?:\s*,?\s*\(?(?P<y>(?:19|20)\d{2}|0\d{2})(?![\d।.]))?")
_LEAD_END = re.compile(r"(?:ले|लाई|बाट|मा|को|का|की|अनुसार|उपर|गरी|भनी|भई|देखि|एको|एका)$")


class Scan:
    """One judgement's law mentions, each resolved to a law name (with its version year where known)."""

    def __init__(self, finder, text, decided_year):
        self.f = finder
        self.notes = {}                 # resolved name -> {"wrote": base as known, "why": …}
        raw = finder.mentions(text)
        there = {k for _, _, k, _ in raw}
        cut = {}
        for p, (a, ys) in CUT.items():
            k = canon(p)
            if k in there and (canon(a) in there or p in CUT_ALWAYS):
                bare = (p in CUT_BARE or p in CUT_ALWAYS or p == "भ्रष्टाचार निवारण ऐन" and (decided_year or 2100) <= 2020) and not any(k2 == k and y and y not in ys for _, _, k2, y in raw)
                cut[k] = (canon(a), ys | {None} if bare else ys)
        if cut:
            raw = [(s, e, cut[k][0] if k in cut and y in cut[k][1] else k, y) for s, e, k, y in raw]
        written = defaultdict(list)     # canon key -> [(pos, year)]
        for st, en, k, y in raw:
            if y:
                written[k].append((st, y))
        self.items = []                 # (start, end, name)
        offices = bool(finder.generic & {k for _, _, k, y in raw if not y}) and any(y and officerules.kept(finder.base.get(k, "")) for _, _, k, y in raw)
        for st, en, k, y in raw:
            if k == _SOME_LAWS and not y or offices and k in finder.generic and not y and not written.get(k):
                continue        # "केही नेपाल ऐन(लाई संशोधन गर्ने ऐन)" is no law; "कर्मचारी नियमावली" of which office can't be told
            base = finder.base.get(k) or finder.short[k]
            if y:
                name = "%s, %d" % (base, y)
            elif CONST_RX.search(base):
                name = base             # nkp/constitution.py works out which one
            elif written.get(k):
                before = [yy for p, yy in written[k] if p <= st]
                name = "%s, %d" % (base, before[-1] if before else written[k][0][1])
            elif finder.years.get(k) and decided_year and any(v <= decided_year for v in finder.years[k]):
                vs = sorted(finder.years[k])
                pick = max(v for v in vs if v <= decided_year)
                name = "%s, %d" % (base, pick)
                self.notes.setdefault(name, {"wrote": base, "versions": vs,
                                             "why": "the version in force on the decision date (%d)" % decided_year})
            else:
                name = base
            good = lawnames.right(name)
            if good != name and name in self.notes:
                self.notes.setdefault(good, self.notes.pop(name))
            self.items.append((st, en, good))
        self._whole()
        self.misspelt = []
        self._misspelt(text, True)      # first the names with a year, then the ones without, read as those
        self._misspelt(text, False)

    def _misspelt(self, text, dated):
        """A law whose name the judgement misspells ("निजामी सेवा ऐन, 2049", "भ्रष्टाचर निवारण ऐन, 2017"): one or two letters
        away from exactly one law it names itself, or with its year from one known law of that year. Also the bare end of a
        name with its year ("निर्णयानुसार निगम ऐन, 2019"), when one law named in the judgement ends so (2026-12-18)."""
        from .tags import _edit
        taken = [(s, e) for s, e, _ in self.items]
        own = {n: (canon(split_year(n)[0]), split_year(n)[1]) for n in self.laws() if not amends(n) and n not in treaty.BY_NAME}
        new, i = [], 0
        for m in _UNREAD_RX.finditer(text):
            while i < len(taken) and taken[i][1] <= m.start("kind"):
                i += 1
            if bool(m.group("y")) != dated or any(s < m.end("kind") and e > m.start("kind") for s, e in taken[i:i + 2]):
                continue
            lead = text[max(0, m.start() - 110):m.start()]
            lead = re.split(r"[\n।;§:/,]", lead)[-1]
            words = list(re.finditer(r"\S+", lead))[-9:]
            if not words or "संशोधन" in lead[-40:] or _NOT_LAST.search(words[-1].group()) or _SOME_LAWS == canon(" ".join(w.group() for w in words[-2:]) + " ऐन"):
                continue
            y = int(m.group("y")) if m.group("y") else None
            y = y + 2000 if y and y < 100 else y
            near = {n: _bare(n) for n, (k, yy) in own.items() if not y or not yy or y == yy}
            hit = None
            for w in words:             # another name of a law, in the year it has in nkp/lawnames.py ("नागरिक ऐन, 2012")
                if w.group() in ("र", "तथा", "वा"):
                    continue
                p = re.sub(r"\s+", " ", lead[w.start():]).strip() + " " + m.group("kind")
                p = "%s, %d" % (p, y) if y else p
                n = lawnames.right(p)
                if y and n != p and not officerules.title_of(p) and split_year(n)[0] in lawnames.HEADS:
                    hit = (w.start(), n)
                elif not y:
                    n = [x for x, (_, yy) in own.items() if yy and lawnames.right("%s, %d" % (p, yy)) == x]
                    hit = (w.start(), n[0]) if len(n) == 1 else None
                if hit:                 # "यी निवेदकहरूलाई दुग्ध विकास संस्थान …": from its own first word
                    for w2 in words:
                        q = re.sub(r"\s+", " ", lead[w2.start():]).strip() + " " + m.group("kind")
                        yy = y or split_year(hit[1])[1]
                        if w2.start() > hit[0] and w2.group() not in ("र", "तथा", "वा") and lawnames.right("%s, %d" % (q, yy)) == hit[1]:
                            hit = (w2.start(), hit[1])
                    break
            for laws in () if hit else (near, self.f.dated(y) if y else {}):
                for w in words:
                    k = canon(lead[w.start():].strip())      # the name without "ऐन": "आयोग नियमावली" isn't "आयकर नियमावली"
                    if len(k) < 5:
                        break
                    got = {n for n, kn in laws.items() if abs(len(kn) - len(k)) <= 2 and len(kn) >= 5 and kn[0] == k[0] and _kind_end(n) == m.group("kind")and _edit(k, kn, 2) <= (2 if len(k) >= 9 and "गरी" not in w.group() else 1)}
                    if len(got) == 1:
                        hit = (w.start(), got.pop())
                        break
                if hit:
                    break
            if not hit and y:           # a known law, in a year it isn't known with ("छापखाना तथा प्रकाशन सम्बन्धी ऐन, 2039")
                for w in words:
                    k = canon(lead[w.start():].strip())
                    if len(k) < 9:
                        break
                    got = {b for b, kb in self.f.like(k, m.group("kind")) if _edit(k, kb, 1) <= 1}
                    if len(got) == 1:
                        hit = (w.start(), lawnames.right("%s, %d" % (got.pop(), y)))
                        break
            if not hit:
                for j in range(max(0, len(words) - 4), len(words)):
                    if words[j].group() in (TAIL_FIRST | TAIL_WORDS if y else {"निगम", "संस्थान", "प्राधिकरण"}) and (not j or words[j - 1].group() in NOT_NAME | JUNK_FIRST | {"कुरा"} or _LEAD_END.search(words[j - 1].group())):
                        k = canon(lead[words[j].start():] + m.group("kind"))
                        got = {n for n, (kn, yy) in own.items() if (yy == y or not y) and kn != k and kn.endswith(k)}
                        if len(got) == 1:
                            hit = (words[j].start(), got.pop())
                        break
            if hit:
                new.append((m.start() - len(lead) + hit[0], m.end(), hit[1]))
        if new:
            self.items = sorted(self.items + new)
            self.misspelt += new

    def _whole(self):
        """"सेवा शर्त नियमावली, 2050", "नियन्त्रण ऐन, 2073": only the end of a name; read as the one law of that year ending so
        that the same judgement writes in full."""
        names = {n: (canon(split_year(n)[0]), split_year(n)[1]) for _, _, n in self.items}
        full = {}
        for n, (k, y) in names.items():
            if y and n.split()[0] in TAIL_FIRST | TAIL_WORDS:
                longer = [x for x, (k2, y2) in names.items() if y2 == y and k2 != k and k2.endswith(k)]
                if len(longer) == 1:
                    full[n] = longer[0]
        if full:
            self.items = [(s, e, full.get(n, n)) for s, e, n in self.items]
            self.notes = {n: v for n, v in self.notes.items() if n not in full}

    def named(self, name):
        """True when the judgement writes this law with its year somewhere (so it is not an inference)."""
        return name not in self.notes

    def nearest(self, pos, reach=140, kind=None):
        """The law named closest before position pos (its name ending within `reach` characters). A धारा is never in a
        नियमावली: with one in between it goes to the constitution named before it, or to nothing ("संविधानको धारा 124
        सँग नि.से.नि., 2021 बाझिएको र धारा 131", नि.नं. 4811)."""
        best = None
        for st, en, name in self.items:
            if name in treaty.BY_NAME and kind != "धारा":
                continue                # a treaty has no दफा or नियम: the law named before it
            if amends(name) and pos - en > 12:
                name = principal(name, self.laws())     # "दफा 18" later on is of the law itself, not of the act amending it
                if not name:
                    continue
            if en <= pos and pos - en <= reach:
                if kind == "धारा" and NO_DHARA_RX.search(name):
                    best = best if best and CONST_RX.search(best) else None
                else:
                    best = name
            elif st > pos:
                break
        return best

    def laws(self):
        return list(dict.fromkeys(n for _, _, n in self.items))


_whole = None


def whole_name(name):
    """True for a name kept exactly as it is listed: the one name of a law (nkp/lawnames.py), an office's own rules, an
    amendment act, or one of FULL_NAMES. nkp/tags.act_map never shortens it or joins it to another."""
    global _whole
    base = split_year(name)[0]
    if _whole is None:
        _whole = set(lawnames.HEADS) | set(officerules.titles().values()) | {split_year(act_key(a))[0] for a in FULL_NAMES}
    if base in _whole:
        return True
    m = re.match(r"^(.*?) \(([^()]*संशोधन)\) (%s)$" % "|".join(AMENDED), base)
    return bool(m) and canon(m.group(1) + " " + m.group(3)) in load().base


_finder = None


def load():
    global _finder
    if _finder is None:
        try:
            with open(KNOWN_PATH, encoding="utf-8") as f:
                known = json.load(f)
        except OSError:
            from .extract import SEED_ACTS
            known = {a: 1 for a in SEED_ACTS}
        for a in FULL_NAMES:
            known.setdefault(act_key(a), 1)
        _finder = LawFinder(known)
    return _finder


# ------------------------------------------------------------------ building known_laws.json
SAWAL_RX = re.compile(r"((?:[ऀ-ॿ.]+\s){0,3}[ऀ-ॿ.]*(?:को|का)\s*सवाल)(?=को|मा|ले|बमोजिम|\s|,|।)")
GENERIC_RX = re.compile(r"(?:ऐन|संहिता|नियमावली|" + _OTHER_END + r")\s*,\s*\(?((?:19|20)\d{2})(?!\d)")


TRIM_STOP = None


def _trim(words):
    """The law's own name at the end of a run of words ("… भनी नेपाल कानून व्याख्या सम्बन्धी ऐन")."""
    global TRIM_STOP
    from .extract import STOP_LEAD, STOP_SUFFIX
    if TRIM_STOP is None:   # "कानून" and "र"/"तथा" are often inside a name ("नेपाल कानून व्याख्या…", "सवारी तथा यातायात…")
        TRIM_STOP = (set(STOP_LEAD) | NOT_NAME | JUNK_FIRST) - {"कानून", "कानुन", "र", "तथा", "एवम्", "एवं"}
    keep = []
    for w in reversed(words):
        w = w.strip(EDGE)
        if keep and (not w or w in TRIM_STOP or w.endswith(STOP_SUFFIX)):
            break
        if w:
            keep.insert(0, w)
    while keep and (keep[0] in ("र", "तथा", "एवम्", "एवं") or keep[0].count(")") > keep[0].count("(")):
        keep.pop(0)
    return keep


# words from the sentence around a law that old pages glue onto its name ("फैसला वन ऐन", "साबिक श्रम ऐन")
JUNK_FIRST = {"फैसला", "फैसलाउपर", "फैसलामा", "निर्णय", "निर्णयउपर", "आदेश", "साबिक", "साविक", "तत्कालीन", "तत्कालिन",
              "प्रचलित", "हालको", "बहाल", "मुद्दामा", "संशोधित", "संशोधन", "संशोधनसहित", "उक्त", "सोही", "यस", "सो", "बमोजिम", "अनुसार", "भनी", "र", "तथा"}


def good_name(name):
    base, y = split_year(name)
    w = base.split()
    return (2 <= len(w) <= 12 and len(w[0]) >= 2 and not re.match(r"^[क-ह]्[क-ह]$", w[0]) and w[0] not in JUNK_FIRST
            and not re.search(r"[§;:.]|\d|महल", base) and base.count("(") == base.count(")")
            and not re.search(r"(?:ले|लाई|बाट|मा|गरी|भनी)$", w[0]))


# older laws the automatic lists miss (checked in the judgements' text)
OLD_LAWS = ["कमिश्नर मैजिष्ट्रेटको सवाल", "प्रधान न्यायालय ऐन, 2008",
            # 2026-12-12: cut down to "शिक्षा नियमावली, 2077" before (नि.नं. 10715, 10756, 10761, 11284)
            "नेपाल कानून व्यवसायी परिषद् (कानून शिक्षा) नियमावली, 2077", "कानून व्यवसायी परिषद् (कानून शिक्षा) नियमावली, 2077",
            "राष्ट्रिय चिकित्सा शिक्षा नियमावली, 2077"]
# names the automatic reading cuts short, because a word inside them ends like a case ending ("जिउ मास्ने बेच्ने कार्य",
# "मानव अधिकारको …"): each looked up in the judgements by script (2026-12-17)
CUT_NAMES = [             # … and read as another law, or as the end of a name, until 2026-12-18 ("वित्त कम्पनी ऐन" as "कम्पनी ऐन")
    "वित्त कम्पनी ऐन, 2042",
    "उच्च माध्यमिक शिक्षा ऐन, 2046",
    "उच्च माध्यमिक शिक्षा नियमावली, 2053",
    "राष्ट्रिय चिकित्सा शिक्षा ऐन, 2075",
    "राष्ट्रिय वाणिज्य बैंक ऐन, 2021",
    "राष्ट्रिय वाणिज्य बैंक ऐन, 2031",
    "बैंक तथा वित्तीय संस्थाको ऋण असूली ऐन, 2058",
    "बैंक तथा वित्तीय संस्थाको ऋण असूली नियमावली, 2059",
    "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी ऐन, 2063",
    "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी नियमावली, 2064",
    "झोरा क्षेत्रको जग्गा सम्बन्धी ऐन, 2028",
    "भूकम्पबाट प्रभावित संरचनाको पुनर्निर्माणसम्बन्धी ऐन, 2072",
    "विशेष समूहका कर्मचारीहरूको प्रशासन र व्यवस्थापन नियमावली, 2065",
    "लैङ्गिक समानता कायम गर्न तथा लैङ्गिक हिंसा अन्त्य गर्न केही नेपाल ऐनलाई संशोधन गर्ने ऐन, 2072",
    "मुलुकी संहितासम्बन्धी केही नेपाल ऐनलाई संशोधन गर्ने ऐन, 2075",
    "विशेष प्रकृतिका मुद्दाहरूको कारबाहीमा पक्षहरूको गोपनीयता कायम राख्नेसम्बन्धी कार्यविधि निर्देशिका, 2064"]
FULL_NAMES = CUT_NAMES + lawnames.WHOLE + ["सशस्त्र प्रहरी ऐन, 2058", "सशस्त्र प्रहरी नियमावली, 2060", "सशस्त्र प्रहरी नियमावली, 2072",     # not the प्रहरी ऐन, 2012
              "जिउ मास्ने बेच्ने कार्य (नियन्त्रण) ऐन, 2043", "सूचनाको हकसम्बन्धी ऐन, 2064", "गाउँ विकास समिति ऐन, 2048",
              "जिल्ला विकास समिति ऐन, 2048", "विकास समिति ऐन, 2013", "नेपाल खानेपानी संस्थान ऐन, 2046",
              "संविधानसभा सदस्य निर्वाचन ऐन, 2064", "संविधानसभा सदस्य निर्वाचन अध्यादेश, 2070",
              "उच्च अदालत नियमावली, 2073", "गोरखापत्र संस्थान ऐन, 2019", "नेपाल नागरिकता नियमावली, 2063",
              "राजकाज (अपराध र सजाय) ऐन, 2019",
              "नेपाल कारखाना र कारखानामा काम गर्ने मजदुर सम्बन्धी ऐन, 2016",
              "दुर्गमक्षेत्र विकास समितिको कार्य सञ्चालन नियमावली, 2065", "राष्ट्रिय सतर्कता केन्द्र (कार्य सञ्चालन) नियमावली, 2065",
              "बेपत्ता पारिएका व्यक्तिको छानबिन सत्य निरूपण तथा मेलमिलाप आयोग ऐन, 2071",
              "मुद्दाहरूको कारबाहीमा पक्षहरूको गोपनीयता कायम राख्नेसम्बन्धी कार्यविधि निर्देशिका, 2064",
              "सजाय माफी, मुलतबी, परिवर्तन वा कम गर्नेसम्बन्धी कार्यविधि, 2071",
              "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र, 1966",
              "आर्थिक, सामाजिक तथा सांस्कृतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र, 1966",
              "मानव अधिकारको विश्वव्यापी घोषणापत्र, 1948", "बाल अधिकारसम्बन्धी महासन्धि, 1989",
              "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि, 1979",
              "सबै प्रकारका जातीय भेदभाव उन्मूलन गर्ने सम्बन्धी अन्तर्राष्ट्रिय महासन्धि, 1965"]
# other ways of writing the same one: read as the name on the right
SAME = {
    "मानव अधिकारसम्बन्धी विश्वव्यापी घोषणापत्र": "मानव अधिकारको विश्वव्यापी घोषणापत्र",
    "विश्वव्यापी घोषणापत्र": "मानव अधिकारको विश्वव्यापी घोषणापत्र",
    "नागरिक तथा राजनैतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र": "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र",
    "नागरिक र राजनैतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र": "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र",
    "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय महासन्धि": "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र",
    "नागरिक तथा राजनीतिक अधिकारसम्बन्धी महासन्धि": "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र",
    "आर्थिक सामाजिक र सांस्कृतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र": "आर्थिक, सामाजिक तथा सांस्कृतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र",
    "बाल अधिकार महासन्धि": "बाल अधिकारसम्बन्धी महासन्धि", "बालबालिकासम्बन्धी महासन्धि": "बाल अधिकारसम्बन्धी महासन्धि",
    "महिला विरुद्ध हुने सबै प्रकारका भेदभावहरू उन्मूलन गर्ने महासन्धि": "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि",
    "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन सम्बन्धी महासन्धि": "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि",
    "महिला विरुद्धका सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि": "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि",
    "महिला विरुद्धका सबै प्रकारका भेदभाव उन्मूलन सम्बन्धी महासन्धि": "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि",
    "सबै किसिमका जातीय भेदभाव उन्मूलन गर्ने सम्बन्धी अन्तर्राष्ट्रिय महासन्धि": "सबै प्रकारका जातीय भेदभाव उन्मूलन गर्ने सम्बन्धी अन्तर्राष्ट्रिय महासन्धि",
    "दुर्गमक्षेत्र विकास समिति कार्य सञ्चालन नियमावली": "दुर्गमक्षेत्र विकास समितिको कार्य सञ्चालन नियमावली",
    "मानव अधिकारको घोषणापत्र": "मानव अधिकारको विश्वव्यापी घोषणापत्र",
    "उच्च माध्यमिक शिक्षा परिषद् ऐन": "उच्च माध्यमिक शिक्षा ऐन", "प्राविधिक प्रहरी नियमावली": "प्रहरी प्राविधिक नियमावली",
    "मुलुकी देवानी कार्यविधि संहिता ऐन": "मुलुकी देवानी कार्यविधि संहिता",
    "चिकित्सा शिक्षा ऐन": "राष्ट्रिय चिकित्सा शिक्षा ऐन", "चिकित्सा शिक्षा नियमावली": "राष्ट्रिय चिकित्सा शिक्षा नियमावली",
    "वित्तीय संस्थाको ऋण असूली ऐन": "बैंक तथा वित्तीय संस्थाको ऋण असूली ऐन",
    "बैंक तथा वित्तीय संस्थाको ऋण असूली सम्बन्धी ऐन": "बैंक तथा वित्तीय संस्थाको ऋण असूली ऐन",
    "बैंक तथा वित्तीय संस्थाको ऋण असूली सम्बन्धी नियमावली": "बैंक तथा वित्तीय संस्थाको ऋण असूली नियमावली",
    "पूर्वाधारको संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी ऐन": "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी ऐन",
    "पूर्वाधारको संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी नियमावली": "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी नियमावली",
    "पूर्वाधार संरचनाको निर्माण तथा सञ्चलनमा निजी लगानीसम्बन्धी ऐन": "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी ऐन",
    "विशेष प्रकृतिका मुद्दाहरूको कारबाहीमा पक्षको गोपनीयता कायम राख्नेसम्बन्धी कार्यविधि निर्देशिका": "विशेष प्रकृतिका मुद्दाहरूको कारबाहीमा पक्षहरूको गोपनीयता कायम राख्नेसम्बन्धी कार्यविधि निर्देशिका",
    "सशस्त्र प्रहरी बल ऐन": "सशस्त्र प्रहरी ऐन", "सशस्त्र प्रहरी बल नियमावली": "सशस्त्र प्रहरी नियमावली",
    "सशस्त्र प्रहरीसम्बन्धी नियमावली": "सशस्त्र प्रहरी नियमावली",
    "करार सम्बन्धी ऐन": "करार ऐन", "नाप जाँच ऐन": "जग्गा नाप जाँच ऐन", "नागरिकता नियमावली": "नेपाल नागरिकता नियमावली",
    "व्यक्तिगत घटना दर्ता गर्ने ऐन": "जन्म, मृत्यु तथा अन्य व्यक्तिगत घटना (दर्ता गर्ने) ऐन",
    "मुलुकी अपराध संहिता ऐन": "मुलुकी अपराध संहिता",
    "नेपाल कारखाना तथा कारखानामा काम गर्ने मजदुर सम्बन्धी ऐन": "नेपाल कारखाना र कारखानामा काम गर्ने मजदुर सम्बन्धी ऐन",
}
# "प्रहरी नियमावली, 2060" in a judgement that also writes "सशस्त्र प्रहरी नियमावली": the same one, of which only the year is
# written in full; the प्रहरी ऐन is of 2012 and its नियमावली of 2033, 2049, 2071 (2026-12-18, नि.नं. 9072, 10814)
ARMED = {"प्रहरी ऐन": ("सशस्त्र प्रहरी ऐन", {2058}), "प्रहरी नियमावली": ("सशस्त्र प्रहरी नियमावली", {2060, 2072})}
# the same for the others: the short name, with that year, in a judgement that also writes the law in full
CUT = {"कम्पनी ऐन": ("वित्त कम्पनी ऐन", {2042}), "शिक्षा ऐन": ("उच्च माध्यमिक शिक्षा ऐन", {2046}),
       "ऋण असूली ऐन": ("बैंक तथा वित्तीय संस्थाको ऋण असूली ऐन", {2058}), "ऋण असूली सम्बन्धी ऐन": ("बैंक तथा वित्तीय संस्थाको ऋण असूली ऐन", {2058}),
       "ऋण असूली नियमावली": ("बैंक तथा वित्तीय संस्थाको ऋण असूली नियमावली", {2059}),
       "निजी लगानीसम्बन्धी ऐन": ("पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी ऐन", {2063}),
       "निजी लगानीसम्बन्धी नियमावली": ("पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानीसम्बन्धी नियमावली", {2064}),
       "केही नेपाल ऐनलाई संशोधन गर्ने ऐन": ("लैङ्गिक समानता कायम गर्न तथा लैङ्गिक हिंसा अन्त्य गर्न केही नेपाल ऐनलाई संशोधन गर्ने ऐन", {2072})}
CUT["प्रशासन र व्यवस्थापन नियमावली"] = ("विशेष समूहका कर्मचारीहरूको प्रशासन र व्यवस्थापन नियमावली", {2065})
CUT["भ्रष्टाचार निवारण ऐन"] = ("राष्ट्रसेवकको भ्रष्टाचार निवारण ऐन", {2013})
# no other law goes by these, so the short name counts with no year too
CUT_BARE = {p for p in CUT if p.startswith(("ऋण असूली", "निजी लगानी", "प्रशासन र"))}
# the code of 2074, whether or not the judgement writes "मुलुकी" anywhere; not India's देवानी कार्यविधि संहिता, 1908 (नि.नं. 11057)
CUT_ALWAYS = {"देवानी कार्यविधि संहिता", "देवानी कार्यविधि संहिता ऐन"}
CUT.update({p: ("मुलुकी देवानी कार्यविधि संहिता", {2074}) for p in CUT_ALWAYS})
CUT_ALWAYS.add("ऋण असूली ऐन")   # 2058: the only law of that name
CUT.update(ARMED)
# a name starting with one of these is the tail of a longer one ("… सहित ऐन", "सूचनाको हकसम्बन्धी ऐन"), or every office's
# own rules ("कर्मचारी विनियमावली, 2061"): not put on the list, a section after it stays unlinked
TAIL_FIRST = {"सहित", "हकसम्बन्धी", "राख्नेसम्बन्धी", "कम", "छानबिन", "नीतिगत", "व्यापारसम्बन्धी", "संरक्षणसम्बन्धी",
              "सबै", "सवै", "सबैप्रकारका", "प्रकारका", "सेवाका", "अन्तर्राष्ट्रिय", "आन्तरिक", "कार्य", "कार्यसञ्चालन", "सम्बन्धी", "सम्वन्धी",
              "गर्ने", "उन्मूलन", "गर्नेसम्बन्धी", "भेदभाव", "नर्सिङ", "प्रमाणपत्र", "मापदण्ड", "कर्मचारीहरूको", "पारिश्रमिक",
              "एकीकृत", "बैंकको"}
OFFICE_RULES_RX = re.compile(r"^कर्मचारी.*(?:विनियम|विनियमावली|निर्देशिका)$")


def listed_laws(con):
    """{law: judgements listing it under सम्बद्ध कानून} (reads every page: several minutes)."""
    from . import db
    from .extract import related_acts
    known = Counter()
    for r in con.execute("SELECT html FROM raw WHERE status=200"):
        known.update(set(act_key(a) for a in related_acts(db.unpack(r["html"]))))
    return known


TAIL_WORDS = {"व्यवस्था", "सम्बन्धी", "सम्बन्धि", "सम्वन्धी", "व्याख्या", "ब्याख्या", "सेवा", "कार्य", "नियन्त्रण", "संरक्षण",
              "सजाय", "सजायँ", "निवारण", "सुधार", "आयोग", "विकास", "बजार", "वजार", "शर्त", "सर्त", "प्रशासन", "अधिकार",
              "तथा", "र", "दुरुपयोग", "दुरूपयोग", "अनुसन्धान", "प्रवर्द्धन", "प्रबर्द्धन", "शुद्धीकरण", "हस्तान्तरण", "नाप", "कसुर", "संस्थान",
              "व्यवसायी", "निगम", "परिषद", "परिषद्"}


def prune(known, trusted=None):
    """Drop fragments, glued-on words and abbreviations from a {law: count} list. Names not in `trusted` (the
    सम्बद्ध कानून lists and the seed list) were read from running text: those are dropped when they are only the
    tail of another known name ("सम्वन्धि ऐन", "कार्य नियन्त्रण ऐन")."""
    by_hand = {act_key(x) for x in OLD_LAWS + FULL_NAMES}
    out = {k: n for k, n in known.items() if k in by_hand or (
        good_name(k) and not CONST_RX.search(k) and k.split()[0] not in TAIL_FIRST
        and (k in (trusted or ()) or not OFFICE_RULES_RX.search(split_year(k)[0])))}
    bases = Counter()
    for k, n in out.items():
        bases[canon(split_year(k)[0])] += n
    words = {canon(split_year(k)[0]): split_year(k)[0].split() for k in out}
    longer = defaultdict(int)       # canon of a name's word-suffix -> judgements naming the longer name
    for ck, w in words.items():
        for i in range(1, len(w) - 1):
            longer[canon(" ".join(w[i:]))] += bases[ck]
    from .extract import SEED_ACTS
    seeds = {canon(split_year(act_key(a))[0]) for a in SEED_ACTS}
    for k in list(out):
        w = split_year(k)[0].split()
        ck = canon(" ".join(w))
        if ck in seeds or k in by_hand:
            continue
        # "फैसलाउपर न्याय प्रशासन ऐन", "साबिक मुलुकी ऐन": a much commoner known name with words glued in front
        if any(bases.get(canon(" ".join(w[i:])), 0) > bases[ck] * 2 for i in range(1, len(w) - 1)):
            del out[k]
        # "व्यवस्था ऐन", "व्याख्या सम्बन्धी ऐन": the tail of a longer name, starting with a word no law starts with
        elif longer.get(ck, 0) >= bases[ck] and (w[0] in TAIL_WORDS or w[0].endswith(("सम्बन्धी", "सम्बन्धि"))):
            del out[k]
        # (2026-12-17: only when the longer name is at least as common. One "प्रयोजनार्थ उच्च अदालत नियमावली" used to
        # throw out उच्च अदालत नियमावली itself, and with the same rule पुनरावेदन अदालत नियमावली, cited by 500 judgements)
        elif trusted is not None and k not in trusted and longer.get(ck, 0) >= bases[ck]:
            del out[k]
    return out


def build(con=None, listed=None, min_text=2, min_sawal=2, path=KNOWN_PATH):
    from . import db
    from .extract import SEED_ACTS
    con = con or db.connect()
    known = Counter({act_key(a): 1 for a in SEED_ACTS})
    known.update(listed if listed is not None else listed_laws(con))
    trusted = set(known) | set(OLD_LAWS) | {act_key(x) for x in FULL_NAMES}
    texted, sawal = Counter(), Counter()
    for (ft,) in con.execute("SELECT full_text FROM cases"):
        ft = ft or ""
        seen = set()
        for m in GENERIC_RX.finditer(ft):
            name_end = ft.rfind(",", m.start(), m.end())
            keep = _trim(ft[max(0, m.start() - 120):name_end].split()[-10:])
            if keep:
                seen.add(act_key(" ".join(keep) + ", " + m.group(1)))
        texted.update(seen)
        sawal.update(set(" ".join(_trim(m.group(1).split())) for m in SAWAL_RX.finditer(ft)))
    for k, n in texted.items():
        if n >= min_text:
            known[k] += n
    for k in OLD_LAWS + [act_key(x) for x in FULL_NAMES]:
        known[k] += 1
    for k, n in sawal.items():
        if n >= min_sawal and len(k.split()) >= 2:
            known[k] += n
    out = prune(known, trusted)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(out.items())), f, ensure_ascii=False, indent=0)
    return out


if __name__ == "__main__":
    import sys
    if "--build" in sys.argv:
        print("known laws:", len(build()))
