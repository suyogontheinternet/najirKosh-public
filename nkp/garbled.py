# -*- coding: utf-8 -*-
"""English that nkp.gov.np shows as meaningless Devanagari ("त्जभ क्तबतभ" for "The State"), in judgements whose brackets are
sound (2026-12-20; the ones with broken brackets are nkp/brackets.py's). The text stays as the page has it. What it
probably says is kept beside it in nkp/english_readings.json, made by tools/read_garbled_english.py, for the reader's tap
and for the search text."""
import functools
import json
import os

from .brackets import key

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "english_readings.json")


@functools.lru_cache(maxsize=1)
def readings():
    """{key(text): {"no": decision number, "runs": [[start, end, English, [its doubtful words]]]}}, positions in full_text"""
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


def runs(text):
    """The garbled runs of a judgement; none when its text has changed since they were read."""
    return (readings().get(key(text)) or {}).get("runs") or [] if text else []


def english(text):
    """The English alone, for the search text."""
    return " ".join(r[2] for r in runs(text))


def marks(text):
    """The same runs as marks on the lines: [{line, start, end, en, doubt, run}]; run: its number, kept when around() splits it."""
    out, todo, start = [], runs(text), 0
    if not todo:
        return out
    k = 0
    for i, line in enumerate(text.split("\n")):
        while k < len(todo) and todo[k][0] <= start + len(line):
            a, b, en, doubt = todo[k]
            out.append({"line": i, "start": a - start, "end": b - start, "en": en, "doubt": doubt, "run": k})
            k += 1
        start += len(line) + 1
    return out


def around(marks_, others):
    """The garbled marks with the stretches that a cited case or a law already marks left out, so each stays clickable."""
    by = {}
    for x in others:
        by.setdefault(x["line"], []).append((x["start"], x["end"]))
    out = []
    for m in marks_:
        at = m["start"]
        for s, e in sorted(by.get(m["line"], [])):
            if e <= at or s >= m["end"]:
                continue
            if s > at:
                out.append(dict(m, start=at, end=s))
            at = max(at, e)
        if at < m["end"]:
            out.append(dict(m, start=at))
    return out
