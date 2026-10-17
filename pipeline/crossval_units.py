"""The units each estimate family is cross-validated on (D-057).

eligible_lots / lot_room: counties in the parcel truth set (validation/eligible_lots_truth.json).
sibling_zoning: counties and towns with their own zoning layer (validation/zoning_siblings.json).
fees: municipalities in the documented fee sample (validation/pa_fee_sample.json) and the published fee survey
    rows admitted to the pooled fee prior (validation/fee_survey_rows.json, E-101).
adu_uptake: California counties; locked units are the D-051 hold-out (fixed before the
    σ fit), not a new draw, so the σ calibration stays honest (2024–2025 are also held out).
demand: no observable truth for absorption yet (D-057); no units.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _rows(name: str) -> list[dict]:
    return json.loads((ROOT / "validation" / name).read_text())["rows"]


def zoning_key(r: dict) -> str:
    return r["geoid"] if r.get("unit", "county") == "county" else f"{r['geoid']}:{r.get('town') or r.get('jurisdiction')}"


def all_units() -> dict[str, list[str]]:
    truth = [r["geoid"] for r in _rows("eligible_lots_truth.json")]
    return {
        "eligible_lots": truth,
        "lot_room": truth,
        "sibling_zoning": [zoning_key(r) for r in _rows("zoning_siblings.json")],
        "fees": [r["municipality"] for r in _rows("pa_fee_sample.json") + _rows("fee_survey_rows.json")],
        "demand": [],
    }


def adu_uptake_locked() -> list[str]:
    split = json.loads((ROOT / "validation/sigma_calibration.json").read_text())["split"]["held_out_for_phase3"]
    return sorted(split["counties_all_years"])
