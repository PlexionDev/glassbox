"""Demand layer: absorption on the 2010 and 2020 censuses, with unemployment retested (E-033; D-048, D-066).

What:   Target: absorption = Δ occupied homes 2010→2020 (census redistricting counts, exact) ÷ homes permitted
        2010–2019 (Census BPS), for counties that permitted at least 200 homes. Inputs, all from before 2010:
        vacancy rate 2010 (census: vacant ÷ housing units — includes seasonal homes), job decline 2005–10 (QCEW,
        annual rate), and the candidates unemployment rate 2010, its change 2005–10 and labour-force growth 2005–10
        (BLS LAUS). Each county is compared with the other counties of its own state (leave-one-out state mean, for
        the target and every input), which removes state-wide trends; slopes are fitted on the other states
        (hide-one-state); errors are absolute deviations, with state-clustered standard errors.
Why:    E-029's target (overlapping ACS windows) was unusable; this one is exact and non-overlapping. Unemployment
        enters the demand layer only if it beats job growth by more than one SE with the expected sign, and only
        if the baseline's own signs match the model (E-033 rule).
Inputs: data/processed/{decennial_occupancy_county, permits_county_annual, qcew_county_annual,
        laus_county_annual}.parquet; locked demand counties (crossval) held out.
Output: validation/demand_validation_decennial.json
Usage:  uv run python -m pipeline.demand_validation_decennial
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean, median

import polars as pl

from pipeline import crossval
from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data/processed"


def build() -> list[dict]:
    occ = pl.read_parquet(P / "decennial_occupancy_county.parquet").pivot(on="year", index="geoid", values=["housing_units", "occupied", "vacant"])
    perm = (read_county_permits(P / "permits_county_annual.parquet").filter(  # sealed county-years dropped (D-087)
            pl.col("year").is_between(2010, 2019))
            .group_by("geoid").agg(permits=pl.col("units_total").sum(), years=pl.len()))
    q = pl.read_parquet(P / "qcew_county_annual.parquet").filter(pl.col("year").is_in([2005, 2010])).pivot(on="year", index="geoid", values="employment")
    l = pl.read_parquet(P / "laus_county_annual.parquet").filter(pl.col("year").is_in([2005, 2010])).pivot(on="year", index="geoid", values=["labor_force", "unemployment_rate_pct"])
    d = occ.join(perm, on="geoid").join(q, on="geoid").join(l, on="geoid").filter(pl.col("years") == 10, pl.col("permits") >= 200)
    rows = []
    for r in d.iter_rows(named=True):
        need = [r["2005"], r["2010"], r["labor_force_2005"], r["labor_force_2010"], r["unemployment_rate_pct_2005"], r["unemployment_rate_pct_2010"], r["housing_units_2010"]]
        if any(x in (None, 0) for x in need[:5]) or r["unemployment_rate_pct_2010"] is None:
            continue
        jg = (r["2010"] / r["2005"]) ** (1 / 5) - 1
        rows.append({
            "geoid": r["geoid"], "state": r["geoid"][:2],
            "y": max(-0.5, min(3.0, (r["occupied_2020"] - r["occupied_2010"]) / r["permits"])),
            "vacancy": r["vacant_2010"] / r["housing_units_2010"],
            "job_decline": max(0.0, -jg),
            "unemployment_rate_2010": r["unemployment_rate_pct_2010"] / 100,
            "unemployment_change_2005_10": (r["unemployment_rate_pct_2010"] - r["unemployment_rate_pct_2005"]) / 100,
            "labour_force_growth_2005_10": (r["labor_force_2010"] / r["labor_force_2005"]) ** (1 / 5) - 1,
        })
    return rows


def within(rows: list[dict], key: str) -> dict[str, float]:
    """Deviation from the mean of the other counties in the same state (leave-one-out)."""
    by = {}
    for r in rows:
        by.setdefault(r["state"], []).append(r)
    out = {}
    for r in rows:
        o = [x[key] for x in by[r["state"]] if x["geoid"] != r["geoid"]]
        out[r["geoid"]] = r[key] - mean(o)
    return out


def ols(X: list[list[float]], y: list[float]) -> list[float]:
    k = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * t for r, t in zip(X, y)) for i in range(k)]
    for i in range(k):
        piv = max(range(i, k), key=lambda r: abs(A[r][i]))
        A[i], A[piv], b[i], b[piv] = A[piv], A[i], b[piv], b[i]
        dv = A[i][i] or 1e-12
        A[i] = [v / dv for v in A[i]]; b[i] /= dv
        for r in range(k):
            if r != i:
                f = A[r][i]; A[r] = [x - f * z for x, z in zip(A[r], A[i])]; b[r] -= f * b[i]
    return b


def main() -> int:
    rows = build()
    crossval.lock({"demand": [r["geoid"] for r in rows]})
    tune = crossval.tuning(rows, "demand")
    by = {}
    for r in tune:
        by.setdefault(r["state"], []).append(r)
    tune = [r for r in tune if len(by[r["state"]]) >= 3]
    feats_all = ["vacancy", "job_decline", "unemployment_rate_2010", "unemployment_change_2005_10", "labour_force_growth_2005_10"]
    dev = {k: within(tune, k) for k in ["y", *feats_all]}

    def hide_one_state(feats: list[str]) -> tuple[dict[str, float], list[float]]:
        err = {}
        for st in sorted({r["state"] for r in tune}):
            tr = [r for r in tune if r["state"] != st]
            beta = ols([[dev[f][r["geoid"]] for f in feats] for r in tr], [dev["y"][r["geoid"]] for r in tr])
            for r in tune:
                if r["state"] == st:
                    err[r["geoid"]] = abs(dev["y"][r["geoid"]] - sum(b * dev[f][r["geoid"]] for b, f in zip(beta, feats)))
        full = ols([[dev[f][r["geoid"]] for f in feats] for r in tune], [dev["y"][r["geoid"]] for r in tune])
        return err, full

    base = ["vacancy", "job_decline"]
    e0, b0 = hide_one_state(base)
    out = {"description": __doc__.split("\n\n")[0], "counties_tuning": len(tune), "counties_locked": len(rows) - len(crossval.tuning(rows, "demand")),
           "states": len({r["state"] for r in tune}),
           "target": {"median": round(median(r["y"] for r in tune), 3), "p10": round(sorted(r["y"] for r in tune)[len(tune) // 10], 3),
                      "p90": round(sorted(r["y"] for r in tune)[9 * len(tune) // 10], 3)},
           "baseline": {"features": base, "slopes_within_state": [round(x, 3) for x in b0],
                        "signs_match_model": b0[0] < 0 and b0[1] < 0, "hide_one_state_mae": round(mean(e0.values()), 4),
                        "no_input_mae": round(mean(abs(dev["y"][r["geoid"]]) for r in tune), 4)},
           "candidates": {}}
    for f, sign in (("unemployment_rate_2010", -1), ("unemployment_change_2005_10", -1), ("labour_force_growth_2005_10", 1)):
        e1, b1 = hide_one_state(base + [f])
        diff = {g: e0[g] - e1[g] for g in e0}
        bys = {}
        for g, x in diff.items():
            bys.setdefault(g[:2], []).append(x)
        sm = [mean(v) for v in bys.values()]
        mu = mean(sm)
        se = math.sqrt(sum((x - mu) ** 2 for x in sm) / (len(sm) - 1) / len(sm))
        ok_sign = (b1[-1] > 0) == (sign > 0)
        out["candidates"][f] = {"slope_within_state": round(b1[-1], 3), "expected_sign": sign, "sign_as_expected": ok_sign,
                                "hide_one_state_mae": round(mean(e1.values()), 4), "mean_improvement_state_weighted": round(mu, 4),
                                "se_state_clustered": round(se, 4), "beats_baseline_by_one_se": mu > se and ok_sign}
    (ROOT / "validation/demand_validation_decennial.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
