"""E-133 (D-167): one centring rule for ANY cycle signal entering the baseline's drift path (Paul, 2026-10-18).

Rule:   drift g = beta (x - xbar), xbar = the row-weighted mean of the signal x over the rows beta is fitted on (past
        relative to production; in a back-test fold, the fold's training rows: other states, start years whose
        outcome windows do not overlap the scored one). The same xbar centres the signal for the fit and for the
        drift applied to the scored rows (back-test) or to production. Rows without a signal are left out of the fit
        and of xbar and get no drift. Designed after the cycle-drift diagnosis
        (validation/experiments/cycle_drift_diagnosis.json), which found that every cycle candidate's drift had a
        non-zero mean over the back-test (a level shift of +0.03 to +0.04 a year) because each signal, centred on its
        own past 15 years, does not average zero over the scored start years.
Fit:    for every beta on the grid, the pooled absolute log error of the fit rows' candidate medians
        m x sum_h ym_h exp(g h) / sum_h ym_h (h = 1..5; the approximation every cycle fit has used, E-105/E-121/E-123);
        minimum, ties to smaller |beta|. Optional groups (e.g. Census regions): beta_group fitted on the group's fit
        rows with the same xbar, pooled toward the all-row beta: (n_g beta_g + n0 beta) / (n_g + n0) (D-136).
Inputs: production back-test rows (cli/baseline-backtest.ts --annual-rows: o, g, s, a, m, ym) and a signal x per row.
Used by: pipeline/e133_centred.py (price-to-cost and rental vacancy, each alone).
"""

from __future__ import annotations

import polars as pl


def frame(rows: list[dict], xfun, group=None) -> pl.DataFrame:
    """Rows with a signal: o, g, s, a, m, ym1..ym5, x (and grp). xfun(row) -> float | None."""
    recs = []
    for r in rows:
        x = xfun(r)
        if x is None:
            continue
        assert len(r["ym"]) <= 5, "annual medians beyond the five-year horizon"
        ym = list(r["ym"]) + [0.0] * (5 - len(r["ym"]))
        recs.append({"o": r["o"], "g": r["g"], "s": r["s"], "a": float(r["a"]), "m": float(r["m"]), **{f"y{h}": float(ym[h - 1]) for h in range(1, 6)},
                     "x": float(x), "grp": group(r) if group else "all"})
    return pl.DataFrame(recs)


def xbar(fit: pl.DataFrame) -> float:
    """The centring constant: the mean of x over the fit rows."""
    return float(fit["x"].mean())


def losses(fit: pl.DataFrame, grid: list[float], xb: float, by_group: bool = False) -> pl.DataFrame:
    """Sum of absolute log error and rows per beta (and group) at drift beta (x - xbar)."""
    b = pl.DataFrame({"beta": grid})
    d = fit.join(b, how="cross").with_columns(gg=pl.col("beta") * (pl.col("x") - xb))
    ys = sum(pl.col(f"y{h}") for h in range(1, 6))
    fac = pl.when(ys > 0).then(sum(pl.col(f"y{h}") * (pl.col("gg") * h).exp() for h in range(1, 6)) / ys).otherwise(1.0)
    d = d.with_columns(err=((pl.col("a") + 1) / (pl.col("m") * fac + 1)).log().abs())
    keys = ["grp", "beta"] if by_group else ["beta"]
    return d.group_by(keys).agg(pl.col("err").sum().alias("sum"), pl.len().alias("n"))


def best(tab: pl.DataFrame) -> tuple[float, int]:
    """Minimum mean error over beta; ties to smaller |beta| (then the smaller beta)."""
    if tab.height == 0:
        return 0.0, 0
    t = tab.with_columns(mae=(pl.col("sum") / pl.col("n")).round(12), ab=pl.col("beta").abs()).sort(["mae", "ab", "beta"])
    return float(t["beta"][0]), int(t["n"][0])


def fit(fit_rows: pl.DataFrame, grid: list[float], n0: float | None = None) -> dict:
    """xbar and beta on fit_rows; with n0, group betas pooled toward the all-row beta."""
    if fit_rows.height == 0:
        return {"xbar": 0.0, "beta": 0.0, "n": 0, "groups": {}}
    xb = xbar(fit_rows)
    beta, n = best(losses(fit_rows, grid, xb))
    out = {"xbar": round(xb, 6), "beta": beta, "n": n, "groups": {}}
    if n0 is not None:
        tg = losses(fit_rows, grid, xb, by_group=True)
        for grp in sorted(tg["grp"].unique().to_list()):
            bg, ng = best(tg.filter(pl.col("grp") == grp).drop("grp"))
            out["groups"][grp] = {"own": bg, "n": ng, "pooled": round((ng * bg + n0 * beta) / (ng + n0), 5)}
    return out


def drift(beta: float, x: float | None, xb: float) -> float:
    """The drift the path applies: beta (x - xbar); no signal, no drift."""
    return 0.0 if x is None else beta * (x - xb)
