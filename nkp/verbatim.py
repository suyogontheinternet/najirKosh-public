"""Swap cleaned text for the page's own wording just before it is shown (see nkp/source.py).

Extraction, search and grouping keep working on the cleaned database text. Everything here only changes what is
returned to the screen or an export. Where a value can't be matched to the page it is left as it is and flagged, so
the app can say it is not the page's wording instead of passing it off as a quotation."""
import difflib
import html
import re

from . import brackets, source
from .extract import norm

_ZW = "​‌‍﻿"


def _offsets(original, clean):
    """at[i] = where cleaned character i sits in the original line (len(clean) + 1 entries)."""
    at, j = [], 0
    for ch in clean:
        while j < len(original) and (original[j] in _ZW or (ch != " " and original[j].isspace())):
            j += 1
        at.append(j)
        j += 1
    at.append(min(j, len(original)))
    return at


class Page:
    """One judgement: original and cleaned lines side by side."""

    def __init__(self, src, clean_text):
        self.title = src["title"]
        self.lines = src["lines"]
        self.clean = (clean_text or "").split("\n")
        self.aligned = len(self.lines) == len(self.clean)
        self._text = self._h = self._ft = None
        self._at = {}
        self._moved = {}
        self.written = self.lines           # as the page has them; `lines` is what is shown
        self.fixed = False                  # brackets the page has as the digits 9 and 0, hyphens, slashes and colons put back (nkp/brackets.py)
        if self.aligned and clean_text and brackets.affected(clean_text):
            self._fix_brackets(brackets.shown(clean_text).split("\n"))
            self._repair(brackets.repairs(clean_text))

    def _fix_brackets(self, read):
        lines = []
        for i, (a, b) in enumerate(zip(self.clean, read)):
            line = list(self.lines[i])
            if a != b:
                at = self.offsets(i)
                for k, (x, y) in enumerate(zip(a, b)):
                    if x != y and at[k] < len(line) and line[at[k]] in "90९०(रस्":
                        line[at[k]] = y
            lines.append("".join(line))
        self.lines, self.fixed = lines, lines != self.written      # same lengths: every position stays the same

    def _repair(self, edits):
        """English and marks the page garbled (tools/garbled_english.py). These change lengths, so self._moved[i] says
        where each of the page's own characters of line i is in the shown line."""
        by_line, start, k = {}, 0, 0
        for i, c in enumerate(self.clean):
            while k < len(edits) and edits[k][1] <= start + len(c):
                a, b, new = edits[k]
                by_line.setdefault(i, []).append((a - start, b - start, new))
                k += 1
            start += len(c) + 1
        for i, todo in by_line.items():
            old, at = self.lines[i], _offsets(self.written[i], self.clean[i])
            new, moved, p = "", [], 0
            for a, b, s in todo:
                a, b = at[a], at[b - 1] + 1 if b > a else at[a]
                moved += range(len(new), len(new) + a - p)
                new += old[p:a]
                moved += [len(new)] * (b - a - 1) + [len(new) + max(len(s), 1) - 1] * (b > a)
                new += s
                p = b
            moved += range(len(new), len(new) + len(old) - p + 1)
            self.lines[i], self._moved[i], self.fixed = new + old[p:], moved, True
        self._at = {}                       # _fix_brackets() kept offsets into the unrepaired lines

    def _searchable(self, n=None):
        """Found by the page's own characters (the database has those), given back as shown."""
        t = source.Text("\n".join(self.written[:n]))
        t.original = "\n".join(self.lines[:n])
        if self._moved:
            move, base = [], 0
            for i, l in enumerate(self.written[:n]):
                m = self._moved.get(i)
                move += [base + x for x in m] if m else range(base, base + len(l) + 1)
                base += len(self.lines[i]) + 1
            t._at = [move[x] for x in t._at]
        return t

    @property
    def text(self):
        if self._text is None:
            self._text = self._searchable()
        return self._text

    @property
    def head(self):
        """The opening of the judgement: judges, parties and headnotes (quick to search)."""
        if self._h is None:
            self._h = self._searchable(80)
        return self._h

    # -------- single values
    def exact(self, piece, head=False):
        """The page's wording of a cleaned piece, or None."""
        if not piece:
            return None
        out = self.head.exact(piece)
        if out is not None or head:
            return out
        t = self.text
        out = t.exact(piece)
        if out is None and self.fixed:      # a law name read with its brackets
            if self._ft is None:
                self._ft = source.Text("\n".join(self.lines))
            out = self._ft.exact(piece)
        if out is None and len(piece) > 90:
            # something was left out of the middle (e.g. a bracket of garbled English): take the whole stretch
            a = t.span(piece[:40])
            b = t.span(piece.rstrip("…")[-40:], a[0]) if a else None
            if a and b and 0 < b[1] - a[0] <= len(piece) * 1.4 + 80:
                out = t.original[a[0]:b[1]] + ("…" if piece.endswith("…") else "")
        return out

    def block(self, piece):
        """Like exact(), and for a passage joined from lines that aren't next to each other, line by line.
        Returns (text, matched)."""
        out = self.exact(piece)
        if out is not None:
            return out, True
        if out is None and self.fixed:      # garbled case numbers stuck to the front of a headnote: "071(ऋच्(0046 मनसाय…"
            bare = brackets.GARBLED_NUMBERS.sub("", piece or "")
            if bare != piece:
                return self.block(bare)
        parts = [p for p in re.split(r"(?<=[।\n])\s*", piece or "") if p.strip()]
        got = [self.exact(p.strip()) for p in parts]
        if parts and all(g is not None for g in got):
            return " ".join(got), True
        return piece, False

    def title_parts(self):
        """(decision number text, subject) as the page's heading writes them."""
        m = re.match(r"\s*(निर्णय\s*नं\s*[.:#]*\s*#?\s*\S+?)\s*[-–]\s*(.*)", self.title)
        return (m.group(1), m.group(2).strip()) if m else ("", self.title)

    def judge(self, name):
        got = self.exact(name, head=True)
        if got:
            return got
        # this page spells the name differently from the standard form: find its own line
        best, score = None, 0.74
        want = re.sub(r"\s", "", norm(name))
        for i, l in enumerate(self.clean[:14]):
            if "श्री" in l and i < len(self.lines):
                cand = l.split("श्री", 1)[1].strip(" ।,")
                r = difflib.SequenceMatcher(None, want, re.sub(r"\s|^डा\.?", "", cand)).ratio()
                if r > score:
                    best, score = cand, r
        return self.exact(best, head=True) if best else None

    def act(self, name):
        from . import treaty
        if name in treaty.BY_NAME:      # known by many names: the first one this page uses, a legible one if there is any
            text = "\n".join(self.clean)
            ways = [text[s:e] for s, e, t in treaty.find(text) if t.name == name]
            w = next((x for x in ways if not treaty._GARBLED.search(x)), ways[0] if ways else None)
            return w and (self.exact(w) or w)
        got = self.exact(name)
        if got:
            return got
        from .citecontext import act_regex
        m = act_regex(norm(name)).search("\n".join(self.clean))
        return self.exact(m.group(0).strip(" ,")) if m else None

    # -------- positions inside a line
    def offsets(self, i):
        if i not in self._at:
            at, m = _offsets(self.written[i], self.clean[i]), self._moved.get(i)
            self._at[i] = [m[min(x, len(m) - 1)] for x in at] if m else at
        return self._at[i]

    def pos(self, i, c):
        at = self.offsets(i)
        return at[max(0, min(c, len(at) - 1))]

    def end(self, i, c):
        """End offset: just after the last cleaned character before c."""
        return self.pos(i, c - 1) + 1 if c > 0 else 0

    def spans(self, i, spans):
        """Move [start, end, ...] spans (tuples, lists or dicts with s/e) from the cleaned line to the original."""
        out = []
        for s in spans:
            if isinstance(s, dict):
                d = dict(s)
                for a, b in (("s", "e"), ("start", "end")):
                    if a in d and b in d:
                        d[a], d[b] = self.pos(i, d[a]), self.end(i, d[b])
                out.append(d)
            else:
                out.append([self.pos(i, s[0]), self.end(i, s[1])] + list(s[2:]))
        return out

    def marked(self, i, a, b, marks):
        """HTML of the original text for cleaned range [a, b) of line i with [(start, end, css class)] marked."""
        line, out, at = self.lines[i], [], self.pos(i, a)
        stop = self.end(i, b)
        for s, e, cls in marks:
            s, e = self.pos(i, s), self.end(i, e)
            if s < at or e > stop:
                continue
            out.append(html.escape(line[at:s]))
            out.append('<mark class="%s">%s</mark>' % (cls, html.escape(line[s:e])))
            at = e
        out.append(html.escape(line[at:stop]))
        return "".join(out)


def page(cid, clean_text):
    src = source.get(cid)
    return Page(src, clean_text) if src else None


# ---------------------------------------------------------------- one label per name, for lists that span cases
def common_wording(users, kind, sample=12):
    """{standard name: the wording nkp.gov.np uses most often for it}, over a sample of the judgements carrying
    it. users: {standard name: [case ids]}. Names never found as written are left out.
    page_of(cid) comes from pages()."""
    from collections import Counter
    want = {}
    for name, ids in users.items():
        for cid in ids[:sample]:
            want.setdefault(cid, []).append(name)
    got = {}
    for cid, pg in pages(list(want)):
        for name in want[cid]:
            w = pg.judge(name) if kind == "judge" else pg.act(name) if kind == "act" else pg.exact(name)
            if w:
                got.setdefault(name, Counter())[w.strip(" ,।.")] += 1
    return {n: c.most_common(1)[0][0] for n, c in got.items()}


def pages(ids):
    """Yields (case id, Page) a few hundred at a time, so the whole database never sits in memory."""
    from . import db
    for k in range(0, len(ids), 400):
        part = ids[k:k + 400]
        src = source.get_many(part)
        con = db.connect()
        clean = {r[0]: r[1] for r in con.execute("SELECT id, full_text FROM cases WHERE id IN (%s)" % ",".join("?" * len(part)), part)}
        con.close()
        for cid in part:
            if cid in src:
                yield cid, Page(src[cid], clean.get(cid))
