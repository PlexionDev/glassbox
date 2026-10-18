"""E-144 scale1 fit: shapes kept (speed multipliers unchanged), median set to the pooled mean, county term never narrows.
Synthetic cohorts; offline."""

from __future__ import annotations

import math
import random

from pipeline import release_backtest as R


def _cohorts(offset: float, spread: float, seed: int = 1) -> dict:
    rng = random.Random(seed)
    out = {"65_74_to_75_84": [], "75_plus_to_85_plus": []}
    for st_ in ("01", "02", "04"):
        for i in range(30):
            g = f"{st_}{i:03d}"
            e = offset + rng.gauss(0, spread)
            ret = R.retention("65_74_to_75_84", R.REFERENCE, None) * math.exp(e)
            out["65_74_to_75_84"].append({"geoid": g, "state": st_, "o10": 10000, "o20": round(10000 * ret), "t10": 12000, "t20": 9000, "w": None})
            w = 0.6
            ret2 = R.retention("75_plus_to_85_plus", R.REFERENCE, w) * math.exp(rng.gauss(0, 0.02))
            out["75_plus_to_85_plus"].append({"geoid": g, "state": st_, "o10": 10000, "o20": round(10000 * ret2), "t10": 12000, "t20": 4000, "w": w})
    return out


def test_scale1_keeps_shape_and_recentres():
    f = R.fit_scale(_cohorts(0.06, 0.05), ["01", "02", "04"], R.SCALE_BASE)
    for b in R.BANDS:
        base, d = R.SCALE_BASE[b], f["rates"][b]
        assert abs(d["min"] / d["mode"] - base["min"] / base["mode"]) < 1e-12
        assert abs(d["max"] / d["mode"] - base["max"] / base["mode"]) < 1e-12
    c = f["components"]["65_74_to_75_84"]
    assert c["k"] < 1 and abs(c["median_after"] - c["mu"]) < 1e-3  # owners stay more: rates scaled down
    assert f["county_sd"]["65_74"] > 0 and f["county_sd"]["65_74"] == f["county_sd"]["75_84"]


def test_scale1_never_narrows():
    f = R.fit_scale(_cohorts(0.0, 0.001), ["01", "02", "04"], R.SCALE_BASE)
    assert f["county_sd"]["85_plus"] == 0.0 and f["county_sd"]["65_74"] == 0.0
