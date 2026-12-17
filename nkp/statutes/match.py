"""Link a case's cited section to the official file and the place in it, or say why it can't.

Input is a provision as the app shows it ("प्रमाण ऐन, 2031 — दफा 23(7)", "नेपालको संविधान, 2072 — धारा 88"),
the case's decision date (BS) and, for a constitution read from a bare "संविधान", whether that reading was
inferred or uncertain. Output says "found" (with the file, the section and the page areas to show) or
"unavailable" (with the reason). Anything short of a clean match is flagged as uncertain, in words.
"""
import json
import re

from . import store

DEV = str.maketrans("०१२३४५६७८९", "0123456789")
UNAVAILABLE = "information unavailable"
SEC_RX = re.compile(r"^\s*(दफा|धारा|नियम|उपदफा|उपधारा|उपनियम)\s*(\d{1,3})\s*([क-ह])?\s*((?:\([^)]*\)\s*)*)")
MAHAL_RX = re.compile(r"^\s*(.+?)\s*महल(?:को)?\s*([0-9०-९]{1,3})\s*([क-ह])?\s*((?:\([^)]*\)\s*)*)\s*(?:नं\.?|नम्बर)?\s*$")
KIND_WORD = {"धारा": "constitution", "उपधारा": "constitution", "दफा": "act", "उपदफा": "act", "नियम": "regulation", "उपनियम": "regulation"}
KIND_NE = {"constitution": "संविधान", "act": "ऐन", "regulation": "नियमावली", "ordinance": "अध्यादेश"}
CURRENT_CONSTITUTION = "नेपालको संविधान, 2072"


def norm(s):
    s = (s or "").translate(DEV)
    s = re.sub(r"(?<=[ऀ-ॿ]):(?=[ऀ-ॿ])", "ः", s)   # the visarga typed as a colon: "अन्त:शुल्क" = "अन्तःशुल्क"
    return re.sub(r"[\s,()\[\]\-–—.।:‌‍'\"‘’“”]", "", s)


def fold(s):
    """Spelling variants that change nothing: long/short vowels, chandrabindu, nasal + halant before a consonant."""
    s = norm(s)
    s = s.replace("ी", "ि").replace("ू", "ु").replace("ँ", "ं").replace("ॅ", "")
    s = s.replace("ङ्ग", "ङ")   # बैङ्किङ्ग = बैंकिङ
    s = re.sub(r"[ङञणनम]्(?=[क-ह])", "ं", s).replace("ङ", "ं")
    s = s.replace("श", "स").replace("ष", "स").replace("व", "ब")
    return re.sub(r"^नेपाल(?:को)?", "", s)


def mahal_key(name):
    """"ज्यानको महल", "ज्यान सम्बन्धीको", "ज्यानसम्बन्धीको" -> one key."""
    k = fold(re.sub(r"\s*महल(?:को)?\s*$", "", name or ""))
    k = re.sub(r"[,।().]", "", k).replace(fold("सम्बन्धी"), "").replace(fold("सम्बन्धि"), "")
    return re.sub(r"को$", "", k)


_MAHALS = {}


def find_mahal(con, doc_id, name):
    """(key, name as cited, uncertainty note) for a महल named in a judgement, or (None, name, None).
    The extracted citation can carry words before the name ("प्रतिवादीलाई ज्यानको"), and judgements shorten
    or respell names ("जबर्जस्ती करणी", "अंश धन" for स्त्री अंश धन): a shortened name is matched only when it fits
    one महल, and flagged."""
    if doc_id not in _MAHALS:
        _MAHALS[doc_id] = {r[0].split("/")[0] for r in con.execute("SELECT label FROM sections WHERE doc_id=?", (doc_id,))}
    keys = _MAHALS[doc_id]
    loose = lambda k: k.replace("्", "").replace("ा", "").replace("र", "")
    words = name.split()
    for i in range(len(words)):   # the name, then without its first words
        cited = " ".join(words[i:])
        k = mahal_key(cited)
        if not k:
            continue
        if k in keys:
            return k, cited, None
        same = [x for x in keys if loose(x) == loose(k)]
        if len(same) == 1:
            return same[0], cited, None
    for i in range(len(words)):
        cited = " ".join(words[i:])
        k = loose(mahal_key(cited))
        if len(k) < 3:
            continue
        part = [x for x in keys if loose(x).endswith(k)] or [x for x in keys if k in loose(x)]
        if len(part) == 1:
            return part[0], cited, "The judgement names the महल \"%s\"; NajirKosh matched it to the only महल whose name ends that way. Check the heading in the file." % cited
    return None, name, None


def split_title(t):
    """'सुशासन (व्यवस्थापन तथा सञ्‍चालन) ऐन, २०६४' -> (name, 2064)."""
    t = (t or "").translate(DEV)
    m = re.search(r"[,\s]\s*(\d{4})\s*(?:[(।].*)?$", t)
    if m:
        return t[:m.start()].strip(" ,"), int(m.group(1))
    return t.strip(), None


def split_act(a):
    m = re.match(r"^(.*?)[,\s]+(\d{4})$", (a or "").strip())
    return (m.group(1).strip(), int(m.group(2))) if m else (a.strip(), None)


def bs_tuple(s):
    m = re.match(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", (s or "").translate(DEV))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def fmt_bs(t):
    return "%04d-%02d-%02d" % t


_DOCS = {"key": None, "docs": []}


def docs(con):
    key = con.execute("SELECT COUNT(*), MAX(indexed_at) FROM docs").fetchone()
    key = tuple(key)
    if _DOCS["key"] != key:
        rows = con.execute("SELECT * FROM docs WHERE file IS NOT NULL AND indexed_at IS NOT NULL"
                           " AND (sections_found > 0 OR structure = 'scanned')"
                           " AND COALESCE(structure, '') <> 'original'").fetchall()   # 'original': see original()
        out = []
        for r in rows:
            name, year = split_title(r["title"])
            if r["kind"] == "constitution" and year is None and norm(name) == norm("नेपालको संविधान"):
                year = 2072
            out.append({"row": r, "name": name, "year": year, "n": norm(name), "f": fold(name)})
        _DOCS.update(key=key, docs=out)
    return _DOCS["docs"]


def original(con, doc, label):
    """(doc row, section row, day it was repealed) of a section the current file no longer has, from the law as first
    published in the gazette (structure 'original'), or None."""
    from .extra import entry
    for r in con.execute("SELECT * FROM docs WHERE structure='original' AND file IS NOT NULL AND indexed_at IS NOT NULL").fetchall():
        name, year = split_title(r["title"])
        if fold(name) == doc["f"] and year == doc["year"]:
            row = con.execute("SELECT * FROM sections WHERE doc_id=? AND label=?", (r["id"], label)).fetchone()
            e = entry(r)
            if row and e:
                return r, row, bs_tuple(e["repealed_on"])
    return None


def order_dates(text, name, word, label):
    """The dates of the orders in which a judgement cites a section: "…नियमावली, 2073 को नियम 64 बमोजिम … भन्ने उच्च
    अदालत पाटनको मिति 2074।2।25 को आदेश". [] unless every place that cites it gives such a date."""
    base, year = split_title(name)
    text = (text or "").translate(DEV)
    rx = re.compile(re.escape(base.strip()) + r"\s*,?\s*" + str(year) + r"\s*(?:को|का)?\s*" + word + r"\s*" + re.escape(label) + r"(?![\dक-ह])")
    out = []
    for m in rx.finditer(text):
        after = re.split(r"\n(?!\s*आदेश)", text[m.end():m.end() + 400])[0]
        d = re.search(r"मिति\s*(\d{4}\D\d{1,2}\D\d{1,2})(?!\d)[^।]{0,60}?आदेश", after)
        if not d or re.search(r"(?<!\d)\s*।(?!\s*\d)", after[:d.start()]):   # another sentence
            return []
        out.append(bs_tuple(d.group(1)))
    return [x for x in out if x]


def newest(cands):
    return max(cands, key=lambda d: (d["row"]["last_seen"] or "", d["row"]["id"]))


def unavailable(reason, **kw):
    return dict(status="unavailable", message=UNAVAILABLE, reason=reason, **kw)


NOT_FOUND = "this law isn't among the laws on lawcommission.gov.np, moljpa.gov.np or the other government sites NajirKosh uses (it may have been repealed, replaced or renamed)"


# Names the judgements use for a law NajirKosh holds under another title (Suyog, 2026-12-04). probable=True when
# the reading is a likely one, not a certain one: it is then shown as uncertain.
ALIASES = [
    ("मुलुकी फौजदारी कार्यविधि (संहिता) ऐन, 2074", "मुलुकी फौजदारी कार्यविधि संहिता, 2074", False),
    ("मुलुकी फौजदारी संहिता, 2074", "मुलुकी अपराध संहिता, 2074", False),
    ("मुलुकी फौजदारी अपराध संहिता, 2074", "मुलुकी अपराध संहिता, 2074", True),
    ("भूमिसुधार ऐन, 2021", "भूमि सम्बन्धी ऐन, 2021", False),
    ("सरकारी ठेक्का बन्दोवस्त ऐन, 2020", "रकम र सरकारी ठेक्का बन्दोबस्त ऐन, 2020", False),
    ("विकास ऐन, 2045", "नगर विकास ऐन, 2045", False),
    ("सम्पत्ति शुद्धीकरण निवारण ऐन, 2064", "सम्पत्ति शुद्धीकरण (मनी लाउन्डरिङ्ग) निवारण ऐन, 2064", False),
    ("सम्पत्ति शुद्धीकरण (Money Laundering) निवारण ऐन, 2064", "सम्पत्ति शुद्धीकरण (मनी लाउन्डरिङ्ग) निवारण ऐन, 2064", False),
    ("न्याय परिषद् ऐन, 2073", "न्याय परिषद ऐन, 2073", False),
    ("निरूपण तथा मेलमिलाप आयोग ऐन, 2071", "बेपत्ता पारिएका व्यक्तिको छानविन, सत्य निरुपण तथा मेलमिलाप आयोग ऐन, 2071", False),
    ("भूमिसम्बन्धी नियमावली, 2021", "भूमि सम्बन्धी नियमहरु, 2021", False),
    ("स.मु.स.ऐन, 2049", "सरकारी मुद्दा सम्बन्धी ऐन, 2049", False),
    ("वन्यजन्तु संरक्षण ऐन, 2029", "राष्ट्रिय निकुञ्ज तथा वन्यजन्तु संरक्षण ऐन, 2029", False),
    ("पेटेन्ट डिजाइन तथा ट्रेडमार्क ऐन, 2022", "पेटेण्ट डिजाइन र ट्रेडमार्क ऐन, 2022", False),
    ("पेटेन्ट डिजायन तथा ट्रेडमार्क ऐन, 2022", "पेटेण्ट डिजाइन र ट्रेडमार्क ऐन, 2022", False),
    ("निजी लगानीसम्बन्धी ऐन, 2063", "पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानी सम्बन्धी ऐन, 2063", False),
    ("संविधानसभा (व्यवस्थापिका संसदको कार्य सञ्चालन) नियमावली, 2065", "संविधानसभा नियमावली, 2065", False),
    ("केही सार्वजनिक (अपराध र सजायँ) ऐन, 2027", "केही सार्वजनिक (अपराध र सजाय) ऐन, 2027", False),
    ("बालश्रम (निषेध र नियन्त्रण गर्ने) ऐन, 2056", "बाल श्रम (निषेध र नियमित गर्ने) ऐन, 2056", True),
    ("मध्यस्थ ऐन, 2055", "मध्यस्थता ऐन, 2055", True),
    ("स्वास्थ्य सेवा ऐन, 2075", "जनस्वास्थ्य सेवा ऐन, 2075", True),
    ("वित्तीय संस्थासम्बन्धी ऐन, 2063", "बैङ्क तथा वित्तीय संस्था सम्बन्धी ऐन, 2063", True),
]
_ALIAS = {}


def alias(name, year):
    """(target name, target year, probable) for a name in ALIASES, or None."""
    if not _ALIAS:
        for a, t, prob in ALIASES:
            an, ay = split_act(a)
            tn, ty = split_act(t)
            _ALIAS[(fold(an), ay)] = (tn, ty, prob)
    return _ALIAS.get((fold(name), year))


def find_doc(con, act):
    """(doc, notes) or (None, reason)."""
    name, year = split_act(act)
    if name.endswith(" नियम") or name.endswith("सम्बन्धी नियम"):   # a नियमावली written "…सम्बन्धी नियम, 2050" (TU's own title)
        name += "ावली"
    # words before a court's own rules stuck to the name ("छलफलको लागि पुनरावेदन अदालत नियमावली", "२०२ नं. तथा …"): no
    # law is called that, so the name starts at the court (2026-12-16)
    court = re.search(r"\s((?:पुनरावेदन|उच्च|जिल्ला|सर्वोच्च) अदालत नियमावली)$", name)
    if court and year:
        name = court.group(1)
    al = alias(name, year)
    if al:
        doc, notes = find_doc(con, "%s, %d" % (al[0], al[1]))
        if doc is not None and al[2]:
            notes = ["The judgement names the law \"%s\"; it is probably the %s. Please confirm in the judgement." % (act, doc["row"]["title"])] + list(notes)
        return doc, notes
    if year is None and norm(name) == norm("नेपालको संविधान"):
        year = 2072   # the app's name for the 2072 constitution; the older one is always written "नेपालको संविधान, २०१९"
    if year is None and norm(name) == norm("मुलुकी ऐन"):
        year = 2020   # the judgements' "मुलुकी ऐन" is the one of 2020 (the 1910 one is always named with its year)
    ds = docs(con)
    if not ds:
        return None, "the laws from lawcommission.gov.np haven't been downloaded yet"
    n, f = norm(name), fold(name)
    if year:
        exact = [d for d in ds if d["n"] == n and d["year"] == year]
        if exact:
            return newest(exact), []
        # fold() reads "सङ्गठन" as "संठन" but "संगठन" as "संगठन": compare without the ग after the nasal too
        ng = lambda x: x.replace("ंग", "ं")
        loose = [d for d in ds if (d["f"] == f or ng(d["f"]) == ng(f)) and d["year"] == year]
        if loose:
            d = newest(loose)
            return d, ["The judgement spells the law's name a little differently (\"%s\"); matched to \"%s\"." % (act, d["row"]["title"])]
        bare = lambda x: x.replace(fold("सम्बन्धी"), "").replace(fold("सम्बन्धि"), "")
        nearly = [d for d in ds if bare(d["f"]) == bare(f) and d["year"] == year]
        if len({d["row"]["title"] for d in nearly}) == 1:   # "करार ऐन, 2023" for करार सम्बन्धी ऐन, २०२३
            d = newest(nearly)
            return d, ["The judgement names the law \"%s\"; NajirKosh matched it to \"%s\", the only law of that year whose name differs only by सम्बन्धी." % (act, d["row"]["title"])]
        same_name = [d for d in ds if d["f"] == f]
        if same_name:
            return None, "the official sites have %s, but not the %d law the judgement cites (it may have been repealed or replaced)" % (
                ", ".join(sorted({d["row"]["title"] for d in same_name})), year)
        return None, NOT_FOUND
    cands = [d for d in ds if d["n"] == n] or [d for d in ds if d["f"] == f]
    titles = sorted({d["row"]["title"] for d in cands})
    if len(titles) == 1:
        d = newest(cands)
        return d, ["The judgement names the law without its year; it is matched to the only law of that name NajirKosh has, \"%s\"." % d["row"]["title"]]
    if len(titles) > 1:
        return None, "the judgement gives no year and the official sites have more than one law of that name (%s)" % ", ".join(titles)
    return None, NOT_FOUND


def probable_constitution(decided_ad, sec):
    """For a bare "संविधान" the judgement's wording doesn't settle: the constitution in force on the decision date,
    as a probable reading only (a case filed under one constitution and decided under the next may mean the old one)."""
    from nkp import constitution as C
    k = C.era_on(decided_ad)
    if not k:
        return None, "it isn't clear which constitution the judgement means, and its decision date isn't known"
    m = re.search(r"(\d{1,3})", sec or "")
    if m and int(m.group(1)) > C.BY_KEY[k][5]:
        return None, ("it isn't clear which constitution the judgement means; the one in force on the decision date (%s) "
                      "has no धारा %s, so it likely means another" % (C.NAME[k], m.group(1)))
    return C.NAME[k], ("The judgement says only \"संविधान\", and its wording doesn't settle which constitution it means. It is "
                       "probably the %s, the one in force on the decision date (%s AD). Please confirm in the judgement: a case "
                       "filed under an earlier constitution may cite that one." % (C.NAME[k], decided_ad))


GUESS = {"ref": "The judgement writes only \"उक्त / सोही …को अनुसूची\" here; NajirKosh reads it as a schedule of the law named "
                 "before it. This is a reading, not the judgement's words: please confirm in the judgement.",
         "word:दफा": "The judgement writes \"दफा\" right after the name of this नियमावली, which is numbered in नियम; NajirKosh "
                     "shows the नियम of that number. Please confirm in the judgement.",
         "word:धारा": "The judgement writes \"धारा\" right after the name of this नियमावली, which is numbered in नियम; NajirKosh "
                      "shows the नियम of that number. Please confirm in the judgement.",
         # nkp/seclink.py Linker._ref_law (2026-12-12)
         "ref-bare": "The judgement writes only \"ऐनको / नियमावलीको\" here, without naming the law; NajirKosh reads it as "
                     "the law of that kind named last before it. Please confirm in the judgement.",
         "ref-far": "The judgement writes only \"उक्त / सोही / ऐ. …\" here, and the law was last named in an earlier "
                    "paragraph; NajirKosh reads it as that law. Please confirm in the judgement.",
         "ref-parent": "The judgement writes only \"ऐनको / नियमावलीको\" here, after naming a law of the other kind; NajirKosh "
                       "reads it as the act (or नियमावली) of the same name. Please confirm in the judgement.",
         # nkp/mahal.py (2026-12-12)
         "mahal-ref-far": "The judgement writes only \"सोही / उक्त / ऐ. महलको\" here, and the महल was last named in an earlier "
                          "paragraph; NajirKosh reads it as that महल. Please confirm in the judgement.",
         "mahal-ref-bare": "The judgement writes only \"उक्त / सोही / ऐ. N नं.\" here, without naming the महल; NajirKosh reads it as "
                           "the महल cited just before it. Please confirm in the judgement.",
         "mahal-short": "The judgement names this महल in a shortened or different form; NajirKosh matched it to the only "
                        "महल heading that fits. Please confirm in the judgement."}


def resolve(con, prov, decided_bs=None, const_flag=None, with_crops=True, general=False, decided_ad=None, guess=None, text=None):
    """general: for the section's own page, not one judgement: no decision date to compare the text with.
    guess: the judgement-reader's code when the section's law or kind is NajirKosh's reading (GUESS).
    text: the judgement, to see when the order that cites a since-repealed section was made."""
    res = _resolve(con, prov, decided_bs, const_flag, with_crops, general, decided_ad, text)
    if guess:
        why = GUESS.get(guess, "Which law this belongs to is NajirKosh's reading, not the judgement's words: please confirm in the judgement.")
        if res.get("status") == "found":
            res["flags"] = [why] + list(res.get("flags") or [])
            res["certain"] = False
    return res


def _resolve(con, prov, decided_bs=None, const_flag=None, with_crops=True, general=False, decided_ad=None, text=None):
    act, sep, sec = prov.partition(" — ")
    if not sep:
        return unavailable("no section number is given")
    probable = None
    if "अनिश्चित" in act:
        act, probable = probable_constitution(decided_ad, sec)
        if act is None:
            return unavailable(probable)
    doc, notes = find_doc(con, act)
    if doc is None:
        return unavailable(notes)
    r = doc["row"]
    flags = ([probable] if probable else []) + list(notes)
    if r["structure"] == "scanned":
        return unavailable("the only official copy NajirKosh found is a scanned page of the Nepal Gazette (the law as first published), "
                           "whose text can't be read to find the section; open the file to read it", doc=doc_info(r))
    mahal = r["structure"] == "mahal"
    m = MAHAL_RX.match(sec) if mahal else SEC_RX.match(sec)
    if mahal and not m:
        return unavailable("%s is numbered by महल and नं., and the judgement's citation (\"%s\") names no महल" % (r["title"], sec), doc=doc_info(r))
    if not m:
        return unavailable("the section number couldn't be read from \"%s\"" % sec)
    if re.match(r"\s*\S+\s*\d+\.\d", sec):      # "नियम 10.1" is not नियम 10
        return unavailable("the judgement cites %s by chapter and number, and the official file NajirKosh has of \"%s\" doesn't number its rules that way" % (sec, r["title"]), doc=doc_info(r))
    if mahal:
        name, num, letter, sub = m.group(1).strip(), m.group(2).translate(DEV), m.group(3) or "", (m.group(4) or "").strip()
        key, name, note = find_mahal(con, r["id"], name)
        if key is None:
            return unavailable("no महल named \"%s\" was found in the official file of \"%s\"" % (name, r["title"]), doc=doc_info(r))
        if note:
            flags.append(note)
        word = name + " महल"
        label = "%s/%s%s" % (key, num, letter)
    else:
        word, num, letter, sub = m.group(1), m.group(2), m.group(3) or "", (m.group(4) or "").strip()
        label = num + letter
    info = []
    if r["structure"] == "bill":
        flags.append("The only copy NajirKosh found is the bill (विधेयक) as put to the legislature; the act as passed may differ. Please check the gazette.")
    if r["structure"] == "translation":
        flags.append("The only copy NajirKosh found is the Law Commission's English translation; the Nepali text is the authoritative one.")
    if "repealed" in r.keys() and r["repealed"]:
        info.append("This law has since been repealed; the text shown is the copy %s keeps among its repealed laws." % r["source"])
    if const_flag in ("i", "u") and r["kind"] == "constitution" and not probable:
        flags.append("The judgement says only \"संविधान\"; NajirKosh read it as %s from the judgement's text and date%s." % (
            act, " but the signals disagree" if const_flag == "u" else ""))
    want = None if mahal else KIND_WORD.get(word)
    have = "act" if r["kind"] == "ordinance" else r["kind"]
    if want and want != have and have == "constitution":
        # a constitution has only धारा, so "संविधान — दफा 88" can only mean धारा 88
        flags.append("The judgement's citation says %s, but a constitution is numbered in धारा; NajirKosh shows धारा %s." % (word, label))
        word = "धारा"
    elif want and want != have:
        return unavailable("the citation says %s, but \"%s\" is %s, which is numbered differently" % (word, r["title"], {
            "constitution": "a constitution (धारा)", "act": "an act (दफा)", "regulation": "a regulation (नियम)"}[have]), doc=doc_info(r))
    row = con.execute("SELECT * FROM sections WHERE doc_id=? AND label=? ORDER BY ord LIMIT 1", (r["id"], label)).fetchone()
    old = None if row or mahal else original(con, doc, label)
    if old:
        o, row, gone = old
        dec = bs_tuple(decided_bs)
        if dec and dec < (doc["year"] or 0, 1, 1):
            return unavailable("this law is from %d, after the decision (%s), so it isn't the law the court applied" % (doc["year"], fmt_bs(dec)), doc=doc_info(r))
        said = "%s %s was repealed on %s, so the current file no longer has it. The text shown is the law as first published in the Nepal Gazette" % (word, label, fmt_bs(gone))
        if dec and dec < gone:
            info.append(said + ", which was in force when this case was decided (%s)." % fmt_bs(dec))
        elif dec:
            made = sorted(set(order_dates(text, o["title"], word, label)))
            if made and made[-1] < gone:
                info.append(said + ". This case was decided after the repeal (%s), but it cites the %s for an order made on %s, when it was in force." % (
                    fmt_bs(dec), word, ", ".join(map(fmt_bs, made))))
            elif made:
                flags.append(said + ". This case cites it for an order made on %s, after the repeal: check which text the court applied." % (
                    ", ".join(fmt_bs(x) for x in made if x >= gone)))
            else:
                flags.append(said + ". This case was decided after the repeal (%s): check which text the court applied." % fmt_bs(dec))
        elif general:
            info.append(said + ".")
        else:
            flags.append(said + ". The decision date isn't known: check which text the court applied.")
        return dict(status="found", certain=not flags, flags=flags, info=info, doc=doc_info(o), cited=prov, word=word,
                    section=label, unit="", sub=sub, crops=crops(o, row, []) if with_crops else [])
    if not row:
        return unavailable("%s %s wasn't found in the official file of \"%s\"" % (word, num + letter + (" नं." if mahal else ""), r["title"]), doc=doc_info(r))
    # which version: the file is the current text; say so when it changed after the decision
    dec = bs_tuple(decided_bs)
    dates = [bs_tuple(x) for x in json.loads(r["amend_dates"] or "[]")]
    dates = [x for x in dates if x]
    # page 1 lists the enactment date and then the amendments, but some files leave the enactment date out:
    # the law's own year (from its title) decides which
    enact_year = doc["year"]
    if dates and (enact_year is None or dates[0][0] in (enact_year, enact_year - 1)):   # sealed late in the year before
        amends = dates[1:]
    else:
        amends = dates
    if dec and enact_year and enact_year > dec[0]:
        return unavailable("this law is from %d, after the decision (%s), so it isn't the law the court applied" % (
            enact_year, fmt_bs(dec)), doc=doc_info(r))
    if "note" in row.keys() and row["note"]:
        flags.append(row["note"])
    marks = json.loads(row["marks"] or "[]")
    for x in marks:   # "दोस्रो संशोधनद्वारा ...": the year of that amendment from the list on page 1
        if not x.get("year") and x.get("ord") and x["ord"] <= len(amends):
            x["year"] = amends[x["ord"] - 1][0]
    if dec:
        later_sec = sorted({x["year"] for x in marks if x.get("year") and x["year"] >= dec[0]})
        unknown = any(not x.get("year") for x in marks)
        later_law = [x for x in amends if x > dec]
        if later_sec:
            flags.append("This section has an amendment footnote from %s, on or after the decision year (%d): the text the court applied may have been different." % (
                ", ".join(map(str, later_sec)), dec[0]))
        elif unknown:
            flags.append("This section carries an amendment footnote that NajirKosh couldn't date; check it on the page.")
        elif later_law:
            own = sorted({x["year"] for x in marks if x.get("year")})
            flags.append(("The law was amended after the decision (%s). " + (
                "This section's own amendment footnotes (%s) are from before the decision, but check them on the page." % ", ".join(map(str, own)) if own
                else "The section shows no amendment mark, but check the footnotes on the page.")) % ", ".join(fmt_bs(x) for x in later_law))
    elif amends and general:
        info.append("The text shown is the law as it stands in the official file, with its amendments (%s). "
                    "A judgement decided before an amendment may have applied different words." % ", ".join(fmt_bs(x) for x in amends))
    elif amends:
        flags.append("The decision date isn't known, and the law has been amended; the text shown is the current one.")
    return dict(status="found", certain=not flags, flags=flags, info=info, doc=doc_info(r), cited=prov, word=word,
                section=num + letter, unit="नं." if mahal else "", sub=sub, crops=crops(r, row, marks) if with_crops else [])


def doc_info(r):
    pdf = r["pdf_url"]
    if pdf and pdf.startswith("supplied:"):   # a file given by hand: served from the app (routes.statute_file)
        pdf = "/api/statute/file/%d.pdf" % r["id"]
    return {"id": r["id"], "title": r["title"], "kind": r["kind"], "kind_ne": KIND_NE.get(r["kind"], ""), "source": r["source"],
            "pdf_url": pdf, "content_url": r["content_url"], "uploaded": r["uploaded"],
            "fetched_at": r["fetched_at"], "sha256": r["sha256"], "repealed": bool("repealed" in r.keys() and r["repealed"]), "amend_dates": json.loads(r["amend_dates"] or "[]"),
            "source_label": r["source_label"] or SOURCE_LABEL.get(r["source"], r["source"]), "note": r["note"], "sheet": r["sheet"] or 1,
            "first_published": r["structure"] == "original"}


SOURCE_LABEL = {"lawcommission.gov.np": "lawcommission.gov.np (Nepal Law Commission)",
                "moljpa.gov.np": "moljpa.gov.np (Ministry of Law, Justice and Parliamentary Affairs)"}


def side(r):
    """The blank margin cut off left and right of a page; the small gazette pages have their numbers near the edge."""
    return 20 if r["structure"] == "original" else 36


def crops(r, row, marks):
    """The page areas that hold the section, top to bottom; the footnotes of a page where it has amendment marks."""
    import fitz
    from . import parse
    from .extra import page_box
    doc = fitz.open(store.PDF_DIR + "/" + r["file"])
    box = page_box(r) if r["structure"] in ("manual", "original") else None
    numbered = r["structure"] == "numbered"
    out = []
    last = min(row["page_end"], row["page"] + 4)
    for p in range(row["page"], last + 1):
        page = doc[p]
        lines = parse.page_lines(page)
        foot = parse.footnote_top(lines, page.rect.height, parse.main_size(doc, r["structure"])) if not box else None
        bottom = foot if foot else page.rect.height - 62
        y0 = row["y0"] - 5 if p == row["page"] else 62 if numbered else parse.HEADER_Y   # 62: below that file's running title
        if box:   # a hand-marked scan: no text lines, so the page's own text area
            bottom = box[1]
            y0 = row["y0"] - 5 if p == row["page"] else box[0]
        y1 = row["y_end"] - 3 if p == row["page_end"] else bottom
        y1 = min(y1, bottom)
        inside = [ln[1] for ln in lines if y0 <= ln[1] < y1 and (ln[3] or ln[4])]
        if numbered and not inside:
            continue   # the section ended on the page before
        if inside and not box:   # no empty paper below the last line
            y1 = min(y1, max(inside) + 24)
        if y1 - y0 > 8:
            out.append({"page": p, "y0": round(y0, 1), "y1": round(y1, 1), "part": "text", "w": round(page.rect.width - 2 * side(r), 1)})
        if foot and marks:
            has = [ln for ln in lines if ln[4] and parse.HEADER_Y < ln[1] < foot and y0 <= ln[1] <= y1]
            pics, pic_notes = parse.mark_pictures(page)   # footnote numbers drawn as pictures
            if numbered or (pic_notes and not has):
                has = [b for b in pics if y0 <= b.y0 <= y1]
            if has:
                out.append({"page": p, "y0": round(foot, 1), "y1": round(max(ln[1] for ln in lines if ln[1] >= foot and ln[1] < page.rect.height - 68) + 18 if numbered else page.rect.height - 68, 1), "part": "footnotes", "w": round(page.rect.width - 2 * side(r), 1)})
    return out


def render(doc_id, page, y0, y1):
    """PNG bytes of that area of the official page (cached)."""
    import os
    import fitz
    path = os.path.join(store.IMG_DIR, "%d_%d_%d_%d.png" % (doc_id, page, round(y0 * 10), round(y1 * 10)))
    if os.path.exists(path):
        return open(path, "rb").read()
    con = store.connect()
    r = con.execute("SELECT file, structure FROM docs WHERE id=?", (doc_id,)).fetchone()
    con.close()
    if not r or not r["file"]:
        return None
    doc = fitz.open(os.path.join(store.PDF_DIR, r["file"]))
    pg = doc[page]
    clip = fitz.Rect(side(r), max(0, y0), pg.rect.width - side(r), min(pg.rect.height, y1))
    png = pg.get_pixmap(matrix=fitz.Matrix(2.2, 2.2), clip=clip, alpha=False).tobytes("png")
    os.makedirs(store.IMG_DIR, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return png


# ------------------------------------------------------------------ the act's प्रस्तावना (preamble)
# The heading's letters are garbled in the text layer ("प्रस्िािना :", "प्र्र्ाविा :", "प्रलिावना :", in Preeti
# "k|:tfjgf M"), but it always starts "प्र" + स/ल/् and ends in a colon, or stands alone on its line. Only a file with
# that heading before its first section is shown; a law without one (most नियमावली, some old acts) says so.
PREAMBLE_RX = re.compile(r"^\s*(?:प्र[सल्]\S{1,10}?\s*[:ःM‍]|प्र[सल्]\S{0,8}(?:ना|िा)\s|k\|:tfjgf)")
PREAMBLE_ALONE = re.compile(r"^\s*(?:प्र[सल्]\S{0,8}(?:ना|िा)|k\|:tfjgf)\s*$")
DOUBLED = re.compile(r"^(\S+?)\1+$")   # "!=!=!=!=": a bold line drawn four times over
_PREAMBLE = {}


# a chapter heading: "परिच्छेद–१" (garbled "पररच्छेद-१", "पररच्िेद-१", "पररच्छेर्द–१"), "भाग १", Preeti "kl/R5]b–!", "efu !"
CHAP_RX = re.compile(r"^(?:प\S{0,3}च्\S{0,5}|kl/R5\]b|भाग|efu)\s*[–\-—]*\s*([0-9०-९!@#$%^&*()]{1,3})(?![0-9०-९])")


def chap_no(t):
    m = CHAP_RX.match(t)
    if not m:
        return None
    try:
        return int(m.group(1).translate(DEV).translate(PREETI_DIGITS))
    except ValueError:
        return None


PREETI_DIGITS = str.maketrans("!@#$%^&*()", "1234567890")


def _areas(body):
    """Page areas for lines [(page, x0, y, text, marks, foot, height, width)], with a page's footnotes where marked."""
    out = []
    for p in sorted({b[0] for b in body}):
        on = [b for b in body if b[0] == p]
        foot, height, w = on[0][5], on[0][6], round(on[0][7] - 72, 1)
        bottom = foot if foot else height - 62
        y0 = min(b[2] for b in on) - 5
        y1 = min(max(b[2] for b in on) + 24, bottom)
        if y1 - y0 > 8:
            out.append({"page": p, "y0": round(y0, 1), "y1": round(y1, 1), "part": "text", "w": w})
        if foot and any(b[4] for b in on) and height - 68 - foot > 8:
            out.append({"page": p, "y0": round(foot, 1), "y1": round(height - 68, 1), "part": "footnotes", "w": w})
    return out or None


def preamble_crops(r):
    """The page areas of the file's प्रस्तावना, top to bottom (with the footnotes of a page where it has amendment
    marks), or None when the file has no प्रस्तावना heading before its first section."""
    key = (r["id"], r["sha256"])
    if key in _PREAMBLE:
        return _PREAMBLE[key]
    import fitz
    from . import parse
    con = store.connect()
    starts = [(x["page"], x["y0"]) for x in con.execute("SELECT page, y0 FROM sections WHERE doc_id=? AND page < 8 ORDER BY ord", (r["id"],))]
    con.close()
    doc = fitz.open(store.PDF_DIR + "/" + r["file"])
    main = parse.main_size(doc)
    start, body, done = None, [], False   # body: (page, x0, y, text, marks, foot, height, width)
    ended = False
    late = False   # the heading came after the first indexed "section" (an amendment list taken for sections)
    for p in range(min(doc.page_count, 8)):
        if start is None and p > 2:
            break
        page = doc[p]
        lines = parse.page_lines(page)
        foot = parse.footnote_top(lines, page.rect.height, main)
        for x0, y, size, t, m in lines:
            if y <= parse.HEADER_Y or (foot and y >= foot):
                continue
            t = DOUBLED.sub(r"\1", t.strip())
            if start is None:
                if PREAMBLE_RX.match(t) or PREAMBLE_ALONE.match(t):
                    start = (p, y)
                    late = bool(starts) and starts[0] < (p, y - 2)
                    body.append((p, x0, y, t, m, foot, page.rect.height, page.rect.width))
                continue
            # it ends where section 1 starts: the indexed start, or a number at the margin the index missed
            num = x0 < 180 and (parse.SEC_RE.match(t) or parse.SEC_ALONE.match(t) or parse.PREETI_RE.match(t) or parse.PREETI_ALONE.match(t))
            if any(sp == p and abs(sy - y) < 3 for sp, sy in starts) or num:
                # after a late heading only a "1." counts as the end: anything else means the file wasn't read right
                done = not late or bool(num and num.group(1).translate(DEV).translate(parse.PREETI) == "1")
                ended = True
                break
            body.append((p, x0, y, t, m, foot, page.rect.height, page.rect.width))
        if ended or (start and p - start[0] >= 3):
            break
    # leave out the centred headings between it and section 1 ("परिच्छेद–१", "प्रारम्भिक", "भाग १")
    heads = []
    while len(body) > 1 and body[-1][1] > 150 and len(body[-1][3]) < 40:
        heads.insert(0, body.pop())
    out = {"preamble": _areas(body) if start and done else None, "prelim": None,
           "prelim_why": "the प्रस्तावना wasn't found, so neither was the part after it"}
    if out["preamble"]:
        out["prelim"], out["prelim_why"] = _prelim(doc, main, heads)
    _PREAMBLE[key] = out
    return out


def _prelim(doc, main, heads):
    """Chapter 1 (प्रारम्भिक): from its heading after the प्रस्तावना to the heading of chapter 2."""
    from . import parse
    first = next((h for h in heads if chap_no(h[3]) == 1), None)
    if first is None:
        return None, "this law isn't divided into परिच्छेद (or भाग) after its प्रस्तावना, so it has no separate प्रारम्भिक part"
    body, end = [], False
    for p in range(first[0], min(doc.page_count, first[0] + 8)):
        page = doc[p]
        lines = parse.page_lines(page)
        foot = parse.footnote_top(lines, page.rect.height, main)
        for x0, y, size, t, m in lines:
            if (p == first[0] and y < first[2] - 1) or y <= parse.HEADER_Y or (foot and y >= foot) or size < main:
                continue
            t = DOUBLED.sub(r"\1", t.strip())
            n = chap_no(t)
            if n is not None and n >= 2 and x0 > 120:
                end = True
                break
            body.append((p, x0, y, t, m, foot, page.rect.height, page.rect.width))
        if end:
            break
    if not end:
        return None, "the heading of the next परिच्छेद wasn't found within eight pages, so where the प्रारम्भिक part ends isn't certain"
    return _areas(body), None


def preamble(con, act):
    """The act's प्रस्तावना as page areas of its official file, or why it can't be shown."""
    if "अनिश्चित" in act:
        return unavailable("it isn't clear which constitution these judgements mean")
    doc, notes = find_doc(con, act)
    if doc is None:
        return unavailable(notes)
    r = doc["row"]
    if r["structure"] == "scanned":
        return unavailable("the only official copy NajirKosh found is a scanned page of the Nepal Gazette, whose text can't be read "
                           "to find the प्रस्तावना; open the file to read it", doc=doc_info(r))
    found = preamble_crops(r)
    cr = found["preamble"]
    if not cr:
        return unavailable("no प्रस्तावना heading was found before the first %s of the official file of \"%s\" (many नियमावली and some "
                           "older laws have none); open the file to check" % ("धारा" if r["kind"] == "constitution" else "section", r["title"]),
                           doc=doc_info(r))
    info = []
    if r["repealed"]:
        info.append("This law has since been repealed; the text shown is the copy %s keeps among its repealed laws." % r["source"])
    pre = dict(status="found", certain=not notes, flags=list(notes), info=info, doc=doc_info(r), cited=act,
               word="प्रस्तावना", section="", unit="", sub="", crops=cr)
    if found["prelim"]:
        pre["prelim"] = dict(pre, word="परिच्छेद १ · प्रारम्भिक" if r["kind"] != "constitution" else "भाग १ · प्रारम्भिक", crops=found["prelim"])
    else:
        pre["prelim"] = unavailable(found["prelim_why"], doc=doc_info(r))
    return pre
