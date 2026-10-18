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


def test_median_change_se_is_zero_for_identical_rows():
    rows = [{"o": 2005, "g": f"0100{i}", "s": s, "a": 10.0 + i, "m": 9.0 + i, "t": "rural"} for i, s in enumerate(["01", "02", "04", "05"])]
    assert m._median_change_se(rows, rows, lambda r: True, reps=50) == 0.0


def test_coverage_change_se_refuses_mismatched_cells():
    import pytest
    hp = {"cells": {"county|total|origin=2005": {"clusters": {"01": [1] * 11, "02": [1] * 11}}}}
    hc = {"cells": {"county|total|origin=2005": {"clusters": {"01": [1] * 11}}}}
    with pytest.raises(SystemExit):
        m._cov_change_se(hp, hc, "county", 0.8, [2005])
