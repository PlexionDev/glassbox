"""Census 2023 National Population Projections — cohort-component inputs.

What:   The national projected population by single year of age and sex (main
        series plus low- and high-immigration scenarios), and the main-series
        fertility rates, death rates and survival ratios, 2023-2045.
Why:    County and state projections borrow the national trend: how mortality
        and fertility change over time (ratio of a future year to the base
        year) is applied to local starting rates.
Input:  np2023_d1_mid / _low / _hi .csv (population, one row per sex x origin
        x race x year), np2023_a1.csv (fertility, by age 14-54), np2023_a2.csv
        (death rates, by age 0-100), np2023_a4.csv (survival ratios, 0-100).
        Only the all-origins, all-races, all-nativity totals are kept (ORIGIN 0,
        RACE 0; GROUP 0; NATIVITY 0).
Output: table `projection_inputs_national`, tidy: series ('population' |
        'fertility_rate' | 'death_rate' | 'survival_ratio'), scenario ('main' |
        'low_immigration' | 'high_immigration'), year, age (0-100, 100 = 100+),
        sex ('M' | 'F' | 'T'), value. Component series exist for the main
        scenario only. Fertility rows are sex 'F' (births per woman per year).
        Population YEAR is July 1 of that year; rate YEARs are the period
        ending June 30 of that year (Census layout notes).
Source: https://www2.census.gov/programs-surveys/popproj/datasets/2023/2023-popproj/
        (U.S. Census Bureau, Population Division; public domain, 17 U.S.C. 105).
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "projection_inputs_national"
BASE = "https://www2.census.gov/programs-surveys/popproj/datasets/2023/2023-popproj/"
FIRST_YEAR, LAST_YEAR = 2023, 2045
POP_FILES = {"np2023_d1_mid.csv": "main", "np2023_d1_low.csv": "low_immigration", "np2023_d1_hi.csv": "high_immigration"}
RATE_FILES = {  # file -> (series, column prefix)
    "np2023_a1.csv": ("fertility_rate", "ASFR_"),
    "np2023_a2.csv": ("death_rate", "ASDR_"),
    "np2023_a4.csv": ("survival_ratio", "SRAT_"),
}
SEX = {"0": "T", "1": "M", "2": "F"}


def files(source: dict) -> list[tuple[str, str]]:
    return [(BASE + n, n) for n in (*POP_FILES, *RATE_FILES)]


def _read(path: Path) -> pl.DataFrame:
    return pl.read_csv(path, infer_schema=False).filter(pl.col("YEAR").cast(pl.Int32).is_between(FIRST_YEAR, LAST_YEAR))


def _tidy(df: pl.DataFrame, prefix: str, index: list[str], series: str, scenario: str) -> pl.DataFrame:
    value_cols = [c for c in df.columns if c.startswith(prefix) and c != "TOTAL_POP"]
    return (
        df.unpivot(value_cols, index=index, variable_name="age", value_name="value")
        .with_columns(
            pl.col("age").str.replace(prefix, "").cast(pl.Int32),
            pl.col("YEAR").cast(pl.Int32).alias("year"),
            pl.col("value").cast(pl.Float64),
            pl.lit(series).alias("series"),
            pl.lit(scenario).alias("scenario"),
        )
    )


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    parts = []
    for name, scenario in POP_FILES.items():
        if not (raw_dir / name).exists():
            continue  # fixtures may hold fewer scenarios
        df = _read(raw_dir / name).filter(pl.col("ORIGIN") == "0", pl.col("RACE") == "0")
        t = _tidy(df, "POP_", ["SEX", "YEAR"], "population", scenario)
        parts.append(t.with_columns(pl.col("SEX").replace_strict(SEX).alias("sex")))
    for name, (series, prefix) in RATE_FILES.items():
        if not (raw_dir / name).exists():
            continue
        df = _read(raw_dir / name)
        if series == "fertility_rate":
            df = df.filter(pl.col("GROUP") == "0").with_columns(pl.lit("2").alias("SEX"))
        else:
            df = df.filter(pl.col("NATIVITY") == "0", pl.col("GROUP") == "0")
        t = _tidy(df, prefix, ["SEX", "YEAR"], series, "main")
        parts.append(t.with_columns(pl.col("SEX").replace_strict(SEX).alias("sex")))
    return (
        pl.concat(parts)
        .select("series", "scenario", "year", "age", "sex", "value")
        .sort("series", "scenario", "year", "sex", "age")
    )
