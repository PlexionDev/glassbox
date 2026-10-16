"""BLS LAUS county annual averages: parse the committed fixture (PA, NH, RI, CA)."""

from pathlib import Path

import polars as pl

from adapters.national import bls_laus as m

SAMPLE = Path("data/sample/bls_laus_county")
SOURCE = {"id": "bls_laus_county", "fetch": {"years": [2000, 2025]}}


def _df() -> pl.DataFrame:
    return m.clean(SAMPLE, SOURCE)


def test_known_value_allegheny_2019():
    row = _df().filter((pl.col("geoid") == "42003") & (pl.col("year") == 2019)).row(0, named=True)
    # Read from the downloaded laucnty19.xlsx (BLS release of May 2026; annual revisions can change it).
    assert (row["labor_force"], row["employed"], row["unemployed"], row["unemployment_rate_pct"]) == (668666, 641890, 26776, 4.0)
    assert row["state_fips"] == "42"


def test_schema_and_coverage():
    df = _df()
    assert dict(df.schema) == m.SCHEMA
    assert set(df["state_fips"].unique()) == {"42", "33", "44", "06"}
    assert df.filter(pl.col("state_fips") == "42")["geoid"].n_unique() == 67
    assert df.filter(pl.col("state_fips") == "33")["geoid"].n_unique() == 10
    assert df["year"].min() == 2000 and df["year"].max() == 2025
    assert df["geoid"].str.len_chars().eq(5).all()


def test_unique_geoid_year():
    df = _df()
    assert df.select("geoid", "year").is_unique().all()


def test_rates_and_identity():
    df = _df().drop_nulls()
    assert df["unemployment_rate_pct"].is_between(0, 40).all()
    # Labor force = employed + unemployed; BLS rounds each to a whole person.
    assert ((df["labor_force"] - df["employed"] - df["unemployed"]).abs() <= 1).all()
    # The published rate is unemployed / labor force, rounded to one decimal.
    assert ((df["unemployed"] / df["labor_force"] * 100 - df["unemployment_rate_pct"]).abs() <= 0.06).all()


def test_files_one_workbook_per_year():
    f = m.files(SOURCE)
    assert f[0] == ("https://www.bls.gov/lau/laucnty00.xlsx", "laucnty00.xlsx") and len(f) == 26
