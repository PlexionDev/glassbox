"""Sealed county-years for fits and back-tests (D-087).

What:   The counties holding the fresh cases' places are sealed from their first sealed year on
        (validation/sealed_county_years.json). Every back-test or fit that reads the national county permit table
        loads it through `read_county_permits` (or filters with `drop_sealed`), so a sealed county-year never reaches
        the fit; `assert_no_sealed` checks a frame after loading. Only row counts are taken from sealed rows, never
        their values.
Why:    Sealed outcomes must stay unused until each case is scored (docs/TUNING-PROGRAM.md §3 E, D-083); before D-087
        only the E-058 back-test dropped them.
Inputs: validation/sealed_county_years.json; data/processed/permits_county_annual.parquet.
Usage:  from pipeline.sealed import read_county_permits; df = read_county_permits(columns=[...])
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
SEALED_FILE = ROOT / "validation/sealed_county_years.json"
PERMITS = ROOT / "data/processed/permits_county_annual.parquet"


def sealed_rules() -> list[dict]:
    """[{prefix, from, case_id, why}]: a county-year is sealed if its FIPS starts with prefix and year >= from."""
    return json.loads(SEALED_FILE.read_text())["counties"]


def is_sealed(geoid: str, year: int) -> bool:
    return any(str(geoid).startswith(r["prefix"]) and int(year) >= r["from"] for r in sealed_rules())


def sealed_expr(geoid: str = "geoid", year: str = "year") -> pl.Expr:
    """True for sealed county-years."""
    e = pl.lit(False)
    for r in sealed_rules():
        e = e | (pl.col(geoid).cast(pl.Utf8).str.starts_with(r["prefix"]) & (pl.col(year).cast(pl.Int64) >= r["from"]))
    return e


def drop_sealed(df: pl.DataFrame, geoid: str = "geoid", year: str = "year") -> pl.DataFrame:
    """The frame without sealed county-years (filtered before any value is used)."""
    return df.filter(~sealed_expr(geoid, year))


def assert_no_sealed(df: pl.DataFrame, what: str, geoid: str = "geoid", year: str = "year") -> None:
    n = df.select(sealed_expr(geoid, year).sum()).item()
    if n:
        raise SystemExit(f"{what}: {n} sealed county-years reached the fit (validation/sealed_county_years.json, D-087)")


def assert_unsealed_years(geoid: str, years, what: str) -> None:
    """Guard for any aggregate built from county-years (e.g. a state sum): refuses if one of them is sealed."""
    bad = [y for y in years if is_sealed(geoid, y)]
    if bad:
        raise SystemExit(f"{what}: sealed county-years would enter an aggregate ({geoid}, {len(bad)} years; validation/sealed_county_years.json, D-087)")


def read_county_permits(path: Path | str = PERMITS, columns: list[str] | None = None) -> pl.DataFrame:
    """The county permit table with sealed county-years dropped at load."""
    cols = None if columns is None else list(dict.fromkeys([*columns, "geoid", "year"]))
    df = drop_sealed(pl.read_parquet(path, columns=cols))
    return df if columns is None else df.select(columns)
