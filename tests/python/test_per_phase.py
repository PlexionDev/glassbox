"""Tests for the per-phase reporting helper and the G-A flag (pipeline/per_phase.py; D-338)."""

import pytest

from pipeline.per_phase import per_phase_report, phase_of, unaddressed_flags

# The E-188 pattern in miniature: worse at the onset origin, much better at three in-bust origins.
E188_LIKE = [{"unit": 2005, "phase": "onset", "d": 0.041},
             {"unit": 2006, "phase": "in_bust", "d": -0.235},
             {"unit": 2007, "phase": "in_bust", "d": -0.364},
             {"unit": 2008, "phase": "in_bust", "d": -0.319}]


def test_pooled_pass_hiding_one_failing_origin_raises_the_flag():
    rep = per_phase_report(E188_LIKE, metric="N2", margin=0.03)
    assert rep["pooled"]["pass"] is True and rep["pooled"]["value"] < 0
    assert rep["flag"]["raised"] is True
    assert rep["flag"]["failing"] == ["2005 (onset)", "phase onset"]
    assert [u["pass"] for u in rep["by_unit"]] == [False, True, True, True]
    assert {p["phase"]: p["n"] for p in rep["by_phase"]} == {"onset": 1, "in_bust": 3}


def test_no_flag_when_every_phase_passes():
    rows = [dict(r, d=min(r["d"], 0.0)) for r in E188_LIKE]
    rep = per_phase_report(rows, metric="N2", margin=0.03)
    assert rep["flag"]["raised"] is False and rep["flag"]["failing"] == []


def test_no_flag_when_pooled_already_fails():
    rows = [dict(r, d=0.2) for r in E188_LIKE]
    rep = per_phase_report(rows, metric="N2", margin=0.03)
    assert rep["pooled"]["pass"] is False and rep["flag"]["raised"] is False  # the gate fails outright


def test_lower_is_worse_and_per_phase_margins():
    rows = [{"unit": 1, "phase": "a", "d": -0.05}, {"unit": 2, "phase": "b", "d": 0.3}]
    rep = per_phase_report(rows, metric="coverage", margin={"a": 0.1, "b": 0.01, "pooled": 0.02}, worse="lower")
    assert rep["flag"]["raised"] is False  # -0.05 is within a's 0.1
    rep = per_phase_report(rows, metric="coverage", margin={"a": 0.01, "b": 0.01, "pooled": 0.02}, worse="lower")
    assert rep["flag"]["failing"] == ["1 (a)", "phase a"]


def test_gate_pooled_verdict_overrides_and_margin_map_needs_pooled():
    rep = per_phase_report(E188_LIKE, metric="N2", margin={"onset": 0.03, "in_bust": 0.03}, pooled_pass=True)
    assert rep["flag"]["raised"] is True
    with pytest.raises(ValueError):
        per_phase_report(E188_LIKE, metric="N2", margin={"onset": 0.03, "in_bust": 0.03})


def test_phases_from_registration_and_median():
    ph = phase_of({"onset": [2005], "in_bust": [2006, 2007, 2008]})
    rows = [{"unit": r["unit"], "d": r["d"]} for r in E188_LIKE] + [{"unit": 2005, "d": 0.0}]
    rep = per_phase_report(rows, metric="N2", margin=0.03, phases=ph, aggregate="median")
    assert rep["by_unit"][0] == {"unit": 2005, "phase": "onset", "value": 0.0205, "n": 2, "margin": 0.03, "pass": True}
    with pytest.raises(ValueError):
        phase_of({"a": [1], "b": [1]})


def test_unit_with_two_phases_or_no_phase_refused():
    with pytest.raises(ValueError):
        per_phase_report([{"unit": 1, "phase": "a", "d": 0}, {"unit": 1, "phase": "b", "d": 0}], metric="m", margin=1)
    with pytest.raises(ValueError):
        per_phase_report([{"unit": 1, "d": 0}], metric="m", margin=1)


def test_raised_flag_must_be_addressed_in_the_result():
    reps = [per_phase_report(E188_LIKE, metric="N2", margin=0.03),
            per_phase_report([dict(r, d=-0.1) for r in E188_LIKE], metric="N11", margin=0.03)]
    assert unaddressed_flags(reps, {}) == ["N2"]
    assert unaddressed_flags(reps, {"guards": {"G-A": {"N2": {"response": " "}}}}) == ["N2"]
    done = {"guards": {"G-A": {"N2": {"response": "onset origin 2005 worse than benchmark; fallback arm adopted"}}}}
    assert unaddressed_flags(reps, done) == []
