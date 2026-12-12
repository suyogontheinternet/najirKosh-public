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
    name, _, year = act.partition(", ")
    name = re.sub(r"\s*\([^)]*\)\s*", " ", name).strip() if len(name) > 25 else name.strip()
    parts = []
    for word in name.split():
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
    rx = r"%s\s*-?\s*%s(?![0-9])" % (kind, re.escape(base))
    if sub:
        rx += r"\s*\(\s*%s\s*\)" % re.escape(sub.rstrip(")"))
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
    from . import constitution as _const
    if act in _const.CANON:      # constitutions: use the resolved mentions (bare "संविधान" included)
        return _const_mentions(case, lines, labels, act, kind, num)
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
        chap = act_regex(mahal.group(1)).pattern
        n = re.escape(mahal.group(2))
        rx = re.compile(r"(?:%s|ऐ\.?|सोही|उक्त)\s*(?:को\s*)?(?:महलको|महल)\s*%s(?![0-9])\s*(?:नं|नम्बर)" % (chap, n))
        spans_by_line = [[(m.start(), m.end(), "sec") for m in rx.finditer(l)] for l in lines]
        return _collect(lines, labels, spans_by_line, "sec")

    spans_all = []
    last_act_is_target = False
    for i, line in enumerate(lines):
        spans = []
        if sec_rx:
            for m in sec_rx.finditer(line):
                before = line[max(0, m.start() - 160):m.start()]
                am = list(act_rx.finditer(before))
                others = [mm.end() for rx in other_acts for mm in rx.finditer(before)]
                if am and (not others or am[-1].end() >= max(others)):
                    spans.append((m.start(), m.end(), "sec"))
                    spans.append((max(0, m.start() - 160) + am[-1].start(), max(0, m.start() - 160) + am[-1].end(), "act"))
                elif REFER_BACK.search(before) and last_act_is_target and not others:
                    spans.append((m.start(), m.end(), "sec"))
                elif not am and not others and last_act_is_target and re.search(r"(?:ऐनको|संहिताको)\s*$", before[-20:]):
                    spans.append((m.start(), m.end(), "sec"))
        else:
            spans = [(m.start(), m.end(), "act") for m in act_rx.finditer(line)]
        # remember which act was named last, for "उक्त ऐनको दफा …" further on
        for m in act_rx.finditer(line):
            pos = m.end()
            if not any(mm.start() > pos for rx in other_acts for mm in rx.finditer(line)):
                last_act_is_target = True
        if any(rx.search(line) for rx in other_acts):
            last_tgt = max((m.end() for m in act_rx.finditer(line)), default=-1)
            last_oth = max((mm.end() for rx in other_acts for mm in rx.finditer(line)), default=-1)
            last_act_is_target = last_tgt > last_oth
        spans_all.append(spans)
    return _collect(lines, labels, spans_all, "sec" if sec_rx else "act")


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
    from . import textmarks, ratio
    lines = (case.get("full_text") or "").split(chr(10))
    labels = _regions(lines, case.get("principles"))
    ratio.all_ratios()      # loads the corpus phrase frequencies used by ratio.shares
    heads = [ratio._bigrams(p.get("text") or "") for p in (cited_principles or [])]
    out = []
    for sp in textmarks.citation_spans(lines):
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
