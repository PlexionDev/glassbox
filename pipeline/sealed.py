"""Sealed county-years for fits and back-tests (D-087).

What:   The counties holding the fresh cases' places are sealed from their first sealed year on
        (validation/sealed_county_years.json). Every back-test or fit that reads the national county permit table
        loads it through `read_county_permits` (or filters with `drop_sealed`), so a sealed county-year never reaches
        the fit; `assert_no_sealed` checks a frame after loading. Only row counts are taken from sealed rows, never
        their values.
Why:    Sealed outcomes must stay unused until each case is scored (docs/TUNING-PROGRAM.md §3 E, D-083); before D-087
        only the E-058 back-test dropped them.
Inputs: validation/sealed_county_years.json; data/processed/permits_county_annual.parquet.
        D-151: every aggregate of county-years (national, regional, state) excludes sealed county-years by default:
        `aggregate`, `national_totals`, `state_totals`, `regional_totals`; opting out needs include_sealed=True with a
        reason and is logged (`log_optout`, outputs/logs/sealed_optouts.jsonl).
        Archived raw files (pipeline/release_archive.py) fetched into a sealed case's folder resolve only while
        `active_seals` reports no seal in force (no opt-out).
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


def active_seals(markers) -> list[str]:
    """D-087 for archived raw files (pipeline/release_archive.py): the seals among `markers` still in force. "case:<id>"
    is in force while the case is listed in validation/sealed_county_years.json (only the approved change to that file,
    at fresh-case scoring, lifts it); any other marker (a sealed or locked folder) is always in force. No opt-out."""
    live = {r["case_id"] for r in sealed_rules()}
    return sorted(m for m in markers if not m.startswith("case:") or m[5:] in live)


OPTOUT_LOG = ROOT / "outputs/logs/sealed_optouts.jsonl"


def log_optout(what: str, reason: str | None) -> None:
    """D-151: an explicit opt-out of the seal needs a reason and is logged (stderr and outputs/logs/sealed_optouts.jsonl)."""
    if not reason or not reason.strip():
        raise SystemExit(f"{what}: including sealed county-years needs an explicit reason (D-151)")
    import datetime as dt
    import sys
    rec = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "what": what, "reason": reason}
    print(f"SEALED OPT-OUT (D-151): {what}: {reason}", file=sys.stderr)
    OPTOUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with OPTOUT_LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def read_county_permits(path: Path | str = PERMITS, columns: list[str] | None = None, *, include_sealed: bool = False,
                        reason: str | None = None) -> pl.DataFrame:
    """The county permit table with sealed county-years dropped at load. include_sealed=True (with a reason) is the
    only way to keep them, and it is logged (D-151)."""
    cols = None if columns is None else list(dict.fromkeys([*columns, "geoid", "year"]))
    if include_sealed:
        log_optout(f"read_county_permits({path})", reason)
    df = pl.read_parquet(path, columns=cols)
    if not include_sealed:
        df = drop_sealed(df)
    return df if columns is None else df.select(columns)


def aggregate(df: pl.DataFrame, by: list[str] | None, values: list[str], *, level: str, geoid: str = "geoid", year: str = "year",
              include_sealed: bool = False, reason: str | None = None) -> pl.DataFrame:
    """Sum `values` over county-years grouped by `by` (D-151): sealed county-years are excluded by default at every
    level (national, regional, state); keeping them needs include_sealed=True with a reason, which is logged. The
    frame must still carry county geoid and year columns, so the seal can be applied to the rows that are summed."""
    if include_sealed:
        log_optout(f"{level} aggregate", reason)
    else:
        df = drop_sealed(df, geoid, year)
    agg = [pl.col(v).sum() for v in values]
    return df.select(agg) if not by else df.group_by(by, maintain_order=True).agg(agg).sort(by)


def national_totals(df: pl.DataFrame, values: list[str], by_year: bool = True, **kw) -> pl.DataFrame:
    """National sums (by year by default), sealed county-years excluded unless opted out (D-151)."""
    return aggregate(df, ["year"] if by_year else None, values, level="national", **kw)


def state_totals(df: pl.DataFrame, values: list[str], by_year: bool = True, **kw) -> pl.DataFrame:
    """Sums by state (the county FIPS's first two digits), sealed county-years excluded unless opted out (D-151)."""
    df = df.with_columns(pl.col("geoid").cast(pl.Utf8).str.slice(0, 2).alias("_state"))
    return aggregate(df, ["_state", "year"] if by_year else ["_state"], values, level="state", **kw).rename({"_state": "state_fips"})


def regional_totals(df: pl.DataFrame, region_of: dict[str, str], values: list[str], by_year: bool = True, **kw) -> pl.DataFrame:
    """Sums by region (`region_of` maps a 2-digit state FIPS to a region), sealed county-years excluded unless opted
    out (D-151). States without a region are left out."""
    df = df.with_columns(pl.col("geoid").cast(pl.Utf8).str.slice(0, 2).replace_strict(region_of, default=None).alias("_region")).filter(pl.col("_region").is_not_null())
    return aggregate(df, ["_region", "year"] if by_year else ["_region"], values, level="regional", **kw).rename({"_region": "region"})
