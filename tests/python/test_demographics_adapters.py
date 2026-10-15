"""Demographics adapters parse their committed fixtures (data/sample/) correctly.

Expected values are checked against the published files (Census Vintage 2025
county estimates, Census 2023 National Projections, NCHS life tables).
"""

from pathlib import Path

import polars as pl
import pytest

from adapters.national import census_popest_county, census_popproj_national, nchs_life_tables

SAMPLE = Path("data/sample")
SOURCE = {"fetch": {}}


def test_popest_county_shape_and_totals():
    df = census_popest_county.clean(SAMPLE / "census_popest_county", SOURCE)
    assert df.columns == ["geoid", "year", "age", "sex", "population"]
    assert sorted(df["year"].unique().to_list()) == [2020, 2025]  # fixture keeps two dates; the April base is dropped
    assert sorted(df["age"].unique().to_list()) == list(range(86))
    assert set(df["sex"].unique()) == {"M", "F"}
    assert df["geoid"].str.len_chars().unique().to_list() == [5]
    pa = df.filter(pl.col("geoid").str.starts_with("42"), pl.col("year") == 2025)
    assert pa["geoid"].n_unique() == 67
    assert df.filter(pl.col("geoid").str.starts_with("33"))["geoid"].n_unique() == 10  # NH counties
    assert df.filter(pl.col("geoid").str.starts_with("06"))["geoid"].n_unique() == 58  # CA counties
    # One row per county x year x age x sex.
    assert df.select("geoid", "year", "age", "sex").is_duplicated().sum() == 0


def test_popest_county_known_values():
    df = census_popest_county.clean(SAMPLE / "census_popest_county", SOURCE)
    pa85 = df.filter(pl.col("geoid").str.starts_with("42"), pl.col("year") == 2025, pl.col("age") == 85)
    assert pa85["population"].sum() == 327_495  # Pennsylvania, 85 and over, July 1 2025
    assert pa85.filter(pl.col("sex") == "F")["population"].sum() == 209_457
    allegheny = df.filter(pl.col("geoid") == "42003", pl.col("year") == 2025, pl.col("age") == 85)
    assert allegheny.sort("sex")["population"].to_list() == [21_229, 11_213]  # F, M


def test_popproj_series_and_scenarios():
    df = census_popproj_national.clean(SAMPLE / "census_popproj_national", SOURCE)
    assert df.columns == ["series", "scenario", "year", "age", "sex", "value"]
    assert sorted(df["year"].unique().to_list()) == list(range(2025, 2031))
    assert set(df["series"].unique()) == {"population", "fertility_rate", "death_rate", "survival_ratio"}
    pop = df.filter(pl.col("series") == "population")
    assert set(pop["scenario"].unique()) == {"main", "low_immigration", "high_immigration"}
    assert set(pop["sex"].unique()) == {"M", "F", "T"}
    assert pop["age"].max() == 100
    fert = df.filter(pl.col("series") == "fertility_rate")
    assert set(fert["sex"].unique()) == {"F"} and fert["age"].min() == 14 and fert["age"].max() == 54


def test_popproj_known_values():
    df = census_popproj_national.clean(SAMPLE / "census_popproj_national", SOURCE)
    main = df.filter(pl.col("scenario") == "main", pl.col("year") == 2025)
    def val(series, age, sex):
        return main.filter(pl.col("series") == series, pl.col("age") == age, pl.col("sex") == sex)["value"].item()
    assert val("population", 85, "T") == 1_063_680
    assert val("death_rate", 75, "M") == pytest.approx(0.0323)
    assert val("survival_ratio", 65, "M") < 1
    # Male + female population equals the total at every age.
    pop = main.filter(pl.col("series") == "population").pivot(on="sex", index="age", values="value")
    assert ((pop["M"] + pop["F"]) == pop["T"]).all()
    # High immigration adds people relative to low.
    hi = df.filter(pl.col("scenario") == "high_immigration", pl.col("series") == "population", pl.col("sex") == "T")["value"].sum()
    lo = df.filter(pl.col("scenario") == "low_immigration", pl.col("series") == "population", pl.col("sex") == "T")["value"].sum()
    assert hi > lo


def test_nchs_life_tables_rows_and_values():
    df = nchs_life_tables.clean(SAMPLE / "nchs_state_life_tables", SOURCE)
    assert df.columns == ["state_fips", "sex", "age", "qx", "lx", "ex", "table_year"]
    assert set(df["state_fips"].unique()) == {"00", "33", "42"}
    assert df.group_by("state_fips", "sex").len()["len"].unique().to_list() == [101]  # ages 0-100
    us = df.filter(pl.col("state_fips") == "00", pl.col("sex") == "T").sort("age")
    assert us["table_year"].unique().to_list() == [2024]
    assert us.filter(pl.col("age") == 65)["qx"].item() == pytest.approx(0.012723, abs=1e-6)
    assert us.filter(pl.col("age") == 75)["qx"].item() == pytest.approx(0.027586, abs=1e-6)
    assert us.filter(pl.col("age") == 85)["qx"].item() == pytest.approx(0.078467, abs=1e-6)
    assert us["lx"][0] == 100_000 and us["qx"][100] == 1.0
    pa = df.filter(pl.col("state_fips") == "42", pl.col("sex") == "T", pl.col("age") == 0)
    assert pa["qx"].item() == pytest.approx(0.0056863, abs=1e-6)
    assert pa["table_year"].item() == 2022


def test_nchs_mortality_rises_with_age_and_men_exceed_women():
    df = nchs_life_tables.clean(SAMPLE / "nchs_state_life_tables", SOURCE)
    at = lambda s, a: df.filter(pl.col("state_fips") == "33", pl.col("sex") == s, pl.col("age") == a)["qx"].item()
    assert at("T", 85) > at("T", 75) > at("T", 65)
    assert at("M", 75) > at("F", 75)
    assert (df["qx"].is_between(0, 1)).all()
