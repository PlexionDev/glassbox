"""D-488 (sigma lane) follow-up 2: the published runs still match the assumption files they were made from.

A run ID hashes the full assumption text (comments included), so any edit to an assumptions/*.yaml file means no
published command reproduces its run ID until every published run is regenerated. The record holds the text's SHA-256
as of the published runs (tools/published_assumptions_text.py). The second test checks the fields the runs do record:
each published run's model code and assumption version names are the current ones (that alone would not have caught a
comment-only edit, hence the first test). Montana's run and its provenance record are never opened.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from tools.published_assumptions_text import OUT, current

ROOT = Path(__file__).resolve().parents[2]
SKIP = {"mt.json"}  # sealed: never opened


def test_assumption_text_matches_the_published_runs():
    recorded = json.loads(OUT.read_text())["files"]
    now = current()
    changed = sorted(f for f in set(recorded) | set(now) if recorded.get(f) != now.get(f))
    assert not changed, ("assumption text changed: regenerate every published run, then update this record "
                         "(tools/published_assumptions_text.py). Changing any assumptions text, comments included, changes "
                         f"every run ID. Files: {', '.join(changed)}")


def _versions() -> list[str]:
    out = []
    for p in sorted((ROOT / "assumptions").glob("*.yaml")):
        m = re.search(r"^version:\s*(\S+)", p.read_text(), re.M)
        assert m, p
        out.append(m.group(1))
    return sorted(out)


CODE = json.loads((ROOT / "validation/regeneration_record.json").read_text())["model_code_sha256"]
RUNS = sorted(p.name for p in (ROOT / "docs/generated/runs").glob("*.json") if p.name not in SKIP)


@pytest.mark.parametrize("name", RUNS)
def test_published_run_carries_current_code_and_versions(name):
    d = json.loads((ROOT / "docs/generated/runs" / name).read_text())
    rep = d.get("reproduce") if isinstance(d.get("reproduce"), dict) else None
    if rep is None or "run_id" not in d:
        pytest.skip("not a run file")
    assert rep.get("model_code_sha256") == CODE, name
    if "assumptions_versions" in rep:
        listed = [v for v in rep["assumptions_versions"] if not v.startswith("lever-")]  # lever files add their own
        assert sorted(listed) == _versions(), name


RERUNS = {  # published command, recorded run ID: one lever run and one state extract (slow: a full model run each)
    "official_hb2186": (["--state", "42", "--live", "--draws", "5000", "--economy", "typical", "--adu-headline", "all_types"],
                        lambda: json.loads((ROOT / "app/public/bundles/pa/levers.json").read_text())["runs"]["official_hb2186"]["run_id"]),
    "co": (["--state", "08", "--sensitivity", "skip"], lambda: json.loads((ROOT / "docs/generated/runs/co.json").read_text())["run_id"]),
}


@pytest.mark.skipif(os.environ.get("GLASSBOX_RERUN_PUBLISHED") != "1", reason="full model reruns (about 2 to 5 minutes each): GLASSBOX_RERUN_PUBLISHED=1 uv run --frozen pytest tests/python/test_published_assumptions_text.py")
@pytest.mark.parametrize("key", sorted(RERUNS))
def test_published_command_reproduces_its_run_id(key, tmp_path):
    import subprocess
    args, recorded = RERUNS[key]
    subprocess.run(["node", "cli/run.ts", *args, "--out-dir", str(tmp_path)], cwd=ROOT, check=True, capture_output=True)
    run = next(tmp_path.glob("run_*.json"))
    assert json.loads(run.read_text())["run_id"] == recorded(), f"{key}: the published command no longer gives its run ID"


def test_lever_runs_carry_current_code():
    lv = json.loads((ROOT / "app/public/bundles/pa/levers.json").read_text())
    assert lv["model_code_sha256"] == CODE
