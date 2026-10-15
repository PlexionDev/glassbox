"""Census Population Estimates — county population by single year of age and sex.

What:   July 1 population estimates for every county (and county-equivalent,
        including Connecticut's planning regions), by single year of age
        (0-84, with 85 meaning 85 and over) and sex, Vintage 2025.
Why:    The starting population for the age-structure and housing-release
        projections (cohort-component base): how many people of each age and
        sex live in each county today.
Input:  cc-est2025-syasex.csv (about 105 MB, one row per county x date x age).
        YEAR codes: 1 = April 1 2020 base, 2-7 = July 1 2020 ... July 1 2025.
Output: table `population_county_age_sex`, one row per county x year x age x
        sex: geoid (5-digit), year (2020-2025, the July 1 estimate date), age
        (0-85, 85 = 85+), sex ('M'/'F'), population. The April 1 2020 base
        (YEAR code 1) is dropped: it is a census-base date, not an annual
        estimate, and would duplicate 2020.
Source: https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/asrh/
        (U.S. Census Bureau, Population Estimates Program; public domain,
        17 U.S.C. 105). Layout: .../technical-documentation/file-layouts/2020-2025/CC-EST2025-SYASEX.pdf
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "population_county_age_sex"
BASE = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/asrh/"
LIVE = "cc-est2025-syasex.csv"
EXTRACT = "cc-est2025-syasex-extract.csv.gz"  # committed fixture: same columns, a few states, two dates
FIXTURE_FILES = [EXTRACT]
YEAR_OFFSET = 2018  # YEAR code n (2-7) is the July 1 estimate of 2018 + n


def files(source: dict) -> list[tuple[str, str]]:
    return [(BASE + LIVE, LIVE)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    path = raw_dir / LIVE if (raw_dir / LIVE).exists() else raw_dir / EXTRACT
    df = pl.read_csv(path, infer_schema=False, encoding="utf8-lossy")
    df = df.rename({c: c.lstrip("﻿").strip('"') for c in df.columns})
    return (
        df.filter(pl.col("YEAR") != "1")  # drop the April 1 2020 base
        .select(
            (pl.col("STATE") + pl.col("COUNTY")).alias("geoid"),
            (pl.col("YEAR").cast(pl.Int32) + YEAR_OFFSET).alias("year"),
            pl.col("AGE").cast(pl.Int32).alias("age"),
            pl.col("TOT_MALE").cast(pl.Int64).alias("M"),
            pl.col("TOT_FEMALE").cast(pl.Int64).alias("F"),
        )
        .unpivot(["M", "F"], index=["geoid", "year", "age"], variable_name="sex", value_name="population")
        .sort("geoid", "year", "age", "sex")
    )
