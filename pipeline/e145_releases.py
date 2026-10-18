"""E-145 (D-187): older-owner release ranges, each age group with its own county spread (follows E-128,
E-132, E-144); fresh held-out states as the primary test; placebo noise for the release rows.

Paul (2026-10-18): "Retest: give each age group its own county spread. Before running, (1) build placebo noise values
for the release rows so every 'no worse' tolerance comes from measured noise, and (2) choose fresh held-out states
using row counts only, excluding Washington, North Carolina, Michigan and Montana; record the choice in the
pre-registration. Score the fresh states as the primary test and report Florida, Ohio, Minnesota and Arizona as a
disclosed fourth look."

Commands:
  select   fresh held-out states by ROW COUNTS ONLY (counties per state in data/processed/county_land_area.parquet;
           no outcome read): one per Census region, the eligible state at index (n - 1) // 2 when the region's eligible
           states are sorted by (county count, state FIPS). Excluded: WA, NC, MI, MT (no-inspection rule), FL, OH, MN,
           AZ (scored three times already), PA, NH (training), states with fewer than 5 county rows (DE, DC), Connecticut
           (its 2024 county rows are planning regions, not the census counties) and Alaska (borough changes between the
           two censuses), and Puerto Rico. -> validation/experiments/e145/fresh_states.json
  fetch    the fresh states' 2010 SF1 and 2020 DHC state files (adapters.national.census_decennial_tenure_age) into
           data/raw_asof/e145/ (git-ignored) and their tidy table into outputs/e145/decennial_tenure_by_age_fresh.parquet
           (never data/processed); URL, bytes and SHA-256 in validation/experiments/e145/provenance.json.
  placebo  SUPERSEDED (2026-10-18; pipeline/release_noise.py null is the true-null replacement): measured noise for the release rows (before any candidate run): production vs production with a NULL
           perturbation through the same release-range path (release_backtest scale and county term): every state of the
           six already-used states (PA, NH, FL, OH, MN, AZ; the fresh states are not read) gets E-144's six-state scale
           factors with the sign of log k flipped at random (seeded, balanced) and E-144's county spreads, so the
           perturbation has the candidate's size and no link to the state's outcomes; one state-clustered SE (CR1) of
           the paired county change per row and metric (80% and 50% coverage, 80% and 50% interval score).
           -> validation/noise_tolerances.json "release_rows" (seeds, commit).
  score, fit, headlines, apply, gates, fielddiff: as E-144 (pipeline/e144_releases.py), with the registered E-145 rule.
Masked states (WA, NC, MI, MT) are never selected and not in these cohorts; goldens report them pass/fail only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import statistics as st
import subprocess
from pathlib import Path

import polars as pl

from pipeline import e128_releases as E
from pipeline import release_backtest as R

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/experiments/e145"
OUT = ROOT / "outputs/e145"
RAW = ROOT / "data/raw_asof/e145"
FRESH_TABLE = OUT / "decennial_tenure_by_age_fresh.parquet"
TOLF = ROOT / "validation/noise_tolerances.json"
REGION = {"Northeast": ["09", "23", "25", "33", "34", "36", "42", "44", "50"],
          "Midwest": ["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"],
          "South": ["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"],
          "West": ["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"]}
EXCLUDED = {"53": "WA (no-inspection rule)", "37": "NC (no-inspection rule)", "26": "MI (no-inspection rule)", "30": "MT (no-inspection rule)",
            "12": "FL (scored three times)", "39": "OH (scored three times)", "27": "MN (scored three times)", "04": "AZ (scored three times)",
            "42": "PA (training)", "33": "NH (training)", "09": "CT (2024 rows are planning regions, not census counties)",
            "02": "AK (borough changes between the censuses)"}
MIN_COUNTIES = 5
USPS = {"01": "AL", "05": "AR", "06": "CA", "08": "CO", "10": "DE", "11": "DC", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN",
        "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "28": "MS", "29": "MO", "31": "NE", "32": "NV",
        "34": "NJ", "35": "NM", "36": "NY", "38": "ND", "40": "OK", "41": "OR", "44": "RI", "45": "SC", "46": "SD", "47": "TN", "48": "TX",
        "49": "UT", "50": "VT", "51": "VA", "54": "WV", "55": "WI", "56": "WY"}
PLACEBO_SEED = 145
PLACEBO_STATES = R.ALL_STATES  # PA, NH, FL, OH, MN, AZ (already used); the fresh states are not read before the run


def cmd_select() -> None:
    d = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet", columns=["geoid"])
    counts = {s: n for s, n in d.with_columns(pl.col("geoid").str.slice(0, 2).alias("s")).group_by("s").len().iter_rows()}
    out = {"rule": __doc__.split("select   ")[1].split("  fetch")[0].strip(), "source_of_counts": "data/processed/county_land_area.parquet (row counts only)", "regions": {}}
    chosen = []
    for reg, states in REGION.items():
        elig = sorted(((counts.get(s, 0), s) for s in states if s not in EXCLUDED and counts.get(s, 0) >= MIN_COUNTIES))
        pick = elig[(len(elig) - 1) // 2]
        out["regions"][reg] = {"eligible_sorted_count_fips": [[n, s, USPS.get(s, s)] for n, s in elig], "index": (len(elig) - 1) // 2,
                               "chosen": {"fips": pick[1], "usps": USPS[pick[1]], "counties": pick[0]}}
        chosen.append(pick[1])
    out["excluded"] = EXCLUDED
    out["fresh_states"] = {s: USPS[s] for s in chosen}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "fresh_states.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out["fresh_states"], {r: v["chosen"] for r, v in out["regions"].items()})


def fresh_states() -> dict[str, str]:
    return json.loads((OUT_DIR / "fresh_states.json").read_text())["fresh_states"]


def cmd_fetch() -> None:
    from adapters.national import census_decennial_tenure_age as A
    from pipeline.http import download, sha256_of
    RAW.mkdir(parents=True, exist_ok=True)
    src = {"fetch": {"states": list(fresh_states().values())}}
    log = []
    for url, name in A.files(src):
        p = RAW / name
        r = {"url": url, "bytes": p.stat().st_size, "sha256": sha256_of(p)} if p.exists() else download(url, p, timeout_s=900)
        log.append({**r, "file": name, "accessed": dt.date.today().isoformat()})
    df = A.clean(RAW, src)
    OUT.mkdir(parents=True, exist_ok=True)
    df.write_parquet(FRESH_TABLE)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "provenance.json").write_text(json.dumps({"description": "E-145 fresh-state decennial files (data/raw_asof/e145, git-ignored); "
                                                         "2010 SF1 H17 and 2020 DHC H13 via adapters.national.census_decennial_tenure_age; public domain (17 U.S.C. 105)",
                                                         "files": log, "rows": df.height, "counties": df["geoid"].n_unique()}, indent=1) + "\n")
    print(len(log), "files;", df["geoid"].n_unique(), "counties (row counts only)")


def _cr1(d: list[float], g: list[str]) -> tuple[float, float]:
    n, m = len(d), sum(d) / len(d)
    s: dict[str, float] = {}
    for x, k in zip(d, g):
        s[k] = s.get(k, 0.0) + x - m
    G = len(s)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in s.values())) / n


def _scaled(base: dict, fit: dict, sign: int) -> tuple[dict, dict]:
    """E-144's six-state fit with each cohort's log k multiplied by sign (+1: as fitted; -1: mirrored)."""
    dists = {b: dict(base[b]) for b in R.BANDS}
    for c, comp in fit["components"].items():
        k = comp["k"] ** sign
        for b in comp["free_bands"]:
            dists[b] = {x: v * k for x, v in base[b].items()}
    return dists, dict(fit["county_sd"])


def cmd_placebo() -> None:
    cohorts = R.load_cohorts(PLACEBO_STATES)
    fit = json.loads((ROOT / "validation/experiments/e144/release_fit_candidate.json").read_text())
    rng = random.Random(PLACEBO_SEED)
    signs = [1, -1] * (len(PLACEBO_STATES) // 2)
    rng.shuffle(signs)
    sign_of = dict(zip(sorted(PLACEBO_STATES), signs))
    rows: dict = {}
    for cohort in R.POOLED_COHORTS:
        d = {m: [] for m in ("cov80", "cov50", "is80", "is50")}
        g = []
        for s in sorted(PLACEBO_STATES):
            rs = [r for r in cohorts[cohort] if r["state"] == s]
            before = {r["geoid"]: r for r in R.county_ranges(cohort, rs, E.V1, {b: 0.0 for b in R.BANDS})}
            dd, ss = _scaled(R.SCALE_BASE, fit, sign_of[s])
            for r in R.county_ranges(cohort, rs, dd, ss):
                x = before[r["geoid"]]
                for lv, a in E.LEVELS.items():
                    d[f"cov{lv}"].append(float(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"]) - float(x[f"lo{lv}"] <= x["e"] <= x[f"hi{lv}"]))
                    d[f"is{lv}"].append(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - a) - E.interval_score(x[f"lo{lv}"], x[f"hi{lv}"], x["e"], 1 - a))
                g.append(s)
        rows[cohort] = {f"{'coverage' if m.startswith('cov') else 'interval_score'}_{m[-2:]}": round(_cr1(v, g)[1], 4) for m, v in d.items()}
        rows[cohort]["counties"] = len(g)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    doc = json.loads(TOLF.read_text())
    doc["release_rows_e145_registered"] = {
        "placebo": "production vs production plus a null perturbation through the same release-range path: E-144's six-state scale factors "
                   "with each state's log k sign drawn at random (balanced, seeded) and E-144's county spreads; same size as the candidate, "
                   "no link to the state's outcomes",
        "states": [E.ABBR[s] for s in sorted(PLACEBO_STATES)], "signs": {E.ABBR[s]: v for s, v in sign_of.items()}, "seed": PLACEBO_SEED, "commit": commit,
        "se": "one state-clustered SE (CR1, six clusters: weak) of the paired county change, per row and metric",
        "scope": "valid for re-scalings and county terms of E-144's size on the release ranges; other mechanisms need their own placebo",
        "tolerances": rows}
    TOLF.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc["release_rows"]["tolerances"], indent=1))


SHAPE = "scale1own"
REPS, SEED = 2000, 145


def _rows_scored(cohorts: dict, states: list[str], dists: dict, sd: dict) -> dict[str, list[dict]]:
    return {c: [x for s in states for x in R.county_ranges(c, [r for r in cohorts[c] if r["state"] == s], dists, sd)] for c in R.POOLED_COHORTS}


def _cov_change_se(before: list[dict], after: list[dict], lv: str) -> float:
    b = {r["geoid"]: r for r in before}
    by: dict[str, list[float]] = {}
    for r in after:
        x = b[r["geoid"]]
        by.setdefault(r["state"], []).append(float(r[f"lo{lv}"] <= r["e"] <= r[f"hi{lv}"]) - float(x[f"lo{lv}"] <= x["e"] <= x[f"hi{lv}"]))
    states = sorted(by)
    rng = random.Random(SEED)
    return st.pstdev(st.fmean([v for s in (rng.choice(states) for _ in states) for v in by[s]]) for _ in range(REPS))


def _block(before: dict, after: dict) -> dict:
    E.ABBR.update(fresh_states())  # once per call: state labels for the fresh states
    out = {}
    for c in R.POOLED_COHORTS:
        b, a = before[c], after[c]
        out[c] = {"before": E._metrics(b, f"{c}|b"), "candidate": E._metrics(a, f"{c}|c"),
                  "coverage_change_se_state_bootstrap": {lv: round(_cov_change_se(b, a, lv), 4) for lv in E.LEVELS},
                  "unrounded_interval_score": {k: {lv: sum(E.interval_score(r[f"lo{lv}"], r[f"hi{lv}"], r["e"], 1 - al) for r in rows) / len(rows)
                                                   for lv, al in E.LEVELS.items()} for k, rows in (("before", b), ("candidate", a))}}
    return out


def cmd_fit() -> None:
    f = R.fit_scale_own(R.load_cohorts(R.ALL_STATES), R.ALL_STATES, R.SCALE_BASE)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "release_fit_candidate.json").write_text(json.dumps({"description": "E-145 candidate: scale per cohort, each age group's own county spread, fitted on PA, NH, FL, OH, MN, AZ", **f}, indent=1) + "\n")
    print(json.dumps({"rates": f["rates"], "county_sd": f["county_sd"]}, indent=1))


def cmd_score() -> None:
    fresh = sorted(fresh_states())
    cohorts = R.load_cohorts(R.ALL_STATES + fresh, extra=[FRESH_TABLE])
    f = json.loads((OUT_DIR / "release_fit_candidate.json").read_text())
    zero = {b: 0.0 for b in R.BANDS}
    primary = _block(_rows_scored(cohorts, fresh, E.V1, zero), _rows_scored(cohorts, fresh, f["rates"], f["county_sd"]))
    before4 = R.holdout(cohorts, False, E.V1, zero)
    cand4 = R.holdout(cohorts, True, E.V1, {}, SHAPE)
    fourth = _block(before4["cohorts"], cand4["cohorts"])
    out = {"id": "E-145", "shape": SHAPE, "primary_fresh_states": [fresh_states()[s] for s in fresh],
           "primary": {"mechanism": "fit on PA, NH, FL, OH, MN, AZ (the production values); fresh states never in the fit", "cohorts": primary},
           "fourth_look_FL_OH_MN_AZ_not_gating": {"mechanism": "leave-one-state-out refits on the other five of the six states", "cohorts": fourth,
                                                  "fits": {E.ABBR[h]: v for h, v in cand4["fits"].items()}}}
    (OUT_DIR / "score.json").write_text(json.dumps(out, indent=1, default=lambda x: round(x, 6)) + "\n")
    for name, blk in (("primary", primary), ("fourth look", fourth)):
        for c, v in blk.items():
            print(name, c, {x: {y: v[x][y] for y in ("coverage_80", "coverage_50", "interval_score_80", "interval_score_50")} for x in ("before", "candidate")})


def cmd_headlines(label: str) -> None:
    from pipeline import e144_releases as F
    old = F.OUT_DIR
    try:
        F.OUT_DIR = OUT_DIR
        F.cmd_headlines(label)
    finally:
        F.OUT_DIR = old


def cmd_apply() -> None:
    src, dst = OUT_DIR / "release_fit_candidate.json", ROOT / "validation/experiments/e128/release_fit_candidate.json"
    keep = dst.read_text()
    try:
        dst.write_text(src.read_text())
        E.cmd_apply()
    finally:
        dst.write_text(keep)
    path = ROOT / "assumptions/demographics.yaml"
    path.write_text(path.read_text().replace("(E-128, D-158; validation/experiments/e128/release_fit_candidate.json)",
                                             "(E-145; validation/experiments/e145/release_fit_candidate.json)").replace(
        "on the drawn rate (E-128)", "on the drawn rate (E-145; each age group its own spread)"))
    rb = ROOT / "pipeline/release_backtest.py"
    rb.write_text(rb.read_text().replace('PRODUCTION_SHAPE: str | None = None  #', 'PRODUCTION_SHAPE: str | None = "scale1own"  # E-145 adopted;', 1))


def cmd_gates(before_ref: str) -> None:
    sc = json.loads((OUT_DIR / "score.json").read_text())["primary"]["cohorts"]
    tol = json.loads(TOLF.read_text())["release_rows_e145_registered"]["tolerances"]  # the values E-145 registered
    hb, ha = (json.loads((OUT_DIR / f"headlines_{x}.json").read_text())["states"] for x in ("before", "after"))
    hum_b = json.loads(subprocess.run(["git", "show", f"{before_ref}:validation/humming.json"], cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    hum_a = json.loads((ROOT / "validation/humming.json").read_text())
    y = sc["65_74_to_75_84"]
    g: dict = {}
    g["T_fresh_65_74_80_in_70_90_or_up_by_1se"] = 0.70 <= y["candidate"]["coverage_80"] <= 0.90 or (y["candidate"]["coverage_80"] - y["before"]["coverage_80"]) > y["coverage_change_se_state_bootstrap"]["80"]
    o = sc["75_plus_to_85_plus"]
    g["NW1_75plus_80_no_worse_than_placebo_se"] = abs(o["candidate"]["coverage_80"] - 0.8) - abs(o["before"]["coverage_80"] - 0.8) <= tol["75_plus_to_85_plus"]["coverage_80"]
    g["NW2_50pct_both_rows_no_worse_than_placebo_se"] = all(abs(sc[c]["candidate"]["coverage_50"] - 0.5) - abs(sc[c]["before"]["coverage_50"] - 0.5) <= tol[c]["coverage_50"] for c in R.POOLED_COHORTS)
    g["NW3_interval_score_both_rows_both_levels_no_worse_than_placebo_se"] = all(
        sc[c]["unrounded_interval_score"]["candidate"][lv] - sc[c]["unrounded_interval_score"]["before"][lv] <= tol[c][f"interval_score_{lv}"]
        for c in R.POOLED_COHORTS for lv in E.LEVELS)
    rb, ra = E._crit1_rows(hum_b), E._crit1_rows(hum_a)
    key = lambda k: (k[0], k[1], k[2].split(" [")[0])
    ra = {key(k): v for k, v in ra.items()}
    moved = [k for k in rb if not k[2].startswith("releases,") and (key(k) not in ra or any(
        (rb[k][f] is None) != (ra[key(k)][f] is None) or (rb[k][f] is not None and abs(rb[k][f] - ra[key(k)][f]) > 0.005) for f in ("coverage_80", "coverage_50"))
        or rb[k]["status_80"] != ra[key(k)]["status_80"] or rb[k]["status_50"] != ra[key(k)]["status_50"])]
    g["NW4_other_calibration_rows_unchanged"] = not moved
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
    res = {"id": "E-145", "gates": g, "adopt": False, "failures": {"NW4": [" | ".join(k) for k in moved], "NW5": f3, "NW6": f4},
           "reported_not_gating": {"long_range_flag_counts_outside_10pct_or_2": flags,
                                   "speed_multipliers_before_after": {ab: [hb[ab]["long_range_release_speed_multipliers"], ha[ab]["long_range_release_speed_multipliers"]] for ab in E.HEADLINE_STATES.values()}},
           "primary_rows": {c: {k: {x: sc[c][k][x] for x in ("coverage_80", "ci95_80", "coverage_50", "ci95_50", "interval_score_80", "interval_score_50")} for k in ("before", "candidate")}
                            | {"coverage_change_se": sc[c]["coverage_change_se_state_bootstrap"], "unrounded_interval_score": sc[c]["unrounded_interval_score"]} for c in R.POOLED_COHORTS},
           "placebo_tolerances": tol,
           "headlines": {ab: {"net_homes_p50": [hb[ab]["net_homes_five_year_total"]["p50"], ha[ab]["net_homes_five_year_total"]["p50"]],
                              "state_releases_sum_county_p50": [hb[ab]["state_releases_2027_2031_sum_of_county_p50"], ha[ab]["state_releases_2027_2031_sum_of_county_p50"]]}
                         for ab in E.HEADLINE_STATES.values()}, "before_ref_for_humming": before_ref}
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("gates", "primary_rows", "headlines", "failures")}, indent=1), "\nflags outside floor (reported):", len(flags))


def cmd_fielddiff(before: str, after: str) -> None:
    from pipeline import e132_releases as E2
    keep = json.loads((OUT_DIR / "result.json").read_text()).get("reported_not_gating", {})
    old = E2.OUT_DIR
    try:
        E2.OUT_DIR = OUT_DIR
        E2.cmd_fielddiff(before, after)
    finally:
        E2.OUT_DIR = old
    res = json.loads((OUT_DIR / "result.json").read_text())
    res["reported_not_gating"] = {**keep, **res.get("reported_not_gating", {})}
    res["gates"]["NW7_goldens_only_release_fields_and_top_drivers_unchanged"] = res["gates"].pop("N5_top_drivers_unchanged")
    res["adopt"] = all(res["gates"].values())
    (OUT_DIR / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"gates": res["gates"], "adopt": res["adopt"]}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["select", "fetch", "placebo", "fit", "score", "headlines", "apply", "gates", "fielddiff"])
    ap.add_argument("--label", choices=["before", "after"])
    ap.add_argument("--before-ref")
    ap.add_argument("--before-dir", default="outputs/e145/golden_before")
    ap.add_argument("--after-dir", default="outputs/golden")
    a = ap.parse_args()
    if a.cmd == "headlines":
        cmd_headlines(a.label)
    elif a.cmd == "gates":
        cmd_gates(a.before_ref)
    elif a.cmd == "fielddiff":
        cmd_fielddiff(a.before_dir, a.after_dir)
    else:
        {"select": cmd_select, "fetch": cmd_fetch, "placebo": cmd_placebo, "fit": cmd_fit, "score": cmd_score, "apply": cmd_apply}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
