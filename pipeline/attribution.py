"""Error attribution (docs/TUNING-PROGRAM.md §1): which stage of the model a miss comes from.

What:   For a set of held-out units (counties) with an observed outcome and the model's estimate written
        as a product of stages (eligible lots / exposure × share that pencils × uptake level × demand ×
        capacity × net units × (1 − substitution)), reports:
          1. stage response — regressing log(observed per unit of exposure) on each stage's log value
             within county type: the model assumes slope 1; a slope well below 1 means that stage spreads
             counties further apart than reality (e.g. σ too small), above 1 the reverse;
          2. what lines up with the misses — rank correlation of the log miss with each stage and with
             candidate explanations (county traits), the Stage A screening list;
          3. bias by county type and the worst-10 units with their stage values (drill-down receipts);
          4. where a stage has its own truth (eligible lots from parcel counts), the exact share of the
             miss that substituting the truth removes.
Why:    Fix the stage, not the headline (§3 Stage D): a miss is only fixable once we know which part is off.
Inputs: validation/sigma_calibration.json (California ADU hide-one-county, with stage values).
Output: validation/diagnostics/attribution_adu_ca.json and .md
Usage:  uv run python -m pipeline.attribution
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/diagnostics"


def ranks(x: list[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(order):  # average ranks for ties
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def pearson(x: list[float], y: list[float]) -> float:
    n = len(x)
    if n < 3:
        return math.nan
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else math.nan


def spearman(x: list[float], y: list[float]) -> float:
    return pearson(ranks(x), ranks(y))


def within_slope(xs: list[float], ys: list[float], groups: list[str]) -> tuple[float, float, int]:
    """OLS slope of y on x after removing group means (county type fixed effects), with its standard error."""
    gx, gy = {}, {}
    for x, y, g in zip(xs, ys, groups):
        gx.setdefault(g, []).append(x)
        gy.setdefault(g, []).append(y)
    dx = [x - sum(gx[g]) / len(gx[g]) for x, g in zip(xs, groups)]
    dy = [y - sum(gy[g]) / len(gy[g]) for y, g in zip(ys, groups)]
    sxx = sum(a * a for a in dx)
    if sxx == 0:
        return math.nan, math.nan, len(xs)
    b = sum(a * c for a, c in zip(dx, dy)) / sxx
    resid = [c - b * a for a, c in zip(dx, dy)]
    dof = len(xs) - len(gx) - 1
    se = math.sqrt(sum(r * r for r in resid) / dof / sxx) if dof > 0 else math.nan
    return b, se, len(xs)


def adu_ca() -> dict:
    s = json.loads((ROOT / "validation/sigma_calibration.json").read_text())
    units = [c for c in s["hide_one_county"]["counties"] if c.get("stages")]
    if not units:
        raise SystemExit("validation/sigma_calibration.json has no stage values — run `node cli/calibrate-sigma.ts`")
    miss = [c["log_error"] for c in units]
    cls = [c["class"] for c in units]
    st = [c["stages"] for c in units]
    years = [x["years"] for x in st]
    obs_rate = [math.log((c["actual"] + 0.5) / y / x["exposure_sf_detached"]) for c, x, y in zip(units, st, years)]
    log_p = [math.log(x["p_pencil"]) for x in st]
    log_exp = [math.log(x["exposure_sf_detached"]) for x in st]
    b, se, n = within_slope(log_p, obs_rate, cls)
    traits = {
        "share that pencils (log)": log_p,
        "single-family homes (log, county size)": log_exp,
        "median rent (log)": [math.log(x["rent"]) for x in st],
        "construction cost scaler (log)": [math.log(x["cost_scaler"]) for x in st],
    }
    screening = {k: round(spearman(v, miss), 3) for k, v in traits.items()}
    by_type = {}
    for k in sorted(set(cls)):
        m = [e for e, c in zip(miss, cls) if c == k]
        by_type[k] = {"n": len(m), "median_log_miss": round(median(m), 3), "factor": round(math.exp(median(m)), 2),
                      "reading": "model too high" if median(m) < 0 else "model too low"}
    worst = sorted(units, key=lambda c: abs(c["log_error"]), reverse=True)[:10]
    return {
        "case": "California ADU uptake, hide-one-county (34 tuning counties × 2022–2023), D-051/D-057",
        "estimate": "uptake level (per county type) × share that pencils (σ) × single-family detached homes, summed over years",
        "miss_definition": "log((actual + 0.5) / (estimated + 0.5)); negative = the model is too high",
        "stage_response": {
            "pencil_share": {"slope_within_type": round(b, 3), "se": round(se, 3), "n": n,
                             "model_assumes": 1.0,
                             "reading": ("observed ADUs per home rise less steeply with the share that pencils than the model assumes — "
                                         "the pencil stage spreads counties too far apart (σ too small for cross-county differences)")
                             if b < 1 - 2 * se else ("steeper than the model assumes — σ too large" if b > 1 + 2 * se
                                                     else "consistent with the model's slope (within two standard errors)")},
            "exposure": "single-family detached homes from ACS; no parcel truth for California counties, so not separately testable here",
            "uptake_level": "one level per county type; within-type misses are not attributable to it",
        },
        "screening_rank_correlation_with_miss": screening,
        "bias_by_type": by_type,
        "worst_10": [{"county": c["county"], "class": c["class"], "actual": c["actual"], "estimated": c["estimated"],
                      "log_miss": c["log_error"], **c["stages"]} for c in worst],
    }


def render(r: dict) -> str:
    sr = r["stage_response"]["pencil_share"]
    out = [f"# Error attribution — {r['case']}", "",
           f"Estimate = {r['estimate']}. Miss = {r['miss_definition']}.", "",
           "## Stage response (within county type)", "",
           f"Share that pencils: slope {sr['slope_within_type']} (SE {sr['se']}, n {sr['n']}); the model assumes 1. {sr['reading']}.", "",
           "## What lines up with the misses (rank correlation)", "", "| Trait | ρ with log miss |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in r["screening_rank_correlation_with_miss"].items()]
    out += ["", "## Bias by county type", "", "| Type | n | Median log miss | Factor | Reading |", "|---|---|---|---|---|"]
    out += [f"| {k} | {v['n']} | {v['median_log_miss']} | {v['factor']}× | {v['reading']} |" for k, v in r["bias_by_type"].items()]
    out += ["", "## Worst 10", "", "| County | Type | Actual | Estimated | Log miss | Single-family homes | Share that pencils | Uptake level |", "|---|---|---|---|---|---|---|---|"]
    out += [f"| {w['county']} | {w['class']} | {w['actual']} | {w['estimated']} | {w['log_miss']} | {w['exposure_sf_detached']:,} | {w['p_pencil']} | {w['uptake_level']} |" for w in r["worst_10"]]
    return "\n".join(out) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    r = adu_ca()
    (OUT / "attribution_adu_ca.json").write_text(json.dumps(r, indent=1) + "\n")
    md = render(r)
    (OUT / "attribution_adu_ca.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
