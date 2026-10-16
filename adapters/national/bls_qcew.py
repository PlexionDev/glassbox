"""BLS Quarterly Census of Employment and Wages (QCEW) — county jobs and pay, annual.

What:   Annual average employment and average annual pay, all industries,
        all ownerships, for every county.
Why:    Demand layer v1 (D-048): job growth signals whether added homes will
        be absorbed within five years.
Input:  QCEW Open Data slices (keyless CSV), one file per year for industry
        code 10 (total, all industries), all areas, for 2014 onward; for earlier
        years the annual all-industry zip, filtered to industry code 10.
Output: table `qcew_county_annual`, one row per county-year.
Source: https://www.bls.gov/cew/ (public domain).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "qcew_county_annual"
BASE = "https://data.bls.gov/cew/data/api/"
# The Open Data slices start at 2014; earlier years come from the annual all-industry zip (about 80 MB each).
FIRST_SLICE_YEAR = 2014
SINGLEFILE = "https://data.bls.gov/cew/data/files/{y}/csv/{y}_annual_singlefile.zip"


def files(source: dict) -> list[tuple[str, str]]:
    first, last = source["fetch"]["years"]
    return [
        (f"{BASE}{y}/a/industry/10.csv", f"qcew_{y}_total.csv") if y >= FIRST_SLICE_YEAR
        else (SINGLEFILE.format(y=y), f"qcew_{y}_singlefile.zip")
        for y in range(first, last + 1)
    ]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    frames = []
    for _, name in files(source):
        path = raw_dir / name
        if not path.exists():
            continue
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as z:
                df = pl.read_csv(io.BytesIO(z.read(z.namelist()[0])), infer_schema=False)
            df = df.filter(pl.col("industry_code") == "10")
        else:
            df = pl.read_csv(path, infer_schema=False)
        # agglvl 70 = county, total of all industries; own_code 0 = all ownerships.
        df = df.filter((pl.col("agglvl_code") == "70") & (pl.col("own_code") == "0"))
        frames.append(df.select(
            pl.col("area_fips").alias("geoid"),
            pl.col("year").cast(pl.Int32),
            pl.col("annual_avg_emplvl").cast(pl.Float64).alias("employment"),
            pl.col("avg_annual_pay").cast(pl.Float64).alias("avg_annual_pay_usd"),
            pl.col("disclosure_code").alias("disclosure_code"),
        ))
    if not frames:
        raise FileNotFoundError(f"no QCEW files in {raw_dir}")
    return pl.concat(frames).with_columns(state_fips=pl.col("geoid").str.slice(0, 2)).sort("geoid", "year")
