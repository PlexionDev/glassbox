"""Release-row noise metrics on synthetic county ranges. Offline."""

from __future__ import annotations

from pipeline.release_noise import _metric


def test_metric_coverage_and_interval_score():
    rows = [{"e": 0.0, "lo80": -0.1, "hi80": 0.1, "lo50": -0.05, "hi50": 0.05},
            {"e": 0.2, "lo80": -0.1, "hi80": 0.1, "lo50": -0.05, "hi50": 0.05}]
    assert _metric(rows, "coverage_80") == 0.5 and _metric(rows, "coverage_50") == 0.5
    # interval score: width + (2 / alpha) * miss; second row misses the 80% range by 0.1 (alpha 0.2)
    assert abs(_metric(rows, "interval_score_80") - (0.2 + (0.2 + 2 / 0.2 * 0.1)) / 2) < 1e-9


def test_humming_release_rows_pool_eight_states_d188():
    from pipeline import humming
    def rows(states, inside):
        return [{"geoid": f"{s}{i:03d}", "state": s, "e": 0.0 if i < inside else 1.0, "lo80": -0.1, "hi80": 0.1, "lo50": -0.05, "hi50": 0.05}
                for s in states for i in range(10)]
    co = {"counties": 40, "by_state": {}, "share_of_counties_within_model_range": 0.5}
    rel = {"cohorts": {"65_74_to_75_84": co},
           "holdout": {"mechanism": "loso", "cohorts": {"65_74_to_75_84": rows(["04", "12", "27", "39"], 9)}},
           "holdout_fresh": {"states": ["31", "35", "40", "50"], "mechanism": "prod", "cohorts": {"65_74_to_75_84": rows(["31", "35", "40", "50"], 7)}}}
    out = humming.release_rows(rel)
    assert len(out) == 3 and [r["gating"] for r in out] == [True, False, False]
    assert abs(out[0]["coverage_80"] - 0.8) < 1e-9 and abs(out[1]["coverage_80"] - 0.9) < 1e-9 and abs(out[2]["coverage_80"] - 0.7) < 1e-9
