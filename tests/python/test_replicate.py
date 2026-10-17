"""The E-058 replication comparison (pipeline/replicate.py, D-110) flags what it should and nothing else."""

import copy
import json
from pathlib import Path

from pipeline.replicate import compare, headline

PUBLISHED = json.loads(Path("validation/baseline_benchmarks.json").read_text())


def test_headline_names_the_documented_numbers():
    h = headline(PUBLISHED)
    assert h["counties"] == 23732 and h["states"] == 50
    assert h["model.mean_abs_log_error"] == 0.551 and h["avg5.mean_abs_log_error"] == 0.552
    assert h["model.coverage_80"] == 0.721
    assert h["last3_minus_model.mean_abs_log_error.verdict"] == "loses"
    assert h["avg5_minus_model.mean_abs_log_error.verdict"] == "ties"


def test_identical_files_match():
    assert all(r["within_tolerance"] for r in compare(PUBLISHED, copy.deepcopy(PUBLISHED)))


def test_small_drift_passes_large_drift_and_verdict_change_fail():
    r = copy.deepcopy(PUBLISHED)
    r["all"]["forecasters"]["model"]["mean_abs_log_error"] += 0.004  # inside 0.005
    assert all(x["within_tolerance"] for x in compare(PUBLISHED, r))
    r["all"]["forecasters"]["model"]["coverage_80"] += 0.02  # outside 0.01
    r["all"]["vs_model"]["last3"]["mean_abs_log_error"]["verdict"] = "ties"
    bad = {x["name"] for x in compare(PUBLISHED, r) if not x["within_tolerance"]}
    assert bad == {"model.coverage_80", "last3_minus_model.mean_abs_log_error.verdict"}
