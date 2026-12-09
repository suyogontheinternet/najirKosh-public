"""Marks for the "Read full judgement" view: citations, laws and passages later cases quote.

Computed at request time from the stored text; the database is not changed.
"""
import re

from . import citecontext
from .extract import CITE_RX, CITE_LOOSE_RX, PROV_RX, MAHAL_RX, prov_num


def citation_spans(lines):
    out = []
    for i, line in enumerate(lines):
        ctext = line.replace("।", ".")         # some pages write ने।का।प। नि।नं।
        taken = []
        for rx, g in ((CITE_RX, 3), (CITE_LOOSE_RX, 1)):
            for m in rx.finditer(ctext):
                if any(m.start() < e and m.end() > s for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                out.append({"line": i, "start": m.start(), "end": m.end(), "dn": int(m.group(g))})
        # bare "नि.नं. 1234" right after an earlier full citation in the same sentence
        for m in re.finditer(r"(?:नि\s*\.?\s*नं\s*\.?|निर्णय\s*नं\s*\.?)\s*(\d{3,5})(?!\d)", ctext):
            if any(m.start() < e and m.end() > s for s, e in taken):
                continue
            if re.search(r"ने\s*\.?\s*का\s*\.?\s*प", ctext[max(0, m.start() - 120):m.start()]):
                taken.append((m.start(), m.end()))
                out.append({"line": i, "start": m.start(), "end": m.end(), "dn": int(m.group(1))})
    return out


def law_spans(lines, acts, provisions, const_spans=None):
    """Act names (teal) and section references (blue), each with its normalised name.
    const_spans (from constitution.line_spans) place every constitution mention, bare "संविधान" included,
    under the constitution it was read as."""
    from .constitution import CANON
    by_line = {}
    for ln, s, e, name, basis, _ in const_spans or []:
        by_line.setdefault(ln, []).append((s, e, name))
    rxs = []
    for a in acts:
        if const_spans is not None and a in CANON:
            continue
        try:
            rxs.append((a, citecontext.act_regex(a)))
        except re.error:
            pass
    provset = set(provisions)
    from .seclink import Linker
    starts, pos = [], 0
    for line in lines:
        starts.append(pos)
        pos += len(line) + 1
    found = []          # (line, start, end, act) for every act name, in text order
    for i, line in enumerate(lines):
        acts_here = []
        for a, rx in rxs:
            for m in rx.finditer(line):
                if m.end() - m.start() >= 6:
                    acts_here.append((m.start(), m.end(), a))
        acts_here.extend(by_line.get(i, []))
        # keep the longest act match at any place
        acts_here.sort(key=lambda x: (x[0], -(x[1] - x[0])))
        used = []
        for s, e, a in acts_here:
            if any(s < ue and e > us for us, ue in used):
                continue
            used.append((s, e))
            found.append((i, s, e, a))
    # a section goes to the law written closest before it; unclear -> highlighted but not linked (nkp/seclink.py)
    from .constitution import UNCERTAIN
    linker = Linker(chr(10).join(lines), [(starts[i] + s, starts[i] + e, a) for i, s, e, a in found],
                    const_bare=UNCERTAIN if const_spans is not None else None)
    out = [{"line": i, "start": s, "end": e, "kind": "act", "name": a} for i, s, e, a in found]
    used_by_line = {}
    for i, s, e, a in found:
        used_by_line.setdefault(i, []).append((s, e))
    for i, line in enumerate(lines):
        used = used_by_line.get(i, [])
        for m in PROV_RX.finditer(line):
            if any(m.start() < ue and m.end() > us for us, ue in used):
                continue
            kind, num = m.group(1), prov_num(m)
            act = linker.link(starts[i] + m.start(), starts[i] + m.end(), kind)
            if not act:
                out.append({"line": i, "start": m.start(), "end": m.end(), "kind": "sec",
                            "name": "%s %s" % (kind, num), "unclear": True})
                continue
            guess = linker.guess
            if guess and guess.startswith("word:"):
                kind = "नियम"      # a नियमावली's "दफा": its नियम (seclink.Linker.link)
            name = "%s — %s %s" % (act, kind, num)
            if name not in provset:
                base = "%s — %s %s" % (act, kind, num.split("(")[0])
                name = base if base in provset else name
            sp = {"line": i, "start": m.start(), "end": m.end(), "kind": "sec", "name": name}
            if guess:
                sp["guess"] = guess
            out.append(sp)
        for m in MAHAL_RX.finditer(line):
            if any(m.start() < ue and m.end() > us for us, ue in used):
                continue
            out.append({"line": i, "start": m.start(), "end": m.end(), "kind": "sec", "name": "मुलुकी ऐन — " + m.group(0)})
    return out


def _bigrams(t):
    w = [x for x in re.findall(r"[ऀ-ॿ]+", t) if len(x) > 1]
    return {(w[i], w[i + 1]) for i in range(len(w) - 1)}


def quoted_lines(lines, windows):
    """Lines of this judgement that later judgements quote or closely paraphrase where they cite it."""
    if not windows:
        return []
    from . import ratio
    wb = [_bigrams(w) for w in windows]
    wr = [ratio.runs(w) for w in windows]
    out = []
    for i, line in enumerate(lines):
        if len(line) < 80 or ratio.is_stock_opening(line):
            continue
        bg = _bigrams(line)
        if len(bg) < 8:
            continue
        n = sum(1 for w, r in zip(wb, wr) if ratio.shares(bg, w, 0.15, 5) or ratio.verbatim(line, r))
        if n:
            out.append({"line": i, "n": n})
    return out
