# -*- coding: utf-8 -*-
"""The rules offices make for their own staff and money ("कर्मचारी सेवा शर्त नियमावली, 2024" of कृषि विकास बैंक): every office has
some, so the name says nothing without the office (2026-12-18, Suyog). Read with the office written right before it, or,
when a judgement writes only "बैंकको कर्मचारी सेवा शर्त नियमावली, 2024", with the office of the same rules written in full
elsewhere in that judgement; else, when only one office the judgement names has rules of that year. Otherwise it stays as
written. find() is used by nkp/lawfind.py the way nkp/treaty.py is.

TITLES (office, kind, year) -> the one name listed, because one judgement writes the same rules in several ways. Filled by
tools/office_rules.py from the wordings of all judgements, and read through by hand."""
import json
import os
import re

B, I, U = "[बव]", "[िी]", "[ुू]"
BANK = "(?:%s[ैे](?:ङ्क|ंङ्क|ंक|क|ङ्ग|ङ्)्?|%s[ैे]ं)" % (B, B)
DOT = r"\s*[.।]\s*"
PARISHAD = "परिषद्?"
SANGATHAN = "स(?:ं|ङ्)गठन"
# (the office's name as listed, how the judgements write it)
OFFICES = [
    ("नेपाल राष्ट्र बैंक", r"नेपाल राष्ट्र\s*%s|ने%s(?:रा|रा%sबै)%s%s" % (BANK, DOT, DOT, DOT, BANK)),
    ("राष्ट्रिय वाणिज्य बैंक", r"(?:राष्ट्र%sय %sाण%sज्य|रा%s%sा)(?:%s|\s*)%s" % (I, B, I, DOT, B, DOT, BANK)),
    ("कृषि विकास बैंक", r"कृष%s विकास\s*%s|कृ%sवि%s%s" % (I, BANK, DOT, DOT, BANK)),
    ("नेपाल बैंक लिमिटेड", r"नेपाल %s(?=\s*\.?\s*(?:लि|को|का|कर्मचारी|$))|ने%s%s%s(?=लि)|ने%s%s(?=\s*लि)" % (BANK, DOT, "%s[ैे]ं?" % B, DOT, DOT, BANK)),
    ("नेपाल अरब बैंक लिमिटेड", r"नेपाल अर[बव] %s|न%sिल %s" % (BANK, B, BANK)),
    ("कुमारी बैंक लिमिटेड", r"कुमारी %s" % BANK),
    ("नेपाल विद्युत् प्राधिकरण", r"(?:नेपाल )?(?:%sिद्य[ुू]त्?|बिद्दुत) प्राधिका?रण|ने%sवि%sप्रा" % (B, DOT, DOT)),
    ("नेपाल वायुसेवा निगम", r"(?:शाही )?नेपाल %sा[यु]+[ुू]?\s*सेवा न%sगम|शा%sने%sवा%sनि(?:गम)?|(?:शाही )?नेपाल वायू सेवा निगम" % (B, I, DOT, DOT, DOT)),
    ("नेपाल आयल निगम लिमिटेड", r"नेपाल आयल निगम"),
    ("नेपाल चिया विकास निगम लिमिटेड", r"नेपाल चिया विकास निगम"),
    ("नेपाल दूरसञ्चार कम्पनी लिमिटेड", r"(?:नेपाल )?द%sर ?स(?:ं|न्|ञ्)चार कम्पनी" % U),
    ("नेपाल दूरसञ्चार संस्थान", r"(?:नेपाल )?द%sर ?स(?:ं|न्|ञ्)चार संस्थान" % U),
    ("गोरखापत्र संस्थान", r"गोरखापत्र संस्थान|गो%sप%sसंस्थान" % (DOT, DOT)),
    ("गुठी संस्थान", r"गुठी संस्थान"),
    ("नेपाल खाद्य संस्थान", r"नेपाल खाद्य\s*संस्थान"),
    ("नेपाल खानेपानी संस्थान", r"(?:नेपाल )?खानेपानी संस्थान"),
    ("खानेपानी तथा ढल निकास संस्थान", r"खानेपानी तथा ढल निकास संस्थान"),
    ("काठमाडौं उपत्यका खानेपानी लिमिटेड", r"काठमाड[ौो][ंँ]? उपत्यका खानेपानी"),
    ("नेपाल टेलिभिजन", r"नेपाल टेल%sभ%sजन(?: संस्थान)?" % (I, I)),
    ("नेपाल यातायात संस्थान", r"(?:नेपाल )?यातायात संस्थान"),
    ("राष्ट्रिय बीमा संस्थान", r"राष्ट्र%sय %s%sमा संस्थान" % (I, B, I)),
    ("राष्ट्रिय बीमा कम्पनी लिमिटेड", r"राष्ट्र%sय %s%sमा कम्पनी" % (I, B, I)),
    ("नेपाल इन्स्योरेन्स कम्पनी लिमिटेड", r"नेपाल इन्स्योरेन्स कम्पनी"),
    ("जनकपुर चुरोट कारखाना लिमिटेड", r"(?:जनकपुर )?चुरोट कारखाना|ज%sचु%sका(?=%sलि)" % (DOT, DOT, DOT)),
    ("वीरगञ्ज चिनी कारखाना लिमिटेड", r"%s%sरग(?:ञ्|ं|न्)ज चिनी कारखाना" % (B, I)),
    ("हिमाल सिमेन्ट कम्पनी लिमिटेड", r"हिमाल सिमे[नण]्ट कम्पनी"),
    ("कृषि सामग्री कम्पनी लिमिटेड", r"कृष%s सामा?ग्री कम्पनी" % I),
    ("नेशनल कन्स्ट्रक्सन कम्पनी नेपाल लिमिटेड", r"नेशनल कन[्]?[सष]्?ट्रक्[सश]न कम्पनी(?: नेपाल)?"),
    ("नेशनल ट्रेडिङ लिमिटेड", r"नेशनल ट्रे[डि]+(?:ङ्?ग?|ंग|ङ्ग)्?|ने%sट्रे(?=%sलि)" % (DOT, DOT)),
    ("टिम्बर कर्पोरेशन अफ नेपाल लिमिटेड", r"(?:द )?टिम्[बव]र कर्पोरेशन अफ नेपाल"),
    ("नेपाल कोल लिमिटेड", r"नेपाल कोल"),
    ("रघुपति जुट मिल्स लिमिटेड", r"रघुपति जुट मिल्स"),
    ("जनक शिक्षा सामग्री केन्द्र लिमिटेड", r"जनक शिक्षा सामा?ग्री केन्द्र"),
    ("साझा पसल सेवा", r"साझा पसल\s*सेवा"),
    ("कर्मचारी सञ्चय कोष", r"कर्मचारी स(?:ं|ञ्|न्)चय\s*कोष|क%sस(?:ं|ञ्)%sकोष" % (DOT, DOT)),
    ("नेपाल नागरिक उड्डयन प्राधिकरण", r"(?:नेपाल )?नागरिक उड्डयन प्राधिकरण"),
    ("नेपाल कृषि अनुसन्धान परिषद्", r"नेपाल कृष%s अनुसन्धान %s" % (I, PARISHAD)),
    ("नेपाल स्वास्थ्य अनुसन्धान परिषद्", r"नेपाल स्वास्थ्य अनुसन्धान %s" % PARISHAD),
    ("राष्ट्रिय खेलकूद परिषद्", r"राष्ट्र%sय खेलक%sद %s" % (I, U, PARISHAD)),
    ("प्राविधिक शिक्षा तथा व्यावसायिक तालिम परिषद्", r"प्राविधिक शिक्षा तथा व्या?वसायिक ताल%sम %s" % (I, PARISHAD)),
    ("सामाजिक सेवा राष्ट्रिय समन्वय परिषद्", r"सामाजिक सेवा राष्ट्र%sय समन्वय %s" % (I, PARISHAD)),
    ("समाज कल्याण परिषद्", r"समाज कल्याण %s" % PARISHAD),
    ("नेपाल कानून व्यवसायी परिषद्", r"नेपाल कान[ुू]न व्यवसायी %s" % PARISHAD),
    ("राष्ट्रिय मानव अधिकार आयोग", r"(?:राष्ट्र%sय )?मानव अधिकार आयोग" % I),
    ("चिकित्सा विज्ञान राष्ट्रिय प्रतिष्ठान", r"चिकित्सा विज्ञान राष्ट्र%sय प्रतिष्ठान" % I),
    ("पाटन स्वास्थ्य विज्ञान प्रतिष्ठान", r"पाटन स्वास्थ्य विज्ञान प्रतिष्ठान"),
    ("घरेलु तथा साना उद्योग विकास समिति", r"घरेल[ुू] तथा साना उद्योग विकास(?: समिति)?"),
    ("कन्काई सिंचाई विकास समिति", r"कन्काई सि(?:ं|ञ्)चाई विकास समिति"),
    ("रेडियो प्रसार सेवा विकास समिति", r"रेडियो प्रसार सेवा विकास समिति(?: रेडियो नेपाल)?|रेडियो नेपाल"),
    ("राष्ट्रिय चिया तथा कफी विकास बोर्ड", r"राष्ट्र%sय चिया तथा कफी विकास बोर्ड" % I),
    ("नाडेप लघुवित्त वित्तीय संस्था लिमिटेड", r"नाडेप लघ[ुू]वित्त वित्तीय संस्था"),
    ("राष्ट्रिय बीउ बिजन कम्पनी लिमिटेड", r"राष्ट्र%sय [बव][िी]उ ?[बव][िी]जन कम्पनी" % I),
    ("नेपाल औषधि लिमिटेड", r"नेपाल औषध[िी](?=\s*लि)"),
    ("कृषि सामग्री संस्थान", r"कृष%s सामा?ग्री संस्थान" % I),
    ("निर्धन उत्थान बैंक लिमिटेड", r"निर्धन उत्थान %s" % BANK),
    ("सिंहदरबार वैद्यखाना विकास समिति", r"सिंहदर[बव]ार वैद्यखाना विकास समिति"),
    ("दुग्ध विकास संस्थान", r"दुग्ध विकास संस्थान"),
    ("जुट विकास तथा व्यापार संस्थान", r"जुट विकास तथा व्यापार संस्थान"),
    ("शाही नेपाल चलचित्र संस्थान", r"शाही नेपाल चलचित्र संस्थान"),
    ("पञ्चायत नीति तथा जाँचबुझ समिति", r"पञ्चायत नीति तथा जाँच[बव]ुझ समिति|प%sनि%sजा%s[बव][ुू]%sस" % (DOT, DOT, DOT, DOT)),
    ("नेपाल संस्कृत विश्वविद्यालय", r"(?:नेपाल|महेन्द्र) संस्कृत विश्वविद्यालय"),
    ("त्रिभुवन विश्वविद्यालय", r"त्रिभ[ुू]वन विश्वविद्यालय|त्रि%sवि(?:%sवि)?" % (DOT, DOT)),
    ("मध्यपश्चिमाञ्चल विश्वविद्यालय", r"मध्य\s*पश्चिमाञ्चल विश्वविद्यालय"),
    # the panchayats' and municipalities' "(कार्य व्यवस्था) नियमावली"
    ("गाउँ पञ्चायत", r"गाउ[ँं] प(?:ञ्|ं)चायत|गा%sपं" % DOT),
    ("नगरपञ्चायत", r"नगर ?प(?:ञ्|ं)चायत|न%sप(?:ं|\.ं)?" % DOT),
    ("जिल्ला पञ्चायत", r"जिल्ला प(?:ञ्|ं)चायत|जि%sपं" % DOT),
    ("श्री 5 को सरकार", r"श्री 5 को सरकार"),
]
OFFICES = [(n, re.compile(r"(?<![ऀ-ॣॱ-ॿ])(?:%s)" % rx.replace(" ", r"\s*"))) for n, rx in OFFICES]
AFTER = r"(?:\s*\.?\s*(?:लि(?:मिटेड|ं)?\.?))?\s*\)?\s*(?:को|का|कै|की|ले|द्वारा)?(?:\s+आफ्नै)?[\s,()–-]*$"
_OFFICE_END = [(n, re.compile(rx.pattern + AFTER)) for n, rx in OFFICES]

END = re.compile(r"[बव]िनियम(?=(?:को|का|मा|ले|लाई)(?![ऀ-ॣॱ-ॿ]))|(?:[बव]ि)?नियम(?:ावली|(?:हर[ुू])?(?=\s*,?\s*(?:19|20)\d{2}(?!\d)))(?=को|का|मा|ले|लाई|बमोजिम|[^ऀ-ॣॱ-ॿ]|$)")
YEAR = re.compile(r"^\s*\)?\s*,?\s*\(?\s*((?:19|20)\d{2}|0\d{2})(?!\d)\s*\)?")
ORD = r"(?:पहिलो|प्रथम|दोस्रो|दोश्रो|तेस्रो|तेश्रो|चौथो|पाँ?चौ[ंँ]?|छै[टठ]ौ[ंँ]?|सातौ[ंँ]?|आठौ[ंँ]?|नवौ[ंँ]?|दशौ[ंँ]?|एघारौ[ंँ]?|बाह्रौ[ंँ]?)"
_WORD = re.compile(
    r"^(?:(?:कर्मचारी|कार्मचारी)(?:हर[ुू])?(?:को|का)?|(?:कर्मचारी)?[सश]ेवा(?:को|का)?|[सश]ेवा[सश]र्त|[सश]र्त|सुविधा|सुबिधा|नियुक्ति|प्रशासन(?:िक)?|प्रशासक%sय|आर्थिक|कार्य"
    r"|कार्यविधि|कार्यव्यवस्था|कार्यविभाजन|विभाजन|व्यवस्था|कार्यालय|स(?:ं|ञ्)चालन|अन्य|तथा|र|एवं|एवम्|शिक्षक|%s|शैक्षिक|सम्[बव]न्ध[िी]|%s|संशोधन|संशोधनसहित(?:को)?|सहित(?:को)?)$" % (I, SANGATHAN, ORD))
_GLUED = re.compile(r"(?<=.)सम्[बव]न्ध[िी]$")
_CORE = re.compile(r"कर्मचारी|कार्मचारी|[सश]ेवा|आर्थिक|प्रशास|शैक्षिक|व्यवस्था|विभाजन|कार्यविधि")
_ANY = re.compile(r"(?:बैंक|बैङ्क|वैंक|निगम|संस्थान|प्राधिकरण|परिषद्?|कम्पनी|कारखाना|केन्द्र|प्रतिष्ठान|कोष|समिति|बोर्ड|आयोग|लिमिटेड|लि\.|संस्था|विश्वविद्यालय)"
                  r"(?:को|का|कै|की)?(?:\s+आफ्नै)?[\s,()]*$")

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "office_rules.json")
_titles = None


def titles():
    """{(office, kind, year): listed name without the year}"""
    global _titles
    if _titles is None:
        try:
            with open(PATH, encoding="utf-8") as f:
                _titles = {(o, k, int(y)): t for o, ks in json.load(f).items() for k, ys in ks.items() for y, t in ys.items()}
        except OSError:
            _titles = {}
    return _titles


def kind_of(tail):
    if "विभाजन" in tail:
        return "विभाजन"
    if re.search("शैक्षिक", tail):
        return "शैक्षिक"
    if re.search("कर्मचारी|कार्मचारी|[सश]ेवा|[सश]र्त", tail):
        return "शिक्षक" if "शिक्षक" in tail and "कर्मचारी" not in tail else "कर्मचारी"
    if "आर्थिक" in tail:
        return "आर्थिक"
    if "प्रशास" in tail:
        return "कर्मचारी"
    return "कार्य"


_ORDS = [("पहिलो", "पहिलो|प्रथम"), ("दोस्रो", "दोस्रो|दोश्रो"), ("तेस्रो", "तेस्रो|तेश्रो"), ("चौथो", "चौथो"), ("पाँचौं", "पाँ?चौ"),
         ("छैटौं", "छै"), ("सातौं", "सातौ"), ("आठौं", "आठौ"), ("नवौं", "नवौ"), ("दशौं", "दशौ"), ("एघारौं", "एघारौ"), ("बाह्रौं", "बाह्रौ")]


def amendment(tail):
    """"दोस्रो" for "(दोश्रो संशोधन)"; None for "(… संशोधन सहित)", the rules themselves."""
    if "संशोधन" not in tail or "सहित" in tail:
        return None
    return next((n for n, rx in _ORDS if re.search(rx, tail)), "")


_NOUNS = [("बैंक", BANK), ("परिषद्", "परिषद"), ("लिमिटेड", r"लिमिटेड|लि\.")] + [(x, x) for x in (
    "निगम", "संस्थान", "प्राधिकरण", "कम्पनी", "कारखाना", "केन्द्र", "प्रतिष्ठान", "कोष", "समिति", "बोर्ड", "आयोग", "विश्वविद्यालय")]


def noun(before):
    """"बैंक" in "यस बैंकको" right before the rules; None when no office word stands there."""
    m = _ANY.search(before)
    return next((n for n, rx in _NOUNS if re.match(rx, m.group(0))), "संस्था") if m else None


def read(text):
    """[(start, end, office or None, tail, end word, year, start of the tail, the office word before it, "बैंक" in "बैंकको")]"""
    out = []
    for m in END.finditer(text):
        a = max(text.rfind("\n", 0, m.start()) + 1, m.start() - 230)
        win = text[a:m.start()]
        toks = list(re.finditer(r"[^\s,()।–“”\"‘’]+", win))
        st = None
        for w in reversed(toks):
            x = w.group(0)
            if re.search("[।“”\"]", win[w.end():st if st is not None else len(win)]):
                break
            if not (_WORD.match(x) or _GLUED.search(x) and _WORD.match(_GLUED.sub("", x))):
                break
            st = w.start()
        if st is None:
            continue
        # never start at "र", "तथा", "अन्य" …
        lead = re.match(r"(?:[\s,()]*(?:र|तथा|एवं|एवम्|अन्य|सम्[बव]न्ध[िी]|सहित(?:को)?)(?=[\s,()]))+[\s,()]*", win[st:])
        office, ostart = None, None
        for n, rx in _OFFICE_END:
            o = rx.search(win[:st])
            if o and (ostart is None or o.start() < ostart):
                office, ostart = n, o.start()
        if office is None:          # "कर्मचारी संचयकोष कर्मचारी सेवा …": fine; "रेडियो प्रसार सेवा विकास समिति …": the tail ran into the office
            if lead:
                st += lead.end()
        tail = re.sub(r"\s+", " ", win[st:]).strip(" ,")
        if not tail or not _CORE.search(tail):
            continue
        y = YEAR.match(text[m.end():m.end() + 14])
        yr = int(y.group(1)) if y else None
        if yr is not None and yr < 100:
            yr += 2000
        out.append((a + (ostart if office else st), m.end() + (y.end() if y else 0), office, tail, m.group(0), yr, a + st,
                    noun(win[:st])))
    return out


def generic(base):
    """True for "कर्मचारी सेवा शर्त नियमावली": every office has one, so it says nothing without its office, and a missing year
    can't be supplied. Not for "आर्थिक प्रशासन नियमावली", which the government has too."""
    got = read(base + " ")
    return len(got) == 1 and got[0][0] == 0 and got[0][2] is None and kind_of(got[0][3]) != "आर्थिक"


def kept(base):
    """True for the listed name of an office's rules."""
    return base in _names() or "संशोधन" in base and re.sub(r" \([^()]*संशोधन\)", "", base) in _names()


_set = None


def _names():
    global _set
    if _set is None:
        _set = set(titles().values())
    return _set


def title_of(name):
    """The one name of an office's rules written in another way ("दूरसञ्चार संस्थान कर्मचारी सेवा सर्त विनियमावली, 2033"), or None."""
    got = read(name) if "नियम" in name else []
    if len(got) != 1 or got[0][2] is None or got[0][1] < len(name) or amendment(got[0][3]) is not None:
        return None
    t = titles().get((got[0][2], kind_of(got[0][3]), got[0][5]))
    return "%s, %d" % (t, got[0][5]) if t else None


def find(text):
    """[(start, end, name without the year, year, sure)] for the rules whose office is clear. sure=False: no office word
    stands before it, so it counts only where the law finder reads nothing longer there ("निजामती सेवा नियमावली, 2050")."""
    T = titles()
    got = read(text) if "नियम" in text else []
    if not got:
        return []
    full = {}
    for s, e, o, tail, w, y, _, _ in got:
        if o:
            full.setdefault((kind_of(tail), y, amendment(tail)), set()).add(o)
    named = {n for n, rx in OFFICES if rx.search(text)}
    fits = lambda n, word: word in (None, "संस्था") or word in n
    whose = {}                          # start -> (office, year)
    for s, e, o, tail, w, y, _, word in got:
        if not y:
            continue
        k, am = kind_of(tail), amendment(tail)
        if o is None:
            offices = {n for n in full.get((k, y, am)) or () if fits(n, word)}
            if not offices and am is None:
                offices = {n for n in named if (n, k, y) in T and fits(n, word)}
            if len(offices) != 1:
                continue
            o = next(iter(offices))
        whose[s] = (o, y, k, am)
    out = []
    for s, e, o, tail, w, y, _, word in got:
        k, am, sure = kind_of(tail), amendment(tail), bool(o or word)
        if s in whose:
            o, yy = whose[s][:2]
        elif y:
            continue
        else:                           # no year: the same rules written with one, nearest before, else the first after
            same = [(p, v) for p, v in sorted(whose.items()) if v[2:] == (k, am) and (v[0] == o if o else fits(v[0], word))]
            if not same:
                continue
            o, yy = ([v for p, v in same if p < s][-1:] or [same[0][1]])[0][:2]
        t = T.get((o, k, yy))
        if am is not None:              # an amendment goes by the name of the rules it amends
            t = t or next((x for (oo, kk, yr), x in sorted(T.items(), reverse=True) if oo == o and kk == k and yr <= yy), None)
        if not t:
            continue
        if am is not None:
            h, _, last = t.rpartition(" ")
            t = "%s (%s) %s" % (h, (am + " संशोधन").strip(), last)
        out.append((s, e, t, yy, sure))
    return out
