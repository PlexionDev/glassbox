"""E-119 (D-153): eligible-lot state pooling — variance components, shrinkage, mixture quantiles, adoption switch."""

import json
import math

from pipeline import eligible_lots as EL


def _errs(by_state):
    return [{"state": s, "error": x} for s, xs in by_state.items() for x in xs]


def test_one_way_recovers_between_and_within():
    # two states, equal size: state means -0.1 and +0.1, within deviations +/-0.05
    c = EL.one_way(_errs({"A": [-0.15, -0.05, -0.15, -0.05], "B": [0.05, 0.15, 0.05, 0.15]}))
    assert abs(c["sigma2"] - 4 * 0.05**2 * 2 / 6) < 1e-12
    # MSB = 4 * 2 * 0.1^2 = 0.08; n0 = 4; tau2 = (0.08 - sigma2) / 4
    assert abs(c["tau2"] - (0.08 - c["sigma2"]) / 4) < 1e-12
    assert EL.one_way(_errs({"A": [-0.1, 0.1], "B": [-0.1, 0.1]}))["tau2"] == 0.0  # floored


def test_pooled_quantile_limits():
    pool = [-0.2, -0.1, 0.0, 0.1, 0.2]
    assert abs(EL.pooled_quantile(0.0, 0.0, pool, 0.9) - 0.16) < 1e-12  # linear interpolation, as humming._q
    assert abs(EL.pooled_quantile(0.05, 0.0, pool, 0.5) - 0.05) < 1e-12
    assert abs(EL.pooled_quantile(0.0, 0.04, [0.0], 0.9) - 1.2815516 * 0.2) < 1e-6  # pure normal
    q = [EL.pooled_quantile(0.0, 0.01, pool, p) for p in (0.1, 0.25, 0.75, 0.9)]
    assert q == sorted(q) and abs(q[0] + q[3]) < 1e-9  # symmetric pool -> symmetric quantiles


def test_committed_pooling_block_follows_its_formula():
    v = json.loads(EL.OUT.read_text())["lot_count"]["state_pooling"]
    P, s2 = v["between_state_variance"], v["within_state_variance"]
    assert P > 0 and s2 > 0
    for s, d in v["states"].items():
        B = d["n"] * P / (d["n"] * P + s2)
        assert abs(d["weight"] - B) < 2e-4, s
        assert abs(d["shift"] - B * d["mean_error"]) < 2e-5, s
        assert abs(d["variance"] - P * (1 - B)) < 2e-6, s
    # the within errors are centred on each state's own mean (weighted back by the n/(n-1) factor)
    assert abs(sum(w["error"] for w in v["within_errors"])) < 1e-3 * len(v["within_errors"])


def test_production_ranges_follow_the_adoption_switch():
    lots = json.loads(EL.OUT.read_text())["lot_count"]
    assert ("production_ranges" in lots) == EL.pooling_adopted()
