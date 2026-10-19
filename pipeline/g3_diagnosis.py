"""G3 (D-212) diagnosis: how the production baseline's range width and miss rates depend on permit scale, recent
volatility, zero-year frequency, 5+ unit share and lumpiness, reporting quality, horizon, county type and cycle phase.
Training rows only; describes, changes nothing.

What:   Production back-test rows (cli/baseline-backtest.ts, production settings, leave-one-origin-out widths, sealed
        county-years dropped at load) for TRAINING start years 2005-2014 only (outcome years 2006-2019; no outcome after
        2019 is read). Per county x start year (five-year totals) and per county x start year x horizon year (annual
        values): log error e = log((actual + 1) / (median + 1)) (+ = model too low), production log width
        w80 = log((p90 + 1) / (p10 + 1)) and w50 = log((p75 + 1) / (p25 + 1)), and misses of the 80% and 50% ranges.
        Per bin of each covariate: rows, states, coverage of the 80% and 50% ranges, median production log width, the
        errors' own spread (q90 - q10 and q75 - q25 of e, the width a range centred on the median would need), their ratio
        to production's width, and the share of zero outcomes. Plus a least-squares fit of log(|e| + 0.05) on the
        covariates (direction and size only) and the between-state share of its variance (for partial pooling).
        Covariates, all known at the start year (from history up to the start year only):
          scale        permits in the five years before the start year (D-207 bins: under 20, 20-100, over 100-1,000, over 1,000)
          volatility   SD of yearly changes in log(units + 1) over the 15-year fit window
          zero years   share of years with no permits in the fit window
          5+ share     5+ unit permits / all permits in the five years before the start year; lumpiness = SD of
                       log(5+ units + 1) over the fit window
          reporting    G0's Census imputed share of units (E-155, D-206; "Estimates With Imputation" vs "Reported
                       Only"), mean over start year - 2 .. start year; from G0's unmerged output (SHA-256 recorded)
          phase        bust (start years 2005-2009), expansion (2010-2014 in the training window)
        Washington, North Carolina, Michigan and Montana are left out before anything is computed (D-157).
Why:    Paul (2026-10-19), G3: condition range width on these drivers with partial pooling; the D-207 breakdowns are the
        targets. The diagnosis is committed before the design (docs/G3-DESIGN.md).
Inputs: outputs/g3/rows_train.json and outputs/g3/short_train.json (the command in COMMAND), the county permit table
        and the 1990s early permits (read through pipeline.sealed, sealed rows dropped), outputs/g3/bps_county_reporting.parquet
        (G0's E-155 output, copied; optional: absent = reporting left as a placeholder).
Output: validation/experiments/g3/diagnosis.json (aggregates only). Deterministic.
Usage:  uv run --frozen python -m pipeline.g3_diagnosis
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median

import polars as pl

from pipeline.sealed import drop_sealed, read_county_permits

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3"
DEST = ROOT / "validation/experiments/g3/diagnosis.json"
TRAIN = list(range(2005, 2015))
LAST_OUTCOME = 2019
FIT = 15
COMMAND = ("node cli/baseline-backtest.ts --origins 2005,2006,2007,2008,2009,2010,2011,2012,2013,2014 --early-permits "
           "data/asof/ca_adu_2017/permits_county_annual.parquet --calibrate-from validation/baseline_backtest.json --loo "
           "--rows yes --row-decimals 6 --row-quantiles --short-rows outputs/g3/short_train.json --short-years 5 --out outputs/g3/rows_train.json")
REPORTING = OUT / "bps_county_reporting.parquet"
SIZE = [("under 20", 0, 20), ("20 to 100", 20, 100.0001), ("over 100 to 1,000", 100.0001, 1000.0001), ("over 1,000", 1000.0001, math.inf)]


def masked() -> set[str]:
    return {s["fips"] for s in json.loads((ROOT / "validation/no_inspection.json").read_text())["states"]}


def history() -> dict[str, dict[int, tuple[float, float]]]:
    """geoid -> year -> (all units, 5+ units), sealed county-years dropped (2000+ table, then 1990s early permits)."""
    cols = ["geoid", "year", "units_total", "units_5p"]
    main = read_county_permits(columns=cols)
    early = read_county_permits(ROOT / "data/asof/ca_adu_2017/permits_county_annual.parquet")
    early = early.select([c for c in cols if c in early.columns])
    if "units_5p" not in early.columns:
        early = early.with_columns(pl.lit(None, dtype=pl.Float64).alias("units_5p"))
    early = early.filter(pl.col("year") < 2000)
    h: dict[str, dict[int, tuple[float, float]]] = {}
    for df in (early, main):
        for g, y, u, u5 in df.select(cols).iter_rows():
            h.setdefault(g, {})[int(y)] = (float(u or 0), None if u5 is None else float(u5))
    return h


def covariates(hist: dict, g: str, o: int, rep: dict) -> dict:
    yrs = hist.get(g, {})
    win = [yrs.get(y) for y in range(o - FIT + 1, o + 1)]
    u = [x[0] for x in win if x is not None]
    lu = [math.log1p(x) for x in u]
    ch = [b - a for a, b in zip(lu, lu[1:])]
    last5 = [yrs.get(y) for y in range(o - 4, o + 1)]
    tot5 = sum(x[0] for x in last5 if x)
    p5 = [x[1] for x in last5 if x and x[1] is not None]
    w5 = [x[1] for x in win if x is not None and x[1] is not None]
    sd = lambda v: math.sqrt(sum((x - sum(v) / len(v)) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else None
    r = [rep[(g, y)] for y in range(o - 2, o + 1) if (g, y) in rep]
    return {"volatility": sd(ch), "zero_share": (sum(x == 0 for x in u) / len(u)) if u else None,
            "share_5p": (sum(p5) / tot5) if tot5 > 0 and len(p5) == 5 else (0.0 if tot5 == 0 else None),
            "lumpiness_5p": sd([math.log1p(x) for x in w5]) if len(w5) >= 10 else None,
            "imputed_share": (sum(r) / len(r)) if r else None}


def _q(xs: list[float], p: float) -> float:
    s = sorted(xs)
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {"n_obs": 0}
    e = [r["e"] for r in rows]
    w80 = median(r["w80"] for r in rows)
    w50 = median(r["w50"] for r in rows)
    need80, need50 = _q(e, 0.9) - _q(e, 0.1), _q(e, 0.75) - _q(e, 0.25)
    rd = lambda x: round(x, 3)
    return {"n_obs": len(rows), "n_states": len({r["s"] for r in rows}),
            "coverage_80": rd(sum(r["in80"] for r in rows) / len(rows)), "coverage_50": rd(sum(r["in50"] for r in rows) / len(rows)),
            "median_error": rd(median(e)), "production_log_width_80": rd(w80), "production_log_width_50": rd(w50),
            "error_spread_80": rd(need80), "error_spread_50": rd(need50),
            "spread_over_width_80": rd(need80 / w80) if w80 > 0 else None, "spread_over_width_50": rd(need50 / w50) if w50 > 0 else None,
            "share_actual_zero": rd(sum(r["a"] == 0 for r in rows) / len(rows)), "share_p10_zero": rd(sum(r["p10"] <= 0 for r in rows) / len(rows))}


def bins(rows: list[dict], key: str, edges: list[tuple[str, float, float]]) -> list[dict]:
    out = [{"bin": lab, **summarise([r for r in rows if r[key] is not None and lo <= r[key] < hi])} for lab, lo, hi in edges]
    miss = [r for r in rows if r[key] is None]
    if miss:
        out.append({"bin": "not available", **summarise(miss)})
    return out


def ols(rows: list[dict], names: list[str]) -> dict:
    """Least squares of y = log(|e| + 0.05) on standardised covariates (rows with every covariate); normal equations."""
    use = [r for r in rows if all(r[n] is not None for n in names)]
    X = [[1.0] + [r[n] for n in names] for r in use]
    y = [math.log(abs(r["e"]) + 0.05) for r in use]
    k = len(names) + 1
    mu = [sum(x[j] for x in X) / len(X) for j in range(k)]
    sdv = [1.0] + [math.sqrt(sum((x[j] - mu[j]) ** 2 for x in X) / len(X)) or 1.0 for j in range(1, k)]
    Z = [[1.0] + [(x[j] - mu[j]) / sdv[j] for j in range(1, k)] for x in X]
    A = [[sum(z[i] * z[j] for z in Z) for j in range(k)] for i in range(k)]
    b = [sum(z[i] * yy for z, yy in zip(Z, y)) for i in range(k)]
    for i in range(k):  # Gauss-Jordan
        p = max(range(i, k), key=lambda r: abs(A[r][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for r in range(k):
            if r != i and A[i][i]:
                f = A[r][i] / A[i][i]
                A[r] = [a - f * c for a, c in zip(A[r], A[i])]
                b[r] -= f * b[i]
    beta = [b[i] / A[i][i] for i in range(k)]
    res = [yy - sum(bb * zz for bb, zz in zip(beta, z)) for z, yy in zip(Z, y)]
    by: dict[str, list[float]] = {}
    for r, e in zip(use, res):
        by.setdefault(r["s"], []).append(e)
    means = [sum(v) / len(v) for v in by.values()]
    gm = sum(res) / len(res)
    between = sum(len(v) * (m - gm) ** 2 for v, m in zip(by.values(), means)) / len(res)
    total = sum((e - gm) ** 2 for e in res) / len(res)
    return {"y": "log(|e| + 0.05)", "rows": len(use), "coefficients_per_sd": {n: round(c, 4) for n, c in zip(["intercept", *names], beta)},
            "residual_between_state_share": round(between / total, 4)}


def main() -> int:
    drop = masked()
    tr = json.loads((OUT / "rows_train.json").read_text())
    sh = json.loads((OUT / "short_train.json").read_text())
    for name, d in (("rows", tr), ("short rows", sh)):
        st = d["settings"]
        if st.get("origins") != TRAIN or not (st.get("sealed_excluded") or {}).get("county_years_dropped"):
            raise SystemExit(f"{name}: not written by COMMAND (training start years 2005-2014, sealed county-years dropped)")
    rep: dict = {}
    rep_sha = None
    if REPORTING.exists():
        rep_sha = hashlib.sha256(REPORTING.read_bytes()).hexdigest()
        df = drop_sealed(pl.read_parquet(REPORTING))
        rep = {(g, int(y)): float(s) for g, y, s in df.select(["geoid", "year", "imputed_share"]).iter_rows() if s is not None}
    hist = history()
    cov: dict = {}

    def row(r: dict, a: float, q: dict, h: int | None) -> dict:
        key = (r["g"], r["o"])
        if key not in cov:
            cov[key] = covariates(hist, r["g"], r["o"], rep)
        e = math.log((a + 1) / (q["p50"] + 1))
        return {"s": r["s"], "o": r["o"], "t": r["t"], "h": h, "a": a, "e": e, "p10": q["p10"],
                "w80": math.log((q["p90"] + 1) / (q["p10"] + 1)), "w50": math.log((q["p75"] + 1) / (q["p25"] + 1)),
                "in80": q["p10"] <= a <= q["p90"], "in50": q["p25"] <= a <= q["p75"], **cov[key]}

    tot = [row(r, r["a"], r["q"], None) | {"scale": r["avg5"]} for r in tr["rows"] if r["s"] not in drop and r["o"] in TRAIN]
    scale = {(r["g"], r["o"]): r["avg5"] for r in tr["rows"]}
    ann = [row(r, r["a"], r, r["h"]) | {"scale": scale.get((r["g"], r["o"]))} for r in sh["county_rows"]
           if r["s"] not in drop and r["o"] in TRAIN and r["o"] + r["h"] <= LAST_OUTCOME and (r["g"], r["o"]) in scale]
    if max(r["o"] + 5 for r in tot) > LAST_OUTCOME or max(r["o"] + r["h"] for r in ann) > LAST_OUTCOME:
        raise SystemExit("an outcome after 2019 was read")
    for rs in (tot, ann):
        for r in rs:
            r["phase"] = 0 if r["o"] <= 2009 else 1
            r["type_i"] = {"rural": 0, "suburban": 1, "urban": 2}[r["t"]]
    vol_edges = [("under 0.25", 0, 0.25), ("0.25 to 0.5", 0.25, 0.5), ("0.5 to 1", 0.5, 1.0), ("1 or more", 1.0, math.inf)]
    zero_edges = [("none", 0, 1e-9), ("up to 20%", 1e-9, 0.2000001), ("over 20%", 0.2000001, 1.01)]
    p5_edges = [("none", 0, 1e-9), ("up to 10%", 1e-9, 0.1000001), ("10% to 30%", 0.1000001, 0.3000001), ("over 30%", 0.3000001, 1.01)]
    lump_edges = [("under 0.5", 0, 0.5), ("0.5 to 1.5", 0.5, 1.5), ("1.5 or more", 1.5, math.inf)]
    imp_edges = [("none", 0, 1e-9), ("up to 5%", 1e-9, 0.0500001), ("over 5%", 0.0500001, 1.01)]
    by = lambda rs, k, labs: [{"bin": lab, **summarise([r for r in rs if r[k] == v])} for v, lab in labs]
    phase_l = [(0, "bust (start years 2005-2009)"), (1, "expansion (start years 2010-2014)")]
    type_l = [(0, "rural"), (1, "suburban"), (2, "urban")]
    five = {"scale": bins(tot, "scale", SIZE), "volatility": bins(tot, "volatility", vol_edges), "zero_year_share": bins(tot, "zero_share", zero_edges),
            "share_5p": bins(tot, "share_5p", p5_edges), "lumpiness_5p": bins(tot, "lumpiness_5p", lump_edges),
            "reporting_imputed_share": bins(tot, "imputed_share", imp_edges) if rep else "placeholder: G0 output not available",
            "county_type": by(tot, "type_i", type_l), "phase": by(tot, "phase", phase_l), "all": summarise(tot)}
    annual = {"horizon": [{"bin": f"year {h}", **summarise([r for r in ann if r["h"] == h])} for h in range(1, 6)],
              "horizon_by_scale": {lab: [{"bin": f"year {h}", **summarise([r for r in ann if r["h"] == h and r["scale"] is not None and lo <= r["scale"] < hi])}
                                         for h in range(1, 6)] for lab, lo, hi in SIZE},
              "horizon_by_phase": {lab: [{"bin": f"year {h}", **summarise([r for r in ann if r["h"] == h and r["phase"] == v])} for h in range(1, 6)] for v, lab in phase_l},
              "scale": bins(ann, "scale", SIZE)}
    for r in tot:
        r["log_scale"] = math.log1p(r["scale"])
    names = ["log_scale", "volatility", "zero_share", "share_5p", "phase"] + (["imputed_share"] if rep else [])
    doc = {
        "description": "G3 (D-212) diagnosis on training rows only (start years 2005-2014, outcomes through 2019): production range width and misses by the candidate width drivers. Describes; changes nothing.",
        "decision": "D-212", "command": COMMAND,
        "rows_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_train.json", "short_train.json")},
        "reporting_source": {"file": "outputs/g3/bps_county_reporting.parquet (copied from G0's pipeline.g0_bps_reporting output, D-206, unmerged branch stageG/g0 at e0c5602)",
                             "sha256": rep_sha} if rep else "placeholder: G0 reporting output not available",
        "excluded": "Washington, North Carolina, Michigan and Montana (D-157); sealed county-years (D-087, D-151); outcomes after 2019 (held back from design)",
        "width_reference_caveat": ("The rows' own outcomes end by 2019, but production's reference widths (p10-p90, p25-p75) come from the "
                                   "back-test's leave-one-origin-out pools (E-058 pool origins 2010-2014, 2016, 2018, 2019, non-overlapping "
                                   "windows), so those widths draw on outcomes through 2024: widths for 2005-2009 rows on later origins, for "
                                   "2010-2014 rows on origins 2016, 2018 and 2019. Every coverage, production-width and ratio figure carries "
                                   "that; the error spreads and the |e| regression use only the rows' own actuals and medians."),
        "definitions": {"e": "log((actual + 1) / (median + 1)), + = model too low", "production_log_width": "log((p90 + 1) / (p10 + 1)) (80%), log((p75 + 1) / (p25 + 1)) (50%)",
                        "error_spread": "q90 - q10 (80%) and q75 - q25 (50%) of e in the bin: the log width a range centred on the median would need",
                        "spread_over_width": "error_spread / median production log width (> 1: ranges too narrow there)"},
        "five_year_totals": five, "annual_values": annual,
        "abs_error_regression": ols(tot, names),
        "abs_error_regression_by_type": {lab: ols([r for r in tot if r["type_i"] == v], names) for v, lab in type_l},
    }
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: doc[k] for k in ("abs_error_regression",)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
