"""D-384: the two-piece uniform distribution (F4 inputs: the frozen central is the median of the draws) is read the
same way by every Python consumer of assumption distributions, so listing or pinning an F4 input never breaks."""

import random

from levers.validate import _dist_errors
from pipeline.brief_runs import quantile
from pipeline.evidence import _draw, dist_range
from pipeline.input_medians import dist_centre, draw_median

D = {"type": "two_piece_uniform", "min": 0.02, "median": 0.08, "max": 0.30}


def test_median_and_centre_are_the_frozen_central():
    assert draw_median(D, 0.08) == 0.08
    assert dist_centre(D, 0.08) == 0.08
    assert dist_range({"distribution": D, "value": 0.08}) == {"min": 0.02, "central": 0.08, "max": 0.30, "median": 0.08}


def test_quantile_matches_the_ts_sampler():
    assert quantile(D, 0.0) == 0.02
    assert quantile(D, 0.5) == 0.08
    assert abs(quantile(D, 0.25) - 0.05) < 1e-15
    assert abs(quantile(D, 0.75) - 0.19) < 1e-15
    assert quantile({"type": "two_piece_uniform", "min": 0.0, "median": 0.0, "max": 0.15}, 0.3) == 0.0


def test_evidence_draws_hold_bounds_and_median():
    rng = random.Random(7)
    xs = sorted(_draw(rng, D, 0.08) for _ in range(20001))
    assert xs[0] >= 0.02 and xs[-1] <= 0.30
    assert abs(xs[10000] - 0.08) < 0.003


def test_levers_validator_accepts_and_checks_order():
    assert _dist_errors(D, 0.08, "x") == []
    assert _dist_errors({**D, "median": 0.4}, 0.08, "x")
    assert _dist_errors({"type": "two_piece_uniform", "min": 0.0, "max": 0.3}, 0.1, "x")
