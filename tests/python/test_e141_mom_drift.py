"""E-141: the vectorised grid fit equals a direct evaluation; drift factor F. Offline (synthetic rows)."""

from __future__ import annotations

import math
import random
import statistics as st

from pipeline import e141_mom_drift as m


def test_F_is_log_mean_of_drift_path():
    for g in (-0.3, -1e-4, 0.0, 0.05, 0.4):
        assert abs(m.F(g) - math.log(sum(math.exp(g * h) for h in range(1, 6)) / 5)) < 1e-12


def test_fit_matches_direct_grid_search(monkeypatch):
    rng = random.Random(141)
    rows, xs = [], {}
    for o in range(1990, 2001):
        for s in ("01", "02", "04", "05"):
            x = rng.gauss(0, 0.3)
            xs[(o, s)] = x
            L = 1000.0
            A = 5 * L * math.exp(0.1 + 0.6 * x + rng.gauss(0, 0.2))
            rows.append({"o": o, "s": s, "L": L, "A": A})
    monkeypatch.setattr(m, "x_of", lambda o, s: xs.get((o, s)))
    got = m.fit(rows, 1998, "05")
    tr = [(m.target(r), xs[(r["o"], r["s"])]) for r in rows if r["o"] <= 1998 and r["s"] != "05"]
    xbar = sum(x for _, x in tr) / len(tr)
    best = None
    for b in sorted(m.GRID, key=lambda g: (abs(g), g)):
        e = [y - m.F(b * (x - xbar)) for y, x in tr]
        a = st.median(e)
        v = sum(abs(z - a) for z in e)
        if best is None or v < best[0] - 1e-9 * max(1.0, best[0]):
            best = (v, b, a)
    assert got["beta"] == best[1] and abs(got["a"] - best[2]) < 1e-6 and got["n"] == len(tr)
    assert 0.1 < got["beta"] < 0.4  # a slope near 0.6 on the five-year total is about 0.2 a year


def test_F_series_form_near_zero():
    for g in (1e-9, -3e-7, 5e-7):
        assert abs(m.F(g) - (3 * g + g * g)) < 1e-12


def test_no_training_rows_gives_zero_beta(monkeypatch):
    monkeypatch.setattr(m, "x_of", lambda o, s: None)
    assert m.fit([{"o": 1990, "s": "01", "L": 1.0, "A": 5.0}], 1995, None) == {"beta": 0.0, "a": 0.0, "xbar": 0.0, "n": 0}
