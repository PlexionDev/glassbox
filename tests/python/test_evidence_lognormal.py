"""D-224 (E-166): the lognormal assumption distribution in the evidence base."""

import math
import random

from pipeline import brief_runs, evidence as E


def test_lognormal_draw_and_range():
    d = {"type": "lognormal", "median": 0.57, "sdlog": 0.55}
    rng = random.Random(1)
    xs = sorted(E._draw(rng, d, 0.57) for _ in range(40001))
    assert abs(xs[20000] - 0.57) < 0.01
    r = E.dist_range({"distribution": d, "value": 0.57})
    assert r["central"] == 0.57 and abs(r["max"] - 0.57 * math.exp(1.959964 * 0.55)) < 1e-3
    assert abs(brief_runs.quantile(d, 0.5) - 0.57) < 1e-12
