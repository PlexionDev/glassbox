"""Retrocast outcome loaders (D-072). Each loader calls the pre-registration gate before it reads anything.

What:   ca_adu_permits — California ADU permits reported to HCD (Annual Progress Reports, Table A2, ADU unit category,
        permits issued in the report year), summed over every county for the case's outcome years.
Why:    `python -m pipeline.retrocast score <case>` compares this with the pre-registered forecast, once.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from pipeline.http import sha256_of
from pipeline.retrocast import may_load_outcomes

ROOT = Path(__file__).resolve().parent.parent


def _gate(case: dict) -> None:
    if not may_load_outcomes(case["id"]):
        raise SystemExit(f"{case['id']}: outcomes are sealed until prereg.json is committed")


def ca_adu_permits(case: dict) -> dict:
    """Statewide total over the outcome years, with the number of counties reporting each year (not imputed)."""
    _gate(case)
    y0, y1 = case["outcome"]["years"]
    df = pl.read_parquet(ROOT / "data/processed/ca_adu_county_year.parquet").filter(pl.col("year").is_between(y0, y1))
    if df["year"].n_unique() != y1 - y0 + 1:
        raise SystemExit(f"{case['id']}: HCD ADU counts missing for some of {y0}–{y1}")
    reporting = {int(y): int(n) for y, n in df.filter(pl.col("adu_permits").is_not_null()).group_by("year").len().iter_rows()}
    path = ROOT / "data/processed/ca_adu_county_year.parquet"
    return {"value": int(df["adu_permits"].sum()), "counties_reporting_by_year": dict(sorted(reporting.items())), "of_counties": 58,
            "table_sha256": sha256_of(path)}


def place_units_2_4(case: dict) -> dict:
    """Units in 2–4 unit buildings permitted in the case's place over the outcome years (Census BPS annual place
    files), downloaded only now, after the gate."""
    _gate(case)
    from adapters.national import census_bps_place as bp
    from pipeline.retrocast import _fetch, sealed_places
    y0, y1 = case["outcome"]["years"]
    geoid = case["place"]["geoid"]
    region = bp._region(geoid[:2])
    for s in sealed_places():  # region files hold every place: never fetch a sealed place's outcome years
        st = s.get("state") or s["geoid"][:2]
        if s["case_id"] != case["id"] and bp._region(st) == region and y1 >= s["first_sealed_year"]:
            raise SystemExit(f"{case['id']}: {region[0]} region place files for {y0}–{y1} hold sealed outcome years of {s['case_id']}")
    src = {"fetch": {"places": [geoid], "years": [y0, y1]}}
    raw, recs = _fetch(f"bps_place_{case['id']}_outcome", bp.files(src))
    df = bp.clean(raw, src).filter(pl.col("geoid") == geoid)
    if df["year"].n_unique() != y1 - y0 + 1:
        raise SystemExit(f"{case['id']}: BPS place rows missing for some of {y0}–{y1}")
    by_year = {int(r["year"]): int(r["units_2"] + r["units_34"]) for r in df.iter_rows(named=True)}
    return {"value": sum(by_year.values()), "by_year": dict(sorted(by_year.items())), "files_sha256": [r["sha256"] for r in recs]}
