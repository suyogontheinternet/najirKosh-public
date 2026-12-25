# -*- coding: utf-8 -*-
"""The laws, sections and judgements a bulletin summary names, as links on its printed text: the same finders as the judgement
viewer (nkp/textmarks.py, constitution.py, namecites.py), so the two read alike. Laws and decision numbers are found when a
summary is opened; judgements named by their parties are found by sync() and kept in data/bulletins.sqlite3 (table name_cites),
since that needs every judgement's names. sync() runs whenever judgements are added (nkp/namecites.py), or by hand:

  python -m nkp.bulletins.links              # say what would be linked
  python -m nkp.bulletins.links --apply
"""
import argparse
import functools
import json
import re
import sys

from .. import casenum, db
from . import cite, store

TABLE = """CREATE TABLE IF NOT EXISTS name_cites (
    entry INTEGER, line INTEGER, start INTEGER, "end" INTEGER, text TEXT, target INTEGER, sure INTEGER, why TEXT)"""
_DIG = str.maketrans("०१२३४५६७८९\u00a0", "0123456789 ")
# a case number is one court's own: "उच्च अदालत विराटनगरबाट 073-WH-0001" is not this court's 073-WH-0001
_OTHER_COURT = re.compile(r"(?:उच्च|जिल्ला|पुनरावेदन|पुनरावेदनको|विशेष|प्रशासकीय)\s*(?:अदालत|न्यायाधिकरण)")
_THIS_COURT = re.compile(r"सर्वोच्च\s*अदालत|यसै?\s*अदालत|यसै?\s*इजलास|पूर्ण\s*इजलास")
_DATE = re.compile(r"(?<!\d)(\d{4})\s*[/।.-]\s*(\d{1,2})\s*[/।.-]\s*(\d{1,2})(?!\d)")
_ZW = "\u200b\u200c\u200d\ufeff"


def plain(p):
    """(the paragraph as the finders read it, as extract.norm; where each of its letters is in the printed one)"""
    out, at = [], []
    for i, c in enumerate(p):
        c = " " if c == "\t" else c.translate(_DIG)
        if c in _ZW or (c == " " and (not out or out[-1] == " ")):
            continue
        out.append(c)
        at.append(i)
    return "".join(out), at + [len(p)]


@functools.lru_cache(1)
def _finder():
    from ..extract import SEED_ACTS, ActFinder
    return ActFinder(SEED_ACTS)


def _laws(x, lines):
    from .. import constitution, tags, textmarks
    from ..extract import bs_to_ad, extract_provisions
    text, ad, year = "\n".join(lines), bs_to_ad(x["decided"]), int(x["decided"][:4]) if x["decided"] else None
    provs, acts = extract_provisions(text, _finder(), year, {})
    res = constitution.case_result(text, ad, x["case_numbers"])
    raw, provs, _ = constitution.resolve_laws(0, acts, list(dict.fromkeys(provs)), ad, res=res)
    shown, provs = tags.clean_laws(raw, provs)
    amap = tags.act_map()
    out = textmarks.law_spans(lines, shown, provs, constitution.line_spans({"full_text": text, "decision_date_ad": ad, "case_numbers": x["case_numbers"]}),
                              [(a, (tags.clean_laws([a], [])[0] or [a])[0]) for a in raw], year)
    for m in out:                       # one law, one name, as in the judgements' Laws tab
        law, sep, sec = m["name"].partition(" — ")
        if law not in shown and amap.get(law) in shown:
            m["name"] = amap[law] + sep + sec
    for m in out:                       # a name that runs on into the next paragraph (one broken by the end of a column): a link in each
        size = len(lines[m["line"]])
        if lines[m["line"]][max(0, m["start"] - 2):m["start"] + 4] == "विनियम":         # a regulation's own number: the whole word
            m["start"] -= 2
        if m["end"] > size:
            if m["line"] + 1 < len(lines) and m["end"] > size + 1:
                out.append(dict(m, line=m["line"] + 1, start=0, end=m["end"] - size - 1))
            m["end"] = size
    return out


def _named(x, lines):
    """The stored citations by party name; none for a text that has changed since."""
    con = store.read()
    if con is None:
        return []
    try:
        rows = con.execute('SELECT line, start, "end", text, target, sure FROM name_cites WHERE entry=?', (x["id"],)).fetchall()
    except Exception:                   # a file from before this table
        return []
    finally:
        con.close()
    return [{"line": r[0], "start": r[1], "end": r[2], "cid": r[4], "sure": r[5]} for r in rows
            if r[0] < len(lines) and lines[r[0]][r[1]:r[2]] == r[3]]


def _by_number(line, m, cid, decided):
    """A case number that one judgement here has: 1 when the words by it say it is this court's or give that judgement's date,
    0 when only the number says so, None when it is another court's."""
    end = max(line.rfind("।", 0, m.start()), line.rfind(";", 0, m.start())) + 1
    near = line[max(end, m.start() - 110):m.start()]
    here, other = [x.end() for x in _THIS_COURT.finditer(near)], [x.end() for x in _OTHER_COURT.finditer(near)]
    if other and (not here or here[-1] < other[-1]):
        return None
    dates = {tuple(int(v) for v in d.groups()) for d in _DATE.finditer(line[max(0, m.start() - 160):m.end() + 160])}
    return 1 if here or decided(cid) in dates else 0


def marks(x, own=(), by_number=None, decided=lambda cid: None):
    """[[mark, ...] for each paragraph], in reading order and never overlapping: {"start", "end", "t"} with t =
    act | sec ("v", "guess", or "unclear") · dn ("dn") · case ("cid", "sure", "by": "name" | "number") · bul ("path", "title", "guess").
    own: the judgements this is a summary of. by_number: {(year, code, number): [cases.id]}; decided(cases.id): its date as (year, month, day)."""
    from .. import textmarks
    ps = [plain(p) for p in x["body"]]
    lines, got = [p[0] for p in ps], []
    for m in cite.marks(lines):
        got.append((0, dict(m, t="bul") if m.get("path") else None, m))
    for m in textmarks.citation_spans(lines):
        got.append((1, {"t": "dn", "dn": m["dn"]}, m))
    for m in _named(x, lines):
        if m["cid"] not in own:
            got.append((2, {"t": "case", "cid": m["cid"], "sure": m["sure"], "by": "name"}, m))
    mine = {(casenum.year_of(m[1]), int(m[3])) for n in x["case_numbers"] for m in casenum.FULL.finditer(casenum.ascii_(n))}
    for i, line in enumerate(lines) if by_number else ():
        for m in casenum.FULL.finditer(line):
            y, n = casenum.year_of(m[1]), int(m[3])
            ids = by_number.get((y, casenum.code_of(m[2]), n), ())
            sure = _by_number(line, m, ids[0], decided) if len(ids) == 1 and (y, n) not in mine and ids[0] not in own else None
            if sure is not None:
                got.append((3, {"t": "case", "cid": ids[0], "sure": sure, "by": "number"}, {"line": i, "start": m.start(), "end": m.end()}))
    for m in _laws(x, lines):
        got.append((4, dict(t="act" if m.get("kind") == "act" else "sec", v=m["name"], **({"unclear": 1} if m.get("unclear") else {}),
                            **({"guess": m["guess"]} if m.get("guess") else {})), m))
    out = [[] for _ in lines]
    for _, d, m in sorted(got, key=lambda g: g[0]):
        row = out[m["line"]]
        if d is None or m["end"] <= m["start"] or any(m["start"] < o["_e"] and o["_s"] < m["end"] for o in row):
            continue
        at = ps[m["line"]][1]
        d = {k: v for k, v in d.items() if k in ("t", "v", "unclear", "guess", "dn", "cid", "sure", "by", "path", "title")}
        row.append(dict(d, start=at[m["start"]], end=at[m["end"] - 1] + 1, _s=m["start"], _e=m["end"]))
    for p, row in zip(x["body"], out):
        row.sort(key=lambda m: m["start"])
        for m in row:
            del m["_s"], m["_e"]
            while m["end"] < len(p) and p[m["end"]] in _ZW:       # a joiner belongs to the letter before it
                m["end"] += 1
    return out


def find_names(con, ix=None):
    """[(entry, line, start, end, text, target, sure, why)] for every summary. con: the judgements' database."""
    import app
    from .. import namecites
    bc = store.read()
    if bc is None:
        return []
    ix, out = ix or namecites.Index(con), []
    entries = bc.execute("SELECT id, case_numbers, parties, decided, body FROM entries").fetchall()
    bc.close()
    for r in entries:
        lines = [plain(p)[0] for p in json.loads(r["body"])]
        if not any(namecites.VS.search(l) for l in lines):
            continue
        sides = re.split(r"\s+वि(?:\.|रुद्ध|रूद्ध)\s+", plain(r["parties"] or "")[0])
        parties = [{"role": "", "side": s, "name": n} for s, n in zip(("petitioner", "respondent"), sides)] if len(sides) == 2 else []
        me = -r["id"]
        row = {"id": me, "full_text": "\n".join(lines), "decision_date_bs": r["decided"], "cited": "[]",
               "parties": json.dumps(parties, ensure_ascii=False), "case_numbers": r["case_numbers"]}
        date = namecites._dates(r["decided"] or "")
        nos = {tuple(n) for n in namecites.numbers_of(row)}
        ix.cases[me] = {"id": me, "dn": None, "date": sorted(date)[0] if date else None, "nos": nos, "sides": namecites.names_of(row, app.short_party)}
        try:
            for h in namecites.read(row, ix):
                c = ix.cases[h["target"]]
                if not (c["nos"] & nos):        # the judgement it is a summary of
                    out.append((r["id"], h["line"], h["start"], h["end"], lines[h["line"]][h["start"]:h["end"]], h["target"], h["sure"], h["why"]))
        finally:
            del ix.cases[me]
    return out


def sync(con, ix=None):
    """Find the summaries' citations by party name again. Quietly nothing on a machine without bulletins."""
    rows = find_names(con, ix)
    bc = store.connect() if rows else None
    if bc is None:
        return 0
    bc.execute(TABLE)
    if [tuple(r) for r in bc.execute("SELECT * FROM name_cites ORDER BY rowid")] != rows:       # unchanged: the file's date stays
        with bc:
            bc.execute("DELETE FROM name_cites")
            bc.executemany("INSERT INTO name_cites VALUES (?,?,?,?,?,?,?,?)", rows)
    bc.close()
    return len(rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    con = db.connect()
    if a.apply:
        print(sync(con), "citations by party name kept")
    else:
        for r in find_names(con):
            print(r[0], "->", r[5], "sure" if r[6] else "UNSURE", r[7], "|", r[4])


if __name__ == "__main__":
    main()
