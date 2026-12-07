"""How many of the cases' cited sections can be shown, and why the rest can't (a check, run by hand).

    python -m nkp.statutes.report
"""
import collections
import glob
import gzip
import json
import os
import sys

from nkp.db import ROOT
from . import match, store


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "data", "cache", "cases.json.gz-*")), key=os.path.getmtime)
    if not files:
        sys.exit("no case list cached yet: start the app once")
    cases = json.loads(gzip.decompress(open(files[-1], "rb").read()).decode("utf-8"))
    con = store.connect()
    total, found, certain = 0, 0, 0
    why, flags, seen = collections.Counter(), collections.Counter(), {}
    for c in cases:
        for p in c.get("provisions") or []:
            act = p.split(" — ")[0]
            inf = (c.get("const_inf") or {}).get(act)
            key = (p, c.get("decision_date_bs"), inf)
            if key not in seen:
                seen[key] = match.resolve(con, p, c.get("decision_date_bs"), inf, with_crops=False)
            r = seen[key]
            total += 1
            if r["status"] == "found":
                found += 1
                certain += r["certain"]
                for f in r["flags"]:
                    flags[f.split(":")[0].split("(")[0][:70]] += 1
            else:
                why[r["reason"][:90]] += 1
    print("cited sections: %d | shown: %d (%.0f%%) | shown with no uncertainty: %d" % (total, found, 100 * found / max(total, 1), certain))
    print("\nwhy not shown (top 25):")
    for k, v in why.most_common(25):
        print("  %6d  %s" % (v, k))
    print("\nuncertain flags (top 10):")
    for k, v in flags.most_common(10):
        print("  %6d  %s" % (v, k))


if __name__ == "__main__":
    main()
