"""Demand layer: observable absorption target and the unemployment test (E-029, E-030; D-048).

What:   Target (E-029): for counties that added at least 1% and 200 homes between the ACS 2017–2021 and 2020–2024
        5-year estimates, absorption = Δ occupied homes ÷ Δ housing units (the share of added homes that filled).
        Baseline: the current demand form, absorption ≈ a + b·available vacancy (2017–21) + c·job decline
        (QCEW, annual rate 2016–21), fitted by least squares. Candidates (E-030), each added alone: unemployment rate
        2021, its change 2016–21, labour-force growth 2016–21 (BLS LAUS), labour-force participation 2021 (labour
        force ÷ population 16+, Census estimates). Hide-one-state: fit without a state, estimate its counties.
Why:    Unemployment enters the model only if it improves held-out accuracy beyond job growth (one-SE rule).
Inputs: data/processed/{acs5_housing, acs5_housing_2021, qcew_county_annual, laus_county_annual,
        population_county_age_sex}.parquet; locked counties (crossval family demand) are held out.
Output: validation/demand_validation.json
Usage:  uv run python -m pipeline.demand_validation
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean, median

import polars as pl

from pipeline import crossval

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data/processed"


def ols(X: list[list[float]], y: list[float]) -> list[float]:
    """Least squares via normal equations (small k), with an intercept column already in X."""
    k = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * t for r, t in zip(X, y)) for i in range(k)]
    for i in range(k):  # Gauss-Jordan
        piv = max(range(i, k), key=lambda r: abs(A[r][i]))
        A[i], A[piv], b[i], b[piv] = A[piv], A[i], b[piv], b[i]
        d = A[i][i] or 1e-12
        A[i] = [v / d for v in A[i]]; b[i] /= d
        for r in range(k):
            if r != i:
                f = A[r][i]
                A[r] = [x - f * z for x, z in zip(A[r], A[i])]; b[r] -= f * b[i]
    return b


def build() -> list[dict]:
    a24 = pl.read_parquet(P / "acs5_housing.parquet").select("geoid", "housing_units", "occupied")
    a21 = pl.read_parquet(P / "acs5_housing_2021.parquet").filter(pl.col("summary_level") == "050").select(
        "geoid", hu21="occupancy_total", occ21="occupied", rent21="vacant_for_rent", sale21="vacant_for_sale")
    q = pl.read_parquet(P / "qcew_county_annual.parquet").filter(pl.col("year").is_in([2016, 2021]))
    q = q.pivot(on="year", index="geoid", values="employment").rename({"2016": "jobs16", "2021": "jobs21"})
    l = pl.read_parquet(P / "laus_county_annual.parquet").filter(pl.col("year").is_in([2016, 2021]))
    lf = l.pivot(on="year", index="geoid", values=["labor_force", "unemployment_rate_pct"])
    pop = (pl.read_parquet(P / "population_county_age_sex.parquet").filter(pl.col("year") == 2021, pl.col("age") >= 16)
           .group_by("geoid").agg(pop16=pl.col("population").sum()))
    d = (a24.join(a21, on="geoid").join(q, on="geoid").join(lf, on="geoid").join(pop, on="geoid")
         .with_columns(d_hu=pl.col("housing_units") - pl.col("hu21"), d_occ=pl.col("occupied") - pl.col("occ21"))
         .filter(pl.col("d_hu") >= 200, pl.col("d_hu") >= 0.01 * pl.col("hu21"), ~pl.col("geoid").str.starts_with("09")))
    rows = []
    for r in d.iter_rows(named=True):
        if not (r["jobs16"] and r["jobs21"] and r["labor_force_2016"] and r["labor_force_2021"] and r["pop16"]):
            continue
        avail = (r["rent21"] + r["sale21"]) / max(1, r["occ21"] + r["rent21"] + r["sale21"])
        jg = (r["jobs21"] / r["jobs16"]) ** (1 / 5) - 1
        rows.append({
            "geoid": r["geoid"], "state": r["geoid"][:2],
            "y": max(-0.5, min(2.0, r["d_occ"] / r["d_hu"])),
            "vacancy": avail, "job_decline": max(0.0, -jg),
            "unemployment_rate_2021": r["unemployment_rate_pct_2021"] / 100,
            "unemployment_change_2016_21": (r["unemployment_rate_pct_2021"] - r["unemployment_rate_pct_2016"]) / 100,
            "labour_force_growth_2016_21": (r["labor_force_2021"] / r["labor_force_2016"]) ** (1 / 5) - 1,
            "participation_2021": r["labor_force_2021"] / r["pop16"],
        })
    return rows


def hide_one_state(rows: list[dict], feats: list[str]) -> dict[str, float]:
    err = {}
    for st in sorted({r["state"] for r in rows}):
        train = [r for r in rows if r["state"] != st]
        beta = ols([[1.0, *(r[f] for f in feats)] for r in train], [r["y"] for r in train])
        for r in rows:
            if r["state"] == st:
                err[r["geoid"]] = abs(r["y"] - (beta[0] + sum(b * r[f] for b, f in zip(beta[1:], feats))))
    return err


def main() -> int:
    rows = build()
    crossval.lock({"demand": [r["geoid"] for r in rows]})
    tune = crossval.tuning(rows, "demand")
    base = ["vacancy", "job_decline"]
    e0 = hide_one_state(tune, base)
    full0 = ols([[1.0, *(r[f] for f in base)] for r in tune], [r["y"] for r in tune])
    expected = {"unemployment_rate_2021": -1, "unemployment_change_2016_21": -1, "labour_force_growth_2016_21": 1, "participation_2021": 1}
    out = {"description": __doc__.split("\n\n")[0], "counties_tuning": len(tune), "counties_locked": len(rows) - len(tune),
           "target": {"median": round(median(r["y"] for r in tune), 3), "p10": round(sorted(r["y"] for r in tune)[len(tune) // 10], 3),
                      "p90": round(sorted(r["y"] for r in tune)[9 * len(tune) // 10], 3)},
           "baseline": {"features": base, "coefficients": [round(x, 4) for x in full0], "hide_one_state_mae": round(mean(e0.values()), 4)},
           "candidates": {}}
    for f, sign in expected.items():
        e1 = hide_one_state(tune, base + [f])
        beta = ols([[1.0, *(r[g] for g in base + [f])] for r in tune], [r["y"] for r in tune])
        diff = {g: e0[g] - e1[g] for g in e0}
        m = mean(diff.values())
        se = math.sqrt(sum((x - m) ** 2 for x in diff.values()) / (len(diff) - 1) / len(diff))
        by_state = {}
        for g, x in diff.items():
            by_state.setdefault(g[:2], []).append(x)
        sm = [mean(v) for v in by_state.values()]
        se_cl = math.sqrt(sum((x - mean(sm)) ** 2 for x in sm) / (len(sm) - 1) / len(sm))
        out["candidates"][f] = {
            "coefficient": round(beta[-1], 4), "expected_sign": sign, "sign_as_expected": (beta[-1] > 0) == (sign > 0),
            "hide_one_state_mae": round(mean(e1.values()), 4), "mean_improvement": round(m, 4),
            "se_county": round(se, 4), "se_state_clustered": round(se_cl, 4),
            "beats_baseline_by_one_se": m > se_cl and (beta[-1] > 0) == (sign > 0),
        }
    out["not_testable"] = {"participation change 2016–21": "population by age 16+ is held only for 2020–2025"}
    (ROOT / "validation/demand_validation.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
