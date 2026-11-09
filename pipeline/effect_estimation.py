"""Stage C second comparison (docs/TUNING-PROGRAM.md): the reform's estimated actual effect vs the model's, per case.

What:   Two estimators of a reform's effect on the scored permit series, each with placebo tests:
          - sibling-blend synthetic control: non-negative weights summing to 1 on donor places, fitted to the treated
            place's pre-reform series (each series indexed to its own pre-reform mean), giving a no-reform
            counterfactual after the reform; placebos in space (each donor treated in turn) and in time (a fake reform
            date inside the pre-period); leave-one-donor-out for every donor with positive weight;
          - single-unit mean-change difference-in-differences against equal-weighted donors (one treated place, one
            cohort, never-treated donors, base = mean of the last pre-reform years, outcome log(1 + units); no group-time
            aggregation, covariates or sampling-based interval, so not the Callaway and Sant'Anna estimator; D-362): ATT by event time (an event study, with the pre-reform
            ATTs as the pre-trend check), turned into units through each treated unit's own level; placebo
            distribution from donors treated in turn; leave-one-donor-out.
        Both run twice: with the main base years and with base years moved one year earlier, out of the reform's
        anticipation window. The two estimators use the same donors and series, so they are NOT two independent
        confirmations of one another.
        The D-084 gate then labels the case "estimated effect" only if every condition holds in both variants:
          (a) synthetic control converged and its pre-RMSPE (index scale) ≤ 0.10;
          (b) DiD post ATTs share one sign and max |pre-trend ATT| ≤ 0.5 × the smallest |post ATT|;
          (c) placebo rank p ≤ 0.10 for both estimators, placebos restricted to pre-fit ≤ 2× the treated unit's,
              at least 9 eligible placebos;
          (d) the scored-years effect keeps its sign when each donor is left out.
        Otherwise the label is "inconclusive — no attribution" (never "zero effect", never "consistent with the
        model"), and no model comparison is drawn.
Cases:  ca_adu_2017 — California counties' 1-unit permits (BPS county table), reform 2017, effect over 2018–2019
          (the scored years, before the 2020 laws), donors: counties of other states except Oregon and New Hampshire
          (own ADU reforms in the window), Michigan (holds sealed Grand Rapids's county) and every sealed county.
        mpls_2040_2019 — Minneapolis units in 2–4 unit buildings: 2000–2018 from the as-of build, 2020–2024 only from
          the D-079 score record (2019 is left out: its region file also holds sealed Grand Rapids's year, D-078);
          donors: Northeast-region cities (the one BPS region holding no sealed place), full 2000–2024 records.
          Adds a count-scale robustness line (ratio of pooled counts, the two-period Poisson DiD), since log(1 + y)
          on small counts bends the DiD.
Why:    "Did the forecast contain what happened" (the score) does not say which part missed; comparing the estimated
        counterfactual and effect with the model's baseline and increment does (program §3 Stage C) — but only when
        the estimate passes the gate (D-084).
Output: validation/retrocasts/<case>/effect_estimation.json and event_study.svg
        portland_rip_2020 — Portland units in 2–4 unit buildings: 2000–2019 as-of build, 2021–2025 from the D-099 score record
          (2020, the adoption year, left out); donors: West-region cities through the D-102 loader, OR/WA/CA/MT left out.
        houston_lot_size_2013 — Houston units in 1-unit buildings (D-098): 1992–2011 from the as-of build, 2014–2018 from the
          score record; donors: South-region cities with ≥ 200 1-unit permits a year (no sealed year in 1992–2018).
        Fresh cases (Raleigh, Grand Rapids): pipeline/fresh_effect.py runs run_variant with the synthetic-control guard
          (SC_GUARD, D-274): donors capped below the fit years, degenerate designs fail condition (a).
Usage:  uv run python -m pipeline.effect_estimation {ca_adu_2017|mpls_2040_2019|portland_rip_2020|houston_lot_size_2013|austin_home_2023}
"""

from __future__ import annotations

import datetime as dt
import json
import math
import subprocess
import textwrap
import sys
from pathlib import Path

import polars as pl

from pipeline.retrocast import CASE_OUT, ROOT, SEALED_ROW_FILTER, _fetch, region_place_rows, sealed_places
from pipeline.sealed import assert_no_sealed

ITER = 50_000          # Frank–Wolfe iteration cap
FW_TOL = 1e-6          # convergence: duality gap (an upper bound on the objective's distance from its minimum)
W_MIN = 0.001          # a donor with weight above this counts as "positive weight" for leave-one-donor-out

# D-084 gate thresholds (fixed before the E-059 re-run; apply to every later case)
GATE = {"sc_rmspe_pre_max": 0.10, "did_pre_over_post_max": 0.5, "placebo_p_max": 0.10, "placebo_prefit_mult": 2.0,
        "placebo_min_eligible": 9}
EFFECT = "estimated effect"
INCONCLUSIVE = "inconclusive — no attribution"

# Synthetic-control guard (D-274; the fresh-case spec, validation/retrocasts/fresh_effect_spec.json). With as many donors
# as fit years a convex blend can match the treated pre-period exactly, so a pre-fit error of zero says nothing about
# fit and turns the post/pre ratio into a solver artifact. Under the guard: (1) the blend uses at most donor_cap donors
# and at most donor_cap_fit_year_share of the fit years, nearest by pre-period index path (fewer donors than fit years,
# so an exact fit needs a degenerate design); (2) a design is flagged degenerate, and condition (a) fails, when its
# fit window is shorter than min_fit_years, it uses as many donors as fit years, or its pre-RMSPE is below rmspe_floor
# (an interpolating fit; effective donors are reported, and the cap keeps them at most half the fit years); (3) every ratio divides by max(pre-RMSPE, rmspe_floor); (4) the placebo eligibility cut is
# max(placebo_prefit_mult × the treated pre-RMSPE, placebo_cut_floor), as E-107, so an interpolating treated fit cannot
# empty the placebo set. Only runs that pass sc_guard use it; the tuning cases run as before.
SC_GUARD = {"donor_cap": 10, "donor_cap_fit_year_share": 0.5, "min_fit_years": 10, "rmspe_floor": 0.01, "placebo_cut_floor": 0.10}


# ---------------------------------------------------------------- estimators (pure Python, small problems)

def simplex_fit(y: list[float], X: list[list[float]], iters: int = ITER, tol: float = FW_TOL) -> dict:
    """min ||y − Σ w_j X_j||² over w ≥ 0, Σ w = 1 by pairwise Frank–Wolfe on the simplex (X: one series per donor).

    Works on the Gram matrix, so each step costs O(J). Stops when the Frank–Wolfe duality gap — an upper bound on how
    far the objective is above its minimum — falls to `tol`; reports iterations, the final gap and whether it got there."""
    J, T = len(X), len(y)
    if J == 0:
        raise ValueError("no donors")
    G = [[sum(X[i][t] * X[j][t] for t in range(T)) for j in range(J)] for i in range(J)]
    b = [sum(X[j][t] * y[t] for t in range(T)) for j in range(J)]
    w = [1.0 / J] * J
    Gw = [sum(G[i][j] * w[j] for j in range(J)) for i in range(J)]
    gap, k = float("inf"), 0
    for k in range(1, iters + 1):
        grad = [2 * (Gw[j] - b[j]) for j in range(J)]
        s = min(range(J), key=grad.__getitem__)
        gap = sum(grad[j] * w[j] for j in range(J)) - grad[s]
        if gap <= tol:
            Gw = [sum(G[i][j] * w[j] for j in range(J)) for i in range(J)]  # no drift from the incremental updates
            grad = [2 * (Gw[j] - b[j]) for j in range(J)]
            s = min(range(J), key=grad.__getitem__)
            gap = sum(grad[j] * w[j] for j in range(J)) - grad[s]
            if gap <= tol:
                break
        a = max((j for j in range(J) if w[j] > 0), key=grad.__getitem__)
        if a == s:
            break
        curv = G[s][s] + G[a][a] - 2 * G[s][a]
        step = (grad[a] - grad[s]) / (2 * curv) if curv > 0 else w[a]
        gamma = max(0.0, min(w[a], step))
        if gamma <= 0:
            break
        w[s] += gamma
        w[a] -= gamma
        if w[a] < 1e-15:
            w[a] = 0.0
        for i in range(J):
            Gw[i] += gamma * (G[i][s] - G[i][a])
    obj = sum((sum(w[j] * X[j][t] for j in range(J)) - y[t]) ** 2 for t in range(T))
    return {"weights": w, "iterations": k, "duality_gap": max(gap, 0.0), "converged": gap <= tol, "objective": obj}


def simplex_weights(y: list[float], X: list[list[float]], iters: int = ITER) -> list[float]:
    return simplex_fit(y, X, iters)["weights"]


def index_series(s: dict[int, float], pre: list[int]) -> dict[int, float] | None:
    m = sum(s[y] for y in pre) / len(pre)
    return {y: v / m for y, v in s.items()} if m > 0 else None


def sc_donor_cap(n_fit_years: int, guard: dict = SC_GUARD) -> int:
    """Most donors a guarded blend may use: below the number of fit years (D-274)."""
    return max(1, min(guard["donor_cap"], int(n_fit_years * guard["donor_cap_fit_year_share"])))


def nearest_path_donors(treated: dict[int, float], pool: dict[str, dict[int, float]], fit: list[int], k: int) -> dict[str, dict[int, float]]:
    """The k donors whose pre-period index paths (each series over its own fit-years mean) are closest to the treated
    unit's (root mean squared difference over the fit years), ties by key. Fit years only: no later year is read."""
    ti = index_series({y: treated[y] for y in fit}, fit)
    if ti is None:
        raise ValueError("treated series has no positive pre-period mean")
    dist = []
    for key in sorted(pool):
        di = index_series({y: pool[key][y] for y in fit}, fit)
        if di is not None:
            dist.append((math.sqrt(sum((ti[y] - di[y]) ** 2 for y in fit) / len(fit)), key))
    return {key: pool[key] for _, key in sorted(dist)[:k]}


def sc_design(core: dict, fit: list[int], guard: dict = SC_GUARD) -> dict:
    """D-274: whether a guarded synthetic-control design is degenerate, and why (an empty list: not degenerate)."""
    n_donors, n_fit = len(core["keys"]), len(fit)
    eff = 1 / sum(v * v for v in core["w"].values()) if core["w"] else 0.0
    why = ([f"fit window {n_fit} years, under {guard['min_fit_years']}"] if n_fit < guard["min_fit_years"] else []) + \
          ([f"{n_donors} donors for {n_fit} fit years"] if n_donors >= n_fit else []) + \
          ([f"pre-RMSPE {core['rmspe_pre']:.2g} below {guard['rmspe_floor']}: an interpolating fit"] if core["rmspe_pre"] < guard["rmspe_floor"] else [])
    return {"degenerate": bool(why), "reasons": why, "donors": n_donors, "fit_years": n_fit, "effective_donors": round(eff, 2)}


def synth_core(treated: dict[int, float], donors: dict[str, dict[int, float]], pre: list[int], post: list[int], rmspe_floor: float = 0.0) -> dict:
    """Raw synthetic-control fit (unrounded). Raises ValueError when the treated series has no positive pre mean.
    rmspe_floor (the guard, D-274): the post/pre ratio divides by max(pre-RMSPE, rmspe_floor)."""
    ti = index_series(treated, pre)
    if ti is None:
        raise ValueError("treated series has no positive pre-period mean")
    di = {k: v for k, v in ((k, index_series(s, pre)) for k, s in donors.items()) if v is not None}
    keys = sorted(di)
    fw = simplex_fit([ti[y] for y in pre], [[di[k][y] for y in pre] for k in keys])
    w = fw["weights"]
    cf = {y: sum(w[j] * di[keys[j]][y] for j in range(len(keys))) for y in pre + post}
    level = sum(treated[y] for y in pre) / len(pre)
    rmspe_pre = math.sqrt(sum((ti[y] - cf[y]) ** 2 for y in pre) / len(pre))
    rmspe_post = math.sqrt(sum((ti[y] - cf[y]) ** 2 for y in post) / len(post))
    den = max(rmspe_pre, rmspe_floor)
    return {"keys": keys, "w": dict(zip(keys, w)), "ti": ti, "cf": cf, "level": level, "rmspe_pre": rmspe_pre,
            "rmspe_post": rmspe_post, "ratio": rmspe_post / den if den > 0 else None, "fw": fw}


def _effect(treated: dict[int, float], core: dict, years: list[int]) -> float:
    return sum(treated[y] - core["cf"][y] * core["level"] for y in years)


def _conv(fw: dict) -> dict:
    return {"iterations": fw["iterations"], "duality_gap": float(f"{fw['duality_gap']:.3g}"), "converged": fw["converged"], "tolerance": FW_TOL}


def synth(treated: dict[int, float], donors: dict[str, dict[int, float]], pre: list[int], post: list[int]) -> dict:
    c = synth_core(treated, donors, pre, post)
    w, cf, level, ti = c["w"], c["cf"], c["level"], c["ti"]
    return {"weights": {k: round(v, 4) for k, v in w.items() if v > 0.005},
            "donors_weight_above_0.001": sum(1 for v in w.values() if v > W_MIN),
            "effective_donors": round(1 / sum(v * v for v in w.values()), 2),
            "counterfactual_units": {y: round(cf[y] * level, 1) for y in post}, "actual_units": {y: treated[y] for y in post},
            "effect_units": round(_effect(treated, c, post), 1), "counterfactual_total": round(sum(cf[y] * level for y in post), 1),
            "rmspe_pre_index": round(c["rmspe_pre"], 4), "rmspe_post_index": round(c["rmspe_post"], 4),
            "post_pre_ratio": round(c["ratio"], 3) if c["ratio"] is not None else None, "convergence": _conv(c["fw"]),
            "path_index": {y: [round(ti[y], 3), round(cf[y], 3)] for y in pre + post}}


def did(treated: dict[str, dict[int, float]], controls: dict[str, dict[int, float]], years: list[int], base: int | list[int], post: list[int]) -> dict:
    """Single-unit mean-change difference-in-differences against equal-weighted never-treated donors (one cohort; not the
    Callaway and Sant'Anna group-time estimator, D-362): ATT(e) on log(1+y) against a base level, the mean
    of log(1+y) over the base years (the last pre-reform years; one year makes the base hostage to a single value)."""
    lg = lambda v: math.log1p(max(v, 0.0))
    bases = base if isinstance(base, list) else [base]
    def b(s: dict[int, float]) -> float:
        return sum(lg(s[y]) for y in bases) / len(bases)
    def mean_change(units: dict[str, dict[int, float]], y: int) -> float:
        return sum(lg(s[y]) - b(s) for s in units.values()) / len(units)
    att = {y: mean_change(treated, y) - mean_change(controls, y) for y in years if y not in bases}
    # In units: each treated unit's counterfactual = its base level carried by the controls' mean log change.
    cf = {y: sum(math.expm1(b(s) + mean_change(controls, y)) for s in treated.values()) for y in post}
    act = {y: sum(s[y] for s in treated.values()) for y in post}
    return {"att_log_by_year": {y: round(v, 4) for y, v in att.items()}, "counterfactual_units": {y: round(cf[y], 1) for y in post},
            "actual_units": act, "effect_units": round(sum(act[y] - cf[y] for y in post), 1), "counterfactual_total": round(sum(cf.values()), 1)}


def count_ratio(treated: dict[int, float], controls: dict[str, dict[int, float]], base: list[int], post: list[int],
                pre: list[int]) -> dict:
    """Count-scale DiD on pooled counts: counterfactual_y = treated base mean × (pooled controls_y ÷ pooled controls'
    base mean). With one treated unit and pooled controls this rate ratio is the two-period Poisson DiD (unit and period
    fixed effects); the Poisson interval ignores over-dispersion, so the placebo spread is the honest uncertainty."""
    pool = {y: sum(s[y] for s in controls.values()) for y in set(base) | set(post) | set(pre)}
    tb, cb = sum(treated[y] for y in base) / len(base), sum(pool[y] for y in base) / len(base)
    if tb <= 0 or cb <= 0:
        raise ValueError("zero base")
    cf = {y: tb * pool[y] / cb for y in post}
    t_post, cf_post = sum(treated[y] for y in post), sum(cf.values())
    rr = t_post / cf_post
    se = math.sqrt(1 / t_post + 1 / sum(treated[y] for y in base) + 1 / sum(pool[y] for y in post) + 1 / sum(pool[y] for y in base)) if t_post > 0 else None
    pre_ratio = {y: round(treated[y] / (tb * pool[y] / cb), 3) for y in pre if y not in base and pool[y] > 0}
    return {"rate_ratio": round(rr, 3), "log_rate_ratio": round(math.log(rr), 4) if rr > 0 else float("-inf"),
            "poisson_90pct_rate_ratio": [round(rr * math.exp(-1.645 * se), 3), round(rr * math.exp(1.645 * se), 3)] if se else None,
            "counterfactual_units": {y: round(v, 1) for y, v in cf.items()}, "counterfactual_total": round(cf_post, 1),
            "effect_units": round(t_post - cf_post, 1), "pre_period_actual_over_counterfactual": pre_ratio}


def placebo_space(fn, donors: dict, n_max: int = 60) -> list[float]:
    """Each donor (up to n_max, in key order) treated in turn against the rest: the estimator's value for it. A placebo
    that fails (exception or None) is dropped, never scored."""
    out = []
    for k in sorted(donors)[:n_max]:
        rest = {j: v for j, v in donors.items() if j != k}
        try:
            v = fn(donors[k], rest, k)
        except (ZeroDivisionError, KeyError, TypeError, ValueError):
            continue
        if v is not None:
            out.append(v)
    return out


def pctile(xs: list[float], v: float, digits: int | None = 3) -> float:
    """Share of placebo values at least as large in absolute value, the treated unit counted in (rank-based p-value)."""
    p = (1 + sum(1 for x in xs if abs(x) >= abs(v))) / (1 + len(xs))
    return round(p, digits) if digits is not None else p


def _sign(v: float) -> int:
    return (v > 0) - (v < 0)


def _sd(xs: list[float]) -> float:
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1))


# ---------------------------------------------------------------- one specification (variant) and the D-084 gate

def run_variant(*, sc_treated: dict[int, float], sc_donors: dict[str, dict[int, float]], sc_pre: list[int], sc_post: list[int],
                did_treated: dict[str, dict[int, float]], did_controls: dict[str, dict[int, float]],
                did_groups: dict[str, list[str]], did_years: list[int], did_pre: list[int], base: list[int],
                scored: list[int], did_stat: str, sc_guard: dict | None = None) -> dict:
    """Both estimators for one base/fit-window choice, with every quantity the D-084 gate reads.

    did_groups: donor groups left out / treated in turn for the DiD placebos and leave-one-out (California: states,
    Minneapolis: single cities). did_stat: the DiD placebo statistic, "effect_share" (effect ÷ counterfactual over the
    scored years) or "mean_post_att" (mean ATT over the scored years). did_pre: the pre-reform years; the pre-trend is
    every one of them outside the base. sc_guard (D-274, SC_GUARD): sc_donors is the pool; the treated blend and each
    placebo's blend use the nearest donors by pre-period path under the cap, with the floors and the degenerate-design
    flag described at SC_GUARD. None (the tuning cases): every donor in every blend, as before."""
    # synthetic control
    floor = sc_guard["rmspe_floor"] if sc_guard else 0.0
    pick = (lambda t, pool: nearest_path_donors(t, pool, sc_pre, sc_donor_cap(len(sc_pre), sc_guard))) if sc_guard else (lambda t, pool: pool)
    core = synth_core(sc_treated, pick(sc_treated, sc_donors), sc_pre, sc_post, floor)
    design = sc_design(core, sc_pre, sc_guard) if sc_guard else None
    sc_eff = _effect(sc_treated, core, scored)
    plac, failed = [], {"error": 0, "no_ratio": 0, "not_converged": 0}
    for k in sorted(sc_donors):
        rest = {j: v for j, v in sc_donors.items() if j != k}
        try:
            ck = synth_core(sc_donors[k], pick(sc_donors[k], rest), sc_pre, sc_post, floor)
        except (ZeroDivisionError, ValueError):
            failed["error"] += 1
            continue
        if ck["ratio"] is None:
            failed["no_ratio"] += 1
        elif not ck["fw"]["converged"]:
            failed["not_converged"] += 1
        else:
            plac.append((ck["rmspe_pre"], ck["ratio"]))
    cut = max(GATE["placebo_prefit_mult"] * core["rmspe_pre"], sc_guard["placebo_cut_floor"] if sc_guard else 0.0)
    elig = [r for p, r in plac if p <= cut]
    ratio = core["ratio"] if core["ratio"] is not None else float("inf")
    sc_p_raw = (1 + sum(1 for r in elig if r >= ratio)) / (1 + len(elig))
    sc_p = round(sc_p_raw, 3)
    sc_p_all = round((1 + sum(1 for _, r in plac if r >= ratio)) / (1 + len(plac)), 3)
    loo = {}
    for k, wk in sorted(core["w"].items()):
        if wk > W_MIN:
            ck = synth_core(sc_treated, {j: v for j, v in sc_donors.items() if j != k and (not sc_guard or j in core["w"])}, sc_pre, sc_post, floor)
            loo[k] = {"weight": round(wk, 4), "effect_scored_units": round(_effect(sc_treated, ck, scored), 1), "converged": ck["fw"]["converged"]}
    loo_eff = [v["effect_scored_units"] for v in loo.values()]
    sc_loo_stable = _sign(sc_eff) != 0 and all(_sign(v) == _sign(sc_eff) for v in loo_eff)
    sc = {"fit_years": [sc_pre[0], sc_pre[-1]], "evaluation_years": sc_post, "rmspe_pre_index": round(core["rmspe_pre"], 4),
          "post_pre_ratio": round(core["ratio"], 3) if core["ratio"] is not None else None, "convergence": _conv(core["fw"]),
          "weights": {k: round(v, 4) for k, v in core["w"].items() if v > 0.005},
          "counterfactual_scored_units": round(sum(core["cf"][y] * core["level"] for y in scored), 1),
          "effect_scored_units": round(sc_eff, 1),
          "placebo_space": {"n_run": len(sc_donors), "n_dropped": failed, "n_kept": len(plac), "n_eligible_prefit": len(elig),
                            "prefit_cut_rmspe": round(cut, 4), "p_restricted": sc_p, "p_unrestricted": sc_p_all},
          "leave_one_donor_out": {"donors": loo, "effect_range": [min(loo_eff, default=None), max(loo_eff, default=None)],
                                  "sign_stable": sc_loo_stable}}
    if design is not None:
        sc["design"] = design | {"guard": dict(sc_guard), "donors_used": sorted(core["keys"])}
    # difference-in-differences
    def stat(r: dict) -> float:
        if did_stat == "effect_share":
            return r["effect_units"] / r["counterfactual_total"]
        return sum(r["att_log_by_year"][y] for y in scored) / len(scored)
    def pre_rms(r: dict) -> float:
        v = [r["att_log_by_year"][y] for y in did_pre if y not in base]
        return math.sqrt(sum(x * x for x in v) / len(v))
    d = did(did_treated, did_controls, did_years, base, scored)
    pre_att = {y: d["att_log_by_year"][y] for y in did_pre if y not in base}
    post_att = [d["att_log_by_year"][y] for y in scored]
    d_stat, d_rms = stat(d), pre_rms(d)
    dplac, dfail, dloo = [], 0, []
    for g, keys in sorted(did_groups.items()):
        ks = set(keys)
        rest = {k: v for k, v in did_controls.items() if k not in ks}
        dloo.append(did(did_treated, rest, did_years, base, scored)["effect_units"])
        try:
            r = did({k: did_controls[k] for k in keys}, rest, did_years, base, scored)
            dplac.append((pre_rms(r), stat(r)))
        except (ZeroDivisionError, ValueError, KeyError):
            dfail += 1
    dcut = GATE["placebo_prefit_mult"] * d_rms
    delig = [s for p, s in dplac if p <= dcut]
    d_p_raw = pctile(delig, d_stat, None)
    d_p = round(d_p_raw, 3)
    d_loo_stable = _sign(d["effect_units"]) != 0 and all(_sign(v) == _sign(d["effect_units"]) for v in dloo)
    max_pre = max(abs(v) for v in pre_att.values())
    min_post = min(abs(v) for v in post_att)
    same_sign = len({_sign(v) for v in post_att}) == 1 and _sign(post_att[0]) != 0
    dd = {"base": [base[0], base[-1]], "att_log_by_year": d["att_log_by_year"], "pre_trend_years": [min(pre_att), max(pre_att)],
          "max_abs_pre_trend": round(max_pre, 4), "pre_trend_rms": round(d_rms, 4), "pre_trend_sd": round(_sd(list(pre_att.values())), 4),
          "post_att_scored": dict(zip(scored, post_att)), "min_abs_post_att": round(min_post, 4), "post_att_same_sign": same_sign,
          "counterfactual_scored_units": d["counterfactual_total"], "effect_scored_units": d["effect_units"],
          "placebo": {"unit": "donor group treated in turn", "statistic": did_stat, "treated_statistic": round(d_stat, 4),
                      "n_run": len(did_groups), "n_dropped": dfail, "n_eligible_prefit": len(delig), "prefit_cut_rms": round(dcut, 4),
                      "p_restricted": d_p, "p_unrestricted": pctile([s for _, s in dplac], d_stat)},
          "leave_one_donor_out": {"n": len(dloo), "effect_range": [min(dloo, default=None), max(dloo, default=None)], "sign_stable": d_loo_stable}}
    cond = {
        "a_synthetic_prefit": {"pass": core["fw"]["converged"] and core["rmspe_pre"] <= GATE["sc_rmspe_pre_max"] and not (design and design["degenerate"]),
                               "value": round(core["rmspe_pre"], 4), "threshold": GATE["sc_rmspe_pre_max"], "converged": core["fw"]["converged"],
                               **({"degenerate_design": design["reasons"]} if design and design["degenerate"] else {})},
        "b_did_pretrend": {"pass": same_sign and max_pre <= GATE["did_pre_over_post_max"] * min_post,
                           "value": round(max_pre, 4), "threshold": round(GATE["did_pre_over_post_max"] * min_post, 4), "post_same_sign": same_sign},
        "c_placebo_rank": {"pass": len(elig) >= GATE["placebo_min_eligible"] and sc_p_raw <= GATE["placebo_p_max"]
                           and len(delig) >= GATE["placebo_min_eligible"] and d_p_raw <= GATE["placebo_p_max"],
                           "synthetic_p": sc_p, "synthetic_eligible": len(elig), "did_p": d_p, "did_eligible": len(delig),
                           "threshold": GATE["placebo_p_max"]},
        "d_leave_one_out": {"pass": sc_loo_stable and d_loo_stable, "synthetic_sign_stable": sc_loo_stable, "did_sign_stable": d_loo_stable},
    }
    return {"synthetic_control": sc, "did": dd, "conditions": cond,
            "estimators_agree_in_sign": _sign(sc_eff) == _sign(d["effect_units"]), "_did_raw": d}


def gate(variants: dict[str, dict]) -> dict:
    """D-084: "estimated effect" only if every condition holds in every variant; else "inconclusive — no attribution"."""
    failed = {name: [c for c, v in r["conditions"].items() if not v["pass"]] for name, r in variants.items()}
    ok = all(not f for f in failed.values())
    return {"label": EFFECT if ok else INCONCLUSIVE, "failed_conditions": failed, "thresholds": dict(GATE), "decision": "D-084",
            "independence": "The synthetic control and the difference-in-differences use the same donors and the same series, "
                            "so they are not independent: agreement between them is one piece of evidence, not two.",
            "wording": "Inconclusive means the data cannot attribute an effect; it does not mean zero effect, and it does not mean "
                       "the model is consistent with the outcome."}


# ---------------------------------------------------------------- charts (plain SVG)

def _nice_step(span: float) -> float:
    raw = span / 6 if span > 0 else 0.1
    mag = 10 ** math.floor(math.log10(raw))
    return next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)


def svg_event_study(title: str, att: dict[int, float], placebo: dict[int, list[float]], ref: int, path: Path, *,
                    base: list[int], gap_years: list[int] = (), caption: list[str] = (), footer: list[str] = (), y_label: str = "log(1 + permits)") -> None:
    """Event study over the full fitted window: ATT by year with the middle 90% of placebo estimates; y-axis ticks, a
    labelled zero line, the base years and any gap year marked; caption and footer lines below the plot."""
    years_all = sorted(set(att) | set(base) | set(gap_years))
    bands = {y: (p[len(p) // 20], p[(19 * len(p)) // 20]) for y, p in ((y, sorted(v)) for y, v in placebo.items()) if len(p) >= 10}
    vals = list(att.values()) + [v for ab in bands.values() for v in ab]
    caption = [w for line in caption for w in textwrap.wrap(line, 112)]
    footer = [w for line in footer for w in textwrap.wrap(line, 122)]
    lo, hi = min(vals + [0.0]), max(vals + [0.0])
    step = _nice_step(hi - lo)
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    W, L, R, TOP, PH, line_h = 760, 58, 20, 34, 260, 14
    H = TOP + PH + 34 + line_h * (len(caption) + len(footer)) + 10
    x0, x1 = years_all[0], years_all[-1]
    bw = (W - L - R) / (x1 - x0 + 1)
    X = lambda y: L + (y - x0 + 0.5) * bw
    Y = lambda v: TOP + (hi - v) / (hi - lo) * PH
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
             f'<rect width="{W}" height="{H}" fill="#fff"/>',
             f'<text x="{L}" y="20" font-size="13" font-weight="bold">{esc(title)}</text>']
    for y in base:
        parts.append(f'<rect x="{X(y) - bw / 2:.1f}" y="{TOP}" width="{bw:.1f}" height="{PH}" fill="#e8f0e0"/>')
    parts.append(f'<text x="{X(base[len(base) // 2]):.1f}" y="{TOP + 12}" text-anchor="middle" fill="#4a6b2a">base years</text>')
    for y in gap_years:
        parts.append(f'<rect x="{X(y) - bw / 2:.1f}" y="{TOP}" width="{bw:.1f}" height="{PH}" fill="#f3e3e3"/>')
        parts.append(f'<text x="{X(y):.1f}" y="{TOP + 24}" text-anchor="middle" fill="#8a3030">{y}: no data</text>')
    parts.append(f'<line x1="{L}" y1="{TOP}" x2="{L}" y2="{TOP + PH}" stroke="#333"/>')
    for i in range(int(round((hi - lo) / step)) + 1):
        v = lo + i * step
        yy = Y(v)
        if abs(v) > step / 1000:
            parts.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{W - R}" y2="{yy:.1f}" stroke="#eee"/>')
        parts.append(f'<line x1="{L - 4}" y1="{yy:.1f}" x2="{L}" y2="{yy:.1f}" stroke="#333"/>')
        parts.append(f'<text x="{L - 6}" y="{yy + 4:.1f}" text-anchor="end">{round(v, 6):g}</text>')
    parts.append(f'<text x="14" y="{TOP + PH / 2:.1f}" transform="rotate(-90 14 {TOP + PH / 2:.1f})" text-anchor="middle">ATT, {y_label}</text>')
    parts.append(f'<line x1="{L}" y1="{Y(0):.1f}" x2="{W - R}" y2="{Y(0):.1f}" stroke="#555"/>')
    parts.append(f'<text x="{X(base[len(base) // 2]):.1f}" y="{Y(0) - 4:.1f}" text-anchor="middle" fill="#333" font-size="10">0 = donors</text>')
    rx = X(ref) - bw / 2
    parts.append(f'<line x1="{rx:.1f}" y1="{TOP}" x2="{rx:.1f}" y2="{TOP + PH}" stroke="#888" stroke-dasharray="4 3"/>')
    parts.append(f'<text x="{rx + 3:.1f}" y="{TOP + PH - 4}" fill="#555">reform</text>')
    every = 1 if len(years_all) <= 15 else 2
    for y in years_all:
        if (y - x0) % every == 0:
            parts.append(f'<text x="{X(y):.1f}" y="{TOP + PH + 15}" text-anchor="middle">{y}</text>')
        if y in bands:
            a, b = bands[y]
            parts.append(f'<rect x="{X(y) - 4:.1f}" y="{Y(b):.1f}" width="8" height="{max(1, Y(a) - Y(b)):.1f}" fill="#cfcfcf"/>')
        if y in att:
            parts.append(f'<circle cx="{X(y):.1f}" cy="{Y(att[y]):.1f}" r="3.5" fill="#1f4e79"/>')
    yy = TOP + PH + 34
    for i, line in enumerate(caption):
        parts.append(f'<text x="{L}" y="{yy + i * line_h}">{esc(line)}</text>')
    yy += line_h * len(caption)
    for i, line in enumerate(footer):
        parts.append(f'<text x="{L}" y="{yy + i * line_h}" font-size="10" fill="#666">{esc(line)}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n")


def _run_stamp() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "pipeline/effect_estimation.py"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sha, dirty = "unknown", ""
    return f"code {sha}{' (uncommitted changes)' if dirty else ''}, run {dt.date.today().isoformat()}"


def _caption(v: dict, placebo_att: dict[int, list[float]], g: dict, unit_label: str = "log(1 + permits)") -> list[str]:
    d = v["did"]
    n_pl = max((len(x) for x in placebo_att.values()), default=0)
    failed = "; ".join(f"{k}: {', '.join(c[:1] for c in f) or 'none'}" for k, f in g["failed_conditions"].items())
    return [f"Dots: DiD ATT on {unit_label}, every DiD year shown; solid line at 0 = the same change as the donors; grey bars: middle 90% of {n_pl} placebo (donor) estimates per year.",
            f"Pre-period spread (years {d['pre_trend_years'][0]}–{d['pre_trend_years'][1]} outside the base): max |ATT| {d['max_abs_pre_trend']:.2f}, "
            f"SD {d['pre_trend_sd']:.2f}; smallest scored post ATT {d['min_abs_post_att']:.2f}.",
            f"D-084 gate: {g['label']} (failed conditions by variant — {failed})."]


# ---------------------------------------------------------------- cases

def _sealed_counties() -> set[str]:
    out = set()
    for s in sealed_places():
        if s.get("geoid") == "2634000":
            out.add("26081")
    return out | {"53063", "37183", "37063", "26081"}  # Spokane, Wake, Durham, Kent counties (sealed cities' counties)


def _public(v: dict) -> dict:
    return {k: x for k, x in v.items() if not k.startswith("_")}


def _time_placebo(fake: dict, sc: dict, fake_year: int, eff_key: str) -> dict:
    return {"fake_reform": fake_year, "post_pre_ratio": fake["post_pre_ratio"], eff_key: fake["effect_units"],
            "treated_post_pre_ratio": sc["post_pre_ratio"], "exceeds_treated": (fake["post_pre_ratio"] or 0) > (sc["post_pre_ratio"] or 0)}


def ca_adu_2017() -> dict:
    years = list(range(2007, 2020))
    pre, post, base = list(range(2007, 2017)), [2018, 2019], [2014, 2015, 2016]
    p = pl.read_parquet(ROOT / "data/processed/permits_county_annual.parquet").filter(pl.col("year").is_between(2007, 2019))
    excl_states, excl_counties = {"41", "33", "26"}, _sealed_counties()
    p = p.filter(~pl.col("state_fips").is_in(list(excl_states)) & ~pl.col("geoid").is_in(list(excl_counties)))
    assert_no_sealed(p, "ca_adu_2017 effect estimation")  # D-087: every sealed county-year is already out (whole counties)
    full = p.group_by("geoid").agg(n=pl.len(), m=pl.col("units_1").mean()).filter((pl.col("n") == len(years)) & (pl.col("m") >= 20))
    p = p.filter(pl.col("geoid").is_in(full["geoid"].to_list()))
    series: dict[str, dict[int, float]] = {}
    for g, y, u in p.select("geoid", "year", "units_1").iter_rows():
        series.setdefault(g, {})[int(y)] = float(u)
    treated = {g: s for g, s in series.items() if g.startswith("06")}
    controls = {g: s for g, s in series.items() if not g.startswith("06")}
    by_state: dict[str, list[str]] = {}
    for g in controls:
        by_state.setdefault(g[:2], []).append(g)
    # synthetic control at state level
    st_tot: dict[str, dict[int, float]] = {}
    for g, s in series.items():
        for y, v in s.items():
            st_tot.setdefault(g[:2], {}).setdefault(y, 0.0)
            st_tot[g[:2]][y] += v
    ca = st_tot.pop("06")
    # Variants: main (base 2014–16, synthetic control fitted 2007–2016) and anticipation-free (the laws passed in
    # 2016: base 2013–15, synthetic control fitted 2007–2015, 2016 left out of fit and evaluation).
    specs = {"main_base_2014_2016": ([2014, 2015, 2016], list(range(2007, 2017))),
             "anticipation_free_base_2013_2015": ([2013, 2014, 2015], list(range(2007, 2016)))}
    variants = {name: run_variant(sc_treated=ca, sc_donors=st_tot, sc_pre=sc_pre, sc_post=[2017, 2018, 2019],
                                  did_treated=treated, did_controls=controls, did_groups=by_state, did_years=years,
                                  did_pre=pre, base=b, scored=post, did_stat="effect_share")
                for name, (b, sc_pre) in specs.items()}
    g = gate(variants)
    main = variants["main_base_2014_2016"]
    sc = synth(ca, st_tot, pre, [2017, 2018, 2019])
    fake = synth(ca, st_tot, list(range(2007, 2013)), [2013, 2014, 2015])
    placebo_att = {y: [] for y in years if y not in base}
    for st, gs in sorted(by_state.items()):
        r = did({c: controls[c] for c in gs}, {c: s for c, s in controls.items() if c[:2] != st}, years, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
    run = json.loads((ROOT / "outputs/retrocasts/ca_adu_2017/run_06.json").read_text())
    sy = run["score_years"]
    model = {"baseline_2018_2019": sy["baseline"], "adu_increment_net_2018_2019": sy["scenarios"]["adu_benchmark"]["increment_net"],
             "adu_gross_2018_2019": sy["scenarios"]["adu_benchmark"]["adu_permits_gross"],
             "note": "The model's baseline is all permits (units_total); the estimators use 1-unit permits, where detached ADUs are counted when BPS counts them at all (conversions are excluded by BPS definition), so a comparison would be with the ADU increment, not the baseline level."}
    sens = {name: {"did_effect_scored_units": v["did"]["effect_scored_units"], "synthetic_effect_scored_units": v["synthetic_control"]["effect_scored_units"]}
            for name, v in variants.items()}
    all_eff = [x for s in sens.values() for x in s.values()]
    passed = g["label"] == EFFECT
    res = {"case": "ca_adu_2017", "outcome": "BPS 1-unit permits by county, 2007–2019", "treated_counties": len(treated), "control_counties": len(controls),
           "excluded": "Oregon and New Hampshire (own ADU reforms), Michigan (sealed Grand Rapids's county), sealed cities' counties",
           "result_label": g["label"], "gate": g,
           "variants": {k: _public(v) for k, v in variants.items()},
           "base_year_sensitivity": {"by_variant": sens, "effect_range_scored_units": [min(all_eff), max(all_eff)],
                                     "note": "Main base 2014–16 includes 2016, when the laws passed (anticipation); the anticipation-free variant uses 2013–15 and fits the synthetic control through 2015."},
           "synthetic_control_main_detail": sc,
           "synthetic_placebo_time": _time_placebo(fake, sc, 2013, "effect_units_2013_2015"),
           "model": model,
           "comparison_with_model": {"label": EFFECT if passed else "inconclusive",
                                     "note": "" if passed else "No model-vs-effect comparison is drawn: the effect estimate did not pass the D-084 gate."}}
    svg_event_study("California 2017 ADU laws: 1-unit permits, CA counties vs other states (base 2014–16)", main["_did_raw"]["att_log_by_year"],
                    placebo_att, 2017, CASE_OUT / "ca_adu_2017/event_study.svg", base=base,
                    caption=_caption(main, placebo_att, g),
                    footer=[f"Source: Census BPS county annual permits (1-unit), 2007–2019. n = {len(treated)} CA counties; donors {len(controls)} counties in {len(by_state)} states.",
                            f"Glassbox pipeline/effect_estimation.py, {_run_stamp()}."])
    return res


def region_donor_series(case_id: str, region: tuple[str, str], years, *, cache_key: str) -> tuple[dict[str, dict[int, float]], dict]:
    """Donor cities for a city case whose donors come from BPS region place files that also hold sealed places
    (D-102; SEALED_ROW_FILTER cases only — any other case refuses). Every row is kept EXCEPT a sealed place's rows in
    its sealed years (fresh_cases.json sealed_places), which are dropped at parse time, counted and never returned;
    files holding a seal whose case is not yet scored are read in memory only. Returns units in 2–4 unit buildings by city
    (state + BPS ID) and year — the treated city included, for the caller to set apart — and the read record (files,
    checksums, rows dropped), which is also logged. A sealed place's series lacks its sealed years, so a full-record
    donor rule leaves it out."""
    by_year, files = region_place_rows(case_id, region, years, cache_key=cache_key, purpose="effect estimation: donor cities (D-084)")
    series: dict[str, dict[int, float]] = {}
    for y, rows in by_year.items():
        for r in rows:
            k = r["state_fips"] + r["bps_id"]
            series.setdefault(k, {}).setdefault(y, 0.0)
            series[k][y] += r["units_2"] + r["units_34"]
    return series, {"decision": SEALED_ROW_FILTER[case_id], "region": region[0], "files": files}


def mpls_2040_2019() -> dict:
    from adapters.national import census_bps_place as bp
    case_dir = CASE_OUT / "mpls_2040_2019"
    score = json.loads((case_dir / "score.json").read_text())
    pre_years, post = list(range(2000, 2019)), list(range(2020, 2025))
    base = [2016, 2017, 2018]
    # Donor states with their own statewide 2–4 unit reforms in 2020–24 are left out (Maine LD 2003, Vermont HOME Act).
    reformed_states = {"23": "Maine LD 2003 (2–4 units, in effect 2023–24)", "50": "Vermont HOME Act (2023)"}
    asof = pl.read_parquet(ROOT / "data/asof/mpls_2040_2019/permits_place_annual.parquet").filter(pl.col("geoid") == "2743000")
    mpls = {int(r["year"]): float(r["units_2"] + r["units_34"]) for r in asof.iter_rows(named=True) if r["year"] >= 2000}
    mpls |= {int(y): float(v) for y, v in score["outcome_notes"]["by_year"].items()}  # D-079 rows only
    assert all(y in mpls for y in pre_years + post) and 2019 not in mpls
    # Donors: Northeast-region cities (no sealed place in that region), full 2000–2024 records, pre mean ≥ 10.
    if any(bp._region(s.get("state") or s["geoid"][:2])[1] == "ne" for s in sealed_places()):
        raise SystemExit("a Northeast place is sealed: donors would need another region")
    raw, _ = _fetch("bps_place_effect_ne", [(f"https://www2.census.gov/econ/bps/Place/Northeast%20Region/ne{y}a.txt", f"ne{y}a.txt") for y in range(2000, 2025)])
    donors: dict[str, dict[int, float]] = {}
    for y in range(2000, 2025):
        if y == 2019:
            continue
        for r in bp._rows(raw / f"ne{y}a.txt"):
            k = r["state_fips"] + r["bps_id"]
            donors.setdefault(k, {}).setdefault(y, 0.0)
            donors[k][y] += r["units_2"] + r["units_34"]
    yrs = pre_years + post
    donors = {k: s for k, s in donors.items() if k[:2] not in reformed_states and all(y in s for y in yrs) and sum(s[y] for y in pre_years) / len(pre_years) >= 10}
    mp = {y: mpls[y] for y in yrs}
    # Variants: main (base 2016–18, synthetic control fitted 2005–2018) and anticipation-free (the 2040 plan was drafted
    # and adopted in 2018: base 2015–17, synthetic control fitted 2005–2017, 2018 left out of fit and evaluation).
    specs = {"main_base_2016_2018": ([2016, 2017, 2018], list(range(2005, 2019))),
             "anticipation_free_base_2015_2017": ([2015, 2016, 2017], list(range(2005, 2018)))}
    variants = {name: run_variant(sc_treated=mp, sc_donors=donors, sc_pre=sc_pre, sc_post=post, did_treated={"mpls": mpls},
                                  did_controls=donors, did_groups={k: [k] for k in donors}, did_years=yrs, did_pre=pre_years,
                                  base=b, scored=post, did_stat="mean_post_att")
                for name, (b, sc_pre) in specs.items()}
    g = gate(variants)
    main = variants["main_base_2016_2018"]
    sc = synth(mp, donors, list(range(2005, 2019)), post)
    fake = synth(mp, donors, list(range(2005, 2014)), list(range(2014, 2019)))
    placebo_att = {y: [] for y in yrs if y not in base}
    for k in sorted(donors):
        r = did({k: donors[k]}, {j: v for j, v in donors.items() if j != k}, yrs, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
    # Count scale: ratio of pooled counts, both bases, with a placebo spread (each donor city treated in turn).
    counts = {}
    for name, (b, _) in specs.items():
        cr = count_ratio(mpls, donors, b, post, pre_years)
        lrr = placebo_space(lambda t, rest, k: count_ratio(t, rest, b, post, pre_years)["log_rate_ratio"], donors, n_max=len(donors))
        counts[name] = cr | {"placebo": {"n_kept": len(lrr), "n_dropped": len(donors) - len(lrr), "p_log_rate_ratio": pctile(lrr, cr["log_rate_ratio"])}}
    run = json.loads((ROOT / "outputs/retrocasts/mpls_2040_2019/run_27.json").read_text())
    s24 = run["place"]["structure_2_4"]
    model = {"baseline_2020_2024": s24["baseline_five_year_total"], "missing_middle_added": s24["missing_middle_gross_units_added"],
             "parking": s24["parking_uplift_units"], "with_reform": s24["with_reform_five_year_total"]}
    actual = sum(mpls[y] for y in post)
    sens = {name: {"did_effect_units": v["did"]["effect_scored_units"], "synthetic_effect_units": v["synthetic_control"]["effect_scored_units"],
                   "count_ratio_effect_units": counts[name]["effect_units"]} for name, v in variants.items()}
    all_eff = [x for s in sens.values() for x in s.values()]
    passed = g["label"] == EFFECT
    unattributed = {name: {"synthetic_control": {"counterfactual_units": v["synthetic_control"]["counterfactual_scored_units"],
                                                 "actual_minus_counterfactual": v["synthetic_control"]["effect_scored_units"]},
                           "did": {"counterfactual_units": v["did"]["counterfactual_scored_units"],
                                   "actual_minus_counterfactual": v["did"]["effect_scored_units"]},
                           "count_ratio": {"counterfactual_units": counts[name]["counterfactual_total"],
                                           "actual_minus_counterfactual": counts[name]["effect_units"]}}
                    for name, v in variants.items()}
    skew = model["baseline_2020_2024"]["p50"] + model["missing_middle_added"]["p50"] + model["parking"]["p50"]
    attribution = {"label": EFFECT if passed else "inconclusive",
                   "note": ("" if passed else "No model-vs-effect comparison is drawn: the effect estimate did not pass the D-084 gate, so the "
                            "scored miss cannot be split between the city baseline and the reform increment. ")
                   + f"Separately (arithmetic on the forecast alone, no estimate involved): component medians do not add — baseline p50 + increment p50 = {skew}, "
                     f"while the with-reform median is {model['with_reform']['p50']}; the right skew of the combined forecast accounts for part of the scored gap ({model['with_reform']['p50']} − {actual:g}).",
                   "point_values_not_attributed": unattributed}
    res = {"case": "mpls_2040_2019", "outcome": "units in 2–4 unit buildings, Minneapolis, BPS place files (2019 left out under D-078)",
           "rows_used": "Minneapolis 2000–2018 from the as-of build; 2020–2024 from score.json (D-079); Northeast-region donor cities 2000–2024 (no sealed place in that region); no Midwest file opened",
           "donors": len(donors), "actual_2020_2024": actual,
           "result_label": g["label"], "gate": g,
           "variants": {k: _public(v) for k, v in variants.items()},
           "count_scale_did": counts | {"note": "Ratio of pooled counts (two-period Poisson DiD): avoids log(1 + y) on Minneapolis's small counts; robustness line only, not part of the gate."},
           "base_year_sensitivity": {"by_variant": sens, "effect_range_units": [min(all_eff), max(all_eff)],
                                     "note": "Main base 2016–18 includes 2018, when the 2040 plan was drafted and adopted (anticipation); the anticipation-free variant uses 2015–17 and fits the synthetic control through 2017."},
           "synthetic_control_main_detail": sc,
           "synthetic_placebo_time": _time_placebo(fake, sc, 2014, "effect_units_2014_2018"),
           "excluded_donor_states": reformed_states,
           "fit_window": "synthetic control fitted on 2005–2018 (main) or 2005–2017 and evaluated on 2020–2024; 2019 is a gap year (D-078); difference-in-differences base = mean of 2016–2018 (main) or 2015–2017",
           "model": model, "attribution": attribution}
    svg_event_study("Minneapolis 2040: units in 2–4 unit buildings vs Northeast cities (base 2016–18)", main["_did_raw"]["att_log_by_year"],
                    placebo_att, 2020, case_dir / "event_study.svg", base=base, gap_years=[2019], y_label="log(1 + units)",
                    caption=_caption(main, placebo_att, g, "log(1 + units)"),
                    footer=["log(1 + y) on small counts (Minneapolis 2–4 unit permits are single to double digits a year) bends this scale; see count_scale_did in effect_estimation.json.",
                            f"Source: Census BPS place files; Minneapolis 2000–2018 as-of build, 2020–2024 D-079 score rows, 2019 left out (D-078). n = 1 treated city, {len(donors)} Northeast donor cities.",
                            f"Glassbox pipeline/effect_estimation.py, {_run_stamp()}."])
    return res


def portland_rip_2020() -> dict:
    """Portland RIP (D-099, tuning): units in 2–4 unit buildings, 2000–2019 from the as-of build, 2021–2025 from the score
    record only; 2020 (adoption year, before the 2021-08-01 effective date) is a gap year left out of fit and evaluation.
    Donors: West-region cities through the D-102 loader (sealed places' sealed years dropped at parse time, never
    returned), full 2000–2025 records (2020 not required), pre mean >= 10, states with their own statewide 2–4 unit or
    middle-housing laws in 2021–25 left out."""
    from adapters.national import census_bps_place as bp
    case_dir = CASE_OUT / "portland_rip_2020"
    score = json.loads((case_dir / "score.json").read_text())
    pre_years, post = list(range(2000, 2020)), list(range(2021, 2026))
    reformed_states = {"41": "Oregon HB 2001 (2019; middle housing in every city over 10,000 by 2021–22) — Portland's own state",
                       "53": "Washington HB 1110 (2023, middle housing) and sealed Spokane",
                       "06": "California SB 9 (2022, two homes and lot splits) and ADU laws",
                       "30": "Montana SB 323 / SB 528 (2023; sealed from 2024)"}
    asof = pl.read_parquet(ROOT / "data/asof/portland_rip_2020/permits_place_annual.parquet").filter(pl.col("geoid") == "4159000")
    pdx = {int(r["year"]): float(r["units_2"] + r["units_34"]) for r in asof.iter_rows(named=True) if r["year"] >= 2000}
    pdx |= {int(y): float(v) for y, v in score["outcome_notes"]["by_year"].items()}  # D-099 score rows only
    assert all(y in pdx for y in pre_years + post) and 2020 not in pdx
    series, read = region_donor_series("portland_rip_2020", bp._region("41"), range(2000, 2026), cache_key="bps_place_effect_we")
    yrs = pre_years + post
    donors = {k: s for k, s in series.items() if k[:2] not in reformed_states and all(y in s for y in yrs)
              and sum(s[y] for y in pre_years) / len(pre_years) >= 10}
    donors = {k: {y: v for y, v in s.items() if y != 2020} for k, s in donors.items()}
    pp = {y: pdx[y] for y in yrs}
    # Variants: main (base 2017–19, synthetic control fitted 2005–2019) and anticipation-free (the Proposed Draft was
    # released 2018-04-02: base 2015–17, fit 2005–2017, 2018–2019 left out of fit).
    specs = {"main_base_2017_2019": ([2017, 2018, 2019], list(range(2005, 2020))),
             "anticipation_free_base_2015_2017": ([2015, 2016, 2017], list(range(2005, 2018)))}
    variants = {name: run_variant(sc_treated=pp, sc_donors=donors, sc_pre=sc_pre, sc_post=post, did_treated={"pdx": pdx},
                                  did_controls=donors, did_groups={k: [k] for k in donors}, did_years=yrs, did_pre=pre_years,
                                  base=b, scored=post, did_stat="mean_post_att")
                for name, (b, sc_pre) in specs.items()}
    g = gate(variants)
    main = variants["main_base_2017_2019"]
    base = [2017, 2018, 2019]
    sc = synth(pp, donors, list(range(2005, 2020)), post)
    fake = synth(pp, donors, list(range(2005, 2015)), list(range(2015, 2020)))
    placebo_att = {y: [] for y in yrs if y not in base}
    for k in sorted(donors):
        r = did({k: donors[k]}, {j: v for j, v in donors.items() if j != k}, yrs, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
    counts = {}
    for name, (b, _) in specs.items():
        cr = count_ratio(pdx, donors, b, post, pre_years)
        lrr = placebo_space(lambda t, rest, k: count_ratio(t, rest, b, post, pre_years)["log_rate_ratio"], donors, n_max=len(donors))
        counts[name] = cr | {"placebo": {"n_kept": len(lrr), "n_dropped": len(donors) - len(lrr), "p_log_rate_ratio": pctile(lrr, cr["log_rate_ratio"])}}
    run = json.loads((ROOT / "outputs/retrocasts/portland_rip_2020/run_41.json").read_text())
    s24 = run["place"]["structure_2_4"]
    model = {"baseline_2021_2025": s24["baseline_five_year_total"], "missing_middle_added": s24["missing_middle_gross_units_added"],
             "parking": s24["parking_uplift_units"], "with_reform": s24["with_reform_five_year_total"]}
    actual = sum(pdx[y] for y in post)
    sens = {name: {"did_effect_units": v["did"]["effect_scored_units"], "synthetic_effect_units": v["synthetic_control"]["effect_scored_units"],
                   "count_ratio_effect_units": counts[name]["effect_units"]} for name, v in variants.items()}
    all_eff = [x for s in sens.values() for x in s.values()]
    passed = g["label"] == EFFECT
    unattributed = {name: {"synthetic_control": {"counterfactual_units": v["synthetic_control"]["counterfactual_scored_units"],
                                                 "actual_minus_counterfactual": v["synthetic_control"]["effect_scored_units"]},
                           "did": {"counterfactual_units": v["did"]["counterfactual_scored_units"],
                                   "actual_minus_counterfactual": v["did"]["effect_scored_units"]},
                           "count_ratio": {"counterfactual_units": counts[name]["counterfactual_total"],
                                           "actual_minus_counterfactual": counts[name]["effect_units"]}}
                    for name, v in variants.items()}
    attribution = {"label": EFFECT if passed else "inconclusive",
                   "note": ("" if passed else "No model-vs-effect comparison is drawn: the effect estimate did not pass the D-084 gate. ")
                   + f"Separately (forecast arithmetic, no estimate involved): the no-reform baseline median alone ({model['baseline_2021_2025']['p50']}) "
                     f"exceeds the actual ({actual:g}), and the missing-middle increment median ({model['missing_middle_added']['p50']}) is about "
                     f"{model['missing_middle_added']['p50'] / max(actual, 1):.1f}× the actual.",
                   "point_values_not_attributed": unattributed}
    res = {"case": "portland_rip_2020", "outcome": "units in 2–4 unit buildings, Portland, BPS place files (2020 left out as the adoption/gap year)",
           "rows_used": "Portland 2000–2019 from the as-of build; 2021–2025 from score.json (D-099); West-region donor cities 2000–2025 through the D-102 loader (sealed places' sealed years dropped at parse time, never returned)",
           "donor_read": read, "donors": len(donors), "actual_2021_2025": actual,
           "result_label": g["label"], "gate": g,
           "variants": {k: _public(v) for k, v in variants.items()},
           "count_scale_did": counts | {"note": "Ratio of pooled counts (two-period Poisson DiD); robustness line only, not part of the gate."},
           "base_year_sensitivity": {"by_variant": sens, "effect_range_units": [min(all_eff), max(all_eff)],
                                     "note": "Main base 2017–19 includes the RIP drafts (Proposed Draft 2018-04-02, Recommended Draft 2019-08-02: anticipation); the anticipation-free variant uses 2015–17 and fits the synthetic control through 2017."},
           "synthetic_control_main_detail": sc,
           "synthetic_placebo_time": _time_placebo(fake, sc, 2015, "effect_units_2015_2019"),
           "excluded_donor_states": reformed_states,
           "fit_window": "synthetic control fitted on 2005–2019 (main) or 2005–2017 and evaluated on 2021–2025; 2020 is a gap year (adoption 2020-08-12, effective 2021-08-01); difference-in-differences base = mean of 2017–2019 (main) or 2015–2017",
           "model": model, "attribution": attribution}
    svg_event_study("Portland RIP: units in 2–4 unit buildings vs West-region cities (base 2017–19)", main["_did_raw"]["att_log_by_year"],
                    placebo_att, 2021, case_dir / "event_study.svg", base=base, gap_years=[2020], y_label="log(1 + units)",
                    caption=_caption(main, placebo_att, g, "log(1 + units)"),
                    footer=["log(1 + y) on small counts bends this scale; see count_scale_did in effect_estimation.json.",
                            f"Source: Census BPS place files; Portland 2000–2019 as-of build, 2021–2025 D-099 score rows, 2020 left out. n = 1 treated city, {len(donors)} West-region donor cities (OR, WA, CA, MT left out).",
                            f"Glassbox pipeline/effect_estimation.py, {_run_stamp()}."])
    return res


HOU_DONOR_MIN_MEAN = 200  # South-region cities averaging at least this many 1-unit permits a year before the reform


def houston_lot_size_2013() -> dict:
    """Houston 2013 lot-size extension (D-098, E-071): City of Houston units in 1-unit buildings, 1992–2011 from the
    as-of build, 2012–2013 (reform year; left out of fit and evaluation) not used, 2014–2018 only from the D-098 score
    record; donors: other South-region cities averaging ≥ HOU_DONOR_MIN_MEAN 1-unit permits a year over 1992–2011
    with full 1992–2018 records, every place listed as sealed left out (none of their sealed years is in 1992–2018)."""
    from pipeline.retrocast import may_load_outcomes
    if not may_load_outcomes("houston_lot_size_2013"):  # before any read or download: the South files 2014–2018 hold the outcome
        raise SystemExit("houston_lot_size_2013: outcomes are sealed until prereg.json is committed (run after scoring)")
    from adapters.national import census_bps_place as bp
    case_dir = CASE_OUT / "houston_lot_size_2013"
    score = json.loads((case_dir / "score.json").read_text())
    pre_years, post = list(range(1992, 2012)), list(range(2014, 2019))
    asof = pl.read_parquet(ROOT / "data/asof/houston_lot_size_2013/permits_place_annual.parquet").filter(pl.col("geoid") == "4835000")
    hou = {int(r["year"]): float(r["units_1"]) for r in asof.iter_rows(named=True) if r["year"] >= 1992}
    hou |= {int(y): float(v) for y, v in score["outcome_notes"]["by_year"].items()}  # D-098 rows only
    assert all(y in hou for y in pre_years + post)
    if any(s.get("state") and bp._region(s["state"])[1] == "so" and s["first_sealed_year"] <= 2018 for s in sealed_places()):
        raise SystemExit("a South-region state is sealed within 1992–2018: donors would need another region")
    listed = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text()).get("sealed_places", [])
    if any(x.get("geoid") and bp._region(x["geoid"][:2])[1] == "so" and x["first_sealed_year"] <= 2018 for x in listed):
        raise SystemExit("a South-region place is sealed within 1992–2018")
    sealed_geo = {x["geoid"] for x in listed if x.get("geoid")}
    raw, _ = _fetch("bps_place_effect_so", [(f"https://www2.census.gov/econ/bps/Place/South%20Region/so{y}a.txt", f"so{y}a.txt") for y in range(1992, 2019)])
    donors: dict[str, dict[int, float]] = {}
    hou_ids, sealed_ids = set(), set()
    for y in range(1992, 2019):
        for r in bp._rows(raw / f"so{y}a.txt"):
            k = r["state_fips"] + r["bps_id"]
            if r["state_fips"] + r["fips_place"] == "4835000":
                hou_ids.add(k)
            if r["state_fips"] + r["fips_place"] in sealed_geo:
                sealed_ids.add(k)
            donors.setdefault(k, {}).setdefault(y, 0.0)
            donors[k][y] += r["units_1"]
    yrs = pre_years + post
    donors = {k: v for k, v in donors.items() if k not in hou_ids | sealed_ids and all(y in v for y in yrs)
              and sum(v[y] for y in pre_years) / len(pre_years) >= HOU_DONOR_MIN_MEAN}
    hp = {y: hou[y] for y in yrs}
    # Variants: main (base 2009–11, synthetic control fitted 1997–2011) and anticipation-free (the urban-area expansion
    # was proposed publicly from 2009 and again in late 2011: base 2006–08, fitted 1997–2008, 2009–11 out of the fit).
    specs = {"main_base_2009_2011": ([2009, 2010, 2011], list(range(1997, 2012))),
             "anticipation_free_base_2006_2008": ([2006, 2007, 2008], list(range(1997, 2009)))}
    variants = {name: run_variant(sc_treated=hp, sc_donors=donors, sc_pre=sc_pre, sc_post=post, did_treated={"houston": hp},
                                  did_controls=donors, did_groups={k: [k] for k in donors}, did_years=yrs, did_pre=pre_years,
                                  base=b, scored=post, did_stat="mean_post_att")
                for name, (b, sc_pre) in specs.items()}
    g = gate(variants)
    main = variants["main_base_2009_2011"]
    base = specs["main_base_2009_2011"][0]
    sc = synth(hp, donors, list(range(1997, 2012)), post)
    fake = synth(hp, donors, list(range(1997, 2006)), list(range(2006, 2012)))
    placebo_att = {y: [] for y in yrs if y not in base}
    for k in sorted(donors):
        r = did({k: donors[k]}, {j: v for j, v in donors.items() if j != k}, yrs, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
    run = json.loads((ROOT / "outputs/retrocasts/houston_lot_size_2013/run_48.json").read_text())
    s1 = run["place"]["structure_1"]
    model = {"baseline_2014_2018": s1["baseline_five_year_total"], "min_lot_size_added": s1["min_lot_size_gross_homes_added"],
             "with_reform": s1["with_reform_five_year_total"]}
    actual = sum(hou[y] for y in post)
    sens = {name: {"did_effect_units": v["did"]["effect_scored_units"], "synthetic_effect_units": v["synthetic_control"]["effect_scored_units"]}
            for name, v in variants.items()}
    all_eff = [x for s_ in sens.values() for x in s_.values()]
    passed = g["label"] == EFFECT
    unattributed = {name: {"synthetic_control": {"counterfactual_units": v["synthetic_control"]["counterfactual_scored_units"],
                                                 "actual_minus_counterfactual": v["synthetic_control"]["effect_scored_units"]},
                           "did": {"counterfactual_units": v["did"]["counterfactual_scored_units"],
                                   "actual_minus_counterfactual": v["did"]["effect_scored_units"]}}
                    for name, v in variants.items()}
    attribution = {"label": EFFECT if passed else "inconclusive",
                   "note": "" if passed else ("No model-vs-effect comparison is drawn: the effect estimate did not pass the D-084 gate, so the "
                                              "scored miss cannot be split between the city baseline and the lot-size increment."),
                   "point_values_not_attributed": unattributed}
    res = {"case": "houston_lot_size_2013", "outcome": "units in 1-unit buildings, City of Houston, BPS place files",
           "rows_used": "Houston 1992–2011 from the as-of build; 2014–2018 from score.json (D-098); 2012–2013 not used (reform year and the year before it, outside both fits); South-region donor cities 1992–2018 (no sealed year in that span)",
           "donors": len(donors), "donor_rule": f"South-region cities with full 1992–2018 records averaging ≥ {HOU_DONOR_MIN_MEAN} 1-unit permits a year over 1992–2011; Houston and every listed sealed place left out",
           "actual_2014_2018": actual, "result_label": g["label"], "gate": g,
           "variants": {k: _public(v) for k, v in variants.items()},
           "base_year_sensitivity": {"by_variant": sens, "effect_range_units": [min(all_eff), max(all_eff)]},
           "synthetic_control_main_detail": sc, "synthetic_placebo_time": _time_placebo(fake, sc, 2006, "effect_units_2006_2011"),
           "fit_window": "synthetic control fitted on 1997–2011 (main) or 1997–2008, evaluated on 2014–2018; 2012–2013 gap years; DiD base = mean of 2009–2011 (main) or 2006–2008",
           "model": model, "attribution": attribution}
    svg_event_study("Houston 2013 lot-size extension: 1-unit permits vs South-region cities (base 2009–11)", main["_did_raw"]["att_log_by_year"],
                    placebo_att, 2014, case_dir / "event_study.svg", base=base, gap_years=[2012, 2013], y_label="log(1 + units)",
                    caption=_caption(main, placebo_att, g, "log(1 + units)"),
                    footer=[f"Source: Census BPS place files; Houston 1992–2011 as-of build, 2014–2018 D-098 score rows, 2012–2013 left out. n = 1 treated city, {len(donors)} South-region donor cities.",
                            f"Glassbox pipeline/effect_estimation.py, {_run_stamp()}."])
    return res


def austin_home_2023() -> dict:
    """Austin HOME Phase 1 (D-100): units in 2–4 unit buildings, Austin 2000–2022 from the as-of build, 2023 from the
    South-region donor read (a pre-reform year; Austin's own row, not sealed), 2024–2025 from the score record only;
    donors: South-region cities through the D-102 filter (sealed Raleigh's rows dropped at parse time, never returned),
    full 2000–2025 records, pre-period mean ≥ 10. Scored years 2024–2025 (directional)."""
    case_dir = CASE_OUT / "austin_home_2023"
    score = json.loads((case_dir / "score.json").read_text())
    pre_years, post = list(range(2000, 2024)), [2024, 2025]
    yrs = pre_years + post
    series, read = region_donor_series("austin_home_2023", ("South", "so"), range(2000, 2026), cache_key="bps_place_austin_home_2023")
    asof = pl.read_parquet(ROOT / "data/asof/austin_home_2023/permits_place_annual.parquet").filter(pl.col("geoid") == "4805000")
    aus = {int(r["year"]): float(r["units_2"] + r["units_34"]) for r in asof.iter_rows(named=True) if r["year"] >= 2000}
    aus |= {int(y): float(v) for y, v in score["outcome_notes"]["by_year"].items()}
    # Austin's BPS keys: every key whose rows carry FIPS place 05000 in Texas (2007 on); its 2023 row from the read.
    keys = {k for k, v in series.items() if k.startswith("48")} & set(_austin_keys(read))
    if not keys:
        raise SystemExit("austin_home_2023: Austin's BPS key not found in the donor read")
    aus[2023] = sum(series[k].get(2023, 0.0) for k in keys)
    assert all(y in aus for y in yrs)
    donors = {k: v for k, v in series.items() if k not in keys and all(y in v for y in yrs) and sum(v[y] for y in pre_years) / len(pre_years) >= 10}
    specs = {"main_base_2021_2023": ([2021, 2022, 2023], list(range(2005, 2024))),
             "anticipation_free_base_2020_2022": ([2020, 2021, 2022], list(range(2005, 2023)))}
    tr = {y: aus[y] for y in yrs}
    variants = {name: run_variant(sc_treated=tr, sc_donors=donors, sc_pre=sc_pre, sc_post=post, did_treated={"austin": aus},
                                  did_controls=donors, did_groups={k: [k] for k in donors}, did_years=yrs, did_pre=pre_years,
                                  base=b, scored=post, did_stat="mean_post_att")
                for name, (b, sc_pre) in specs.items()}
    g = gate(variants)
    main = variants["main_base_2021_2023"]
    base = specs["main_base_2021_2023"][0]
    placebo_att = {y: [] for y in yrs if y not in base}
    for k in sorted(donors):
        r = did({k: donors[k]}, {j: v for j, v in donors.items() if j != k}, yrs, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
    run = json.loads((ROOT / "outputs/retrocasts/austin_home_2023/run_48.json").read_text())
    sy = run["place"]["structure_2_4"]["score_years"]
    model = {"baseline_2024_2025": sy["baseline"], "missing_middle_added": sy["missing_middle_gross_units_added"],
             "with_reform": sy["with_reform_total"]}
    actual = sum(aus[y] for y in post)
    passed = g["label"] == EFFECT
    unattributed = {name: {"synthetic_control": {"counterfactual_units": v["synthetic_control"]["counterfactual_scored_units"],
                                                 "actual_minus_counterfactual": v["synthetic_control"]["effect_scored_units"]},
                           "did": {"counterfactual_units": v["did"]["counterfactual_scored_units"],
                                   "actual_minus_counterfactual": v["did"]["effect_scored_units"]}}
                    for name, v in variants.items()}
    all_eff = [x for v in unattributed.values() for e in v.values() for x in [e["actual_minus_counterfactual"]]]
    res = {"case": "austin_home_2023", "outcome": "units in 2–4 unit buildings, Austin city, BPS place files, 2024–2025 (directional)",
           "rows_used": "Austin 2000–2022 from the as-of build, 2023 from the South-region read (pre-reform year), 2024–2025 from score.json; "
                        "South-region donor cities 2000–2025 through the D-102 filter (sealed places' sealed-year rows dropped at parse time, counted only)",
           "sealed_row_read": read, "donors": len(donors), "actual_2024_2025": actual, "result_label": g["label"], "gate": g,
           "variants": {k: _public(v) for k, v in variants.items()},
           "base_year_sensitivity": {"effect_range_units": [min(all_eff), max(all_eff)],
                                     "note": "Main base 2021–23 includes 2023 (HOME drafted and debated; anticipation); the anticipation-free variant uses 2020–22 and fits the synthetic control through 2022."},
           "not_separated": "Phase 2 (applications from 2024-08-16) and the 2023-11 parking change act in the same years; no donor state exclusions were made (no statewide 2–4 unit reform in the South region in 2024–25 was identified; not verified city by city).",
           "model": model,
           "attribution": {"label": EFFECT if passed else "inconclusive",
                           "note": "" if passed else "No model-vs-effect comparison is drawn: the effect estimate did not pass the D-084 gate.",
                           "point_values_not_attributed": unattributed}}
    svg_event_study("Austin HOME: units in 2–4 unit buildings vs South-region cities (base 2021–23)", main["_did_raw"]["att_log_by_year"],
                    placebo_att, 2024, case_dir / "event_study.svg", base=base, y_label="log(1 + units)",
                    caption=_caption(main, placebo_att, g, "log(1 + units)"),
                    footer=[f"Source: Census BPS place files; Austin 2000–2022 as-of build, 2023 region read, 2024–2025 score rows. n = 1 treated city, {len(donors)} South-region donor cities (sealed rows dropped unread, D-102).",
                            f"Glassbox pipeline/effect_estimation.py, {_run_stamp()}."])
    return res


def _austin_keys(read: dict) -> list[str]:
    """Austin's BPS keys (state + BPS ID) from the D-102 read: rows of Texas with FIPS place 05000 (files 2007 on)."""
    from pipeline.retrocast import region_place_rows
    by_year, _ = region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="bps_place_austin_home_2023",
                                   purpose="effect estimation: Austin's BPS key")
    return sorted({r["state_fips"] + r["bps_id"] for r in by_year[2022] if r["state_fips"] == "48" and r["fips_place"].zfill(5) == "05000"})


def main() -> int:
    case = sys.argv[1]
    res = {"ca_adu_2017": ca_adu_2017, "mpls_2040_2019": mpls_2040_2019, "portland_rip_2020": portland_rip_2020, "houston_lot_size_2013": houston_lot_size_2013, "austin_home_2023": austin_home_2023}[case]()
    (CASE_OUT / case / "effect_estimation.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"case": case, "gate": res["gate"]["failed_conditions"], "label": res["result_label"],
                      "sensitivity": res["base_year_sensitivity"]}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
