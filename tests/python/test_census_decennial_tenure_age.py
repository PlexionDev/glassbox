"""Decennial tenure by age of householder parses from the committed county extract (offline).

Expected values are the published 2010 SF1 table H17 and 2020 DHC table H13 counts.
"""

import zipfile
from pathlib import Path

import polars as pl

from adapters.national import census_decennial_tenure_age as m

SAMPLE = Path("data/sample/census_decennial_tenure_age")
SOURCE = {"id": "census_decennial_tenure_age", "fetch": {"states": ["PA", "NH"]}}


def _cell(df: pl.DataFrame, geoid: str, year: int, tenure: str, band: str) -> int:
    return df.filter(
        pl.col("geoid") == geoid, pl.col("year") == year, pl.col("tenure") == tenure, pl.col("age_band") == band
    )["households"].item()


def test_extract_shape_and_coverage():
    df = m.clean(SAMPLE, SOURCE)
    assert df.columns == ["geoid", "year", "tenure", "age_band", "households"]
    assert df["geoid"].n_unique() == 77  # 67 Pennsylvania + 10 New Hampshire counties
    assert set(df["year"].unique()) == {2010, 2020}
    assert set(df["tenure"].unique()) == {"owner_occupied", "renter_occupied"}
    assert set(df["age_band"].unique()) == set(m.BANDS)
    assert df.group_by("geoid", "year", "tenure").len()["len"].unique().to_list() == [9]
    assert (df["households"] >= 0).all()
    assert df["geoid"].str.len_chars().unique().to_list() == [5]


def test_allegheny_older_owners():
    df = m.clean(SAMPLE, SOURCE)
    assert _cell(df, "42003", 2010, "owner_occupied", "65_74") == 48_379
    assert _cell(df, "42003", 2020, "owner_occupied", "75_84") == 34_552


def test_layout_check_rejects_misaligned_cells(tmp_path):
    # A 2010-style zip whose cells do not satisfy total = owner + renter must fail loudly.
    geo = "SF1ST 42050000  0000001" + " " * 100
    geo = geo[:8] + "050" + "00" + "000" + "  " + "0000001" + "11" + "42" + "001"
    seg = ",".join(["SF1ST", "PA", "000", "44", "0000001"] + ["0"] * 119 + ["5"] + ["1"] * 20)
    path = tmp_path / "pa2010.sf1.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("pageo2010.sf1", geo + "\n")
        z.writestr("pa000442010.sf1", seg + "\n")
    try:
        m._parse(path, "pa", 2010)
    except ValueError as e:
        assert "layout check" in str(e)
    else:
        raise AssertionError("expected ValueError")
