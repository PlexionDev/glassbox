"""E-104 dominance and spread diagnostics: each PA and NH county's prior weight by place, before (E-103) and after (E-104).

What:   County features as the lever computes them (cli/run.ts): log(ACS median value / 332,700), log(density of the tract
        holding the median home), and (E-104) the county's log FHFA land price from validation/split_rate_evidence.json.
        Shares = Cauchy kernel weight / sum (similarity weights only). Before: E-103 settings and places
        (validation/experiments/e103/evidence.json); after: E-104 (validation/split_rate_evidence.json).
        Effective number of contributing places per county = 1 / sum(share^2).
Rules:  (pre-registered in E-104) GATING: no single place supplies more than 50% of any PA or NH county's prior weight.
        DIAGNOSTIC (reported): does land price make counties borrow less evenly (effective number before vs after)?
Usage:  uv run --frozen python -m pipeline.e104_shares --out validation/experiments/e104/shares.json
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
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
    e103 = json.loads((ROOT / "validation/experiments/e103/evidence.json").read_text())
    e104 = json.loads((ROOT / "validation/split_rate_evidence.json").read_text())
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").filter(pl.col("state_fips").is_in(["42", "33"])).filter(pl.col("geoid").str.len_chars() == 5)
    tr = pl.read_parquet(ROOT / "data/processed/tract_housing.parquet").filter(pl.col("state_fips").is_in(["42", "33"])).to_dicts()
    byc: dict[str, list] = {}
    for t in tr:
        byc.setdefault(t["geoid"], []).append(t)
    rates3 = {p["name"]: p["shrunk_rate_per_lot_year"] for p in e103["places"]}
    rates4 = {p["name"]: p["shrunk_rate_per_lot_year"] for p in e104["places"]}
    rows = []
    for r in acs.to_dicts():
        g = r["geoid"]
        x = {"log_value_ratio": math.log(r["median_value_usd"] / US_MEDIAN), "log_density": math.log(median_home_density(byc[g])), "log_land_price": e104["county_log_land_price"][g]["log_land_price"]}
        b = prior(x, e103["places"], rates3, e103["settings"])
        af = prior(x, e104["places"], rates4, e104["settings"])
        sb, sa = b["weight_shares"], af["weight_shares"]
        tb, ta = max(sb, key=sb.get), max(sa, key=sa.get)
        rows.append({"geoid": g, "state": g[:2], "land_filled": e104["county_log_land_price"][g]["filled"],
                     "before_median_per_1000": round(b["median_per_1000"], 4), "after_median_per_1000": round(af["median_per_1000"], 4),
                     "before_mean_per_1000": round(b["mean_per_1000"], 4), "after_mean_per_1000": round(af["mean_per_1000"], 4),
                     "before_max_place": tb, "before_max_share": round(sb[tb], 4), "after_max_place": ta, "after_max_share": round(sa[ta], 4),
                     "before_houston_beyond_share": round(sb[HB], 4), "after_houston_beyond_share": round(sa[HB], 4),
                     "before_effective_places": round(1 / sum(v * v for v in sb.values()), 2), "after_effective_places": round(1 / sum(v * v for v in sa.values()), 2)})
    def summ(stt: str, k: str) -> list:
        v = sorted(r[k] for r in rows if r["state"] == stt)
        return [v[0], round(st.median(v), 4), v[-1]]
    keys = ("before_max_share", "after_max_share", "before_houston_beyond_share", "after_houston_beyond_share", "before_effective_places", "after_effective_places", "before_median_per_1000", "after_median_per_1000")
    worst = max(rows, key=lambda r: r["after_max_share"])
    out = {"experiment": "E-104", "decision": "D-141", "limit": LIMIT,
           "rule": "PASS if no single place supplies more than 50% of any PA or NH county's prior weight (E-104)",
           "summary_min_median_max": {s: {k: summ(s, k) for k in keys} for s in ("42", "33")},
           "diagnostic": "effective number of contributing places, 1 / sum(share^2): lower after = less even borrowing",
           "worst_after": worst, "verdict": "PASS" if worst["after_max_share"] <= LIMIT else "FAIL", "counties": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("summary_min_median_max", "worst_after", "verdict")}, indent=1))


if __name__ == "__main__":
    main()
