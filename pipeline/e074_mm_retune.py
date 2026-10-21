"""E-074 (Stage D, freeze criterion 7): one missing-middle re-tune on the scored tuning cases, judged leave-one-case-out.

What:   Re-runs the as-of forecast of each scored missing-middle tuning case (Minneapolis 2040, Portland RIP, Austin
        HOME; Grand Rapids is sealed and never touched) with candidate values of EXISTING parameters only, and scores
        each forecast against the actual already recorded in the case's score.json (no outcome is loaded again):
          r  the mature middle-housing rate (mm_portland_rate_per_1000): each case's triangular min/mode/max scaled so
             the mode equals r (one value shared by all cases: the uptake prior);
          a  a multiplier on the bounds of the anchor share that pencils (mm_share_penciling_portland);
          L  the starting level of the city 2-4 unit baseline (start_level_years, via --set; it also reaches the
             county baseline, and the city range widths were back-tested at 3 - disclosed).
        Every candidate also carries the Austin SF-3 fix (D-100 limit 9): SF-3 lots could already hold a duplex, so a
        HOME project there that replaces a duplex the owner would have built anyway adds u - 2 homes, not u; at the
        3-home cap two thirds of its homes are already in the city's 2-4 unit baseline. The existing parameter for
        homes "built under current law anyway" (mm_substitution_share) is set for Austin to uniform 0 to 2/3
        (0: no project replaces a duplex; 2/3: every one does - reachable, because Austin permitted about 230 units a
        year in 2-unit buildings in 2020-2022, as-of data, about as many lots as the model's median HOME projects).
        The current model (C0) is each case's committed overlay on today's code and assumptions.
Rule:   for each case, (r, a, L) is chosen on the OTHER two cases only (lowest mean 80% interval score; ties to the
        value nearest production: r 2, a 1, L 3), then the held-out case is scored at that choice. Adopt only if the
        mean held-out interval score over the three cases is below C0's (Paul: "adopted only if it beats the current
        model leave-one-case-out"). Log error, interval score / actual and coverage are reported, not decisive.
Output: validation/experiments/e074/result.json; run folders under outputs/e074/ (git-ignored).
Usage:  uv run python -m pipeline.e074_mm_retune run [--fresh]  # every candidate run (148 as-of runs, parallel)
        uv run python -m pipeline.e074_mm_retune score     # leave-one-case-out table and the rule
        uv run python -m pipeline.e074_mm_retune posthoc   # analyses added after the result (not part of the rule):
            leave-one-case-out with L 3 and a 1 fixed, the anchor's spread, the start level's share of the gain, and
            the production what-if read from outputs/stageD_retune/e074_whatif_{a1,a05}/run_{42,33}.json (made by
            node cli/run.ts --state 42|33 --sensitivity skip with mm_portland_rate_per_1000 triangular 0.25 / 0.5 / 1,
            and for a05 also mm_share_penciling_portland uniform 0.01-0.05, assumption file restored afterwards)
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from pipeline.override_settings import refuse as refuse_override
from pipeline.retrocast import extract, interval_score, load_case, place_county

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e074"
RESULT = ROOT / "validation/experiments/e074/result.json"
CASES = ["mpls_2040_2019", "portland_rip_2020", "austin_home_2023"]
SEALED_NEVER = {"grand_rapids_housing_now_2018", "raleigh_missing_middle_2021", "spokane_boca_2022"}  # documentation: CASES is a whitelist of three scored cases
R_GRID = [0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0]
A_GRID = [0.5, 1.0, 2.0]
L_GRID = [3, 5]
PRODUCTION = {"r": 2.0, "a": 1.0, "L": 3}
FRESH = False
POSTHOC = ROOT / "validation/experiments/e074/posthoc.json"
SF3_SUBST = {"id": "mm_substitution_share",
             "label": "Share of HOME's middle homes already in the city's 2-4 unit baseline (SF-3 duplexes; E-074 mapping fix)",
             "value": 0.333, "distribution": {"type": "uniform", "min": 0.0, "max": 0.667}, "units": "share",
             "source": "D-100 limit 9; Austin BPS 2-unit building permits 2020-2022 (as-of data): 200, 268, 222 units",
             "citation": "validation/retrocasts/cases/austin_home_2023.json (scoring_rule, limit 9)",
             "rationale": "SF-3 lots could already hold two homes, so a 3-home HOME project that replaces a duplex adds one home; 2/3 of its homes are already in the baseline. 0 if no project replaces a duplex, 2/3 if every one does.",
             "evidence": "judgment", "last_reviewed": "2026-10-17"}


def cand_id(r: float, a: float, L: int, fix: bool = True) -> str:
    return f"r{r:g}_a{a:g}_L{L}" + ("" if fix else "_nofix")


def actual(case_id: str) -> float:
    return float(json.loads((ROOT / f"validation/retrocasts/{case_id}/score.json").read_text())["actual"])


def overlay_for(case_id: str, r: float | None, a: float | None, sf3_fix: bool) -> dict:
    ov = yaml.safe_load((ROOT / f"validation/retrocasts/{case_id}/overlay.yaml").read_text())
    for q in ov["parameters"]:
        d = q["distribution"]
        if q["id"] == "mm_portland_rate_per_1000" and r is not None:
            f = r / d["mode"]
            q["distribution"] = {"type": "triangular", "min": d["min"] * f, "mode": r, "max": d["max"] * f}
            q["value"] = r
        if q["id"] == "mm_share_penciling_portland" and a is not None and a != 1.0:
            q["distribution"] = {"type": "uniform", "min": d["min"] * a, "max": min(1.0, d["max"] * a)}
            q["value"] = q["value"] * a
    if sf3_fix and case_id == "austin_home_2023":
        ov["parameters"] = [q for q in ov["parameters"] if q["id"] != SF3_SUBST["id"]] + [dict(SF3_SUBST)]
    ov["version"] = f"{ov['version']}-e074"
    return ov


def run_one(case_id: str, name: str, r: float | None, a: float | None, L: int, sf3_fix: bool) -> dict:
    """One as-of run of a case with a candidate overlay; returns the scored forecast quantity."""
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    refit = OUT / name / case_id
    out_dir = refit / "run"
    res_path = refit / "forecast.json"
    if res_path.exists() and not FRESH:  # cached: valid only for the code and assumptions it was run on (use --fresh)
        return json.loads(res_path.read_text())
    refit.mkdir(parents=True, exist_ok=True)
    src = ROOT / f"validation/retrocasts/{case_id}"
    for f in ("baseline_range_errors.json", "place_2_4_range_errors.json"):
        shutil.copy(src / f, refit / f)
    (refit / "overlay.yaml").write_text(yaml.safe_dump(overlay_for(case_id, r, a, sf3_fix), sort_keys=False, allow_unicode=True))
    cmd = ["node", "cli/run.ts", "--state", case["state"], "--as-of", case["as_of_date"], "--data-dir", f"data/asof/{case_id}",
           "--refit", str(refit.relative_to(ROOT)), "--sensitivity", "skip", "--out-dir", str(out_dir.relative_to(ROOT)),
           "--set", f"horizon_start_year={case['horizon_start_year']}",
           "--place", case["place"]["geoid"], "--place-county", place_county(case["place"])]
    if case["place"].get("other_counties"):
        cmd += ["--place-other-counties", ",".join(case["place"]["other_counties"]), "--place-primary-share", str(case["place"]["primary_county_home_share"])]
    cmd += ["--place-structure", case["place"]["structure"]]
    if case["place"].get("components"):
        cmd += ["--place-components", ",".join(case["place"]["components"])]
    for k, val in (case.get("pins") or {}).items():
        cmd += ["--set", f"{k}={val}"]
    if L != 3:
        cmd += ["--set", f"start_level_years={L}"]
    if case["forecast"].get("years"):
        cmd += ["--score-years", "-".join(map(str, case["forecast"]["years"]))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {name}: run failed\n{p.stderr or p.stdout}")
    run = json.loads((out_dir / f"run_{case['state']}.json").read_text())
    refuse_override(run, "recorded as a validation result")  # D-252: production settings only
    q = extract(run, case["forecast"])
    s24 = run["place"]["structure_2_4"]
    parts = s24.get("score_years") or s24
    res = {"case": case_id, "candidate": name, "q": q, "run_id": run["run_id"], "command": " ".join(cmd),
           "baseline": parts.get("baseline") or parts.get("baseline_five_year_total"),
           "missing_middle_added": parts.get("missing_middle_gross_units_added")}
    res_path.write_text(json.dumps(res, indent=1))
    return res


def scores(q: dict, y: float) -> dict:
    return {"interval_score": round(interval_score(q, y), 1), "log_error": round(math.log((y + 1) / (q["p50"] + 1)), 4),
            "is_over_actual": round(interval_score(q, y) / y, 3), "inside_80": q["p10"] <= y <= q["p90"]}


def grid() -> list[tuple[float, float, int]]:
    return list(itertools.product(R_GRID, A_GRID, L_GRID))


def cmd_run(workers: int) -> None:
    jobs = [(c, "C0", None, None, 3, False) for c in CASES]
    jobs += [(c, "C0_sf3fix", None, None, 3, True) for c in ["austin_home_2023"]]
    jobs += [(c, cand_id(r, a, L), r, a, L, True) for (r, a, L) in grid() for c in CASES]
    with ThreadPoolExecutor(workers) as ex:
        for i, res in enumerate(ex.map(lambda j: run_one(*j), jobs)):
            if i % 20 == 0:
                print(f"{i + 1}/{len(jobs)} {res['case']} {res['candidate']}", flush=True)
    print(f"done: {len(jobs)} runs")


def _nearest_production(t: tuple[float, float, int]) -> tuple:
    r, a, L = t
    return (abs(math.log(r / PRODUCTION["r"])), abs(math.log(a)), abs(L - PRODUCTION["L"]))


def cmd_score() -> None:
    y = {c: actual(c) for c in CASES}
    c0 = {c: json.loads((OUT / "C0" / c / "forecast.json").read_text()) for c in CASES}
    cand = {(t, c): json.loads((OUT / cand_id(*t) / c / "forecast.json").read_text()) for t in grid() for c in CASES}
    is_ = {(t, c): interval_score(cand[(t, c)]["q"], y[c]) for t in grid() for c in CASES}
    table, fits = [], {}
    for held in CASES:
        train = [c for c in CASES if c != held]
        best = min(grid(), key=lambda t: (round(sum(is_[(t, c)] for c in train) / len(train), 6), _nearest_production(t)))
        fits[held] = best
        table.append({"held_out": held, "actual": y[held], "fit_on": train,
                      "chosen": {"r": best[0], "a": best[1], "L": best[2]},
                      "train_mean_interval_score": round(sum(is_[(best, c)] for c in train) / len(train), 1),
                      "current_model": {"q": c0[held]["q"], **scores(c0[held]["q"], y[held]), "run_id": c0[held]["run_id"]},
                      "re_tuned": {"q": cand[(best, held)]["q"], **scores(cand[(best, held)]["q"], y[held]), "run_id": cand[(best, held)]["run_id"],
                                   "baseline": cand[(best, held)]["baseline"], "missing_middle_added": cand[(best, held)]["missing_middle_added"]}})
    mean = lambda rows, k, f=lambda v: v: round(sum(f(r[k]) for r in rows) / len(rows), 4)  # noqa: E731
    cur = [t["current_model"] for t in table]
    new = [t["re_tuned"] for t in table]
    summary = {
        "mean_interval_score": {"current_model": mean(cur, "interval_score"), "leave_one_case_out": mean(new, "interval_score")},
        "mean_abs_log_error": {"current_model": mean(cur, "log_error", abs), "leave_one_case_out": mean(new, "log_error", abs)},
        "mean_interval_score_over_actual": {"current_model": mean(cur, "is_over_actual"), "leave_one_case_out": mean(new, "is_over_actual")},
        "inside_80": {"current_model": sum(r["inside_80"] for r in cur), "leave_one_case_out": sum(r["inside_80"] for r in new), "of": len(CASES)},
    }
    adopt = summary["mean_interval_score"]["leave_one_case_out"] < summary["mean_interval_score"]["current_model"]
    best_all = min(grid(), key=lambda t: (round(sum(is_[(t, c)] for c in CASES) / len(CASES), 6), _nearest_production(t)))
    fix_only = json.loads((OUT / "C0_sf3fix" / "austin_home_2023" / "forecast.json").read_text())
    surface = {cand_id(*t): {c: round(is_[(t, c)], 1) for c in CASES} for t in grid()}
    out = {
        "experiment": "E-074", "rule": "adopt only if the mean held-out 80% interval score (three cases, each scored with (r, a, L) chosen on the other two) is below the current model's",
        "actuals_from": {c: f"validation/retrocasts/{c}/score.json" for c in CASES},
        "sealed_untouched": sorted(SEALED_NEVER),
        "leave_one_case_out": table, "summary": summary, "adopt": adopt,
        "fit_on_all_three": {"r": best_all[0], "a": best_all[1], "L": best_all[2],
                             "mean_interval_score": round(sum(is_[(best_all, c)] for c in CASES) / len(CASES), 1),
                             "per_case": {c: {"q": cand[(best_all, c)]["q"], **scores(cand[(best_all, c)]["q"], y[c])} for c in CASES}},
        "austin_sf3_fix_only": {"q": fix_only["q"], **scores(fix_only["q"], y["austin_home_2023"]), "run_id": fix_only["run_id"]},
        "interval_score_surface": surface,
        "grid": {"r": R_GRID, "a": A_GRID, "L": L_GRID},
    }
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("summary", "adopt", "fit_on_all_three")}, indent=1))
    for t in table:
        print(t["held_out"], t["chosen"], "current", t["current_model"]["interval_score"], t["current_model"]["log_error"],
              "| re-tuned", t["re_tuned"]["interval_score"], t["re_tuned"]["log_error"], t["re_tuned"]["q"])


def cmd_posthoc() -> None:
    res = json.loads(RESULT.read_text())
    s = res["interval_score_surface"]
    mean = lambda k: sum(s[k].values()) / len(CASES)  # noqa: E731
    folds = {}
    for held in CASES:
        train = [c for c in CASES if c != held]
        ks = [cand_id(r, 1.0, 3) for r in R_GRID]
        b = min(ks, key=lambda k: (sum(s[k][c] for c in train), abs(math.log(float(k.split("_")[0][1:]) / PRODUCTION["r"]))))
        folds[held] = {"chosen": b, "held_out_interval_score": s[b][held]}
    spread = {f"r{r:g}_L{L}": round(max(mean(cand_id(r, a, L)) for a in A_GRID) - min(mean(cand_id(r, a, L)) for a in A_GRID), 1) for r in R_GRID for L in L_GRID}
    c0 = res["summary"]["mean_interval_score"]["current_model"]
    l3, l5 = mean(cand_id(0.5, 1.0, 3)), mean(cand_id(0.5, 1.0, 5))
    whatif = {}
    for v in ("a1", "a05"):
        for st, name in (("42", "PA"), ("33", "NH")):
            f = ROOT / f"outputs/stageD_retune/e074_whatif_{v}/run_{st}.json"
            if f.exists():
                t = next(x for x in json.loads(f.read_text())["scenarios"] if x["scenario"] == "missing_middle_benchmark")["increment_vs_baseline"]["five_year_total"]
                whatif[f"{name}_{v}"] = [round(t[k]) for k in ("p10", "p50", "p90")]
    out = {"label": "post hoc: added after the result, not part of the registered rule",
           "loco_with_L3_a1_fixed": {"folds": folds, "mean": round(sum(f["held_out_interval_score"] for f in folds.values()) / len(CASES), 1), "current_model_mean": c0},
           "anchor_spread_of_three_case_mean_by_r_L": spread, "anchor_spread_max": max(spread.values()),
           "start_level_share_of_gain_at_r0.5_a1": round((l3 - l5) / (c0 - l5), 3),
           "production_what_if_missing_middle_p10_p50_p90": whatif,
           "c0_note": "Austin's current-model re-run differs from its pre-registered score only through E-073's parking cost, which its overlay does not set; Minneapolis and Portland reproduce their scores exactly."}
    POSTHOC.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--workers", type=int, default=3)
    r.add_argument("--fresh", action="store_true", help="ignore cached forecasts")
    sub.add_parser("score")
    sub.add_parser("posthoc")
    a = ap.parse_args()
    if a.cmd == "run":
        global FRESH
        FRESH = a.fresh
        cmd_run(a.workers)
    elif a.cmd == "score":
        cmd_score()
    else:
        cmd_posthoc()
    return 0


if __name__ == "__main__":
    sys.exit(main())
