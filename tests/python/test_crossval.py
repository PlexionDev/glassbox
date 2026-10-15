"""Cross-validation standard (D-057): the lock is stable and append-only, locked units never reach a fit, final runs once."""

import json

import pytest

from pipeline import crossval, crossval_units


def test_lock_rule_is_stable_and_near_20_percent():
    units = [f"{i:05d}" for i in range(4000)]
    share = sum(crossval.is_locked_by_rule("eligible_lots", u) for u in units) / len(units)
    assert 0.18 < share < 0.22
    assert [crossval.is_locked_by_rule("fees", u) for u in units[:50]] == [crossval.is_locked_by_rule("fees", u) for u in units[:50]]


def test_committed_lock_covers_every_unit_the_rule_locks_and_never_shrinks():
    lock = crossval.load_lock()
    for family, units in crossval_units.all_units().items():
        assert {u for u in units if crossval.is_locked_by_rule(family, u)} <= set(lock[family]), family
    # D-051's California hold-out is the ADU-uptake lock (fixed before the σ fit).
    assert set(crossval_units.adu_uptake_locked()) <= set(lock["adu_uptake"])


def test_lock_is_append_only(tmp_path, monkeypatch):
    monkeypatch.setattr(crossval, "LOCK_FILE", tmp_path / "lock.json")
    first = crossval.lock({"fees": ["a", "b", "c"] + [f"m{i}" for i in range(40)]})
    second = crossval.lock({"fees": ["z1", "z2"]})  # earlier units no longer listed
    assert set(first["fees"]) <= set(second["fees"])


def test_locked_units_cannot_reach_a_fit():
    fam = "eligible_lots"
    some_locked = sorted(crossval.locked(fam))[:1]
    with pytest.raises(RuntimeError):
        crossval.assert_untouched(["99999", *some_locked], fam)
    rows = [{"geoid": g} for g in [*some_locked, "99999"]]
    assert all(r["geoid"] not in crossval.locked(fam) for r in crossval.tuning(rows, fam))


def test_final_scoring_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(crossval, "FINAL", tmp_path / "final.json")
    crossval.final({"x": 1})
    with pytest.raises(RuntimeError):
        crossval.final({"x": 2})
    assert json.loads((tmp_path / "final.json").read_text()) == {"x": 1}
