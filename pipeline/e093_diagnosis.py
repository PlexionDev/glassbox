"""E-093 diagnosis (W9): decompose the T5 Houston lot-size gap into its components before anything is changed.

What:   Splits the ratio between Glassbox's T5 quantity (gross homes on split lots, City of Houston outside Loop 610,
        permits 2014-2020; median 2,905) and the paper's count (182 single-family-to-townhouse units beyond the Inner
        Loop, completions 2007-2020; Wegmann, Baqai and Conrad 2023) into multiplicative factors:
          counting   window (2014-2020 inside 2007-2020), completions vs permits, the pre-2005 undercount, homes on
                     vacant or non-residential land (outside both counts), the area beyond the Inner Loop;
          mechanism  eligible lots, split rate, builder response (homes per split), ramp and phase-in, demand
                     absorption, substitution and demolition.
        The model side is the E-071 closed form (reference = the county itself, so the pro forma cancels): homes on
        split lots per year = eligible lots x eligible share x rate / 1,000 x ramp x absorption (gross homes do not
        depend on homes per split: the rate counts homes). It is reproduced by Monte Carlo from the committed overlay
        distributions and the run's eligible-lot and absorption quantiles.
Why:    Paul's ruling of 2026-10-17 (D-115 amendment): diagnose before changing anything; the fix must target the
        general mechanism from sourced evidence.
Inputs: the T5 run JSON (`node cli/run.ts ...` as in validation/litbench/t5_houston_lot_size/forecast.json, re-run
        into outputs/w9/t5_before/); paper figures typed from the HUD PDF (sha256 19d134ef..., the copy the spec
        names); Exhibit 2 yearly events read from the PDF's vector line chart (pdfplumber, outside the repository).
Usage:  uv run --frozen python -m pipeline.e093_diagnosis --run outputs/w9/t5_before/run_48.json \
            --out validation/experiments/e093/diagnosis.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
from pathlib import Path

PAPER = {
    "citation": "Wegmann, J., Baqai, A. N. and Conrad, J. (2023). Here Come the Tall Skinny Houses. Cityscape 25(2): 171-200 (U.S. HUD)",
    "url": "https://www.huduser.gov/portal/periodicals/cityscape/vol25num2/ch8.pdf",
    "copy_sha256": "19d134efa04f93b237a67968dbfba8bfcea5f6d849ae1a23bbf38d1feeb9ab6a",
    "sf2th_units_2007_2020": 5359,  # p.183
    "sf2th_events_2007_2020": 1392,  # p.183
    "unprotected_sf_parcels_2007": 282770,  # p.183: single-family parcels not in a block-vote district as of 2007
    "share_parcels_redeveloped_2007_2020": 0.005,  # p.183
    "block_vote_parcels_2007_2020": 13302,  # p.183 (4.7%)
    "share_units_beyond_inner_loop": 0.034,  # p.184
    "deed_restricted_share_of_parcels": 0.25,  # p.176, Kapur (2004) as cited: "about one-fourth"
    "median_parent_lot_sqft": 6500,  # p.187 Exhibit 5
    "median_new_lot_sqft": 2105,
    "homes_per_event_most_common": 2,  # p.186
    "homes_per_event_median": 4,
    "inner_loop_share_of_all_townhouses_1999_2015": 0.53,  # p.184, Wegmann (2020b) as cited
    "sf2th_share_of_all_townhouses": "less than one-fifth",  # p.183
}
# Exhibit 2 (completed SF2TH redevelopment events by year), read from the PDF's vector polyline: value = (296.6 - y) / 0.8
# (axis 0 at y 296.6, 200 at y 136.6). The polyline has 13 vertices for 14 years; 2013 has no vertex (taken on the
# straight segment 2012-2014). The read sums to about 1,220 against the 1,392 events in the text, so the chart is used
# for the timing share only.
EXHIBIT2 = {2007: 4.1, 2008: 60.5, 2009: 55.4, 2010: 28.6, 2011: 50.8, 2012: 51.3, 2013: 113.6, 2014: 175.8, 2015: 186.0,
            2016: 131.6, 2017: 84.5, 2018: 96.8, 2019: 86.0, 2020: 95.3}


def tri(rng: random.Random, lo: float, mode: float, hi: float) -> float:
    return rng.triangular(lo, hi, mode)


def quantile_draw(rng: random.Random, q: dict) -> float:
    """Piecewise-linear draw through p10/p50/p90 (flat tails beyond them): a coarse stand-in for the run's draws."""
    u = rng.random()
    if u <= 0.1:
        return q["p10"]
    if u >= 0.9:
        return q["p90"]
    if u <= 0.5:
        return q["p10"] + (q["p50"] - q["p10"]) * (u - 0.1) / 0.4
    return q["p50"] + (q["p90"] - q["p50"]) * (u - 0.5) / 0.4


def ramp_sum(R: float, active: int) -> float:
    return sum(min(1.0, t / R) for t in range(1, active + 1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run = json.loads(Path(a.run).read_text())
    county = next(c for c in run["eligible_lots"]["counties"] if c["geoid"] == "48201")
    absorb = next(c for c in run["demand_absorption"]["counties"] if c["geoid"] == "48201")["absorption"]
    city_share = run["place"]["share_of_county_sf_detached"]
    s1 = run["place"]["structure_1"]
    model_gross = s1["min_lot_size_gross_homes_all"]
    years = 7  # 2014-2020
    delay = 1  # ls_delay_years: no homes in 2014
    active = years - delay

    # ---------------------------------------------------------------- model side, Monte Carlo of the closed form
    rng = random.Random(93)
    N = 20000
    rows = []
    for _ in range(N):
        lots = quantile_draw(rng, county["eligible_lots"]) * city_share
        share = rng.uniform(0.18, 0.55)  # ls_place_eligible_share
        rate = tri(rng, 0.5, 3, 15)  # ls_reference_rate_per_1000
        R = rng.uniform(2, 6)  # ls_ramp_years
        ab = quantile_draw(rng, absorb)
        rs = ramp_sum(R, active)
        rows.append((lots, share, rate, rs, ab, lots * share * rate / 1000 * rs * ab))
    med = lambda i: st.median(r[i] for r in rows)
    gross_mc = sorted(r[5] for r in rows)
    mc = {"p10": round(gross_mc[N // 10]), "p50": round(gross_mc[N // 2]), "p90": round(gross_mc[9 * N // 10])}

    elig_model = med(0) * st.mean(r[1] for r in rows)
    rate_model_median = med(2)
    ramp_eff = st.mean(r[3] for r in rows)
    ab_model = absorb["p50"]

    # ---------------------------------------------------------------- evidence side
    P = PAPER
    beyond_units = P["sf2th_units_2007_2020"] * P["share_units_beyond_inner_loop"]  # 182.2
    share_1420 = sum(v for y, v in EXHIBIT2.items() if y >= 2014) / sum(EXHIBIT2.values())
    # Completions vs permits: Glassbox's 2014-2020 permits correspond to completions about one year later
    # (2015-2021); the paper ends in 2020, so the like-for-like count adds about one post-2014 year in seven.
    # Completions vs permits: Glassbox's 2014-2020 permits correspond to completions about one year later (2015-2021),
    # so the like-for-like count drops 2014 completions and adds 2021 (after the paper; estimated at the 2016-2020
    # mean). Low: 2015-2020 only (no 2021); central: 2015-2020 plus the 2021 estimate; high: all 182 inside the
    # window, plus one more year at its own mean (x 7/6), plus the undercount allowance.
    total_chart = sum(EXHIBIT2.values())
    est_2021 = sum(EXHIBIT2[y] for y in range(2016, 2021)) / 5
    share_1520 = sum(v for y, v in EXHIBIT2.items() if y >= 2015) / total_chart
    window = {"low": share_1520, "central": share_1520 + est_2021 / total_chart, "high": 7 / 6}
    lag = {"low": "completions 2015-2020", "central": f"completions 2015-2020 plus 2021 estimated at the 2016-2020 mean ({est_2021:.1f} events)",
           "high": "all 182 in the window plus one more year at its mean"}
    undercount = {"low": 1.0, "central": 1.0, "high": 1.05}  # pre-2005 subdivisions: matter for 2007-2008 completions only
    lfl = {k: beyond_units * window[k] * undercount[k] for k in window}
    # Eligible lots on the paper's basis: unprotected single-family parcels beyond the Loop and not deed-restricted.
    beyond_parcel_share = {"low": 0.72, "central": 0.785, "high": 0.85}  # the model's own outside-Loop range (homes, 2010)
    elig_paper = P["unprotected_sf_parcels_2007"] * beyond_parcel_share["central"] * (1 - P["deed_restricted_share_of_parcels"])
    # Observed split-lot homes per 1,000 eligible lots per active year beyond the Loop (2015-2020), and with the
    # model's own ramp and absorption taken out so it is comparable with the model's mature rate.
    obs_rate_raw = lfl["central"] / elig_paper / active * 1000
    obs_rate_mature_equiv = lfl["central"] / (elig_paper * ramp_eff * ab_model) * 1000
    citywide_rate = P["sf2th_units_2007_2020"] / P["unprotected_sf_parcels_2007"] / 14 * 1000
    peak_2015 = EXHIBIT2[2015] * (P["sf2th_units_2007_2020"] / P["sf2th_events_2007_2020"]) / P["unprotected_sf_parcels_2007"] * 1000
    inner_units = P["sf2th_units_2007_2020"] * (1 - P["share_units_beyond_inner_loop"])
    inner_rate = {k: inner_units / (P["unprotected_sf_parcels_2007"] * (1 - b)) / 14 * 1000 for k, b in beyond_parcel_share.items()}

    ratio_raw = model_gross["p50"] / beyond_units
    ratio_lfl = model_gross["p50"] / lfl["central"]
    counting_factor = beyond_units / lfl["central"]  # how much the counting differences change the raw ratio (>1 widens it)
    f_elig = elig_model / elig_paper
    f_rate = rate_model_median / obs_rate_mature_equiv
    f_resid = ratio_lfl / (f_elig * f_rate)

    homes_per_event = P["sf2th_units_2007_2020"] / P["sf2th_events_2007_2020"]
    out = {
        "experiment": "E-093",
        "decision": "D-129",
        "label": "diagnosis before any change; T5 is a tuning case (D-098) and becomes the tuning case for the lot-split mechanism (D-115 amendment)",
        "inputs": {"run": a.run, "run_id": run.get("run_id"), "paper": PAPER, "exhibit2_events_by_year_read_from_vector_chart": EXHIBIT2,
                   "model_closed_form": "gross homes on split lots = eligible lots (Harris draws x city share) x ls_place_eligible_share x ls_reference_rate_per_1000 / 1,000 x sum of ramp(t, R) over the 6 active years (2015-2020; 2014 delayed) x absorption; reference = the county, so pencil and homes per split cancel for gross homes",
                   "monte_carlo": f"{N} draws, seed 93; eligible lots and absorption drawn piecewise-linearly through the run's p10/p50/p90"},
        "totals": {
            "glassbox_gross_2014_2020": model_gross,
            "closed_form_reproduction": mc,
            "paper_beyond_inner_loop_2007_2020": round(beyond_units, 1),
            "ratio_as_scored": round(ratio_raw, 2),
        },
        "counting_differences": {
            "window": {"paper_2014_2020_share_of_2007_2020_events_citywide": round(share_1420, 3),
                       "effect": "the paper's 2007-2020 count holds pre-reform years; like-for-like 2014-2020 is smaller, so the gap widens",
                       "assumption": "beyond-Loop units follow the citywide timing; upper bound: all 182 in 2014-2020 (the 1998 rules applied inside the Loop only)"},
            "completions_vs_permits": {"like_for_like_basis": lag, "window_share_of_chart_events": {k: round(v, 3) for k, v in window.items()},
                                        "effect": "permits 2014-2020 complete about a year later: the like-for-like count drops 2014 completions (a peak year) and adds an estimated 2021, so it is smaller than the paper's 2014-2020 completions"},
            "pre_2005_undercount": {"factor": undercount, "effect": "affects 2007-2008 completions only (Exhibit 2 note); negligible for 2014-2020"},
            "vacant_or_nonresidential_land": {
                "effect_on_score": "none: both quantities exclude it (the paper by definition, E-071 by mechanism)",
                "effect_on_the_rate": "large: SF2TH is less than one-fifth of Houston townhouses and 3.4% of SF2TH units are beyond the Inner Loop, against about 47% of all townhouses (1999-2015); beyond the Loop, homes on split house lots are of the order of 1-2% of small-lot homes. E-071's rate judgment was set from total 1-unit permits, which hold all small-lot building",
                "sf2th_share_of_small_lot_homes_beyond_loop_rough": round(beyond_units / (0.47 * P["sf2th_units_2007_2020"] / 0.19), 3)},
            "area_beyond_inner_loop": {"effect": "same split by construction (outside an approximate Loop 610 polygon vs HCAD inside/beyond the Inner Loop); the paper drops the city's small Fort Bend and Montgomery parts, which the model's Harris-share method also leaves out", "factor": 1.0},
            "like_for_like_paper_count_2014_2020_permits": {k: round(v, 1) for k, v in lfl.items()},
            "ratio_like_for_like_central": round(ratio_lfl, 2),
            "counting_factor_on_ratio": round(counting_factor, 3),
            "reading": "the counting differences do not explain the gap: on balance they widen it (the paper's window holds pre-reform years and the completion lag moves 2014, a peak year, out of the like-for-like count)",
        },
        "mechanism_components": {
            "eligible_lots": {
                "model": round(elig_model), "paper_basis": round(elig_paper),
                "paper_basis_formula": "282,770 unprotected single-family parcels (2007) x 0.785 beyond the Loop (the model's own range 0.72-0.85) x (1 - 0.25 deed-restricted)",
                "factor": round(f_elig, 3),
                "reading": "about right: the model's larger lot base (ACS-based draws, 1.6x HCAD single-family parcels) is offset by its lower unprotected share (0.25-0.65 vs about 0.75)"},
            "split_rate": {
                "model_median_draw_per_1000_lots_year": round(rate_model_median, 2),
                "model_distribution": "triangular 0.5 / 3 / 15 (judgment set from total 1-unit permits)",
                "observed_beyond_loop_per_active_year": round(obs_rate_raw, 3),
                "observed_beyond_loop_mature_equivalent": round(obs_rate_mature_equiv, 3),
                "houston_citywide_2007_2020": round(citywide_rate, 3),
                "houston_citywide_peak_year_2015": round(peak_2015, 3),
                "houston_inner_loop_2007_2020": {k: round(v, 2) for k, v in inner_rate.items()},
                "factor": round(f_rate, 2),
                "reading": "the whole gap: the model's rate is about 4x Houston's citywide split rate (per unprotected parcel-year, deed-restricted parcels included) and about 20-30x the beyond-Loop rate on the model's basis (mature-equivalent); splits concentrate where land is worth far more than the house (median improvement-to-land ratio 0.14 before redevelopment; the logit's distance-to-CBD odds fall by about 42% a mile)"},
            "builder_response_homes_per_split": {
                "model": "triangular 2 / 2.6 / 3.49, rounded (mean about 2.6)", "paper_mean": round(homes_per_event, 2),
                "paper_most_common": P["homes_per_event_most_common"], "paper_median": P["homes_per_event_median"],
                "factor_on_gross": 1.0,
                "reading": "no effect on gross homes (the rate counts homes); the model's homes per split are low, so its net homes per split ((u-1)/u, 0.6) understate the paper's (0.74)"},
            "ramp_and_phase_in": {"model_effective_years_of_6": round(ramp_eff, 2), "factor": 1.0,
                                  "reading": "no beyond-Loop timing in the paper; citywide events peak in 2014-2015 and are steady 2016-2020, which does not contradict a 2-6 year ramp after a 2015 start. Not identified"},
            "demand_absorption": {"model_p50": ab_model, "factor": 1.0, "reading": "applied on both sides of the comparison above (mature-equivalent rate)"},
            "substitution_and_demolition": {"factor_on_scored_quantity": 1.0,
                                             "reading": "the scored quantity is gross (before substitution and demolitions); the net variants are 0.78x (substitution) and 0.48x (both)"},
            "residual_after_eligible_and_rate": {"factor": round(f_resid, 3), "reading": "distribution shape: the median of a product of skewed draws is below the product of their central values"},
        },
        "summary": {
            "ratio_as_scored": round(ratio_raw, 1),
            "counting": f"x{counting_factor:.2f} (widens: 2014-2020 holds {share_1420:.2f} of events; with a one-year lag the like-for-like share is {window['central']:.2f})",
            "eligible_lots": f"x{f_elig:.2f}",
            "split_rate": f"x{f_rate:.1f}",
            "builder_response, ramp, absorption, substitution": "x1.0 on the scored quantity",
            "finding": "the miss is the split rate: E-071's rate stands for all small-lot building measured in total permits and for an urban-core market, applied to periphery house lots; eligible lots and counting differences do not explain it",
        },
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["totals"]), json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
