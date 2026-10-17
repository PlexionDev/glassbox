"""Construction-labour tightness in the cost floor (E-031; D-061).

What:   For counties with steady single-family permitting (≥ 50 a year in 2019 and 2024), the log growth of permit
        valuation per new single-family home 2019→2024 is explained by state effects alone (baseline: state cost
        trends) or by state effects plus the county's unemployment rate in 2019 and its change 2019→2024 (BLS LAUS).
        Hide-one-state: state effects are estimated from the other counties of the same state (leave-one-out within
        state), the unemployment slope from the other states.
Why:    Tight local labour markets should raise construction costs faster; the cost floor gets a labour term only if
        it improves held-out accuracy by more than one SE with the expected sign.
Output: validation/cost_labour_validation.json
Usage:  uv run python -m pipeline.cost_labour_validation
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data/processed"


def main() -> int:
    b = read_county_permits(P / "permits_county_annual.parquet").filter(  # sealed county-years dropped (D-087)
        pl.col("year").is_in([2019, 2024]))
    b = b.with_columns(vpu=pl.col("value_1") / pl.col("units_1")).filter(pl.col("units_1") >= 50)
    b = b.pivot(on="year", index="geoid", values="vpu").drop_nulls().rename({"2019": "v19", "2024": "v24"})
    l = pl.read_parquet(P / "laus_county_annual.parquet").filter(pl.col("year").is_in([2019, 2024]))
    l = l.pivot(on="year", index="geoid", values="unemployment_rate_pct").drop_nulls().rename({"2019": "u19", "2024": "u24"})
    rows = [{"geoid": r["geoid"], "state": r["geoid"][:2], "y": math.log(r["v24"] / r["v19"]), "u19": r["u19"] / 100,
             "du": (r["u24"] - r["u19"]) / 100} for r in b.join(l, on="geoid").iter_rows(named=True)]
    states = {}
    for r in rows:
        states.setdefault(r["state"], []).append(r)
    rows = [r for r in rows if len(states[r["state"]]) >= 3]
    # Baseline: county = mean of the other counties in its state.
    def loo_state_mean(r, key="y"):
        o = [x[key] for x in states[r["state"]] if x["geoid"] != r["geoid"]]
        return mean(o)
    e0 = {r["geoid"]: abs(r["y"] - loo_state_mean(r)) for r in rows}
    out = {"description": __doc__.split("\n\n")[0], "counties": len(rows), "states": len({r["state"] for r in rows}),
           "baseline_mae": round(mean(e0.values()), 4), "candidates": {}}
    for f, sign in (("u19", -1), ("du", -1)):
        # Slope from other states on within-state deviations; county estimate = its state's other-county mean + slope × deviation.
        e1 = {}
        for st in states:
            if len(states[st]) < 3:
                continue
            train = [r for r in rows if r["state"] != st]
            dx = [r[f] - loo_state_mean(r, f) for r in train]
            dy = [r["y"] - loo_state_mean(r) for r in train]
            slope = sum(a * c for a, c in zip(dx, dy)) / max(1e-12, sum(a * a for a in dx))
            for r in states[st]:
                e1[r["geoid"]] = abs(r["y"] - (loo_state_mean(r) + slope * (r[f] - loo_state_mean(r, f))))
        dx = [r[f] - loo_state_mean(r, f) for r in rows]
        dy = [r["y"] - loo_state_mean(r) for r in rows]
        slope_all = sum(a * c for a, c in zip(dx, dy)) / sum(a * a for a in dx)
        diff = {g: e0[g] - e1[g] for g in e1}
        m = mean(diff.values())
        by = {}
        for g, x in diff.items():
            by.setdefault(g[:2], []).append(x)
        sm = [mean(v) for v in by.values()]
        se = math.sqrt(sum((x - mean(sm)) ** 2 for x in sm) / (len(sm) - 1) / len(sm))
        out["candidates"]["unemployment_rate_2019" if f == "u19" else "unemployment_change_2019_24"] = {
            "slope_log_valuation_per_point": round(slope_all / 100, 4), "expected_sign": sign,
            "sign_as_expected": (slope_all > 0) == (sign > 0), "mae": round(mean(e1.values()), 4),
            "mean_improvement": round(m, 4), "se_state_clustered": round(se, 4),
            "beats_baseline_by_one_se": m > se and (slope_all > 0) == (sign > 0)}
    (ROOT / "validation/cost_labour_validation.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
