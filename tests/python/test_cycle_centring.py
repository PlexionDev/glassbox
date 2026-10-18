"""E-133 (D-167): the shared centring rule for cycle signals, on synthetic rows (no network, no shared data)."""

import math

import pytest

from pipeline import cycle_centring as C

GRID = [round(-1.0 + 0.01 * i, 2) for i in range(201)]


def _rows(beta_true, xs, shift=0.0, states=("01", "02")):
    """Rows whose actual follows drift beta_true (x - mean(x)) from a flat median of 50 (10 a year)."""
    xm = sum(xs) / len(xs)
    rows = []
    for k, s in enumerate(states):
        for i, x in enumerate(xs):
            g = beta_true * (x - xm)
            a = sum(10 * math.exp(g * h) for h in range(1, 6))
            rows.append({"o": 2012, "g": f"{s}{i:03d}", "s": s, "a": a, "m": 50.0, "ym": [10.0] * 5, "x": x + shift})
    return rows


def test_xbar_is_the_fit_row_mean_and_the_drift_averages_zero_there():
    rows = _rows(0.0, [-0.3, -0.2, -0.1, 0.0], shift=-0.5)
    df = C.frame(rows, lambda r: r["x"])
    xb = C.xbar(df)
    assert xb == pytest.approx(-0.65)
    assert sum(C.drift(0.4, r["x"], xb) for r in rows) == pytest.approx(0.0, abs=1e-12)


def test_a_signal_with_a_non_zero_mean_recovers_the_slope_without_a_level_shift():
    rows = _rows(-0.4, [-0.3, -0.1, 0.1, 0.3, 0.5], shift=-0.2)  # the signal averages -0.1 + -0.2, not zero
    f = C.fit(C.frame(rows, lambda r: r["x"]), GRID)
    assert f["beta"] == pytest.approx(-0.4) and f["xbar"] == pytest.approx(-0.1)


def test_missing_signal_rows_are_left_out_and_get_no_drift():
    rows = _rows(0.0, [0.1, 0.2])
    rows[0]["x"] = None
    df = C.frame(rows, lambda r: r["x"])
    assert df.height == len(rows) - 1
    assert C.drift(0.5, None, 0.3) == 0.0


def test_ties_go_to_the_smaller_beta_and_groups_pool_toward_the_all_row_beta():
    flat = [{**r, "a": 50.0} for r in _rows(0.0, [0.0, 0.0, 0.0])]
    assert C.fit(C.frame(flat, lambda r: r["x"]), GRID)["beta"] == 0.0
    rows = _rows(-0.4, [-0.3, -0.1, 0.1, 0.3])
    f = C.fit(C.frame(rows, lambda r: r["x"], lambda r: "west" if r["s"] == "01" else "south"), GRID, n0=4)
    for g in ("west", "south"):
        v = f["groups"][g]
        assert v["pooled"] == pytest.approx((v["n"] * v["own"] + 4 * f["beta"]) / (v["n"] + 4))
    assert C.fit(C.frame(rows[:0], lambda r: r["x"]), GRID)["n"] == 0


def test_loss_matches_the_shared_approximation_including_zero_medians():
    from pipeline import e121_price_cost as E
    rows = _rows(-0.3, [-0.2, 0.0, 0.3])
    rows[0]["m"] = 0.0
    rows[1]["ym"] = [0.0] * 5
    df = C.frame(rows, lambda r: r["x"])
    xb = C.xbar(df)
    for beta in (-0.5, 0.0, 0.4):
        got = C.losses(df, [beta], xb)["sum"][0]
        want = sum(abs(E.le(r["a"], E.cand_median(r["m"], r["ym"], beta * (r["x"] - xb)))) for r in rows)
        assert got == pytest.approx(want, abs=1e-9)
