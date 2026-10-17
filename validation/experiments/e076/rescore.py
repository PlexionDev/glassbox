"""E-076: informational re-scores of the scored retrocast cases on city permit-level truth (W2, D-107).

What:   For each scored case whose city has a usable permit-level source, recompute the outcome from the city's own
        records and compare it with the BPS-based actual in the committed score.json, using the pre-registered
        quantiles (interval score, PIT, log error). Also evaluates the pre-registered calibration rule. Every
        read goes through pipeline.city_permits.load (sealing, D-082 and outcome-gate guards). The original
        pre-registered scores stand: nothing here changes a score, range or parameter.
Usage:  uv run python validation/experiments/e076/rescore.py   (network: city portals; writes rescores.json here)
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import polars as pl  # noqa: E402

from pipeline import city_permits as CP  # noqa: E402
from pipeline.crossval import assert_adu_final_untouched, assert_adu_tuning_rows, locked  # noqa: E402
from pipeline.retrocast import CASE_OUT, proper_scores  # noqa: E402

OUT = Path(__file__).with_name("rescores.json")

# (case, city, measure, years, what the permit-level measure is)
PLAN = [
    ("mpls_2040_2019", "minneapolis", "units_2_4_incl_conversions", (2020, 2024),
     "units added on permits for 2–3 family (TFD) and 3–4 unit buildings, new buildings and conversions; ADUs reported separately; conversions recorded on single-family occupancy (SFD) are reported beside it, not in the value"),
    ("austin_home_2023", "austin", "units_2_4_incl_conversions", (2024, 2025),
     "homes on new building permits for two-family (R-103/C-103) and three-and-four-family (C-104) buildings, capped per master permit at the building size; secondary apartments (ADUs) reported separately"),
    ("houston_lot_size_2013", "houston", "units_1_city_summary", (2014, 2018),
     "the city's own monthly single-family permit count (applied for; summary, not permit level)"),
    ("ca_adu_2017", "san_francisco", "adu_units", (2018, 2019),
     "San Francisco only (one county of the statewide case): DBI ADU units by type, against HCD's San Francisco count"),
]
NOT_RESCORED = {
    "portland_rip_2020": "Portland's permit layer (IS_ADU, NEW_UNITS) states no licence (City Data Distribution Policy text not found): pending terms, not read",
    "ca_adu_2017 (Los Angeles)": "LADBS permit datasets state no licence: pending terms, not read; the statewide case is re-scored for San Francisco only",
    "nh_adu_2017": "Londonderry and Pelham publish no open permit dataset; the case already uses town reports",
}


def score_block(actual: float, q: dict) -> dict:
    s = proper_scores(q, actual)
    return {"actual": actual, "inside_80pct": q["p10"] <= actual <= q["p90"], "log_error": round(math.log((actual + 1) / (q["p50"] + 1)), 4),
            "interval_score_80": s["interval_score_80"], "pit": s["pit"]}


def hcd_san_francisco(y0: int, y1: int) -> int:
    df = pl.read_parquet(ROOT / "data/processed/ca_adu_county_year.parquet").filter(
        (pl.col("county_name") == "San Francisco") & pl.col("year").is_between(y0, y1))
    assert_adu_final_untouched(df, "E-076 San Francisco comparator (ca_adu_county_year)")  # D-082
    return int(df["adu_permits"].sum())


def main() -> int:
    res = {"experiment": "E-076", "decision": "D-107", "label": "informational re-scores; the pre-registered scores stand", "cases": {}}
    for case_id, city, meas, (y0, y1), what in PLAN:
        score = json.loads((CASE_OUT / case_id / "score.json").read_text())
        q = score["forecast_80pct"]
        df = CP.load(city, y0, y1, purpose=f"E-076 informational re-score of {case_id}")
        m = CP.measure(df, meas)
        entry = {"city": city, "years": [y0, y1], "permit_level_measure": meas, "what": what, "permit_level": m,
                 "registered_actual": score["actual"], "registered_actual_source": "HCD county counts, statewide" if case_id == "ca_adu_2017" else "Census BPS place files", "forecast_80pct": q}
        if case_id == "ca_adu_2017":
            hcd = hcd_san_francisco(y0, y1)
            entry |= {"hcd_san_francisco": hcd, "difference_vs_hcd": m["value"] - hcd,
                      "ratio_vs_hcd": round(m["value"] / hcd, 3) if hcd else None,
                      "statewide_note": "the statewide forecast is not re-scored: permit-level truth covers one of 58 counties"}
        else:
            entry |= {"difference_vs_bps": m["value"] - score["actual"],
                      "ratio_vs_bps": round(m["value"] / score["actual"], 3) if score["actual"] else None,
                      "score_on_bps_as_registered": score_block(score["actual"], q),
                      "score_on_permit_level_informational": score_block(m["value"], q)}
        res["cases"][case_id] = entry
    res["cases"]["houston_lot_size_2013"]["attribution"] = "Contains data from the City of Houston (ODC-BY 1.0)"
    res["not_rescored"] = NOT_RESCORED
    # The fit's tuning counties: every California county except the 21 hold-outs (production calibrates on 2022–2023).
    names = pl.scan_parquet(ROOT / "data/processed/ca_adu_county_year.parquet").select("county_name", "year").filter(
        (pl.col("year") == 2022) & ~pl.col("county_name").str.replace(" County$", "").is_in(sorted(locked("adu_uptake")))).collect()
    assert_adu_tuning_rows(names, "E-076 calibration rule (county names only)")
    tuning = sorted(set(names["county_name"]))
    res["calibration_rule"] = CP.calibration_rule(tuning)
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
