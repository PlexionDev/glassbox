"""E-103 dominance check: each PA and NH county's prior weight share by evidence place, before (E-102) and after (E-103).

What:   County features as the lever computes them (cli/run.ts): log(ACS median value / U.S. median 332,700) and
        log(density of the tract holding the county's median home, tract_housing). Before (E-102): a place's effective
        share of the prior mean = k_i E_i / sum k E (Gaussian kernel, h = 1, exposure-weighted; validation/experiments/e102/
        evidence.json). After (E-103): k_i / sum k (Cauchy, h = 0.5, similarity only; validation/split_rate_evidence.json).
Rule:   (pre-registered in E-103, gating) PASS if no single place supplies more than 50% of any PA or NH county's prior
        weight after E-103.
Usage:  uv run --frozen python -m pipeline.e103_shares --out validation/experiments/e103/shares.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

from pipeline.e102_evidence import median_home_density
from pipeline.e103_evidence import prior

ROOT = Path(__file__).resolve().parent.parent
US_MEDIAN = 332700
LIMIT = 0.5
HB = "Houston beyond the Inner Loop (T5)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    e102 = json.loads((ROOT / "validation/experiments/e102/evidence.json").read_text())
    e103 = json.loads((ROOT / "validation/split_rate_evidence.json").read_text())
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").filter(pl.col("state_fips").is_in(["42", "33"])).filter(pl.col("geoid").str.len_chars() == 5)
    tr = pl.read_parquet(ROOT / "data/processed/tract_housing.parquet").filter(pl.col("state_fips").is_in(["42", "33"])).to_dicts()
    byc: dict[str, list] = {}
    for t in tr:
        byc.setdefault(t["geoid"], []).append(t)
    rates = {p["name"]: p["shrunk_rate_per_lot_year"] for p in e103["places"]}
    rows = []
    for r in acs.to_dicts():
        g = r["geoid"]
        x = {"log_value_ratio": math.log(r["median_value_usd"] / US_MEDIAN), "log_density": math.log(median_home_density(byc[g]))}
        s2 = e102["settings"]
        kE = {}
        for p in e102["places"]:
            d2 = sum(w * ((x[k] - p[k]) / s2["scales"][k]) ** 2 for k, w in s2["weights"].items())
            kE[p["name"]] = math.exp(-d2 / (2 * s2["bandwidth"] ** 2)) * p["E"]
        tot = sum(kE.values())
        before = {n: v / tot for n, v in kE.items()}
        after = prior(x, e103["places"], rates, e103["settings"])["weight_shares"]
        top_b, top_a = max(before, key=before.get), max(after, key=after.get)
        rows.append({"geoid": g, "state": g[:2], "before_max_place": top_b, "before_max_share": round(before[top_b], 4), "before_houston_beyond_share": round(before[HB], 4),
                     "after_max_place": top_a, "after_max_share": round(after[top_a], 4), "after_houston_beyond_share": round(after[HB], 4)})
    worst = max(rows, key=lambda r: r["after_max_share"])
    summ = lambda st, k: (min(r[k] for r in rows if r["state"] == st), sorted(r[k] for r in rows if r["state"] == st)[len([r for r in rows if r["state"] == st]) // 2], max(r[k] for r in rows if r["state"] == st))
    out = {"experiment": "E-103", "decision": "D-140", "limit": LIMIT,
           "rule": "PASS if no single place supplies more than 50% of any PA or NH county's prior weight (E-103)",
           "summary": {st: {k: summ(st, k) for k in ("before_max_share", "before_houston_beyond_share", "after_max_share", "after_houston_beyond_share")} for st in ("42", "33")},
           "worst_after": worst, "verdict": "PASS" if worst["after_max_share"] <= LIMIT else "FAIL", "counties": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("summary", "worst_after", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
