"""American Community Survey 5-year — housing tables (table-based Summary File).

What:   Housing stock (B25001), units in structure (B25024), median home
        value (B25077) and median gross rent (B25064) for every county and state.
Why:    Size of the single-family stock (ADU / missing-middle eligibility),
        values and rents (pro formas). Keyless bulk files: the Census API now
        requires a key (docs/DECISIONS.md D-007).
Input:  acsdt5y{vintage}-{table}.dat, pipe-delimited, one row per geography,
        columns GEO_ID | {TABLE}_E001 | {TABLE}_M001 | ...
Output: table `acs5_housing`, one row per county or state.
Source: https://www2.census.gov/programs-surveys/acs/summary_file/ (public domain).
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "acs5_housing"
BASE_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/"
KEEP_PREFIXES = ("0500000US", "0400000US")  # counties, states

# Census line numbers -> readable names (estimate E and margin of error M).
COLUMNS = {
    "b25001": {"001": "housing_units"},
    "b25024": {
        "001": "units_in_structure_total",
        "002": "units_1_detached",
        "003": "units_1_attached",
        "004": "units_2",
        "005": "units_3_4",
        "006": "units_5_9",
        "007": "units_10_19",
        "008": "units_20_49",
        "009": "units_50_plus",
        "010": "units_mobile_home",
        "011": "units_boat_rv_van",
    },
    "b25077": {"001": "median_value_usd"},
    "b25064": {"001": "median_gross_rent_usd"},
}


def _name(table: str, vintage: int) -> str:
    return f"acsdt5y{vintage}-{table}.dat"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    return [(f"{BASE_URL}{v}/table-based-SF/data/5YRData/{_name(t, v)}", _name(t, v))
            for t in source["fetch"]["tables"]]


def read_table(path: Path, table: str) -> pl.DataFrame:
    """Read one Summary File table, keeping county and state rows only."""
    lines = []
    with path.open(encoding="utf-8") as f:
        header = f.readline()
        lines.append(header)
        lines.extend(line for line in f if line.startswith(KEEP_PREFIXES))
    df = pl.read_csv("".join(lines).encode(), separator="|", infer_schema=False)
    rename = {"GEO_ID": "geo_id"}
    for line, name in COLUMNS[table].items():
        rename[f"{table.upper()}_E{line}"] = name
        rename[f"{table.upper()}_M{line}"] = f"{name}_moe"
    df = df.select([c for c in df.columns if c in rename]).rename(rename)
    numeric = [c for c in df.columns if c != "geo_id"]
    # Negative values are Census annotation codes (e.g. -666666666 = not computable).
    return df.with_columns(
        pl.col(c).cast(pl.Float64, strict=False).pipe(lambda e: pl.when(e < 0).then(None).otherwise(e)).alias(c)
        for c in numeric
    )


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = source["fetch"]["vintage"]
    out = None
    for t in source["fetch"]["tables"]:
        df = read_table(raw_dir / _name(t, v), t)
        out = df if out is None else out.join(df, on="geo_id", how="full", coalesce=True)
    assert out is not None
    return (
        out.with_columns(
            summary_level=pl.col("geo_id").str.slice(0, 3),
            geoid=pl.col("geo_id").str.split("US").list.get(1),
            vintage=pl.lit(v, dtype=pl.Int32),
        )
        .with_columns(state_fips=pl.col("geoid").str.slice(0, 2))
        .sort("geoid")
    )
