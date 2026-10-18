"""E-142: the national signal is the same for every state; the coverage-change SE matches a direct clustered SE. Offline."""

from __future__ import annotations

import math

from pipeline import e142_not_started as m


def test_signal_is_national(monkeypatch):
    monkeypatch.setattr(m, "SIG", {"2005": {"x": -0.4}})
    assert m.x_of(2005, "01") == m.x_of(2005, "42") == -0.4
    assert m.x_of(2004, "01") is None


def test_coverage_change_se_matches_direct():
    # two origins, three states; per state [n, hits at 10..90] (only the 80% slot, index 8, matters here)
    def cell(counts):
        return {"clusters": {s: [n] + [0] * 7 + [h] + [0] for s, (n, h) in counts.items()}}
    hp = {"cells": {"county|total|origin=2005": cell({"01": (10, 8), "02": (20, 15), "04": (5, 4)}),
                    "county|total|origin=2006": cell({"01": (10, 7), "02": (20, 16), "04": (5, 5)})}}
    hc = {"cells": {"county|total|origin=2005": cell({"01": (10, 9), "02": (20, 14), "04": (5, 4)}),
                    "county|total|origin=2006": cell({"01": (10, 7), "02": (20, 17), "04": (5, 3)})}}
    got = m._cov_change_se(hp, hc, "county", 0.8, [2005, 2006])
    S = {"01": 1, "02": 0, "04": -2}
    n = {"01": 20, "02": 40, "04": 10}
    N, D = 70, -1 / 70
    want = math.sqrt(3 / 2 * sum((S[s] - n[s] * D) ** 2 for s in S)) / N
    assert abs(got - want) < 1e-12
