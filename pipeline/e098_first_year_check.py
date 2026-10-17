"""E-098 gating check: SB 9 first-year lot splits in 13 California cities with the value-based split pencil factor.

What:   The E-093/E-095 first-year check (pipeline/e093_sb9_check.py: rate / Houston's homes per split x ramp(1, R) x
        binding share, the lever's distributions, 20,000 draws, seed 93) with the split pencil factor that E-096/E-098
        apply in California: each city takes its county's split_pencil_factor p50 from the lever run on California
        (`node cli/run.ts --state 06 --lot-size-cap ks_sb418`), weighted by the cities' ACS single-family detached
        homes; the first-year range is scaled by that weighted factor (dependence between the factor and the other
        draws is ignored). OBSERVED as in E-093: Terner Center lot-split applications, January-November 2022,
        annualised, per 1,000 single-family detached homes.
Rule:   (pre-registered in E-098) PASS if the observed rate lies inside the scaled 80% range.
Usage:  uv run --frozen python -m pipeline.e098_first_year_check --ca-run outputs/w9e/after_06/run_06.json \
            --out validation/experiments/e098/sb9_first_year.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import polars as pl
import yaml

from pipeline.e093_sb9_check import CITIES, IDS, LEVER, MONTHS, ROOT, mechanism

CITY_COUNTY = {"0602000": "06059", "0603526": "06029", "0606000": "06001", "0608954": "06037", "0617988": "06013", "0643000": "06037",
               "0644000": "06037", "0664000": "06067", "0666000": "06073", "0667000": "06075", "0668000": "06085", "0669196": "06083", "0670280": "06085"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ca-run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lever = {p["id"]: p for p in yaml.safe_load(LEVER.read_text())["parameters"]}
    dists = {i: {**lever[i]["distribution"], **({"value": lever[i]["value"]} if lever[i]["distribution"]["type"] == "fixed" else {})} for i in IDS}
    base = mechanism(dists)
    run = json.loads(Path(a.ca_run).read_text())["lot_size_cap_scenario"]["by_county_factors"]
    fac = {c["geoid"]: c["split_pencil_factor"]["p50"] for c in run}
    acs = pl.read_parquet(ROOT / "data" / "processed" / "acs5_place_housing.parquet").filter(pl.col("geoid").is_in(list(CITIES)))
    det = {r["geoid"]: r["units_1_detached"] for r in acs.to_dicts()}
    w = sum(det.values())
    wf = sum(det[g] * fac[CITY_COUNTY[g]] for g in CITIES) / w
    obs = sum(v[1] for v in CITIES.values()) * 12 / MONTHS / w * 1000
    scaled = {k: round(v * wf, 4) for k, v in base.items()}
    ok = scaled["p10"] <= obs <= scaled["p90"]
    out = {"experiment": "E-098", "decision": "D-134", "check": "SB 9 first-year lot splits, 13 cities, with the split pencil factor (gating for E-098)",
           "mechanism_without_factor": base, "weighted_factor": round(wf, 3), "city_factors": {CITIES[g][0]: fac[CITY_COUNTY[g]] for g in CITIES},
           "mechanism_with_factor": scaled, "observed": round(obs, 4), "ratio_median_to_observed": round(scaled["p50"] / obs, 2),
           "rule": "PASS if the observed rate lies inside the scaled 80% range", "verdict": "PASS" if ok else "FAIL"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("weighted_factor", "mechanism_with_factor", "observed", "ratio_median_to_observed", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
