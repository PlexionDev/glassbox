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


# Paul (2026-11-30): while the rail stop layer is withdrawn, a transit-oriented figure that is zero in every draw cannot
# be told apart from missing stations, so it is not shown: the reason below, never a number, a range or 0 (the same
# text and rule as cli/withdrawn-inputs.ts RAIL_NOT_AVAILABLE and railNoFigure).
RAIL_NOT_AVAILABLE = "Not available yet: rail stop data missing"


def rail_missing(state_fips: str, coverage: Path = ROOT / "data/processed/rail_station_coverage.parquet") -> bool:
    """True when the state has no rail stops to count: the layer is withdrawn, or (D-447, the NTD Facility Inventory) the
    inventory lists the state's rail stations by street address only, none with map coordinates (cli/run.ts
    RAIL_ADDRESS_ONLY). A state the inventory lists no rail station for is not missing: a zero there is a zero."""
    if "rail_stops" in withdrawn_tables():
        return True
    if not coverage.exists():
        return False
    import polars as pl

    row = pl.read_parquet(coverage).filter(pl.col("state_fips") == state_fips)
    return row.height > 0 and row["stations"][0] > 0 and row["with_coordinates"][0] == 0
