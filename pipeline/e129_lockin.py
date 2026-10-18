"""E-129 (D-162): mortgage rate lock-in as a state-level driver (pre-registered with this code; feasibility first).

What:   Measure. For state s and year y, lock-in L_s(y) = share of outstanding first-lien mortgages (NMDB "All
        Mortgages", count-weighted VALUE1, end of Q4) whose contract rate is below the market rate m(y):
          buckets  NMDB outstanding statistics by state: PCT_INTRATE_LT_3, _3_4, _4_5, _5_6, _GE_6 (percent);
          market   m(y) = NMDB new-mortgage statistics, national, "All Mortgages (Home Purchase)", AVE_INTRATE, Q4 of y
                   (contract rate on new purchase loans; federal, same database);
          share    L = sum of buckets wholly below m + the bucket containing m times (m - lower edge) / width (rates
                   spread evenly inside a bucket; the < 3% bucket spans 2-3%, the >= 6% bucket 6-8%: judgment, fixed).
                   L is sensitive to these two spans exactly when m falls inside them (2020-2021 below 3%, 2022-2025
                   at or above 6%); none of the 2013-2019 years the feasibility step looks at is affected.
        National L(y) uses the national outstanding file the same way (cross-check).
Vintages: NMDB outstanding statistics begin 2013Q1 (national and state; checked in the files) and the latest two
        quarters are preliminary. Only the current file is published (no archived vintage), so the measure for a
        forecast whose last permit year is o uses Q4 of o - 1 (one extra year; the same conservative substitute as
        E-121). Lenient alternative, reported only: Q4 of o (public about three months later, before 1 June o + 1).
        No earlier year is filled in or modelled.
Channels (each tested alone; registered in validation/experiments.json E-129):
        (a) new-construction demand: annual log drift g = beta x_s on each county's draws, x_s = L_s(o - 1) minus its
            mean over the state's informed start years, through cli/baseline-backtest.ts --cycle-drift (E-121 path);
            beta partially pooled from region to national (k = 2000 county rows), fitted leave-state-out on start
            years whose windows do not overlap; cycle_rules gate.
        (b) slower resales and older-owner releases: release rates times exp(-gamma x), x = L_s(a - 1) minus its mean, a the window's first year (as known then),
            in pipeline/release_backtest.py (D-062 layer); gate on validation/release_validation_states.json.
        FEASIBILITY (registered stop rule, run before any fit, back-test or outcome): see `feasibility` below. If a
        channel fails, it stops there: no fit, no back-test, no outcome is read for it.
Inputs: outputs/e129/raw/ (`fetch`; SHA-256 in validation/experiments/e129/provenance.json).
Output: validation/experiments/e129/{provenance,signal,feasibility}.json.
Usage:  uv run python -m pipeline.e129_lockin fetch         # NMDB outstanding (states, national), new mortgages (R7)
        uv run python -m pipeline.e129_lockin signal        # L_s(y) 2013-2025 -> signal.json
        uv run python -m pipeline.e129_lockin feasibility   # registered coverage rule -> feasibility.json
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import statistics as st
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e129"
RAW = OUT / "raw"
VAL = ROOT / "validation/experiments/e129"
ORIGINS = list(range(2005, 2020))  # cycle_rules back-test start years
BUST = list(range(2005, 2010))
LAG = 1  # registered: start year o uses Q4 of o - 1
H = 5
# Release validation rows (D-062): one decennial window, owners followed 2010 -> 2020.
RELEASE_WINDOWS = [(2010, 2020)]
RELEASE_STATES = {"validation": ["AZ", "FL", "MN", "OH"], "tuning": ["NH", "PA"]}
# Registered feasibility thresholds (fixed before the signal was built into a test).
MIN_INFORMED_ORIGINS = 10   # (a) of the 15 start years 2005-2019
MIN_BUST_ORIGINS = 1        # (a) the gate scores the bust (2005-2009) separately
MIN_STATE_WINDOWS = 10      # (b) validation state-windows with the window fully covered
BUCKETS = [("PCT_INTRATE_LT_3", 2.0, 3.0), ("PCT_INTRATE_3_4", 3.0, 4.0), ("PCT_INTRATE_4_5", 4.0, 5.0),
           ("PCT_INTRATE_5_6", 5.0, 6.0), ("PCT_INTRATE_GE_6", 6.0, 8.0)]
FHFA_TERMS = ("Checked 2026-10-17. No dataset-specific terms on the NMDB page; FHFA is a federal agency and its files are U.S. Government "
              "works (17 U.S.C. 105), public domain, as for FHFA HPI already in data/processed/provenance.json")
NMDB_PAGE = "https://www.fhfa.gov/data/national-mortgage-database-aggregate-statistics"
SOURCES = [
    {"id": "fhfa_nmdb_outstanding_states_q", "name": "NMDB outstanding residential mortgage statistics, states, quarterly", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/document/d/nmdb/nmdb-outstanding-mortgage-statistics-states-quarterly.zip", "file": "nmdb_outstanding_states_q.zip",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": NMDB_PAGE, "terms_note": FHFA_TERMS},
    {"id": "fhfa_nmdb_outstanding_national_q", "name": "NMDB outstanding residential mortgage statistics, national and census areas, quarterly", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/document/d/nmdb/nmdb-outstanding-mortgage-statistics-national-census-areas-quarterly.zip", "file": "nmdb_outstanding_national_q.zip",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": NMDB_PAGE, "terms_note": FHFA_TERMS},
    {"id": "fhfa_nmdb_new_national_q", "name": "NMDB new residential mortgage statistics, national and census areas, quarterly", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/document/d/nmdb/nmdb-new-mortgage-statistics-national-census-areas-quarterly.zip", "file": "nmdb_new_national_q.zip",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": NMDB_PAGE, "terms_note": FHFA_TERMS},
    {"id": "fhfa_nmdb_technical_notes_2026q1", "name": "NMDB aggregate statistics data dictionary and technical notes (2026Q1)", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/document/d/nmdb/nmdb-aggregate-statistics-data-dictionary-technical-notes-2026q1.pdf", "file": "nmdb_technical_notes_2026q1.pdf",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": NMDB_PAGE, "terms_note": FHFA_TERMS},
]
NOT_USED = [
    {"id": "freddie_mac_pmms", "name": "Freddie Mac Primary Mortgage Market Survey", "url": "https://www.freddiemac.com/pmms",
     "terms_url": "https://www.freddiemac.com/terms", "terms_checked": "2026-10-17 (terms last updated 2026-09-11)",
     "finding": "Freddie Mac is a government-sponsored enterprise, not a federal agency: its content is its property, not public domain. "
                "Its Terms and Conditions bar automated access to site content without express permission and bar redistributing, "
                "publishing or commercially exploiting Data or derived products without a separate written license; the PMMS page "
                "allows use 'with proper attribution' of its document but prohibits alteration. Not compatible with R7 automated "
                "acquisition and closed-source downstream use, so not used; the market rate comes from FHFA's NMDB instead.",
     "disclosure": "The PMMS page, its terms page and the historical weekly workbook were fetched once by pipeline.http while the "
                   "terms were being checked; the workbook was deleted unopened and no PMMS value enters this experiment."},
    {"id": "ice_black_knight_corelogic", "name": "ICE / Black Knight McDash, CoreLogic", "finding": "Restricted commercial data; never used (stageD rules)."},
]


# ---------------------------------------------------------------- acquisition


def cmd_fetch() -> None:
    from pipeline.http import download, sha256_of
    RAW.mkdir(parents=True, exist_ok=True)
    out = []
    for s in SOURCES:
        dest = RAW / s["file"]
        info = download(s["url"], dest)
        out.append({**s, "fetched_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "bytes": info["bytes"], "sha256": sha256_of(dest)})
    VAL.mkdir(parents=True, exist_ok=True)
    doc = {"description": "E-129 sources (downloaded by `uv run python -m pipeline.e129_lockin fetch`; files kept under outputs/e129/raw, git-ignored). "
                          "Vintage: the current files only (FHFA posts no archived NMDB vintage).",
           "sources": out, "not_used": NOT_USED}
    (VAL / "provenance.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps([{k: o[k] for k in ("id", "bytes", "sha256")} for o in out], indent=1))


def check_raw() -> None:
    from pipeline.http import sha256_of
    for s in json.loads((VAL / "provenance.json").read_text())["sources"]:
        if sha256_of(RAW / s["file"]) != s["sha256"]:
            raise SystemExit(f"{s['file']}: SHA-256 differs from validation/experiments/e129/provenance.json; run fetch and review")


def read_zip_csv(path: Path, keep) -> list[dict]:
    """Rows of the single CSV inside an NMDB zip for which keep(row) is true."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise SystemExit(f"{path.name}: expected one CSV, found {names}")
        with z.open(names[0]) as f:
            return [r for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline="")) if keep(r)]


# ---------------------------------------------------------------- measure


def share_below(buckets: dict[str, float], m: float) -> float:
    """Share (0-1) of mortgages with contract rate below m, rates spread evenly within each bucket."""
    tot = sum(buckets[b] for b, _, _ in BUCKETS)
    if tot <= 0:
        raise ValueError("empty bucket distribution")
    below = 0.0
    for b, lo, hi in BUCKETS:
        below += buckets[b] * min(1.0, max(0.0, (m - lo) / (hi - lo)))
    return below / tot


def market_rate(rows: list[dict]) -> dict[int, float]:
    m = {}
    for r in rows:
        if r["GEOLEVEL"] == "National" and r["MARKET"] == "All Mortgages (Home Purchase)" and r["SERIESID"] == "AVE_INTRATE" and r["QUARTER"] == "4" and r["SUPPRESSED"] == "0":
            m[int(r["YEAR"])] = float(r["VALUE1"])
    return m


def bucket_table(rows: list[dict], level: str, dropped: list | None = None) -> dict[tuple[str, int], dict[str, float]]:
    ids = {b for b, _, _ in BUCKETS}
    t: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for r in rows:
        if r["GEOLEVEL"] == level and r["MARKET"] == "All Mortgages" and r["SERIESID"] in ids and r["QUARTER"] == "4" and r["SUPPRESSED"] == "0" and r["VALUE1"]:
            t[(r["GEOID"], int(r["YEAR"]))][r["SERIESID"]] = float(r["VALUE1"])
    if dropped is not None:
        dropped.extend(sorted(k for k, v in t.items() if len(v) != len(ids)))
    return {k: v for k, v in t.items() if len(v) == len(ids)}


def cmd_signal() -> None:
    check_raw()
    m = market_rate(read_zip_csv(RAW / "nmdb_new_national_q.zip", lambda r: r["GEOLEVEL"] == "National" and r["SERIESID"] == "AVE_INTRATE"))
    dropped: list = []
    sb = bucket_table(read_zip_csv(RAW / "nmdb_outstanding_states_q.zip", lambda r: r["SERIESID"].startswith("PCT_INTRATE") and r["MARKET"] == "All Mortgages"), "State", dropped)
    nb = bucket_table(read_zip_csv(RAW / "nmdb_outstanding_national_q.zip", lambda r: r["SERIESID"].startswith("PCT_INTRATE") and r["GEOLEVEL"] == "National"), "National")
    years = sorted({y for _, y in sb} & set(m))
    states = sorted({s for s, _ in sb})
    by_state = {s: {str(y): round(share_below(sb[(s, y)], m[y]), 4) for y in years if (s, y) in sb} for s in states}
    national = {str(y): round(share_below(nb[k], m[y]), 4) for k in sorted(nb) for y in [k[1]] if y in m}
    doc = {"description": "E-129 lock-in L_s(y): share of outstanding mortgages (NMDB, end of Q4) with contract rate below the national "
                          "new purchase-loan contract rate (NMDB AVE_INTRATE, Q4). Inputs only (no outcome); method in pipeline/e129_lockin.py.",
           "first_year_outstanding": min(y for _, y in sb), "last_year_outstanding": max(y for _, y in sb),
           "first_year_by_state": {s: min(int(y) for y in by_state[s]) for s in states},
           "state_years_dropped_incomplete_buckets": [list(k) for k in dropped],
           "market_rate_years": [min(m), max(m)], "market_rate_q4": {str(y): m[y] for y in sorted(m)},
           "national": national, "by_state": by_state,
           "state_median_by_year": {str(y): round(st.median(by_state[s][str(y)] for s in states if str(y) in by_state[s]), 4) for y in years},
           "state_spread_p10_p90_by_year": {str(y): [round(q[0], 4), round(q[-1], 4)] for y in years
                                           for q in [st.quantiles([by_state[s][str(y)] for s in states if str(y) in by_state[s]], n=10)]}}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "signal.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: doc[k] for k in ("first_year_outstanding", "last_year_outstanding", "national", "state_median_by_year")}, indent=1))


# ---------------------------------------------------------------- feasibility (registered stop rule)


def informed_origins(first_year: int, lag: int) -> list[int]:
    return [o for o in ORIGINS if o - lag >= first_year]


def oos_folds(informed: list[int]) -> dict[int, list[int]]:
    """For each informed start year, the informed start years whose five-year windows do not overlap it."""
    return {o: [p for p in informed if abs(p - o) >= H] for o in informed}


def channel_a(first_year: int) -> dict:
    inf = informed_origins(first_year, LAG)
    folds = oos_folds(inf)
    n_bust = len([o for o in inf if o in BUST])
    n_fold = sum(bool(v) for v in folds.values())
    checks = {"F_a1_bust_start_years_informed": {"value": n_bust, "need": f">= {MIN_BUST_ORIGINS}", "pass": n_bust >= MIN_BUST_ORIGINS},
              "F_a2_start_years_informed": {"value": len(inf), "need": f">= {MIN_INFORMED_ORIGINS} of {len(ORIGINS)}", "pass": len(inf) >= MIN_INFORMED_ORIGINS},
              "F_a3_every_informed_start_year_has_a_non_overlapping_training_year": {"value": n_fold, "need": f"= {len(inf)} (and > 0)", "pass": bool(inf) and n_fold == len(inf)}}
    return {"informed_start_years_registered_lag": inf, "informed_start_years_lenient_lag0": informed_origins(first_year, 0),
            "non_overlapping_training_years": {str(k): v for k, v in folds.items()}, "checks": checks,
            "feasible": all(c["pass"] for c in checks.values())}


def channel_b(first_year: int) -> dict:
    rows = []
    for a, b in RELEASE_WINDOWS:
        need = [a - LAG]  # lock-in as known when the window starts (real time, the registered lag)
        rows.append({"window": f"{a}-{b}", "years_needed": need, "years_missing": [y for y in need if y < first_year]})
    full = [r for r in rows if not r["years_missing"]]
    sw = len(full) * len(RELEASE_STATES["validation"])
    checks = {"F_b1_release_window_fully_covered": {"value": len(full), "need": ">= 1", "pass": len(full) >= 1},
              "F_b2_validation_state_windows": {"value": sw, "need": f">= {MIN_STATE_WINDOWS}", "pass": sw >= MIN_STATE_WINDOWS}}
    return {"windows": rows, "validation_states": RELEASE_STATES["validation"], "tuning_states": RELEASE_STATES["tuning"],
            "checks": checks, "feasible": all(c["pass"] for c in checks.values())}


def cmd_feasibility() -> None:
    check_raw()
    sig = json.loads((VAL / "signal.json").read_text())
    first = max(int(sig["first_year_outstanding"]), *sig["first_year_by_state"].values())  # latest state start (all 2013 today)
    fips = {"04": "AZ", "12": "FL", "27": "MN", "39": "OH"}
    rv = json.loads((ROOT / "validation/release_validation_states.json").read_text())
    states = sorted({fips.get(st_, st_) for c in rv["cohorts"].values() for st_ in c["by_state"]})
    if states != RELEASE_STATES["validation"]:
        raise SystemExit(f"release validation states {states} differ from RELEASE_STATES {RELEASE_STATES['validation']}")
    doc = {"description": "E-129 registered feasibility step: data coverage only; no fit, back-test or outcome was run or read.",
           "first_year_outstanding": first, "lag_years": LAG,
           "channel_a_new_construction": channel_a(first), "channel_b_releases": channel_b(first)}
    doc["verdict"] = {k: ("run the registered test" if doc[c]["feasible"] else "STOP after feasibility (registered rule): no fit, back-test or outcome")
                      for k, c in (("a", "channel_a_new_construction"), ("b", "channel_b_releases"))}
    (VAL / "feasibility.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["fetch", "signal", "feasibility"])
    a = ap.parse_args()
    {"fetch": cmd_fetch, "signal": cmd_signal, "feasibility": cmd_feasibility}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
