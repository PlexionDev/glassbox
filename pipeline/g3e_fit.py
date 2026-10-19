"""G3 small-county retry holding every year's median (E-165, D-221): origin-safe fit of the annual negative binomial
sizes, for counties with fewer than 20 homes permitted in the five years before the start year ONLY.

What:   For each scored start year o in 2010-2020, fits log r_h = a + b log(scale + 1) + c (h - 3) on champion back-test
        rows whose outcomes end by o (o' + 5 <= o), small counties only (scale < 20 and champion five-year median >= 0.5),
        masked states (D-157) left out, and writes each small county's five annual sizes for start year o
        (outputs/g3e/params.json; shape "nb_annual", applied by model/g3/dispersion.ts applyAnnualDispersion through
        cli/baseline-backtest.ts --g3-params). Widths only: every year's median and the five-year median are held bit
        for bit; c is the horizon rate of the width (no tilt of the median). Every other county gets no parameters.
        Bust handling (centred residuals): each training start year's own median annual error among the small training
        rows (per forecast year) is removed from that start year's annual actuals before fitting.
        Criterion: mean pinball loss on log(units + 1) over the 18 non-median quantiles p05-p95 of each year (the WIS's
        quantile form), with the year's quantiles from the negative binomial whose median is the champion's year median.
        Grids (fixed): a -3 to 3 by 0.25; b -1 to 1 by 0.5; c -0.5 to 0.5 by 0.1. Inside the fit only, sizes are snapped
        to a log grid (steps of 10%) and year medians to a log grid (steps of 4%); the run uses the exact values. Years whose median is below 0.5
        are left as is in the run and out of the fit.
        The year medians the fit centres on are the champion's (held exactly); they come from draws after
        leave-one-origin-out range calibration, so a second-order trace of later outcomes remains (as E-164's erratum).
Inputs: outputs/g3e/rows_champ.json, outputs/g3e/short_champ.json (champion back-test; command in pipeline/g3e_score.py).
Output: outputs/g3e/params.json; validation/experiments/e165/fit.json (coefficients per fold). Deterministic.
Usage:  uv run --frozen python -m pipeline.g3e_fit
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median

from pipeline import g3_diagnosis as dg
from pipeline.g3_fit import R_GRID, mu_for_median, nb_cdf, nb_q, pinball, snap_r

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3e"
FITDEST = ROOT / "validation/experiments/e165/fit.json"
SCORED = list(range(2010, 2021))
H = 5
SMALL = 20
A_GRID = [round(-3 + 0.25 * i, 2) for i in range(25)]
B_GRID = [-1.0, -0.5, 0.0, 0.5, 1.0]
C_GRID = [round(-0.5 + 0.1 * i, 1) for i in range(11)]
TAUS18 = [round(0.05 * i, 2) for i in range(1, 20) if i != 10]


M_GRID = [0.5 * math.exp(0.04 * i) for i in range(121)]  # 0.5 to about 61, steps of 4%
_QT: dict[tuple[int, int], list[float]] = {}


def snap_m(m: float) -> int:
    return min(len(M_GRID) - 1, max(0, round(math.log(m / 0.5) / 0.04)))


def qtab(ri: int, mi: int) -> list[float]:
    """The 18 non-median quantiles of the negative binomial with size R_GRID[ri] and median M_GRID[mi]."""
    if (ri, mi) not in _QT:
        cdf = nb_cdf(mu_for_median(M_GRID[mi], ri), R_GRID[ri])
        _QT[(ri, mi)] = [nb_q(t, cdf) for t in TAUS18]
    return _QT[(ri, mi)]


def size(a: float, b: float, c: float, scale: float, h: int) -> float:
    """h = 0..4 (forecast years 1-5): log r = a + b log(scale + 1) + c (year - 3)."""
    return math.exp(a + b * math.log1p(scale) + c * (h - 2))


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
        rows.append({"g": r["g"], "o": r["o"], "s": r["s"], "scale": r["avg5"], "masked": r["s"] in drop,
                     "ann_a": [a5[h]["a"] for h in range(1, H + 1)] if full else None,
                     "ann_m": [a5[h]["p50"] for h in range(1, H + 1)] if full else None})
    params, folds = {}, {}
    for o in SCORED:
        train = [dict(r) for r in rows if r["o"] + 5 <= o and not r["masked"] and r["ann_a"] is not None]
        by: dict[int, list[dict]] = {}
        for r in train:
            by.setdefault(r["o"], []).append(r)
        for rs in by.values():  # centred residuals per training start year and forecast year
            ch = [median(math.log((r["ann_a"][h] + 1) / (r["ann_m"][h] + 1)) for r in rs) for h in range(H)]
            for r in rs:
                r["ann_c"] = [max(0.0, (r["ann_a"][h] + 1) * math.exp(-ch[h]) - 1) for h in range(H)]
        cells = [(r["scale"], h, r["ann_m"][h], r["ann_c"][h]) for r in train for h in range(H) if r["ann_m"][h] >= 0.5]
        # per cell, the loss at every snapped size (the year median snapped to a log grid inside the fit only)
        lossv = []
        for sc, h, m, y in cells:
            mi = snap_m(m)
            lossv.append([sum(pinball(t, q, y) for t, q in zip(TAUS18, qtab(ri, mi))) for ri in range(len(R_GRID))])
        best = None
        for a in A_GRID:
            for b in B_GRID:
                for c in C_GRID:
                    tot = sum(lv[snap_r(size(a, b, c, sc, h))] for lv, (sc, h, _m, _y) in zip(lossv, cells)) / max(1, len(cells))
                    if best is None or tot < best[0]:
                        best = (tot, a, b, c)
        loss, a, b, c = best
        out = {r["g"]: {"shape": "nb_annual", "sizes": [size(a, b, c, r["scale"], h) for h in range(H)]} for r in rows if r["o"] == o}
        params[str(o)] = out
        folds[str(o)] = {"training_start_years": sorted(by), "training_rows": len(train), "training_year_cells": len(cells), "a": a, "b": b, "c": c,
                         "on_grid_edge": {"a": a in (A_GRID[0], A_GRID[-1]), "b": b in (B_GRID[0], B_GRID[-1]), "c": c in (C_GRID[0], C_GRID[-1])},
                         "mean_loss": round(loss, 6), "counties_parameterised": len(out)}
        print(o, folds[str(o)], flush=True)
    (OUT / "params.json").write_text(json.dumps({"by_origin": params}) + "\n")
    FITDEST.parent.mkdir(parents=True, exist_ok=True)
    FITDEST.write_text(json.dumps({"experiment": "E-165", "decision": "D-221",
                                   "description": "G3 small-county retry holding every year's median: origin-safe fit per scored start year (centred residuals; small counties only); coefficients only.",
                                   "inputs_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_champ.json", "short_champ.json")},
                                   "params_sha256": hashlib.sha256((OUT / "params.json").read_bytes()).hexdigest(),
                                   "grids": {"a": [A_GRID[0], A_GRID[-1], 0.25], "b": B_GRID, "c": [C_GRID[0], C_GRID[-1], 0.1]},
                                   "folds": folds}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
