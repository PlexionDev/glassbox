"""American Community Survey 5-year — housing tables (table-based Summary File).

What:   Housing stock (B25001), units in structure (B25024), tenure by units
        in structure (B25032), year built (B25034), occupancy and vacancy status
        (B25002, B25004), median home value (B25077)
        and median gross rent (B25064) for every county and state.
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
# Wider geography for the place data knowledge base (D-291): state, counties, county subdivisions (municipalities),
# Senate and House districts. Used by read_raw(); the model's tables keep KEEP_PREFIXES.
KB_PREFIXES = ("0400000US", "0500000US", "0600000US", "610U900US", "620L900US")

# Census line numbers -> readable names (estimate E and margin of error M).
# Line labels checked against the Census table shells (ACS20245YR_Table_Shells.txt).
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
    "b25032": {  # tenure by units in structure (occupied homes)
        "001": "occupied_units_total",
        "003": "owner_1_detached",
        "014": "renter_1_detached",
    },
    "b25034": {  # year structure built
        "001": "year_built_total",
        "002": "built_2020_later",
        "003": "built_2010_2019",
        "004": "built_2000_2009",
        "005": "built_1990_1999",
        "006": "built_1980_1989",
        "007": "built_1970_1979",
        "008": "built_1960_1969",
        "009": "built_1950_1959",
        "010": "built_1940_1949",
        "011": "built_1939_earlier",
    },
    "b25002": {"001": "occupancy_total", "002": "occupied", "003": "vacant"},
    "b25004": {  # vacancy status
        "002": "vacant_for_rent",
        "003": "vacant_rented_not_occupied",
        "004": "vacant_for_sale",
        "005": "vacant_sold_not_occupied",
        "006": "vacant_seasonal",
        "008": "vacant_other",  # "other vacant": long-term vacant homes, the rehab lens's base (D-061)
    },
    "b25003": {"001": "tenure_total", "002": "owner_occupied", "003": "renter_occupied"},
    "b19013": {"001": "median_household_income_usd"},
    "b25103": {"001": "median_real_estate_taxes_usd"},
    "b25107": {"002": "median_value_built_2020_later_usd"},  # the local value of new homes (D-061)
    "b19080": {"003": "household_income_p60_usd", "004": "household_income_p80_usd"},  # quintile upper limits  # owner homes; effective tax rate = taxes ÷ median value
    "b25077": {"001": "median_value_usd"},
    "b25064": {"001": "median_gross_rent_usd"},
}


def _name(table: str, vintage: int) -> str:
    return f"acsdt5y{vintage}-{table}.dat"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    return [(f"{BASE_URL}{v}/table-based-SF/data/5YRData/{_name(t, v)}", _name(t, v))
            for t in source["fetch"]["tables"]]


def read_table(path: Path, table: str, keep: tuple[str, ...] = KEEP_PREFIXES) -> pl.DataFrame:
    """Read one Summary File table, keeping county and state rows only (retrocast builds also keep places)."""
    lines = []
    with path.open(encoding="utf-8") as f:
        header = f.readline()
        lines.append(header)
        lines.extend(line for line in f if line.startswith(keep))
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


def read_raw(path: Path, prefixes: tuple[str, ...] = KB_PREFIXES, states: tuple[str, ...] = ()) -> dict[str, dict[str, str]]:
    """Every cell of one Summary File table for the wanted geographies, as published (text, annotation codes kept):
    {GEO_ID: {column: value}}. `states` (two-digit FIPS) limits the rows to those states."""
    out: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8") as f:
        cols = f.readline().rstrip("\r\n").split("|")
        for line in f:
            if not line.startswith(prefixes) or (states and line[9:11] not in states):
                continue
            vals = line.rstrip("\r\n").split("|")
            if len(vals) != len(cols):
                raise ValueError(f"{path.name}: {vals[0]} has {len(vals)} fields, expected {len(cols)}")
            out[vals[0]] = dict(zip(cols[1:], vals[1:]))
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = source["fetch"]["vintage"]
    out = None
    for t in source["fetch"]["tables"]:
        df = read_table(raw_dir / _name(t, v), t, tuple(source["fetch"].get("keep_prefixes", KEEP_PREFIXES)))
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
