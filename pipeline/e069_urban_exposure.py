"""E-069: urban redevelopment exposure for missing middle (freeze criterion 1, evaluation only).

What:   Compares the model's urban-to-suburban ratio of missing-middle homes per eligible lot with observed evidence:
        MODEL    production state runs (outputs/e069/run_XX.json from `node cli/run.ts --state XX --out-dir outputs/e069`):
                 m = missing-middle five-year net increment p50 / 5 / eligible lots p50 x 1000 (primary) and h = the same per
                 ACS single-family detached home; R_model = median(urban) / median(suburban).
        OBSERVED pre-reform 2-4 unit permits (units_2 + units_34), mean 2015-2019, per 1,000 ACS single-family detached
                 homes; counties need all five years after sealed county-years are dropped at load (D-087). Class from
                 ACS homes per square mile of land, thresholds 75 / 750 (eligibility.ts). E1 = the run states, E2 = all
                 states; 90% bootstrap intervals over counties within class (2,000 resamples, seed 69).
        E3       Portland's own zone gradient (R2.5 just over 4 vs R5 about 2 per 1,000 lots a year): 2.0.
Why:    E-041 noted that the single-family lots exposure, ~3x too high for urban new single-family building, also
        feeds missing-middle redevelopment in urban counties; the rule is pre-registered in E-069.
Usage:  uv run --frozen python -m pipeline.e069_urban_exposure --runs outputs/e069 --out validation/experiments/e069/result.json
"""

from __future__ import annotations

import argparse
import json
import random
import statistics as st
from pathlib import Path

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
RUN_STATES = ["42", "39", "36", "34", "24", "25", "09", "17", "06", "48", "12", "51", "13", "27", "55", "29", "08", "04", "18", "47"]
SUBURBAN_FROM, URBAN_FROM = 75, 750
E3 = 2.0
REFERENCE = "41051"  # Multnomah County, OR (Portland)


def cls(density: float) -> str:
    return "urban" if density >= URBAN_FROM else "suburban" if density >= SUBURBAN_FROM else "rural"


def ratio(xs: dict[str, list[float]]) -> float:
    return st.median(xs["urban"]) / st.median(xs["suburban"])


def boot(xs: dict[str, list[float]], n: int = 2000, seed: int = 69) -> list[float]:
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        u = [rng.choice(xs["urban"]) for _ in xs["urban"]]
        s = [rng.choice(xs["suburban"]) for _ in xs["suburban"]]
        ms = st.median(s)
        if ms > 0:
            out.append(st.median(u) / ms)
    if len(out) != n:
        raise SystemExit(f"bootstrap: {n - len(out)} resamples had a zero suburban median")
    out.sort()
    return [round(out[int(0.05 * len(out))], 3), round(out[int(0.95 * len(out)) - 1], 3)]


def model_side(runs: Path) -> dict:
    m: dict[str, list[float]] = {"urban": [], "suburban": []}
    h: dict[str, list[float]] = {"urban": [], "suburban": []}
    m_ord: dict[str, list[float]] = {"urban": [], "suburban": []}  # ordinary counties only (no rowhouse / dense-core)
    room: dict[str, list[float]] = {"urban": [], "suburban": []}
    states_used, ref_room = [], None
    for s in RUN_STATES:
        f = runs / f"run_{s}.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text())
        states_used.append(s)
        ref_room = r["eligible_lots"]["reference_lot_room"]["missing_middle_reference_portland"]
        mm = next(x for x in r["scenarios"] if x["scenario"] == "missing_middle_benchmark")
        inc = {c["geoid"]: c["five_year_total"]["p50"] for c in mm["counties"]}
        for e in r["eligible_lots"]["counties"]:
            k = e["density_class"]
            if k not in m or e["geoid"] not in inc:
                continue
            lots = e["eligible_lots"]["p50"]
            if lots <= 0 or e["acs_detached"] <= 0:
                continue
            per_lot = inc[e["geoid"]] / 5 / lots * 1000
            m[k].append(per_lot)
            h[k].append(inc[e["geoid"]] / 5 / e["acs_detached"] * 1000)
            room[k].append(e["lot_room_share"]["p50"])
            if "rowhouse" not in e["basis"]:
                m_ord[k].append(per_lot)
    if len(states_used) != len(RUN_STATES):
        raise SystemExit(f"expected {len(RUN_STATES)} run files in {runs}, found {len(states_used)}")
    return {"states": states_used, "n": {k: len(v) for k, v in m.items()},
            "median_per_1000_lots_yr": {k: round(st.median(v), 3) for k, v in m.items()},
            "median_per_1000_sf_homes_yr": {k: round(st.median(v), 3) for k, v in h.items()},
            "median_lot_room_share": {k: round(st.median(v), 3) for k, v in room.items()},
            "portland_reference_lot_room": ref_room,
            "R_model_per_lot": round(ratio(m), 3), "R_model_per_lot_90": boot(m),
            "R_model_per_sf_home": round(ratio(h), 3),
            "R_model_per_lot_ordinary_counties_only": round(ratio(m_ord), 3)}


def observed(states: list[str] | None) -> tuple[dict, dict]:
    p = read_county_permits(columns=["geoid", "year", "units_2", "units_34"]).filter(pl.col("year").is_between(2015, 2019))
    # A few county-years appear twice (county_name spelling only): keep one row per (geoid, year).
    p = p.unique(subset=["geoid", "year"], keep="first")
    p = p.group_by("geoid").agg(pl.col("year").n_unique().alias("n"), ((pl.col("units_2") + pl.col("units_34")).mean()).alias("u24")).filter(pl.col("n") == 5)
    a = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet", columns=["geoid", "summary_level", "units_1_detached", "housing_units", "built_1939_earlier", "year_built_total"]).filter(pl.col("summary_level") == "050")
    land = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet", columns=["geoid", "land_sqmi"])
    d = p.join(a, on="geoid").join(land, on="geoid").filter((pl.col("units_1_detached") > 0) & (pl.col("land_sqmi") > 0))
    xs: dict[str, list[float]] = {"urban": [], "suburban": []}
    ref = None
    for r in d.iter_rows(named=True):
        o = r["u24"] / r["units_1_detached"] * 1000
        k = cls(r["housing_units"] / r["land_sqmi"])
        if r["geoid"] == REFERENCE:
            ref = {"class": k, "density": round(r["housing_units"] / r["land_sqmi"]), "O": round(o, 3),
                   "pre1940": round(r["built_1939_earlier"] / r["year_built_total"], 3)}
            continue
        if states is not None and r["geoid"][:2] not in states:
            continue
        if k in xs:
            xs[k].append(o)
    res = {"n": {k: len(v) for k, v in xs.items()}, "median_O": {k: round(st.median(v), 3) for k, v in xs.items()},
           "R": round(ratio(xs), 3), "R_90": boot(xs)}
    return res, ref or {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="outputs/e069")
    ap.add_argument("--out", default="validation/experiments/e069/result.json")
    a = ap.parse_args()
    model = model_side(ROOT / a.runs)
    e1, ref = observed(model["states"])
    e2, _ = observed(None)
    lo = min(e1["R_90"][0], e2["R_90"][0], E3)
    hi = max(e1["R_90"][1], e2["R_90"][1], E3)
    r = model["R_model_per_lot"]
    verdict = "consistent" if lo <= r <= hi else ("outside, below (urban under-exposed relative to evidence)" if r < lo else "outside, above (urban over-exposed relative to evidence)")
    out = {"experiment": "E-069", "model": model, "E1_observed_run_states": e1, "E2_observed_all_states": e2, "E3_portland_zone_gradient": E3,
           "portland_reference_county": ref, "evidence_range": [round(lo, 3), round(hi, 3)], "verdict": verdict,
           "sealed": "permits read through pipeline.sealed.read_county_permits (sealed county-years dropped at load); counties without all five years 2015-2019 dropped"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
