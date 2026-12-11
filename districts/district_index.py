"""District index for every covered state and DC (districts states lane): codes, names and seats, no boundaries.

What:   Reads data/processed/districts/sld_districts.parquet (written by `make districts`, D-081) and writes
        districts/district_index.json: per state, per app chamber ("house" for SLDL, "senate" for SLDU), each district's
        TIGER code, TIGER name and seats, plus the chamber's display label. ZZZ (water) areas are left out.
        Montana is left out (reserve seal kept by D-284). About 0.4 MB, committed, so the members build
        (bills/members.py) and the tests can check district ids with no network and no large local files.
Why:    Members files name each legislator's district as Open States writes it; the app needs our district id.
Usage:  uv run python -m districts.district_index [--data-dir data]
Source: U.S. Census Bureau TIGER/Line 2026 SLDU/SLDL (public domain), through the districts build.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import polars as pl

from districts.app_shapes import LOWER_LABEL, SEALED, UPPER_LABEL, masked_states

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "districts" / "district_index.json"


def build(data_dir: Path) -> dict:
    d = (pl.scan_parquet(data_dir / "processed" / "districts" / "sld_districts.parquet")
         .select("usps", "state_fips", "chamber", "district", "name", "seats", "is_unassigned")
         .filter(~pl.col("is_unassigned")).collect().sort("usps", "chamber", "district"))
    masked = SEALED | masked_states()
    states: dict[str, dict] = {}
    for r in d.iter_rows(named=True):
        if r["usps"] in masked or r["state_fips"] in masked:
            continue
        st = states.setdefault(r["usps"], {"fips": r["state_fips"], "chambers": {}})
        ch = "house" if r["chamber"] == "sldl" else "senate"
        label = LOWER_LABEL.get(r["usps"], "House") if ch == "house" else UPPER_LABEL.get(r["usps"], "Senate")
        c = st["chambers"].setdefault(ch, {"label": label, "districts": []})
        c["districts"].append([r["district"], r["name"], int(r["seats"])])
    return {
        "what": "State legislative districts (TIGER/Line 2026, session year 2026 plans): [code, name, seats] per chamber; "
                "house = SLDL, senate = SLDU. Nebraska has one chamber; DC has no legislature, its 8 Council wards are shown.",
        "source": "U.S. Census Bureau TIGER/Line 2026 SLDU/SLDL (public domain) via data/processed/districts (D-081)",
        "excluded": {"MT": "reserve seal kept (D-284)"},
        "states": states,
    }


def load() -> dict:
    return json.loads(INDEX.read_text())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    a = ap.parse_args()
    idx = build(a.data_dir)
    INDEX.write_text(json.dumps(idx, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(idx['states'])} states and DC, {INDEX.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
