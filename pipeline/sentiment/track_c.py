"""Track C feasibility (E-151, D-193): can a sentiment source support a cycle test? Applies the rule fixed in E-151.

What:   National annual units permitted (BPS county annual table, sealed county-years dropped, D-087/D-151), turning
        points by a single forward pass (a move of at least 0.15 in log terms between alternating peak and trough), and
        for each usable source with first full signal year F: C1 = bust start years 2005-2009 with the signal available
        (>= 3 needed); C2 = complete trough-to-trough cycles with both ends in [F, 2025] (>= 2 needed). Feasible only if
        both hold. National raw permits are inputs, not production outputs (D-157 does not apply).
Output: validation/sentiment/track_c.json.
Usage:  uv run python -m pipeline.sentiment.track_c
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "validation" / "sentiment" / "track_c.json"
FIRST_FULL = {"nyfed_sce": 2014, "wikimedia_pageviews": 2016, "indeed_hiring_lab": 2021, "census_household_pulse": 2021}
LAST = {"census_household_pulse": 2024}
BUST = range(2005, 2010)
MOVE = 0.15


def national(data_dir: Path) -> dict[int, float]:
    from pipeline import sealed
    df = sealed.read_county_permits(data_dir / "permits_county_annual.parquet", ["geoid", "year", "units_total"])
    out: dict[int, float] = {}
    for y, u in zip(df["year"].to_list(), df["units_total"].to_list()):
        if u is not None:
            out[int(y)] = out.get(int(y), 0.0) + float(u)
    return dict(sorted(out.items()))


def turning_points(series: dict[int, float], start: int) -> list[tuple[int, str]]:
    """Alternating peaks and troughs from `start`: a candidate extreme is confirmed once the series has moved >= MOVE (log)
    away from it in the other direction."""
    ys = [y for y in series if y >= start]
    if len(ys) < 2:
        return []
    pts: list[tuple[int, str]] = []
    hi = lo = ys[0]
    mode = None  # looking for: "peak" after a rise, "trough" after a fall
    for y in ys[1:]:
        v = series[y]
        if v > series[hi]:
            hi = y
        if v < series[lo]:
            lo = y
        if mode in (None, "peak") and math.log(series[hi] / v) >= MOVE and hi != y:
            if mode is None and lo < hi:
                pts.append((lo, "trough"))
            pts.append((hi, "peak"))
            mode, lo = "trough", y
        elif mode in (None, "trough") and math.log(v / series[lo]) >= MOVE and lo != y:
            if mode is None and hi < lo:
                pts.append((hi, "peak"))
            pts.append((lo, "trough"))
            mode, hi = "peak", y
    return pts


def complete_cycles(pts: list[tuple[int, str]], first: int, last: int) -> int:
    inside = [(y, k) for y, k in pts if first <= y <= last]
    assert all(a[1] != b[1] for a, b in zip(inside, inside[1:])), "turning points must alternate"
    if inside and inside[0][1] == "trough" and inside[0][0] == first and (len(inside) < 2 or inside[1][1] != "peak"):
        inside = inside[1:]  # E-151: a trough at F counts only if the next turning point is a peak
    troughs = [y for y, k in inside if k == "trough"]
    # a trough at `first` counts only if the next turning point is a peak (rule); troughs alternate with peaks by construction
    return max(0, len(troughs) - 1)


def main() -> int:
    nat = national(ROOT / "data" / "processed")
    rows = {}
    for src, f in FIRST_FULL.items():
        last = LAST.get(src, 2025)
        pts = turning_points(nat, f)
        c1 = sum(1 for y in BUST if y >= f)
        c2 = complete_cycles(pts, f, last)
        rows[src] = {"first_full_signal_year": f, "last_year": last, "C1_bust_start_years_covered": c1, "C2_complete_cycles": c2,
                     "turning_points": pts, "feasible": c1 >= 3 and c2 >= 2}
    doc = {"id": "E-151", "decision_record": "D-193", "rule": "validation/experiments.json E-151 (fixed before counting)",
           "national_units_permitted_thousands": {y: round(v / 1000, 1) for y, v in nat.items() if y >= 2000},
           "turning_points_from_2000": turning_points(nat, 2000), "sources": rows,
           "decision": "No source passes; no cycle test is designed or run. "
                       + "; ".join(f"{k}: C1 {v['C1_bust_start_years_covered']}/3, C2 {v['C2_complete_cycles']}/2" for k, v in rows.items())
           if not any(v["feasible"] for v in rows.values()) else "At least one source is feasible: a cycle test needs its own registration."}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
