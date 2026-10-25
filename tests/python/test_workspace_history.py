"""Phase C workspace: permit history (pipeline/workspace_history.py) and the Rules Gate number check over the workspace
extracts (tools/brief_check.py workspace_problems)."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)
HIST = ROOT / "app/public/bundles/pa/history.json"
INPUTS = all((ROOT / p).exists() for p in ("data/raw/census_bps_county_1990s/co1990a.txt", "data/raw/census_bps_county/co2025a.txt",
                                           "data/raw/census_bps_place_national/ne2025a.txt", "data/processed/districts/sld_block_assignment.parquet"))


def test_committed_extracts_pass(monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    probs, n = bc.workspace_problems(ROOT)
    assert probs == [] and n > 3000


@pytest.mark.skipif(not INPUTS, reason="Census BPS inputs and the block file are not on this machine")
def test_history_is_what_the_pipeline_builds_from_its_inputs():
    from pipeline import workspace_history as W
    doc = W.build()
    assert json.dumps(doc, separators=(",", ":")) + "\n" == HIST.read_text()


def _tree(tmp: Path) -> Path:
    for rel in ("app/public/bundles/pa/workspace.json", "app/public/bundles/pa/history.json", "app/public/bundles/pa/answers.json"):
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp / rel)
    h = json.loads(HIST.read_text())
    for y, rec in h["files"].items():  # the county files, where present, so the history check runs in the copy too
        src = ROOT / rec["county"]
        if src.exists():
            (tmp / rec["county"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, tmp / rec["county"])
    return tmp


def test_a_changed_cite_or_run_record_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    root = _tree(tmp_path)
    p = root / "app/public/bundles/pa/workspace.json"
    d = json.loads(p.read_text())
    d["state"]["current"]["five_year"]["typical"]["q"] = [3, 2, 1]
    d["runs"]["hb2186"]["sha256"] = "0" * 64
    p.write_text(json.dumps(d))
    probs = bc.workspace_problems(root)[0]
    assert any("not ordered" in x for x in probs)
    assert any("run hb2186 record differs" in x for x in probs)


@pytest.mark.skipif(not (ROOT / "data/raw/census_bps_county/co2024a.txt").exists(), reason="county files not on this machine")
def test_a_changed_history_figure_fails(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    p = root / "app/public/bundles/pa/history.json"
    d = json.loads(p.read_text())
    i = d["years"].index(2024)
    d["counties"]["42003"]["1"][i] += 1
    p.write_text(json.dumps(d))
    probs = bc.workspace_problems(root)[0]
    assert any("county 42003 2024 differs" in x for x in probs) and any("state 2024" in x for x in probs) is False
