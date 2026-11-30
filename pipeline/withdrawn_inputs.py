"""Withdrawn inputs (D-444), the Python side of cli/withdrawn-inputs.ts.

What:   withdrawn_tables() lists the tables validation/d444/input_withdrawals.json withdraws whole (their
        source refused by the access gate, no allowed official channel), when the registration says applied (the
        version 6 rerun) or GLASSBOX_D444_APPLY=1 (a measurement run); otherwise nothing. A withdrawn table is read as
        missing, with the replacement the registration states (labelled assumed).
Why:    nothing refused stays in a version 6 input (coordinator ruling, 2026-11-27).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRATION = ROOT / "validation/d444/input_withdrawals.json"


def applied() -> bool:
    if not REGISTRATION.exists():
        return False
    return bool(json.loads(REGISTRATION.read_text()).get("applied")) or os.environ.get("GLASSBOX_D444_APPLY") == "1"


def withdrawn_tables() -> set[str]:
    if not applied():
        return set()
    return {w["table"] for w in json.loads(REGISTRATION.read_text())["withdrawn"] if "feeds" not in w}
