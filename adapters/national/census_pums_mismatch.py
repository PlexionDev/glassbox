"""Census PUMS — households by tenure, householder age, bedrooms and household size, by county.

What:   Weighted household counts (WGTP) cross-tabulated by tenure (owner,
        renter), age of householder (under 35, 35-54, 55-64, 65-74, 75-84,
        85 and over), bedrooms (0 to 5 or more) and household size (1 to 5 or
        more persons), for each county.
Why:    No published table crosses bedrooms, household size and householder
        age at county level. Older owners often live alone or in pairs in
        homes with three or more bedrooms; the cross-tab shows how many
        bedrooms of that kind a county holds, by tenure, so the housing
        they release can be compared with the households that need it.
Input:  csv_h{st}.zip from the ACS 2020-2024 5-year PUMS (housing records, one
        zip per state); the Census 2020 tract-to-2020-PUMA relationship file;
        and ACS table B25003 (tenure) at tract level from the table-based
        Summary File, used to share each PUMA among its counties.
Method: 1) sum WGTP by PUMA x tenure x age band x bedrooms x size;
        2) for every PUMA, each county's share is the number of occupied
           homes of that tenure in the county's tracts inside the PUMA
           (B25003 owner and renter counts), as a fraction of the PUMA's
           total; a PUMA with no counted homes falls back to all occupied
           homes, then to the tract count;
        3) county cell = sum over PUMAs of share x PUMA cell.
        Cell counts are estimates. A PUMA that spans several counties is
        divided in proportion to tract households, so within-PUMA differences
        between those counties are not captured. Connecticut's planning
        regions do not match the 2020 relationship file's counties, so
        Connecticut is not supported.
Output: table `pums_bedrooms_household_size`, columns geoid (5-digit county),
        tenure, age_band, bedrooms (5 = 5+), persons (household size, 5 = 5+),
        households (estimate). Zero cells are omitted. Only aggregates are
        stored: no PUMS record is kept, and the committed fixture holds only
        the county cross-tab (`FIXTURE_FILES`).
Source: https://www2.census.gov/programs-surveys/acs/data/pums/2024/5-Year/
        (public domain); relationship file at
        https://www2.census.gov/geo/docs/maps-data/data/rel2020/
Terms:  U.S. Government work, no copyright (17 U.S.C. 105). PUMS protects
        confidentiality by design (geography, top-coding and disclosure
        avoidance are applied by the Bureau before release); this adapter
        publishes aggregates only. Cite "Source: U.S. Census Bureau, American
        Community Survey 2020-2024 5-year Public Use Microdata Sample".
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "pums_bedrooms_household_size"
PUMS_URL = "https://www2.census.gov/programs-surveys/acs/data/pums/{vintage}/5-Year/csv_h{st}.zip"
REL_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/2020_Census_Tract_to_2020_PUMA.txt"
REL_NAME = "2020_Census_Tract_to_2020_PUMA.txt"
ACS_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/{vintage}/table-based-SF/data/5YRData/acsdt5y{vintage}-b25003.dat"
CROSSTAB = "pums_county_crosstab.csv"  # the committed fixture: aggregated county cross-tab, never PUMS records
FIXTURE_FILES = [CROSSTAB]

AGE_BANDS = ["under_35", "35_54", "55_64", "65_74", "75_84", "85_plus"]
OUT_COLUMNS = ["geoid", "tenure", "age_band", "bedrooms", "persons", "households"]


def _pums_name(st: str) -> str:
    return f"csv_h{st}.zip"


def _acs_name(vintage: int) -> str:
    return f"acsdt5y{vintage}-b25003.dat"


def files(source: dict) -> list[tuple[str, str]]:
    fetch = source["fetch"]
    v = fetch["vintage"]
    out = [(PUMS_URL.format(vintage=v, st=st), _pums_name(st)) for st in fetch["states"]]
    return [*out, (REL_URL, REL_NAME), (ACS_URL.format(vintage=v), _acs_name(v))]


def age_band_expr(col: str = "HHLDRAGEP") -> pl.Expr:
    age = pl.col(col)
    return (
        pl.when(age < 35).then(pl.lit("under_35"))
        .when(age < 55).then(pl.lit("35_54"))
        .when(age < 65).then(pl.lit("55_64"))
        .when(age < 75).then(pl.lit("65_74"))
        .when(age < 85).then(pl.lit("75_84"))
        .otherwise(pl.lit("85_plus"))
    )


def puma_crosstab(zip_path: Path) -> pl.DataFrame:
    """Weighted occupied housing units by PUMA x tenure x age band x bedrooms x size, from one state zip."""
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        raw = z.read(member)
    cols = ["STATE", "PUMA", "WGTP", "NP", "TYPEHUGQ", "TEN", "BDSP", "HHLDRAGEP"]
    df = pl.read_csv(io.BytesIO(raw), columns=cols, infer_schema=False)
    return (
        df.with_columns(pl.col("WGTP", "NP", "BDSP", "HHLDRAGEP").cast(pl.Int64, strict=False))
        .filter(pl.col("TYPEHUGQ") == "1", pl.col("TEN").is_in(["1", "2", "3", "4"]), pl.col("WGTP") > 0, pl.col("NP") >= 1)
        .select(
            pl.col("STATE").alias("state_fips"),
            pl.col("PUMA").alias("puma"),
            # Owned (with or without a loan) versus rented or occupied without payment of rent.
            pl.when(pl.col("TEN").is_in(["1", "2"])).then(pl.lit("owner")).otherwise(pl.lit("renter")).alias("tenure"),
            age_band_expr().alias("age_band"),
            pl.col("BDSP").clip(0, 5).cast(pl.Int32).alias("bedrooms"),
            pl.col("NP").clip(1, 5).cast(pl.Int32).alias("persons"),
            pl.col("WGTP"),
        )
        .group_by("state_fips", "puma", "tenure", "age_band", "bedrooms", "persons")
        .agg(pl.col("WGTP").sum().cast(pl.Float64).alias("households"))
    )


def tract_households(path: Path, state_fips: set[str]) -> pl.DataFrame:
    """Owner and renter occupied homes per tract (ACS B25003 estimates), keyed by 11-digit tract GEOID."""
    prefixes = tuple(f"1400000US{s}" for s in state_fips)
    with path.open(encoding="utf-8") as f:
        header = f.readline()
        body = [line for line in f if line.startswith(prefixes)]
    df = pl.read_csv("".join([header, *body]).encode(), separator="|", infer_schema=False)
    num = lambda c: pl.col(c).cast(pl.Float64, strict=False).fill_null(0.0).clip(lower_bound=0.0)  # noqa: E731
    return df.select(
        pl.col("GEO_ID").str.slice(9).alias("tract"),
        num("B25003_E002").alias("owner"),
        num("B25003_E003").alias("renter"),
    )


def puma_county_shares(rel_path: Path, tracts: pl.DataFrame) -> pl.DataFrame:
    """Share of each PUMA's homes (by tenure) that lie in each county: state_fips, puma, geoid, tenure, share."""
    rel = pl.read_csv(rel_path, infer_schema=False, encoding="utf8-lossy").rename(lambda c: c.strip("﻿"))
    rel = rel.select(
        pl.col("STATEFP").alias("state_fips"),
        pl.col("PUMA5CE").alias("puma"),
        (pl.col("STATEFP") + pl.col("COUNTYFP")).alias("geoid"),
        (pl.col("STATEFP") + pl.col("COUNTYFP") + pl.col("TRACTCE")).alias("tract"),
    )
    joined = rel.join(tracts, on="tract", how="inner").with_columns(
        all=pl.col("owner") + pl.col("renter"), tracts=pl.lit(1.0)
    )
    by_county = joined.group_by("state_fips", "puma", "geoid").agg(
        pl.col("owner").sum(), pl.col("renter").sum(), pl.col("all").sum(), pl.col("tracts").sum()
    )
    parts = []
    for tenure in ("owner", "renter"):
        w = by_county.with_columns(
            # Tenure count, else all occupied homes, else tract count (PUMA-wide totals decide the fallback).
            pl.col(tenure).sum().over("state_fips", "puma").alias("t_tenure"),
            pl.col("all").sum().over("state_fips", "puma").alias("t_all"),
        ).with_columns(
            pl.when(pl.col("t_tenure") > 0).then(pl.col(tenure))
            .when(pl.col("t_all") > 0).then(pl.col("all"))
            .otherwise(pl.col("tracts")).alias("weight")
        )
        w = w.with_columns((pl.col("weight") / pl.col("weight").sum().over("state_fips", "puma")).alias("share"))
        parts.append(w.select("state_fips", "puma", "geoid", pl.lit(tenure).alias("tenure"), "share"))
    return pl.concat(parts)


def allocate(puma_cells: pl.DataFrame, shares: pl.DataFrame) -> pl.DataFrame:
    """Spread each PUMA cross-tab cell over its counties by share, then sum to county cells."""
    return (
        puma_cells.join(shares, on=["state_fips", "puma", "tenure"], how="inner")
        .with_columns((pl.col("households") * pl.col("share")).alias("households"))
        .group_by("geoid", "tenure", "age_band", "bedrooms", "persons")
        .agg(pl.col("households").sum())
        .filter(pl.col("households") > 0)
        .with_columns(pl.col("households").round(3))
        .select(OUT_COLUMNS)
    )


def aggregate(raw_dir: Path, source: dict) -> pl.DataFrame:
    """Build the county cross-tab from the raw PUMS zips, relationship file and B25003 tract counts."""
    fetch = source["fetch"]
    cells = pl.concat([puma_crosstab(raw_dir / _pums_name(st)) for st in fetch["states"]])
    tracts = tract_households(raw_dir / _acs_name(fetch["vintage"]), set(cells["state_fips"].unique()))
    return allocate(cells, puma_county_shares(raw_dir / REL_NAME, tracts))


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    fixture = raw_dir / CROSSTAB
    if fixture.exists():  # offline run: the committed county cross-tab stands in for the raw downloads
        df = pl.read_csv(fixture, schema_overrides={"geoid": pl.Utf8, "bedrooms": pl.Int32, "persons": pl.Int32,
                                                    "households": pl.Float64})
    else:
        df = aggregate(raw_dir, source)
    # Tenure labels say what they mean ("owner" alone reads like a property-owner name field to the R5 check).
    df = df.with_columns(pl.col("tenure").replace({"owner": "owner_occupied", "renter": "renter_occupied"}))
    return df.select(OUT_COLUMNS).sort("geoid", "tenure", "age_band", "bedrooms", "persons")
