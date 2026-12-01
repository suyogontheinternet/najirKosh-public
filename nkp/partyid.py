"""Which party entries of one judgement are the same party.

A judgement often names a party more than once: cross-appeals restate the same people with the sides swapped, and the
restated name may be spelled a little differently (spacing, ि/ी, ब/व, समेत). Those count as one party.
A weak resemblance is never merged: a name one letter apart, or the same name with a clearly different address, stays
separate and is marked as possibly the same party (uncertain)."""
import re

_LEAD = re.compile(r"^(?:[-–]\s*|(?:रहेक[ोाी]|घर\s*भ[ैइई]|श्री\s*[5५]\s*को|सम्माननीय|माननीय|सुश्री|श्रीमती|श्री)\s+)+")
_FOLD = [("ी", "ि"), ("ू", "ु"), ("ई", "इ"), ("ऊ", "उ"), ("व", "ब"), ("श", "स"), ("ष", "स"), ("ण", "न"), ("ँ", "ं")]
_NASAL = re.compile(r"(?:[ङञनम]्)(?=[क-ह])")          # सन्जय / संजय
_DISTRICTS = ("ताप्लेजुङ पाँचथर इलाम झापा मोरङ सुनसरी धनकुटा तेह्रथुम संखुवासभा भोजपुर सोलुखुम्बु ओखलढुंगा खोटाङ उदयपुर सप्तरी सिराहा सिरहा "
              "धनुषा महोत्तरी सर्लाही सिन्धुली रामेछाप दोलखा सिन्धुपाल्चोक काभ्रे ललितपुर भक्तपुर काठमाडौं काठमाण्डौ नुवाकोट रसुवा धादिङ "
              "मकवानपुर रौतहट बारा पर्सा चितवन गोरखा लमजुङ तनहुँ स्याङ्जा कास्की मनाङ मुस्ताङ म्याग्दी पर्वत बाग्लुङ गुल्मी पाल्पा "
              "नवलपरासी रुपन्देही कपिलवस्तु अर्घाखाँची प्युठान रोल्पा रुकुम सल्यान दाङ बाँके बर्दिया सुर्खेत दैलेख जाजरकोट डोल्पा जुम्ला "
              "कालिकोट मुगु हुम्ला बाजुरा बझाङ अछाम डोटी कैलाली कञ्चनपुर डडेलधुरा बैतडी दार्चुला").split()


def _fold(s):
    s = _NASAL.sub("ं", s or "")
    for a, b in _FOLD:
        s = s.replace(a, b)
    return s


def key(name):
    """Spelling-blind identity of a name: no honorifics, समेत, spaces or punctuation."""
    s = _LEAD.sub("", (name or "").replace("…", "").strip(" ,।.-–"))
    s = re.sub(r"\s*समेत\s*$", "", s)
    return re.sub(r"[\s.,।()\[\]\-–‌‍]", "", _fold(s))


_DKEYS = {re.sub(r"\s", "", _fold(d)) for d in _DISTRICTS}


def _places(detail):
    d = _fold(detail or "").translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    wards = set(re.findall(r"ब(?:डा|ार्ड)\s*(?:नं\.?|न\.)?\s*(\d{1,2})", d))
    return wards, {x for x in _DKEYS if x in d}


def _conflict(a, b):
    """Two entries with the same name whose addresses clearly disagree (both give one, and nothing overlaps)."""
    if a["key"] == key("नेपाल सरकार"):
        return False
    (wa, da), (wb, db_) = _places(a.get("detail")), _places(b.get("detail"))
    return bool((wa and wb and not wa & wb) or (da and db_ and not da & db_))


def _one_letter(a, b):
    if a == b or min(len(a), len(b)) < 7 or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:]


def mark(parties):
    """Adds to each party: "pid" (same number = same party) and, where unsure, "maybe" (the other name)."""
    groups = []                                   # [{"key", "detail", "name"}]
    for i, p in enumerate(parties):
        me = {"key": key(p.get("name")) or "#%d" % i, "detail": p.get("detail") or "", "name": p.get("name") or ""}
        for n, g in enumerate(groups):
            if g["key"] == me["key"] and not _conflict(me, g):
                p["pid"] = n
                g["detail"] = g["detail"] or me["detail"]
                break
        else:
            p["pid"] = len(groups)
            groups.append(me)
    for p in parties:
        g = groups[p["pid"]]
        other = next((h for n, h in enumerate(groups) if n != p["pid"]
                      and (h["key"] == g["key"] or _one_letter(g["key"], h["key"]))), None)
        if other:
            p["maybe"] = other["name"]
    return parties
