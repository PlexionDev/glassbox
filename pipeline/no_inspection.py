"""No-inspection rule (D-157, Paul 2026-10-18): one list with cli/no-inspection.ts, read from validation/no_inspection.json.

Until the fresh cases are scored, production outputs (county outputs and state totals) for the listed states are never
shown: tools report only hashes or pass/fail for them. Hashes are salted with the state and field and cut to 16 hex
digits; they are not encryption (a small integer can be recovered by trying candidates), and doing that is inspection.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULE_FILE = ROOT / "validation/no_inspection.json"
MASK_PREFIX = "masked:"
MASKED_PROBLEM = "fails (details masked: no-inspection rule, D-157)"


def rule(path: Path = RULE_FILE) -> dict:
    return json.loads(path.read_text())


def masked_fips(path: Path = RULE_FILE) -> frozenset[str]:
    return frozenset(s["fips"] for s in rule(path)["states"])


def is_masked(fips: str, path: Path = RULE_FILE) -> bool:
    """True when `fips` (a state FIPS, or a county / place id that starts with one) is a masked state."""
    return any(str(fips).startswith(f) for f in masked_fips(path))


def mask_value(state: str, key: str, value) -> str:
    """Salted, shortened SHA-256 of one value (same scheme as cli/no-inspection.ts maskValue; compare hashes within one tool)."""
    if isinstance(value, str) and value.startswith(MASK_PREFIX):
        return value
    blob = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return MASK_PREFIX + hashlib.sha256(f"{state}|{key}|{blob}".encode()).hexdigest()[:16]


def mask_problems(state: str, problems: list[str]) -> list[str]:
    """Health-check problems as shown: unchanged for other states; one pass/fail line for masked states."""
    if not is_masked(state):
        return problems
    return [MASKED_PROBLEM] if problems else []
