"""Census ACS 5-year — households by age of householder, tenure, size, bedrooms; population by age.

What:   Four table-based Summary File tables in tidy long format, at county,
        state, and state legislative district geographies:
        B01001 (sex by age), B25007 (tenure by age of householder),
        B25116 (tenure by household size by age of householder) and
        B25042 (tenure by bedrooms).
Why:    The demographics layer needs the age of owners and renters, and the
        bedroom stock, where legislation applies: states, counties and
        legislative districts. Older owners release homes as they age, and
        the districts that vote on the bills need their own age pyramids.
Input:  acsdt5y{vintage}-{table}.dat, pipe-delimited, one row per geography,
        columns GEO_ID | {TABLE}_E001 | {TABLE}_M001 | ...
Output: table `acs5_households_age`, one row per geography x table x line:
        geoid (the full GEO_ID string, e.g. 0500000US42003 or
        612U900US42001101), sumlev, table, line, label, estimate, moe.
        Summary levels, as they appear in the file's GEO_ID prefix:
        050 county, 040 state, 610 state senate (upper) district, 620 state
        house (lower) district, 612 county part of an upper district, 622
        county part of a lower district. Nebraska has no lower districts.
        An optional `fetch.states` list of state FIPS codes keeps only those
        states; without it every state is kept.
Source: https://www2.census.gov/programs-surveys/acs/summary_file/ (public domain).
Terms:  U.S. Government work, no copyright (17 U.S.C. 105). Census states the
        ACS is "freely available for public use. You do not need permission
        to use American Community Survey data." Cite "Source: U.S. Census
        Bureau, American Community Survey 2020-2024 5-year estimates".
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "acs5_households_age"
BASE_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/"
# GEO_ID prefixes (first 9 characters), checked against the 2024 file:
# 050 county, 040 state, 610 upper district, 620 lower district, 612 / 622 county parts.
PREFIXES = ("0500000US", "0400000US", "610U900US", "620L900US", "612U900US", "622L900US")

_AGES = [
    "under_5", "5_9", "10_14", "15_17", "18_19", "20", "21", "22_24", "25_29", "30_34", "35_39", "40_44",
    "45_49", "50_54", "55_59", "60_61", "62_64", "65_66", "67_69", "70_74", "75_79", "80_84", "85_plus",
]
_HH_AGES = ["15_24", "25_34", "35_44", "45_54", "55_59", "60_64", "65_74", "75_84", "85_plus"]


def _b01001() -> dict[int, str]:
    labels = {1: "total", 2: "male_total", 26: "female_total"}
    for i, age in enumerate(_AGES):
        labels[3 + i] = f"male_{age}"
        labels[27 + i] = f"female_{age}"
    return labels


def _b25007() -> dict[int, str]:
    labels = {1: "total", 2: "owner_total", 12: "renter_total"}
    for i, age in enumerate(_HH_AGES):
        labels[3 + i] = f"owner_{age}"
        labels[13 + i] = f"renter_{age}"
    return labels


def _b25116() -> dict[int, str]:
    labels = {1: "total", 2: "owner_total", 13: "renter_total"}
    bands = ["15_54", "55_64", "65_74", "75_plus"]
    for tenure, start in (("owner", 3), ("renter", 14)):
        labels[start] = f"{tenure}_1p_total"
        labels[start + 5] = f"{tenure}_2p_plus_total"
        for i, band in enumerate(bands):
            labels[start + 1 + i] = f"{tenure}_1p_{band}"
            labels[start + 6 + i] = f"{tenure}_2p_plus_{band}"
    return labels


def _b25042() -> dict[int, str]:
    labels = {1: "total", 2: "owner_total", 9: "renter_total"}
    for tenure, start in (("owner", 3), ("renter", 10)):
        for i, beds in enumerate(["0_bed", "1_bed", "2_bed", "3_bed", "4_bed", "5_plus_bed"]):
            labels[start + i] = f"{tenure}_{beds}"
    return labels


# Line numbers -> readable labels, checked against the Census table shells (ACS20245YR_Table_Shells.txt).
LABELS = {"b01001": _b01001(), "b25007": _b25007(), "b25116": _b25116(), "b25042": _b25042()}


def _name(table: str, vintage: int) -> str:
    return f"acsdt5y{vintage}-{table}.dat"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    return [(f"{BASE_URL}{v}/table-based-SF/data/5YRData/{_name(t, v)}", _name(t, v))
            for t in source["fetch"]["tables"]]


def _keep(line: str, states: tuple[str, ...], prefixes: tuple[str, ...] = PREFIXES) -> bool:
    if not line.startswith(prefixes):
        return False
    return not states or line[9:11] in states  # the state FIPS follows the nine-character prefix


def read_table(path: Path, table: str, states: tuple[str, ...] = (), prefixes: tuple[str, ...] = PREFIXES) -> pl.DataFrame:
    """Read one Summary File table into long format, keeping the wanted geographies only (`prefixes`, default
    PREFIXES; the place data knowledge base also keeps county subdivisions, D-291)."""
    with path.open(encoding="utf-8") as f:
        header = f.readline()
        body = [line for line in f if _keep(line, states, prefixes)]
    df = pl.read_csv("".join([header, *body]).encode(), separator="|", infer_schema=False)
    # Negative values are Census annotation codes (e.g. -666666666 = not computable); other text becomes null.
    num = lambda c: pl.col(c).cast(pl.Float64, strict=False).pipe(lambda e: pl.when(e < 0).then(None).otherwise(e))  # noqa: E731
    labels = LABELS[table]
    prefix = table.upper()
    parts = []
    for line, label in labels.items():
        parts.append(df.select(
            pl.col("GEO_ID").alias("geoid"),
            pl.lit(table).alias("table"),
            pl.lit(line, dtype=pl.Int32).alias("line"),
            pl.lit(label).alias("label"),
            num(f"{prefix}_E{line:03d}").alias("estimate"),
            num(f"{prefix}_M{line:03d}").alias("moe"),
        ))
    return pl.concat(parts)


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = source["fetch"]["vintage"]
    states = tuple(source["fetch"].get("states") or ())
    prefixes = tuple(source["fetch"].get("prefixes") or PREFIXES)
    out = pl.concat([read_table(raw_dir / _name(t, v), t, states, prefixes) for t in source["fetch"]["tables"]])
    return (
        out.with_columns(sumlev=pl.col("geoid").str.slice(0, 3))
        .select("geoid", "sumlev", "table", "line", "label", "estimate", "moe")
        .sort("geoid", "table", "line")
    )
