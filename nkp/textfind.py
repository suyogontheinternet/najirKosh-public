# -*- coding: utf-8 -*-
"""Find typed words in a short text the way the main search does: as typed (also inside a longer word), and in the other
spellings of the same word (लागू / लागु, जवरजस्ती / जबरजस्ती: nkp/spelling.py). Used for the bulletin summaries and for
the pages of a scanned judgement. Only for matching: the text shown stays as printed."""
import re

from . import spelling

_JOIN = re.compile("[\u200b-\u200d]")
_EDGE = r"(?<![\u0900-\u097f])"
LONG = 6        # a word this long (folded) may be followed by anything (करणीको, करणीसमेत); a shorter one only by a case ending
_ENDS = sorted({spelling.fold(e.replace(" ", "")) for e in spelling.ENDINGS if e}, key=len, reverse=True)
ENDS = "(?:%s)?" % "|".join(_ENDS)


def flat(s):
    """Joiners dropped, one kind of digit, single spaces, small letters."""
    from .extract import norm
    return re.sub(r"\s+", " ", _JOIN.sub("", norm(s or ""))).lower().replace("र्इ", "ई")        # "लार्इ", an old way of typing लाई


class Form:
    """One word or phrase to look for."""

    def __init__(self, form):
        self.t = flat(form).strip()
        self.num = None         # a number is looked for as the whole number: 10 is not in 2010 or 105
        if re.search(r"^\d|\d$", self.t):
            self.num = re.compile((r"(?<!\d)" if self.t[0].isdigit() else "") + re.escape(self.t) + (r"(?!\d)" if self.t[-1].isdigit() else ""))
        f = spelling.fold(self.t)
        self.f = f if spelling.is_deva(self.t) and len(f.replace(" ", "")) >= spelling.MIN_LEN else None
        self.joined = self.f.replace(" ", "") if self.f and len(self.f.replace(" ", "")) >= 8 else None
        self.parts = self.f.split() if self.f else []
        if self.f:
            tail = "" if len(self.f.split()[-1]) >= LONG else ENDS + r"(?![\u0900-\u097f])"
            self.rx = re.compile(_EDGE + " ?".join(map(re.escape, self.f.split())) + tail)

    def within(self, text, folded, solid=None):
        """text: flat(). folded: spelling.fold(text). solid: folded without spaces (made here when needed)."""
        if not self.t:
            return False
        if self.t in text and (not self.num or self.num.search(text)):
            return True
        if self.num:
            return False
        if not self.f:
            return False
        if all(w in folded for w in self.parts) and self.rx.search(folded):        # the plain look first: it is much faster
            return True
        return bool(self.joined and self.joined in (folded.replace(" ", "") if solid is None else solid))       # सम्बन्धविच्छेद for सम्बन्ध विच्छेद and the other way round


class Code:
    """Text at one byte a letter instead of two to four, so that tens of thousands of texts can be searched from a file without
    being held in memory. extra: the letters other than plain and Devanagari ones that the texts have, as they were met (the few
    beyond the 31st share one byte). A letter that is in no text becomes byte 0, which no text has."""

    def __init__(self, extra=""):
        self.map = {i: i for i in range(32, 127)}
        self.map.update({0x900 + i: 128 + i for i in range(128)})
        self.extra = ""
        self.learn(extra)

    def learn(self, s):
        """Gives the new letters of a text their byte."""
        for c in sorted(set(map(ord, s)) - self.map.keys(), key=lambda c: s.index(chr(c))):       # in the order met: a list of them read again gives the same bytes
            self.extra += chr(c)
            self.map[c] = len(self.extra) if len(self.extra) < 32 else 127

    def __call__(self, s):
        return bytes([self.map.get(c, 0) for c in map(ord, s)])


class Coded:
    """A Form for texts written with a Code: finds the same."""

    def __init__(self, form, code):
        self.t, self.f = code(form.t), code(form.f) if form.f else None
        self.parts, self.joined = [code(p) for p in form.parts], code(form.joined) if form.joined else None
        self.num = self.rx = None
        t = form.t
        if form.num:
            self.num = re.compile((rb"(?<![0-9])" if t[0].isdigit() else b"") + re.escape(self.t) + (rb"(?![0-9])" if t[-1].isdigit() else b""))
        if form.f:
            tail = b"" if len(form.parts[-1]) >= LONG else b"(?:%s)?" % b"|".join(code(e) for e in _ENDS) + rb"(?![\x80-\xff])"
            self.rx = re.compile(rb"(?<![\x80-\xff])" + b" ?".join(map(re.escape, self.parts)) + tail)

    def within(self, text, folded):
        """As Form.within."""
        if not self.t:
            return False
        if self.t in text and (not self.num or self.num.search(text)):
            return True
        if self.num or not self.f:
            return False
        if all(w in folded for w in self.parts) and self.rx.search(folded):
            return True
        return bool(self.joined and self.joined in folded.replace(b" ", b""))


def make(groups):
    """[[word forms], ...] as Forms. A number after a word belongs to it: "दफा 10" is one thing to find, not every दफा and
    every 10."""
    out = []
    for alts in groups:
        alts = [a for a in (flat(x).strip() for x in alts) if a]
        if alts and out and all(re.fullmatch(r"\d+", a) for a in alts) and not any(re.search(r"\d$", a) for a in out[-1]):
            out[-1] = [w + " " + n for w in out[-1] for n in alts]
        elif alts:
            out.append(alts)
    return [[Form(a) for a in alts] for alts in out]


class Words:
    """A text as its words, to say which of them a form is."""

    def __init__(self, text):
        self.words = (text or "").split()
        self.flat = flat(" ".join(self.words)).strip().split(" ")
        if len(self.flat) != len(self.words):       # tidying joined or split a word: one by one then
            self.flat = [flat(w) for w in self.words]
        self.fold = spelling.fold(" ".join(self.flat)).split(" ")
        if len(self.fold) != len(self.words):
            self.fold = [spelling.fold(w) for w in self.flat]

    def find(self, form):
        """[(first word, last word + 1)]"""
        out, i, n = [], 0, len(self.words)
        k = max(1, len(form.t.split()))
        while i < n:
            for size in dict.fromkeys((k, 1, 2)):
                if i + size > n:
                    continue
                t, f = " ".join(self.flat[i:i + size]), " ".join(self.fold[i:i + size])
                if not form.within(t, f, f.replace(" ", "")):
                    continue
                if size > 1 and form.within(" ".join(self.flat[i + 1:i + size]), " ".join(self.fold[i + 1:i + size]), "".join(self.fold[i + 1:i + size])):
                    continue            # it starts at a later word
                out.append((i, i + size))
                i += size - 1
                break
            i += 1
        return out


def spans(words, groups):
    """Where the search is in a Words: groups = [[Form, ...] ...], every group one part of the search. Places where all parts
    stand next to each other in the order typed, if there are any; otherwise each part wherever it is.
    ([(first, last + 1)], True when they stand together)"""
    got = [sorted({s for f in g for s in words.find(f)}) for g in groups]
    if len(got) > 1 and all(got):
        runs = []
        for a, b in got[0]:
            for g in got[1:]:
                nxt = next((s for s in g if b <= s[0] <= b + 1), None)
                if not nxt:
                    break
                b = nxt[1]
            else:
                runs.append((a, b))
        if runs:
            return runs, True
    return sorted({s for g in got for s in g}), len(got) < 2


def excerpt(paragraphs, groups, size=34):
    """The first place the search appears, for a result list: [[text, 1 if it is a searched word]], or None. The words are the
    text's own, cut at word ends."""
    best = None
    for p in paragraphs:
        w = Words(p)
        sp, together = spans(w, groups)
        if sp:
            parts = sum(any(s in sp for f in g for s in w.find(f)) for g in groups) if len(groups) > 1 and not together else len(groups)
            if best is None or parts > best[0]:
                best = (parts, w, sp)
            if parts == len(groups):
                break
    if best is None:
        return None
    _, w, sp = best
    a = max(0, sp[0][0] - size // 3)
    z = min(len(w.words), a + size)
    out, i = ([["… ", 0]] if a else []), a
    for s, e in sp:
        if s < i or s >= z:
            continue
        if s > i:
            out.append([" ".join(w.words[i:s]) + " ", 0])
        out.append([" ".join(w.words[s:e]), 1])
        out.append([" ", 0])
        i = e
    if i < z:
        out.append([" ".join(w.words[i:z]), 0])
    if z < len(w.words):
        out.append([" …", 0])
    return out
