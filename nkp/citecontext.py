"""Find where and how a judgement cites an act or a section (computed on request from the stored text).

Kept separate from extract.py on purpose: it reads the `cases` table but never changes it.
"""
import html
import re

SECTION_KINDS = ("दफा", "धारा", "नियम", "अनुसूची")
# characters that vary between spellings of the same word
VARIANTS = {
    "ब": "[बव]", "व": "[बव]", "ि": "[िी]", "ी": "[िी]", "ु": "[ुू]", "ू": "[ुू]",
    "श": "[शषस]", "ष": "[शषस]", "स": "[शषस]", "ँ": "[ँं]?", "ं": "(?:ं|ँ|ङ्|ञ्|न्|म्|ण्)",
    "ः": r"[ः:]\s?", ":": r"[ः:]\s?",   # the visarga is often typed as a colon: "अन्त:शुल्क" = "अन्तःशुल्क"
}
REFER_BACK = re.compile(r"(?:उक्त|ऐ\.|ऐ|सोही|सो|यही|उल्लिखित)\s*(?:ऐनको|संहिताको|नियमावलीको|संविधानको)\s*$")


def _char_rx(ch):
    if ch in VARIANTS:
        return VARIANTS[ch]
    if ch == "्":
        return "्?"
    if ch in "()":
        return r"\(?" if ch == "(" else r"\)?"
    return re.escape(ch)


def act_regex(act):
    """Loose pattern for an act name: spelling variants, optional brackets, optional year."""
    name, year = act, ""        # the year is after the last comma: "पेटेन्ट, डिजायन र ट्रेडमार्क ऐन, 2022" isn't a law
    ym = re.match(r"(.*),\s*(\d{4})$", act)     # called "पेटेन्ट" (2026-12-18)
    if ym:
        name, year = ym.groups()
    name = re.sub(r"\s*\([^)]*\)\s*", " ", name).strip() if len(name) > 25 else name.strip()
    parts = []
    for word in re.sub(r"\s*,\s*", " ", name).split():
        if word.endswith("नियमावली"):     # also written "…सम्बन्धी नियम, 2050" (only with its year)
            parts.append("".join(_char_rx(c) for c in word[:-4]) + r"(?:ा[वब]ल[ीि]|(?=\s*,?\s*\d{4}))")
            continue
        parts.append("".join(_char_rx(c) for c in word))
    sep = r"[\s,]*(?:\([^)]{0,40}\)\s*)?"
    if name.split()[:2] == ["त्रिभुवन", "विश्वविद्यालय"]:     # "त्रि.वि. ऐन", "त्रि.वि. सङ्गठन … नियम" (नि.नं. 10715)
        parts = [r"(?:%s%s%s|त्रि\s*[.।]\s*वि\s*[.।]?)" % (parts[0], sep, parts[1])] + parts[2:]
    body = sep.join(parts)
    if year and year.isdigit():
        body += r"(?:\s*,?\s*%s)?" % year
    return re.compile(body)


def sections_regex(kind, num):
    base, _, sub = num.partition("(")
    # the number may stand in brackets ("दफा (3क)"); नियम 10 is not नियम 10.1 (2026-12-17)
    rx = r"(?<!उप)(?<!उप )%s\s*-?\s*(?:\(\s*%s\s*\)|%s(?![0-9]%s))" % (
        kind, re.escape(base), re.escape(base), r"|\.\d{1,2}(?!\d)" if kind == "नियम" else "")
    if sub:
        x = re.escape(sub.rstrip(")"))         # "(3)", or "को उपनियम (3)" / "को उपदफा 3"
        rx += r"(?:\.?\s*\(\s*%s\s*\)|\s*(?:को|का)\s*उप\s*(?:दफा|धारा|नियम)\s*\(?\s*%s(?![0-9])(?:\s*\))?)" % (x, x)
    return re.compile(rx)


def _regions(lines, principles):
    """Label every line: headnote / related laws / judgement text (with its paragraph number)."""
    head_texts = [p["text"] for p in principles or []]
    labels = []
    in_rel = False
    para = None
    para_rx = re.compile(r"^(\d{1,3})\s*[.)]\s+")
    for i, l in enumerate(lines):
        if l.startswith("सम्बद्ध कानून"):
            in_rel = True
            labels.append(("related", None))
            continue
        if in_rel and (re.match(r"^(सुरू|सुरु|पुनरावेदन|फैसला|आदेश|तथ्य|न्या\.|मा\.|प्र\.न्या)", l) or "तहमा" in l):
            in_rel = False
        if in_rel:
            labels.append(("related", None))
            continue
        if any(l and l in t for t in head_texts):
            prak = next((p.get("paras") for p in principles if l in p["text"]), None)
            labels.append(("headnote", prak))
            continue
        m = para_rx.match(l)
        if m:
            para = m.group(1)
        labels.append(("text", para))
    return labels


def _context(line, start, end, width=170):
    """The sentence(s) around a match, trimmed to a readable length."""
    a = max(0, line.rfind("।", 0, max(0, start - 1)) + 1)
    b = line.find("।", end)
    b = len(line) if b < 0 else b + 1
    if start - a > width:
        a = line.find(" ", start - width) + 1
    if b - end > width:
        b = line.rfind(" ", 0, end + width)
    return a, b


def _finder_lines(case, lines, act):
    """Per line: where the law finder reads `act`, and where it reads another law on the judgement's list. It knows
    the laws written short ("नि.से.नि.को नियम 7.1"), which act_regex can't find (2026-12-17)."""
    from . import lawfind
    from .extract import canon

    def key(name):
        b, y = lawfind.split_year(name)
        return canon(b), y
    want, listed = key(act), {key(a) for a in case.get("acts") or []}
    dy = re.match(r"(\d{4})", str(case.get("decision_date_bs") or ""))
    here, others = [[] for _ in lines], [[] for _ in lines]
    starts = [0]
    for l in lines:
        starts.append(starts[-1] + len(l) + 1)
    i = 0
    for s, e, name in lawfind.load().scan("\n".join(lines), int(dy.group(1)) if dy else case.get("nkp_year")).items:
        while starts[i + 1] <= s:
            i += 1
        k = key(name)
        sp = (s - starts[i], min(e - starts[i], len(lines[i])))
        if k[0] == want[0] and (k[1] == want[1] or want[1] is None or k[1] is None):
            here[i].append(sp)
        elif k in listed:
            others[i].append(sp)
    return here, others


def mentions(case, act=None, section=None):
    """Passages in a case's text that cite `act` (an act name) or `section` ("act — दफा 219")."""
    text = case.get("full_text") or ""
    lines = text.split("\n")
    labels = _regions(lines, case.get("principles"))
    if section:
        act, _, sec = section.partition(" — ")
        kind, _, num = sec.partition(" ")
    else:
        kind = num = None
        sec = ""
    if kind in SECTION_KINDS and num:       # a section: the places the judgement viewer links to it
        found = _viewer_mentions(case, lines, labels, act, section)
        if found:
            return found
    from . import constitution as _const
    if act in _const.CANON:      # constitutions: use the resolved mentions (bare "संविधान" included)
        return _const_mentions(case, lines, labels, act, kind, num)
    from . import treaty
    if act in treaty.BY_NAME:    # a treaty, under any of its names: the places the judgement viewer links to it
        return _viewer_mentions(case, lines, labels, act, None)
    act_rx = act_regex(act)
    # extracted act names sometimes carry a stray leading word ("उपर मानव …"); fall back to shorter forms
    words = act.split()
    for k in range(1, min(3, len(words) - 1)):
        if act_rx.search(text):
            break
        act_rx = act_regex(" ".join(words[k:]))
    other_acts = [act_regex(a) for a in case.get("acts", []) if a != act]
    sec_rx = sections_regex(kind, num) if kind in SECTION_KINDS and num else None
    mahal = re.match(r"(.+?)को महल (\S+?) नं\.?$", sec or "") if section else None
    if mahal:  # Muluki Ain chapter rule, e.g. "जबरजस्ती करणीको महलको 1 नं."
        # found by the finder that made the list (nkp/mahal.py), so every way of writing it counts: "अ.वं. 184क."
        from .mahal import spans_of
        spans_by_line, starts = [[] for _ in lines], [0]
        for l in lines:
            starts.append(starts[-1] + len(l) + 1)
        i = 0
        for s, e in spans_of(text, mahal.group(1), mahal.group(2)):
            while starts[i + 1] <= s:
                i += 1
            spans_by_line[i].append((s - starts[i], min(e - starts[i], len(lines[i])), "sec"))
        return _collect(lines, labels, spans_by_line, "sec")

    spans_all = []
    last_act_is_target = False
    f_here, f_others = _finder_lines(case, lines, act)
    for i, line in enumerate(lines):
        spans = []
        acts_at = [m.span() for m in act_rx.finditer(line)]
        acts_at += [x for x in f_here[i] if not any(x[0] < e and x[1] > s for s, e in acts_at)]
        acts_at.sort()
        others_at = [mm.span() for rx in other_acts for mm in rx.finditer(line)]
        others_at += [x for x in f_others[i] if not any(x[0] < e and x[1] > s for s, e in acts_at + others_at)]
        if sec_rx:
            for m in sec_rx.finditer(line):
                before = line[max(0, m.start() - 160):m.start()]
                am = [x for x in acts_at if x[0] >= m.start() - 160 and x[1] <= m.start()]
                others = [e for s, e in others_at if s >= m.start() - 160 and e <= m.start()]
                if am and (not others or am[-1][1] >= max(others)):
                    spans.append((m.start(), m.end(), "sec"))
                    spans.append((am[-1][0], am[-1][1], "act"))
                elif REFER_BACK.search(before) and last_act_is_target and not others:
                    spans.append((m.start(), m.end(), "sec"))
                elif not am and not others and last_act_is_target and re.search(r"(?:ऐनको|संहिताको)\s*$", before[-20:]):
                    spans.append((m.start(), m.end(), "sec"))
        else:
            spans = [(s, e, "act") for s, e in acts_at]
        # remember which act was named last, for "उक्त ऐनको दफा …" further on
        if acts_at or others_at:
            last_act_is_target = max((e for _, e in acts_at), default=-1) > max((e for _, e in others_at), default=-1)
        spans_all.append(spans)
    return _collect(lines, labels, spans_all, "sec" if sec_rx else "act")


def _viewer_mentions(case, lines, labels, act, section):
    """Passages that cite a treaty, or a section of any law, as the judgement viewer reads them (nkp/textmarks.py), so a
    section listed for a case always has its passage (2026-12-18)."""
    from . import constitution, textmarks
    dy = re.match(r"(\d{4})", str(case.get("decision_date_bs") or ""))
    marks = (case.get("marks") or {}).get("laws") or textmarks.law_spans(
        lines, case.get("acts") or [], [], constitution.line_spans(case), None, int(dy.group(1)) if dy else case.get("nkp_year"))
    acts = [x for x in marks if x["kind"] == "act" and x["name"] == act]
    secs = [x for x in marks if x["kind"] == "sec" and not x.get("unclear") and x["name"].startswith(act + " — ")]
    main = [x for x in secs if x["name"] == section or x["name"].startswith(section + "(")] if section else acts
    spans_all = [[] for _ in lines]
    for x in main:
        spans_all[x["line"]].append((x["start"], x["end"], "sec" if section else "act"))
        near = [a for a in acts if section and a["line"] == x["line"] and a["end"] <= x["start"]]
        if near and (near[-1]["start"], near[-1]["end"], "act") not in spans_all[x["line"]]:
            spans_all[x["line"]].append((near[-1]["start"], near[-1]["end"], "act"))
    return _collect(lines, labels, spans_all, "sec" if section else "act")


def _const_mentions(case, lines, labels, act, kind, num):
    """Passages that cite one constitution (or one of its articles), using constitution.scan's reading of
    every "संविधान" mention, so a bare "संविधानको धारा 12" counts for the constitution it was read as."""
    from . import constitution as _const
    sec_rx = sections_regex(kind, num) if kind in SECTION_KINDS and num else None
    by_line = {}
    for ln, s, e, name, basis, x in _const.line_spans(case):
        if ln < len(lines):
            by_line.setdefault(ln, []).append((s, e, name))
    spans_all = []
    for i, line in enumerate(lines):
        spans = []
        cs = sorted(by_line.get(i, []))
        if sec_rx:
            for m in sec_rx.finditer(line):
                before = [c for c in cs if c[1] <= m.start() and m.start() - c[1] < 160]
                if before and before[-1][2] == act:
                    spans.append((m.start(), m.end(), "sec"))
                    spans.append((before[-1][0], before[-1][1], "act"))
        else:
            spans = [(s, e, "act") for s, e, name in cs if name == act]
        spans_all.append(spans)
    return _collect(lines, labels, spans_all, "sec" if sec_rx else "act")


def _collect(lines, labels, spans_by_line, main_kind):
    out = []
    for i, spans in enumerate(spans_by_line):
        line = lines[i]
        if not spans:
            continue
        where, para = labels[i]
        main = [s for s in spans if s[2] == main_kind]
        done_upto = -1
        for s, e, _ in sorted(main):
            if s < done_upto:
                continue
            a, b = _context(line, s, e)
            done_upto = b
            snippet, pos, used = [], a, []
            for hs, he, kind_ in sorted(x for x in spans if a <= x[0] < b):
                if hs < pos:
                    continue
                snippet.append(html.escape(line[pos:hs]))
                snippet.append('<mark class="%s">%s</mark>' % (kind_, html.escape(line[hs:he])))
                used.append((hs, he, kind_))
                pos = he
            snippet.append(html.escape(line[pos:b]))
            out.append({
                "where": where,
                "para": para,
                "line": i,
                "a": a, "b": b, "marks": used,
                "html": ("…" if a > 0 else "") + "".join(snippet).strip() + ("…" if b < len(line) else ""),
            })
    order = {"headnote": 0, "related": 1, "text": 2}
    out.sort(key=lambda m: (order[m["where"]], m["line"]))
    return out


def _cite_window(line, s, e, before=260, after=200):
    """The sentence that cites (and the one before it when the citing sentence is short). Danda marks inside
    the citation itself (ने।का।प। नि।नं।) don't end a sentence."""
    flat = line[:s] + line[s:e].replace("।", ".") + line[e:]
    a = flat.rfind("।", 0, s) + 1
    if s - a < 140:
        a = flat.rfind("।", 0, max(0, a - 1)) + 1
    b = flat.find("।", e)
    b = len(flat) if b < 0 else b + 1
    if s - a > before:
        a = flat.find(" ", s - before) + 1
    if b - e > after:
        b = flat.rfind(" ", 0, e + after)
    return a, b


def citing(case, dn, cited_principles=None):
    """Passages in a case's text that cite decision number `dn`, with their paragraph; and whether the passage
    repeats the cited judgement's headnote (i.e. quotes it)."""
    from . import namecites, textmarks, ratio
    lines = (case.get("full_text") or "").split(chr(10))
    labels = _regions(lines, case.get("principles"))
    ratio.all_ratios()      # loads the corpus phrase frequencies used by ratio.shares
    heads = [ratio._bigrams(p.get("text") or "") for p in (cited_principles or [])]
    out = []
    named = namecites.marks(case["id"], lines) if case.get("id") else []
    for sp in textmarks.citation_spans(lines) + named:
        if sp["dn"] != dn:
            continue
        line, s, e = lines[sp["line"]], sp["start"], sp["end"]
        a, b = _cite_window(line, s, e)
        where, para = labels[sp["line"]]
        snippet = ("…" if a > 0 else "") + html.escape(line[a:s]) + '<mark class="cite">%s</mark>' % html.escape(line[s:e]) + html.escape(line[e:b]) + ("…" if b < len(line) else "")
        win = " ".join(lines[max(0, sp["line"] - 1):sp["line"] + 2]) if len(line) < 400 else line[max(0, s - 1200):e + 1200]
        wb = ratio._bigrams(win)
        out.append({"where": where, "para": para, "line": sp["line"], "html": snippet.strip(),
                    "a": a, "b": b, "marks": [(s, e, "cite")],
                    "quoted": any(h and ratio.shares(h, wb, 0.18, 3) for h in heads)})
    order = {"text": 0, "headnote": 1, "related": 2}       # the court's own reasoning first
    out.sort(key=lambda m: (order.get(m["where"], 3), m["line"]))
    return out
