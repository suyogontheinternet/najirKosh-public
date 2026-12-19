"""International treaties and declarations the judgements cite (2026-12-17, Suyog, नि.नं. 11494).

One treaty goes by many names in the judgements: the civil and political rights covenant is a प्रतिज्ञापत्र, an अनुबन्ध,
an अभिसन्धि or a महासन्धि, "ICCPR", "International Covenant on Civil and Political Rights", or that English name garbled by
nkp.gov.np's font conversion ("ऋयखभलबलत यल ऋष्खष् …"). find() reads them all as one name. The text itself is never
changed: a garbled name is only decoded to recognise it.

article() says which instrument a "धारा" belongs to when it stands right after one ("यातना विरूद्धको महासन्धिको धारा 13"),
also when that instrument is one this list doesn't have: then the धारा belongs to nothing known, and is never handed to
the treaty or constitution named before it.

The names, the number of articles and the sources are data below; the texts are in nkp/statutes/treaties.py.
"""
import functools
import re

DEV = "ऀ-ॣॱ-ॿ"


class T:
    def __init__(self, key, name, en, articles, ne_rx=None, en_rx=None, kind="treaty", mtdsg=None):
        self.key, self.name, self.en, self.articles = key, name, en, articles
        self.kind, self.mtdsg = kind, mtdsg          # mtdsg: its number in the UN Secretary-General's status list
        self.ne = re.compile(_spell(ne_rx)) if ne_rx else None
        self.enrx = re.compile(en_rx) if en_rx else None


_INSTR = "(?:प्रतिज्ञा पत्र|अनुबन्ध|अभिसन्धि|महासन्धि|कन्भेन्सन)"


def _spell(rx):
    """The ways a word is spelled in the judgements, put into a pattern written in one spelling."""
    for a, b in (("सम्बन्धी", "सम्[बव]न्ध[िी]"), ("नागरिक", "नागर[िी]क"), ("सामाजिक", "सा?माजिक"), ("राजनीतिक", "राजन[िीै]तिक"), ("सांस्कृतिक", "सा(?:ं|ँ|न्)?स्कृतिक"),
                 ("अन्तर्राष्ट्रिय", "अन्तर?्?राष्ट्र[िी]य"), ("महासन्धि", "महासन्?ं?ध[िी]"), ("अभिसन्धि", "अभिसन्ध[िी]"),
                 ("अनुबन्ध", "अनु[बव]न्ध"), ("विरूद्ध", "विर[ुू]द्ध"), ("उन्मूलन", "उन्म[ुू]लन"), ("बडापत्र", "[बव]डापत्र"),
                 ("विश्वव्यापी", "[वब]िश्व\\s*[वब]्यापी"), ("सङ्गठन", "स(?:ङ्|ं)गठन"), ("सङ्गठित", "स(?:ङ्|ं)गठित"),
                 ("संघ", "स(?:ं|ङ्)घ"), ("जातीय", "जात[िी]य"), ("सबै", "स[बव]ै")):
        rx = rx.replace(a, b)
    return re.sub(r" ([*+])", r"\\s\1", rx).replace(" ", r"[\s\-–]*")


def _gap(n):
    """Up to n characters inside one name: not past a sentence, or another instrument."""
    return r"(?:(?!महासन्ध|प्रतिज्ञा|अनुबन्ध|अभिसन्धि|घोषणा|संविधान|ऐन)[^।;\n]){0,%d}?" % n


ICCPR = "नागरिक तथा राजनीतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र, 1966"
UDHR = "मानव अधिकारको विश्वव्यापी घोषणापत्र, 1948"

TREATIES = [
    T("udhr", UDHR, "Universal Declaration of Human Rights", 30,
      "मानव अधिकार(?:हरू|हरु)?(?:को|का| सम्बन्धी)? (?:अन्तर्राष्ट्रिय |संयुक्त राष्ट्र संघीय )?(?:विश्वव्यापी )?घोषणा? पत्र"
      "|मानव अधिकार(?:को| सम्बन्धी)? विश्वव्यापी घोषणा(?! पत्र)|विश्वव्यापी (?:मानव अधिकार(?:को| सम्बन्धी)? )?घोषणा? पत्र",
      r"Universal\s+Declaration\s+(?:of|on|for)\s+(?:the\s+)?Human\s+Rights?|\bUDHR\b", kind="declaration"),
    T("iccpr", ICCPR, "International Covenant on Civil and Political Rights", 53,
      "(?:अन्तर्राष्ट्रिय )?नागरिक(?: तथा| र| एवं| एवम्|,) राजनीतिक अधिकार" + _gap(45) + _INSTR,
      r"(?:International\s+)?(?:Covenant|Convention)\s+(?:on|of|for)\s+(?:the\s+)?[Cc]ivil\s+(?:and|&)\s+[Pp]olitical(?:\s+[Rr]ights?)?|\bICCPR\b",
      mtdsg="IV-4"),
    T("icescr", "आर्थिक, सामाजिक तथा सांस्कृतिक अधिकारसम्बन्धी अन्तर्राष्ट्रिय प्रतिज्ञापत्र, 1966",
      "International Covenant on Economic, Social and Cultural Rights", 31,
      "(?:आर्थिक(?: ?,| तथा| र)? सामाजिक|सामाजिक(?: ?,| तथा| र)? आर्थिक)(?: ?,| तथा| र| एवं| एवम्)* सांस्कृतिक अधिकार" + _gap(45) + _INSTR,
      r"(?:International\s+)?(?:Covenant|Convention)\s+(?:on|of|for)\s+(?:the\s+)?[Ee]conomics?,?\s+(?:and\s+)?[Ss]ocial,?\s+(?:and|&)\s+[Cc]ultural(?:\s+[Rr]ights?)?|\bICESCR\b",
      mtdsg="IV-3"),
    T("cedaw", "महिला विरुद्ध हुने सबै प्रकारका भेदभाव उन्मूलन गर्ने महासन्धि, 1979",
      "Convention on the Elimination of All Forms of Discrimination against Women", 30,
      "(?:महिला|नारी)" + _gap(40) + "(?:भेदभाव|विभेद)" + _gap(45) + "(?:महासन्धि|अभिसन्धि|अनुबन्ध)",
      r"(?:Convention\s+(?:on|for|of)\s+(?:the\s+)?)?[Ee]limination\s+of\s+(?:[Aa]ll\s+)?(?:[Ff]orms?\s+of\s+)?[Dd]iscriminations?\s+[Aa]gainst\s+(?:the\s+)?[Ww]om[ae]n|\bCEDAW\b",
      mtdsg="IV-8"),
    T("crc", "बाल अधिकारसम्बन्धी महासन्धि, 1989", "Convention on the Rights of the Child", 54,
      "(?:[बव]ाल अधिकार|बालबालिका(?:को|का)?(?: अधिकार)?|बालक(?:को)? अधिकार)" + r"(?:(?!महासन्ध|घोषणा|संविधान|ऐन)[^।;,\n]){0,32}?" + "(?:महासन्धि|अभिसन्धि)",
      r"Convention\s+on\s+(?:the\s+)?[Rr]ights?\s+of\s+(?:the\s+)?[Cc]hild(?:ren)?|\bU?N?CRC\b", mtdsg="IV-11"),
    T("cat", "यातना तथा अन्य क्रूर, अमानवीय वा अपमानजनक व्यवहार वा सजाय विरुद्धको महासन्धि, 1984",
      "Convention against Torture and Other Cruel, Inhuman or Degrading Treatment or Punishment", 33,
      "यातना" + _gap(75) + "(?:महासन्धि|अभिसन्धि)",
      r"Convention\s+[Aa]gainst\s+(?:the\s+)?Torture(?:\s+and\s+[Oo]ther\s+Cruel,?\s+Inhuman\s+(?:or|and)\s+Degrading\s+Treatment\s+(?:or|and)\s+Punishment)?|\bUNCAT\b|\bCAT\b",
      mtdsg="IV-9"),
    T("cerd", "सबै प्रकारका जातीय भेदभाव उन्मूलन गर्ने सम्बन्धी अन्तर्राष्ट्रिय महासन्धि, 1965",
      "International Convention on the Elimination of All Forms of Racial Discrimination", 25,
      "(?:सबै (?:प्रकार|किसिम)(?:का|को) )?जातीय (?:तथा रङ्गभेद )?(?:भेदभाव|विभेद)" + _gap(60) + "(?:महासन्धि|अभिसन्धि)",
      r"(?:International\s+)?(?:Convention\s+(?:on|for)\s+(?:the\s+)?)?[Ee]limination\s+of\s+(?:[Aa]ll\s+)?(?:[Ff]orms?\s+of\s+)?[Rr]acial\s+[Dd]iscrimination|\bI?CERD\b",
      mtdsg="IV-2"),
    T("crpd", "अपाङ्गता भएका व्यक्तिहरूको अधिकारसम्बन्धी महासन्धि, 2006", "Convention on the Rights of Persons with Disabilities", 50,
      "अपाङ्ग" + _gap(50) + "महासन्धि",
      r"Convention\s+on\s+(?:the\s+)?[Rr]ights?\s+of\s+(?:the\s+)?[Pp]ersons?\s+with\s+[Dd]isabilit(?:y|ies)|\b(?:UN)?CRPD\b", mtdsg="IV-15"),
    T("vclt", "सन्धिको कानूनसम्बन्धी भियना महासन्धि, 1969", "Vienna Convention on the Law of Treaties", 85,
      "सन्धि(?:को|हरूको)? कानून(?:को)?" + r"[^।;,\n]{0,14}?" + "(?:भियना )?(?:महासन्धि|कन्भेन्सन)"
      "|1969 (?:मा|को) (?:सम्पन्न )?भियना (?:महासन्धि|कन्भेन्सन)|भियना (?:महासन्धि|कन्भेन्सन)(?= *(?:, *)?1969|(?:को|ले|मा)? *(?:धारा *(?:26|27|31|32|53)|अनुसार +सन्धि))",
      r"(?:(?:Vienna\s+)?Convention\s+on\s+)?(?:the\s+)?\bLaws?\s+of\s+(?:the\s+)?Treat(?:y|ies)", mtdsg="XXIII-1"),
    T("charter", "संयुक्त राष्ट्रसङ्घको बडापत्र, 1945", "Charter of the United Nations", 111,
      "(?:संयुक्त )?राष्ट्र संघ(?:ीय|को)? (?:को )?बडापत्र",
      r"Charter\s+of\s+(?:the\s+)?United\s+Nations?|(?:\bUN|\bU\.N\.|United\s+Nations?)\s+Charter", mtdsg="I-1"),
    T("gc3", "युद्धबन्दीहरूसँग गरिने व्यवहारसम्बन्धी (तेस्रो) जेनेभा महासन्धि, 1949",
      "Geneva Convention (III) relative to the Treatment of Prisoners of War", 143,
      "(?:तेस्रो|तेश्रो) (?:(?:जेनेभा|जिनेभा) )?(?:महासन्धि|अभिसन्धि)|युद्ध ?बन्दी" + _gap(60) + "महासन्धि",
      r"(?:Third\s+Geneva\s+Convention|Geneva\s+Convention\s*\(?III\)?)"),
    T("gc4", "युद्धको समयमा गैरसैनिक व्यक्तिहरूको संरक्षणसम्बन्धी (चौथो) जेनेभा महासन्धि, 1949",
      "Geneva Convention (IV) relative to the Protection of Civilian Persons in Time of War", 159,
      "(?:युद्धको समय(?:मा)? गैर ?सैनिक" + _gap(45) + ")?\\(? ?चौथो ?\\)? ?(?:(?:जेनेभा|जिनेभा) )?(?:महासन्धि|अभिसन्धि)",
      r"(?:Fourth\s+Geneva\s+Convention|Geneva\s+Convention\s*\(?IV\)?)"),
    # which of the four is meant isn't said
    T("gc", "जेनेभा महासन्धिहरू, 1949", "Geneva Conventions of 12 August 1949 (which of the four isn't said)", 159,
      "(?:जेनेभा|जिनेभा) (?:महासन्धि|अभिसन्धि|कन्भेन्सन)(?:हरू|हरु)?", r"Geneva\s+Conventions?"),
    T("rome", "अन्तर्राष्ट्रिय फौजदारी अदालतको रोम विधान, 1998", "Rome Statute of the International Criminal Court", 128,
      "रोम (?:विधान|संविधि|स्टाच्युट)", r"Rome\s+[Ss]tatute(?:\s+of\s+the\s+International\s+Criminal\s+Court)?", mtdsg="XVIII-10"),
    T("genocide", "जातिहत्या अपराधको रोकथाम र सजायसम्बन्धी महासन्धि, 1948", "Convention on the Prevention and Punishment of the Crime of Genocide", 19,
      "जाति (?:हत्या|संहार)" + _gap(45) + "महासन्धि",
      r"Convention\s+on\s+(?:the\s+)?Prevention\s+and\s+Punishment\s+of\s+(?:the\s+)?Crimes?\s+of\s+Genocide|Genocide\s+Convention", mtdsg="IV-1"),
    T("ilo169", "आदिवासी तथा जनजातिसम्बन्धी महासन्धि (आई.एल.ओ. नं. 169), 1989", "Indigenous and Tribal Peoples Convention (ILO No. 169)", 44,
      "आदिवासी" + _gap(45) + "महासन्धि(?: *(?:नं\\.?|नम्बर)? *169)?|महासन्धि *(?:नं\\.?|नम्बर)? *169",
      r"Indigenous\s+and\s+Tribal\s+Peoples?(?:\s+in\s+Independent\s+Countries)?(?:\s+Convention)?|ILO\s+Convention\s+(?:No\.?\s*)?169"),
    T("uncac", "भ्रष्टाचार विरुद्धको संयुक्त राष्ट्रसङ्घीय महासन्धि, 2003", "United Nations Convention against Corruption", 71,
      "भ्रष्टाचार विरूद्ध" + _gap(35) + "महासन्धि", r"(?:United\s+Nations\s+|UN\s+)?Convention\s+[Aa]gainst\s+Corruption|\bUNCAC\b", mtdsg="XVIII-14"),
    T("fctc", "सुर्तीजन्य पदार्थ नियन्त्रणसम्बन्धी विश्व स्वास्थ्य सङ्गठनको प्रारूप महासन्धि, 2003", "WHO Framework Convention on Tobacco Control", 38,
      "(?:स[ुू]र्त[िी]|ध[ुू]म्र ?पान)" + _gap(75) + "महासन्धि", r"(?:WHO\s+)?Framework\s+Convention\s+on\s+Tobacco(?:\s+Control)?|\bFCTC\b", mtdsg="IX-4"),
    T("traffic", "जीउ मास्ने बेच्ने तथा अरूको वेश्यावृत्तिको शोषणको दमनसम्बन्धी महासन्धि, 1949",
      "Convention for the Suppression of the Traffic in Persons and of the Exploitation of the Prostitution of Others", 28,
      "ज[िी]उ मास्ने" + _gap(75) + "(?:दमन|शोषण)" + _gap(45) + "महासन्धि",
      r"(?:Convention\s+for\s+(?:the\s+)?)?Suppression\s+of\s+(?:the\s+)?Traffic(?:king)?\s+in\s+Persons", mtdsg="VII-11-a"),
    T("pops", "स्थायी जैविक प्रदूषकसम्बन्धी स्टकहोम महासन्धि, 2001", "Stockholm Convention on Persistent Organic Pollutants", 30,
      "स्टकहोम महासन्धि", r"Stockholm\s+Convention(?:\s+on\s+Persistent\s+Organic\s+Pollutants?)?", mtdsg="XXVII-15"),
    T("cbd", "जैविक विविधतासम्बन्धी महासन्धि, 1992", "Convention on Biological Diversity", 42,
      "जैविक विविधता" + _gap(25) + "महासन्धि", r"Convention\s+on\s+(?:Biological\s+Diversity|Bio-?diversity)", mtdsg="XXVII-8"),
    T("cites", "सङ्कटापन्न वन्यजन्तु तथा वनस्पतिको अन्तर्राष्ट्रिय व्यापारसम्बन्धी महासन्धि, 1973",
      "Convention on International Trade in Endangered Species of Wild Fauna and Flora (CITES)", 25,
      "(?:(?:सङ्कटापन्न|संकटापन्न|दुर्लभ|लोपोन्मुख)" + _gap(25) + ")?वन्यजन्तु" + _gap(45) + "व्यापार" + _gap(25) + "महासन्धि|साइटिस(?: महासन्धि)?",
      r"(?:Convention\s+on\s+)?International\s+Trade\s+in\s+Endangered\s+Species(?:\s+of\s+Wild\s+Fauna\s+and\s+Flora)?|\bCITES\b"),
    T("ramsar", "सिमसारसम्बन्धी रामसार महासन्धि, 1971", "Convention on Wetlands of International Importance (Ramsar)", 12,
      "(?:सिमसार" + _gap(30) + ")?रामसार (?:महासन्धि|कन्भेन्सन)|सिमसार" + _gap(30) + "महासन्धि", r"Ramsar\s+Convention|Convention\s+on\s+Wetlands?(?:\s+of\s+International\s+Importance)?"),
    T("heritage", "विश्व सांस्कृतिक तथा प्राकृतिक सम्पदा संरक्षणसम्बन्धी महासन्धि, 1972",
      "Convention concerning the Protection of the World Cultural and Natural Heritage", 38,
      "(?:विश्व )?(?:सांस्कृतिक (?:तथा|र) प्राकृतिक |विश्व )सम्पदा" + _gap(40) + "महासन्धि",
      r"(?:Convention\s+(?:on\s+)?(?:[Cc]oncerning|[Ff]or)\s+[Tt]he\s+)?Protection\s+of\s+(?:the\s+)?World\s+Cultural\s+(?:and|&)\s+Natural\s+Heritage|World\s+Heritage\s+Convention"),
]
BY_KEY = {t.key: t for t in TREATIES}
BY_NAME = {t.name: t for t in TREATIES}

# ------------------------------------------------------------------ English garbled by the Preeti conversion
_M = {"ब्": "A", "द्य": "B", "ऋ": "C", "म्": "D", "भ्": "E", "ँ": "F", "न्": "G", "ज्": "H", "क्ष्": "I", "व्": "J", "प्": "K",
      "ी": "L", "ः": "M", "ल्": "N", "इ": "O", "ए": "P", "त्त": "Q", "च्": "R", "क्": "S", "त्": "T", "ग्": "U", "ख्": "V",
      "ध्": "W", "ह्": "X", "ठ": "Y", "श्": "Z", "ब": "a", "द": "b", "अ": "c", "म": "d", "भ": "e", "ा": "f", "न": "g", "ज": "h",
      "ष्": "i", "व": "j", "प": "k", "ि": "l", "m": "m", "ल": "n", "य": "o", "उ": "p", "त्र": "q", "च": "r", "क": "s", "त": "t",
      "ग": "u", "ख": "v", "ध": "w", "ह": "x", "थ": "y", "श": "z"}
_TOK = re.compile("|".join(map(re.escape, sorted(_M, key=len, reverse=True))) + r"|[\s\S]")
_GARBLED = re.compile("तजभ|बलम|ऋयल|ऋयख|mभ|भm|ऋजबचतभच|क्तबतगतभ|म्भअबिच|ऋऋएच्|ऋभ्क्ऋच्|ऋभ्म्ब्ध्|ऋच्ऋ|ऋब्त्")


def _latin(s):
    """(what was typed, where each of its letters stands in s). "l" became ि, which Devanagari writes after the
    next letter: it is put back in front of it."""
    toks = [(m.group(0), m.start()) for m in _TOK.finditer(s)]
    i = 1
    while i < len(toks):
        if toks[i][0] == "ि":
            j = i - 1
            while j > 0 and re.fullmatch("[क-ह]्|क्ष्|ष्", toks[j - 1][0]) and re.fullmatch("[क-हm]|त्र|द्य|त्त", toks[j][0]):
                j -= 1
            toks.insert(j, toks.pop(i))
        i += 1
    out, at = [], []
    for t, p in toks:
        c = _M.get(t, t if len(t) == 1 else "?")
        out.append(c)
        at.append(p)
    return "".join(out), at


def _windows(text):
    out = []
    for m in _GARBLED.finditer(text):
        a, b = max(0, m.start() - 120), min(len(text), m.end() + 120)
        nl = text.rfind("\n", a, m.start())
        a = nl + 1 if nl >= 0 else a
        nl = text.find("\n", m.end(), b)
        b = nl if nl >= 0 else b
        if out and a <= out[-1][1]:
            out[-1][1] = max(b, out[-1][1])
        else:
            out.append([a, b])
    return out


# ------------------------------------------------------------------ reading
_QUICK = re.compile(r"महास|प्रतिज्ञा|अनु[बव]न्ध|अभिसन्ध|घोषणा?|कन्भेन्सन|[बव]डापत्र|रोम\s|साइटिस|Conven|Coven|Declaration|Charter|Statute"
                    r"|ICCPR|ICESCR|CEDAW|CRC|UDHR|CERD|CRPD|\bCAT\b|UNCAT|UNCAC|FCTC|CITES|Elimination|Endangered|Indigenous|Suppression|Heritage")
_YEAR = re.compile(r"\s*(?:,\s*)?\(?\s*(?:19|20)\d{2}(?!\d)\s*\)?|\s*\(\s*[A-Z]{3,6}\s*\)")
# "महिला … महासन्धिको ऐच्छिक आलेख", "Optional Protocol to the CEDAW": another instrument with its own articles
_PROTOCOL = re.compile(r"^(?:हरू|हरु)?\s*(?:,?\s*\d{4}\s*)?(?:को|का|सम्बन्धी)?\s*(?:पहिलो|दोस्रो|प्रथम|द्वितीय)?\s*(?:ऐच्छिक|स्वेच्छिक|इच्छाधीन|वैकल्पिक|अतिरिक्त|थप)")
_PROTO_EN = re.compile(r"(?:Optional|Additional)\s+Protocols?\s+(?:I{1,3}\s+)?(?:to|of|on)\s+(?:the\s+)?(?:International\s+)?$", re.I)


@functools.lru_cache(maxsize=16)
def find(text):
    """[(start, end, T)] for every instrument named, in order, longest name first where two overlap. A protocol to a
    treaty isn't the treaty, and isn't returned."""
    if not _QUICK.search(text) and not _GARBLED.search(text):
        return []
    hits = []
    for rank, t in enumerate(TREATIES):
        if t.ne:
            for m in t.ne.finditer(text):
                if not _PROTOCOL.match(text[m.end():m.end() + 40]):
                    hits.append((m.start(), m.end(), rank, t))
        if t.enrx:
            for m in t.enrx.finditer(text):
                if not _PROTO_EN.search(text[max(0, m.start() - 60):m.start()]):
                    hits.append((m.start(), m.end(), rank, t))
    for a, b in _windows(text):
        lat, at = _latin(text[a:b])
        at.append(b - a)
        for rank, t in enumerate(TREATIES):
            for m in (t.enrx.finditer(lat) if t.enrx else ()):
                if not _PROTO_EN.search(lat[max(0, m.start() - 60):m.start()]):
                    e = max(at[m.start():m.end()]) + 1
                    while a + e < b and re.match("[ा-्ंँः]", text[a + e]):
                        e += 1
                    hits.append((a + min(at[m.start():m.end()]), a + e, rank, t))
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0]), h[2]))
    out = []
    for s, e, _, t in hits:
        if out and s < out[-1][1]:
            continue
        y = _YEAR.match(text, e)
        while y and y.end() > e:
            e = y.end()
            y = _YEAR.match(text, e)
        # "CEDAW महासन्धि", "Convention on Tobacco Control (FCTC) महासन्धी"
        y = re.match(r"\s*\)?\s*(?:महासन्ध[िी]|अभिसन्ध[िी]|प्रतिज्ञा\s*पत्र|अनुबन्ध)", text[e:e + 30]) if re.search("[A-Z)]\\s*$", text[s:e]) else None
        if y:
            e += y.end()
        while text[e - 1].isspace():
            e -= 1
        out.append((s, e, t))
    return out


# the word an instrument's name ends in, right before its article: "…महासन्धिको धारा 13", "सो घोषणापत्र, 1948 को धारा 5"
_DIRECT = re.compile(r"(?:महासन्?ं?ध[िी]|प्रतिज्ञा\s*पत्र|अनु[बव]न्ध|अभिसन्ध[िी]|घोषणा?\s*पत्र|घोषणा|कन्भेन्सन|[बव]डापत्र|सन्ध[िी]|सम्झौता|प्रोटोक[ोौ]?ल|आलेख|संविधि"
                     r"|(?<![A-Za-z])(?:Statute|Convention|Covenant|Declaration|Charter|Protocol)|क्तबतगतभ|ऋयलखभलतष्यल|ऋयखभलबलत)"   # (garbled too)
                     r"(?:हरू|हरु)?\s*(?:,?\s*\(?\s*\d{4}\s*\)?)?\s*(?:को|का|मा|ले|अनुसार|बमोजिम)?\s*$")
_REF = re.compile(r"(?:^|[\s(\"'“‘,])(?:उक्त|सोही|सो|यस|यो|यसै|यही|उल्लिखित|उल्लेखित|उपरोक्त|उपर्युक्त|प्रस्तुत|माथि\s*उल्लिखित|ऐ\.?)\s*$")
# "… भएको छ । महासन्धिको धारा 3", "त्यसैगरी महासन्धिको": no name of its own either
_BARE = re.compile(r"(?:[।\n\"“‘)]\s*|^\s*|(?:\s|।)(?:गरी|गरि|भने|पनि|र|तथा|साथै|समेत|एवम्|एवं|\S+मा|\S*ले)\s+)$")
_FAMILY = (("प्रतिज्ञा", {"iccpr", "icescr"}), ("अनु", {"iccpr", "icescr"}), ("घोषणा", {"udhr"}), ("डापत्र", {"charter"}),
           ("Covenant", {"iccpr", "icescr"}), ("ऋयखभ", {"iccpr", "icescr"}), ("Declaration", {"udhr"}), ("Charter", {"charter"}),
           ("Statute", {"rome"}), ("क्तब", {"rome"}),
           *((w, {t.key for t in TREATIES} - {"udhr", "charter"}) for w in ("महास", "कन्भ", "अभिसन", "Convention", "ऋयलखभ")))
_LATIN = re.compile(r"[A-Za-z]{3,}[\s\])\"”’,.\d]*(?:को|का)\s*$")
_CONSTISH = re.compile(r"Constitution|\bAct\b|Code\b|संविधान|ऐन|संहिता", re.I)
_OTHER_EN = re.compile(r"\b(?:Declaration|Convention|Covenant)\s+(?:on|for|against|relating|concerning)\b"
                       r"|\b(?!(?:The|This|Said|Present|That)\b)[A-Z][a-z]+\s+(?:Declaration|Convention|Covenant|Protocol)\b")
BACK = 4000          # how far back "उक्त महासन्धि" may refer


def article(text, pos, named):
    """Whose article is the "धारा" at pos, when an instrument's own word stands right before it?
    None: no such word (the caller's other rules decide); else (T or None, far): None = an instrument that isn't known,
    far = named in an earlier paragraph. named: find()'s list."""
    a = max(0, pos - 60)
    m = _DIRECT.search(text[a:pos])
    if not m:
        # an instrument named only in English that isn't known: "[The Tokyo rules] को धारा 6", "(Optional Protocol …, 2000) को"
        m = _LATIN.search(text[a:pos])
        if m:
            near = next(((e, t) for s, e, t in reversed(named) if s <= a + m.start()), None)
            gap = text[near[0]:a + m.end()] if near else ""
            if near and len(gap) < 160:     # its English name after it: "…घोषणापत्र (Universal Declaration of …, 1948) को"
                inner = re.sub(r"(?:को|का)\s*$", "", gap)
                if not re.search("[ऄ-ह]", inner) and (re.match(r"[\s,\d]*\(", inner) or not _OTHER_EN.search(inner)):
                    return near[1], False
            if not _CONSTISH.search(text[max(0, pos - 90):pos]):
                return None, False
        return None
    ws = a + m.start()
    for s, e, t in named:
        if s <= ws < e:
            return t, False
        if e <= ws <= e + 2 and re.match("[A-Za-z]", m.group(0)):       # "CEDAW Convention को"
            return t, False
    before = text[max(0, ws - 24):ws]
    if not _REF.search(before) and not _BARE.search(before):
        return None, False
    word = m.group(0)
    if re.match(r"सम्झौता|प्रोटोक|आलेख|सन्ध", word):
        return None, False
    for s, e, t in reversed(named):
        if e > ws:
            continue
        if ws - e > BACK:
            break
        want = next((keys for w, keys in _FAMILY if w in word), None)
        if want is None or t.key in want:
            # an unknown instrument named in between is the one "उक्त" means
            between = text[e:ws]
            for o in re.finditer(r"([" + DEV + r"]+)\s+(?:महासन्ध[िी]|अभिसन्ध[िी])(?!" + "[" + DEV + "])", between):
                if o.group(1).endswith(("को", "सम्बन्धी", "गर्ने")) and o.group(1) not in ("यसको",):
                    return None, False
            if any(not any(a <= e + o.start() < b for a, b, _ in named) for o in _OTHER_EN.finditer(between)):
                return None, False
            return t, "\n" in between
    return None, False


def canonical(name):
    """The one name of a treaty written in any of its ways ("बाल अधिकारसम्बन्धी महासन्धि, 1990"), or None."""
    if name in BY_NAME:
        return name
    if not _QUICK.search(name):
        return None
    got = find(name)
    if len(got) == 1 and got[0][0] <= 24 and got[0][1] >= len(name.rstrip()) - 1:
        return got[0][2].name
    return None


def has_article(t, num):
    m = re.match(r"\d+", str(num or ""))
    return bool(m) and 1 <= int(m.group(0)) <= t.articles
