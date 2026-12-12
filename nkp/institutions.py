"""Rule-based extraction of institutions (government bodies, courts, banks, companies, …) from party strings."""
import re

INST_KEYWORDS = [
    # (suffix word, type)
    ("मन्त्रालय", "ministry"), ("मन्त्रिपरिषद्", "government"), ("विभाग", "department"), ("आयोग", "commission"),
    ("अदालत", "court"), ("न्यायाधिकरण", "court"), ("बैंक", "bank"), ("बैङ्क", "bank"), ("लिमिटेड", "company"),
    ("लि.", "company"), ("कम्पनी", "company"), ("महानगरपालिका", "local government"),
    ("उपमहानगरपालिका", "local government"), ("नगरपालिका", "local government"), ("गाउँपालिका", "local government"),
    ("प्राधिकरण", "authority"), ("संस्थान", "corporation"), ("निगम", "corporation"), ("बोर्ड", "board"),
    ("परिषद्", "council"), ("विश्वविद्यालय", "university"), ("सचिवालय", "secretariat"), ("महासंघ", "association"),
    ("कारागार", "prison"), ("प्रहरी", "police"), ("कार्यालय", "office"), ("समिति", "committee"),
    ("संसद्", "parliament"), ("सभा", "assembly"), ("सरकार", "government"), ("महान्यायाधिवक्ता", "attorney general"),
]
_KW = sorted(INST_KEYWORDS, key=lambda x: -len(x[0]))
CASE_END = re.compile(r"(?:को|का|की|मा|ले|बाट|लाई|समेत|सँग|स्थित)+$")
PERSON = re.compile(r"छोरा|छोरी|श्रीमती|श्रीमान्|नाति|नातिनी|बुहारी|बस्ने|घर भई|वर्ष\s*\d+|थुनामा|कैदमा|"
                    r"परिवर्तित नाम|नाम परिवर्तन|सङ्केत|अधिवक्ता|भन्ने")
GENERIC = {"केन्द्रीय", "क्षेत्रीय", "सम्पर्क", "प्रधान", "मुख्य", "नगरपालिकाको", "गाउँपालिकाको", "सोही", "उक्त",
           "ऐ.", "ऐ", "स्थानीय", "प्रदेश", "सम्माननीय", "माननीय"}
STOP = {"र", "वा", "विरुद्ध", "विरूद्ध", "समेत", "तर्फबाट", "जाहेरीले", "प्रतिवेदनले", "निर्णयले", "पत्र",
        "वादी", "प्रतिवादी", "हाल", "साबिक", "श्री", "नेपाल सरकार,", "को", "का", "पदमा", "कार्यरत", "तत्कालीन", "रहेको", "रही", "रहेका", "स्थित", "दर्ता", "एवम्", "एवं", "प्राप्त"}
PETITIONER = re.compile(r"^(?:पुनरावेदक|निवेदक|रिट\s*निवेदक|पुनरावलोकनकर्ता|उजुरीकर्ता|अपिलार्थी|याचिकाकर्ता|"
                        r"अपीलाट|अपिलाट|अपीलबाट|उजुरवाला|निबेदक|पुनरावेदन)")   # last row: 2015-2041 wording
RESPONDENT = re.compile(r"^(?:प्रत्यर्थी|विपक्षी|बिपक्षी|प्रतिउत्तरकर्ता|रेस्पो|विपक्ष)")
COURT_PLACE = {"उच्च", "पुनरावेदन", "विशेष", "श्रम", "प्रशासकीय", "राजस्व"}


def role_of(role):
    r = role.strip()
    if PETITIONER.match(r):
        return "petitioner"
    if RESPONDENT.match(r):
        return "respondent"
    return "party"


def _kw(token):
    t = CASE_END.sub("", token.strip(" ,।()"))
    for k, typ in _KW:
        if t.endswith(k):
            return t, typ
    return None, None


def _phrase(seg):
    toks = seg.split()
    last = None
    for i, t in enumerate(toks):
        base, typ = _kw(t)
        if base:
            last = (i, base, typ)
    if not last:
        return None
    i, base, typ = last
    words = [base]
    j = i - 1
    while j >= 0 and len(words) < 7:
        w = toks[j].strip(" ,")
        if w in STOP or w.endswith("स्थित") or re.search(r"\d", w) or w.endswith(("ले", "मा", "बाट", "लाई")) or "।" in w:
            break
        words.insert(0, w)
        j -= 1
    # "श्री 5 को सरकार गृह मन्त्रालय": the old government's name is kept whole, never cut to "सरकार …" (2026-12-09)
    if words[0] == "सरकार" and len(words) > 1 and j >= 0:      # also "श्री 5को सरकार", "श्री 5 सरकार" as written
        m = re.search(r"श्री\s*[5५]\s*(?:को)?$", " ".join(t.strip(" ,") for t in toks[:j + 1]))
        if m:
            words.insert(0, m.group(0))
    # a court keeps its seat ("उच्च अदालत पाटन")
    if typ == "court" and len(words) <= 2 and words[0] in COURT_PLACE and i + 1 < len(toks):
        nxt = CASE_END.sub("", toks[i + 1].strip(" ,।"))
        if nxt and not re.search(r"\d", nxt) and nxt not in STOP:
            words.append(nxt)
    while words and words[0] in GENERIC and len(words) > 1:
        words.pop(0)
    name = " ".join(words).strip(" ,")
    if len(words) == 1 and typ in ("office", "committee", "assembly", "government", "board", "corporation", "council",
                                   "police", "company"):
        return None  # too generic on its own ("कार्यालय")
    if name.startswith(("नगरपालिकाको", "गाउँपालिकाको", "केन्द्रीय", "क्षेत्रीय")):
        return None
    # regional/contact offices of a named body roll up into the body
    m = re.match(r"^(.*(?:आयोग|मन्त्रालय|बैंक|बैङ्क|विभाग|लिमिटेड|लि\.|संस्थान))(?:को|का)?\s+(?:\S+\s+)*?(?:कार्यालय|समिति|शाखा)$", name)
    if m:
        name, typ = m.group(1), _kw(m.group(1).split()[-1])[1] or typ
    return name, typ


def extract(parties):
    out = []
    seen = set()

    def add(name, role, typ):
        name = re.sub(r"\s+", " ", name).strip(" ,")
        name = name.replace("बैङ्क", "बैंक").replace("दुरूपयोग", "दुरुपयोग").replace("लि.", "लिमिटेड")
        key = (name, role)
        if name and key not in seen and len(name) <= 70:
            seen.add(key)
            out.append({"name": name, "role": role, "type": typ})

    for p in parties:
        role = role_of(p.get("role", ""))
        s = p.get("name", "").replace("समेत", "").replace("‚", ",")    # U+201A low quote used as a comma
        if re.search(r"नेपाल\s*सरकार", s):
            add("नेपाल सरकार", role, "government")
        # the agency whose report started a government case ("…आयोगको प्रतिवेदनले नेपाल सरकार")
        m = re.search(r"(.+?)(?:को|का)?\s*(?:प्रतिवेदन|पत्र|निर्णय)\s*(?:जाहेरी)?ले\s*नेपाल\s*सरकार", s)
        if m:
            for seg in re.split(r"[,।]", m.group(1)):
                r = _phrase(seg)
                if r and r[1] not in ("prison", "local government"):
                    add(r[0], role, r[1])
            continue
        if re.search(r"जाहेरीले\s*नेपाल\s*सरकार", s):
            continue
        if PERSON.search(s):
            # a person; keep only an employer named as "X बैंक लि.का अख्तियारवाला …" style
            continue
        for seg in re.split(r",|\s+र\s+|;", s):
            r = _phrase(seg)
            if r:
                add(r[0], role, r[1])
    return out
