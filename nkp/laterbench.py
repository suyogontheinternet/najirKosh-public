# -*- coding: utf-8 -*-
"""A later full, special or larger bench on the same question: the warning shown on the earlier judgement (2026-12-23).

The pairs are in later_bench.json (made by tools/make_later_bench.py after the later judgements were read). "Overruled"
is said only where the later judgement says so itself, "disagreed" where it rejects the ruling without that word, and
both come with its own sentence. For the rest it only says that a later bench decided on the question, because a later
bench often agrees. `unsure` marks the pairs to check first:
  unnamed  the later judgement does not name the earlier one; found by the law and the headnotes they share
  near     the same law, but perhaps a neighbouring question"""
import json
import os

from .bench import SITE_BENCH

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "later_bench.json")
ADDED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "later_bench_added.json")     # confirmed since (nkp/laterscan.py)
_data = {"at": None, "of": {}, "by": {}}
ONLY_FOR = None         # the hosted site sets this: a function saying whether this visitor is the administrator


def visible():
    """Whether the warnings and marks are for this visitor. On the website only the administrator sees them (Suyog,
    2026-12-23); everything below that a page shows asks here first, so nobody else is sent any of it."""
    return ONLY_FOR is None or bool(ONLY_FOR())


def _load():
    at = tuple(os.path.getmtime(p) if os.path.exists(p) else None for p in (FILE, ADDED))
    if _data["at"] != at:
        of, by = {}, {}
        for p in (FILE, ADDED):
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    for x in json.load(f):
                        of.setdefault(x["id"], []).append(x)
                        by.setdefault(x["later"], []).append(x)
        order = {"overruled": 0, "disagreed": 1, "decided": 2}
        for rows in of.values():
            rows.sort(key=lambda x: (order[x["say"]], -int(x["later_no"])))
        _data.update(at=at, of=of, by=by)
    return _data["of"]


class _Nothing:
    """Stands in for nkp/goodlaw.py and nkp/oldlaws.py in the free edition, which is published without them."""
    FILE = DB_PATH = ""
    mark = for_page = passage = staticmethod(lambda *a: None)
    mark_html = staticmethod(lambda *a: "")
    note = staticmethod(lambda *a: [])
    page_marks = of_laws = staticmethod(lambda *a: {})


def part(name):
    """nkp/<name>.py, or a stand-in that says nothing."""
    import importlib
    try:
        return importlib.import_module("nkp." + name)
    except ImportError as e:
        if getattr(e, "name", None) != "nkp." + name:
            raise
        return _Nothing


def rows_of(cid):
    """The pairs in which this judgement is the earlier ruling, as stored (nkp/goodlaw.py asks which later ones overruled it)."""
    return _load().get(cid, ())


def pairs():
    """Every pair said here: {(earlier id, later id)}."""
    return {(x["id"], x["later"]) for rows in _load().values() for x in rows}


def _stands(x, ix):
    """Both judgements are here under the numbers the pair was read with."""
    a, b = ix["by_id"].get(x["id"]), ix["by_id"].get(x["later"])
    return bool(a and b and str(a["dn"]) == str(x["no"]) and str(b["dn"]) == str(x["later_no"]))


WORD = {"overruled": "overruled", "disagreed": "disagreed with"}


def mark(cid, ix=None):
    """The short mark shown wherever the judgement is listed, only where a later bench overruled it or disagreed with it:
    {id, no, say, word, tip}; None otherwise."""
    from . import pages
    rows = [x for x in _load().get(cid, ()) if x["say"] in WORD] if visible() else []
    ix = ix or (pages.index() if rows else None)
    x = next((x for x in rows if _stands(x, ix)), None)
    if not x:
        return None
    part = "partly " if x.get("part") else ""
    return {"id": cid, "no": x["no"], "say": x["say"], "word": part + WORD[x["say"]], "by": x["later_no"],
            "tip": "%s%s by a later %s, नि.नं. %s (%s)" % (part.capitalize(), WORD[x["say"]] if part else WORD[x["say"]].capitalize(),
                                                         SITE_BENCH.get(x["bench"], ("", "bench"))[1], x["later_no"], ix["by_id"][x["later"]]["bs"] or "")}


def mark_html(cid, ix=None):
    m = mark(cid, ix)
    return ' <span class="lbm lbm-%s" lang="en" title="%s">%s</span>' % (m["say"], m["tip"], m["word"]) if m else ""


def page_marks():
    """The marks by decision number, for the scripts of the map and the welcome page (static/suggest.js, app.js). A number
    that two judgements carry is left out, as it does not say which one is meant."""
    if not visible():
        return {}
    from . import pages
    ix, out = pages.index(), {}
    for cid in _load():
        m = mark(cid, ix)
        if m and len(ix["by_dn"].get(ix["by_id"][cid]["dn"], ())) == 1:
            out[m["no"]] = {"s": m["say"], "w": m["word"], "t": m["tip"], "by": m["by"]}
    return out


def overrules(cid):
    """The other way round, on the later judgement: the earlier rulings it overruled or disagreed with."""
    _load()
    rows = [x for x in _data["by"].get(cid, ()) if x["say"] in WORD] if visible() else []
    if not rows:
        return []
    from . import pages
    ix, out = pages.index(), []
    for x in sorted(rows, key=lambda x: (x["say"] != "overruled", x["no"])):
        if _stands(x, ix):
            part, path = x.get("part"), pages.case_path(cid, ix)
            en = {"overruled": "This judgement overruled ", "disagreed": "This judgement disagreed with "}[x["say"]] + ("part of an earlier ruling" if part else "an earlier ruling")
            ne = ("यस निर्णयले अघिल्लो नजिरको केही अंश" if part else "यस निर्णयले अघिल्लो नजिर") + (
                " निष्क्रिय गरेको" if x["say"] == "overruled" else "मा असहमति जनाएको" if part else "सँग असहमति जनाएको")
            out.append({"id": x["id"], "no": x["no"], "date": ix["by_id"][x["id"]]["bs"], "say": x["say"], "ne": ne, "en": en,
                        "path": pages.case_path(x["id"], ix), "spot": path + "?hl=" + pages._q(x["spot"]) if x.get("spot") else ""})
    return out


def _what(x):
    """The statement, in Nepali and English."""
    part = x.get("part")
    en = "A later " + SITE_BENCH.get(x["bench"], ("", "bench"))[1]
    ne = "पछिको %sले " % (x["bench"] or "इजलास")
    if x["say"] == "overruled":
        return ne + ("यो नजिरको केही अंश निष्क्रिय गरेको" if part else "यो नजिर निष्क्रिय गरेको"), en + " overruled " + ("part of this ruling" if part else "this ruling")
    if x["say"] == "disagreed":
        return ne + ("यो नजिरको केही अंशमा असहमति जनाएको" if part else "यो नजिरसँग असहमति जनाएको"), en + " disagreed with " + ("part of this ruling" if part else "this ruling")
    if x.get("unsure"):
        return ne + "यही प्रश्नमा निर्णय गरेको हुन सक्छ", en + " may have decided on this question"
    return ne + "यही प्रश्नमा निर्णय गरेको", en + " decided on this question"


NOTES = {"overruled": "",
         "disagreed": "It does not use a word for “overruled”.",
         "decided": "It may agree or differ. Read it before citing this one.",
         "unnamed": "Uncertain: it does not name this judgement. NajirKosh matched them by the law and headnotes they share, so check that the question is the same.",
         "near": "Uncertain: it is on the same law, but perhaps on a neighbouring question."}


def for_case(cid):
    """The later benches on a judgement's question: overruled first, then disagreed, then the newest first."""
    rows = _load().get(cid) if visible() else None
    if not rows:
        return []
    from . import pages
    ix, out = pages.index(), []
    for x in rows:
        if not _stands(x, ix):
            continue                                    # the numbers have changed since: say nothing rather than guess
        b = ix["by_id"][x["later"]]
        ne, en = _what(x)
        path = pages.case_path(x["later"], ix)
        out.append({"id": x["later"], "no": x["later_no"], "date": b["bs"], "bench": x["bench"], "say": x["say"],
                    "unsure": bool(x.get("unsure")), "ne": ne, "en": en, "note": NOTES[x.get("unsure") or x["say"]],
                    "quote": x.get("quote") or "", "path": path,
                    "spot": path + "?hl=" + pages._q(x["spot"]) if x.get("spot") else ""})
    return out
