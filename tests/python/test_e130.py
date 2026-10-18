"""E-130 (D-163) shrinkage and E-131 (D-164) regime fits, on synthetic tables (no network, no shared data)."""

import math

import pytest

from pipeline import e130_cycle_retest as R


def _A(state_losses):
    """A per-state table from {state: (beta_star, n)}: quadratic loss around each state's own best beta."""
    return {s: [[n * (b - bs) ** 2 for b in R.GRID], n] for s, (bs, n) in state_losses.items()}


def test_grid_is_widened_and_snaps():
    assert R.GRID[0] == -1.5 and R.GRID[-1] == 1.5 and len(R.GRID) == 301
    assert R.GRID[R.gi(-0.504)] == -0.5 and R.GRID[R.gi(9.0)] == 1.5


def test_argmin_excludes_held_out_state():
    R._TOTALS.clear()
    A = _A({"01": (-0.4, 100), "02": (-0.4, 100), "03": (1.0, 1000)})
    assert R.argmin_beta(A, set())[0] == pytest.approx(0.77, abs=0.01)
    assert R.argmin_beta(A, {"03"})[0] == pytest.approx(-0.4)
    assert R.argmin_beta(A, {"01", "02", "03"}) == (0.0, 0)


def test_shrinkage_is_one_when_states_agree_and_small_when_they_disagree():
    R._TOTALS.clear()
    agree = _A({f"{i:02d}": (-0.4, 100) for i in range(1, 6)})
    f = R.fit_e130_fold(agree, {"01"})
    assert f["beta"] == pytest.approx(-0.4) and f["c"] == 1.0 and f["beta_used"] == pytest.approx(-0.4)
    R._TOTALS.clear()
    split = _A({"01": (0.5, 100), "02": (-0.5, 100), "03": (0.5, 100), "04": (-0.5, 100), "05": (0.0, 1)})
    g = R.fit_e130_fold(split, {"05"})
    assert g["c"] <= 0.1


def test_regime_coefficients_pool_toward_the_single_beta():
    R._TOTALS.clear()
    A = _A({"01": (-0.4, 4000)})
    Ar = {"expanding": _A({"01": (-0.4, 4000)}), "contracting": _A({"01": (0.6, 0)})}
    Ar["contracting"]["01"][1] = 0
    f = R.fit_e131_fold(A, Ar, set())
    assert f["expanding"]["pooled"] == pytest.approx((4000 * -0.4 + 2000 * -0.4) / 6000)
    assert f["contracting"]["n"] == 0 and f["contracting"]["pooled"] == pytest.approx(-0.4)
    R._TOTALS.clear()
    Ar2 = {"expanding": _A({"01": (-0.4, 2000)}), "contracting": _A({"01": (0.6, 2000)})}
    f2 = R.fit_e131_fold(A, Ar2, set())
    assert f2["contracting"]["pooled"] == pytest.approx((2000 * 0.6 + 2000 * -0.4) / 4000)
