"""Census tracts as of the 2010 Census — land area, location and housing units (one file).

What:   Every 2010 census tract's land area, internal point and 2010 Census housing units (HU10), from the 2010
        Census Gazetteer tract file. Same columns as `tract_housing` (census_tracts).
Why:    Retrocasts run as of a past date (D-063, D-072): tract densities (ADU uptake type, E-019/E-021) and homes
        near rail stops (TOD) use the tract counts public at that date. Written only into a retrocast's as-of
        data folder, never into data/processed.
Input:  Gaz_tracts_national.zip (2010 Gazetteer, released 2012).
Output: table `tract_housing`, one row per 2010 tract.
Source: https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.2010.html (public domain).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "tract_housing"
NAME = "Gaz_tracts_national.zip"


def files(source: dict) -> list[tuple[str, str]]:
    return [(f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{NAME}", NAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    with zipfile.ZipFile(raw_dir / NAME) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("latin-1")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    g = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    g = g.rename({c: c.strip() for c in g.columns})
    return (g.select(pl.col("GEOID").str.strip_chars().alias("tract"),
                     pl.col("ALAND_SQMI").str.strip_chars().cast(pl.Float64).alias("land_sqmi"),
                     pl.col("INTPTLAT").str.strip_chars().cast(pl.Float64).alias("lat"),
                     pl.col("INTPTLONG").str.strip_chars().cast(pl.Float64).alias("lon"),
                     pl.col("HU10").str.strip_chars().cast(pl.Float64).alias("housing_units"))
            .with_columns(geoid=pl.col("tract").str.slice(0, 5), state_fips=pl.col("tract").str.slice(0, 2))
            .sort("tract"))
