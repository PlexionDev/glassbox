"""Eligible-lots estimate for counties without usable parcels, and its validation.

What:   Counties without usable parcel data estimate single-family detached
        lots as ACS single-family detached homes (B25024) × a ratio k. This
        script measures k and its error on counties that DO have parcel counts
        (validation/eligible_lots_truth.json), testing each county with that
        county left out of the fit, and writes the results that set the
        uncertainty ranges and confidence labels (validation/eligible_lots_validation.json).
Why:    Eligible lots are the base of the ADU and missing-middle scenarios; the
        national method must be tested against real counts before it is used
        (docs/DECISIONS.md D-042).
Method: log(parcels / ACS detached) is close to constant in ordinary counties
        (attached homes < 50% of single-unit homes): k = exp(mean), error = the
        leave-one-out errors. Where attached homes dominate (rowhouse cities),
        ACS over-reports "detached" homes (Philadelphia: parcels = 0.43 × ACS),
        so those counties get a wide range and a low-confidence label.
Usage:  uv run python -m pipeline.eligible_lots [--data-dir data]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
TRUTH = ROOT / "validation/eligible_lots_truth.json"
OUT = ROOT / "validation/eligible_lots_validation.json"
ATTACHED_DOMINANT = 0.5  # attached share of single-unit homes at which ACS "detached" stops being reliable
USABLE_CONFIDENCE = {"high", "medium"}


def attached_share(acs_row: dict) -> float:
    det, att = acs_row["units_1_detached"], acs_row["units_1_attached"]
    return att / (det + att) if det + att else 0.0


def points(truth: list[dict], acs: dict[str, dict], definition: str, include_unchecked_terms: bool = True) -> list[dict]:
    pts = []
    for t in truth:
        if t["truth_definition"] != definition or t["sf_parcels"] is None or t["confidence"] not in USABLE_CONFIDENCE:
            continue
        if t["terms"] == "restricted" or (not include_unchecked_terms and t["terms"].startswith("county server")):
            continue
        a = acs.get(t["geoid"])
        if a is None:
            continue
        base = a["units_1_detached"] if definition == "single_family_detached" else a["units_1_detached"] + a["units_1_attached"]
        pts.append({"geoid": t["geoid"], "county": t["county"], "log_ratio": math.log(t["sf_parcels"] / base),
                    "attached_share": attached_share(a), "parcels": t["sf_parcels"], "acs": base})
    return pts


def loo(pts: list[dict]) -> dict:
    """Constant-ratio model tested with each county left out."""
    errors = []
    for i, p in enumerate(pts):
        rest = [q["log_ratio"] for j, q in enumerate(pts) if j != i]
        errors.append({"geoid": p["geoid"], "county": p["county"],
                       "actual_over_estimate": round(math.exp(p["log_ratio"] - sum(rest) / len(rest)), 4)})
    logs = sorted(math.log(e["actual_over_estimate"]) for e in errors)
    n = len(logs)
    q = lambda f: logs[min(n - 1, max(0, round(f * (n - 1))))]
    mean = sum(p["log_ratio"] for p in pts) / n
    return {
        "n": n,
        "k": round(math.exp(mean), 4),
        "log_k_mean": round(mean, 4),
        "loo_rmse_log": round(math.sqrt(sum(x * x for x in logs) / n), 4),
        "loo_p10_log": round(q(0.1), 4),
        "loo_p90_log": round(q(0.9), 4),
        "loo_max_abs_log": round(max(abs(x) for x in logs), 4),
        "counties": errors,
    }


def validate(data_dir: Path) -> dict:
    truth = json.loads(TRUTH.read_text())["rows"]
    acs = {r["geoid"]: r for r in pl.read_parquet(data_dir / "processed/acs5_housing.parquet").iter_rows(named=True)}
    det = points(truth, acs, "single_family_detached")
    ordinary = [p for p in det if p["attached_share"] < ATTACHED_DOMINANT]
    dominant = [p for p in det if p["attached_share"] >= ATTACHED_DOMINANT]
    return {
        "method": "eligible single-family detached lots = ACS B25024 single-family detached homes × k (D-042)",
        "attached_dominant_threshold": ATTACHED_DOMINANT,
        "ordinary_counties": loo(ordinary),
        "ordinary_counties_open_terms_only": loo([p for p in points(truth, acs, "single_family_detached", False) if p["attached_share"] < ATTACHED_DOMINANT]),
        "attached_dominant_counties": [{"geoid": p["geoid"], "county": p["county"], "attached_share": round(p["attached_share"], 3),
                                        "parcels_over_acs": round(math.exp(p["log_ratio"]), 3)} for p in dominant],
        "secondary_single_unit_any": loo(points(truth, acs, "single_unit_any")),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = ap.parse_args()
    result = validate(args.data_dir)
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    o = result["ordinary_counties"]
    print(f"Ordinary counties: n={o['n']}, k={o['k']}, leave-one-out error (log) rmse {o['loo_rmse_log']}, "
          f"80% within [{o['loo_p10_log']}, {o['loo_p90_log']}], worst {o['loo_max_abs_log']}")
    for d in result["attached_dominant_counties"]:
        print(f"Attached-dominant: {d['county']} attached share {d['attached_share']}, parcels/ACS {d['parcels_over_acs']}")
    print(f"Written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
