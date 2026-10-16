"""Stage C effect estimation: the estimators recover known answers on synthetic data."""

import math

from pipeline import effect_estimation as E


def test_simplex_weights_recover_an_exact_blend():
    d1 = [1.0, 2.0, 3.0, 2.0, 1.0, 2.0]
    d2 = [2.0, 1.0, 1.0, 3.0, 2.0, 1.0]
    d3 = [5.0, 5.0, 0.0, 1.0, 4.0, 2.0]
    y = [0.7 * a + 0.3 * b for a, b in zip(d1, d2)]
    w = E.simplex_weights(y, [d1, d2, d3], iters=3000)
    assert abs(w[0] - 0.7) < 0.02 and abs(w[1] - 0.3) < 0.02 and w[2] < 0.02
    assert abs(sum(w) - 1) < 1e-9 and min(w) >= 0


def test_did_recovers_a_known_effect_with_parallel_trends():
    years = list(range(2010, 2020))
    ctrl = {f"c{i}": {y: 100.0 * (1.05 ** (y - 2010)) * (1 + 0.1 * i) for y in years} for i in range(5)}
    treated = {"t": {y: 50.0 * (1.05 ** (y - 2010)) * (1.2 if y >= 2017 else 1.0) for y in years}}
    r = E.did(treated, ctrl, years, 2016, [2017, 2018, 2019])
    # log(1+y) is close to log(y) at these levels: pre-trend ATTs ≈ 0, post ≈ log(1.2)
    assert all(abs(r["att_log_by_year"][y]) < 0.01 for y in range(2010, 2016))
    assert all(abs(r["att_log_by_year"][y] - math.log(1.2)) < 0.01 for y in (2017, 2018, 2019))
    actual = sum(treated["t"][y] for y in (2017, 2018, 2019))
    assert abs(r["effect_units"] - actual * (1 - 1 / 1.2)) / actual < 0.02


def test_synth_counterfactual_matches_a_donor_twin():
    pre, post = list(range(2000, 2010)), [2010, 2011]
    twin = {y: 10.0 + (y - 2000) for y in pre + post}
    other = {y: 30.0 - (y - 2000) for y in pre + post}
    treated = {y: 2 * v for y, v in twin.items()} | {2010: 2 * twin[2010] + 8, 2011: 2 * twin[2011] + 8}
    r = E.synth(treated, {"twin": twin, "other": other}, pre, post)
    assert r["weights"].get("twin", 0) > 0.95
    assert abs(r["effect_units"] - 16) < 1.0
