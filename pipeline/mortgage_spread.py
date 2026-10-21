"""Mortgage rate minus the 10-year Treasury yield, derived from FHFA's National Mortgage Database (D-252; Paul 2026-10-21).

What:   The spread the value gap (assumptions/value_gap.yaml vg_mortgage_spread_over_10y) and the T1 owner channel
        (turbo/assumptions/t1_judgment.yaml t1_owner_mortgage_spread) add to the run's 10-year Treasury yield.
          rate     NMDB new residential mortgage statistics, national, quarterly: AVE_INTRATE (average contract rate at
                   origination) for "All Mortgages (Home Purchase)", the market E-129 already uses. NMDB publishes no
                   rate by loan term: the average covers 30-year and 15-year fixed-rate loans and adjustable-rate loans
                   together (their shares, PCT_TERM_FRM_30, PCT_TERM_FRM_15 and PCT_ARM, are recorded beside each quarter).
          yield    Treasury daily par yield curve, 10-year (data/raw/treasury_daily_yields; the constant-maturity yields
                   the Federal Reserve's H.15 release repeats), averaged over the trading days of the same quarter.
          spread   rate - yield, percentage points, every quarter 2000Q1 through the last NMDB quarter (the window the
                   parameter used before; 1998-1999 are in the file and are not used).
Rule:   min = 5th percentile, mode = median, max = 95th percentile of the quarterly spreads, each rounded to 0.1 point
        (half up); the central value is the mode. Percentiles by linear interpolation between order statistics
        (Hyndman-Fan type 7). The T1 owner spread takes the same three numbers in decimal form.
Coverage: every year the model adds the spread to a Treasury yield must lie inside the NMDB quarters used: production and
        T1 (the last complete Treasury year), the as-of retrocast cases (each case's last complete Treasury year) and the
        T3 origins (validation/turbo/t3_prereg.json). `derive` refuses otherwise; nothing is carried forward.
Inputs: data/raw/fhfa_nmdb_new_national_q/nmdb_new_national_q.zip (`fetch`, through pipeline.http and the source guard;
        the release archive records its date and SHA-256); data/raw/treasury_daily_yields/*.csv.
Output: validation/mortgage_spread.json (the quarterly series, statistics, rule, coverage and file checksums).
Usage:  uv run python -m pipeline.mortgage_spread fetch
        uv run python -m pipeline.mortgage_spread derive
        uv run python -m pipeline.mortgage_spread check     # the two parameters match the committed derivation (no data)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import math
import statistics
import sys
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ID = "fhfa_nmdb_new_national_q"
URL = "https://www.fhfa.gov/document/d/nmdb/nmdb-new-mortgage-statistics-national-census-areas-quarterly.zip"
RAW = ROOT / "data/raw" / SOURCE_ID / "nmdb_new_national_q.zip"
TREASURY = ROOT / "data/raw/treasury_daily_yields"
OUT = ROOT / "validation/mortgage_spread.json"
VG = ROOT / "assumptions/value_gap.yaml"
T1 = ROOT / "turbo/assumptions/t1_judgment.yaml"
MARKET = "All Mortgages (Home Purchase)"
MIX = ("PCT_TERM_FRM_30", "PCT_TERM_FRM_15", "PCT_ARM")
FIRST_YEAR = 2000
MIN_DAYS = 55  # a quarter has about 62 trading days; fewer means an incomplete quarter


def pct(xs: list[float], p: float) -> float:
    """Percentile by linear interpolation between order statistics (type 7)."""
    s = sorted(xs)
    i = (len(s) - 1) * p
    lo = math.floor(i)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def r1(x: float) -> float:
    return float(Decimal(repr(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def triangular(spreads: list[float]) -> dict[str, float]:
    return {"min": r1(pct(spreads, 0.05)), "mode": r1(statistics.median(spreads)), "max": r1(pct(spreads, 0.95))}


def nmdb_quarters(path: Path) -> dict[tuple[int, int], dict[str, float]]:
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise SystemExit(f"{path.name}: expected one CSV, found {names}")
        out: dict[tuple[int, int], dict[str, float]] = {}
        with z.open(names[0]) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline="")):
                if r["GEOLEVEL"] != "National" or r["MARKET"] != MARKET or r["SERIESID"] not in ("AVE_INTRATE", *MIX):
                    continue
                if r["SUPPRESSED"] != "0" or not r["VALUE1"]:
                    continue
                out.setdefault((int(r["YEAR"]), int(r["QUARTER"])), {})[r["SERIESID"]] = float(r["VALUE1"])
        return out


def treasury_quarters(folder: Path) -> dict[tuple[int, int], tuple[float, int]]:
    days: dict[tuple[int, int], list[float]] = {}
    seen: set[str] = set()
    for p in sorted(folder.glob("daily_treasury_yield_curve_*.csv")):
        with p.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                d, v = r.get("Date"), (r.get("10 Yr") or "").strip()
                if not d or d in seen or v in ("", "N/A"):
                    continue
                seen.add(d)
                day = dt.datetime.strptime(d, "%m/%d/%Y").date()
                days.setdefault((day.year, (day.month - 1) // 3 + 1), []).append(float(v))
    return {k: (sum(v) / len(v), len(v)) for k, v in days.items()}


def treasury_files(y0: int, y1: int) -> list[dict]:
    """The yearly Treasury files the window reads, with SHA-256 and their release-archive download dates."""
    from pipeline import release_archive
    from pipeline.http import sha256_of
    rel = release_archive.load()["releases"]
    out = []
    for y in range(y0, y1 + 1):
        p = TREASURY / f"daily_treasury_yield_curve_{y}.csv"
        sha = sha256_of(p)
        dates = sorted({r.get("download_date") or "unknown" for r in rel if r["source_id"] == "treasury_daily_yields" and r["sha256"] == sha})
        out.append({"file": p.name, "sha256": sha, "archived_download_dates": dates})
    return out


def model_years() -> dict[str, list[int] | int]:
    """Years whose 10-year Treasury yield the spread is added to (the last complete Treasury year of each run)."""
    import polars as pl

    def last_full(p: Path) -> int:
        t = pl.read_parquet(p).filter(~pl.col("partial_year") & pl.col("ust_10y_pct").is_not_null())
        return int(t["year"].max())

    asof = {d.name: last_full(d / "treasury_yields_annual.parquet")
            for d in sorted((ROOT / "data/asof").iterdir()) if (d / "treasury_yields_annual.parquet").exists()}
    t3 = json.loads((ROOT / "validation/turbo/t3_prereg.json").read_text())["national"]["origins"]
    return {"production_and_t1": last_full(ROOT / "data/processed/treasury_yields_annual.parquet"),
            "asof_cases": asof, "t3_origins": sorted(int(o) for o in t3)}


def cmd_fetch() -> None:
    from pipeline.http import download
    info = download(URL, RAW)
    print(json.dumps({k: info[k] for k in ("bytes", "sha256")}))


def cmd_derive() -> None:
    from pipeline.http import sha256_of
    from pipeline import release_archive
    nm = nmdb_quarters(RAW)
    tq = treasury_quarters(TREASURY)
    rows = []
    for (y, q) in sorted(nm):
        if y < FIRST_YEAR or "AVE_INTRATE" not in nm[(y, q)]:
            continue
        if (y, q) not in tq or tq[(y, q)][1] < MIN_DAYS:
            raise SystemExit(f"{y}Q{q}: no complete quarter of Treasury yields")
        rate, (ust, n) = nm[(y, q)]["AVE_INTRATE"], tq[(y, q)]
        rows.append({"year": y, "quarter": q, "nmdb_rate_pct": rate, "ust_10y_pct": round(ust, 4), "trading_days": n,
                     "spread_pp": round(rate - ust, 4), **{k.lower(): nm[(y, q)].get(k) for k in MIX}})
    first, last = (rows[0]["year"], rows[0]["quarter"]), (rows[-1]["year"], rows[-1]["quarter"])
    expected = [(y, q) for y in range(first[0], last[0] + 1) for q in range(1, 5) if first <= (y, q) <= last]
    if [(r["year"], r["quarter"]) for r in rows] != expected:
        raise SystemExit("NMDB quarters are not consecutive")
    years = model_years()
    used = sorted({years["production_and_t1"], *years["asof_cases"].values(), *years["t3_origins"]})
    if first != (FIRST_YEAR, 1):
        raise SystemExit(f"NMDB window starts {first[0]}Q{first[1]}, not {FIRST_YEAR}Q1")
    full_last = last[0] if last[1] == 4 else last[0] - 1  # a year counts as covered only with all four quarters
    outside = [y for y in used if not (first[0] <= y <= full_last)]
    if outside:
        raise SystemExit(f"NMDB ({first[0]}Q{first[1]}-{last[0]}Q{last[1]}) does not cover model years {outside}; stop and report (no carry-forward)")
    s = [r["spread_pp"] for r in rows]
    peak = max(rows, key=lambda r: r["spread_pp"])
    stats = {"quarters": len(s), "mean": round(statistics.mean(s), 2), "median": round(statistics.median(s), 2),
             "p05": round(pct(s, 0.05), 2), "p95": round(pct(s, 0.95), 2),
             "peak": {"quarter": f"{peak['year']}Q{peak['quarter']}", "spread_pp": round(peak["spread_pp"], 2)},
             "last_four_quarters": [{"quarter": f"{r['year']}Q{r['quarter']}", "spread_pp": round(r["spread_pp"], 2)} for r in rows[-4:]]}
    tri = triangular(s)
    rel = [r for r in release_archive.load()["releases"] if r["source_id"] == SOURCE_ID]
    sha = sha256_of(RAW)
    match = [r for r in rel if r["sha256"] == sha]
    if not match:
        raise SystemExit(f"{RAW.name}: not in the release archive; run `fetch` (pipeline.http archives every download)")
    with zipfile.ZipFile(RAW) as z:
        inner = next(i for i in z.infolist() if i.filename.lower().endswith(".csv"))
    doc = {
        "description": "Mortgage rate minus the 10-year Treasury yield, re-derived from FHFA's National Mortgage Database (D-252). "
                       "Method and rule: pipeline/mortgage_spread.py.",
        "decision": "D-252",
        "rate_series": {"source": "FHFA National Mortgage Database, new residential mortgage statistics, national, quarterly",
                        "series": "AVE_INTRATE (average contract interest rate at origination)", "market": MARKET,
                        "note": "NMDB publishes no rate by loan term: the average includes 30-year and 15-year fixed-rate and adjustable-rate loans (shares per quarter below).",
                        "url": URL, "file": RAW.name, "sha256": sha, "bytes": RAW.stat().st_size,
                        "csv_in_zip": inner.filename, "csv_date_in_zip": dt.datetime(*inner.date_time).date().isoformat(),
                        "archive": [{k: r.get(k) for k in ("download_date", "archive_path", "sha256", "publisher_last_modified", "checks")} for r in match],
                        "first_quarter_in_file": f"{min(nm)[0]}Q{min(nm)[1]}", "last_quarter_in_file": f"{max(nm)[0]}Q{max(nm)[1]}",
                        "license": "Public domain (U.S. Government work, 17 U.S.C. 105)"},
        "yield_series": {"source": "U.S. Treasury daily par yield curve rates, 10-year (the constant-maturity yields of the Federal Reserve's H.15 release)",
                         "folder": "data/raw/treasury_daily_yields", "frequency": "mean of the quarter's trading days",
                         "files": treasury_files(first[0], last[0]),
                         "license": "Public domain (U.S. Government work)"},
        "window": {"first": f"{first[0]}Q{first[1]}", "last": f"{last[0]}Q{last[1]}"},
        "coverage": {"model_years": years, "years_used": used, "covered": True,
                     "note": "The current calendar year's Treasury average is partial and no run uses it (every reader takes the last complete year); "
                             "no quarter is carried forward. The spread is one pooled 2000-2025 constant, not a real-time value as of each "
                             "retrocast or T3 origin (those runs use quarters published after their origins, as the old value did)."},
        "precision": "NMDB publishes AVE_INTRATE to 0.1 point (max_decimals_in_rate), so each quarter's spread carries up to 0.05 point of "
                     "rounding. The median (2.04) lies 0.01 below the 2.05 cut that would round the central value to 2.1: the rule gives 2.0, "
                     "and 2.1 is within the input's precision. Stated as a limit (docs/DISCLOSURES.md, D-252).",
        "max_decimals_in_rate": max(len(repr(r["nmdb_rate_pct"]).split(".")[1]) if "." in repr(r["nmdb_rate_pct"]) else 0 for r in rows),
        "statistics_pp": stats,
        "rule": "min = 5th percentile, mode = median, max = 95th percentile of the quarterly spreads, each rounded to 0.1 point (half up); "
                "central value = mode; percentiles by linear interpolation (type 7). T1 owner spread: the same numbers in decimal form.",
        "triangular_pp": tri,
        "previous_pp": {"min": 1.5, "mode": 1.8, "max": 2.6, "note": "derived from a restricted survey series (withdrawn, D-252)"},
        "quarters": rows,
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({"window": doc["window"], "statistics_pp": {k: v for k, v in stats.items() if k != "last_four_quarters"}, "triangular_pp": tri, "years_used": used}))


def check() -> list[str]:
    """Problems: either parameter differs from the committed derivation."""
    tri = json.loads(OUT.read_text())["triangular_pp"]
    bad = []
    for path, pid, scale in ((VG, "vg_mortgage_spread_over_10y", 1.0), (T1, "t1_owner_mortgage_spread", 0.01)):
        p = next((x for x in yaml.safe_load(path.read_text())["parameters"] if x["id"] == pid), None)
        if p is None:
            bad.append(f"{path.relative_to(ROOT)}: {pid} missing")
            continue
        want = {k: round(v * scale, 4) for k, v in tri.items()}
        d = p["distribution"]
        got = {k: round(float(d[k]), 4) for k in ("min", "mode", "max")}
        if d.get("type") != "triangular" or got != want or round(float(p["value"]), 4) != want["mode"]:
            bad.append(f"{path.relative_to(ROOT)} {pid}: {got} (value {p['value']}) != {want}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fetch", "derive", "check"])
    a = ap.parse_args()
    if a.cmd == "fetch":
        cmd_fetch()
    elif a.cmd == "derive":
        cmd_derive()
    else:
        bad = check()
        print("\n".join(bad) or "ok: both parameters match validation/mortgage_spread.json")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
