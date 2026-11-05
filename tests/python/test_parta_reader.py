"""Part A refusing reader (D-319): test-county measured values are refused until the scoring commit."""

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


def test_unlock_needs_decision_value_record_and_real_commit(tmp_path):
    import subprocess

    root = _copy(tmp_path)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    sc = root / "validation/parta/scoring_commit.json"
    sc.parent.mkdir(parents=True, exist_ok=True)
    exps = json.loads((root / "validation/experiments.json").read_text())

    def set_decision(v):
        next(e for e in exps["experiments"] if e["id"] == "E-185")["decision"] = v
        (root / "validation/experiments.json").write_text(json.dumps(exps))

    sc.write_text(json.dumps({"experiment": "E-185", "commit": head, "decision": "D-999"}))
    with pytest.raises(R.TestCountyRefused):
        R.may_measure("42041", root)  # still pending
    set_decision("anything but scored")
    with pytest.raises(R.TestCountyRefused):
        R.may_measure("42041", root)
    set_decision(R.UNLOCK_DECISION)
    R.may_measure("42041", root)  # decision value, record and an existing commit
    for bad in ({"experiment": "E-185", "commit": "a" * 40, "decision": "D-999"},  # no such commit
                {"experiment": "E-185", "commit": head},  # no decision record
                {"experiment": "E-186", "commit": head, "decision": "D-999"}):
        sc.write_text(json.dumps(bad))
        with pytest.raises(R.TestCountyRefused):
            R.may_measure("42041", root)


def test_no_test_county_measured_file_committed():
    d = ROOT / "validation/parta/measured"
    test = set(R.split()["test"])
    assert not any(p.stem in test for p in d.glob("*.json")) if d.exists() else True
    assert not (ROOT / "validation/parta/scoring_commit.json").exists()


def test_part_a_code_never_reads_partc_records_or_test_county_counts():
    """Leakage (review, D-319): nothing under pipeline/parta/ or parta/ reads data/partc_parcels or the Part C count
    fields; the one Part C file read (the audit's layer list) is read for a county only after the reader allows it."""
    import inspect

    from pipeline.parta import counts as C

    for f in [*(ROOT / "pipeline/parta").rglob("*.py"), *(ROOT / "parta").rglob("*.ts")]:
        src = f.read_text()
        for bad in ("partc_parcels", "partC_counts", "partC_evidence", "partC_parcels_manifest"):
            assert bad not in src, f"{f}: {bad}"
        if "partC_coverage_audit" in src:
            assert f.name == "counts.py", f
    layer_src = inspect.getsource(C.layer)
    for field in ('["counts"]', '"sanity"', "nonnull_share"):
        assert field not in layer_src
    assert inspect.getsource(C.measure).index("reader.may_measure") < inspect.getsource(C.measure).index("layer(")
    with pytest.raises(R.TestCountyRefused):
        C.measure("42041")  # refused before the audit file is opened or any request is made
