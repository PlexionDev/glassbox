"""Retrocast harness (docs/TUNING-PROGRAM.md Stage C; D-063, D-072): as-of data, per-case refits, pre-registration, scoring.

What:   One case = validation/retrocasts/cases/<id>.json (reform, as-of date, state, optional place, the forecast
        quantity, the scoring rule, tuning or fresh label). Commands:
          build <case>   writes data/asof/<case>/: every table the model reads, as it stood on the as-of date —
                         time series cut at the last year then published (each series' own release lag), the
                         ACS 5-year release then public (sequence files before 2021), 2010 tract counts, and for a
                         city the place's own permits (only years up to the cutoff are downloaded). Tables with no
                         real-time vintage are copied and labelled in asof_manifest.json (truncated_current = today's
                         revised series cut at the cutoff; static = today's maps/areas; stand_in = a post-cutoff
                         table the model needs, with the leak stated).
          refit <case>   per-case refit on as-of data only: baseline range widths from back-tests whose five-year
                         windows end by the last as-of year (validation/retrocasts/<id>/baseline_range_errors.json).
                         Assumption refits (e.g. ADU priors) are written by hand in the case's overlay.yaml.
          prereg <case>  runs the model as of the date (production draws) and writes prereg.json: the forecast range
                         of the case's quantity, the scoring rule, the run ID, the as-of leaks, the code commit.
                         Refuses with uncommitted model, assumption or case changes, or if a prereg exists.
          score <case>   refuses unless prereg.json is committed and unchanged; then (only then) loads the outcome
                         through the case's loader and writes score.json once.
Why:    A retrocast is only a test if the forecast is fixed before the outcome is seen (program §0.2): the commit
        timestamp of prereg.json is the proof, and `may_load_outcomes` is the one gate every outcome loader calls.
Usage:  uv run python -m pipeline.retrocast {build|refit|prereg|score} <case>
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import polars as pl

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data/processed"
ASOF_ROOT = ROOT / "data/asof"
RAW_ROOT = ROOT / "data/raw_asof"
CASES = ROOT / "validation/retrocasts/cases"
CASE_OUT = ROOT / "validation/retrocasts"
REFERENCE_STATES = ["06", "24", "41"]  # California (ADU), Maryland (TOD anchor), Oregon (missing-middle reference)
# Annual series: months after the year ends until its annual figure is public; vintage status; what leaks.
SERIES = {
    "permits_county_annual": (5, "real_time", "BPS annual county files are final when released and not revised"),
    "treasury_yields_annual": (1, "real_time", "daily Treasury yields are not revised"),
    "credit_tightening_annual": (2, "real_time", "SLOOS responses are not revised"),
    "qcew_county_annual": (9, "truncated_current", "QCEW annual averages as published today, cut at the cutoff (small revisions after release)"),
    "laus_county_annual": (4, "truncated_current", "LAUS as published today, cut at the cutoff: annual re-benchmarking and the 2015 redesign revise past years"),
    "ppi_residential_inputs_annual": (2, "truncated_current", "PPI as published today (revised for four months after release, then fixed)"),
    "ca_adu_county_year": (4, "truncated_current", "HCD Annual Progress Reports, only years published before the cutoff"),
}
STATIC = {
    "county_land_area": "Gazetteer 2024 county land areas (land areas barely change)",
    "rail_stops": "today's National Transit Map stops: stations opened after the cutoff are included (TOD only)",
    "hazard_flood_county": "today's FEMA flood maps", "hazard_seismic_county": "today's USGS seismic design values",
    "climate_zone_county": "IECC climate zones (2021 map)", "hud_zones_county": "HUD wind and snow zones",
    "nri_county": "today's FEMA National Risk Index", "wildfire_county": "today's USFS wildfire hazard",
}
STAND_IN = {
    "flood_insurance_county": "today's NFIP premiums (post-cutoff stand-in; hazard insurance in scenario pro formas)",
    "homeowners_insurance_county": "2022 Treasury FIO premiums (post-cutoff stand-in; value gap and hazard insurance)",
}


def load_case(case_id: str) -> dict:
    path = CASES / f"{case_id}.json"
    if not path.exists():
        raise SystemExit(f"no case file {path.relative_to(ROOT)}")
    case = json.loads(path.read_text())
    for k in ("id", "label", "reform", "as_of_date", "state", "horizon_start_year", "forecast", "scoring_rule"):
        if k not in case:
            raise SystemExit(f"{case_id}: case file missing '{k}'")
    if case["id"] != case_id or case["label"] not in ("tuning", "fresh", "smoke"):
        raise SystemExit(f"{case_id}: id must match the file name; label must be tuning, fresh or smoke (harness checks only)")
    return case


def last_published_year(as_of: dt.date, lag_months: int) -> int:
    """Latest calendar year whose annual figure was public on `as_of` (released lag_months after year end)."""
    y = as_of.year - 1
    while dt.date(y + 1 + (lag_months - 1) // 12, (lag_months - 1) % 12 + 1, 1) > as_of:
        y -= 1
    return y


def acs_vintage(as_of: dt.date) -> int:
    """Latest ACS 5-year release public on `as_of` (December after the end year; 2020 was delayed to March 2022)."""
    v = as_of.year - 1
    while (dt.date(2022, 3, 17) if v == 2020 else dt.date(v + 1, 12, 10)) > as_of:
        v -= 1
    return v


def _fetch(key: str, planned: list[tuple[str, str]]) -> tuple[Path, list[dict]]:
    raw = RAW_ROOT / key
    raw.mkdir(parents=True, exist_ok=True)
    recs = []
    for url, name in planned:
        dest = raw / name
        if dest.exists():
            recs.append({"url": url, "bytes": dest.stat().st_size, "sha256": sha256_of(dest), "cached": True})
        else:
            print(f"  fetching {url}", flush=True)
            recs.append(download(url, dest))
    return raw, recs


def build_acs(vintage: int, states: list[str]) -> tuple[pl.DataFrame, list[dict]]:
    if vintage >= 2021:
        from adapters.national import census_acs as ad
        tables = list(ad.COLUMNS)
        src = {"fetch": {"vintage": vintage, "tables": tables, "keep_prefixes": ["0400000US", "0500000US", "1600000US"]}}
        raw, recs = _fetch(f"acs5_{vintage}", ad.files(src))
        df = ad.clean(raw, src).filter(pl.col("state_fips").is_in(states))
        return df, recs
    from adapters.national import census_acs_seq as ad
    src = {"fetch": {"vintage": vintage, "states": states}}
    raw, recs = _fetch(f"acs5_seq_{vintage}", [(u, n) for u, n, _ in ad.requests(src)])
    raw, more = _fetch(f"acs5_seq_{vintage}", ad.files_after_lookup(raw, src))
    return ad.clean(raw, src), recs + more


def build(case_id: str) -> Path:
    case = load_case(case_id)
    as_of = dt.date.fromisoformat(case["as_of_date"])
    out = ASOF_ROOT / case_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    prov_now = {s["table"]: s for s in json.loads((PROCESSED / "provenance.json").read_text())["sources"]}
    tables: dict[str, dict] = {}
    last_year: dict[str, int] = {}
    sources: list[dict] = []

    def record(table: str, status: str, note: str, source_id: str, version: str, files: list[dict] | None = None) -> None:
        path = out / f"{table}.parquet"
        tables[table] = {"status": status, "note": note, "sha256": sha256_of(path)}
        sources.append({"id": source_id, "version": version, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "output_sha256": tables[table]["sha256"], "table": table, **({"files": files} if files else {})})

    for table, (lag, status, note) in SERIES.items():
        y = last_published_year(as_of, lag)
        df = pl.read_parquet(PROCESSED / f"{table}.parquet").filter(pl.col("year") <= y)
        if "partial_year" in df.columns:
            df = df.filter(~pl.col("partial_year"))
        if table == "permits_county_annual":
            df = pl.concat([early_permits(case), df], how="diagonal_relaxed").sort("geoid", "year")
        df.write_parquet(out / f"{table}.parquet", compression="snappy")
        last_year[table] = y
        record(table, status, f"{note}; years ≤ {y}", prov_now.get(table, {}).get("id", table), f"cut at {y}")
    for table, note in {**STATIC, **STAND_IN}.items():
        if (PROCESSED / f"{table}.parquet").exists():
            shutil.copyfile(PROCESSED / f"{table}.parquet", out / f"{table}.parquet")
            record(table, "static" if table in STATIC else "stand_in", note, prov_now.get(table, {}).get("id", table), "copied as is")

    states = sorted({case["state"], *REFERENCE_STATES})
    v = acs_vintage(as_of)
    acs, recs = build_acs(v, states)
    acs.write_parquet(out / "acs5_housing.parquet", compression="snappy")
    record("acs5_housing", "real_time", f"ACS {v - 4}–{v} 5-year (public on {as_of}); states {', '.join(states)}; newest-homes column = built {v - 1} or later",
           "census_acs5_asof", f"ACS {v} 5-year", recs)
    shutil.copyfile(out / "acs5_housing.parquet", out / "acs5_housing_2021.parquet")
    record("acs5_housing_2021", "stand_in", "no earlier ACS release built: a copy of the as-of release, so the long-term-vacant change is zero (rehab lens off)",
           "census_acs5_asof", f"ACS {v} 5-year (copy)")

    from adapters.national import census_tracts_2010 as tr
    raw, recs = _fetch("tracts_2010", tr.files({}))
    tr.clean(raw, {}).write_parquet(out / "tract_housing.parquet", compression="snappy")
    tract_note = "2010 Census tract housing units (Gazetteer)" + ("" if as_of < dt.date(2021, 9, 16) else "; older than the 2020 counts public on the as-of date")
    record("tract_housing", "real_time" if as_of < dt.date(2021, 9, 16) else "stale", tract_note, "census_tracts_2010", "2010 Gazetteer", recs)

    if case.get("place"):
        from adapters.national import census_bps_place as bp
        y = last_published_year(as_of, 5)
        src = {"fetch": {"places": [case["place"]["geoid"]], "years": [2000, y]}}
        raw, recs = _fetch("bps_place", bp.files(src))
        bp.clean(raw, src).write_parquet(out / "permits_place_annual.parquet", compression="snappy")
        last_year["permits_place_annual"] = y
        record("permits_place_annual", "real_time", f"BPS annual place files 2000–{y} (final when released)", "census_bps_place", f"2000–{y}", recs)

    (out / "provenance.json").write_text(json.dumps({"mode": "asof", "case_id": case_id, "as_of_date": case["as_of_date"], "sources": sources}, indent=1) + "\n")
    manifest = {"case_id": case_id, "as_of_date": case["as_of_date"], "acs_vintage": v, "last_year": last_year, "tables": tables,
                "not_built": "demographic tables (population estimates, life tables, PUMS): the as-of run skips demographics"}
    (out / "asof_manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"as-of build {out.relative_to(ROOT)}: {len(tables)} tables; leaks: " + "; ".join(f"{k} ({t['status']})" for k, t in tables.items() if t["status"] != "real_time"))
    return out


def early_permits(case: dict) -> pl.DataFrame:
    """BPS county files 1990–1999 (not in data/processed), so refit back-tests have full 15-year windows. Connecticut's
    old counties are dropped: its current geography is planning regions (D-070)."""
    from adapters.national import census_bps as bps
    raw, _ = _fetch("bps_county_1990s", [(f"https://www2.census.gov/econ/bps/County/co{y}a.txt", f"co{y}a.txt") for y in range(1990, 2000)])
    rows = [r for y in range(1990, 2000) for r in bps.parse_file(raw / f"co{y}a.txt") if r["state_fips"] != bps.CT]
    df = pl.DataFrame(rows)
    groups = ["1", "2", "34", "5p"]
    return df.with_columns(units_total=pl.sum_horizontal([f"units_{g}" for g in groups]),
                           value_total=pl.sum_horizontal([f"value_{g}" for g in groups]))


def refit(case_id: str) -> None:
    case = load_case(case_id)
    data = ASOF_ROOT / case_id
    man = json.loads((data / "asof_manifest.json").read_text())
    last = man["last_year"]["permits_county_annual"]
    origins = case.get("refit_backtest_origins") or [last - 5 - k for k in (5, 3, 1, 0)]
    if max(origins) + 5 > last:
        raise SystemExit(f"refit origins {origins}: five-year windows must end by {last}")
    dest = CASE_OUT / case_id
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(data), "--origins", ",".join(map(str, origins)),
                    # The full back-test (every county row) is regenerable and large: outputs/, not the repo.
                    "--out", str(_mkdir(ROOT / "outputs/retrocasts" / case_id) / "baseline_backtest_refit.json"),
                    "--write-range-errors", str(dest / "baseline_range_errors.json")],
                   cwd=ROOT, check=True)
    print(f"refit {case_id}: range errors from origins {origins} → {(dest / 'baseline_range_errors.json').relative_to(ROOT)}")


def _mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _committed_unchanged(path: Path) -> bool:
    rel = str(path.relative_to(ROOT))
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT, capture_output=True).returncode == 0
    return tracked and subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=ROOT).returncode == 0


def may_load_outcomes(case_id: str) -> bool:
    """The one gate for outcome data: True only once the case's prereg.json is committed and unchanged."""
    p = CASE_OUT / case_id / "prereg.json"
    return p.exists() and _committed_unchanged(p)


def extract(run: dict, forecast: dict) -> dict:
    """The pre-registered quantity from a run: geography state|place, measure baseline|increment|with_reform."""
    geo, measure, scen = forecast["geography"], forecast["measure"], forecast.get("scenario")
    if geo == "place":
        p = run["place"]
        return p["baseline"]["five_year_total"] if measure == "baseline" else p["scenarios"][scen][
            "increment_vs_baseline_five_year" if measure == "increment" else "with_reform_five_year_total"]
    if measure == "baseline":
        return run["baseline"]["five_year_total"]
    s = next(x for x in run["scenarios"] if x["scenario"] == scen)
    if measure == "increment":
        return s["increment_vs_baseline"]["five_year_total"]
    raise SystemExit("with_reform at state level: use the place geography or score baseline and increment separately")


def prereg(case_id: str) -> None:
    case = load_case(case_id)
    if case["label"] == "smoke":
        raise SystemExit(f"{case_id}: smoke cases check the harness and are never pre-registered")
    dest = CASE_OUT / case_id
    out_path = dest / "prereg.json"
    if out_path.exists():
        raise SystemExit(f"{out_path.relative_to(ROOT)} exists: a case is pre-registered once")
    dirty = _git("status", "--porcelain", "--", "model", "cli", "assumptions", "validation/retrocasts", "pipeline")
    if dirty:
        raise SystemExit("commit model, assumption and case changes before pre-registering:\n" + dirty)
    data = ASOF_ROOT / case_id
    run_dir = ROOT / "outputs/retrocasts" / case_id
    cmd = ["node", "cli/run.ts", "--state", case["state"], "--as-of", case["as_of_date"], "--data-dir", str(data.relative_to(ROOT)),
           "--refit", str(dest.relative_to(ROOT)), "--sensitivity", "skip", "--out-dir", str(run_dir.relative_to(ROOT)),
           "--set", f"horizon_start_year={case['horizon_start_year']}"]
    if case.get("place"):
        cmd += ["--place", case["place"]["geoid"], "--place-county", case["place"]["county"]]
    run_dir.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):  # 2 = napkin check outside its band (reported, not fatal)
        raise SystemExit(f"as-of run failed:\n{p.stderr or p.stdout}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    forecast = extract(run, case["forecast"])
    result = {
        "case_id": case_id, "label": case["label"], "reform": case["reform"], "as_of_date": case["as_of_date"],
        "forecast_quantity": case["forecast"], "forecast_years": run["forecast_years"], "forecast_80pct": forecast,
        "scoring_rule": case["scoring_rule"], "run_id": run["run_id"], "reproduce": " ".join(cmd),
        "napkin_check": run["napkin_check"]["ok"], "as_of_leaks": run["as_of"]["tables_not_real_time"],
        "code_commit": _git("rev-parse", "HEAD"), "case_file_sha256": hashlib.sha256((CASES / f"{case_id}.json").read_bytes()).hexdigest()[:16],
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "next": "commit this file; only then may `python -m pipeline.retrocast score` load outcomes",
    }
    out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=1, ensure_ascii=False))


def score(case_id: str) -> None:
    case = load_case(case_id)
    if case["label"] == "smoke":
        raise SystemExit(f"{case_id}: smoke cases are never scored")
    dest = CASE_OUT / case_id
    if not may_load_outcomes(case_id):
        raise SystemExit(f"{case_id}: prereg.json must be committed and unchanged before any outcome is loaded")
    if (dest / "score.json").exists():
        raise SystemExit(f"{case_id}: already scored (a case is scored once)")
    pre = json.loads((dest / "prereg.json").read_text())
    mod, fn = case["outcome"]["loader"].split(":")
    actual = getattr(importlib.import_module(mod), fn)(case)  # the loader calls may_load_outcomes itself, too
    f = pre["forecast_80pct"]
    import math
    res = {"case_id": case_id, "label": case["label"], "actual": actual, "forecast_80pct": f, "inside_80pct": f["p10"] <= actual <= f["p90"],
           "log_error": round(math.log((actual + 1) / (f["p50"] + 1)), 4), "prereg_commit": _git("log", "-1", "--format=%H %cI", "--", str((dest / "prereg.json").relative_to(ROOT))),
           "scored_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    (dest / "score.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["build", "refit", "prereg", "score"])
    ap.add_argument("case")
    a = ap.parse_args()
    {"build": build, "refit": refit, "prereg": prereg, "score": score}[a.command](a.case)
    return 0


if __name__ == "__main__":
    sys.exit(main())
