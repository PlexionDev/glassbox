"""E-105 diagnosis (D-142, Paul 2026-10-17): where the no-reform baseline's low bias comes from, and why the
last-3-year average x 5 beats it. Diagnosis only: no setting is fitted or changed here.

What:   Reads the production baseline's out-of-sample back-test rows (cli/baseline-backtest.ts, the E-058 benchmark
        command with range widths leave-one-origin-out from the committed calibration input, extended to origins
        2005-2020 so the five downturn origins 2005-2009 are visible; sealed county-years dropped at load, D-087) and
        the county permit table, and decomposes the median signed log error of five-year county totals
        (log((actual + 1) / (estimate + 1)), + = estimate low) into
          (1) the CENTRING GAP  log((L3 + 1) / (m + 1)): the model median m against the recent-level anchor
              L3 = last-3-year average x 5. With trend damping 0 (production) the model's no-shock path IS L3; the
              shocks are centred so the MEAN of each county's draws matches it (log-scale retransformation: the
              draws are right-skewed, so the median sits below the mean), and the AR(1) correction accumulates
              by horizon year;
          (2) the FLAT-LEVEL MISS log((actual + 1) / (L3 + 1)): what a level held flat at the anchor misses;
        by origin, county type, size (as of the origin: the anchor's annual level) and horizon year, and tests each
        candidate cause named by Paul: the level anchor's age, the trend, damping or mean reversion, the
        rate and demand channels, retransformation, and the cycle (state-origin common component; the anchor's own
        history as a signal of it).
Inputs: outputs/e105/bt_prod_all.json (command in its "command" key below), data/processed/permits_county_annual
        .parquet with data/asof/ca_adu_2017/permits_county_annual.parquet for 1990-1999 (as in E-058),
        outputs/e105/prod_before and prod_neutral_rates run files for PA (42) and NH (33).
Output: validation/experiments/e105/diagnosis.json
Usage:  node cli/baseline-backtest.ts --origins 2005,...,2020 --early-permits data/asof/ca_adu_2017/permits_county_annual
          .parquet --calibrate-from validation/baseline_backtest.json --loo --rows yes --annual-rows --row-decimals 3
          --out outputs/e105/bt_prod_all.json
        node cli/run.ts --state {42,33} --sensitivity skip --out-dir outputs/e105/prod_before
        node cli/run.ts --state {42,33} --sensitivity skip --set treasury_10y_shift_pp=-0.1402 --out-dir outputs/e105/prod_neutral_rates
        uv run python -m pipeline.e105_diagnosis
"""

from __future__ import annotations

import json
import math
import random
import statistics as st
from collections import defaultdict
from pathlib import Path

import polars as pl

from pipeline.sealed import assert_unsealed_years, drop_sealed, read_county_permits

ROOT = Path(__file__).resolve().parent.parent
ROWS = ROOT / "outputs/e105/bt_prod_all.json"
OUT = ROOT / "validation/experiments/e105/diagnosis.json"
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
DOWNTURN = [2005, 2006, 2007, 2008, 2009]
TYPES = ["rural", "suburban", "urban"]

def le(a: float, e: float) -> float:
    return math.log((a + 1) / (e + 1))


def r3(x: float) -> float | None:
    return None if x is None or not math.isfinite(x) else round(x, 3)


def size_band(r: dict) -> str:
    x = r["last3"] / 5  # the anchor's annual level, known at the origin (not the realized outcome)
    return "under_10_a_year" if x < 10 else "10_to_100" if x < 100 else "100_to_1000" if x < 1000 else "1000_plus"


def decompose(rs: list[dict]) -> dict:
    if not rs:
        return {"n": 0}
    model = [le(r["a"], r["m"]) for r in rs]
    flat = [le(r["a"], r["last3"]) for r in rs]
    gap = [le(r["last3"], r["m"]) for r in rs]
    return {
        "n": len(rs),
        "bias_model": r3(st.median(model)),
        "bias_flat_level_at_anchor": r3(st.median(flat)),
        "centring_gap_median": r3(st.median(gap)),
        "centring_share_of_bias": r3(1 - st.median(flat) / st.median(model)) if st.median(model) else None,
        "mae_model": r3(st.mean(abs(x) for x in model)),
        "mae_last3": r3(st.mean(abs(x) for x in flat)),
        "mae_model_minus_last3": r3(st.mean(abs(x) for x in model) - st.mean(abs(x) for x in flat)),
        "bias_last1": r3(st.median(le(r["a"], r["last1"]) for r in rs)),
        "bias_avg5": r3(st.median(le(r["a"], r["avg5"]) for r in rs)),
    }


def clustered_se(d: list[float], g: list[str]) -> float:
    """SE of the mean clustered by g (the E-058 clusteredMean formula: sum of cluster sums squared, G/(G-1))."""
    n = len(d)
    m = sum(d) / n
    sums: dict[str, float] = defaultdict(float)
    for x, k in zip(d, g):
        sums[k] += x - m
    G = len(sums)
    return math.sqrt(G / (G - 1) * sum(s * s for s in sums.values())) / n


def history() -> dict[tuple[str, int], float]:
    cols = ["geoid", "year", "units_total"]
    cur = read_county_permits(ROOT / "data/processed/permits_county_annual.parquet", columns=cols)  # sealed county-years dropped (D-087)
    early = drop_sealed(pl.read_parquet(ROOT / "data/asof/ca_adu_2017/permits_county_annual.parquet", columns=cols)).filter(pl.col("year") < 2000)
    cast = {"year": pl.Int64, "units_total": pl.Float64}
    p = pl.concat([early.cast(cast), cur.cast(cast)])
    return {(g, y): u for g, y, u in p.iter_rows() if u is not None}


def state_sums(H: dict[tuple[str, int], float], origins: list[int]) -> dict[tuple[int, str], list[float]]:
    """Per (origin, state): sums over counties with a full 15-year window of the recent (3-year) and 15-year annual
    means. Every county-year entering a sum is checked against the seal list (D-087) and the sum refuses one, so a
    state aggregate can never include a sealed county-year even if H was built without the seal helpers (the E-105
    slip: a39ed92 built these sums from an unfiltered table)."""
    st_sum: dict[tuple[int, str], list[float]] = defaultdict(lambda: [0.0, 0.0])
    for o in origins:
        for g in sorted({g for (g, _y) in H}):
            v = [H.get((g, y)) for y in range(o - 14, o + 1)]
            if any(x is None for x in v):
                continue
            assert_unsealed_years(g, range(o - 14, o + 1), f"E-105 state sum, origin {o}")
            st_sum[(o, g[:2])][0] += sum(v[-3:]) / 3  # type: ignore[arg-type]
            st_sum[(o, g[:2])][1] += sum(v) / 15  # type: ignore[arg-type]
    return st_sum


def corr(x: list[float], y: list[float]) -> float:
    mx, my = st.mean(x), st.mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return sxy / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))


def main() -> None:
    bt = json.loads(ROWS.read_text())
    rows = bt["rows"]
    origins = sorted({r["o"] for r in rows})
    sel = lambda os: [r for r in rows if r["o"] in os]
    e8 = sel(E058)
    out: dict = {
        "id": "E-105", "decision": "D-142", "what": "diagnosis of the baseline's low bias and its loss to the last-3-year average x 5 (before any pre-registration; no setting fitted)",
        "inputs": {"backtest_rows": str(ROWS.relative_to(ROOT)), "command": "the first command in this script's Usage (pipeline/e105_diagnosis.py docstring)", "rows": len(rows), "origins": origins,
                   "sealed_county_years_dropped_at_load": bt["settings"]["sealed_excluded"]["county_years_dropped"],
                   "range_widths": "leave-one-origin-out from validation/baseline_backtest.json (the E-058 benchmark command); medians do not depend on them",
                   "check_against_committed_e058": "the eight E-058 origins reproduce validation/baseline_benchmarks.json (model bias, last-3 bias, MAEs) exactly"},
        "definitions": {"error": "log((actual + 1) / (estimate + 1)) on five-year county totals; + = estimate too low",
                        "anchor_L3": "last-3-year average x 5 (the model's no-shock path at trend damping 0)",
                        "centring_gap": "log((L3 + 1) / (model p50 + 1)): how far the model's median sits below the anchor",
                        "flat_level_miss": "log((actual + 1) / (L3 + 1)): the bias of a level held flat at the anchor; model bias = flat-level miss + centring gap county by county (medians are not additive, so both medians are given)"},
    }
    out["e058_origins_pooled"] = decompose(e8)
    out["all_16_origins_pooled"] = decompose(rows)
    out["by_origin"] = {o: decompose(sel([o])) for o in origins}
    out["by_type_e058"] = {t: decompose([r for r in e8 if r["t"] == t]) for t in TYPES}
    out["by_size_as_of_e058"] = {b: decompose([r for r in e8 if size_band(r) == b]) for b in ["under_10_a_year", "10_to_100", "100_to_1000", "1000_plus"]}
    out["by_type_downturn_2005_2009"] = {t: decompose([r for r in sel(DOWNTURN) if r["t"] == t]) for t in TYPES}
    # Horizon years (annual medians): the gap grows as the AR(1) mean correction accumulates.
    out["by_horizon_year_e058_annual"] = {h + 1: {"bias_model": r3(st.median(le(r["ya"][h], r["ym"][h]) for r in e8)),
                                                  "bias_flat_level": r3(st.median(le(r["ya"][h], r["last3"] / 5) for r in e8)),
                                                  "centring_gap": r3(st.median(le(r["last3"] / 5, r["ym"][h]) for r in e8))} for h in range(5)}
    out["by_type_horizon_year_e058_annual_gap"] = {t: {h + 1: r3(st.median(le(r["last3"] / 5, r["ym"][h]) for r in e8 if r["t"] == t)) for h in range(5)} for t in TYPES}

    # Loss to the last-3-year average: paired MAE difference, SE clustered by state; and the same with the model's
    # median moved onto the anchor (gap removed): identical to the anchor by construction at damping 0.
    d = [abs(le(r["a"], r["m"])) - abs(le(r["a"], r["last3"])) for r in e8]
    out["loss_to_last3"] = {
        "model_minus_last3_mae": r3(st.mean(d)), "se_clustered_by_state": round(clustered_se(d, [r["s"] for r in e8]), 4),
        "share_of_counties_where_last3_closer": r3(sum(x > 0 for x in d) / len(d)),
        "when_actual_above_anchor": r3(st.mean(x for x, r in zip(d, e8) if r["a"] > r["last3"])),
        "when_actual_below_model": r3(st.mean(x for x, r in zip(d, e8) if r["a"] < r["m"])),
        "reading": "At trend damping 0 the model's median is the anchor times exp(-gap) county by county, so the whole MAE loss is the centring gap: it costs where the outcome is above the anchor (most county-origins in 2010-2019) and pays only where the outcome falls below the model.",
    }

    # Cycle: how much of the flat-level miss is common to a state-origin (every county in it) vs idiosyncratic.
    so: dict[tuple[int, str], list[float]] = defaultdict(list)
    for r in rows:
        so[(r["o"], r["s"])].append(le(r["a"], r["last3"]))
    som = {k: st.median(v) for k, v in so.items()}
    cyc = {}
    for lab, os in [("e058", E058), ("downturn_2005_2009", DOWNTURN), ("all_16", origins)]:
        rs = sel(os)
        cyc[lab] = {"median_state_origin_flat_miss": r3(st.median(som[(r["o"], r["s"])] for r in rs)),
                    "median_within_state_origin_residual": r3(st.median(le(r["a"], r["last3"]) - som[(r["o"], r["s"])] for r in rs)),
                    "share_of_state_origins_with_positive_miss": r3(st.mean(som[k] > 0 for k in som if k[0] in os))}
    out["cycle_common_component"] = cyc

    # The anchor's own history as a signal of the cycle (candidate causes: anchor too old; damping or mean reversion
    # toward a long-run mean; trend fitted on a low period): origin medians and within-origin county correlations.
    H = history()

    def mean_hist(g: str, y0: int, y1: int) -> float | None:
        v = [H.get((g, y)) for y in range(y0, y1 + 1)]
        return None if any(x is None for x in v) else sum(v) / len(v)  # type: ignore[arg-type]

    sig_rows = []
    for r in rows:
        l3 = r["last3"] / 5
        lr = mean_hist(r["g"], r["o"] - 14, r["o"])
        pm = mean_hist(r["g"], r["o"] - 5, r["o"] - 3)
        sig_rows.append({"o": r["o"], "miss": le(r["a"] / 5, l3), "long_run_15y_vs_anchor": None if lr is None else le(lr, l3),
                         "momentum_last3_vs_prior3": None if pm is None else le(l3, pm)})
    sig = {}
    for o in origins:
        rs = [s for s in sig_rows if s["o"] == o]
        e = {"flat_miss_annual_basis": r3(st.median(s["miss"] for s in rs))}
        for k in ["long_run_15y_vs_anchor", "momentum_last3_vs_prior3"]:
            v = [s for s in rs if s[k] is not None]
            e[k] = r3(st.median(s[k] for s in v))
            e[f"within_origin_corr_{k}"] = r3(corr([max(-2, min(2, s[k])) for s in v], [max(-2, min(2, s["miss"])) for s in v]))
        sig[o] = e
    # Relative to the state: the county's long-run (15-year) share of its state's permits against its recent
    # (3-year) share, and the county's miss net of its state-origin median (the common cycle removed).
    st_sum = state_sums(H, origins)
    rel = {}
    for o in origins:
        x, y = [], []
        for r in rows:
            if r["o"] != o:
                continue
            lr = mean_hist(r["g"], o - 14, o)
            R, LRs = st_sum.get((o, r["s"]), [0.0, 0.0])
            if lr is None or R <= 0 or LRs <= 0:
                continue
            x.append(max(-2, min(2, le(lr, r["last3"] / 5) - math.log(LRs / R))))
            y.append(max(-2, min(2, le(r["a"], r["last3"]) - som[(o, r["s"])])))
        rel[o] = {"n": len(x), "corr_relative_long_run_share_vs_residual_miss": r3(corr(x, y))}
    out["county_share_reversion"] = {
        "by_origin": rel,
        "reading": "Within every one of the 16 origins (downturn and expansion alike), counties whose recent share of their state's permits sits below their own 15-year share tend to come in above their state's common miss, and the reverse: the model has no reversion toward each county's long-run share. This is relative to the state, so it bears on county accuracy (the loss to the last-3-year average), not on the pooled bias.",
    }
    om = [sig[o]["flat_miss_annual_basis"] for o in origins]
    out["anchor_history_signals"] = {
        "by_origin": sig,
        "across_origin_corr_with_flat_miss": {k: r3(corr([sig[o][k] for o in origins], om)) for k in ["long_run_15y_vs_anchor", "momentum_last3_vs_prior3"]},
        "reading": "Across origins, a long-run (15-year) mean above the anchor did not mark how far the origin would run above it (2005-2007: long-run at or below the anchor, outcome 0.46-0.74 below; 2009-2011: long-run 0.4-0.7 above, outcome -0.32 to +0.17), and momentum has the wrong sign at both turning points: neither carries the cycle. Within origins both correlate with the county's miss in every origin (long-run +0.20 to +0.49, momentum -0.09 to -0.37): reversion toward the county's own level, see county_share_reversion.",
    }

    # Rate and demand channels: neutral in the back-test (conditions not applied); in production, the rate multiplier
    # from the latest-year 10-year Treasury vs the start-level years' average. The demand channel is 1 with no shock.
    chan = {}
    for s in ["42", "33"]:
        try:
            b = json.loads((ROOT / f"outputs/e105/prod_before/run_{s}.json").read_text())["baseline"]["five_year_total"]
            n = json.loads((ROOT / f"outputs/e105/prod_neutral_rates/run_{s}.json").read_text())["baseline"]["five_year_total"]
            chan[s] = {"production_p50": round(b["p50"]), "rates_at_start_level_average_p50": round(n["p50"]), "log_effect": r3(math.log(b["p50"] / n["p50"]))}
        except FileNotFoundError:
            chan[s] = "production runs not found"
    out["rate_and_demand_channels"] = {"backtest": "held neutral (no conditions multiplier in cli/baseline-backtest.ts): contribution 0 to the back-test bias",
                                       "production_rate_multiplier": chan,
                                       "credit_and_demand_channel": "exactly 1 unless a stress or what-if enters a shock (E-046)"}

    p = out["e058_origins_pooled"]
    out["causes"] = [
        {"cause": "log-scale retransformation: draws centred so the MEAN matches the anchor; the median sits below it (the centring gap)",
         "contribution_e058": p["centring_gap_median"], "same_sign_every_origin": all(out["by_origin"][o]["centring_gap_median"] > 0 for o in origins),
         "range_over_16_origins": [min(out["by_origin"][o]["centring_gap_median"] for o in origins), max(out["by_origin"][o]["centring_gap_median"] for o in origins)],
         "note": "structural; it is the entire loss to the last-3-year average x 5; it grows with horizon (annual medians +0.05 in year 1 to +0.10 in year 5) because each year's AR(1) shock adds its own mean correction"},
        {"cause": "mean reversion or damping toward a low long-run mean",
         "contribution_e058": 0.0, "note": "none by construction: shocks revert to the anchor (the AR(1) deviation starts at 0 and the no-shock path is the anchor at damping 0); their only effect on the median is the mean correction counted in the centring gap"},
        {"cause": "trend fitted on a low-permit period", "contribution_e058": 0.0,
         "note": "trend damping is 0, so no trend enters. Carrying trends would have run lower still: drift and 10-year-trend benchmarks bias +0.57 and +0.69 (E-058 table); E-034 grid with phi 0.25 or uniform did not reduce the bias (0.16-0.27, E-058)"},
        {"cause": "level anchor too old (3 years averaged)", "contribution_e058": r3(p["bias_flat_level_at_anchor"] - p["bias_last1"]),
         "note": "negative: last year x 5 is as biased or more (+0.22) than the 3-year anchor (+0.18) at the median county; a fresher anchor does not reduce the bias. The 5-year average's lower bias (+0.11) comes from pre-bust years inside its window at origins 2010-2012, not from a better level"},
        {"cause": "rate and demand channels", "contribution_e058": 0.0,
         "note": "neutral in the back-test; in production the latest-year rate above the start-level average lowers PA and NH by the log effects in rate_and_demand_channels (about 1%)"},
        {"cause": "no reversion toward each county's long-run share of its state (bears on the loss to the last-3-year average, not on the pooled bias)",
         "contribution_e058": None, "within_origin_corr_range": [min(v["corr_relative_long_run_share_vs_residual_miss"] for v in rel.values()), max(v["corr_relative_long_run_share_vs_residual_miss"] for v in rel.values())],
         "note": "relative to the state, so it moves counties against each other and leaves the state level; same sign and similar size in all 16 origins, booms and busts"},
        {"cause": "the cycle: a level held flat while permits grew 2011-2024", "contribution_e058": p["bias_flat_level_at_anchor"],
         "note": "common to every county of a state-origin (within-state-origin residual median 0.00); reverses sign in the downturn origins (2005-2009 flat-level miss -0.34 to -0.78); not signalled by the anchor's own long-run mean or momentum (anchor_history_signals). Household growth carried part of it as of each origin (E-067: -0.065) and a builder signal was confounded (E-070)."},
    ]
    out["conclusion"] = (
        "Of the +0.23 pooled bias on the eight E-058 origins, about +0.05 is structural: the centring gap, the model median "
        "sitting below its own anchor because shocks are centred on the mean (log-scale retransformation), positive at all 16 "
        "origins 2005-2020 (+0.02 to +0.05) and the whole of the loss to the last-3-year average x 5 (MAE +0.017). The other "
        "+0.18 is a flat level held through the 2011-2024 expansion: common to every county of a state-origin, of opposite sign "
        "(-0.34 to -0.78) at the 2005-2009 origins, and not signalled by each county's own permit history. Anchor age, "
        "trends, damping and mean reversion add nothing (or make it worse); the rate channel is neutral in the back-test and "
        "about -1% in production. Pooled over all 16 origins (one downturn and one expansion) the flat level's bias is 0.00 and the model's "
        "+0.04, the centring gap alone. Separately, within every origin counties revert toward their own long-run share of the "
        "state (correlation +0.27 to +0.45), which the model lacks; that bears on county accuracy, not on the pooled bias. Only "
        "the centring gap and the share reversion can be fixed from this evidence without fitting the cycle.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({k: out[k] for k in ["e058_origins_pooled", "all_16_origins_pooled", "loss_to_last3", "cycle_common_component", "rate_and_demand_channels"]}, indent=1))


if __name__ == "__main__":
    main()
