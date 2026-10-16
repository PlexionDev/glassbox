"""BLS Local Area Unemployment Statistics (LAUS) — county labor force, annual averages.

What:   Annual average labor force, employed, unemployed and unemployment rate
        for every county, 2000 to the latest year BLS has published.
Why:    Demand layer: local job-market slack and its trend sit beside QCEW jobs
        (D-048). Labor-force participation is NOT in LAUS; compute it from the
        population aged 16 and over (ACS or Census estimates).
Input:  laucnty<yy>.xlsx, one workbook per year (BLS "Labor Force Data by County,
        Annual Averages"): one sheet, a title row, a header row, one row per
        county (LAUS code, state FIPS, county FIPS, name, year, labor force,
        employed, unemployed, rate), then footnotes.
Output: table `laus_county_annual`, one row per county-year (counts of people,
        rate in percent as published). Rows are kept under the codes BLS publishes
        (Connecticut planning regions, Alaska census areas; see the source's
        limitations). Values BLS marks "N.A." are null. Puerto Rico municipios
        (state FIPS 72) are included as published.
Source: https://www.bls.gov/lau/tables.htm (public domain, U.S. Government work).
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import polars as pl

TABLE = "laus_county_annual"
FIRST_YEAR = 2000
URL = "https://www.bls.gov/lau/laucnty{yy}.xlsx"
SCHEMA = {"geoid": pl.String, "state_fips": pl.String, "year": pl.Int32, "labor_force": pl.Int64,
          "employed": pl.Int64, "unemployed": pl.Int64, "unemployment_rate_pct": pl.Float64}


def name(year: int) -> str:
    return f"laucnty{year % 100:02d}.xlsx"


def files(source: dict) -> list[tuple[str, str]]:
    first, last = source["fetch"]["years"]
    return [(URL.format(yy=f"{y % 100:02d}"), name(y)) for y in range(first, last + 1)]


def _year(path: Path) -> list[tuple]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows = wb.worksheets[0].iter_rows(values_only=True)
        # Data rows carry a LAUS series code starting "CN"; title, header and footnotes do not.
        return [r[:9] for r in rows if r and isinstance(r[0], str) and r[0].startswith("CN") and len(r) >= 9]
    finally:
        wb.close()


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    paths = sorted(raw_dir.glob("laucnty*.xlsx"))
    if not paths:
        raise FileNotFoundError(f"no LAUS county workbooks in {raw_dir}")
    rows = [r for p in paths for r in _year(p)]
    df = pl.DataFrame(rows, schema=["code", "state", "county", "area", "year", "lf", "emp", "unemp", "rate"],
                      orient="row", infer_schema_length=None)
    return (
        df.select(
            (pl.col("state").cast(pl.String).str.zfill(2) + pl.col("county").cast(pl.String).str.zfill(3)).alias("geoid"),
            pl.col("state").cast(pl.String).str.zfill(2).alias("state_fips"),
            pl.col("year").cast(pl.String).cast(pl.Int32).alias("year"),
            pl.col("lf").cast(pl.Int64, strict=False).alias("labor_force"),
            pl.col("emp").cast(pl.Int64, strict=False).alias("employed"),
            pl.col("unemp").cast(pl.Int64, strict=False).alias("unemployed"),
            pl.col("rate").cast(pl.Float64, strict=False).alias("unemployment_rate_pct"),
        )
        .unique(["geoid", "year"], keep="last")
        .sort("geoid", "year")
    )
