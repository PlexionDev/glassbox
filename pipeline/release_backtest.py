"""Back-test of homes released by older owners: 2010 → 2020 census (D-062).

What:   Follows owner households by householder age ten years forward — owners 55–64 in 2010 vs
        65–74 in 2020, 65–74 vs 75–84, 75+ vs 85+ — and compares the share still owning with what the
        model's annual release rates imply (central, low and high from assumptions/demographics.yaml).
Why:    The release rates come from national studies, not from these counties; the decennial census
        shows whether they match what actually happened county by county (out of sample).
Caveat: the observed share is net — owners moving in, or older householders becoming owners, add to it —
        so it is a lower bound on how many owners stayed; 2020 counts carry privacy noise in small counties.
Usage:  uv run python -m pipeline.release_backtest                      (PA and NH: tuning data for the 85+ rate)
        uv run python -m pipeline.release_backtest --validation         (FL, OH, MN, AZ: untouched validation states)
Output: validation/release_backtest.json, validation/release_validation_states.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent

# Cohort: (2010 bands, 2020 bands, annual release rate ids by decade-half: years 1–5 then 6–10)
COHORTS = {
    "55_64_to_65_74": (["55_59", "60_64"], ["65_74"], [None, "dg_release_rate_65_74"]),
    "65_74_to_75_84": (["65_74"], ["75_84"], ["dg_release_rate_65_74", "dg_release_rate_75_84"]),
    "75_plus_to_85_plus": (["75_84", "85_plus"], ["85_plus"], ["dg_release_rate_75_84", "dg_release_rate_85_plus"]),
}
PRE65_RELEASE = 0.015  # owners 55–64 leaving ownership per year in the first half (no model rate below 65): judgment, stated


def expected(params: dict, ids: list[str | None], which: str) -> float:
    rate = lambda i: PRE65_RELEASE if i is None else params[i][which]
    return (1 - rate(ids[0])) ** 5 * (1 - rate(ids[1])) ** 5


def main() -> int:
    p = {x["id"]: x for x in yaml.safe_load((ROOT / "assumptions/demographics.yaml").read_text())["parameters"]}
    params = {k: {"central": v["value"], "low": v["distribution"]["min"], "high": v["distribution"]["max"]} for k, v in p.items()}
    ap = argparse.ArgumentParser()
    ap.add_argument("--validation", action="store_true", help="score the untouched validation states (FL, OH, MN, AZ)")
    val = ap.parse_args().validation
    table = "decennial_tenure_by_age_validation" if val else "decennial_tenure_by_age"
    d = pl.read_parquet(ROOT / f"data/processed/{table}.parquet").filter(pl.col("tenure") == "owner_occupied")
    out = {"description": __doc__.split("\n\n")[0], "role": "validation states, not used to set any rate" if val else "tuning data for the 85+ rate (D-062)", "cohorts": {}}
    for name, (b10, b20, ids) in COHORTS.items():
        a = d.filter(pl.col("year") == 2010, pl.col("age_band").is_in(b10)).group_by("geoid").agg(pl.col("households").sum().alias("h2010"))
        b = d.filter(pl.col("year") == 2020, pl.col("age_band").is_in(b20)).group_by("geoid").agg(pl.col("households").sum().alias("h2020"))
        j = a.join(b, on="geoid").filter(pl.col("h2010") > 0).with_columns(observed=pl.col("h2020") / pl.col("h2010"))
        # Higher release rates mean fewer owners left: the low-retention bound uses the high rates.
        if name == "75_plus_to_85_plus":
            # Mixed starting cohort: owners 75–84 in 2010 (5 years at the 75–84 rate, then 5 at 85+) and owners
            # 85+ in 2010 (10 years at the 85+ rate), weighted by each county's 2010 split.
            sub = d.filter(pl.col("year") == 2010).pivot(on="age_band", index="geoid", values="households")
            j = j.join(sub.select("geoid", pl.col("75_84").alias("w7584"), pl.col("85_plus").alias("w85")), on="geoid")
            def mix(which: str) -> list[float]:
                young = (1 - params["dg_release_rate_75_84"][which]) ** 5 * (1 - params["dg_release_rate_85_plus"][which]) ** 5
                old = (1 - params["dg_release_rate_85_plus"][which]) ** 10
                return [(a * young + b * old) / (a + b) for a, b in zip(j["w7584"].to_list(), j["w85"].to_list())]
            mids, los, his = mix("central"), mix("high"), mix("low")
            bounds = lambda i: (los[i], his[i])
            mid, lo, hi = sorted(mids)[len(mids) // 2], sorted(los)[len(los) // 2], sorted(his)[len(his) // 2]
            obs = j["observed"].to_list()
            errs = [math.log(o / m) for o, m in zip(obs, mids)]
            within = sum(l <= o <= h for o, l, h in zip(obs, los, his)) / len(obs)
        else:
            lo, mid, hi = expected(params, ids, "high"), expected(params, ids, "central"), expected(params, ids, "low")
            bounds = lambda i, lo=lo, hi=hi: (lo, hi)
            obs = j["observed"].to_list()
            errs = [math.log(o / mid) for o in obs]
            within = sum(lo <= o <= hi for o in obs) / len(obs)
        out["cohorts"][name] = {
            "counties": len(obs),
            "model_share_still_owning": {"central": round(mid, 3), "range": [round(lo, 3), round(hi, 3)]},
            "observed_share_median": round(sorted(obs)[len(obs) // 2], 3),
            "observed_p10_p90": [round(sorted(obs)[int(0.1 * (len(obs) - 1))], 3), round(sorted(obs)[int(0.9 * (len(obs) - 1))], 3)],
            "share_of_counties_within_model_range": round(within, 3),
            "median_log_error_observed_vs_model": round(sorted(errs)[len(errs) // 2], 3),
            "statewide": {st: round(float(j.filter(pl.col("geoid").str.starts_with(st))["h2020"].sum() / j.filter(pl.col("geoid").str.starts_with(st))["h2010"].sum()), 3)
                          for st in sorted({g[:2] for g in j["geoid"]})},
            "by_state": {st: {"counties": len(idx), "median_log_error": round(sorted(errs[i] for i in idx)[len(idx) // 2], 3),
                              "share_within_range": round(sum(lo_i <= obs[i] <= hi_i for i, lo_i, hi_i in ((i, *bounds(i)) for i in idx)) / len(idx), 3)}
                         for st in sorted({g[:2] for g in j["geoid"]}) for idx in [[i for i, g in enumerate(j["geoid"].to_list()) if g.startswith(st)]]},
        }
    (ROOT / ("validation/release_validation_states.json" if val else "validation/release_backtest.json")).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
