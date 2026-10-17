"""E-099 gate: California SB 9 first-year lot splits with the pooled split rate, each city held out of its own estimate.

What:   For each of the 13 cities in the Terner Center count (January-November 2022 lot-split applications), the
        mechanism's first-year count = single-family detached homes x rate x binding share x min(1, 1/R) x 11/12 x the
        county's absorption p50, where the rate (splits per eligible lot-year at maturity) is drawn from the city's
        LEAVE-ONE-OUT prior: its value band's Gamma prior refitted without the city's own count, matched to a lognormal
        (validation/experiments/e099/pool.json, loo_prior). Draws as the E-093 check: 20,000, seed 93; z ~ N(0, 1)
        shared by every city in a draw (the pooled level), R ~ U(2, 6) and the binding share ~ U(0.25, 0.75) (the
        lever's distributions). The 13 cities' estimated total is compared with the observed 100 applications.
Rule:   (pre-registered in E-099) PASS if the model does not overshoot: observed total >= the estimated total's p10.
        Reported, not gating: estimated p50 / observed.
Usage:  uv run --frozen python -m pipeline.e099_sb9_gate --out validation/experiments/e099/sb9_gate.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
N, SEED = 20000, 93


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pool = json.loads((ROOT / "validation/experiments/e099/pool.json").read_text())
    cities = [p for p in pool["places"] if p["kind"] == "sb9"]
    observed = sum(p["y"] for p in cities)
    rng = random.Random(SEED)
    tot = []
    for _ in range(N):
        z = rng.gauss(0, 1)
        R = rng.uniform(2, 6)
        b = rng.uniform(0.25, 0.75)
        t = 0.0
        for p in cities:
            ln = p["loo_prior"]["lognormal"]
            lam = math.exp(ln["mu_ln_per_1000"] + ln["sigma_ln"] * z) / 1000
            t += p["sf_detached"] * lam * b * min(1.0, 1 / R) * 11 / 12 * p["absorption"]
        tot.append(t)
    tot.sort()
    q = lambda x: tot[min(N - 1, int(x * N))]
    pred = {"p10": round(q(0.1), 1), "p50": round(q(0.5), 1), "p90": round(q(0.9), 1)}
    ok = observed >= pred["p10"]
    out = {"experiment": "E-099", "decision": "D-135", "check": "SB 9 first-year lot splits, 13 cities, leave-one-out pooled rates (gating)",
           "observed_applications": observed, "estimated_total": pred, "ratio_p50_to_observed": round(pred["p50"] / observed, 2),
           "per_city_loo_prior_mean_per_1000": {p["name"]: round(p["loo_prior"]["mean_per_1000"], 4) for p in cities},
           "rule": "PASS if observed total >= estimated p10 (no overshoot)", "verdict": "PASS" if ok else "FAIL"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("observed_applications", "estimated_total", "ratio_p50_to_observed", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
