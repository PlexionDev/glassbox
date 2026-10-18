"""True-null noise for the older-owner release calibration rows (coordinator, 2026-10-18).

What:   null      production against production: no rescaling or other perturbation is injected, so the paired change
                  is zero by construction and the only variation is sampling. The noise of each release-row metric
                  (80% and 50% coverage, 80% and 50% mean interval score; rows 65-74 -> 75-84 and 75+ -> 85+) is the
                  state-block bootstrap SD of production's own metric (2,000 resamples of states with replacement,
                  seed 2026) over the eight held-out states scored with production's ranges: Vermont, Nebraska,
                  Oklahoma and New Mexico (E-145's fresh states; production fitted on the six cohort states, none of
                  them) and Florida, Ohio, Minnesota and Arizona (leave-one-state-out, as the humming row scores them).
                  Replaces validation/noise_tolerances.json "release_rows" (E-145's injected-rescaling placebo).
                  Also a POST-RESULT re-check of E-145's no-worse items against the new values (verdict unchanged).
Inputs: data/processed decennial tables (six cohort states) and outputs/e145/decennial_tenure_by_age_fresh.parquet
        (`uv run python -m pipeline.e145_releases fetch`); production's ranges from assumptions/demographics.yaml.
Output: validation/noise_tolerances.json (release_rows), validation/experiments/e145/noise_recheck_post_result.json. No masked state is in these cohorts.
Usage:  uv run python -m pipeline.release_noise null
"""

from __future__ import annotations

import argparse
import json
import random
import statistics as st
import subprocess
from pathlib import Path

from pipeline import e128_releases as E
from pipeline import e145_releases as F
from pipeline import release_backtest as R

ROOT = Path(__file__).resolve().parent.parent
TOLF = ROOT / "validation/noise_tolerances.json"
OUT = ROOT / "validation/experiments/e145"
SEED, REPS = 2026, 2000
WINDOW = {"80": (0.70, 0.90), "50": (0.40, 0.60)}


def _production_rows() -> dict[str, list[dict]]:
    """County ranges for the eight held-out states under production (fresh: production's ranges; FL/OH/MN/AZ: leave-one-state-out)."""
    fresh = sorted(F.fresh_states())
    cohorts = R.load_cohorts(R.ALL_STATES + fresh, extra=[F.FRESH_TABLE])
    dists, sd = R.production_ranges()
    if not any(v > 0 for v in sd.values()) or R.PRODUCTION_SHAPE is None:
        raise SystemExit("production has no pooled release mechanism: this measures E-145's production")
    rows = F._rows_scored(cohorts, fresh, dists, sd)
    ho = R.holdout(cohorts, True, dists, sd)["cohorts"]
    return {c: rows[c] + ho[c] for c in R.POOLED_COHORTS}


def _metric(rows: list[dict], m: str) -> float:
    lv = m[-2:]
    if m.startswith("coverage"):
        return st.fmean(float(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"]) for r in rows)
    a = E.LEVELS[lv]
    return st.fmean(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) for r in rows)


def cmd_null() -> None:
    rows = _production_rows()
    metrics = ["coverage_80", "coverage_50", "interval_score_80", "interval_score_50"]
    tol, cnt = {}, {}
    for c, rs in rows.items():
        by: dict[str, list[dict]] = {}
        for r in rs:
            by.setdefault(r["state"], []).append(r)
        states = sorted(by)
        rng = random.Random(SEED)
        boots = {m: [] for m in metrics}
        for _ in range(REPS):
            sample = [r for s in (rng.choice(states) for _ in states) for r in by[s]]
            for m in metrics:
                boots[m].append(_metric(sample, m))
        tol[c] = {m: round(st.pstdev(v), 4) for m, v in boots.items()}
        tol[c]["counties"], cnt[c] = len(rs), len(states)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    doc = json.loads(TOLF.read_text())
    doc["release_rows"] = {
        "placebo": "TRUE NULL: production against production, nothing injected (the paired change is zero by construction); the only variation is "
                   "sampling, measured as the state-block bootstrap SD of production's own metric",
        "states": sorted(F.fresh_states().values()) + ["AZ", "FL", "MN", "OH"], "clusters": cnt,
        "scoring": "fresh states VT, NE, OK, NM with production's ranges (fit on PA, NH, FL, OH, MN, AZ); FL, OH, MN, AZ leave-one-state-out (as the humming row)",
        "seed": SEED, "bootstrap_resamples": REPS, "commit": f"run from the uncommitted tree on {commit}; code in the commit that adds pipeline/release_noise.py (deterministic)",
        "script": "pipeline/release_noise.py null",
        "what_it_is": "between-state sampling SD of the LEVEL metric (a materiality scale), not the SE of a paired change: a paired change on the same counties cancels most between-state variation, so these are looser than a paired SE (e.g. 75+ 80% coverage: 0.029 here vs 0.0071, E-145's own paired SE on the fresh states); the general rule's 'one state-clustered SE of the paired change' cannot be measured for a true null here (the paired change is zero)",
        "caveats": ["measured on eight states pooled (the D-188 humming basis); a gate scored on four states would see about sqrt(2) more sampling noise",
                    "the eight states mix two fits (production's six-state fit for VT, NE, OK, NM; leave-one-state-out refits for FL, OH, MN, AZ), so fit-to-fit differences count as noise",
                    "plain SD of the bootstrap (no small-cluster factor; sqrt(8/7) would add about 7%)"],
        "replaces": "E-145's placebo (E-144's scale with random signs per state), which was not a true null (D-187 review)",
        "weak": "eight state clusters", "tolerances": tol}
    TOLF.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(tol, indent=1))
    # post-result re-check of E-145's registered no-worse items (verdict unchanged)
    sc = json.loads((OUT / "score.json").read_text())["primary"]["cohorts"]
    t = tol
    items = {
        "NW1_75plus_80": (abs(sc["75_plus_to_85_plus"]["candidate"]["coverage_80"] - 0.8) - abs(sc["75_plus_to_85_plus"]["before"]["coverage_80"] - 0.8), t["75_plus_to_85_plus"]["coverage_80"]),
        **{f"NW2_{c}_50": (abs(sc[c]["candidate"]["coverage_50"] - 0.5) - abs(sc[c]["before"]["coverage_50"] - 0.5), t[c]["coverage_50"]) for c in R.POOLED_COHORTS},
        **{f"NW3_{c}_is{lv}": (sc[c]["unrounded_interval_score"]["candidate"][lv] - sc[c]["unrounded_interval_score"]["before"][lv], t[c][f"interval_score_{lv}"])
           for c in R.POOLED_COHORTS for lv in E.LEVELS},
    }
    rec = {"label": "POST-RESULT diagnostic (E-145 was scored and adopted under its registered tolerances; verdict unchanged)",
           "basis": "E-145 primary (fresh states) changes, candidate minus production; worse-by amounts (negative = better)",
           "items": {k: {"worse_by": round(v, 4), "true_null_tolerance": tl, "holds": v <= tl} for k, (v, tl) in items.items()}}
    rec["all_hold"] = all(x["holds"] for x in rec["items"].values())
    fl = json.loads((OUT / "score.json").read_text())["fourth_look_FL_OH_MN_AZ_not_gating"]["cohorts"]["75_plus_to_85_plus"]["unrounded_interval_score"]
    rec["fourth_look_75plus_interval_score_not_gating"] = {lv: {"worse_by": round(fl["candidate"][lv] - fl["before"][lv], 4), "true_null_tolerance": t["75_plus_to_85_plus"][f"interval_score_{lv}"],
                                                               "within": fl["candidate"][lv] - fl["before"][lv] <= t["75_plus_to_85_plus"][f"interval_score_{lv}"]} for lv in E.LEVELS}
    (OUT / "noise_recheck_post_result.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["null"])
    cmd_null()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
