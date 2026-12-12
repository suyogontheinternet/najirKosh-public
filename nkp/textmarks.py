"""Marks for the "Read full judgement" view: citations, laws and passages later cases quote.

Computed at request time from the stored text; the database is not changed.
"""
import re

from . import citecontext
from .extract import CITE_RX, CITE_LOOSE_RX, PROV_RX, MAHAL_RX, prov_num


# number first: "निर्णय नं. 4404 ने.का.प. 2048 अङ्क 11" (about 6,000 citations the year-first patterns miss)
_NUM_FIRST = re.compile(r"(?:नि\s*\.?\s*नं\s*\.?|निर्णय\s*नं\s*\.?)[\s,.:;#-]*(\d{2,5})(?!\d)[\s,.:;-]*"
                        r"ने\s*\.?\s*का\s*\.?\s*प\s*\.?[\s,.:;-]*(?:साल\s*)?\d{4}(?:[\s,.:;-]*\([कखगघ]\))?"
                        r"(?:[\s,.:;-]*(?:अङ्क|अंक|अं\s*\.)[\s,.:;-]*\d{1,2}(?:\s*[./]\s*\d{1,2})?)?")
# a reference with year and issue but no decision number ("ने.का.प. 2070, अङ्क 2, पृष्ठ 123"): which judgement it
# means can't be told, so it is marked as a citation but not linked
_NO_NUM = re.compile(r"ने\s*\.?\s*का\s*\.?\s*प\s*\.?[\s,.:;-]*(?:साल\s*)?\d{4}(?:[\s,.:;-]*\([कखगघ]\))?"
                     r"[\s,.:;-]*(?:अङ्क|अंक|अं\s*\.)[\s,.:;-]*\d{1,2}(?:\s*[./]\s*\d{1,2})?"
                     r"(?:[\s,.:;-]*(?:पृष्ठ|पृ\s*\.?)[\s,.:;-]*\d{1,4})?")


def unnumbered_spans(lines, cites):
    """References to a Nepal Kanoon Patrika issue that give no decision number (see _NO_NUM)."""
    taken = {}
    for x in cites:
        taken.setdefault(x["line"], []).append((x["start"], x["end"]))
    out = []
    for i, line in enumerate(lines):
        ctext = line.replace("।", ".")
        for m in _NO_NUM.finditer(ctext):
            if any(m.start() < e and m.end() > s for s, e in taken.get(i, [])):
                continue
            out.append({"line": i, "start": m.start(), "end": m.end()})
    return out


def citation_spans(lines):
    out = []
    for i, line in enumerate(lines):
        ctext = line.replace("।", ".")         # some pages write ने।का।प। नि।नं।
        taken = []
        for rx, g in ((CITE_RX, 3), (_NUM_FIRST, 1), (CITE_LOOSE_RX, 1)):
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


# the 2nd, 3rd … numbers after a section: "दफा 23, 36 र 38", "धारा 19(2) र (3)" (not "दफा 5 र 2064 सालमा")
_SEP = r"\s*(?:,|र|तथा|वा|एवं|एवम्|अथवा)\s*"
_LNUM = r"(?:\d{1,3}[क-ह]?(?:\s*\(\s*[\dक-ह]{1,3}\s*\))?(?!\d)|\(\s*[\dक-ह]{1,3}\s*\))"
LIST_MORE_RX = re.compile(r"(?:" + _SEP + _LNUM + r")+(?!\s*(?:साल|वर्ष|बर्ष|गते|महिना|दिन|जना|प्रतिशत|रुपैयाँ|रू)|\s*[/।.-]\s*\d)")
_LITEM_RX = re.compile(r"\(\s*([\dक-ह]{1,3})\s*\)|(\d{1,3}[क-ह]?)(?:\s*\(\s*([\dक-ह]{1,3})\s*\))?")


def list_numbers(line, end, first):
    """[(start, end, number)] for the numbers that continue a section list at `end`; `first` = its first number."""
    m = LIST_MORE_RX.match(line, end)
    if not m:
        return []
    base = first.split("(")[0]
    out = []
    for x in _LITEM_RX.finditer(line, m.start(), m.end()):
        n = "%s(%s)" % (base, x.group(1)) if x.group(1) else x.group(2) + ("(%s)" % x.group(3) if x.group(3) else "")
        out.append((x.start(), x.end(), n))
    return out


def _finder_spans(lines, starts, acts, decided_year):
    """{line: [(start, end, act)]} for the laws the law finder (nkp/lawfind.py) reads in the text, at the place it
    read them. The stored names are looked for again by a regex, which misses a name written differently from the
    stored spelling ("छापाखाना र प्रकाशन सम्बन्धी ऐन" for "छापाखाना तथा प्रकाशन…"); the finder's own match catches it
    (2026-12-12). A law in the stored list keeps its stored name; another gets the finder's."""
    from . import lawfind
    from .extract import canon
    def key(n):
        b, y = lawfind.split_year(n)
        return canon(b), y
    stored = {}
    for a in acts:
        stored.setdefault(key(a), a)
        stored.setdefault((key(a)[0], None), a)
    text = chr(10).join(lines)
    out = {}
    li = 0
    for st, en, name in lawfind.load().scan(text, decided_year).items:
        if lawfind.CONST_RX.search(name):
            continue                     # constitutions are placed by nkp/constitution.py
        nl = text.rfind(chr(10), st, en)
        if nl >= 0:
            st = nl + 1                  # never across a line break
        while en > st and text[en - 1] in " ,":
            en -= 1
        if en - st < 6:
            continue
        k = key(name)
        a = stored.get(k) or (stored.get((k[0], None)) if k[1] is None else None) or name
        while li + 1 < len(starts) and starts[li + 1] <= st:
            li += 1
        out.setdefault(li, []).append((st - starts[li], en - starts[li], a))
    return out


_SIB_YEAR_RX = re.compile(r"(?:नियमावली|ऐन)\s*,?\s*((?:19|20)\d{2}|0\d{2})(?!\d)\s*(?:को|का|की)?\s*$")


def sibling_law(name, want, before, decided_year=None):
    """The नियमावली of an act ("नेपाल चार्टर्ड एकाउन्टेन्ट्स ऐन, 2053" -> "… नियमावली"), or the act of a नियमावली, when the
    law finder knows a law of that name; its year as written just before the section ("ऐ. नियमावली, 2061 को"),
    else the version in force in the decision year. None when there is no such law (2026-12-12)."""
    from . import lawfind
    from .extract import canon
    base, _ = lawfind.split_year(name)
    base = re.sub(r"\s*\([^)]*\)\s*$", "", base)
    if want == "rules" and base.endswith("ऐन"):
        cand = base[:-2].rstrip() + " नियमावली"
    elif want == "act" and base.endswith("नियमावली"):
        cand = base[:-8].rstrip() + " ऐन"
    else:
        return None
    f = lawfind.load()
    k = canon(cand)
    if k not in f.base:
        return None
    full = f.base[k]
    m = _SIB_YEAR_RX.search(before or "")
    if m:
        y = int(m.group(1))
        return "%s, %d" % (full, y + 2000 if y < 100 else y)
    ys = sorted(f.years.get(k) or [])
    if ys and decided_year:
        ok = [y for y in ys if y <= decided_year]
        if ok:
            return "%s, %d" % (full, ok[-1])
    return "%s, %d" % (full, ys[0]) if len(ys) == 1 else full


def law_spans(lines, acts, provisions, const_spans=None, variants=None, decided_year=None):
    """Act names (teal) and section references (blue), each with its normalised name.
    const_spans (from constitution.line_spans) place every constitution mention, bare "संविधान" included,
    under the constitution it was read as. variants: [(name as extracted, name shown)]: the shown name is a
    tidied one ("नेपाल कानून व्यवसायी परिषद् ऐन, २०५०") that the text may not spell out, so the extracted
    spellings are looked for too (2026-12-12, नि.नं. 10715)."""
    from .constitution import CANON
    by_line = {}
    for ln, s, e, name, basis, _ in const_spans or []:
        by_line.setdefault(ln, []).append((s, e, name))
    rxs = []
    pairs = [(a, a) for a in acts] + [(raw, shown) for raw, shown in variants or [] if shown in acts and raw != shown]
    for raw, a in pairs:
        if const_spans is not None and a in CANON:
            continue
        try:
            rxs.append((a, citecontext.act_regex(raw)))
        except re.error:
            pass
    provset = set(provisions)
    from .seclink import Linker
    starts, pos = [], 0
    for line in lines:
        starts.append(pos)
        pos += len(line) + 1
    try:
        fspans = _finder_spans(lines, starts, acts, decided_year)
    except Exception:
        fspans = {}
    found = []          # (line, start, end, act) for every act name, in text order
    for i, line in enumerate(lines):
        acts_here = []
        for a, rx in rxs:
            for m in rx.finditer(line):
                if m.end() - m.start() >= 6:
                    acts_here.append((m.start(), m.end(), a))
        acts_here.extend(by_line.get(i, []))
        acts_here.extend(fspans.get(i, []))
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
                    const_bare=UNCERTAIN if const_spans is not None else None,
                    sibling=lambda name, want, before: sibling_law(name, want, before, decided_year))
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
            for s, e, n in list_numbers(line, m.end(), num):
                more = dict(sp, start=s, end=e, name="%s — %s %s" % (act, kind, n))
                out.append(more)
    # मुलुकी ऐन by महल and नं. (nkp/mahal.py): lists, "सोही महलको", "चोरीको 1 नं", "अ.बं. 202 नं"
    from . import mahal
    taken = {}
    for x in out:
        if x["kind"] == "sec":
            taken.setdefault(x["line"], []).append((x["start"], x["end"]))
    li = 0
    for s, e, key, name, num, basis in mahal.scan("\n".join(lines)):
        while li + 1 < len(starts) and starts[li + 1] <= s:
            li += 1
        ls, le = s - starts[li], e - starts[li]
        if any(ls < ue and le > us for us, ue in used_by_line.get(li, []) + taken.get(li, [])):
            continue
        if not key:
            out.append({"line": li, "start": ls, "end": le, "kind": "sec", "name": "मुलुकी ऐन — महल %s नं." % num,
                        "unclear": True})
            continue
        sp = {"line": li, "start": ls, "end": le, "kind": "sec", "name": mahal.prov_name(name, num)}
        if basis in ("short", "ref-far"):
            sp["guess"] = "mahal-" + basis
        out.append(sp)
    out.sort(key=lambda x: (x["line"], x["start"]))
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
