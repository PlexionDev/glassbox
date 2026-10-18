"""E-137 (D-177) stage 2: a state-level cycle forecast first, then county allocation by shares (pre-registered).

What:   State cycle forecast (one mechanism for every state, D-136): for state s and start year o,
            y(s, o) = log((A + 1) / (5 L + 1)),   A = units o+1..o+5,  L = mean annual units o-2..o (state rows,
                      validation/experiments/e137/state_series.json; sealed county-years never enter, D-087/D-151);
            forecast  f(s, o) = b x(s, o)  for ONE signal x (each arm alone, cycle rules): mom (monthly permits), hpi
                      (house prices), rvr (rental vacancy) or rate (10-year Treasury), as public on the information date
                      (validation/experiments/e137/signals.json); f = 0 where the signal is missing. No intercept and no
                      fold-dependent centring (the cycle-drift diagnosis): every signal has a natural zero (a change, or a
                      gap to the state's own past mean).
        Fitting, out of sample (rolling origin plus leave-state-out): b minimises the sum of |y - b x| (median
                      regression: the gate's bias is a median) over state rows of OTHER states with start years
                      1990 .. o-5 (outcomes public by start year o), on a fixed grid, ties to the smaller |b|.
        Ranges: the same training rows' residuals y - b x, centred on their median and sorted (width only).
        Counties: cli/baseline-backtest.ts --metro-first with groups "state" (one aggregate per state) and state_cycle:
                      the state aggregate is run by the baseline's method, its five-year totals are given the state
                      forecast's widths (E-036 calibration) and scaled so their median is 5 x the aggregate's recent
                      annual level x exp(f) (H L e^f, not (5L+1)e^f - 1: negligible at state size; the level is the
                      aggregate's, which keeps counties later sealed or without outcomes, while the fit's L uses
                      counties unsealed in the row's span: f is a ratio, so this matters little), then allocated to counties by the E-120 shares (recent share pulled toward
                      the 15-year share, k fitted out of sample, share-allocation noise; E-120 pools and bands).
        S0 (reported only, not a candidate): b = 0 (state recent level, the structure without a signal).
Usage:  uv run python -m pipeline.e137_cycle fit             # every arm: folds -> validation/experiments/e137/fits.json,
                                                             # state-cycle files under outputs/e137/
        uv run python -m pipeline.e137_cycle score prod      # the production comparator (outputs/e137/bt_prod.json, hr_prod.json)
        uv run python -m pipeline.e137_cycle score <arm>     # county back-test 2005-2019 and the E-058 benchmark run
        uv run python -m pipeline.e137_cycle gates <arm>     # the registered rule -> validation/experiments/e137/<arm>/result.json
        uv run python -m pipeline.e137_cycle humming <arm>   # make humming in a shadow tree with the candidate's E-058 files
        uv run python -m pipeline.e137_cycle state           # state-level out-of-sample table 1995-2019 (reported)
        uv run python -m pipeline.e137_cycle summary         # one comparison table -> validation/experiments/e137/result.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import e121_price_cost as E
from pipeline.http import sha256_of

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation/experiments/e137"
OUT = ROOT / "outputs/e137"
E120_CONFIG = ROOT / "validation/experiments/e120/config.json"
ORIGINS = list(range(2005, 2020))
BUST = list(range(2005, 2010))
EXPANSION = list(range(2010, 2020))
FIRST = 1990
H = 5
ARMS = ["mom", "hpi", "rvr", "rate"]
REFERENCE = "S0"


def _grid(lo: float, hi: float, step: float) -> list[float]:
    n = round((hi - lo) / step)
    return [round(lo + step * i, 6) for i in range(n + 1)]


GRIDS = {"mom": _grid(-2.0, 3.0, 0.01), "hpi": _grid(-10.0, 10.0, 0.05), "rvr": _grid(-0.3, 0.3, 0.0025), "rate": _grid(-1.0, 1.0, 0.01)}
SEED = 137


def state_rows() -> list[dict]:
    return json.loads((VAL / "state_series.json").read_text())["rows"]


def signals() -> dict:
    return json.loads((VAL / "signals.json").read_text())["by_start_year"]


def target(r: dict) -> float:
    return math.log((r["A"] + 1) / (5 * r["L"] + 1))


def x_of(sig: dict, arm: str, o: int, s: str) -> float | None:
    e = sig.get(str(o), {}).get("states", {}).get(s)
    return None if e is None else e.get(arm)


def fit_b(train: list[tuple[float, float]], grid: list[float]) -> float:
    """Grid minimum of S(b) = sum |y - b x|; ties go to the smaller |b| (then the smaller b). S is convex and piecewise
    linear in b, minimised on the weighted-median interval of y/x (weights |x|), so only grid points in that interval, or
    the nearest one on each side of it, can be the grid minimum; those are evaluated exactly."""
    pts = sorted((y / x, abs(x)) for y, x in train if x != 0)
    S = lambda b: sum(abs(y - b * x) for y, x in train)
    if not pts:
        return min(grid, key=lambda g: (abs(g), g))
    tot = sum(w for _, w in pts)
    half, cum, lo, hi, tol = tot / 2, 0.0, None, None, 1e-12 * max(1.0, tot)
    for r, w in pts:
        cum += w
        if lo is None and cum >= half - tol:
            lo = r
        if cum > half + tol:
            hi = r
            break
    hi = lo if hi is None else hi
    inside = [g for g in grid if lo - 1e-12 <= g <= hi + 1e-12]
    below = [g for g in grid if g < lo - 1e-12][-1:]
    above = [g for g in grid if g > hi + 1e-12][:1]
    cands = sorted(set(inside + below + above), key=lambda g: (abs(g), g))
    best, bv = None, math.inf
    for b in cands:
        v = S(b)
        if v < bv - 1e-9 * max(1.0, abs(bv) if bv < math.inf else 1.0):
            best, bv = b, v
    return best  # type: ignore[return-value]


def fold(rows: list[dict], sig: dict, arm: str, o: int, s: str | None) -> dict:
    """b and centred residuals for scored state s (None = all states) at start year o, from rows of start years FIRST..o-5."""
    tr = [r for r in rows if FIRST <= r["o"] <= o - H and r["A"] is not None and r["s"] != s]
    if arm == REFERENCE:
        b, pairs = 0.0, [(target(r), 0.0) for r in tr]
    else:
        pairs = [(target(r), x) for r in tr if (x := x_of(sig, arm, r["o"], r["s"])) is not None]
        b = fit_b(pairs, GRIDS[arm]) if pairs else 0.0
    res = sorted(y - b * x for y, x in pairs)
    m = st.median(res) if res else 0.0  # no training row with the signal (state table, early start years): b = 0
    return {"b": b, "n": len(pairs), "errors": [round(e - m, 4) for e in res], "at_grid_edge": arm != REFERENCE and b in (GRIDS[arm][0], GRIDS[arm][-1])}


def cmd_fit() -> None:
    rows, sig = state_rows(), signals()
    states = sorted({r["s"] for r in rows})
    OUT.mkdir(parents=True, exist_ok=True)
    summary: dict = {}
    cfg = json.loads(E120_CONFIG.read_text())
    for arm in [*ARMS, REFERENCE]:
        by_o, folds = {}, {}
        for o in ORIGINS:
            per = {}
            for s in states:
                f = fold(rows, sig, arm, o, s)
                x = None if arm == REFERENCE else x_of(sig, arm, o, s)
                per[s] = {"f": round(f["b"] * x, 6) if x is not None else 0.0, "errors": f["errors"], "b": f["b"], "n": f["n"], "edge": f["at_grid_edge"]}
            by_o[str(o)] = {s: {"f": v["f"], "errors": v["errors"]} for s, v in per.items()}
            bs = [v["b"] for v in per.values()]
            folds[str(o)] = {"training_start_years": [FIRST, o - H], "b_min": min(bs), "b_max": max(bs), "b_median": st.median(bs),
                             "n_training_rows_median": st.median(v["n"] for v in per.values()), "any_at_grid_edge": any(v["edge"] for v in per.values()),
                             "states_without_signal": sum(1 for s in states if arm != REFERENCE and x_of(sig, arm, o, s) is None)}
        allf = fold(rows, sig, arm, 2025, None) if arm != REFERENCE else {"b": 0.0, "n": None}
        (OUT / f"state_cycle_{arm}.json").write_text(json.dumps({"by_origin": by_o}))
        (OUT / f"config_{arm}.json").write_text(json.dumps({
            "description": f"E-137 {arm}: state-first candidate (groups state, state_cycle), E-120 pools and bands",
            "groups": "state", "state_cycle": f"outputs/e137/state_cycle_{arm}.json",
            **{k: cfg[k] for k in ("pool_origins", "k_grid", "share_bands", "group_bands")}}, indent=1))
        summary[arm] = {"grid": None if arm == REFERENCE else [GRIDS[arm][0], GRIDS[arm][-1], round(GRIDS[arm][1] - GRIDS[arm][0], 6)],
                        "production_b_all_states_start_years_1990_2020": allf["b"], "folds": folds}
    doc = {"description": "E-137 fitted coefficients by scored start year (b over held-out states: min, median, max; each fold fits on "
                          "other states' rows of start years 1990..o-5). Production setting (if adopted) = the fit on all states and "
                          "start years 1990-2020. Residual pools are in outputs/e137/state_cycle_<arm>.json (git-ignored; rebuilt by fit).",
           "arms": summary}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps(doc, indent=1) + "\n")
    for arm, v in summary.items():
        print(arm, "production b", v["production_b_all_states_start_years_1990_2020"], {o: v["folds"][o]["b_median"] for o in v["folds"]})


def run_backtest(origins: list[int], out: str, hr: str, cfg: Path, rows: bool) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", E.EP,
           "--calibrate-from", E.CAL, "--loo", "--out", out, "--humming-rows", hr, "--metro-first", str(cfg.relative_to(ROOT))]
    cmd += ["--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3"] if rows else ["--rows", "no"]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_score_prod() -> None:
    """The production comparator (no --metro-first): the same origins, flags, draws and LOO widths as the arms."""
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, ORIGINS)), "--early-permits", E.EP, "--calibrate-from", E.CAL,
           "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3",
           "--out", "outputs/e137/bt_prod.json", "--humming-rows", "outputs/e137/hr_prod.json"]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_score(arm: str) -> None:
    if arm == "prod":
        cmd_score_prod()
        return
    cfg = OUT / f"config_{arm}.json"
    jobs = [lambda: run_backtest(ORIGINS, f"outputs/e137/bt_{arm}.json", f"outputs/e137/hr_{arm}.json", cfg, True),
            lambda: run_backtest(E.E058, f"outputs/e137/bench_{arm}.json", f"outputs/e137/bench_hr_{arm}.json", cfg, False)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


def evaluate(prod: dict, cand: dict, hp: dict, hc: dict) -> dict:
    """The registered rule (E-137 entry of validation/experiments.json), without N4 (run only if everything else passes)."""
    le = E.le
    P, C = [r for r in prod["rows"] if r["o"] in ORIGINS], [r for r in cand["rows"] if r["o"] in ORIGINS]
    br = lambda os=None: E.bias_reduction(P, C, os, seed=SEED)
    pooled, bust, expn = br(), br(BUST), br(EXPANSION)
    cp, sp = E.paired(P, C), E.state_paired(hp, hc)
    cov = {f"{lvl}_{int(L * 100)}": {"production": round(E.coverage(hp, lvl, L), 4), "candidate": round(E.coverage(hc, lvl, L), 4)} for lvl in ["county", "state"] for L in [0.8, 0.5]}
    bt_p, bt_c = E.bias_types(P), E.bias_types(C)
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in P if r["o"] in BUST}
    both = [r for r in C if r["o"] in BUST and key(r) in pd_]
    dm, dse = E.clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])
    t1 = pooled["reduction"] > pooled["bootstrap_se"] or (abs(pooled["candidate"]) <= 0.05 and abs(pooled["candidate"]) <= abs(pooled["production"]) + 0.01)
    gates = {
        "T1_pooled_bias": t1,
        "T2_bias_bust_and_expansion_each_reduced_by_1se": bust["reduction"] > bust["bootstrap_se"] and expn["reduction"] > expn["bootstrap_se"],
        "T3_county_skill_vs_last3_up_by_1se": cp["gain"] > cp["se"],
        "T4_state_skill_vs_last1_up_by_1se": sp["gain"] > sp["se"],
        "N1_coverage_80_county_and_state": all(abs(cov[f"{l}_80"]["candidate"] - 0.8) <= abs(cov[f"{l}_80"]["production"] - 0.8) + 0.02 for l in ["county", "state"]),
        "N2_coverage_50_county_and_state": all(abs(cov[f"{l}_50"]["candidate"] - 0.5) <= abs(cov[f"{l}_50"]["production"] - 0.5) + 0.02 for l in ["county", "state"]),
        "N3_bias_by_county_type": all(abs(bt_c[t]) <= abs(bt_p[t]) + 0.02 for t in E.TYPES),
        "N5_downturn_guard": dm <= 0.05,
    }
    bias_o = lambda rs: {o: round(st.median(le(r["a"], r["m"]) for r in rs if r["o"] == o), 4) for o in ORIGINS}
    return {"bias_pooled": pooled, "bias_bust": bust, "bias_expansion": expn, "county": cp, "state": sp, "coverage": cov,
            "bias_by_type": {"production": bt_p, "candidate": bt_c}, "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
            "bias_by_start_year": {"production": bias_o(P), "candidate": bias_o(C)},
            "gates": gates, "passes_all_but_N4": all(gates.values())}


def cmd_gates(arm: str) -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    res = evaluate(load("bt_prod.json"), load(f"bt_{arm}.json"), load("hr_prod.json"), load(f"hr_{arm}.json"))
    fits = json.loads((VAL / "fits.json").read_text())["arms"][arm]
    bt = load(f"bt_{arm}.json")["settings"]["metro_first"]
    doc = {"id": "E-137", "arm": arm, "decision_record": "D-177", **res,
           "N4_retrocasts": "run only if every other gate passes (registered): " + ("to run" if res["passes_all_but_N4"] else "not run, the arm already fails"),
           "production_b": fits["production_b_all_states_start_years_1990_2020"], "fold_b": {o: [v["b_min"], v["b_median"], v["b_max"]] for o, v in fits["folds"].items()},
           "share_k_by_fold": bt.get("k_by_fold_counts"),
           "inputs": {f: sha256_of(OUT / f) for f in ["bt_prod.json", "hr_prod.json", f"bt_{arm}.json", f"hr_{arm}.json", f"state_cycle_{arm}.json"]}}
    if arm == REFERENCE:
        doc["decision"] = "reference only (structure without a signal; not a candidate)"
    else:
        doc["decision"] = "REJECT: production unchanged" if not res["passes_all_but_N4"] else "pending N4 (retrocasts) and headlines"
    (VAL / arm).mkdir(parents=True, exist_ok=True)
    (VAL / arm / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change"]}, indent=1))
    print(arm, doc["decision"])


def cmd_humming(arm: str) -> None:
    sh = OUT / f"shadow_{arm}"
    if sh.exists():
        shutil.rmtree(sh)
    (sh / "validation").mkdir(parents=True)
    for f in ROOT.iterdir():
        if f.name not in ("validation", "pipeline", "outputs", ".git"):
            os.symlink(f, sh / f.name)
    shutil.copytree(ROOT / "pipeline", sh / "pipeline")
    for f in (ROOT / "validation").iterdir():
        if f.name not in ("baseline_benchmarks.json", "baseline_humming_rows.json"):
            os.symlink(f, sh / "validation" / f.name)
    shutil.copy(OUT / f"bench_{arm}.json", sh / "validation/baseline_benchmarks.json")
    shutil.copy(OUT / f"bench_hr_{arm}.json", sh / "validation/baseline_humming_rows.json")
    after = OUT / f"humming_after_{arm}"
    subprocess.run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], cwd=sh, check=True, stdout=subprocess.DEVNULL)

    def lines(h):
        c = h.get("criteria", h)
        c = c if isinstance(c, list) else list(c.values())
        return {str(x.get("id", x.get("number"))): {"status": x.get("status"), "summary": x.get("summary", x.get("line"))} for x in c}
    doc = {"description": f"E-137 ({arm}) humming: before = committed validation/humming.json; after = the same report in a shadow tree whose "
                          "E-058 benchmark table and humming rows come from the candidate; cycle-bias rows (E-108b) not re-run. Reported only.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / arm).mkdir(parents=True, exist_ok=True)
    (VAL / arm / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:180])


def cmd_state() -> None:
    """State-level out-of-sample table (reported, not gated): each arm's state forecast 5L exp(f) against last1 and last3,
    start years 1995-2019 (1995 trains on 1990 only), by phase; pooled over states, WA/NC/MI/MT inside pooled figures only."""
    rows, sig = state_rows(), signals()
    by = {(r["o"], r["s"]): r for r in rows if r["A"] is not None}
    out = {}
    for arm in [*ARMS, REFERENCE]:
        errs = {"bust_2005_2009": [], "expansion_2010_2019": [], "start_1995_2004": []}
        base = {k: {"last1": [], "last3": []} for k in errs}
        for o in range(1995, 2020):
            for s in sorted({k[1] for k in by if k[0] == o}):
                r = by[(o, s)]
                f = fold(rows, sig, arm, o, s)
                x = None if arm == REFERENCE else x_of(sig, arm, o, s)
                fc = (5 * r["L"] + 1) * math.exp(f["b"] * x if x is not None else 0.0) - 1
                k = "bust_2005_2009" if o in BUST else "expansion_2010_2019" if o in EXPANSION else "start_1995_2004"
                errs[k].append(E.le(r["A"], fc))
                base[k]["last1"].append(E.le(r["A"], 5 * r["last1"]))
                base[k]["last3"].append(E.le(r["A"], 5 * r["L"]))
        out[arm] = {k: {"n": len(v), "median_signed": round(st.median(v), 4), "mae": round(st.mean(abs(e) for e in v), 4),
                        "mae_last1": round(st.mean(abs(e) for e in base[k]["last1"]), 4), "mae_last3": round(st.mean(abs(e) for e in base[k]["last3"]), 4)}
                    for k, v in errs.items()}
    (VAL / "state_level_oos.json").write_text(json.dumps({"description": cmd_state.__doc__, "error": "log((A+1)/(forecast+1)), + = forecast low", "arms": out}, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def cmd_summary() -> None:
    """One comparison table over the arms (validation/experiments/e137/result.json)."""
    rows = {}
    for arm in [*ARMS, REFERENCE]:
        r = json.loads((VAL / arm / "result.json").read_text())
        hc = VAL / arm / "humming_compare.json"
        hum = json.loads(hc.read_text())["after"] if hc.exists() else {}
        rows[arm] = {
            "pooled_bias": r["bias_pooled"]["candidate"], "bust_bias": r["bias_bust"]["candidate"], "expansion_bias": r["bias_expansion"]["candidate"],
            "county_mae_gain": [r["county"]["gain"], r["county"]["se"]], "state_mae_gain": [r["state"]["gain"], r["state"]["se"]],
            "state_skill_vs_last1": r["state"]["skill_vs_last1_candidate"], "county_skill_vs_last3": r["county"]["skill_vs_last3_candidate"],
            "coverage": {k: v["candidate"] for k, v in r["coverage"].items()}, "bias_by_type": r["bias_by_type"]["candidate"],
            "downturn_mae_change": r["downturn_mae_change"], "production_b": r["production_b"], "gates": r["gates"], "decision": r["decision"],
            "humming_after": {k: v["status"] for k, v in hum.items()}}
    r0 = json.loads((VAL / "mom" / "result.json").read_text())
    prod = {"pooled_bias": r0["bias_pooled"]["production"], "bust_bias": r0["bias_bust"]["production"], "expansion_bias": r0["bias_expansion"]["production"],
            "state_skill_vs_last1": r0["state"]["skill_vs_last1_production"], "county_skill_vs_last3": r0["county"]["skill_vs_last3_production"],
            "coverage": {k: v["production"] for k, v in r0["coverage"].items()}, "bias_by_type": r0["bias_by_type"]["production"],
            "humming": {k: v["status"] for k, v in json.loads((VAL / "mom" / "humming_compare.json").read_text())["before"].items()}}
    doc = {"id": "E-137", "decision_record": "D-177", "basis": "production db14329 (E-117 baseline), start years 2005-2019, 44,548 county rows; each arm alone",
           "production": prod, "arms": rows, "state_level_out_of_sample": json.loads((VAL / "state_level_oos.json").read_text())["arms"],
           "decision": "REJECT every arm: production unchanged" if not any(v["decision"].startswith("pending") for v in rows.values()) else "see arms"}
    (VAL / "result.json").write_text(json.dumps(doc, indent=1) + "\n")
    for a, v in rows.items():
        print(a, v["pooled_bias"], v["bust_bias"], v["expansion_bias"], v["county_mae_gain"], v["state_mae_gain"], [k for k, ok in v["gates"].items() if not ok])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "score", "gates", "humming", "state", "summary"])
    ap.add_argument("arm", nargs="?", choices=[*ARMS, REFERENCE, "prod"])
    a = ap.parse_args()
    if a.cmd in ("fit", "state", "summary"):
        {"fit": cmd_fit, "state": cmd_state, "summary": cmd_summary}[a.cmd]()
        return 0
    if not a.arm:
        raise SystemExit("give an arm: " + ", ".join([*ARMS, REFERENCE]))
    {"score": cmd_score, "gates": cmd_gates, "humming": cmd_humming}[a.cmd](a.arm)
    return 0


if __name__ == "__main__":
    sys.exit(main())
