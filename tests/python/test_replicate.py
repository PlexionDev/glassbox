"""The E-058 replication comparison (pipeline/replicate.py, D-110) flags what it should and nothing else."""

import copy
import json
from pathlib import Path

import hashlib
import subprocess

import pipeline.replicate as rep
from pipeline.replicate import compare, headline, tolerance

PUBLISHED = json.loads(Path("validation/baseline_benchmarks.json").read_text())


def test_headline_names_the_documented_numbers():
    h = headline(PUBLISHED)
    assert h["counties"] == 23732 and h["states"] == 50
    assert h["model.mean_abs_log_error"] == 0.533 and h["avg5.mean_abs_log_error"] == 0.552  # E-117 (D-150)
    assert h["model.coverage_80"] == 0.727
    assert h["last3_minus_model.mean_abs_log_error.verdict"] == "ties"
    assert h["avg5_minus_model.mean_abs_log_error.verdict"] == "beats"


def test_identical_files_match():
    assert all(r["within_tolerance"] for r in compare(PUBLISHED, copy.deepcopy(PUBLISHED)))


def test_small_drift_passes_large_drift_and_verdict_change_fail():
    r = copy.deepcopy(PUBLISHED)
    r["all"]["forecasters"]["model"]["mean_abs_log_error"] += 0.004  # inside 0.005
    assert all(x["within_tolerance"] for x in compare(PUBLISHED, r))
    r["all"]["forecasters"]["model"]["coverage_80"] += 0.02  # outside 0.01
    r["all"]["vs_model"]["last3"]["mean_abs_log_error"]["verdict"] = "loses"
    bad = {x["name"] for x in compare(PUBLISHED, r) if not x["within_tolerance"]}
    assert bad == {"model.coverage_80", "last3_minus_model.mean_abs_log_error.verdict"}


def test_36_rows():  # 31 headline rows (E-058) + 5 for the builder-rule benchmark (E-138, D-178)
    assert len(compare(PUBLISHED, copy.deepcopy(PUBLISHED))) == 36


def test_missing_replicated_key_fails():
    r = copy.deepcopy(PUBLISHED)
    del r["all"]["forecasters"]["model"]["coverage_80"]
    rows = compare(PUBLISHED, r)
    assert not all(x["within_tolerance"] for x in rows)
    r2 = copy.deepcopy(PUBLISHED)
    del r2["statewide"]
    assert not any(x["within_tolerance"] for x in compare(PUBLISHED, r2))


def test_interval_score_difference_has_its_own_tolerance():
    assert tolerance("avg5_minus_model.mean_abs_log_error") == 0.003
    assert tolerance("avg5_minus_model.interval_score_80") == 0.03
    assert tolerance("model.interval_score_80") == 0.03
    r = copy.deepcopy(PUBLISHED)
    r["all"]["vs_model"]["avg5"]["interval_score_80"]["benchmark_minus_model"] += 0.02
    assert all(x["within_tolerance"] for x in compare(PUBLISHED, r))
    r["all"]["vs_model"]["avg5"]["mean_abs_log_error"]["benchmark_minus_model"] += 0.02
    bad = {x["name"] for x in compare(PUBLISHED, r) if not x["within_tolerance"]}
    assert bad == {"avg5_minus_model.mean_abs_log_error"}


def test_pinned_file_is_the_published_one():
    head = subprocess.check_output(["git", "show", "HEAD:validation/baseline_benchmarks.json"])
    assert hashlib.sha256(head).hexdigest() == rep.PUBLISHED_SHA256


def test_cmd_compare_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rep, "OUT_DIR", tmp_path)
    monkeypatch.setattr(rep, "ROOT", tmp_path)
    (tmp_path / "validation").mkdir()
    published = Path("validation/baseline_benchmarks.json").read_bytes()
    drifted = json.loads(published)
    drifted["all"]["forecasters"]["model"]["coverage_80"] += 0.05
    (tmp_path / "validation/baseline_benchmarks.json").write_text(json.dumps(drifted))
    real = subprocess.check_output
    monkeypatch.setattr(rep.subprocess, "check_output",
                        lambda cmd, **kw: published if cmd[:2] == ["git", "show"] else "abc" if "rev-parse" in cmd else real(cmd, **kw))
    assert rep.cmd_compare() == 1  # a number outside tolerance
    (tmp_path / "validation/baseline_benchmarks.json").write_bytes(published)
    assert rep.cmd_compare() == 0  # identical files
    monkeypatch.setattr(rep, "PUBLISHED_SHA256", "0" * 64)
    assert rep.cmd_compare() == 2  # HEAD's copy is not the pinned one
    assert "not the published E-058 file" in capsys.readouterr().out
