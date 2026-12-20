"""Re-read act names and headnotes from the stored original pages and correct only those fields.

    python -m nkp.cleanup            dry run: report what would change, write nothing
    python -m nkp.cleanup --apply    save the old values, then update the database

The stored pages (table raw) are never touched. A headnote is only changed when every new text is a piece of what was
stored before (text is taken out, nothing is put in). Judges, parties, institutions and full text are left alone."""
import json
import os
import sys
from collections import Counter

from . import db, extract, garbled

HEAD_FIELDS = ["principles", "principle_tags", "categories", "category_basis", "search_blob"]
JSON = set(extract.JSON_FIELDS)


def parse_all(con):
    htmls = {r["id"]: db.unpack(r["html"]) for r in con.execute("SELECT id, html FROM raw WHERE status=200")}
    gazetteer = Counter()
    for h in htmls.values():
        gazetteer.update(set(extract.related_acts(h)))
    finder = extract.ActFinder(extract.SEED_ACTS + list(gazetteer))
    listing = {r["id"]: dict(r) for r in con.execute("SELECT * FROM listing")}
    tagmap = {}
    for r in con.execute("SELECT id, kind, value FROM site_tags"):
        tagmap.setdefault(r["id"], {})[r["kind"]] = r["value"]
    parsed = [extract.parse(cid, h, listing.get(cid), tagmap.get(cid), finder) for cid, h in htmls.items()]
    extract.unify_acts(parsed)
    return {o["id"]: o for o in parsed}


def plan(con, parsed):
    """{id: {field: new value}} and the ids whose headnote change was refused."""
    changes, refused = {}, []
    for r in con.execute("SELECT * FROM cases"):
        o = parsed.get(r["id"])
        if not o:
            continue
        new = {}
        for f in ("acts", "provisions"):
            if json.loads(r[f] or "[]") != o[f]:
                new[f] = o[f]
        before = json.loads(r["principles"] or "[]")
        if before != o["principles"]:
            old_texts = [p["text"] for p in before]
            if not o["principles"] or not all(any(p["text"] in t for t in old_texts) for p in o["principles"]):
                refused.append(r["id"])
            else:
                # the search text is rebuilt from the stored fields, as extract.store() builds it
                blob = " ".join([r["subject"] or "", " ".join(json.loads(r["case_numbers"] or "[]")),
                                 " ".join(json.loads(r["judges"] or "[]")), " ".join(o["categories"]),
                                 r["procedure"] or "", r["bench"] or "", r["bench_en"] or "",
                                 r["site_case_type"] or "", r["site_outcome"] or "", " ".join(o["principle_tags"]),
                                 " ".join(i["name"] for i in json.loads(r["institutions"] or "[]")),
                                 r["full_text"] or "", extract.brackets.english(r["full_text"] or ""),
                                 garbled.english(r["full_text"] or "")])
                values = {"principles": o["principles"], "principle_tags": o["principle_tags"],
                          "categories": o["categories"], "category_basis": o["category_basis"],
                          "search_blob": extract.norm(blob).lower()}
                for f in HEAD_FIELDS:
                    was = json.loads(r[f] or "[]") if f in JSON else r[f]
                    if was != values[f]:
                        new[f] = values[f]
        if new:
            changes[r["id"]] = new
    return changes, refused


def apply(con, changes, save_to):
    os.makedirs(os.path.dirname(save_to), exist_ok=True)
    old = {}
    for cid, new in changes.items():
        r = con.execute("SELECT %s FROM cases WHERE id=?" % ", ".join(new), (cid,)).fetchone()
        old[cid] = dict(r)
    with open(save_to, "w", encoding="utf-8") as f:
        json.dump(old, f, ensure_ascii=False)
    with con:          # one transaction: all or nothing
        for cid, new in changes.items():
            vals = [json.dumps(v, ensure_ascii=False) if k in JSON else v for k, v in new.items()]
            con.execute("UPDATE cases SET %s WHERE id=?" % ", ".join(k + "=?" for k in new), vals + [cid])


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    con = db.connect()
    changes, refused = plan(con, parse_all(con))
    fields = Counter(f for new in changes.values() for f in new)
    print("%d cases would change; by field: %s" % (len(changes), dict(fields)))
    print("%d headnote changes refused (they would add text): %s" % (len(refused), refused[:20]))
    if "--apply" in sys.argv:
        folder = (os.path.dirname(db.DB_PATH) if os.environ.get("NKP_DB")
                  else os.path.join(db.ROOT, "backup", "2026-11-30_before-act-headnote-cleanup"))
        out = os.path.join(folder, "cases_old_values.json")
        if os.path.exists(out):
            sys.exit("Old values already saved at %s; move that file before applying again." % out)
        apply(con, changes, out)
        print("Applied. Old values saved to", out)


if __name__ == "__main__":
    main()
