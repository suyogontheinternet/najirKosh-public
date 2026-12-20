"""Rule-based feature extraction from stored NKP judgement HTML (no paid APIs).

Run on its own to re-extract everything without re-downloading:
    python -m nkp.extract
or only recompute the case-type labels:
    python -m nkp.extract --categories
"""
import json
import re
from collections import Counter

from bs4 import BeautifulSoup

from . import db, institutions

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ZW = dict.fromkeys(map(ord, "‌‍​﻿­"), None)
DEV = "ऀ-ॿ"


def norm(s):
    """Normalise Nepali digits to ASCII, drop zero-width joiners, collapse spaces."""
    s = (s or "").translate(DIGITS).translate(ZW).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", s).strip()


def ne_digits(s):
    return str(s).translate(str.maketrans("0123456789", "०१२३४५६७८९"))


# ---------------------------------------------------------------- dictionaries
BENCH_MAP = [  # (Nepali keyword, English label) - order matters
    ("वृहद पूर्ण", "extended full bench"), ("वृहत् पूर्ण", "extended full bench"), ("बृहत् पूर्ण", "extended full bench"), ("बृहद पूर्ण", "extended full bench"),
    ("बृहद् पूर्ण", "extended full bench"), ("बृहत पूर्ण", "extended full bench"), ("वृहत पूर्ण", "extended full bench"), ("वृहद् पूर्ण", "extended full bench"),
    ("विशेष", "special bench"), ("स्पेशल", "special bench"),
    ("पूर्ण", "full bench"), ("फूल", "full bench"), ("तीन न्यायाधीश", "full bench"),
    ("संयुक्त", "joint bench"), ("डिभिजन", "joint bench"),
    ("एकल", "single bench"), ("सिङ्गल", "single bench"), ("एक न्यायाधीश", "single bench"),
]

def bench_label(bench):
    """The bench type for a bench line, tolerating the site's spellings ("फुल बेञ्च", "सयुक्त इजलास", "सिंगलबेञ्च");
    None when it doesn't clearly say. cases.bench keeps the site's own words."""
    if not bench or len(bench) > 60:
        return None
    found = next((en for ne, en in BENCH_MAP if ne in bench), None)
    if found:
        return found
    s = re.sub(r"[\s.।]", "", bench)
    for rx, en in ((r"(?:वि|बि)[शष]े?[शष]|स्पेसल", "special bench"),
                   (r"प[ुू]र्ण|फ[ुू](?:ल|जल|ले)", "full bench"),
                   (r"स[ंँ]?य[ुू]?[ंँ]?(?:क्|त्)+(?:त|क्)|^(?:ड|डि)(?:भि|भ|बि|जि)?[िजन]*(?:बे|$)", "joint bench"),
                   (r"सिं?गं?ल|एकन्यायाधी", "single bench")):
        if re.search(rx, s):
            return en
    return None


# category label (Nepali / English) -> keyword regexes searched in subject + headnotes
CATEGORIES = [
    ("जबरजस्ती करणी / Rape", r"जबर[जर्]?\s*जस्ती करणी|जबर्जस्ती करणी|जबरजस्ती करणी|करणीको उद्योग"),
    ("कर्तव्य ज्यान / Murder", r"कर्तव्य\s*ज्यान|ज्यान मार्ने|ज्यानसम्बन्धी|मानव हत्या"),
    ("ज्यान मार्ने उद्योग / Attempted murder", r"ज्यान मार्ने उद्योग"),
    ("लागु औषध / Narcotics", r"लागु\s*औषध|लागू\s*औषध|गाँजा|चरेस|ब्राउन सुगर|हेरोइन"),
    ("मानव बेचबिखन / Human trafficking", r"मानव\s*बेच\s*[बव]िखन|ओसारपसार"),
    ("सम्पत्ति शुद्धीकरण / Money laundering", r"सम्पत्ति\s*शुद्धीकरण|मनी लाउन्डरिङ"),
    ("भ्रष्टाचार / Corruption", r"भ्रष्टाचार|घुस|गैरकानूनी लाभ|अख्तियार दुरुपयोग|अख्तियार दुरूपयोग"),
    ("चोरी / Theft", r"चोरी"),
    ("डाँका / Robbery", r"डाँका|डाका"),
    ("ठगी / Fraud", r"ठगी"),
    ("जालसाजी / Forgery", r"जालसाज|किर्ते"),
    ("अपहरण / Kidnapping", r"अपहरण|शरीर बन्धक"),
    ("बैंकिङ कसुर / Banking offence", r"बैङ्किङ|बैंकिङ|बैकिङ|चेक अनादर|बिगो भराई"),
    ("घरेलु हिंसा / Domestic violence", r"घरेलु\s*हिंसा"),
    ("बहुविवाह/बालविवाह / Marriage offences", r"बहुविवाह|बालविवाह|बाल विवाह"),
    ("सम्बन्ध विच्छेद / Divorce", r"सम्बन्ध\s*विच्छेद|पारपाचुके|मानाचामल"),
    ("अंशबण्डा / Partition", r"अंश\s*ब[ण्ड]+ा|अंश\s*चलन|अंशबण्डा|अंश दर्ता"),
    ("अपुताली / Inheritance", r"अपुताली|अपुतालि|शेषपछि"),
    ("जग्गा / Land & property", r"जग्गा|घरजग्गा|लिखत|बकसपत्र|राजीनामा|राजिनामा|हक\s*कायम|हक\s*बेहक|दर्ता बदर|खिचोला|मोही|हालैदेखिको"),
    ("लेनदेन / Lending & debt", r"लेनदेन|लेन\s*देन"),
    ("करार / Contract", r"करार|सम्झौता|बिगो"),
    ("लुटपिट / Looting (lutpit)", r"लुट\s*पिट|लुट\s*पीट"),
    ("करकाप / Coercion (karkap)", r"करकाप"),
    ("धर्मलोप / Religious defilement", r"धर्म\s*लोप"),
    ("राजस्व / Tax & revenue", r"राजस्व|आयकर|मूल्य अभिवृद्धि कर|भन्सार|अन्तःशुल्क|कर निर्धारण"),
    ("सेवा / Service & employment", r"बढुवा|अवकाश|नियुक्ति|सेवा सर्त|सेवाबाट हटाएको|बर्खास्त|श्रम|पारिश्रमिक|उपदान"),
    ("कम्पनी / Company & commercial", r"कम्पनी|शेयर|बिमा|बीमा|दामासाही"),
    ("निर्वाचन / Elections", r"निर्वाचन"),
    ("नागरिकता / Citizenship", r"नागरिकता"),
    ("वन/वन्यजन्तु / Forest & wildlife", r"वन्यजन्तु|गैंडा|खाग|बाघ|वन पैदावार|वन ऐन|काठ(?!माड)"),
    ("हातहतियार / Arms & explosives", r"हातहतियार|खरखजाना|विस्फोटक"),
    ("गाली बेइज्जती / Defamation", r"गाली\s*बेइज्जती|मानहानि"),
    ("विद्युतीय कारोबार / Cyber crime", r"विद्युतीय\s*कारोबार|साइबर"),
    ("सवारी / Vehicle accident", r"सवारी\s*ज्यान|सवारी दुर्घटना|सवारी तथा यातायात"),
    ("अदालतको अवहेलना / Contempt", r"अवहेलना|अपहेलना"),
    ("वातावरण / Environment", r"वातावरण|प्रदूषण"),
    ("मौलिक हक / Fundamental rights", r"मौलिक\s*हक|मौलिक अधिकार|मानव अधिकार"),
    ("बन्दीप्रत्यक्षीकरण / Habeas corpus", r"बन्दी\s*प्रत्यक्षीकरण"),
    ("उत्प्रेषण / Certiorari", r"उत्प्रेषण"),
    ("परमादेश / Mandamus", r"परमादेश"),
    ("प्रतिषेध / Prohibition", r"प्रतिषेध"),
    ("अधिकारपृच्छा / Quo warranto", r"अधिकार\s*पृच्छा"),
    ("कुटपिट/अङ्गभङ्ग / Assault", r"कुटपिट|अङ्गभङ्ग|अंगभंग|घाउचोट"),
    ("सार्वजनिक अपराध / Public offence", r"सार्वजनिक अपराध|सार्वजनिक शान्ति"),
]
CATEGORIES = [(label, re.compile(rx)) for label, rx in CATEGORIES]

# --- case-type label: the मुद्दा line decides; a headnote word alone is only a guess, marked "uncertain"
# Extra terms trusted only on the मुद्दा line (too common elsewhere: "अंश" is also "अंशतः", partly).
SUBJECT_ONLY = {"अंशबण्डा / Partition": r"^अंश|अंश\s*(?:दपोट|नामसारी|दर्ता|मुद्दा|पाउँ|पाऊँ)|^बण्डा",
                "कर्तव्य ज्यान / Murder": r"ज्यान,?कर्तव्य",
                "उत्प्रेषण / Certiorari": r"सरसियोररि|सरसिओररि|उत्प्रषण|उत्प्रेषण्को",   # old or misprinted spellings of certiorari
                "वन/वन्यजन्तु / Forest & wildlife": r"^वन।?$"}
# a मुद्दा line that is only this word names the field, not the exact offence (murder, attempt, accidental killing):
# the label is given but marked uncertain (basis "subject-unclear")
BARE_SUBJECT = {"कर्तव्य ज्यान / Murder": r"^(?:[0-9०-९]+[-‐-―]?)?(?:ज्यान|खुन)।?$"}
# Categories that only make sense on one side; a headnote guess may not contradict the court's own case type.
CRIMINAL_ONLY = re.compile(r"Rape|Murder|Narcotics|trafficking|laundering|Theft|Robbery|Kidnapping|Arms|Assault|"
                           r"Public offence|Cyber|Vehicle|Domestic violence|Marriage offences")
CIVIL_ONLY = re.compile(r"Partition|Inheritance|Land|Contract|Lending|Divorce|Company")
SITE_FAMILY = {"सरकारवादी फौजदारी": "criminal", "दुनियावादी फौजदारी": "criminal", "दुनियाबादी देवानी": "civil"}
_F_CATS = None


def _folded_cats():
    """CATEGORIES (and the subject-only extras) folded like tags.fold, spaces dropped: so "बहु बिवाह",
    "कर्तब्य ज्यान" and "वन्दीप्रत्यक्षीकरण" match the patterns written as "बहुविवाह", "कर्तव्य", "बन्दी"."""
    global _F_CATS
    if _F_CATS is None:
        from .tags import fold
        f = lambda rx: re.compile(re.sub(r"\\s[*+]|\s+", "", fold(rx)))
        _F_CATS = [(label, f(rx.pattern), f(SUBJECT_ONLY[label]) if label in SUBJECT_ONLY else None)
                   for label, rx in CATEGORIES]
    return _F_CATS


def categorize(subject, headnotes, site_case_type=None):
    """(categories, basis): basis "subject" when the मुद्दा line names the matter, "subject-unclear" when it names
    only the broad field ("ज्यान"), "headnote" when the label is
    only guessed from a word in the headnotes (shown as uncertain), None when nothing fits."""
    from .tags import fold
    squash = lambda s: re.sub(r"\s+", "", fold(s or ""))
    subj = re.sub(fold(r"[-‐-―]+(?=प्रत्यक्ष)"), "", squash(subject))   # "बन्दी–प्रत्यक्षीकरण" is one word
    for label, rx in BARE_SUBJECT.items():
        if re.match(fold(rx), subj):
            return [label], "subject-unclear"
    cats = [label for label, rx, extra in _folded_cats() if rx.search(subj) or (extra and extra.search(subj))]
    if cats:
        return cats, "subject"
    text = squash(headnotes)
    fam = SITE_FAMILY.get(site_case_type or "")
    cats = [label for label, rx, _ in _folded_cats() if rx.search(text)
            and not (fam == "criminal" and CIVIL_ONLY.search(label)) and not (fam == "civil" and CRIMINAL_ONLY.search(label))]
    return (cats[:3], "headnote") if cats else ([], None)

PROCEDURES = [  # (label, regex over the opening paragraph), first hit wins
    ("मुद्दा दोहोर्‍याई / Review leave", r"दोहोर्[‍]?्?[याइ]|दोहोर्‍याई|दोहोर्याई|दोहोर्‍याइ"),
    ("पुनरावलोकन / Revision", r"पुनरावलोकन"),
    ("साधक / Confirmation (saadhak)", r"साधक"),
    ("रिट / Writ", r"रिट\s*निवेदन|धारा\s*(?:46|133|144|23|88|32)\b"),
    ("पुनरावेदन / Appeal", r"पुनरावेदन"),
    ("निवेदन / Petition", r"निवेदन"),
]
PROCEDURES = [(label, re.compile(rx)) for label, rx in PROCEDURES]
CODE_PROC = {"WO": "रिट / Writ", "WH": "रिट / Writ", "WS": "रिट / Writ", "WC": "रिट / Writ", "WF": "रिट / Writ",
             "RV": "पुनरावलोकन / Revision", "RE": "मुद्दा दोहोर्‍याई / Review leave",
             "RC": "साधक / Confirmation (saadhak)", "RB": "साधक / Confirmation (saadhak)",
             "CR": "पुनरावेदन / Appeal", "CI": "पुनरावेदन / Appeal", "FN": "निवेदन / Petition",
             "MS": "निवेदन / Petition", "LE": "निवेदन / Petition", "NF": "निवेदन / Petition"}
# DF / CF / RF (full-bench registers) say which bench heard it, not how the case came to court: the bench comes
# from nkp.gov.np's own इजलास tag (nkp/bench.py), so they give no procedure here

# doctrine / principle keywords (Nepali) -> tag
DOCTRINES = [
    ("प्राकृतिक न्याय", r"प्राकृतिक\s*न्याय"),
    ("सुनुवाइको मौका", r"सुनुवाइको\s*(?:मौका|अवसर)|सुनुवाईको\s*(?:मौका|अवसर)|सफाइको मौका"),
    ("कानूनको शासन", r"कानूनको\s*शासन|कानुनको\s*शासन"),
    ("शंकाको सुविधा", r"शङ्काको\s*सुविधा|शंकाको\s*सुविधा|benefit of doubt"),
    ("प्रमाणको भार", r"प्रमाणको\s*भार|burden of proof"),
    ("शंकारहित प्रमाण", r"शङ्कारहित|शंकारहित|शंकाभन्दा पर|beyond reasonable doubt"),
    ("दोहोरो खतरा", r"दोहोरो\s*खतरा|double jeopardy"),
    ("वैध अपेक्षा", r"वैध\s*अपेक्षा|legitimate expectation"),
    ("स्वच्छ सुनुवाइ", r"स्वच्छ\s*सुनुवा[इई]|fair trial|fair hearing"),
    ("अदालतको अधिकारक्षेत्र", r"अधिकारक्षेत्र|क्षेत्राधिकार|jurisdiction"),
    ("हदम्याद", r"हदम्याद|हद म्याद|limitation"),
    ("हकदैया", r"हकदैया|locus standi"),
    ("वैकल्पिक उपचार", r"वैकल्पिक\s*उपचार|alternative remedy"),
    ("सार्वजनिक सरोकार", r"सार्वजनिक\s*सरोकार|public interest"),
    ("पीडितको हक", r"पीडितको\s*(?:हक|अधिकार)|victim"),
    ("बालबालिकाको सर्वोत्तम हित", r"सर्वोत्तम\s*हित|best interest"),
    ("लैङ्गिक समानता", r"लैङ्गिक|लैंगिक|gender"),
    ("समानताको हक", r"समानताको\s*हक|समानताको अधिकार|equality"),
    ("मनसाय (mens rea)", r"आपराधिक\s*मनसाय|mens rea"),
    ("परिस्थितिजन्य प्रमाण", r"परिस्थितिजन्य|circumstantial"),
    ("स्वीकारोक्ति/साबिती", r"साबिती|स्वीकारोक्ति|confession"),
    ("विशेषज्ञ राय", r"विशेषज्ञ|expert opinion|forensic|फरेन्सिक|DNA"),
    ("मृत्युकालीन घोषणा", r"मृत्युकालीन|dying declaration"),
    ("आत्मरक्षा", r"आत्मरक्षा|self[- ]defen[cs]e"),
    ("सजाय निर्धारण", r"सजाय\s*निर्धारण|sentencing"),
    ("नजिरको बाध्यात्मकता", r"नजिरको\s*(?:बाध्यात्मक|पालना)|stare decisis|precedent"),
    ("व्याख्या (interpretation)", r"व्याख्या|interpretation"),
    ("प्रशासकीय स्वविवेक", r"स्वविवेक|discretion"),
    ("अन्तरिम आदेश", r"अन्तरिम\s*आदेश"),
    ("मौलिक हकको प्रचलन", r"मौलिक\s*हक"),
    ("सम्पत्तिको हक", r"सम्पत्तिको\s*हक"),
    ("निजी गोपनीयता", r"गोपनीयता|privacy"),
    ("राज्यको दायित्व", r"राज्यको\s*दायित्व"),
    ("बिगो/क्षतिपूर्ति", r"क्षतिपूर्ति|compensation"),
    ("पुनर्स्थापकीय न्याय", r"पुनर्स्थापकीय|restorative"),
]
DOCTRINES = [(t, re.compile(rx, re.I)) for t, rx in DOCTRINES]

SEED_ACTS = [
    "नेपालको संविधान", "नेपालको अन्तरिम संविधान, 2063", "नेपाल अधिराज्यको संविधान, 2047",
    "मुलुकी अपराध संहिता, 2074", "मुलुकी फौजदारी कार्यविधि संहिता, 2074", "मुलुकी देवानी संहिता, 2074",
    "मुलुकी देवानी कार्यविधि संहिता, 2074", "फौजदारी कसुर (सजाय निर्धारण तथा कार्यान्वयन) ऐन, 2074",
    "न्याय प्रशासन ऐन, 2073", "न्याय प्रशासन ऐन, 2048", "प्रमाण ऐन, 2031", "सरकारी मुद्दासम्बन्धी ऐन, 2049",
    "लागू औषध (नियन्त्रण) ऐन, 2033", "मानव बेचबिखन तथा ओसारपसार (नियन्त्रण) ऐन, 2064",
    "भ्रष्टाचार निवारण ऐन, 2059", "सम्पत्ति शुद्धीकरण (मनी लाउन्डरिङ) निवारण ऐन, 2064", "विशेष अदालत ऐन, 2059",
    "अख्तियार दुरुपयोग अनुसन्धान आयोग ऐन, 2048", "बैङ्किङ कसुर तथा सजाय ऐन, 2064", "बालबालिकासम्बन्धी ऐन, 2075",
    "बालबालिकासम्बन्धी ऐन, 2048", "घरेलु हिंसा (कसुर र सजाय) ऐन, 2066", "स्थानीय सरकार सञ्चालन ऐन, 2074",
    "निजामती सेवा ऐन, 2049", "श्रम ऐन, 2074", "आयकर ऐन, 2058", "मूल्य अभिवृद्धि कर ऐन, 2052", "भन्सार ऐन, 2064",
    "कम्पनी ऐन, 2063", "करार ऐन, 2056", "भूमिसम्बन्धी ऐन, 2021", "मालपोत ऐन, 2034", "राष्ट्रिय निकुञ्ज तथा वन्यजन्तु संरक्षण ऐन, 2029",
    "वन ऐन, 2076", "वन ऐन, 2049", "हातहतियार खरखजाना ऐन, 2019", "विद्युतीय कारोबार ऐन, 2063", "नेपाल नागरिकता ऐन, 2063",
    "सवारी तथा यातायात व्यवस्था ऐन, 2049", "सर्वोच्च अदालत नियमावली, 2074", "सर्वोच्च अदालत नियमावली, 2049",
    "जबरजस्ती करणीको महल", "मुलुकी ऐन",
]
STOP_LEAD = {"वा", "उक्त", "सोही", "ऐ.", "ऐ", "साबिकको", "तत्कालीन", "प्रचलित", "सम्बन्धित", "यो",
             "यस", "उल्लिखित", "माथि", "देहायको", "सो", "मा", "को", "ले", "बमोजिम", "अनुसार", "भनी", "भन्ने",
             "पनि", "समेत", "नै", "हो", "छ", "थियो", "गरी", "गर्ने", "भएको", "रहेको", "अन्तर्गत", "विपरीत",
             "जारी", "कानून", "कानुन", "प्रस्तुत", "गर्दा", "हुँदा", "भने", "भन्ने", "त्यस्तै", "यस्तै", "साथै", "एवम्", "एवं", "अर्थात्", "गर्नुपर्ने", "हुने", "गरेको", "भनी", "अनि", "कायम"}


STOP_SUFFIX = ("को", "ले", "मा", "लाई", "बाट", "दा", "गरी", "भएको", "रहेको", "छ", "हो", "पाइन्छ", "नु", "ने", "दै")


def act_key(name):
    n = norm(name)
    n = re.split(r"\s*को\s+(?:दफा|धारा|नियम|अनुसूची)|को\s*महल", n)[0]
    n = n.split("।")[-1].strip(" ,।-")
    n = re.sub(r"^[^" + DEV + r"]+", "", n)          # stray ")" etc.
    m = re.match(r"^(.*?)[\s,]*(\d{4})$", n)
    if m:
        n = "%s, %s" % (m.group(1).strip(" ,"), m.group(2))
    n = re.sub(r"\s+", " ", n)
    n = n.replace("मुलुकी अपराध (संहिता) ऐन", "मुलुकी अपराध संहिता").replace("बैंकिङ", "बैङ्किङ").replace("लागु औषध", "लागू औषध")
    return n


ACT_END_RX = re.compile(r"(?:विनियमावली|नियमावली|संहिता(?!\)?\s*ऐन)|ऐन|संविधान)(?:(?![ऀ-ॿ])|(?=को(?![ऀ-ॿ])))(?:\s*,?\s*[(]?\d{4}(?!\d)[)]?)?")
ACT_LEAD_RX = re.compile(r"^(?:तत्काल\s*(?:प्रचलित|विद्यमान)|तत्कालीन|तत्कालिन|साविकको|साबिकको|साविक|साबिक|प्रचलित)\s+")
ACT_SECTION_RX = re.compile(r"(?:(?<![ऀ-ॿ])(?:(?:उप)?दफा|धारा|खण्ड|अनुसूची|नियम)(?:को)?(?![ऀ-ॿ])|(?<![ऀ-ॿ])नं(?![ऀ-ॿ])\.?"
                            r"|महल(?:को)?(?![ऀ-ॿ])|\d\)?\s*,|\)\s*,)\s*")


def rel_act_names(line):
    """The act names written on one "सम्बद्ध कानून" line: one line may list several acts and their sections."""
    out = []
    for part in re.split(r"§|\s/\s|;", line):
        part = re.sub(r"^\s*(?:\(?[\d]{1,2}\)|[\d]{1,2}\s*[.)])\s*", "", part.strip(" ,।-–"))
        part = re.sub(r"(?<![ऀ-ॿ])मु\s*\.\s*ऐन", "मुलुकी ऐन", part)
        pos = 0
        for m in ACT_END_RX.finditer(part):
            name = part[pos:m.end()]
            pos = m.end()
            # text between two names ("…, दफा 2, 3, स्थानीय प्रशासन ऐन, 2028"): keep only what follows the section list
            cut = [c for c in ACT_SECTION_RX.finditer(name) if len(name[c.end():].split()) >= 2]
            if cut:
                name = name[cut[-1].end():]
            name = re.sub(r"^(?:[\d\s,.()क-ह]{0,6}[,)]\s*|(?:को|का|र|तथा|एवम्|एवं|साथै|ऐ\.)\s+)+", "", name.strip(" ,।.-–"))
            if name.count("(") > name.count(")"):
                name = name.rsplit("(", 1)[-1] if name.count("(") == 1 else name
            k = act_key(ACT_LEAD_RX.sub("", name))
            if k.count(")") > k.count("("):
                k = k.rstrip(")").strip()
            if k == "संविधान" or (k and len(k.split()[0]) > 1 and not re.match(r"^(?:ऐन|नियमावली|विनियमावली|संहिता|सम्बन्धी|संबन्धी|नियन्त्रण|सो|सोही|उक्त|यस)(?![ऀ-ॿ])", k)):
                out.append(k)
    return out


# ---------------------------------------------------------------- parsing helpers
def article_lines(art):
    """Turn the judgement div into clean lines (one per paragraph)."""
    for br in art.find_all("br"):
        br.replace_with("\n")
    for tag in art.find_all(["p", "div", "li", "tr", "h1", "h2", "h3", "h4", "table"]):
        tag.append("\n")
    raw = art.get_text("")
    lines = []
    for ln in raw.split("\n"):
        ln = norm(ln)
        if not ln:
            continue
        # legacy pages split lines at commas/parentheses - glue tiny fragments back
        if lines and (re.fullmatch(r"[,.;:)(\-–।]+\s*\(?", ln) or ln[0] in ",;:)" or lines[-1].endswith(("(", ","))):
            lines[-1] = (lines[-1] + " " + ln).replace(" ,", ",").replace("( ", "(")
            continue
        lines.append(ln)
    return lines


# misspelt or uncommon labels printed on the source pages (नि.नं. 4679 "बिन्तिपत्रवाला", 7297 "निवदेक", 1836 "निवेदीका" …).
# Only used to recognise the party line: the label and name are still shown exactly as the page writes them.
PETITIONER_VARIANTS = (r"पुनरावलोकन\s*निवेदनकर्ता|निवेदनकर्ता|[बव]िन्त[िी]?(?:\s*पत्र)?(?:\s*प्रस्तुत)?\s*(?:वाला|कर्ता)|[बव]िन्त[िी]?\s*पत्र|"
                       r"रिट\s*निवेद[िी]का|निवेद[िी]का|निबेदिका|निवदेक|निवदक|निबेदेक|निवेदनक|निवेदन(?=\s*[:ः])|"
                       r"पुनरावेद[िी]का|पुनरवेदिका|पुरावेदक|पुनरावेक|पुनावेदक|पनरावेदक|पुनराबेदक|पुनरावेदेक|पुनरावेद(?=\s*/)|अपिलबाट|अपलाट|"
                       # 2026-12-09: contempt reporter (4605, 8076), "वेदकः" (8203, page typo of निवेदक), "रिट :" (6639)
                       r"प्रतिवेदक|^वेदक(?=\s*[:ः])|रिट(?=\s*[:ः])")
RESPONDENT_VARIANTS = (r"पंत्यर्थी|प्रत्यथी|प्रत्यार्थी|"
                       # 2026-12-09: spellings found on pages with no respondent shown (4508, 7571, 1692, 6345, 6349, 1405,
                       # 1412, 6039, 6122, 6776, 855, 110, 333, 4656); "प्रतिरक्षी" is the old writ word for respondent
                       r"प्रत्येर्थी|प्रत्यर्र्थी|प्रत्यर्थि|प्रतिरक्षी|प्रत्यक्र्षी|प्रत्यक्षी|विपक्षि|विपक्षीत|विपक्षीको|"
                       r"पिपक्षी|विपाक्षी|विघपक्षी|बिपक्ष(?![क-ॿ])|विपक्ष(?![क-ॿ])|प्र\.\s*विपक्षी")
NEUTRAL_VARIANTS = r"प्रतीवादी|प्रतिबादी|बादी|बादि|वादि|लिखित\s*जवाफ\s*(?:प्रस्तुत\s*)?कर्ता|उजुरकर्ता|रिपोर्टवाला|पक्ष(?![क-ॿ])|रिट(?=\s*[,/])|झगडि[याी]+"
OLD_PETITIONER = PETITIONER_VARIANTS + r"|अपीलाट|अपिलाट|अपीलबाट|उजुरवाला|निबेदक|पुनरावेदिका|पुनरावेदन(?=\s*/)"   # 2015-2041 issues
OLD_RESPONDENT = r"रेस्पो[ण्नडेन्टट]+|विपक्ष(?=\s*,)|" + RESPONDENT_VARIANTS
ROLE_WORDS = (r"(?:पुनरावेदक|प्रत्यर्थी|निवेदक|विपक्षी|बिपक्षी|वादी|प्रतिवादी|पुनरावलोकनकर्ता|उजुरीकर्ता|"
              r"रिट निवेदक|प्रतिउत्तरकर्ता|याचिकाकर्ता|अपिलार्थी|" + OLD_PETITIONER + "|" + OLD_RESPONDENT + "|" + NEUTRAL_VARIANTS + ")")
# a run of role words ("पुनरावेदक/प्रतिवादी", "अपीलाट, वादी"); on font-garbled 2076-2082 pages "/" became "र"
# ("पुनरावेदकरप्रतिवादी", "पुनरावेदक र वादी") and ":" became "स्" ("निवेदक स् <name>")
_RW = ROLE_WORDS + r"(?:हरु|हरू)?"
ROLE_RUN = r"(?:रिट\s*/\s*)?" + _RW + r"(?:(?:\s*(?:र\s*/?|/|,)\s*|\s+|)" + _RW + r")*"
GARBLED_SEP_RX = re.compile(r"^(" + ROLE_RUN + r")\s*स्(?![क-ह])\s*(?=\S)")   # not "निवेदिका स्थायी …" (नि.नं. 5087)
NOSEP_RX = re.compile(r"^(" + ROLE_RUN + r")\s+(\S.{5,})$")
ROLE_JOIN_RX = re.compile(r"(?<=[ऀ-ॿ])\s*र\s*/?\s*(?=" + ROLE_WORDS + ")")


def fix_party_line(l):
    """Repair a font-garbled party label ("पुनरावेदकरप्रतिवादी स् <name>") to "पुनरावेदक/प्रतिवादी: <name>"."""
    l = ROLE_TYPO_RX.sub(lambda m: m.group(1), l)  # "प्रत्यर्थीं वादीः" (stray anusvara on the page, e.g. नि.नं. 8846)
    m = re.match("^" + ROLE_RUN, l)
    if m:   # "पुनरावेदकरवादीः" / "पुनरावेदकवादी :" / "निवेदकहरु :" / "रिट/निवेदक :" -> "पुनरावेदक/वादी:" etc.
        toks = re.findall(ROLE_WORDS, m.group(0).replace("रिट/", "रिट "))
        if toks and (len(toks) > 1 or toks[0] != m.group(0)):   # no toks: a label read only with what follows it ("निवेदन :")
            l = "/".join(toks) + l[m.end():]
    m = GARBLED_SEP_RX.match(l)
    if m:
        l = m.group(1) + ": " + l[m.end():]
    return l


def nosep_party(l):
    """'निवेदक मोरङ जिल्ला … बस्ने X' (no separator): (role, name). Only trusted next to "विरुद्ध"."""
    m = NOSEP_RX.match(l)
    if not m or re.search(r"तर्फ", l[:40]):
        return None
    return ROLE_JOIN_RX.sub("/", m.group(1)).strip(), m.group(2).strip()
# role label then a separator. Pages use ":" / "：", the Devanagari visarga "ः" (most 2051-2070 issues),
# a dash ("निवेदक- ...", older issues) or a stray "M" (a mis-encoded colon on some 2071 pages).
PARTY_RX = re.compile(r"^(" + ROLE_WORDS + r"(?!(?!ः)[ऀ-ॿ])[^:：ः]{0,40}?)\s*[:：ः]\s*(.*)$")  # not "पुनरावेदकीय"
PARTY_DASH_RX = re.compile(r"^(" + ROLE_WORDS + r"(?:\s*/\s*" + ROLE_WORDS + r")*)\s*(?:[-–]+|\sM)\s+(\S.*)$")
# a role heading alone on its line ("पुनरावेदक" / "प्रत्यर्थी"), with the party's details on the next line
ROLE_ALONE_RX = re.compile(r"^(" + ROLE_WORDS + r"(?:\s*/\s*" + ROLE_WORDS + r")*)\s*[।.\-–]?$")
ROLE_TYPO_RX = re.compile(r"^(प्रत्यर्थी|वादी|प्रतिवादी|विपक्षी|बिपक्षी)ं")
PARTY_CONT_RX = re.compile(r"^(?:ऐ\.|श्री\s)|[बव]स्ने|जिल्ला|कार्यालय|मन्त्रालय|सचिवालय|अदालत|सरकार|आयोग|समिति|परिषद|"
                           r"बैङ्क|बैंक|संस्थान|प्राधिकरण|विभाग|निगम|लिमिटेड|लि\.")
ANY_SEP_RX = re.compile(r"^([^:：ः]{1,40}?)\s*[:：ः]\s*(\S.*)$")


def split_party(l):
    """(role, name) if the line is a party line, else None."""
    m = PARTY_RX.match(l) or PARTY_DASH_RX.match(l)
    if not m or not m.group(2).strip() or re.search(r"तर्\S*फ", m.group(1)):
        return None  # counsel lines ("वादी तर्फबाटः") and empty labels are not parties
    return m.group(1).strip(), m.group(2).strip()
AGAINST_WORD = r"[बव]िर[ुू](?:द्ध|ध्द|द्घ|द्व|द्द|[4४](?![\d०-९]))"   # "बिरुद्व" / "विरुद्द" / "विरु4" (7233, 6256, 6261): page typos
AGAINST_RX = re.compile(r"^(" + AGAINST_WORD + r")\s*$")
# Old pages put more on the party's own line: "निवेदक : X, विरुद्ध" and "विपक्षी : Y, मुद्दा : हद फुकाई पाउँ"
# (नि.नं. 24) or "…, विषय : उत्प्रेषण…". Neither the "विरुद्ध" nor the मुद्दा/विषय line is part of the party.
SUBJECT_HEAD = r"(?:मुद्दा|मुद्धा|विषय|बिषय)\s*[:ःः\-–—]"
SUBJECT_LINE_RX = re.compile(r"^" + SUBJECT_HEAD)
INLINE_SUBJECT_RX = re.compile(r"(?:\s*[,।]\s*|\s+)" + SUBJECT_HEAD + r".*$")
INLINE_AGAINST_RX = re.compile(r"(?:^|[\s,]+)" + AGAINST_WORD + r"\s*[।.]?\s*$")


def party_tail(l):
    """(line without a trailing मुद्दा/विषय part or "विरुद्ध", whether it ended with "विरुद्ध")."""
    l = INLINE_SUBJECT_RX.sub("", l)
    m = INLINE_AGAINST_RX.search(l)
    if m:
        return l[:m.start()].rstrip(" ,"), True
    return l, False
COUNSEL_RX = re.compile(r"^(?:[^:ः]{0,50}(?:तर्फबाट|तर्फवाट|तर्फबाटः)\s*(?:[:ः]|स्)|अवलम्बित|अवलम्वित|सम्बद्ध\s*कानून\s*[:ः])")
# not headnote text: counsel lines in any separator ("निवेदकका तर्फबाट M", "निवेदकतर्फः"), the reference blocks, and the
# bare heading that opens the judgement itself
HEAD_COUNSEL_RX = re.compile(r"^[^।]{0,90}?तर्(?:फ|\S{0,2}फ)(?:बाट|वाट)?\s*(?:[:ःः]|स्(?!\S)|M(?![A-Za-z])|[-–]+(?=\s|$))")
HEAD_REFS_RX = re.compile(r"^(?:अवलम्[बव]ित|सम्बद्ध\s*कानून)")
BODY_START_RX = re.compile(r"^(?:आदेश|फैसला)\s*(?:[:ःः]|M)?\s*[-–:]*\s*$|^(?:आदेश|फैसला)\s+(?=न्या\s*\.)")
# left-over lower-court bench lists and counsel continuations
NOT_HEADNOTE_RX = re.compile(r"तहमा\s*(?:फैसला|निर्णय|आदेश)\s*गर्ने\s*(?:[:ःः–-]|M(?![A-Za-z]))|^[^।]{0,90}?तर्\S{0,3}फ(?:बाट|वाट)?\s*(?:[:ःः]|स्(?!\S)|M(?![A-Za-z])|[-–])")
CASENO_RX = re.compile(r"^(?:\d{2,4}\s*[-–]\s*[A-Za-z" + DEV + r"्]{2,5}\s*[-–]\s*\d{3,5})")
PRAKARAN_RX = re.compile(r"^\(?\s*(?:प्रकरण|प्र\s*\.)\s*नं\.?\s*([\d\s,.रतथा-]+|[\d\s,.रतथा-]*देखि[\d\s,.]+)\)?\s*\.?$")
CITE_RX = re.compile(
    r"ने\s*\.?\s*का\s*\.?\s*प\s*\.?[\s,.:;।-]*(?:साल\s*)?(\d{4})[\s,.:;।-]*(?:साल)?[\s,.:;।-]*"
    r"(?:(?:अङ्क|अंक|अं\s*\.|अ\s*\.)[\s,.:;।-]*(\d{1,2})[\s,.:;।-]*)?"
    r"(?:नि\s*\.?\s*नं\s*\.?|निर्णय\s*नं\s*\.?|नि\.\s*न\.)[\s,.:;।#-]*(\d{2,5})")
CITE_LOOSE_RX = re.compile(r"ने\s*\.?\s*का\s*\.?\s*प\s*\.?[^।\n]{0,40}?(?:नि\s*\.?\s*नं\s*\.?|निर्णय\s*नं\s*\.?)[\s,.:;#-]*(\d{3,5})")
JUDGE_RX = re.compile(r"न्यायाधीश|न्यायमूर्ति")
# the lower-court benches listed under the parties ("शुरु फैसला गर्ने : मा.जि.न्या. श्री …",
# "पुनरावेदन फैसला गर्ने", "सर्वोच्च अदालतबाट आदेश गर्ने") - bench information, never part of a headnote
BENCH_HEAD_RX = re.compile(r"^\s*((?:शुरु|शुरू|सुरु|सुरू)\S*|पुनरावेदन|पुनरावेदक|पुनरावदेन|सर्वोच्च\s*अदालत\S*|उच्च\s*अदालत\S*|जिल्ला\s*अदालत\S*|"
                           r"विशेष\s*अदालत\S*|(?:यस\s*)?(?:अदालत\S*\s*)?(?:संयुक्त|पूर्ण|विशेष|एकल|वृहत्|बृहत्)?\s*इजला\S*|यस\s*अदालत\S*|यस\s*अघि|अघि|मूल|प्रारम्भिक)?"
                           r"\s*(?:मुद्दा\s*)?(?:तह\S*\s*|अदालत\S*\s*)?(?:फैसला|निर्णय|आदेश|फैसल)\s*(?:गर्ने|गर्नेः|गर्नेहरू)")
BENCH_REST_RX = re.compile(r"\s*(?:न्यायाधीश\S*|अधिकारी\S*)?\s*(?:[:ःः–-]|$|मा\s*\.|श्री|माननीय|प्रशासक|प्रमुख|का\s*\.\s*जि)"
                           r"|\s*\(?[^।()]{0,40}\)?\s*[:ःः]")      # "… गर्ने ललितपुर जिल्ला अदालतः", "… गर्ने (विशेष अदालत):"
# "शुरु सिरहा जिल्ला अदालतः मा.न्या. श्री …", "शुरु फैसला–मा.न्या. श्री …"
BENCH_START_RX = re.compile(r"^\s*(?:शुरु|शुरू|सुरु|सुरू)\S*[\s:ःः–-].{0,60}?(?:मा\s*\.|श्री|न्या\s*\.)")
BENCH_COURT_RX = re.compile(r"^\s*(?:शुरु|शुरू|सुरु|सुरू)\S*\s*(?:अदालत|तह)\S*\s*[:ःः][\s:ःः–-]*$")   # "शुरु अदालतः–"
BENCH_JUDGE_RX = re.compile(r"^\s*मा\s*\.\s*(?:जि\s*\.\s*)?न्या\s*\.?\s*श्री")   # "मा.जि.न्या. श्री X पुनरावेदन अदालत पाटन :– …"
SC_BENCH_RX = re.compile(r"^\s*सर्वोच्च\s*अदालत\S*\s*,?\s*(?:संयुक्त|पूर्ण|विशेष|एकल|डिभिजन|वृहत्|बृहत्)?\s*(?:इजलास|इजलाश|बेञ्च|बेन्च)\S*\s*(?:[:ः]|मा\s|$)")
# 2026-12-08: not the "नियम २" inside "नियम ९१ को उपनियम २" (that is नियम 91(2), group 3); "७७ख.(२)" with the
# full stop before the bracket is 77ख(2)
# 2026-12-16: the letter of a section number ("18क"), and not the first letter of a word typed without a space:
# "47बमोजिम" is 47 (it was read as 47ब), "69को" is 69 (not 69क), "32र 107" is 32 and 107; "18कबमोजिम" is still 18क
SEC_LETTER = (r"(?:(?!र)[क-ह](?=(?:खण्ड?|को|का|की|ले|लाई|मा|बाट|बमोजिम|अनुसार|अन्तर्गत|समेत|द्वारा|सँग|संग|सम्म|भन्दा|विपरीत|तर्फ)*"
              r"(?:[^ऀ-ॣॱ-ॿ]|$)))?")   # "24घ1" keeps its घ
PROV_RX = re.compile(r"(?<!उप)(?<!उप )(दफा|धारा|नियम|अनुसूची)\s*-?\s*(\d+" + SEC_LETTER + r"(?:\.?\s*\(\s*[\d" + DEV + r"]{1,3}\s*\))?)"
                     r"(?:\s*(?:को|का)\s*उप\s*(?:दफा|धारा|नियम)\s*\(?\s*(\d{1,3})(?!\d)(?:\s*\))?)?")


# "…ऐन, 2049 को अनुसूची", "नेपालको संविधानको अनुसूची": the law's name right before a schedule
SCHED_AFTER_LAW_RX = re.compile(r"(?:ऐन|संहिता|नियमावली|विनियमावली|संविधान|नियमहरू|नियमहरु)\s*,?\s*(?:\(?\d{2,4}\)?)?\s*(?:को|का|की)?\s*$")


def prov_num(m):
    """The section number of a PROV_RX match as the app writes it: "91(2)", "77ख(2)"."""
    num = re.sub(r"[\s.]", "", m.group(2))
    if m.group(3) and "(" not in num:
        num += "(%s)" % m.group(3)
    return num


# 2026-12-17: rules numbered chapter.rule ("नि.से.नि., 2021 को नियम 10.1(5)", "विनियम 11.3.5"): नियम 10.1, not नियम 10
_DEC = r"\d{1,2}(?:\.\d{1,2})+(?![\d।/])"
DEC_RX = re.compile(r"(" + _DEC + r")(?:\s*\(\s*([\d" + DEV + r"]{1,3})\s*\)|\s*को\s*उप\s*(?:नियम|दफा)\s*\(?\s*(\d{1,3})(?!\d)(?:\s*\))?)?")
# the number itself in brackets, right after the law's name: "नागरिकता ऐन, 2020 को दफा (3क)", "ऐनको दफा (9)(1)".
# Only there: "दफा 65 को दफा (1)" and "13 नं. को देहाय दफा (1)" are sub-sections (2026-12-17)
BRACKET_RX = re.compile(r"(?<![" + DEV + r"])(दफा|धारा|नियम)\s*\(\s*(\d{1,3}\s*(?:(?!र)[क-ह])?)\s*\)(?!\s*\d)"
                        r"(?:\s*\(\s*([\d" + DEV + r"]{1,3})\s*\)|\s*(?:को|का)\s*उप\s*(?:दफा|धारा|नियम)\s*\(?\s*(\d{1,3})(?!\d)(?:\s*\))?)?")


def prov_refs(text):
    """Every "दफा / धारा / नियम / अनुसूची N" in the text, in order: [(start, end, kind, number, dec)]. dec is (end, number)
    when the number goes on with a point ("10.1(5)"); pick_num() says which of the two it is once the law is known."""
    out = []
    for m in PROV_RX.finditer(text):
        dec = None
        d = DEC_RX.match(text, m.start(2)) if m.group(1) != "अनुसूची" else None
        if d:
            sub = d.group(2) or d.group(3)
            dec = (d.end(), d.group(1) + ("(%s)" % sub if sub else ""))
        out.append((m.start(), m.end(), m.group(1), prov_num(m), dec))
    for m in BRACKET_RX.finditer(text):
        if SCHED_AFTER_LAW_RX.search(text[max(0, m.start() - 40):m.start()]):
            sub = m.group(3) or m.group(4)
            out.append((m.start(), m.end(), m.group(1), re.sub(r"\s", "", m.group(2)) + ("(%s)" % sub if sub else ""), None))
    return sorted(out, key=lambda x: x[:2])


# the same the other way round, as older judgements write it: "प्रधान न्यायालय ऐनको 30 दफा", "सोही ऐनको 21 दफाले" (2026-12-18)
REV_REF_RX = re.compile(r"(ऐन|संहिता|नियमावली|विधान|सवाल|संविधान)(?:\s*,?\s*(?:19|20)\d\d)?\s*(?:को|का)\s+(?:को\s+)?"
                        r"((\d{1,3}(?:(?!र)[क-ह](?![" + DEV + r"]))?)\s*(?:नं\.?\s*)?(दफा|धारा|नियम)(?!ावली)(?!\s*-?\s*\(?\d)"
                        r"(?:\s*को\s*(?:\(\s*([\d" + DEV + r"]{1,3})\s*\)\s*उप\s*(?:दफा|धारा|नियम)|उप\s*(?:दफा|धारा|नियम)\s*\(\s*([\d" + DEV + r"]{1,3})\s*\)))?)")


def rev_refs(line):
    """[(start, end, kind, number, True for a सवाल's)] for every "…ऐनको 30 दफा"."""
    out = []
    for m in REV_REF_RX.finditer(line):
        sub = m.group(5) or m.group(6)
        out.append((m.start(2), m.end(2), m.group(4), m.group(3) + ("(%s)" % sub if sub else ""), m.group(1) == "सवाल"))
    return out


def pick_num(ref, law):
    """(end, number) of a prov_refs() item under this law. A नियमावली or विनियमावली numbers its rules 10.1; an act's
    "दफा 8.1" is दफा 8 (its sub-section 1), as before. With no law known, the word नियम decides."""
    from .seclink import RULES_RX
    start, end, kind, num, dec = ref
    if dec and (RULES_RX.search(law) if law else kind == "नियम"):
        return dec
    return end, num


MAHAL_RX = re.compile(r"([" + DEV + r"]+(?:\s[" + DEV + r"]+)?)\s*(?:को|सम्बन्धी)\s*महलको\s*(\d+[क-ह]?(?:\s*\(\d\))?)\s*(?:नं|नम्बर)")
# a colon between two letters is the visarga typed as ":" ("अन्त:शुल्क नियमावली"); without it the name was cut to
# "शुल्क नियमावली", a law that doesn't exist (2026-12-08, नि.नं. 10423)
_NAME_CH = r"(?:[" + DEV + r"()]|(?<=[" + DEV + r"]):(?=[" + DEV + r"]))"
ACT_GENERIC_RX = re.compile(r"((?:" + _NAME_CH + r"+\s){0,6}" + _NAME_CH + r"*(?:ऐन|संहिता|नियमावली))\s*,?\s*(\d{4})")


def name_from_party(s):
    s = s.strip(" ।")
    parts = re.split(r"\s(?:को|का|की)\s", s)
    tail = parts[-1] if parts else s
    tail = re.sub(r"^(?:वर्ष|बर्ष)\s*\d+\s*", "", tail)
    return tail if len(tail) <= 60 else tail[:60] + "…"


def bs_to_ad(bs):
    m = re.match(r"(\d{4})\D(\d{1,2})\D(\d{1,2})", norm(bs or ""))
    if not m:
        return None
    try:
        import nepali_datetime
        return nepali_datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).to_datetime_date().isoformat()
    except Exception:
        return None


class ActFinder:
    def __init__(self, known):
        # longest first so "मुलुकी अपराध संहिता, 2074" wins over "मुलुकी ऐन"
        self.known = sorted({act_key(k) for k in known if k}, key=len, reverse=True)
        self.patterns = []
        for k in self.known:
            base = re.escape(k).replace(r"\ ", r"\s*").replace(",", ",?")
            base = re.sub(r",\?\\s\*(\d{4})", r",?\\s*\1?", base)  # year optional
            # "लागू औषध (नियन्त्रण) ऐन" is also written without brackets and with the other vowel or ब/व
            base = base.replace(r"\(", r"\(?\s*").replace(r"\)", r"\s*\)?")
            base = re.sub("[ूुीिवब]", lambda m: {"ू": "[ूु]", "ु": "[ूु]", "ी": "[ीि]", "ि": "[ीि]",
                                                  "व": "[वब]", "ब": "[वब]"}[m.group(0)], base)
            self.patterns.append((k, re.compile(base)))

    def nearest(self, text, end):
        """Act mentioned closest before position `end` (within ~120 chars)."""
        start = max(0, end - 140)
        if start:
            sp = text.find(" ", start)
            start = sp + 1 if 0 <= sp < end else start
        window = text[start:end]
        best, best_pos = None, -1
        for k, rx in self.patterns:
            for m in rx.finditer(window):
                if m.end() > best_pos:
                    best, best_pos = k, m.end()
        if best:
            return best
        g = None
        for m in ACT_GENERIC_RX.finditer(window):
            g = m
        if g:
            toks = g.group(1).split()
            keep = []
            for w in reversed(toks):
                if keep and (w in STOP_LEAD or "।" in w or w.endswith(STOP_SUFFIX)):
                    break
                keep.insert(0, w)
            while keep and (keep[0] in ("र", "तथा") or keep[0].count(")") > keep[0].count("(")):
                keep.pop(0)
            joined = " ".join(keep)
            if joined.count(")") > joined.count("("):
                cut = joined.index(")") + 1
                keep = joined[cut:].split()
            if keep and len(keep) <= 7 and len(keep) >= 2:
                return act_key(" ".join(keep) + ", " + g.group(2))
        return None


# older pages put the number first: "प्रधान न्यायालय ऐनको 39 दफा", "सवालको 1 दफाको उपदफा (स)"
PROV_REV_RX = re.compile(r"(ऐन|संहिता|नियमावली|विधान|सवाल|संविधान)(?:को|का)\s*(\d+[क-ह]?)\s*(?:नं\.?\s*)?(दफा|धारा|नियम)(?!ावली)"
                         r"(?:को\s*उप\s*(?:दफा|धारा|नियम)\s*\(\s*([\d" + DEV + r"]{1,3})\s*\))?")


def extract_provisions(text, finder, decided=None, notes=None):
    """(provisions, acts). Laws are read by nkp/lawfind.py (with or without the year written; `decided` = the
    decision year, BS, picks the version when no year is written, and those picks go into `notes`).
    The older year-only finder is the fallback for names not on the known list."""
    from . import brackets, lawfind, lawnames, seclink, treaty
    text = brackets.reading(text)      # a few judgements have "12(2)" as "12920"
    sc = lawfind.load().scan(text, decided)
    provs, acts = [], []
    last_act = None

    treaties = treaty.find(text)

    def act_at(pos, kind, num=""):
        if kind == "धारा":
            # "यातना विरूद्धको महासन्धिको धारा 13": the instrument right before it, or nothing when it isn't a known one;
            # never the treaty or constitution named before that (2026-12-17, नि.नं. 11494)
            got = treaty.article(text, pos, treaties)
            if got is not None:
                return got[0].name if got[0] and treaty.has_article(got[0], num) else None
        a = sc.nearest(pos, kind=kind) or lawnames.right(finder.nearest(text, pos) or "")
        if a in treaty.BY_NAME:
            s, e, t = next((x for x in reversed(treaties) if x[1] <= pos and x[2].name == a), (0, pos, treaty.BY_NAME[a]))
            if seclink.SENT_END_RX.search(text, e, pos) or not treaty.has_article(t, num):
                return None            # named in an earlier sentence: whose धारा this is can't be told
        if not a and kind == "धारा" and re.search(r"संविधान", text[max(0, pos - 60):pos]):
            a = "नेपालको संविधान"
        return a

    found = []
    for ref in prov_refs(text):
        start, _, kind, num, _ = ref
        pre = text[max(0, start - 25):start]
        if kind == "अनुसूची":
            # only right after the law's own name ("…नियमावली, 2050 को अनुसूची 2"): "तलवमानको अनुसूची 2" is a
            # government decision's schedule, and "उक्त ऐनको अनुसूची" only a probable reading (2026-12-08)
            act = act_at(start, kind) if SCHED_AFTER_LAW_RX.search(text[max(0, start - 40):start]) else None
        elif re.search(r"(?:ऐ\.|सोही|उक्त|सो)\s*(?:ऐनको|संहिताको|नियमावलीको)\s*$", pre) and last_act:
            act = last_act
        else:
            act = act_at(start, kind, num)
        if act and not seclink.fits(act, kind):     # a constitution has no दफा, an ऐन no नियम: don't guess
            act = None
        if act:
            last_act = act
            found.append((start, act, kind, pick_num(ref, act)[1]))
    for m in PROV_REV_RX.finditer(text):
        act = sc.nearest(m.end(1) + 3) or lawnames.right(finder.nearest(text, m.end(1) + 3) or "")
        if act:
            num = m.group(2) + ("(%s)" % m.group(4) if m.group(4) else "")
            found.append((m.start(), act, m.group(3), num))
    if treaties:
        # a treaty's articles are the ones the judgement viewer links to it, so the two always agree: every number of
        # "धारा 2, 3 र 5", and "… धारा 7 मा …, धारा 9 मा …" of the treaty under discussion (2026-12-18, नि.नं. 11494)
        from . import textmarks
        lines, at = text.split("\n"), [0]
        for line in lines:
            at.append(at[-1] + len(line) + 1)
        laws = sorted({a for _, a, _, _ in found} | {t.name for _, _, t in treaties})
        read = [(at[x["line"]] + x["start"], x["name"]) for x in textmarks.law_spans(lines, laws, [], None, None, decided)
                if x["kind"] == "sec" and not x.get("unclear") and x["name"].partition(" — ")[0] in treaty.BY_NAME]
        mine = {p for p, _ in read}
        found = [f for f in found if f[1] not in treaty.BY_NAME and f[0] not in mine]
        found += [(p, n.partition(" — ")[0], "धारा", n.partition(" — धारा ")[2]) for p, n in read]
    for _, act, kind, num in sorted(found):
        acts.append(act)
        provs.append("%s — %s %s" % (act, kind, num))
    # a law the judgement names without citing a section still counts (constitutions: nkp/constitution.py)
    acts.extend(n for n in sc.laws() if not lawfind.CONST_RX.search(n))
    if notes is not None:
        for n in set(acts):
            if n in sc.notes:
                notes[n] = sc.notes[n]
    # मुलुकी ऐन by महल and नं., "अ.बं. / अ.वं. 202 नं." included, read as the judgement viewer reads them (2026-12-16)
    from . import mahal
    chapters = mahal.cited(text)
    if chapters:
        acts.append("मुलुकी ऐन")
        provs.extend(chapters)
    return provs, acts


def parse(cid, html, listing=None, site_tags=None, finder=None):
    soup = BeautifulSoup(html, "html.parser")
    out = {"id": cid}
    h1 = soup.select_one("h1.post-title")
    title = norm(h1.get_text(" ", strip=True)) if h1 else ""
    m = re.match(r"निर्णय\s*नं\s*[.:#]*\s*#?\s*(\d+)\s*[-–]\s*(.*)", title)
    out["decision_no"] = int(m.group(1)) if m else None
    out["subject"] = (m.group(2) if m else title).strip()
    ed = {}
    for sp in soup.select("#edition-info span"):
        t = norm(sp.get_text(" ", strip=True))
        if ":" in t:
            k, v = t.split(":", 1)
            ed[k.strip()] = v.strip()
    out["nkp_volume"] = int(ed["भाग"]) if ed.get("भाग", "").isdigit() else None
    out["nkp_year"] = int(ed["साल"]) if ed.get("साल", "").isdigit() else (listing or {}).get("nkp_year")
    out["nkp_month_name"] = ed.get("महिना")
    out["nkp_issue"] = int(ed["अंक"]) if ed.get("अंक", "").isdigit() else (listing or {}).get("nkp_month")
    out["pub_order"] = (out["nkp_year"] or 0) * 12 + (out["nkp_issue"] or 0)
    meta = soup.select_one(".post-meta")
    mt = norm(meta.get_text(" ", strip=True)) if meta else ""
    dm = re.search(r"मिति\s*[:：]?\s*(\d{4}[/।.-]\d{1,2}[/।.-]\d{1,2})", mt)
    out["decision_date_bs"] = dm.group(1).replace("।", "/").replace(".", "/") if dm else (listing or {}).get("decision_date_bs")
    out["decision_date_ad"] = bs_to_ad(out["decision_date_bs"])
    vm = re.findall(r"\d+", mt)
    out["views"] = int(vm[-1]) if len(vm) >= 4 else None

    art = soup.find("div", id=re.compile(r"^faisala_detail"))
    lines = article_lines(art) if art else []
    text = "\n".join(lines)
    out["full_text"] = text

    # header region = before first counsel / precedent line
    head_end = next((i for i, l in enumerate(lines) if COUNSEL_RX.search(l)), min(len(lines), 40))
    head = lines[:head_end]

    # bench
    bench = None
    for l in head[:6] + [(listing or {}).get("bench_tag") or ""]:
        if "इजलास" in l or "बेञ्च" in l or "बेन्च" in l:
            bench = l.split(",")[-1].strip()
            break
    out["bench"] = bench                       # as printed in the judgement
    # the broad family comes from nkp.gov.np's own इजलास tag when there is one (nkp/bench.py), else from the line
    from .bench import family
    out["bench_en"] = family((listing or {}).get("bench_tag")) or bench_label(bench)

    # judges (lines before the date line)
    judges = []
    for l in head[:12]:
        if "मिति" in l and judges:
            break
        if JUDGE_RX.search(l) and "श्री" in l and "जिल्ला" not in l and "उच्च" not in l:
            name = l.split("श्री", 1)[1].strip(" ।,")
            name = re.sub(r"^(?:डा\.?|डा)\s*", "", name)
            if name and len(name) < 50:
                judges.append(name)
    out["judges"] = judges

    # case numbers, parties, headnotes
    case_nos, parties, principles, buf = [], [], [], []
    seen_party = prev_party = False
    pending_role = None
    in_bench = False
    has_sect = any(l.startswith("§") for l in head)  # headnotes are marked with §, so other lines near the parties are parties
    in_refs = False
    for li, l in enumerate(head):
        l = fix_party_line(l)
        if prev_party or split_party(l):
            l = party_tail(l)[0]     # "X, विरुद्ध" / "Y, मुद्दा : …" on the party's own line (नि.नं. 24)
            if not l:
                prev_party = False
                continue
        if seen_party and (buf or principles) and BODY_START_RX.match(l):
            break                    # the judgement itself starts here
        if seen_party and (HEAD_COUNSEL_RX.match(l) or HEAD_REFS_RX.match(l)):
            if buf:
                principles.append({"text": " ".join(buf), "paras": ""})
                buf = []
            in_refs, prev_party = True, False
            continue
        if in_refs:
            if not PRAKARAN_RX.match(l) and (len(l) < 130 or l.startswith("§")) and (l.startswith("§") or "।" not in l
                                                                                      or re.search(r"नि\s*[.।]\s*नं|ने\s*[.।]\s*का", l)):
                continue             # cited precedents and statutes listed under those headings
            in_refs = False
        if CASENO_RX.match(l):
            c = l.split()[0]
            c = c.replace("ऋच्", "CR").replace("–", "-")
            if c not in case_nos:
                case_nos.append(c)
            continue
        ra = ROLE_ALONE_RX.match(l)
        if ra:
            r = ra.group(1).strip()
            if prev_party and r not in parties[-1]["role"]:
                parties[-1]["role"] += "/" + r  # "पुनरावेदक- name" then "प्रतिवादी": a qualifier
            elif not prev_party:
                pending_role = pending_role + "/" + r if pending_role else r  # heading alone; the party's details follow on the next line
            prev_party = False
            continue
        sp = split_party(l)
        if not sp and (pending_role or AGAINST_RX.match(head[li - 1] if li else "")
                       or AGAINST_RX.match(head[li + 1] if li + 1 < len(head) else "")):
            sp = nosep_party(l)  # "निवेदक मोरङ जिल्ला …" right before/after "विरुद्ध"
        if pending_role and not sp and not AGAINST_RX.match(l):
            am = ANY_SEP_RX.match(l)  # e.g. "पेटवोलीबाट वुझिएकोः <name>" under a "पुनरावेदक" heading
            if am:
                sp = (pending_role, am.group(2).strip())
        elif pending_role and sp and not sp[0].startswith(pending_role):
            sp = (pending_role + "/" + sp[0], sp[1])  # "प्रत्यर्थी" then "वादीः <name>"
        pending_role = None
        if sp:
            seen_party = prev_party = True
            parties.append({"role": sp[0], "name": sp[1]})
            continue
        bh = BENCH_HEAD_RX.match(l) if seen_party else None
        if bh and not BENCH_REST_RX.match(l[bh.end():]):
            bh = None                # "पुनरावेदन अदालतले फैसला गर्ने क्रममा …" is a sentence, not a heading
        if seen_party and "।" not in l[:-2] and len(l) < 300 and (
                (bh and (bh.group(1) or len(l) < 40) and (
                    not (buf or principles)         # once headnotes have started, only a plain heading or a line of names
                    or (len(l) < 120 and re.search(r"[:ःः–-]\s*$|श्री", l))
                    or not l[bh.end():].strip(" :ःः–-।")))                    # the heading alone on its line
                or BENCH_COURT_RX.match(l)
                or (not buf and BENCH_START_RX.match(l))
                or (not buf and not principles and SC_BENCH_RX.match(l))      # "सर्वोच्च अदालत संयुक्त इजलासः मा.न्या.श्री …"
                or (not buf and BENCH_JUDGE_RX.match(l))):
            # a bench line ("शुरु फैसला गर्ने", "पुनरावेदन तहमा फैसला गर्नेः", …): never headnote text.
            # It can come before the headnotes or after them; end any headnote being read.
            if buf:
                principles.append({"text": " ".join(buf), "paras": ""})
                buf = []
            in_bench = True
            prev_party = False
            continue
        if in_bench and not buf and not l.startswith("§") and len(l) < 150 and "।" not in l and not PRAKARAN_RX.match(l):
            continue                 # the names under a bench heading ("मा.जि.न्या. श्री …", "जिल्ला प्रशासन कार्यालय, नवलपरासी")
        in_bench = False
        if (prev_party and not buf and not principles and not AGAINST_RX.match(l) and not l.startswith("§")
                and not PRAKARAN_RX.match(l) and not SUBJECT_LINE_RX.match(l)
                and not re.search(r"^शुरु|^शुरू|फैसला\s*गर्ने|निर्णय\s*गर्ने|गर्ने\s*[:ः]|मिति|न्या\s*\.|न्यायाधीश|न्यायमूर्ति|इजलास|बेञ्च|सदस्य\s*श्री|"
                               r"राय\s*बाझ|रायबाझ|मुद्दा\s*छिन्ने|[:ःः]\s*[–—-]*\s*$", l)
                and (has_sect or (len(l) < 100 and PARTY_CONT_RX.search(l)))):
            # further parties of the same side listed one per line ("प्रत्यर्थीः X" then "Y", "Z"):
            # without this they were read as the start of the first headnote
            parties.append({"role": parties[-1]["role"], "name": l.strip(" ।")})
            continue
        prev_party = False
        if AGAINST_RX.match(l) or not seen_party:
            continue
        pk = PRAKARAN_RX.match(l)
        if pk:
            if buf:
                principles.append({"text": " ".join(buf), "paras": norm(pk.group(1)).strip(" ,")})
                buf = []
            continue
        if l.startswith("§"):
            if buf:
                principles.append({"text": " ".join(buf), "paras": ""})
            buf = [l.lstrip("§ ").strip()]
            continue
        if SUBJECT_LINE_RX.match(l):
            continue
        buf.append(l)
    if buf:
        principles.append({"text": " ".join(buf), "paras": ""})
    principles = [p for p in principles if len(p["text"]) > 25 and not NOT_HEADNOTE_RX.search(p["text"])]
    # older pages list several parties on one line: "विपक्षी : X । : Y । : Z ।" -> X, Y, Z
    parties = [dict(p, name=x.strip(" ,")) for p in parties
               for x in re.split(r"\s*(?:।\s*[:ः]|[:ः](?=\s*श्री\s))\s*", p["name"]) if x.strip(" ,।")] or parties
    out["case_numbers"] = case_nos
    out["parties"] = parties
    out["institutions"] = institutions.extract(parties)
    out["principles"] = principles

    # relied precedents block + citations anywhere in text
    cites = {}
    ctext = brackets.reading(text).replace("।", ".")  # some pages write ने।का।प। नि।नं।
    for m in CITE_RX.finditer(ctext):
        dn = int(m.group(3))
        cites.setdefault(dn, {"year": int(m.group(1)), "issue": int(m.group(2)) if m.group(2) else None,
                              "decision_no": dn})
    for m in CITE_LOOSE_RX.finditer(ctext):
        dn = int(m.group(1))
        cites.setdefault(dn, {"year": None, "issue": None, "decision_no": dn})
    cites.pop(out["decision_no"], None)
    out["cited"] = sorted(cites.values(), key=lambda c: c["decision_no"])

    # statutes: the "सम्बद्ध कानून" block + section/article references in text
    rel_acts = []
    try:
        i = next(i for i, l in enumerate(lines) if l.startswith("सम्बद्ध कानून"))
        for l in lines[i + 1:i + 15]:
            if re.match(r"^(सुरू|सुरु|पुनरावेदन|फैसला|आदेश|तथ्य|न्या\.|मा\.)", l) or "तहमा" in l:
                break
            if re.search(r"ऐन|संहिता|संविधान|नियमावली", l) and len(l) < 250:
                rel_acts.extend(rel_act_names(l))
    except StopIteration:
        pass
    finder = finder or ActFinder(SEED_ACTS + rel_acts)
    dy = re.match(r"(\d{4})", out["decision_date_bs"] or "")
    notes = {}
    provs, acts = extract_provisions(text, finder, int(dy.group(1)) if dy else out["nkp_year"], notes)
    out["acts"] = sorted(set(rel_acts + acts))
    out["act_notes"] = {a: n for a, n in notes.items() if a in out["acts"] and a not in rel_acts}
    pc = Counter(provs)
    out["provisions"] = [p for p, _ in pc.most_common()]

    # categories, procedure, doctrines
    out["categories"], out["category_basis"] = categorize(out["subject"], " ".join(p["text"] for p in principles),
                                                          (site_tags or {}).get("mudda_type"))

    proc = None
    codes = [re.search(r"-([A-Z]{2})-", c) for c in case_nos]
    codes = [c.group(1) for c in codes if c]
    opening = ""
    for l in lines:
        if re.match(r"^(?:प्र\.\s*|का\.\s*मु\.\s*प्र\.\s*)?न्या\.\s*\S[^:ः]{0,40}[:ः]", l):
            opening = l[:600]
            break
    for label, rx in PROCEDURES:
        if rx.search(opening):
            proc = label
            break
    if not proc and codes:
        proc = CODE_PROC.get(codes[0])
    if not proc and re.search(r"रिट", out["subject"] + " " + " ".join(head[:12])):
        proc = "रिट / Writ"
    out["procedure"] = proc

    ptext = " ".join(p["text"] for p in principles)
    tags = [t for t, rx in DOCTRINES if rx.search(ptext)]
    for eng in re.findall(r"\(([A-Za-z][A-Za-z &'\-]{6,60})\)", ptext):
        e = eng.strip().lower()
        if len(e.split()) >= 2 and e not in tags:
            tags.append(e)
    from .tags import clean_principle_tags
    out["principle_tags"] = clean_principle_tags(tags, ptext)

    site_tags = site_tags or {}
    out["site_case_type"] = site_tags.get("mudda_type")
    out["site_outcome"] = site_tags.get("faisala_type")
    return out


# ":" is the visarga ः typed as a colon ("अन्त:शुल्क" = "अन्तःशुल्क"), 2026-12-08
CANON_MAP = str.maketrans({"व": "ब", "ी": "ि", "ू": "ु", "ष": "स", "श": "स", "ँ": "ं", "(": None, ")": None,
                           " ": None, ",": None, "्": None, "‍": None, ":": "ः"})


def canon(name):
    """Loose key so spelling variants of the same act collapse together."""
    n = name.replace("ङ्", "ं").replace("ञ्", "ं").replace("न्", "न").replace("ण्", "ं")
    return n.translate(CANON_MAP)


def unify_acts(cases):
    """Rewrite act names in acts/provisions to the most common spelling of each act."""
    votes = {}
    for o in cases:
        for a in o["acts"]:
            votes.setdefault(canon(a), Counter())[a] += 1
    best = {k: c.most_common(1)[0][0] for k, c in votes.items()}
    # Only spellings of the same name are unified. A shorter name is never replaced by a longer one that ends with it:
    # that put words on judgements which never wrote them ("मालपोत ऐन, 2034" became "नदेखिई मालपोत ऐन, 2034").
    for o in cases:
        o["acts"] = sorted({best.get(canon(a), a) for a in o["acts"]})
        provs = []
        for p in o["provisions"]:
            a, _, sec = p.partition(" — ")
            q = "%s — %s" % (best.get(canon(a), a), sec)
            if q not in provs:
                provs.append(q)
        o["provisions"] = provs


def unify_judges(cases):
    votes = {}
    for o in cases:
        for j in o["judges"]:
            votes.setdefault(canon(j), Counter())[j] += 1
    best = {k: c.most_common(1)[0][0] for k, c in votes.items()}
    for o in cases:
        o["judges"] = list(dict.fromkeys(best.get(canon(j), j) for j in o["judges"]))


def unify_institutions(cases):
    votes = {}
    for o in cases:
        for i in o["institutions"]:
            votes.setdefault(canon(i["name"]), Counter())[i["name"]] += 1
    best = {k: c.most_common(1)[0][0] for k, c in votes.items()}
    for o in cases:
        for i in o["institutions"]:
            i["name"] = best.get(canon(i["name"]), i["name"])


def related_acts(html):
    """Act names listed under 'सम्बद्ध कानून' (used to build the act gazetteer)."""
    soup = BeautifulSoup(html, "html.parser")
    art = soup.find("div", id=re.compile(r"^faisala_detail"))
    if not art:
        return []
    lines = article_lines(art)
    out = []
    for i, l in enumerate(lines):
        if l.startswith("सम्बद्ध कानून"):
            for x in lines[i + 1:i + 15]:
                if re.match(r"^(सुरू|सुरु|पुनरावेदन|फैसला|आदेश|तथ्य|न्या\.|मा\.)", x) or "तहमा" in x:
                    break
                if re.search(r"ऐन|संहिता|संविधान|नियमावली", x) and len(x) < 250:
                    out.extend(rel_act_names(x))
            break
    return out


JSON_FIELDS = ["case_numbers", "judges", "parties", "categories", "principles", "principle_tags", "acts",
               "provisions", "cited", "institutions"]
COLS = ["id", "decision_no", "subject", "nkp_volume", "nkp_year", "nkp_month_name", "nkp_issue", "pub_order",
        "decision_date_bs", "decision_date_ad", "views", "bench", "bench_en", "case_numbers", "judges", "parties",
        "site_case_type", "site_outcome", "categories", "procedure", "principles", "principle_tags", "acts",
        "provisions", "cited", "institutions", "full_text", "search_blob", "category_basis"]


def run(con=None):
    con = con or db.connect()
    rows = con.execute("SELECT id, html FROM raw WHERE status=200").fetchall()
    print("Extracting features from %d judgements..." % len(rows))
    htmls = {r["id"]: db.unpack(r["html"]) for r in rows}
    gazetteer = Counter()
    for h in htmls.values():
        gazetteer.update(set(related_acts(h)))
    finder = ActFinder(SEED_ACTS + list(gazetteer))
    listing = {r["id"]: dict(r) for r in con.execute("SELECT * FROM listing")}
    tagmap = {}
    for r in con.execute("SELECT id, kind, value FROM site_tags"):
        tagmap.setdefault(r["id"], {})[r["kind"]] = r["value"]
    parsed = []
    for cid, h in htmls.items():
        try:
            parsed.append(parse(cid, h, listing.get(cid), tagmap.get(cid), finder))
        except Exception as e:  # keep going; report
            print("  ! parse failed for %s: %s" % (cid, e))
    from . import garbled
    unify_acts(parsed)
    unify_judges(parsed)
    unify_institutions(parsed)
    con.execute("DELETE FROM cases WHERE id < 1000000")     # the court-website ones stay (nkp/scweb/importer.py)
    for o in parsed:
        blob = " ".join([o["subject"] or "", " ".join(o["case_numbers"]), " ".join(o["judges"]),
                         " ".join(o["categories"]), o["procedure"] or "", o["bench"] or "", o["bench_en"] or "",
                         o["site_case_type"] or "", o["site_outcome"] or "", " ".join(o["principle_tags"]),
                         " ".join(i["name"] for i in o["institutions"]),
                         o["full_text"], brackets.english(o["full_text"]), garbled.english(o["full_text"])])
        o["search_blob"] = norm(blob).lower()
        vals = [json.dumps(o[c], ensure_ascii=False) if c in JSON_FIELDS else o.get(c) for c in COLS]
        con.execute("INSERT OR REPLACE INTO cases(%s) VALUES (%s)" % (",".join(COLS), ",".join("?" * len(COLS))), vals)
    con.commit()
    from . import flags, namecites, sections
    sections.sync(con)               # the sections listed are the ones the judgement viewer links
    namecites.sync(con)              # cases cited by the parties' names instead of a decision number
    flags.apply(con)
    n = con.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    print("Stored %d cases." % n)
    return n


def store(con, o):
    from . import garbled
    blob = " ".join([o["subject"] or "", " ".join(o["case_numbers"]), " ".join(o["judges"]),
                     " ".join(o["categories"]), o["procedure"] or "", o["bench"] or "", o["bench_en"] or "",
                     o["site_case_type"] or "", o["site_outcome"] or "", " ".join(o["principle_tags"]),
                     " ".join(i["name"] for i in o["institutions"]), o["full_text"], brackets.english(o["full_text"]), garbled.english(o["full_text"])])
    o["search_blob"] = norm(blob).lower()
    vals = [json.dumps(o[c], ensure_ascii=False) if c in JSON_FIELDS else o.get(c) for c in COLS]
    con.execute("INSERT OR REPLACE INTO cases(%s) VALUES (%s)" % (",".join(COLS), ",".join("?" * len(COLS))), vals)


def extract_ids(con, ids):
    """Quickly extract a few newly fetched cases without re-running the whole corpus."""
    known = set(SEED_ACTS)
    for (a,) in con.execute("SELECT acts FROM cases"):
        known.update(json.loads(a or "[]"))
    finder = ActFinder(list(known))
    tagmap = {}
    for r in con.execute("SELECT id, kind, value FROM site_tags"):
        tagmap.setdefault(r["id"], {})[r["kind"]] = r["value"]
    out = []
    for cid in ids:
        r = con.execute("SELECT html FROM raw WHERE id=? AND status=200", (cid,)).fetchone()
        if not r:
            continue
        lr = con.execute("SELECT * FROM listing WHERE id=?", (cid,)).fetchone()
        o = parse(cid, db.unpack(r["html"]), dict(lr) if lr else None, tagmap.get(cid), finder)
        store(con, o)
        out.append(o)
    con.commit()
    from . import namecites, sections
    sections.sync(con, [o["id"] for o in out])
    namecites.sync(con, [o["id"] for o in out])
    return out


def recategorize(con=None):
    """Recompute only the case-type labels (and the search text that includes them) from what is stored:
    no HTML parsing, no downloads. python -m nkp.extract --categories"""
    con = con or db.connect()
    rows = con.execute("SELECT id, subject, case_numbers, judges, procedure, bench, bench_en, site_case_type, "
                       "site_outcome, principle_tags, institutions, principles, full_text FROM cases").fetchall()
    changed = 0
    for r in rows:
        heads = " ".join(p.get("text") or "" for p in json.loads(r["principles"] or "[]"))
        cats, basis = categorize(r["subject"], heads, r["site_case_type"])
        blob = " ".join([r["subject"] or "", " ".join(json.loads(r["case_numbers"] or "[]")),
                         " ".join(json.loads(r["judges"] or "[]")), " ".join(cats), r["procedure"] or "",
                         r["bench"] or "", r["bench_en"] or "", r["site_case_type"] or "", r["site_outcome"] or "",
                         " ".join(json.loads(r["principle_tags"] or "[]")),
                         " ".join(i["name"] for i in json.loads(r["institutions"] or "[]")), r["full_text"] or ""])
        cur = con.execute("UPDATE cases SET categories=?, category_basis=?, search_blob=? WHERE id=? AND "
                          "(categories IS NOT ? OR category_basis IS NOT ?)",
                          (json.dumps(cats, ensure_ascii=False), basis, norm(blob).lower(), r["id"],
                           json.dumps(cats, ensure_ascii=False), basis))
        changed += cur.rowcount
    con.commit()
    if changed:                       # the search text was rebuilt: put the search-only aliases back
        from . import flags
        flags.apply(con)
    print("Re-labelled %d of %d cases." % (changed, len(rows)))
    return changed


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--categories" in sys.argv:
        recategorize()
    else:
        run()


SYN = {  # English search words -> Nepali equivalents (used by the app's search)
    "rape": "जबरजस्ती करणी", "murder": "ज्यान", "homicide": "ज्यान", "land": "जग्गा", "writ": "रिट",
    "appeal": "पुनरावेदन", "review": "दोहोर्‍याई", "drug": "लागु औषध", "narcotic": "लागु औषध",
    "trafficking": "बेचबिखन", "corruption": "भ्रष्टाचार", "bribe": "घुस", "theft": "चोरी", "fraud": "ठगी",
    "divorce": "सम्बन्ध विच्छेद", "partition": "अंश", "citizenship": "नागरिकता", "election": "निर्वाचन",
    "tax": "कर", "contract": "करार", "company": "कम्पनी", "bank": "बैङ्किङ", "constitution": "संविधान",
    "certiorari": "उत्प्रेषण", "mandamus": "परमादेश", "habeas": "बन्दीप्रत्यक्षीकरण", "kidnapping": "अपहरण",
    "forgery": "जालसाजी", "domestic violence": "घरेलु हिंसा", "money laundering": "सम्पत्ति शुद्धीकरण",
    "evidence": "प्रमाण", "witness": "साक्षी", "confession": "साबिती", "compensation": "क्षतिपूर्ति",
    "environment": "वातावरण", "child": "बालबालिका", "women": "महिला", "employment": "सेवा",
}
