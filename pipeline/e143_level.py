"""E-143 (D-183): the monthly-permits signal as a flat state level shift, capped at the back-tested horizon (follows E-141).

DESIGNED AFTER E-141's result (Paul, 2026-10-18: "B: run the flat-shift arm only, capped at the horizon the back-test
covers, under the new noise-based tolerances, disclosed as following E-141"). Arm A (E-141 unchanged) is not run.

What:   Signal x(s, o): E-137's mom (validation/experiments/e137/signals.json), as in E-141.
        Mechanism: production (E-117 anchor) times a flat level factor exp(c) on every county of state s, with
        c = gamma (x - xbar), applied through the shared drift path (cli/baseline-backtest.ts --cycle-drift and cli/run.ts
        --baseline-cycle-drift with "shape": {"kind": "level", "max_years": 5}; model/src/baseline.ts driftShape): years
        s = 1..5 after the last data year get exp(c), later years none (the back-test covers s = 1..5; a headline's
        2031, s = 6, is not adjusted). c = 0 where x is missing.
        Centring: E-133's fit-sample rule, xbar = mean of x over the fit rows (start years 1990..o-5, both phases), plus
        an intercept a estimated and discarded (E-141's rule: the state rows' target is relative to last3, not production).
        Fit (rolling origin plus leave-state-out): (a, gamma) minimise sum |y - a - gamma (x - xbar)| over OTHER states'
        E-137 state rows with start years 1990..o-5 and x present (y = log((A + 1) / (5 L + 1)): a five-year level, the
        same quantity as the flat factor); gamma on a grid -1.00 .. +2.00 step 0.005; a = median of y - gamma u for each
        gamma; ties to the smaller |gamma|, then the negative one; a later grid point replaces the best only if better by a
        relative 1e-9. Retrocasts: rows 1990..o_c-5, case's state left out, x(o_c) only if public by the case's as-of date
        (else 0). Headlines: all states, 1990-2020, x(2025).
Gate:   validation/experiments.json E-143; tolerances from validation/noise_tolerances.json (placebo pair).
Usage:  uv run python -m pipeline.e143_level score-prod | fit | score | retro | headlines | gates | humming
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline import e121_price_cost as E
from pipeline import e141_mom_drift as M
from pipeline.http import sha256_of

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation/experiments/e143"
OUT = ROOT / "outputs/e143"
TOLF = ROOT / "validation/noise_tolerances.json"
ORIGINS, BUST, EXPANSION, H, FIRST = M.ORIGINS, M.BUST, M.EXPANSION, M.H, M.FIRST
GRID = [round(-1.0 + 0.005 * i, 4) for i in range(601)]
SHAPE = {"kind": "level", "max_years": H}
SEED = 143
NAME = "E143"
HEAD_STATES = ["42", "33"]


def fit(rows: list[dict], last_o: int, skip_state: str | None) -> dict:
    tr = [(M.target(r), x) for r in rows if FIRST <= r["o"] <= last_o and r["A"] is not None and r["s"] != skip_state
          and (x := M.x_of(r["o"], r["s"])) is not None]
    if not tr:
        return {"gamma": 0.0, "a": 0.0, "xbar": 0.0, "n": 0}
    xbar = sum(x for _, x in tr) / len(tr)
    d = pl.DataFrame({"y": [y for y, _ in tr], "u": [x - xbar for _, x in tr]}).join(pl.DataFrame({"b": GRID}), how="cross")
    d = d.with_columns(e=pl.col("y") - pl.col("b") * pl.col("u")).with_columns(a=pl.col("e").median().over("b"))
    v = d.group_by("b").agg(obj=(pl.col("e") - pl.col("a")).abs().sum(), a=pl.col("a").first())
    best = None
    for b, obj, a in sorted(v.iter_rows(), key=lambda t: (abs(t[0]), t[0])):
        if best is None or obj < best[0] - 1e-9 * max(1.0, best[0]):
            best = (obj, b, a)
    return {"gamma": best[1], "a": round(best[2], 6), "xbar": round(xbar, 6), "n": len(tr), "at_grid_edge": best[1] in (GRID[0], GRID[-1])}


def level(f: dict, x: float | None) -> float:
    return round(f["gamma"] * (x - f["xbar"]), 6) if x is not None else 0.0


def cmd_score_prod() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    M.backtest(ORIGINS, "outputs/e143/bt_prod.json", "outputs/e143/hr_prod.json", None, True)


def cmd_fit() -> None:
    rows = M.state_rows()
    states = sorted({r["s"] for r in rows})
    by_county: dict[int, set[str]] = {}
    for r in json.loads((OUT / "bt_prod.json").read_text())["rows"]:
        if r["o"] in ORIGINS:
            by_county.setdefault(r["o"], set()).add(r["g"])
    folds, drift = {}, {}
    for o in ORIGINS:
        per = {s: fit(rows, o - H, s) for s in states}
        c = {s: level(per[s], M.x_of(o, s)) for s in states}
        drift[str(o)] = {g: c[g[:2]] for g in sorted(by_county.get(o, ())) if g[:2] in c}
        gs = [v["gamma"] for v in per.values()]
        folds[str(o)] = {"training_start_years": [FIRST, o - H], "gamma_min_median_max": [min(gs), st.median(gs), max(gs)],
                         "xbar_median": st.median(v["xbar"] for v in per.values()), "any_at_grid_edge": any(v.get("at_grid_edge") for v in per.values()),
                         "states_without_signal": sum(1 for s in states if M.x_of(o, s) is None), "mean_level_over_states": round(st.mean(c.values()), 5)}
    prod = fit(rows, 2020, None)
    (OUT / "drift_E143.json").write_text(json.dumps({"shape": SHAPE, "by_origin": drift}))
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({"description": "E-143 fits per scored start year over held-out states (other states' rows 1990..o-5): gamma (min, median, max), "
                                                              "median xbar; mean level over states. Production setting = all states, 1990-2020.",
                                               "grid": [GRID[0], GRID[-1], 0.005], "shape": SHAPE, "production": prod, "folds": folds}, indent=1) + "\n")
    print("production", prod)
    for o, f in folds.items():
        print(o, f["gamma_min_median_max"], f["xbar_median"], f["mean_level_over_states"])


def cmd_score() -> None:
    d = OUT / "drift_E143.json"
    jobs = [lambda: M.backtest(ORIGINS, f"outputs/e143/bt_{NAME}.json", f"outputs/e143/hr_{NAME}.json", d, True),
            lambda: M.backtest(E.E058, f"outputs/e143/bench_{NAME}.json", f"outputs/e143/bench_hr_{NAME}.json", d, False)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


def case_level(case_id: str) -> tuple[float, dict]:
    from pipeline.retrocast import load_case
    case = load_case(case_id)
    s, o = E.case_origin(case_id)
    f = fit(M.state_rows(), o - H, s)
    public = dt.date.fromisoformat(case["as_of_date"]) >= dt.date(o + 1, 6, 1)
    c = level(f, M.x_of(o, s)) if public else 0.0
    return c, {"case": case_id, "last_permit_year": o, "gamma": f["gamma"], "signal_public_by_as_of": public, "level_is_zero": c == 0.0}


def retro_one(case_id: str, label: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    meta = None
    if label != "C0":
        c, meta = case_level(case_id)
        s, _ = E.case_origin(case_id)
        f = OUT / f"drift_case_{case_id}.json"
        f.write_text(json.dumps({"shape": SHAPE, "all": {g: c for g in M.state_counties(s, ROOT / f"data/asof/{case_id}")}}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "candidate": label, "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"],
            "run_id": run["run_id"], "level_meta": meta}


def cmd_retro() -> None:
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in E.CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    f = fit(M.state_rows(), 2020, None)

    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e143/headline_{name}"]
        if name == NAME:
            p = OUT / f"drift_headline_{s}.json"
            p.write_text(json.dumps({"shape": SHAPE, "all": {g: level(f, M.x_of(2025, s)) for g in M.state_counties(s, ROOT / "data/processed")}}))
            cmd += ["--baseline-cycle-drift", str(p.relative_to(ROOT))]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode not in (0, 2):
            raise SystemExit(r.stderr[-2000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in HEAD_STATES]))


def evaluate(prod: dict, cand: dict, hp: dict, hc: dict, retro: list[dict], tol: dict) -> dict:
    """The registered rule (E-143 entry): E-133's targets T2-T4; every no-worse check against the placebo tolerances."""
    le = E.le
    tc, ts = tol["county"], tol["state"]
    P, C = [r for r in prod["rows"] if r["o"] in ORIGINS], [r for r in cand["rows"] if r["o"] in ORIGINS]
    br = lambda os=None: E.bias_reduction(P, C, os, seed=SEED)
    pooled, bust, expn = br(), br(BUST), br(EXPANSION)
    cp, sp = E.paired(P, C), E.state_paired(hp, hc)
    cov = {f"{l}_{int(L * 100)}": {"production": round(E.coverage(hp, l, L), 4), "candidate": round(E.coverage(hc, l, L), 4)} for l in ["county", "state"] for L in [0.8, 0.5]}
    bt_p, bt_c = E.bias_types(P), E.bias_types(C)
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in P if r["o"] in BUST}
    both = [r for r in C if r["o"] in BUST and key(r) in pd_]
    dm, dse = E.clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in E.CASES), st.mean(c1[k]["is_over_actual"] for k in E.CASES)
    left = [k for k in E.CASES if c0[k]["inside_80"] and not c1[k]["inside_80"]]
    covtol = {"county_80": tc["coverage_80"], "county_50": tc["coverage_50"], "state_80": ts["coverage_80"], "state_50": ts["coverage_50"]}
    nominal = {"80": 0.8, "50": 0.5}
    gates = {
        "T2_bias_bust_and_expansion_each_reduced_by_1se": bust["reduction"] > bust["bootstrap_se"] and expn["reduction"] > expn["bootstrap_se"],
        "T3_county_skill_vs_last3_up_by_1se": cp["gain"] > cp["se"],
        "T4_state_skill_vs_last1_up_by_1se": sp["gain"] > sp["se"],
        "NW_pooled_bias": abs(pooled["candidate"]) - abs(pooled["production"]) <= tc["bias_pooled"],
        "N1_N2_coverage": all(abs(cov[k]["candidate"] - nominal[k[-2:]]) - abs(cov[k]["production"] - nominal[k[-2:]]) <= covtol[k] for k in cov),
        "N3_bias_by_county_type": all(abs(bt_c[t]) - abs(bt_p[t]) <= tc[f"bias_type_{t}"] for t in E.TYPES),
        "N4_retrocasts": is1 - is0 <= tol["retrocasts_is_over_actual"] and is1 <= 1.05 * is0 and not left,  # placebo SE and the 1.05 x C0 floor, both
        "N5_downturn_guard": dm <= tc["downturn_mae"],
    }
    return {"bias_pooled": pooled, "bias_bust": bust, "bias_expansion": expn, "county": cp, "state": sp, "coverage": cov,
            "bias_by_type": {"production": bt_p, "candidate": bt_c}, "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
            "retrocasts": {"mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4)}, "left_80_range": left,
                           "cases": [{k: r[k] for k in ("case", "candidate", "is_over_actual", "inside_80", "level_meta")} for r in retro]},
            "gates": gates, "passes_all": all(gates.values())}


def cmd_gates() -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    tol = json.loads(TOLF.read_text())["tolerances"]
    res = evaluate(load("bt_prod.json"), load(f"bt_{NAME}.json"), load("hr_prod.json"), load(f"hr_{NAME}.json"), load("retro.json"), tol)
    heads = {}
    for n in ["before", NAME]:
        for s in HEAD_STATES:
            f = OUT / f"headline_{n}/run_{s}.json"
            if not f.exists():
                raise SystemExit(f"{f.relative_to(ROOT)} missing: run `headlines` first")
            b = json.loads(f.read_text())["baseline"]
            heads[f"{n}_{s}"] = {**{k: round(b["five_year_total"][k]) for k in ("p10", "p50", "p90")}, "p50_by_year": [round(y["p50"]) for y in b["by_year"]]}
    le = E.le
    P = [r for r in load("bt_prod.json")["rows"] if r["o"] in ORIGINS]
    C = [r for r in load(f"bt_{NAME}.json")["rows"] if r["o"] in ORIGINS]
    bias_o = lambda rs: {o: round(st.median(le(r["a"], r["m"]) for r in rs if r["o"] == o), 4) for o in ORIGINS}
    fits = json.loads((VAL / "fits.json").read_text())
    doc = {"id": "E-143", "decision_record": "D-183", "follows": "E-141 (D-181); designed after its result", "production_setting": fits["production"],
           **res, "bias_by_start_year": {"production": bias_o(P), "candidate": bias_o(C)}, "headlines_pa_nh_five_year": heads,
           "tolerances_file_sha256": sha256_of(TOLF),
           "inputs": {**{f: sha256_of(OUT / f) for f in ["bt_prod.json", "hr_prod.json", f"bt_{NAME}.json", f"hr_{NAME}.json", "drift_E143.json", "retro.json",
                                                         *[f"drift_case_{c}.json" for c in E.CASES], *[f"drift_headline_{s}.json" for s in HEAD_STATES]]},
                      **{str(f.relative_to(ROOT)): sha256_of(f) for f in [VAL / "fits.json", M.E137 / "signals.json", M.E137 / "state_series.json"]}}}
    doc["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (VAL / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type",
                                          "downturn_mae_change", "retrocasts", "headlines_pa_nh_five_year"]}, indent=1, default=str))
    print(doc["decision"])


def cmd_humming() -> None:
    sh = OUT / "shadow"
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
    shutil.copy(OUT / f"bench_{NAME}.json", sh / "validation/baseline_benchmarks.json")
    shutil.copy(OUT / f"bench_hr_{NAME}.json", sh / "validation/baseline_humming_rows.json")
    after = OUT / "humming_after"
    subprocess.run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], cwd=sh, check=True, stdout=subprocess.DEVNULL)

    def lines(h):
        c = h.get("criteria", h)
        c = c if isinstance(c, list) else list(c.values())
        return {str(x.get("id", x.get("number"))): {"status": x.get("status"), "summary": x.get("summary", x.get("line"))} for x in c}
    doc = {"description": "E-143 humming: before = committed validation/humming.json; after = the same report in a shadow tree whose E-058 benchmark table and humming "
                          "rows come from the candidate. Criterion 4's 'over the cycle' figures come from the production cycle-bias file (not re-run). Reported only.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:180])


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"score-prod": cmd_score_prod, "fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines,
            "gates": cmd_gates, "humming": cmd_humming}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
