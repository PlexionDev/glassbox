"""Eligible lots and lot room (D-042, D-046): validation reproducible, design honest, assumptions in step."""

import json
import math
from pathlib import Path

import yaml

from pipeline.eligible_lots import OUT, validate
from pipeline.run import run


def test_validation_reproduces_from_fixtures(tmp_path):
    run(tmp_path, fixtures=True, only={"census_acs5_county", "census_gazetteer_counties"})
    assert validate(tmp_path) == json.loads(OUT.read_text())


def test_design_spans_classes_and_holds_out_a_test_set():
    c = json.loads(OUT.read_text())["counts"]
    for cls in ("rural", "suburban"):
        assert c["by_class"][cls]["train"] >= 5 and c["by_class"][cls]["test"] >= 2, cls
    # D-363: the urban class kept two tuning counties and one locked county once the rows no copy could recover were
    # dropped (seven and three before); urban national estimates stay low confidence (model/src/eligibility.ts).
    assert c["by_class"]["urban"]["train"] >= 2 and c["by_class"]["urban"]["test"] >= 1
    assert c["test"] >= 0.2 * (c["train"] + c["test"])
    assert len(c["by_state"]) >= 6


def test_full_error_distribution_is_reported():
    v = json.loads(OUT.read_text())
    for part in ("lot_count", "lot_room"):
        assert "locked" in v[part]["test"]  # the locked set is scored once, with --final (D-057)
        for split in ("train_leave_one_out", "train_hide_one_state"):
            s = v[part][split]["all"]
            assert {"typical_abs", "p10", "p90", "worst"} <= set(s)
            assert all("county" in w for w in s["worst"])
        assert all("class" in e and "error" in e for e in v[part]["errors"])


def test_assumption_file_matches_validation():
    v = json.loads(OUT.read_text())
    params = {p["id"]: p for p in yaml.safe_load(Path("assumptions/eligibility.yaml").read_text())["parameters"]}
    b, per_class = v["lot_count"]["coefficients"], v["lot_count"]["chosen"] == "density_class"
    expected = {"rural": b[0], "suburban": b[0] + (b[1] if per_class else 0), "urban": b[0] + (b[2] if per_class else 0)}
    for cls, logk in expected.items():
        assert abs(params[f"eligible_k_{cls}"]["value"] - math.exp(logk)) < 5e-4


def test_restricted_counts_are_not_stored():
    rows = json.loads(Path("validation/eligible_lots_truth.json").read_text())["rows"]
    for r in rows:
        if r["terms"] == "restricted":
            assert r["sf_parcels"] is None and r["total_parcels"] is None and r["query_url"] == ""
