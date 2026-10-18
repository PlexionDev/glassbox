"""What may never be stored as statute text (LAW-MOTOR-BUILD.md §2 'official legislative text only'; D-198).

What:   clean(text)    the section text with editorial notes and site text removed. Page headers and footers are dropped
                       line by line (drop_line); the section ends at a navigation or annotation line (cut_line); an
                       editorial note (cut_marker, anywhere in a line) is excised from the marker up to the next line that
                       resumes the statute (resume_line: a subsection or paragraph label such as '(c)', '1-B.' or
                       '62.23(2)'), or to the end, so a note in the middle of a section does not take the text after it.
                       A section that loses more than half its text (and over MAX_LOSS characters) fails: its format
                       needs its own pattern.
        drop(lines)    the lines without page headers and footers;
        forbidden(t)   the first forbidden marker still present (every cut_marker, plus forbid_extra), or None.
        Every adapter applies clean() to every statute section it stores (jurisdictions.py, pa.py, nh.py, states.py)
        and fails on forbidden(); the law package's health check applies the same forbid list.
Why:    Compiler's, reviser's and code editor's notes, cross references, case annotations and site chrome are not the
        official text of the statute and must not be stored or labelled as official_text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

GUARD = json.loads((Path(__file__).resolve().parent / "text_guard.json").read_text())
CUT_LINE = re.compile(GUARD["cut_line"])
CUT_MARKER = re.compile(GUARD["cut_marker"])
RESUME = re.compile(GUARD["resume_line"])
DROP_LINE = re.compile(GUARD["drop_line"])
FORBID_SOURCE = GUARD["cut_marker"] + "|" + GUARD["forbid_extra"]
FORBID = re.compile(FORBID_SOURCE, re.I | re.M)
MAX_LOSS = 3000


class TextLoss(ValueError):
    pass


def drop(lines: list[str]) -> list[str]:
    return [l for l in lines if not DROP_LINE.search(l.strip())]


def clean(text: str, where: str = "") -> str:
    lines = drop(text.split("\n"))
    k = next((i for i, l in enumerate(lines) if i > 0 and CUT_LINE.search(l)), None)
    if k is not None:
        lines = lines[:k]
    out: list[str] = []
    in_note = False
    for i, line in enumerate(lines):
        if in_note:
            if not RESUME.search(line):
                continue
            in_note = False
        m = CUT_MARKER.search(line)
        if m and (i > 0 or m.start() > 0):
            if line[:m.start()].strip():
                out.append(line[:m.start()].rstrip())
            in_note = True
            continue
        out.append(line)
    t = "\n".join(out).rstrip()
    lost = len(text) - len(t)
    if lost > MAX_LOSS and lost > len(text) / 2:
        raise TextLoss(f"{where}: cleaning would remove {lost:,} of {len(text):,} characters; give this format its own pattern")
    return t


def forbidden(text: str) -> str | None:
    m = FORBID.search(text)
    return m.group(0) if m else None
