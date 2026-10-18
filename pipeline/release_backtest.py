"""Back-test of homes released by older owners: 2010 → 2020 census (D-062).

What:   Follows owner households by householder age ten years forward — owners 55–64 in 2010 vs
        65–74 in 2020, 65–74 vs 75–84, 75+ vs 85+ — and compares the share still owning with what the
        model's annual release rates imply (central, low and high from assumptions/demographics.yaml).
Why:    The release rates come from national studies, not from these counties; the decennial census
        shows whether they match what actually happened county by county (out of sample).
Caveat: the observed share is net — owners moving in, or older householders becoming owners, add to it —
        so it is a lower bound on how many owners stayed; 2020 counts carry privacy noise in small counties.
Ranges (E-128, D-158): the published range above (every band at one end at once) is kept as a legacy field. The
        scored range is the one production draws: each band's rate from its own triangular (independent streams,
        model/src/params.ts), times a county term exp(s_b z) with one z ~ N(0, 1) per county and draw shared by the bands
        (s_b = dg_release_county_sd_<band>; 0 = no county term). `holdout` in the validation file scores the four fresh
        states: with the pooled mechanism on (any s_b > 0) every state is scored with rates and county terms refitted
        without it (leave-one-state-out with production's shape: E-145 scale1own since D-187); otherwise with production's rates as they are (none was set from
        these states). E-128's fix was rejected (D-158), so production's rates are scored as they are; the measurement
        itself was adopted (D-158 amendment, Paul 2026-10-18): humming and the scorecard score this block.
Pooled fit (`fit_pooled`, D-136 partial pooling): log errors against the demographics-v1 modes (REFERENCE), per cohort;
        one-way random effects by state (method of moments): pooled mean mu (precision-weighted), between-state
        variance tau2, within-state residuals. Shared triangulars: the relative (min, mode, max) multipliers on REFERENCE
        whose draws best match the quantiles of N(mu, tau2 + var(mu)) (65-74 and 75-84 share one shape, fitted on the
        65-74 -> 75-84 cohort; 85+ fitted on the 75+ -> 85+ cohort given the 75-84 range). County terms: s chosen so the
        80% spread of the county term matches the 10th-90th percentile spread of the within-state residuals (states
        weighted equally); s_85 given s_75. The candidate's production values are the fit on all six states (`--fit`; not adopted).
Usage:  uv run python -m pipeline.release_backtest                      (PA and NH: tuning data for the 85+ rate)
        uv run python -m pipeline.release_backtest --validation --fresh-table outputs/e145/decennial_tenure_by_age_fresh.parquet
                                                                        (FL, OH, MN, AZ leave-one-state-out; since E-145 also in the production fit;
                                                                         plus VT, NE, OK, NM with production's ranges: D-188)
        uv run python -m pipeline.release_backtest --fit                (pooled fit on all six states -> validation/experiments/e128/release_fit_candidate.json)
Output: validation/release_backtest.json, validation/release_validation_states.json
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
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

# --------------------------------------------------------------------------- pooled ranges (E-128, D-158)

BANDS = ["65_74", "75_84", "85_plus"]
POOLED_COHORTS = ["65_74_to_75_84", "75_plus_to_85_plus"]
VALIDATION_STATES = ["04", "12", "27", "39"]  # FL, OH, MN, AZ
TUNING_STATES = ["33", "42"]  # NH, PA
ALL_STATES = TUNING_STATES + VALIDATION_STATES
# demographics-v1 modes: errors are measured against these so the fit does not depend on the values it writes.
REFERENCE = {"65_74": 0.025, "75_84": 0.05, "85_plus": 0.155}
P5 = (0.1, 0.25, 0.5, 0.75, 0.9)
Z80 = st.NormalDist().inv_cdf(0.9)
KX, KZ = 60, 25  # stratified points per band and for the county term (deterministic quantiles)
RATE_CAP = 0.95  # an annual release rate never exceeds this after the county term (also in cli/demographics-county.ts)


def load_cohorts(states: list[str], data_dir: Path = ROOT / "data/processed", extra: list[Path] | None = None) -> dict[str, list[dict]]:
    """County cohort rows: owners (o) and all households (t) at the start (2010) and end (2020); w = 75–84 share of 75+ owners.
    `extra`: further tables of the same layout (E-145's fresh states, built outside data/processed)."""
    frames = [pl.read_parquet(data_dir / f"{t}.parquet") for t in ("decennial_tenure_by_age", "decennial_tenure_by_age_validation")]
    frames += [pl.read_parquet(p).select(frames[0].columns).cast(frames[0].schema) for p in (extra or [])]
    d = pl.concat(frames).filter(pl.col("geoid").str.slice(0, 2).is_in(states))
    cell: dict[tuple, int] = {}
    for g, y, ten, band, h in d.select("geoid", "year", "tenure", "age_band", "households").iter_rows():
        cell[(g, y, ten, band)] = cell.get((g, y, ten, band), 0) + int(h)
    c = lambda g, y, ten, bands: sum(cell.get((g, y, ten, b), 0) for b in bands)
    both = lambda g, y, bands: c(g, y, "owner_occupied", bands) + c(g, y, "renter_occupied", bands)
    out = {k: [] for k in POOLED_COHORTS}
    for g in sorted({k[0] for k in cell}):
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


def retention(cohort: str, r: dict, w: float | None) -> float:
    """Share of the cohort's owners still owning ten years on under annual release rates r (as `expected` and `mix`)."""
    if cohort == "65_74_to_75_84":
        return (1 - r["65_74"]) ** 5 * (1 - r["75_84"]) ** 5
    return w * (1 - r["75_84"]) ** 5 * (1 - r["85_plus"]) ** 5 + (1 - w) * (1 - r["85_plus"]) ** 10


def tri_q(u: float, d: dict) -> float:
    """Triangular inverse CDF (min, mode, max), as model/src/rng.ts samples it."""
    a, m, b = d["min"], d["mode"], d["max"]
    if b <= a:
        return m
    f = (m - a) / (b - a)
    return a + math.sqrt(u * (b - a) * (m - a)) if u < f else b - math.sqrt((1 - u) * (b - a) * (b - m))


def quantile(s: list[float], p: float) -> float:
    """Linear-interpolated quantile of a sorted list."""
    x = p * (len(s) - 1)
    i = int(math.floor(x))
    return s[i] if i + 1 >= len(s) else s[i] + (x - i) * (s[i + 1] - s[i])


def wquantile(vals: list[float], wts: list[float], p: float) -> float:
    """Weighted quantile (midpoint rule on cumulative weights)."""
    pts = sorted(zip(vals, wts))
    tot = sum(w for _, w in pts)
    cum, prev_v, prev_c = 0.0, None, None
    for v, w in pts:
        c = (cum + w / 2) / tot
        if c >= p:
            if prev_v is None:
                return v
            return prev_v + (v - prev_v) * (p - prev_c) / (c - prev_c)
        prev_v, prev_c, cum = v, c, cum + w
    return pts[-1][0]


def errors(rows: list[dict], cohort: str, ref: dict = REFERENCE) -> list[dict]:
    """Observed log error against rates `ref`: log(observed share still owning / model share); + = model releases too many."""
    return [{**r, "obs": r["o20"] / r["o10"], "e": math.log(r["o20"] / r["o10"] / retention(cohort, ref, r["w"]))} for r in rows if r["o20"] > 0]


def components(errs: list[dict]) -> dict:
    """One-way random effects by state (method of moments, as E-119): pooled mean mu, between-state tau2, within sigma2."""
    by: dict[str, list[float]] = {}
    for r in errs:
        by.setdefault(r["state"], []).append(r["e"])
    means = {s: st.fmean(v) for s, v in by.items()}
    n_tot, k = sum(len(v) for v in by.values()), len(by)
    within = sum((x - means[s]) ** 2 for s, v in by.items() for x in v) / max(1, n_tot - k)
    tau2 = max(0.0, (st.variance(list(means.values())) if k > 1 else 0.0) - st.fmean(within / len(v) for v in by.values()))
    wts = {s: 1 / (tau2 + within / len(by[s])) for s in by}
    mu = sum(wts[s] * means[s] for s in by) / sum(wts.values())
    resid = [(x - means[s], 1 / len(v)) for s, v in by.items() for x in v]  # states weighted equally
    return {"mu": mu, "tau2": tau2, "within": within, "var_mu": 1 / sum(wts.values()), "means": means,
            "n": {s: len(v) for s, v in by.items()}, "resid": resid}


def _pair(cohort: str) -> tuple[str, str]:
    return ("65_74", "75_84") if cohort == "65_74_to_75_84" else ("75_84", "85_plus")


def model_errors(cohort: str, dists: dict, sd: dict, w: float | None, kx: int = KX, kz: int = KZ) -> list[float]:
    """Sorted log errors (against REFERENCE) of production's draws for one county: each band's rate from its triangular
    (independent), times exp(sd_b z) with one z ~ N(0, 1) shared by the bands; stratified grid, deterministic."""
    first, second = _pair(cohort)
    us = [(i + 0.5) / kx for i in range(kx)]
    qa, qb = [tri_q(u, dists[first]) for u in us], [tri_q(u, dists[second]) for u in us]
    zs = [st.NormalDist().inv_cdf((j + 0.5) / kz) for j in range(kz)] if (sd.get(first, 0) or sd.get(second, 0)) else [0.0]
    base = math.log(retention(cohort, REFERENCE, w))
    out = []
    for z in zs:
        fa, fb = math.exp(sd.get(first, 0) * z), math.exp(sd.get(second, 0) * z)
        for x in qa:
            for y in qb:
                r = {**REFERENCE, first: min(RATE_CAP, x * fa), second: min(RATE_CAP, y * fb)}
                out.append(math.log(retention(cohort, r, w)) - base)
    return sorted(out)


def _rel(theta: list[float], ref: float) -> dict:
    """Relative triangular from unconstrained parameters: mode b = exp(t0); min = b (1 - logistic(t1)); max = b (1 + exp(t2))."""
    b = math.exp(theta[0])
    lo = b * (1 - 1 / (1 + math.exp(-theta[1])))
    hi = b * (1 + math.exp(theta[2]))
    return {"min": lo * ref, "mode": b * ref, "max": hi * ref}


def _nelder_mead(f, x0: list[float], step: float = 0.3, iters: int = 400) -> list[float]:
    n = len(x0)
    pts = [list(x0)] + [[x0[j] + (step if j == i else 0.0) for j in range(n)] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        cen = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        refl = [cen[j] + (cen[j] - pts[-1][j]) for j in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp_ = [cen[j] + 2 * (cen[j] - pts[-1][j]) for j in range(n)]
            fe = f(exp_)
            pts[-1], vals[-1] = (exp_, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            con = [cen[j] + 0.5 * (pts[-1][j] - cen[j]) for j in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                pts = [pts[0]] + [[pts[0][j] + 0.5 * (p[j] - pts[0][j]) for j in range(n)] for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
        if max(vals) - min(vals) < 1e-12:
            break
    return pts[min(range(n + 1), key=lambda i: vals[i])]


def _county_width(cohort: str, dists: dict, sd: dict, w: float | None) -> float:
    """80% spread of the county term alone (bands at their modes): e(z = -1.28) - e(z = +1.28)."""
    first, second = _pair(cohort)
    e = lambda z: math.log(retention(cohort, {**REFERENCE, first: min(RATE_CAP, dists[first]["mode"] * math.exp(sd.get(first, 0) * z)),
                                               second: min(RATE_CAP, dists[second]["mode"] * math.exp(sd.get(second, 0) * z))}, w))
    return e(-Z80) - e(Z80)


def _bisect(f, target: float, lo: float = 0.0, hi: float = 3.0) -> float:
    if f(lo) >= target:
        return lo
    if f(hi) < target:
        raise SystemExit(f"_bisect: target {target:.4f} not reached at the upper bound {hi}")
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < target else (lo, mid)
    return (lo + hi) / 2


def _sym(theta: list[float], ref: float) -> dict:
    """E-132 two-parameter relative triangular: mode b = exp(t0), half-width h = logistic(t1) in (0, 1); min = b (1 - h), max = b (1 + h)."""
    b, h = math.exp(theta[0]), 1 / (1 + math.exp(-theta[1]))
    return {"min": b * (1 - h) * ref, "mode": b * ref, "max": b * (1 + h) * ref}


# Shape used when production's pooled mechanism is on (any county scale > 0): E-128's free three-parameter shape was
# rejected (D-158) and E-132's two-parameter shape too (D-166).
PRODUCTION_SHAPE: str | None = "scale1own"  # E-145 adopted; neither shape adopted (E-128, E-132 rejected): a pooled production must name its shape
# E-144 "scale1": the demographics-v1 triangulars that the scale factors multiply (pinned, so a refit after adoption
# starts from the same shapes).
SCALE_BASE = {"65_74": {"min": 0.02, "mode": 0.025, "max": 0.035}, "75_84": {"min": 0.04, "mode": 0.05, "max": 0.065},
              "85_plus": {"min": 0.12, "mode": 0.155, "max": 0.20}}


def fit_pooled(cohorts: dict[str, list[dict]], states: list[str], shape: str = "free3") -> dict:
    """Pooled ranges fitted on the counties of `states` (see the module docstring).
    shape "free3" (E-128): relative (min, mode, max) free, fitted to five quantiles from one start, no recentring.
    shape "sym2" (E-132, D-166): symmetric relative triangular (mode, half-width), two parameters fitted to the same five
    quantiles; then the mode is rescaled (half-width kept) so the median of the combined draws (shared x county term)
    equals mu; loss and convergence are recorded."""
    if shape not in ("free3", "sym2"):
        raise ValueError(shape)
    rel = _rel if shape == "free3" else _sym
    out: dict = {"states": sorted(states), "shape": shape, "components": {}}
    dists: dict = {}
    sd: dict = {}
    for cohort in POOLED_COHORTS:
        errs = errors([r for r in cohorts[cohort] if r["state"] in states], cohort)
        comp = components(errs)
        first, second = _pair(cohort)
        w_med = None if cohort == "65_74_to_75_84" else st.median(r["w"] for r in errs)
        shared_sd = math.sqrt(comp["tau2"] + comp["var_mu"])
        target = [comp["mu"] + shared_sd * st.NormalDist().inv_cdf(p) for p in P5]
        def build(theta, first=first, second=second, cohort=cohort):
            if cohort == "65_74_to_75_84":
                return {first: rel(theta, REFERENCE[first]), second: rel(theta, REFERENCE[second])}
            return {first: dists[first], second: rel(theta, REFERENCE[second])}
        def loss(theta, build=build, cohort=cohort, w_med=w_med, target=target):
            m = model_errors(cohort, build(theta), {}, w_med, kx=40)
            return sum((quantile(m, p) - t) ** 2 for p, t in zip(P5, target))
        theta = _nelder_mead(loss, [0.0, 0.0, -1.0] if shape == "free3" else [0.0, -2.0])
        fit_info = {"loss": loss(theta), "theta": theta}
        if shape == "sym2":  # convergence check: a second start must land on the same fit
            theta2 = _nelder_mead(loss, [-0.2, -1.0])
            fit_info |= {"second_start_loss": loss(theta2), "converged": abs(loss(theta2) - fit_info["loss"]) < 1e-6 + 0.01 * fit_info["loss"]}
            fit_info["second_start_theta"] = theta2  # losses are compared, not parameters: a flat loss can hide distinct fits
            if loss(theta2) < fit_info["loss"]:
                theta, fit_info["loss"], fit_info["theta"] = theta2, loss(theta2), theta2
        dists.update(build(theta))
        resid = comp["resid"]
        width = wquantile([x for x, _ in resid], [v for _, v in resid], 0.9) - wquantile([x for x, _ in resid], [v for _, v in resid], 0.1)
        if cohort == "65_74_to_75_84":
            s = _bisect(lambda s: _county_width(cohort, dists, {first: s, second: s}, None), width)
            sd.update({first: s, second: s})
        else:
            sd[second] = _bisect(lambda s: _county_width(cohort, dists, {first: sd[first], second: s}, w_med), width)
        if shape == "sym2":  # recentre: the combined draws' median equals mu (the county term is not centred on the median)
            band_ref = [first, second] if cohort == "65_74_to_75_84" else [second]
            base = {b: dict(dists[b]) for b in band_ref}
            def med(k, base=base, cohort=cohort, w_med=w_med):
                trial = {**dists, **{b: {x: v * k for x, v in base[b].items()} for b in base}}
                return quantile(model_errors(cohort, trial, sd, w_med, kx=30, kz=15), 0.5)
            lo, hi = 0.5, 2.0  # a larger rate multiplier lowers retention, so med() falls in k
            fit_info["recentre_bracketed"] = med(hi) <= comp["mu"] <= med(lo)
            for _ in range(40):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if med(mid) > comp["mu"] else (lo, mid)
            k = (lo + hi) / 2
            for b in base:
                dists[b] = {x: v * k for x, v in base[b].items()}
            fit_info["recentre_multiplier"] = k
        out["components"][cohort] = {"fit": fit_info, "mu": comp["mu"], "tau2_between": comp["tau2"], "sigma2_within": comp["within"], "var_mu": comp["var_mu"],
                                     "state_means": comp["means"], "counties": comp["n"], "shared_target_quantiles": dict(zip(map(str, P5), target)),
                                     "within_residual_p10_p90_width": width, "w_median": w_med}
    out["rates"] = dists
    out["county_sd"] = sd
    return out


def _target_width(comp: dict) -> float:
    """10th-90th percentile width of the out-of-sample error for a county of an unseen state: a shared state shift
    N(0, tau2 + var(mu)) plus the within-state residuals (states weighted equally), on a deterministic grid."""
    sh = math.sqrt(comp["tau2"] + comp["var_mu"])
    zs = [st.NormalDist().inv_cdf((j + 0.5) / 25) * sh for j in range(25)]
    vals, wts = [], []
    for x, w in comp["resid"]:
        for z in zs:
            vals.append(x + z)
            wts.append(w)
    return wquantile(vals, wts, 0.9) - wquantile(vals, wts, 0.1)


def fit_scale(cohorts: dict[str, list[dict]], states: list[str], base: dict) -> dict:
    """E-144 (D-185; follows E-128/D-158 and E-132/D-166) shape "scale1": production's triangulars keep their relative shape (so the
    release-speed multipliers, low end / mode and high end / mode, do not change) and are scaled by one factor k per
    cohort, with a county term s; one estimator for every cohort, in age order, each fitting the bands no earlier cohort
    fixed (65-74 and 75-84 from the 65-74 cohort, 85+ from the 75+ cohort): from the cohort's log errors against the
    demographics-v1 modes, one-way random effects by state (partial pooling, `components`); s so the 10th-90th width of
    the combined draws matches `_target_width` (0 if the scaled range plus any county term already fixed is as wide:
    the term never narrows); k so the combined draws' median equals the pooled mean mu; two passes."""
    out: dict = {"states": sorted(states), "shape": "scale1", "components": {}}
    dists = {b: dict(base[b]) for b in BANDS}
    sd: dict = {b: 0.0 for b in BANDS}
    fixed: set[str] = set()
    for cohort in POOLED_COHORTS:
        errs = errors([r for r in cohorts[cohort] if r["state"] in states], cohort)
        comp = components(errs)
        w_med = None if cohort == "65_74_to_75_84" else st.median(r["w"] for r in errs)
        free = [b for b in _pair(cohort) if b not in fixed]
        target = _target_width(comp)
        k, s = 1.0, 0.0

        def trial(k, s, free=free):
            return {**dists, **{b: {x: v * k for x, v in base[b].items()} for b in free}}, {**sd, **{b: s for b in free}}

        def width(k, s, cohort=cohort, w_med=w_med):
            d, ss = trial(k, s)
            m = model_errors(cohort, d, ss, w_med, kx=30, kz=15)
            return quantile(m, 0.9) - quantile(m, 0.1)

        def med(k, s, cohort=cohort, w_med=w_med):
            d, ss = trial(k, s)
            return quantile(model_errors(cohort, d, ss, w_med, kx=30, kz=15), 0.5)
        for _ in range(2):
            s = _bisect(lambda x: width(k, x), target)
            lo, hi = 0.3, 3.0  # a larger rate multiplier lowers retention, so med() falls in k
            bracketed = med(hi, s) <= comp["mu"] <= med(lo, s)
            for _ in range(50):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if med(mid, s) > comp["mu"] else (lo, mid)
            k = (lo + hi) / 2
        if not bracketed:
            raise SystemExit(f"fit_scale {cohort}: the scale k is not bracketed in [0.3, 3.0]")
        d, ss = trial(k, s)
        dists.update({b: d[b] for b in free})
        sd.update({b: ss[b] for b in free})
        fixed |= set(free)
        out["components"][cohort] = {"free_bands": free, "k": k, "s": s, "target_width_80": target, "width_80_after": width(k, s), "median_after": med(k, s),
                                     "k_bracketed": bracketed, "mu": comp["mu"], "tau2_between": comp["tau2"], "sigma2_within": comp["within"], "var_mu": comp["var_mu"],
                                     "state_means": comp["means"], "counties": comp["n"], "w_median": w_med}
    out["rates"] = dists
    out["county_sd"] = sd
    return out


# E-145: the age group each cohort starts in (an input): its county spread is fitted on that cohort.
COHORT_START_BANDS = {"65_74_to_75_84": ["65_74"], "75_plus_to_85_plus": ["75_84", "85_plus"]}


def fit_scale_own(cohorts: dict[str, list[dict]], states: list[str], base: dict, passes: int = 3) -> dict:
    """E-145 shape "scale1own": E-144's scale1 with each age group's own county spread. Scale k per cohort on the bands
    no earlier cohort fixed (as E-144); county spread s per cohort on the bands the cohort STARTS in
    (COHORT_START_BANDS: 65-74 from the 65-74 cohort; 75-84 and 85+ from the 75+ cohort), so the 65-74 cohort's
    spread no longer widens the 75-84 band. Same estimator for every cohort (width to `_target_width`, never
    narrowing; median to the pooled mean mu); because the 75+ cohort's spread on 75-84 also enters the 65-74 cohort's
    years 6-10, the cohorts are refitted in turn for `passes` rounds, each holding the others' current values."""
    out: dict = {"states": sorted(states), "shape": "scale1own", "components": {}}
    dists = {b: dict(base[b]) for b in BANDS}
    sd: dict = {b: 0.0 for b in BANDS}
    comps = {}
    for cohort in POOLED_COHORTS:
        errs = errors([r for r in cohorts[cohort] if r["state"] in states], cohort)
        comps[cohort] = (components(errs), None if cohort == "65_74_to_75_84" else st.median(r["w"] for r in errs))
    free_of: dict[str, list[str]] = {}
    fixed: set[str] = set()
    for cohort in POOLED_COHORTS:
        free_of[cohort] = [b for b in _pair(cohort) if b not in fixed]
        fixed |= set(free_of[cohort])
    k_of = {c: 1.0 for c in POOLED_COHORTS}
    s_of = {c: 0.0 for c in POOLED_COHORTS}
    for _ in range(passes):
        for cohort in POOLED_COHORTS:
            comp, w_med = comps[cohort]
            free, own = free_of[cohort], COHORT_START_BANDS[cohort]
            target = _target_width(comp)

            def trial(k, s, free=free, own=own):
                return {**dists, **{b: {x: v * k for x, v in base[b].items()} for b in free}}, {**sd, **{b: s for b in own}}

            def width(k, s, cohort=cohort, w_med=w_med):
                d, ss = trial(k, s)
                m = model_errors(cohort, d, ss, w_med, kx=30, kz=15)
                return quantile(m, 0.9) - quantile(m, 0.1)

            def med(k, s, cohort=cohort, w_med=w_med):
                d, ss = trial(k, s)
                return quantile(model_errors(cohort, d, ss, w_med, kx=30, kz=15), 0.5)
            k = k_of[cohort]
            for _ in range(2):
                s = _bisect(lambda x: width(k, x), target)
                lo, hi = 0.3, 3.0
                if not med(hi, s) <= comp["mu"] <= med(lo, s):
                    raise SystemExit(f"fit_scale_own {cohort}: the scale k is not bracketed in [0.3, 3.0]")
                for _ in range(50):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if med(mid, s) > comp["mu"] else (lo, mid)
                k = (lo + hi) / 2
            k_of[cohort], s_of[cohort] = k, s
            d, ss = trial(k, s)
            dists.update({b: d[b] for b in free})
            sd.update({b: ss[b] for b in own})
            out["components"][cohort] = {"free_bands": free, "own_spread_bands": own, "k": k, "s": s, "target_width_80": target,
                                         "width_80_after": width(k, s), "median_after": med(k, s), "mu": comp["mu"], "tau2_between": comp["tau2"],
                                         "sigma2_within": comp["within"], "var_mu": comp["var_mu"], "state_means": comp["means"], "counties": comp["n"], "w_median": w_med}
    # after the last pass, each cohort's own check against the final values of the others
    for cohort in POOLED_COHORTS:
        comp, w_med = comps[cohort]
        m = model_errors(cohort, dists, sd, w_med, kx=30, kz=15)
        out["components"][cohort]["final_width_80"] = quantile(m, 0.9) - quantile(m, 0.1)
        out["components"][cohort]["final_median"] = quantile(m, 0.5)
    out["rates"] = dists
    out["county_sd"] = sd
    return out


def county_ranges(cohort: str, rows: list[dict], dists: dict, sd: dict) -> list[dict]:
    """Per-county 80% (p10-p90) and 50% (p25-p75) ranges of log error against REFERENCE, with the observed error."""
    cache: dict = {}
    out = []
    for r in errors(rows, cohort):
        key = None if r["w"] is None else round(r["w"], 3)
        if key not in cache:
            m = model_errors(cohort, dists, sd, key)
            cache[key] = [quantile(m, p) for p in (0.1, 0.25, 0.75, 0.9)]
        q = cache[key]
        out.append({"geoid": r["geoid"], "state": r["state"], "e": r["e"], "lo80": q[0], "lo50": q[1], "hi50": q[2], "hi80": q[3]})
    return out


def production_ranges(path: Path = ROOT / "assumptions/demographics.yaml") -> tuple[dict, dict]:
    """Production's release-rate triangulars and county-term scales (0 when the parameter is absent)."""
    p = {x["id"]: x for x in yaml.safe_load(path.read_text())["parameters"]}
    dists = {b: {k: p[f"dg_release_rate_{b}"]["distribution"][k] for k in ("min", "mode", "max")} for b in BANDS}
    sd = {b: float(p[f"dg_release_county_sd_{b}"]["value"]) if f"dg_release_county_sd_{b}" in p else 0.0 for b in BANDS}
    return dists, sd


def holdout(cohorts: dict[str, list[dict]], pooled: bool, dists: dict, sd: dict, shape: str | None = PRODUCTION_SHAPE) -> dict:
    """Ranges for the four fresh states: leave-one-state-out refits of the pooled mechanism, or production as it is."""
    out: dict = {"mechanism": (f"pooled ({shape}): rates and county terms refitted without the scored state (the other five of PA, NH, FL, OH, MN, AZ)"
                               if pooled else "production's rates as they are (none set from these states); no county term"),
                 "error": "log(observed share still owning) - log(share at the demographics-v1 modes)", "fits": {}, "cohorts": {}}
    for cohort in POOLED_COHORTS:
        out["cohorts"][cohort] = []
    if pooled and shape is None:
        raise SystemExit("pooled release ranges in production but no adopted shape (release_backtest.PRODUCTION_SHAPE)")
    for h in VALIDATION_STATES:
        if pooled:
            others = [s for s in ALL_STATES if s != h]
            f = (fit_scale(cohorts, others, SCALE_BASE) if shape == "scale1" else fit_scale_own(cohorts, others, SCALE_BASE) if shape == "scale1own"
                 else fit_pooled(cohorts, others, shape))
            dd, ss = f["rates"], f["county_sd"]
            out["fits"][h] = {"rates": {b: {k: round(v, 5) for k, v in d.items()} for b, d in dd.items()}, "county_sd": {b: round(v, 4) for b, v in ss.items()}}
        else:
            dd, ss = dists, sd
        for cohort in POOLED_COHORTS:
            rows = [r for r in cohorts[cohort] if r["state"] == h]
            out["cohorts"][cohort] += [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()} for r in county_ranges(cohort, rows, dd, ss)]
    for cohort, rows in out["cohorts"].items():
        rows.sort(key=lambda r: r["geoid"])
    return out


def expected(params: dict, ids: list[str | None], which: str) -> float:
    rate = lambda i: PRE65_RELEASE if i is None else params[i][which]
    return (1 - rate(ids[0])) ** 5 * (1 - rate(ids[1])) ** 5


def main() -> int:
    p = {x["id"]: x for x in yaml.safe_load((ROOT / "assumptions/demographics.yaml").read_text())["parameters"]}
    params = {k: {"central": v["value"], "low": v["distribution"]["min"], "high": v["distribution"]["max"]} for k, v in p.items()
              if v["distribution"]["type"] == "triangular"}  # the E-128 county scales are fixed parameters
    ap = argparse.ArgumentParser()
    ap.add_argument("--validation", action="store_true", help="score the held-out states FL, OH, MN, AZ (leave-one-state-out when the pooled mechanism is on)")
    ap.add_argument("--fresh-table", type=Path, default=None,
                    help="with --validation (D-188): the fresh states' cohort table (E-145: outputs/e145/decennial_tenure_by_age_fresh.parquet, "
                         "from `python -m pipeline.e145_releases fetch`); adds the holdout_fresh block scored with production's ranges")
    ap.add_argument("--fit", action="store_true", help="E-128 pooled fit on all six states -> validation/experiments/e128/release_fit_candidate.json")

    args = ap.parse_args()
    if args.fit:
        f = fit_pooled(load_cohorts(ALL_STATES), ALL_STATES)
        f = {"description": "E-128 (D-158) pooled release ranges fitted on all six states with decennial cohorts (production values)", **f}
        (ROOT / "validation/experiments/e128/release_fit_candidate.json").write_text(json.dumps(f, indent=1) + "\n")
        print(json.dumps({"rates": f["rates"], "county_sd": f["county_sd"]}, indent=1))
        return 0
    val = args.validation
    table = "decennial_tenure_by_age_validation" if val else "decennial_tenure_by_age"
    d = pl.read_parquet(ROOT / f"data/processed/{table}.parquet").filter(pl.col("tenure") == "owner_occupied")
    out = {"description": __doc__.split("\n\n")[0], "role": ("held-out states, scored leave-one-state-out (each state refitted without itself); since E-145 (D-187) all four are in the production fit" if any(v > 0 for v in production_ranges()[1].values()) else "validation states, not used to set any rate") if val else "tuning data for the 85+ rate (D-062)", "cohorts": {}}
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
            "statewide": {sf: round(float(j.filter(pl.col("geoid").str.starts_with(sf))["h2020"].sum() / j.filter(pl.col("geoid").str.starts_with(sf))["h2010"].sum()), 3)
                          for sf in sorted({g[:2] for g in j["geoid"]})},
            "by_state": {sf: {"counties": len(idx), "median_log_error": round(sorted(errs[i] for i in idx)[len(idx) // 2], 3),
                              "share_within_range": round(sum(lo_i <= obs[i] <= hi_i for i, lo_i, hi_i in ((i, *bounds(i)) for i in idx)) / len(idx), 3)}
                         for sf in sorted({g[:2] for g in j["geoid"]}) for idx in [[i for i, g in enumerate(j["geoid"].to_list()) if g.startswith(sf)]]},
        }
    if val:
        dists, sd = production_ranges()
        out["holdout"] = holdout(load_cohorts(ALL_STATES), any(v > 0 for v in sd.values()), dists, sd)
        if args.fresh_table is not None:  # D-188: humming pools these four with FL, OH, MN, AZ
            fresh = sorted({g[:2] for g in pl.read_parquet(args.fresh_table, columns=["geoid"])["geoid"].to_list()})
            want = sorted(json.loads((ROOT / "validation/experiments/e145/fresh_states.json").read_text())["fresh_states"])
            masked = {"53", "37", "26", "30"}
            if fresh != want or set(fresh) & (set(ALL_STATES) | masked):
                raise SystemExit(f"--fresh-table: states {fresh} are not E-145's fresh states {want}, or overlap the fit or masked states")
            fc = load_cohorts(fresh, extra=[args.fresh_table])
            out["holdout_fresh"] = {"states": fresh, "mechanism": "production's ranges as they are (fit on PA, NH, FL, OH, MN, AZ; these states never in it)",
                                    "error": out["holdout"]["error"], "cohorts": {c: sorted(({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()}
                                                                                            for s in fresh for r in county_ranges(c, [x for x in fc[c] if x["state"] == s], dists, sd)),
                                                                                           key=lambda r: r["geoid"]) for c in POOLED_COHORTS}}
        else:
            prev = ROOT / "validation/release_validation_states.json"
            if prev.exists() and "holdout_fresh" in json.loads(prev.read_text()):
                raise SystemExit("--validation needs --fresh-table (D-188: humming scores the release rows on eight states)")
    (ROOT / ("validation/release_validation_states.json" if val else "validation/release_backtest.json")).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "holdout"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
