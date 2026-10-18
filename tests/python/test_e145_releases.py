"""E-145: each age group's own county spread (75-84 untouched by the 65-74 cohort), fresh-state rule mechanical. Offline."""

from __future__ import annotations

from pipeline import release_backtest as R
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("t144", Path(__file__).with_name("test_e144_releases.py"))
_t144 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t144)
_cohorts = _t144._cohorts


def test_own_spread_keeps_75_84_free_of_the_65_74_term():
    f = R.fit_scale_own(_cohorts(0.06, 0.05), ["01", "02", "04"], R.SCALE_BASE)
    assert f["county_sd"]["65_74"] > 0
    assert f["county_sd"]["75_84"] == f["county_sd"]["85_plus"]  # the 75+ cohort's own spread (0 here: never narrows)
    for b in R.BANDS:
        base, d = R.SCALE_BASE[b], f["rates"][b]
        assert abs(d["max"] / d["mode"] - base["max"] / base["mode"]) < 1e-12
    c = f["components"]["65_74_to_75_84"]
    assert abs(c["final_median"] - c["mu"]) < 2e-3
