"""E-105 (D-142): the baseline's recent-level anchor, fitted out of sample and gated (pre-registered before any result).

What:   Two candidates of one mechanism (model/src/baseline.ts BaselineSettings.anchor; same in every county, places
        differ only through their own permit history and county type), from the E-105 diagnosis
        (validation/experiments/e105/diagnosis.json):
          C1  anchor = w x the centring gap removed (the model median moved toward the recent level; w = 1 is E-062)
              + share reversion with partial pooling: each county's level moves toward its own 15-year share of its
              state's permits by lambda = k / (k + permits in the start-level years) (k = 0: none). Two parameters,
              w in 0-1 (step 0.05) and k in {0, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000}, fitted jointly.
          C2  C1 + an annual log drift by county type, g_t (grid -0.05 to +0.15, step 0.0025), partially pooled toward
              the all-type drift g: g_t* = (n_t g_t + 2000 g) / (n_t + 2000), n_t the type's county-origins in the fit
              (C1's w and k as fitted on the same fold). Registered to test whether the bias gate can be met at all
              and whether that survives a downturn.
        Fitting (out of sample): for each scored origin, parameters minimise pooled county mean absolute log error on
        the E-058 origins whose five-year outcome windows do not overlap it (the E-058 leave-one-origin-out pools),
        from production rows (fit-window and state sums written by cli/baseline-backtest.ts --anchor-rows; the
        candidate median is m x exp(lambda d + w gap) x the drift's year-weighted factor, approximate: rows carry the
        median after range calibration, the model scales the one before it; the drift factor is approximate too). Ties go to the smaller w, k, |g|. Downturn origins 2005-2009 are fitted on
        E-058 origins only, so they are fully out of sample. Production values = the fit on all eight E-058 origins.
        Scoring: the candidates RUN in cli/baseline-backtest.ts (--anchor with per-origin settings; range widths
        leave-one-origin-out from the committed production calibration input, as E-058), never the post-hoc rows.
Gates:  see the E-105 entry in validation/experiments.json (rule), evaluated by `gates`.
Inputs: data/processed and data/asof/ca_adu_2017 permits (read only), validation/baseline_backtest.json, the six
        scored tuning cases' committed refit folders and score.json actuals (no outcome is loaded again).
Output: validation/experiments/e105/{fits.json, result.json}; run files under outputs/e105/ (git-ignored).
Usage:  uv run python -m pipeline.e105_anchor rows     # production rows with --anchor-rows (13 origins)
        uv run python -m pipeline.e105_anchor fit      # fold parameters -> validation/experiments/e105/fits.json
        uv run python -m pipeline.e105_anchor score    # back-test runs of production, C1, C2
        uv run python -m pipeline.e105_anchor retro    # six tuning cases as of their dates: C0 (today's code), C1, C2
        uv run python -m pipeline.e105_anchor headlines  # PA and NH production runs: before, C1, C2
        uv run python -m pipeline.e105_anchor gates    # the pre-registered rule -> validation/experiments/e105/result.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

from pipeline.retrocast import extract, interval_score, load_case, run_command

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e105"
VAL = ROOT / "validation/experiments/e105"
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
DOWNTURN = [2005, 2006, 2007, 2008, 2009]
TYPES = ["rural", "suburban", "urban"]
H = 5
START_LEVEL_YEARS = 3  # assumptions/baseline.yaml start_level_years (checked in rows)
W_GRID = [round(0.05 * i, 2) for i in range(21)]
K_GRID = [0, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000]
G_GRID = [round(-0.05 + 0.0025 * i, 4) for i in range(81)]
N0 = 2000  # drift pooling: county-origins worth of the all-type drift
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
CASES = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "houston_lot_size_2013", "portland_rip_2020", "austin_home_2023"]
SEALED_NEVER = {"grand_rapids_housing_now_2018", "raleigh_missing_middle_2021", "spokane_boca_2022"}


def zero_anchor() -> Path:
    """Pre-E-117 production (mean centring, no anchor), stated explicitly: since E-117 (D-150) assumptions/baseline.yaml
    carries an anchor, so the production / C0 arms of E-105, E-115 and E-117 pass this file to reproduce as scored."""
    f = ROOT / "outputs/zero_anchor.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"all": {"weight": 0, "pooling_k": 0}, "place": {"weight": 0, "pooling_k": 0}}))
    return f


def backtest(origins: list[int], out: Path, anchor: Path | None = None, extra: list[str] | None = None) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP,
           "--calibrate-from", CAL, "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3", "--out", str(out.relative_to(ROOT))]
    cmd += ["--anchor", str((anchor or zero_anchor()).relative_to(ROOT))]  # None = pre-E-117 production
    cmd += extra or []
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr}")


def le(a: float, e: float) -> float:
    return math.log((a + 1) / (e + 1))


def prep(r: dict) -> dict:
    """Per-row quantities for the post-hoc fit (match model/src/baseline.ts at trend damping 0)."""
    R = r["last3"] / H
    m = r["m"]
    gap = le(r["last3"], m)
    d = math.log((r["lr"] + 1) / (R + 1)) - math.log(r["lrs"] / r["rs"]) if r["rs"] > 0 and r["lrs"] > 0 else 0.0
    ym = r["ym"]
    return {"a": r["a"], "m": m, "gap": gap, "d": d, "n3": START_LEVEL_YEARS * R, "ym": ym, "sym": sum(ym), "t": r["t"], "o": r["o"]}


def cand(p: dict, w: float, k: float, g: float = 0.0) -> float:
    if p["m"] <= 0:
        return p["m"]
    lam = k / (k + p["n3"]) if k > 0 else 0.0
    f = math.exp(lam * p["d"] + w * p["gap"])
    if g and p["sym"] > 0:
        f *= sum(y * math.exp(g * (h + 1)) for h, y in enumerate(p["ym"])) / p["sym"]
    return p["m"] * f


def mae(ps: list[dict], w: float, k: float, g: float = 0.0) -> float:
    return sum(abs(math.log((p["a"] + 1) / (cand(p, w, k, g) + 1))) for p in ps) / len(ps)


def fit_c1(ps: list[dict]) -> dict:
    best = None
    for k in K_GRID:
        for w in W_GRID:
            s = mae(ps, w, k)
            if best is None or s < best[0] - 1e-12:
                best = (s, w, k)
    return {"weight": best[1], "pooling_k": best[2], "fit_mae": round(best[0], 5)}


def fit_g(ps: list[dict], w: float, k: float) -> float:
    best = None
    for g in sorted(G_GRID, key=abs):  # ties to the smallest |g|
        s = mae(ps, w, k, g)
        if best is None or s < best[0] - 1e-12:
            best = (s, g)
    return best[1]


def fit_fold(ps: list[dict]) -> dict:
    c1 = fit_c1(ps)
    w, k = c1["weight"], c1["pooling_k"]
    g = fit_g(ps, w, k)
    by_t = {}
    for t in TYPES:
        pt = [p for p in ps if p["t"] == t]
        gt = fit_g(pt, w, k)
        by_t[t] = {"n": len(pt), "own": gt, "pooled": round((len(pt) * gt + N0 * g) / (len(pt) + N0), 5)}
    return {"C1": c1, "C2": {"weight": w, "pooling_k": k, "drift_all_types": g, "drift_by_type": by_t,
                             "drift": {t: by_t[t]["pooled"] for t in TYPES}}}


def cmd_rows() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    backtest(DOWNTURN + E058, OUT / "rows_prod.json", extra=["--anchor-rows"])


def cmd_fit() -> None:
    rows = json.loads((OUT / "rows_prod.json").read_text())["rows"]
    ps = [prep(r) for r in rows if r["o"] in E058]
    fit_sets = {str(o): [x for x in E058 if x != o and abs(x - o) >= H] for o in E058 + DOWNTURN}
    fit_sets["all"] = E058
    with ProcessPoolExecutor(8) as ex:
        fitted = dict(zip(fit_sets, ex.map(fit_fold, [[p for p in ps if p["o"] in os] for os in fit_sets.values()])))
    folds = {o: {"fit_origins": fit_sets[o], **fitted[o]} for o in fit_sets if o != "all"}
    allfit = {"fit_origins": E058, **fitted["all"]}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({"description": "E-105 fitted settings per scored origin (out of sample: E-058 origins whose windows do not overlap it) and on all eight E-058 origins (production values)",
                                               "grids": {"weight": W_GRID, "pooling_k": K_GRID, "drift": [G_GRID[0], G_GRID[-1], 0.0025], "drift_pooling_n0": N0},
                                               "by_origin": folds, "all": allfit}, indent=1) + "\n")
    for c in ["C1", "C2"]:
        conv = lambda f: {"weight": f[c]["weight"], "pooling_k": f[c]["pooling_k"], **({"drift": f[c]["drift"]} if c == "C2" else {})}
        (OUT / f"anchor_{c}.json").write_text(json.dumps({"by_origin": {o: conv(f) for o, f in folds.items()}, "all": conv(allfit), "place": conv(allfit)}, indent=1))
    print(json.dumps({"all": allfit, "by_origin": {o: (f["C1"], f["C2"]["drift"]) for o, f in folds.items()}}, indent=1))


def cmd_score() -> None:
    cands = [("prod", None), ("C1", OUT / "anchor_C1.json"), ("C2", OUT / "anchor_C2.json")]
    jobs = [(name, anchor, lab, os) for name, anchor in cands for lab, os in [("e058", E058), ("down", DOWNTURN)]]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda j: backtest(j[3], OUT / f"bt_{j[0]}_{j[2]}.json", j[1]), jobs))


def actual(case_id: str) -> float:
    return float(json.loads((ROOT / f"validation/retrocasts/{case_id}/score.json").read_text())["actual"])


def retro_one(case_id: str, name: str) -> dict:
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if name != "C0":
        cmd += ["--baseline-anchor", str((OUT / f"anchor_{name}.json").relative_to(ROOT))]
    else:
        cmd += ["--baseline-anchor", str(zero_anchor().relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {name}: run failed\n{p.stderr or p.stdout}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = actual(case_id)
    return {"case": case_id, "candidate": name, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "log_error": round(math.log((y + 1) / (q["p50"] + 1)), 4),
            "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro() -> None:
    jobs = [(c, n) for n in ["C0", "C1", "C2"] for c in CASES]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), jobs))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))
    for r in res:
        print(r["candidate"], r["case"], r["q"], r["actual"], r["is_over_actual"], r["inside_80"])


def cmd_headlines() -> None:
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e105/headline_{name}"]
        if name != "before":
            cmd += ["--baseline-anchor", f"outputs/e105/anchor_{name}.json"]
        else:
            cmd += ["--baseline-anchor", str(zero_anchor().relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, [(n, s) for n in ["before", "C1", "C2"] for s in ["42", "33"]]))


def clustered(d: list[float], g: list[str]) -> tuple[float, float]:
    n = len(d)
    m = sum(d) / n
    sums: dict[str, float] = defaultdict(float)
    for x, k in zip(d, g):
        sums[k] += x - m
    G = len(sums)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in sums.values())) / n


def bias_reduction(prod: list[dict], new: list[dict], reps: int = 2000, seed: int = 105) -> dict:
    """|pooled median signed error| reduction, SE = SD over state-block bootstrap resamples (as E-066/E-067)."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    pairs = [(le(r["a"], r["m"]), le(nb[key(r)]["a"], nb[key(r)]["m"]), r["s"]) for r in prod if key(r) in nb]
    red = lambda ps: abs(st.median(p[0] for p in ps)) - abs(st.median(p[1] for p in ps))
    by_s: dict[str, list] = defaultdict(list)
    for p in pairs:
        by_s[p[2]].append(p)
    states = sorted(by_s)
    rng = random.Random(seed)
    boots = []
    for _ in range(reps):
        sample = [p for s in (rng.choice(states) for _ in states) for p in by_s[s]]
        boots.append(red(sample))
    boots.sort()
    return {"reduction": round(red(pairs), 4), "bootstrap_se": round(st.pstdev(boots), 4),
            "ci95": [round(boots[int(0.025 * reps)], 4), round(boots[int(0.975 * reps)], 4)], "n": len(pairs)}


def metrics(bt: dict) -> dict:
    a = bt["all"]
    rows = bt["rows"]
    return {
        "county_mae": a["forecasters"]["model"]["mean_abs_log_error"], "county_mae_last3": a["forecasters"]["last3"]["mean_abs_log_error"],
        "county_vs_last3": a["vs_model"]["last3"]["mean_abs_log_error"],
        "county_interval_score": a["forecasters"]["model"]["interval_score_80"],
        "county_coverage_80": a["forecasters"]["model"]["coverage_80"],
        "bias_pooled": round(st.median(le(r["a"], r["m"]) for r in rows), 4),
        "bias_by_type": {t: round(st.median(le(r["a"], r["m"]) for r in rows if r["t"] == t), 4) for t in TYPES},
        "bias_by_horizon_year": bt["bias"]["by_horizon_year_annual"],
        "bias_by_origin": {o: v["model"] for o, v in bt["bias"]["by_origin"].items()},
        "statewide_mae": bt["statewide"]["mean_abs_log_error"]["model"], "statewide_mae_last3": bt["statewide"]["mean_abs_log_error"]["last3"],
        "statewide_vs_last3": bt["statewide"]["vs_model_mean_abs_log_error"]["last3"],
        "statewide_coverage_80": bt["statewide"]["coverage_80"], "statewide_bias": bt["statewide"]["bias_median_signed"],
    }


def cmd_gates() -> None:
    load = lambda n: json.loads((OUT / f"bt_{n}.json").read_text())
    retro = json.loads((OUT / "retro.json").read_text())
    res: dict = {"id": "E-105", "decision_record": "D-142", "fits": "validation/experiments/e105/fits.json",
                 "settings_production_values": json.loads((VAL / "fits.json").read_text())["all"]}
    prod_e, prod_d = load("prod_e058"), load("prod_down")
    res["production"] = {"e058": metrics(prod_e), "downturn_2005_2009": metrics(prod_d)}
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    res["retrocasts_C0"] = list(c0.values())
    verdicts = {}
    for c in ["C1", "C2"]:
        e, d = load(f"{c}_e058"), load(f"{c}_down")
        me, md = metrics(e), metrics(d)
        sw = me["statewide_vs_last3"]
        g1a = sw["benchmark_minus_model"] > sw["se_clustered_by_state"]
        g1b = me["county_vs_last3"]["verdict"] in ("beats", "ties")
        g2 = abs(me["bias_pooled"]) <= 0.10 and all(abs(x) <= 0.10 for x in me["bias_by_type"].values())
        g3 = 0.70 <= me["county_coverage_80"] <= 0.90 and 0.70 <= me["statewide_coverage_80"] <= 0.90
        cr = {r["case"]: r for r in retro if r["candidate"] == c}
        is0 = st.mean(c0[k]["is_over_actual"] for k in CASES)
        is1 = st.mean(cr[k]["is_over_actual"] for k in CASES)
        left = [k for k in CASES if c0[k]["inside_80"] and not cr[k]["inside_80"]]
        g4 = is1 <= 1.10 * is0 and not left
        key = lambda r: (r["o"], r["g"])
        pd_ = {key(r): r for r in prod_d["rows"]}
        dd = [abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in d["rows"] if key(r) in pd_]
        dm, dse = clustered(dd, [r["s"] for r in d["rows"] if key(r) in pd_])
        g5 = dm <= 0.05
        br = bias_reduction(prod_e["rows"], e["rows"])
        gates = {"G1a_statewide_beats_last3_by_1se": g1a, "G1b_county_ties_or_beats_last3": g1b, "G2_bias_within_10pct_pooled_and_every_type": g2,
                 "G3_coverage_county_and_statewide_70_90": g3, "G4_retrocast_tolerance": g4, "G5_downturn_mae_not_worse_than_0_05": g5}
        passed = all(gates.values())
        partial = (not g2) and all(v for k, v in gates.items() if not k.startswith("G2")) and br["reduction"] > br["bootstrap_se"]
        res[c] = {"e058": me, "downturn_2005_2009": md, "downturn_mae_change_vs_production": {"mean": round(dm, 4), "se_clustered_by_state": round(dse, 4)},
                  "bias_reduction_vs_production": br, "retrocasts": list(cr.values()),
                  "retrocast_mean_is_over_actual": {"C0": round(is0, 4), c: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left},
                  "gates": gates, "passes_all": passed, "partial_fix_all_but_bias_with_bias_reduced_by_1se": partial}
        verdicts[c] = (passed, me["county_mae"])
    ok = [c for c, (p, _) in verdicts.items() if p]
    res["headlines_pa_nh_five_year"] = {}  # PA and NH production runs (5,000 draws): before and each candidate's all-origin settings
    for n in ["before", "C1", "C2"]:
        for s in ["42", "33"]:
            run = json.loads((OUT / f"headline_{n}/run_{s}.json").read_text())
            b, v = run["baseline"]["five_year_total"], (run.get("value_gap", {}).get("net_homes_five_year", {}) or {}).get("total")
            res["headlines_pa_nh_five_year"][f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")},
                                                           "net_homes": {k: round(v[k]) for k in ("p10", "p50", "p90")} if v else None}
    res["decision"] = (f"ADOPT {min(ok, key=lambda c: verdicts[c][1])}" if ok else "REJECT: production unchanged")
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({c: {"gates": res[c]["gates"], "e058": {k: res[c]["e058"][k] for k in ["county_mae", "county_vs_last3", "bias_pooled", "bias_by_type", "county_coverage_80", "statewide_mae", "statewide_vs_last3", "statewide_coverage_80"]}} for c in ["C1", "C2"]}, indent=1))
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["rows", "fit", "score", "retro", "headlines", "gates"])
    a = ap.parse_args()
    {"rows": cmd_rows, "fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates}[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
