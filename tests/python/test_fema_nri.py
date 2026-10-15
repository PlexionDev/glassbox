"""FEMA NRI adapter parses the committed county extract (offline)."""

from pathlib import Path

import polars as pl
import pytest

from adapters.national import fema_nri

SAMPLE = Path("data/sample/fema_nri_county")
SOURCE = {"id": "fema_nri_county", "fetch": {"version": "v120"}}


def test_files_url():
    assert fema_nri.files(SOURCE) == [
        ("https://www.fema.gov/about/reports-and-data/openfema/nri/v120/NRI_Table_Counties.zip", "NRI_Table_Counties.zip")]


def test_counties_and_geoids():
    df = fema_nri.clean(SAMPLE, SOURCE)
    assert df["geoid"].str.len_chars().unique().to_list() == [5]
    assert df["geoid"].is_unique().all()
    for st, n in (("42", 67), ("33", 10)):
        assert df.filter(pl.col("state_fips") == st).height == n
    assert {"41051", "24031"} <= set(df["geoid"])
    assert df.filter(pl.col("state_fips") == "12").height >= 67


def test_values_match_published():
    df = fema_nri.clean(SAMPLE, SOURCE)
    a = df.filter(pl.col("geoid") == "42003").row(0, named=True)  # Allegheny, NRI v1.20 county table
    assert a["build_value"] == pytest.approx(294363007847)
    assert a["ifld_eal_b"] == pytest.approx(286793355.11)
    assert a["ifld_ealr_b"] == pytest.approx(a["ifld_eal_b"] / a["build_value"])
    assert a["ifld_riskr"] == "Very High"
    assert a["cfld_eal_b"] is None and a["cfld_riskr"] is None and a["cfld_note"] == "Not Applicable"
    m = df.filter(pl.col("geoid") == "12086").row(0, named=True)  # Miami-Dade
    assert m["hrcn_riskr"] == "Very High"
    assert m["wntw_riskr"] is None and m["wntw_note"] == "No Rating"
    assert m["hrcn_ealr_b"] > m["swnd_ealr_b"] > 0


def test_zip_input(tmp_path):
    import zipfile
    with zipfile.ZipFile(tmp_path / fema_nri.ZIP_NAME, "w") as z:
        z.write(SAMPLE / fema_nri.EXTRACT_NAME, "NRI_Table_Counties.csv")
    assert fema_nri.clean(tmp_path, SOURCE).equals(fema_nri.clean(SAMPLE, SOURCE))
