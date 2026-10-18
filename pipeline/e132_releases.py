"""E-132 (D-166): re-test of the pooled older-owner release ranges with a two-parameter range shape.

What:   E-128 (D-158) was rejected: its free three-parameter shared triangles were poorly identified (leave-one-state-out
        modes swung onto their own ends), and the release-speed stress test, which reads each range's ends, moved with
        them. E-132 keeps E-128's mechanism and gates and changes only:
          shape     — symmetric relative triangular (mode, half-width) fitted to the same five quantiles, a second start
                      as a convergence check, then the mode rescaled so the combined draws' median equals mu
                      (pipeline/release_backtest.py fit_pooled shape "sym2");
          N2        — stated with the small-count floor (within 10% or 2 areas, whichever is larger; the same numbers as
                      E-128, now named as the floor);
          N5        — the sensitivity panel is judged on its top drivers, not on any reorder (see TOP_K and cmd_fielddiff);
          T3        — compared on unrounded interval scores.
          score / headlines / apply / gates / fielddiff as pipeline.e128_releases.
Data:   as E-128 (decennial owner cohorts of PA, NH, FL, OH, MN, AZ); masked states (WA, NC, MI, MT) reported pass/fail only.
Output: validation/experiments/e132/{score,headlines_before,headlines_after,release_fit_candidate,result,golden_field_diff}.json
Usage:  uv run python -m pipeline.e132_releases score|fit|headlines --label before|after|apply|gates --before-ref REV|fielddiff
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

from pipeline import e128_releases as E
from pipeline import release_backtest as R

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/experiments/e132"
SHAPE = "sym2"
TOP_K = 5  # N5: the drivers a reader sees (the panel lists every drawn parameter)
TOP_SHARE_TOL = 0.01  # N5: each top-driver share within 1 point
RELEASE_IDS = re.compile(r"^dg_release_")


def cmd_score() -> None:
    cohorts = R.load_cohorts(R.ALL_STATES)
    before = R.holdout(cohorts, False, E.V1, {b: 0.0 for b in E.BANDS})
    cand = R.holdout(cohorts, True, E.V1, {}, SHAPE)
    out = {"id": "E-132", "decision": "D-166", "shape": SHAPE, "scored_states": [E.ABBR[s] for s in E.VALIDATION_STATES],
           "before_mechanism": before["mechanism"], "candidate_mechanism": cand["mechanism"] + f"; shape {SHAPE}", "cohorts": {},
           "candidate_fits_leave_one_state_out": {E.ABBR[h]: f for h, f in cand["fits"].items()}}
    for cohort in E.COHORTS:
        b, c = before["cohorts"][cohort], cand["cohorts"][cohort]
        out["cohorts"][cohort] = {"before": E._metrics(b, f"{cohort}|b"), "candidate": E._metrics(c, f"{cohort}|c"),
                                  "interval_score_change": E._is_diff(b, c, cohort),
                                  "unrounded_interval_score": {k: {lv: sum(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) for r in rows) / len(rows)
                                                                   for lv, a in E.LEVELS.items()} for k, rows in (("before", b), ("candidate", c))}}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "score.json").write_text(json.dumps(out, indent=1, default=lambda x: round(x, 6)) + "\n")
    for k, v in out["cohorts"].items():
        print(k, {x: {y: v[x][y] for y in ("coverage_80", "coverage_50", "interval_score_80", "interval_score_50")} for x in ("before", "candidate")})


def cmd_fit() -> None:
    f = R.fit_pooled(R.load_cohorts(R.ALL_STATES), R.ALL_STATES, SHAPE)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "release_fit_candidate.json").write_text(json.dumps({"description": "E-132 (D-166) candidate: pooled release ranges, symmetric two-parameter shape, all six states", **f}, indent=1) + "\n")
    print(json.dumps({"rates": f["rates"], "county_sd": f["county_sd"]}, indent=1))


def cmd_headlines(label: str) -> None:
    out = {"label": label, "states": {}}
    for fips, ab in E.HEADLINE_STATES.items():
        od = ROOT / f"outputs/e132/{label}"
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
    (OUT_DIR / f"headlines_{label}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({ab: {k: x[k] for k in ("net_homes_five_year_total", "long_range_release_speed_multipliers", "state_releases_2027_2031_sum_of_county_p50")}
                      for ab, x in out["states"].items()}, indent=1))


def cmd_apply() -> None:
    """Write the candidate into assumptions/demographics.yaml (E-128's writer, reading E-132's fit)."""
    src = OUT_DIR / "release_fit_candidate.json"
    dst = ROOT / "validation/experiments/e128/release_fit_candidate.json"
    keep = dst.read_text()
    try:
        dst.write_text(src.read_text())
        E.cmd_apply()
    finally:
        dst.write_text(keep)
    path = ROOT / "assumptions/demographics.yaml"
    path.write_text(path.read_text().replace("(E-128, D-158; validation/experiments/e128/release_fit_candidate.json)",
                                             "(E-132, D-166; validation/experiments/e132/release_fit_candidate.json)").replace(
        "on the drawn rate (E-128)", "on the drawn rate (E-128, E-132)"))


def cmd_gates(before_ref: str) -> None:
    sc = json.loads((OUT_DIR / "score.json").read_text())
    hb, ha = (json.loads((OUT_DIR / f"headlines_{x}.json").read_text())["states"] for x in ("before", "after"))
    hum_b = json.loads(subprocess.run(["git", "show", f"{before_ref}:validation/humming.json"], cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    hum_a = json.loads((ROOT / "validation/humming.json").read_text())
    g: dict = {}
    for cohort in E.COHORTS:
        c, u = sc["cohorts"][cohort]["candidate"], sc["cohorts"][cohort]["unrounded_interval_score"]
        g[f"T1_{cohort}_80_in_70_90"] = 0.70 <= c["coverage_80"] <= 0.90
        g[f"T2_{cohort}_50_in_40_60"] = 0.40 <= c["coverage_50"] <= 0.60
        g[f"T3_{cohort}_interval_score_lower_80_and_50"] = all(u["candidate"][lv] < u["before"][lv] for lv in E.LEVELS)
    rb, ra = E._crit1_rows(hum_b), E._crit1_rows(hum_a)
    key = lambda k: (k[0], k[1], k[2].split(" [")[0])  # release rows carry their as-published label
    ra = {key(k): v for k, v in ra.items()}
    moved = [k for k in rb if not k[2].startswith("releases,") and (key(k) not in ra or any(
        (rb[k][f] is None) != (ra[key(k)][f] is None) or (rb[k][f] is not None and abs(rb[k][f] - ra[key(k)][f]) > 0.005) for f in ("coverage_80", "coverage_50"))
        or rb[k]["status_80"] != ra[key(k)]["status_80"] or rb[k]["status_50"] != ra[key(k)]["status_50"])]
    g["N1_other_criterion_1_rows_unchanged_within_0_005"] = not moved
    f2, f3, f4 = [], [], []
    for ab in E.HEADLINE_STATES.values():
        fb, fa = dict(E._flags(hb[ab]["long_range_counts"])), dict(E._flags(ha[ab]["long_range_counts"]))
        f2 += [f"{ab} {k}: {fb.get(k)} -> {fa.get(k)}" for k in sorted(set(fb) | set(fa)) if fa.get(k) is None or fb.get(k) is None or not E._within(fb[k], fa[k], E.FLAG_REL, E.FLAG_ABS)]
        if not E._within(hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"], E.TOL_REL, E.TOL_ABS):
            f3.append(f"{ab} net homes")
        for w in ("balance_2027_2031", "balance_2027_2036", "balance_2027_2040"):
            if not E._within(hb[ab]["long_range_state_balance"]["baseline"][w]["p50"], ha[ab]["long_range_state_balance"]["baseline"][w]["p50"], E.TOL_REL, E.TOL_ABS):
                f3.append(f"{ab} long-range {w}")
        f4 += [f"{ab} {geo}" for geo, x in hb[ab]["county_balance_2027_2031"].items()
               if not E._within(x["p50"], ha[ab]["county_balance_2027_2031"][geo]["p50"], E.TOL_REL, E.TOL_ABS)]
    g["N2_long_range_flag_counts_small_count_floor_10pct_or_2"] = not f2
    g["N3_net_homes_and_long_range_medians_within_2pct_or_2"] = not f3
    g["N4_D062_county_balances_within_2pct_or_2"] = not f4
    res = {"id": "E-132", "decision": "D-166", "gates": g, "adopt": False, "failures": {"N1": [" | ".join(k) for k in moved], "N2": f2, "N3": f3, "N4": f4},
           "before_ref_for_humming": before_ref,
           "headlines": {ab: {"net_homes_p50": [hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"]],
                              "state_releases_sum_county_p50": [hb[ab]["state_releases_2027_2031_sum_of_county_p50"], ha[ab]["state_releases_2027_2031_sum_of_county_p50"]],
                              "speed_multipliers": [hb[ab]["long_range_release_speed_multipliers"], ha[ab]["long_range_release_speed_multipliers"]]}
                         for ab in E.HEADLINE_STATES.values()},
           "note": "adopt is set by fielddiff once N5 is known"}
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("gates", "headlines")}, indent=1), "\nN2 failures:", len(f2))


def _top(shares: list[dict]) -> list[tuple[str, float]]:
    return [(x["id"], x["share"]) for x in sorted(shares, key=lambda x: -x["share"])[:TOP_K]]


def cmd_fielddiff(before: str, after: str) -> None:
    """N5 (E-132 definition): outside the release-related paths nothing moves except the sensitivity panels'
    squared-correlation variance shares (and their 'other' remainder); for those, every scenario's top-5 drivers keep
    the same ids in the same order, each share within 0.01, and no release-rate parameter enters a top 5. The tornado
    (one input at a time) and every other field must be unchanged. Masked states: pass/fail only."""
    allow = re.compile(E.ALLOWED)
    out: dict = {"definition": cmd_fielddiff.__doc__, "allowed": E.ALLOWED, "modes": {}}
    ok, strict = True, True
    for mode in ("fixtures", "live"):
        out["modes"][mode] = {}
        for fb in sorted((Path(before) / mode).glob("run_*.json")):
            fips = fb.stem.split("_")[1]
            jb, ja = json.loads(fb.read_text()), json.loads((Path(after) / mode / fb.name).read_text())
            b, a = dict(E._leaves(jb)), dict(E._leaves(ja))
            moved = [k for k in set(a) | set(b) if a.get(k) != b.get(k) and not allow.search(k)]
            other = [k for k in moved if not re.match(r"^sensitivity\.scenarios\.[^.]+\.variance\.(shares\[|other$)", k)]
            top_ok, release_in_top = True, False
            detail = {}
            for name, sb in jb.get("sensitivity", {}).get("scenarios", {}).items():
                tb, ta = _top(sb["variance"]["shares"]), _top(ja["sensitivity"]["scenarios"][name]["variance"]["shares"])
                same = [x for x, _ in tb] == [x for x, _ in ta] and all(abs(p - q) <= TOP_SHARE_TOL for (_, p), (_, q) in zip(tb, ta))
                rel = any(RELEASE_IDS.match(x) for x, _ in ta)
                top_ok &= same
                release_in_top |= rel
                detail[name] = {"top5_same": same, "release_rate_in_top5": rel}
            passed = not other and top_ok and not release_in_top
            ok &= passed
            strict &= not moved
            out["modes"][mode][fips] = {"pass": passed, "strict_pass": not moved} if fips in E.MASKED else {
                "pass": passed, "strict_pass": not moved, "fields_outside_allowed": len(moved), "outside_variance_shares": len(other), "scenarios": detail}
    out["N5_top_drivers_unchanged"] = ok
    out["N5_strict_E128_version_reported_not_gating"] = strict
    (OUT_DIR / "golden_field_diff.json").write_text(json.dumps(out, indent=1) + "\n")
    res = json.loads((OUT_DIR / "result.json").read_text())
    res["gates"]["N5_top_drivers_unchanged"] = ok
    res["adopt"] = all(res["gates"].values())
    res["reported_not_gating"] = {"N5_strict_E128_version": strict}
    res.pop("note", None)
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"N5": ok, "adopt": res["adopt"]}))


# --------------------------------------------------------------------------- migration diagnosis (Paul, 2026-10-18; before the revised registration)


def _ols(x: list[float], y: list[float]) -> float:
    mx, my = sum(x) / len(x), sum(y) / len(y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x)


def cmd_migration() -> None:
    """Does older-age in-migration explain the 65-74 -> 75-84 offset (+0.07 log) and its FL/AZ concentration?
    (1) Realized cohort migration 2010 -> 2020 (diagnostic only, not real-time): log of the cohort's household count
        ratio (owners + renters, decennial) minus log person survival from the NCHS state life tables (ages 65-74 over
        ten years, sexes averaged). Household and person survival differ (a household outlives one death of a couple),
        so the level is not identified: it is read relative to the low-migration states (PA, NH, OH, MN).
    (2) The D-062 component as published (Vintage 2025): each county's 2020 -> 2025 residual net migration of ages
        65-74 (annual log rate). Postdates the 2010-2020 window, so it fails the real-time rule as an input to that
        back-test; shown only as a check that the realized measure ranks counties as the model's own component does.
    Terms: decennial census and Census population estimates are public domain; NCHS life tables public domain."""
    import math
    import statistics as st
    import polars as pl
    S = R.ALL_STATES
    errs = R.errors(R.load_cohorts(S)["65_74_to_75_84"], "65_74_to_75_84")
    lt = pl.read_parquet(R.ROOT / "data/processed/life_tables_state.parquet").filter(pl.col("state_fips").is_in(S + ["00"]))
    q = {(s, x, a): v for s, x, a, v in lt.select("state_fips", "sex", "age", "qx").iter_rows()}
    qx = lambda s, sex, a: q.get((s, sex, a), q.get(("00", sex, a), 0.2))
    def surv(s: str, yrs: int, ages=range(65, 75)) -> float:
        out = []
        for sex in "MF":
            for a0 in ages:
                p = 1.0
                for k in range(yrs):
                    p *= 1 - qx(s, sex, a0 + k)
                out.append(p)
        return st.fmean(out)
    sv = {s: surv(s, 10) for s in S}
    pop = pl.read_parquet(R.ROOT / "data/processed/population_county_age_sex.parquet").filter(pl.col("geoid").str.slice(0, 2).is_in(S), pl.col("year").is_in([2020, 2025]))
    P = {(g, y, a, sx): v for g, y, a, sx, v in pop.select("geoid", "year", "age", "sex", "population").iter_rows()}
    for r in errs:
        r["lnM"] = math.log(r["t20"] / r["t10"]) - math.log(sv[r["state"]])
        num = den = 0.0
        for sx in "MF":
            for a in range(65, 75):
                p5 = 1.0
                for k in range(5):
                    p5 *= 1 - qx(r["state"], sx, a + k)
                num += P.get((r["geoid"], 2025, a + 5, sx), 0)
                den += P.get((r["geoid"], 2020, a, sx), 0) * p5
        r["m25"] = math.log(num / den) / 5 if num > 0 and den > 0 else None
    V = [r for r in errs if r["state"] in E.VALIDATION_STATES]
    low = ["42", "33", "39", "27"]
    base = st.fmean(r["lnM"] for r in errs if r["state"] in low)
    by = {E.ABBR[s]: {"counties": len(rs), "mean_error": E.r4(st.fmean(r["e"] for r in rs)), "mean_lnM": E.r4(st.fmean(r["lnM"] for r in rs)),
                      "mean_error_net_of_migration": E.r4(st.fmean(r["e"] - (r["lnM"] - base) for r in rs)),
                      "mean_2020_2025_rate_65_74": E.r4(st.fmean(r["m25"] for r in rs if r["m25"] is not None))}
          for s in S for rs in [[r for r in errs if r["state"] == s]]}
    dm = lambda rs, k: [r[k] - st.fmean(x[k] for x in rs if x["state"] == r["state"]) for r in rs]
    gap = lambda k: st.fmean(r[k] for r in V if r["state"] in ("12", "04")) - st.fmean(r[k] for r in V if r["state"] in ("39", "27"))
    m = [r for r in V if r["m25"] is not None]
    out = {"id": "E-132", "decision": "D-166", "what": cmd_migration.__doc__, "by_state": by,
           "fresh_counties": {"n": len(V), "corr_error_lnM": E.r4(st.correlation([r["lnM"] for r in V], [r["e"] for r in V])),
                              "slope_error_on_lnM": E.r4(_ols([r["lnM"] for r in V], [r["e"] for r in V])),
                              "within_state_slope": E.r4(_ols(dm(V, "lnM"), dm(V, "e"))),
                              "mean_error": E.r4(st.fmean(r["e"] for r in V)),
                              "mean_error_net_of_migration": E.r4(st.fmean(r["e"] - (r["lnM"] - base) for r in V)),
                              "share_of_offset_explained": E.r4(1 - st.fmean(r["e"] - (r["lnM"] - base) for r in V) / st.fmean(r["e"] for r in V)),
                              "gap_FL_AZ_minus_OH_MN": {"error": E.r4(gap("e")), "lnM": E.r4(gap("lnM"))},
                              "corr_error_2020_2025_rate": E.r4(st.correlation([r["m25"] for r in m], [r["e"] for r in m])),
                              "corr_lnM_2020_2025_rate": E.r4(st.correlation([r["m25"] for r in m], [r["lnM"] for r in m]))},
           "reading": ("Older-age migration does not explain the FL/AZ excess: FL/AZ exceed OH/MN by about 0.07 in error with almost no gap in "
                       "realized cohort migration (0.002). The share of the common offset that migration explains is not identified (the "
                       "measure's level depends on household vs person survival; 'share_of_offset_explained' uses PA, NH, OH and MN as the "
                       "anchor, and OH has the highest measured value, so that figure is not a measured share). The within-state slope "
                       "is largely mechanical (error and measure share the household-count ratio) and restates E-128's diagnosis (E). "
                       "No migration term is added; the two-parameter shape goes ahead as planned. A real-time migration input for the "
                       "2010-2020 back-test (2000-2010 residuals) is not in the repository.")}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "migration_diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("by_state", "fresh_counties")}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["migration", "score", "fit", "headlines", "apply", "gates", "fielddiff"])
    ap.add_argument("--label", choices=["before", "after"])
    ap.add_argument("--before-ref")
    ap.add_argument("--before-dir", default="outputs/e132/golden_before")
    ap.add_argument("--after-dir", default="outputs/golden")
    a = ap.parse_args()
    if a.cmd == "headlines":
        if not a.label:
            ap.error("headlines needs --label")
        cmd_headlines(a.label)
    elif a.cmd == "gates":
        if not a.before_ref:
            ap.error("gates needs --before-ref (the registration commit)")
        cmd_gates(a.before_ref)
    elif a.cmd == "fielddiff":
        cmd_fielddiff(a.before_dir, a.after_dir)
    else:
        {"migration": cmd_migration, "score": cmd_score, "fit": cmd_fit, "apply": cmd_apply}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
