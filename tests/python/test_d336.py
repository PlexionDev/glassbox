"""D-336 (pipeline/d336_ranges.py): its own guard, the production pools and the diagnostic's labels."""

import json
from pathlib import Path

import pytest

from pipeline import d336_ranges as D
from pipeline import e188_pools as P

ROOT = Path(__file__).resolve().parents[2]


def _root(tmp_path: Path, result: dict | None, decision_row: bool) -> Path:
    (tmp_path / "validation/accuracy").mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    if result is not None:
        (tmp_path / "validation/accuracy/e188_result.json").write_text(json.dumps(result))
    rows = "| ID | Date | Decision |\n" + ("| D-336 | 2026-11-07 | ranges |\n" if decision_row else "")
    (tmp_path / "docs/DECISIONS.md").write_text(rows)
    return tmp_path


def test_guard_refuses_without_a_spent_confirmation_or_the_decision(tmp_path):
    with pytest.raises(SystemExit, match="D-336"):
        D.require_d336(_root(tmp_path / "a", None, True))
    with pytest.raises(SystemExit, match="D-336"):
        D.require_d336(_root(tmp_path / "b", {"mode": "development", "verdict": "FAIL"}, True))
    with pytest.raises(SystemExit, match="no D-336 row"):
        D.require_d336(_root(tmp_path / "c", {"mode": "confirmation", "verdict": "FAIL"}, False))
    assert D.require_d336(_root(tmp_path / "d", {"mode": "confirmation", "verdict": "FAIL"}, True))["decision"] == "D-336"


def test_guard_passes_here_and_the_e188_guards_are_untouched():
    assert D.require_d336()["e188_verdict"] == "FAIL"
    src = (ROOT / "pipeline/e188_pools.py").read_text()
    assert 'does not record a PASS (production stays at freeze-3)' in src  # the E-188 production refusal is unchanged
    with pytest.raises(SystemExit, match="PASS"):
        P.cmd_production()


def test_f3_state_rows_use_five_times_last3():
    ser = {"01": {y: 100.0 + y - 1990 for y in range(1984, 2000)}}
    rows = D.state_rows_f3(ser, "h1_5", [1990])
    o, st, E = rows[0]
    l3 = (ser["01"][1988] + ser["01"][1989] + ser["01"][1990]) / 3
    A = sum(ser["01"][y] for y in range(1991, 1996))
    assert (o, st) == (1990, "01") and abs(E - __import__("math").log((A + 1) / (5 * l3 + 1))) < 1e-12


@pytest.mark.skipif(not D.PRODUCTION_FILE.exists(), reason="production pools not built")
def test_production_pools_record_the_construction():
    pf = json.loads(D.PRODUCTION_FILE.read_text())
    assert pf["decision"] == "D-336" and pf["ruling"] == "Adopt register" and pf["label"] == D.LABEL
    assert pf["pool_origins"] == list(range(1994, 2020)) and pf["state_splice"] == "ratio_1993" and pf["state_regime"] == "last3_vs_normal"
    assert set(pf["excluded_states_from_pools"]) == P.FOUR
    assert "trough guard" in pf["no_c3_c4_c5"]


@pytest.mark.skipif(not D.DIAGNOSTIC_FILE.exists(), reason="diagnostic not run")
def test_diagnostic_is_labelled_and_nothing_is_chosen_from_it():
    d = json.loads(D.DIAGNOSTIC_FILE.read_text())
    assert d["label"] == "chosen after the confirmation result; diagnostic, not a test"
    assert "No value" in d["nothing_chosen"]
    for m in ("confirmation", "development"):
        for w in ("y1_5", "y2_6"):
            x = d[m][w]
            assert x["checks"]["state_rows_n_mismatch"] == 0 and x["checks"]["state_rows_a_mismatch"] == 0
            assert 0 < x["county"]["d336"]["coverage_80"] < 1


def test_stratified_draws_are_the_pool_quantiles():
    import random
    pool = sorted([-1.0, -0.5, 0.0, 0.5, 1.0])
    v = D.stratified(pool, random.Random(1), 4)
    assert sorted(v) == [D.interp(pool, (k + 0.5) / 4) for k in range(4)]
