"""FHFA House Price Index — county, annual (all-transactions, developmental).

What:   Cumulative house-price appreciation per county and year.
Why:    Values side of the pro formas and a demand signal for the baseline.
Input:  hpi_at_county.xlsx — a notes block, then a header row starting
        "State | County | FIPS code | Year | Annual Change (%) | HPI | ...".
        Missing values are "." or blank; FIPS is sometimes text, sometimes a number.
Output: table `hpi_county_annual`, one row per county-year.
Source: https://www.fhfa.gov/data/hpi (public domain).
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import polars as pl

TABLE = "hpi_county_annual"
URL = "https://www.fhfa.gov/hpi/download/annual/hpi_at_county.xlsx"
FILENAME = "hpi_at_county.xlsx"


def files(source: dict) -> list[tuple[str, str]]:
    return [(URL, FILENAME)]


def _num(v):
    if v is None or (isinstance(v, str) and v.strip() in ("", ".")):
        return None
    return float(v)


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    wb = openpyxl.load_workbook(raw_dir / FILENAME, read_only=True, data_only=True)
    rows, in_table = [], False
    for rec in wb.worksheets[0].iter_rows(values_only=True):
        if not in_table:
            in_table = rec[0] == "State" and rec[2] == "FIPS code"
            continue
        if rec[0] is None:
            continue
        rows.append({
            "state_abbr": rec[0],
            "county_name": rec[1],
            "geoid": str(int(rec[2])).zfill(5),
            "year": int(rec[3]),
            "annual_change_pct": _num(rec[4]),
            "hpi": _num(rec[5]),
            "hpi_base1990": _num(rec[6]),
            "hpi_base2000": _num(rec[7]),
        })
    wb.close()
    if not rows:
        raise ValueError(f"{FILENAME}: header row not found — FHFA changed the layout")
    return (
        pl.DataFrame(rows, schema_overrides={"year": pl.Int32})
        .with_columns(state_fips=pl.col("geoid").str.slice(0, 2))
        .sort("geoid", "year")
    )
