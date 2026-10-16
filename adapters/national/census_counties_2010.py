"""Census 2010 Gazetteer — counties with 2010 housing units and land area, for retrocasts.

What:   Every county's 2010 Census housing units (HU10) and land area (sq mi), from the 2010 Gazetteer county file.
Why:    Retrocast refits (D-072) sort every county in the country into urban / suburban / rural by homes per square
        mile to set baseline range widths by county type (E-036). As-of ACS is built only for the case's and the
        reference states, so the type of every other county comes from this one national file, public in 2012.
Input:  Gaz_counties_national.zip (2010 Gazetteer).
Output: table `county_housing_units` (geoid, housing_units, land_sqmi), written only into a retrocast's as-of folder.
Source: https://www2.census.gov/geo/docs/maps-data/data/gazetteer/ (public domain).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "county_housing_units"
NAME = "Gaz_counties_national.zip"


def files(source: dict) -> list[tuple[str, str]]:
    return [(f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{NAME}", NAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    with zipfile.ZipFile(raw_dir / NAME) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("latin-1")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    g = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    g = g.rename({c: c.strip() for c in g.columns})
    return g.select(pl.col("GEOID").str.strip_chars().alias("geoid"),
                    pl.col("HU10").str.strip_chars().cast(pl.Float64).alias("housing_units"),
                    pl.col("ALAND_SQMI").str.strip_chars().cast(pl.Float64).alias("land_sqmi")).sort("geoid")
