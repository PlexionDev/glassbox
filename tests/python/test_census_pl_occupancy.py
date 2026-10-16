"""Decennial PL 94-171 table H1 (occupancy status) parses from the committed county extract (offline)."""

import zipfile
from pathlib import Path

import polars as pl

from adapters.national import census_pl_occupancy as m

SAMPLE = Path("data/sample/census_pl_occupancy")
SOURCE = {"id": "census_pl_occupancy", "fetch": {"states": ["PA", "NH", "RI"]}}


def test_extract_shape_and_coverage():
    df = m.clean(SAMPLE, SOURCE)
    assert df.columns == ["geoid", "state_fips", "year", "housing_units", "occupied", "vacant"]
    assert df["geoid"].n_unique() == 82  # 67 Pennsylvania + 10 New Hampshire + 5 Rhode Island counties
    assert set(df["state_fips"].unique()) == {"42", "33", "44"}
    assert set(df["year"].unique()) == {2010, 2020}
    assert df["geoid"].str.len_chars().unique().to_list() == [5]
    assert (df["geoid"].str.slice(0, 2) == df["state_fips"]).all()


def test_unique_and_consistent():
    df = m.clean(SAMPLE, SOURCE)
    assert df.select("geoid", "year").is_duplicated().sum() == 0
    assert (df["housing_units"] == df["occupied"] + df["vacant"]).all()
    assert (df["vacant"] >= 0).all()


def test_allegheny_known_values():
    # Read from the published PL 94-171 files: table H1 for Allegheny County, PA (42003).
    df = m.clean(SAMPLE, SOURCE).filter(pl.col("geoid") == "42003")
    r10 = df.filter(pl.col("year") == 2010).row(0, named=True)
    r20 = df.filter(pl.col("year") == 2020).row(0, named=True)
    assert (r10["housing_units"], r10["occupied"], r10["vacant"]) == (589_201, 533_960, 55_241)
    assert (r20["housing_units"], r20["occupied"], r20["vacant"]) == (602_095, 551_013, 51_082)


def test_layout_check_rejects_inconsistent_cells(tmp_path):
    # A 2020-style zip whose H1 cells do not satisfy total = occupied + vacant must fail loudly.
    geo = "|".join(["PLST", "PA", "050", "00", "00", "000", "00", "0000001", "0500000US42001", "42001"])
    seg = "|".join(["PLST", "PA", "000", "02", "0000001"] + ["0"] * 144 + ["10", "5", "4"])
    path = tmp_path / "pa2020.pl.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("pageo2020.pl", geo + "\n")
        z.writestr("pa000022020.pl", seg + "\n")
    try:
        m._parse(path, "pa", 2020)
    except ValueError as e:
        assert "layout check" in str(e)
    else:
        raise AssertionError("expected ValueError")
