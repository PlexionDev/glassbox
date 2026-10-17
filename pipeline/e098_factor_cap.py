"""E-098: an evidence-based upper bound on the value-based split pencil factor (follow-up to E-096, D-134).

What:   The split pencil factor scales Houston's citywide split rate (E-095: homes on split lots per 1,000 eligible
        lots a year, mean 3.11) up in markets stronger than Houston's citywide market. Unbounded, it can reach
        1 / anchor (5-50). The only sourced observation of how far a strong submarket's split rate rises above the
        citywide rate is Houston's own inner Loop (Wegmann, Baqai and Conrad 2023): 96.6% of the 5,359 homes on split
        lots, 2007-2020, on the inner Loop's share of the eligible lots (deed-restricted parcels removed, eligible all
        14 years), against the citywide mean on the same basis (pipeline/e095_rate_basis.py). The ratio, across the
        same beyond-Loop parcel shares (0.72-0.85) and beyond-Loop eligible years (6-7) as E-095, gives the cap's
        range: the inner Loop is the city's highest-value area (mean owner value 1.44 x the city's, ACS 2017-2021,
        validation/experiments/e096/houston_values.json), so no county is taken to split faster, relative to Houston's
        citywide market, than Houston's own core did.
Why:    E-096 review: an uncapped factor of 5-50 is a defect. No SB 9 count or other check outcome is used.
Usage:  uv run --frozen python -m pipeline.e098_factor_cap --out validation/experiments/e098/factor_cap.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipeline.e093_diagnosis import PAPER

BEYOND = {"low": 0.72, "central": 0.785, "high": 0.85}
Y_BEYOND = {"low": 6.0, "central": 6.5, "high": 7.0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    homes, parcels = PAPER["sf2th_units_2007_2020"], PAPER["unprotected_sf_parcels_2007"]
    inner_homes = homes * (1 - PAPER["share_units_beyond_inner_loop"])
    elig = parcels * (1 - PAPER["deed_restricted_share_of_parcels"])
    grid = {}
    for b in BEYOND.values():
        inner_rate = inner_homes / (elig * (1 - b) * 14) * 1000
        for y in Y_BEYOND.values():
            city = homes / (elig * ((1 - b) * 14 + b * y)) * 1000
            grid[f"beyond {b}, years {y}"] = {"inner_rate": round(inner_rate, 3), "citywide_rate": round(city, 3), "ratio": round(inner_rate / city, 3)}
    ratios = [v["ratio"] for v in grid.values()]
    central = grid[f"beyond {BEYOND['central']}, years {Y_BEYOND['central']}"]["ratio"]
    tri = {"min": round(min(ratios), 2), "mode": round(central, 2), "max": round(max(ratios), 2)}
    out = {"experiment": "E-098", "decision": "D-134", "source": PAPER["citation"],
           "basis": "inner-Loop split homes per 1,000 eligible lot-years / citywide, both on E-095's eligible-lot basis",
           "grid": grid, "triangular_cap": tri,
           "uses_check_outcomes": "no (no SB 9 count, no T5 count, no lever result)"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(tri))


if __name__ == "__main__":
    main()
