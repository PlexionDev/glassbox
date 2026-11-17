"""Retrocast outcome loaders (D-072). Each loader calls the pre-registration gate before it reads anything.

What:   ca_adu_permits — California ADU permits reported to HCD (Annual Progress Reports, Table A2, ADU unit category,
        permits issued in the report year), summed over every county for the case's outcome years.
        nh_adu_town_permits — New Hampshire town annual reports, ADU permits issued in the case's towns (D-101).
Why:    `python -m pipeline.retrocast score <case>` compares this with the pre-registered forecast, once.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from pipeline.http import sha256_of
from pipeline.retrocast import _fetch_bytes, may_load_outcomes  # noqa: F401 (_fetch_bytes: one in-memory download, D-078/D-102)

ROOT = Path(__file__).resolve().parent.parent


def _gate(case: dict) -> None:
    if case["id"] in REGISTRATION_GATED:  # D-418: the case's registration guard replaces the prereg.json gate
        from pipeline import spokane_score
        spokane_score.require_outcome_gate(ROOT)  # refuses (SystemExit) before any outcome byte is fetched
        return
    if not may_load_outcomes(case["id"]):
        raise SystemExit(f"{case['id']}: outcomes are sealed until prereg.json is committed")


def ca_adu_permits(case: dict) -> dict:
    """Statewide total over the outcome years, with the number of counties reporting each year (not imputed)."""
    _gate(case)
    y0, y1 = case["outcome"]["years"]
    df = pl.read_parquet(ROOT / "data/processed/ca_adu_county_year.parquet").filter(pl.col("year").is_between(y0, y1))
    from pipeline.crossval import assert_adu_final_untouched
    assert_adu_final_untouched(df, f"retrocast outcome {case['id']}")  # D-082: the ADU final test set stays unread
    if df["year"].n_unique() != y1 - y0 + 1:
        raise SystemExit(f"{case['id']}: HCD ADU counts missing for some of {y0}–{y1}")
    reporting = {int(y): int(n) for y, n in df.filter(pl.col("adu_permits").is_not_null()).group_by("year").len().iter_rows()}
    path = ROOT / "data/processed/ca_adu_county_year.parquet"
    return {"value": int(df["adu_permits"].sum()), "counties_reporting_by_year": dict(sorted(reporting.items())), "of_counties": 58,
            "table_sha256": sha256_of(path)}


def nh_adu_town_permits(case: dict) -> dict:
    """ADU permits issued in the case's New Hampshire towns over the outcome years, summed over towns (D-101), from the
    town-report file compiled for the ADU transfer test (folder GLASSBOX_ADU_TRANSFER_DIR, not committed while its terms
    are confirmed). Also the same towns' permits in the year before the law (the pre-registered no-reform comparator).
    Every town-year must be present (no imputation); only totals over towns are returned, never a town's own count."""
    _gate(case)
    import csv
    import os
    folder = os.environ.get("GLASSBOX_ADU_TRANSFER_DIR", "")
    path = Path(folder) / "nh_towns_se.csv"
    if not folder or not path.exists():
        raise SystemExit("set GLASSBOX_ADU_TRANSFER_DIR to the folder holding nh_towns_se.csv")
    o = case["outcome"]
    y0, y1 = o["years"]
    towns, measure = set(o["towns"]), o["measure"]
    comp_year = int(case["reform_date"][:4]) - 1
    want = {(t, y) for t in towns for y in [*range(y0, y1 + 1), comp_year]}
    got: dict[tuple[str, int], int] = {}
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            k = (r["town"], int(r["year"]))
            if r["state"] == "NH" and r["measure"] == measure and k in want:
                if k in got:
                    raise SystemExit(f"{case['id']}: two {measure} rows for {k}")
                got[k] = int(r["adu_count"])
    missing = sorted(want - set(got))
    if missing:
        raise SystemExit(f"{case['id']}: town-years missing from {path.name}: {missing}")
    by_year = {y: sum(got[(t, y)] for t in towns) for y in range(y0, y1 + 1)}
    pre = sum(got[(t, comp_year)] for t in towns)
    return {"value": sum(by_year.values()), "by_year_over_towns": by_year, "towns": sorted(towns), "measure": measure,
            "no_reform_comparator": {"what": f"the same towns' {measure} in {comp_year} (before the law) × {y1 - y0 + 1} years",
                                     "value": pre * (y1 - y0 + 1)},
            "file": path.name, "file_sha256": sha256_of(path)}


# Sealing exceptions (D-078, D-102; Paul): cases whose outcome may be read from region files that also hold a sealed
# place's outcome years, through `_filtered_place_rows` only — each file is held in memory, every row but the case
# place's is discarded unread, and nothing is written to disk or displayed. D-102 adds Portland (West files 2022–2025:
# Spokane, Montana) and Austin (South files 2024–2025: Raleigh), both TUNING cases.
# D-418 adds Spokane itself (spokane_boca_2022, a TUNING case under D-077: West files 2023 to 2025 also hold the Montana reserve from 2024), read
# the same way, only through `pipeline.spokane_score score` and only while its registration guard holds (REGISTRATION_GATED).
SEALING_EXCEPTIONS = {"mpls_2040_2019": "D-078", "portland_rip_2020": "D-102", "austin_home_2023": "D-102",
                      "spokane_boca_2022": "D-418"}
# D-418: cases whose outcome gate is a committed registration with its recorded SHA-256 (pipeline/spokane_score.py
# require_outcome_gate: registration committed, pushed and unchanged; never scored; the forecast record committed and
# pushed before any outcome read), not a prereg.json.
REGISTRATION_GATED = {"spokane_boca_2022": "D-418"}
# Exceptions whose region-file reads hold every seal not yet scored in memory only and are logged (D-102 and D-418).
_LOGGED = ("D-102", "D-418")


def _filtered_place_rows(data: bytes, state_fips: str, fips_place: str) -> list[dict]:
    """The rows of one place (by state and FIPS place code) from a BPS region place file held in memory; every other
    row is skipped before it is parsed into fields beyond its identifiers."""
    import csv
    import io
    out = []
    reader = csv.reader(io.StringIO(data.decode("latin-1")))
    header = next(reader)
    fips_col = header.index("FIPS Place") if "FIPS Place" in header else None
    if fips_col is None:
        raise SystemExit("filtered place rows need files with a FIPS Place column (2007 on)")
    for rec in reader:
        if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip().zfill(2) != state_fips or rec[fips_col].strip() != fips_place:
            continue  # another place's row: discarded unread
        y = int(rec[0])
        vals = [int(x) for x in rec[-24:-12]]
        out.append({"year": y, "units_1": vals[1], "units_2": vals[4], "units_34": vals[7]})
    return out


def place_units_2_4(case: dict) -> dict:
    """Units in 2–4 unit buildings permitted in the case's place over the outcome years (Census BPS annual place
    files), downloaded only now, after the gate."""
    return _place_units(case, ("units_2", "units_34"))


def place_units_1(case: dict) -> dict:
    """Units in 1-unit buildings permitted in the case's place over the outcome years (Census BPS annual place files;
    E-071, Houston), downloaded only now, after the gate."""
    return _place_units(case, ("units_1",))


def _place_units(case: dict, measures: tuple[str, ...]) -> dict:
    _gate(case)
    from adapters.national import census_bps_place as bp
    from pipeline.retrocast import _fetch, sealed_places, unscored_seals
    y0, y1 = case["outcome"]["years"]
    geoid = case["place"]["geoid"]
    region = bp._region(geoid[:2])
    # D-102 cases: files holding any seal not yet scored are read in memory only; others refuse on unregistered seals.
    seals = unscored_seals() if SEALING_EXCEPTIONS.get(case["id"]) in _LOGGED else sealed_places()
    blocking = [s["case_id"] for s in seals  # region files hold every place
                if s["case_id"] != case["id"] and bp._region(s.get("state") or s["geoid"][:2]) == region and y1 >= s["first_sealed_year"]]
    if case["id"] in REGISTRATION_GATED and not blocking:  # D-419: this case's outcome files are never cached to disk
        raise SystemExit(f"{case['id']}: no seal in force in the {region[0]} region would hold its outcome files in memory; "
                         "a registration-gated case never caches outcome files to disk, so this read refuses")
    if blocking and case["id"] not in SEALING_EXCEPTIONS:
        raise SystemExit(f"{case['id']}: {region[0]} region place files for {y0}–{y1} hold sealed outcome years of {', '.join(blocking)}")
    if blocking:
        import hashlib
        by_year, files = {}, []
        for y in range(y0, y1 + 1):
            url = f"https://www2.census.gov/econ/bps/Place/{region[0]}%20Region/{region[1]}{y}a.txt"
            data = _fetch_bytes(url)
            files.append({"url": url, "sha256": hashlib.sha256(data).hexdigest()})
            rows = _filtered_place_rows(data, geoid[:2], geoid[2:])
            del data  # the whole file, other places included, is dropped here; nothing was written or shown
            if not rows:
                raise SystemExit(f"{case['id']}: no {y} row for place {geoid}")
            if SEALING_EXCEPTIONS[case["id"]] != "D-078":  # the D-078 record keeps its shape
                files[-1].update({"year": y, "storage": "memory only", "rows_kept": len(rows)})
            by_year[y] = sum(sum(r[m] for m in measures) for r in rows)
        if SEALING_EXCEPTIONS[case["id"]] != "D-078":  # D-102 reads are logged (the D-078 score predates the log)
            from pipeline.retrocast import log_sealed_read
            log_sealed_read(case["id"], SEALING_EXCEPTIONS[case["id"]], "score: the case place's own outcome rows", region[0], files)
        return {"value": sum(by_year.values()), "by_year": by_year, "files_sha256": files,
                "sealing_exception": f"{SEALING_EXCEPTIONS[case['id']]}: region files held in memory only; rows of {', '.join(sorted(set(blocking)))} and every other place discarded unread"}
    src = {"fetch": {"places": [geoid], "years": [y0, y1]}}
    raw, recs = _fetch(f"bps_place_{case['id']}_outcome", bp.files(src))
    df = bp.clean(raw, src).filter(pl.col("geoid") == geoid)
    if df["year"].n_unique() != y1 - y0 + 1:
        raise SystemExit(f"{case['id']}: BPS place rows missing for some of {y0}–{y1}")
    by_year = {int(r["year"]): int(sum(r[m] for m in measures)) for r in df.iter_rows(named=True)}
    return {"value": sum(by_year.values()), "by_year": dict(sorted(by_year.items())), "files_sha256": [r["sha256"] for r in recs]}


def city_permit_truth(case: dict) -> dict:
    """Permit-level truth for an ADU or conversion-sensitive place case (D-107): the city's own permit records through
    pipeline.city_permits, read only after the gate and only at scoring of a case whose pre-registration named this
    source (or, for an informational re-score, once the case's score.json is committed). When the case file gives
    `outcome.bps_loader`, the Census BPS figure is loaded too and reported beside it (not scored)."""
    _gate(case)
    from pipeline import city_permits as CP
    truth = CP.truth_for_case(case)
    if not truth:
        raise SystemExit(f"{case['id']}: no usable permit-level source for this case (D-107)")
    y0, y1 = case["outcome"]["years"]
    city = truth["source"].split(":", 1)[1]
    df = CP.load(city, y0, y1, purpose=f"retrocast score {case['id']}", at_scoring_case=case["id"])
    m = CP.measure(df, truth["measure"])
    notes = {k: v for k, v in m.items() if k != "value"}
    out = {"value": m["value"], "permit_level_truth": {**truth, **notes}}
    if case["outcome"].get("bps_loader"):
        mod, fn = case["outcome"]["bps_loader"].split(":")
        import importlib
        bps = getattr(importlib.import_module(mod), fn)(case)
        out["bps_beside_not_scored"] = bps if isinstance(bps, dict) else {"value": bps}
    return out
