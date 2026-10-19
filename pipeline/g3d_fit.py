"""G3 small-county retry (E-160, D-214): origin-safe fit of the small-count range shape, for counties with fewer than
20 homes permitted in the five years before the start year ONLY.

What:   For each scored start year o in 2010-2020, fits the negative binomial size r and the horizon rate theta on
        champion back-test rows whose outcomes end by o (o' + 5 <= o), small counties only (scale < 20, champion median
        >= 0.5), masked states (D-157) left out, and writes parameters for the small counties scored at o
        (outputs/g3d/params.json, read by cli/baseline-backtest.ts --g3-params). Every other county gets no parameters,
        so its draws, and its ranges, stay the champion's exactly.
        Bust handling (centred residuals): before fitting, each training start year's own median error among the small
        training rows (five-year: log((a + 1) / (M + 1)); annual: per forecast year) is removed from that start year's
        actuals, so an off-centre year (the 2005-2009 bust) widens nothing by itself; the width is fitted on the centred
        spread around the held median.
        Size: log r = a + b log(scale + 1), (a, b) on a fixed grid (a -3 to 3 by 0.25; b -1, -0.5, 0, 0.5, 1), minimising
        the mean pinball loss on log(units + 1) over the 18 non-median quantiles p05-p95 of the five-year total.
        Horizon rate: theta_h = theta (h - 3), theta on a fixed grid (-0.6 to 0.6 by 0.05), minimising the annual
        pinball loss (p10, p25, p50, p75, p90 of each year) where a year's quantile at tau is the fitted five-year
        quantile at tau times the champion's median-year share of that year, tilted. Only the champion's annual MEDIANS
        enter (not its leave-one-origin-out widths), and only rows whose outcomes end by o: origin-safe (the E-159 leak
        is closed).
Inputs: outputs/g3d/rows_champ.json, outputs/g3d/short_champ.json (champion back-test, command in pipeline/g3d_score.py).
Output: outputs/g3d/params.json; validation/experiments/e160/fit.json (coefficients per fold). Deterministic.
Usage:  uv run --frozen python -m pipeline.g3d_fit
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median

from pipeline import g3_diagnosis as dg
from pipeline.g3_fit import R_GRID, mu_for_median, nb_cdf, nb_q, ninv, pinball, snap_r

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3d"
FITDEST = ROOT / "validation/experiments/e160/fit.json"
SCORED = list(range(2010, 2021))
H = 5
SMALL = 20
A_GRID = [round(-3 + 0.25 * i, 2) for i in range(25)]
B_GRID = [-1.0, -0.5, 0.0, 0.5, 1.0]
THETA_GRID = [round(-0.6 + 0.05 * i, 2) for i in range(25)]
TAUS18 = [round(0.05 * i, 2) for i in range(1, 20) if i != 10]
TAUS5 = [0.1, 0.25, 0.5, 0.75, 0.9]


def centred(train: list[dict]) -> None:
    """Remove each training start year's median error (five-year and per forecast year) from its actuals."""
    by: dict[int, list[dict]] = {}
    for r in train:
        by.setdefault(r["o"], []).append(r)
    for _o, rs in by.items():
        c = median(math.log((r["a"] + 1) / (r["M"] + 1)) for r in rs)
        ch = [median(math.log((r["ann_a"][h] + 1) / (r["ann_m"][h] + 1)) for r in rs) for h in range(H)]
        for r in rs:
            r["a_c"] = max(0.0, (r["a"] + 1) * math.exp(-c) - 1)
            r["ann_c"] = [max(0.0, (r["ann_a"][h] + 1) * math.exp(-ch[h]) - 1) for h in range(H)]


def fit_size(train: list[dict]) -> tuple[float, float, float]:
    best = None
    cache: dict[tuple[int, float], list[float]] = {}
    for a in A_GRID:
        for b in B_GRID:
            tot = 0.0
            for r in train:
                ri = snap_r(math.exp(a + b * math.log1p(r["scale"])))
                key = (ri, r["M"])
                if key not in cache:
                    cdf = nb_cdf(mu_for_median(r["M"], ri), R_GRID[ri])
                    cache[key] = [nb_q(t, cdf) for t in TAUS18]
                tot += sum(pinball(t, q, r["a_c"]) for t, q in zip(TAUS18, cache[key]))
            tot /= len(train)
            if best is None or tot < best[0]:
                best = (tot, a, b)
    return best


def fit_theta(train: list[dict], a: float, b: float) -> tuple[float, float]:
    pre = []
    for r in train:
        ri = snap_r(math.exp(a + b * math.log1p(r["scale"])))
        cdf = nb_cdf(mu_for_median(r["M"], ri), R_GRID[ri])
        S = sum(r["ann_m"])
        if S <= 0:
            continue
        pre.append(([nb_q(t, cdf) for t in TAUS5], [m / S for m in r["ann_m"]], r["ann_c"]))
    best = None
    for th in THETA_GRID:
        tot = 0.0
        for qs, sh, ac in pre:
            for j, t in enumerate(TAUS5):
                z = ninv(t)
                w = [s * math.exp(th * (h - 2) * z) for h, s in enumerate(sh)]
                W = sum(w)
                for h in range(H):
                    tot += pinball(t, qs[j] * w[h] / W, ac[h])
        tot /= max(1, len(pre))
        if best is None or tot < best[0]:
            best = (tot, th)
    return best


def main() -> int:
    drop = dg.masked()
    champ = json.loads((OUT / "rows_champ.json").read_text())
    short = json.loads((OUT / "short_champ.json").read_text())
    if champ["settings"].get("origins") != list(range(2005, 2021)) or not (champ["settings"].get("sealed_excluded") or {}).get("county_years_dropped"):
        raise SystemExit("rows_champ.json: not the champion command's output")
    ann: dict[tuple, dict] = {}
    for r in short["county_rows"]:
        ann.setdefault((r["g"], r["o"]), {})[r["h"]] = r
    rows = []
    for r in champ["rows"]:
        if r["avg5"] >= SMALL or r["q"]["p50"] < 0.5:
            continue
        a5 = ann.get((r["g"], r["o"]), {})
        full = len(a5) == H
        rows.append({"g": r["g"], "o": r["o"], "s": r["s"], "a": r["a"], "M": r["q"]["p50"], "scale": r["avg5"], "masked": r["s"] in drop,
                     "ann_a": [a5[h]["a"] for h in range(1, H + 1)] if full else None,
                     "ann_m": [a5[h]["p50"] for h in range(1, H + 1)] if full else None})
    params, folds = {}, {}
    for o in SCORED:
        train = [dict(r) for r in rows if r["o"] + 5 <= o and not r["masked"] and r["ann_a"] is not None]
        centred(train)
        loss, a, b = fit_size(train)
        tl, th = fit_theta(train, a, b)
        out = {}
        for r in rows:
            if r["o"] == o:
                out[r["g"]] = {"shape": "nb", "size": math.exp(a + b * math.log1p(r["scale"])), "theta": [round(th * (h - 2), 6) for h in range(H)]}
        params[str(o)] = out
        folds[str(o)] = {"training_start_years": sorted({r["o"] for r in train}), "training_rows": len(train), "a": a, "b": b,
                         "a_on_grid_edge": a in (A_GRID[0], A_GRID[-1]), "theta": th, "theta_on_grid_edge": th in (THETA_GRID[0], THETA_GRID[-1]),
                         "mean_loss_size": round(loss, 6), "mean_loss_theta": round(tl, 6), "counties_parameterised": len(out)}
        print(o, folds[str(o)], flush=True)
    (OUT / "params.json").write_text(json.dumps({"by_origin": params}) + "\n")
    FITDEST.parent.mkdir(parents=True, exist_ok=True)
    FITDEST.write_text(json.dumps({"experiment": "E-160", "decision": "D-214",
                                   "description": "G3 small-county retry: origin-safe fit per scored start year (centred residuals; small counties only); coefficients only.",
                                   "inputs_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_champ.json", "short_champ.json")},
                                   "params_sha256": hashlib.sha256((OUT / "params.json").read_bytes()).hexdigest(),
                                   "grids": {"a": [A_GRID[0], A_GRID[-1], 0.25], "b": B_GRID, "theta": [THETA_GRID[0], THETA_GRID[-1], 0.05]},
                                   "folds": folds}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
