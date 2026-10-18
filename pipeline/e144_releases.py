"""E-144 (D-185): older-owner release ranges by scaling production's ranges with a county term (follows E-128, E-132).

What:   The last failing calibration row (held-out state releases, owners 65-74 -> 75-84: 80% range covers 0.206 against
        0.70-0.90) was attempted by E-128 (free three-parameter shared triangles) and E-132 (two-parameter symmetric
        triangles); both fixed the row but re-shaped the D-062 ranges, which moved the release-speed stress test and the
        sensitivity panels. E-144 keeps each range's relative shape (so the speed multipliers, low end / mode and high
        end / mode, stay as they are) and changes two things only, by one estimator for every cohort (D-136):
          k  a scale on the band's (min, mode, max), so the combined draws' median equals the cohort's pooled mean error;
          s  the county term exp(s z) (existing production path, dg_release_county_sd_<band>; one z per county and draw
             shared by the bands) so the combined 10th-90th width matches the out-of-sample width of a county in an unseen
             state (shared state shift N(0, tau2 + var mu) plus within-state residuals); never used to narrow.
        Partial pooling: mu, tau2 from one-way random effects by state (precision-weighted). Cohorts in age order, each
        fitting the bands no earlier cohort fixed (pipeline/release_backtest.py fit_scale).
Commands:
        diagnose   training states only (PA, NH): why the 65-74 range misses (offset, width, components); no held-out
                   state is read.
        score      (after registration) the four held-out states (FL, OH, MN, AZ), production as it is vs the candidate
                   refitted leave-one-state-out (the scored state never in its own fit).
        fit        the six-state fit (production values if adopted) -> validation/experiments/e144/release_fit_candidate.json
        headlines  PA and NH runs (--label before|after); apply writes the fit into assumptions/demographics.yaml.
        gates      the registered rule; fielddiff the golden field diff (masked states pass/fail only).
Data:   decennial owner cohorts (data/processed decennial_tenure_by_age{,_validation}); no permit table, so no sealed
        county-year can enter; masked states (WA, NC, MI, MT) are not in these cohorts and appear in goldens as pass/fail.
Usage:  uv run python -m pipeline.e144_releases diagnose|score|fit|headlines --label X|apply|gates --before-ref REV|fielddiff
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics as st
import subprocess
from pathlib import Path

from pipeline import e128_releases as E
from pipeline import e132_releases as E2
from pipeline import release_backtest as R

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/experiments/e144"
SHAPE = "scale1"
COV_TOL = 0.03  # stated: |coverage - nominal| may not worsen by more than this (about one binomial SE at 257 counties)
IS_REL_TOL = 0.03  # stated: interval score may not rise by more than 3% of production's
REPS, SEED = 2000, 144


def cmd_diagnose() -> None:
    co = R.load_cohorts(R.TUNING_STATES)
    dists, sd = R.production_ranges()
    out = {"id": "E-144", "states": "PA, NH only (training); the held-out states are not read", "error": "log(observed share still owning / share at the demographics-v1 modes); + = model releases too many",
           "cohorts": {}}
    for cohort in R.POOLED_COHORTS:
        rows = co[cohort]
        errs = R.errors(rows, cohort)
        rng = R.county_ranges(cohort, rows, dists, sd)
        e = sorted(r["e"] for r in errs)
        m = st.median(e)
        comp = R.components(errs)
        ok = [r for r in rows if r["t20"] > 0 and r["o20"] > 0]
        hs = [math.log(r["t20"] / r["t10"]) for r in ok]
        sh = [math.log((r["o20"] / r["t20"]) / (r["o10"] / r["t10"])) for r in ok]
        ob = [math.log(r["o20"] / r["o10"]) for r in ok]
        out["cohorts"][cohort] = {
            "counties": len(e),
            "production_coverage_80": round(st.mean(r["lo80"] <= r["e"] <= r["hi80"] for r in rng), 3),
            "production_coverage_50": round(st.mean(r["lo50"] <= r["e"] <= r["hi50"] for r in rng), 3),
            "level_offset_median_error": round(m, 4), "state_means": {E.ABBR[k]: round(v, 4) for k, v in comp["means"].items()},
            "observed_p10_p90_width": round(R.quantile(e, 0.9) - R.quantile(e, 0.1), 4),
            "production_median_80_width": round(st.median(r["hi80"] - r["lo80"] for r in rng), 4),
            "coverage_80_if_production_recentred_on_the_offset": round(st.mean(r["lo80"] + m <= r["e"] <= r["hi80"] + m for r in rng), 3),
            "variance": {"log_owner_retention": round(st.pvariance(ob), 5), "log_cohort_household_retention": round(st.pvariance(hs), 5),
                         "log_owner_share_change": round(st.pvariance(sh), 5),
                         "binomial_noise_approx": round(st.mean((1 - r["o20"] / r["o10"]) / r["o20"] for r in ok), 5)},
            "median_household_retention": round(math.exp(st.median(hs)), 3), "median_owner_share_ratio": round(math.exp(st.median(sh)), 3),
        }
    out["reading"] = ("65-74 (training): an offset (owners stay more than the D-062 modes imply; recentring alone lifts 80% coverage from "
                      "about 0.25 to 0.64) and missing county spread (the observed 10th-90th width is about 1.6x production's 80% width). "
                      "The spread sits in the cohort's household count (deaths and moves; its variance is several times that of the "
                      "owner-share change in place), so it is mortality and migration at county level, not tenure switching; between-state "
                      "dispersion cannot be estimated from two states (it is from six in the fit, partially pooled). 75+ (training): "
                      "centred and already wider than its observed spread. Migration as a separate term was tested in E-132's diagnosis "
                      "and not confirmed, so E-144 adds none.")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def _cov_change_se(before: list[dict], after: list[dict], lv: str) -> float:
    """State-cluster bootstrap SE of the paired change in coverage (after minus before)."""
    import random
    b = {r["geoid"]: r for r in before}
    by: dict[str, list[float]] = {}
    for r in after:
        x = b[r["geoid"]]
        by.setdefault(r["state"], []).append(float(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"]) - float(x[f"lo{lv}"] <= x["e"] <= x[f"hi{lv}"]))
    states = sorted(by)
    rng = random.Random(SEED)
    vals = []
    for _ in range(REPS):
        d = [v for s in (rng.choice(states) for _ in states) for v in by[s]]
        vals.append(st.fmean(d))
    return st.pstdev(vals)


def cmd_score() -> None:
    cohorts = R.load_cohorts(R.ALL_STATES)
    before = R.holdout(cohorts, False, E.V1, {b: 0.0 for b in E.BANDS})
    cand = R.holdout(cohorts, True, E.V1, {}, SHAPE)
    out = {"id": "E-144", "decision": "D-185", "shape": SHAPE, "scored_states": [E.ABBR[s] for s in E.VALIDATION_STATES],
           "before_mechanism": before["mechanism"], "candidate_mechanism": cand["mechanism"].replace("pooled (E-128)", "E-144 scale1") + "; shape scale1",
           "candidate_fits_leave_one_state_out": {E.ABBR[h]: f for h, f in cand["fits"].items()}, "cohorts": {}}
    for cohort in E.COHORTS:
        b, c = before["cohorts"][cohort], cand["cohorts"][cohort]
        out["cohorts"][cohort] = {"before": E._metrics(b, f"{cohort}|b"), "candidate": E._metrics(c, f"{cohort}|c"),
                                  "coverage_change_se_state_bootstrap": {lv: round(_cov_change_se(b, c, lv), 4) for lv in E.LEVELS},
                                  "interval_score_change": E._is_diff(b, c, cohort),
                                  "unrounded_interval_score": {k: {lv: sum(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) for r in rows) / len(rows)
                                                                   for lv, a in E.LEVELS.items()} for k, rows in (("before", b), ("candidate", c))}}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "score.json").write_text(json.dumps(out, indent=1, default=lambda x: round(x, 6)) + "\n")
    for k, v in out["cohorts"].items():
        print(k, {x: {y: v[x][y] for y in ("coverage_80", "coverage_50", "interval_score_80", "interval_score_50")} for x in ("before", "candidate")}, v["coverage_change_se_state_bootstrap"])


def cmd_fit() -> None:
    f = R.fit_scale(R.load_cohorts(R.ALL_STATES), R.ALL_STATES, R.SCALE_BASE)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "release_fit_candidate.json").write_text(json.dumps({"description": "E-144 (D-185) candidate: production's release ranges scaled per cohort with a county term, all six states", **f}, indent=1) + "\n")
    print(json.dumps({"rates": f["rates"], "county_sd": f["county_sd"]}, indent=1))


def cmd_headlines(label: str) -> None:
    out = {"label": label, "states": {}}
    for fips, ab in E.HEADLINE_STATES.items():
        od = ROOT / f"outputs/e144/{label}"
        subprocess.run(["node", "cli/run.ts", "--state", fips, "--out-dir", str(od)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        run = json.loads((od / f"run_{fips}.json").read_text())
        lr, vg, dm = run["long_range_context"], run["value_gap"], run["demographics"]
        out["states"][ab] = {
            "assumptions_versions": run["assumptions_versions"],
            "net_homes_five_year_total": E._p(vg["net_homes_five_year"]["total"]),
            "long_range_counts": lr["counts"],
            "long_range_release_speed_multipliers": lr["release_speed"]["multipliers"],
            "long_range_state_balance": {k: {w: E._p(v[w]) for w in ("balance_2027_2031", "balance_2027_2036", "balance_2027_2040")} for k, v in lr["state"].items()
                                         if isinstance(v, dict) and "balance_2027_2031" in v},
            "county_balance_2027_2031": {c["geoid"]: E._p(c["balance_2027_2031"]) for c in dm["counties"]},
            "state_releases_2027_2031_sum_of_county_p50": sum(c["homes_released_by_older_owners_2027_2031"]["p50"] for c in dm["counties"]),
        }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"headlines_{label}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({ab: {k: x[k] for k in ("net_homes_five_year_total", "long_range_release_speed_multipliers", "state_releases_2027_2031_sum_of_county_p50")}
                      for ab, x in out["states"].items()}, indent=1))


def cmd_apply() -> None:
    """Write the six-state fit into assumptions/demographics.yaml (E-128's writer, reading E-144's fit) and name the shape."""
    src, dst = OUT_DIR / "release_fit_candidate.json", ROOT / "validation/experiments/e128/release_fit_candidate.json"
    keep = dst.read_text()
    try:
        dst.write_text(src.read_text())
        E.cmd_apply()
    finally:
        dst.write_text(keep)
    path = ROOT / "assumptions/demographics.yaml"
    path.write_text(path.read_text().replace("(E-128, D-158; validation/experiments/e128/release_fit_candidate.json)",
                                             "(E-144, D-185; validation/experiments/e144/release_fit_candidate.json)").replace(
        "on the drawn rate (E-128)", "on the drawn rate (E-144)"))
    rb = ROOT / "pipeline/release_backtest.py"
    rb.write_text(rb.read_text().replace('PRODUCTION_SHAPE: str | None = None  #', 'PRODUCTION_SHAPE: str | None = "scale1"  # E-144 adopted (D-185);', 1))


def cmd_gates(before_ref: str) -> None:
    sc = json.loads((OUT_DIR / "score.json").read_text())
    hb, ha = (json.loads((OUT_DIR / f"headlines_{x}.json").read_text())["states"] for x in ("before", "after"))
    hum_b = json.loads(subprocess.run(["git", "show", f"{before_ref}:validation/humming.json"], cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    hum_a = json.loads((ROOT / "validation/humming.json").read_text())
    young, old = "65_74_to_75_84", "75_plus_to_85_plus"
    cy, co = sc["cohorts"][young], sc["cohorts"][old]
    g: dict = {}
    c80b, c80a = cy["before"]["coverage_80"], cy["candidate"]["coverage_80"]
    g["T_65_74_80_in_70_90_or_up_by_1se"] = 0.70 <= c80a <= 0.90 or (c80a - c80b) > cy["coverage_change_se_state_bootstrap"]["80"]
    ob, oa = co["before"]["coverage_80"], co["candidate"]["coverage_80"]
    g["NW1_75plus_80_in_70_90_or_within_0_03"] = 0.70 <= oa <= 0.90 or abs(oa - 0.8) - abs(ob - 0.8) <= COV_TOL
    g["NW2_50pct_both_rows_within_0_03"] = all(abs(sc["cohorts"][c]["candidate"]["coverage_50"] - 0.5) - abs(sc["cohorts"][c]["before"]["coverage_50"] - 0.5) <= COV_TOL for c in E.COHORTS)
    g["NW3_interval_score_both_rows_both_levels_within_3pct"] = all(
        sc["cohorts"][c]["unrounded_interval_score"]["candidate"][lv] <= (1 + IS_REL_TOL) * sc["cohorts"][c]["unrounded_interval_score"]["before"][lv]
        for c in E.COHORTS for lv in E.LEVELS)
    rb, ra = E._crit1_rows(hum_b), E._crit1_rows(hum_a)
    key = lambda k: (k[0], k[1], k[2].split(" [")[0])
    ra = {key(k): v for k, v in ra.items()}
    moved = [k for k in rb if not k[2].startswith("releases,") and (key(k) not in ra or any(
        (rb[k][f] is None) != (ra[key(k)][f] is None) or (rb[k][f] is not None and abs(rb[k][f] - ra[key(k)][f]) > 0.005) for f in ("coverage_80", "coverage_50"))
        or rb[k]["status_80"] != ra[key(k)]["status_80"] or rb[k]["status_50"] != ra[key(k)]["status_50"])]
    g["NW4_other_calibration_rows_unchanged_within_0_005"] = not moved
    f3, f4, flags = [], [], []
    for ab in E.HEADLINE_STATES.values():
        if not E._within(hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"], E.TOL_REL, E.TOL_ABS):
            f3.append(f"{ab} net homes")
        for w in ("balance_2027_2031", "balance_2027_2036", "balance_2027_2040"):
            if not E._within(hb[ab]["long_range_state_balance"]["baseline"][w]["p50"], ha[ab]["long_range_state_balance"]["baseline"][w]["p50"], E.TOL_REL, E.TOL_ABS):
                f3.append(f"{ab} long-range {w}")
        f4 += [f"{ab} {geo}" for geo, x in hb[ab]["county_balance_2027_2031"].items()
               if not E._within(x["p50"], ha[ab]["county_balance_2027_2031"][geo]["p50"], E.TOL_REL, E.TOL_ABS)]
        fb, fa = dict(E._flags(hb[ab]["long_range_counts"])), dict(E._flags(ha[ab]["long_range_counts"]))
        flags += [f"{ab} {k}: {fb.get(k)} -> {fa.get(k)}" for k in sorted(set(fb) | set(fa)) if fa.get(k) is None or fb.get(k) is None or not E._within(fb[k], fa[k], E.FLAG_REL, E.FLAG_ABS)]
    g["NW5_net_homes_and_long_range_medians_within_2pct_or_2"] = not f3
    g["NW6_D062_county_balances_within_2pct_or_2"] = not f4
    res = {"id": "E-144", "decision": "D-185", "gates": g, "adopt": False,
           "failures": {"NW4": [" | ".join(k) for k in moved], "NW5": f3, "NW6": f4},
           "reported_not_gating": {"long_range_flag_counts_outside_10pct_or_2": flags,
                                   "speed_multipliers_unchanged": all(hb[ab]["long_range_release_speed_multipliers"] == ha[ab]["long_range_release_speed_multipliers"] for ab in E.HEADLINE_STATES.values()),
                                   "speed_multipliers_before_after": {ab: [hb[ab]["long_range_release_speed_multipliers"], ha[ab]["long_range_release_speed_multipliers"]] for ab in E.HEADLINE_STATES.values()},
                                   "note_multipliers": "the fit keeps each range's ratios exactly; the yaml writer rounds rates to 4 decimals, so the written multipliers move by rounding only"},
           "rows": {c: {k: {x: sc["cohorts"][c][k][x] for x in ("coverage_80", "ci95_80", "coverage_50", "ci95_50", "interval_score_80", "interval_score_50")} for k in ("before", "candidate")}
                    | {"coverage_change_se": sc["cohorts"][c]["coverage_change_se_state_bootstrap"]} for c in E.COHORTS},
           "headlines": {ab: {"net_homes_p50": [hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"]],
                              "state_releases_sum_county_p50": [hb[ab]["state_releases_2027_2031_sum_of_county_p50"], ha[ab]["state_releases_2027_2031_sum_of_county_p50"]]}
                         for ab in E.HEADLINE_STATES.values()},
           "before_ref_for_humming": before_ref, "note": "adopt is set by fielddiff once the golden check is known"}
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("gates", "rows", "headlines", "failures")}, indent=1), "\nflags outside floor (reported):", len(flags))


def cmd_fielddiff(before: str, after: str) -> None:
    """Goldens (registered, E-132's definition): outside release-related paths only the sensitivity panels' variance
    shares may move, with every scenario's top-5 drivers unchanged in order, shares within 0.01, and no release-rate
    parameter in a top 5; masked states pass/fail only."""
    keep_reported = json.loads((OUT_DIR / "result.json").read_text()).get("reported_not_gating", {})
    old = E2.OUT_DIR
    try:
        E2.OUT_DIR = OUT_DIR
        E2.cmd_fielddiff(before, after)
    finally:
        E2.OUT_DIR = old
    res = json.loads((OUT_DIR / "result.json").read_text())
    res["reported_not_gating"] = {**keep_reported, **res.get("reported_not_gating", {})}  # E-132's writer replaces the dict: merge back
    res["gates"]["NW7_goldens_only_release_fields_and_top_drivers_unchanged"] = res["gates"].pop("N5_top_drivers_unchanged")
    res["adopt"] = all(res["gates"].values())
    res.pop("note", None)
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"gates": res["gates"], "adopt": res["adopt"]}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["diagnose", "score", "fit", "headlines", "apply", "gates", "fielddiff"])
    ap.add_argument("--label", choices=["before", "after"])
    ap.add_argument("--before-ref")
    ap.add_argument("--before-dir", default="outputs/e144/golden_before")
    ap.add_argument("--after-dir", default="outputs/golden")
    a = ap.parse_args()
    if a.cmd == "headlines":
        if not a.label:
            ap.error("headlines needs --label")
        cmd_headlines(a.label)
    elif a.cmd == "gates":
        if not a.before_ref:
            ap.error("gates needs --before-ref")
        cmd_gates(a.before_ref)
    elif a.cmd == "fielddiff":
        cmd_fielddiff(a.before_dir, a.after_dir)
    else:
        {"diagnose": cmd_diagnose, "score": cmd_score, "fit": cmd_fit, "apply": cmd_apply}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
