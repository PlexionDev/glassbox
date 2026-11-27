"""Plain record names for the submission documents (D-438): no decision, experiment or Rules Gate code in their text.

What:   plain_refs(text) writes each decision code (D-123), experiment code (E-123) or Rules Gate rule (R14) in a string
        as the plain name of the record it points to: decision record "name", experiment record "name", test record
        "name", or the rule's own name ("the Rules Gate's number check"). The names are the ones the screen shows,
        read from app/lib/plain.ts RECORD_NAMES, so the documents and the sources views name a record the same way.
Why:    Disclosures and Data Provenance are submission documents; a reader meets plain words, and each document says
        once which file holds each kind of record (decisions: docs/DECISIONS.md; experiments and tests:
        docs/EXPERIMENTS.md; rules: RULES-GATE.md), so every reference stays traceable.
Inputs: app/lib/plain.ts (RECORD_NAMES). Outputs: strings; no network.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAIN_TS = ROOT / "app/lib/plain.ts"
CODE = re.compile(r"\b(?:[DE]-\d{2,3}[a-z]?|R\d{1,2})\b")
ENTRY = re.compile(r'^\s+"?([DE]-\d{2,3}[a-z]?|R\d{1,2})"?:\s*(?:([de]|t)\("([^"]+)"(?:,\s*DEC)?\)|\{ kind: "rule", name: "([^"]+)")', re.M)
KIND = {"d": "decision record", "e": "experiment record", "t": "test record"}


@lru_cache(maxsize=1)
def names() -> dict[str, str]:
    """Code -> the words the documents write for it."""
    text = PLAIN_TS.read_text()
    body = text[text.index("export const RECORD_NAMES"):]
    body = body[: body.index("\n};")]
    out: dict[str, str] = {}
    for m in ENTRY.finditer(body):
        code, fn, name, rule = m.groups()
        out[code] = rule if rule else f'{KIND[fn]} "{name}"'
    return out


def plain_refs(text: str) -> str:
    """Every code in `text` as its record's plain name; a code without a name stops the caller (add it to RECORD_NAMES)."""
    def one(m: re.Match) -> str:
        n = names().get(m[0])
        if n is None:
            raise SystemExit(f"{m[0]}: no plain record name in app/lib/plain.ts RECORD_NAMES (add one)")
        return n
    return CODE.sub(one, text)
