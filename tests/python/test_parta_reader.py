"""Part A refusing reader (D-317): test-county measured values are refused until the scoring commit."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from pipeline.parta import reader as R

ROOT = Path(__file__).resolve().parents[2]


def _copy(tmp: Path) -> Path:
    for rel in ("validation/accuracy/e185_amendment_2.json", "validation/experiments.json"):
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp / rel)
    return tmp


def test_split_is_the_amended_one():
    s = R.split()
    assert len(s["test"]) == 8 and s["development"] == ["42009", "42053", "42091"]
    assert {"42017", "42063"} <= set(s["test"])


def test_test_county_refused_dev_county_open(tmp_path):
    root = _copy(tmp_path)
    R.may_measure("42091", root)
    for g in R.split(root)["test"]:
        with pytest.raises(R.TestCountyRefused):
            R.may_measure(g, root)
    with pytest.raises(R.TestCountyRefused):
        R.may_measure("42003", root)  # Allegheny: not a usable county, proxy only


def test_writes_and_reads_go_through_the_gate(tmp_path):
    root = _copy(tmp_path)
    R.write_measured("42009", {"n": 1}, root)
    assert R.read_measured("42009", root) == {"n": 1}
    d = root / "validation/parta/measured"
    (d / "42041.json").write_text("{}")  # a file planted for a test county is still refused
    with pytest.raises(R.TestCountyRefused):
        R.read_measured("42041", root)
    with pytest.raises(R.TestCountyRefused):
        R.write_measured("42041", {}, root)


def test_scoring_commit_alone_does_not_unlock_while_pending(tmp_path):
    root = _copy(tmp_path)
    sc = root / "validation/parta/scoring_commit.json"
    sc.parent.mkdir(parents=True, exist_ok=True)
    sc.write_text(json.dumps({"experiment": "E-185", "commit": "a" * 40}))
    with pytest.raises(R.TestCountyRefused):
        R.may_measure("42041", root)
    exps = json.loads((root / "validation/experiments.json").read_text())
    next(e for e in exps["experiments"] if e["id"] == "E-185")["decision"] = "scored"
    (root / "validation/experiments.json").write_text(json.dumps(exps))
    R.may_measure("42041", root)
    sc.write_text(json.dumps({"experiment": "E-185", "commit": "not-a-hash"}))
    with pytest.raises(R.TestCountyRefused):
        R.may_measure("42041", root)


def test_no_test_county_measured_file_committed():
    d = ROOT / "validation/parta/measured"
    test = set(R.split()["test"])
    assert not any(p.stem in test for p in d.glob("*.json")) if d.exists() else True
    assert not (ROOT / "validation/parta/scoring_commit.json").exists()
