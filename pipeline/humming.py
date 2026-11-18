"""Humming report (docs/TUNING-PROGRAM.md, "Humming" criteria; D-143): `make humming`.

What:   Reports each of Paul's eight "humming" criteria as met, not met (with the number and the gap to the target) or
        not yet measurable (with the reason), from committed validation outputs only. Criterion 1 (calibration) is a
        full coverage table (Paul, 2026-10-17): 80% and 50% coverage with state-clustered bootstrap intervals, by level
        (county, state, city), county type, start year, forecast horizon and scenario, with widths, observation counts
        and independent-case counts; plus a calibration plot (stated vs observed coverage, 10-90%) and a PIT histogram.
Why:    Every progress update reports against these criteria from one scripted source, so a criterion cannot be
        called met without its number, and an unmeasured one is never dropped.
Inputs: validation/baseline_humming_rows.json (calibration cells and state rows from the production back-test draws;
        written by cli/baseline-backtest.ts --humming-rows with the E-058 benchmark-table command, whose main output is
        byte-identical to validation/baseline_benchmarks.json), validation/baseline_benchmarks.json,
        validation/eligible_lots_validation.json, validation/release_validation_states.json,
        validation/e056_city_range_bins.json, validation/e056_city_quantiles.json (city back-test rows with full
        quantiles, E-108), validation/sigma_calibration.json, validation/calibration_card.json,
        validation/retrocasts/<case>/quantiles.json (tuning cases' full quantiles regenerated from the pinned code, E-108),
        validation/retrocasts/<case>/effect_estimation.json, validation/experiments/e107/results.json (E-107 pooled
        placebo separation, D-147: criterion 7's placebo part and criterion 5's conclusive-estimate count),
        validation/baseline_cycle_bias.json (E-108b, criterion 4 over the cycle), validation/retrocasts/fresh_cases.json (status text only),
        validation/experiments/d207/eval_breakdowns.json (D-207: coverage and weighted interval score by horizon, county
        size, county type and cycle phase; reporting rows, not gating; written by pipeline/eval_breakdowns.py),
        validation/sensitivity_sobol.json, validation/stress_tests.json, validation/locked_test_set.json (the list of
        locked units only; no outcome is read), levers/*.yaml.
        Sealed county-years (D-087) were dropped by the back-test at load; no Raleigh, Grand Rapids, Spokane or Montana
        outcome and no locked-test outcome is read here before scoring; once scored, the fresh cases' recorded
        score.json (D-281) and the calibration card's locked-set summary (D-282) are read.
Output: validation/humming.json, docs/HUMMING.md, docs/humming/calibration.svg, docs/humming/pit.svg.
        Deterministic: no timestamp; bootstraps are seeded.
Method: Central L% range = the draws' quantiles (1 - L)/2 and (1 + L)/2 (as p10/p90 for 80%). PIT = (draws below the
        actual + half the draws equal to it) / draws. Coverage intervals: state-cluster bootstrap, 2,000 replicates
        (states drawn with replacement, every county, origin and year of a state kept together), 2.5th-97.5th
        percentiles. Independent cases = distinct state x start-year folds (back-test) or distinct cases (retrocasts).
        Skill: mean absolute log error of five-year totals, model minus benchmark (negative = model better); SE by the
        same state-cluster bootstrap at state level and as published (clustered by state) at county level. The
        benchmark is named per level (Paul, 2026-10-17; D-146): at state level the simple benchmark that scores best
        there (today last1, "last year"), at county level the 3-year average (last3); the best by data is reported at both.
        The builder-rule benchmark (E-138, D-178; validation/builder_rule.json) joins both levels from its own table
        (validation/baseline_benchmarks_builder.json and _humming_rows_builder.json; the pinned E-058 replication
        target stays as published, D-110): in the state-level set, and at county level in place of last3 if it scores
        better there.
        City and tuning-retrocast 50% coverage (E-108, D-146) are reported and do not gate (as before).
        Every coverage figure in HUMMING.md is printed beside its target and band, e.g. "0.749 vs 80% target (band
        70–90%)" (D-207, Paul 2026-10-19).
Usage:  uv run python -m pipeline.humming [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import median

import yaml

from pipeline import cycle_bias
from pipeline.provenance_doc import plain_dashes
from pipeline import protocol_v2

ROOT = Path(__file__).resolve().parent.parent
V = ROOT / "validation"
REPS = 2000
SEED = 143
LEVELS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
I50, I80 = LEVELS.index(0.5), LEVELS.index(0.8)
BAND = {"80": (0.70, 0.90), "50": (0.40, 0.60)}
BIAS_LO, BIAS_HI = math.log(0.9), math.log(1.1)  # "within ±10%": actual between 0.9x and 1.1x the model (log error -0.105 to +0.095)
in_bias = lambda v: BIAS_LO <= v <= BIAS_HI
bias_gap = lambda v: None if in_bias(v) else r3(v - BIAS_HI if v > BIAS_HI else v - BIAS_LO)
MET, NOT_MET, NYM, REPORTED = "met", "not met", "not yet measurable", "reported"
# Criterion 8 (Paul, 2026-10-17; D-143, D-145 amended): a lever the model does not represent (lever file status
# not_modeled) is listed with its direction and grade but is exempt from pass or fail; roll_up skips it.
EXEMPT = "exempt (not modeled)"

INPUTS = [
    "validation/baseline_humming_rows.json", "validation/baseline_benchmarks.json", "validation/baseline_benchmarks_builder.json",
    "validation/baseline_humming_rows_rolling.json", "validation/baseline_benchmarks_rolling.json",
    "validation/baseline_humming_rows_builder.json", "validation/eligible_lots_validation.json",
    "validation/release_validation_states.json", "validation/e056_city_range_bins.json", "validation/sigma_calibration.json",
    "validation/calibration_card.json", "validation/retrocasts/fresh_cases.json", "validation/sensitivity_sobol.json",
    "validation/stress_tests.json", "validation/locked_test_set.json", "validation/experiments/e107/results.json",
    "validation/e056_city_quantiles.json", "validation/baseline_cycle_bias.json",
    "validation/experiments/e108c/power.json", "validation/experiments/e107/diagnosis.json",
    "validation/experiments/d207/eval_breakdowns.json",
    "validation/builder_rule.json",
    "validation/scoring_v4/benchmarks_h1_5.json", "validation/scoring_v4/humming_rows_h1_5.json",
    "validation/scoring_v4/benchmarks_h2_6.json", "validation/scoring_v4/humming_rows_h2_6.json", "validation/scoring_v4/manifest.json",
    "validation/accuracy/e188_result.json", "validation/accuracy/e189_result.json",  # E-188 result (registration 5.5); E-189 and the D-345 fallback
]
EVAL = "validation/experiments/d207/eval_breakdowns.json"  # D-207: coverage and WIS by horizon, size, type and phase (reporting only)
COUNTY_BENCHMARK = "last3"  # D-146: the 3-year average at county level (Paul, 2026-10-17)
STATE_RULING = "last1"  # D-146: "last year at state level" (Paul's ruling names it; the best by data is checked against it)
STATE_BENCHMARKS = ["avg5", "last3", "last1", "drift", "trend10"]  # D-146: the best of these by data at state level (today last1)
BUILDER = "builder"  # E-138 (D-178): the builder-rule benchmark, when the benchmark table carries it (validation/builder_rule.json)
RETRO = {  # case: (state FIPS, level, scenario)
    "ca_adu_2017": ("06", "state", "ADU"),
    "mpls_2040_2019": ("27", "city", "missing middle"),
    "nh_adu_2017": ("33", "city (two towns)", "ADU"),
    "portland_rip_2020": ("41", "city", "missing middle"),
    "houston_lot_size_2013": ("48", "city", "minimum lot size"),
    "austin_home_2023": ("48", "city", "missing middle"),
}
# The model's no-reform reference for each retrocast (descriptive direction only; from the calibration card and the
# pre-registrations): value and what it is.
NO_REFORM = {
    "ca_adu_2017": (2600, "pre-2017 statewide ADU flow x 2 years (pre-registered comparator)"),
    "mpls_2040_2019": (111, "model's no-reform city 2-4 unit baseline median"),
    "nh_adu_2017": (28, "the towns' 2016 permits x 2 years (pre-registered comparator)"),
    "portland_rip_2020": (707, "model's no-reform city 2-4 unit baseline median"),
    "houston_lot_size_2013": (14111, "model's no-reform city 1-unit baseline median"),
    "austin_home_2023": (402, "model's no-reform city 2-4 unit baseline median"),
}
# Every P1 lever in the catalog (Paul's six, freeze criterion 6 and lever 6, then the other P1 entries; D-145): lever ->
# yaml files; a test checks that no P1 file is left out. Out-of-sample status is read from each
# file's cross_check text and recorded here with its source. A lever whose cross_check.retrocast is set to a case not
# listed in IN_SAMPLE_RETROCASTS is reported as needing review until this table is updated.
P1_LEVERS = {
    "commercial land by right": ["commercial_land_by_right"],
    "lot-size caps": ["min_lot_size_caps"],
    "shot clocks with third-party review": ["permit_shot_clocks", "third_party_review"],
    "single-stair": ["single_stair"],
    "manufactured / modular": ["manufactured_housing"],
    "office conversion (adaptive reuse)": ["adaptive_reuse"],
    # The catalog's other P1 levers (coordinator, 2026-10-17, D-145): every P1 lever is listed; not_modeled ones are exempt (Paul, 2026-10-17).
    "construction labour": ["construction_labor"],
    "infrastructure funds": ["infrastructure_funds"],
    "LIHTC expansion": ["lihtc_expansion"],
    "occupancy limits and co-living": ["occupancy_coliving"],
    "tariffs on materials": ["tariffs_materials"],
}
OUT_OF_SAMPLE = {
    "commercial_land_by_right": ("none", "in-sample Florida check only (82% of the count the rate is calibrated on); no Texas SB 840 counts yet"),
    "min_lot_size_caps": ("within-pool leave-one-out (not out-of-sample)", "E-099/E-103 SB 9 leave-one-out gate passes (observed 100 applications >= estimated p10), but the held-out cities are among the 15 pooled places; no check outside them (D-139, D-140)"),
    "permit_shot_clocks": ("none", "consistency check against a cross-city slope only (inside its 0.25x-4x band); no before/after data for any encoded clock"),
    "third_party_review": ("none", "no after-period data for Arizona or Kansas; pre-law comparison only"),
    "single_stair": ("not confirmed", "pre-registered crude sign check not confirmed (1 of 3 single-stair places below the peer median; expected 2 of 3)"),
    "manufactured_housing": ("none", "no post-reform data (laws in force 2026-07-01); placement logic check (E-088) is not an outcome check"),
    "adaptive_reuse": ("none", "Pittsburgh PDCP is information only (not tuned, not an outcome check)"),
    "construction_labor": ("none", "E-031 labour-tightness test not kept; no outcome check"),
    "infrastructure_funds": ("none", "not modeled; no programme results in a usable form"),
    "lihtc_expansion": ("none", "not modeled; no outcome check"),
    "occupancy_coliving": ("none", "not modeled (skeleton); no outcome data"),
    "tariffs_materials": ("none", "only a generic cost-drift stress; no outcome check"),
}

# Retrocasts named in a lever's cross_check that are tuning cases (in-sample: designers saw the outcome), so they are
# not out-of-sample checks (D-145): houston_lot_size_2013 is T5, the lot-size caps' tuning case.
IN_SAMPLE_RETROCASTS = {"min_lot_size_caps": "houston_lot_size_2013"}


def lever_met(out_of_sample: str, grade: str, bias: str) -> bool:
    """Criterion 8 rule (D-143, D-145): a passed out-of-sample check, or graded limited with an over/under bias.
    'unknown' (or anything else) is not a stated direction, so it is not met; 'review needed' is never met."""
    if out_of_sample == "review needed":
        return False
    return out_of_sample == "passed" or (grade == "limited" and bias in ("over", "under"))


def lever_row(lever: str, f: str, d: dict) -> dict:
    """One criterion 8 row from a lever file's parsed yaml. With bias.by_output (several headline outputs, D-145) every
    output needs a stated direction and the lever's own evidence grade, and the top-level direction must equal the
    first output's (the primary one)."""
    oos, why = OUT_OF_SAMPLE[f]
    grade, bias = d["evidence"]["grade"], d["bias"]["direction"]
    rc = d.get("cross_check", {}).get("retrocast")
    if rc and IN_SAMPLE_RETROCASTS.get(f) != rc:
        oos, why = "review needed", f"cross_check.retrocast is now set ({rc}); update OUT_OF_SAMPLE in pipeline/humming.py"
    elif rc:
        why += f"; retrocast {rc} is a tuning case (in-sample)"
    outs = d["bias"].get("by_output") or []
    parts = [(o["output"], o["grade"], o["direction"]) for o in outs] or [(None, grade, bias)]
    gaps = []
    if oos == "review needed":
        gaps.append("out-of-sample status needs review")
    elif oos != "passed":
        if any(b not in ("over", "under") for _, _, b in parts):
            gaps.append("no passed out-of-sample check and a bias direction is not stated (unknown)")
        if any(g != "limited" for _, g, _ in parts):
            gaps.append("no passed out-of-sample check and not graded limited")
    if outs:
        if any(g != grade for _, g, _ in parts):
            gaps.append(f"a by_output grade differs from evidence.grade ({grade})")
        if bias != parts[0][2]:
            gaps.append("top-level bias direction does not equal the first by_output direction")
    ok = not gaps and all(lever_met(oos, g, b) for _, g, b in parts)
    exempt = d.get("status") == "not_modeled"  # listed, not scored (Paul, 2026-10-17)
    return {"lever": lever, "file": f"levers/{f}.yaml", "priority": d.get("priority"), "model_status": d.get("status"),
            "evidence_grade": grade, "provisional": bool(d["evidence"].get("provisional")), "bias_direction": bias,
            "by_output": [{"output": o, "grade": g, "direction": b} for o, g, b in parts if o] or None,
            "out_of_sample": oos, "out_of_sample_source": why, "retrocast_field": rc,
            "status": EXEMPT if exempt else (MET if ok else NOT_MET),
            "gap": None if exempt else ("; ".join(gaps) or None),
            "rule_if_scored": (MET if ok else NOT_MET) if exempt else None,
            "gap_if_scored": ("; ".join(gaps) or None) if exempt else None}


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def r3(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, 3)


def _q(sorted_xs: list[float], p: float) -> float:
    k = (len(sorted_xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (k - lo)


def cov_txt(v, k: str) -> str:
    """D-207 (Paul, 2026-10-19): a coverage figure printed exactly beside its target, e.g. '0.749 vs 80% target (band 70–90%)'."""
    lo, hi = BAND[k]
    return "-" if v is None else f"{v:.3f} vs {k}% target (band {round(lo * 100)}–{round(hi * 100)}%)"


# D-243 (Paul, 2026-10-21): "past verdicts stand, and the scorecard shows both standards going forward". Every coverage
# and non-inferiority result is shown under both, side by side and labelled; the status columns stay as scored.
D211_COV_MARGIN = {"county": 0.02, "state": 0.03, "held-out state": 0.03}  # D-211 coverage margins (county, state; held-out states read as state)
V2_NOT_DECLARED = "v2: margin not declared (registered before D-243)"
STANDARDS_NOTE = ("D-243: both standards beside the status as scored (unchanged). D-211: inside the band (80% 70-90%, 50% 40-60%), or "
                  "outside it by no more than the D-211 coverage margin (2 points county, 3 points state and held-out state; D-211 sets none for other levels) AND by no more than "
                  "2 SEs, SE = width of the 95% state-cluster interval / 3.92. Protocol v2 (P7, pipeline/protocol_v2.calibration): 80% ranges "
                  "cover 75-85% on the point estimate, judged only where the row meets v2's calibration minimum (100 rows, 10 clusters, "
                  "3 independent periods, validation/protocol_v2.json); below it, or where a count is not recorded, the result is "
                  "INSUFFICIENT EVIDENCE (D-271); v2 sets no 50% target.")


def v2_calibration(cov80: float, support: dict | None) -> str:
    """D-271: protocol v2's own calibration result for one row (pipeline/protocol_v2.calibration with the row as the pooled
    set): PASS / FAIL only where the row meets v2's minimum counts, INSUFFICIENT EVIDENCE otherwise or where a count
    (rows, clusters, origins for independent periods) is not recorded."""
    p = protocol_v2.load_protocol(ROOT)
    mins = p["minimum_counts"]["calibration_group"]
    sp = support or {}
    origins = sp.get("origins")
    periods = protocol_v2.independent_periods(origins, sp.get("horizon", 5), p["dependence"]["block_years"]) if origins else None
    have = {"rows": sp.get("rows"), "clusters": sp.get("clusters"), "independent_periods": periods}
    counts = "; ".join(f"{k.replace('_', ' ')} {'not recorded' if v is None else v} of {mins[k]}" for k, v in have.items())
    if any(v is None for v in have.values()):
        return f"insufficient evidence: support not recorded ({counts})"
    r = protocol_v2.calibration({"pooled": {"coverage_80": cov80, **have}}, p)["result"]
    lo, hi = p["calibration"]["target_80"]
    if r == protocol_v2.INSUFFICIENT:
        return f"insufficient evidence: below the calibration minimum ({counts})"
    return (f"pass: inside the {round(lo * 100)}-{round(hi * 100)}% target" if r == protocol_v2.PASS else
            f"fail: outside the {round(lo * 100)}-{round(hi * 100)}% target by {max(lo - cov80, cov80 - hi):.3f}") + f" (point estimate; {counts})"


def coverage_standards(level: str, cov: dict, ci: dict, support: dict | None = None) -> dict:
    """D-243: one coverage row under D-211 and protocol v2 (cov, ci keyed '80' and '50'); no verdict changes. D-271: the
    v2 reading is protocol v2's own (v2_calibration), with its evidence minimum; support = rows, clusters, origins."""
    out = {"D-211": {}, "protocol_v2": {}}
    for k in ("80", "50"):
        v = cov.get(k)
        if v is None:
            out["D-211"][k] = out["protocol_v2"][k] = None
            continue
        lo, hi = BAND[k]
        dist = max(0.0, lo - v, v - hi)
        m = D211_COV_MARGIN.get(level)
        c = ci.get(k)
        se = (c[1] - c[0]) / 3.92 if c and None not in c else None
        if dist == 0:
            d = "pass: inside the band"
        elif m is None:
            d = "fail: outside the band (no D-211 coverage margin for this level)"
        elif se is None:
            d = "fail: outside the band (2-SE guard not checkable: no interval)"
        elif dist <= m + 1e-12 and dist <= 2 * se + 1e-12:
            d = f"pass: outside the band by {dist:.3f}, within the {round(m * 100)}-point margin and 2 SEs ({2 * se:.3f})"
        else:
            d = f"fail: outside the band by {dist:.3f} (margin {m:.2f}, 2 SEs {2 * se:.3f})"
        out["D-211"][k] = d
        if k == "80":
            out["protocol_v2"][k] = v2_calibration(v, support)
        else:
            out["protocol_v2"][k] = "v2: no target for 50% ranges"
    return out


def std_short(st: dict, k: str = "80") -> str:
    """'D-211 pass / v2 insufficient evidence' for one coverage level."""
    d, v = st["D-211"].get(k), st["protocol_v2"].get(k)
    if d is None:
        return "-"
    return f"D-211 {d.split(':')[0]} / v2 {v.split(':')[0] if v and v.startswith(('pass', 'fail', 'insufficient evidence')) else 'no target'}"


def band_status(value, lo, hi) -> tuple[str, float | None]:
    """Met if inside [lo, hi]; else not met with the signed gap to the nearest edge."""
    if value is None:
        return NYM, None
    if value < lo:
        return NOT_MET, r3(value - lo)
    if value > hi:
        return NOT_MET, r3(value - hi)
    return MET, 0.0


def roll_up(statuses: list[str]) -> str:
    s = [x for x in statuses if x not in (REPORTED, EXEMPT)]
    if NOT_MET in s:
        return NOT_MET
    if NYM in s or not s:
        return NYM
    return MET


# --------------------------------------------------------------------------- bootstraps


def cluster_ci(clusters: list[list[float]], cols: list[int], key: str, reps: int = REPS) -> list[list[float]]:
    """State-cluster bootstrap 95% interval of sum(col) / sum(n) for each col; vectors are [n, ...]."""
    rng = random.Random(f"{SEED}|{key}")
    k = len(clusters)
    if k < 2:
        return [[None, None] for _ in cols]
    draws = [[] for _ in cols]
    for _ in range(reps):
        tot = [0.0] * (1 + len(cols))
        for _j in range(k):
            v = clusters[rng.randrange(k)]
            tot[0] += v[0]
            for i, c in enumerate(cols):
                tot[1 + i] += v[c]
        for i in range(len(cols)):
            draws[i].append(tot[1 + i] / tot[0] if tot[0] else 0.0)
    return [[r3(_q(sorted(d), 0.025)), r3(_q(sorted(d), 0.975))] for d in draws]


def cluster_mean_se(values: list[float], groups: list[str], key: str, reps: int = REPS) -> dict:
    """Mean of values with a state-cluster bootstrap SE and 95% interval."""
    by: dict[str, list[float]] = {}
    for v, g in zip(values, groups):
        by.setdefault(g, []).append(v)
    cl = [(sum(v), len(v)) for v in by.values()]
    rng = random.Random(f"{SEED}|{key}")
    ms = []
    for _ in range(reps):
        s = n = 0.0
        for _j in range(len(cl)):
            a, b = cl[rng.randrange(len(cl))]
            s += a
            n += b
        ms.append(s / n)
    m = sum(values) / len(values)
    mu = sum(ms) / len(ms)
    se = math.sqrt(sum((x - mu) ** 2 for x in ms) / (len(ms) - 1))
    s = sorted(ms)
    return {"mean": round(m, 4), "se": round(se, 4), "ci95": [round(_q(s, 0.025), 4), round(_q(s, 0.975), 4)], "states": len(cl), "n": len(values)}


# --------------------------------------------------------------------------- criterion 1: calibration


def _row(level, horizon, by, source, n, cases, cov80, cov50, ci80=None, ci50=None, w_abs=None, w_rel=None, gating=False, note=None,
         status80=None, status50=None, folds=None, gating_50=None):
    row = {"level": level, "horizon": horizon, "breakdown": by, "source": source, "n_obs": n, "n_independent_cases": cases, "n_folds": folds,
           "coverage_80": r3(cov80), "ci95_80": ci80, "coverage_50": r3(cov50), "ci95_50": ci50,
           "median_width_abs": w_abs, "median_width_rel": w_rel, "gating": gating, "gating_50": gating if gating_50 is None else gating_50, "note": note}
    s80, g80 = band_status(r3(cov80), *BAND["80"])
    s50, g50 = band_status(r3(cov50), *BAND["50"])
    row["status_80"], row["gap_80"] = status80 or s80, g80
    row["status_50"], row["gap_50"] = status50 or s50, g50
    return row


ROLLING_ROWS = "validation/baseline_humming_rows_rolling.json"
ROLLING_MAIN = "validation/baseline_benchmarks_rolling.json"
SRC_ROLLING = ("baseline back-test, origin-safe widths: rolling-origin pools, only outcomes observed by each origin; origins 2016, 2018, 2019 "
               f"(the others have no earlier calibration rows; {ROLLING_ROWS}; G0, D-206, E-157)")
SRC_OLD = ("baseline back-test, all origins 2010-2019; widths of origins 2010-2014 use LATER outcomes (non-overlapping leave-one-origin-out "
           "pools; validation/baseline_humming_rows.json); shown beside, does not set the status")


def backtest_rows(hr: dict, src: str = SRC_OLD, gate: bool = True) -> tuple[list[dict], dict]:
    rows, plot = [], {}
    labels = {"total": "five-year total"} | {f"h{h}": f"year {h}" for h in range(1, 6)}
    for key, c in hr["cells"].items():
        level, horizon, by = key.split("|")
        cl = list(c["clusters"].values())
        ci = cluster_ci(cl, [1 + I80, 1 + I50], key)
        gating = gate and horizon == "total" and by == "all"
        rows.append(_row(level, labels[horizon], by.replace("=", ": "), src, c["n"], len(cl), c["coverage"][I80], c["coverage"][I50],
                         ci[0], ci[1], c["median_width_abs"], c["median_width_rel"], gating=gating, folds=c["folds"]))
        if gate and horizon == "total" and by == "all":
            cols = list(range(1, 1 + len(LEVELS)))
            hist_cols = list(range(1 + len(LEVELS), 1 + len(LEVELS) + 10))
            plot[level] = {"n": c["n"], "folds": c["folds"], "states": len(cl), "coverage": c["coverage"], "ci95": cluster_ci(cl, cols, key + "|plot"),
                           "pit_hist": c["pit_hist"], "pit_ci95": cluster_ci(cl, hist_cols, key + "|pit")}
    order = {"county": 0, "state": 1}
    rows.sort(key=lambda r: (order[r["level"]], r["horizon"] != "five-year total", r["horizon"], r["breakdown"] != "all", r["breakdown"]))
    return rows, plot


E159 = "validation/experiments/e159/result.json"
STATE_NOTE = ("gating row (origin-safe widths): rests on three start years (2016, 2018, 2019) whose errors are clustered by year, so the effective sample is small "
              "(Paul, 2026-10-19; D-220); no state-width test was run (D-219: changing cross-county dependence can only widen state ranges)")


def state_row_context(bt_rows: list[dict]) -> list[dict]:
    """D-220 (Paul, 2026-10-19): the gating state row stays as scored, with a note on its three clustered start years; the
    2010-2020 state coverage of the E-159 champion rows is shown beside it, for information, not gating."""
    gate = [r for r in bt_rows if r["level"] == "state" and r["horizon"] == "five-year total" and r["breakdown"] == "all" and r["gating"]]
    if len(gate) != 1:
        raise SystemExit("D-220: expected one gating state five-year row")
    gate[0]["note"] = STATE_NOTE if not gate[0].get("note") else f"{gate[0]['note']}; {STATE_NOTE}"
    e = _load(E159)  # raises if missing (fail loud)
    ov = e["state_level_reported"]["overall"]  # [champion, candidate, rows]
    return [_row("state", "five-year total", "start years 2010-2020 (for information, not gating)",
                 f"{E159} state_level_reported (E-159 champion rows: start years 2010-2020; --loo widths, which use later outcomes for some start years)",
                 ov["80"][2], None, ov["80"][0], ov["50"][0], gating=False,
                 note=("E-159 champion rows (validation/experiments/e159/result.json); --loo widths, which use later outcomes for some "
                       "start years, so this is not an origin-safe figure; masked states left out (D-157); status shown for reference only: "
                       "for information, not gating (Paul, 2026-10-19; D-220)"))]


def loo_rows(lots: dict) -> list[dict]:
    """Eligible lots and lot room: coverage of each held-out unit's error by the other units' error range (same class)."""
    out = []

    def cov(errs: list[dict], hold: str, key: str, log_scale: bool):
        hits = {0.8: [], 0.5: []}
        rel = {0.8: [], 0.5: []}
        clusters: dict[str, list[float]] = {}
        for e in errs:
            pool = sorted(x["error"] for x in errs if x["class"] == e["class"] and x[hold] != e[hold])
            if len(pool) < 5:
                continue
            v = clusters.setdefault(e["state"], [0, 0, 0])
            v[0] += 1
            for i, L in enumerate((0.8, 0.5)):
                lo, hi = _q(pool, (1 - L) / 2), _q(pool, (1 + L) / 2)
                h = 1 if lo <= e["error"] <= hi else 0
                hits[L].append(h)
                v[1 + i] += h
                rel[L].append(math.exp(hi) - math.exp(lo) if log_scale else hi - lo)
        n = len(hits[0.8])
        ci = cluster_ci(list(clusters.values()), [1, 2], key)
        return n, len(clusters), sum(hits[0.8]) / n, sum(hits[0.5]) / n, ci, {"50": r3(median(rel[0.5])), "80": r3(median(rel[0.8]))}

    def cov_ranges(rows: list[dict], key: str):
        """E-119: production's own held-out ranges (eligible_lots.pooled_holdout_ranges), log scale."""
        clusters: dict[str, list[float]] = {}
        rel = {0.8: [], 0.5: []}
        for r in rows:
            v = clusters.setdefault(r["state"], [0, 0, 0])
            v[0] += 1
            for i, (L, lo, hi) in enumerate(((0.8, r["q10"], r["q90"]), (0.5, r["q25"], r["q75"]))):
                v[1 + i] += 1 if lo <= r["y"] <= hi else 0
                rel[L].append(math.exp(hi) - math.exp(lo))
        n = len(rows)
        if not n:
            raise ValueError(f"{key}: production_ranges has no rows")
        ci = cluster_ci(list(clusters.values()), [1, 2], key)
        return (n, len(clusters), sum(v[1] for v in clusters.values()) / n, sum(v[2] for v in clusters.values()) / n, ci,
                {"50": r3(median(rel[0.5])), "80": r3(median(rel[0.8]))})

    pooled = lots["lot_count"].get("production_ranges")
    specs = [
        ("county", "eligible lots, hide-one-county", lots["lot_count"]["errors"], "geoid", True),
        ("county", "lot room, hide-one-county (share points)", lots["lot_room"]["errors"], "geoid", False),
        ("held-out state", "eligible lots, hide-one-state", lots["lot_count"]["errors_hide_one_state"], "state", True),
    ]
    for level, name, errs, hold, log_scale in specs:
        if pooled and name.startswith("eligible lots"):
            n, states, c80, c50, ci, w = cov_ranges(pooled["hide_one_state" if hold == "state" else "hide_one_county"], name)
            evidence = "no county of the state in the fit" if hold == "state" else "the state's other counties as evidence"
            out.append(_row(level, "current", name, "validation/eligible_lots_validation.json lot_count.production_ranges (training counties; locked counties excluded)",
                            n, states, c80, c50, ci[0], ci[1], None, w, gating=True,
                            note=f"range = production's state-pooled range (E-119): partially pooled state shift + between-state normal term + "
                                 f"within-state errors of the same density class, every part refitted without the held-out unit ({evidence}); "
                                 "independent cases = states; relative width = exp(hi) - exp(lo)"))
            continue
        n, states, c80, c50, ci, w = cov(errs, hold, name, log_scale)
        held = "other states' hide-one-state errors" if hold == "state" else "other counties' errors"
        out.append(_row(level, "current", name, "validation/eligible_lots_validation.json (training counties; locked counties excluded)",
                        n, states, c80, c50, ci[0], ci[1], None, w, gating=True,
                        note=f"range = 10th-90th (25th-75th) percentile of the {held} in the same density class, "
                             "the distribution the model draws from; independent cases = states"
                             + ("; relative width = exp(hi) - exp(lo)" if log_scale else "; width in share points")))
    return out


STATE_ABBR = {"50": "VT", "31": "NE", "40": "OK", "35": "NM", "04": "AZ", "12": "FL", "27": "MN", "39": "OH"}


def release_rows(rel: dict) -> list[dict]:
    """Older-owner releases on held-out states (D-188: the eight states pooled set the status, FL/OH/MN/AZ and VT/NE/OK/NM
    shown separately and not gating, when release_validation_states.json has holdout_fresh). With the per-county ranges production draws (E-128, D-158:
    release_validation_states.json `holdout`), 80% and 50% coverage with state-cluster intervals; otherwise the
    published full-support range as before."""
    out = []
    ho = rel.get("holdout")
    for name, co in rel["cohorts"].items():
        if name == "55_64_to_65_74":
            continue  # placeholder pre-65 rate, not used by the model (as the scorecard)
        by = f"releases, owners {name.replace('_to_', ' -> ').replace('_', '-')}"
        src = "validation/release_validation_states.json (FL, OH, MN, AZ leave-one-state-out; VT, NE, OK, NM never in the fit)"
        if ho:
            fr = rel.get("holdout_fresh")
            sets = [("FL, OH, MN, AZ", ho["cohorts"][name], f"{ho['mechanism']}", "holdout")]
            if fr:
                sets.append(("VT, NE, OK, NM" if sorted(fr["states"]) == ["31", "35", "40", "50"] else ", ".join(STATE_ABBR.get(s, s) for s in fr["states"]),
                             fr["cohorts"][name], fr["mechanism"], "holdout_fresh"))
            pooled = [r for _, rs, _, _ in sets for r in rs]
            parts = ([("eight states pooled (D-188: sets the status)", pooled, "; ".join(f"{lab}: {m}" for lab, _, m, _ in sets), True, "holdout + holdout_fresh")] if fr else []) + \
                    [(lab + (" (shown separately, D-188)" if fr else ""), rs, m, not fr, blk) for lab, rs, m, blk in sets]
            for lab, rows, mech, gate, blk in parts:
                cl: dict[str, list[float]] = {}
                for r in rows:
                    v = cl.setdefault(r["state"], [0, 0, 0])
                    v[0] += 1
                    v[1] += r["lo80"] <= r["e"] <= r["hi80"]
                    v[2] += r["lo50"] <= r["e"] <= r["hi50"]
                ci = cluster_ci(list(cl.values()), [1, 2], f"releases|{name}|{lab}")
                n = len(rows)
                w = {"50 (log width)": r3(median(r["hi50"] - r["lo50"] for r in rows)), "80 (log width)": r3(median(r["hi80"] - r["lo80"] for r in rows))}
                b = by + (f" [{lab}]" if fr else "") + f" [80% as published (full-support range, FL, OH, MN, AZ): {cov_txt(co['share_of_counties_within_model_range'], '80')}]"
                out.append(_row("held-out state", "2010 to 2020", b, src + " " + blk, n, len(cl), sum(v[1] for v in cl.values()) / n,
                                sum(v[2] for v in cl.values()) / n, ci[0], ci[1], None, w, gating=gate,
                                note=f"range = the one production draws, per county (D-158 amendment: measurement corrected; production ranges since E-145, D-187): "
                                     f"each band's rate from its own triangular, drawn independently as production does (times a county term if one is set); "
                                     f"{mech}; 'as published' = the earlier figure, the triangulars' full support with every band at one end "
                                     f"(not an 80% range): {co['share_of_counties_within_model_range']}; width in log units of the share still owning; independent cases = states"))
            continue
        out.append(_row("held-out state", "2010 to 2020", by, src,
                        co["counties"], len(co["by_state"]), co["share_of_counties_within_model_range"], None, gating=True,
                        status50=NYM, note="one published model range (its level is not stated as 80%; compared with the 80% band as the "
                                           "scorecard does); no 50% range and no draws saved, so 50% is not yet measurable; no per-county "
                                           "rows, so no cluster interval"))
    return out


def city_backtest_row(e056: dict, cq: dict) -> dict:
    """The city back-test (E-056 hide-one-city, production pooled ranges); 50% coverage from the rows' saved quantiles
    (E-108, D-146), reported and not gating; 80% stays gating as before."""
    p = e056["all"]["pooled"]
    n = e056["all"]["binned_vs_pooled"]["rows"]
    rows = cq["rows"]
    if len(rows) != n or round(sum(r["inside_80"] for r in rows) / n, 3) != p["coverage_80"]:
        raise SystemExit("validation/e056_city_quantiles.json does not reproduce validation/e056_city_range_bins.json (re-run pipeline.e056_city_range_bins --quantiles-out)")
    cl: dict[str, list[float]] = {}
    for r in rows:  # hits recomputed from the saved quantiles (log scale, as the E-056 ranges), checked against the file's flags
        y, h = math.log1p(r["a"]), r["hide_one_city"]
        i80, i50 = math.log1p(h["p10"]) <= y <= math.log1p(h["p90"]), math.log1p(h["p25"]) <= y <= math.log1p(h["p75"])
        if (i80, i50) != (r["inside_80"], r["inside_50"]):
            raise SystemExit(f"validation/e056_city_quantiles.json: row {r['g']} {r['o']} hits disagree with its quantiles")
        v = cl.setdefault(r["s"], [0, 0, 0])
        v[0] += 1
        v[1] += i80
        v[2] += i50
    ci = cluster_ci(list(cl.values()), [1, 2], "city|hide-one-city")
    q = lambda r, k: r["hide_one_city"][k]
    w_abs = {"50": r3(median(q(r, "p75") - q(r, "p25") for r in rows)), "80": r3(median(q(r, "p90") - q(r, "p10") for r in rows))}
    w_log = {"50": r3(median(math.log1p(q(r, "p75")) - math.log1p(q(r, "p25")) for r in rows)), "80 (log width)": p["median_width_log"]}
    return _row("city", "five-year total", "2-4 unit permits, hide-one-city (32 Midwest cities, production pooled ranges)",
                "validation/e056_city_range_bins.json; validation/e056_city_quantiles.json", n, e056["all"]["binned_vs_pooled"]["cities"],
                p["coverage_80"], sum(r["inside_50"] for r in rows) / n, ci[0], ci[1], w_abs, {"50 (log width)": w_log["50"], "80 (log width)": w_log["80 (log width)"]},
                gating=True, gating_50=False,
                note=f"cases = cities; shared origins 2008-2013 make the figure somewhat optimistic (E-056); 50% from the rows' saved "
                     f"quantiles (E-108, D-146: same pooled errors and median as the 80% range), reported, not gating; cluster interval "
                     f"by state ({len(cl)} states)")


def retro_quantiles(case: str, f: dict) -> dict | None:
    """E-108 (D-146): the tuning case's full quantiles (validation/retrocasts/<case>/quantiles.json), regenerated from
    the pinned code; used only if it reproduces the registered p10/p50/p90 exactly."""
    path = V / f"retrocasts/{case}/quantiles.json"
    if not path.exists():
        return None
    q = json.loads(path.read_text())
    qq = q["forecast"]["quantiles"]
    if not q.get("all_match") or any(qq[k] != f[k] for k in ("p10", "p50", "p90")):
        raise SystemExit(f"{path.relative_to(ROOT)}: does not reproduce the registered p10/p50/p90")
    return qq


def retro_rows(card: dict) -> tuple[list[dict], list[dict]]:
    cases = []
    for r in card["retrocasts"]:
        st, level, scen = RETRO[r["case"]]
        f = r["forecast_80pct"]
        pit = r.get("proper_scores", {}).get("pit")
        qq = retro_quantiles(r["case"], f)
        cases.append({"case": r["case"], "state": st, "level": level, "scenario": scen, "label": r["label"], "pit": pit,
                      "inside_80": r["inside_80pct"], "inside_50_from_pit": None if pit is None else 0.25 <= pit <= 0.75,
                      "inside_50": None if qq is None else qq["p25"] <= r["actual"] <= qq["p75"],
                      "quantiles": qq, "quantiles_source": None if qq is None else f"validation/retrocasts/{r['case']}/quantiles.json",
                      "width_abs_50": None if qq is None else qq["p75"] - qq["p25"],
                      "width_rel_50": None if qq is None else r3((qq["p75"] - qq["p25"]) / max(1, f["p50"])),
                      "width_abs_80": f["p90"] - f["p10"], "width_rel_80": r3((f["p90"] - f["p10"]) / max(1, f["p50"]))})

    def agg(sub: list[dict], by: str, gating=False):
        n = len(sub)
        c80 = sum(c["inside_80"] for c in sub) / n
        have50 = all(c["inside_50"] is not None for c in sub)
        c50 = sum(bool(c["inside_50"]) for c in sub) / n if have50 else None
        pit50 = sum(bool(c["inside_50_from_pit"]) for c in sub) / n
        cl: dict[str, list[float]] = {}
        for c in sub:
            v = cl.setdefault(c["state"], [0, 0, 0])
            v[0] += 1
            v[1] += c["inside_80"]
            v[2] += bool(c["inside_50"])
        ci = cluster_ci(list(cl.values()), [1, 2], "retro|" + by)
        w_abs = {"80": median(c["width_abs_80"] for c in sub)} | ({"50": median(c["width_abs_50"] for c in sub)} if have50 else {})
        w_rel = {"80": r3(median(c["width_rel_80"] for c in sub))} | ({"50": r3(median(c["width_rel_50"] for c in sub))} if have50 else {})
        src = "validation/calibration_card.json" + ("; validation/retrocasts/<case>/quantiles.json" if have50 else "")
        return _row("retrocast (tuning)", "case window", by, src, n, n, c80, c50, ci[0], ci[1] if have50 else None, w_abs, w_rel,
                    gating=gating, status50=None if have50 else NYM,
                    note="tuning cases (in-sample: designers saw outcomes); "
                         + ("50% = p25-p75 from the full quantiles regenerated from each pre-registration's pinned code and seed "
                            "(E-108, D-146; p10/p50/p90 reproduce the registered range exactly)" if have50 else
                            "only p10/p50/p90 saved for some case, so 50% coverage is not yet measurable")
                         + f"; the earlier indicative 50% from the interpolated PIT: {r3(pit50)}; cluster interval by state over cases")

    rows = [agg(cases, "all")]  # reported, not gating: tuning cases are in-sample (Paul: tuning and fresh kept separate)
    for key in ("scenario", "level"):
        for v in sorted({c[key] for c in cases}):
            rows.append(agg([c for c in cases if c[key] == v], f"{key}: {v}"))
    return rows, cases


def eval_rows(ev: dict) -> list[dict]:
    """D-207 reporting rows (not gating): coverage and WIS by horizon, county size, county type and cycle phase, from
    validation/experiments/d207/eval_breakdowns.json (Washington, North Carolina, Michigan and Montana excluded, D-157)."""
    names = {"horizon": "horizon", "county_size": "county size (permits in the five years before the start year)",
             "county_type": "county type", "cycle_phase": "cycle phase"}
    return [{"breakdown": names[d], "bin": r["bin"], **{k: v for k, v in r.items() if k != "bin"}, "status": REPORTED,
             "standards": coverage_standards("county", {"80": r["coverage_80"], "50": r["coverage_50"]}, {"80": r["ci95_80"], "50": r["ci95_50"]},
                                             {"rows": r["n_obs"], "clusters": r["n_independent_cases_states"], "origins": E058_ORIGINS})}
            for d, rows in ev["breakdowns"].items() for r in rows]


E058_ORIGINS = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]  # the E-058 held-out start years (validation/baseline_humming_rows.json settings)


def row_origins(r: dict, hr_roll: dict, hr: dict) -> list[int] | None:
    """D-271: the start years behind a coverage row, where the source records them (None otherwise)."""
    one = r["breakdown"].removeprefix("origin: ")
    if r["source"] in (SRC_ROLLING, SRC_OLD):
        return [int(one)] if one.isdigit() else list((hr_roll if r["source"] == SRC_ROLLING else hr)["settings"]["origins"])
    if r["source"].startswith(E159):
        return list(range(2010, 2021))
    return None


def criterion_1(hr, lots, rel, e056, card, fresh, locked, cq, ev) -> dict:
    # G0 follow-up (D-206, E-157): the origin-safe (rolling-origin) back-test sets the status; the all-origin figure, whose
    # 2010-2014 widths use later outcomes, is shown beside it and does not gate.
    hr_roll = _load(ROLLING_ROWS)
    if hr_roll["main_output_sha256"] != _sha(ROLLING_MAIN):
        raise SystemExit(f"{ROLLING_ROWS} was not written with the committed {ROLLING_MAIN}: re-run the rolling benchmark command (cli/baseline-backtest.ts --loo-rolling)")
    bt_rows, plot = backtest_rows(hr_roll, SRC_ROLLING, gate=True)
    old_rows, _ = backtest_rows(hr, SRC_OLD, gate=False)
    bt_rows = bt_rows + [r for r in old_rows if r["horizon"] == "five-year total" and r["breakdown"] == "all"]
    bt_rows = bt_rows + state_row_context(bt_rows)
    retro, cases = retro_rows(card)
    fresh_ids = [c["id"] for c in fresh["cases"]]
    scored = [i for i in fresh_ids if (V / f"retrocasts/{i}/score.json").exists()]
    if scored and len(scored) == len(fresh_ids):  # D-281: both scored once at model-freeze-3; coverage from the recorded scores
        sc = [_load(f"validation/retrocasts/{i}/score.json") for i in fresh_ids]
        inside = "; ".join(f"{i}: {'inside' if s['inside_80pct'] else 'outside'} its 80% range, {'inside' if s['inside_50pct'] else 'outside'} its 50% range"
                           for i, s in zip(fresh_ids, sc))
        fresh_row = _row("retrocast (fresh)", "case window", "Raleigh, Grand Rapids", "validation/retrocasts/<case>/score.json", len(scored),
                         len(scored), sum(bool(s["inside_80pct"]) for s in sc) / len(sc), sum(bool(s["inside_50pct"]) for s in sc) / len(sc),
                         gating=True, note=f"scored once each at model-freeze-3 (D-281): {inside}; two cases only, so each coverage is one of 0, 0.5 or 1")
    else:
        fresh_row = _row("retrocast (fresh)", "case window", "Raleigh, Grand Rapids", "validation/retrocasts/fresh_cases.json", len(scored),
                         len(scored), None, None, gating=True, status80=NYM, status50=NYM,
                         note="not yet scored: pre-registered from the freeze candidate in Stage E (D-078); outcomes sealed")
    lt = card.get("locked_test_set") or {}
    if lt.get("adu_uptake"):  # D-282: scored once at model-freeze-3; the registered rule is a ratio band, not a range coverage
        locked_row = _row("locked test set", "-", "locked test set: scored once at model-freeze-3 (D-282)", "validation/calibration_card.json (locked_test_set)",
                          None, None, None, None, gating=False, status80=NYM, status50=NYM,
                          note=f"locked ADU set: {lt['adu_uptake']['result']}; other families: {lt.get('other_families', '')}; "
                               "no range-coverage rule is registered for the locked set, so it does not set this criterion")
    else:
        locked_row = _row("locked test set", "-", "locked test set: not yet scored (D-057, D-082)", "validation/locked_test_set.json", None, None,
                          None, None, gating=True, status80=NYM, status50=NYM,
                          note=f"{sum(len(v) for v in locked['locked'].values())} locked units listed; outcomes never read; scored once by make final-accuracy")
    rows = bt_rows + [city_backtest_row(e056, cq)] + loo_rows(lots) + release_rows(rel) + retro + [fresh_row, locked_row]
    for r in rows:  # D-243: both standards beside the status as scored
        if r["coverage_80"] is not None or r["coverage_50"] is not None:
            r["standards"] = coverage_standards(r["level"], {"80": r["coverage_80"], "50": r["coverage_50"]}, {"80": r["ci95_80"], "50": r["ci95_50"]},
                                                {"rows": r["n_obs"], "clusters": r["n_independent_cases"], "origins": row_origins(r, hr_roll, hr)})
    gates = lambda r, k: r["gating"] if k == "80" else r["gating_50"]
    st = roll_up([r["status_" + k] for r in rows for k in ("80", "50") if gates(r, k)])
    misses = [f"{r['level']} {r['breakdown']}: {k} {r['coverage_' + k]} (gap {r['gap_' + k]:+})" for r in rows for k in ("80", "50")
              if gates(r, k) and r["status_" + k] == NOT_MET]
    unmeasured = sorted({f"{r['level']} {r['breakdown']} {k}%" for r in rows for k in ("80", "50") if gates(r, k) and r["status_" + k] == NYM})
    head = "; ".join(f"{r['level']} five-year 80%: {cov_txt(r['coverage_80'], '80')} [{std_short(r['standards'])}]" for r in bt_rows if r["gating"])
    return {
        "id": 1, "name": "Calibration", "target": "80% ranges cover 70-90% and 50% ranges cover 40-60% on held-out counties, held-out states and retrocasts",
        "status": st, "summary": head + "; " + ("; ".join(misses) if misses else "all gating rows inside their bands"),
        "not_yet_measurable": unmeasured,
        "definitions": {
            "central_range": "L% range = draws' quantiles (1 - L)/2 and (1 + L)/2; 80% = p10-p90 as published, 50% = p25-p75 from the same draws",
            "pit": "(draws below the actual + half the draws equal to it) / draws; retrocasts: the published interpolated PIT from p10/p50/p90; city back-test: share of the pooled errors below the actual",
            "ci": f"state-cluster bootstrap, {REPS} replicates, seed {SEED}, 2.5th-97.5th percentiles",
            "independent_cases": "distinct states (back-test and lot checks; the bootstrap clusters), distinct cities (city back-test) or distinct cases (retrocasts); back-test rows also give the state x start-year folds, which are not independent (origins 2010-2014 have overlapping five-year windows)",
            "width": "median of p90 - p10 (80%) and p75 - p25 (50%) in units; relative = width / max(1, p50)",
            "gating": "rows marked gating set the status; the rest are breakdowns, each shown against the same bands; the city back-test's 50% coverage (measurable since E-108) is reported and does not gate (D-146)",
            "held_out_only": "back-test status: origins 2016, 2018 and 2019 with rolling-origin widths (only outcomes observed by each origin; G0, D-206); the all-origin row, whose 2010-2014 widths use later outcomes, is shown beside it; lot checks hold out the unit; releases: eight held-out states pooled (FL, OH, MN, AZ leave-one-state-out; VT, NE, OK, NM never in the fit), D-188; the tuning retrocasts are in-sample (designers saw their outcomes), so they are shown separately and do not set the status; the fresh retrocasts set it once scored",
        },
        "standards": STANDARDS_NOTE,
        "rows": rows, "retrocast_cases": cases, "plot": plot,
        "leak_free_origins": leak_free_coverage(),
        "eval_breakdowns": {"decision": "D-207", "gating": False, "source": EVAL, "wis_definition": ev["wis_definition"], "rows_basis": ev["rows"],
                            "excluded": ev["excluded_rule"], "ci": ev["ci"], "rows": eval_rows(ev)},
    }


def leak_free_coverage() -> dict:
    """County 80% coverage of the baseline back-test on the origins whose --loo width pools hold only earlier origins'
    outcomes (pool origin + 5 <= origin, read from the benchmark table's own pool record), beside the all-origin figure.
    Not "leakage removed": the other origins cannot be scored leak-free (no earlier calibration rows), and the central
    settings (start level, damping, anchor) were chosen with every origin in view (G0 item 4, D-206, E-157)."""
    bb = json.loads((V / "baseline_benchmarks.json").read_text())
    bo, pools = bb["by_origin"], bb["settings"]["pools"]
    lf = [o for o in bo if pools.get(o) and all(int(x) + 5 <= int(o) for x in pools[o]["origins"])]
    num = sum(bo[o]["forecasters"]["model"]["coverage_80"] * bo[o]["counties"] for o in lf)
    den = sum(bo[o]["counties"] for o in lf)
    alln = sum(v["counties"] for v in bo.values())
    allc = sum(v["forecasters"]["model"]["coverage_80"] * v["counties"] for v in bo.values()) / alln
    return {"origins": lf, "coverage_80": round(num / den, 3) if den else None, "county_rows": den,
            "all_origins_coverage_80": round(allc, 3), "target": "80% (band 70-90)",
            "note": "the other origins take widths from later origins' errors (non-overlapping pools) and cannot be scored leak-free; "
                    "the gap mixes origin effects with that, so it is not an error removed; central settings were tuned with every origin in view"}


# --------------------------------------------------------------------------- criteria 2-8


def criterion_2(bb, hr, card) -> dict:
    parts = []
    verdicts = []
    m = bb["all"]["forecasters"]["model"]["interval_score_80"]
    for b, x in bb["all"]["vs_model"].items():
        isc = x["interval_score_80"]
        st = MET if isc["verdict"] == "beats" else NOT_MET
        verdicts.append(f"{isc['verdict']} {b}")
        parts.append({"part": f"county interval score (80%, log units) vs {b}", "status": st, "model": m,
                      "benchmark": bb["all"]["forecasters"][b]["interval_score_80"], "model_minus_benchmark": round(-isc["benchmark_minus_model"], 4),
                      "se_clustered_by_state": isc["se_clustered_by_state"], "verdict_E058": isc["verdict"],
                      "gap": None if st == MET else f"needs a difference beyond 1.96 SE ({isc['se_clustered_by_state']}) in the model's favour",
                      **({"note": "equals last1: the builder rule is not triggered on any scored start year (E-138)"}
                         if b == BUILDER and bb["all"]["forecasters"][b] == bb["all"]["forecasters"].get("last1") else {})})
    S = [dict(zip(hr["state_columns"], r)) for r in hr["state_rows"]]

    def isl(a, lo, hi, alpha=0.2):
        a, lo, hi = math.log1p(a), math.log1p(lo), math.log1p(hi)
        return (hi - lo) + 2 / alpha * max(0, lo - a) + 2 / alpha * max(0, a - hi)
    parts.append({"part": "state interval score vs benchmarks", "status": NYM, "model": r3(sum(isl(r["a"], r["p10"], r["p90"]) for r in S) / len(S)),
                  "reason": "the benchmarks have county ranges only; a state range for them needs a dependence assumption between counties that is not defined"})
    beat = 0
    tested = []
    for r in card["retrocasts"]:
        nr = r.get("no_reform_comparator", {})
        bench = (nr.get("last5_average_x_years") or {}).get("interval_score_80_as_point") if isinstance(nr.get("last5_average_x_years"), dict) else None
        bench = bench or nr.get("interval_score_80_last5_average_x2") or nr.get("interval_score_80")
        mod = r["proper_scores"]["interval_score_80"]
        if bench is None:
            raise SystemExit(f"{r['case']}: no simple-benchmark interval score in validation/calibration_card.json")
        tested.append({"case": r["case"], "model": mod, "simple_benchmark": bench, "model_better": mod < bench})
        beat += mod < bench
    parts.append({"part": "retrocast interval score vs the case's simple benchmark (tuning cases)", "status": MET if beat == len(tested) else NOT_MET,
                  "value": f"{beat} of {len(tested)}", "cases": tested, "gap": None if beat == len(tested) else f"{len(tested) - beat} cases lose"})
    widths = {k: {"median_width_abs": c["median_width_abs"], "median_width_rel": c["median_width_rel"], "n": c["n"]}
              for k, c in hr["cells"].items() if k.endswith("|all") or "type=" in k}
    parts.append({"part": "range widths by level", "status": REPORTED, "widths": widths,
                  "retrocast_width_ratio_p90_p10": {r["case"]: r["proper_scores"]["width_ratio_p90_p10"] for r in card["retrocasts"]}})
    return {"id": 2, "name": "Sharpness", "target": "proper interval scores beat the simple benchmarks; widths reported by level",
            "status": roll_up([p["status"] for p in parts]), "parts": parts,
            "summary": "county 80% interval score " + ", ".join(verdicts)
                       + f"; retrocasts beat their simple benchmark in {beat} of {len(tested)}"}


def criterion_3(bb, hr) -> dict:
    """Skill against the best simple benchmark per level (D-146, amending D-143; Paul, 2026-10-17): at state level the
    simple benchmark that scores best there (today last1, "last year"), at county level the 3-year average (last3).
    The best by data is reported at both levels. D-178 (E-138): the builder-rule benchmark, when the benchmark table
    carries it, joins the state-level set and replaces last3 at county level if it scores better there by data."""
    fc = bb["all"]["forecasters"]
    bench = {k: v["mean_abs_log_error"] for k, v in fc.items() if k != "model"}
    county_best = min(bench, key=bench.get)
    named = COUNTY_BENCHMARK
    # D-178: at county level the builder rule replaces last3 as the comparator if it scores better there by data.
    # Compared on the unrounded-to-4-decimals paired differences (the forecaster MAEs are rounded to 3 decimals).
    vsm = bb["all"]["vs_model"]
    if BUILDER in bench and vsm[BUILDER]["mean_abs_log_error"]["benchmark_minus_model"] < vsm[COUNTY_BENCHMARK]["mean_abs_log_error"]["benchmark_minus_model"]:
        named = BUILDER
    x = bb["all"]["vs_model"][named]["mean_abs_log_error"]
    diff = -x["benchmark_minus_model"]
    se = x["se_clustered_by_state"]
    c_status = MET if diff <= 1.96 * se else NOT_MET  # "at least tie": not worse beyond the E-058 tie band
    county = {"part": f"county level, model minus {named} (mean absolute log error)", "status": c_status, "benchmark_name": named,
              "model": fc["model"]["mean_abs_log_error"],
              "benchmark": fc[named]["mean_abs_log_error"], "model_minus_benchmark": round(diff, 4), "se_clustered_by_state": se,
              "bootstrap_ci95_benchmark_minus_model": x["bootstrap_ci95"], "verdict_E058": x["verdict"],
              "best_benchmark_by_data": county_best,
              **({"comparator_rule": "last3 (D-146) unless the builder rule has the lower county mean absolute log error, then the builder rule (D-178)",
                  "builder_rule": {"mean_abs_log_error": fc[BUILDER]["mean_abs_log_error"],
                                   "model_minus_benchmark": round(-bb["all"]["vs_model"][BUILDER]["mean_abs_log_error"]["benchmark_minus_model"], 4),
                                   "se_clustered_by_state": bb["all"]["vs_model"][BUILDER]["mean_abs_log_error"]["se_clustered_by_state"],
                                   "verdict_E058": bb["all"]["vs_model"][BUILDER]["mean_abs_log_error"]["verdict"]}} if BUILDER in fc else {}),
              "gap": None if c_status == MET else f"model worse by {round(diff / se, 1)} SE; needs at most a tie (|difference| within 1.96 SE)",
              "standards": {"as_scored": f"{c_status}: not worse beyond the E-058 tie band (1.96 SE; D-146)",
                            "D-211": "no D-211 margin for mean absolute log error (D-211 sets bias, coverage and interval-score margins)",
                            "protocol_v2": V2_NOT_DECLARED}}
    S = [dict(zip(hr["state_columns"], r)) for r in hr["state_rows"]]
    le = lambda a, e: abs(math.log((a + 1) / (e + 1)))
    groups = [r["s"] for r in S]
    benches = STATE_BENCHMARKS + ([BUILDER] if BUILDER in hr["state_columns"] else [])  # D-178
    mae = {f: sum(le(r["a"], r[f]) for r in S) / len(S) for f in ["p50", *benches]}
    state_best = min(benches, key=mae.get)  # D-146: the state level is scored against its best simple benchmark
    vs = {}
    for b in benches:
        d = [le(r["a"], r["p50"]) - le(r["a"], r[b]) for r in S]
        vs[b] = cluster_mean_se(d, groups, f"skill|{b}")
    s = vs[state_best]
    s_status = MET if -s["mean"] > s["se"] else NOT_MET
    state = {"part": f"state level, model minus {state_best} (mean absolute log error, state five-year totals)", "status": s_status,
             "benchmark_name": state_best, "benchmark_rule": "the simple benchmark with the lowest error at state level (D-146)",
             "ruling_benchmark": STATE_RULING, "best_by_data_differs_from_ruling": state_best != STATE_RULING,
             "model": round(mae["p50"], 4), "benchmark": round(mae[state_best], 4), "model_minus_benchmark": s["mean"], "se_state_bootstrap": s["se"],
             "ci95": s["ci95"], "n_state_origins": s["n"], "states": s["states"], "best_benchmark_by_data": state_best,
             "every_benchmark": {b: {"mean_abs_log_error": round(mae[b], 4), "model_minus_benchmark": vs[b]["mean"], "se": vs[b]["se"]} for b in benches},
             "gap": None if s_status == MET else "needs the model better by more than one SE",
             "standards": {"as_scored": f"{s_status}: better than the benchmark by more than one SE (D-146)",
                           "D-211": "no D-211 margin for mean absolute log error (D-211 sets bias, coverage and interval-score margins)",
                           "protocol_v2": V2_NOT_DECLARED}}
    return {"id": 3, "name": "Skill",
            "target": f"beat the best simple benchmark at state level ({state_best}, the best there by data) by more than one SE; "
                      + (f"at least tie the 3-year average ({named}) at county level (D-146)" if named == COUNTY_BENCHMARK
                         else f"at least tie the builder rule ({named}), better there by data than the 3-year average, at county level (D-146, D-178)"),
            "status": roll_up([county["status"], state["status"]]), "best_benchmark": {"state": state_best, "county": named}, "parts": [state, county],
            "summary": f"state: model - {state_best} = {s['mean']:+.4f} (SE {s['se']})"
                       + (f" [best by data differs from the ruling's {STATE_RULING}: review]" if state_best != STATE_RULING else "")
                       + f"; county: model - {named} = {diff:+.4f} (SE {se}, {x['verdict']}) [D-211: no margin for this score; {V2_NOT_DECLARED}]"}


def cycle_rows(cyc: dict) -> list[dict]:
    """E-108b (D-146): bias by phase of the housing cycle (reported, not gating; the status stays on the E-058 basis)."""
    out = []
    for w, x in cyc["windows"].items():
        for k in ("overall", "rural", "suburban", "urban"):
            v = x[k]
            out.append({"window": w, "label": x["label"], "breakdown": k, "start_years": x["start_years"],
                        "median_signed_log_error": v["median_signed_log_error"], "ci95_state_cluster": v["ci95_state_cluster"],
                        "n_rows": v["n_rows"], "n_independent_cases_states": v["n_states"], "n_folds": v["n_folds"],
                        "inside_10pct": in_bias(v["median_signed_log_error"])})
    return out


def criterion_4(bb, lots, sigma, cyc) -> dict:
    parts = []
    m = bb["all"]["forecasters"]["model"]["bias_median_signed"]
    bt = {"overall": m} | {k: v["forecasters"]["model"]["bias_median_signed"] for k, v in bb["by_type"].items()}
    for k, v in bt.items():
        st = MET if in_bias(v) else NOT_MET
        parts.append({"part": f"baseline five-year county totals, {k}", "status": st, "median_signed_log_error": v,
                      "actual_above_model_pct": round(100 * (math.exp(v) - 1), 1), "model_below_actual_pct": round(100 * (1 - math.exp(-v)), 1), "gap": bias_gap(v)})
    parts.append({"part": "baseline state five-year totals (reported)", "status": REPORTED, "median_signed_log_error": bb["statewide"]["bias_median_signed"]})
    for cls in ("rural", "suburban", "urban"):
        v = median(e["error"] for e in lots["lot_count"]["errors"] if e["class"] == cls)
        parts.append({"part": f"eligible lots (hide-one-county), {cls}", "status": MET if in_bias(v) else NOT_MET, "median_signed_log_error": r3(v),
                      "gap": bias_gap(v)})
    for k, x in sigma["hide_one_county"]["by_class"].items():
        v = x["median_log_error"]
        parts.append({"part": f"ADU uptake (California, hide-one-county), {k}", "status": MET if in_bias(v) else NOT_MET,
                      "median_signed_log_error": v, "gap": bias_gap(v)})
    return {"id": 4, "name": "Bias", "target": "median signed error within ±10% (log error from ln 0.9 = -0.105 to ln 1.1 = +0.095; + = model too low) overall and for every county type (rural / suburban / urban density classes)",
            "status": roll_up([p["status"] for p in parts]), "parts": parts,
            "cycle": {"source": "validation/baseline_cycle_bias.json", "gating": False, "phases": cyc["phases"], "phase_note": cyc["phase_note"],
                      "error": cyc["error"], "rows": cycle_rows(cyc)},
            "statement": cyc["statement"],
            "disclosure": cycle_bias.disclosure(cyc),
            "summary": "baseline " + ", ".join(f"{k} {v:+.3f}" for k, v in bt.items()) + " (+ = model too low); over the cycle (reported): "
                       + ", ".join(f"{w.replace('_', ' ')} {cyc['windows'][w]['overall']['median_signed_log_error']:+.3f}" for w in ("full_cycle", "bust", "expansion"))}


def criterion_5(card, e107) -> dict:
    conclusive = [r["row"] for r in e107_rows(e107) if r["label"] == "estimated effect"]
    if conclusive:
        raise SystemExit(f"E-107 has conclusive estimates ({conclusive}): compare the model with them in criterion 5 before reporting (pipeline/humming.py)")
    n107 = sum(1 for r in e107_rows(e107) if r["in_rule"])  # rule pools and cases (the reported all-six pool left out)
    rows = []
    for r in card["retrocasts"]:
        ref, what = NO_REFORM[r["case"]]
        ee = r.get("effect_estimation")
        label = ee.get("label") if isinstance(ee, dict) else str(ee).split(" (")[0].split(":")[0].split(" —")[0]
        rows.append({"case": r["case"], "model_direction": "up (reform adds homes)",
                     "descriptive_direction": "up" if r["actual"] > ref else "down", "actual": r["actual"], "no_reform_reference": ref, "reference": what,
                     "effect_gate_D084": label, "conclusive": False,
                     "agrees_descriptively": r["actual"] > ref})
    lit = []
    for t in card["literature_benchmarks"]["scored"]:
        ci = (t.get("paper") or {}).get("ci95")
        inside = t.get("inside_ci") if ci else None
        lit.append({"test": t["test"], "direction": t.get("direction"), "published_interval": ci, "inside": inside if ci else None,
                    "note": t.get("summary")})
    with_ci = [x for x in lit if x["published_interval"] and not (x["published_interval"][0] <= 0 <= x["published_interval"][1])]
    null_ci = [x["test"] for x in lit if x["published_interval"] and x not in with_ci]
    inside = sum(bool(x["inside"]) for x in with_ci)
    dis = [x["case"] for x in rows if not x["agrees_descriptively"]]
    parts = [
        {"part": "direction in every scored retrocast", "status": NYM,
         "reason": f"no retrocast effect estimate passes the D-084 gate (single-case estimates all inconclusive, New Hampshire not run; E-107 pooled and per-case county estimates: 0 of {n107} pass), so the true direction cannot be attributed",
         "descriptive": f"actual vs the no-reform reference agrees with the model's direction in {len(rows) - len(dis)} of {len(rows)} (unattributed); against: {', '.join(dis) or 'none'}"},
        {"part": "inside every conclusive causal estimate", "status": MET if with_ci and inside == len(with_ci) else NYM,
         "value": f"{inside} of {len(with_ci)} conclusive estimates (retrocasts: 0 pass the D-084 gate, single-case or E-107 pooled; literature intervals that contain zero are not conclusive: {', '.join(null_ci) or 'none'})",
         "reason": None if with_ci else "no conclusive causal estimate exists yet",
         "note": "T2 (Chicago TOD): the model's median lies inside the paper's null interval, which is about 130 times the median: consistent, but not a conclusive estimate"},
    ]
    return {"id": 5, "name": "Reform effects", "target": "correct direction in every scored case, and inside the interval of every conclusive causal estimate",
            "status": roll_up([p["status"] for p in parts]), "parts": parts, "retrocasts": rows, "literature": lit,
            "summary": parts[0]["descriptive"] + "; " + parts[1]["value"]}


def criterion_6(fresh) -> dict:
    cases = []
    for c in fresh["cases"]:
        folder = V / f"retrocasts/{c['id']}"
        cases.append({"case": c["id"], "status_text": c.get("status"), "prereg_exists": (folder / "prereg.json").exists(),
                      "score_exists": (folder / "score.json").exists()})
    target = "Raleigh and Grand Rapids pass their pre-registered rules (D-083)"
    if any(c["score_exists"] for c in cases):  # D-281: the D-083 verdicts, as they fell (protocol v2 beside, report only)
        for c in cases:
            if c["score_exists"]:
                sc = json.loads((V / f"retrocasts/{c['case']}/score.json").read_text())
                c["verdict"] = sc["fresh_rule"]["verdict"]
                c["failed_checks"] = sorted(k for k, ok in sc["fresh_rule"]["checks"].items() if not ok)
                eff = V / f"retrocasts/{c['case']}/effect_estimation.json"
                c["effect"] = json.loads(eff.read_text())["result_label"] if eff.exists() else "not estimated"
        if not all(c["score_exists"] for c in cases):
            return {"id": 6, "name": "Blind tests", "target": target, "status": NYM, "cases": cases,
                    "reason": "one fresh case scored, the other not yet", "summary": "; ".join(f"{c['case']}: {c.get('verdict', 'not scored')}" for c in cases)}
        passed = all(c["verdict"] == "pass" for c in cases)
        return {"id": 6, "name": "Blind tests", "target": target, "status": MET if passed else NOT_MET, "cases": cases,
                "reason": None if passed else "scored once each at model-freeze-3 (D-281): " + "; ".join(
                    f"{c['case']} {c['verdict']} ({', '.join(c['failed_checks']) or 'no check failed'})" for c in cases),
                "summary": "; ".join(f"{c['case']}: {c['verdict']} (effect estimate: {c['effect']})" for c in cases)}
    st = NYM
    return {"id": 6, "name": "Blind tests", "target": target, "status": st, "cases": cases,
            "reason": "not yet scored: pre-registration from the freeze candidate pending (Stage E, D-078); outcomes sealed",
            "summary": "Raleigh and Grand Rapids not pre-registered or scored"}


POWER_BASIS = "placebo-distribution MDE (governing; diagnostic MDE shown beside it; Paul, 2026-10-18)"


def criterion_7(sobol, stress, e107, power) -> dict:
    plac = []  # single-case D-084 placebos (reported, superseded as the criterion input by E-107)
    for case in RETRO:
        f = V / f"retrocasts/{case}/effect_estimation.json"
        if not f.exists():
            plac.append({"case": case, "status": "not run", "reason": "no untreated comparison exists (statewide law)"})
            continue
        d = json.loads(f.read_text())
        ps = {vn: {"synthetic_p": v["conditions"]["c_placebo_rank"]["synthetic_p"], "did_p": v["conditions"]["c_placebo_rank"]["did_p"]}
              for vn, v in d["variants"].items()}
        t = d.get("synthetic_placebo_time")
        plac.append({"case": case, "placebo_rank_p": ps, "passes_D084_c": all(v["conditions"]["c_placebo_rank"]["pass"] for v in d["variants"].values()),
                     "fake_date": None if not t else {"year": t["fake_reform"], "exceeds_treated": t["exceeds_treated"]}})
    run = [p for p in plac if "passes_D084_c" in p]
    ok = sum(p["passes_D084_c"] for p in run)
    rows = e107_rows(e107)
    pools = [r for r in rows if r["kind"] == "pool" and r["in_rule"]]
    cases = [r for r in rows if r["kind"] == "case"]
    n_sep_pools, n_sep_cases = sum(r["separates"] for r in pools), sum(r["separates"] for r in cases)
    seeds = []
    for s, v in sobol["states"].items():
        for sc, c in v["scenarios"].items():
            for k, a in c["configurations"].items():
                seeds.append({"state": s, "scenario": sc, "configuration": k, "top3_stable": a["top3_stable_across_seeds"], "same_order": a["top3_same_order"]})
    stable = sum(x["top3_stable"] for x in seeds)
    # Power is decided on the placebo-distribution MDE; the diagnostic MDE (E-107 diagnosis) is shown beside it in every
    # row (Paul, 2026-10-18: "the stricter placebo-distribution measure governs, with the diagnostic measure shown beside it").
    prow = [dict(r, powered=r["expected_over_mde_placebo"] >= 1, powered_diagnostic=r["expected_over_mde"] >= 1,
                 powered_basis=POWER_BASIS) for r in power["rows"]]
    rule = [r for r in prow if r["in_rule"]]
    powered = [r for r in rule if r["powered"]]
    powered_diag = [r for r in rule if r["powered_diagnostic"]]
    c_met = all(r["separates"] for r in powered)
    uncentred = [r["row"] for r in rule if not r["centred"]]
    ncase = sum(1 for r in prow if r["kind"] == "case")

    def under(key: str, name: str) -> str:
        u = [r[key] for r in prow if r["kind"] == "case" and r[key] < 1]
        return f"{round(100 * min(u))}–{round(100 * max(u))}% of the {name} in {len(u)} of {ncase} cases" if u else f"at least the {name} in every case"
    flags = [f"Portland (Multnomah): negative measured change, inconclusive under the placebo-based test (expected / MDE "
             f"{r['expected_over_mde_placebo']:.2f} on the placebo-distribution measure, {r['expected_over_mde']:.2f} on the diagnostic measure; "
             "limit 33, E-074 missing-middle hold)"
             for r in rule if r["row"] == "portland_rip_2020" and r["effect_share"] < 0 and not r["separates"] and not r["powered"]]
    parts = [
        {"part": "(a) no spurious effects: placebo effects centred near zero (E-108c)", "status": MET if power["a_met"] else NOT_MET,
         "value": f"{len(rule) - len(uncentred)} of {len(rule)} in-rule pools and cases centred (median placebo effect's 90% interval contains 0, "
                  f"or |median| <= 0.05 of the pre-period level, both variants)",
         "gap": None if power["a_met"] else "not centred: " + ", ".join(
             f"{r['row']} (placebo median {r['centring']['main']['median']:+.3f})" for r in rule if not r["centred"])
             + (" (placebo medians below zero: the placebo design itself leans negative there)"
                if all(r["centring"]["main"]["median"] < 0 for r in rule if not r["centred"]) else "")},
        {"part": "(b) minimum detectable effect reported for every pool and case (E-108c)", "status": REPORTED,
         "value": "expected / MDE, placebo-distribution (governing) / diagnostic: "
                  + ", ".join(f"{r['row']} {r['expected_over_mde_placebo']:.2f} / {r['expected_over_mde']:.2f}" for r in prow),
         "power": prow},
        {"part": "(c) separation where powered (expected effect >= placebo-distribution MDE; diagnostic MDE shown beside it)",
         "status": MET if c_met else NOT_MET,
         "value": (f"powered (placebo-distribution MDE): {', '.join(r['row'] for r in powered)}; separates: "
                   f"{', '.join(r['row'] for r in powered if r['separates']) or 'none'}" if powered
                   else "no row is powered on the placebo-distribution MDE (met vacuously)")
                  + (f". Diagnostic MDE (shown beside it, not governing): powered {', '.join(r['row'] for r in powered_diag)}; separates: "
                     f"{', '.join(r['row'] for r in powered_diag if r['separates']) or 'none'}" if powered_diag
                     else ". Diagnostic MDE (shown beside it, not governing): no row powered"),
         "flags": flags,
         "gap": None if c_met else "powered rows that do not separate: " + ", ".join(r["row"] for r in powered if not r["separates"])},
        {"part": "original rule (D-143, D-147): placebos separate in every pool and case (reported, superseded by E-108c)", "status": REPORTED,
         "value": (f"original rule: {'met' if n_sep_pools == len(pools) and n_sep_cases == len(cases) else 'not met'}"
                   + f", underpowered (expected effects {under('expected_over_mde_placebo', 'placebo-distribution MDE')}; "
                     f"{under('expected_over_mde', 'diagnostic MDE')}). ")
                  + 
                  f"E-107: placebos separate from the real effect in {n_sep_pools} of {len(pools)} reform-type pools and {n_sep_cases} of {len(cases)} cases "
                  "(two-sided permutation p <= 0.10 across placebo units and dates, outside the placebo 90% band, both variants). Explanation: where the "
                  "model's own expected effect is below the minimum detectable effect, even a correct model could not separate from the placebos, "
                  "so the original rule could not be met by those cases whatever the model's quality (E-107 diagnosis)",
         "e107": rows},
        {"part": "single-case placebos, D-084 (c) (reported; superseded by E-107)", "status": REPORTED,
         "value": f"placebo effects as large as the real one in {len(run) - ok} of {len(run)} cases (D-084 (c) needs rank p <= 0.10); "
                  f"fake-date placebo exceeds the treated in {sum(bool(p['fake_date'] and p['fake_date']['exceeds_treated']) for p in run)}",
         "cases": plac},
        {"part": "top-3 drivers stable across two seeds (Sobol, parking and fees, PA and NH)", "status": MET if stable == len(seeds) else NOT_MET,
         "value": f"{stable} of {len(seeds)} state x scenario x configuration panels", "panels": seeds},
        {"part": "driver stability for the baseline, ADU, missing middle, TOD and the levers", "status": NYM,
         "reason": "only parking and fees have a two-seed Sobol panel; the tornado panel for the other scenarios is run at one seed. Needs the "
                   "tornado (or Sobol) panel at a second seed for each scenario"},
        {"part": "stress tests (reported)", "status": REPORTED, "value": f"{stress['passed']} of {stress['total']}"},
    ]
    return {"id": 7, "name": "Robustness",
            "target": "(a) placebo effects centred near zero; (b) every case and pool reports its minimum detectable effect, the placebo-distribution "
                      "MDE governing with the diagnostic MDE beside it; (c) separation from the placebos where the expected effect is at least the "
                      "placebo-distribution MDE; and the top drivers stable across seeds (E-108c, amending D-143 and D-147; Paul, 2026-10-18)",
            "status": roll_up([p["status"] for p in parts]), "parts": parts,
            "summary": f"(a) centred {len(rule) - len(uncentred)} of {len(rule)}; (c) powered on the placebo-distribution MDE "
                       f"{', '.join(r['row'] for r in powered) or 'none'}, separating {sum(r['separates'] for r in powered)} "
                       f"(diagnostic MDE: {', '.join(r['row'] for r in powered_diag) or 'none'}); original rule not met, underpowered; seeds "
                       + parts[5]["value"]}


def e107_rows(e107) -> list[dict]:
    """E-107 rows: per pool and per case, main-variant effect (share of the pre-period level) and 90% interval, the
    permutation p in both variants, separation (both variants) and the D-084 label."""
    out = []
    for name, p in e107["pools"].items():
        m, a = p["variants"]["main"]["sc"], p["variants"]["anticipation_free"]["sc"]
        out.append({"kind": "pool", "row": name, "in_rule": p["in_rule"], "cases": p["cases"], "effect_share": m["effect_share"],
                    "ci_90_share": m["ci_90_share"], "p_main": m["placebo"]["p"], "p_anticipation_free": a["placebo"]["p"],
                    "separates": p["verdict"]["separates"], "label": p["verdict"]["label"]})
    for c, x in e107["cases"].items():
        m, a = x["variants"]["main"]["sc"], x["variants"]["anticipation_free"]["sc"]
        out.append({"kind": "case", "row": c, "in_rule": True, "effect_share": m["effect_share"], "ci_90_share": m["ci_90_share"],
                    "p_main": m["placebo"]["p"], "p_anticipation_free": a["placebo"]["p"], "separates": x["verdict"]["separates"],
                    "label": x["verdict"]["label"]})
    return out


def criterion_8() -> dict:
    rows = [lever_row(lever, f, yaml.safe_load((ROOT / f"levers/{f}.yaml").read_text()))
            for lever, files in P1_LEVERS.items() for f in files]
    bad = [r["file"].split("/")[-1][:-5] + f" ({r['gap']})" for r in rows if r["status"] == NOT_MET]
    scored = [r for r in rows if r["status"] != EXEMPT]
    ex = [f"{r['file'].split('/')[-1][:-5]} ({r['bias_direction']}, {r['evidence_grade']})" for r in rows if r["status"] == EXEMPT]
    return {"id": 8, "name": "Levers", "target": "every modeled P1 lever passes an out-of-sample check, or is graded limited with its bias direction stated (over or under; 'unknown' is not a direction). Levers: every P1 lever in the catalog (Paul's six, freeze criterion 6 levers 1-5 plus office conversion, and the other P1 entries; D-145). A P1 lever the model does not represent (status not_modeled) is listed with its bias direction and grade but is exempt from pass or fail (Paul, 2026-10-17; D-143, D-145 amended)",
            "p1_files_not_scored_here": sorted(f.stem for f in (ROOT / "levers").glob("*.yaml") if (yaml.safe_load(f.read_text()) or {}).get("priority") == "P1"
                                               and f.stem not in {x for fs in P1_LEVERS.values() for x in fs}),
            "status": roll_up([r["status"] for r in rows]), "levers": rows,
            "exempt_not_modeled": [r["file"] for r in rows if r["status"] == EXEMPT],
            "summary": f"{len(scored) - len(bad)} of {len(scored)} modeled pass; not met: {'; '.join(bad) or 'none'}; "
                       f"listed, exempt (not modeled): {'; '.join(ex) or 'none'}"}


# --------------------------------------------------------------------------- plots


def calibration_svg(plot: dict) -> str:
    W, H, L, T, PW, PH = 520, 440, 60, 30, 400, 340
    x = lambda v: L + v * PW
    y = lambda v: T + (1 - v) * PH
    col = {"county": "#1f6f8b", "state": "#c0612b"}
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
         '<title>Calibration: stated vs observed coverage (baseline back-test, held-out origins)</title>',
         f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
         f'<rect x="{x(0)}" y="{y(1)}" width="{PW}" height="{PH}" fill="none" stroke="#999"/>']
    for t in range(0, 11, 2):
        v = t / 10
        o.append(f'<line x1="{x(v):.1f}" y1="{y(0)}" x2="{x(v):.1f}" y2="{y(1)}" stroke="#eee"/><text x="{x(v):.1f}" y="{y(0) + 14}" text-anchor="middle">{t * 10}%</text>')
        o.append(f'<line x1="{x(0)}" y1="{y(v):.1f}" x2="{x(1)}" y2="{y(v):.1f}" stroke="#eee"/><text x="{x(0) - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{t * 10}%</text>')
    o.append(f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(1)}" y2="{y(1)}" stroke="#555" stroke-dasharray="4 3"/>')
    for k, (level, p) in enumerate(sorted(plot.items())):
        pts = []
        for L_, c, ci in zip(LEVELS, p["coverage"], p["ci95"]):
            dx = (k - 0.5) * 4
            o.append(f'<line x1="{x(L_) + dx:.1f}" y1="{y(ci[0]):.1f}" x2="{x(L_) + dx:.1f}" y2="{y(ci[1]):.1f}" stroke="{col[level]}"/>')
            o.append(f'<circle cx="{x(L_) + dx:.1f}" cy="{y(c):.1f}" r="3" fill="{col[level]}"/>')
            pts.append(f"{x(L_) + dx:.1f},{y(c):.1f}")
        o.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col[level]}"/>')
        o.append(f'<text x="{x(0.04)}" y="{y(0.95) + 16 * k:.1f}" fill="{col[level]}">{level}: n {p["n"]:,}, {p["states"]} states, {p["folds"]} state x start-year folds</text>')
    o.append(f'<text x="{x(0.5)}" y="{H - 8}" text-anchor="middle">stated coverage of the central range</text>')
    o.append(f'<text x="14" y="{y(0.5)}" text-anchor="middle" transform="rotate(-90 14 {y(0.5)})">observed coverage</text>')
    o.append(f'<text x="{x(0.5)}" y="16" text-anchor="middle">Bars: 95% state-cluster bootstrap ({REPS} replicates). Dashed: perfect calibration.</text>')
    o.append("</svg>")
    return plain_dashes("\n".join(o) + "\n")  # D-366: no en or em dash in the document


def pit_svg(plot: dict) -> str:
    W, PH, PW, L = 520, 170, 420, 60
    levels = sorted(plot)
    H = 40 + len(levels) * (PH + 50)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
         '<title>PIT histogram (baseline back-test, held-out origins)</title>',
         f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{W / 2}" y="16" text-anchor="middle">PIT, 10 bins. Grey band: uniform 95% binomial band (ignores clustering, so too narrow). Bars: 95% state-cluster bootstrap.</text>']
    for k, level in enumerate(levels):
        p = plot[level]
        n = p["n"]
        share = [h / n for h in p["pit_hist"]]
        top = max(0.25, max(c[1] for c in p["pit_ci95"]) * 1.1)
        T = 40 + k * (PH + 50)
        y = lambda v: T + (1 - v / top) * PH
        half = 1.96 * math.sqrt(0.1 * 0.9 / n)
        o.append(f'<rect x="{L}" y="{y(0.1 + half):.1f}" width="{PW}" height="{y(0.1 - half) - y(0.1 + half):.1f}" fill="#ddd"/>')
        o.append(f'<line x1="{L}" y1="{y(0.1):.1f}" x2="{L + PW}" y2="{y(0.1):.1f}" stroke="#555" stroke-dasharray="4 3"/>')
        bw = PW / 10
        for b in range(10):
            o.append(f'<rect x="{L + b * bw + 3:.1f}" y="{y(share[b]):.1f}" width="{bw - 6:.1f}" height="{y(0) - y(share[b]):.1f}" fill="#1f6f8b" fill-opacity="0.7"/>')
            lo, hi = p["pit_ci95"][b]
            o.append(f'<line x1="{L + (b + 0.5) * bw:.1f}" y1="{y(lo):.1f}" x2="{L + (b + 0.5) * bw:.1f}" y2="{y(hi):.1f}" stroke="#222"/>')
            o.append(f'<text x="{L + b * bw:.1f}" y="{y(0) + 13}" text-anchor="middle">{b / 10:.1f}</text>')
        o.append(f'<text x="{L + PW}" y="{y(0) + 13}" text-anchor="middle">1.0</text>')
        o.append(f'<line x1="{L}" y1="{y(0)}" x2="{L + PW}" y2="{y(0)}" stroke="#999"/>')
        for t in (0, 0.1, 0.2):
            o.append(f'<text x="{L - 6}" y="{y(t) + 4:.1f}" text-anchor="end">{t:.1f}</text>')
        o.append(f'<text x="{L + 6}" y="{T + 10}">{level} five-year totals: n {n:,}, {p["folds"]} folds (share of observations per bin)</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


# --------------------------------------------------------------------------- report


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, list):
        return "-" if v[0] is None else f"{v[0]:.3f} to {v[1]:.3f}"
    if isinstance(v, dict):
        return " / ".join(f"{k}: {fmt(x)}" for k, x in v.items())
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 1000 else f"{v:,.0f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def markdown(doc: dict) -> str:
    c = doc["criteria"]
    o = ["# Humming report", "",
         "Generated by `make humming` (pipeline/humming.py, D-143) from committed validation outputs; do not edit by hand. "
         "Criteria: docs/TUNING-PROGRAM.md, \"Humming\" criteria (Paul, 2026-10-17). Machine-readable: validation/humming.json.", "",
         "| # | Criterion | Status | Key numbers |", "|---|---|---|---|"]
    for x in c:
        o.append(f"| {x['id']} | {x['name']} | **{x['status']}** | {x['summary']} |")
    s = doc["summary"]
    o += ["", f"Summary: {s[MET]} met, {s[NOT_MET]} not met, {s[NYM]} not yet measurable.", ""]
    e = doc.get("e188")
    if e:
        pc = lambda x: f"{100 * x:.1f}%"  # noqa: E731
        f3 = e["freeze3_coverage_80"]
        o += ["### E-188 confirmation result and the published ranges (registration section 5.5, D-345; reported, not gating)", "",
              f"E-188 verdict: **{e['verdict']}** (scored once, {e['mode']}; failed checks {', '.join(e['failed_checks'])}; "
              f"{e['source']}). {e['note']}.", "",
              f"Freeze-3's 80% coverage on county origins {e['confirmation_origins'][0]}-{e['confirmation_origins'][-1]}: county "
              f"{pc(f3['y1_5']['county'])} (years 1 to 5) and {pc(f3['y2_6']['county'])} (years 2 to 6); state {pc(f3['y1_5']['state'])} and "
              f"{pc(f3['y2_6']['state'])}, below the 70-90% band at state level (limit 71).", "",
              f"{e['ranges']['text']} ({e['ranges']['source']}; limit 72.)", ""]
    t = doc.get("e196")
    if t:
        fr = t["forecast_80pct"]
        o += ["### Spokane, a tuning case scored once against freeze-5 (reported, not gating)", "",
              f"Verdict: **{t['verdict']}** (scored once on {t['years'][0]} to {t['years'][1]}; {t['source']}). The actual, {t['actual']:,}, fell inside "
              f"the 80% range ({fr['p10']:,} to {fr['p90']:,}) and the 50% range, and the with-reform median ({fr['p50']:,}) was closer to it than the "
              f"no-reform median ({t['no_reform_median']:,}); but the with-reform 80% range scored {t['interval_score_80']:,.0f} against the no-reform "
              f"range's {t['no_reform_range_interval_score_80']:,.0f} because it was wider, so the pass rule's last check failed. A tuning case: it "
              "sets no criterion's status and is not counted with the blind tests. No reform case scored once has passed (docs/WEAKNESSES.md, W20).", ""]
    c1 = c[0]
    o += ["## 1. Calibration", "", c1["target"] + ".", ""]
    safe = [r for r in c1["rows"] if r["source"] == SRC_ROLLING and r["horizon"] == "five-year total" and r["breakdown"] == "all"]
    old = [r for r in c1["rows"] if r["source"] == SRC_OLD]
    if safe:
        o += ["Back-test coverage (G0, D-206): origin-safe widths (rolling-origin; origins 2016, 2018, 2019) set the status: "
              + "; ".join(f"{r['level']} {cov_txt(r['coverage_80'], '80')}" for r in safe)
              + ". Beside it, all origins with 2010-2014 widths from later outcomes (does not set the status): "
              + "; ".join(f"{r['level']} {cov_txt(r['coverage_80'], '80')}" for r in old) + ".", ""]
    o += ["Definitions:", ""]
    o += [f"- **{k.replace('_', ' ')}**: {v}." for k, v in c1["definitions"].items()]
    o += ["", "![Calibration plot](humming/calibration.svg)", "", "![PIT histogram](humming/pit.svg)", "",
          f"Standards (D-243): {c1['standards']}", "",
          "| Level | Horizon | Breakdown | 80% | 95% CI | 50% | 95% CI | Median width (units) | Median width (relative) | n obs | n cases | Status 80 / 50 (as scored) | 80%: D-211 / v2 | 50%: D-211 / v2 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in c1["rows"]:
        tag = (" (gating)" if r["gating_50"] else " (gating: 80% only)") if r["gating"] else ""
        o.append(f"| {r['level']} | {r['horizon']} | {r['breakdown']}{tag} | {cov_txt(r['coverage_80'], '80')} | {fmt(r['ci95_80'])} | {cov_txt(r['coverage_50'], '50')} | "
                 f"{fmt(r['ci95_50'])} | {fmt(r['median_width_abs'])} | {fmt(r['median_width_rel'])} | {fmt(r['n_obs'])} | "
                 f"{fmt(r['n_independent_cases'])} | {r['status_80']} / {r['status_50']} | "
                 f"{std_short(r['standards'], '80') if r.get('standards') else '-'} | {std_short(r['standards'], '50') if r.get('standards') else '-'} |")
    o += ["", "Notes on rows:", ""]
    o += [f"- {r['level']}, {r['breakdown']}: {r['note']}" for r in c1["rows"] if r["note"]]
    o += ["", ("Not yet measurable: " + "; ".join(c1["not_yet_measurable"]) + ".") if c1["not_yet_measurable"] else "Not yet measurable: none (every gating row is scored).", ""]
    ev = c1["eval_breakdowns"]
    o += ["### Coverage and weighted interval score by horizon, county size, county type and cycle phase (D-207; reported, not gating)", "",
          f"WIS: {ev['wis_definition']}. Intervals: {ev['ci']}. Excluded: {ev['excluded']}.", ""]
    o += [f"- {k.replace('_', ' ')}: {v}." for k, v in ev["rows_basis"].items()]
    o += ["", "| Breakdown | Bin | 80% | 95% CI | 50% | 95% CI | WIS (SE) | WIS 95% CI | n obs | n cases (states) | Folds | 80%: D-211 / v2 | 50%: D-211 / v2 |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    o += [f"| {r['breakdown']} | {r['bin']} | {cov_txt(r['coverage_80'], '80')} | {fmt(r['ci95_80'])} | {cov_txt(r['coverage_50'], '50')} | {fmt(r['ci95_50'])} | "
          f"{r['wis']['mean']:.4f} ({r['wis']['se']:.4f}) | {r['wis']['ci95'][0]:.4f} to {r['wis']['ci95'][1]:.4f} | {fmt(r['n_obs'])} | "
          f"{r['n_independent_cases_states']} | {fmt(r['n_folds'])} | {std_short(r['standards'], '80')} | {std_short(r['standards'], '50')} |" for r in ev["rows"]]
    o += [""]
    v4 = doc["scoring_v4"]
    o += ["### Rolling-origin back-test over origins 2005-2020, both horizons (D-324; reported, not gating)", "", v4["note"][0].upper() + v4["note"][1:] + ".", ""]
    for h, x in v4["horizons"].items():
        o += [f"**{x['label'][0].upper() + x['label'][1:]}**: scored origins {x['scored_origins'][0]}-{x['scored_origins'][-1]} (widths from origins "
              f"{x['calibration_origins'][0]} on, only outcomes observed by each origin); {x['independent_periods']} independent periods; "
              f"county bias (median signed log error, + = model too low) {x['bias_median_signed']:+.3f}.", "",
              "| Level | Horizon | Breakdown | 80% | 95% CI (state cluster) | 95% CI (origin block) | 50% | 95% CI (state cluster) | 95% CI (origin block) | n obs | n states | 80%: D-211 / v2 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        o += [f"| {r['level']} | {r['horizon']} | {r['breakdown']} | {cov_txt(r['coverage_80'], '80')} | {fmt(r['ci95_80'])} | {fmt(r['ci95_80_origin_block'])} | "
              f"{cov_txt(r['coverage_50'], '50')} | {fmt(r['ci95_50'])} | {fmt(r['ci95_50_origin_block'])} | {fmt(r['n_obs'])} | {fmt(r['n_independent_cases'])} | "
              f"{std_short(r['standards'], '80')} |" for r in x["coverage_rows"]]
        o += ["", "| Criterion | Comparison | Model minus benchmark | SE (state cluster) | 95% CI (state cluster) | 95% CI (origin block) | Origin block excludes 0 | n |", "|---|---|---|---|---|---|---|---|"]
        o += [f"| {p['criterion']} | {p['part']} | {p['model_minus_benchmark']:+.4f} | {p.get('se_clustered_by_state', p.get('se_state_bootstrap'))} | "
              f"{fmt(p.get('ci95_state_cluster'))} | {fmt(p['ci95_origin_block'])} | {'-' if p['origin_block_excludes_zero'] is None else ('yes' if p['origin_block_excludes_zero'] else 'no')} | {fmt(p['n'])} |" for p in x["pairs"]]
        o += ["", f"County 80% coverage by as-of size band ({x['size_band_definition']}): "
              + "; ".join(f"{k.replace('_', ' ')} {cov_txt(v['coverage_80'], '80')} ({fmt(v['counties'])} rows)" for k, v in x["by_size_band_as_of"].items()) + ".", ""]
        cs = x["county_successors"]
        o += ["Drops by origin (counties with a missing fit-window year; states skipped without a full fit window; counties fitted without all outcome years; "
              "share of fit-window permits in dropped counties and in skipped states): "
              + "; ".join(f"{oo}: {d['counties_dropped_missing_fit_window_year']} counties, states skipped {', '.join(d['states_skipped_without_full_fit_window']) or 'none'}, "
                          f"{d['counties_fitted_without_all_outcome_years']} without outcomes, {d['share_of_fit_window_units_dropped']:.4f} / {d['share_of_fit_window_units_in_skipped_states']:.4f}"
                          for oo, d in x["dropped"].items()) + ".", "",
              ("County successors (D-239 rule, D-324): " + (cs if isinstance(cs, str) else
               f"old codes {', '.join(cs['old_codes_mapped'])} mapped; {cs['county_years_mapped']} county-years mapped, "
               f"{cs['county_years_not_mapped_current_county_has_own_row']} not mapped (the current county has its own row); "
               f"{cs['scored_rows_with_a_mapped_county_year']} scored rows hold a mapped county-year") + "."), ""]
    for x in c[1:]:
        o += [f"## {x['id']}. {x['name']}", "", f"Target: {x['target']}. Status: **{x['status']}**.", ""]
        if x.get("vintage"):
            o += [f"Vintage: {x['vintage']}.", ""]
        if x.get("basis_disclosure"):
            o += [f"Basis: {x['basis']}. {x['basis_disclosure']}.", ""]
        for p in x.get("parts", []):
            extra = {k: v for k, v in p.items() if k not in ("part", "status", "cases", "panels", "widths", "e107", "power", "flags") and v is not None}
            o.append(f"- {p['part']}: **{p['status']}**. " + "; ".join(f"{k.replace('_', ' ')} {fmt(v)}" for k, v in extra.items()))
        if x.get("old_basis"):
            ob = x["old_basis"]
            o += ["", f"Shown beside, {ob['label']}: status {ob['status']}; {ob['summary']}.", ""]
            for p in ob["parts"]:
                if p["part"].startswith(("county", "state")):
                    extra = {k: v for k, v in p.items() if k not in ("part", "status", "cases", "panels", "widths", "standards", "every_benchmark", "builder_rule") and v is not None}
                    o.append(f"- (old basis) {p['part']}: {p['status']}. " + "; ".join(f"{k.replace('_', ' ')} {fmt(v)}" for k, v in extra.items()))
        if x["id"] == 4:
            cy = x["cycle"]
            o += ["", f"**Over the housing cycle** (reported, not gating; the status above stays on the existing E-058 basis). {x['statement']}", "",
                  f"**In plain terms** (Paul, 2026-10-19: both figures wherever the bias is disclosed). {x['disclosure']}", "",
                  "Phases are set by start year (each start year's five-year outcome window follows it): " + "; ".join(cy["phases"].values()) + ". " + cy["phase_note"] + ".", "",
                  "| Window | Breakdown | Median signed log error | 95% CI (state cluster) | Inside ±10% (not gating) | Rows | States (independent cases) | State x start-year folds |",
                  "|---|---|---|---|---|---|---|---|"]
            o += [f"| {r['label']} | {r['breakdown']} | {r['median_signed_log_error']:+.3f} | {fmt(r['ci95_state_cluster'])} | {'yes' if r['inside_10pct'] else 'no'} | {fmt(r['n_rows'])} | {r['n_independent_cases_states']} | {r['n_folds']} |" for r in cy["rows"]]
        if x["id"] == 5:
            o += ["", "| Case | Model direction | Actual vs no-reform reference | D-084 effect gate |", "|---|---|---|---|"]
            o += [f"| {r['case']} | {r['model_direction']} | {r['descriptive_direction']} ({fmt(r['actual'])} vs {fmt(r['no_reform_reference'])}, {r['reference']}) | {r['effect_gate_D084']} |" for r in x["retrocasts"]]
            o += ["", "| Literature benchmark | Direction | Published interval | Inside |", "|---|---|---|---|"]
            o += [f"| {t['test']} | {t['direction']} | {fmt(t['published_interval'])} | {t['inside'] if t['inside'] is not None else '-'} |" for t in x["literature"]]
        if x["id"] == 6:
            o += [f"- {k['case']}: prereg {k['prereg_exists']}, score {k['score_exists']} ({k['status_text']})" for k in x["cases"]]
            o.append(f"- Reason: {x['reason']}.")
        if x["id"] == 7:
            pw = next(p for p in x["parts"] if "power" in p)["power"]
            o += ["", "E-108c (amends D-143, D-147): per case and pool. Effect = E-107's synthetic-control effect (share of the pre-period level, main variant); "
                  "placebo p = E-107's two-sided permutation p (main / anticipation-free); placebo-distribution MDE (governing; Paul, 2026-10-18) = "
                  "2.485 x the SD of the eligible placebo effects (main variant; share of the pre-period level), against the expected share "
                  "exp(expected log) - 1; diagnostic MDE (shown beside it, not governing) = E-107 diagnosis minimum detectable effect, "
                  "(1.645 + 0.84) x DiD pre-trend SD / sqrt(post years), log points (pools: sqrt(sum MDE^2) / n), against the model's own expected "
                  "effect in log points; powered = expected / placebo-distribution MDE >= 1; placebo median = median of the eligible placebo "
                  "effects (main variant) with its 90% bootstrap interval.", "",
                  "| Case or pool | Effect | Placebo p | Placebo MDE (share) | Expected / placebo MDE (governing) | Diagnostic MDE (log) | Expected / diagnostic MDE | Powered? | Separates? | Placebo median (90% CI) | Centred? |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            for r in pw:
                cm = r["centring"]["main"]
                o.append(f"| {r['row']}{'' if r['in_rule'] else ' (reported)'} | {r['effect_share']:+.3f} | {r['placebo_p']:.3f} / {r['placebo_p_anticipation_free']:.3f} | "
                         f"{r['mde_placebo_share']:.3f} | {r['expected_over_mde_placebo']:.2f} | {r['mde_log']:.3f} | {r['expected_over_mde']:.2f} | "
                         f"{'yes' if r['powered'] else 'no'} | {'yes' if r['separates'] else 'no'} | "
                         f"{cm['median']:+.3f} ({cm['ci_90'][0]:+.3f} to {cm['ci_90'][1]:+.3f}) | {'yes' if r['centred'] else 'no'} |")
            o += [""] + [f"Flagged: {f}." for f in next(p for p in x["parts"] if "flags" in p)["flags"]]
            o += ["", "E-107 (D-147): pooled placebo separation on national county donors (effect = mean post-reform gap as a share of the pre-period level, main variant; separation and label over both variants).", "",
                  "| Pool or case | Effect (90% interval) | Placebo p (main / anticipation-free) | Separates | D-084 label |", "|---|---|---|---|---|"]
            for r in next(p for p in x["parts"] if "e107" in p)["e107"]:
                name = f"pool: {r['row']}" + ("" if r["in_rule"] else " (reported)")
                o.append(f"| {name if r['kind'] == 'pool' else r['row']} | {r['effect_share']:+.3f} ({r['ci_90_share'][0]:+.3f} to {r['ci_90_share'][1]:+.3f}) | "
                         f"{r['p_main']:.3f} / {r['p_anticipation_free']:.3f} | {'yes' if r['separates'] else 'no'} | {r['label']} |")
            o += ["", "Single-case D-084 placebos (reported):", "", "| Case | Placebo rank p (synthetic / DiD, each variant) | Passes D-084 (c) | Fake-date placebo exceeds treated |", "|---|---|---|---|"]
            for p in next(q for q in x["parts"] if "cases" in q)["cases"]:
                if "placebo_rank_p" in p:
                    ps = "; ".join(f"{v['synthetic_p']} / {v['did_p']}" for v in p["placebo_rank_p"].values())
                    o.append(f"| {p['case']} | {ps} | {p['passes_D084_c']} | {p['fake_date']['exceeds_treated'] if p['fake_date'] else '-'} |")
                else:
                    o.append(f"| {p['case']} | not run ({p['reason']}) | - | - |")
        if x["id"] == 8:
            o += ["", "| Lever | File | Grade | Bias direction | Out-of-sample check | Status |", "|---|---|---|---|---|---|"]
            o += [f"| {r['lever']} | {r['file']} | {r['evidence_grade']}{' (provisional)' if r.get('provisional') else ''} | "
                  f"{'; '.join(f'{b["output"]}: {b["direction"]} ({b["grade"]})' for b in r['by_output']) if r.get('by_output') else r['bias_direction']} | "
                  f"{r['out_of_sample']}: {r['out_of_sample_source']} | {r['status']} |" for r in x["levers"]]
        o.append("")
    o += ["## Inputs", "", "| File | SHA-256 |", "|---|---|"] + [f"| {k} | `{v[:16]}...` |" for k, v in doc["inputs"].items()] + [""]
    return "\n".join(o)


BUILDER_TABLE = "validation/baseline_benchmarks_builder.json"  # E-138 (D-178): the benchmark-table command plus --builder-rule
BUILDER_ROWS = "validation/baseline_humming_rows_builder.json"


def _strip_builder(x):
    if isinstance(x, dict):
        return {k: _strip_builder(v) for k, v in x.items() if k not in (BUILDER, "builder_rule")}
    if isinstance(x, list):
        return [_strip_builder(v) for v in x]
    return x


def with_builder(bb: dict, hr: dict) -> tuple[dict, dict]:
    """E-138 (D-178): the builder-rule benchmark joins criteria 2 and 3 from its own table, kept apart from the pinned
    E-058 replication target (validation/baseline_benchmarks.json, D-110). It is used only if that table, minus its
    builder entries, equals the E-058 table and its humming rows match the E-058 rows column for column; otherwise (for
    example in an experiment's shadow tree with other benchmark files) the report runs without it."""
    if not ((ROOT / BUILDER_TABLE).exists() and (ROOT / BUILDER_ROWS).exists()):
        return bb, hr
    bt, br = _load(BUILDER_TABLE), _load(BUILDER_ROWS)
    if br["main_output_sha256"] != _sha(BUILDER_TABLE):
        raise SystemExit(f"{BUILDER_ROWS} was not written with the committed {BUILDER_TABLE} (cli/baseline-backtest.ts header, E-138)")
    n = len(hr["state_columns"])
    if (_strip_builder(bt) != _strip_builder(bb) or br["state_columns"][:n] != hr["state_columns"] or br["state_columns"][n:] != [BUILDER]
            or [r[:n] for r in br["state_rows"]] != hr["state_rows"]):
        return bb, hr
    bb = json.loads(json.dumps(bb))
    bb["all"]["forecasters"][BUILDER] = bt["all"]["forecasters"][BUILDER]
    bb["all"]["vs_model"][BUILDER] = bt["all"]["vs_model"][BUILDER]
    return bb, {**hr, "state_columns": br["state_columns"], "state_rows": br["state_rows"]}


# D-324: criteria 2 and 3 are scored on the origin-safe rolling table, the basis criterion 1 already gates on (D-206; the
# D-323 basis). The E-058 table (2010-2014 widths from later outcomes) is shown beside it as the old basis.
BASIS_DISCLOSURE = ("Scoring basis (D-324, under D-323): criteria 1, 2 and 3 are scored on one basis, the origin-safe rolling table "
                    f"({ROLLING_MAIN}, {ROLLING_ROWS}; origins 2016, 2018 and 2019; widths only from outcomes observed by each origin). "
                    "Until D-324 criteria 2 and 3 read the E-058 table (validation/baseline_benchmarks.json), whose 2010-2014 widths use "
                    "later outcomes; it is shown beside each as the old basis. This basis was chosen after the results on both bases had "
                    "been seen (an internal accuracy review, 2026-11-07, reported both), so the change is a ruling disclosed as made after "
                    "the results, not a pre-registered choice")


def rolling_basis(builder_rule: dict) -> tuple[dict, dict]:
    """D-324: the rolling table and its humming rows for criteria 2 and 3. The builder-rule benchmark (D-178) is last year x 5 x
    the rule's factor at the start year; at every rolling origin the factor is 1, so it equals last1 there exactly (checked)."""
    bb, hr = _load(ROLLING_MAIN), _load(ROLLING_ROWS)
    if hr["main_output_sha256"] != _sha(ROLLING_MAIN):
        raise SystemExit(f"{ROLLING_ROWS} was not written with the committed {ROLLING_MAIN}")
    origins = bb["settings"]["origins"]
    f = builder_rule["factor_by_start_year"]
    if all(f.get(str(o)) == 1.0 for o in origins) and "last1" in bb["all"]["forecasters"]:
        bb = json.loads(json.dumps(bb))
        bb["all"]["forecasters"][BUILDER] = bb["all"]["forecasters"]["last1"]
        bb["all"]["vs_model"][BUILDER] = bb["all"]["vs_model"]["last1"]
        i = hr["state_columns"].index("last1")
        hr = {**hr, "state_columns": [*hr["state_columns"], BUILDER], "state_rows": [[*r, r[i]] for r in hr["state_rows"]]}
    return bb, hr


def with_old_basis(new: dict, old: dict) -> dict:
    """The criterion scored on the D-324 basis, with the old basis beside it, labelled."""
    return {**new, "basis": f"origin-safe rolling table ({ROLLING_MAIN}; D-324)", "basis_disclosure": BASIS_DISCLOSURE,
            "old_basis": {"label": "old basis, not gating: the E-058 table (validation/baseline_benchmarks.json; 2010-2014 widths use later outcomes)",
                          "status": old["status"], "summary": old["summary"], "parts": old["parts"]}}


# --------------------------------------------------------------------------- D-324 rolling-origin evaluation (reported)

V4 = "validation/scoring_v4"
V4_HORIZONS = {"h1_5": ("years 1-5 after the origin (as scored before D-324)", 5), "h2_6": ("years 2-6 after the origin (the published horizon)", 6)}
V4_SEED = 324


def _block_ci(rows: list[dict], stat, key: str, nd: int = 3) -> list[float] | None:
    """Origin-block (time-blocked) 95% interval: protocol v2's circular moving-block bootstrap over origins (blocks of
    5 consecutive origins, every row at an origin kept together), 2,000 replicates, 2.5th-97.5th percentiles."""
    p = protocol_v2.load_protocol(ROOT)
    seed = V4_SEED + sum(map(ord, key))
    d = sorted(x for x in protocol_v2.block_bootstrap(rows, stat, p["dependence"]["block_years"], REPS, seed) if not math.isnan(x))
    return [round(_q(d, 0.025), nd), round(_q(d, 0.975), nd)] if d else None


def v4_coverage_rows(h: str, hr: dict) -> list[dict]:
    """Coverage rows of one horizon with both intervals: state cluster (as criterion 1) and origin block."""
    label, horizon = V4_HORIZONS[h]
    origins = hr["settings"]["origins"]
    out = []
    for key, c in sorted(hr["cells"].items()):
        level, hz, by = key.split("|")
        if by.startswith("origin=") or "origin_clusters" not in c:
            continue
        cl = list(c["clusters"].values())
        ci = cluster_ci(cl, [1 + I80, 1 + I50], f"v4|{h}|{key}")
        orows = [{"origin": int(o), "n": v[0], "h80": v[1 + I80], "h50": v[1 + I50]} for o, v in c["origin_clusters"].items()]
        cov = lambda k: (lambda rs: sum(r[k] for r in rs) / sum(r["n"] for r in rs))
        hzl = "five-year total" if hz == "total" else f"horizon year {int(hz[1:]) + (horizon - 5)}"
        row = _row(level, hzl, by.replace("=", ": "), f"{V4}/humming_rows_{h}.json ({label}; origins {origins[0]}-{origins[-1]}, rolling-origin widths)",
                   c["n"], len(cl), c["coverage"][I80], c["coverage"][I50], ci[0], ci[1], c["median_width_abs"], c["median_width_rel"], gating=False, folds=c["folds"])
        row["horizon_basis"] = label
        row["ci95_80_origin_block"] = _block_ci(orows, cov("h80"), f"{h}|{key}|80")
        row["ci95_50_origin_block"] = _block_ci(orows, cov("h50"), f"{h}|{key}|50")
        row["standards"] = coverage_standards(level, {"80": row["coverage_80"], "50": row["coverage_50"]}, {"80": row["ci95_80"], "50": row["ci95_50"]},
                                              {"rows": c["n"], "clusters": len(cl), "origins": [int(o) for o in c["origin_clusters"]], "horizon": horizon})
        out.append(row)
    order = {"county": 0, "state": 1}
    out.sort(key=lambda r: (order[r["level"]], r["horizon"] != "five-year total", r["horizon"], r["breakdown"] != "all", r["breakdown"]))
    return out


def v4_pairs(h: str, bb: dict, hr: dict) -> list[dict]:
    """Criteria 2 and 3 quantities on this horizon: model minus benchmark, SE clustered by state (as published) beside
    an origin-block 95% interval (per-origin paired means weighted by rows)."""
    out = []
    for score, name in (("interval_score_80", "county 80% interval score"), ("mean_abs_log_error", "county mean absolute log error")):
        for b, x in bb["all"]["vs_model"].items():
            d = x[score]
            rows = [{"origin": int(o), "n": v["vs_model"][b][score]["n"], "s": -v["vs_model"][b][score]["benchmark_minus_model"] * v["vs_model"][b][score]["n"]}
                    for o, v in bb["by_origin"].items() if v["vs_model"][b][score]]
            ci = _block_ci(rows, lambda rs: sum(r["s"] for r in rs) / sum(r["n"] for r in rs), f"{h}|{score}|{b}", 4)
            out.append({"part": f"{name}, model minus {b}", "criterion": 2 if score == "interval_score_80" else 3, "model_minus_benchmark": round(-d["benchmark_minus_model"], 4),
                        "se_clustered_by_state": d["se_clustered_by_state"], "verdict_E058": d["verdict"], "ci95_origin_block": ci,
                        "origin_block_excludes_zero": None if ci is None else (ci[1] < 0 or ci[0] > 0), "n": d["n"]})
    S = [dict(zip(hr["state_columns"], r)) for r in hr["state_rows"]]
    le = lambda a, e: abs(math.log((a + 1) / (e + 1)))
    for b in STATE_BENCHMARKS:
        d = [le(r["a"], r["p50"]) - le(r["a"], r[b]) for r in S]
        cs = cluster_mean_se(d, [r["s"] for r in S], f"v4|{h}|skill|{b}")
        by_o: dict[int, list[float]] = {}
        for r, x in zip(S, d):
            by_o.setdefault(int(r["o"]), []).append(x)
        rows = [{"origin": o, "n": len(v), "s": sum(v)} for o, v in by_o.items()]
        ci = _block_ci(rows, lambda rs: sum(r["s"] for r in rs) / sum(r["n"] for r in rs), f"{h}|state|{b}", 4)
        out.append({"part": f"state mean absolute log error, model minus {b}", "criterion": 3, "model_minus_benchmark": cs["mean"], "se_state_bootstrap": cs["se"],
                    "ci95_state_cluster": cs["ci95"], "ci95_origin_block": ci, "origin_block_excludes_zero": None if ci is None else (ci[1] < 0 or ci[0] > 0), "n": cs["n"]})
    return out


def scoring_v4() -> dict:
    """D-324: the origin-safe rolling-origin back-test over origins 2005-2020 (pools from 2005; scored 2010-2020 on years 1-5 and
    2011-2019 on years 2-6, the published horizon), reported beside the gating rows; it sets no status."""
    man = _load(f"{V4}/manifest.json")
    out = {"decision": "D-324", "gating": False, "source": f"{V4}/manifest.json (pipeline/scoring_v4.py, make scoring-v4)",
           "note": ("reported, not gating: development rows (the 2005-2020 origins were examined in earlier diagnostics), not a confirmation; "
                    "origins 1995-2004 are the held-out confirmation set registered under E-188 and are not run; criteria 1-3 keep the basis "
                    "above (D-324); origin-block intervals are protocol v2's moving-block bootstrap over origins (blocks of 5), beside the "
                    "state-cluster ones; v2's independent periods: origins at least max(5, horizon) apart"),
           "horizons": {}}
    for h in V4_HORIZONS:
        bb, hr = _load(f"{V4}/benchmarks_{h}.json"), _load(f"{V4}/humming_rows_{h}.json")
        if hr["main_output_sha256"] != _sha(f"{V4}/benchmarks_{h}.json") or man["horizons"][h]["files"][f"{V4}/benchmarks_{h}.json"] != _sha(f"{V4}/benchmarks_{h}.json"):
            raise SystemExit(f"{V4}: {h} files do not match each other or the manifest: re-run make scoring-v4")
        dr = bb["dropped"]
        out["horizons"][h] = {
            "label": V4_HORIZONS[h][0], "scored_origins": bb["settings"]["origins"], "calibration_origins": man["horizons"][h]["calibration_origins"],
            "independent_periods": protocol_v2.independent_periods(bb["settings"]["origins"], V4_HORIZONS[h][1], protocol_v2.load_protocol(ROOT)["dependence"]["block_years"]),
            "coverage_rows": v4_coverage_rows(h, hr), "pairs": v4_pairs(h, bb, hr),
            "by_size_band_as_of": {k: {"coverage_80": v["forecasters"]["model"]["coverage_80"], "interval_score_80": v["forecasters"]["model"]["interval_score_80"],
                                       "bias_median_signed": v["forecasters"]["model"]["bias_median_signed"], "counties": v["counties"]} for k, v in bb["by_size_band"].items()},
            "size_band_definition": bb["definitions"]["size_band"],
            "bias_median_signed": bb["all"]["forecasters"]["model"]["bias_median_signed"],
            "dropped": {o: {k: d[k] for k in ("states_skipped_without_full_fit_window", "counties_dropped_missing_fit_window_year", "counties_in_skipped_states",
                                               "counties_fitted_without_all_outcome_years", "share_of_fit_window_units_dropped", "share_of_fit_window_units_in_skipped_states")}
                        for o, d in dr["by_origin"].items()},
            "county_successors": dr["county_successors"],
        }
    return out


# --------------------------------------------------------------------------- E-188 result and the D-336 ranges (reported)

def d345_text(e: dict) -> str:
    """D-345: the short disclosure, with its two figures read from the E-189 result (never edited)."""
    cov = lambda arm: f"{100 * e['county']['arms'][arm]['coverage80']:.1f}%"  # noqa: E731
    return (f"County ranges were briefly D-336 (D-341). E-189 found them too wide on 2026 county permits ({cov('d336')} of outcomes inside "
            f"the 80% range, above the 70 to 90% bar), so freeze-3 ranges were restored (D-345). Freeze-3's own county coverage was {cov('freeze3')}, "
            "also slightly wide.")


def e188_note() -> dict:
    """E-188 registration 5.5: the confirmation FAIL disclosed here, with freeze-3's own coverage on county origins 1995-2004
    (read from validation/accuracy/e188_result.json, never edited), and the published ranges since D-345: freeze-3's, after
    E-189 (validation/accuracy/e189_result.json, never edited) found the D-336 county ranges too wide. Sets no status."""
    r = _load("validation/accuracy/e188_result.json")
    e = _load("validation/accuracy/e189_result.json")
    cov = lambda w, who, lv: r["humming_criteria"][w][who]["1_calibration"][lv]["coverage_80"]  # noqa: E731
    return {"experiment": "E-188", "decision": "D-332", "gating": False, "source": "validation/accuracy/e188_result.json",
            "verdict": r["verdict"], "mode": r["mode"], "failed_checks": r["gate_result"]["failed_checks"],
            "confirmation_origins": r["inputs"]["y1_5"]["origins"],
            "freeze3_coverage_80": {w: {lv: cov(w, "freeze3", lv) for lv in ("county", "state")} for w in ("y1_5", "y2_6")},
            "candidate_coverage_80": {w: {lv: cov(w, "champion", lv) for lv in ("county", "state")} for w in ("y1_5", "y2_6")},
            "ranges": {"decision": "D-345", "experiment": "E-189", "source": "validation/accuracy/e189_result.json", "primary": e["readings"]["primary"],
                       "county_coverage_80": {arm: e["county"]["arms"][arm]["coverage80"] for arm in ("d336", "freeze3")}, "text": d345_text(e)},
            "note": ("E-188 (freeze-4) was scored once on county origins 1995-2004 and failed; freeze-4 is not adopted. The published medians "
                     "and ranges are freeze-3's (D-345). The criteria above read freeze-3's committed back-tests")}


def e196_note() -> dict:
    """D-428: the Spokane tuning case scored once against freeze-5 (E-196), published as it fell; read from its result and
    forecast records (never edited). Reported, not gating: a tuning case, so not blind evidence; it sets no status."""
    r = _load("validation/accuracy/e196/result.json")
    f = _load("validation/accuracy/e196/forecast.json")
    rd = r["readings"]
    return {"experiment": "E-196", "decision": "D-418", "gating": False, "case": r["case_id"], "role": "tuning case scored once",
            "source": "validation/accuracy/e196/result.json", "verdict": rd["result"], "actual": rd["actual"],
            "forecast_80pct": f["forecast_80pct"], "inside_80pct": rd["inside_80pct"], "inside_50pct": rd["inside_50pct"],
            "no_reform_median": f["benchmarks"]["no_reform_baseline_median"]["value"],
            "interval_score_80": rd["d083"]["interval_score_80"],
            "no_reform_range_interval_score_80": rd["d083"]["distribution_benchmark_interval_scores_80"]["no_reform_baseline_distribution"],
            "years": f["forecast_quantity"]["years"]}


# Why an input hash changed without a humming rerun (P0 check; hashes refreshed on 2026-10-21, contents not inspected for it).
INPUT_NOTES = {
    "validation/locked_test_set.json": ("e15eae72b651062137dcc5d8f29e4a1974ec9acf3fe4cf4e1549cedc30399238", "hash refreshed 2026-10-21 (P0b): the file was changed by the D-232 commits 4e40c2e4 and 8fafad87 after the last make humming; no scorecard number depends on the change (docs/EVAL-CONTRACT-CHECK.md finding 1)"),
    "validation/retrocasts/fresh_cases.json": ("92e80f0ea2d93e23275b58a29b0d6ccb11c88d2c305a26be80e8d55af21d311c", "hash refreshed 2026-10-21 (P0b): the file was changed by the D-232 commits 4e40c2e4 and 8fafad87 after the last make humming; no scorecard number depends on the change (docs/EVAL-CONTRACT-CHECK.md finding 1)"),
}


def check_eval(ev: dict) -> None:
    """D-207: the breakdowns must have been built from the committed back-test files humming reads."""
    for rel, sha in ev["built_from"].items():
        if _sha(rel) != sha:
            raise SystemExit(f"{EVAL} was built from another {rel}: re-run `make eval-breakdowns` (pipeline/eval_breakdowns.py)")


VINTAGE_LABELLED = (1, 2, 3, 4)
VINTAGE_LABEL = ("back-tested on revised historical data, a revised-history diagnostic (P4, D-245): the {what} behind this criterion used some "
                 "inputs published after their information dates (validation/vintage_register.json, docs/P4-VINTAGE-AUDIT.md); a label only, "
                 "no number or status changes")
VINTAGE_WHAT = {1: "back-test origins and retrocasts", 2: "back-test origins and retrocasts", 3: "back-test origins", 4: "back-test origins"}


def build() -> dict:
    hr = _load(INPUTS[0])
    check_eval(_load(EVAL))
    bb = _load("validation/baseline_benchmarks.json")
    if hr["main_output_sha256"] != _sha("validation/baseline_benchmarks.json"):
        raise SystemExit("validation/baseline_humming_rows.json was not written with the committed validation/baseline_benchmarks.json: "
                         "re-run the benchmark-table command with --humming-rows (cli/baseline-backtest.ts header)")
    bb, hr = with_builder(bb, hr)
    bb_r, hr_r = rolling_basis(_load("validation/builder_rule.json"))  # D-324: criteria 2 and 3 on the rolling table
    lots = _load("validation/eligible_lots_validation.json")
    card = _load("validation/calibration_card.json")
    fresh = _load("validation/retrocasts/fresh_cases.json")
    crits = [
        criterion_1(hr, lots, _load("validation/release_validation_states.json"), _load("validation/e056_city_range_bins.json"), card, fresh,
                    _load("validation/locked_test_set.json"), _load("validation/e056_city_quantiles.json"), _load(EVAL)),
        with_old_basis(criterion_2(bb_r, hr_r, card), criterion_2(bb, hr, card)), with_old_basis(criterion_3(bb_r, hr_r), criterion_3(bb, hr)), criterion_4(bb, lots, _load("validation/sigma_calibration.json"), _load("validation/baseline_cycle_bias.json")),
        criterion_5(card, _load("validation/experiments/e107/results.json")), criterion_6(fresh), criterion_7(_load("validation/sensitivity_sobol.json"), _load("validation/stress_tests.json"), _load("validation/experiments/e107/results.json"),
                    _load("validation/experiments/e108c/power.json")),
        criterion_8(),
    ]
    # P4 (D-245): criteria 1-4 read back-tests and retrocasts whose origins used inputs published later (label only)
    for c in crits:
        if c["id"] in VINTAGE_LABELLED:
            c["vintage"] = VINTAGE_LABEL.format(what=VINTAGE_WHAT[c["id"]])
    retro_q = [f"validation/retrocasts/{r['case']}/quantiles.json" for r in card["retrocasts"] if (V / f"retrocasts/{r['case']}/quantiles.json").exists()]
    fresh_scores = [f"validation/retrocasts/{c['id']}/score.json" for c in fresh["cases"] if (V / f"retrocasts/{c['id']}/score.json").exists()]  # D-281
    files = INPUTS + retro_q + fresh_scores + sorted(f"levers/{f}.yaml" for fs in P1_LEVERS.values() for f in fs)
    return {"description": "Humming criteria report (docs/TUNING-PROGRAM.md; D-143): each criterion met, not met (with the number and gap) or not yet measurable (with the reason).",
            "decision": "D-143", "statuses": [MET, NOT_MET, NYM], "criteria": crits, "scoring_basis": BASIS_DISCLOSURE, "scoring_v4": scoring_v4(), "e188": e188_note(), "e196": e196_note(),
            "summary": {k: sum(c["status"] == k for c in crits) for k in (MET, NOT_MET, NYM)},
            "inputs": {f: _sha(f) for f in files},
            "inputs_notes": {f: n for f, (h, n) in INPUT_NOTES.items() if _sha(f) == h}}  # only while the hash is the one the note explains


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", help="write humming.json, HUMMING.md and humming/*.svg here instead of validation/ and docs/")
    a = ap.parse_args()
    doc = build()
    plot = doc["criteria"][0].pop("plot")
    jdir = Path(a.out_dir) if a.out_dir else V
    ddir = Path(a.out_dir) if a.out_dir else ROOT / "docs"
    (ddir / "humming").mkdir(parents=True, exist_ok=True)
    jdir.mkdir(parents=True, exist_ok=True)
    doc["criteria"][0]["plot_files"] = ["docs/humming/calibration.svg", "docs/humming/pit.svg"]
    doc["criteria"][0]["plot_data"] = plot
    (jdir / "humming.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    (ddir / "HUMMING.md").write_text(markdown(doc))
    (ddir / "humming/calibration.svg").write_text(calibration_svg(plot))
    (ddir / "humming/pit.svg").write_text(pit_svg(plot))
    for c in doc["criteria"]:
        print(f"{c['id']}. {c['name']}: {c['status']} - {c['summary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
