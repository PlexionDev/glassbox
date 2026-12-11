"""G0 item 3 (D-206): Building Permits Survey reporting and imputation metadata by county-year, and the baseline's
error decomposition repeated on stable-reporting, low-imputation counties (E-155, diagnostic).

What:   (1) From the Census county annual files co{YYYY}a.txt (2000-2025), each county-year's units "Estimates With
        Imputation" (fields 7-18) and "Reported Only" (fields 19-30), per the Census county ASCII documentation
        (www2.census.gov/econ/bps/Documentation/cntyasc.pdf, 2022-02-09): imputed share = 1 - reported / estimated.
        Census methodology changes that bear on the series (census.gov/construction/bps/methodology.html): universe
        about 19,300 places 2004-2013, about 20,100 2014-2022, annually updated from January 2023; monthly sample
        redesigned January 2022; imputation factors region-level before January 2025, division / large-state after.
        Connecticut is left out (its county files use the old counties to 2022; the model rebuilds planning regions
        from town files, which carry no county-level reported column here).
        (2) The production baseline back-test's county rows (five-year totals, origins 2010-2019, leave-one-origin-out
        ranges; sealed county-years dropped by the back-test), log error e = log((actual + 1) / (median + 1)), split
        into a state-origin common component (the state-origin mean of e) and the within-state county residual, with
        80% range coverage, for all counties and for the stable, low-imputation subset: counties whose imputed share
        of units is at most 5% in every year of the anchor window (origin - 2 .. origin) and the outcome window
        (origin + 1 .. origin + 5), and whose reported units are positive in every one of those years (reporting
        throughout). Masked states (WA 53, NC 37, MI 26, MT 30; D-157) are left out of every figure.
Inputs: data/raw/census_bps_county/co{YYYY}a.txt; outputs/g0/bt_rows.json (cli/baseline-backtest.ts benchmark-table
        command with --rows yes, below).
Output: outputs/g0/bps_county_reporting.parquet (not committed); validation/g0/e155_bps_stable_subset.json.
Usage:  node cli/baseline-backtest.ts --origins 2010,2011,2012,2013,2014,2016,2018,2019 --early-permits
          data/asof/ca_adu_2017/permits_county_annual.parquet --exclude-sealed --calibrate-from
          validation/baseline_backtest.json --loo --rows yes --out outputs/g0/bt_rows.json
        [GLASSBOX_RAW_DIR=<data/raw elsewhere>] uv run python -m pipeline.g0_bps_reporting
        uv run --frozen python -m pipeline.g0_bps_reporting imputed [--last-data-year 2025]
          E-200 C3 (D-441; here since D-462): validation/e200/imputed_permits.json, each county's imputed share of its
          last three data years' units from the same parse (sealed county-years dropped first), flagged above 5%.
"""

from __future__ import annotations

import csv
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

import polars as pl

from pipeline.sealed import is_sealed

ROOT = Path(__file__).resolve().parent.parent
import os
RAW = Path(os.environ.get("GLASSBOX_RAW_DIR", ROOT / "data/raw")) / "census_bps_county"  # GLASSBOX_RAW_DIR: a worktree whose data/raw lives elsewhere
ROWS = ROOT / "outputs/g0/bt_rows.json"
OUT_TABLE = ROOT / "outputs/g0/bps_county_reporting.parquet"
OUT = ROOT / "validation/g0/e155_bps_stable_subset.json"
MASKED = {"53", "37", "26", "30"}
LOW_IMPUTATION = 0.05
EST_UNITS = [7, 10, 13, 16]  # 0-based field index of units, 1 / 2 / 3-4 / 5+ (Estimates With Imputation)
REP_UNITS = [19, 22, 25, 28]  # the same, Reported Only


def parse(path: Path) -> list[dict]:
    out = []
    with path.open(newline="", encoding="latin-1") as f:
        for rec in csv.reader(f):
            if len(rec) < 30 or not rec[0].strip().isdigit():
                continue
            st_ = rec[1].strip().zfill(2)
            year, geoid = int(rec[0][:4]), st_ + rec[2].strip().zfill(3)
            # masked states (D-157) and sealed county-years (D-087) are dropped before any value is read
            if st_ == "09" or st_ in MASKED or is_sealed(geoid, year):
                continue
            est = sum(int(rec[i] or 0) for i in EST_UNITS)
            rep = sum(int(rec[i] or 0) for i in REP_UNITS)
            out.append({"geoid": geoid, "year": year, "units_estimated": est, "units_reported": rep,
                        "imputed_share": (1 - rep / est) if est > 0 else 0.0})
    return out


def reporting_table() -> pl.DataFrame:
    rows = [r for p in sorted(RAW.glob("co*a.txt")) for r in parse(p)]
    if not rows:
        raise SystemExit(f"no county files in {RAW}")
    return pl.DataFrame(rows)


def stable(meta: dict[tuple[str, int], tuple[int, int, float]], g: str, origin: int, zero_years_ok: bool = False, anchor_only: bool = False) -> bool | None:
    """True: stable and low-imputation in every year origin-2 .. origin+5 (as registered: imputed share <= 5% and
    reported units > 0 every year); False: not; None: no reporting metadata (Connecticut, missing years)."""
    window = [meta.get((g, y)) for y in range(origin - 2, origin + (1 if anchor_only else 6))]
    if any(m is None for m in window):
        return None
    return all(sh <= LOW_IMPUTATION and (rep > 0 or (zero_years_ok and est == 0)) for est, rep, sh in window)


def size_band(r: dict) -> str:
    x = (r.get("last3") or 0) / 5
    return "under_10_a_year" if x < 10 else "10_to_100" if x < 100 else "100_to_1000" if x < 1000 else "1000_plus"


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def clustered_se(d: list[float], g: list[str]) -> float:
    n, mu = len(d), sum(d) / len(d)
    sums: dict[str, float] = defaultdict(float)
    for x, k in zip(d, g):
        sums[k] += x - mu
    G = len(sums)
    return math.sqrt(G / (G - 1) * sum(s * s for s in sums.values())) / n if G > 1 else float("nan")


def decompose(rows: list[dict]) -> dict:
    """Log error split into the state-origin mean (common component) and the county residual within it."""
    if len(rows) < 10:
        return {"n": len(rows)}
    e = [le(r["a"], r["m"]) for r in rows]
    by: dict[tuple, list[float]] = defaultdict(list)
    for r, x in zip(rows, e):
        by[(r["s"], r["o"])].append(x)
    common = {k: sum(v) / len(v) for k, v in by.items()}
    c = [common[(r["s"], r["o"])] for r in rows]
    w = [x - y for x, y in zip(e, c)]
    var = lambda xs: sum(x * x for x in xs) / len(xs)
    tot = var(e)
    cov = sum(r["p10"] <= r["a"] <= r["p90"] for r in rows) / len(rows)
    return {"n": len(rows), "states": len({r["s"] for r in rows}), "counties": len({r["g"] for r in rows}),
            "median_log_error": round(st.median(e), 4), "mean_abs_log_error": round(sum(map(abs, e)) / len(e), 4),
            "mean_abs_log_error_se_state": round(clustered_se([abs(x) for x in e], [r["s"] for r in rows]), 4),
            # shares of the uncentred mean square: the common component includes the overall bias
            "mean_square_log_error": round(tot, 4), "state_origin_common_share_uncentred": round(var(c) / tot, 4) if tot else None,
            "within_state_county_share_uncentred": round(var(w) / tot, 4) if tot else None,
            "coverage_80": round(cov, 4)}


def band_differences(bands: dict) -> dict:
    """Stable minus other mean absolute log error per size band, SE = sqrt(se1^2 + se2^2) (independent groups of counties,
    each state-clustered); flag = stable lower by more than one SE (E-155's G1 rule). The groups share states, so the
    covariance is likely positive and this SE likely overstated: conservative for the flag."""
    out = {}
    for b, v in bands.items():
        s_, o = v["stable"], v["other"]
        if "mean_abs_log_error" not in s_ or "mean_abs_log_error" not in o:
            continue
        d = s_["mean_abs_log_error"] - o["mean_abs_log_error"]
        se = math.sqrt(s_["mean_abs_log_error_se_state"] ** 2 + o["mean_abs_log_error_se_state"] ** 2)
        out[b] = {"mae_stable_minus_other": round(d, 4), "se": round(se, 4), "in_se": round(d / se, 2) if se else None,
                  "median_log_error_stable": s_["median_log_error"], "median_log_error_other": o["median_log_error"],
                  "coverage_80_stable": s_["coverage_80"], "coverage_80_other": o["coverage_80"], "g1_flag": d < -se}
    return out


def finding(diff: dict) -> str:
    lower = [b for b, x in diff.items() if x["g1_flag"]]
    notb = [b for b, x in diff.items() if not x["g1_flag"]]
    parts = [f"{b}: {x['mae_stable_minus_other']:+} ({x['in_se']} SE)" for b, x in diff.items()]
    return (f"Stable low-imputation counties minus the others, mean absolute log error by size band: {'; '.join(parts)}. "
            + (f"Lower by more than one SE in {', '.join(lower)} (E-155's G1 flag applies there); " if lower else "Not lower by more than one SE in any band; ")
            + (f"not lower in {', '.join(notb)}." if notb else ""))


def main() -> int:
    t = reporting_table()
    OUT_TABLE.parent.mkdir(parents=True, exist_ok=True)
    t.write_parquet(OUT_TABLE)
    meta = {(g, y): (e, r, s) for g, y, e, r, s in t.select("geoid", "year", "units_estimated", "units_reported", "imputed_share").iter_rows()}
    rows = [r for r in json.loads(ROWS.read_text())["rows"] if str(r["s"]).zfill(2) not in MASKED and r.get("m") is not None]
    for r in rows:
        r["s"] = str(r["s"]).zfill(2)
    rows = [r for r in rows if not is_sealed(r["g"], r["o"] + 5)]  # belt and braces: the back-test already drops sealed county-years
    lab = {id(r): stable(meta, r["g"], r["o"]) for r in rows}
    keep = [r for r in rows if lab[id(r)] is True]
    rest = [r for r in rows if lab[id(r)] is False]
    unknown = [r for r in rows if lab[id(r)] is None]
    # national imputed share of units by year (masked states out), and around the documented changes
    nat = (t.filter(~pl.col("geoid").str.slice(0, 2).is_in(list(MASKED))).group_by("year")
           .agg(est=pl.col("units_estimated").sum(), rep=pl.col("units_reported").sum(),
                counties_any_imputed=(pl.col("imputed_share") > 0).sum(), counties=pl.len()).sort("year"))
    by_year = {int(y): {"imputed_share_of_units": round(1 - rep / est, 4) if est else None, "counties_with_any_imputation": int(a), "counties": int(n)}
               for y, est, rep, a, n in nat.iter_rows()}
    out = {"experiment": "E-155", "decision": "D-206", "role": "diagnostic (no model value changes)",
           "census_documentation": {
               "county_file_layout": {"url": "https://www2.census.gov/econ/bps/Documentation/cntyasc.pdf", "dated": "2022-02-09", "checked": "2026-10-19",
                                      "quote": "Reported Only - includes only reported data for respondents."},
               "methodology": {"url": "https://www.census.gov/construction/bps/methodology.html", "checked": "2026-10-19",
                               "changes": {"universe": "about 19,300 places 2004-2013; about 20,100 2014-2022; annually updated from January 2023",
                                           "monthly_sample": "probability sample before January 2022; redesigned January 2022",
                                           "imputation": "region-level factors before January 2025; division and large-state factors from January 2025",
                                           "revisions": "monthly data not revised except U.S. and regions; annual data replace monthly where both exist"}}},
           "stable_rule": f"imputed share of units <= {LOW_IMPUTATION} and reported units > 0 in every year origin-2 .. origin+5",
           "masked_states": "left out of every figure (D-157)",
           "imputed_share_by_year": by_year,
           "note_2003": "the 2003 county file's Reported Only columns equal its estimates in every row, so 2003 carries no imputation information (no back-test window here uses it: origins 2010-2019 read 2008-2024)",
           "finding": None,  # computed below from the per-band differences
           "all_counties": decompose(rows), "stable_low_imputation": decompose(keep), "other_counties": decompose(rest),
           "no_reporting_metadata": {"n": len(unknown), "note": "Connecticut and county-years without a county-file row: left out of both groups"},
           # size-matched: the stable subset leans to small single-jurisdiction counties, so compare within size bands
           # (the anchor's annual level at the origin, last-3-year average, as in E-105)
           "by_size_band": {band: {"stable": decompose([r for r in keep if size_band(r) == band]), "other": decompose([r for r in rest if size_band(r) == band])}
                            for band in ("under_10_a_year", "10_to_100", "100_to_1000", "1000_plus")},
           "by_origin": {str(o): {"all": decompose([r for r in rows if r["o"] == o]), "stable": decompose([r for r in keep if r["o"] == o])}
                         for o in sorted({r["o"] for r in rows})}}
    out["by_size_band_difference"] = band_differences(out["by_size_band"])
    # Sensitivity (not registered): the registered rule needs reported units > 0 every year, so it also drops counties
    # with a year of no permits at all, which mixes "reports throughout" with "builds every year" in small counties.
    keep2 = [r for r in rows if stable(meta, r["g"], r["o"], zero_years_ok=True) is True]
    rest2 = [r for r in rows if stable(meta, r["g"], r["o"], zero_years_ok=True) is False]
    out["sensitivity_zero_permit_years_allowed"] = {"rule": "as registered, but a year with no permits estimated (estimate 0) counts as reported",
        "by_size_band_difference": band_differences({band: {"stable": decompose([r for r in keep2 if size_band(r) == band]), "other": decompose([r for r in rest2 if size_band(r) == band])}
                                                    for band in ("under_10_a_year", "10_to_100", "100_to_1000", "1000_plus")})}
    out["finding_sensitivity"] = finding(out["sensitivity_zero_permit_years_allowed"]["by_size_band_difference"])
    # Sensitivity (not registered): the registered rule reads the outcome years too (reported units > 0 there forces
    # actual > 0), so it selects on the outcome. Applying it to the anchor window (origin-2 .. origin) only does not.
    keep3 = [r for r in rows if stable(meta, r["g"], r["o"], anchor_only=True) is True]
    rest3 = [r for r in rows if stable(meta, r["g"], r["o"], anchor_only=True) is False]
    out["sensitivity_anchor_window_only"] = {"rule": "as registered, applied to origin-2 .. origin only (no outcome-year condition)",
        "by_size_band_difference": band_differences({band: {"stable": decompose([r for r in keep3 if size_band(r) == band]), "other": decompose([r for r in rest3 if size_band(r) == band])}
                                                    for band in ("under_10_a_year", "10_to_100", "100_to_1000", "1000_plus")})}
    out["finding_anchor_window_only"] = finding(out["sensitivity_anchor_window_only"]["by_size_band_difference"])
    keep4 = [r for r in rows if stable(meta, r["g"], r["o"], zero_years_ok=True, anchor_only=True) is True]
    rest4 = [r for r in rows if stable(meta, r["g"], r["o"], zero_years_ok=True, anchor_only=True) is False]
    out["sensitivity_imputation_only"] = {"rule": "anchor window only and zero-permit years allowed: the split rests on imputed share alone",
        "by_size_band_difference": band_differences({band: {"stable": decompose([r for r in keep4 if size_band(r) == band]), "other": decompose([r for r in rest4 if size_band(r) == band])}
                                                    for band in ("under_10_a_year", "10_to_100", "100_to_1000", "1000_plus")})}
    out["finding_imputation_only"] = finding(out["sensitivity_imputation_only"]["by_size_band_difference"])
    out["selection_note"] = ("The registered rule conditions on the outcome window: reported units > 0 in origin+1 .. origin+5 forces actual > 0 and "
                             "drops the zero-outcome counties, whose log errors are largest, so its small-county gap is selection on the outcome, "
                             "not attributable to imputation; requiring permits in every anchor year also selects on activity. The imputation-only split "
                             "(anchor window, zero-permit years allowed) is the one that bears on imputation.")
    out["finding"] = finding(out["by_size_band_difference"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("all_counties", "stable_low_imputation", "other_counties")}, indent=1))
    return 0


# ---- E-200 C3: imputed permits (D-441; moved here from pipeline/e200_ranges.py by D-462, unchanged) --------------------
IMPUTED_OUT = ROOT / "validation/e200/imputed_permits.json"


def county_year(year: int) -> dict[str, tuple[float, float]]:
    """{geoid: (estimated units, reported-only units)} through parse, which drops Connecticut, the four left-out states and
    sealed county-years (pipeline/sealed.py is_sealed) before any value is read."""
    return {r["geoid"]: (float(r["units_estimated"]), float(r["units_reported"])) for r in parse(RAW / f"co{year}a.txt")}


def imputed(last: int) -> int:
    """Each county's imputed share of its anchor-year permits (the last three data years), flagged above 5%, and each
    state's point level (5 x mean of the last three years) on estimates and on reported-only units. Report only: no model
    value changes. Writes validation/e200/imputed_permits.json (read by cli/run.ts as a flag)."""
    import hashlib
    years = [last - 2, last - 1, last]
    tabs = {y: county_year(y) for y in years}
    by_state: dict = defaultdict(lambda: {"est": 0.0, "rep": 0.0, "counties": 0, "flagged": 0})
    counties = {}
    for g in sorted(set().union(*[t.keys() for t in tabs.values()])):
        st_ = g[:2]
        if st_ in MASKED:
            continue
        e = sum(tabs[y].get(g, (0, 0))[0] for y in years)
        r = sum(tabs[y].get(g, (0, 0))[1] for y in years)
        share = (1 - r / e) if e > 0 else 0.0
        flag = share > LOW_IMPUTATION
        counties[g] = {"est_units_3y": round(e), "reported_units_3y": round(r), "imputed_share": round(share, 4), "flag": flag}
        b = by_state[st_]
        b["est"] += e
        b["rep"] += r
        b["counties"] += 1
        b["flagged"] += int(flag)
    states = {}
    for st_, b in sorted(by_state.items()):
        lev_e, lev_r = 5 * b["est"] / 3, 5 * b["rep"] / 3
        states[st_] = {"counties": b["counties"], "counties_flagged": b["flagged"],
                       "imputed_share_of_anchor_units": round(1 - b["rep"] / b["est"], 4) if b["est"] > 0 else None,
                       "point_level_estimates": round(lev_e), "point_level_reported_only": round(lev_r),
                       "change_if_imputed_left_out": round(lev_r / lev_e - 1, 4) if lev_e > 0 else None}
    out = {"experiment": "E-200", "decision": "D-441", "change": "C3_imputed_permits", "role": "report only: no model value changes",
           "anchor_years": years, "flag_rule": f"imputed share of the county's anchor-year units above {LOW_IMPUTATION:.0%} (E-155 threshold)",
           "imputed_share": "1 - reported only / estimates with imputation, units of all sizes, summed over the anchor years",
           "test": "each state's freeze-5 point level (5 x mean of the last three years) on estimates against the same on reported-only units; the change is the most the anchor could move if every imputed unit were left out",
           "why_no_widening": "E-155 (D-206; validation/g0/e155_bps_stable_subset.json, imputation-only split): counties with little imputation had no lower back-test error in any size band, so no rule-based widening follows from imputation",
           "left_out": "Washington, North Carolina, Michigan, Montana; sealed county-years; Connecticut planning regions have no county reported column (absent from the county files' current codes)",
           "sources": {str(y): {"file": f"data/raw/census_bps_county/co{y}a.txt", "sha256": hashlib.sha256((RAW / f"co{y}a.txt").read_bytes()).hexdigest()} for y in years},
           "national": {"counties": len(counties), "counties_flagged": sum(c["flag"] for c in counties.values()),
                        "imputed_share_of_anchor_units": round(1 - sum(c["reported_units_3y"] for c in counties.values()) / max(1, sum(c["est_units_3y"] for c in counties.values())), 4)},
           "states": states, "counties": counties}
    IMPUTED_OUT.parent.mkdir(parents=True, exist_ok=True)
    IMPUTED_OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"national": out["national"], **{k: states[k] for k in ("42", "33", "20", "40", "18") if k in states}}, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["imputed"]:  # D-462: E-200 C3, the imputed-permit flags (validation/e200/imputed_permits.json)
        _last = int(sys.argv[sys.argv.index("--last-data-year") + 1]) if "--last-data-year" in sys.argv else 2025
        raise SystemExit(imputed(_last))
    raise SystemExit(main())
