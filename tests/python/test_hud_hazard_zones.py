"""HUD manufactured-home wind and roof-load zones (24 CFR 3280.305): parsed from the committed eCFR extract.

Expected values are read off the regulation text (paragraphs (c)(2)(ii)-(iii) and (c)(3)(i)).
"""

import shutil
from pathlib import Path

import polars as pl
import pytest

from adapters.national import hud_hazard_zones as hud

SAMPLE = Path("data/sample")
SOURCE = {"id": "hud_mh_zones_county", "fetch": {"date": "2026-09-28", "gazetteer_vintage": 2024}}


def make_raw(tmp_path: Path, section: str = hud.SECTION_FILE, rename_to: str = hud.SECTION_FILE) -> Path:
    d = tmp_path / "raw" / "hud_mh_zones_county"
    d.mkdir(parents=True)
    shutil.copy(SAMPLE / "hud_mh_zones_county" / section, d / rename_to)
    shutil.copytree(SAMPLE / "census_gazetteer_counties", d.parent / "census_gazetteer_counties")
    return d


@pytest.fixture(scope="module")
def df(tmp_path_factory) -> pl.DataFrame:
    return hud.clean(make_raw(tmp_path_factory.mktemp("t")), SOURCE)


def row(df: pl.DataFrame, geoid: str) -> dict:
    return df.filter(pl.col("geoid") == geoid).row(0, named=True)


def test_files_builds_ecfr_url():
    (url, name), = hud.files(SOURCE)
    assert url == "https://www.ecfr.gov/api/renderer/v1/content/enhanced/2026-09-28/title-24?part=3280&section=3280.305"
    assert name == hud.SECTION_FILE


def test_one_row_per_county(df):
    assert df.height == 3222  # 3,144 counties + DC + 78 Puerto Rico municipios in the 2024 Gazetteer
    assert df["geoid"].is_unique().all() and (df["geoid"].str.len_chars() == 5).all()
    assert set(df["hud_roof_zone"]) == {"South", "Middle", "North"}
    assert set(df["hud_wind_zone"].drop_nulls()) == {1, 2, 3}


def test_zone_counts_follow_the_regulation_lists(df):
    # Zone III: Hawaii (5) + Puerto Rico (78) + Florida (14 listed) + Louisiana (8) + North Carolina (3).
    assert df.filter(pl.col("hud_wind_zone") == 3).height == 5 + 78 + 14 + 8 + 3
    assert df.filter(pl.col("state_abbr") == "AK")["hud_wind_zone"].null_count() == 30


def test_florida_wind_zones_and_hvhz(df):
    assert row(df, "12011")["hud_wind_zone"] == 3 and row(df, "12011")["hvhz"]  # Broward
    dade = row(df, "12086")  # listed as "Dade"
    assert dade["hud_wind_zone"] == 3 and dade["hvhz"]
    monroe = row(df, "12087")
    assert monroe["hud_wind_zone"] == 3 and not monroe["hvhz"]
    assert row(df, "12095")["hud_wind_zone"] == 2  # Orange: Florida counties not in Zone III are Zone II
    assert df.filter(pl.col("hvhz"))["geoid"].to_list() == ["12011", "12086"]


def test_wind_name_normalisation(df):
    assert row(df, "22071")["hud_wind_zone"] == 3  # Orleans Parish
    assert row(df, "22055")["hud_wind_zone"] == 2  # LaFayette -> Lafayette Parish
    assert row(df, "22101")["hud_wind_zone"] == 3  # St. Mary Parish
    assert row(df, "22109")["hud_wind_zone"] == 3  # Terrabonne -> Terrebonne
    assert row(df, "22113")["hud_wind_zone"] == 2  # Vermillion -> Vermilion
    assert row(df, "22057")["hud_wind_zone"] == 3  # La Fourche -> Lafourche
    assert row(df, "51810")["hud_wind_zone"] == 2  # Princess Anne / Virginia Beach city
    assert row(df, "51550")["hud_wind_zone"] == 2  # Chesapeake city, not a county
    assert row(df, "51041")["hud_wind_zone"] == 1  # Chesterfield County is not listed


def test_hawaii_puerto_rico_and_north_carolina(df):
    assert row(df, "15003")["hud_wind_zone"] == 3  # Honolulu
    assert row(df, "72001")["hud_wind_zone"] == 3  # Puerto Rico (U.S. Territories)
    assert row(df, "37055")["hud_wind_zone"] == 3  # Dare
    assert row(df, "37133")["hud_wind_zone"] == 2  # Onslow


def test_alaska_wind_zone_is_left_for_a_human(df):
    anch = row(df, "02020")
    assert anch["hud_wind_zone"] is None and "isotach" in anch["hud_zone_note"]
    assert anch["hud_roof_zone"] == "North"  # "Alaska - All Counties"
    assert row(df, "42003")["hud_zone_note"] is None


def test_roof_zones(df):
    assert row(df, "23003")["hud_roof_zone"] == "North"  # Aroostook, ME
    assert row(df, "23005")["hud_roof_zone"] == "Middle"  # Cumberland, ME
    assert row(df, "33007")["hud_roof_zone"] == "Middle"  # Coos, NH (all NH counties)
    assert row(df, "08031")["hud_roof_zone"] == "Middle"  # Denver (all CO counties)
    assert row(df, "25009")["hud_roof_zone"] == "Middle" and row(df, "25025")["hud_roof_zone"] == "South"  # Essex vs Suffolk, MA
    assert row(df, "27025")["hud_roof_zone"] == "Middle"  # Chisago, MN (spelt "Chisapo" in the table)
    assert row(df, "26031")["hud_roof_zone"] == "Middle"  # Cheboygan, MI (spelt "Cheyboygan")
    assert row(df, "36121")["hud_roof_zone"] == "Middle" and row(df, "36047")["hud_roof_zone"] == "South"  # Wyoming vs Kings, NY
    assert row(df, "50007")["hud_roof_zone"] == "Middle" and row(df, "50003")["hud_roof_zone"] == "South"  # Chittenden vs Bennington, VT
    assert row(df, "42003")["hud_roof_zone"] == "South"  # Allegheny, PA: not listed
    assert row(df, "06061")["hud_roof_zone"] == "South"  # Placer, CA: the whole West Coast is South


def test_versioner_xml_gives_the_same_answer(df, tmp_path):
    raw = make_raw(tmp_path, "ecfr_24cfr3280_305_versioner.xml")
    assert hud.clean(raw, SOURCE).equals(df)


def test_unknown_listed_name_stops_the_build(tmp_path):
    raw = make_raw(tmp_path)
    page = raw / hud.SECTION_FILE
    page.write_text(page.read_text().replace("Baldwin and Mobile", "Baldwin and Atlantis"))
    with pytest.raises(ValueError, match="Alabama: Atlantis"):
        hud.clean(raw, SOURCE)
