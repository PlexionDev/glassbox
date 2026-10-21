"""D-239 (Paul 2026-10-20): 'limited' is always an evidence grade shown beside a real number, never in place of one.

Checks tools/judge_sweep.py limited_without_number on synthetic blocks and on a real fixture run (New Hampshire, every
lever flag that runs there), so a block that says 'limited' with no range fails here."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("judge_sweep", ROOT / "tools/judge_sweep.py")
js = importlib.util.module_from_spec(spec)
spec.loader.exec_module(js)


def test_synthetic_blocks():
    good = {"a": {"evidence_grade": "limited", "five_year": {"p10": 1, "p50": 2, "p90": 3}}}
    bad = {"a": {"evidence_grade": "limited", "label": "possible effect"}, "b": {"status": "limited"}}
    assert js.limited_without_number(good) == []
    assert js.limited_without_number(bad) == ["/a", "/b"]


def test_fixture_run_never_shows_limited_alone(tmp_path):
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    od = tmp_path / "run"
    subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(od),
                    "--data-dir", str(data / "processed"), "--single-stair", "nh_sb282", "--approval-clock", "wy_hb2",
                    "--manufactured", "road301"], cwd=ROOT, check=True, capture_output=True, text=True)
    run = json.loads((od / "run_33.json").read_text())
    assert js.limited_without_number(run) == []
