"""E-102 gate: California SB 9 first-year lot splits with similarity-weighted pooled rates, each city held out.

What:   As the E-099 gate (pipeline/e099_sb9_gate.py), but each city's rate comes from its E-102 prior with the city held
        out: the similarity-weighted, exposure-weighted kernel mean over the other 14 places (validation/split_rate_evidence.json
        settings and features), with alpha refitted without the city (negative binomial, as E-099), lognormal-matched.
        20,000 draws, seed 93; z ~ N(0, 1) shared by every city in a draw; R ~ U(2, 6); binding share ~ U(0.25, 0.75).
Rules:  (pre-registered in E-102) PRIMARY, gating: no overshoot, observed 100 >= the estimated total's p10.
        SECONDARY, reported only: two-sided, p10 <= observed <= p90. Neither counts as a check outside the pooled data:
        the other SB 9 cities inform each city's prior.
Usage:  uv run --frozen python -m pipeline.e102_sb9_gate --out validation/experiments/e102/sb9_gate.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

from pipeline.e099_pool import fit
from pipeline.e102_evidence import kernel_prior, lognormal

ROOT = Path(__file__).resolve().parent.parent
N, SEED = 20000, 93


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ev = json.loads((ROOT / "validation/split_rate_evidence.json").read_text())
    places, scales = ev["places"], ev["settings"]["scales"]
    cities = [p for p in places if p["kind"] == "sb9"]
    loo = {}
    for c in cities:
        others = [q for q in places if q["name"] != c["name"]]
        alpha = fit(others)["alpha"]
        pr = kernel_prior(c, others, scales, alpha)
        loo[c["name"]] = {**pr, "lognormal": lognormal(pr["alpha"], pr["beta"])}
    observed = sum(c["y"] for c in cities)
    rng = random.Random(SEED)
    tot = []
    for _ in range(N):
        z = rng.gauss(0, 1)
        R = rng.uniform(2, 6)
        b = rng.uniform(0.25, 0.75)
        t = 0.0
        for c in cities:
            ln = loo[c["name"]]["lognormal"]
            t += c["sf_detached"] * math.exp(ln["mu_ln_per_1000"] + ln["sigma_ln"] * z) / 1000 * b * min(1.0, 1 / R) * 11 / 12 * c["absorption"]
        tot.append(t)
    tot.sort()
    q = lambda x: tot[min(N - 1, int(x * N))]
    est = {"p10": round(q(0.1), 1), "p50": round(q(0.5), 1), "p90": round(q(0.9), 1)}
    out = {"experiment": "E-102", "decision": "D-139", "check": "SB 9 first-year lot splits, 13 cities, leave-one-out similarity-weighted rates",
           "observed_applications": observed, "estimated_total": est, "ratio_p50_to_observed": round(est["p50"] / observed, 2),
           "per_city_loo_prior_mean_per_1000": {k: round(v["mean_per_1000"], 4) for k, v in loo.items()},
           "primary_rule": "PASS if observed >= p10 (no overshoot; gating)", "primary": "PASS" if observed >= est["p10"] else "FAIL",
           "secondary_rule": "two-sided: p10 <= observed <= p90 (reported only; not outside the pooled data)",
           "secondary": "PASS" if est["p10"] <= observed <= est["p90"] else "FAIL"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("observed_applications", "estimated_total", "ratio_p50_to_observed", "primary", "secondary")}, indent=1))


if __name__ == "__main__":
    main()
