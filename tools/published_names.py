"""The names of the published run files, from the configuration, never from a folder listing (D-536 follow-up).

What:   Working states are app/bundles.config.json's states minus its held_back list (Montana, kept back as a sealed test).
        A published run file is named <state>.json for each working state, plus the published bill and lever runs below.
        `held_back(name)` says whether a file name belongs to a held-back state, so code that must still enumerate a
        folder can skip such a file before opening it.
Why:    Code that globbed docs/generated/runs/ or validation/repro/quantiles/ opened a held-back state's files, which are
        sealed. Reading by name from the configuration keeps them unread.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "app" / "bundles.config.json"
# The published Pennsylvania bill and lever runs with their own extract and quantile file (make briefs-runs).
BILL_RUNS = ("pa_hb2185", "pa_hb2186", "pa_levers", "pa_sb1346")


def _config(root: Path = ROOT) -> dict:
    return json.loads((root / "app" / "bundles.config.json").read_text())


def held_back_abbrs(root: Path = ROOT) -> set[str]:
    return {s["abbr"].lower() for s in _config(root).get("held_back", [])}


def working_states(root: Path = ROOT) -> list[str]:
    """Lower-case codes of the working states, in the configuration's order."""
    held = held_back_abbrs(root)
    return [s["abbr"].lower() for s in _config(root)["states"] if s["abbr"].lower() not in held]


def published_run_stems(root: Path = ROOT) -> list[str]:
    """File stems of the published run extracts that carry a full run (state runs and the bill runs)."""
    return working_states(root) + list(BILL_RUNS)


def held_back(name: str, root: Path = ROOT) -> bool:
    """True when a file name (or stem) is a held-back state's: '<abbr>' or '<abbr>_...'."""
    stem = Path(name).name.split(".")[0].lower()
    return any(stem == a or stem.startswith(f"{a}_") for a in held_back_abbrs(root))
