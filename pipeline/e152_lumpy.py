"""E-152 (D-200): the E-127 design brought forward (Paul, 2026-10-19): forecast 1-4 unit and 5+ unit permits
separately, the 5+ component pooled at state or metro level to absorb project lumpiness.

What:   diagnose  (training rows only: the E-058 back-test rows in validation/baseline_backtest.json, start years 2010-2014,
                  2016, 2018, 2019; sealed county-years dropped, D-087/D-151; masked states only inside pooled figures)
                  (a) how much of the suburban and urban low bias comes from 5+ versus 1-4 units: each row's error if one
                      component were forecast exactly (the model median split by the county's recent composition);
                  (b) the 5+ share of units by county type;
                  (c) lumpiness: share of county-years with no 5+ units; the recent 3-year level against the 15-year mean
                      for each component (a lumpy series' recent level sits below its mean in most counties);
                  (d) pooling level by a rule stated here, before any outcome: the finest level among county, metro area
                      (inside a state; OMB delineation in force at the start year, E-120's file) and state at which at
                      least 75% of the units' 5+ series average at least 10 buildings with 5+ units a year over the
                      15-year fit window (bldgs_5p; a count of projects, not an outcome).
Data:   Census BPS county files by structure size (units_1, units_2, units_34, units_5p, bldgs_5p), public domain;
        data/processed and the 1990s as-of early table; nothing restricted.
Usage:  uv run python -m pipeline.e152_lumpy diagnose
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
from pathlib import Path

import polars as pl

from pipeline import sealed

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation/experiments/e152"
EARLY = "data/asof/ca_adu_2017/permits_county_annual.parquet"
W, SL, H = 15, 3, 5
TYPES = ["rural", "suburban", "urban"]
MIN_BLDGS, MIN_SHARE = 10.0, 0.75


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def load_permits() -> dict[tuple[str, int], tuple[float, float, float]]:
    """(geoid, year) -> (units 1-4, units 5+, buildings 5+), sealed county-years dropped at load."""
    cols = ["geoid", "year", "units_1", "units_2", "units_34", "units_5p", "bldgs_5p"]
    main = sealed.read_county_permits(sealed.PERMITS, cols)
    early = sealed.read_county_permits(ROOT / EARLY, cols).filter(pl.col("year") < main["year"].min())
    cast = [pl.col("geoid").cast(pl.Utf8), pl.col("year").cast(pl.Int64)] + [pl.col(c).cast(pl.Float64) for c in cols[2:]]
    df = pl.concat([early.select(cast), main.select(cast)])
    sealed.assert_no_sealed(df, "E-152 permits")
    return {(g, y): (u1 + u2 + u34, u5, b5) for g, y, u1, u2, u34, u5, b5 in df.iter_rows()}


def groups_for(origin: int) -> dict[str, str]:
    """county -> metro id (OMB delineation in force at the start year, E-120's file); absent = non-metro."""
    d = json.loads((ROOT / "validation/experiments/e120/delineations.json").read_text())
    vin = d["origin_vintage"].get(str(origin)) or d["origin_vintage"][max(d["origin_vintage"])]
    return d["vintages"][vin]


def cmd_diagnose() -> None:
    P = load_permits()
    rows = json.loads((ROOT / "validation/baseline_backtest.json").read_text())["rows"]
    out: dict = {"basis": "validation/baseline_backtest.json rows (E-058 start years; the training rows); sealed county-years dropped",
                 "error": "log((actual + 1) / (model median + 1)), five-year county totals; + = model too low; medians over rows"}
    dec = {t: {"production": [], "if_5plus_exact": [], "if_1_4_exact": []} for t in TYPES}
    share5 = {t: [] for t in TYPES}
    lump = {t: {"zero_5plus_years": [], "recent_vs_mean_5plus": [], "recent_vs_mean_1_4": [], "c_err_5plus": [], "c_err_1_4": []} for t in TYPES}
    used = 0
    for r in rows:
        o, g, t = r["o"], r["g"], r["t"]
        fut = [P.get((g, y)) for y in range(o + 1, o + H + 1)]
        rec = [P.get((g, y)) for y in range(o - SL + 1, o + 1)]
        win = [P.get((g, y)) for y in range(o - W + 1, o + 1)]
        if any(x is None for x in fut + rec + win):
            continue
        used += 1
        a_s, a_l = sum(x[0] for x in fut), sum(x[1] for x in fut)
        l_s, l_l = sum(x[0] for x in rec) / SL, sum(x[1] for x in rec) / SL
        m = r["m"]
        tot = l_s + l_l
        ms, ml = (m * l_s / tot, m * l_l / tot) if tot > 0 else (m, 0.0)
        a = a_s + a_l
        dec[t]["production"].append(le(r["a"], m))
        dec[t]["if_5plus_exact"].append(le(a, ms + a_l))
        dec[t]["if_1_4_exact"].append(le(a, a_s + ml))
        share5[t].append((sum(x[1] for x in win), sum(x[0] + x[1] for x in win)))
        lump[t]["zero_5plus_years"].append(sum(1 for x in win if x[1] == 0) / W)
        mean_l, mean_s = sum(x[1] for x in win) / W, sum(x[0] for x in win) / W
        if mean_l > 0:
            lump[t]["recent_vs_mean_5plus"].append(le(l_l, mean_l))
        lump[t]["recent_vs_mean_1_4"].append(le(l_s, mean_s))
        lump[t]["c_err_5plus"].append(le(a_l, 5 * l_l))
        lump[t]["c_err_1_4"].append(le(a_s, 5 * l_s))
    md = lambda xs: round(st.median(xs), 4) if xs else None
    out["rows_used"] = used
    out["decomposition_by_type"] = {t: {k: md(v) for k, v in d.items()} for t, d in dec.items()}
    out["decomposition_overall"] = {k: md([x for t in TYPES for x in dec[t][k]]) for k in ("production", "if_5plus_exact", "if_1_4_exact")}
    out["share_5plus_of_units_fit_window"] = {t: round(sum(a for a, _ in v) / sum(b for _, b in v), 4) for t, v in share5.items()}
    out["lumpiness_by_type"] = {t: {"median_share_of_years_with_no_5plus": md(d["zero_5plus_years"]),
                                     "median_log_recent3_over_15yr_mean_5plus": md(d["recent_vs_mean_5plus"]),
                                     "median_log_recent3_over_15yr_mean_1_4": md(d["recent_vs_mean_1_4"]),
                                     "median_component_error_vs_last3_5plus": md(d["c_err_5plus"]),
                                     "median_component_error_vs_last3_1_4": md(d["c_err_1_4"])} for t, d in lump.items()}
    # (d) pooling level by the stated rule: buildings with 5+ units per year over the fit window (counts only)
    level = {}
    for o in sorted({r["o"] for r in rows}):
        cbsa = groups_for(o)
        counties = sorted({g for (g, y) in P if y == o})
        b5 = {g: sum(P.get((g, y), (0, 0, 0))[2] for y in range(o - W + 1, o + 1)) / W for g in counties}
        agg = {"county": {}, "metro": {}, "state": {}}
        for g, b in b5.items():
            agg["county"][g] = agg["county"].get(g, 0) + b
            agg["metro"][f"M{cbsa[g]}|{g[:2]}" if g in cbsa else f"R|{g[:2]}"] = agg["metro"].get(f"M{cbsa[g]}|{g[:2]}" if g in cbsa else f"R|{g[:2]}", 0) + b
            agg["state"][g[:2]] = agg["state"].get(g[:2], 0) + b
        level[str(o)] = {k: round(sum(1 for v in a.values() if v >= MIN_BLDGS) / len(a), 3) for k, a in agg.items()}
    share = {k: round(st.mean(v[k] for v in level.values()), 3) for k in ("county", "metro", "state")}
    chosen = next((k for k in ("county", "metro", "state") if share[k] >= MIN_SHARE), "state")
    out["pooling_rule"] = (f"finest of county, metro (inside a state; non-metro remainder per state), state at which at least {MIN_SHARE:.0%} of units "
                           f"average >= {MIN_BLDGS:.0f} buildings with 5+ units a year over the {W}-year fit window (mean over the training start years)")
    out["pooling_share_meeting_rule"] = share
    out["pooling_share_by_start_year"] = level
    out["pooling_level_chosen"] = chosen
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "pooling_share_by_start_year"}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["diagnose"])
    {"diagnose": cmd_diagnose}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
