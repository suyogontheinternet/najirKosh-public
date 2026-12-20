# -*- coding: utf-8 -*-
"""The sections listed for a judgement (cases.provisions) are the ones the judgement viewer links in its text, so the
Laws tab and the viewer can't differ (2026-12-18, Suyog). nkp/extract.py reads only the first number after each
"दफा"; the viewer (nkp/textmarks.py) also reads the rest of a list ("दफा 2, 3 र 5") and the sections of the sentences
that follow. sync() runs after every extraction; tools/update_section_lists.py ran it over the stored judgements.

A constitution is stored under the name its mention is read as (nkp/constitution.py), or as अनिश्चित.
Kept as stored: मुलुकी ऐन by महल (nkp/mahal.py), and a section the viewer has no mark for ("ऐनको 39 दफा").
Not listed: what the viewer leaves unlinked."""
import json
import re

from . import constitution, tags, textmarks

_NUM = re.compile(r"(दफा|धारा|नियम|अनुसूची)\s+(\d+[^\s(.]*)")


def _slot(p):
    m = _NUM.search(p.partition(" — ")[2])
    return m.groups() if m else None


def read(row, amap=None):
    """(acts, provisions) for a cases row, from its stored ones and its text."""
    acts0, provs0 = json.loads(row["acts"] or "[]"), json.loads(row["provisions"] or "[]")
    text = row["full_text"] or ""
    if not text:
        return acts0, provs0
    case = {"full_text": text, "decision_date_ad": row["decision_date_ad"], "case_numbers": json.loads(row["case_numbers"] or "[]")}
    amap = amap or tags.act_map()
    res = constitution.case_result(text, row["decision_date_ad"], case["case_numbers"])
    raw, _, _ = constitution.resolve_laws(row["id"], acts0, provs0, row["decision_date_ad"], res=res)
    acts, _ = tags.clean_laws(raw, [], amap)
    variants = [(a, (tags.clean_laws([a], [], amap)[0] or [a])[0]) for a in raw]
    year = str(row["decision_date_bs"] or "")[:4]
    marks = textmarks.law_spans(text.split("\n"), acts, [], constitution.line_spans(case), variants, int(year) if year.isdigit() else None)
    shown_as = lambda p: (tags.clean_laws([], [p], amap)[1] or [p])[0]
    before = {shown_as(p): p for p in reversed(provs0)}
    back = {}                       # the name as stored for each name as shown
    for a in sorted(acts0, key=lambda a: amap.get(a) != a):
        shown = tags.clean_laws([a], [], amap)[0]
        if shown and not constitution.classify_name(a):
            back.setdefault(shown[0], a)
    out, seen, renamed = [], set(), set()
    for x in marks:
        if x.get("dafa"):              # "चोरीको महलको दफा 1": the महल's number, not "मुलुकी ऐन — दफा 1"
            renamed.add(x["dafa"].split("(")[0])
            if x.get("guess") in (None, "mahal-short"):
                out.append(x["name"])
        if x["kind"] != "sec" or "महल" in x["name"].partition(" — ")[2]:
            continue
        seen.add(_slot(x["name"] if " — " in x["name"] else " — " + x["name"]))
        if str(x.get("guess") or "").startswith("word:"):      # a नियमावली's "दफा 12", listed as नियम 12
            seen.add((x["guess"][5:], _slot(x["name"])[1]))
        if x.get("unclear"):
            continue
        law, _, sec = x["name"].partition(" — ")
        new = back.get(law, law) + " — " + sec
        out.append(before.get(shown_as(new), new))
    def stays(p):
        slot = _slot(p)
        if "महल" in p.partition(" — ")[2] or not slot:
            return True
        if slot[0] == "दफा" and slot[1] in renamed and p.startswith("मुलुकी ऐन"):
            return False
        # a year is no section; "धारा 31ले", "धारा 135को" are 31 and 135, not 31ल and 135क
        glued = re.match(r"(\d+)[क-ह]$", slot[1])
        return slot not in seen and not re.match(r"(?:19|20)\d\d$", slot[1]) and not (glued and (slot[0], glued.group(1)) in seen)
    keep = [p for p in provs0 if stays(p)]
    laws = set(acts0) | {a for a in acts}
    new = {p.partition(" — ")[0] for p in out} - laws
    new = {a for a in new if constitution.classify_name(a) is None}
    return (sorted(acts0 + list(new)) if new else acts0), list(dict.fromkeys(out + keep))


def sync(con, ids=None):
    """Re-list the sections of these judgements (None: all with a text of their own). Returns {id: (old acts, old sections)}."""
    amap = tags.act_map([r[0] for r in con.execute("SELECT acts FROM cases")])
    q = "SELECT id, acts, provisions, full_text, decision_date_ad, decision_date_bs, case_numbers FROM cases WHERE id < 1000000"
    rows = con.execute(q).fetchall() if ids is None else [r for i in ids for r in con.execute(q + " AND id=?", (i,))]
    old = {}
    for r in rows:
        a, p = read(r, amap)
        if set(p) != set(json.loads(r["provisions"] or "[]")) or a != json.loads(r["acts"] or "[]"):
            old[r["id"]] = (r["acts"], r["provisions"])
            con.execute("UPDATE cases SET acts=?, provisions=? WHERE id=?",
                        (json.dumps(a, ensure_ascii=False), json.dumps(p, ensure_ascii=False), r["id"]))
    con.commit()
    return old
