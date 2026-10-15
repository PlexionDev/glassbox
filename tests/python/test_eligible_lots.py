"""Eligible-lots validation (D-042) is reproducible from the committed truth set and fixtures."""

import json
from pathlib import Path

import yaml

from pipeline.eligible_lots import OUT, validate
from pipeline.run import run


def test_validation_reproduces_from_fixtures(tmp_path):
    run(tmp_path, fixtures=True, only={"census_acs5_county"})
    fresh = validate(tmp_path)
    committed = json.loads(OUT.read_text())
    # The fixtures hold the same ACS rows for PA and CT as a live run, so the
    # committed results must regenerate exactly.
    assert fresh == committed


def test_assumption_file_matches_validation():
    committed = json.loads(OUT.read_text())
    params = {p["id"]: p for p in yaml.safe_load(Path("assumptions/eligibility.yaml").read_text())["parameters"]}
    assert params["eligible_k"]["value"] == committed["ordinary_counties"]["k"]
    phila = next(c for c in committed["attached_dominant_counties"] if c["geoid"] == "42101")
    k = committed["ordinary_counties"]["k"]
    assert abs(params["eligible_attached_dominant_factor"]["distribution"]["min"] - round(phila["parcels_over_acs"] / k, 2)) < 0.01


def test_validation_quality_bars():
    o = json.loads(OUT.read_text())["ordinary_counties"]
    assert o["n"] >= 12
    assert o["loo_rmse_log"] < 0.08  # typical error under ~8%
    assert o["loo_max_abs_log"] < 0.15


def test_restricted_counts_are_not_stored():
    rows = json.loads(Path("validation/eligible_lots_truth.json").read_text())["rows"]
    for r in rows:
        if r["terms"] == "restricted":
            assert r["sf_parcels"] is None and r["total_parcels"] is None and r["query_url"] == ""
