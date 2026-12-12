"""FEMA National Risk Index (NRI), v1.20 — county building expected annual loss by hazard.

What:   For each county: building value (BUILDVALUE) and, for eight hazards, the
        expected annual loss to buildings (`<h>_EALB`), that loss as a share of
        building value, and FEMA's published risk rating (`<h>_RISKR`).
        Hazards: HRCN hurricane, SWND strong wind, TRND tornado, CFLD coastal
        flooding, IFLD inland flooding (called RFLD before v1.20), ERQK
        earthquake, WFIR wildfire, WNTW winter weather.
Why:    Hazard exposure drives building-code and insurance cost add-ons. The
        loss-to-value ratio compares counties of different size, and unlike the
        overall risk rating it leaves out social vulnerability and community
        resilience, which do not change construction cost.
Input:  NRI_Table_Counties.zip (FEMA bulk download, holds NRI_Table_Counties.csv),
        or a CSV extract named nri_county_extract.csv with only the columns in
        COLUMNS. The committed fixture is the zip form, every county with only
        those columns (pipeline/make_fixtures.py), so national percentiles match.
Output: table `nri_county`, one row per county, 5-digit `geoid` (STCOFIPS).
        Columns per hazard h (lowercase prefix): `h_eal_b` (USD per year),
        `h_ealr_b` (= EALB / BUILDVALUE, null when BUILDVALUE is 0 or EALB is
        missing), `h_riskr` (rating text) and `h_note` (the rating text when it
        is "Not Applicable", "Insufficient Data" or "No Rating", which are null
        in `h_riskr`).
Source: https://www.fema.gov/about/openfema/data-sets/national-risk-index-data
        Only published county values are used; the inputs behind them are not
        reconstructed (FEMA terms forbid deriving the underlying datasets).
Terms:  data.gov lists license "https://www.usa.gov/government-works"
        (https://catalog.data.gov/dataset/national-risk-index-nri-data, FEMA-0630).
        Attribution statement and conditions: see sources.yaml `conditions`.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "nri_county"
BASE = "https://www.fema.gov/about/reports-and-data/openfema/nri/"
ZIP_NAME = "NRI_Table_Counties.zip"
EXTRACT_NAME = "nri_county_extract.csv"
FIXTURE_FILES = [EXTRACT_NAME]  # a CSV extract, when one is committed (the fixture is now the zip form, read first)
HAZARDS = ["HRCN", "SWND", "TRND", "CFLD", "IFLD", "ERQK", "WFIR", "WNTW"]
ID_COLUMNS = ["STCOFIPS", "STATEABBRV", "COUNTY", "BUILDVALUE"]
COLUMNS = ID_COLUMNS + [f"{h}_{s}" for h in HAZARDS for s in ("EALB", "RISKR")]
NO_RATING = {"Not Applicable", "Insufficient Data", "No Rating"}


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["version"]
    return [(f"{BASE}{v}/{ZIP_NAME}", ZIP_NAME)]


def _read(raw_dir: Path) -> pl.DataFrame:
    zpath = raw_dir / ZIP_NAME
    if zpath.exists():
        with zipfile.ZipFile(zpath) as z:
            data = z.read("NRI_Table_Counties.csv")
    else:
        data = (raw_dir / EXTRACT_NAME).read_bytes()
    text = data.decode("utf-8-sig")
    header = text.split("\n", 1)[0].strip().split(",")
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(f"NRI table lacks expected columns (version change?): {missing}")
    return pl.read_csv(io.StringIO(text), columns=COLUMNS, infer_schema=False)


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    df = _read(raw_dir)
    out = [
        pl.col("STCOFIPS").str.zfill(5).alias("geoid"),
        pl.col("STCOFIPS").str.zfill(5).str.slice(0, 2).alias("state_fips"),
        pl.col("STATEABBRV").alias("state_abbr"),
        pl.col("COUNTY").alias("county_name"),
        pl.col("BUILDVALUE").cast(pl.Float64, strict=False).alias("build_value"),
    ]
    df = df.select(out + [pl.col(c) for c in COLUMNS if c not in ID_COLUMNS])
    cols = []
    for h in HAZARDS:
        k = h.lower()
        cols += [
            pl.col(f"{h}_EALB").cast(pl.Float64, strict=False).alias(f"{k}_eal_b"),
            pl.when(pl.col(f"{h}_RISKR").is_in(NO_RATING) | (pl.col(f"{h}_RISKR") == "")).then(None)
            .otherwise(pl.col(f"{h}_RISKR")).alias(f"{k}_riskr"),
            pl.when(pl.col(f"{h}_RISKR").is_in(NO_RATING)).then(pl.col(f"{h}_RISKR")).alias(f"{k}_note"),
        ]
    df = df.select("geoid", "state_fips", "state_abbr", "county_name", "build_value", *cols)
    ratios = [
        pl.when(pl.col("build_value") > 0).then(pl.col(f"{h.lower()}_eal_b") / pl.col("build_value")).alias(f"{h.lower()}_ealr_b")
        for h in HAZARDS
    ]
    df = df.with_columns(ratios)
    order = ["geoid", "state_fips", "state_abbr", "county_name", "build_value"] + [
        f"{h.lower()}_{s}" for h in HAZARDS for s in ("eal_b", "ealr_b", "riskr", "note")
    ]
    if df["geoid"].is_duplicated().any():
        raise ValueError("duplicate county rows in NRI table")
    return df.select(order).sort("geoid")
