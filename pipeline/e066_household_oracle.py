"""E-066 diagnostic: would household growth fix the baseline's low bias even with perfect foresight?

What:   Takes the production baseline's leave-one-origin-out back-test rows (cli/baseline-backtest.ts benchmark command
        with --rows yes --row-decimals 3 --annual-rows; eight origins, sealed county-years already dropped at load)
        and scales each county's p10, p50, p90 and annual medians by exp(k x H), where H is half the county's
        2010 -> 2020 census log change in occupied units (households), i.e. a five-year household change. k is one
        national constant (no intercept), fitted by minimising mean absolute log error on the origins whose five-year
        outcome windows do not overlap the scored origin (the E-058 pools); each origin is scored with its own k.
Why:    The as-of D-062 inputs (population by age and migration residuals ending at each origin) are not in the repo
        for any back-test origin, so the eligible version of E-066 cannot be run. This ORACLE uses census counts that
        were unknown at every origin, so it can never be adopted; it bounds what household growth could do.
Rule:   E-066 as pre-registered: (a) |pooled median signed log error| falls by more than one state-block bootstrap SE;
        (b) beats each of avg5, last3, last1 and drift on mean absolute log error by more than one SE clustered by
        state; (c) 80% interval score not worse than production's by more than one SE clustered by state.
Usage:  uv run python -m pipeline.e066_household_oracle --rows outputs/e066/prod_loo_annual.json \
            --out validation/experiments/e066/oracle_result.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

import polars as pl

OCC = Path("data/processed/decennial_occupancy_county.parquet")
BENCH = ("avg5", "last3", "last1", "drift")
GRID = [round(-2 + 0.01 * i, 2) for i in range(1201)]  # -2.00 .. +10.00
H_YEARS = 5


def log_err(actual: float, est: float) -> float:
    return math.log((actual + 1) / (max(0.0, est) + 1))


def interval_score(actual: float, lo: float, hi: float, alpha: float = 0.2) -> float:
    y, l, u = math.log1p(actual), math.log1p(max(0.0, lo)), math.log1p(max(0.0, hi))
    return (u - l) + (2 / alpha) * max(0.0, l - y) + (2 / alpha) * max(0.0, y - u)


def med(x) -> float:
    """Upper-middle median, the convention of cli/baseline-backtest.ts med."""
    v = sorted(x)
    return v[len(v) // 2]


def clustered_mean(d: list[float], clusters: list[str]) -> dict:
    """Same estimator as model/src/forecastEval.ts clusteredMean."""
    n = len(d)
    mean = sum(d) / n
    g: dict[str, float] = defaultdict(float)
    for x, c in zip(d, clusters):
        g[c] += x - mean
    G = len(g)
    se = math.sqrt(G / (G - 1) * sum(v * v for v in g.values())) / n if G > 1 else math.nan
    return {"mean": round(mean, 4), "se_clustered_by_state": round(se, 4), "states": G, "n": n}


def household_change() -> tuple[dict[str, float], int]:
    occ = pl.read_parquet(OCC).select("geoid", "year", "occupied")
    w = occ.pivot(on="year", index="geoid", values="occupied")
    out = {}
    for g, a, b in zip(w["geoid"], w["2010"], w["2020"]):
        if a and b and a > 0 and b > 0:
            out[g] = 0.5 * math.log(b / a)  # five-year log household change (half the decade)
    return out, len(out)


def fit_k(rows: list[dict], H: dict[str, float]) -> float:
    """Grid k minimising mean absolute log error over the fit rows (ties: the first, i.e. smallest, k)."""
    df = pl.DataFrame({"a": [float(r["a"]) for r in rows], "m": [float(r["m"]) for r in rows],
                       "h": [H.get(r["g"], 0.0) for r in rows]})
    best, best_k = math.inf, 0.0
    for k in GRID:
        s = df.select(((pl.col("a") + 1).log() - (pl.col("m") * (pl.col("h") * k).exp() + 1).log()).abs().sum()).item()
        if s < best - 1e-9:
            best, best_k = s, k
    return best_k


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=2000)
    a = ap.parse_args()
    src = json.loads(Path(a.rows).read_text())
    rows = src["rows"]
    H, n_h = household_change()
    origins = sorted({r["o"] for r in rows})
    pools = {o: [p for p in origins if abs(p - o) >= H_YEARS] for o in origins}
    by_o = defaultdict(list)
    for r in rows:
        by_o[r["o"]].append(r)
    ks = {o: fit_k([r for p in pools[o] for r in by_o[p]], H) for o in origins}
    k_all = fit_k(rows, H)  # in-sample, reported only

    cand = []
    for r in rows:
        f = math.exp(ks[r["o"]] * H.get(r["g"], 0.0))
        cand.append({**r, "m": r["m"] * f, "p10": r["p10"] * f, "p90": r["p90"] * f, "ym": [y * f for y in r["ym"]]})
    st = [r["s"] for r in rows]
    e_prod = [log_err(r["a"], r["m"]) for r in rows]
    e_cand = [log_err(r["a"], r["m"]) for r in cand]

    def table(rs: list[dict], e: list[float]) -> dict:
        cov = [1 if r["p10"] <= r["a"] <= r["p90"] else 0 for r in rs]
        return {"mean_abs_log_error": round(statistics.fmean(abs(x) for x in e), 4),
                "bias_median_signed": round(med(e), 4),
                "interval_score_80": round(statistics.fmean(interval_score(r["a"], r["p10"], r["p90"]) for r in rs), 4),
                "coverage_80": round(statistics.fmean(cov), 4)}

    bench = {b: round(statistics.fmean(abs(log_err(r["a"], r[b])) for r in rows), 4) for b in BENCH}
    vs = {}
    for label, rs in (("production", rows), ("oracle", cand)):
        vs[label] = {}
        for b in BENCH:
            d = [abs(log_err(r["a"], r[b])) - abs(log_err(r["a"], r["m"])) for r in rs]
            cm = clustered_mean(d, st)
            cm["beats_by_more_than_one_se"] = cm["mean"] > cm["se_clustered_by_state"]
            vs[label][b] = cm

    # (a) bias: bootstrap over states of |median prod| - |median cand|
    by_state = defaultdict(list)
    for i, s in enumerate(st):
        by_state[s].append(i)
    keys = sorted(by_state)
    rng = random.Random(66)
    red = []
    for _ in range(a.reps):
        idx = [i for _k in keys for i in by_state[keys[rng.randrange(len(keys))]]]
        red.append(abs(med(e_prod[i] for i in idx)) - abs(med(e_cand[i] for i in idx)))
    red.sort()
    point = abs(med(e_prod)) - abs(med(e_cand))
    se_red = statistics.stdev(red)
    crit_a = {"reduction": round(point, 4), "bootstrap_se": round(se_red, 4),
              "bootstrap_ci95": [round(red[int(0.025 * a.reps)], 4), round(red[int(0.975 * a.reps) - 1], 4)],
              "passes": point > se_red}
    crit_b = {b: vs["oracle"][b]["beats_by_more_than_one_se"] for b in BENCH}
    d_is = [interval_score(c["a"], c["p10"], c["p90"]) - interval_score(r["a"], r["p10"], r["p90"]) for r, c in zip(rows, cand)]
    is_cm = clustered_mean(d_is, st)
    crit_c = {**is_cm, "passes": is_cm["mean"] <= is_cm["se_clustered_by_state"]}
    d_mae = [abs(c) - abs(p) for p, c in zip(e_prod, e_cand)]
    d_cov = [(1 if c["p10"] <= c["a"] <= c["p90"] else 0) - (1 if r["p10"] <= r["a"] <= r["p90"] else 0) for r, c in zip(rows, cand)]

    def bias_cuts(rs: list[dict]) -> dict:
        hz, th = defaultdict(list), defaultdict(list)
        for r in rs:
            for h in range(H_YEARS):
                e = log_err(r["ya"][h], r["ym"][h])
                hz[h + 1].append(e)
                th[(r["t"], h + 1)].append(e)
        five = defaultdict(list)
        for r in rs:
            five[r["t"]].append(log_err(r["a"], r["m"]))
        org = defaultdict(list)
        for r in rs:
            org[r["o"]].append(log_err(r["a"], r["m"]))
        return {"by_horizon_year_annual": {h: round(med(v), 3) for h, v in sorted(hz.items())},
                "by_type_horizon_year_annual": {t: {h: round(med(th[(t, h)]), 3) for h in range(1, 6)} for t in ("rural", "suburban", "urban")},
                "by_type_five_year_total": {t: round(med(v), 3) for t, v in sorted(five.items())},
                "by_origin": {o: round(med(v), 3) for o, v in sorted(org.items())}}

    hs = [H[r["g"]] for r in rows if r["g"] in H]
    out = {
        "description": "E-066 ORACLE diagnostic (never eligible for adoption): production leave-one-origin-out rows scaled by exp(k x H), H = half the 2010->2020 census log change in occupied units; k fitted leave-one-origin-out. Uses census counts unknown at every origin.",
        "rows_file": a.rows, "rows_settings_calibration": src["settings"].get("calibration"),
        "sealed_excluded": src["settings"].get("sealed_excluded"),
        "counties_with_H": n_h, "rows": len(rows), "rows_without_H_set_to_0": sum(1 for r in rows if r["g"] not in H),
        "H_quantiles_p10_p50_p90": [round(x, 4) for x in statistics.quantiles(hs, n=10)[::4]],
        "k_by_scored_origin": {o: {"k": ks[o], "fit_origins": pools[o]} for o in origins},
        "k_in_sample_all_origins_reported_only": k_all,
        "production": table(rows, e_prod), "oracle": table(cand, e_cand),
        "benchmarks_mean_abs_log_error": bench,
        "benchmark_minus_forecaster_mae": vs,
        "paired_oracle_minus_production": {"abs_log_error": clustered_mean(d_mae, st), "interval_score_80": is_cm, "coverage_80": clustered_mean(d_cov, st)},
        "rule": {"a_bias_reduction": crit_a, "b_beats_each_benchmark_by_one_se": crit_b, "c_interval_score_not_worse_than_one_se": crit_c,
                 "all_hold": crit_a["passes"] and all(crit_b.values()) and crit_c["passes"]},
        "bias_production": bias_cuts(rows), "bias_oracle": bias_cuts(cand),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: out[k] for k in ("k_by_scored_origin", "production", "oracle", "rule")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
