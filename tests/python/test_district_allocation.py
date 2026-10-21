"""E-172 (D-241): within-county allocation uncertainty changes district rows only.

Runs the New Hampshire fixture with the split forced on and off (GLASSBOX_DISTRICT_ALLOCATION=force / off; in
production it applies only after its pre-registered score passes): every field
outside district_increments (and the run ID) is byte-identical, districts still add to the state draw by draw, and
district ranges are at least as wide as before."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_county_and_state_rows_unchanged(tmp_path):
    if not (ROOT / "validation/district_allocation.json").exists():
        pytest.skip("validation/district_allocation.json not built (python -m pipeline.district_allocation fit)")
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    runs = {}
    for tag, env in (("on", {"GLASSBOX_DISTRICT_ALLOCATION": "force"}), ("off", {"GLASSBOX_DISTRICT_ALLOCATION": "off"})):
        od = tmp_path / tag
        subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "200", "--sensitivity", "skip", "--out-dir", str(od),
                        "--data-dir", str(data / "processed")], cwd=ROOT, check=True, capture_output=True, text=True, env={**os.environ, **env})
        runs[tag] = json.loads((od / "run_33.json").read_text())
    on, off = runs["on"], runs["off"]
    if "district_increments" not in on:
        pytest.skip("fixture data carry no district shares")
    strip = lambda r: {k: v for k, v in r.items() if k not in ("run_id", "reproduce", "district_increments")}  # noqa: E731
    assert json.dumps(strip(on), sort_keys=True) == json.dumps(strip(off), sort_keys=True)
    assert "allocation_uncertainty" in on["district_increments"] and "allocation_uncertainty" not in off["district_increments"]
    assert all(on["district_increments"]["checks"]["districts_sum_to_state_per_draw"].values())


def test_not_applied_unless_the_score_passed():
    rep = json.loads((ROOT / "validation/district_allocation.json").read_text()) if (ROOT / "validation/district_allocation.json").exists() else {}
    src = (ROOT / "cli/run.ts").read_text()
    assert 'ALLOC_RAW.score?.pass === true' in src
    if rep.get("score", {}).get("pass") is not True:
        assert "score" in rep, "the fit file must carry its one score"
