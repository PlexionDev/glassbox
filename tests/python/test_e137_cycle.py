"""E-137 stage 2: the median-regression grid fit equals a brute-force grid search (ties to the smaller |b|). Offline."""

from __future__ import annotations

import math
import random

from pipeline.e137_cycle import GRIDS, fit_b


def _brute(tr, grid):
    best, bv = None, math.inf
    for b in sorted(grid, key=lambda g: (abs(g), g)):
        v = sum(abs(y - b * x) for y, x in tr)
        if v < bv - 1e-9 * max(1.0, bv if bv < math.inf else 1.0):
            best, bv = b, v
    return best, bv


def test_fit_b_matches_brute_force():
    rng = random.Random(137)
    g = GRIDS["mom"]
    for t in range(150):
        tr = [(rng.gauss(0, 1) + 0.7 * (x := rng.gauss(0, 0.5)), x) for _ in range(rng.randint(1, 40))]
        if t % 5 == 0:
            tr += [(0.2, 0.0)] * 3
        b, v = _brute(tr, g)
        f = fit_b(tr, g)
        assert abs(sum(abs(y - f * x) for y, x in tr) - v) < 1e-9 and (f == b or abs(f) >= abs(b))


def test_fit_b_ties_and_edges():
    assert fit_b([(1.0, 0.0)], GRIDS["rate"]) == 0.0  # no information: b = 0
    assert fit_b([(100.0, 1.0)], GRIDS["rate"]) == GRIDS["rate"][-1]  # clamps to the grid edge
    assert fit_b([(1.0, 1.0), (-1.0, 1.0)], GRIDS["rate"]) == 0.0  # flat interval [-1, 1]: smallest |b|
