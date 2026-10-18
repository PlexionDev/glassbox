"""What may never be stored as statute text (LAW-MOTOR-BUILD.md §2 'official legislative text only'; D-198).

What:   clean(text)    the section text with editorial notes and site text removed: cut at the first navigation or
                       annotation line (cut_line) or editorial marker anywhere (cut_marker); page headers and footers
                       dropped line by line (drop_line);
        drop(lines)    the lines without page headers and footers;
        forbidden(t)   the first forbidden marker still present, or None.
        Every adapter applies clean() to every statute section it stores (jurisdictions.py, pa.py, nh.py) and fails on
        forbidden(); the law package's health check applies the same forbid list (pipeline/law/text_guard.json).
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
DROP_LINE = re.compile(GUARD["drop_line"])
FORBID = re.compile(GUARD["forbid"], re.I | re.M)


def drop(lines: list[str]) -> list[str]:
    return [l for l in lines if not DROP_LINE.search(l.strip())]


def clean(text: str) -> str:
    lines = drop(text.split("\n"))
    k = next((i for i, l in enumerate(lines) if i > 0 and CUT_LINE.search(l)), None)
    if k is not None:
        lines = lines[:k]
    t = "\n".join(lines)
    m = CUT_MARKER.search(t)
    if m and m.start() > 0:
        t = t[:m.start()]
    return t.rstrip()


def forbidden(text: str) -> str | None:
    m = FORBID.search(text)
    return m.group(0) if m else None
