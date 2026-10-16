"""E-051 β test: hide-one-state transfer levels and paired, county-clustered comparisons."""

import math

from pipeline import adu_beta_test as T


def _d(scale_or: float = 1.0) -> dict:
    places = [{"state": "OR", "place": "a", "county": "41001", "year": 2021, "observed": 10, "estimated": 10 * scale_or, "value": 3e5},
              {"state": "NH", "place": "b", "county": "33001", "year": 2020, "observed": 4, "estimated": 2, "value": 4e5},
              {"state": "WA", "place": "c", "county": "53033", "year": 2022, "observed": 900, "estimated": 300, "value": 8e5}]
    return {"places": places, "california_hide_one_county": [{"geoid": "06001", "observed": 100, "estimated": 80, "value": 9e5}]}


def test_transfer_level_excludes_the_held_out_state():
    s = T.score(_d(), "pooled")
    # Oregon's transfer level comes from NH and WA only: (4 + 900) / (2 + 300).
    t = 904 / 302
    assert math.isclose(s["out"][("OR", "a", "41001", 3e5)]["err"], abs(math.log(11 / (t * 10 + 1))))
    e = T.score(_d(), "state_mean")
    t2 = math.exp((math.log(2) + math.log(3)) / 2)  # NH ratio 2, WA ratio 3, each counted once
    assert math.isclose(e["out"][("OR", "a", "41001", 3e5)]["err"], abs(math.log(11 / (t2 * 10 + 1))))


def test_paired_difference_sign_and_clusters():
    a, b = T.score(_d()), T.score(_d(scale_or=0.5))
    p = T.paired(a["out"], b["out"])
    assert p["units"] == 3 and p["clusters"] == 3
    assert p["mean_change_in_abs_log_error"] != 0
    assert T.paired(a["out"], a["out"])["mean_change_in_abs_log_error"] == 0
