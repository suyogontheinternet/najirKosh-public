"""NajirKosh - local web app.  Run:  python app.py   then open http://127.0.0.1:5000"""
import json
from html import unescape as html_unescape
import os
import re
import shlex

from flask import Flask, abort, jsonify, redirect, request, send_from_directory

from nkp import db
from nkp.bench import display as bench_display
# nkp.extract pulls in BeautifulSoup (slow to import); load it only when first needed so the server starts sooner
def norm(s):
    from nkp.extract import norm as _norm
    return _norm(s)


def name_from_party(s):
    from nkp.extract import name_from_party as _f
    return _f(s)


class _LazySyn:
    def items(self):
        from nkp.extract import SYN
        return SYN.items()

    def __contains__(self, k):
        from nkp.extract import SYN
        return k in SYN

    def __getitem__(self, k):
        from nkp.extract import SYN
        return SYN[k]


SYN = _LazySyn()

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="/static")



def _load_pro():
    """The optional add-on package in pro/ (not part of the public build). NKP_EDITION=free runs without it."""
    import importlib
    import importlib.util
    if os.environ.get("NKP_EDITION") == "free" or importlib.util.find_spec("pro") is None:
        return None
    return importlib.import_module("pro")


PRO = _load_pro()


def _load_hosted():
    """Accounts, plans, payments and the admin page (hosted/, not part of the public build). Only with
    NAJIRKOSH_HOSTED=1; without it the app runs as a single-user local app, as it always has."""
    import importlib
    import importlib.util
    if os.environ.get("NAJIRKOSH_HOSTED") != "1" or importlib.util.find_spec("hosted") is None:
        return None
    return importlib.import_module("hosted")


HOSTED = _load_hosted()

# the law texts (official statute text, the legal dictionary): free since 2026-12-06, shown when their data is here
from nkp import laws  # noqa: E402

JSON_FIELDS = ["case_numbers", "judges", "parties", "categories", "principles", "principle_tags", "acts",
               "provisions", "cited", "institutions"]


def pad_bs(d):
    m = re.match(r"(\d{4})\D(\d{1,2})\D(\d{1,2})", d or "")
    return "%s/%02d/%02d" % (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


def row_to_case(r, full=False, written=True):
    """written: show the page's own wording (False for code that goes on to work with the cleaned text)."""
    c = dict(r)
    for f in JSON_FIELDS:
        c[f] = json.loads(c[f]) if c.get(f) else []
    c.pop("search_blob", None)
    c.pop("subject_norm", None)
    c["flags"] = json.loads(c.pop("record_flags", None) or "{}")
    tag = c.pop("bench_tag", None)
    c["bench_type"] = bench_display(tag or (c["bench"] if c["id"] >= 1000000 else None))   # nkp.gov.np's own इजलास tag (or the court scan's bench line) + English
    if not full:
        c.pop("full_text", None)
    from nkp import tags as _tags, constitution as _const
    # which constitution a bare "संविधान" / "नेपालको संविधान" means (read from this judgement's text)
    _cres = _const.case_result(r["full_text"], c.get("decision_date_ad"), c.get("case_numbers"))
    c["acts"], c["provisions"], c["const_notes"] = _const.resolve_laws(
        c["id"], c.get("acts") or [], c.get("provisions") or [], c.get("decision_date_ad"), res=_cres)
    _raw_acts = list(c.get("acts") or [])
    c["acts"], c["provisions"] = _tags.clean_laws(c.get("acts") or [], c.get("provisions") or [])
    # a law whose year the judgement never writes: the version was picked by the decision date (nkp/lawfind.py)
    _amap = _tags.act_map()
    c["act_notes"] = {(_amap.get(a) or a): n for a, n in json.loads(c.pop("act_notes", None) or "{}").items()
                      if (_amap.get(a) or a) in c["acts"]}
    c["judges"] = _tags.clean_judges(c.get("judges") or [])
    c["institutions"] = _tags.clean_institutions(c.get("institutions") or [])
    c["principle_tags"] = _tags.clean_principle_tags(c.get("principle_tags") or [], _tags.principles_text(c.get("principles")))
    c["decision_date_bs"] = pad_bs(c.get("decision_date_bs"))
    from nkp.scweb import shown as _sc
    if _sc.is_sc(c["id"]):          # a judgement from the Supreme Court's website: scanned pages, no text to show
        c["sc"] = _sc.info(c["id"])
        c["url"] = c["sc"]["url"] if c["sc"] else "https://supremecourt.gov.np/"
    else:
        c["url"] = "https://nkp.gov.np/full_detail/%d" % c["id"]
        if full:
            c["court_pdf"] = _sc.links(c["id"])
    parties = c.get("parties") or []
    if parties:
        a = name_from_party(parties[0]["name"])
        b = name_from_party(parties[1]["name"]) if len(parties) > 1 else ""
        c["short_parties"] = a + (" v. " + b if b else "")
    else:
        c["short_parties"] = ""
    from nkp import ratio
    pd, psrc = ratio.parties_detail({"full_text": r["full_text"], "parties": parties}, short_party)
    from nkp import partyid
    filed = {partyid.key(i["name"]): i["name"] for i in c.get("institutions") or []}
    for p in pd:
        if p.get("inst"):      # link only under the filed spelling, else the page it opens is empty
            p["inst"] = filed.get(partyid.key(p["inst"]))
    from nkp import verbatim
    pg = verbatim.page(c["id"], r["full_text"]) if written else None
    if pg:
        written_parties(pg, pd)
    c["party_line"] = party_line(pd)
    c["short_parties"] = c["party_line"] or c["short_parties"]
    rt = ratio.ratio_for(c["id"])
    c["key_principle"] = ratio.clean_line(rt["primary"]["text"]) if rt["primary"] else ""
    c["ratio_source"] = rt["source"]
    if pg and c["key_principle"]:
        c["key_principle"], ok = pg.block(c["key_principle"])
        if not ok:
            c["kp_unmatched"] = True
    from nkp import tags
    c["about"] = tags.tags_if_ready(c["id"])
    if full:
        c["parties_detail"], c["parties_source"] = pd, psrc
        c["ratio"] = rt
        from nkp import garbled, namecites, textmarks
        lines = (c.get("full_text") or "").split("\n")
        c["marks"] = {
            # its own reference at the head of the text ("निर्णय नं. 7280 ने.का.प. 2060 …") is not a citation
            "cites": [x for x in textmarks.citation_spans(lines) if x["dn"] != c.get("decision_no")]
            + namecites.marks(c["id"], lines),      # and cases cited by the parties' names only
            "unnumbered": None,
            "laws": textmarks.law_spans(lines, c.get("acts") or [], c.get("provisions") or [],
                                        _const.line_spans({**c, "full_text": r["full_text"]}),
                                        # the spellings as extracted, for a tidied name the text doesn't spell out
                                        [(a, (_tags.clean_laws([a], [])[0] or [a])[0]) for a in _raw_acts],
                                        int(str(c.get('decision_date_bs') or '')[:4]) if str(c.get('decision_date_bs') or '')[:4].isdigit() else None),
            "quoted": textmarks.quoted_lines(lines, ratio.windows_for(c.get("decision_no"))),
        }
        for x in c["marks"]["laws"]:           # the name as the Laws tab has it: one law, one name
            law, sep, sec = x["name"].partition(" — ")
            if law not in c["acts"] and _amap.get(law) in c["acts"]:
                x["name"] = _amap[law] + sep + sec
        yr = str(c.get("nkp_year") or "")      # its own "ने.का.प. 2060 अङ्क 9" at the head of the text is not a citation
        c["marks"]["unnumbered"] = [x for x in textmarks.unnumbered_spans(lines, textmarks.citation_spans(lines))
                                    if not (yr and x["line"] < 6 and yr in lines[x["line"]][x["start"]:x["end"]])]
        # English the page shows as meaningless Devanagari, with what it probably says (nkp/garbled.py)
        # the court's own fortnightly bulletin ("स.अ. बुलेटिन 2069 … पृष्ठ 20"): the issue's PDF at that page
        from nkp.bulletins import cite as _bcite, shown as _bshown
        c["marks"]["bulletins"] = _bcite.marks(lines)
        c["bulletins"] = _bshown.for_case(c["id"])          # the court's own summaries of this judgement
        from nkp import laterbench
        c["later_bench"] = laterbench.for_case(c["id"])     # a later full or larger bench on the same question
        c["overrules"] = laterbench.overrules(c["id"])      # and, on that later one, the rulings it overruled
        goodlaw, oldlaws = laterbench.part("goodlaw"), laterbench.part("oldlaws")
        c["old_note"] = oldlaws.note(c["id"])               # laws its headnote names that were replaced since
        c["old_laws"] = oldlaws.of_laws(c["acts"])          # and every old law it cites, for the Laws tab
        c["used"] = goodlaw.for_page(c.get("decision_no"))  # how the later judgements citing it used it
        c["marks"]["garbled"] = garbled.around(garbled.marks(r["full_text"] or ""),
                                               c["marks"]["cites"] + c["marks"]["laws"] + c["marks"]["unnumbered"] + c["marks"]["bulletins"])
    if pg:
        if full:
            show_as_written(c, pg, rt)
        else:
            c["subject"] = pg.title_parts()[1] or c["subject"]
        labelled(c)
    elif written:
        c["not_verbatim"] = True
    return c


# ---- compact summaries for the hover cards (computed here; the database is not changed)
PERSON_TAIL = re.compile(r"^(?:.*\s[बव]स्ने\s+|.*\sरहेक[ोा]\s+|.*\sथुनामा\s+(?:रहेक[ोा]\s+)?)")
LEAD_JUNK = re.compile(r"^(?:(?:रहेक[ोाी]|घर\s*भ[ैइई]|जाहेरीले|प्रतिवेदनले|निर्णयले|पत्र|वादी|प्रतिवादी|श्री(?!\s*\d)|वर्ष\s*\d+\s*(?:को|की)?|को|की|का)\s+)+")


ADDRESSY = re.compile(r"म\.\s*न\.\s*पा|का\.\s*जि|जि\.|जिल्ला|वडा|गा\.?\s*वि\.?\s*स|गाउँ\s*विकास|नगरपालिका|गाउँपालिका|न\.\s*पा|अञ्चल|स्थित|हाल|साबिक|प्रदेश|टोल|मार्ग|घर\s*भई")


# 2026-12-08 (Suyog: a party is only ever a natural or a legal person). A workplace, a post or rank, an address or a
# "…को तर्फबाट" clause before a person's name is a description, not the party: "सर्वोच्च अदालतमा कार्यरत रेखा
# विशेषज्ञ (रा.प.द्वि.प्रा) केशवबहादुर थापा क्षेत्री" is केशवबहादुर थापा क्षेत्री. These were missed because the
# office named in the description was taken as the party (the `inst` shortcut ran first).
WORK_OR_REP = re.compile(r"(?:^|\s|मा)कार्यरत्?\s+|(?:को|का|की)\s*तर्फ[बव]ाट\s+")
POST_WORDS = re.compile(
    r"\([^)]*\)|(?<!\S)(?:ऐ\s*\.\s*(?:को|का|की)?|(?:अख्तियार|अधिकार)\s*प्राप्त\S*|\S*(?:अधिकृत|सुब्बा|खरिदार|विशेषज्ञ|निर्देशक|"
    r"अध्यक्ष|सञ्चालक|संचालक|प्र[बव]न्धक|प्र[बव]न्ध|सचिव|प्रमुख|सदस्य|कर्मचारी|शिक्षक|प्राध्यापक|इ[न्ञ]्?जिनियर|निरीक्षक|"
    r"प्रहरी|हवल्दार|जवान|सिपाही|चिकित्सक|डाक्टर|लेखापाल|प्रशासक|सहायक|अधिकारी|रजिस्ट्रार|श्रेणी|प्रोप्राइटर|प्रतिनिधि|"
    r"कार्यकारी|मुख्य|वरिष्ठ|कनिष्ठ|तह|पदमा|पद|अधिवक्ता|व्यवस्थापक|म्यानेजिं?ङ्?ग?|मेनेजिं?ङ्?ग?|म्यानेजर|मेनेजर|मैनेजर|"
    r"डाइरेक्टर|डाईरेक्टर|डाइरेक्टर|एक्जेक्यु?टिभ|प्रधानपञ्च|होल्डर|नियुक्त)(?=\s|$|,))")


def person_after(s):
    """The person named after a workplace ("…मा कार्यरत") or representation ("…को तर्फबाट") clause, without
    their post; None when what is left isn't plainly a person's name (then the older rules decide)."""
    ms = list(WORK_OR_REP.finditer(s))
    if not ms:
        return None
    t = re.sub(r"\s*समेत\s*$", "", s[ms[-1].end():]).strip(" ,।")
    last = None
    for m in POST_WORDS.finditer(t):
        last = m
    if last:
        t = t[last.end():].strip(" ,।")
    t = re.sub(r"^(?:श्री|श्रीमती|सुश्री)\s+", "", t)
    t = re.sub(r"\s+(?:एवं|एवम्|तथा|र|साथै)$", "", t)
    t = re.sub(r"^(?:(?!डा\.)[ऀ-ॿ]{1,4}\.\s?){2,}\s*", "", t)   # a rank written short: "ना.सु.", "प्र.ना.नि." (not "डा.")
    w = t.split()
    if not 2 <= len(w) <= 5 or re.search(r"\d|[,।:ः()]", t) or ADDRESSY.search(t) or _org_unit(t)             or re.fullmatch(r"(?:को|का|की|मा|ले|बाट)", w[-1]) or re.search(r"(?:को|बाट)$", w[-1]):   # not "कार्की", "शर्मा", "काफ्ले"
        return None
    return t


# "<office>को तर्फबाट <post> <person>": the party is shown as "<office>को तर्फबाट <person>" (Suyog 2026-12-08), where
# the office is the LAST one named before the clause (an address, "…मा कार्यरत", "…कार्यालय रहेको" before it is
# description) and the person is the name alone ("अधिकारप्राप्त ऐ. का सञ्चालक तथा आफ्नो हकमासमेत" dropped).
# "आफ्नो तर्फबाट" (on their own behalf) is not such a clause.
BEHALF_RX = re.compile(r"(?<!आफ्न)(?<!आफ्नै)(?<!आफ्नो )(को|का|की)\s*तर्फ[बव]ाट(?=\s)")
OWN_BEHALF = re.compile(r"(?:(?:तथा|र|एवं|एवम्|साथै)\s*)?आफ्न[ोै]\s*(?:हकमा|तर्फ[बव]ाट)\s*(?:पनि\s*)?(?:समेत\s*)?|"
                        r"(?:अख्तियार|अधिकार)\s*प्राप्त\s*(?:भई|भै|गरी)?\s*|(?<!\S)(?:भई|भै|एवं|एवम्|तथा|र)(?=\s)")
OFFICE_LEAD = re.compile(r"^.*(?:(?:अव)?स्थित|रहेक[ोाी]|भएक[ोाी]|[बव]स्ने|(?<!\S)भई|(?<!\S)भै|कार्यरत्?|हकमा\s*(?:समेत)?|"
                         r"(?:हरू|हरु)(?:को|का|की)\s+(?:आधिकारिक\s+)?(?:ट्रेड\s*युनियन|संस्था|संगठन)?)(?=\s)")


def office_before(t):
    """The last office or organisation named in t (the text before "को तर्फबाट"), or None when unclear."""
    t = OFFICE_LEAD.sub("", t).strip(" ,।")
    segs = [x.strip() for x in t.split(",")]
    while len(segs) > 1 and (ADDRESSY.search(segs[0]) or segs[0].split()[-1:] and segs[0].split()[-1] in DISTRICTS):
        segs.pop(0)   # "काठमाडौं जिल्ला, <office>" (a comma inside a name, "महिला, कानून र विकास मञ्च", stays)
    t = ", ".join(segs)
    t = re.sub(r"^(?:श्री\s+|मुख्य\s+कार्यालय\s+)", "", t).strip(" ,।")
    w = t.split()
    if not w or len(w) > 9 or re.search(r"\d|वडा|वार्ड|टोल|मार्ग|[बव]स्ने|घर\s*भई|(?<!\S)हाल(?!\S)|साबिक", t) or re.match(r"(?:ऐ\s*\.|सो\s|उक्त\s|निज|ऐ\s)", t):
        return None
    return t


def behalf_parts(s):
    """(office, को/का/की, person) for "<office>को तर्फबाट <post> <person>", or None. office is None when unclear."""
    ms = list(BEHALF_RX.finditer(s))
    if not ms:
        return None
    m = ms[-1]
    after = s[m.end():]
    after = re.sub(r"^.*[बव](?:स्|स)ने(?=\s)", "", after)        # "… ऐ.ऐ. बस्ने <person>"
    after = re.sub(r"\s*(?:समेत\s*)?(?:विरुद्ध|विरूद्ध|विरुद्व)\s*$", "", after)   # "… विरुद्ध" ran on from the next line
    rest = OWN_BEHALF.sub(" ", after).strip(" ,।")
    who = person_after("को तर्फबाट " + rest)
    if not who:
        # no one named, only the post ("कर कार्यालय नेपालगंजकोतर्फवाट प्रमुख कर अधिकृत"): the post stands for the person
        post = re.sub(r"^(?:ऐ\s*\.\s*(?:ऐ\s*\.?)?\s*(?:को|का|की)?\s*)", "", rest).strip(" ,।")
        if not post or len(post.split()) > 4 or len(POST_WORDS.sub("", post).split()) > 1 or not POST_WORDS.search(post) or re.search(r"\d", post):
            return None
        office = office_before(s[:m.start()])
        return (office, m.group(1), post) if office else None
    return office_before(s[:m.start()]), m.group(1), who


def short_party(name, inst=None):
    """The party's own name, without addresses or family descriptions.
    '…बस्ने वर्ष 21 को राजेन्द्रबहादुर शाही' -> 'राजेन्द्रबहादुर शाही'; '…को जाहेरीले नेपाल सरकार' -> 'नेपाल सरकार';
    an organisation party -> its name (from the institution extractor when it found one)."""
    s = norm(name or "").replace("समेत", " समेत")
    s = re.sub(r"।(?=\S)", ".", s)                         # "प्रा।लि", "नं।31" written with a danda
    s = re.sub(r"\s*(?:विरुद्ध|विरूद्ध|विरुद्व)\s*$", "", s)   # the next line's "विरुद्ध" ran on
    plus = " समेत" if re.search(r"समेत\s*$", s) else ""
    from nkp import partycheck as _pc
    g = _pc.gov_by(norm(name or ""))
    if g:   # Suyog 2026-12-08: "<requester>को प्रतिवेदनले नेपाल सरकार", with whose report it is
        return g
    if re.search(r"नेपाल\s*सरकार\s*$", s):
        return "नेपाल सरकार"
    if re.search(r"श्री\s*5\s*को\s*सरकार\s*$", s):      # the old name of the government: श्री is part of it
        return "श्री 5 को सरकार"
    b = behalf_parts(s)
    if b:   # Suyog 2026-12-08: "<office>को तर्फबाट <person>", the last office named before the clause and the person
        office, conn, who = b
        return (f"{office}{conn} तर्फबाट {who}" if office else who) + plus
    who = person_after(s)
    if who:   # "<office>मा कार्यरत <post> <person>"
        return who + plus
    if inst:
        return inst + plus
    if s.startswith("नेपाल सरकार,"):          # "नेपाल सरकार, गृह मन्त्रालय…" -> the ministry
        s = s.split(",", 2)[1]
    s = re.sub(r"^\s*समेत\s*को\s+हकमा\s*", "", s)          # "समेतको हकमा <person>": on behalf of all the above
    s = re.sub(r"\s*को\s+हकमा.*$", "", s)                  # "X को हकमा (on behalf of) …" -> X
    # "<organisation>को तर्फबाट <person>": the person who signed for it is the named party
    s = re.sub(r"^.*(?:को|का|की)\s*तर्फ[बव]ाट\s+(?:(?:अख्तियार|अधिकार)\s*प्राप्त\s+)?(?=\S)", "", s)
    s = PERSON_TAIL.sub("", s)
    s = re.sub(r"^.*(?:छोरा|छोरी|श्रीमती|श्रीमान्|नाति|नातिनी|बुहारी|पत्नी)[,\s]+", "", s)
    s = re.sub(r"^.*वर्ष\s*\d+\s*(?:को|की|का)\s+", "", s)
    s = re.split(r"\s*(?:का|को)\s+(?:अध्यक्ष|प्र[बव]न्ध|सञ्चालक|अख्तियार|प्रमुख|महाप्र[बव]न्धक|कार्यकारी)", s)[0]
    s = re.sub(r"(?:का|को)\s+(?:अध्यक्ष|प्र[बव]न्ध|सञ्चालक|अख्तियार|प्रमुख|महाप्र[बव]न्धक|कार्यकारी|सचिव).*$", "", s)
    s = LEAD_JUNK.sub("", s).strip(" ,।")
    s0 = s
    if ADDRESSY.search(s):
        # still an address. A party is a person or an organisation, never a place on its own: drop units that
        # are only a place ("बबरमहल", "काठमाडौं"), take an organisation unit if there is one ("काठमाडौं जिल्ला
        # अदालत, बबरमहल, काठमाडौं"), else the last unit that isn't an address.
        units = [u.strip() for u in re.split(r",\s*", s) if u.strip()]
        names = [u for u in units if not ADDRESSY.search(u) and not re.search(r"\d", u)]
        first = names[-1] if names else units[-1]
        first = re.sub(r"^.*\s(?:[बव]स्ने|रहेक[ोा]|भई)\s+", "", first)
        s = first
        if _place_only(re.sub(r"\s+समेत$", "", first).strip(" ।")):
            # that picked a place: retry with "‚" as a comma too, dropping place-only units
            units = [u.strip(" ।") for u in re.split(r"\s*[,‚]\s*", s0) if u.strip(" ।")]
            units = [re.sub(r"\s+समेत$", "", u) for u in units]
            real = [u for u in units if not _place_only(u)]
            names = [u for u in real if not ADDRESSY.search(u) and not re.search(r"\d", u)]
            orgs = []          # (unit, the organisation's words in it)
            for u in real:
                if not _org_unit(u):
                    continue
                if _ADDR_TAIL.search(u):
                    # "…वडा नं. 12 स्थित <school>": the organisation is what follows स्थित; else it's an address
                    m = re.search(r"स्थित\s+(.+)$", u)
                    if m and _org_unit(m.group(1)) and not _ADDR_TAIL.search(m.group(1)):
                        orgs.append((u, m.group(1)))
                    continue
                orgs.append((u, u))
            if real and real[0] in names and len(real[0].split()) >= 2 and not _org_unit(real[0]):
                s = real[0]          # "<person>, प्रमुख, <municipality>": the person is the party
            elif orgs:
                u, s = orgs[0]
                i = units.index(u) + 1
                nxt = units[i] if i < len(units) else ""
                if s == u and nxt.strip(" .") in DISTRICTS and not any(w.strip(" .,") in DISTRICTS for w in s.split()):
                    s += ", " + nxt          # "प्रमुख जिल्ला अधिकारी, पर्सा": a generic office keeps its district
            elif names:
                s = names[-1]
            s = re.sub(r"^.*\s(?:[बव]स्ने|रहेक[ोा]|भई)\s+", "", s)
        if _place_only(re.sub(r"\s+समेत$", "", s).strip(" ।")):
            # nothing but a place is left: show the description as written rather than a place as the party
            return norm(name)
    s = re.sub(r"\s+समेत$", "", s).strip() + plus
    return s


from nkp.partyid import _DISTRICTS as _D
DISTRICTS = set(_D) | {"काठमाडौँ", "काठमाण्डौं", "काठमाण्डू", "काठमाण्डु", "मोरंग", "लमजुङ्ग", "सुन्सरी",
                       "काभ्रेपलाञ्चोक", "नवलपुर", "रुकुम", "तनहुँ", "पाटन"}
# organisation words: the institution extractor's list plus offices and older bodies it doesn't index
ORG_RX = re.compile(r"अधिकारी|अधिकृत|अञ्चलाधी?श|अञ्चलाधिश|पञ्चायत|कर्पोरेशन|सोसाइटी|संघ|किताबखाना|प्रतिष्ठान|"
                    r"अस्पताल|विद्यालय|क्याम्पस|उद्योग|कोष|केन्द्र|शाखा|अड्डा|अदालत|कार्यालय|कारागार|लि\.|प्रा\.|"
                    r"पालिका|न\.\s*पा|गा\.\s*वि\.\s*स|न\.\s*पं|गा\.\s*पं|मन्त्रालय|विभाग|आयोग|समिति|परिषद|बोर्ड|निगम|"
                    r"संस्थान|प्राधिकरण|सरकार|बैं?ङ?क|प्र\.\s*जि\.\s*अ|जि\.\s*प्र\.\s*का|[भ][ुू]\.\s*सु\.\s*का|नापी")


_ADDR_TAIL = re.compile(r"\d|वडा|वार्ड|घर\s*भ[ईइै]|[बव]स्ने|कार्यरत|सदस्य|अख्तियार")


def _org_unit(u):
    from nkp import institutions
    return bool(ORG_RX.search(u) or any(institutions._kw(t)[0] for t in u.split()))


def _place_only(u):
    """True when a unit names only a place: a district, or one bare word with no organisation in it."""
    w = [x.strip(" .,।") for x in re.sub(r"^श्री\s+", "", u).split() if x.strip(" .,।")]
    if not w or _org_unit(u) or re.search(r"\d", u):
        return False
    return (all(x in DISTRICTS or x == "जिल्ला" for x in w) or len(w) == 1
            or (len(w) == 2 and w[-1] in DISTRICTS))     # "पुल्चोक ललितपुर": a locality and its district


def _partycheck_behalf(name):
    from nkp import partycheck
    return partycheck.BEHALF.fullmatch(name or "")


def written_parties(pg, pd):
    """Party names and descriptions in the page's own words. A heading that can't be matched shows the whole
    description as written instead of the app's shortened form."""
    for p in pd:
        raw = pg.exact(p.get("detail") or p["name"], head=True) or pg.exact(p.get("detail") or p["name"])
        name = pg.exact(p["name"], head=True) or pg.exact(p["name"])
        m = re.match(r"(.+?)\s+समेत$", p["name"])
        if name is None and m and "समेत" in (raw or ""):
            # "<organisation>, <address>समेत" shortened to "<organisation> समेत": the name is on the page,
            # the समेत (and others) belongs to the whole line
            # Only when what follows the name is nothing but its address ("‚ बबरमहल, काठमाडौंसमेत").
            base = pg.exact(m.group(1), head=True) or pg.exact(m.group(1))
            at = raw.find(base) if base else -1
            # and the name already says where ("काठमाडौं जिल्ला अदालत"): "पुनरावेदन अदालत, पाटन" keeps its seat.
            if at >= 0 and any(w.strip(" .,") in DISTRICTS for w in base.split()) and not re.sub(r"^\s*श्री\s*", "", raw[:at]).strip(" ,‚"):
                tail = re.sub(r"\s*समेत\s*।?\s*$", "", raw[at + len(base):])
                units = [u.strip() for u in re.split(r"[,‚]", tail) if u.strip()]
                if all(_place_only(u) or (len(u.split()) <= 2 and not _org_unit(u) and not re.search(r"\d|स्थित|[बव]स्ने|भई|को$|का$", u))
                       for u in units):
                    name = base + " समेत"
        b = _partycheck_behalf(p["name"]) if name is None else None
        if b:   # "<office>को तर्फबाट <person>" (Suyog 2026-12-08): each part as the page writes it
            person = re.sub(r"\s+समेत$", "", b.group(3))
            o = pg.exact(b.group(1), head=True) or pg.exact(b.group(1))
            w = pg.exact(person, head=True) or pg.exact(person)
            if o and w:
                name = f"{o}{b.group(2)} तर्फबाट {w}" + (" समेत" if person != b.group(3) else "")
        if name is None:
            name = raw if raw is not None else p["name"]
            if raw is None:
                p["unverified"] = True
        if raw is None and p.get("detail"):
            p["unverified"] = True
        raw = raw if raw is not None else p.get("detail", "")
        p["name"], p["detail"] = name, raw if raw != name else ""
        if p.get("maybe"):
            p["maybe"] = pg.exact(p["maybe"]) or p["maybe"]
        for k in ("role", "appeal", "orig"):
            if p.get(k):
                p[k] = pg.exact(p[k], head=True) or p[k]
    return pd


def labelled(c):
    """Judge, act and institution names as lists show them: the wording nkp.gov.np uses most for each.
    (The standard spellings stay in the database, where search uses them.)"""
    lab = payload.labels()
    if not lab:
        return c
    J, A, I = lab["judge"], lab["act"], lab["inst"]
    c["judges"] = [J.get(x, x) for x in c.get("judges") or []]
    c["acts"] = list(dict.fromkeys(A.get(x, x) for x in c.get("acts") or []))
    provs = []
    for p in c.get("provisions") or []:
        a, sep, sec = p.partition(" — ")
        provs.append(A.get(a, a) + sep + sec if sep else p)
    c["provisions"] = list(dict.fromkeys(provs))
    c["institutions"] = [dict(i, name=I.get(i["name"], i["name"])) for i in c.get("institutions") or []]
    for key in ("const_notes", "const_inf", "act_notes"):
        if c.get(key):
            c[key] = {A.get(k, k): v for k, v in c[key].items()}
    return c


def show_as_written(c, pg, rt):
    """Turn a full case record (built from the cleaned text) into the page's own wording."""
    subject = pg.title_parts()[1]
    c["subject"] = subject or c["subject"]
    if c.get("bench"):
        c["bench"] = pg.exact(c["bench"], head=True) or c["bench"]
    c["case_numbers"] = [pg.exact(x, head=True) or x for x in c.get("case_numbers") or []]
    lab = payload.labels() or {"judge": {}, "act": {}, "inst": {}}
    # how this judgement itself words each name; None = not found in these words (the app's standard name)
    c["written"] = {}
    for kind, std in (("judge", c.get("judges") or []), ("act", c.get("acts") or []),
                      ("inst", [i["name"] for i in c.get("institutions") or []])):
        for name in std:
            w = pg.judge(name) if kind == "judge" else pg.act(name) if kind == "act" else pg.exact(name)
            c["written"][lab[kind].get(name, name)] = w.strip(" ,।") if w else None
    prins, unmatched = [], []
    for p in c.get("principles") or []:
        text, ok = pg.block(p.get("text") or "")
        prins.append(dict(p, text=text, unmatched=not ok))
    c["principles"] = prins
    items = []
    for p in rt.get("principles") or []:
        text, ok = pg.block(p["text"])
        items.append(dict(p, text=text, unmatched=not ok))
    prim = rt.get("primary")
    if prim:
        text, ok = pg.block(prim["text"])
        prim = dict(prim, text=text, unmatched=not ok)
    c["ratio"] = dict(rt, principles=items, primary=prim)
    if c.get("full_text") is not None and pg.aligned:
        marks = c.get("marks")
        if marks:
            for kind in ("cites", "laws", "unnumbered", "bulletins", "garbled"):
                marks[kind] = [pg.spans(m["line"], [m])[0] for m in marks[kind]]
                if kind == "laws":
                    for m in marks[kind]:
                        a, sep, sec = m["name"].partition(" — ")
                        m["name"] = lab["act"].get(a, a) + sep + sec
                        # a law read under its one name ("निजामती सेवा ऐन"): its wording at the place it was read
                        if not sep and c["written"].get(m["name"], "") is None:
                            c["written"][m["name"]] = re.sub(r"\s+", " ", pg.lines[m["line"]][m["start"]:m["end"]]).strip(" ,।") or None
        c["full_text"] = "\n".join(pg.lines)
        if pg.fixed:
            c["brackets_fixed"] = True      # nkp.gov.np has them as the digits 9 and 0 (nkp/brackets.py)
    else:
        c["not_verbatim"] = True


def party_line(parties):
    """'X वि. Y': the first appellant/petitioner-side party against the first respondent-side party.
    Accepts the side-aware list from ratio.parties_detail, or the raw extracted list."""
    if not parties:
        return ""
    if "side" in parties[0]:
        a = next((p for p in parties if p["side"] == "petitioner"), None)
        b = next((p for p in parties if p["side"] == "respondent" and (not a or p.get("pid", p["name"]) != a.get("pid", a["name"]))), None)
        return " वि. ".join(x["name"] + (" (not matched to the page)" if x.get("unverified") else "") for x in (a, b) if x)
    first = parties[0]
    other = next((p for p in parties[1:] if p["role"].split("/")[0].strip() != first["role"].split("/")[0].strip()), None)
    a = short_party(first["name"])
    b = short_party(other["name"]) if other else ""
    return a + (" वि. " + b if b else "")


GARBLED = re.compile(r"ाा|िि|ेे|््|ैै|ंं")
LEAKED = re.compile(r"बस्ने|वडा\s*नं|पुनरावेदक\s*/|प्रत्यर्थी\s*/|विपक्षी\s*[:：]|निवेदक\s*[:：]|जाहेरीले")


def clean_sentence(t, limit=150):
    t = re.sub(r"\s+", " ", t).strip()
    first = re.split(r"(?<=।)\s", t)[0]
    if len(first) <= limit:
        return first
    cut = first[:limit].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "…"


def key_principle(principles):
    for p in principles:
        t = p.get("text") or ""
        words = t.split()
        if len(t) < 30 or GARBLED.search(t) or LEAKED.search(t[:200]):
            continue
        # Preeti-garbled runs: many long words with no vowel signs
        bare = [w for w in words if len(w) > 6 and not re.search("[ा-ौॢॣ]", w)]
        if len(bare) > 2:
            continue
        return clean_sentence(t)
    return ""


def site_footer():
    """The one footer every page shows (welcome, About, Manual, and the account and legal pages when hosted).
    Each label is in both languages; the page shows the one in its <html lang> (Nepali unless English was picked)."""
    def a(href, ne, en, extra=""):
        return '<a href="%s"%s><span lang="ne">%s</span><span lang="en">%s</span></a>' % (href, extra, ne, en)
    links = [a("/about", "बारेमा", "About"), a("/manual", "सहायता", "Manual"), a("/nkp", "ने.का.प. अङ्कहरू", "NKP issues")]
    if HOSTED:
        contact = HOSTED.config.CONTACT
        links += ([a("/terms", "सर्तहरू", "Terms")] if HOSTED.config.TERMS_ON else []) + [a("/privacy", "गोपनीयता", "Privacy")] + ([a("/refunds", "फिर्ता", "Refunds")] if HOSTED.config.REFUNDS_ON else []) + [
                  a("mailto:" + contact, "सम्पर्क", "Contact", ' title="%s"' % contact)]
    links.append(a("https://nkp.gov.np/", "स्रोत: nkp.gov.np ↗", "Source: nkp.gov.np ↗", ' target="_blank" rel="noopener"'))
    return ('<footer class="site-foot"><div class="wrap">%s<span class="note"><span lang="ne">अनुसन्धानको साधन, कानूनी सल्लाह होइन</span>'
            '<span lang="en">A research tool, not legal advice</span></span></div></footer>' % "".join(links))


def donate_button():
    """The small, faint "Donate" button in the bottom-right corner of every page (static/donate.css)."""
    return ('<link rel="stylesheet" href="/static/donate.css?v=%s">'
            '<a class="nk-donate" href="/donate" title="Buy me a coffee :)">'
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true"><path class="steam" d="M9 2.5c-.8 1 .8 1.8 0 3"/>'
            '<path class="steam s2" d="M13 2.5c-.8 1 .8 1.8 0 3"/><path d="M4 8.5h13v5.5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/>'
            '<path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17"/></svg>'
            '<span class="lab">Donate</span></a>'
            % _mtime("donate.css"))


def _mtime(name):
    try:
        return int(os.path.getmtime(os.path.join(app.static_folder, name)))
    except OSError:
        return 0


@app.context_processor
def _site_footer_for_templates():
    from markupsafe import Markup
    return {"site_foot": Markup(site_footer() + donate_button())}


@app.before_request
def _manual_moved():
    from flask import redirect
    if request.path == "/static/manual.html":        # old links (and the map's Manual link) go to the page with the footer
        return redirect("/manual", 301)


def _page(name, extra=None):
    """A page from static/ with its own scripts and styles stamped by their file times, so a browser never pairs a
    new page with an old cached script after an update (static files are cached for 5 minutes)."""
    from flask import Response
    with open(os.path.join(app.static_folder, name), encoding="utf-8") as f:
        html = f.read()
    if extra:
        html = extra(html)
    html = html.replace("<!--site-foot-->", site_footer())
    if HOSTED:
        html = HOSTED.add_to_page(html)
    if name != "donate.html":
        html = html.replace("</body>", donate_button() + "\n</body>", 1)

    def stamp(m):
        try:
            v = int(os.path.getmtime(os.path.join(app.static_folder, m.group(2))))
        except OSError:
            return m.group(0)
        return f"{m.group(1)}?v={v}"
    if name in ("index.html", "home.html"):             # which rulings a later bench overruled: marked wherever a case is listed
        from nkp import laterbench
        oldlaws = laterbench.part("oldlaws")            # and those whose headnote names a law since replaced
        for var, marks in (("NK_LATER", laterbench.page_marks()), ("NK_OLD", oldlaws.page_marks())):     # on the website: none, except for the administrator
            if marks:
                html = html.replace("</head>", "<script>window.%s = %s;</script>\n</head>" % (var, json.dumps(marks, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")), 1)
    html = re.sub(r'(/static/(app\.js|style\.css|home\.js|home\.css|suggest\.js|continue\.js))(\?v=[^"]*)?', stamp, html)
    resp = Response(html, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/")
def home():
    """The welcome page. Old links that carried the map's state in the address (/?q=…) go on to the map;
    a #… part is passed on by the page itself (the server never sees it)."""
    from flask import redirect
    # only the map's own parameters send people on; tracking tags (?utm_…, ?fbclid) or a cache-buster keep the welcome page
    if any(k in request.args for k in ("q", "g", "w", "p", "view")):
        return redirect("/search?" + request.query_string.decode("utf-8", "replace"), 302)
    from nkp import pages as _pg
    return _page("home.html", _pg.home_head)


@app.route("/search")
def index():
    """The map: search, the graph of precedents and the reading panel."""
    law_opts = HOSTED.law_options() if HOSTED else {}

    def extra(html):
        html = laws.add_to_page(html, **law_opts)
        return PRO.add_to_page(html) if PRO else html
    return _page("index.html", extra)


@app.route("/about")
def about():
    return _page("about.html")


@app.route("/manual")
def manual():
    # the website's edition talks about accounts and plans; the app on a PC gets the one about this PC (make_manual.py)
    return _page("manual-site.html" if HOSTED else "manual.html")


@app.route("/donate")
def donate():
    """Buy me a coffee: the QR code for sending a donation."""
    return _page("donate.html")


@app.route("/api/home")
def home_api():
    """The welcome page's figures, cards and suggestions."""
    from nkp import home as _home
    d = _home.data(helpers())
    d["site"] = HOSTED.site_info() if HOSTED else {"hosted": False}
    return jsonify(d)


HELPERS = None


def helpers():
    return (pad_bs, party_line, key_principle, short_party)


@app.route("/api/cases")
def cases():
    """Lean index of all cases, pre-gzipped and cached on disk (no full texts or headnotes)."""
    from flask import Response
    from nkp import payload
    st = payload.ensure(helpers())
    gz = st["cases_gz"]
    # an ETag lets a returning browser (phones above all) keep its copy: "no-cache" still asks every time, and a
    # 304 answer costs nothing, instead of the ~4 MB again
    if _CASES_ETAG[0] is not gz:
        import hashlib
        _CASES_ETAG[:] = [gz, '"c-' + hashlib.md5(gz).hexdigest()[:20] + '"']
    tag = _CASES_ETAG[1]
    if tag in (request.headers.get("If-None-Match") or ""):
        resp = Response(status=304)
    else:
        resp = Response(gz, mimetype="application/json")
        resp.headers["Content-Encoding"] = "gzip"
    resp.headers["ETag"] = tag
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Vary"] = "Accept-Encoding"
    return resp


_CASES_ETAG = [None, None]
_QUICK = [None, None, None]   # [the cases list, {id: row}, Counter of how often each नि.नं. is cited]


@app.route("/api/quick")
def quick_rows():
    """A few rows of the lean index for a phone's first results, shown while the whole index (~4 MB) is still on its
    way. ?ids=1,2,3 (a search's matches, at most 400); with &top=N the N most-cited of them (then the search's own
    order), else the first 30 as given."""
    from collections import Counter
    from nkp import payload
    try:
        ids = [int(x) for x in (request.args.get("ids") or "").split(",") if x.strip()][:400]
        top = min(int(request.args.get("top") or 0), 30)
    except ValueError:
        abort(400)
    cases = payload.cases_list(helpers())
    if _QUICK[0] is not cases:
        cites = Counter(k["decision_no"] for c in cases for k in c["cited"] if k.get("decision_no"))
        _QUICK[:] = [cases, {c["id"]: c for c in cases}, cites]
    by, cites = _QUICK[1], _QUICK[2]
    rows = [by[i] for i in ids if i in by]
    if top:
        order = {c["id"]: n for n, c in enumerate(rows)}
        rows = sorted(rows, key=lambda c: (-cites.get(c["decision_no"], 0), order[c["id"]]))[:top]
    return jsonify(rows[:30])


@app.route("/api/bootstrap")
def bootstrap():
    """Only what the first screen shows: counts, starter topics, top precedents and the small graph."""
    from flask import Response
    from nkp import payload
    return Response(payload.ensure(helpers())["boot"], mimetype="application/json")


@app.route("/api/warm")
def warm_api():
    """Have the background builds finished (search index, name lists, people list)? The deploy's speed check
    waits for this, so it times searches as visitors get them, not while a one-time rebuild is running."""
    from nkp import payload
    return jsonify({"warm": bool(payload._state.get("warm"))})


@app.route("/api/suggest")
def suggest_api():
    from nkp import payload
    q = strip_titles(norm(request.args.get("q", "")).strip())
    num = case_number_search(q) if len(q) >= 4 else None
    if num:         # a case number (074-CI-0252, रिट नं. 3189): only the judgements that have it
        return jsonify({"entities": [], "cases": [], "exact": None, "casenum": num["casenum"]})
    out = payload.suggest(helpers(), q) if len(q) >= 2 else {"entities": [], "cases": []}
    # a person named in the judgements whose name this is (or begins): "bishweshwor pra" -> विश्वेश्वरप्रसाद कोइराला
    if len(q) >= 4 and not roman.parse_number(q):
        from nkp import people
        out["people"] = [{"v": it["v"], "n": it["n"]} for it in people.prefix(q)]
        if not out["people"] and roman.has_latin(q) and len(q.split()) >= 2:
            # a whole name typed that the list doesn't have ("sher bahadur deuba"): what the search will look for
            out["people"] = [{"v": v, "n": None} for v in name_phrases(q)[:1]]
    if len(q) >= 3 and roman.has_latin(q) and not roman.parse_number(q):
        # romanized Nepali: the Devanagari it will be searched as ("jagga" -> जग्गा), offered first
        notes = []
        terms(q, (), notes)
        c = converted(q, notes)
        if c:
            out["dev"] = c["to"]
    return jsonify(out)


@app.after_request
def compress(resp):
    """gzip text responses; short cache for static files."""
    import gzip as _gz
    if request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "public, max-age=300"
    if (resp.status_code == 200 and "gzip" in request.headers.get("Accept-Encoding", "")
            and not resp.headers.get("Content-Encoding")
            and (resp.mimetype or "").split("/")[-1] in ("json", "javascript", "css", "html")):
        resp.direct_passthrough = False
        data = resp.get_data()
        if len(data) > 1024:
            resp.set_data(_gz.compress(data, 6))
            resp.headers["Content-Encoding"] = "gzip"
            resp.headers["Vary"] = "Accept-Encoding"
    return resp


@app.route("/api/case/<int:cid>")
def case(cid):
    con = db.connect()
    r = con.execute("SELECT *, (SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases WHERE id=?", (cid,)).fetchone()
    if not r:
        from nkp.scweb import shown as _sc
        to = _sc.moved(cid) if _sc.is_sc(cid) else None     # nkp.gov.np has published it since: that one answers
        if to:
            return redirect("/api/case/%d" % to)
        abort(404)
    return jsonify(row_to_case(r, full=True))


def case_link(cid):
    from nkp import pages
    return pages.case_path(cid)


def passages_as_written(cid, clean_text, found):
    from nkp import verbatim
    pg = verbatim.page(cid, clean_text)
    for m in found:
        a, b, marks = m.pop("a"), m.pop("b"), m.pop("marks")
        if pg and pg.aligned:
            i = m["line"]
            m["html"] = (("…" if a > 0 else "") + pg.marked(i, a, b, marks).strip()
                         + ("…" if b < len(pg.clean[i]) else ""))
        else:
            m["not_verbatim"] = True
    return found


@app.route("/api/case/<int:cid>/mentions")
def case_mentions(cid):
    """Where and how this judgement cites an act (?act=) or a section (?section=act — दफा N)."""
    act, section = request.args.get("act"), request.args.get("section")
    if not (act or section):
        abort(400)
    return jsonify(mentions_of(cid, act, section))


def mentions_of(cid, act=None, section=None):
    from nkp import citecontext
    con = db.connect()
    r = con.execute("SELECT *, (SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases WHERE id=?", (cid,)).fetchone()
    if not r:
        abort(404)
    from nkp.scweb import shown as _sc
    if _sc.is_sc(cid):              # scanned pages: there is no text to quote a passage from
        return {"mentions": [], "scan": case_link(cid)}
    c = row_to_case(r, full=True, written=False)
    lab = payload.labels() or {"act": {}}
    back = {v: k for k, v in lab["act"].items()}          # a label from the screen -> the standard name
    if act:
        act = back.get(act, norm(act))
    if section:
        a, sep, sec = section.partition(" — ")
        section = back.get(a, norm(a)) + sep + norm(sec)
    from nkp import brackets
    c["full_text"] = brackets.reading(c.get("full_text") or "")     # "177910" is looked for as "177(1)"
    found = citecontext.mentions(c, act=act, section=section)
    return {"mentions": passages_as_written(cid, r["full_text"], found)}


app.extensions["nkp_mentions"] = mentions_of        # for an add-on (pro/) that quotes passages


@app.route("/api/used/<int:dn>/<int:cid>")
def used_passage(dn, cid):
    """The sentence in which case `cid` used the ruling `dn`: what its label in the Precedents tab was read from."""
    from nkp import laterbench, pages
    got = laterbench.part("goodlaw").passage(dn, cid)
    if not got:
        abort(404)
    m = passages_as_written(cid, got[0], [got[1]])[0]
    spot = re.search(r'<mark class="cite">(.*?)</mark>', m["html"], re.S)           # the citation as the page has it: marked there
    spot = html_unescape(re.sub(r"<[^>]+>", "", spot.group(1))).strip() if spot else str(dn)
    resp = jsonify({"html": m["html"], "not_verbatim": bool(m.get("not_verbatim")), "path": pages.case_path(cid) + "?hl=" + pages._q(spot)})
    resp.headers["Cache-Control"] = "no-store, private"
    return resp


@app.route("/api/citecontext/<int:cid>/<int:dn>")
def cite_context(cid, dn):
    """Where and how case `cid` cites decision number `dn` (for the connection shown on hover)."""
    from nkp import citecontext
    con = db.connect()
    r = con.execute("SELECT id, full_text, principles FROM cases WHERE id=?", (cid,)).fetchone()
    if not r:
        abort(404)
    t = con.execute("SELECT principles FROM cases WHERE decision_no=?", (dn,)).fetchone()
    case = {"id": cid, "full_text": r["full_text"], "principles": json.loads(r["principles"] or "[]")}
    cited_p = json.loads(t["principles"] or "[]") if t else []
    return jsonify({"passages": passages_as_written(cid, r["full_text"], citecontext.citing(case, dn, cited_p)[:3])})


from nkp import roman, payload  # noqa: E402  (search helpers; light modules)


# titles in front of a name are not part of it: "न्यायाधीश कल्याण श्रेष्ठ", "Justice Kalyan Shrestha"
TITLES = re.compile(r"^(?:(?:सम्माननीय|माननीय|का\.?\s*मु\.?|प्रधान\s*न्यायाधीश|न्यायाधीश|न्यायमूर्ति|श्री|hon'?ble|honou?rable|chief\s+justice|justice|judge|mr\.?|ms\.?)\s+)+", re.I)


def strip_titles(q):
    s = TITLES.sub("", q.strip())
    return s if s.strip() else q


def _latin_in_text(w):
    """True if a Latin word is itself written in at least 3 judgements (an English word like "court", or a
    romanized word quoted in an English judgement): then it is searched as typed too."""
    from nkp import searchindex
    post = searchindex._state.get("post") if searchindex.ready() else None
    return bool(post) and len(post.get(w, ())) >= 3


def dev_word(p):
    """Romanized Nepali word -> (the Devanagari word to search, its spelling variants, other words), or
    (None, [], []). The best is the commonest word with the same sound key ("jagga" -> जग्गा, not जग):
    searching every near-sound at once matched words that merely contain a short one (जग in जगत, जगदीश).
    Variants are the same word spelled another way (जवरजस्ती for जबरजस्ती: same sound, about the same length)
    and are searched with it; other words (जग, मोहिया) are only offered."""
    cands = [norm(w).lower() for w in roman.roman_words(_roman_idx(), p)]
    cands = list(dict.fromkeys(c for c in cands if c))
    if not cands:
        return None, [], []
    best = cands[0]
    if roman.key(best) != roman.phon(p):
        # no word in the titles and names sounds exactly like it: the commonest word in the judgements' text that
        # does ("bishweshwor" -> विश्वेश्वर, not विश्वेश्वरलाल)
        from nkp import people
        same = (people._state.get("tokens") or {}).get(people.jkey(p)) or []
        if same and " " not in roman.phon(p):
            w = norm(same[0][1]).lower()
            return w, [], [c for c in cands if c != w][:3]
        # the nearest word is the query plus a case ending ("boksi" -> बोक्सीको): search the word itself, which
        # also finds every ending (search is by substring)
        stem = re.sub(r"(?:को|का|की|ले|मा|लाई|बाट|सँग|हरू|हरु)$", "", best)
        if stem != best and len(stem) >= 3 and roman.key(stem) == roman.phon(p):
            best = stem
    bk = roman.key(best)
    variants = [c for c in cands[1:] if roman.key(c) == bk and abs(len(c) - len(best)) <= 1 and best not in c]
    return best, variants, [c for c in cands[1:] if c not in variants and best not in c]


def initials_dev(p):
    """A romanized word that is initials ("kp", "k.p.", "bp": 2-3 letters, no vowel) -> its Devanagari forms
    ["के.पी.", "केपी"]; [] for anything else."""
    from nkp import people
    w = p.replace(".", "")
    if not re.fullmatch(r"[bcdfghjklmnpqrstvwxyz]{2,3}", w) or not all(c in people.LETTERS for c in w):
        return []
    ls = [people.LETTERS[c] for c in w]
    return [".".join(ls) + ".", "".join(ls)]


def terms(q, drop=(), notes=None, spell=None):
    """Search groups (AND of ORs). notes, if given, gets {"from","to","others"} for every romanized word or
    phrase that was turned into Devanagari, so the page can say what was searched instead. spell, if given (a
    dict), turns on the other spellings of each Devanagari word (रजिष्ट्रेशन -> रजिस्ट्रेसन) and gets
    {spelling: judgements it adds}."""
    q = strip_titles(q)
    try:
        parts = shlex.split(q)
    except ValueError:
        parts = q.split()
    out, conv = [], []
    from nkp import english
    latin_words = [norm(p).lower() for p in parts if roman.has_latin(p)]
    for p in parts:
        p = norm(p).lower()
        if not p:
            continue
        if len(parts) > 1 and english.is_stop(p) and len(latin_words) > 1:
            continue        # "of" in "rule of law" is not a word to find in Nepali judgements
        alts = [p]
        for en, ne in SYN.items():
            if p == en or (len(p) > 3 and en.startswith(p)):
                alts.append(norm(ne).lower())
        if roman.has_latin(p) and not p.isdigit():
            en_alts = [norm(x).lower() for x in payload.english_terms(p)]
            alts += en_alts
            if not en_alts and len(alts) == 1 and not english.is_english(p):
                # romanized Nepali ("jagga"): search its one best Devanagari word instead (and the word as typed
                # only where judgements write it); an English word with a translation is not read as Nepali
                # sounds too ("bail" is not "विल" or "भाइलाल")
                best, variants, others = dev_word(p)
                ini = initials_dev(p)
                if ini:
                    # initials ("kp" in "kp oli"): के.पी. as the judgements write them, not a word that sounds alike (खापा)
                    best, variants, others = ini[0], ini[1:], []
                if best and best not in drop:
                    alts = ([p] if _latin_in_text(p) else []) + [best] + variants
                    conv.append({"from": p, "to": best, "others": others})
        out.append([a for a in dict.fromkeys(alts) if a == p or a not in drop] or [p])
    ql = q.lower().strip()
    if len(parts) > 1 and roman.has_latin(q):
        # a multi-word English term ("natural justice") or a romanized name or phrase ("muluki aparadh samhita")
        found = english.lookup(ql) if english.ready() else []
        if found and not any(it["sure"] for it in found):
            # only a guess for the whole phrase: also put it together from its words (heinous crime: जघन्य अपराध too)
            found += english.phrase(ql, exists=_phrase_exists)
        ne = [it["t"] for it in found]
        if not ne and ql in payload.english_map():
            ne = payload.english_terms(ql)
        if not ne and english.ready():
            # not in the table as a whole: put it together from its words ("heinous crime" -> जघन्य अपराध), keeping
            # only phrases the judgements use
            ne = [it["t"] for it in english.phrase(ql, exists=_phrase_exists)]
        if ne:
            conv = []       # an English topic: no word of it is romanized Nepali ("rule of law" is not "rule of लाभ")
        if not ne and not all(english.is_english(w) for w in ql.split()):
            qn = len(roman.phon(q).replace(" ", ""))
            # only a name that is about the whole query, not one that merely contains it ("jagga bikri" is not
            # "जग्गा बिक्री वितरण छानविन आयोग"): those words are searched one by one instead
            best = sorted((e for e in roman.roman_entities(_roman_idx(), q, 12) if e["score"] >= 1.0
                           and len(re.sub(r"[\d ]", "", e["k"])) <= qn * 1.3 + 2),
                          key=lambda e: len(e["k"]))        # the shortest name that contains the whole query
            ne = [re.sub(r",\s*\d{4}$", "", best[0]["v"].split(" / ")[0])] if best else []
            if ne and ql not in drop and norm(ne[0]).lower() not in drop:
                conv = [{"from": ql, "to": norm(ne[0]).lower(), "others": [], "phrase": True}]
        if ne:
            out = [list(dict.fromkeys([ql] + [a for a in (norm(x).lower() for x in ne) if a not in drop]))]
    if notes is not None:
        notes.extend(conv)
    if spell is not None:
        out = [add_spellings(alts, drop, spell) for alts in out]
    return out


def _phrase_exists(p):
    """True if some judgement has this Devanagari phrase (word index, then the texts of the few candidates)."""
    from nkp import searchindex
    if not searchindex.ready():
        return True
    ids, _ = searchindex.candidates(p)
    return bool(ids) and bool(searchindex.verify(db.connect(), ids, p))


def english_info(ts):
    """For the page: where each Nepali word searched for an English topic came from, and whether it is sure:
    {nepali: {"en": the English, "src": label, "sure": bool}}."""
    from nkp import english
    if not english.ready():
        return {}
    out = {}
    for alts in ts:
        en = alts[0]
        if not roman.has_latin(en):
            continue
        its = english.lookup(en)
        if " " in en and not any(it["sure"] for it in its):
            its = its + english.phrase(en)
        for it in its:
            t = norm(it["t"]).lower()
            if t in alts and t not in out:
                out[t] = {"en": en, "src": english.label(it), "sure": it["sure"]}
    return out


def add_spellings(alts, drop, spell):
    """alts plus the other spellings of each Devanagari word or phrase in it that the judgements really use."""
    from nkp import spelling
    more = []
    for a in alts:
        if not spelling.is_deva(a) or a.isdigit():
            continue
        found = spelling.phrase_variants(a, db.connect()) if " " in a.strip() else spelling.variants(a)
        for v, n in found:
            v = norm(v).lower()
            if v not in drop and v not in alts and v not in more:
                more.append(v)
                spell[v] = max(spell.get(v, 0), n)
    return alts + more


def converted(q, notes):
    """What a romanized query was searched as: {"from": q, "to": "जग्गा बिक्री", "words": notes} or None."""
    if not notes:
        return None
    if notes[0].get("phrase"):
        return {"from": q, "to": notes[0]["to"], "words": notes, "whole": True}
    m = {n["from"]: n["to"] for n in notes}
    words = strip_titles(q).replace('"', " ").split()
    to = " ".join(m.get(norm(w).lower(), w) for w in words)
    return {"from": q, "to": to, "words": notes, "whole": not roman.has_latin(to)}


def unmatched(ts):
    """English-looking words we have no Nepali for: searched only as typed, so they usually find little."""
    return [alts[0] for alts in ts if len(alts) == 1 and roman.has_latin(alts[0]) and not alts[0].isdigit()
            and " " not in alts[0]]


def _roman_idx():
    from nkp import payload as _p, roman as _r
    return _r.build_index(_p._state.get("key"), _p.cases_list(helpers()))


@app.route("/api/search")
def search():
    q = strip_titles(request.args.get("q", "").strip())
    if not q:
        return jsonify({"ids": None})
    drop = {norm(x).lower() for x in request.args.get("drop", "").split("|") if x.strip()}
    from nkp import payload as _pl
    _pl.search_started()     # start-up builds wait while someone searches (nkp/payload.py _idle)
    try:
        data = search_data(q, drop)
    finally:
        _pl.search_done()
    if (not data.get("ids") and data.get("terms") is not None and "number" not in data
            and request.args.get("scope") != "principles" and not request.args.get("exact")):
        # nothing found: try the search again by sound, without filler words, and with fewer words
        try:
            fix = rescue(q, drop)
        except Exception:
            fix = None
        if fix:
            d2 = search_data(fix["q"], drop)
            if d2.get("ids"):
                d2.pop("didyoumean", None)
                d2["rescued"] = dict(fix, **{"from": q})
                data = d2
    return jsonify(data)


# "what a search that found nothing was searched as instead": filler words of a question, the parties' "v." and
# titles are left out, words are matched by sound (nkp/soundalike.py), and words no judgement has with the others go
RESCUE_FILLER = {"नजिर", "नजिरहरू", "नजीर", "सम्बन्धी", "सम्बन्धि", "सम्वन्धी", "सम्बन्धमा", "बारे", "बारेमा", "विषयमा",
                 "बिषयमा", "को", "का", "की", "मा", "ले", "र", "तथा", "मुद्दा", "मुद्दाहरू", "फैसला", "फैसलाहरू",
                 "precedent", "precedents", "najir", "case", "cases", "about", "on", "of", "the", "related",
                 "regarding", "judgement", "judgements", "judgment", "judgments", "dr", "dr.", "doctor", "डा.",
                 "डाक्टर", "vs", "vs.", "v", "v.", "versus", "विरुद्ध", "वि."}


# loanwords typed in Nepali letters for an idea the judgements put in Nepali words: "लिविङ टुगेदर" (living together;
# लिभिङ in the judgements is only "school leaving certificate")
LOAN_TOPICS = {"लिविङ": '"लोग्ने स्वास्नी भई बसे"', "लिभिङ": '"लोग्ने स्वास्नी भई बसे"', "लिभ": '"लोग्ने स्वास्नी भई बसे"',
               "लिव": '"लोग्ने स्वास्नी भई बसे"', "लिभइन": '"लोग्ने स्वास्नी भई बसे"'}
LOAN_SKIP = {"टुगेदर", "इन", "रिलेसनसिप", "रिलेशनसिप", "बस्ने", "बसेको"}


def rescue(q, drop):
    from nkp import soundalike, searchindex, spelling
    if roman.parse_number(q) or not searchindex.wait(5):
        return None
    con = db.connect()
    words = [w.strip("()[],;:—–-") for w in strip_titles(q).replace('"', " ").split()]
    words = [w for w in words if w]
    kept = [w for w in words if norm(w).lower().strip(",;:") not in RESCUE_FILLER]
    left_out = [w for w in words if w not in kept]
    words = kept or words
    changes = []
    lk = {soundalike.loose(k): v for k, v in LOAN_TOPICS.items()}
    loan = [k for k, w in enumerate(words) if spelling.is_deva(w) and soundalike.loose(norm(w).lower().rstrip("्ग")) in lk]
    if loan:
        k = loan[0]
        to = lk[soundalike.loose(norm(words[k]).lower().rstrip("्ग"))]
        gone = [w for w in words if w != words[k] and norm(w).lower() in LOAN_SKIP]
        changes.append({"from": " ".join([words[k]] + gone), "to": to.strip('"')})
        words = [to if j == k else w for j, w in enumerate(words) if w not in gone]
    # letters typed apart ("बल्यक मे लि ङ"): a run of Devanagari pieces, one of them a letter or two, read as one word
    i, out = 0, []
    while i < len(words):
        j = i
        while j < len(words) and spelling.is_deva(words[j]):
            j += 1
        run = words[i:j]
        if len(run) >= 2 and any(len(w) <= 2 for w in run):
            hit = soundalike.word("".join(run))
            if hit:
                changes.append({"from": " ".join(run), "to": hit[0]})
                out.append(hit[0])
                i = j
                continue
        if j > i:
            out.extend(run)         # (not a part of the run: "लि ङ" alone is लिङ्ग, not what was typed)
            i = j
        else:
            out.append(words[i])
            i += 1
    words = out

    def n_of(ws):
        return len(searchindex.search(terms(" ".join(ws), drop), con)) if ws else 0

    # a word found in no judgement (or hardly any): the judgements' word that sounds like it (ब्लकमैलिङ ->
    # ब्ल्याकमेलिङ, sarbhowansatta -> सार्वभौमसत्ता, सैद्दान्तिक -> सैद्धान्तिक)
    fixed = set()
    for k, w in enumerate(words):
        if w.startswith('"'):
            fixed.add(w)
            continue
        n = n_of([w])
        if n > 10:
            continue
        hit = soundalike.word(norm(w).lower())
        if hit and hit[1] >= max(1, 10 * n):
            changes.append({"from": w, "to": hit[0]})
            words[k] = hit[0]
            fixed.add(hit[0])
    # still nothing with every word: leave out the words no judgement has, then, one at a time, the word whose
    # leaving out finds the most (पाटोको in "अध्यादेश सैद्धान्तिक पाटोको विवेचना")
    cnt = {w: n_of([w]) for w in words}
    for w in [w for w in words if not cnt[w] and w not in fixed]:
        if len(words) > 1:
            words.remove(w)
            left_out.append(w)
    while len(words) > 1 and not n_of(words):
        opts = [w for w in words if w not in fixed] or list(words)
        found = {w: n_of([x for x in words if x != w]) for w in opts}
        w = max(opts, key=lambda x: (found[x], -cnt[x]))
        words.remove(w)
        left_out.append(w)
    if not words or not n_of(words) or " ".join(words) == q.strip():
        return None
    return {"q": " ".join(words), "changes": changes, "left_out": [w for w in left_out if w.strip(",;:")]}


def case_number_search(q):
    """दर्ता नं. / मुद्दा नं. / रिट नं. / र.नं. typed in the box (nkp/casenum.py): the judgements with that number, or
    None when the line is something else (or the list of numbers is still being made: the words are searched then)."""
    from nkp import casenum, searchindex
    if not casenum.parse(q):
        return None
    con = db.connect()
    try:
        data = casenum.result(q, searchindex.pub_order(con))
    finally:
        con.close()
    if data:
        by = payload.cases_by_id(helpers())
        for r in data["casenum"]["rows"]:
            c = by.get(r["id"]) or {}
            r["decision_no"], r["subject"] = c.get("decision_no"), c.get("subject") or ""
    return data


@app.route("/api/casenum")
def casenum_api():
    """Is the typed line a case number? {} when not: the page then reads it as a topic, a judge, a section …"""
    return jsonify(case_number_search(request.args.get("q", "")[:200]) or {})


def search_data(q, drop):
    if request.args.get("scope") != "principles" and not request.args.get("exact"):
        data = case_number_search(q)
        if data:
            data["number"] = True
            return data
    names = name_phrases(q) if request.args.get("scope") != "principles" else []
    spell = {}
    resp = search_core(q, drop, [n for n in names if n not in drop], spell)
    data = resp.get_json()
    if spell and data.get("terms"):
        used = {a for alts in data["terms"] for a in alts}
        data["spellings"] = {v: n for v, n in spell.items() if v in used}
    if data.get("terms") and roman.has_latin(q):
        data["english"] = english_info(data["terms"])     # where each Nepali word for an English topic came from
    if data.get("terms") is not None and "number" not in data:
        data["unmatched"] = unmatched(terms(q)) if roman.has_latin(q) else []   # (words you removed don't count)
        data["dropped"] = sorted(drop)
        data["query"] = q
        if request.args.get("scope") != "principles":
            # a party's name (any spelling, Devanagari or romanized): those cases first, then the text matches
            # judges on the bench, by name in any spelling: their cases come first, then parties, then the text
            jm = payload.judge_matches(helpers(), q)
            if jm:
                jids = list(dict.fromkeys(i for it in jm for i in it["ids"]))
                have = set(jids)
                data["ids"] = jids + [i for i in (data.get("ids") or []) if i not in have]
                data["judges"] = [{"v": it["v"], "n": len(it["ids"])} for it in jm]
                data["unmatched"] = []
            pids = [i for it in payload.party_matches(helpers(), q, whole_words=True) for i in it["ids"]]
            if pids:
                pids = list(dict.fromkeys(pids))
                have = set(pids)
                data["ids"] = pids + [i for i in (data.get("ids") or []) if i not in have]
                data["party_ids"] = pids
                data["unmatched"] = []
            if not jm:
                # a judge's name without its middle part (ईश्वर खतिवडा for ईश्वरप्रसाद खतिवडा): offered above the results
                lm = payload.judge_matches(helpers(), judge_words(q), loose=True)
                if 0 < len(lm) <= 3:
                    data["maybe_judges"] = [{"v": it["v"], "n": len(it["ids"])} for it in lm]
                    data["unmatched"] = []
        if len(data.get("ids") or []) <= 2 and not names and not any(data.get(k) for k in ("judges", "maybe_judges", "party_ids")):
            dym = did_you_mean(q, drop)
            if dym and dym["n"] > len(data.get("ids") or []):
                data["didyoumean"] = dym
    return data


# "Read as": the parts of a one-line search that name a judge or the parties ("rape by justice sapana malla",
# "ram bahadur v. nepal sarkar"). Years, acts, sections and numbers are read in the page (static/app.js); this
# finds what needs the name lists. Words that only join the parts ("by", "justice", "cases") are dropped from the rest.
JOIN_WORDS = {"by", "of", "the", "in", "on", "for", "with", "cases", "case", "judgement", "judgements", "judgment",
              "judgments", "decided", "decision", "decisions", "justice", "judge", "judges", "hon'ble", "honble",
              "chief", "cj", "precedent", "precedents", "najir", "najirs", "about", "related", "regarding",
              "न्यायाधीश", "न्या.", "न्या", "माननीय", "प्रधान", "ले", "द्वारा", "को", "का", "की", "सम्बन्धी", "सम्बन्धि",
              "मुद्दा", "मुद्दाहरू", "नजिर", "नजिरहरू", "फैसला", "फैसलाहरू", "इजलास", "बाट"}
JUDGE_CUES = {"by", "justice", "judge", "judges", "hon'ble", "honble", "न्यायाधीश", "न्या.", "न्या", "माननीय", "ले", "द्वारा"}
JUDGE_TITLES = {"श्री", "श्रीमती", "मा.", "मा", "डा.", "डा", "सम्माननीय", "सम्मानित", "का.मु.", "shri", "shree", "hon.", "hon", "dr.", "dr", "mr.", "mr",
                "ms.", "ms", "mrs.", "mrs", "j.", "j", "jj.", "jj", "c.j."}


def judge_words(q):
    """The line without a judge's titles and the words that only join parts ("justice ishwor khatiwada")."""
    return " ".join(w for w in q.split() if w.lower().strip(",;:") not in JOIN_WORDS | JUDGE_TITLES)


_VS = re.compile(r"\s+(?:v\.?|vs\.?|versus|विरुद्ध|वि\.)\s+", re.I)


@app.route("/api/lawname")
def lawname_api():
    """The typed line with laws written short written out ("नि.से.नि. नियम 7.1"): nkp/lawfind.py SHORT and ABBR."""
    from nkp import lawfind
    return jsonify({"q": lawfind.write_out(request.args.get("q", "")[:300])})


@app.route("/api/parse")
def parse_api():
    q = norm(request.args.get("q", "")).strip()
    out = {"judges": [], "parties": [], "rest": q}
    if len(q) < 4 or roman.parse_number(q):
        return jsonify(out)
    words = re.sub(r"(?<![^\s.])(न्या|मा|डा)\.(?=[^\s.])", r"\1. ", q).split()       # "मा.न्या.बबरप्रसाद सिंह"
    low = [w.lower().strip(",;:") for w in words]
    used = [False] * len(words)
    # judges: the longest run of words (up to 5) that names exactly one judge
    for n in range(min(5, len(words)), 0, -1):
        for i in range(0, len(words) - n + 1):
            if any(used[i:i + n]) or low[i] in JOIN_WORDS or low[i + n - 1] in JOIN_WORDS:
                continue
            jm = payload.judge_matches(helpers(), " ".join(words[i:i + n]))
            end = ""
            if not jm:          # "बबरप्रसाद सिंहको", "सिंहले"
                m = re.search(r"(?<=[ऀ-ॿ]{3})(ले|को|का|की|बाट|द्वारा)$", words[i + n - 1])
                if m:
                    end = m.group(1)
                    jm = payload.judge_matches(helpers(), " ".join(words[i:i + n])[:-len(end)])
            if not jm or (len(jm) > 1 and len(jm[0]["ids"]) < 3 * len(jm[1]["ids"])):
                continue
            cue = end == "ले" or (i > 0 and low[i - 1] in JUDGE_CUES) or (i + n < len(low) and low[i + n] in {"ले", "द्वारा"})
            if not cue and not jm[0]["first"]:
                continue        # the end of a judge's name without the first name: it may be someone else's
            if n == 1 and not cue and not (jm[0]["whole"] and len(jm[0]["w"]) > 1):
                continue        # one word alone ("pradhan", a topic word that is also a name) needs "by" / "justice"
            out["judges"].append({"v": jm[0]["v"], "n": len(jm[0]["ids"]), "words": " ".join(words[i:i + n]),
                                  "sure": bool(cue or n >= 2 or jm[0]["whole"])})
            for k in range(i, i + n):
                used[k] = True
    rest_words = [w for k, w in enumerate(words) if not used[k]]
    # the parties: "X v. Y" / "X विरुद्ध Y", each side a party name in the cases
    rest = " ".join(rest_words)
    if _VS.search(rest):
        sides = [s.strip() for s in _VS.split(rest, maxsplit=1)]
        found = []
        for s in sides:
            pm = payload.party_matches(helpers(), s, whole_words=True) if len(s) >= 3 else []
            if pm:
                ids = sorted({i for it in pm for i in it["ids"]})
                found.append({"v": s, "ids": ids})
        if found and len(found) == len([s for s in sides if s]):
            out["parties"] = found
            rest = ""
    if not out["judges"] and not out["parties"]:
        # the whole line is a judge's name without its middle part ("babbar singh"): offered, not taken for granted
        jm = payload.judge_matches(helpers(), judge_words(q), loose=True)
        if len(jm) == 1:
            out["judges"].append({"v": jm[0]["v"], "n": len(jm[0]["ids"]), "words": q, "sure": False})
        return jsonify(out)
    if out["judges"] and all(w.lower().strip(",;:") in JOIN_WORDS | JUDGE_TITLES for w in rest.split()):
        rest = ""               # "मा.न्या. श्री ... ", "... J": only the judge's titles are left
    dotted = {t for t in JUDGE_TITLES if t.endswith(".")} if out["judges"] else set()
    rest = " ".join(w for w in rest.split() if w.lower().strip(",;:") not in JOIN_WORDS | dotted)
    out["rest"] = rest.strip(" ,;:")
    return jsonify(out)


def did_you_mean(q, drop):
    """A Devanagari word that finds almost nothing, one letter away from a common word of the judgements:
    {"q": the search with that word, "word", "n": judgements with it}. Only offered, never searched by itself."""
    from nkp import spelling
    words = strip_titles(q).replace('"', " ").split()
    for i, w in enumerate(words):
        if norm(w).lower() in drop or not spelling.is_deva(w):
            continue
        nr = spelling.nearest(norm(w).lower())
        if nr:
            return {"q": " ".join(words[:i] + [nr[0]] + words[i + 1:]), "word": nr[0], "from": w, "n": nr[1]}
    return None


_ratio_blobs = {"src": None, "blobs": {}}


def ratio_blobs():
    """{case id: the headnotes / ratio text, normalised and lower-cased}, kept until the ratios change
    (normalising all ~10,500 on every search took ~3.5 s)."""
    from nkp import ratio
    data = ratio.all_ratios()
    if _ratio_blobs["src"] is not data:
        out = {}
        for cid, d in data.items():
            texts = [p["text"] for p in d["principles"]] or ([d["primary"]["text"]] if d["primary"] else [])
            b = norm(" ".join(texts)).lower()
            if b:
                out[cid] = b
        _ratio_blobs.update({"src": data, "blobs": out})
    return _ratio_blobs["blobs"]


def name_phrases(q):
    """A romanized name of two or more words ("Prakash Mani Sharma", "babbar prasad singh") is searched as the
    Devanagari name it spells: the words of a judge's or party's name that match it, as written in the
    judgements (प्रकाशमणि शर्मा, बब्बरप्रसाद सिंह). Word by word it came out wrong (मनी, भार) and loose.
    Only when few spellings match (at most 6); "ram bahadur" (dozens of names) stays a phrase."""
    words = strip_titles(q).split()
    if not roman.has_latin(q) or roman.parse_number(q) or q.lower().strip() in payload.english_map():
        return []
    # people named in the judgements' text (politicians, officials, advocates): "bishweshwor prasad koirala",
    # "bishweshworprasad koirala" -> विश्वेश्वरप्रसाद कोइराला
    from nkp import people
    pn = [norm(it["v"]).lower() for it in people.exact(q)] if len(words) >= 2 or len(people.jkey(q)) >= 10 else []
    if len(words) < 2:
        return pn[:6]
    qn = payload._pk(roman.phon(" ".join(words))).replace(" ", "")
    if len(qn) < 6:
        return pn[:6]       # short, but a name with initials ("kp oli") may still be in the people list
    found = [(it["v"], len(it["ids"])) for it in payload.judge_matches(helpers(), q)]
    found += [(it["v"], len(it.get("ids") or ())) for it in payload.party_matches(helpers(), q, whole_words=True)]
    runs, weight = [], {}
    for v, nc in found:
        ws = re.findall(r"[ऀ-ॿ]+", v)
        ks = [payload._pk(roman.key(w)).replace(" ", "") for w in ws]
        for a in range(len(ws)):
            run = ""
            for b in range(a, len(ws)):
                run += ks[b]
                if run == qn:
                    r = norm(" ".join(ws[a:b + 1])).lower()
                    runs.append(r)
                    weight[r] = weight.get(r, 0) + nc
                if len(run) >= len(qn):
                    break
    runs = sorted(dict.fromkeys(runs), key=lambda r: -weight[r])     # the commonest spelling first
    if not (0 < len(runs) <= 6):
        runs = []
    runs += [p for p in pn if p not in runs]
    if not runs:
        # a name that is neither a judge, a party nor in the people list: word by word from the judgements' words,
        # ending in a surname, kept only where that phrase is really written ("sher bahadur deuba" -> शेरबहादुर देउवा)
        runs = [norm(p).lower() for p in people.guess(strip_titles(q), db.connect())]
    return runs[:6]


def search_core(q, drop, names=(), spell=None):
    notes = []
    if request.args.get("scope") == "principles":
        # only the headnotes / ratio of each judgement: a case counts only when that text itself contains the word
        ts = terms(q, drop, notes, spell)
        res = []
        for cid, blob in ratio_blobs().items():
            if all(any(a in blob for a in alts) for alts in ts):
                pos = min([blob.find(a) for a in (ts[0] if ts else []) if blob.find(a) >= 0] or [0])
                res.append({"id": cid, "hits": sum(blob.count(a) for alts in ts for a in alts), "snippet": blob[max(0, pos - 60):pos + 120]})
        res.sort(key=lambda x: -x["hits"])
        return jsonify({"ids": [x["id"] for x in res], "results": res[:300], "terms": ts, "scope": "principles",
                        "converted": converted(q, notes)})
    con = db.connect()
    num = roman.parse_number(q)
    if num and (num.get("dn") or num.get("year")):
        if num.get("dn"):
            rows = con.execute("SELECT id FROM cases WHERE decision_no=?", (num["dn"],)).fetchall()
        else:
            sql, args = "SELECT id FROM cases WHERE nkp_year=?", [num["year"]]
            if num.get("issue"):
                sql += " AND nkp_issue=?"
                args.append(num["issue"])
            rows = con.execute(sql + " ORDER BY pub_order DESC", args).fetchall()
        return jsonify({"ids": [r["id"] for r in rows], "results": [], "terms": [], "number": num})
    ts = terms(q, drop, notes, None if names else spell)
    conv = converted(q, notes)
    if names:
        ts = [list(names)]
        # every spelling is searched: the others show as "also searched" chips, not as "or did you mean"
        conv = {"from": q, "to": names[0], "words": [{"from": q.lower(), "to": names[0], "others": []}],
                "whole": True, "name": True}
    # a romanized phrase is looked for as the Devanagari phrase it was turned into ("jagga bikri" -> जग्गा बिक्री)
    phrase = conv["to"] if conv and conv["whole"] else norm(q).lower()
    from nkp import searchindex
    if searchindex.wait():
        # word index in memory: candidates first, then only their texts are read for ranking and snippets
        # (not for English words that were given their Nepali: "dowry death" written in English in one judgement
        # must not stop the search for दाइजो and मृत्यु in the others)
        english_words = roman.has_latin(q) and not conv and any(len(alts) > 1 for alts in ts)
        if '"' not in q and len(ts) > 1 and not english_words:
            cand, _ = searchindex.candidates(phrase)
            if cand and searchindex.verify(con, cand, phrase):
                ts = [[phrase]]
                if spell is not None and not names:
                    ts = [add_spellings(ts[0], drop, spell)]
        ids = list(searchindex.search(ts, con))
        order = searchindex.pub_order(con)
        ids.sort(key=lambda i: -(order.get(i) or 0))
        res, first = [], ts[0] if ts else []
        look = ids[:1500]
        for k in range(0, len(look), 500):
            part = look[k:k + 500]
            for cid, blob in searchindex.blobs(con, part):
                pos = min([blob.find(x) for x in first if blob.find(x) >= 0] or [0])
                res.append({"id": cid, "hits": sum(blob.count(x) for alts in ts for x in alts),
                            "snippet": blob[max(0, pos - 60):pos + 120].replace(chr(10), " ")})
        res.sort(key=lambda x: -x["hits"])
        rest = [i for i in ids[1500:]]
        return jsonify({"ids": [x["id"] for x in res] + rest, "results": res[:300], "terms": ts, "converted": conv})
    # unquoted multi-word query: prefer the exact phrase when it occurs anywhere
    if '"' not in q and len(ts) > 1 and not (roman.has_latin(q) and not conv and any(len(a) > 1 for a in ts)) and con.execute(
            "SELECT 1 FROM cases WHERE instr(search_blob, ?) > 0 LIMIT 1", (phrase,)).fetchone():
        ts = [[phrase]]
    sql, args = "SELECT id, search_blob FROM cases WHERE 1=1", []
    for alts in ts:
        sql += " AND (" + " OR ".join("instr(search_blob, ?) > 0" for _ in alts) + ")"
        args.extend(alts)
    rows = con.execute(sql, args).fetchall()
    res = []
    first = ts[0] if ts else []
    for r in rows:
        blob = r["search_blob"]
        pos = min([blob.find(a) for a in first if blob.find(a) >= 0] or [0])
        snippet = blob[max(0, pos - 60):pos + 120].replace("\n", " ")
        hits = sum(blob.count(a) for alts in ts for a in alts)
        res.append({"id": r["id"], "hits": hits, "snippet": snippet})
    res.sort(key=lambda x: -x["hits"])
    return jsonify({"ids": [x["id"] for x in res], "results": res[:300], "terms": ts, "converted": conv})


@app.route("/api/stats")
def stats():
    con = db.connect()
    n = con.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    rng = con.execute("SELECT MIN(nkp_year), MAX(nkp_year) FROM cases").fetchone()
    return jsonify({"cases": n, "edition_years": [rng[0], rng[1]]})


def _server_up(port):
    """True if something already answers on this port (a NajirKosh window left open from before)."""
    import socket
    s = socket.socket()
    s.settimeout(0.5)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def _open_browser_when_ready(port):
    """Open the browser only once the server answers and the first screen's data is built, so the page
    never lands on 'can't reach this site' or a half-loaded app that needs a refresh."""
    import time
    import urllib.request
    import webbrowser
    base = "http://127.0.0.1:%d/" % port
    t0 = time.time()
    while time.time() - t0 < 120:
        try:
            urllib.request.urlopen(base + "api/bootstrap", timeout=90).read()
            break
        except Exception:
            time.sleep(0.3)
    webbrowser.open(base)


laws.register(app)
from nkp.scweb import shown as _scweb  # noqa: E402
from nkp import pages as _pages      # the judgement viewer, browse pages, sitemap and robots.txt (for search engines)
_scweb.register(app, row_to_case, terms)
_pages.register(app, row_to_case, footer=site_footer, donate=donate_button, hosted=HOSTED)
from nkp.bulletins import shown as _bulletins      # the summaries printed in the Supreme Court Bulletin
_bulletins.register(app, terms, _pages.frame, _pages._fact,
                    lambda ids: [{"id": i, "path": x["path"], "label": "%s, %s" % (x["title"], x["ref"])} for i, x in _pages.describe_cases(ids).items()])
from nkp import reading as _reading     # "Continue reading": where the reader got to in each judgement
_reading.register(app, _pages.describe_cases)
from nkp import notes as _notes         # the reader's own highlights and notes in judgements, and the My notes page
_notes.register(app, _pages.describe_cases)


@app.route("/api/viewer/find")
def viewer_find():
    """Find in judgement (static/reader.js): what to look for in the text for what was typed. Devanagari as typed
    plus its other spellings, romanized Nepali as its Devanagari word ("jagga" -> जग्गा), an English word or topic as
    its Nepali terms. {"groups": [[forms of word 1], [forms of word 2], ...], "notes": [{"from", "to"}]}; every
    group is a word; the viewer finds the words next to each other first, then any of them."""
    q = (request.args.get("q") or "").strip()[:120]
    if not q:
        return jsonify({"groups": [], "notes": []})
    notes, spell = [], {}
    try:
        groups = terms(q, notes=notes, spell=spell)
    except Exception:
        groups = [[w] for w in q.split()]
    resp = jsonify({"groups": [[g for g in alts if g] for alts in groups],
                    "notes": [{"from": n["from"], "to": n["to"]} for n in notes]})
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp
if PRO:
    PRO.register(app, helpers=helpers, row_to_case=row_to_case)
if HOSTED:
    HOSTED.register(app, helpers=helpers, row_to_case=row_to_case)


if __name__ == "__main__":
    import threading
    port = int(os.environ.get("PORT", "5000"))
    if _server_up(port):
        # already running (e.g. run.bat started twice): just show it instead of starting a second copy, unless
        # it runs in the other mode (with / without accounts): then say so, or the wrong one would keep answering
        import urllib.request
        try:
            running_hosted = urllib.request.urlopen("http://127.0.0.1:%d/api/me" % port, timeout=5).status == 200
        except Exception:
            running_hosted = False
        if running_hosted != bool(HOSTED):
            print("\nNajirKosh is already running at http://127.0.0.1:%d, but %s.\n"
                  "Close that NajirKosh window first (or press Ctrl+C in it), then start this one again.\n"
                  % (port, "with accounts (run_hosted.bat)" if running_hosted else "without accounts, login or admin (run.bat)"))
            raise SystemExit(1)
        print("NajirKosh is already running at http://127.0.0.1:%d - opening it." % port)
        if not os.environ.get("NKP_NO_BROWSER"):
            import webbrowser
            webbrowser.open("http://127.0.0.1:%d/" % port)
        raise SystemExit(0)
    from nkp import ratio
    from nkp import payload
    # ratio analysis + full index, cached on disk for next time; starts a moment later so the first page is served first
    threading.Timer(1.5, payload.finish_in_background, args=(helpers(),)).start()
    laws.start()
    _bulletins.start()
    if PRO:
        PRO.start()
    if HOSTED:
        HOSTED.start()
    if not os.environ.get("NKP_NO_BROWSER"):
        threading.Thread(target=_open_browser_when_ready, args=(port,), daemon=True).start()
    print("NajirKosh running at http://127.0.0.1:%d (the browser opens when it is ready)" % port)
    app.run(host="127.0.0.1", port=port, debug=False)
