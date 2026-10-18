"""E-128 (D-158): older-owner release ranges on fresh states — diagnosis, candidate scoring and gates.

What:   Criterion 1 (calibration) rows "held-out state, releases" read 0.514 (owners 65–74 → 75–84, too narrow) and
        0.996 (owners 75+ → 85+, too wide) at 80% on the four fresh states (FL, OH, MN, AZ; 257 counties). This module
          diagnose  — quantifies the candidate causes (no setting fitted or changed):
                      (A) the published range itself: the D-062 low/high is the full support of the triangular rates
                          with every band at one end at once, not an 80% range; what production's own draws give;
                      (B) centring: the median error against the D-062 modes, by state;
                      (C) between-state variance (as in E-119): how much of a county's error is a shift its state
                          shares, and what an oracle that knew each state's shift would cover;
                      (D) cohort-size noise: binomial noise of the observed share against the within-state spread;
                      (E) the in-county / out-of-county split: observed owner retention = cohort household retention
                          (deaths, moves out of the county, moves in) x owner-share change (tenure change in place).
Data:   2010 SF1 H17 and 2020 DHC H13 owner and renter households by householder age (data/processed
        decennial_tenure_by_age{,_validation}.parquet). Diagnosis reads the four fresh states only (the rows the humming
        report scores). No permit table is read, so no sealed county-year (D-087, D-151) can enter; the locked test set
        has no release family (validation/locked_test_set.json), so nothing locked is read. No production run output is
        read by this module.
Output: validation/experiments/e128/diagnosis.json
Usage:  uv run python -m pipeline.e128_releases diagnose
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/experiments/e128"
DATA = ROOT / "data/processed"
VALIDATION_STATES = ["04", "12", "27", "39"]
TUNING_STATES = ["33", "42"]
ABBR = {"04": "AZ", "12": "FL", "27": "MN", "39": "OH", "33": "NH", "42": "PA"}
BANDS = ["65_74", "75_84", "85_plus"]
COHORTS = ["65_74_to_75_84", "75_plus_to_85_plus"]
LEVELS = {"80": 0.8, "50": 0.5}
GRID = 120  # stratified points per band (GRID x GRID independent pairs), deterministic quantiles of production's draws
REPS, SEED = 2000, 128


def r4(x):
    return None if x is None else round(x, 4)


# --------------------------------------------------------------------------- data


def params(path: Path = ROOT / "assumptions/demographics.yaml") -> dict:
    p = {x["id"]: x for x in yaml.safe_load(path.read_text())["parameters"]}
    return {b: {"min": p[f"dg_release_rate_{b}"]["distribution"]["min"], "mode": p[f"dg_release_rate_{b}"]["distribution"]["mode"],
                "max": p[f"dg_release_rate_{b}"]["distribution"]["max"]} for b in BANDS}


def load(states: list[str], data_dir: Path = DATA) -> dict[str, list[dict]]:
    """County cohort rows by cohort: owners (o) and all households (t) at the start (2010) and end (2020)."""
    frames = []
    for t in ("decennial_tenure_by_age", "decennial_tenure_by_age_validation"):
        frames.append(pl.read_parquet(data_dir / f"{t}.parquet"))
    d = pl.concat(frames).filter(pl.col("geoid").str.slice(0, 2).is_in(states))
    cell: dict[tuple, int] = {}
    for g, y, ten, band, h in d.select("geoid", "year", "tenure", "age_band", "households").iter_rows():
        cell[(g, y, ten, band)] = cell.get((g, y, ten, band), 0) + int(h)
    geoids = sorted({k[0] for k in cell})
    c = lambda g, y, ten, bands: sum(cell.get((g, y, ten, b), 0) for b in bands)
    both = lambda g, y, bands: c(g, y, "owner_occupied", bands) + c(g, y, "renter_occupied", bands)
    out = {k: [] for k in COHORTS}
    for g in geoids:
        o10 = c(g, 2010, "owner_occupied", ["65_74"])
        if o10 > 0:
            out["65_74_to_75_84"].append({"geoid": g, "state": g[:2], "o10": o10, "o20": c(g, 2020, "owner_occupied", ["75_84"]),
                                          "t10": both(g, 2010, ["65_74"]), "t20": both(g, 2020, ["75_84"]), "w": None})
        o10 = c(g, 2010, "owner_occupied", ["75_84", "85_plus"])
        if o10 > 0:
            out["75_plus_to_85_plus"].append({"geoid": g, "state": g[:2], "o10": o10, "o20": c(g, 2020, "owner_occupied", ["85_plus"]),
                                              "t10": both(g, 2010, ["75_84", "85_plus"]), "t20": both(g, 2020, ["85_plus"]),
                                              "w": c(g, 2010, "owner_occupied", ["75_84"]) / o10})
    return out


# --------------------------------------------------------------------------- model retention


def retention(cohort: str, r: dict, w: float | None) -> float:
    """Share of the cohort's owners still owning ten years on under annual release rates r (as release_backtest)."""
    if cohort == "65_74_to_75_84":
        return (1 - r["65_74"]) ** 5 * (1 - r["75_84"]) ** 5
    return w * (1 - r["75_84"]) ** 5 * (1 - r["85_plus"]) ** 5 + (1 - w) * (1 - r["85_plus"]) ** 10


def tri_q(u: float, d: dict) -> float:
    """Triangular inverse CDF (min, mode, max)."""
    a, m, b = d["min"], d["mode"], d["max"]
    if b <= a:
        return m
    f = (m - a) / (b - a)
    return a + math.sqrt(u * (b - a) * (m - a)) if u < f else b - math.sqrt((1 - u) * (b - a) * (b - m))


def _q(s: list[float], p: float) -> float:
    """Linear-interpolated quantile of a sorted list."""
    if not s:
        return float("nan")
    x = p * (len(s) - 1)
    i = int(math.floor(x))
    return s[i] if i + 1 >= len(s) else s[i] + (x - i) * (s[i + 1] - s[i])


def draw_quantiles(cohort: str, p: dict, w: float | None, probs=(0.1, 0.25, 0.5, 0.75, 0.9)) -> dict:
    """Quantiles of log(retention / retention at the modes) when each band is drawn independently from its triangular
    range, as production draws them (model/src/params.ts: one stream per parameter). Stratified grid, deterministic."""
    us = [(i + 0.5) / GRID for i in range(GRID)]
    q = {b: [tri_q(u, p[b]) for u in us] for b in BANDS}
    mode = {b: p[b]["mode"] for b in BANDS}
    base = math.log(retention(cohort, mode, w))
    first, second = ("65_74", "75_84") if cohort == "65_74_to_75_84" else ("75_84", "85_plus")
    vals = sorted(math.log(retention(cohort, {**mode, first: x, second: y}, w)) - base for x in q[first] for y in q[second])
    return {pp: _q(vals, pp) for pp in probs}


def support(cohort: str, p: dict, w: float | None) -> tuple[float, float]:
    """The published D-062 range: every band at its high end (low retention) to every band at its low end."""
    mode = {b: p[b]["mode"] for b in BANDS}
    base = math.log(retention(cohort, mode, w))
    return (math.log(retention(cohort, {b: p[b]["max"] for b in BANDS}, w)) - base,
            math.log(retention(cohort, {b: p[b]["min"] for b in BANDS}, w)) - base)


def errors(rows: list[dict], cohort: str, p: dict) -> list[dict]:
    """Observed log error against the D-062 modes: log(observed share still owning / model share at the modes)."""
    mode = {b: p[b]["mode"] for b in BANDS}
    out = []
    for r in rows:
        if r["o20"] <= 0:
            continue
        obs = r["o20"] / r["o10"]
        out.append({**r, "obs": obs, "e": math.log(obs / retention(cohort, mode, r["w"]))})
    return out


def interval_score(lo: float, hi: float, y: float, alpha: float) -> float:
    return (hi - lo) + (2 / alpha) * max(0.0, lo - y) + (2 / alpha) * max(0.0, y - hi)


# --------------------------------------------------------------------------- scoring helpers


def cluster_ci(rows: list[dict], key: str, stat) -> list[float | None]:
    """State-cluster bootstrap 95% interval of stat(rows) (states resampled with replacement)."""
    by = {}
    for r in rows:
        by.setdefault(r["state"], []).append(r)
    states = sorted(by)
    if len(states) < 2:
        return [None, None]
    rng = random.Random(f"{SEED}|{key}")
    vals = sorted(stat([x for _ in states for x in by[states[rng.randrange(len(states))]]]) for _ in range(REPS))
    return [round(_q(vals, 0.025), 3), round(_q(vals, 0.975), 3)]


def score_ranges(scored: list[dict], key: str) -> dict:
    """Coverage, interval score and width for rows carrying lo80/hi80/lo50/hi50 (log units) and e."""
    out = {"n_obs": len(scored), "n_states": len({r["state"] for r in scored})}
    for lv, a in LEVELS.items():
        inside = lambda rs, lv=lv: sum(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"] for r in rs) / len(rs)
        isc = lambda rs, lv=lv, a=a: st.fmean(interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) for r in rs)
        out[f"coverage_{lv}"] = r4(inside(scored))
        out[f"ci95_{lv}"] = cluster_ci(scored, f"{key}|cov{lv}", inside)
        out[f"interval_score_{lv}"] = r4(isc(scored))
        out[f"median_width_{lv}_log"] = r4(st.median(r[f"hi{lv}"] - r[f"lo{lv}"] for r in scored))
    out["by_state"] = {ABBR[s]: {"n": len(rs), **{f"coverage_{lv}": r4(sum(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"] for r in rs) / len(rs)) for lv in LEVELS}}
                       for s in sorted({r["state"] for r in scored}) for rs in [[r for r in scored if r["state"] == s]]}
    return out


def with_draw_ranges(errs: list[dict], cohort: str, p: dict) -> list[dict]:
    cache: dict = {}
    out = []
    for r in errs:
        k = None if r["w"] is None else round(r["w"], 4)
        if k not in cache:
            cache[k] = draw_quantiles(cohort, p, r["w"])
        q = cache[k]
        out.append({**r, "lo80": q[0.1], "hi80": q[0.9], "lo50": q[0.25], "hi50": q[0.75]})
    return out


def components(errs: list[dict]) -> dict:
    """One-way random effects by state (method of moments, as E-119): mu, between-state tau2, within-state sigma2."""
    by = {}
    for r in errs:
        by.setdefault(r["state"], []).append(r["e"])
    means = {s: st.fmean(v) for s, v in by.items()}
    n_tot, k = sum(len(v) for v in by.values()), len(by)
    within = sum((x - means[s]) ** 2 for s, v in by.items() for x in v) / max(1, n_tot - k)
    between_raw = st.variance(list(means.values())) if k > 1 else 0.0
    tau2 = max(0.0, between_raw - st.fmean(within / len(v) for v in by.values()))
    wts = {s: 1 / (tau2 + within / len(by[s])) for s in by}
    mu = sum(wts[s] * means[s] for s in by) / sum(wts.values())
    return {"mu": mu, "tau2": tau2, "within": within, "means": means, "n": {s: len(v) for s, v in by.items()},
            "var_mu": 1 / sum(wts.values())}


# --------------------------------------------------------------------------- diagnose


def cmd_diagnose() -> None:
    p = params()
    rows = load(VALIDATION_STATES)
    out = {"id": "E-128", "decision": "D-158",
           "what": "diagnosis of the older-owner release rows (criterion 1) on the four fresh states, before any pre-registration; no setting fitted or changed",
           "inputs": {"states": {ABBR[s]: sum(r["state"] == s for r in rows["65_74_to_75_84"]) for s in VALIDATION_STATES},
                      "data": "2010 SF1 H17 / 2020 DHC H13 owner and renter households by householder age (data/processed/decennial_tenure_by_age_validation.parquet)",
                      "locked_set": "no release family in validation/locked_test_set.json; nothing locked is read",
                      "sealed_county_years": "not applicable: no permit table is read",
                      "production_outputs": "none read",
                      "rates": p},
           "definitions": {
               "error": "e = log(observed owners at the end / owners at the start) - log(model share still owning at the D-062 modes); + = more owners still owning than the modes imply (model releases too many)",
               "published_range": "release_backtest.py: every band at its high end to every band at its low end (the triangulars' full support, comonotone); compared with the 80% band by humming and the scorecard",
               "draw_range": "10th-90th (25th-75th) percentile of log retention when each band is drawn independently from its triangular, as production draws them (model/src/params.ts)",
               "interval_score": "Gneiting-Raftery interval score in log units, alpha 0.2 (80%) and 0.5 (50%); lower is better",
               "ci": f"state-cluster bootstrap, {REPS} replicates, seed {SEED}; 4 independent cases (states), so every interval is wide"},
           "cohorts": {}}
    for cohort in COHORTS:
        errs = errors(rows[cohort], cohort, p)
        res: dict = {}
        # (A) the published range vs production's own draws
        sup = [{**r, "lo80": s[0], "hi80": s[1], "lo50": s[0], "hi50": s[1]} for r in errs for s in [support(cohort, p, r["w"])]]
        res["A_published_range"] = {"coverage_80_as_humming": r4(sum(r["lo80"] <= r["e"] <= r["hi80"] for r in sup) / len(sup)),
                                    "median_width_log": r4(st.median(r["hi80"] - r["lo80"] for r in sup)),
                                    "note": "full support with all bands at one end; the level of this range is not 80%"}
        drawn = with_draw_ranges(errs, cohort, p)
        res["A_production_draws"] = score_ranges(drawn, f"{cohort}|before")
        # (B) centring
        es = sorted(r["e"] for r in errs)
        res["B_centring"] = {"median_error": r4(_q(es, 0.5)), "mean_error": r4(st.fmean(es)),
                             "observed_p10_p90_error": [r4(_q(es, 0.1)), r4(_q(es, 0.9))],
                             "draw_p10_p90_error_median_county": [r4(st.median(r["lo80"] for r in drawn)), r4(st.median(r["hi80"] for r in drawn))],
                             "by_state_median": {ABBR[s]: r4(st.median(r["e"] for r in errs if r["state"] == s)) for s in VALIDATION_STATES}}
        # (C) between-state variance and oracles (diagnostic only: they use the scored states' own errors)
        comp = components(errs)
        tot = st.variance(es)
        res["C_between_state"] = {"tau2_between": r4(comp["tau2"]), "sigma2_within": r4(comp["within"]), "total_variance": r4(tot),
                                  "between_share": r4(comp["tau2"] / (comp["tau2"] + comp["within"])),
                                  "pooled_mu": r4(comp["mu"]), "state_means": {ABBR[s]: r4(v) for s, v in comp["means"].items()},
                                  "within_sd_by_state": {ABBR[s]: r4(st.stdev([r["e"] for r in errs if r["state"] == s])) for s in VALIDATION_STATES}}
        mu = comp["mu"]
        shift = lambda rs, f: [{**r, "lo80": r["lo80"] + f(r), "hi80": r["hi80"] + f(r), "lo50": r["lo50"] + f(r), "hi50": r["hi50"] + f(r)} for r in rs]
        res["C_oracles"] = {
            "draw_range_recentred_on_pooled_mu": score_ranges(shift(drawn, lambda r: mu), f"{cohort}|o1"),
            "draw_range_recentred_on_own_state_mean": score_ranges(shift(drawn, lambda r: comp["means"][r["state"]]), f"{cohort}|o2"),
            "note": "oracles use the scored states' own errors: diagnostic only, never a candidate"}
        # (D) cohort-size noise
        bin_var = [(1 - min(r["obs"], 0.999)) / (min(r["obs"], 0.999) * r["o10"]) for r in errs]
        size = sorted(r["o10"] for r in errs)
        cut = [_q(size, 1 / 3), _q(size, 2 / 3)]
        tier = lambda r: "small" if r["o10"] <= cut[0] else ("middle" if r["o10"] <= cut[1] else "large")
        res["D_cohort_size_noise"] = {
            "mean_binomial_log_variance": r4(st.fmean(bin_var)), "within_state_variance": r4(comp["within"]),
            "noise_share_of_within": r4(st.fmean(bin_var) / comp["within"]),
            "owners_at_start_tercile_cuts": [round(c) for c in cut],
            "draw_coverage_80_by_size": {t: r4(sum(r["lo80"] <= r["e"] <= r["hi80"] for r in rs) / len(rs)) for t in ("small", "middle", "large")
                                         for rs in [[r for r in drawn if tier(r) == t]]},
            "error_sd_by_size": {t: r4(st.stdev([r["e"] for r in errs if tier(r) == t])) for t in ("small", "middle", "large")},
            "note": "binomial noise only; 2020 differential-privacy noise adds to it in small counties"}
        # (E) in-county / out-of-county split: log O = log T + log S
        lt = [math.log(r["t20"] / r["t10"]) for r in errs]
        ls = [math.log((r["o20"] / r["t20"]) / (r["o10"] / r["t10"])) for r in errs]
        e = [r["e"] for r in errs]
        cov = lambda a, b: st.covariance(a, b)
        res["E_split"] = {
            "definition": "observed owner retention O = T x S: T = cohort households (owners + renters) at the end / at the start "
                          "(deaths, moves out of the county, moves in); S = owner share of the cohort at the end / at the start (tenure change in place)",
            "variance_log_T": r4(st.variance(lt)), "variance_log_S": r4(st.variance(ls)), "two_cov": r4(2 * cov(lt, ls)),
            "share_of_error_variance_from_T": r4((st.variance(lt) + cov(lt, ls)) / st.variance(e)),
            "corr_error_logT": r4(st.correlation(e, lt)), "corr_error_logS": r4(st.correlation(e, ls)),
            "by_state_median": {ABBR[s]: {"T": r4(st.median(r["t20"] / r["t10"] for r in errs if r["state"] == s)),
                                          "S": r4(st.median((r["o20"] / r["t20"]) / (r["o10"] / r["t10"]) for r in errs if r["state"] == s))}
                                for s in VALIDATION_STATES},
            "note": "T carries net migration of the cohort; S near 1 everywhere means few owners in place switch to renting"}
        out["cohorts"][cohort] = res
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["diagnose"])
    a = ap.parse_args()
    {"diagnose": cmd_diagnose}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
