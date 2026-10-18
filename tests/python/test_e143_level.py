"""E-143: the level fit equals a direct grid search; missing signal gives no level. Offline."""

from __future__ import annotations

import math
import random
import statistics as st

from pipeline import e143_level as m
from pipeline import e141_mom_drift as M


def test_fit_matches_direct_search(monkeypatch):
    rng = random.Random(143)
    rows, xs = [], {}
    for o in range(1990, 2001):
        for s in ("01", "02", "04", "05"):
            xs[(o, s)] = x = rng.gauss(0, 0.3)
            rows.append({"o": o, "s": s, "L": 1000.0, "A": 5000.0 * math.exp(0.1 + 0.6 * x + rng.gauss(0, 0.2))})
    monkeypatch.setattr(M, "x_of", lambda o, s: xs.get((o, s)))
    got = m.fit(rows, 1998, "05")
    tr = [(M.target(r), xs[(r["o"], r["s"])]) for r in rows if r["o"] <= 1998 and r["s"] != "05"]
    xbar = sum(x for _, x in tr) / len(tr)
    best = None
    for b in sorted(m.GRID, key=lambda g: (abs(g), g)):
        e = [y - b * (x - xbar) for y, x in tr]
        a = st.median(e)
        v = sum(abs(z - a) for z in e)
        if best is None or v < best[0] - 1e-9 * max(1.0, best[0]):
            best = (v, b, a)
    assert got["gamma"] == best[1] and abs(got["a"] - best[2]) < 1e-6
    assert 0.3 < got["gamma"] < 0.9


def test_level_zero_without_signal():
    assert m.level({"gamma": 0.5, "xbar": 0.1}, None) == 0.0
    assert m.level({"gamma": 0.5, "xbar": 0.1}, 0.3) == 0.1
