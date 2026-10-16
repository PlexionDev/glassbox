"""PNNL-33270 climate-zone adapter: parses the committed PDF extract and joins to Census counties.

Expected values are read off the published report (Appendix county table).
"""

import json
import shutil
from pathlib import Path

import polars as pl
import pytest


from adapters.national import pnnl_climate_zones as cz  # noqa: E402

SAMPLE = Path("data/sample")
SOURCE = {"id": "pnnl_climate_zones_county", "fetch": {"url": "https://www.osti.gov/servlets/purl/1893981", "gazetteer_vintage": 2024}}
STATES = {"PA", "NH", "FL", "CA", "MN", "AK"}


@pytest.fixture(scope="module")
def raw(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("raw") / "pnnl_climate_zones_county"
    d.mkdir()
    shutil.copy(SAMPLE / "pnnl_climate_zones_county" / cz.PDF, d)
    shutil.copytree(SAMPLE / "census_gazetteer_counties", d.parent / "census_gazetteer_counties")
    return d


@pytest.fixture(scope="module")
def df(raw) -> pl.DataFrame:
    return cz.clean(raw, SOURCE)


def row(df: pl.DataFrame, geoid: str) -> dict:
    return df.filter(pl.col("geoid") == geoid).row(0, named=True)


def test_files_points_at_osti_pdf():
    assert cz.files(SOURCE) == [("https://www.osti.gov/servlets/purl/1893981", cz.PDF)]


def test_every_extracted_state_county_gets_a_zone(df):
    mine = df.filter(pl.col("state_abbr").is_in(STATES))
    assert mine["iecc_zone"].null_count() == 0
    counts = dict(mine.group_by("state_abbr").len().iter_rows())
    assert counts == {"PA": 67, "NH": 10, "FL": 67, "CA": 58, "MN": 87, "AK": 30}


def test_one_row_per_county_with_five_digit_geoid(df):
    assert df["geoid"].is_unique().all()
    assert (df["geoid"].str.len_chars() == 5).all()
    assert "PR" not in set(df["state_abbr"])  # the report covers the 50 states and DC


def test_known_values(df):
    a = row(df, "42003")  # Allegheny, PA: 5A Cold
    assert (a["iecc_zone"], a["moisture"], a["ba_zone"]) == (5, "A", "Cold")
    m = row(df, "12086")  # Miami-Dade, FL: 1A Hot-Humid (report spells it Miami-Dade)
    assert (m["iecc_zone"], m["moisture"], m["ba_zone"]) == (1, "A", "Hot-Humid")
    assert row(df, "33007")["iecc_zone"] == 6  # Coos, NH
    sf = row(df, "06075")  # San Francisco, CA: 3C Marine
    assert (sf["iecc_zone"], sf["moisture"]) == (3, "C")


def test_zones_without_moisture_regime(df):
    cook = row(df, "27031")  # Cook County, MN: zone 7 carries no moisture letter
    assert cook["iecc_zone"] == 7 and cook["moisture"] is None


def test_changed_counties_keep_the_2021_value(df):
    juneau = row(df, "02110")  # report: 7 -> 6, NONE -> A, Very Cold -> Cold
    assert (juneau["iecc_zone"], juneau["moisture"], juneau["ba_zone"]) == (6, "A", "Cold")
    ketchikan = row(df, "02130")  # Ketchikan Gateway: 7 -> 5, NONE -> C
    assert (ketchikan["iecc_zone"], ketchikan["moisture"]) == (5, "C")


def test_split_alaska_areas_take_the_old_area_value(df):
    # Wade Hampton is now Kusilvak (02158); Valdez-Cordova split into Chugach (02063) and Copper River (02066).
    assert row(df, "02158")["iecc_zone"] == 8
    assert row(df, "02063")["iecc_zone"] == row(df, "02066")["iecc_zone"] == 7


def test_zone_range_and_moisture_values(df):
    z = df.drop_nulls("iecc_zone")
    assert z["iecc_zone"].is_between(0, 8).all()
    assert set(z["moisture"].drop_nulls()) <= {"A", "B", "C"}


def test_repaired_rows_are_flagged(df):
    # The report repeats Kent for Sussex, DE and misspells Hendry, FL ("HenB").
    assert row(df, "10005")["row_repaired"] and row(df, "12051")["row_repaired"]
    assert not row(df, "42003")["row_repaired"]


def test_reads_pre_extracted_rows_file_when_pdf_absent(raw, tmp_path):
    rows = cz._read_pdf_rows(raw / cz.PDF)
    d = tmp_path / "pnnl_climate_zones_county"
    d.mkdir()
    (d / cz.ROWS_JSON).write_text(json.dumps(rows))
    shutil.copytree(raw.parent / "census_gazetteer_counties", d.parent / "census_gazetteer_counties")
    from_rows = cz.clean(d, SOURCE)
    assert from_rows.equals(cz.clean(raw, SOURCE))


def test_counties_absent_from_the_report_take_the_iecc_table_zone(df):
    # Seven counties are missing from the PNNL appendix; their zones come from 2021 IECC Table R301.1.
    ada = row(df, "16001")
    assert (ada["iecc_zone"], ada["moisture"], ada["zone_source"]) == (5, "B", "IECC 2021 Table R301.1")
    assert row(df, "36123")["iecc_zone"] == 5  # Yates, NY 5A
    assert row(df, "42003")["zone_source"] == "PNNL-33270"
