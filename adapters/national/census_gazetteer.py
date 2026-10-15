"""Census Gazetteer — county land area.

What:   Land and water area for every county (square miles).
Why:    Housing density (homes per square mile of land) places each county in
        an urban / suburban / rural class, so the eligible-lots validation can
        span all three and report errors by class (D-044).
Input:  {vintage}_Gaz_counties_national.zip — one tab-separated text file.
Output: table `county_land_area`, one row per county.
Source: https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html (public domain).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "county_land_area"
BASE = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"


def _name(source: dict) -> str:
    return f"{source['fetch']['vintage']}_Gaz_counties_national.zip"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    return [(f"{BASE}{v}_Gazetteer/{_name(source)}", _name(source))]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    with zipfile.ZipFile(raw_dir / _name(source)) as z:
        member = next(n for n in z.namelist() if n.endswith(".txt"))
        text = z.read(member).decode("utf-8-sig")
    # Columns are tab-separated; the last header carries trailing spaces.
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    df = pl.read_csv(io.StringIO("\n".join(lines)).read().encode(), separator="\t", infer_schema=False)
    df = df.rename({c: c.strip() for c in df.columns})
    return (
        df.select(
            pl.col("GEOID").alias("geoid"),
            pl.col("USPS").alias("state_abbr"),
            pl.col("NAME").alias("county_name"),
            pl.col("ALAND_SQMI").cast(pl.Float64).alias("land_sqmi"),
            pl.col("AWATER_SQMI").cast(pl.Float64).alias("water_sqmi"),
        )
        .with_columns(state_fips=pl.col("geoid").str.slice(0, 2), vintage=pl.lit(int(source["fetch"]["vintage"]), dtype=pl.Int32))
        .sort("geoid")
    )
