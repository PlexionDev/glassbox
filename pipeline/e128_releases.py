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
          score     — (after pre-registration) before (production's draws as they are) and the candidate (pooled
                      ranges with a county term, pipeline/release_backtest.py fit_pooled, refitted leave-one-state-out)
                      on the four fresh states: 80% / 50% coverage, state-cluster intervals, interval scores;
          headlines — PA and NH production runs (net homes, long-range flags and balances, county balances, releases);
          apply     — writes the six-state fit (validation/experiments/e128/release_fit_candidate.json) into
                      assumptions/demographics.yaml (used for the run; reverted, since E-128 was rejected);
          gates     — the pre-registered E-128 rule applied to score + headlines + the humming report.
Output: validation/experiments/e128/{diagnosis,score,headlines_before,headlines_after,result}.json
          fielddiff — N5: golden field diff of the candidate runs against the saved before runs.
Usage:  uv run python -m pipeline.e128_releases diagnose|score|headlines --label before|after|apply|gates|fielddiff
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
from pathlib import Path

import subprocess

import polars as pl
import yaml

from pipeline import release_backtest as R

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


# --------------------------------------------------------------------------- score (after pre-registration)


def _metrics(rows: list[dict], key: str) -> dict:
    out = score_ranges(rows, key)
    out.pop("by_state")
    out["by_state"] = {ABBR[s]: {"n": len(rs), **{f"coverage_{lv}": r4(sum(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"] for r in rs) / len(rs)) for lv in LEVELS},
                                 **{f"interval_score_{lv}": r4(st.fmean(interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) for r in rs)) for lv, a in LEVELS.items()}}
                       for s in sorted({r["state"] for r in rows}) for rs in [[r for r in rows if r["state"] == s]]}
    return out


def _is_diff(before: list[dict], after: list[dict], key: str) -> dict:
    """Mean interval score after minus before (paired by county), with a state-cluster bootstrap 95% interval."""
    b = {r["geoid"]: r for r in before}
    pairs = [(b[r["geoid"]], r) for r in after]
    out = {}
    for lv, a in LEVELS.items():
        d = [{"state": x["state"], "d": interval_score(y[f"lo{lv}"], y[f"hi{lv}"], y["e"], 1 - a) - interval_score(x[f"lo{lv}"], x[f"hi{lv}"], x["e"], 1 - a)} for x, y in pairs]
        out[lv] = {"mean": r4(st.fmean(r["d"] for r in d)), "ci95": cluster_ci(d, f"{key}|isd{lv}", lambda rs: st.fmean(r["d"] for r in rs))}
    return out


# demographics-v1 (production before E-128): pinned so the score can be re-run after an adoption.
V1 = {"65_74": {"min": 0.02, "mode": 0.025, "max": 0.035}, "75_84": {"min": 0.04, "mode": 0.05, "max": 0.065},
      "85_plus": {"min": 0.12, "mode": 0.155, "max": 0.20}}


def cmd_score() -> None:
    cohorts = R.load_cohorts(R.ALL_STATES)
    v1 = V1
    before = R.holdout(cohorts, False, v1, {b: 0.0 for b in BANDS})
    cand = R.holdout(cohorts, True, v1, {}, "free3")
    prod = R.fit_pooled(cohorts, R.ALL_STATES)
    out = {"id": "E-128", "decision": "D-158", "scored_states": [ABBR[s] for s in VALIDATION_STATES],
           "before_mechanism": before["mechanism"], "candidate_mechanism": cand["mechanism"], "cohorts": {},
           "candidate_fits_leave_one_state_out": {ABBR[h]: f for h, f in cand["fits"].items()},
           "production_fit_all_six_states": {"rates": prod["rates"], "county_sd": prod["county_sd"], "components": prod["components"]}}
    for cohort in COHORTS:
        b, c = before["cohorts"][cohort], cand["cohorts"][cohort]
        errs = errors([r for r in cohorts[cohort] if r["state"] in VALIDATION_STATES], cohort, V1)
        legacy = r4(sum(lo <= r["e"] <= hi for r in errs for lo, hi in [support(cohort, V1, r["w"])]) / len(errs))
        out["cohorts"][cohort] = {"legacy_published_range_80": legacy, "before": _metrics(b, f"{cohort}|b"), "candidate": _metrics(c, f"{cohort}|c"),
                                  "interval_score_change": _is_diff(b, c, cohort)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "score.json").write_text(json.dumps(out, indent=1, default=lambda x: round(x, 6)) + "\n")
    print(json.dumps({k: {kk: (vv if kk == "interval_score_change" else {x: vv.get(x) for x in ("coverage_80", "ci95_80", "coverage_50", "ci95_50", "interval_score_80", "interval_score_50", "median_width_80_log")} if isinstance(vv, dict) else vv)
                          for kk, vv in v.items()} for k, v in out["cohorts"].items()}, indent=1))


# --------------------------------------------------------------------------- headlines (PA and NH only)


HEADLINE_STATES = {"42": "PA", "33": "NH"}


def _p(x: dict) -> dict:
    return {k: x[k] for k in ("p10", "p50", "p90") if k in x}


def cmd_headlines(label: str) -> None:
    out = {"label": label, "states": {}}
    for fips, ab in HEADLINE_STATES.items():
        od = ROOT / f"outputs/e128/{label}"
        subprocess.run(["node", "cli/run.ts", "--state", fips, "--out-dir", str(od)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        run = json.loads((od / f"run_{fips}.json").read_text())
        lr, vg, dm = run["long_range_context"], run["value_gap"], run["demographics"]
        out["states"][ab] = {
            "assumptions_versions": run["assumptions_versions"],
            "net_homes_five_year_total": _p(vg["net_homes_five_year"]["total"]),
            "homes_reaching_market_five_year": vg.get("homes_reaching_market_five_year"),
            "long_range_counts": lr["counts"],
            "long_range_release_speed_multipliers": lr["release_speed"]["multipliers"],
            "long_range_state_balance": {k: {w: _p(v[w]) for w in ("balance_2027_2031", "balance_2027_2036", "balance_2027_2040")} for k, v in lr["state"].items()
                                         if isinstance(v, dict) and "balance_2027_2031" in v},
            "county_balance_2027_2031": {c["geoid"]: _p(c["balance_2027_2031"]) for c in dm["counties"]},
            "county_releases_2027_2031": {c["geoid"]: _p(c["homes_released_by_older_owners_2027_2031"]) for c in dm["counties"]},
            "state_releases_2027_2031_sum_of_county_p50": sum(c["homes_released_by_older_owners_2027_2031"]["p50"] for c in dm["counties"]),
        }
    (OUT_DIR / f"headlines_{label}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({ab: {k: v for k, v in x.items() if k in ("net_homes_five_year_total", "long_range_release_speed_multipliers", "state_releases_2027_2031_sum_of_county_p50")}
                      for ab, x in out["states"].items()}, indent=1))


# --------------------------------------------------------------------------- apply (only if the gates pass)


def cmd_apply() -> None:
    """Write the six-state fit into assumptions/demographics.yaml (rates to 4 decimals, county scales to 3)."""
    f = json.loads((ROOT / "validation/experiments/e128/release_fit_candidate.json").read_text())
    path = ROOT / "assumptions/demographics.yaml"
    lines = path.read_text().split("\n")
    cur = None
    for i, ln in enumerate(lines):
        if ln.startswith("version: "):
            lines[i] = "version: demographics-v2"
        if ln.strip().startswith("- id: "):
            cur = ln.strip()[6:]
        for b in BANDS:
            if cur == f"dg_release_rate_{b}":
                d = {k: round(v, 4) for k, v in f["rates"][b].items()}
                if ln.strip().startswith("value: "):
                    lines[i] = f"    value: {d['mode']}"
                if ln.strip().startswith("distribution: "):
                    lines[i] = f"    distribution: {{ type: triangular, min: {d['min']}, mode: {d['mode']}, max: {d['max']} }}"
    text = "\n".join(lines)
    if "dg_release_county_sd_" not in text:
        anchor = "  - id: dg_share_released_to_market"
        block = "".join(
            f"  - id: dg_release_county_sd_{b}\n"
            f"    label: \"County release term, owners {b.replace('_plus', '+').replace('_', '–')}: scale s of the county factor exp(s z) on the drawn rate (E-128)\"\n"
            f"    value: {round(f['county_sd'][b], 3)}\n"
            "    distribution: { type: fixed }\n"
            "    units: log scale (z ~ N(0, 1), one per county and draw, shared by the three bands)\n"
            "    source: \"Fitted to the 2010 → 2020 census owner cohorts of PA, NH, FL, OH, MN and AZ (E-128, D-158; validation/experiments/e128/release_fit_candidate.json)\"\n"
            "    citation: >-\n"
            "      Within-state spread of county log errors in the share still owning (10th–90th percentile, states weighted equally), "
            "after each state's own mean; pipeline/release_backtest.py fit_pooled.\n"
            "    rationale: >-\n"
            "      Counties within a state differ in how many older owners stay owners (mostly through the cohort's household count: deaths, "
            "moves out and moves in), far more than the national rate is uncertain; the county term carries that spread, so state totals "
            "are not given it in full.\n"
            "    evidence: derived\n"
            "    last_reviewed: 2026-10-17\n\n" for b in BANDS)
        text = text.replace(anchor, block + anchor, 1)
    path.write_text(text)
    print(f"wrote {path.relative_to(ROOT)}")


# --------------------------------------------------------------------------- gates


TOL_REL, TOL_ABS = 0.02, 2  # small-count floor: within 2% or 2 homes, whichever is larger
FLAG_REL, FLAG_ABS = 0.10, 2  # flag counts: within 10% or 2 areas, whichever is larger


def _within(b: float, a: float, rel: float, ab: float) -> bool:
    return abs(a - b) <= max(rel * abs(b), ab)


def _flags(counts: dict, prefix: str = ""):
    for k, v in counts.items():
        if isinstance(v, dict):
            yield from _flags(v, f"{prefix}{k}.")
        elif k != "areas":
            yield f"{prefix}{k}", v


def cmd_gates(before_ref: str) -> None:
    sc = json.loads((OUT_DIR / "score.json").read_text())
    hb, ha = (json.loads((OUT_DIR / f"headlines_{x}.json").read_text())["states"] for x in ("before", "after"))
    hum_b = json.loads(subprocess.run(["git", "show", f"{before_ref}:validation/humming.json"], cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    hum_a = json.loads((ROOT / "validation/humming.json").read_text())
    g: dict = {}
    for cohort in COHORTS:
        c, b = sc["cohorts"][cohort]["candidate"], sc["cohorts"][cohort]["before"]
        g[f"T1_{cohort}_80_in_70_90"] = 0.70 <= c["coverage_80"] <= 0.90
        g[f"T2_{cohort}_50_in_40_60"] = 0.40 <= c["coverage_50"] <= 0.60
        g[f"T3_{cohort}_interval_score_lower_80_and_50"] = c["interval_score_80"] < b["interval_score_80"] and c["interval_score_50"] < b["interval_score_50"]
    rb, ra = _crit1_rows(hum_b), _crit1_rows(hum_a)
    moved = [k for k in rb if not k[2].startswith("releases,") and (k not in ra or any(
        (rb[k][f] is None) != (ra[k][f] is None) or (rb[k][f] is not None and abs(rb[k][f] - ra[k][f]) > 0.005) for f in ("coverage_80", "coverage_50"))
        or rb[k]["status_80"] != ra[k]["status_80"] or rb[k]["status_50"] != ra[k]["status_50"])]
    g["N1_other_criterion_1_rows_unchanged_within_0_005"] = not moved
    fails_n2, fails_n3, fails_n4 = [], [], []
    for ab in HEADLINE_STATES.values():
        fb, fa = dict(_flags(hb[ab]["long_range_counts"])), dict(_flags(ha[ab]["long_range_counts"]))
        fails_n2 += [f"{ab} {k}: {fb[k]} -> {fa.get(k)}" for k in fb if fa.get(k) is None or not _within(fb[k], fa[k], FLAG_REL, FLAG_ABS)]
        nb, na = hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"]
        if not _within(nb, na, TOL_REL, TOL_ABS):
            fails_n3.append(f"{ab} net homes {nb} -> {na}")
        for w in ("balance_2027_2031", "balance_2027_2036", "balance_2027_2040"):
            x, y = hb[ab]["long_range_state_balance"]["baseline"][w]["p50"], ha[ab]["long_range_state_balance"]["baseline"][w]["p50"]
            if not _within(x, y, TOL_REL, TOL_ABS):
                fails_n3.append(f"{ab} long-range {w} {x} -> {y}")
        for geo, x in hb[ab]["county_balance_2027_2031"].items():
            y = ha[ab]["county_balance_2027_2031"][geo]
            if not _within(x["p50"], y["p50"], TOL_REL, TOL_ABS):
                fails_n4.append(f"{ab} {geo} {x['p50']} -> {y['p50']}")
    g["N2_long_range_flag_counts_within_10pct_or_2"] = not fails_n2
    g["N3_net_homes_and_long_range_medians_within_2pct_or_2"] = not fails_n3
    g["N4_D062_county_balances_within_2pct_or_2"] = not fails_n4
    res = {"id": "E-128", "decision": "D-158", "gates": g, "adopt": all(g.values()),
           "failures": {"N1": moved and [" | ".join(k) for k in moved], "N2": fails_n2, "N3": fails_n3, "N4": fails_n4},
           "before_ref_for_humming": before_ref,
           "release_rows": {cohort: {"legacy_published_range_80": sc["cohorts"][cohort]["legacy_published_range_80"],
                                     **{k: {x: sc["cohorts"][cohort][k][x] for x in ("coverage_80", "ci95_80", "coverage_50", "ci95_50", "interval_score_80", "interval_score_50",
                                                                                   "median_width_80_log", "median_width_50_log", "by_state")} for k in ("before", "candidate")},
                                     "interval_score_change": sc["cohorts"][cohort]["interval_score_change"]} for cohort in COHORTS},
           "headlines": {ab: {"net_homes_p50": [hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"]],
                              "state_releases_sum_county_p50": [hb[ab]["state_releases_2027_2031_sum_of_county_p50"], ha[ab]["state_releases_2027_2031_sum_of_county_p50"]],
                              "speed_multipliers": [hb[ab]["long_range_release_speed_multipliers"], ha[ab]["long_range_release_speed_multipliers"]]}
                         for ab in HEADLINE_STATES.values()}}
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("gates", "adopt", "failures", "headlines")}, indent=1))


def _crit1_rows(h: dict) -> dict:
    """Criterion 1 rows of a humming.json, keyed by (level, horizon, breakdown)."""
    c1 = next(c for c in h["criteria"] if str(c.get("id", c.get("number"))) == "1") if isinstance(h.get("criteria"), list) else h["criteria"]["1"]
    return {(r["level"], r["horizon"], r["breakdown"]): r for r in c1["rows"]}


# --------------------------------------------------------------------------- N5: golden field diff (masked states: pass/fail only)


MASKED = {"53", "37", "26", "30"}  # WA, NC, MI, MT: no-inspection rule (Paul, 2026-10-18)
ALLOWED = r"^(assumptions_versions|demographics|long_range_context)|releas|reaching_market"


def _leaves(x, p=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in ("run_id", "reproduce"):
                yield from _leaves(v, f"{p}.{k}" if p else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _leaves(v, f"{p}[{i}]")
    else:
        yield p, (float(f"{x:.6g}") if isinstance(x, float) else x)


def cmd_fielddiff(before: str, after: str) -> None:
    """N5: every changed field of the golden runs (BEFORE/<mode>/run_<fips>.json vs AFTER/<mode>/...) outside the
    release-related paths, grouped; masked states report pass/fail only (no paths, no values)."""
    import re
    allow = re.compile(ALLOWED)
    out: dict = {"allowed": ALLOWED, "modes": {}}
    ok = True
    for mode in ("fixtures", "live"):
        out["modes"][mode] = {}
        for fb in sorted((Path(before) / mode).glob("run_*.json")):
            fips = fb.stem.split("_")[1]
            b = dict(_leaves(json.loads(fb.read_text())))
            a = dict(_leaves(json.loads((Path(after) / mode / fb.name).read_text())))
            moved = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]
            bad = [k for k in moved if not allow.search(k)]
            groups: dict = {}
            for k in bad:
                g = ".".join(re.sub(r"\[\d+\]", "", k).split(".")[:5])
                groups[g] = groups.get(g, 0) + 1
            ok &= not bad
            if fips in MASKED:
                out["modes"][mode][fips] = {"pass": not bad}
            else:
                out["modes"][mode][fips] = {"pass": not bad, "fields_moved": len(moved), "outside_allowed": len(bad), "groups_outside_allowed": dict(sorted(groups.items()))}
    out["N5_only_release_related_fields_move"] = ok
    (OUT_DIR / "golden_field_diff.json").write_text(json.dumps(out, indent=1) + "\n")
    res_path = OUT_DIR / "result.json"
    res = json.loads(res_path.read_text())
    res["gates"]["N5_only_release_related_fields_move"] = ok
    res["adopt"] = all(res["gates"].values())
    res_path.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"N5": ok, "adopt": res["adopt"]}))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["diagnose", "score", "headlines", "apply", "gates", "fielddiff"])
    ap.add_argument("--before-dir", default="outputs/e128/golden_before")
    ap.add_argument("--after-dir", default="outputs/golden")
    ap.add_argument("--label", choices=["before", "after"])
    ap.add_argument("--before-ref", help="git revision whose validation/humming.json is the 'before' report (required for gates; E-128 used ad89829)")
    a = ap.parse_args()
    if a.cmd == "headlines":
        if not a.label:
            ap.error("headlines needs --label")
        cmd_headlines(a.label)
    elif a.cmd == "gates":
        if not a.before_ref:
            ap.error("gates needs --before-ref (the registration commit)")
        cmd_gates(a.before_ref)
    elif a.cmd == "fielddiff":
        cmd_fielddiff(a.before_dir, a.after_dir)
    else:
        {"diagnose": cmd_diagnose, "score": cmd_score, "apply": cmd_apply}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
