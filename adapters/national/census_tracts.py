"""Census tracts — land area, location and housing units.

What:   Every census tract's land area and internal point (Census Gazetteer)
        joined to its housing units (ACS 5-year B25001, tract rows).
Why:    Counting homes within half a mile of rail stations for the TOD
        benchmark (D-050), without downloading or processing tract shapes.
Input:  {vintage}_Gaz_tracts_national.zip and acsdt5y{vintage}-b25001.dat.
Output: table `tract_housing`, one row per tract.
Source: U.S. Census Bureau (public domain).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "tract_housing"


def _names(source: dict) -> tuple[str, str]:
    v = source["fetch"]["vintage"]
    return f"{v}_Gaz_tracts_national.zip", f"acsdt5y{v}-b25001.dat"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    gaz, acs = _names(source)
    return [
        (f"https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{v}_Gazetteer/{gaz}", gaz),
        (f"https://www2.census.gov/programs-surveys/acs/summary_file/{v}/table-based-SF/data/5YRData/{acs}", acs),
    ]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    gaz, acs = _names(source)
    with zipfile.ZipFile(raw_dir / gaz) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("utf-8-sig")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    g = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    g = g.rename({c: c.strip() for c in g.columns}).select(
        pl.col("GEOID").alias("tract"),
        pl.col("ALAND_SQMI").cast(pl.Float64).alias("land_sqmi"),
        pl.col("INTPTLAT").cast(pl.Float64).alias("lat"),
        pl.col("INTPTLONG").cast(pl.Float64).alias("lon"),
    )
    keep = []
    with (raw_dir / acs).open(encoding="utf-8") as f:
        header = f.readline()
        keep = [header] + [ln for ln in f if ln.startswith("1400000US")]
    h = pl.read_csv("".join(keep).encode(), separator="|", infer_schema=False).select(
        pl.col("GEO_ID").str.split("US").list.get(1).alias("tract"),
        pl.col("B25001_E001").cast(pl.Float64, strict=False).alias("housing_units"),
    )
    return (
        g.join(h, on="tract", how="inner")
        .with_columns(geoid=pl.col("tract").str.slice(0, 5), state_fips=pl.col("tract").str.slice(0, 2))
        .sort("tract")
    )
