"""'What is this case about?' tags, derived at request time (no database changes).

For every case:
  1. area of law  - procedure family (फौजदारी / देवानी / रिट ...) + its category
  2. 2-3 issue tags - a curated vocabulary of common Nepali legal issues and doctrines (English glosses),
                      matched spelling-tolerantly in the subject, the headnotes and the judgement text,
                      weighted by where they occur and how rare they are in the corpus; when the vocabulary
                      finds too little, distinctive key phrases from the headnote (TF-IDF over the corpus)
  3. the main law relied on (act + key section, short form)
  4. procedure + outcome
  5. signals: full / special bench, landmark (cited by N), departs from precedent

Built once for the whole database (a few seconds) and cached in data/cache, keyed on the database's
modification time, like the ratio analysis.
"""
import json
import math
import os
import re
import threading
from collections import Counter, defaultdict

from . import db, lawfind
from .bench import SITE_BENCH, display as bench_display

VERSION = "v15"

# ---------------------------------------------------------------- spelling-tolerant matching
_VOWELS = str.maketrans({"ी": "ि", "ू": "ु", "ॅ": "", "‌": "", "‍": "", "ँ": "ं", "व": "ब", "श": "स", "ष": "स"})
_NASAL = re.compile(r"[ङञणनम]्(?=[क-ह])")


def fold(s):
    """Fold the common spelling variants (ी/ि, ू/ु, ङ्ग/ंग, व/ब, श/ष/स, ँ/ं, ZWJ) so one pattern fits all."""
    return _NASAL.sub("ं", (s or "").translate(_VOWELS))


# label (Nepali), English gloss, alternatives separated by "|" (spaces are optional when matching)
VOCAB = [
    # ---- criminal law: offences and elements
    ("कर्तव्य ज्यान", "Murder", "कर्तव्य ज्यान|कर्तव्यज्यान"),
    ("भवितव्य", "Accidental death / culpable homicide", "भवितव्य"),
    ("ज्यान मार्ने उद्योग", "Attempted murder", "ज्यान मार्ने उद्योग"),
    ("मनसायपूर्वक हत्या", "Intentional killing", "मनसायपूर्वक ज्यान|जानीजानी ज्यान|ज्यान लिने मनसाय"),
    ("कर्तव्य ज्यानमा मतियार", "Accomplice to murder", "मतियार"),
    ("जबरजस्ती करणी", "Rape", "जबरजस्ती करणी|जबर्जस्ती करणी"),
    ("नाबालिका पीडित", "Minor victim", "नाबालिका|बालिकाउपर|बालिकालाई जबर"),
    ("करणीको उद्योग", "Attempted rape", "करणीको उद्योग"),
    ("हाडनाता करणी", "Incest", "हाडनाता"),
    ("अप्राकृतिक मैथुन", "Unnatural sex offence", "अप्राकृतिक मैथुन"),
    ("यौन दुर्व्यवहार", "Sexual harassment / abuse", "यौन दुर्व्यवहार|यौनजन्य|यौन हिंसा"),
    ("लागु औषध कारोबार", "Drug trafficking", "लागु औषध|लागू औषध|खैरो हिरोइन|ब्राउन सुगर|चरेस|गाँजा|अफिम"),
    ("मानव बेचबिखन", "Human trafficking", "मानव बेचबिखन|बेचबिखन|ओसारपसार"),
    ("अपहरण / शरीर बन्धक", "Kidnapping / hostage-taking", "अपहरण|शरीर बन्धक"),
    ("चोरी", "Theft", "चोरी"),
    ("डाँका", "Robbery", "डाँका"),
    ("ठगी", "Cheating / fraud", "ठगी"),
    ("किर्ते जालसाजी", "Forgery", "किर्ते|जालसाजी"),
    ("भ्रष्टाचार", "Corruption", "भ्रष्टाचार"),
    ("घुस / रिसवत", "Bribery", "घुस|रिसवत"),
    ("गैरकानूनी लाभ", "Illegal gain", "गैरकानूनी लाभ|गैरकानुनी लाभ|बदनियतपूर्वक"),
    ("अख्तियार दुरुपयोग", "Abuse of authority", "अख्तियारको दुरुपयोग|अख्तियार दुरुपयोग|अख्तियार दुरूपयोग"),
    ("सम्पत्ति शुद्धीकरण", "Money laundering", "सम्पत्ति शुद्धीकरण|मनी लाउन्डरिङ"),
    ("बैंकिङ कसुर", "Banking offence", "बैंकिङ कसुर|बैंकिङ कसूर|बैकिङ कसुर|बैंकिङ कारोबार"),
    ("चेक अनादर", "Dishonoured cheque", "चेक अनादर|चेक अनादार|खातामा रकम नभएको"),
    ("राजस्व चुहावट", "Revenue leakage / tax evasion", "राजस्व चुहावट|कर छली|कर छल"),
    ("भन्सार छली", "Customs evasion", "भन्सार छली|भन्सार महसुल छली|तस्करी"),
    ("हातहतियार खरखजाना", "Arms and ammunition", "हातहतियार|खरखजाना|विस्फोटक"),
    ("वन्यजन्तु / जैविक विविधता", "Wildlife / biodiversity", "वन्यजन्तु|गैंडाको खाग|बाघको छाला|पाटे बाघ|हात्तीको दाँत"),
    ("वन पैदावार", "Forest produce", "वन पैदावार|काठ चोरी|सरकारी वन"),
    ("घरेलु हिंसा", "Domestic violence", "घरेलु हिंसा"),
    ("बहुविवाह", "Bigamy", "बहुविवाह"),
    ("बालविवाह", "Child marriage", "बालविवाह|बाल विवाह"),
    ("बोक्सीको आरोप", "Witchcraft accusation", "बोक्सी"),
    ("जातीय छुवाछूत", "Caste discrimination / untouchability", "छुवाछूत|छुवाछुत|जातीय भेदभाव"),
    ("सवारी ज्यान", "Death by vehicle", "सवारी ज्यान|सवारी दुर्घटना|सवारी साधनले"),
    ("कुटपिट अङ्गभङ्ग", "Assault / grievous hurt", "कुटपिट|अंगभंग|घाउचोट"),
    ("गाली बेइज्जती", "Defamation", "गाली बेइज्जती|मानहानि"),
    ("अदालतको अवहेलना", "Contempt of court", "अदालतको अवहेलना|अवहेलना|अपहेलना"),
    ("विद्युतीय कारोबार कसुर", "Cyber crime", "विद्युतीय कारोबार|साइबर"),
    ("सार्वजनिक अपराध", "Public offence", "सार्वजनिक अपराध"),
    ("संगठित अपराध", "Organised crime", "संगठित अपराध"),
    ("कालोबजारी", "Black-marketing", "कालोबजारी|कालो बजारी"),
    ("खाद्य अपमिश्रण", "Food adulteration", "अपमिश्रण|खाद्य पदार्थ"),
    ("आत्महत्या दुरुत्साहन", "Abetment of suicide", "आत्महत्या"),
    ("भ्रूण हत्या / गर्भपात", "Abortion / foeticide", "गर्भपात|भ्रूण"),
    ("जीउ मास्ने बेच्ने", "Selling human beings (old law)", "जीउ मास्ने|जीउ बेच्ने"),
    ("राज्यविरुद्धको अपराध", "Offence against the State", "राज्यविरुद्धको अपराध|राजद्रोह|विद्रोह"),
    ("आगजनी", "Arson", "आगजनी|आगो लगाई"),
    ("लुटपाट", "Looting", "लुटपाट"),
    ("बलात् हरण", "Extortion / forcible taking", "जबरजस्ती असुल|फिरौती|चन्दा आतंक"),
    # ---- criminal law: liability, defences, sentencing
    ("आपराधिक मनसाय", "Mens rea", "आपराधिक मनसाय|अपराधिक मनसाय|mens rea"),
    ("आपराधिक कार्य", "Actus reus", "actus reus"),
    ("आत्मरक्षा", "Self-defence", "आत्मरक्षा|आत्म रक्षा|self defence|self-defence"),
    ("उत्तेजना", "Grave provocation", "उत्तेजना|रिस थाम्न नसकी"),
    ("मतियार / साथ", "Common intention / accomplice", "मतियार|मिलेमतो|साझा मनसाय|common intention"),
    ("दुरुत्साहन", "Abetment / incitement", "दुरुत्साहन|उक्साहट"),
    ("उद्योग", "Attempt", "उद्योग गरेको|अपराधको उद्योग"),
    ("मानसिक अस्वस्थता", "Insanity / mental illness", "मानसिक अस्वस्थ|मानसिक रोग|बहुला"),
    ("बालबालिका कसुरदार", "Juvenile offender", "बाल अपराधी|बाल सुधार गृह|बालबालिकाले गरेको कसुर|उमेर नपुगेको"),
    ("सजाय निर्धारण", "Sentencing", "सजाय निर्धारण|sentencing|सजाय तोक"),
    ("सजाय घटाउने", "Reduced sentence", "सजाय घटाई|कम सजाय|सजाय कम गर्|१८८ नं|188 नं|सजाय पाउने ठहर्याई घटी"),
    ("जन्मकैद", "Life imprisonment", "जन्मकैद|सर्वस्वसहित"),
    ("कैद बापत जरिवाना", "Fine in lieu of imprisonment", "कैद बापत|कैदबापत"),
    ("सजाय छुट / माफी", "Pardon / remission", "माफी|मिनाहा|सजाय छुट"),
    ("पीडितलाई क्षतिपूर्ति", "Victim compensation", "पीडितलाई क्षतिपूर्ति|पीडित क्षतिपूर्ति"),
    ("पीडितको हक", "Victims' rights", "पीडितको हक|पीडितको अधिकार"),
    ("पुनर्स्थापकीय न्याय", "Restorative justice", "पुनर्स्थापकीय|restorative"),
    ("दोहोरो खतरा", "Double jeopardy", "दोहोरो खतरा|double jeopardy|एकै कसुरमा दोहोरो"),
    ("मुद्दा फिर्ता", "Withdrawal of prosecution", "मुद्दा फिर्ता"),
    ("अनुसन्धानको त्रुटि", "Defective investigation", "अनुसन्धानको क्रममा त्रुटि|अनुसन्धान त्रुटिपूर्ण|अनुसन्धान अधिकारी"),
    ("पुर्पक्षका लागि थुना", "Pre-trial detention", "पुर्पक्षका लागि थुना|पुर्पक्षको लागि थुना|थुनामा राखी पुर्पक्ष"),
    ("धरौट / जमानत", "Bail", "जमानत|धरौटमा|धरौटीमा|तारेखमा राखी"),
    ("गैरकानूनी थुना", "Unlawful detention", "गैरकानूनी थुना|गैरकानुनी थुना|अवैध थुना"),
    ("यातना", "Torture", "यातना"),
    ("बेपत्ता", "Enforced disappearance", "बेपत्ता"),
    ("संक्रमणकालीन न्याय", "Transitional justice", "संक्रमणकालीन न्याय|सत्य निरूपण|मेलमिलाप आयोग"),
    ("कसुरको परिभाषा", "Definition of the offence", "कसुरको परिभाषा|कसुर गठन|कसुरको तत्व"),
    # ---- evidence
    ("प्रमाणको भार", "Burden of proof", "प्रमाणको भार|प्रमाण भार|burden of proof|प्रमाणित गर्ने भार"),
    ("शंकारहित प्रमाण", "Proof beyond reasonable doubt", "शंकारहित|शंकाभन्दा पर|beyond reasonable doubt|सबै शंकाभन्दा"),
    ("शंकाको सुविधा", "Benefit of the doubt", "शंकाको सुविधा|benefit of doubt|benefit of the doubt"),
    ("परिस्थितिजन्य प्रमाण", "Circumstantial evidence", "परिस्थितिजन्य|circumstantial"),
    ("साबिती / स्वीकारोक्ति", "Confession", "साबिती|स्वीकारोक्ति|confession|कसुरमा साबित"),
    ("कर्तव्य नबोलेको बयान", "Retracted confession", "अदालतमा इन्कार|अनुसन्धानमा साबित|बयानमा इन्कार"),
    ("मृत्युकालीन घोषणा", "Dying declaration", "मृत्युकालीन|dying declaration"),
    ("प्रत्यक्षदर्शी साक्षी", "Eyewitness", "प्रत्यक्षदर्शी|चश्मदिद|आँखाले देख्ने"),
    ("पीडितको भनाइ", "Victim's testimony", "पीडितको भनाइ|पीडितको बकपत्र|पीडितको कथन"),
    ("बकपत्र", "Testimony in court", "बकपत्र"),
    ("जाहेरी", "First information report", "जाहेरी"),
    ("मौकाको कागज", "On-the-spot statement", "मौकाको कागज|मौकामा कागज|घटनास्थल मुचुल्का"),
    ("लाश जाँच / शव परीक्षण", "Post-mortem", "शव परीक्षण|लास जाँच|लाश जाँच|पोष्टमार्टम|post mortem"),
    ("विशेषज्ञ राय", "Expert opinion", "विशेषज्ञको राय|विशेषज्ञ राय|expert opinion|मेडिकल रिपोर्ट"),
    ("फरेन्सिक / DNA", "Forensic / DNA evidence", "फरेन्सिक|forensic|DNA|डिएनए"),
    ("स्वास्थ्य परीक्षण", "Medical examination", "स्वास्थ्य परीक्षण|स्वास्थ्य जाँच|मेडिकल परीक्षण"),
    ("लिखत प्रमाण", "Documentary evidence", "लिखत प्रमाण|लिखतको प्रमाण|कागजी प्रमाण"),
    ("हस्ताक्षर / ल्याप्चे जाँच", "Signature / thumbprint verification", "ल्याप्चे|हस्ताक्षर विशेषज्ञ|सहीछाप"),
    ("प्रमाणको मूल्याङ्कन", "Appraisal of evidence", "प्रमाणको मूल्यांकन|प्रमाण मूल्यांकन|प्रमाणको विश्लेषण"),
    ("प्रमाण ग्राह्यता", "Admissibility of evidence", "प्रमाणमा लिन|ग्राह्य|admissib"),
    ("अनुमान", "Legal presumption", "कानूनी अनुमान|अनुमान गर्नुपर्ने|presumption"),
    ("चरित्र प्रमाण", "Character evidence", "चालचलन|पूर्व आचरण|चरित्र"),
    ("बरामदी", "Recovery of evidence", "बरामद"),
    ("प्रतिपरीक्षा", "Cross-examination", "जिरह|प्रतिपरीक्षा"),
    # ---- procedure and courts
    ("हदम्याद", "Limitation period", "हदम्याद|हद म्याद|limitation"),
    ("हकदैया", "Standing / locus standi", "हकदैया|locus standi|हक दैया"),
    ("क्षेत्राधिकार", "Jurisdiction", "क्षेत्राधिकार|अधिकारक्षेत्र|jurisdiction"),
    ("प्राङ्न्याय", "Res judicata", "प्रांन्याय|प्राङन्याय|प्राड्न्याय|प्राड न्याय|res judicata|प्रांगन्याय"),
    ("एउटै विषयमा दोहोरो मुद्दा", "Same matter litigated twice", "सोही विषयमा|एउटै विषयमा पटक पटक"),
    ("म्याद तामेली", "Service of summons", "म्याद तामेल|तामेली|समाह्वान"),
    ("सुनुवाइको मौका", "Right to be heard", "सुनुवाइको मौका|सुनुवाइको अवसर|सफाइको मौका|सफाई पेश गर्ने"),
    ("प्राकृतिक न्याय", "Natural justice", "प्राकृतिक न्याय|natural justice"),
    ("स्वच्छ सुनुवाइ", "Fair trial / hearing", "स्वच्छ सुनुवाइ|fair trial|fair hearing|निष्पक्ष सुनुवाइ"),
    ("पूर्वाग्रह", "Bias", "पूर्वाग्रह|bias"),
    ("आफ्नो मुद्दामा आफै न्यायाधीश", "No one judges own cause", "आफ्नो मुद्दामा आफै|nemo judex"),
    ("कारण सहितको निर्णय", "Reasoned decision", "कारणसहित|कारण सहित|आधार र कारण|reasoned decision"),
    ("फैसला कार्यान्वयन", "Execution of judgment", "फैसला कार्यान्वयन|फैसला बमोजिम कार्यान्वयन|बिगो भराउ"),
    ("मुद्दा दोहोर्याउने निस्सा", "Leave to re-hear", "दोहोर्याउने निस्सा|दोहोर्‍याउने|मुद्दा दोहोर्याई"),
    ("पुनरावलोकन", "Review of judgment", "पुनरावलोकन"),
    ("पुनरावेदन अनुमति", "Leave to appeal", "पुनरावेदन गर्ने अनुमति|पुनरावेदनको अनुमति"),
    ("साधक जाँच", "Confirmation reference", "साधक"),
    ("पूर्ण इजलासमा पेश", "Referral to full bench", "पूर्ण इजलासमा पेश|पूर्ण इजलासबाट|विशेष इजलासमा पेश"),
    ("तल्लो अदालतको फैसला बदर", "Lower court judgment quashed", "फैसला बदर|इन्साफ बदर"),
    ("पुनः इन्साफका लागि", "Remand for fresh decision", "पुनः इन्साफ|पुन: इन्साफ|पुनः निर्णय गर्नु|पुन: निर्णय"),
    ("नजिरको बाध्यात्मकता", "Binding precedent", "नजिरको बाध्यात्मक|बाध्यात्मक नजिर|नजिरको पालना|stare decisis|नजिर सिद्धान्त"),
    ("कानूनको व्याख्या", "Statutory interpretation", "व्याख्या गर्दा|कानूनको व्याख्या|शाब्दिक व्याख्या|उद्देश्यमूलक व्याख्या|interpretation"),
    ("संविधानको व्याख्या", "Constitutional interpretation", "संविधानको व्याख्या|संवैधानिक व्याख्या"),
    ("विधायिकी मनसाय", "Legislative intent", "विधायिकी मनसाय|विधायिकाको मनसाय|legislative intent"),
    ("कानूनको भूतलक्षी प्रयोग", "Retrospective application", "भूतलक्षी|पश्चात्दर्शी|retrospective"),
    ("कानूनको अज्ञानता", "Ignorance of law", "कानूनको अज्ञानता|कानून नजानेको"),
    ("मुद्दाको पक्ष / पक्ष कायम", "Proper parties", "पक्ष नबनाई|आवश्यक पक्ष|पक्ष कायम"),
    ("मुद्दा खारेज", "Dismissal of suit", "मुद्दा खारेज|फिराद खारेज|उजुरी खारेज"),
    ("सरकारी वकिल", "Public prosecutor", "सरकारी वकिल|सरकारी अभियोक्ता"),
    ("अभियोग पत्र", "Charge sheet", "अभियोग पत्र|अभियोगपत्र|अभियोग दाबी"),
    ("कानून व्यवसायी", "Legal practitioners", "कानून व्यवसायी|अधिवक्ता"),
    ("निःशुल्क कानूनी सहायता", "Legal aid", "कानूनी सहायता|वैतनिक कानून व्यवसायी"),
    ("मध्यस्थता", "Arbitration", "मध्यस्थ|arbitration"),
    ("मेलमिलाप", "Mediation / settlement", "मेलमिलाप|मिलापत्र"),
    ("अन्तरिम आदेश", "Interim order", "अन्तरिम आदेश"),
    ("वैकल्पिक उपचार", "Alternative remedy", "वैकल्पिक उपचार|alternative remedy|प्रभावकारी उपचार"),
    ("विवादित तथ्य", "Disputed facts (writ bar)", "विवादित तथ्य|तथ्यगत विवाद|प्रमाण बुझ्नुपर्ने"),
    ("ढिलो गरी आएको रिट", "Delay / laches in writ", "विलम्ब|ढिलो गरी|laches"),
    ("अदालतको स्वतन्त्रता", "Judicial independence", "न्यायपालिकाको स्वतन्त्रता|स्वतन्त्र न्यायपालिका|न्यायिक स्वतन्त्रता"),
    ("न्यायिक पुनरावलोकन", "Judicial review", "न्यायिक पुनरावलोकन|judicial review"),
    ("न्यायिक सक्रियता / संयम", "Judicial activism / restraint", "न्यायिक सक्रियता|न्यायिक संयम|judicial restraint"),
    # ---- constitutional, writs, rights
    ("मौलिक हकको प्रचलन", "Enforcement of fundamental rights", "मौलिक हक|मौलिक अधिकार"),
    ("सार्वजनिक सरोकार", "Public interest litigation", "सार्वजनिक सरोकार|सार्वजनिक हित|public interest"),
    ("बन्दीप्रत्यक्षीकरण", "Habeas corpus", "बन्दीप्रत्यक्षीकरण"),
    ("उत्प्रेषण", "Certiorari", "उत्प्रेषण"),
    ("परमादेश", "Mandamus", "परमादेश"),
    ("प्रतिषेध", "Prohibition", "प्रतिषेधको आदेश|प्रतिषेध"),
    ("अधिकारपृच्छा", "Quo warranto", "अधिकारपृच्छा|अधिकार पृच्छा"),
    ("कानून बदर (असंवैधानिक)", "Law struck down as unconstitutional", "अमान्य र बदर|संविधानसँग बाझिएको|संविधानसंग बाझिएको|असंवैधानिक"),
    ("समानताको हक", "Right to equality", "समानताको हक|समानताको अधिकार|equality"),
    ("भेदभाव", "Discrimination", "भेदभाव|discrimination"),
    ("लैङ्गिक समानता", "Gender equality", "लैंगिक|gender|महिलाको हक"),
    ("जीवनको हक", "Right to life", "बाँच्न पाउने हक|जीवनको हक|right to life|सम्मानपूर्वक बाँच्न"),
    ("वैयक्तिक स्वतन्त्रता", "Personal liberty", "वैयक्तिक स्वतन्त्रता|व्यक्तिगत स्वतन्त्रता|personal liberty"),
    ("अभिव्यक्ति स्वतन्त्रता", "Freedom of expression", "अभिव्यक्ति स्वतन्त्रता|विचार र अभिव्यक्ति|प्रेस स्वतन्त्रता"),
    ("सूचनाको हक", "Right to information", "सूचनाको हक|सूचनाको अधिकार"),
    ("निजी गोपनीयता", "Right to privacy", "गोपनीयता|privacy"),
    ("सम्पत्तिको हक", "Right to property", "सम्पत्तिको हक|सम्पत्ति सम्बन्धी हक"),
    ("स्वास्थ्यको हक", "Right to health", "स्वास्थ्यसम्बन्धी हक|स्वास्थ्यको हक|स्वास्थ्य सेवा"),
    ("शिक्षाको हक", "Right to education", "शिक्षाको हक|शिक्षा सम्बन्धी हक"),
    ("स्वच्छ वातावरणको हक", "Right to a clean environment", "स्वच्छ वातावरण|वातावरण संरक्षण|प्रदूषण"),
    ("बालबालिकाको हक", "Children's rights", "बालबालिकाको हक|बालअधिकार|बाल अधिकार|सर्वोत्तम हित|best interest"),
    ("अपाङ्गता भएका व्यक्ति", "Rights of persons with disabilities", "अपांगता"),
    ("आदिवासी जनजाति / दलित", "Indigenous / Dalit rights", "आदिवासी|जनजाति|दलित"),
    ("यौनिक अल्पसंख्यक", "Sexual and gender minorities", "तेस्रो लिंगी|यौनिक अल्पसंख्यक|समलिंगी"),
    ("राज्यको दायित्व", "State responsibility", "राज्यको दायित्व|राज्यको कर्तव्य"),
    ("कानूनको शासन", "Rule of law", "कानूनको शासन|rule of law"),
    ("शक्ति पृथकीकरण", "Separation of powers", "शक्ति पृथक|शक्ति विभाजन|separation of powers"),
    ("संघीयता / स्थानीय तह", "Federalism / local government", "स्थानीय तह|प्रदेश सरकार|संघीयता|गाउँपालिका|नगरपालिका"),
    ("संवैधानिक निकाय", "Constitutional bodies", "संवैधानिक निकाय|संवैधानिक परिषद्|अख्तियार दुरुपयोग अनुसन्धान आयोग"),
    ("संसद / प्रतिनिधि सभा", "Parliament", "प्रतिनिधि सभा|संसद|व्यवस्थापिका"),
    ("निर्वाचन विवाद", "Election dispute", "निर्वाचन"),
    ("नागरिकता", "Citizenship", "नागरिकता"),
    ("राष्ट्रिय सुरक्षा / संकटकाल", "National security / emergency", "संकटकाल|राष्ट्रिय सुरक्षा"),
    ("अन्तर्राष्ट्रिय सन्धि", "International treaty obligations", "सन्धि ऐन|अन्तर्राष्ट्रिय सन्धि|महासन्धि|convention"),
    ("मानव अधिकार", "Human rights", "मानव अधिकार|human rights"),
    # ---- administrative law and service
    ("प्रशासकीय स्वविवेक", "Administrative discretion", "स्वविवेक|discretion"),
    ("वैध अपेक्षा", "Legitimate expectation", "वैध अपेक्षा|legitimate expectation"),
    ("स्वेच्छाचारिता", "Arbitrariness", "स्वेच्छाचारी|मनोमानी|arbitrar"),
    ("अधिकारको प्रत्यायोजन", "Delegation of power", "प्रत्यायोजन|delegat"),
    ("अधिकार नाघेको काम", "Ultra vires action", "अधिकार नाघी|अधिकारक्षेत्र नाघ|ultra vires|अधिकार बाहिर"),
    ("सार्वजनिक खरिद", "Public procurement", "सार्वजनिक खरिद|बोलपत्र|ठेक्का"),
    ("सार्वजनिक सम्पत्ति", "Public property", "सार्वजनिक सम्पत्ति|सार्वजनिक जग्गा|ऐलानी|पर्ती जग्गा"),
    ("सरकारी जग्गा", "Government land", "सरकारी जग्गा|नेपाल सरकारको नाममा"),
    ("जग्गा प्राप्ति / मुआब्जा", "Land acquisition / compensation", "जग्गा प्राप्ति|मुआब्जा"),
    ("बढुवा", "Promotion", "बढुवा"),
    ("नियुक्ति", "Appointment", "नियुक्ति"),
    ("सेवाबाट बर्खास्ती", "Dismissal from service", "बर्खास्त|सेवाबाट हटाउने|सेवाबाट हटाएको|नोकरीबाट हटाउने"),
    ("विभागीय कारबाही", "Departmental action", "विभागीय कारबाही|विभागीय सजाय"),
    ("अवकाश / निवृत्तिभरण", "Retirement / pension", "अवकाश|निवृत्तिभरण|पेन्सन|उपदान"),
    ("सरुवा", "Transfer of employee", "सरुवा"),
    ("सेवा सर्त", "Conditions of service", "सेवा सर्त|सेवा शर्त|सेवाको सर्त"),
    ("श्रमिकको हक", "Labour rights", "श्रमिक|श्रम ऐन|कामदार|पारिश्रमिक"),
    ("ज्येष्ठता", "Seniority", "ज्येष्ठता|जेष्ठता"),
    ("आरक्षण / समावेशी", "Reservation / inclusion", "आरक्षण|समावेशी"),
    ("लोक सेवा आयोग", "Public Service Commission", "लोक सेवा आयोग"),
    ("शिक्षक सेवा", "Teachers' service", "शिक्षक"),
    ("सुरक्षा निकाय सेवा", "Police / army service", "प्रहरी सेवा|सेना|सशस्त्र प्रहरी"),
    # ---- tax, revenue and commercial
    ("कर निर्धारण", "Tax assessment", "कर निर्धारण|कर दायित्व|कर लगाउने"),
    ("मूल्य अभिवृद्धि कर", "Value-added tax", "मूल्य अभिवृद्धि कर"),
    ("आयकर", "Income tax", "आयकर"),
    ("भन्सार महसुल", "Customs duty", "भन्सार"),
    ("अन्तःशुल्क", "Excise duty", "अन्तःशुल्क|अन्त:शुल्क"),
    ("कर छुट", "Tax exemption", "कर छुट|छुट सुविधा"),
    ("थप दस्तुर / जरिवाना", "Penalty / additional fee", "थप दस्तुर|शुल्क र जरिवाना|ब्याज र जरिवाना"),
    ("करार उल्लंघन", "Breach of contract", "करार उल्लंघन|करारको उल्लंघन|करार बमोजिम"),
    ("करार", "Contract", "करार|सम्झौता"),
    ("बिगो भराई", "Recovery of claimed amount", "बिगो भराई|बिगो भरी|बिगो दिलाई"),
    ("क्षतिपूर्ति", "Compensation / damages", "क्षतिपूर्ति|compensation|हर्जाना"),
    ("कम्पनी", "Company law", "कम्पनी"),
    ("शेयर", "Shares / securities", "शेयर|धितोपत्र"),
    ("बीमा", "Insurance", "बीमा|बिमा"),
    ("बैंक ऋण / धितो", "Bank loan / mortgage", "ऋण असुली|कर्जा|धितो|लिलाम"),
    ("दामासाही", "Insolvency", "दामासाही"),
    ("बौद्धिक सम्पत्ति", "Intellectual property", "ट्रेडमार्क|प्रतिलिपि अधिकार|पेटेन्ट|बौद्धिक सम्पत्ति"),
    ("उपभोक्ता संरक्षण", "Consumer protection", "उपभोक्ता"),
    ("सामान्य बचत / ब्याज", "Interest on money", "ब्याज"),
    ("अनुचित लाभ", "Unjust enrichment", "अनुचित लाभ|unjust enrichment"),
    ("विश्वासको दायित्व", "Fiduciary duty", "fiduciary|विश्वासको सम्बन्ध"),
    # ---- property, land, family, succession
    ("अंशबण्डा", "Partition of family property", "अंशबण्डा|अंश बण्डा|अंशबन्डा|अंश बन्डा"),
    ("अंश चलन", "Execution of partition", "अंश चलन"),
    ("अंश दर्ता", "Registration of share", "अंश दर्ता"),
    ("निजी आर्जन", "Self-acquired property", "निजी आर्जन|निजी आर्जनको"),
    ("अपुताली", "Inheritance without heirs", "अपुताली"),
    ("शेषपछि / इच्छापत्र", "Will / succession", "शेषपछि|इच्छापत्र"),
    ("हक कायम", "Declaration of title", "हक कायम|हक बेहक"),
    ("दर्ता बदर", "Cancellation of registration", "दर्ता बदर"),
    ("लिखत बदर", "Cancellation of a deed", "लिखत बदर|लिखतबदर|राजीनामा बदर|बकसपत्र बदर"),
    ("राजीनामा / बिक्री", "Sale deed", "राजीनामा|राजिनामा|बिक्री"),
    ("बकसपत्र / दान", "Gift deed", "बकसपत्र|दानपत्र"),
    ("खिचोला / सिमाना", "Encroachment / boundary", "खिचोला|सिमाना|सँधियार|साँध"),
    ("घर भाडा / बहाल", "Tenancy / rent", "भाडा|बहाल"),
    ("मोही", "Agricultural tenancy", "मोही"),
    ("गुठी", "Guthi (trust) land", "गुठी"),
    ("भूमि सुधार / हदबन्दी", "Land reform / ceiling", "हदबन्दी|भूमि सुधार"),
    ("नापी / रेकर्ड", "Survey / land records", "नापी|फिल्ड बुक|स्रेस्ता"),
    ("सार्वजनिक बाटो", "Public road / way", "सार्वजनिक बाटो|बाटो"),
    ("हालैदेखिको", "Recent dispossession", "हालैदेखिको"),
    ("विवाह / सम्बन्ध विच्छेद", "Marriage / divorce", "सम्बन्ध विच्छेद|पारपाचुके|विवाह दर्ता"),
    ("मानाचामल / पोषण", "Maintenance", "मानाचामल|भरणपोषण|पालनपोषण"),
    ("बालबालिकाको संरक्षकत्व", "Child custody / guardianship", "संरक्षकत्व|संरक्षक|हेरचाह"),
    ("धर्मपुत्र", "Adoption", "धर्मपुत्र|धर्मपुत्री"),
    ("नाता कायम", "Establishing kinship", "नाता कायम|बाबु कायम|छोरा कायम"),
    ("महिलाको सम्पत्तिमा हक", "Women's property rights", "स्त्री अंशधन|दाइजो|पेवा"),
    # ---- sectors that often decide what a writ is about
    ("पुरातत्त्व / सम्पदा", "Heritage / archaeology", "पुरातत्त्व|पुरातात्त्विक|सम्पदा संरक्षण|विश्व सम्पदा"),
    ("जनस्वास्थ्य", "Public health", "जनस्वास्थ्य|सुर्तीजन्य|मदिरा|औषधि व्यवस्था"),
    ("वैदेशिक रोजगार", "Foreign employment", "वैदेशिक रोजगार|मेनपावर"),
    ("शैक्षिक योग्यता / परीक्षा", "Educational qualification / exams", "शैक्षिक योग्यता|प्रमाणपत्र तह|परीक्षा"),
    ("विश्वविद्यालय", "University", "विश्वविद्यालय|क्याम्पस"),
    ("गैरसरकारी संस्था", "NGOs / associations", "संस्था दर्ता|गैरसरकारी संस्था|सामाजिक संस्था"),
    ("सहकारी", "Cooperatives", "सहकारी"),
    ("धार्मिक स्वतन्त्रता", "Religious freedom", "धर्म परिवर्तन|धार्मिक स्वतन्त्रता|धर्मको हक"),
    ("सञ्चार / प्रसारण", "Media / broadcasting", "प्रसारण|पत्रकार|सञ्चार माध्यम"),
    ("जलस्रोत / ऊर्जा", "Water resources / energy", "जलविद्युत्|विद्युत् प्राधिकरण|जलस्रोत"),
    ("खानी तथा खनिज", "Mines and minerals", "खानी|खनिज|ढुंगा गिट्टी|नदीजन्य पदार्थ"),
    ("विदेशी विनिमय / हुन्डी", "Foreign exchange / hundi", "विदेशी विनिमय|हुन्डी"),
    ("शरणार्थी / विदेशी नागरिक", "Refugees / foreigners", "शरणार्थी|विदेशी नागरिक|अध्यागमन"),
    ("यातायात", "Transport", "यातायात|रुट परमिट"),
]

# everyday words of the process: only a tag when the subject or the headnote is about them
WEAK = {"बकपत्र", "जाहेरी", "बरामदी", "अभियोग पत्र", "मौकाको कागज", "प्रतिपरीक्षा", "धरौट / जमानत", "नियुक्ति", "करार",
        "कम्पनी", "बैंक ऋण / धितो", "राजीनामा / बिक्री", "क्षतिपूर्ति", "सामान्य बचत / ब्याज", "संघीयता / स्थानीय तह",
        "कानून व्यवसायी", "सरकारी वकिल", "नापी / रेकर्ड", "सार्वजनिक बाटो", "सुरक्षा निकाय सेवा", "शिक्षक सेवा",
        "संसद / प्रतिनिधि सभा", "जन्मकैद", "मुद्दा खारेज", "तल्लो अदालतको फैसला बदर", "पुनरावेदन अनुमति", "आपराधिक कार्य",
        "बैंकिङ कसुर", "नागरिकता", "जीवनको हक", "नाबालिका पीडित", "कम्पनी", "कानूनको व्याख्या", "मुद्दाको पक्ष / पक्ष कायम", "म्याद तामेली", "लिखत प्रमाण",
        "हस्ताक्षर / ल्याप्चे जाँच", "स्वास्थ्य परीक्षण", "लाश जाँच / शव परीक्षण", "विशेषज्ञ राय", "अनुसन्धानको त्रुटि",
        "पूर्ण इजलासमा पेश", "मुद्दा दोहोर्याउने निस्सा", "पुनरावलोकन", "साधक जाँच", "चरित्र प्रमाण", "अनुमान",
        "प्रमाण ग्राह्यता", "उद्योग", "उत्तेजना", "कैद बापत जरिवाना", "सजाय छुट / माफी", "बालबालिकाको संरक्षकत्व",
        "घर भाडा / बहाल", "बिगो भराई", "सार्वजनिक सम्पत्ति", "सरकारी जग्गा", "मेलमिलाप", "अन्तर्राष्ट्रिय सन्धि", "हक कायम",
        "दर्ता बदर", "मुद्दा फिर्ता", "भेदभाव", "चोरी", "ठगी", "सेवाबाट बर्खास्ती", "सरुवा", "शेयर", "बीमा", "ज्येष्ठता"}

# the most common topics: a tag only when the subject or the headnote names them, not when the body text
# mentions them as background (a murder over a tenancy quarrel is not a मोही case)
NEED_HEAD = {"मोही", "भूमि सुधार / हदबन्दी", "खिचोला / सिमाना", "राजीनामा / बिक्री", "क्षेत्राधिकार", "हक कायम", "हदम्याद"}

# ---------------------------------------------------------------- principle tags: generic -> specific
# The extractor tags any headnote that uses व्याख्या or क्षेत्राधिकार; that says nothing. Keep a tag only
# when the headnote says which kind of interpretation, or that jurisdiction is actually in question.
INTERP_KINDS = [(l, re.compile(x, re.I)) for l, x in [
    ("शाब्दिक व्याख्या", r"शाब्दिक\s*व्याख्या|शाब्दिक\s*अर्थ|literal"),
    ("उद्देश्यमूलक व्याख्या", r"उद्देश्यमूलक|उद्देश्यपरक|उद्देश्यात्मक|purposive"),
    ("सामञ्जस्यपूर्ण व्याख्या", r"सामञ्जस्य\S*\s*व्याख्या|सामन्जस्य\S*\s*व्याख्या|harmonious"),
    ("संविधानको व्याख्या", r"संविधानको\s*व्याख्या|संवैधानिक\s*व्याख्या"),
    ("व्याख्या ऐनको प्रयोग", r"नेपाल\s*कानून\s*व्याख्या|व्याख्या\s*सम्बन्धी\s*ऐन"),
    ("विशेष कानूनको प्राथमिकता", r"विशेष\s*कानून.{0,40}(?:सामान्य|साधारण)\s*कानून|special law|specific law prevails"),
    ("फौजदारी कानूनको कडा व्याख्या", r"(?:फौजदारी|दण्ड\S*)\s*कानूनको\s*(?:कडा|संकुचित)|कडाइका\s*साथ\s*व्याख्या|strict(?:ly)? constru"),
]]
JUR_WRIT = re.compile(r"असाधारण\s*(?:क्षेत्राधिकार|अधिकारक्षेत्र)|रिट\s*क्षेत्राधिकार")
JUR_QUESTION = re.compile(r"(?:क्षेत्राधिकार|अधिकारक्षेत्र)\S*\s*(?:नभएको|नहुने|बाहिर|ग्रहण|नाघ|को\s*अभाव|को\s*प्रश्न|भित्र\s*(?:पर्ने|नपर्ने)|प्रयोग\s*गर्न)|without jurisdiction", re.I)
SPECIFIC_RIGHTS = {"समानताको हक", "सम्पत्तिको हक", "निजी गोपनीयता", "लैङ्गिक समानता", "बालबालिकाको सर्वोत्तम हित", "पीडितको हक"}
# English terms the headnote gives in brackets: one name per concept, the Nepali tag where there is one
EN_SAME = {
    "natural justice": "प्राकृतिक न्याय", "principle of natural justice": "प्राकृतिक न्याय",
    "principles of natural justice": "प्राकृतिक न्याय", "contrary to the principle of natural justice": "प्राकृतिक न्याय",
    "rule of law": "कानूनको शासन", "legitimate expectation": "वैध अपेक्षा",
    "mens rea": "मनसाय (mens rea)", "means rea": "मनसाय (mens rea)", "mens reus": "मनसाय (mens rea)",
    "actus rea": "actus reus", "circumstantial evidence": "परिस्थितिजन्य प्रमाण", "circumstantial evidences": "परिस्थितिजन्य प्रमाण",
    "dying declaration": "मृत्युकालीन घोषणा", "beyond reasonable doubt": "शंकारहित प्रमाण", "beyond the doubt": "शंकारहित प्रमाण",
    "burden of proof": "प्रमाणको भार", "double jeopardy": "दोहोरो खतरा", "ne bis in idem": "दोहोरो खतरा",
    "fair trial": "स्वच्छ सुनुवाइ", "fair trail": "स्वच्छ सुनुवाइ", "fair trial right": "स्वच्छ सुनुवाइ",
    "locus standi": "हकदैया", "expert opinion": "विशेषज्ञ राय", "self defense": "आत्मरक्षा", "right to privacy": "निजी गोपनीयता",
    "public interest": "सार्वजनिक सरोकार", "best interest of the child": "बालबालिकाको सर्वोत्तम हित",
    "harmonious interpretation": "सामञ्जस्यपूर्ण व्याख्या", "literal meaning": "शाब्दिक व्याख्या",
    "literal rule of interpretation": "शाब्दिक व्याख्या", "specific law prevails": "विशेष कानूनको प्राथमिकता",
    "due process of law": "due process", "due process law": "due process", "principle of due process of law": "due process",
    "corpus delicit": "corpus delicti", "finality of judgement": "finality of judgment", "finality of decision": "finality of judgment",
    "finality of the case": "finality of judgment", "unlawful enrichment": "unjust enrichment",
    "doctrine of unjust enrichment": "unjust enrichment", "state actions": "state action",
    "doctrine of transferred malice": "transferred malice", "adverse possessions": "adverse possession",
    "right to remain silent": "right to silence", "abseance of jurisdiction": "absence of jurisdiction",
    "constitution protection": "constitutional protection", "cooling period": "cooling off period",
    "reasonable and intelligible differentia": "intelligible differentia", "forsightness of consequence": "foresightness of consequence",
    "right to choose the family name": "right to choose a family name", "extraterritorial jurisdiction": "extra-territorial jurisdiction",
    "extra territorial jurisdiction": "extra-territorial jurisdiction", "extra territorial": "extra-territorial jurisdiction",
    "principle of due diligence": "due diligence", "mens rea and actus rea": "मनसाय (mens rea)",
}
# bracketed English that names a thing, not a legal idea
EN_JUNK = {"long lasting", "raw material", "fore see", "trade surplus", "pan cake", "miss call", "a part of the whole",
           "main indicators", "modern society", "person or group", "social entity", "during disaster stage", "pre disaster stage",
           "post disaster stage", "economic growth", "historical price", "present price", "scrap value", "open space",
           "petrocarpus santilinus", "import mbrhirute", "vaginal nifice", "narcotic drugs heroin", "health care",
           "business institute", "gmp certified", "revised iee", "by product", "risk free", "time factor",
           "organizational structure", "general principle", "general rule", "integral part", "legal instrument",
           "legal proceedings", "trial court", "regular court", "third party", "specific requirement", "sole condition",
           "existence of incidence", "case to case basis", "insurance premium", "official gazette", "private affair",
           "applied science", "scientific experiment", "sale deed", "economic power", "social power", "threat power",
           "positional power", "economic and social power", "animal existence", "crime scene", "date of commission",
           "defective form", "after thought", "civil nature", "civilian nature", "self contained", "parent act", "parent law"}
MAX_PRINCIPLE_TAGS = 5


def clean_principle_tags(tags, text):
    """Principle tags with the generic ones made specific or dropped. text: the headnotes. Idempotent."""
    out = []
    for t in tags or []:
        if t == "व्याख्या (interpretation)":
            out += [l for l, rx in INTERP_KINDS if rx.search(text or "")]
            continue
        if t == "अदालतको अधिकारक्षेत्र":
            if JUR_WRIT.search(text or ""):
                out.append("रिट क्षेत्राधिकार")
            elif JUR_QUESTION.search(text or ""):
                out.append("क्षेत्राधिकारको प्रश्न")
            continue
        if t == "मौलिक हकको प्रचलन" and SPECIFIC_RIGHTS & set(tags):
            continue
        if t.isascii():
            t = EN_SAME.get(t, t)
            if t in EN_JUNK:
                continue
        out.append(t)
    return list(dict.fromkeys(out))[:MAX_PRINCIPLE_TAGS]


def principles_text(principles):
    return " ".join((p.get("text") or "") for p in (principles or []))


# signal: the judgement departs from / re-reads an earlier precedent
DEPARTS = re.compile(fold(r"नजिर.{0,80}(?:उल्टाइ|उल्टी गरि|अन्यथा व्याख्या|परिमार्जन|परिमार्जित|अमान्य|पालना गर्न नमिल|लागू हुन नसक)|(?:सिद्धान्त|नजिर)(?:लाई)?.{0,30}(?:उल्टाइएको|परिवर्तन गरिएको)"))
GENERIC_ACTS = ("न्याय प्रशासन ऐन", "सर्वोच्च अदालत नियमावली", "प्रमाण ऐन", "सरकारी मुद्दासम्बन्धी ऐन", "पुनरावेदन अदालत नियमावली",
                "मुलुकी फौजदारी कार्यविधि संहिता", "मुलुकी देवानी कार्यविधि संहिता", "केही नेपाल कानूनलाई",
                "नेपाल कानून व्याख्यासम्बन्धी ऐन", "नेपाल सन्धि ऐन", "अदालत अवहेलना", "सर्वोच्च अदालत ऐन")
FAMILY = {"सरकारवादी फौजदारी": "फौजदारी", "दुनियावादी फौजदारी": "फौजदारी", "दुनियाबादी देवानी": "देवानी", "रिट": "रिट", "निवेदन": "निवेदन"}
FAMILY_EN = {"फौजदारी": "Criminal", "देवानी": "Civil", "रिट": "Writ", "निवेदन": "Petition"}
OUTCOME_EN = {"सदर": "upheld", "उल्टी": "reversed", "केही उल्टी": "partly reversed", "जारी": "writ issued",
              "खारेज": "dismissed", "बदर": "quashed", "अन्य": "other"}
BENCH_NE = {"full bench": ("पूर्ण इजलास", "Full bench"), "special bench": ("विशेष इजलास", "Special bench"),
            "extended full bench": ("बृहत् पूर्ण इजलास", "Extended full bench"),
            "constitutional bench": ("संवैधानिक इजलास", "Constitutional bench")}

# -------------------------------------------------------------- compile the vocabulary into one pass
# Python's regex engine tries alternatives one by one, so ~600 phrases are compiled into a character trie
# (one branch per next letter). Text and phrases are folded and have their spaces removed, so "हद म्याद"
# and "हदम्याद" are the same thing.
_NOSPACE = {c: None for c in (32, 9, 10, 13, 160)}


def squash(s):
    return fold(s).translate(_NOSPACE).lower()


def _trie_rx(words):
    trie = {}
    for w in words:
        d = trie
        for ch in w:
            d = d.setdefault(ch, {})
        d[""] = 1

    def build(d):
        if "" in d and len(d) == 1:
            return ""
        alts, opt = [], False
        for ch in sorted(d):
            if ch == "":
                opt = True
                continue
            alts.append(re.escape(ch) + build(d[ch]))
        x = alts[0] if len(alts) == 1 else "(?:" + "|".join(alts) + ")"
        return "(?:%s)?" % x if opt else x
    return re.compile(build(trie))


CRIME = {label for label, _, _ in VOCAB[:[l for l, _, _ in VOCAB].index("बलात् हरण") + 1]}


def _good_act(a):
    """An act name the extractor got right (old pages sometimes glue text onto it)."""
    return bool(re.search(r"(ऐन|संहिता|संविधान|नियमावली|सवाल)(,\s*[0-9]{4})?$", a)) and len(a.split()) <= 9 and         not re.search(r"[§;:]|\d\(|महलको|सम्बन्धी महल|\d+,\s*\d+", re.sub(r",\s*[0-9]{4}$", "", a)) and not re.match(r"^(?:\S|[क-ह]्[क-ह])\s", a)


_acts_cache = {"mtime": None, "map": None}


def _code_stamp():
    """Changes whenever this file changes, so an edited merge rule never reads an old map from disk."""
    import hashlib
    with open(__file__, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()[:8]


def _map_path(name, mtime):
    return os.path.join(os.path.dirname(db.DB_PATH), "cache", "%s-%s-%d.json" % (name, _code_stamp(), mtime or 0))


def _load_map(name, mtime):
    """A name map saved by an earlier start for this database version. Building one reads a column stored after
    the full texts, i.e. the whole 1.2 GB database (about 20 s for the institutions), so it is kept on disk."""
    try:
        with open(_map_path(name, mtime), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save_map(name, mtime, data):
    path = _map_path(name, mtime)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
        for fn in os.listdir(os.path.dirname(path)):
            if fn.startswith(name + "-") and fn != os.path.basename(path) and not fn.endswith(".tmp"):
                try:
                    os.remove(os.path.join(os.path.dirname(path), fn))
                except OSError:
                    pass
    except OSError:
        pass


def act_map(rows=None):
    """{act name as extracted: clean name or None}. Old pages sometimes glue words onto an act name
    ("ड्ड नेपाल अधिराज्यको संविधान", "बयानसमेत लिई मुलुकी फौजदारी कार्यविधी संहिता") or run several laws together;
    the clean name is the most frequent proper act name the string ends with."""
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if rows is None and _acts_cache["map"] is not None and _acts_cache["mtime"] == mtime:
        return _acts_cache["map"]
    if rows is None:
        got = _load_map("actmap", mtime)
        if got is not None:
            _acts_cache.update({"mtime": mtime, "map": got})
            return got
        con = db.connect()
        rows = [r["acts"] for r in con.execute("SELECT acts FROM cases")]
        con.close()
        from_db = True
    else:
        from_db = False
    junk = re.compile(r"^(?:[क-ह]्[क-ह]\s+)+")      # "ड्ड " and the like in front (not "श्रम ", "वन ")
    strip = lambda s: ACT_PREFIX.sub("", junk.sub("", s))   # "तत्काल प्रचलित X ऐन" is X ऐन
    raw_n = Counter(a for x in rows for a in set(json.loads(x or "[]")))
    act_n = Counter()
    for a, n in raw_n.items():
        act_n[strip(a)] += n
    known = {a: n for a, n in act_n.items() if n >= 5 and _good_act(a)}
    with open(lawfind.KNOWN_PATH, encoding="utf-8") as f:
        listed = json.load(f)
    base = lambda a: re.sub(r",\s*[0-9]{4}$", "", a)
    bases = {base(a) for a in listed}
    out = {}
    for raw in raw_n:
        a = strip(raw)
        w = a.split()
        best = None
        if lawfind.whole_name(raw):     # the one name of a law, however long, or however few judgements cite it
            out[raw] = raw
            continue
        for k in range(0, min(6, len(w) - 1)):          # the longest known act name the string ends with
            x = " ".join(w[k:])
            if x in known:
                best = x
                break
        if best is None:
            core = re.sub(r",\s*[0-9]{4}$", "", a).split()
            best = a if _good_act(a) and core and len(core) <= 6 and len(core[0]) > 3 else None
        if best is None and base(raw) in bases and (base(raw) != raw or " " in raw and lawfind.END_RX.search(raw[-14:])):
            best = raw      # a long or short name ("वन ऐन, 2028"), a विनियम / अध्यादेश …, that the law list has (2026-12-18)
        if best:   # a clipped name ("अधिराज्यको संविधान, 2047") -> the full, more frequent one it ends
            longer = [k for k in known if k.endswith(" " + best) and known[k] > known.get(best, 0)]
            if longer:
                best = max(longer, key=lambda k: known[k])
        out[raw] = best
    # spelling variants of one act ("भ्रष्टचार निवारण ऐन, 2017" / "भ्रष्टाचार निवारण ऐन, 2017"): the rarer
    # spelling joins the far more frequent one with the same year
    canon_n = Counter()
    for raw, n in raw_n.items():
        if out.get(raw):
            canon_n[out[raw]] += n
    alias = merge_variants(canon_n, same=lambda a, b: re.findall(r"[0-9]{4}$", a) == re.findall(r"[0-9]{4}$", b))
    out = {raw: b if not b or lawfind.whole_name(b) else alias.get(b, b) for raw, b in out.items()}
    _acts_cache.update({"mtime": mtime, "map": out})
    if from_db:
        _save_map("actmap", mtime, out)
    return out


# ---------------------------------------------------------------- one name per act / judge
ACT_PREFIX = re.compile(r"^(?:तत्काल\s*(?:प्रचलित|विद्यमान)|तत्कालीन|तत्कालिन|तत्काल|साविकको|साबिकको|साविक|साबिक|प्रचलित)\s+")


def _loose(s):
    """A spelling-blind key: folded vowels and sibilants, no doubled conjuncts (र्र), dots or spaces."""
    s = fold(s or "")
    s = s.replace("र्इ", "ई").replace("ई", "इ").replace("सिंह", "सिह").replace("सिहं", "सिह")
    s = re.sub(r"([क-ह])्\1", r"\1", s)
    return re.sub(r"[\s\.‌‍।,\-]", "", s)


def _edit(a, b, cap):
    """Levenshtein distance, giving up once it is certainly above cap."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def merge_variants(counts, key=_loose, same=lambda a, b: True, rare=5, ratio=8):
    """{variant: canonical} for names that are one spelling of a more frequent name: the same loose key, or
    (for a rare name) a loose key one or two letters away from a name used `ratio` times as often."""
    groups = {}
    for v, n in counts.items():
        groups.setdefault(key(v), []).append((n, v))
    alias, heads = {}, []
    for k, vs in groups.items():
        vs.sort(key=lambda x: (-x[0], len(x[1])))
        head = vs[0][1]
        for _, v in vs[1:]:
            alias[v] = head
        heads.append((sum(n for n, _ in vs), k, head))
    heads.sort(reverse=True)
    big = [(n, k, h) for n, k, h in heads if n >= rare * 2]
    for n, k, h in heads:
        if n > rare or len(k) < 6:
            continue
        cap = 1 if len(k) < 12 else 2
        best = None
        for bn, bk, bh in big:
            if bn < n * ratio or bk[:1] != k[:1] or not same(h, bh):
                continue
            d = _edit(k, bk, cap)
            if d <= cap and (best is None or d < best[0] or (d == best[0] and bn > best[1])):
                best = (d, bn, bh)
        if best:
            for v in [h] + [v for v, a in alias.items() if a == h]:
                alias[v] = best[2]
    return alias


JUDGE_JUNK = re.compile(r"^(?:[.\s।]+|(?:माननीय|सम्माननीय|का\.?\s*मु\.?|प्रधान\s*न्यायाधीश|न्यायाधीश|न्यायमूर्ति)\s*|श्री\s+)+|[\s.]*\(\d+\)\s*$")
_judges_cache = {"mtime": None, "map": None}

# Other spellings, titles and slips of one judge's name -> the usual spelling. Used to group and search; the case page
# still shows what that judgement wrote. Names that could be a different person are deliberately left apart.
_JUDGE_SAME = {
    "अनिरूद्रप्रसाद सिंह": "अनिरुद्धप्रसाद सिंह",
    "अरविन्दनाथ आचार्य": "अरविन्द आचार्य|अरविन्दनाथ आर्चाय",
    "इन्द्रराज पाण्डे": "इन्दराज पाण्डे",
    "ईश्वरीराज मिश्र": "स.ईश्वरीराज मिश्र|सरदार ईश्वरीराज मिश्र",
    "उदयराज उपाध्याय": "उदयराज उपाध्याय, सम्बत् 2049 सालको रिट नं. – 2328",
    "गु.प्रो.उपेन्द्रराज पण्डितज्यू": "गु.पो.उपेन्द्रराज पण्डितज्यू|गु.प्रो.उपेन्द्रराज पण्डित|उपेन्द्रराज पण्डितज्यू",
    "जोगेन्द्रप्रसाद श्रीवास्तव": "जोगन्द्रप्रसाद श्रीवास्तव|जोगेन्द्र प्रस्ताव श्रीवास्तव|जोगेन्द्र श्रीवास्तव",
    "ज्ञाइन्द्रबहादुर श्रेष्ठ": "ज्ञाइनबहादुर श्रेष्ठ",
    "झपटसिंह रावल": "झपट सिं रावल|झपटसिंहह रावल",
    "तिलक शम्शेर थापा क्षेत्री": "तिलक शम्शेर थापा|तिकल शम्शेर थापा|तिलक शम्शेर थापा (छुट्टैराय)",
    "नयनबहादुर खत्री": "नयनबहादुर खत्री क्षत्री|नयनबहादुर खत्री क्षेत्री|नयनबहादुर क्षेत्री",
    "ब्रह्मदत्त तिवारी": "ब्रम्हदत्त तिवारी|ब्रहृमदत्त तिवारी",
    "बैद्यनाथ उपाध्याय": "बैधनाथ उपाध्याय",
    "बब्बरप्रसाद सिंह": "बब्बरप्रसाद सिंहह",
    "भरतराज उप्रेती": "भरतराज उपे्रती",
    "भैरवराज पन्त उपाध्याय": "भैरवराज पन्त|भैरवराज पंतोपाध्या|भैरवराज पन्त पाध्या|भैरवराज पन्त पाध्याय|भैरवराज पन्तोपाध्याय",
    "महेन्द्रबहादुर महत क्षेत्री": "महेन्द्रबहादुर महत",
    "मीनबहादुर थापा": "मीनबहादुर थापा क्षेत्री",
    "रङ्गनाथ उप्रेती": "रंगनाथ उप्रती",
    "रत्नबहादुर बिष्ट": "रत्नबहादुर विष्ट क्षेत्री",
    "राजा इश्वरी जंगबहादुर सिंह": "राज ईश्वरी जङ्गबाहुर सिंह|ईश्वरी जङ्गबहादुर सिंह",
    "सुरेन्द्रप्रसाद सिंह": "सुरेन्द्रसाद सिंह",
    "सुरेन्द्रबहादुर बस्नेत": "सुरेन्द्रबहादुर बस्नेत क्षेत्री",
    "हरिश्चन्द्रप्रसाद उपाध्याय": "हरिश्चन्द्र उपाध्याय",
    "हेरम्बराज": "हेम्बर राज|हेरम्बराजराज|हेरम्बराज गुरुघराना",
    "हिरण्येश्वरमान प्रधान": "हिरण्येमान प्रधान",
    "प्रकाश शम्शेर ज.ब.रा.": "प्रकाश शम्शेर ज.ब.रा|प्रकाश शम्शेर|ले. ज. प्रकाश शम्शेर ज. ब. रा",
    "पशुपतिप्रसाद कोइराला": "सु.प्र.गो.द.वा. श्री पशुपतिप्रसाद कोइराला",
    "गौरी ढकाल": "मती गौरी ढकाल",           # "श्रीमती" split at "श्री"
    "शारदा श्रेष्ठ": "मती शारदा श्रेष्ठ",
}
NOT_JUDGE = ("सम्वत ", "मुख्य न्यायाधीश आय र कर अदालत")   # lines picked up as a name that are not one


def judge_aliases(out):
    """Apply _JUDGE_SAME on top of the automatic merge, matching names by their spelling-blind key."""
    table = {_loose(v): k for k, vs in _JUDGE_SAME.items() for v in vs.split("|")}
    table.update({_loose(k): k for k in _JUDGE_SAME})
    return {r: "" if v.startswith(NOT_JUDGE) else table.get(_loose(v), v) for r, v in out.items()}


def judge_map():
    """{judge name as extracted: one canonical spelling} ("धनेन्द्र्रबहादुर सिंह", "धनेन्दबहादुर सिंह" ->
    "धनेन्द्रबहादुर सिंह"; "बलराम के.सी" -> "बलराम के.सी."; "माननीय न्यायाधीश X" -> X)."""
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if _judges_cache["map"] is not None and _judges_cache["mtime"] == mtime:
        return _judges_cache["map"]
    got = _load_map("judgemap", mtime)
    if got is not None:
        _judges_cache.update({"mtime": mtime, "map": got})
        return got
    con = db.connect()
    raw = Counter(j for (x,) in con.execute("SELECT judges FROM cases") for j in set(json.loads(x or "[]")))
    con.close()
    clean = {r: JUDGE_JUNK.sub("", r).strip(" ,") or r for r in raw}
    counts = Counter()
    for r, n in raw.items():
        counts[clean[r]] += n
    alias = merge_variants(counts, rare=3, ratio=10)
    out = judge_aliases({r: alias.get(clean[r], clean[r]) for r in raw})
    _judges_cache.update({"mtime": mtime, "map": out})
    _save_map("judgemap", mtime, out)
    return out


def clean_judges(judges, jmap=None):
    jmap = jmap or judge_map()
    return list(dict.fromkeys(x for x in (jmap.get(j, j) for j in judges if j) if x))


_inst_cache = {"mtime": None, "map": None}


def inst_map():
    """{institution name as extracted: one spelling}: list dashes dropped, spelling variants of one name together.
    For grouping and search only; the case page shows the judgement's own wording."""
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if _inst_cache["map"] is not None and _inst_cache["mtime"] == mtime:
        return _inst_cache["map"]
    got = _load_map("instmap", mtime)
    if got is not None:
        _inst_cache.update({"mtime": mtime, "map": got})
        return got
    con = db.connect()
    raw = Counter(i["name"] for (x,) in con.execute("SELECT institutions FROM cases") for i in json.loads(x or "[]"))
    con.close()
    clean = {r: re.sub(r"^[\s\-‐-―.।]+", "", r).strip() or r for r in raw}
    counts = Counter()
    for r, n in raw.items():
        counts[clean[r]] += n

    def key(s):
        return _loose(re.sub(r"[‐-―]", "", s).replace("सन्च", "सञ्च").replace("राजश्व", "राजस्व"))

    groups = {}
    for v, n in counts.items():
        groups.setdefault(key(v), []).append((-n, v))
    alias = {v: min(g)[1] for g in groups.values() for _, v in g}
    out = {r: alias[clean[r]] for r in raw}
    _inst_cache.update({"mtime": mtime, "map": out})
    _save_map("instmap", mtime, out)
    return out


def clean_institutions(insts):
    imap, out = inst_map(), {}
    for i in insts:
        name = imap.get(i["name"], i["name"])
        out.setdefault((name, i.get("role")), dict(i, name=name))
    return list(out.values())


def clean_laws(acts, provisions, amap=None):
    """Acts and 'act — section' strings with the clean act names; junk dropped."""
    from .constitution import CANON   # constitutions already resolved by constitution.resolve_laws keep their name
    from . import treaty              # a treaty has one name, whatever the judgement calls it (2026-12-17)
    amap = amap or act_map()
    get = lambda a: a if a in CANON else treaty.canonical(a) or amap.get(a)
    acts2 = list(dict.fromkeys(get(a) for a in acts if get(a)))
    # an undated name the act list keeps only because the law list knows it ("…निर्वाचन अध्यादेश") adds nothing beside
    # the same law with its year (2026-12-18, नि.नं. 9174)
    dated = {re.sub(r", [0-9]{4}$", "", a) for a in acts2 if re.search(r", [0-9]{4}$", a)}
    acts2 = [a for a in acts2 if a not in dated or _good_act(a)]
    provs2 = []
    for p in provisions:
        a, sep, sec = p.partition(" — ")
        if not sep:
            continue
        c = a if a in CANON else treaty.canonical(a) or amap.get(a, a if _good_act(a) else None)
        if c:
            provs2.append(c + " — " + sec)
    return acts2, list(dict.fromkeys(provs2))


_LIT = {}
for _k, (_l, _en, _alts) in enumerate(VOCAB):
    for _a in _alts.split("|"):
        _a = squash(_a)
        if _a:
            _LIT.setdefault(_a, _k)
_VOCAB_RX = _trie_rx(_LIT)


def vocab_hits(text):
    """vocabulary index -> number of occurrences in text"""
    out = Counter()
    for m in _VOCAB_RX.finditer(squash(text)):
        k = _LIT.get(m.group(0))
        if k is None:                 # the trie matched a longer string than any phrase: find the phrase it starts with
            g = m.group(0)
            while g and g not in _LIT:
                g = g[:-1]
            k = _LIT.get(g)
        if k is not None:
            out[k] += 1
    return out


def text_window(t):
    """The parts of a judgement that say what it is about: the opening (claims) and the end (reasoning, order)."""
    t = t or ""
    return t if len(t) <= 9000 else t[:3500] + "\n" + t[-5500:]


# -------------------------------------------------------------- key phrases (TF-IDF) for the fallback
_WORD = re.compile(r"[ऀ-ॿ]+")
STOP = set(fold(w) for w in """
र वा तथा पनि नै त को का की लाई ले बाट मा देखि सम्म भन्दा लागि निम्ति अनुसार बमोजिम सो यो त्यो यस त्यस उक्त सोही
हो छ छन् थियो थिए हुने हुन्छ हुँदैन हुन भएको भएका भई भएकोले भएकाले गरेको गरेका गरी गर्ने गर्न गर्नु गरिएको गरिने गर्नुपर्ने
भन्ने भनी भनेको भनिएको रहेको रहेका रहेछ देखिन्छ देखिँदैन देखिएको देखिने मिल्ने मिल्दैन सक्ने सक्दैन सकिने सकिँदैन पर्ने
पर्दछ पर्छ नपर्ने नहुने नभएको नगरेको जुन जस्तो जस्ता यस्तो यस्ता त्यस्तो त्यस्ता कुनै कुरा अवस्था अवस्थामा विषय विषयमा
सम्बन्धमा सम्बन्धी उपर प्रति बीच साथ साथै समेत मात्र मात्रै अर्को अन्य सबै प्रत्येक केही धेरै थप पहिले पछि आफ्नो आफ्नै निज
निजको निजले उनी उनको अदालत अदालतले अदालतबाट सर्वोच्च ऐन ऐनको दफा धारा नियम नं कानून कानूनी कानूनबमोजिम मुद्दा मुद्दामा
फैसला फैसलाले आदेश निर्णय प्रकरण इजलास पक्ष प्रमाण वादी प्रतिवादी पुनरावेदक प्रत्यर्थी निवेदक विपक्षी सरकार नेपाल हुँदा
इन्साफ सुरू सुरु अदालतका अदालतमा अपील देखिएकोले भएकोले गरेकोले मिसिल सिद्धान्त सिद्धान्तको सिद्धान्तलाई समेतको प्रतिपादित प्रतिपादन रूपमा रुपमा आधारमा आधार गर्दा भएपछि गरेपछि हुनाले हुनुपर्ने राखी दिई लिई गराई बनाई कायम दिने लिने राख्ने मान्न मानिने मान्नुपर्ने तर किनकि यदि भने
""".split())
VERBISH = re.compile(fold(r"(?:नेमा|एकोले|एकाले|एको|एका|एकी|ने|नु|नुपर्ने|न्छ|न्छन्|दा|ई|इ|एर|एमा|छ|छन्|ैन|ँदैन|दैन|उँछ|आउँछ|एपछि|नसक्ने|नहुने|पर्ने|गर्ने|हुने|भन्न|सक्ने|सकिने|रहने|मिल्ने|देखिने|पर्न|गर्न)$"))
STOP_BIGRAM_PARTS = re.compile(fold(r"^(?:यस|त्यस|उक्त|सोही|कुनै|सबै|प्रस्तुत|माथि|तल)"))


def _phrases(text, orig=False):
    """Word bigrams (folded) without stopwords: candidate key phrases; with orig, (folded, as written) pairs."""
    raw = [w for w in _WORD.findall(text or "") if len(w) > 1]
    ws = [fold(w) for w in raw]
    out = []
    for i, (a, b) in enumerate(zip(ws, ws[1:])):
        if a in STOP or b in STOP or len(a) < 3 or len(b) < 3 or STOP_BIGRAM_PARTS.match(a) or VERBISH.search(a) or VERBISH.search(b):
            continue
        out.append((a + " " + b, raw[i] + " " + raw[i + 1]) if orig else a + " " + b)
    return out


def _short_act(a):
    a = re.sub(r"9([^0-9]{2,60}?)0", lambda m: "(" + m.group(1) + ")", a)          # garbled "(...)" in the source text
    if "संविधान" in a or "शासन विधान" in a:     # the year is what tells Nepal's constitutions apart
        return a
    return re.sub(r",?\s*[0-9०-९]{4}$", "", a).strip()


def _short_section(p):
    sec = p.split(" — ", 1)[1] if " — " in p else p
    return sec.replace("को महल", "").strip(" ।|.,")


# -------------------------------------------------------------- build
def case_kind(site_type, procedure):
    """The one "case type" label: nkp.gov.np's own मुद्दाको किसिम, then the route to this court that we read from
    the judgement (पुनरावेदन, मुद्दा दोहोर्‍याई, साधक ...), left out when it only repeats the type ("रिट · रिट")."""
    proc = (procedure or "").split(" / ")[0]
    if not site_type:
        return proc or None
    if not proc or proc == site_type:
        return site_type
    return "%s · %s" % (site_type, proc)


def _family(r):
    t = r["site_case_type"]
    if t in FAMILY:
        return FAMILY[t]
    proc = (r["procedure"] or "").split(" / ")[0]
    if proc == "रिट":
        return "रिट"
    cats = " ".join(json.loads(r["categories"] or "[]"))
    if re.search(r"Rape|Murder|Narcotics|trafficking|laundering|Corruption|Theft|Robbery|Fraud|Forgery|Kidnapping|Banking offence|Arms|Assault|Public offence|Cyber|Vehicle|Domestic violence|Marriage offences|Forest", cats):
        return "फौजदारी"
    if re.search(r"Partition|Inheritance|Land|Contract|Divorce|Company", cats):
        return "देवानी"
    return None


def _build():
    con = db.connect()
    rows = con.execute("SELECT id, decision_no, subject, bench_en, site_case_type, site_outcome, procedure, categories, category_basis, "
                       "principles, acts, provisions, cited, full_text, "
                       "(SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases").fetchall()
    cite_n = Counter()
    for r in rows:
        for k in json.loads(r["cited"] or "[]"):
            cite_n[k["decision_no"]] += 1
    landmark_min = max(5, sorted(cite_n.values(), reverse=True)[min(len(cite_n) - 1, max(0, len(rows) // 100))] if cite_n else 5)

    from . import ratio
    ratios = ratio.all_ratios()
    amap = act_map([r["acts"] for r in rows])
    from . import constitution
    cres = constitution.all_results()

    # pass 1: vocabulary hits per case + phrase document frequencies (headnotes)
    hits, heads, df_v, df_p = {}, {}, Counter(), Counter()
    for r in rows:
        prins = [p.get("text") or "" for p in json.loads(r["principles"] or "[]")]
        rt = ratios.get(r["id"]) or {}
        head = " ".join(prins) or ((rt.get("primary") or {}).get("text") or "")
        heads[r["id"]] = head
        where = {}
        for src, text in (("s", r["subject"] or ""), ("h", head), ("t", text_window(r["full_text"]))):
            for k, n in vocab_hits(text).items():
                where.setdefault(k, Counter())[src] += n
        hits[r["id"]] = where
        for k in where:
            df_v[k] += 1
        for ph in set(_phrases(head)):
            df_p[ph] += 1
    N = max(1, len(rows))

    out = {}
    for r in rows:
        tags = []
        cats = [c.split(" / ")[0] for c in json.loads(r["categories"] or "[]")]
        cat_en = {c.split(" / ")[0]: (c.split(" / ")[1] if " / " in c else "") for c in json.loads(r["categories"] or "[]")}
        fam = _family(r)
        # 1. area of law
        if cats:
            lab = ("%s · %s" % (fam, cats[0])) if fam and fam != cats[0] else cats[0]
            area = {"t": "area", "l": lab, "en": ("%s · %s" % (FAMILY_EN.get(fam, ""), cat_en[cats[0]])).strip(" ·"),
                    "f": "cat", "v": json.loads(r["categories"])[0]}
            if r["category_basis"] == "headnote":   # the मुद्दा line doesn't say: only a guess from a headnote word
                area["u"] = 1
                area["en"] += " · uncertain: guessed from a word in the headnotes, the मुद्दा line doesn't name it"
            elif r["category_basis"] == "subject-unclear":   # "ज्यान" alone: the exact offence isn't written
                area["u"] = 1
                area["en"] += " · uncertain: the मुद्दा line names only the broad matter, not the exact offence"
            tags.append(area)
        elif fam:
            tags.append({"t": "area", "l": fam, "en": FAMILY_EN.get(fam, ""), "f": "type", "v": r["site_case_type"]} if r["site_case_type"]
                        else {"t": "area", "l": fam, "en": FAMILY_EN.get(fam, "")})
        # 2. issues: score = where it occurs x rarity; skip what merely repeats the category
        skip = set(fold(c) for c in cats)
        scored, bg_dropped = [], 0
        for k, cnt in hits[r["id"]].items():
            label, en, _ = VOCAB[k]
            if fold(label) in skip:
                continue
            idf = math.log(N / (1 + df_v[k])) + 1
            strength = 4.0 * min(cnt["s"], 1) + 2.0 * min(cnt["h"], 3) + 0.35 * min(cnt["t"], 8)
            if not (cnt["s"] or cnt["h"] or (cnt["t"] >= 3 and label not in WEAK)):
                continue
            if label in NEED_HEAD and not (cnt["s"] or cnt["h"]):   # common topic only in the background facts
                bg_dropped += 1
                continue
            if label in CRIME and fam != "फौजदारी" and not (cnt["s"] or cnt["h"]):   # an offence named in passing
                continue
            scored.append((strength * idf, label, en))
        scored.sort(reverse=True)
        issues = [{"t": "issue", "l": l, "en": en, "f": "tag", "v": l} for s, l, en in scored[:3] if s >= 3.0]
        # fallback: distinctive key phrases from the headnote
        if len(issues) + min(bg_dropped, 1) < 2 and heads[r["id"]]:   # no key phrase in place of a dropped background tag
            pairs = _phrases(heads[r["id"]], orig=True)
            spelt = {f: o for f, o in pairs}
            tf = Counter(f for f, _ in pairs)
            cand = []
            for ph, n in tf.items():
                d = df_p[ph]
                if d < 3 or d > N * 0.04:          # a recurring concept, not noise and not boilerplate
                    continue
                cand.append((n * math.log(N / d), ph))
            cand.sort(reverse=True)
            have = {fold(t["l"]) for t in issues}
            for s, ph in cand:
                if len(issues) >= 2:
                    break
                if any(ph in h or h in ph for h in have) or vocab_hits(ph):    # the vocabulary already names it
                    continue
                issues.append({"t": "phrase", "l": spelt[ph], "en": "Key phrase from the headnote", "q": spelt[ph]})
                have.add(ph)
        tags += issues
        # 3. the main law relied on: the specific (non-procedural) act the headnote or the text leans on
        acts, provs, _ = constitution.resolve_laws(r["id"], json.loads(r["acts"] or "[]"), json.loads(r["provisions"] or "[]"),
                                                   None, res=cres.get(r["id"], {}))
        acts, provs = clean_laws(acts, provs, amap)
        head = fold(heads[r["id"]])
        def act_score(a):
            sa = fold(_short_act(a))
            return ((sa in head) * 3 + min(4, sum(1 for p in provs if p.startswith(a + " —"))) + (0 if a.startswith(GENERIC_ACTS) else 5)
                    - 3 * ("नियमावली" in a) - 4 * bool(re.match(r"^(?:प्रयोजनार्थ|बमोजिम|अनुसार)", a)))
        specific = sorted((a for a in acts if not a.startswith(GENERIC_ACTS)), key=lambda a: -act_score(a))
        if specific:
            a = specific[0]
            ps = [p for p in provs if p.startswith(a + " —")]
            ps.sort(key=lambda p: -(fold(_short_section(p)).split(" ")[0] in head))
            ps = [p for p in ps if not re.search(r"\d{4,}", _short_section(p))]      # garbled section numbers
            if ps:
                tags.append({"t": "law", "l": "%s · %s" % (_short_act(a), _short_section(ps[0])), "en": "Main law relied on", "f": "prov", "v": ps[0]})
            else:
                tags.append({"t": "law", "l": _short_act(a), "en": "Main law relied on", "f": "act", "v": a})
        # 4. procedure + outcome
        #    the procedure is left out when it only repeats the case type or family ("रिट · रिट"); clicking
        #    filters on the combined case type (case_kind) and the outcome
        proc = (r["procedure"] or "").split(" / ")
        if proc[0] in (r["site_case_type"], fam):
            proc = [""]
        kind = case_kind(r["site_case_type"], r["procedure"])
        if proc[0] or r["site_outcome"]:
            l = " · ".join(x for x in (proc[0], r["site_outcome"]) if x)
            en = " · ".join(x for x in ((proc[1] + " (read from the judgement)") if len(proc) > 1 else "",
                                        OUTCOME_EN.get(r["site_outcome"] or "", "")) if x)
            pick = kind if proc[0] else None
            tags.append({"t": "proc", "l": l, "en": en, "f": "out" if r["site_outcome"] else "type",
                         "v": r["site_outcome"] or pick, "f2": "type" if r["site_outcome"] and pick else None,
                         "v2": pick})
        # 5. signals
        if r["bench_en"] in BENCH_NE:
            ne, en = BENCH_NE[r["bench_en"]]
            if r["bench_tag"] in SITE_BENCH:        # nkp.gov.np's own wording for the bench ("फूल बेन्च इजलास")
                ne, en = r["bench_tag"], SITE_BENCH[r["bench_tag"]][0]
            tags.append({"t": "signal", "l": ne, "en": en, "f": "bench", "v": bench_display(r["bench_tag"]) or r["bench_en"]})
        n = cite_n.get(r["decision_no"], 0)
        if n >= landmark_min:
            tags.append({"t": "signal", "l": "नजिर · %d पटक उद्धृत" % n, "en": "Landmark: cited by %d downloaded cases" % n, "s": "landmark", "n": n})
        if r["bench_en"] in BENCH_NE and DEPARTS.search(fold(text_window(r["full_text"]))):
            tags.append({"t": "signal", "l": "नजिर परिमार्जन", "en": "Departs from / re-reads an earlier precedent", "f": "tag", "v": "नजिर परिमार्जन"})
        while len(tags) > 7 and sum(1 for t in tags if t["t"] in ("issue", "phrase")) > 2:   # 4-7 tags; signals stay
            last = max(i for i, t in enumerate(tags) if t["t"] in ("issue", "phrase"))
            tags.pop(last)
        out[r["id"]] = tags[:7]
    con.close()
    return out


_cache = {"mtime": None, "data": None}
_lock = threading.Lock()


def all_tags():
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]
    with _lock:
        if _cache["data"] is not None and _cache["mtime"] == mtime:
            return _cache["data"]
        cdir = os.path.join(os.path.dirname(db.DB_PATH), "cache")
        path = os.path.join(cdir, "tags-%s-%d.json" % (VERSION, mtime or 0))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                data = {int(k): v for k, v in json.load(f).items()}
        else:
            data = _build()
            os.makedirs(cdir, exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(path + ".tmp", path)
            for fn in os.listdir(cdir):
                if fn.startswith("tags-") and fn != os.path.basename(path) and not fn.endswith(".tmp"):
                    try:
                        os.remove(os.path.join(cdir, fn))
                    except OSError:
                        pass
        _cache.update({"data": data, "mtime": mtime})
    return data


def tags_for(cid):
    return all_tags().get(cid, [])


def tags_if_ready(cid):
    """Tags when they are already built (memory or disk cache); [] while the first build is still running."""
    try:
        mtime = os.path.getmtime(db.DB_PATH)
    except OSError:
        mtime = None
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"].get(cid, [])
    path = os.path.join(os.path.dirname(db.DB_PATH), "cache", "tags-%s-%d.json" % (VERSION, mtime or 0))
    if os.path.exists(path) and not _lock.locked():
        return all_tags().get(cid, [])
    return []
