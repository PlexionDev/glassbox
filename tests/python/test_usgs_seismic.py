"""USGS seismic adapter parses the committed fixtures (PA, NH, CA, WA, UT) and maps SDS to the IRC category."""

import json
from pathlib import Path

import polars as pl
import pytest

from adapters.national import usgs_seismic as seis

SAMPLE = Path("data/sample/usgs_seismic_county")
SOURCE = {"id": "usgs_seismic_county"}  # copy of the sources.yaml entry's identity; the adapter reads no other field


@pytest.fixture(scope="module")
def df() -> pl.DataFrame:
    return seis.clean(SAMPLE, SOURCE)


def test_files_cover_every_county_point():
    files = seis.files(SOURCE)  # reads the committed sample centers when no raw download exists
    assert files[0] == (seis.CENTERS_URL, seis.CENTERS_FILE)
    names = [n for _, n in files]
    assert len(names) == len(set(names))
    url = dict((n, u) for u, n in files)["asce7_16_42003.json"]
    assert url.startswith(seis.SERVICE) and "riskCategory=II" in url and "siteClass=D" in url
    assert "latitude=40.447811" in url and "longitude=-79.971635" in url


def test_county_counts(df):
    by_state = df.group_by(pl.col("geoid").str.slice(0, 2)).len()
    assert dict(zip(by_state["geoid"], by_state["len"])) == {"42": 67, "33": 10, "06": 58, "53": 39, "49": 29, "12": 67}  # Florida: the commercial-land anchor
    assert df["geoid"].is_unique().all()


def test_known_values(df):
    row = lambda g: df.filter(pl.col("geoid") == g).row(0, named=True)
    la = row("06037")  # Los Angeles County: ASCE 7-16, Site Class D
    assert (la["sds"], la["sd1"], la["irc_sdc"]) == (1.347, None, "E")  # site-specific study required: no SD1 or ASCE category
    pit = row("42003")  # Allegheny County
    assert (pit["sds"], pit["asce_sdc"], pit["irc_sdc"]) == (0.095, "B", "A")
    assert row("53033")["irc_sdc"] == "D2"  # King County, WA
    assert row("33011")["irc_sdc"] == "C"  # Hillsborough, NH: S_DS 0.421 at Site Class D


def test_tier_variety(df):
    # Pennsylvania stays at the bottom, California and Washington reach the top, Utah is in between.
    assert set(df.filter(pl.col("geoid").str.starts_with("42"))["irc_sdc"]) <= {"A", "B"}
    assert {"A", "B", "C", "D0", "D1", "D2", "E"} <= set(df["irc_sdc"])


@pytest.mark.parametrize("sds,cat", [(0.0, "A"), (0.17, "A"), (0.18, "B"), (0.33, "B"), (0.34, "C"), (0.50, "C"),
                                     (0.51, "D0"), (0.67, "D0"), (0.68, "D1"), (0.83, "D1"), (0.84, "D2"),
                                     (1.25, "D2"), (1.26, "E"), (2.49, "E")])
def test_irc_thresholds(sds, cat):
    assert seis.irc_sdc(sds) == cat


def test_failed_responses_are_left_out(tmp_path):
    (tmp_path / seis.CENTERS_FILE).write_text(
        "STATEFP,COUNTYFP,COUNAME,STNAME,POPULATION,LATITUDE,LONGITUDE\n"
        "42,001,Adams,Pennsylvania,100,+39.9,-77.2\n42,003,Allegheny,Pennsylvania,200,+40.4,-80.0\n"
        "42,005,Armstrong,Pennsylvania,300,+40.8,-79.5\n")
    ok = {"request": {"status": "success"}, "response": {"data": {"sds": 0.2, "sd1": 0.1, "sdc": "B"}}}
    (tmp_path / "asce7_16_42001.json").write_text(json.dumps(ok))
    (tmp_path / "asce7_16_42003.json").write_text(json.dumps({"request": {"status": "error"}, "response": {}}))
    out = seis.clean(tmp_path, SOURCE)  # 42005 has no file at all
    assert out["geoid"].to_list() == ["42001"] and out["irc_sdc"].to_list() == ["B"]


def test_missing_sd1_is_kept_as_null(tmp_path):
    # ASCE 7-16 returns no SD1 where a site-specific study is required; the IRC category follows SDS alone.
    (tmp_path / seis.CENTERS_FILE).write_text(
        "STATEFP,COUNTYFP,COUNAME,STNAME,POPULATION,LATITUDE,LONGITUDE\n06,037,Los Angeles,California,100,+34.0,-118.2\n")
    body = {"request": {"status": "success"}, "response": {"data": {"sds": 1.311, "sd1": None, "sdc": None}}}
    (tmp_path / "asce7_16_06037.json").write_text(json.dumps(body))
    out = seis.clean(tmp_path, SOURCE).row(0, named=True)
    assert out["sd1"] is None and out["irc_sdc"] == "E"
