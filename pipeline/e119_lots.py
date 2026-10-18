"""E-119 (D-153): eligible-lot ranges when a whole state is held out — diagnosis, candidate scoring and gates.

What:   Criterion 1 (calibration) row "held-out state, eligible lots, hide-one-state" covers 0.611 at 80% and 0.337
        at 50% (n 193 counties, 9 states), while hiding one county covers 0.777 / 0.487. This module
          diagnose  — quantifies the candidate causes (no setting fitted or changed):
                      (A) between-state variance: how much of the hide-one-state error is a shift shared by a
                          state's counties, and how much coverage an oracle that knew each state's shift would get;
                      (B) borrowing too confident: who the borrowed range is made of (pool composition, the national
                          ratio's lean on one state), and production's own pool (other states' hide-one-county errors);
                      (C) state-level differences in inputs (county mix, zoning): whether richer county features
                          explain the state shifts, and whether zoning enters this row at all;
          score     — (after pre-registration) the same two hold-outs with the candidate ranges (state pooling,
                      pipeline/eligible_lots.py `state_pooling`), before and after, with interval scores;
          headlines — PA and NH runs with the candidate off and on (node cli/run.ts --lot-state-pooling);
          gates     — the pre-registered E-119 rule applied to score + headlines.
Data:   training counties only (eligible_lots.load, split "train", ordinary counties); the locked set never reaches a
        fit (crossval.assert_untouched inside eligible_lots.errors_for) and is never scored here. No permit table is
        read by the lot-count family, so no sealed county-year (D-087) can enter; the headline runs are ordinary
        production runs (seals applied at load as everywhere).
Output: validation/experiments/e119/diagnosis.json, validation/experiments/e119/result.json
          retro     — report only (added after the gates ran): the six tuning retrocasts with pooling off and on.
Usage:  uv run python -m pipeline.e119_lots diagnose|score|headlines|gates|retro
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
import subprocess
from collections import defaultdict
from pathlib import Path

from pipeline import eligible_lots as EL
from pipeline import humming as H

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/experiments/e119"
DATA = ROOT / "data"
LEVELS = (0.8, 0.5)
MIN_POOL = 5  # as humming.loo_rows: a unit is scored only when its class pool has at least 5 errors
CLASSES = [c for c, _, _ in EL.DENSITY_CLASSES]


def r4(x):
    return None if x is None else round(x, 4)


# --------------------------------------------------------------------------- data


def train_points(data_dir: Path = DATA) -> list[dict]:
    """The tuning counties the validation uses: ordinary (not rowhouse / dense core), split 'train'."""
    pts = EL.load(data_dir)
    return [p for p in pts if p["group"] not in ("rowhouse", "dense_core") and p["split"] == "train"]


def chosen_feats(lots: dict):
    return EL.LOT_MODELS[lots["lot_count"]["chosen"]]


def lot_err(p, pred):
    return p["log_ratio"] - pred


def hide_county(T: list[dict], feats) -> list[dict]:
    return EL.errors_for(T, feats, EL.LOT_Y, T, lot_err, True)


def hide_state(T: list[dict], feats) -> list[dict]:
    return EL.errors_for(T, feats, EL.LOT_Y, T, lot_err, True, hide_state=True)


# --------------------------------------------------------------------------- the current (before) ranges


def empirical_ranges(errs: list[dict], hold: str) -> list[dict]:
    """humming.loo_rows' ranges: other units' errors (same class, `hold` differs), empirical 10/90 and 25/75."""
    out = []
    for e in errs:
        pool = sorted(x["error"] for x in errs if x["class"] == e["class"] and x[hold] != e[hold])
        if len(pool) < MIN_POOL:
            continue
        out.append({"geoid": e["geoid"], "state": e["state"], "class": e["class"], "y": e["error"],
                    **{f"q{round(100 * p)}": H._q(pool, p) for p in (0.1, 0.25, 0.75, 0.9)}})
    return out


def weighted_ranges(errs: list[dict], hold: str) -> list[dict]:
    """Diagnostic: the same pool with each state weighted equally (each county 1 / its state's pool count)."""
    out = []
    for e in errs:
        pool = [x for x in errs if x["class"] == e["class"] and x[hold] != e[hold]]
        if len(pool) < MIN_POOL:
            continue
        cnt = defaultdict(int)
        for x in pool:
            cnt[x["state"]] += 1
        pts = sorted((x["error"], 1 / cnt[x["state"]]) for x in pool)
        tot = sum(w for _, w in pts)

        def wq(p):
            acc = 0.0
            for v, w in pts:
                acc += w
                if acc >= p * tot - 1e-12:
                    return v
            return pts[-1][0]

        out.append({"geoid": e["geoid"], "state": e["state"], "class": e["class"], "y": e["error"],
                    **{f"q{round(100 * p)}": wq(p) for p in (0.1, 0.25, 0.75, 0.9)}})
    return out


# --------------------------------------------------------------------------- scoring


def interval_score(lo: float, hi: float, y: float, alpha: float) -> float:
    return (hi - lo) + (2 / alpha) * max(0.0, lo - y) + (2 / alpha) * max(0.0, y - hi)


def score(ranges: list[dict], key: str) -> dict:
    """Coverage (80%, 50%) with the state-cluster bootstrap 95% CI (humming.cluster_ci), interval scores (log units,
    mean over counties, with a state-cluster bootstrap SE), median relative widths exp(hi) - exp(lo), per state."""
    cl: dict[str, list[float]] = {}
    per = defaultdict(lambda: {"n": 0, "in80": 0, "in50": 0})
    is80, is50, w80, w50, groups = [], [], [], [], []
    for r in ranges:
        in80 = 1 if r["q10"] <= r["y"] <= r["q90"] else 0
        in50 = 1 if r["q25"] <= r["y"] <= r["q75"] else 0
        v = cl.setdefault(r["state"], [0, 0, 0])
        v[0] += 1
        v[1] += in80
        v[2] += in50
        s = per[r["state"]]
        s["n"] += 1
        s["in80"] += in80
        s["in50"] += in50
        is80.append(interval_score(r["q10"], r["q90"], r["y"], 0.2))
        is50.append(interval_score(r["q25"], r["q75"], r["y"], 0.5))
        w80.append(math.exp(r["q90"]) - math.exp(r["q10"]))
        w50.append(math.exp(r["q75"]) - math.exp(r["q25"]))
        groups.append(r["state"])
    n = len(ranges)
    ci = H.cluster_ci(list(cl.values()), [1, 2], key)
    c80, c50 = sum(v[1] for v in cl.values()) / n, sum(v[2] for v in cl.values()) / n
    by_state = {s: {"n": v["n"], "coverage_80": r4(v["in80"] / v["n"]), "coverage_50": r4(v["in50"] / v["n"])} for s, v in sorted(per.items())}
    return {
        "n_obs": n, "n_states": len(cl),
        "coverage_80": r4(c80), "ci95_80": ci[0], "coverage_50": r4(c50), "ci95_50": ci[1],
        "coverage_80_state_weighted": r4(st.mean(v["coverage_80"] for v in by_state.values())),
        "coverage_50_state_weighted": r4(st.mean(v["coverage_50"] for v in by_state.values())),
        "interval_score_80": H.cluster_mean_se(is80, groups, key + "|is80"),
        "interval_score_50": H.cluster_mean_se(is50, groups, key + "|is50"),
        "median_width_rel_80": r4(st.median(w80)), "median_width_rel_50": r4(st.median(w50)),
        "by_state": by_state,
        "_is80": is80, "_is50": is50, "_groups": groups,
    }


def public(s: dict) -> dict:
    return {k: v for k, v in s.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- variance components (diagnosis)


def one_way(errs: list[dict]) -> dict:
    """Method-of-moments one-way random effects by state (unbalanced): between-state variance of the state means
    (tau2, floored at 0), within-state variance (sigma2), n0 (the effective group size)."""
    g = defaultdict(list)
    for e in errs:
        g[e["state"]].append(e["error"])
    N, K = sum(len(v) for v in g.values()), len(g)
    gm = sum(sum(v) for v in g.values()) / N
    ssb = sum(len(v) * (st.mean(v) - gm) ** 2 for v in g.values())
    ssw = sum(sum((x - st.mean(v)) ** 2 for x in v) for v in g.values())
    msb, msw = ssb / (K - 1), ssw / (N - K)
    n0 = (N - sum(len(v) ** 2 for v in g.values()) / N) / (K - 1)
    tau2 = max(0.0, (msb - msw) / n0)
    return {"states": K, "n": N, "tau2": r4(tau2), "sigma2": r4(msw), "n0": round(n0, 2),
            "between_share": r4(tau2 / (tau2 + msw)) if tau2 + msw else None,
            "state_means": {s: r4(st.mean(v)) for s, v in sorted(g.items())}}


# --------------------------------------------------------------------------- diagnose


def cmd_diagnose() -> None:
    lots = json.loads(EL.OUT.read_text())
    T = train_points()
    feats = chosen_feats(lots)
    hs = hide_state(T, feats)
    hc = hide_county(T, feats)
    # Check: the recomputed errors equal the committed ones (so the diagnosis reads the production validation).
    com_s = {e["geoid"]: e["error"] for e in lots["lot_count"]["errors_hide_one_state"]}
    com_c = {e["geoid"]: e["error"] for e in lots["lot_count"]["errors"]}
    assert len(hs) == len(com_s) and all(abs(e["error"] - com_s[e["geoid"]]) < 1e-9 for e in hs), "hide-one-state errors differ"
    assert all(abs(e["error"] - com_c[e["geoid"]]) < 1e-9 for e in hc), "hide-one-county errors differ"

    before_state = score(empirical_ranges(hs, "state"), "e119|before|state")
    before_county = score(empirical_ranges(hc, "geoid"), "e119|before|county")

    # (A) between-state variance
    comp_s, comp_c = one_way(hs), one_way(hc)
    mean_s = defaultdict(list)
    for e in hs:
        mean_s[e["state"]].append(e["error"])
    mean_s = {s: st.mean(v) for s, v in mean_s.items()}
    oracle = [dict(e, error=e["error"] - mean_s[e["state"]]) for e in hs]
    # pool unchanged (other states' errors as published); only the held-out state's own shift removed
    rng = empirical_ranges(hs, "state")
    oracle_ranges = [dict(r, y=r["y"] - mean_s[r["state"]]) for r in rng]
    oracle_score = score(oracle_ranges, "e119|oracle|state")
    # (B) borrowing too confident
    weights = defaultdict(int)
    for p in T:
        weights[p["state"]] += 1
    N = len(T)
    w = {s: n / N for s, n in weights.items()}
    sum_w2 = sum(x * x for x in w.values())
    comp = {}
    for s in sorted(weights):
        pool = [x for x in hs if x["state"] != s]
        cnt = defaultdict(int)
        for x in pool:
            cnt[x["state"]] += 1
        shares = {k: v / len(pool) for k, v in cnt.items()}
        top = max(shares, key=shares.get)
        comp[s] = {"pool_n": len(pool), "largest_state": top, "largest_share": r4(shares[top]),
                   "effective_states": round(1 / sum(x * x for x in shares.values()), 2)}
    balanced = score(weighted_ranges(hs, "state"), "e119|balanced|state")
    # production's own draw pool: hide-one-county errors; for a held-out state, the other states' ones
    hc_by = {e["geoid"]: e for e in hc}
    prod_pool_ranges = []
    for e in hs:
        pool = sorted(x["error"] for x in hc if x["class"] == e["class"] and x["state"] != e["state"])
        if len(pool) < MIN_POOL:
            continue
        prod_pool_ranges.append({"geoid": e["geoid"], "state": e["state"], "class": e["class"], "y": e["error"],
                                 **{f"q{round(100 * p)}": H._q(pool, p) for p in (0.1, 0.25, 0.75, 0.9)}})
    prod_pool = score(prod_pool_ranges, "e119|prodpool|state")
    # the refit shift: how far hiding the state moves its own counties' estimates (hide-one-state minus hide-one-county)
    shift = defaultdict(list)
    for e in hs:
        shift[e["state"]].append(e["error"] - hc_by[e["geoid"]]["error"])
    # (C) state-level differences in inputs
    rich = EL.LOT_MODELS["log_density_attached_pre1940"]
    hs_rich = hide_state(T, rich)
    comp_rich = one_way(hs_rich)
    zoning = json.loads((ROOT / "validation/zoning_validation.json").read_text())

    gap80 = 0.80 - before_state["coverage_80"]
    gap50 = 0.50 - before_state["coverage_50"]
    doc = {
        "id": "E-119", "decision": "D-153",
        "what": "diagnosis of the eligible-lot ranges' under-coverage when a whole state is held out (before any pre-registration; no setting fitted or changed)",
        "inputs": {"validation": "validation/eligible_lots_validation.json (recomputed here from validation/eligible_lots_truth.json and ACS; identical errors asserted)",
                   "counties": len(T), "states": len(weights), "by_state": dict(sorted(weights.items())),
                   "locked_counties": "never read (split 'train' only; crossval.assert_untouched on every fit)",
                   "sealed_county_years": "not applicable: the lot-count family reads no permit table"},
        "definitions": {
            "error": "log(parcels / estimate), estimate = ACS single-family detached homes x the density-class ratio fitted without the held-out unit",
            "range_before": "humming.loo_rows: 10th-90th (25th-75th) percentile of the other states' hide-one-state errors in the same density class (pool >= 5)",
            "independent_cases": "states (9); every coverage CI is the state-cluster bootstrap (humming.cluster_ci, 2,000 replicates)",
        },
        "before": {"hide_one_state": public(before_state), "hide_one_county": public(before_county)},
        "cause_A_between_state_variance": {
            "finding": "the hide-one-state error is largely a shift shared by a state's counties; the borrowed range carries other states' total spread but not the held-out state's own shift around a centre that leans on other states",
            "components_hide_one_state": comp_s,
            "components_hide_one_county": comp_c,
            "oracle_state_shift_removed": {"coverage_80": oracle_score["coverage_80"], "coverage_50": oracle_score["coverage_50"],
                                           "by_state": oracle_score["by_state"]},
            "share_of_gap_80": r4((oracle_score["coverage_80"] - before_state["coverage_80"]) / gap80),
            "share_of_gap_50": r4((oracle_score["coverage_50"] - before_state["coverage_50"]) / gap50),
            "note": "share of gap = coverage gained by removing each held-out state's own mean error, over the distance to nominal (0.80 / 0.50); the remainder is within-state spread, mostly Indiana's (70 of 193 counties)",
        },
        "cause_B_borrowing_too_confident": {
            "finding": "the national ratio and every borrowed pool lean on one or two states (Indiana is 36% of the fit); the empirical pool's spread is the spread among the borrowed states' counties, not the uncertainty of a new state's shift",
            "fit_weights_by_state": {s: r4(x) for s, x in sorted(w.items())},
            "sum_of_squared_weights": r4(sum_w2),
            "centre_variance_factor": r4(1 + sum_w2),
            "centre_variance_note": "a new state's shift from the count-weighted national centre has variance tau2 x (1 + sum w^2): the centre itself is a noisy average of few states",
            "pool_composition_when_held_out": comp,
            "state_balanced_pool": {"coverage_80": balanced["coverage_80"], "coverage_50": balanced["coverage_50"],
                                    "median_width_rel_80": balanced["median_width_rel_80"]},
            "production_pool_other_states_hide_one_county": {"coverage_80": prod_pool["coverage_80"], "coverage_50": prod_pool["coverage_50"],
                                                             "median_width_rel_80": prod_pool["median_width_rel_80"],
                                                             "note": "the pool production actually draws from (hide-one-county errors), restricted to other states: what a state without parcel data gets today"},
            "refit_shift_when_state_hidden": {s: r4(st.mean(v)) for s, v in sorted(shift.items())},
        },
        "cause_C_state_level_input_differences": {
            "finding": "richer county features do not remove the state shifts; zoning does not enter this row",
            "components_hide_one_state_log_density_attached_pre1940": comp_rich,
            "tau2_change_vs_chosen": r4(comp_rich["tau2"] - comp_s["tau2"]),
            "zoning": {"enters_lot_count": False,
                       "note": "the lot count is ACS detached homes x a parcel ratio; zoning shares (D-045 siblings) enter only the missing-middle scenario after the lot count. Their own hide-one-state miss is large (context only, a different family with no criterion 1 row)",
                       "sibling_zoning_hide_one_state": zoning["hide_one_state"]["all"]},
            "parcel_coding": "not measured: the shifts are shared by a state's counties, which points to state-wide parcel coding conventions (eligibility.yaml notes homes on farm parcels coded agricultural), but no county feature in the data measures coding, so this is a reading, not a test",
        },
        "conclusion": ("Cause A dominates: removing each held-out state's own shift lifts 80% coverage from "
                       f"{before_state['coverage_80']} to {oracle_score['coverage_80']} and 50% from {before_state['coverage_50']} to {oracle_score['coverage_50']}. "
                       "Cause B compounds it: the centre and pools lean on Indiana and the empirical pool has no term for a new state's shift. "
                       "Cause C does not explain it (richer features leave the between-state variance in place; zoning does not enter). "
                       "Remedy class: a between-state variance component estimated from hide-one-state errors, with partial pooling (D-136) toward a state's own counties where they exist."),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "diagnosis.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: doc[k] for k in ("before",)}, indent=1)[:3000])
    print(doc["conclusion"])


# --------------------------------------------------------------------------- candidate (pre-registered E-119)

OUT_RUNS = ROOT / "outputs/e119"
STATES = {"42": "PA", "33": "NH"}
SCENARIOS = ["adu_benchmark", "missing_middle_benchmark"]
# Pre-registered tolerances (E-119 rule; fixed before any candidate result was seen).
TOL_COUNTY_NOMINAL = 0.03   # county hold-out: |coverage - nominal| may grow by at most 0.03 (80% and 50%), and stay in band
TOL_COUNTY_IS = 1.05        # county hold-out interval scores (80%, 50%): at most 5% worse
TOL_MEDIAN = 0.02           # PA and NH ADU and missing-middle five-year medians: within 2%; baseline exactly unchanged
TOL_WIDTH = 1.15            # widths: county hold-out median 80% width and PA/NH ADU and missing-middle p10-p90 at most 15% wider


def cmd_score() -> None:
    lots = json.loads(EL.OUT.read_text())
    T = train_points()
    feats = chosen_feats(lots)
    hs, hc = hide_state(T, feats), hide_county(T, feats)
    pooled = EL.pooled_holdout_ranges(T, feats)
    res = {
        "before": {"hide_one_state": public(score(empirical_ranges(hs, "state"), "e119|before|state")),
                   "hide_one_county": public(score(empirical_ranges(hc, "geoid"), "e119|before|county"))},
        "after": {"hide_one_state": score(pooled["hide_one_state"], "e119|after|state"),
                  "hide_one_county": score(pooled["hide_one_county"], "e119|after|county")},
        "components_full_training_set": {k: lots["lot_count"]["state_pooling"][k] for k in ("between_state_variance", "within_state_variance", "states")},
    }
    # Interval-score change after - before, county by county, state-cluster bootstrap SE (same counties scored).
    for hold in ("hide_one_state", "hide_one_county"):
        b = {r["geoid"]: r for r in (empirical_ranges(hs, "state") if hold == "hide_one_state" else empirical_ranges(hc, "geoid"))}
        a = {r["geoid"]: r for r in pooled[hold]}
        both = sorted(set(a) & set(b))
        for L, alpha, lo, hi in ((80, 0.2, "q10", "q90"), (50, 0.5, "q25", "q75")):
            d = [interval_score(a[g][lo], a[g][hi], a[g]["y"], alpha) - interval_score(b[g][lo], b[g][hi], b[g]["y"], alpha) for g in both]
            res["after"][hold][f"interval_score_{L}_change"] = H.cluster_mean_se(d, [a[g]["state"] for g in both], f"e119|d{L}|{hold}")
        res["after"][hold] = public(res["after"][hold])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "score.json").write_text(json.dumps(res, indent=1) + "\n")
    for k in ("before", "after"):
        for hold in ("hide_one_state", "hide_one_county"):
            x = res[k][hold]
            print(f"{k:6s} {hold:16s} 80 {x['coverage_80']} {x['ci95_80']} 50 {x['coverage_50']} {x['ci95_50']} "
                  f"IS80 {x['interval_score_80']['mean']} IS50 {x['interval_score_50']['mean']} w80 {x['median_width_rel_80']}")


def cmd_headlines() -> None:
    from concurrent.futures import ThreadPoolExecutor

    def one(j):
        mode, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--lot-state-pooling", mode, "--out-dir", str(OUT_RUNS / f"headline_{mode}")]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(m, s) for m in ("off", "on") for s in STATES]))


def headline(mode: str, s: str) -> dict:
    run = json.loads((OUT_RUNS / f"headline_{mode}/run_{s}.json").read_text())
    q = lambda x: {k: round(x[k]) for k in ("p10", "p50", "p90")}
    out = {"run_id": run["run_id"], "baseline": q(run["baseline"]["five_year_total"])}
    for sc in run["scenarios"]:
        if sc["scenario"] in SCENARIOS:
            out[sc["scenario"]] = q(sc["increment_vs_baseline"]["five_year_total"])
    cs = run["eligible_lots"]["counties"]
    out["eligible_lots_national_estimate_counties"] = sum(1 for c in cs if c["basis"] == "national estimate")
    out["eligible_lots_sum_of_county_p50"] = round(sum(c["eligible_lots"]["p50"] for c in cs))
    return out


def cmd_gates() -> None:
    sc = json.loads((OUT_DIR / "score.json").read_text())
    bs, as_ = sc["before"]["hide_one_state"], sc["after"]["hide_one_state"]
    bc, ac = sc["before"]["hide_one_county"], sc["after"]["hide_one_county"]
    heads = {f"{STATES[s]}_{m}": headline(m, s) for s in STATES for m in ("off", "on")}
    moves, widths = {}, {}
    for s in STATES.values():
        o, n = heads[f"{s}_off"], heads[f"{s}_on"]
        for k in SCENARIOS:
            moves[f"{s}_{k}_p50"] = r4(n[k]["p50"] / o[k]["p50"] - 1)
            widths[f"{s}_{k}_p10_p90"] = r4((n[k]["p90"] - n[k]["p10"]) / (o[k]["p90"] - o[k]["p10"]))
        moves[f"{s}_baseline_p50"] = r4(n["baseline"]["p50"] / o["baseline"]["p50"] - 1)
    near = lambda a, b, nom: abs(a - nom) <= abs(b - nom) + TOL_COUNTY_NOMINAL
    gates = {
        "T1_state_coverage_in_band": 0.70 <= as_["coverage_80"] <= 0.90 and 0.40 <= as_["coverage_50"] <= 0.60,
        "T2_state_interval_scores_improve": as_["interval_score_80"]["mean"] < bs["interval_score_80"]["mean"] and as_["interval_score_50"]["mean"] < bs["interval_score_50"]["mean"],
        "N1_county_coverage_in_band_and_within_0_03": (0.70 <= ac["coverage_80"] <= 0.90 and 0.40 <= ac["coverage_50"] <= 0.60
                                                       and near(ac["coverage_80"], bc["coverage_80"], 0.8) and near(ac["coverage_50"], bc["coverage_50"], 0.5)),
        "N2_county_interval_scores_within_5pct": (ac["interval_score_80"]["mean"] <= TOL_COUNTY_IS * bc["interval_score_80"]["mean"]
                                                  and ac["interval_score_50"]["mean"] <= TOL_COUNTY_IS * bc["interval_score_50"]["mean"]),
        "N3_pa_nh_medians_within_2pct_baseline_unchanged": all(abs(v) <= TOL_MEDIAN for k, v in moves.items() if "baseline" not in k)
                                                           and all(v == 0 for k, v in moves.items() if "baseline" in k),
        "N4_widths_not_inflated": (ac["median_width_rel_80"] <= TOL_WIDTH * bc["median_width_rel_80"] and all(v <= TOL_WIDTH for v in widths.values())),
    }
    res = {"id": "E-119", "decision_record": "D-153",
           "candidate": "state pooling: partially pooled state shift + between-state normal term (variance from hide-one-state errors) + within-state errors (pipeline/eligible_lots.py state_pooling)",
           "score": sc, "headlines_pa_nh_five_year": heads, "median_moves": moves, "width_ratios": widths,
           "tolerances": {"county_nominal": TOL_COUNTY_NOMINAL, "county_interval_score": TOL_COUNTY_IS, "median": TOL_MEDIAN, "width": TOL_WIDTH},
           "weakness": "9 independent states: the state-clustered 95% CI on state hold-out coverage is wide (see ci95_80 / ci95_50); the gates use point estimates, so this test can detect only gross miscalibration",
           "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"gates": gates, "moves": moves, "widths": widths}, indent=1))
    print(res["decision"])


def cmd_retro() -> None:
    """Report only (added after the gates ran; not a gate): the six tuning retrocasts re-run as of their dates with
    state pooling off and on, as E-115 did. Tuning cases only (in-sample; never a sealed case)."""
    from concurrent.futures import ThreadPoolExecutor

    from pipeline.e105_anchor import CASES, SEALED_NEVER, actual
    from pipeline.retrocast import extract, interval_score as retro_is, load_case, run_command

    def one(j):
        case_id, mode = j
        assert case_id in CASES and case_id not in SEALED_NEVER
        case = load_case(case_id)
        run_dir = OUT_RUNS / "retro" / mode / case_id
        run_dir.mkdir(parents=True, exist_ok=True)
        cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}") + ["--lot-state-pooling", mode]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(f"{case_id} {mode}: run failed\n{p.stderr or p.stdout}")
        q = extract(json.loads((run_dir / f"run_{case['state']}.json").read_text()), case["forecast"])
        y = actual(case_id)
        return {"case": case_id, "mode": mode, "p10": round(q["p10"]), "p50": round(q["p50"]), "p90": round(q["p90"]),
                "inside_80": q["p10"] <= y <= q["p90"], "is_over_actual": round(retro_is(q, y) / y, 4)}

    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, [(c, m) for m in ("off", "on") for c in CASES]))
    (OUT_DIR / "retro.json").write_text(json.dumps(rows, indent=1) + "\n")
    for r in rows:
        print(r)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["diagnose", "score", "headlines", "gates", "retro"])
    {"diagnose": cmd_diagnose, "score": cmd_score, "headlines": cmd_headlines, "gates": cmd_gates, "retro": cmd_retro}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
