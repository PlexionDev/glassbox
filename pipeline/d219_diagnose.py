"""D-219 diagnosis (training rows only; reporting): why are baseline state ranges wide on some start years?

What:   On back-test start years 2010-2013 (a conservative training set: origin-safe pools hold 2010-2011 for origin
        2016, 2010-2013 for 2018 and 2010-2014 for 2019; G0 E-157 rolling pools), from the champion's county rows (actual a,
        median m, county type t; masked states dropped, D-157; sealed county-years dropped by the back-test):
        (1) the production dependence setting (assumptions/baseline.yaml range_independence; model/src/baseline.ts
            calibrateDraws): w = 1 makes every county's range position independent of every other county's;
        (2) a decomposition of county log errors into the state x start-year common part and the within-state residual;
        (3) state 80%/50% coverage and median 80% width when county errors are drawn from the training pool by county
            type (centred, the production width rule; IN-SAMPLE pools from these same rows, not production's --loo
            pools) and summed (a) independently (production's w = 1), (b) illustrative: the common part drawn once per
            draw plus residuals (not a dependence-only change: county spreads differ slightly; near in-sample), (c)
            comonotonic (w = 0); and, beside them, production's own state coverage on these start years (--state-rows,
            the champion's --loo widths).
Why:    Paul (2026-10-19): pre-register a state-level width test that changes only cross-county dependence. If production
        already sums independent county positions, dependence can only be raised, not lowered.
Inputs: --rows and --state-rows: the champion back-test outputs (cli/baseline-backtest.ts with the E-155 champion flags:
        origins 2005-2020, --early-permits, --calibrate-from validation/baseline_backtest.json --loo --rows yes
        --row-decimals 6 --row-quantiles --state-quantile-rows <file>); their SHA-256 is recorded.
Output: validation/d219/diagnosis.json (aggregates only; no state is named).
Usage:  uv run --frozen python -m pipeline.d219_diagnose --rows <file> --state-rows <file>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics as st
from collections import defaultdict
from pathlib import Path

import yaml

from pipeline import no_inspection

ROOT = Path(__file__).resolve().parent.parent
TRAIN = [2010, 2011, 2012, 2013]
DRAWS, SEED = 2000, 219


def lg(x: float) -> float:
    return math.log1p(max(0.0, x))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--state-rows", required=True)
    a = ap.parse_args()
    masked = set(no_inspection.masked_fips())
    rows = [r for r in json.loads(Path(a.rows).read_text())["rows"] if r["s"] not in masked and r["o"] in TRAIN]
    w = next(p["value"] for p in yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"] if p["id"] == "range_independence")
    for r in rows:
        r["e"] = lg(r["a"]) - lg(r["m"])
    # Type pools, centred on their median (the production width rule, E-036).
    pools = defaultdict(list)
    for r in rows:
        pools[r["t"]].append(r["e"])
    pools = {t: sorted(x - st.median(v) for x in v) for t, v in pools.items()}
    # Decomposition: state x start-year mean error (common) and the residual.
    so = defaultdict(list)
    for r in rows:
        so[(r["s"], r["o"])].append(r)
    common = {k: st.mean(r["e"] for r in v) for k, v in so.items()}
    wcommon = {k: sum(r["e"] * r["m"] for r in v) / max(1e-9, sum(r["m"] for r in v)) for k, v in so.items()}  # size-weighted
    resid = [r["e"] - common[(r["s"], r["o"])] for r in rows]
    # Common parts as a pool of state shocks (centred), and type pools of residuals for variant (b).
    cpool = sorted(c - st.median(common.values()) for c in common.values())
    rpools = defaultdict(list)
    for r in rows:
        rpools[r["t"]].append(r["e"] - common[(r["s"], r["o"])])
    rpools = {t: sorted(x - st.median(v) for x in v) for t, v in rpools.items()}
    rng = random.Random(SEED)

    def pick(pool: list[float], u: float) -> float:
        return pool[min(len(pool) - 1, int(u * len(pool)))]

    def cover(variant: str) -> dict:
        hit80 = hit50 = 0
        widths = []
        for (s, o), v in so.items():
            act = sum(r["a"] for r in v)
            tots = []
            for _ in range(DRAWS):
                if variant == "comonotonic":
                    u = rng.random()
                    tots.append(sum(r["m"] * math.exp(pick(pools[r["t"]], u)) for r in v))
                elif variant == "independent":
                    tots.append(sum(r["m"] * math.exp(pick(pools[r["t"]], rng.random())) for r in v))
                else:  # shared state shock + independent residuals
                    c = pick(cpool, rng.random())
                    tots.append(sum(r["m"] * math.exp(c + pick(rpools[r["t"]], rng.random())) for r in v))
            tots.sort()
            q = lambda p: tots[int(p * (DRAWS - 1))]  # noqa: E731
            hit80 += q(0.1) <= act <= q(0.9)
            hit50 += q(0.25) <= act <= q(0.75)
            widths.append(lg(q(0.9)) - lg(q(0.1)))
        n = len(so)
        return {"state_coverage_80": round(hit80 / n, 3), "state_coverage_50": round(hit50 / n, 3), "median_log_width_80": round(st.median(widths), 3)}

    srows = [r for r in json.loads(Path(a.state_rows).read_text())["rows"] if r["s"] not in masked and r["o"] in TRAIN]
    prod = {"state_rows": len(srows), "state_coverage_80": round(sum(r["q"]["p10"] <= r["a"] <= r["q"]["p90"] for r in srows) / len(srows), 3),
            "state_coverage_50": round(sum(r["q"]["p25"] <= r["a"] <= r["q"]["p75"] for r in srows) / len(srows), 3),
            "pools": "production --loo widths (rows of later start years: not origin-safe)"}
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()  # noqa: E731
    out = {
        "decision": "D-219", "role": "diagnosis on training rows only (start years 2010-2013; outcomes ended by 2018); nothing fitted or scored",
        "inputs": {"rows_sha256": sha(a.rows), "state_rows_sha256": sha(a.state_rows)}, "county_rows": len(rows), "state_origins": len(so), "masked_states": "dropped (D-157)",
        "production_dependence": {"range_independence": w, "meaning": "calibrateDraws maps each county's five-year draw to its type's centred error at rank u = Phi(sqrt(1-w) Phi^-1(simulated rank) + sqrt(w) g), g independent per county (seeded by its GEOID); w = 1 discards the simulated rank, so county positions are mutually independent and no shared state shock survives calibration in five-year totals (each draw's year profile keeps its simulated shape)"},
        "error_decomposition": {"var_county_error": round(st.pvariance([r["e"] for r in rows]), 4), "var_state_origin_common": round(st.pvariance(list(common.values())), 4),
                                 "var_within_state_residual": round(st.pvariance(resid), 4),
                                 "var_state_origin_common_size_weighted": round(st.pvariance(list(wcommon.values())), 4),
                                 "note": "the unweighted common part carries sampling noise of roughly var_residual / counties per state (roughly 0.009)"},
        "production_state_coverage_same_start_years": prod,
        "state_ranges_from_in_sample_type_pools": {"independent (production's w = 1)": cover("independent"), "illustrative: common part shared + residuals": cover("shared"),
                                         "comonotonic (w = 0)": cover("comonotonic")},
    }
    dest = ROOT / "validation/d219/diagnosis.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
