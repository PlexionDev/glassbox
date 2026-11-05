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


def _strip(r):
    """Every field outside the district rows: district_increments, and the district part of yearly_outputs (D-318)."""
    out = {k: v for k, v in r.items() if k not in ("run_id", "reproduce", "district_increments")}
    if "yearly_outputs" in out:
        y = {k: v for k, v in out["yearly_outputs"].items() if k != "districts"}
        y["checks"] = {k: v for k, v in y["checks"].items() if k != "districts"}
        out["yearly_outputs"] = y
    return out


def test_county_and_state_rows_unchanged(tmp_path):
    if not (ROOT / "validation/district_allocation.json").exists():
        pytest.skip("validation/district_allocation.json not built (python -m pipeline.district_allocation fit)")
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    runs = {}
    for tag, env in (("on", {"GLASSBOX_DISTRICT_ALLOCATION": "force"}), ("off", {"GLASSBOX_DISTRICT_ALLOCATION": "off"}), ("default", {})):
        od = tmp_path / tag
        subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "200", "--sensitivity", "skip", "--out-dir", str(od),
                        "--data-dir", str(data / "processed")], cwd=ROOT, check=True, capture_output=True, text=True, env={**os.environ, **env})
        runs[tag] = json.loads((od / "run_33.json").read_text())
    on, off = runs["on"], runs["off"]
    if "district_increments" not in on:
        pytest.skip("fixture data carry no district shares")
    strip = _strip
    assert json.dumps(strip(on), sort_keys=True) == json.dumps(strip(off), sort_keys=True)
    assert "allocation_uncertainty" in on["district_increments"] and "allocation_uncertainty" not in off["district_increments"]
    assert all(on["district_increments"]["checks"]["districts_sum_to_state_per_draw"].values())
    # widths: forced on, the median district's relative width is at least the fixed-share one for every scenario
    w_on = on["district_increments"]["checks"]["median_district_relative_width_over_state"]
    w_off = off["district_increments"]["checks"]["median_district_relative_width_over_state"]
    # (a 0 means no district keeps a median of at least 1 home once split: the skewed split's medians fall below 1)
    assert all(w_on[k] >= w_off[k] - 1e-9 or w_on[k] == 0 for k in w_off)
    assert sum(w_on[k] > w_off[k] for k in w_off) >= len(w_off) / 2
    # the gate: by default a split applies only after its passing score (E-172 failed; E-176 passed and is adopted)
    rep = json.loads((ROOT / "validation/district_allocation.json").read_text())
    adopted = None  # a split applies by default only when its file records adopted: true (D-241)
    for exp, f in (("E-181", "validation/district_allocation_e181.json"), ("E-177", "validation/district_allocation_e177.json"), ("E-176", "validation/district_allocation_e176.json")):
        fp = ROOT / f
        r = json.loads(fp.read_text()) if fp.exists() else {}
        if r.get("score", {}).get("pass") is True and not r.get("score_void") and r.get("adopted") is True:
            adopted = exp
            break
    default = runs["default"]
    if adopted:
        assert default["district_increments"]["allocation_uncertainty"]["experiment"] == adopted
    elif rep.get("score", {}).get("pass") is True:
        assert "allocation_uncertainty" in default["district_increments"]
    else:
        assert json.dumps(default["district_increments"], sort_keys=True) == json.dumps(off["district_increments"], sort_keys=True)
    assert json.dumps(strip(default), sort_keys=True) == json.dumps(strip(off), sort_keys=True)



def test_e176_split_changes_district_rows_only(tmp_path):
    """E-176: the hurdle split (forced on) leaves every field outside district_increments unchanged, and every county's
    parts add to its draw in every draw (districts_sum_to_county_per_draw)."""
    if not (ROOT / "validation/district_allocation_e176.json").exists():
        pytest.skip("validation/district_allocation_e176.json not built (python -m pipeline.district_allocation fit-e176)")
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    runs = {}
    for tag, env in (("on", {"GLASSBOX_DISTRICT_ALLOCATION": "force-e176"}), ("off", {"GLASSBOX_DISTRICT_ALLOCATION": "off"})):
        od = tmp_path / tag
        subprocess.run(["node", "cli/run.ts", "--state", "42", "--draws", "200", "--sensitivity", "skip", "--out-dir", str(od),
                        "--data-dir", str(data / "processed")], cwd=ROOT, check=True, capture_output=True, text=True, env={**os.environ, **env})
        runs[tag] = json.loads((od / "run_42.json").read_text())
    on, off = runs["on"], runs["off"]
    if "district_increments" not in on:
        pytest.skip("fixture data carry no district shares")
    strip = _strip
    assert json.dumps(strip(on), sort_keys=True) == json.dumps(strip(off), sort_keys=True)
    au = on["district_increments"]["allocation_uncertainty"]
    assert au["experiment"] == "E-176" and au["districts_sum_to_county_per_draw"] and all(au["districts_sum_to_county_per_draw"].values())
    assert all(on["district_increments"]["checks"]["districts_sum_to_state_per_draw"].values())
