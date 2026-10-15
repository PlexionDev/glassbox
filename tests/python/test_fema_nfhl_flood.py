"""FEMA NFHL flood adapter parses the committed fixtures (PA, NH, FL) and rolls community ids up to counties."""

import json
from pathlib import Path

import polars as pl
import pytest

from adapters.national import fema_nfhl_flood as nfhl

SAMPLE = Path("data/sample/fema_nfhl_county")
SOURCE = {"id": "fema_nfhl_county"}  # copy of the sources.yaml entry's identity; the adapter reads no other field


@pytest.fixture(scope="module")
def df() -> pl.DataFrame:
    return nfhl.clean(SAMPLE, SOURCE)


def test_files_one_per_state_plus_mapping():
    files = nfhl.files(SOURCE)
    names = [n for _, n in files]
    assert len(names) == len(set(names)) == 52 + 1  # 50 states + DC + PR, plus the layer 22 mapping
    assert "nfhl_zone_area_42.json" in names and nfhl.MAPPING_FILE in names
    assert all(u.startswith("https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/") for u, _ in files)
    assert "DFIRM_ID+LIKE+%2742%25%27" in dict((n, u) for u, n in files)["nfhl_zone_area_42.json"]


def test_county_coverage(df):
    assert df["geoid"].str.len_chars().unique().to_list() == [5]
    assert df["geoid"].is_unique().all()
    by_state = df.group_by(pl.col("geoid").str.slice(0, 2)).len().sort("geoid")
    assert dict(zip(by_state["geoid"], by_state["len"])) == {"12": 67, "33": 9, "42": 67}


def test_allegheny_matches_published_query(df):
    # FEMA layer 28 query for DFIRM_ID 42003C: T = 0.01042, F = 0.19429 square degrees -> 5.1 percent.
    a = df.filter(pl.col("geoid") == "42003").row(0, named=True)
    assert a["sfha_share_unclipped"] == pytest.approx(0.0509, abs=0.0005)  # matches the 5.1% hand check
    assert a["sfha_share"] == pytest.approx(0.0324, abs=0.0005)  # clipped to land: river channels removed (D-055)
    assert a["vzone_share"] == 0.0 and a["basis"].startswith("countywide") and a["n_dfirm"] == 1


def test_coastal_high_hazard_zones(df):
    row = lambda g: df.filter(pl.col("geoid") == g).row(0, named=True)
    assert row("42049")["vzone_share"] > 0  # Erie County: Lake Erie VE zones
    assert row("12087")["vzone_share"] > 0.2 and row("12087")["sfha_share"] > 0.9  # Monroe County, FL
    assert row("12086")["vzone_share"] > 0  # Miami-Dade


def test_share_invariants(df):
    assert df["sfha_share"].is_between(0, 1).all() and df["vzone_share"].is_between(0, 1).all()
    assert ((df["a_share"] + df["vzone_share"] - df["sfha_share"]).abs() < 1e-9).all()
    assert (df["mapped_area"] > 0).all()
    assert {b.split(";")[0] for b in df["basis"].unique()} <= {"countywide", "community rollup"}
    assert df["sfha_share_unclipped"].is_between(0, 1).all()


def test_philadelphia_is_community_based(df):
    # Philadelphia's DFIRM_ID is the community-based 420757; layer 22 places it in county 101.
    p = df.filter(pl.col("geoid") == "42101").row(0, named=True)
    assert p["basis"].startswith("community rollup") and p["n_dfirm"] == 1
    # River channels mapped as flood zones are water: the land share is below the mapped share.
    assert p["sfha_share"] < p["sfha_share_unclipped"]


def _write(path: Path, rows: list[dict]) -> None:
    path.write_text(json.dumps({"features": [{"attributes": r} for r in rows]}))


def test_rollup_assigns_community_to_county_with_most_area(tmp_path):
    _write(tmp_path / nfhl.MAPPING_FILE, [
        {"DFIRM_ID": "421111", "ST_FIPS": "42", "CO_FIPS": "001", "n": 1, "area": 0.1},
        {"DFIRM_ID": "421111", "ST_FIPS": "42", "CO_FIPS": "002", "n": 1, "area": 0.4},
    ])
    _write(tmp_path / "nfhl_zone_area_42.json", [
        {"DFIRM_ID": "42002C", "FLD_ZONE": "X", "area": 0.6},
        {"DFIRM_ID": "421111", "FLD_ZONE": "AE", "area": 0.2},
        {"DFIRM_ID": "421111", "FLD_ZONE": "OPEN WATER", "area": 5.0},
        {"DFIRM_ID": "421111", "FLD_ZONE": "VE", "area": 0.2},
        {"DFIRM_ID": "429999", "FLD_ZONE": "AE", "area": 1.0},  # unmapped community id: left out
    ])
    out = nfhl.clean(tmp_path, SOURCE)
    assert out["geoid"].to_list() == ["42002"]
    r = out.row(0, named=True)
    assert (r["n_dfirm"], r["basis"]) == (2, "community rollup")
    assert r["mapped_area"] == pytest.approx(6.0)
    assert r["sfha_share"] == pytest.approx(0.4 / 1.0)  # open water excluded from the denominator
    assert r["vzone_share"] == pytest.approx(0.2) and r["a_share"] == pytest.approx(0.2)


def test_truncated_response_is_an_error(tmp_path):
    (tmp_path / "nfhl_zone_area_42.json").write_text(json.dumps({"features": [], "exceededTransferLimit": True}))
    with pytest.raises(ValueError, match="truncated"):
        nfhl.clean(tmp_path, SOURCE)
