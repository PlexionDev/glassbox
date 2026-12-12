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
    # New Hampshire's single-stair and commercial-land laws are in its current law (law ledger), which fixture runs carry
    # since the extracts hold their inputs; the single-stair flag is then refused as already current law, so it runs on
    # the trend alone (--baseline-laws none) in the second run.
    for name, extra in (("ledger", []), ("trend", ["--baseline-laws", "none", "--single-stair", "nh_sb282"])):
        od = tmp_path / name
        subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(od),
                        "--data-dir", str(data / "processed"), "--approval-clock", "wy_hb2", "--manufactured", "road301", *extra],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        run = json.loads((od / "run_33.json").read_text())
        assert js.limited_without_number(run) == [], name
