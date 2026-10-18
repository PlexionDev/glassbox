"""E-138 (D-178): a "builder rule" benchmark for the scorecard (Paul, 2026-10-18). No model change.

What:   The rule: permits fall the year after a large rise in mortgage rates. As a benchmark for the five-year totals
        of the back-test (cli/baseline-backtest.ts --builder-rule):
            builder(o) = last year's permits x 5 x (1 - r)   if  rate(o) - rate(o - 1) >= c   (a large rise in year o)
                       = last year's permits x 5              otherwise (the same as last1),
        where o is the start year (the last permit year known), rate(y) the national average contract rate on
        conventional single-family purchase mortgages (FHFA Monthly Interest Rate Survey, MIRS), and the cut, once
        triggered, is kept for all five years (the benchmark stays flat, as last1 does). One rule everywhere: every
        county and state gets the same national factor.
Fit:    c and r are fixed by a simple out-of-sample fit that never touches the back-test: national permits (Census
        Building Permits Survey, annual totals, permits_cust.xls) and MIRS annual rates, years 1963-2004 only. For each
        y in 1964-2003, the rule's own claim, the year after: error = log(P(y + 1) / (P(y) x (1 - r I[rate(y) - rate(y - 1)
        >= c]))); (c, r) minimise the mean absolute error on the grid c = 0.25, 0.50, ..., 2.00 points, r = 0.00, 0.05,
        ..., 0.50 (ties: the smaller r, then the larger c). Every fitted outcome year is 2004 or earlier; the back-test's
        outcome years start in 2006 (start years 2005-2019), so no outcome it scores enters the fit.
Rates:  MIRS Table 9 (annual national averages, all homes, contract rate, 1963-2018) for every start year up to 2018.
        Start year 2019: MIRS ended in 2019 (final survey May 2019); Table 17 (monthly) runs to April 2019, so the 2019
        change is mean(Jan-Apr 2019) - mean(Jan-Apr 2018) from Table 17 (same survey, same months). Real time: the
        annual average of year o is public early in o + 1 (monthly survey), before the information date (1 June o + 1,
        when county permits for o are public). MIRS figures are not revised once published; the files are the final
        vintage (no archived vintages exist). Freddie Mac PMMS is not used (its terms bar automated access and
        redistribution; see E-129). FHFA and Census files are U.S. Government works (public domain, 17 U.S.C. 105).
Inputs: outputs/e138/raw/ (`fetch`; SHA-256 in validation/experiments/e138/provenance.json).
Output: validation/builder_rule.json (the frozen definition the back-test reads), validation/experiments/e138/fit.json.
Usage:  uv run python -m pipeline.e138_builder_rule fetch
        uv run python -m pipeline.e138_builder_rule fit
        uv run python -m pipeline.e138_builder_rule compare   # after the benchmark-table run, the full-cycle run and make humming
Compare: model vs the builder rule from validation/baseline_benchmarks_builder.json (E-058 start years; humming criteria 2-3) and
        from outputs/e138/full_cycle.json (start years 2005-2019, reported only; cli/baseline-backtest.ts with
        --statewide-pairs --builder-rule), pooled figures only -> validation/experiments/e138/result.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

from adapters.national.xls_biff8 import read as read_xls
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "outputs/e138/raw"
VAL = ROOT / "validation/experiments/e138"
RULE = ROOT / "validation/builder_rule.json"
FIT_YEARS = list(range(1964, 2004))  # y; the outcome year y + 1 runs 1965-2004
START_YEARS = list(range(2005, 2020))
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
C_GRID = [round(0.25 * i, 2) for i in range(1, 9)]
R_GRID = [round(0.05 * i, 2) for i in range(11)]
TERMS = ("Checked 2026-10-18. FHFA (a federal agency) and the Census Bureau publish these files as U.S. Government works "
         "(17 U.S.C. 105), public domain, keyless; no dataset-specific terms on the MIRS page; Census open-data policy "
         "https://www.census.gov/about/policies/open-gov/open-data.html")
SOURCES = [
    {"id": "fhfa_mirs_table9", "name": "MIRS Table 9: terms on conventional single-family mortgages, annual national averages, all homes (1963-2018)",
     "publisher": "Federal Housing Finance Agency", "url": "https://www.fhfa.gov/sites/default/files/Table9-2018-by-Year.xls", "file": "mirs_table9.xls"},
    {"id": "fhfa_mirs_table17", "name": "MIRS Table 17: terms on conventional single-family mortgages, monthly national averages, all homes (1973-2019)",
     "publisher": "Federal Housing Finance Agency", "url": "https://www.fhfa.gov/sites/default/files/Table17-2019-by-Month.xls", "file": "mirs_table17.xls"},
    {"id": "census_bps_national_annual", "name": "New privately owned housing units authorized by building permits, annual, United States (1959-)",
     "publisher": "U.S. Census Bureau", "url": "https://www.census.gov/construction/nrc/xls/permits_cust.xls", "file": "permits_cust.xls"},
]
for s in SOURCES:
    s.update({"license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": "https://www.fhfa.gov/data/mirs" if "fhfa" in s["id"]
              else "https://www.census.gov/construction/bps/", "terms_note": TERMS})


def cmd_fetch() -> None:
    log = []
    for s in SOURCES:
        dest = RAW / s["file"]
        r = download(s["url"], dest)
        log.append({**s, **r, "accessed": dt.date.today().isoformat()})
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "provenance.json").write_text(json.dumps({
        "description": "E-138 raw files (outputs/e138/raw/, git-ignored; re-fetch with `uv run python -m pipeline.e138_builder_rule fetch`)",
        "not_used": "Freddie Mac PMMS: its terms bar automated access and redistribution without a written license (checked for E-129, 2026-10-17)",
        "files": log}, indent=1) + "\n")
    print(json.dumps([(r["file"], r["bytes"], r["sha256"][:16]) for r in log]))


def _check() -> None:
    prov = json.loads((VAL / "provenance.json").read_text())
    for r in prov["files"]:
        if sha256_of(RAW / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: SHA-256 differs from validation/experiments/e138/provenance.json")


def _rows(path: Path) -> dict[int, dict[int, object]]:
    rows: dict[int, dict[int, object]] = {}
    for sheet in read_xls(path).values():
        for (r, c), v in sheet.items():
            rows.setdefault(r, {})[c] = v
        break  # first sheet
    return rows


def annual_rates() -> dict[int, float]:
    rows = _rows(RAW / "mirs_table9.xls")
    out = {int(r[0]): float(r[1]) for r in rows.values() if isinstance(r.get(0), float) and isinstance(r.get(1), float)}
    if min(out) != 1963 or max(out) != 2018 or len(out) != 56:
        raise SystemExit(f"MIRS Table 9: expected 1963-2018, got {min(out)}-{max(out)} ({len(out)} years)")
    return out


def monthly_rates() -> dict[tuple[int, int], float]:
    rows = _rows(RAW / "mirs_table17.xls")
    return {(int(r[0]), int(r[1])): float(r[2]) for r in rows.values()
            if isinstance(r.get(0), float) and isinstance(r.get(1), float) and isinstance(r.get(2), float)}


def national_permits() -> dict[int, float]:
    rows = read_xls(RAW / "permits_cust.xls")["Permits Annual"]
    by: dict[int, dict[int, object]] = {}
    for (r, c), v in rows.items():
        by.setdefault(r, {})[c] = v
    out = {}
    for r in by.values():
        y, tot = r.get(1), r.get(2)
        if isinstance(tot, float) and y is not None:
            # '19591' etc.: the year with a footnote marker 1 appended (1959-1964 rows)
            ys = str(y).split(".")[0]
            out[int(ys[:4])] = tot * 1000.0
    if min(out) != 1959 or any(y not in out for y in range(1959, 2005)):
        raise SystemExit("permits_cust.xls: annual totals 1959-2004 not all found")
    return out


def rate_changes() -> dict[int, dict]:
    a, m = annual_rates(), monthly_rates()
    ch = {y: {"change": round(a[y] - a[y - 1], 4), "source": "MIRS Table 9 annual contract rate, y minus y - 1"} for y in range(1964, 2019)}
    months = [1, 2, 3, 4]
    if not all((y, k) in m for y in (2018, 2019) for k in months):
        raise SystemExit("MIRS Table 17: January-April 2018 and 2019 needed for start year 2019")
    d = sum(m[(2019, k)] for k in months) / 4 - sum(m[(2018, k)] for k in months) / 4
    ch[2019] = {"change": round(d, 4), "source": "MIRS Table 17 monthly contract rate, mean Jan-Apr 2019 minus mean Jan-Apr 2018 (survey ended May 2019)"}
    return ch


def cmd_fit() -> None:
    _check()
    a, P, ch = annual_rates(), national_permits(), rate_changes()
    grid = []
    for c in C_GRID:
        for r in R_GRID:
            e = [abs(math.log(P[y + 1] / (P[y] * (1 - r * (ch[y]["change"] >= c))))) for y in FIT_YEARS]
            grid.append({"c": c, "r": r, "mean_abs_log_error": sum(e) / len(e), "events": sum(ch[y]["change"] >= c for y in FIT_YEARS)})
    best = min(grid, key=lambda g: (round(g["mean_abs_log_error"], 12), g["r"], -g["c"]))
    last1 = next(g for g in grid if g["r"] == 0)
    c, r = best["c"], best["r"]
    events = [y for y in FIT_YEARS if ch[y]["change"] >= c]
    trig = {str(o): ch[o]["change"] >= c for o in START_YEARS}
    rule = {
        "id": "builder", "experiment": "E-138", "decision": "D-178",
        "definition": f"builder rule: last year x 5, cut by {round(r * 100)}% when the national mortgage rate rose by at least {c} points in the last data year "
                      f"(rate(o) - rate(o - 1) >= {c}; FHFA MIRS contract rate), the cut kept for all five years; same factor for every county and state",
        "threshold_points": c, "cut": r,
        "factor_by_start_year": {str(o): round(1 - r, 4) if ch[o]["change"] >= c else 1.0 for o in sorted(ch) if o >= 1964},
        "rate_change_by_start_year": {str(o): ch[o]["change"] for o in sorted(ch)},
        "rate_sources": {"to_2018": "FHFA MIRS Table 9 (annual national averages, all homes, contract rate)",
                         "2019": ch[2019]["source"]},
        "fit": {"sample": "national permits (Census BPS annual totals) and MIRS annual rates; error log(P(y+1) / benchmark), y = 1964-2003 (outcome years 1965-2004)",
                "grid_c": C_GRID, "grid_r": R_GRID, "ties": "smaller r, then larger c",
                "mean_abs_log_error": round(best["mean_abs_log_error"], 5), "last1_mean_abs_log_error": round(last1["mean_abs_log_error"], 5),
                "events_in_fit": events},
        "inputs": json.loads((VAL / "provenance.json").read_text())["files"],
    }
    RULE.write_text(json.dumps(rule, indent=1) + "\n")
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fit.json").write_text(json.dumps({
        "description": "E-138 grid: mean absolute log error of the year-after national permit count, years 1964-2003, for every (c, r)",
        "best": best, "last1_equivalent": last1, "grid": [{**g, "mean_abs_log_error": round(g["mean_abs_log_error"], 5)} for g in grid],
        "rates_annual": a, "national_permits_thousands": {y: round(P[y] / 1000, 3) for y in sorted(P) if y <= 2004},
        "triggered_start_years_2005_2019": trig, "triggered_e058_start_years": [o for o in E058 if trig[str(o)]]}, indent=1) + "\n")
    print(json.dumps({"c": c, "r": r, "fit_mae": round(best["mean_abs_log_error"], 4), "last1_mae": round(last1["mean_abs_log_error"], 4),
                      "events": events, "triggered_2005_2019": [o for o in START_YEARS if trig[str(o)]]}))


def cmd_compare() -> None:
    bb = json.loads((ROOT / "validation/baseline_benchmarks_builder.json").read_text())
    fc = json.loads((ROOT / "outputs/e138/full_cycle.json").read_text())
    hum = {str(c["id"]): c for c in json.loads((ROOT / "validation/humming.json").read_text())["criteria"]}
    rule = json.loads(RULE.read_text())

    def pick(d: dict, statewide_pairs: bool) -> dict:
        f, v = d["all"]["forecasters"], d["all"]["vs_model"]
        out = {"county_mean_abs_log_error": {k: f[k]["mean_abs_log_error"] for k in ("model", "builder", "last1", "last3")},
               "county_interval_score_80": {k: f[k]["interval_score_80"] for k in ("model", "builder", "last1", "last3")},
               "builder_minus_model_county_mae": v["builder"]["mean_abs_log_error"],
               "builder_minus_model_county_interval_score": v["builder"]["interval_score_80"],
               "builder_identical_to_last1": v["builder"] == v["last1"] and f["builder"] == f["last1"],
               "counties_scored": d["all"]["counties"], "states": d["all"]["states"]}
        if statewide_pairs:
            out["statewide_mean_abs_log_error"] = {k: d["statewide"]["mean_abs_log_error"][k] for k in ("model", "builder", "last1", "last3")}
            out["builder_minus_model_statewide_mae"] = d["statewide"]["vs_model_mean_abs_log_error"]["builder"]
        return out
    st3 = hum["3"]["parts"][0]
    res = {"id": "E-138", "decision_record": "D-178", "rule": {k: rule[k] for k in ("definition", "threshold_points", "cut")},
           "triggered_start_years_2005_2019": [o for o in START_YEARS if rule["factor_by_start_year"][str(o)] < 1],
           "e058_start_years": {**pick(bb, False), "statewide_builder": st3["every_benchmark"].get("builder"), "statewide_model_mae": st3["model"]},
           "full_cycle_2005_2019_reported": pick(fc, True),
           "humming": {"2": {"status": hum["2"]["status"], "summary": hum["2"]["summary"]}, "3": {"status": hum["3"]["status"], "summary": hum["3"]["summary"],
                       "best_benchmark": hum["3"]["best_benchmark"]}},
           "inputs": {"validation/baseline_benchmarks_builder.json": sha256_of(ROOT / "validation/baseline_benchmarks_builder.json"),
                      "outputs/e138/full_cycle.json": sha256_of(ROOT / "outputs/e138/full_cycle.json"), "validation/builder_rule.json": sha256_of(RULE)}}
    (VAL / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "fit", "compare"])
    {"fetch": cmd_fetch, "fit": cmd_fit, "compare": cmd_compare}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
