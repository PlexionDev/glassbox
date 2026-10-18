"""E-144 POST-RESULT diagnostic (coordinator, 2026-10-18): state-clustered SE of the paired change in the 75+ -> 85+
interval score (candidate minus production) on the four held-out states, at 80% and 50%; no verdict or file changes.

Recomputes the registered score's county ranges (deterministic: release_backtest.holdout as in e144_releases score),
pairs counties, and takes the cluster-robust SE of the mean change with G = 4 state clusters (CR1, sqrt(G/(G-1)) factor).
With four clusters this SE is very imprecise (about 3 degrees of freedom; a t(3) 95% multiplier is 3.18, not 1.96).
Output: validation/experiments/e144/is_noise_post_result.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from pipeline import e128_releases as E
from pipeline import release_backtest as R

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    cohorts = R.load_cohorts(R.ALL_STATES)
    before = R.holdout(cohorts, False, E.V1, {b: 0.0 for b in E.BANDS})["cohorts"]["75_plus_to_85_plus"]
    cand = R.holdout(cohorts, True, E.V1, {}, "scale1")["cohorts"]["75_plus_to_85_plus"]
    b = {r["geoid"]: r for r in before}
    out = {"label": "POST-RESULT diagnostic (after E-144 was scored and closed); not part of the registered rule",
           "cohort": "75_plus_to_85_plus", "states": [E.ABBR[s] for s in E.VALIDATION_STATES], "levels": {}}
    for lv, a in E.LEVELS.items():
        d, g = [], []
        for r in cand:
            x = b[r["geoid"]]
            d.append(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) - E.interval_score(x[f"lo{lv}"], x[f"hi{lv}"], x["e"], 1 - a))
            g.append(r["state"])
        m, se = _clustered(d, g)
        base = sum(E.interval_score(x[f"lo{lv}"], x[f"hi{lv}"], x["e"], 1 - a) for x in before) / len(before)
        out["levels"][lv] = {"production_mean": round(base, 4), "mean_change": round(m, 4), "relative_change": round(m / base, 4),
                             "se_state_clustered_G4": round(se, 4), "ratio_change_to_se": round(m / se, 2),
                             "registered_tolerance_3pct_absolute": round(0.03 * base, 4), "counties": len(d)}
    out["reliability"] = "four clusters: the SE itself is very uncertain (about 3 degrees of freedom); read the ratio as rough"
    (ROOT / "validation/experiments/e144/is_noise_post_result.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def _clustered(d: list[float], g: list[str]) -> tuple[float, float]:
    n, m = len(d), sum(d) / len(d)
    s: dict[str, float] = {}
    for x, k in zip(d, g):
        s[k] = s.get(k, 0.0) + x - m
    G = len(s)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in s.values())) / n


if __name__ == "__main__":
    main()
