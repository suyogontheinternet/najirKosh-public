"""Fast start: a tiny first-screen payload, a lean case index, both cached on disk.

The cache files live in data/cache and are keyed on the database's modification time, so a later start
serves them straight from disk. Nothing here changes the main database.
"""
import gzip
import json
import os
import re
import threading
from collections import Counter

from . import bench, db
from .extract import norm

VERSION = "v41"          # 2026-12-20: bare संविधान read by its writ articles; 2026-12-18: one name per law, amendment acts and staff rules named in full, misspelled names read
YEAR = re.compile(r"[0-9०-९]{4}")
CACHE_DIR = os.path.join(os.path.dirname(db.DB_PATH), "cache")
LEAN_JSON = ["case_numbers", "judges", "categories", "principle_tags", "acts", "provisions", "cited", "institutions"]
LEAN_COLS = ["id", "decision_no", "subject", "nkp_volume", "nkp_year", "nkp_month_name", "nkp_issue", "pub_order",
             "decision_date_bs", "decision_date_ad", "bench", "bench_en", "site_case_type", "site_outcome", "procedure", "category_basis", "record_flags"] + LEAN_JSON
GENERIC_ACTS = ("न्याय प्रशासन ऐन", "सर्वोच्च अदालत नियमावली", "प्रमाण ऐन", "मुलुकी ऐन", "सरकारी मुद्दासम्बन्धी ऐन",
                "पुनरावेदन अदालत नियमावली", "मुलुकी फौजदारी कार्यविधि संहिता", "मुलुकी देवानी कार्यविधि संहिता",
                "केही नेपाल कानूनलाई", "नेपाल कानून व्याख्यासम्बन्धी ऐन")
BENCH_BONUS = {"full bench": 1, "special bench": 1.5, "extended full bench": 1.5}

_state = {"key": None, "cases_gz": None, "cases": None, "boot": None, "full": False}
_lock = threading.Lock()


def _db_key():
    try:
        return "%d" % os.path.getmtime(db.DB_PATH)
    except OSError:
        return "0"


def _path(name, key):
    return os.path.join(CACHE_DIR, "%s-%s-%s" % (name, VERSION, key))


_labels = {"key": None, "data": None}


def labels():
    """{"judge"|"act"|"inst": {standard name: nkp.gov.np's most common wording}} once the full index is built."""
    key = _db_key()
    if _labels["key"] != key:
        try:
            with open(_path("labels.json", key), "rb") as f:
                _labels.update({"key": key, "data": json.loads(f.read().decode("utf-8"))})
        except (OSError, ValueError):
            return None
    return _labels["data"]


def _build_labels(cases):
    from . import treaty, verbatim
    lab = labels()
    if lab:
        return lab
    users = {"judge": {}, "act": {}, "inst": {}}
    for c in cases:
        names = {"judge": c["judges"], "inst": [i["name"] for i in c["institutions"]],
                 "act": c["acts"] + [p.partition(" — ")[0] for p in c["provisions"] if " — " in p]}
        for kind, ns in names.items():
            for n in set(ns):
                users[kind].setdefault(n, []).append(c["id"])
    # names already looked up for an earlier version of the database keep their wording: only new ones are searched
    old = {}
    try:
        prev = sorted((f for f in os.listdir(CACHE_DIR) if f.startswith("labels.json-") and not f.endswith(".tmp")),
                      key=lambda f: os.path.getmtime(os.path.join(CACHE_DIR, f)))
        if prev:
            with open(os.path.join(CACHE_DIR, prev[-1]), "rb") as f:
                old = json.loads(f.read().decode("utf-8"))
    except (OSError, ValueError):
        old = {}
    lab = {"checked": {}}
    for kind, u in users.items():
        done = set(old.get("checked", {}).get(kind, ()))
        lab[kind] = {n: w for n, w in old.get(kind, {}).items() if n in u and n in done}
        lab[kind].update(verbatim.common_wording({n: i for n, i in u.items() if n not in done}, kind,
                                                 sample=5 if kind == "act" else 12))
        if kind == "act":       # a wording without the law's year ("नेपालको संविधान") could be any of several laws
            lab[kind] = {n: w for n, w in lab[kind].items() if not YEAR.search(n) or YEAR.search(w)}
            # a treaty keeps its one name everywhere (nkp/treaty.py); the case says how it is written there
            lab[kind] = {n: w for n, w in lab[kind].items() if n not in treaty.BY_NAME}
        lab["checked"][kind] = sorted(u)
    key = _db_key()
    _save("labels.json", key, json.dumps(lab, ensure_ascii=False).encode("utf-8"))
    _labels.update({"key": key, "data": lab})
    return lab


def _as_written(helpers, cases, lines):
    """Swap what lists and cards quote (subject, parties, key principle) for the page's own wording, and name
    judges, acts and institutions as nkp.gov.np most often writes them."""
    from . import verbatim
    import app as _app
    _build_labels(cases)
    by_id = {c["id"]: c for c in cases}
    for cid, pg in verbatim.pages(list(by_id)):
        c = by_id[cid]
        c["subject"] = pg.title_parts()[1] or c["subject"]
        pd = lines.get(cid)
        if pd:
            c["party_line"] = c["short_parties"] = _app.party_line(_app.written_parties(pg, pd))
        elif c["party_line"]:
            c["party_line"] = c["short_parties"] = " वि. ".join(pg.exact(x, head=True) or x for x in c["party_line"].split(" वि. "))
        if c.get("key_principle"):
            c["key_principle"], ok = pg.block(c["key_principle"])
            if not ok:
                c["kp_unmatched"] = 1
    for c in cases:
        _app.labelled(c)


def build_cases(helpers, with_ratio):
    """Lean list of every case: only the fields the graph, filters, lists and cards need."""
    pad_bs, party_line, key_principle, short_party = helpers
    from . import ratio, tags, constitution
    from .scweb import shown
    sc_urls = shown.urls()
    about = tags.all_tags() if with_ratio else {}
    cres = constitution.all_results()
    amap = tags.act_map()
    jmap = tags.judge_map()
    con = db.connect()
    rows = con.execute("SELECT %s, parties, principles, substr(full_text, 1, 5000) AS head, "
                       "(SELECT bench_tag FROM listing l WHERE l.id = cases.id) AS bench_tag FROM cases" % ", ".join(LEAN_COLS)).fetchall()
    out, party_lists = [], {}
    for r in rows:
        c = {k: r[k] for k in LEAN_COLS}
        basis = c.pop("category_basis")
        if basis == "headnote":             # case-type label only guessed from a headnote word
            c["cat_unc"] = 1
        elif basis == "subject-unclear":    # the मुद्दा line names only the broad field ("ज्यान")
            c["cat_unc"] = 2
        for f in LEAN_JSON:
            c[f] = json.loads(c[f]) if c[f] else []
        c["acts"], c["provisions"], cn = constitution.resolve_laws(c["id"], c["acts"], c["provisions"],
                                                                  c["decision_date_ad"], res=cres.get(c["id"], {}))
        c["acts"], c["provisions"] = tags.clean_laws(c["acts"], c["provisions"], amap)
        if cn:   # only the constitutions read from a bare "संविधान": {name: "i"nferred / "u"ncertain}
            c["const_inf"] = {n: ("u" if v["basis"] == "uncertain" else "i") for n, v in cn.items() if not v.get("explicit")}
        c["judges"] = tags.clean_judges(c["judges"], jmap)
        c["institutions"] = tags.clean_institutions(c["institutions"])
        rflags = json.loads(c.pop("record_flags") or "{}")
        if rflags.get("date"):              # the year filter then goes by publication year
            c["date_unc"] = 1
        c["bench_type"] = bench.display(r["bench_tag"] or (c["bench"] if c["id"] >= 1000000 else None))   # nkp.gov.np's own इजलास tag + English gloss
        if rflags.get("bench"):             # the judgement's own bench line names another kind of bench
            c["bench_unc"] = 1
        c["principle_tags"] = tags.clean_principle_tags(c["principle_tags"], tags.principles_text(json.loads(r["principles"] or "[]")))
        c["decision_date_bs"] = pad_bs(c["decision_date_bs"])
        if shown.is_sc(c["id"]):            # from the Supreme Court's website (scanned pages)
            c["sc"], c["url"] = 1, sc_urls.get(c["id"], "https://supremecourt.gov.np/")
        else:
            c["url"] = "https://nkp.gov.np/full_detail/%d" % c["id"]
        parties = json.loads(r["parties"] or "[]")
        if with_ratio:
            pd, _ = ratio.parties_detail({"full_text": r["head"], "parties": parties}, short_party)
            c["party_line"] = party_line(pd)
            party_lists[c["id"]] = pd
        else:   # quick first version: the extracted names only (the careful parse comes with the full build)
            names = [short_party(p["name"]) for p in parties[:2] if p.get("name")]
            c["party_line"] = " वि. ".join(n for n in names if n)
        c["short_parties"] = c["party_line"]
        c["about"] = about.get(c["id"], [])
        if with_ratio:
            rt = ratio.ratio_for(c["id"])
            c["key_principle"] = ratio.clean_line(rt["primary"]["text"]) if rt["primary"] else ""
            c["ratio_source"] = rt["source"]
        else:
            c["key_principle"] = key_principle(json.loads(r["principles"] or "[]"))
            c["ratio_source"] = "headnote" if c["key_principle"] else None
        out.append(c)
    _as_written(helpers, out, party_lists)
    out.sort(key=lambda c: (-(c["pub_order"] or 0), -(c["decision_no"] or 0)))
    return out


def build_boot(cases):
    """Everything the first screen shows: counts, starter topics, overall key precedents and the small graph."""
    by_dec = {c["decision_no"]: c for c in cases if c["decision_no"]}
    cite_all, ext_ref, citers = Counter(), {}, {}
    for c in cases:
        for k in c["cited"]:
            dn = k["decision_no"]
            cite_all[dn] += 1
            if dn not in ext_ref or (not ext_ref[dn].get("year") and k.get("year")):
                ext_ref[dn] = k
            citers.setdefault(dn, []).append(c)
    ranked = []
    for dn in set(cite_all) | set(by_dec):
        c = by_dec.get(dn)
        n = cite_all.get(dn, 0)
        year = c["nkp_year"] if c else (ext_ref.get(dn) or {}).get("year")
        rec = max(0, min(1, (year - 2030) / 55)) * 0.5 if year else 0
        score = 3 * n + n + (BENCH_BONUS.get(c["bench_en"], 0) if c else 0) + rec
        ranked.append((score, dn))
    ranked.sort(key=lambda x: (-x[0], -x[1]))
    top = [dn for _, dn in ranked[:30]]
    small = {}
    entries = []
    for dn in top:
        cs = sorted(citers.get(dn, []), key=lambda c: -(c["pub_order"] or 0))
        for c in cs[:6]:
            small[c["id"]] = c
        entries.append({"dn": dn, "case_id": by_dec[dn]["id"] if dn in by_dec else None, "ref": ext_ref.get(dn) or {"decision_no": dn},
                        "topic": cite_all.get(dn, 0), "all": cite_all.get(dn, 0), "citers": [c["id"] for c in cs[:6]]})
    keys = {e["case_id"] for e in entries if e["case_id"]}
    case_list = []
    for c in cases:
        if c["id"] in keys:
            case_list.append(c)
        elif c["id"] in small:   # the small citing dots need very little
            case_list.append(dict(c, provisions=[], acts=[], institutions=[], principle_tags=[], case_numbers=[], key_principle=""))
    cats = Counter(v for c in cases for v in c["categories"]).most_common(14)
    acts = [(a, n) for a, n in Counter(v for c in cases for v in c["acts"]).most_common(60) if not a.startswith(GENERIC_ACTS)][:8]
    return {
        "count": len(cases),
        "max_pub": max((c["pub_order"] or 0) for c in cases) if cases else 0,
        "cite_all": {str(dn): cite_all[dn] for e in entries for dn in [e["dn"]] + [k["decision_no"] for c in case_list for k in c["cited"]] if dn in cite_all},
        "ranked": entries,
        "cases": case_list,
        "starters": {"cats": cats, "acts": acts},
    }


def _save(name, key, data):
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = _path(name, key) + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, _path(name, key))
    for fn in os.listdir(CACHE_DIR):          # drop caches for older database versions
        if fn.startswith(name + "-") and fn != os.path.basename(_path(name, key)) and not fn.endswith(".tmp"):
            try:
                os.remove(os.path.join(CACHE_DIR, fn))
            except OSError:
                pass


def _newest_old_cache(key):
    try:
        names = os.listdir(CACHE_DIR)
    except OSError:
        return None
    # any earlier version will do for a minute (newest first); the fresh index replaces it when ready
    found = []
    for fn in names:
        m = re.match(r"cases\.json\.gz-(v\d+)-(\d+)$", fn)
        if m and (m.group(1), m.group(2)) != (VERSION, key):
            boot = os.path.join(CACHE_DIR, "boot.json-%s-%s" % m.groups())
            if os.path.exists(boot):
                found.append((os.path.getmtime(os.path.join(CACHE_DIR, fn)), os.path.join(CACHE_DIR, fn), boot))
    if not found:
        return None
    found.sort(reverse=True)
    return found[0][1], found[0][2]


def ensure(helpers, full=False):
    """Make sure the boot payload (and, if asked, the full lean index) is ready; returns the state."""
    key = _db_key()
    with _lock:
        if _state["key"] != key:
            _state.update({"key": key, "cases_gz": None, "cases": None, "boot": None, "full": False})
        if _state["cases_gz"] is None:
            p = _path("cases.json.gz", key)
            bp = _path("boot.json", key)
            if os.path.exists(p) and os.path.exists(bp):
                with open(p, "rb") as f:
                    _state["cases_gz"] = f.read()
                with open(bp, "rb") as f:
                    _state["boot"] = f.read()
                _state["full"] = True
            else:
                # the database changed (an update, a merge): serve the previous index at once while the
                # new one is built in the background
                old = _newest_old_cache(key)
                if old:
                    with open(old[0], "rb") as f:
                        _state["cases_gz"] = f.read()
                    with open(old[1], "rb") as f:
                        _state["boot"] = f.read()
                    _state["full"] = False
        if _state["boot"] is None:
            # first start for this database: quick version without the ratio analysis
            cases = build_cases(helpers, with_ratio=False)
            _state["cases"] = cases
            _state["cases_gz"] = gzip.compress(json.dumps(cases, ensure_ascii=False).encode("utf-8"), 6)
            _state["boot"] = json.dumps(build_boot(cases), ensure_ascii=False).encode("utf-8")
    return _state


_busy = {"n": 0, "last": 0.0}


def search_started():
    _busy["n"] += 1


def search_done():
    import time
    _busy["n"] = max(0, _busy["n"] - 1)
    _busy["last"] = time.time()


def _idle(quiet=2.0, most=60.0):
    """Wait (at most `most` s) until no search is running and none ran in the last `quiet` s: the start-up builds
    that searches don't need give way to a visitor's first searches instead of slowing them down (2026-12-12:
    the first search after a start took ~33 s while they ran alongside it)."""
    import time
    end = time.time() + most
    while time.time() < end and (_busy["n"] > 0 or time.time() - _busy["last"] < quiet):
        time.sleep(0.1)



def finish_in_background(helpers):
    """Build the ratio analysis and the complete index, then write them to the disk cache."""
    def work():
        from . import casenum, ratio, searchindex, roman, tags, people
        english_map()               # warm the word lists so the first search does not wait for them
        st = ensure(helpers)
        # the name maps every opened judgement needs (from their disk cache; ~25 s only after the database changed)
        tags.inst_map()
        tags.act_map()
        tags.judge_map()
        if st["full"]:
            # what the first search needs comes first (it used to wait ~40 s behind the ratio cache)
            searchindex.build()         # ~1 s from its disk cache (a full rebuild only after the database changed)
            searchindex.pub_order(db.connect())   # ranking order: from disk (else one slow read of the whole table)
            roman.build_index(_state.get("key"), cases_list(helpers))
            party_index(helpers)        # ~5 s; otherwise the first keystroke would wait for it
            searchindex.build_blobs()   # compact search texts for ranking (~1 min, once per database version)
            searchindex.build_pairs()   # word-number pairs ("दफा 10"): ~1 s from disk, ~40 s once per database version
            casenum.build()             # दर्ता नं. / रिट नं. / र.नं.: from disk, ~1 min once per database version
            _idle()                     # what searches don't need waits while someone is searching
            people.build(helpers)       # people named in the texts (from disk; ~1.5 min once per database version)
            _idle()
            _soundalike()               # words by sound, for searches that found nothing (from disk; ~15 s to build)
            _idle()
            ratio.all_ratios()          # warm (loads from its own disk cache when present)
            _state["warm"] = True       # everything searches use is built: /api/warm (the deploy's speed check waits)
            return
        ratio.all_ratios()
        cases = build_cases(helpers, with_ratio=True)
        gz = gzip.compress(json.dumps(cases, ensure_ascii=False).encode("utf-8"), 6)
        boot = json.dumps(build_boot(cases), ensure_ascii=False).encode("utf-8")
        key = _db_key()
        with _lock:
            if _state["key"] == key:
                _state.update({"cases": cases, "cases_gz": gz, "boot": boot, "full": True})
                _ent_cache["key"] = None     # suggestions were indexed from the stand-in (older) index
                _party_cache["key"] = None   # so were the party names: rebuild them, and this time keep them on disk
                roman._idx["key"] = None
        _save("cases.json.gz", key, gz)
        _save("boot.json", key, boot)
        searchindex.build()
        searchindex.pub_order(db.connect())
        roman.build_index(key, cases)
        party_index(helpers)
        searchindex.build_blobs()
        searchindex.build_pairs()
        casenum.build()
        people.build(helpers)
        _soundalike()
        _state["warm"] = True
    threading.Thread(target=work, daemon=True).start()


def cases_list(helpers):
    st = ensure(helpers)
    if st["cases"] is None:
        st["cases"] = json.loads(gzip.decompress(st["cases_gz"]).decode("utf-8"))
    return st["cases"]


_by_id = {"cases": None, "map": {}}


def cases_by_id(helpers):
    cases = cases_list(helpers)
    if _by_id["cases"] is not cases:
        _by_id.update({"map": {c["id"]: c for c in cases}, "cases": cases})
    return _by_id["map"]


_ent_cache = {"key": None, "items": [], "cites": None}


def english_map():
    """English legal words -> Nepali search phrases: the extractor's list, the category names and the
    glosses of the "about" tag vocabulary (natural justice -> प्राकृतिक न्याय, limitation -> हदम्याद ...)."""
    if _ent_cache.get("en"):
        return _ent_cache["en"]
    from .extract import SYN, CATEGORIES
    from . import tags
    en = {}
    for k, v in SYN.items():
        en.setdefault(k.lower(), []).append(v)
    for label, _ in CATEGORIES:
        if " / " in label:
            ne, e = label.split(" / ", 1)
            for part in re.split(r"\s*[&/,]\s*", e.lower()):
                if len(part) > 2:
                    en.setdefault(part.strip(), []).append(ne.split("/")[0].strip())
    for ne, gloss, alts in tags.VOCAB:
        first = alts.split("|")[0]
        for part in re.split(r"\s*[/,]\s*", gloss.lower()):
            part = re.sub(r"\(.*?\)", "", part).strip()
            if len(part) > 2 and not re.search(r"[^a-z '\-]", part):
                en.setdefault(part, []).append(first)
    extra = {"rape": "जबरजस्ती करणी", "murder": "कर्तव्य ज्यान", "partition": "अंश", "forgery": "किर्ते",
             "habeas corpus": "बन्दीप्रत्यक्षीकरण", "certiorari": "उत्प्रेषण", "limitation": "हदम्याद",
             "natural justice": "प्राकृतिक न्याय", "drugs": "लागु औषध", "bail": "धरौट", "deed": "लिखत",
             "inheritance": "अपुताली", "tenant": "मोही", "trust land": "गुठी", "polygamy": "बहुविवाह",
             "adoption": "धर्मपुत्र", "maintenance": "मानाचामल", "witness": "साक्षी", "res judicata": "प्राङ्न्याय",
             "contempt": "अवहेलना", "quo warranto": "अधिकारपृच्छा", "prohibition": "प्रतिषेध", "injunction": "निषेधाज्ञा",
             # everyday research words that were missing (they used to be searched only in English)
             "eviction": "निष्कासन", "evict": "निष्कासन", "privacy": "गोपनीयता", "article": "धारा", "section": "दफा",
             "code": "संहिता", "criminal code": "मुलुकी अपराध संहिता", "civil code": "मुलुकी देवानी संहिता",
             "criminal procedure code": "मुलुकी फौजदारी कार्यविधि संहिता", "civil procedure code": "मुलुकी देवानी कार्यविधि संहिता",
             "appeal": "पुनरावेदन", "evidence": "प्रमाण", "confession": "साबिती", "dowry": "दाइजो", "divorce": "सम्बन्ध विच्छेद",
             "compensation": "क्षतिपूर्ति", "corruption": "भ्रष्टाचार", "encroachment": "अतिक्रमण", "theft": "चोरी",
             "fraud": "ठगी", "cheating": "ठगी", "kidnapping": "अपहरण", "abduction": "अपहरण", "trafficking": "बेचबिखन",
             "domestic violence": "घरेलु हिंसा", "defamation": "गाली बेइज्जती", "torture": "यातना", "custody": "हिरासत",
             "dismissal": "बर्खास्त", "promotion": "बढुवा", "pension": "निवृत्तभरण", "tax": "कर", "customs": "भन्सार",
             "election": "निर्वाचन", "arbitration": "मध्यस्थता", "contract": "करार", "bank": "बैंक", "cheque": "चेक",
             "company": "कम्पनी", "insurance": "बीमा", "labour": "श्रम", "labor": "श्रम", "women": "महिला",
             "child": "बालबालिका", "children": "बालबालिका", "minor": "नाबालक", "environment": "वातावरण",
             "forest": "वन", "guthi": "गुठी", "registration": "रजिष्ट्रेशन", "will": "शेषपछिको बकसपत्र",
             "gift": "बकसपत्र", "mortgage": "धितो", "loan": "ऋण", "debt": "ऋण", "fine": "जरिवाना", "sentence": "सजाय",
             "acquittal": "सफाइ", "bigamy": "बहुविवाह", "homicide": "कर्तव्य ज्यान", "public interest": "सार्वजनिक सरोकार",
             "judicial review": "न्यायिक पुनरावलोकन", "review": "पुनरावलोकन", "jurisdiction": "क्षेत्राधिकार",
             "precedent": "नजिर", "criminal": "फौजदारी", "civil": "देवानी", "fundamental right": "मौलिक हक", "fundamental rights": "मौलिक हक", "equality": "समानता",
             # searches that found nothing on the website (2026-12-09)
             "blackmail": "ब्ल्याकमेल", "blackmailing": "ब्ल्याकमेल", "living together": "लोग्ने स्वास्नी भई बसे",
             "live in": "लोग्ने स्वास्नी भई बसे", "live-in": "लोग्ने स्वास्नी भई बसे", "cohabitation": "लोग्ने स्वास्नी भई बसे",
             "sovereignty": "सार्वभौमसत्ता", "ordinance": "अध्यादेश"}
    for k, v in extra.items():
        en.setdefault(k, []).insert(0, v)
    for k in en:
        en[k] = list(dict.fromkeys(en[k]))
    _ent_cache["en"] = en
    return en


def english_terms(q):
    """Nepali phrases for an English query (whole query first, then single words)."""
    from . import english       # the full table (word list + judgements' brackets + Law Commission dictionary)
    its = english.lookup(q)
    if its:
        return [it["t"] for it in its]
    en, ql = english_map(), q.lower().strip()
    if ql in en:
        return en[ql]
    hits = [v for k, vs in en.items() if len(ql) >= 4 and k.startswith(ql) for v in vs]
    if not hits and " " not in ql and len(ql) >= 5:
        # another form of a known word: polygamous -> polygamy, tenants -> tenant, forged -> forgery, evicted -> eviction
        for form in english_forms(ql):
            if form in en:
                hits = list(en[form])
                break
    return list(dict.fromkeys(hits))[:6]


_EN_ENDINGS = [("ous", ["y", ""]), ("ies", ["y"]), ("ied", ["y"]), ("ing", ["", "e", "ion"]), ("ed", ["", "e", "ion", "y", "ery"]),
               ("es", ["", "e"]), ("s", [""]), ("al", ["", "e"]), ("ly", [""]), ("er", ["", "e", "ery"]),
               ("ion", ["", "e"]), ("ive", ["", "e", "ion"]), ("ity", ["", "e"]), ("ment", [""])]


def english_forms(w):
    """Candidate base forms of an English word, most likely first (no dictionary: only tried against our list)."""
    out = []
    for end, subs in _EN_ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= 3:
            stem = w[: -len(end)]
            out += [stem + s for s in subs]
            if len(stem) > 3 and stem[-1] == stem[-2]:     # admitted -> admit
                out.append(stem[:-1])
    return [f for f in dict.fromkeys(out) if f != w]


_party_cache = {"key": None, "items": None}


def _pk(k):
    """Name spellings the phonetic key still tells apart: सिंह comes out "sinh", typed Singh "sing"."""
    return re.sub(r"(?<=si)(?:nh|mh|ngh|ng|mha)\b", "ng", k)
GENERIC_PARTY = re.compile(r"^(?:नेपाल\s*सरकार|श्री\s*[5५]\s*को\s*सरकार|सरकार)$")


def _soundalike():
    try:
        from nkp import soundalike
        soundalike._index()
    except Exception:
        pass


_party_lock = threading.Lock()


def party_index(helpers):
    with _party_lock:            # one build at a time; others wait for it instead of starting their own
        return _party_index(helpers)


def _party_index(helpers):
    """Every party name on its own (from 'X वि. Y'), with a spelling-blind key for Devanagari and romanized
    queries: [{"v": name, "k": key, "ids": [case ids]}]. Names shared by many cases (नेपाल सरकार) are left out."""
    from . import roman
    key = _state.get("key")
    if _party_cache["key"] == key and _party_cache["items"] is not None:
        return _party_cache["items"]
    try:                            # built once per database version and kept on disk (~6 s to rebuild)
        with open(_path("parties.json", key), "rb") as f:
            items = json.loads(f.read().decode("utf-8"))
        _party_cache.update({"key": key, "items": items})
        return items
    except (OSError, ValueError):
        pass
    from . import partyid
    by, spell = {}, {}               # identity key -> case ids, and the spellings seen

    def add(name, cid):
        name = re.sub(r"\s*समेत$", "", (name or "").strip().rstrip("…")).strip(" ,।")
        if len(name) < 3 or GENERIC_PARTY.match(name):
            return
        pk = partyid.key(name) or name
        spell.setdefault(pk, Counter())[name] += 1
        ids = by.setdefault(pk, [])
        if cid not in ids:
            ids.append(cid)

    for c in cases_list(helpers):
        for side in (c.get("party_line") or "").split(" वि. "):
            add(side, c["id"])
    # every named party on the page, not only the first per side, and both people in "X को हकमा … Y"
    # (a habeas corpus filed by Y on behalf of X): Y is the one people remember
    short_party = helpers[3]
    con = db.connect()
    for cid, raw in con.execute("SELECT id, parties FROM cases"):
        for p in json.loads(raw or "[]"):
            nm = p.get("name") or ""
            for part in re.split(r"\s*(?:को|का|की)\s+हकमा\s*", nm):
                if part.strip():
                    add(short_party(part), cid)
                    # the name after the address ("…गा.पं.बस्ने यज्ञमूर्ति बन्जाडे"), also when बस्ने is glued on
                    m = re.search(r"(?:बस्ने|बस्‍ने|वस्ने)\s*([^,।:]{3,40})$", part.strip())
                    if m:
                        add(m.group(1), cid)
    con.close()
    items = []
    for pk, ids in by.items():
        name = spell[pk].most_common(1)[0][0]
        if len(ids) > 40:           # a ministry or office: the institution chips cover those
            continue
        k = _pk(roman.key(name))
        if k:
            items.append({"v": name, "k": " " + k + " ", "ids": ids, "pw": False})
    # the page's own spelling of each name ("v") is looked up only when a name is shown (as_written below):
    # doing it here for all ~24,000 names opened every judgement and took about three minutes
    _party_cache.update({"key": key, "items": items})
    if _state.get("full") and key == _db_key():     # only the careful (full) party lines are worth keeping
        try:
            _save("parties.json", key, json.dumps(items, ensure_ascii=False).encode("utf-8"))
        except OSError:
            pass
    return items


def as_written(items):
    """Put the page's own spelling of each party name in "v" (from the opening of its first judgement, where
    parties are named), once per name. Only for the few names about to be shown."""
    from . import verbatim
    todo = [it for it in items if not it.get("pw", True)]
    if not todo:
        return items
    first = {}
    for it in todo:
        first.setdefault(it["ids"][0], []).append(it)
    for cid, pg in verbatim.pages(list(first)):
        for it in first[cid]:
            it["v"] = pg.exact(it["v"], head=True) or it["v"]
    for it in todo:
        it["pw"] = True
    return items


_party_parts = {"items": None, "parts": None}


def party_matches(helpers, q, whole_words=False):
    """Cases with a party whose name matches q (Devanagari or romanized, spelling-blind).
    whole_words: every word of q must be a whole word of the name (used by the full search, so 'mohi'
    doesn't pull in a party called मोहिनी); otherwise the last word may be the start of one (suggestions)."""
    from . import roman, people
    qp = people.query_parts(q)
    if qp:
        # initials ("kp oli", "k.p. sharma oli"): parties named खड्गप्रसाद शर्मा ओली, के.पी. शर्मा ओली, …
        items = party_index(helpers)
        if _party_parts.get("items") is not items:
            _party_parts.update({"items": items, "parts": {}})
        parts, lk = _party_parts["parts"], " " + qp[-1][1] + ("" if not whole_words else " ")
        out = []
        for i, it in enumerate(items):
            if lk not in it["k"]:            # the surname is not in it at all: skip (parsing all ~23,000 takes 8 s)
                continue
            if i not in parts:
                parts[i] = people.name_parts(it["v"])
            if people.parts_match(qp, parts[i], not whole_words, anywhere=True):
                out.append(it)
        return out
    qk = _pk(roman.phon(q) if roman.has_latin(q) else roman.key(q))
    qk = qk.strip()
    if len(qk.replace(" ", "")) < 4:
        return []
    pat = re.compile(r" " + re.escape(qk) + (r" " if whole_words else r""))
    qn = qk.replace(" ", "")       # names are written both ways: अर्जुनबहादुर / अर्जुन बहादुर
    out = []
    for it in party_index(helpers):
        k = it["k"]
        if pat.search(k):
            out.append(it)
            continue
        if " " in qk and _joined_match(k.split(), qn, whole_words):
            out.append(it)
    return out


_judge_cache = {"key": None, "items": None}


def _jk(k):
    """A judge's name key with the names that are written many ways made one: के.सी. / KC / K.C., शमशेर / शम्शेर / Shumsher."""
    k = re.sub(r"\bk\s?c\b|\bke\s?si\b", "ke si", _pk(k))
    return re.sub(r"\bsu?[mn]se?r\b", "smser", k)


# the second half of a first name that people leave out ("babbar singh" for बब्बरप्रसाद सिंह)
MIDDLE_NAMES = ("प्रसाद", "बहादुर", "कुमार", "राज", "नाथ", "मान", "लाल", "चन्द्र", "भक्त", "नारायण", "प्रकाश")


def judge_matches(helpers, q, loose=False, among=None):
    """Judges on the bench whose name matches q, spelling-blind: "dhanendra bahadur singh", "धनेन्द्र बहादुर सिंह"
    and "धनेन्द्रबहादुर सिंह" all find धनेन्द्रबहादुर सिंह, and "sapana malla" finds सपना प्रधान मल्ल. One word on
    its own ("sharma", "pradhan") only counts when it is the judge's whole name written together, or it would
    pull in every judge who shares it. [{"v": name, "ids": [case ids], "first": does q have the judge's first name}]
    loose: only the judges whose middle name q leaves out ("ishwor khatiwada" for ईश्वरप्रसाद खतिवडा).
    among: {name: ids} to look in instead of the judgements' judges (the bulletin's, nkp/bulletins/shown.py)."""
    from . import roman
    key = _state.get("key")
    if among is not None:
        judges = [it for it in ({"v": j, "w": _jk(roman.key(j)).split(), "ids": ids} for j, ids in among.items()) if it["w"]]
    elif _judge_cache["key"] != key or _judge_cache["items"] is None:
        by = {}
        for c in cases_list(helpers):
            for j in c.get("judges") or []:
                by.setdefault(j, []).append(c["id"])
        items = [{"v": j, "w": _jk(roman.key(j)).split(), "ids": ids} for j, ids in by.items()]
        _judge_cache.update({"key": key, "items": [it for it in items if it["w"]]})
    if among is None:
        judges = _judge_cache["items"]
    qk = _jk(roman.phon(q) if roman.has_latin(q) else roman.key(q))
    if re.search(r"(?i)mb|mp", q):       # "rambhakta" typed as one word comes out "…rnbkt": put the म back
        qk = re.sub(r"n(?=[bp])", "m", qk)
    qw = qk.split()
    qn = "".join(qw)
    if len(qn) < 5:
        return []
    out = []
    if loose:
        mids = [_pk(roman.key(m)) for m in MIDDLE_NAMES]
        one = {re.sub(r"(.)\1", r"\1", qw[0] + m) for m in mids} if qw else set()      # (दीपक + कुमार: the key has one k)
        out = [dict(it, first=True) for it in judges if len(qw) > 1 and len(qw) <= len(it["w"])
               and it["w"][-len(qw) + 1:] == qw[1:]
               and (re.sub(r"(.)\1", r"\1", it["w"][0]) in one or (len(it["w"]) == len(qw) + 1 and it["w"][0] == qw[0] and it["w"][1] in mids))]
        return sorted(out, key=lambda it: -len(it["ids"]))
    for it in judges:
        ws = it["w"]
        runs = [(a, b) for a in range(len(ws)) for b in range(a, len(ws)) if "".join(ws[a:b + 1]) == qn]
        if (qn == "".join(ws) or (runs and (len(qw) > 1 or any(b > a for a, b in runs)))
                or (len(qw) > 1 and all(w in ws for w in qw))):
            out.append(dict(it, first=any(a == 0 for a, _ in runs) or ws[0] in qw, whole=qn == "".join(ws)))
    return sorted(out, key=lambda it: -len(it["ids"]))


def _joined_match(ws, qn, whole_words):
    """Do some consecutive words of the name, joined, spell the query (or, for suggestions, begin with it)?"""
    for a in range(len(ws)):
        run = ""
        for b in range(a, len(ws)):
            run += ws[b]
            if run == qn or (not whole_words and run.startswith(qn)):
                return True
            if len(run) >= len(qn) or not qn.startswith(run):
                break
    return False


def suggest(helpers, q, limit=6):
    """Judges, acts, institutions, topics and tags whose names contain q (in Devanagari, romanized Nepali or
    English), most frequent first; plus cases by decision number in any of its written forms."""
    from . import roman
    cases = cases_list(helpers)
    key = _state.get("key")
    if _ent_cache["key"] != key or not _ent_cache["items"]:
        items = []
        for typ, get in (("judge", lambda c: c["judges"]), ("act", lambda c: c["acts"]),
                         ("inst", lambda c: [i["name"] for i in c["institutions"]]), ("cat", lambda c: c["categories"]),
                         ("tag", lambda c: [t["v"] for t in c.get("about", []) if t.get("f") == "tag"])):
            for v, n in Counter(v for c in cases for v in set(get(c))).most_common():
                items.append({"type": typ, "v": v, "n": n})
        cites = Counter(k["decision_no"] for c in cases for k in c["cited"])
        _ent_cache.update({"key": key, "items": items, "cites": cites, "bydec": {c["decision_no"]: c for c in cases if c["decision_no"]},
                           "byid": {c["id"]: c for c in cases}})
    out = {"entities": [], "cases": [], "exact": None}
    num = roman.parse_number(q)
    bydec = _ent_cache["bydec"]
    if num and num.get("dn"):
        dn = num["dn"]
        if dn in bydec:
            c = bydec[dn]
            out["exact"] = {"type": "case", "id": c["id"], "decision_no": dn, "subject": c["subject"]}
        elif _ent_cache["cites"].get(dn) or len(str(dn)) >= 3:
            out["exact"] = {"type": "ext", "decision_no": dn, "cited": _ent_cache["cites"].get(dn, 0)}
        if num.get("prefix"):
            cs = [c for c in cases if c["decision_no"] and str(c["decision_no"]).startswith(num["prefix"]) and c["decision_no"] != dn]
            cs.sort(key=lambda c: (len(str(c["decision_no"])), c["decision_no"]))
            out["cases"] = [{"id": c["id"], "decision_no": c["decision_no"], "subject": c["subject"]} for c in cs[:limit]]
        return out
    if num and num.get("year"):
        cs = [c for c in cases if c["nkp_year"] == num["year"] and (not num.get("issue") or c["nkp_issue"] == num["issue"])]
        out["issue"] = {"year": num["year"], "issue": num.get("issue"), "n": len(cs)}
        return out
    # cases by a party's name ("dipak rawal", "दीपक रावल"): newest first, the matching name shown on the chip
    byid, seen_c = _ent_cache["byid"], set()
    for it in sorted(party_matches(helpers, q), key=lambda it: -len(it["ids"])):
        for cid in it["ids"]:
            c = byid.get(cid)
            if c and cid not in seen_c:
                seen_c.add(cid)
                out.setdefault("parties", []).append({"id": cid, "decision_no": c["decision_no"], "subject": c["subject"],
                                                      "party": it, "party_line": c.get("party_line") or "",
                                                      "pub": c.get("pub_order") or 0})
    if out.get("parties"):
        n = len(out["parties"])
        out["parties"] = sorted(out["parties"], key=lambda x: -x["pub"])[:limit]
        out["parties_total"] = n
        as_written([x["party"] for x in out["parties"]])     # the page's spelling, for the chips shown only
        for x in out["parties"]:
            x["party"] = x["party"]["v"]
    ql = q.lower()
    from . import constitution     # "constitution 2015", "अन्तरिम संविधान": the constitutions themselves first
    cnames = constitution.query_names(q)
    chits = sorted((e for e in _ent_cache["items"] if e["type"] == "act" and norm(e["v"]) in cnames), key=lambda e: cnames.index(norm(e["v"])))
    if chits and re.fullmatch(r"\s*(?:the\s+)?(?:interim\s+|kingdom\s+)?(?:constitution|sa[mn]?[bv]idh?aa?n|संविधान)\s*", ql):
        chits = sorted(chits, key=lambda e: -e["n"])
    ckeys = {(e["type"], e["v"]) for e in chits}
    if roman.has_latin(q):
        idx = roman.build_index(key, cases)
        hits = [{"type": e["type"], "v": e["v"], "n": e["n"], "r": e["r"]} for e in roman.roman_entities(idx, q, limit)]
        seen = {(h["type"], h["v"]) for h in hits}
        for ne in english_terms(q):             # English legal words -> the Nepali topic / tag
            for e in _ent_cache["items"]:
                if (e["type"] in ("cat", "tag") and e["v"].split(" / ")[0].startswith(ne)) and (e["type"], e["v"]) not in seen:
                    hits.insert(0, dict(e, r=q.lower())); seen.add((e["type"], e["v"]))
                    break
        out["entities"] = (chits + [h for h in hits if (h["type"], h["v"]) not in ckeys])[:limit + 2]
        return out
    hits = [e for e in _ent_cache["items"] if ql in e["v"].lower()]
    hits.sort(key=lambda e: -e["n"])
    out["entities"] = (chits + [h for h in hits if (h["type"], h["v"]) not in ckeys])[:limit]
    return out
