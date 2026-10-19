"""G3 (E-159, D-212): origin-safe, partially pooled fit of the dispersion-only range model's parameters.

What:   For each scored start year o in 2010-2020, fits the parameters model/g3/dispersion.ts applies, using only
        champion back-test rows whose outcomes end by o (five-year totals and their years: o' + 5 <= o), and writes
        each county's parameters for start year o (outputs/g3c/params.json, read by cli/baseline-backtest.ts
        --g3-params). Registered method (validation/experiments.json E-159; docs/G3-DESIGN.md as amended there):
          drivers x (history up to o only; pipeline/g3_diagnosis.covariates): log(scale + 1), volatility, zero-year
                    share, 5+ share, 5+ lumpiness, imputed share (G0 E-155 output; missing = 0; lumpiness missing = fold
                    mean); standardised with the fold's means and SDs;
          log shape (scale >= 20): log sigma(+/-) = alpha(+/-)[type] + beta(+/-) . x + u(+/-)[state]; quantile
                    q_tau = M exp(sigma z(tau)), z the standard normal quantile; fitted side by side (upper quantiles
                    0.55..0.95 for sigma+, lower 0.05..0.45 for sigma-) by minimising the mean pinball loss on
                    log(units + 1) (the quantile form of the weighted interval score) plus ridge penalties
                    (beta: LAMBDA; type deviations from their mean: LAMBDA); coordinate descent, golden-section
                    steps; then state terms: per state, the 1-D minimiser shrunk by n / (n + K_STATE) (D-136);
          small-count shape (scale < 20): negative binomial with log r = a + b log(scale + 1), (a, b) on a fixed grid
                    minimising the mean pinball loss over the 18 non-median quantiles (r snapped to a log grid inside
                    the fit; the exact r is written);
          horizon tilt: theta per size bin (the four D-207 bins), theta_h = theta (h - 3), on a fixed grid minimising
                    the annual pinball loss (p10, p25, p50, p75, p90 of each year) under the comonotone approximation
                    (a year's quantile moves with the five-year total's at the same level, then the tilt); the scored
                    run applies the tilt to the real draws.
        A county whose champion median is below 0.5 gets no parameters (left unchanged). Masked states (WA, NC, MI, MT;
        D-157) are left out of the fit (they get pooled parameters, state term 0). Start years 2005-2009 get no
        parameters (no earlier five-year outcomes: G3 off there).
Inputs: outputs/g3c/rows_champ.json and outputs/g3c/short_champ.json (champion back-test, start years 2005-2020;
        command in pipeline/g3_score.py), the county permit table (through pipeline.sealed), outputs/g3c/bps_county_reporting.parquet.
Output: outputs/g3c/params.json (per origin, per county); validation/experiments/e159/fit.json (fitted coefficients per
        fold, no outcomes). Deterministic.
Usage:  uv run --frozen python -m pipeline.g3_fit
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import polars as pl

from pipeline import g3_diagnosis as dg
from pipeline.sealed import drop_sealed

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3c"
FITDEST = ROOT / "validation/experiments/e159/fit.json"
SCORED = list(range(2010, 2021))
H = 5
LAMBDA = 1e-3
K_STATE = 200
UP = [0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95]
DOWN = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45]
QK = lambda t: f"p{round(t * 100):02d}"
SIZE_EDGES = [20, 100, 1000]
TYPES = ["rural", "suburban", "urban"]
THETA_GRID = [round(-0.4 + 0.05 * i, 2) for i in range(21)]
NB_A = [round(-1.0 + 0.25 * i, 2) for i in range(17)]  # log r intercept -1 .. 3
NB_B = [-0.5, 0.0, 0.5]
R_GRID = [math.exp(-2.5 + 0.1 * i) for i in range(91)]  # r from about 0.08 to 545
DRIVERS = ["log_scale", "volatility", "zero_share", "share_5p", "lumpiness_5p", "imputed_share"]


def ninv(p: float) -> float:
    """Acklam's approximation (as model/src/normal.ts)."""
    a = [-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2, 1.38357751867269e2, -3.066479806614716e1, 2.506628277459239]
    b = [-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2, 6.680131188771972e1, -1.328068155288572e1]
    c = [-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783]
    d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996, 3.754408661907416]
    lo = 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - lo:
        return -ninv(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def pinball(tau: float, q: float, y: float) -> float:
    """Quantile score on log(units + 1), doubled as in the WIS's quantile form (Bracher et al. 2021, eq. 4)."""
    lq, ly = math.log1p(max(0.0, q)), math.log1p(max(0.0, y))
    return 2 * ((ly <= lq) - tau) * (lq - ly)


def size_bin(x: float) -> int:
    return 0 if x < 20 else 1 if x <= 100 else 2 if x <= 1000 else 3


# ------------------------------------------------------------------ negative binomial (as model/g3/dispersion.ts)

def nb_cdf(mu: float, r: float) -> list[float]:
    kmax = max(50, math.ceil(mu + 40 * math.sqrt(mu + mu * mu / r)))
    p = r / (r + mu)
    pmf = math.exp(r * math.log(p))
    out, F = [], 0.0
    for k in range(kmax + 1):
        if k:
            pmf *= ((k - 1 + r) / k) * (1 - p)
        F += pmf
        out.append(F)
    return out


def nb_q(u: float, cdf: list[float]) -> float:
    if u <= cdf[0]:
        return 0.0
    lo, hi = 1, len(cdf) - 1
    while lo < hi:
        m = (lo + hi) // 2
        if u <= cdf[m]:
            hi = m
        else:
            lo = m + 1
    pk = cdf[lo] - cdf[lo - 1]
    return lo - 0.5 + min(1.0, (u - cdf[lo - 1]) / pk)


_MED: dict[int, tuple[list[float], list[float]]] = {}


def mu_for_median(m: float, ri: int) -> float:
    """Inverse of the continuous NB median in mu, by a table per snapped r (used inside the fit only)."""
    if ri not in _MED:
        r = R_GRID[ri]
        mus = [0.05 * i for i in range(1, 1201)]  # 0.05 .. 60
        _MED[ri] = (mus, [nb_q(0.5, nb_cdf(mu, r)) for mu in mus])
    mus, meds = _MED[ri]
    if m <= meds[0]:
        return mus[0]
    if m >= meds[-1]:
        return mus[-1]
    lo, hi = 0, len(meds) - 1
    while hi - lo > 1:
        k = (lo + hi) // 2
        if meds[k] < m:
            lo = k
        else:
            hi = k
    f = (m - meds[lo]) / (meds[hi] - meds[lo]) if meds[hi] > meds[lo] else 0
    return mus[lo] + f * (mus[hi] - mus[lo])


def snap_r(r: float) -> int:
    return min(len(R_GRID) - 1, max(0, round((math.log(r) + 2.5) / 0.1)))


# ------------------------------------------------------------------ fitting

def golden(f, lo: float, hi: float, iters: int = 14) -> float:
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(iters):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return (a + b) / 2


def fit_side(rows: list[dict], taus: list[float]) -> dict:
    """log sigma = alpha[type] + beta . x; mean pinball over the side's quantiles + ridge. Rows carry x (standardised),
    t (type index), M (median), a (actual)."""
    zs = [ninv(t) for t in taus]
    n = len(rows)
    # precompute per row: log1p(actual), and per quantile its z
    pre = [(r["t"], r["x"], r["M"], math.log1p(r["a"])) for r in rows]

    def row_loss(s: float, M: float, la: float) -> float:
        sig = math.exp(s)
        tot = 0.0
        for tau, z in zip(taus, zs):
            lq = math.log1p(M * math.exp(sig * z))
            tot += 2 * ((la <= lq) - tau) * (lq - la)
        return tot

    alpha = [math.log(0.6)] * 3
    beta = [0.0] * len(DRIVERS)

    def loss(al, be) -> float:
        tot = 0.0
        for t, x, M, la in pre:
            tot += row_loss(al[t] + sum(b * xi for b, xi in zip(be, x)), M, la)
        ma = sum(al) / 3
        return tot / n + LAMBDA * sum(b * b for b in be) + LAMBDA * sum((a - ma) ** 2 for a in al)

    for _sweep in range(3):
        for k in range(3):
            def fa(v, k=k):
                al = alpha[:]
                al[k] = v
                return loss(al, beta)
            alpha[k] = golden(fa, alpha[k] - 1.5, alpha[k] + 1.5)
        for k in range(len(beta)):
            def fb(v, k=k):
                be = beta[:]
                be[k] = v
                return loss(alpha, be)
            beta[k] = golden(fb, beta[k] - 0.6, beta[k] + 0.6)
    # state terms, shrunk (D-136)
    by: dict[str, list[tuple]] = {}
    for r, p in zip(rows, pre):
        by.setdefault(r["s"], []).append(p)
    states = {}
    for s, ps in by.items():
        def fs(u, ps=ps):
            return sum(row_loss(alpha[t] + sum(b * xi for b, xi in zip(beta, x)) + u, M, la) for t, x, M, la in ps) / len(ps)
        u = golden(fs, -1.5, 1.5, 12)
        states[s] = round(u * len(ps) / (len(ps) + K_STATE), 5)
    return {"alpha": [round(a, 5) for a in alpha], "beta": dict(zip(DRIVERS, (round(b, 5) for b in beta))),
            "state": states, "rows": n, "mean_loss": round(loss(alpha, beta), 6)}


def fit_nb(rows: list[dict]) -> dict:
    taus = DOWN + UP
    best = None
    for a in NB_A:
        for b in NB_B:
            tot = 0.0
            for r in rows:
                ri = snap_r(math.exp(a + b * math.log1p(r["scale"])))
                cdf = nb_cdf(mu_for_median(r["M"], ri), R_GRID[ri])
                tot += sum(pinball(t, nb_q(t, cdf), r["a"]) for t in taus)
            tot /= max(1, len(rows))
            if best is None or tot < best[0]:
                best = (tot, a, b)
    return {"a": best[1], "b": best[2], "rows": len(rows), "mean_loss": round(best[0], 6)} if best else {"a": 0.0, "b": 0.0, "rows": 0}


def total_q(r: dict, prm: dict, tau: float) -> float:
    """Candidate five-year-total quantile at tau under the fitted shape (no clipping at the middle draws)."""
    if prm["shape"] == "nb":
        ri = snap_r(prm["size"])
        return nb_q(tau, nb_cdf(mu_for_median(r["M"], ri), R_GRID[ri]))
    z = ninv(tau)
    return r["M"] * math.exp((prm["sigmaUp"] if z >= 0 else prm["sigmaDown"]) * z)


def fit_theta(rows: list[dict], params: dict) -> list[dict]:
    taus = [0.1, 0.25, 0.5, 0.75, 0.9]
    out = []
    for b in range(4):
        sub = [r for r in rows if size_bin(r["scale"]) == b and r["key"] in params and r["ann"]]
        pre = []
        for r in sub:
            prm = params[r["key"]]
            ratio = [total_q(r, prm, t) / max(1e-9, r["q"][QK(t)]) if r["q"][QK(t)] > 0 else 1.0 for t in taus]
            pre.append((r, ratio))
        best = None
        for th in THETA_GRID:
            tot = 0.0
            for r, ratio in pre:
                for j, t in enumerate(taus):
                    z = ninv(t)
                    qs = [r["ann"][h][QK(t)] for h in range(H)]
                    S = sum(qs)
                    if S <= 0:
                        continue
                    den = sum(q / S * math.exp(th * (h - 2) * z) for h, q in enumerate(qs))
                    for h in range(H):
                        qc = qs[h] * ratio[j] * math.exp(th * (h - 2) * z) / den
                        tot += pinball(t, qc, r["ann_a"][h])
            tot /= max(1, len(pre))
            if best is None or tot < best[0]:
                best = (tot, th)
        out.append({"size_bin": b, "theta": best[1] if best else 0.0, "rows": len(pre)})
    return out


ROWS: list[dict] = []


def fit_fold(o: int) -> tuple[int, dict, dict]:
    """One scored start year: fit on rows whose outcomes end by o; parameters for the counties scored at o."""
    rows = ROWS
    train = [r for r in rows if r["o"] + 5 <= o and not r["masked"] and r["M"] >= 0.5]
    mean, sd = {}, {}
    for k in DRIVERS:
        v = [r["raw"][k] for r in train if r["raw"][k] is not None]
        mean[k] = sum(v) / len(v)
        sd[k] = math.sqrt(sum((x - mean[k]) ** 2 for x in v) / len(v)) or 1.0
    fill = {"imputed_share": 0.0}
    xs = {r["key"]: [((r["raw"][k] if r["raw"][k] is not None else fill.get(k, mean[k])) - mean[k]) / sd[k] for k in DRIVERS]
          for r in rows if r["o"] == o or r["o"] + 5 <= o}
    for r in rows:
        if r["key"] in xs:
            r["x"] = xs[r["key"]]
    big = [r for r in train if r["scale"] >= 20]
    small = [r for r in train if r["scale"] < 20]
    up, down = fit_side(big, UP), fit_side(big, DOWN)
    nb = fit_nb(small)
    params = {}
    for r in rows:
        if r["key"] not in xs or r["M"] < 0.5:
            continue
        if r["scale"] < 20:
            params[r["key"]] = {"shape": "nb", "size": math.exp(nb["a"] + nb["b"] * math.log1p(r["scale"]))}
        else:
            def lin(side, r=r):
                return side["alpha"][r["t"]] + sum(side["beta"][k] * x for k, x in zip(DRIVERS, r["x"])) + (0.0 if r["masked"] else side["state"].get(r["s"], 0.0))
            params[r["key"]] = {"shape": "log", "sigmaUp": math.exp(lin(up)), "sigmaDown": math.exp(lin(down))}
    th = fit_theta(train, params)
    out = {}
    for r in rows:
        if r["o"] != o or r["key"] not in params:
            continue
        p = dict(params[r["key"]])
        t = th[size_bin(r["scale"])]["theta"]
        p["theta"] = [round(t * (h - 2), 6) for h in range(H)]
        out[r["g"]] = p
    fit = {"training_start_years": sorted({r["o"] for r in train}), "training_rows_log": len(big), "training_rows_nb": len(small),
           "driver_means": {k: round(v, 5) for k, v in mean.items()}, "driver_sds": {k: round(v, 5) for k, v in sd.items()},
           "sigma_up": {k: v for k, v in up.items() if k != "state"}, "sigma_down": {k: v for k, v in down.items() if k != "state"},
           "state_terms_up_n": len(up["state"]), "state_terms_down_n": len(down["state"]),
           "nb": nb, "theta_by_size_bin": th, "counties_parameterised": len(out)}
    print(o, fit["training_start_years"], "log", up["alpha"], down["alpha"], "nb", nb.get("a"), nb.get("b"), "theta", [x["theta"] for x in th], len(out), flush=True)
    return o, out, fit


def main() -> int:
    drop = dg.masked()
    champ = json.loads((OUT / "rows_champ.json").read_text())
    short = json.loads((OUT / "short_champ.json").read_text())
    if champ["settings"].get("origins") != list(range(2005, 2021)) or not (champ["settings"].get("sealed_excluded") or {}).get("county_years_dropped"):
        raise SystemExit("rows_champ.json: not the champion command's output (start years 2005-2020, sealed county-years dropped)")
    rep_path = OUT / "bps_county_reporting.parquet"
    rep = {}
    if rep_path.exists():
        df = drop_sealed(pl.read_parquet(rep_path))
        rep = {(g, int(y)): float(s) for g, y, s in df.select(["geoid", "year", "imputed_share"]).iter_rows() if s is not None}
    hist = dg.history()
    ann: dict[tuple, dict] = {}
    for r in short["county_rows"]:
        ann.setdefault((r["g"], r["o"]), {})[r["h"]] = r
    rows = []
    for r in champ["rows"]:
        cv = dg.covariates(hist, r["g"], r["o"], rep)
        a5 = ann.get((r["g"], r["o"]), {})
        full = len(a5) == H
        rows.append({"key": (r["g"], r["o"]), "g": r["g"], "o": r["o"], "s": r["s"], "t": TYPES.index(r["t"]), "a": r["a"], "M": r["q"]["p50"],
                     "q": r["q"], "scale": r["avg5"], "masked": r["s"] in drop,
                     "raw": {"log_scale": math.log1p(r["avg5"]), **{k: cv[k] for k in DRIVERS if k != "log_scale"}},
                     "ann": [a5[h] for h in range(1, H + 1)] if full else None, "ann_a": [a5[h]["a"] for h in range(1, H + 1)] if full else None})
    global ROWS
    ROWS = rows
    import concurrent.futures as cf
    import multiprocessing as mp
    with cf.ProcessPoolExecutor(max_workers=min(len(SCORED), 8), mp_context=mp.get_context("fork")) as ex:
        res = list(ex.map(fit_fold, SCORED))
    params_out = {str(o): out for o, out, _ in res}
    fits = {str(o): f for o, _, f in res}
    (OUT / "params.json").write_text(json.dumps({"by_origin": params_out}) + "\n")
    FITDEST.parent.mkdir(parents=True, exist_ok=True)
    FITDEST.write_text(json.dumps({"experiment": "E-159", "decision": "D-212",
                                   "description": "G3 origin-safe fit per scored start year (pipeline/g3_fit.py): coefficients only, no outcomes; state terms counted, not listed (masked states left out of the fit).",
                                   "inputs_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_champ.json", "short_champ.json", "bps_county_reporting.parquet") if (OUT / f).exists()},
                                   "params_sha256": hashlib.sha256((OUT / "params.json").read_bytes()).hexdigest(),
                                   "settings": {"lambda": LAMBDA, "k_state": K_STATE, "theta_grid": [THETA_GRID[0], THETA_GRID[-1], 0.05], "nb_a_grid": [NB_A[0], NB_A[-1], 0.25], "nb_b_grid": NB_B},
                                   "folds": fits}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
