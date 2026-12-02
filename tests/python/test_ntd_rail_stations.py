"""D-447 (Paul, 2026-12-01): rail stop locations come from the NTD Facility Inventory (data.transportation.gov dataset
xne5-u6c5, license "Public Domain U.S. Government"): stations with map coordinates only, address-only stations left
missing and never geocoded, the fetch through the access gate. No network.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import polars as pl
import pytest

from adapters.national import ntd_facility_rail_stations as M
from pipeline import http as H
from pipeline import run as R
from pipeline import source_access as A
from pipeline.withdrawn_inputs import rail_missing

ROOT = Path(__file__).resolve().parents[2]
SID = "ntd_facility_rail_stations"
SOURCE = next(s for s in R.load_sources() if s["id"] == SID)
SAMPLE = ROOT / "data/sample" / SID


def test_provenance_records_the_license_as_the_page_states_it_and_the_dataset_page():
    assert SOURCE["license"] == "Public Domain U.S. Government" and SOURCE["license_status"] == "ok"
    assert SOURCE["dataset_page"].startswith("https://data.transportation.gov/") and SOURCE["dataset_page"].endswith("/xne5-u6c5")
    assert SOURCE["api_host"] == "data.transportation.gov" and SOURCE["url"].startswith("https://data.transportation.gov/resource/xne5-u6c5")
    assert SOURCE["fetch"]["report_year"] == 2024 and SOURCE["access_date"]
    assert len(SOURCE["fetch"]["facility_types"]) == 5 and set(SOURCE["fetch"]["rail_modes"]) == {"LR", "HR", "CR", "SR", "YR", "MG", "CC", "IP", "AR", "TR"}
    assert not any(s["id"] == "bts_ntm_rail_stops" for s in R.load_sources()), "the refused National Transit Map layer is no longer a source"
    doc = (ROOT / "docs/DATA_PROVENANCE.md").read_text()
    assert f"`{SID}`" in doc and "Public Domain U.S. Government" in doc and "xne5-u6c5" in doc
    # the committed sample of the dataset's own page says the same license
    assert json.loads((SAMPLE / M.VIEW_FILE).read_text())["license"]["name"] == SOURCE["license"]


def test_every_file_is_fetched_through_the_access_gate_and_a_refusal_is_final(tmp_path, monkeypatch):
    seen = []

    def refuse(url: str, *a, **k):
        seen.append(url)
        raise A.AccessRefused(f"{url}: refused (test)")

    def boom(*a, **k):
        raise AssertionError("a request was built before the access gate answered")

    monkeypatch.setattr(A, "check", refuse)
    monkeypatch.setattr(H, "request", boom)
    R.run(tmp_path, fixtures=False, only={SID})
    assert seen == [M.files(SOURCE)[0][0]], "the first file went to source_access.check, and nothing after a refusal"
    assert all(u.startswith("https://data.transportation.gov/") for u, _ in M.files(SOURCE))
    rec = json.loads((tmp_path / "processed/provenance.json").read_text())["sources"][0]
    assert rec["status"] == "limited (D-217)", "a refusal stops the source; no other channel is tried"
    assert not (tmp_path / "processed/rail_stops.parquet").exists()


def _raw(tmp_path: Path, view_license: str | None = None) -> Path:
    raw = tmp_path / "raw" / SID
    shutil.copytree(SAMPLE, raw)
    if view_license:
        v = json.loads((raw / M.VIEW_FILE).read_text())
        v["license"]["name"] = view_license
        (raw / M.VIEW_FILE).write_text(json.dumps(v))
    proc = tmp_path / "processed"
    proc.mkdir()
    rows = json.loads((raw / M.ROWS_FILE).read_text())
    pts = [M.coordinates(r) for r in rows]
    # one tract next to every sampled station (Pennsylvania's for those in the Philadelphia and Pittsburgh boxes)
    pl.DataFrame([{"lat": p[0] + 0.001, "lon": p[1], "geoid": "42101" if p[1] > -77 else "42003"} for p in pts if p]).write_parquet(proc / "tract_housing.parquet")
    return raw


def test_stations_with_coordinates_become_stops_and_address_only_stations_stay_missing(tmp_path):
    raw = _raw(tmp_path)
    rows = json.loads((raw / M.ROWS_FILE).read_text())
    with_xy = [r for r in rows if M.coordinates(r)]
    without = [r for r in rows if not M.coordinates(r)]
    assert with_xy and without, "the sample holds both kinds"
    stops = M.clean(raw, SOURCE)
    assert stops["lat"].null_count() == 0 and stops["lon"].null_count() == 0
    assert not set(stops["stop_id"]) & {r["facility_id"] for r in without}, "no address-only station is placed"
    assert stops.height <= len(with_xy) and not stops["street_running"].any()
    assert set(stops["report_year"]) == {2024}
    cov = M.extra_tables(raw, SOURCE)[M.COVERAGE_TABLE]
    assert cov["stations"].sum() == len(rows) and cov["with_coordinates"].sum() == len(with_xy)
    co = cov.filter(pl.col("state_abbr") == "CO").row(0, named=True)
    assert co["stations"] > 0 and co["with_coordinates"] == 0 and co["address_only"] == co["stations"]


def test_a_license_other_than_the_recorded_one_stops_the_build(tmp_path):
    raw = _raw(tmp_path, view_license="Something else")
    with pytest.raises(ValueError, match="license"):
        M.clean(raw, SOURCE)


def test_rail_missing_is_per_state(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_D444_APPLY", raising=False)
    cov = tmp_path / "cov.parquet"
    pl.DataFrame({"state_fips": ["42", "08"], "stations": [363, 78], "with_coordinates": [344, 0]}).write_parquet(cov)
    assert rail_missing("42", cov) is False, "Pennsylvania has stations with coordinates"
    assert rail_missing("08", cov) is True, "every station by address only: missing"
    assert rail_missing("20", cov) is False, "no rail station in the inventory: the behaviour from before the withdrawal"
