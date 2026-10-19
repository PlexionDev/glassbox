"""Baseline credit and demand channel (E-044): how county permits respond to jobs, labour force and lending standards.

What:   Panel of counties, years 2006–2019: Δlog(1 + permits) in year t regressed on the county's job growth in t
        (BLS QCEW), its labour-force growth in t (BLS LAUS), and the national net percentage of banks tightening
        standards on construction lending in t − 1 (Fed SLOOS, tightening_net_pct / 100). Counties averaging at least
        20 permits a year; yearly changes capped at ±1.5 log points; state-clustered standard errors.
        Held-out tests: (1) leave-one-block-out over 3-year blocks within 2006–2019; (2) a final fit on 2006–2019
        scored once on 2020–2024. The comparison is an intercept-only model ("no channel": the baseline's own
        assumption that permits hold their level, plus the average drift).
Why:    Without this channel the baseline cannot fall in a recession (E-043). The fitted elasticities set the
        baseline condition parameters and their ranges (±2 SE).
Inputs: data/processed/{permits_county_annual, qcew_county_annual, laus_county_annual, credit_tightening_annual}.parquet
Output: validation/baseline_channels.json
Usage:  uv run python -m pipeline.baseline_channels
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data/processed"
FEATS = ["job_growth", "lf_growth", "tightening_lag"]
BLOCKS = [(2006, 2008), (2009, 2011), (2012, 2014), (2015, 2017), (2018, 2019)]


def panel() -> pl.DataFrame:
    p = (read_county_permits(P / "permits_county_annual.parquet").select(  # sealed county-years dropped (D-087)
         "geoid", "year", pl.col("units_total").cast(pl.Float64).alias("permits"))
         .sort("geoid", "year").with_columns(dy=(pl.col("permits").log1p() - pl.col("permits").log1p().shift(1)).over("geoid")))
    q = (pl.read_parquet(P / "qcew_county_annual.parquet").select("geoid", "year", "employment").sort("geoid", "year")
         .with_columns(job_growth=(pl.col("employment") / pl.col("employment").shift(1) - 1).over("geoid")))
    l = (pl.read_parquet(P / "laus_county_annual.parquet").select("geoid", "year", "labor_force").sort("geoid", "year")
         .with_columns(lf_growth=(pl.col("labor_force") / pl.col("labor_force").shift(1) - 1).over("geoid")))
    c = pl.read_parquet(P / "credit_tightening_annual.parquet").select((pl.col("year") + 1).alias("year"), (pl.col("tightening_net_pct") / 100).alias("tightening_lag"))
    mean_permits = p.filter(pl.col("year").is_between(2006, 2024)).group_by("geoid").agg(m=pl.col("permits").mean())
    d = (p.join(q, on=["geoid", "year"]).join(l, on=["geoid", "year"]).join(c, on="year").join(mean_permits, on="geoid")
         .filter(pl.col("m") >= 20).drop_nulls(["dy", "job_growth", "lf_growth", "tightening_lag"])
         .with_columns(pl.col("dy").clip(-1.5, 1.5), pl.col("job_growth").clip(-0.3, 0.3), pl.col("lf_growth").clip(-0.3, 0.3),
                       state=pl.col("geoid").str.slice(0, 2)))
    return d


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


def fit(rows: list[dict], feats: list[str]) -> list[float]:
    return ols([[1.0, *(r[f] for f in feats)] for r in rows], [r["dy"] for r in rows])


def clustered_se(rows: list[dict], feats: list[str], beta: list[float]) -> list[float]:
    """State-clustered sandwich standard errors."""
    X = [[1.0, *(r[f] for f in feats)] for r in rows]
    k = len(beta)
    XtX = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    inv = _inv(XtX)
    meat = [[0.0] * k for _ in range(k)]
    by: dict[str, list[float]] = {}
    for x, r in zip(X, rows):
        e = r["dy"] - sum(b * v for b, v in zip(beta, x))
        s = by.setdefault(r["state"], [0.0] * k)
        for i in range(k):
            s[i] += x[i] * e
    for s in by.values():
        for i in range(k):
            for j in range(k):
                meat[i][j] += s[i] * s[j]
    V = _mul(_mul(inv, meat), inv)
    g = len(by)
    return [math.sqrt(max(0.0, V[i][i] * g / (g - 1))) for i in range(k)]


def _inv(M: list[list[float]]) -> list[list[float]]:
    n = len(M)
    A = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(M)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(A[r][i]))
        A[i], A[piv] = A[piv], A[i]
        dv = A[i][i]
        A[i] = [v / dv for v in A[i]]
        for r in range(n):
            if r != i:
                f = A[r][i]; A[r] = [x - f * z for x, z in zip(A[r], A[i])]
    return [row[n:] for row in A]


def _mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(len(B))) for j in range(len(B[0]))] for i in range(len(A))]


def paired(rows: list[dict], e0: list[float], e1: list[float]) -> dict:
    by: dict[str, list[float]] = {}
    for r, a, b in zip(rows, e0, e1):
        by.setdefault(r["state"], []).append(abs(a) - abs(b))
    sm = [sum(v) / len(v) for v in by.values()]
    mu = sum(sm) / len(sm)
    se = math.sqrt(sum((x - mu) ** 2 for x in sm) / (len(sm) - 1) / len(sm))
    return {"mean_abs_improvement": round(mu, 4), "se_state_clustered": round(se, 4)}


def predict(beta: list[float], r: dict, feats: list[str]) -> float:
    return beta[0] + sum(b * r[f] for b, f in zip(beta[1:], feats))


def main() -> int:
    d = panel()
    train = [r for r in d.filter(pl.col("year").is_between(2006, 2019)).iter_rows(named=True)]
    test = [r for r in d.filter(pl.col("year").is_between(2020, 2024)).iter_rows(named=True)]
    beta = fit(train, FEATS)
    se = clustered_se(train, FEATS, beta)
    # (1) leave-one-block-out within 2006–2019
    rows_cv, e0, e1 = [], [], []
    for lo, hi in BLOCKS:
        tr = [r for r in train if not lo <= r["year"] <= hi]
        ho = [r for r in train if lo <= r["year"] <= hi]
        b1, b0 = fit(tr, FEATS), fit(tr, [])
        for r in ho:
            rows_cv.append(r); e1.append(r["dy"] - predict(b1, r, FEATS)); e0.append(r["dy"] - b0[0])
    cv = paired(rows_cv, e0, e1)
    by_block = {}
    for lo, hi in BLOCKS:
        idx = [i for i, r in enumerate(rows_cv) if lo <= r["year"] <= hi]
        by_block[f"{lo}-{hi}"] = {"mae_no_channel": round(sum(abs(e0[i]) for i in idx) / len(idx), 4), "mae_channel": round(sum(abs(e1[i]) for i in idx) / len(idx), 4)}
    # (2) final: fit on 2006–2019, score once on 2020–2024
    b0 = fit(train, [])
    f0 = [r["dy"] - b0[0] for r in test]
    f1 = [r["dy"] - predict(beta, r, FEATS) for r in test]
    final = paired(test, f0, f1) | {"mae_no_channel": round(sum(map(abs, f0)) / len(f0), 4), "mae_channel": round(sum(map(abs, f1)) / len(f1), 4)}
    # Implied recession effect on a county's permits after 2 years: jobs −1%/yr, labour force −0.5%/yr, tightening +60 points.
    rec = 2 * (beta[1] * -0.01 + beta[2] * -0.005 + beta[3] * 0.60)
    out = {"description": __doc__.split("\n\n")[0], "train_rows": len(train), "train_counties": len({r["geoid"] for r in train}),
           "test_rows_2020_2024": len(test),
           "coefficients": {n: {"estimate": round(b, 4), "se_state_clustered": round(s, 4), "t": round(b / s, 2) if s else None}
                            for n, b, s in zip(["intercept", *FEATS], beta, se)},
           "held_out_blocks_2006_2019": cv | {"by_block": by_block},
           "final_2020_2024": final,
           "implied_log_change_two_years_recession": round(rec, 3), "implied_change_pct": round(math.exp(rec) - 1, 3)}
    (ROOT / "validation/baseline_channels.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


# --- E-154 (D-206): the SLOOS definitional break. The October 2013 survey split the commercial real estate questions
# (Board notice of 2014-02-21); the construction and land development series starts 2013:Q4. Lag year <= 2012 reads the
# old combined series, >= 2014 the new one; lag year 2013 mixes three old quarters and one new, so it is left out of the
# fit and given the quarter-weighted coefficient (3/4 old, 1/4 new) when scored.
BREAK_LAG_YEAR = 2013
FEATS_BREAK = ["job_growth", "lf_growth", "tl_old", "tl_new"]


def with_break(r: dict) -> dict:
    lag = r["year"] - 1
    w_new = 0.0 if lag < BREAK_LAG_YEAR else 1.0 if lag > BREAK_LAG_YEAR else 0.25
    return r | {"tl_old": r["tightening_lag"] * (1 - w_new), "tl_new": r["tightening_lag"] * w_new, "mixed": lag == BREAK_LAG_YEAR}


def main_break() -> int:
    d = panel()
    train = [with_break(r) for r in d.filter(pl.col("year").is_between(2006, 2019)).iter_rows(named=True)]
    test = [with_break(r) for r in d.filter(pl.col("year").is_between(2020, 2024)).iter_rows(named=True)]
    fit_rows = [r for r in train if not r["mixed"]]
    rows_cv, e_cur, e_brk = [], [], []
    for lo, hi in BLOCKS:
        ho = [r for r in train if lo <= r["year"] <= hi]
        b_cur = fit([r for r in train if not lo <= r["year"] <= hi], FEATS)
        b_brk = fit([r for r in fit_rows if not lo <= r["year"] <= hi], FEATS_BREAK)
        for r in ho:
            rows_cv.append(r); e_cur.append(r["dy"] - predict(b_cur, r, FEATS)); e_brk.append(r["dy"] - predict(b_brk, r, FEATS_BREAK))
    cv = paired(rows_cv, e_cur, e_brk)  # positive = the break-explicit fit has smaller absolute errors
    b_cur, b_brk = fit(train, FEATS), fit(fit_rows, FEATS_BREAK)
    se_brk = clustered_se(fit_rows, FEATS_BREAK, b_brk)
    # The tightening terms are one national value per year (tl_new: 5 lag years, 2014-2018), so state clustering ignores
    # year-common shocks: report year-clustered SEs beside them.
    se_brk_year = clustered_se([r | {"state": str(r["year"])} for r in fit_rows], FEATS_BREAK, b_brk)
    f_cur = [r["dy"] - predict(b_cur, r, FEATS) for r in test]
    f_brk = [r["dy"] - predict(b_brk, r, FEATS_BREAK) for r in test]
    final = paired(test, f_cur, f_brk)
    mae = lambda e: round(sum(map(abs, e)) / len(e), 4)
    no_worse = lambda x: x["mean_abs_improvement"] >= -x["se_state_clustered"]
    out = {"experiment": "E-154", "decision": "D-206",
           "break": "October 2013 survey (CRE questions split; construction and land development series from 2013:Q4; Board notice 2014-02-21)",
           "net_tightening_use": "flow regressor of yearly permit growth (never a level); the stress path sums its growth effects",
           "current": {"coefficients": dict(zip(["intercept", *FEATS], [round(x, 4) for x in b_cur])), "mae_block_cv": mae(e_cur), "mae_2020_2024": mae(f_cur)},
           "masked_states": "the fit panel includes every state's county inputs, as the production channel fit does (an input fit, D-157 permits it); no masked output is read",
           "break_explicit": {"coefficients": {n: {"estimate": round(b, 4), "se_state_clustered": round(s, 4), "se_year_clustered": round(y, 4)}
                                               for n, b, s, y in zip(["intercept", *FEATS_BREAK], b_brk, se_brk, se_brk_year)},
                              "identification": "tl_new rests on 5 national values (lag years 2014-2018): weakly identified; its sign is not established",
                              "rows_left_out_mixed_2013": sum(r["mixed"] for r in train), "mae_block_cv": mae(e_brk), "mae_2020_2024": mae(f_brk)},
           "paired_block_cv": cv, "paired_2020_2024": final,
           "paired_year_clustered_reported_only": {k: {"mean_abs_improvement": x["mean_abs_improvement"], "se_year_clustered": x["se_state_clustered"]}
                                                   for k, x in (("block_cv", paired([r | {"state": str(r["year"])} for r in rows_cv], e_cur, e_brk)),
                                                                ("final_2020_2024", paired([r | {"state": str(r["year"])} for r in test], f_cur, f_brk)))},
           "gate_D191": {"block_cv_no_worse": no_worse(cv), "final_no_worse": no_worse(final)}}
    out["verdict"] = "ADOPT" if all(out["gate_D191"].values()) else "KEEP CURRENT"
    (ROOT / "validation/g0").mkdir(exist_ok=True)
    (ROOT / "validation/g0/e154_sloos_break.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main_break() if "--e154" in sys.argv else main())
