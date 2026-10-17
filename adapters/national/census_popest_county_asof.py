"""Census Population Estimates — county population by five-year age group, AS PUBLISHED in earlier vintages.

What:   July 1 resident population estimates for every county, by five-year age group (0-4, 5-9, ..., 80-84, 85+;
        both sexes), from one archived county-characteristics vintage (cc-est{V}-alldata): Vintage 2009 (2000-based,
        one file per state, July 2000-2009) or Vintages 2011-2019 (2010-based, one national file, July 2010-V).
        No Vintage 2010 county-by-age release is archived (popest/datasets/2010/ holds only the 2010 evaluation
        estimates).
Why:    E-067 (as-of household growth): each back-test origin may use only the population by age that was public on
        its information date, not today's revised series (Vintage 2025, census_popest_county) or the 2020 census.
Input:  Vintage 2009: cc-est2009-alldata-{st}.csv per state; Vintages 2011-2019: cc-est{V}-alldata.csv. YEAR codes:
        1 = April 1 census, 2 = April 1 estimates base, 3.. = July 1 of the decade's first year onward. AGEGRP 0 is the
        total, 1-18 the five-year groups.
Output: table `population_county_agegrp_asof` (never written to data/processed; E-067 writes it under outputs/):
        vintage, geoid (5-digit), year (July 1 estimate year), agegrp (1-18), population (TOT_POP).
Source: https://www2.census.gov/programs-surveys/popest/datasets/{2000-2009|2010-V}/counties/asrh/ (U.S. Census
        Bureau, Population Estimates Program; public domain, 17 U.S.C. 105). Release months from the layout files
        (cc-est{V}-alldata.pdf): V2011 May 2012; V2012-V2017 June of the following year.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "population_county_agegrp_asof"
BASE = "https://www2.census.gov/programs-surveys/popest/datasets/"
VINTAGES = (2009, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019)
# Release month of each vintage's county characteristics (layout PDFs; V2009, V2018, V2019 by the same June schedule).
RELEASE = {2009: (2010, 6), 2011: (2012, 5), **{v: (v + 1, 6) for v in range(2012, 2020)}}
STATES = ("01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22",
          "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41",
          "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56")


def first_july_year(vintage: int) -> int:
    return 2000 if vintage < 2010 else 2010


def files(source: dict) -> list[tuple[str, str]]:
    v = int(source["fetch"]["vintage"])
    if v not in VINTAGES:
        raise ValueError(f"Vintage {v}: no archived county-characteristics file (archived: {VINTAGES})")
    if v == 2009:
        return [(f"{BASE}2000-2009/counties/asrh/cc-est2009-alldata-{st}.csv", f"cc-est2009-alldata-{st}.csv") for st in STATES]
    return [(f"{BASE}2010-{v}/counties/asrh/cc-est{v}-alldata.csv", f"cc-est{v}-alldata.csv")]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = int(source["fetch"]["vintage"])
    paths = [raw_dir / name for _, name in files(source)]
    frames = []
    for p in paths:
        df = pl.read_csv(p, infer_schema=False, encoding="utf8-lossy", columns=["STATE", "COUNTY", "YEAR", "AGEGRP", "TOT_POP"])
        frames.append(df)
    df = pl.concat(frames)
    year0 = first_july_year(v)
    out = (df.with_columns(pl.col("YEAR").cast(pl.Int32), pl.col("AGEGRP").cast(pl.Int32))
           .filter((pl.col("YEAR") >= 3) & (pl.col("AGEGRP") >= 1))  # July 1 estimates; five-year groups only
           .select(pl.lit(v, dtype=pl.Int32).alias("vintage"),
                   (pl.col("STATE").str.zfill(2) + pl.col("COUNTY").str.zfill(3)).alias("geoid"),
                   (pl.col("YEAR") - 3 + year0).alias("year"),
                   pl.col("AGEGRP").alias("agegrp"),
                   pl.col("TOT_POP").cast(pl.Int64).alias("population"))
           .sort("geoid", "year", "agegrp"))
    last = out["year"].max()
    if last != v:
        raise ValueError(f"Vintage {v}: last July estimate year is {last}, expected {v} (YEAR codes changed?)")
    return out
