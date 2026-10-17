"""E-093 non-Houston check: the lot-split mechanism against California's SB 9 urban lot splits in their first year.

What:   Cross-validation on another lot-size change. California SB 9 (2021, in force 2022-01-01) lets an owner split a
        single-family lot of at least 2,400 sq ft into two lots of at least 1,200 sq ft (each at least 40% of the
        original), with up to two homes on each, by ministerial approval. The Terner Center's count of SB 9 lot-split
        applications received in 13 California cities through November 2022 (Garcia and Alameldin, 2023, Table 1;
        published research, figures cited, no data file used) is compared with the lot splits per 1,000 single-family
        detached homes a year that Glassbox's lot-split mechanism (lever 2 channel 1 / E-071) gives in a reform's first
        year:
            splits per 1,000 lots = rate (homes per 1,000 eligible lots a year, at Houston's homes per split) / Houston's
                                    homes per split (rounded) x ramp(1, R) x binding share
        with the lever's own distributions (assumptions/levers/lot_size_caps.yaml): lsc_split_rate_per_1000_houston,
        lsc_houston_homes_per_split_lot, lsc_ramp_years, lsc_binding_share. Lots of at least 2,400 sq ft are taken as
        all single-family lots (share 1); demand absorption 1 and the M2 homes-per-lot shift 1 (both not computed for
        California; each biases the mechanism high).
        OBSERVED: the 13 cities' lot-split applications, annualised (x 12/11: January-November 2022), per 1,000 ACS
        single-family detached homes (ACS 2020-2024 5-year, data/processed/acs5_place_housing.parquet; place GEOIDs
        checked against the Census 2024 Gazetteer place file for California).
Why:    Paul's ruling of 2026-10-17 requires a non-Houston check of the W9 fix; the rule is pre-registered in E-093.
Limits: applications are not permits (Los Angeles approved none of its 28 by November 2022), so the observed count
        is an upper bound on permitted splits; SB 9 requires an owner-occupancy affidavit for lot splits, which the
        mechanism does not carry (biases the mechanism high); one year, 13 cities, no interval on the count.
Usage:  E-095: uv run --frozen python -m pipeline.e093_sb9_check --before e093 --experiment E-095 --out validation/experiments/e095/sb9_check.json
        (validation/experiments/e093/sb9_check.json is frozen: it was written at commit d2cf088, when the yaml held E-093's
        values and the keys were before_E093 / after_E093; re-running now would read E-095's yaml.)
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent
LEVER = ROOT / "assumptions" / "levers" / "lot_size_caps.yaml"

SOURCE = {
    "citation": "Garcia, D. and Alameldin, M. (2023-01-18). SB 9 Turns One: Applications. Terner Center for Housing Innovation, UC Berkeley. Table 1, SB 9 Applications Received and Approved through November, 2022",
    "url": "https://ternercenter.berkeley.edu/research-and-policy/sb-9-turns-one-applications/",
    "use": "published counts cited as an outcome benchmark (no data file downloaded)",
}
# place GEOID -> (name in the Gazetteer, lot-split applications through November 2022)
CITIES = {
    "0602000": ("Anaheim city", 2), "0603526": ("Bakersfield city", 0), "0606000": ("Berkeley city", 1),
    "0608954": ("Burbank city", 1), "0617988": ("Danville town", 20), "0643000": ("Long Beach city", 1),
    "0644000": ("Los Angeles city", 28), "0664000": ("Sacramento city", 9), "0666000": ("San Diego city", 3),
    "0667000": ("San Francisco city", 4), "0668000": ("San Jose city", 10), "0669196": ("Santa Maria city", 0),
    "0670280": ("Saratoga city", 21),
}
MONTHS = 11
# The lever's split distributions before E-093 (commit 52e3e7f, assumptions/levers/lot_size_caps.yaml).
BEFORE = {
    "lsc_split_rate_per_1000_houston": {"type": "triangular", "min": 0.25, "mode": 3, "max": 15},
    "lsc_houston_homes_per_split_lot": {"type": "triangular", "min": 2, "mode": 2.6, "max": 3.49},
    "lsc_ramp_years": {"type": "uniform", "min": 2, "max": 6},
    "lsc_binding_share": {"type": "uniform", "min": 0.25, "max": 0.75},
}
# E-093's values (commit d2cf088), the "before" of its follow-up E-095.
BEFORE_E093 = {**BEFORE, "lsc_split_rate_per_1000_houston": {"type": "triangular", "min": 0.05, "mode": 1.0, "max": 3.0},
               "lsc_houston_homes_per_split_lot": {"type": "triangular", "min": 3, "mode": 3.85, "max": 4.49}}
IDS = list(BEFORE)
N, SEED = 20000, 93


def draw(rng: random.Random, d: dict) -> float:
    if d["type"] == "triangular":
        return rng.triangular(d["min"], d["max"], d["mode"])
    if d["type"] == "uniform":
        return rng.uniform(d["min"], d["max"])
    if d["type"] == "fixed":
        return d["value"]
    raise ValueError(d["type"])


def round_homes(x: float, mx: int = 4) -> int:
    return min(mx, max(2, int(math.floor(x + 0.5))))


def mechanism(dists: dict) -> dict:
    rng = random.Random(SEED)
    xs = []
    for _ in range(N):
        rate = draw(rng, dists["lsc_split_rate_per_1000_houston"])
        u = round_homes(draw(rng, dists["lsc_houston_homes_per_split_lot"]))
        R = draw(rng, dists["lsc_ramp_years"])
        b = draw(rng, dists["lsc_binding_share"])
        xs.append(rate / u * min(1.0, 1 / R) * b)
    xs.sort()
    q = lambda p: xs[min(N - 1, int(p * N))]
    return {"p10": round(q(0.1), 4), "p50": round(q(0.5), 4), "p90": round(q(0.9), 4)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--before", choices=["e079", "e093"], default="e079", help="the distributions compared as 'before' (E-093: e079; E-095: e093)")
    ap.add_argument("--experiment", default="E-093")
    a = ap.parse_args()
    before_d = BEFORE if a.before == "e079" else BEFORE_E093
    lever = {p["id"]: p for p in yaml.safe_load(LEVER.read_text())["parameters"]}
    after = {i: {**lever[i]["distribution"], **({"value": lever[i]["value"]} if lever[i]["distribution"]["type"] == "fixed" else {})} for i in IDS}

    acs = pl.read_parquet(ROOT / "data" / "processed" / "acs5_place_housing.parquet").filter(pl.col("geoid").is_in(list(CITIES)))
    vint = sorted(set(acs["vintage"].to_list()))
    det = {r["geoid"]: r["units_1_detached"] for r in acs.to_dicts()}
    missing = [g for g in CITIES if g not in det]
    if missing:
        raise SystemExit(f"ACS place rows missing: {missing}")
    apps = sum(v[1] for v in CITIES.values())
    lots = sum(det.values())
    obs = apps * 12 / MONTHS / lots * 1000
    per_city = {CITIES[g][0]: {"applications": CITIES[g][1], "sf_detached": det[g], "per_1000_year": round(CITIES[g][1] * 12 / MONTHS / det[g] * 1000, 4)} for g in CITIES}

    before, aft = mechanism(before_d), mechanism(after)
    inside = lambda r: r["p10"] <= obs <= r["p90"]
    logerr = lambda r: abs(math.log(r["p50"] / obs))
    passed = inside(aft)
    out = {
        "experiment": a.experiment,
        "check": "non-Houston cross-validation: California SB 9 lot splits, first year (2022)",
        "source": SOURCE,
        "denominator": {"table": "data/processed/acs5_place_housing.parquet", "field": "units_1_detached", "vintage": vint,
                        "gazetteer": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_gaz_place_06.txt"},
        "observed": {"applications_13_cities": apps, "months": MONTHS, "sf_detached_13_cities": lots,
                     "lot_split_applications_per_1000_sf_lots_year": round(obs, 4), "per_city": per_city},
        "mechanism_year_1_splits_per_1000_lots": {"before": before, "after": aft, "after_distributions": after, "before_distributions": before_d, "before_basis": a.before,
                                                  "draws": N, "seed": SEED,
                                                  "assumptions": "share of lots >= 2,400 sq ft = 1; absorption 1; M2 shift 1; ramp year 1 = 2022"},
        "limits": f"applications are not permits (an upper bound on permitted splits); SB 9's owner-occupancy affidavit and absorption are not in the mechanism (bias high); Danville and Saratoga hold 41 of the 100 applications; one year, 13 cities; the 80% range spans about {aft['p90'] / aft['p10']:.1f}x, so the check is crude",
        "rule": "PASS if the observed 13-city rate lies inside the after mechanism's 80% range (p10-p90); before is reported",
        "result": {"observed_inside_after_80pct": inside(aft), "observed_inside_before_80pct": inside(before),
                   "abs_log_error_median_before": round(logerr(before), 3), "abs_log_error_median_after": round(logerr(aft), 3),
                   "ratio_median_to_observed_before": round(before["p50"] / obs, 2), "ratio_median_to_observed_after": round(aft["p50"] / obs, 2),
                   "verdict": "PASS" if passed else "FAIL"},
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["result"], indent=1))


if __name__ == "__main__":
    main()
