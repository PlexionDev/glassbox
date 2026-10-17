"""E-103 gate: SB 9 first-year lot splits with each city held out (E-099/E-102 rules), E-103 priors.

What:   For each of the 13 cities: the per-place shrunk rates are recomputed without it (full-pool Gamma refitted on the
        other 14) and its prior is the E-103 similarity-weighted log-scale prior over those 14 (pipeline/e103_evidence.py).
        20,000 draws, seed 93; z ~ N(0, 1) shared by every city; R ~ U(2, 6); binding share ~ U(0.25, 0.75).
Rules:  (pre-registered in E-103) PRIMARY, gating: observed 100 >= the estimated total's p10 (no overshoot).
        SECONDARY, reported: p10 <= observed <= p90. Neither is a check outside the pooled data.
Usage:  uv run --frozen python -m pipeline.e103_sb9_gate --out validation/experiments/e103/sb9_gate.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

from pipeline.e103_evidence import prior, shrunk_rates

ROOT = Path(__file__).resolve().parent.parent
N, SEED = 20000, 93


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--experiment", default="E-103", help="label only (E-104 reuses this gate on its evidence file)")
    ap.add_argument("--decision", default="D-140")
    a = ap.parse_args()
    ev = json.loads((ROOT / "validation/split_rate_evidence.json").read_text())
    places, settings = ev["places"], ev["settings"]
    cities = [p for p in places if p["kind"] == "sb9"]
    loo = {}
    for c in cities:
        others = [q for q in places if q["name"] != c["name"]]
        rates, _ = shrunk_rates(others)
        loo[c["name"]] = prior(c, others, rates, settings)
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
    out = {"experiment": a.experiment, "decision": a.decision, "check": f"SB 9 first-year lot splits, 13 cities, leave-one-out {a.experiment} priors (validation/split_rate_evidence.json)",
           "observed_applications": observed, "estimated_total": est, "ratio_p50_to_observed": round(est["p50"] / observed, 2),
           "per_city_loo_prior_median_per_1000": {k: round(v["median_per_1000"], 4) for k, v in loo.items()},
           "primary_rule": "PASS if observed >= p10 (gating)", "primary": "PASS" if observed >= est["p10"] else "FAIL",
           "secondary_rule": "p10 <= observed <= p90 (reported; not outside the pooled data)", "secondary": "PASS" if est["p10"] <= observed <= est["p90"] else "FAIL"}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("observed_applications", "estimated_total", "ratio_p50_to_observed", "primary", "secondary")}, indent=1))


if __name__ == "__main__":
    main()
