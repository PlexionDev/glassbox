"""E-099 step 1: stage-by-stage attribution of the T5 error on the E-095 basis (Paul's instruction of 2026-10-17).

What:   The T5 run with E-095's split rate (homes on split lots per 1,000 eligible lots a year, mean 3.11) gives a gross
        count of homes on split lots beyond Houston's Inner Loop, 2014-2020 permits. The paper (Wegmann, Baqai and
        Conrad 2023) gives 182 completions 2007-2020 beyond the Inner Loop. This script splits the ratio into stages,
        each as model / paper-basis:
          window and completion lag  paper 2007-2020 completions -> like-for-like 2014-2020 permits (e093 diagnosis);
          eligible lots              model eligible lots (Harris draws x city share x eligible share) vs the paper's
                                     basis (282,770 unprotected parcels x beyond-Loop share x not deed-restricted);
          split share                splits per eligible lot per year: model (rate / homes per split, ramped and
                                     absorbed over 2015-2020) vs observed (like-for-like count / homes per split /
                                     paper-basis lots / 6 years);
          homes per split            model 3.85 (rounded draws 3-4) vs the paper's citywide mean 3.85;
          ramp, absorption           the model's own (the observed rate already includes whatever ramp occurred);
          demolitions, substitution  not in the scored gross quantity.
        The model side is the E-071 closed form, reproduced by Monte Carlo from the committed overlay
        (validation/experiments/e095/houston_refit/overlay.yaml) and the run's eligible-lot and absorption quantiles.
Usage:  uv run --frozen python -m pipeline.e099_attribution --run outputs/w9f/t5_before/run_48.json --out validation/experiments/e099/attribution.json
"""

from __future__ import annotations

import argparse
import json
import random
import statistics as st
from pathlib import Path

from pipeline.e093_diagnosis import EXHIBIT2, PAPER, quantile_draw, ramp_sum

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run = json.loads(Path(a.run).read_text())
    county = next(c for c in run["eligible_lots"]["counties"] if c["geoid"] == "48201")
    absorb = next(c for c in run["demand_absorption"]["counties"] if c["geoid"] == "48201")["absorption"]
    city_share = run["place"]["share_of_county_sf_detached"]
    gross = run["place"]["structure_1"]["min_lot_size_gross_homes_all"]
    diag = json.loads((ROOT / "validation/experiments/e093/diagnosis.json").read_text())
    lfl = diag["counting_differences"]["like_for_like_paper_count_2014_2020_permits"]
    active = 6  # 2015-2020 (2014 delayed)

    rng = random.Random(99)
    N = 20000
    rows = []
    for _ in range(N):
        lots = quantile_draw(rng, county["eligible_lots"]) * city_share
        share = rng.uniform(0.18, 0.55)  # ls_place_eligible_share
        rate = rng.triangular(1.75, 3.85, 3.73)  # E-095 ls_reference_rate_per_1000
        u = min(4, max(2, int(rng.triangular(3, 4.49, 3.85) + 0.5)))  # ls_homes_per_split_lot, rounded
        R = rng.uniform(2, 6)
        ab = quantile_draw(rng, absorb)
        rs = ramp_sum(R, active)
        rows.append((lots * share, rate, u, rs, ab, lots * share * rate / 1000 * rs * ab))
    g = sorted(r[5] for r in rows)
    mc = {"p10": round(g[N // 10]), "p50": round(g[N // 2]), "p90": round(g[9 * N // 10])}
    elig_model = st.median(r[0] for r in rows)
    u_model = st.mean(r[2] for r in rows)
    rs_mean, ab_med = st.mean(r[3] for r in rows), absorb["p50"]
    rate_med = st.median(r[1] for r in rows)
    # model splits per eligible lot-year actually applied over 2015-2020 (ramp and absorption included)
    model_splits = rate_med / u_model * rs_mean / active * ab_med / 1000
    P = PAPER
    elig_paper = P["unprotected_sf_parcels_2007"] * 0.785 * (1 - P["deed_restricted_share_of_parcels"])
    u_paper = P["sf2th_units_2007_2020"] / P["sf2th_events_2007_2020"]
    obs_splits = lfl["central"] / u_paper / elig_paper / active
    f = {
        "window_and_completion_lag": 182.2 / lfl["central"],
        "eligible_lots": elig_model / elig_paper,
        "split_share_per_lot_year": model_splits / obs_splits,
        "homes_per_split": u_model / u_paper,
    }
    product = f["eligible_lots"] * f["split_share_per_lot_year"] * f["homes_per_split"]
    out = {
        "experiment": "E-099", "decision": "D-135", "basis": "E-095 (split rate 1.75/3.73/3.85, homes per split 3/3.85/4.49)",
        "inputs": {"run": a.run, "run_id": run.get("run_id"), "paper": P["citation"], "like_for_like_paper_count": lfl,
                   "exhibit2_used_for_window": "validation/experiments/e093/diagnosis.json (completion lag corrected after the E-093 review)"},
        "totals": {"glassbox_gross_2014_2020": gross, "closed_form_reproduction": mc, "paper_raw_2007_2020": 182.2,
                   "paper_like_for_like_2014_2020_permits_central": lfl["central"],
                   "ratio_raw": round(gross["p50"] / 182.2, 2), "ratio_like_for_like": round(gross["p50"] / lfl["central"], 2)},
        "stages": {
            "eligible_lots": {"model": round(elig_model), "paper_basis": round(elig_paper), "factor": round(f["eligible_lots"], 3),
                              "reading": "not inflated: the model's lots beyond the Loop (ACS-based draws x city share x eligible share 0.18-0.55) match the paper's unprotected parcels beyond the Loop less deed-restricted ones; physically unsplittable lots are inside both counts, and the rate is per lot on the paper's basis, so filtering them would raise the rate per remaining lot by the same factor (no net change)"},
            "split_share_per_lot_year": {"model_splits_per_1000_lot_years_2015_2020": round(model_splits * 1000, 4), "observed_like_for_like": round(obs_splits * 1000, 4),
                                         "factor": round(f["split_share_per_lot_year"], 2),
                                         "reading": "INFLATED: the model applies Houston's citywide split rate (on the eligible-lot basis, E-095) to the area beyond the Inner Loop, which split far less often per lot (the inner Loop split at 2.0-3.7 x the citywide rate, e098/factor_cap.json)"},
            "homes_per_split": {"model_mean_rounded": round(u_model, 3), "paper_citywide": round(u_paper, 3), "factor": round(f["homes_per_split"], 3),
                                "reading": "not inflated (beyond-Loop homes per split are not reported separately)"},
            "window_and_completion_lag": {"factor_on_raw_ratio": round(f["window_and_completion_lag"], 3), "reading": "the raw 182 includes pre-reform years; like-for-like is smaller, so the gap widens"},
            "ramp_and_absorption": {"model_effective_years_of_6": round(rs_mean, 2), "absorption_p50": ab_med, "reading": "inside the split-share comparison (the model's applied rate includes them)"},
            "demolitions_and_substitution": {"reading": "not in the scored gross quantity (net variants are reported in the score files)"},
            "product_of_stage_factors": round(product, 2), "residual_to_like_for_like_ratio": round((gross["p50"] / lfl["central"]) / product, 3),
            "residual_reading": "distribution shape (median of a product) and the closed-form approximation",
        },
        "finding": f"the split-share stage is inflated about {f['split_share_per_lot_year']:.0f}x; eligible lots ({f['eligible_lots']:.2f}x) and homes per split ({f['homes_per_split']:.2f}x) are not",
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"totals": out["totals"], "factors": {k: round(v, 3) for k, v in f.items()}, "product": round(product, 2), "residual": out["stages"]["residual_to_like_for_like_ratio"]}, indent=1))


if __name__ == "__main__":
    main()
