"""E-070 (Stage F): County Business Patterns new-housing builder establishment growth as a baseline signal.

What:   fetch   downloads the CBP county files each back-test origin needs (adapters/national/census_cbp_county.py)
                into data/raw_asof/cbp/ (git-ignored; cached).
        build   writes outputs/e070/builders_asof.parquet (year, geoid, naics, est; cells with est >= 3) and
                outputs/e070/signal_asof.parquet (origin, cbp_year, base_year, geoid, E, E_base, S) with
                outputs/e070/provenance.json (URL, bytes, SHA-256 of every raw file).
                S = clip(log((E_X + 1) / (E_{X-3} + 1)), -1, 1), E = establishments in NAICS 236115 + 236116 + 236117,
                X = origin - 2 (the CBP year public on the origin's information date for every origin).
        score   applies the candidate to the production leave-one-origin-out rows (cli/baseline-backtest.ts with
                --loo --rows yes --row-decimals 3 --annual-rows) in the E-067 form: p10, p50, p90 and annual medians
                scaled by exp(k x S), k one national constant fitted on non-overlapping origins only; scores the
                pre-registered one-SE rule and writes validation/experiments/e070/result.json.
Why:    docs/TUNING-PROGRAM.md Stage F, reduced to this one test (freeze criterion 4): keep the signal only if it
        improves held-out accuracy by more than one SE without worsening the ranges.
As-of:  information date of origin Y = 1 June of Y+1 (pipeline/retrocast.py SERIES, permits_county_annual). A CBP
        year is public from the 1st of the month after its release month (census_cbp_county.RELEASE); the code checks
        that every CBP year used is public by its origin's information date.
Usage:  node cli/baseline-backtest.ts --origins 2010,2011,2012,2013,2014,2016,2018,2019 \
            --early-permits data/asof/ca_adu_2017/permits_county_annual.parquet \
            --calibrate-from validation/baseline_backtest.json --loo --rows yes --row-decimals 3 --annual-rows \
            --out outputs/e070/prod_loo_annual.json        (the production rows; identical to E-067's)
        uv run python -m pipeline.e070_cbp_signal fetch
        uv run python -m pipeline.e070_cbp_signal build
        uv run python -m pipeline.e070_cbp_signal score --rows outputs/e070/prod_loo_annual.json \
            --out validation/experiments/e070/result.json
        uv run python -m pipeline.e070_cbp_signal now      (production S from CBP 2023 vs 2020; diagnostic for adoption)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

import polars as pl

from adapters.national import census_cbp_county as cbp
from pipeline.e066_household_oracle import BENCH, GRID, clustered_mean, interval_score, log_err, med
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/cbp"
OUT = ROOT / "outputs/e070"
ORIGINS = (2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019)
PERMITS_PUBLIC_MONTH = 6
LAG = 2          # CBP data year = origin - LAG
SPAN = 3         # growth over SPAN years
CLIP = 1.0
H_YEARS = 5
BENCH_ALL = (*BENCH, "trend10")


def info_date(origin: int) -> dt.date:
    return dt.date(origin + 1, PERMITS_PUBLIC_MONTH, 1)


def cbp_public(year: int) -> dt.date:
    y, m = cbp.RELEASE[year]
    return dt.date(y + (m == 12), m % 12 + 1, 1)


def plan() -> list[dict]:
    out = []
    for o in ORIGINS:
        x = o - LAG
        for y in (x, x - SPAN):
            if cbp_public(y) > info_date(o):
                raise SystemExit(f"origin {o}: CBP {y} public {cbp_public(y)}, after the information date {info_date(o)}")
        nxt = cbp.RELEASE.get(x + 1)
        out.append({"origin": o, "info_date": info_date(o).isoformat(), "cbp_year": x, "base_year": x - SPAN,
                    "cbp_public_from": cbp_public(x).isoformat(),
                    "next_year_public_by_info_date": None if nxt is None else cbp_public(x + 1) <= info_date(o)})
    return out


def years() -> list[int]:
    return sorted({y for p in plan() for y in (p["cbp_year"], p["base_year"])})


def fetch() -> list[dict]:
    RAW.mkdir(parents=True, exist_ok=True)
    recs = []
    for y in years():
        (url, name), = cbp.files({"fetch": {"year": y}})
        dest = RAW / name
        if not dest.exists():
            print(f"  fetching {url}", flush=True)
            download(url, dest, timeout_s=900)
        recs.append({"year": y, "url": url, "file": f"cbp/{name}", "bytes": dest.stat().st_size, "sha256": sha256_of(dest)})
    return recs


def signal(est: pl.DataFrame, x: int, base: int) -> pl.DataFrame:
    tot = est.group_by("year", "geoid").agg(E=pl.col("est").sum())
    a = tot.filter(pl.col("year") == x).select("geoid", "E")
    b = tot.filter(pl.col("year") == base).select("geoid", pl.col("E").alias("E_base"))
    return (a.join(b, on="geoid", how="full", coalesce=True).fill_null(0)
            .with_columns(S=(((pl.col("E") + 1) / (pl.col("E_base") + 1)).log()).clip(-CLIP, CLIP)))


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    p = plan()
    est = pl.concat([cbp.clean(RAW, {"fetch": {"year": y}}) for y in years()])
    est.write_parquet(OUT / "builders_asof.parquet")
    frames = []
    for x in p:
        s = signal(est, x["cbp_year"], x["base_year"])
        frames.append(s.with_columns(origin=pl.lit(x["origin"], dtype=pl.Int32), cbp_year=pl.lit(x["cbp_year"], dtype=pl.Int32),
                                     base_year=pl.lit(x["base_year"], dtype=pl.Int32)))
        x |= {"counties_with_any_builder": s.height, "establishments": int(s["E"].sum()), "establishments_base": int(s["E_base"].sum())}
    sig = pl.concat(frames).select("origin", "cbp_year", "base_year", "geoid", "E", "E_base", "S").sort("origin", "geoid")
    sig.write_parquet(OUT / "signal_asof.parquet")
    log = json.loads((OUT / "fetch_log.json").read_text()) if (OUT / "fetch_log.json").exists() else []
    prov = {"plan": p, "naics": list(cbp.NAICS), "min_est": cbp.MIN_EST, "raw_files": log,
            "outputs": {f.name: sha256_of(f) for f in sorted(OUT.glob("*_asof.parquet"))}}
    (OUT / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    print(json.dumps(p, indent=1))
    return prov


def fit_k(a: list[float], m: list[float], s: list[float]) -> float:
    """Grid k minimising mean absolute log error (ties: the smallest k), as pipeline/e067_household_asof.fit_k."""
    df = pl.DataFrame({"a": a, "m": m, "s": s})
    best, best_k = math.inf, 0.0
    for k in GRID:
        v = df.select(((pl.col("a") + 1).log() - (pl.col("m") * (pl.col("s") * k).exp() + 1).log()).abs().sum()).item()
        if v < best - 1e-9:
            best, best_k = v, k
    return best_k


def cm_raw(d: list[float], clusters: list[str]) -> tuple[float, float]:
    """Unrounded mean and state-clustered SE (same estimator as clustered_mean), for the rule's pass tests."""
    n = len(d)
    mean = sum(d) / n
    g: dict[str, float] = defaultdict(float)
    for x, c in zip(d, clusters):
        g[c] += x - mean
    G = len(g)
    return mean, math.sqrt(G / (G - 1) * sum(v * v for v in g.values())) / n


# Connecticut planning regions (BPS from 2022 on; 09110-09190) have no CBP county before CBP 2022.
def missing_kind(geoid: str) -> str:
    if geoid.endswith("000"):
        return "bps_state_unallocated"
    if geoid.startswith("09") and "110" <= geoid[2:] <= "190":
        return "connecticut_planning_region"
    return "county_without_builder_cell_ge3_in_either_year"


def covered(r: dict) -> int:
    return 1 if r["p10"] <= r["a"] <= r["p90"] else 0


def without_origin(rows: list[dict], sv: list[float], drop: int) -> dict:
    """Post-hoc sensitivity (outside the rule): origin `drop` removed from scoring and from every fit pool."""
    keep = [i for i, r in enumerate(rows) if r["o"] != drop]
    origins = sorted({rows[i]["o"] for i in keep})
    pools = {o: [p for p in origins if abs(p - o) >= H_YEARS] for o in origins}
    ks = {o: fit_k([float(rows[i]["a"]) for i in keep if rows[i]["o"] in pools[o]], [float(rows[i]["m"]) for i in keep if rows[i]["o"] in pools[o]],
                   [sv[i] for i in keep if rows[i]["o"] in pools[o]]) for o in origins}
    d = [abs(log_err(rows[i]["a"], rows[i]["m"] * math.exp(ks[rows[i]["o"]] * sv[i]))) - abs(log_err(rows[i]["a"], rows[i]["m"])) for i in keep]
    m, se = cm_raw(d, [rows[i]["s"] for i in keep])
    return {"dropped_origin": drop, "k_by_scored_origin": ks, "paired_abs_log_error": round(m, 5), "se_clustered_by_state": round(se, 5),
            "se_multiples": round(-m / se, 3), "would_pass_rule_1": m < -se}


def production_now(k_all: float, out_file: str) -> dict:
    """Diagnostic for Paul's adoption decision (not part of the rule): S from CBP 2023 vs 2020 (production origin 2025,
    same lag), and the average factor exp(k_all x S) weighted by each county's 2020 builder establishments."""
    for y in (2020, 2023):
        (url, name), = cbp.files({"fetch": {"year": y}})
        if not (RAW / name).exists():
            download(url, RAW / name, timeout_s=900)
    est = pl.concat([cbp.clean(RAW, {"fetch": {"year": y}}) for y in (2020, 2023)])
    s = signal(est, 2023, 2020)
    w = s.filter(pl.col("E_base") > 0)
    wmean = float((w["S"] * w["E_base"]).sum() / w["E_base"].sum())
    out = {"cbp_year": 2023, "base_year": 2020, "cbp_2023_public_from": cbp_public(2023).isoformat(), "k_all": k_all,
           "counties": s.height, "S_p10_p50_p90": [round(float(s["S"].quantile(q)), 4) for q in (0.1, 0.5, 0.9)],
           "S_mean_weighted_by_2020_establishments": round(wmean, 4),
           "factor_at_weighted_mean_S": round(math.exp(k_all * wmean), 4),
           "county_factor_p10_p90": [round(math.exp(k_all * float(s["S"].quantile(q))), 4) for q in (0.9, 0.1)],
           "note": "Connecticut: CBP 2022+ uses planning regions; not crosswalked here (adoption work)."}
    Path(out_file).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return out


def score(rows_file: str, out_file: str, reps: int = 2000) -> dict:
    src = json.loads(Path(rows_file).read_text())
    rows = src["rows"]
    sig = pl.read_parquet(OUT / "signal_asof.parquet")
    smap = {(o, g): s for o, g, s in zip(sig["origin"], sig["geoid"], sig["S"])}
    srow = [smap.get((r["o"], r["g"])) for r in rows]
    missing: dict = defaultdict(lambda: defaultdict(int))
    for r, s in zip(rows, srow):
        if s is None:
            missing[r["o"]][missing_kind(r["g"])] += 1
    sv = [s if s is not None else 0.0 for s in srow]
    origins = sorted({r["o"] for r in rows})
    pools = {o: [p for p in origins if abs(p - o) >= H_YEARS] for o in origins}

    def sub(o: int | None) -> tuple[list[float], list[float], list[float]]:
        keep = [i for i, r in enumerate(rows) if o is None or r["o"] in pools[o]]
        return [float(rows[i]["a"]) for i in keep], [float(rows[i]["m"]) for i in keep], [sv[i] for i in keep]

    ks = {o: fit_k(*sub(o)) for o in origins}
    k_all = fit_k(*sub(None))
    cand = []
    for r, s in zip(rows, sv):
        f = math.exp(ks[r["o"]] * s)
        cand.append({**r, "m": r["m"] * f, "p10": r["p10"] * f, "p90": r["p90"] * f, "ym": [y * f for y in r["ym"]]})
    st = [r["s"] for r in rows]
    e_prod = [log_err(r["a"], r["m"]) for r in rows]
    e_cand = [log_err(r["a"], r["m"]) for r in cand]

    def table(rs: list[dict], e: list[float]) -> dict:
        return {"mean_abs_log_error": round(statistics.fmean(abs(x) for x in e), 4), "bias_median_signed": round(med(e), 4),
                "interval_score_80": round(statistics.fmean(interval_score(r["a"], r["p10"], r["p90"]) for r in rs), 4),
                "coverage_80": round(statistics.fmean(covered(r) for r in rs), 4)}

    vs = {}
    for label, rs in (("production", rows), ("e070", cand)):
        vs[label] = {}
        for b in BENCH_ALL:
            cm = clustered_mean([abs(log_err(r["a"], r[b])) - abs(log_err(r["a"], r["m"])) for r in rs], st)
            cm["verdict_1se"] = "beats" if cm["mean"] > cm["se_clustered_by_state"] else ("loses" if -cm["mean"] > cm["se_clustered_by_state"] else "ties")
            vs[label][b] = cm
    x_mae = [abs(c) - abs(p) for p, c in zip(e_prod, e_cand)]
    x_is = [interval_score(c["a"], c["p10"], c["p90"]) - interval_score(r["a"], r["p10"], r["p90"]) for r, c in zip(rows, cand)]
    x_cov = [covered(c) - covered(r) for r, c in zip(rows, cand)]
    d_mae, d_is, d_cov = clustered_mean(x_mae, st), clustered_mean(x_is, st), clustered_mean(x_cov, st)
    (m_mae, s_mae), (m_is, s_is), (_, s_cov) = cm_raw(x_mae, st), cm_raw(x_is, st), cm_raw(x_cov, st)
    cov_p, cov_c = statistics.fmean(covered(r) for r in rows), statistics.fmean(covered(r) for r in cand)
    dist_growth = abs(cov_c - 0.80) - abs(cov_p - 0.80)
    rule = {
        "1_mae_improves_by_more_than_one_se": {**d_mae, "se_multiples_unrounded": round(-m_mae / s_mae, 3), "passes": m_mae < -s_mae},
        "2_interval_score_not_worse_than_one_se": {**d_is, "se_multiples_unrounded": round(m_is / s_is, 3), "passes": m_is <= s_is},
        "3_coverage_distance_not_worse_than_one_se": {"coverage_production": round(cov_p, 4), "coverage_e070": round(cov_c, 4),
                                                      "distance_from_0.80_growth": round(dist_growth, 4), "paired": d_cov,
                                                      "passes": dist_growth <= s_cov},
    }
    rule["all_hold"] = all(v["passes"] for v in rule.values())

    by_state = defaultdict(list)
    for i, s in enumerate(st):
        by_state[s].append(i)
    keys = sorted(by_state)
    rng = random.Random(70)
    red = []
    for _ in range(reps):
        idx = [i for _k in keys for i in by_state[keys[rng.randrange(len(keys))]]]
        red.append(abs(med(e_prod[i] for i in idx)) - abs(med(e_cand[i] for i in idx)))
    red.sort()
    bias_red = {"reduction_abs_median": round(abs(med(e_prod)) - abs(med(e_cand)), 4), "bootstrap_se": round(statistics.stdev(red), 4),
                "bootstrap_ci95": [round(red[int(0.025 * reps)], 4), round(red[int(0.975 * reps) - 1], 4)]}

    def bias_cuts(rs: list[dict]) -> dict:
        hz, five, org = defaultdict(list), defaultdict(list), defaultdict(list)
        for r in rs:
            for h in range(H_YEARS):
                hz[h + 1].append(log_err(r["ya"][h], r["ym"][h]))
            five[r["t"]].append(log_err(r["a"], r["m"]))
            org[r["o"]].append(log_err(r["a"], r["m"]))
        return {"by_horizon_year_annual": {h: round(med(v), 3) for h, v in sorted(hz.items())},
                "by_type_five_year_total": {t: round(med(v), 3) for t, v in sorted(five.items())},
                "by_origin": {o: round(med(v), 3) for o, v in sorted(org.items())}}

    present = [s for s in srow if s is not None]
    q = statistics.quantiles(present, n=10)
    out = {
        "description": "E-070: production leave-one-origin-out rows scaled by exp(k x S), S = clipped three-year log growth in CBP new-housing builder establishments (NAICS 236115+236116+236117, cells >= 3) in the CBP year origin - 2; k fitted leave-one-origin-out (E-067 form).",
        "rows_file": rows_file, "rows_sha256": sha256_of(Path(rows_file)),
        "rows_settings_calibration": src["settings"].get("calibration"), "sealed_excluded": src["settings"].get("sealed_excluded"),
        "plan": json.loads((OUT / "provenance.json").read_text())["plan"],
        "signal_table_sha256": sha256_of(OUT / "signal_asof.parquet"),
        "rows": len(rows), "rows_without_S_set_to_0": {o: dict(v) for o, v in sorted(missing.items())},
        "S_p10_p50_p90": [round(q[0], 4), round(statistics.median(present), 4), round(q[-1], 4)],
        "S_share_clipped": round(sum(1 for s in present if abs(s) >= CLIP - 1e-12) / len(present), 4),
        "S_by_origin_median": {o: round(statistics.median(s for r, s in zip(rows, srow) if r["o"] == o and s is not None), 4) for o in origins},
        "corr_S_vs_production_log_error": round(statistics.correlation(sv, e_prod), 4),
        "k_by_scored_origin": {o: {"k": ks[o], "fit_origins": pools[o]} for o in origins},
        "k_all_origins_pooled": k_all,
        "production": table(rows, e_prod), "e070": table(cand, e_cand),
        "benchmarks_mean_abs_log_error": {b: round(statistics.fmean(abs(log_err(r["a"], r[b])) for r in rows), 4) for b in BENCH_ALL},
        "benchmark_minus_forecaster_mae": vs,
        "paired_e070_minus_production": {"abs_log_error": d_mae, "interval_score_80": d_is, "coverage_80": d_cov},
        "bias_reduction": bias_red,
        # Added after scoring, outside the rule: origin 2010's S (CBP 2008 vs 2005) carries the NAICS 2002 reclassification
        # of 2005 -> 2006 (about 27,000 establishments moved from 236115 to remodelers 236118, outside the signal).
        "post_hoc_without_origin_2010": without_origin(rows, sv, 2010),
        # Diagnostic added after scoring (not part of the rule): where the paired gain comes from.
        "diagnostic_paired_abs_log_error_by_origin": {o: round(statistics.fmean(abs(c) - abs(p) for r, p, c in zip(rows, e_prod, e_cand) if r["o"] == o), 4) for o in origins},
        "rule": rule,
        "bias_production": bias_cuts(rows), "bias_e070": bias_cuts(cand),
    }
    Path(out_file).parent.mkdir(parents=True, exist_ok=True)
    Path(out_file).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: out[k] for k in ("k_by_scored_origin", "k_all_origins_pooled", "production", "e070", "rule", "bias_reduction", "S_p10_p50_p90")}, indent=1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("fetch")
    sub.add_parser("build")
    n = sub.add_parser("now")
    n.add_argument("--result", default="validation/experiments/e070/result.json")
    n.add_argument("--out", default="validation/experiments/e070/production_now.json")
    s = sub.add_parser("score")
    s.add_argument("--rows", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--reps", type=int, default=2000)
    a = ap.parse_args()
    if a.cmd == "plan":
        print(json.dumps(plan(), indent=1))
    elif a.cmd == "fetch":
        recs = fetch()
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fetch_log.json").write_text(json.dumps(recs, indent=1) + "\n")
        print(f"{len(recs)} files")
    elif a.cmd == "build":
        build()
    elif a.cmd == "now":
        production_now(json.loads(Path(a.result).read_text())["k_all_origins_pooled"], a.out)
    else:
        score(a.rows, a.out, a.reps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
