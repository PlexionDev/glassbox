"""D-247 (disclosed bug fix): the frequent-bus-stop table behind TOD is recorded in every run's reproduce block (SHA-256
or absence); a production run without it stops, unless --allow-rail-only-tod, which labels the run tod_rail_only, and
the brief pipeline refuses such a run."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def fixture_data(tmp_path_factory):
    data = tmp_path_factory.mktemp("fx")
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    if not (data / "processed/frequent_bus_stops.parquet").exists():
        pytest.skip("fixture data carry no frequent-bus-stop table")
    return data / "processed"


def _run(data: Path, out: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", "cli/run.ts", "--state", "44", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(out), "--data-dir", str(data), *extra],
                          cwd=ROOT, capture_output=True, text=True, env=os.environ.copy())


def test_table_hash_recorded(fixture_data, tmp_path):
    r = _run(fixture_data, tmp_path / "with")
    assert r.returncode == 0, r.stderr[-2000:]
    run = json.loads((tmp_path / "with/run_44.json").read_text())
    rec = run["reproduce"]["optional_tables"]["frequent_bus_stops"]
    assert rec["present"] and rec["sha256"] == hashlib.sha256((fixture_data / "frequent_bus_stops.parquet").read_bytes()).hexdigest()
    assert "tod_rail_only" not in run


def test_missing_table_stops_the_run_unless_flagged(fixture_data, tmp_path):
    data = tmp_path / "nobus"
    data.mkdir()
    for f in fixture_data.iterdir():
        if f.name != "frequent_bus_stops.parquet":
            (data / f.name).symlink_to(f.resolve()) if f.is_file() else shutil.copytree(f, data / f.name, symlinks=True)
    r = _run(data, tmp_path / "stop")
    assert r.returncode != 0 and "frequent_bus_stops.parquet is missing" in r.stderr
    r = _run(data, tmp_path / "flag", "--allow-rail-only-tod")
    assert r.returncode == 0, r.stderr[-2000:]
    run = json.loads((tmp_path / "flag/run_44.json").read_text())
    assert run["reproduce"]["optional_tables"]["frequent_bus_stops"]["present"] is False
    assert run["tod_rail_only"]["decision"] == "D-247"


def test_briefs_refuse_a_rail_only_run():
    from pipeline import briefs
    assert briefs.published_run({"run_id": "x"}, "pa") == {"run_id": "x"}
    with pytest.raises(briefs.BriefError, match="tod_rail_only"):
        briefs.published_run({"run_id": "x", "tod_rail_only": {"decision": "D-247"}}, "pa")
