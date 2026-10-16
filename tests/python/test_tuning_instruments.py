"""Tuning-program instruments (docs/TUNING-PROGRAM.md §1): experiment log, scorecard math, attribution."""

import json
import math

import pytest

from pipeline import attribution, experiments, scorecard


def test_experiment_log_prereg_then_close_once(tmp_path, monkeypatch):
    monkeypatch.setattr(experiments, "STORE", tmp_path / "experiments.json")
    monkeypatch.setattr(experiments, "DOC", tmp_path / "EXPERIMENTS.md")
    run = lambda *a: (monkeypatch.setattr("sys.argv", ["x", *a]), experiments.main())[1]
    run("prereg", "--stage", "C", "--title", "CA ADU 2017", "--hypothesis", "h", "--role", "test",
        "--expected", "80% range 0.3-1.0 per 1,000", "--rule", "inside range = pass")
    log = json.loads((tmp_path / "experiments.json").read_text())
    e = log["experiments"][0]
    assert e["id"] == "E-000" and e["decision"] == "pending" and e["expected"] and e["registered"]
    run("close", "E-000", "--after", '{"observed": 0.55}', "--decision", "keep")
    with pytest.raises(SystemExit):  # a closed experiment is never reopened or rewritten
        run("close", "E-000", "--decision", "reject")
    assert "inside range = pass" in (tmp_path / "EXPERIMENTS.md").read_text()


def test_leave_one_out_coverage_and_bias():
    rows = [{"class": "a", "error": e} for e in (-0.2, -0.1, 0.0, 0.0, 0.1, 0.2, 0.05, -0.05, 0.9, -0.9)]
    c = scorecard.loo_coverage(rows)
    assert c["a"]["n"] == 10 and 0.5 <= c["a"]["coverage"] <= 0.9  # the two outliers fall outside
    assert scorecard.bias_by_class(rows)["a"]["median_signed"] == pytest.approx(0.0)
    assert scorecard.status(0.8, 0.7, 0.9) == "meets" and scorecard.status(0.95, 0.7, 0.9) == "misses"
    assert scorecard.status(None) == "not yet measured"


def test_attribution_statistics():
    assert attribution.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert attribution.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    # y = 0.5 x within each group, different group levels: the within-group slope recovers 0.5.
    xs = [0, 1, 2, 3, 0, 1, 2, 3]
    ys = [0.5 * x + (5 if g == "u" else 0) for x, g in zip(xs, "rrrruuuu")]
    b, se, n = attribution.within_slope(xs, ys, list("rrrruuuu"))
    assert b == pytest.approx(0.5) and n == 8 and (se == pytest.approx(0.0, abs=1e-9) or math.isnan(se))
