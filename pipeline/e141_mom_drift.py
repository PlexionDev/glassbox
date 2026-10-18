"""E-141 (D-181): the monthly-permits signal as a state drift on production's county paths (follows E-137, D-177).

What:   Signal x(s, o): E-137's mom, log((Y(o+1) + 1) / (Y(o) + 1)), Y(t) = units authorised January-April of year t in
        the April year-to-date BPS state file of year t, as posted (validation/experiments/e137/signals.json; missing
        where a state-year holds a sealed county-year, D-151, or where the April file was not public on the information
        date, 1 June o+1).
        Mechanism (one, everywhere, D-136; the shared drift path of E-121/E-133): production (E-117 anchor) plus an
        annual log drift g = beta (x - xbar) on every county of state s, county draws x exp(g h) in forecast year h
        (cli/baseline-backtest.ts --cycle-drift; cli/run.ts --baseline-cycle-drift). No E-120 shares: production's
        county medians and ranges are kept, only scaled by the state's drift. Where x is missing, g = 0.
        Centring (stated before running): xbar = the mean of x over the fit rows (E-133's rule). With the long
        training (start years 1990 .. o-5) the fit rows span both phases (the early-1990s bust and the 1990s
        expansion; from start year 2010 also the 2007-09 bust), so xbar is not taken from one phase only, the failure
        E-133 recorded. In addition the fit carries an intercept a that is estimated and then DISCARDED: the state
        rows' target is relative to the state's recent level (last3), whose average error is not production's; the
        intercept absorbs that offset so beta is a slope only, and production keeps its own level.
        Fit (rolling origin plus leave-state-out): for scored state s and start year o, (a, beta) minimise
            sum |y - a - F(beta (x - xbar))|,  y = log((A + 1) / (5 L + 1)) (E-137 state rows),
            F(g) = log(mean over h = 1..5 of exp(g h))  (the five-year factor of the drift on a flat path),
        over OTHER states' rows with start years 1990 .. o-5 and x present; beta on a grid -0.50 .. +1.00 step 0.005,
        a = the median of y - F for each beta (exact for a given beta); ties to the smaller |beta|, then the negative
        beta; a later grid point replaces the best only if better by a relative 1e-9.
        Production setting (retrocasts and headlines): retrocast case with last permit year o_c: rows 1990 .. o_c - 5,
        the case's state left out, x(o_c) only if its April file was public by the case's as-of date (1 June o_c + 1,
        the documented rule; else g = 0); headlines: all states, start years 1990-2020, x(2025).
Builder rule (E-138, comparator only): the frozen definition (validation/builder_rule.json) scored on the long state
        rows 1990-2019 against last1, last3 and the E-141 state-level fit; reported, never gated.
No-inspection rule: only pooled figures are printed or committed; drift files keyed by county live under outputs/e141/.
Usage:  uv run python -m pipeline.e141_mom_drift fit | score | gates | retro | headlines | humming | builder | noise
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import shutil
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline import e121_price_cost as E
from pipeline.http import sha256_of

ROOT = Path(__file__).resolve().parent.parent
E137 = ROOT / "validation/experiments/e137"
VAL = ROOT / "validation/experiments/e141"
OUT = ROOT / "outputs/e141"
ORIGINS = list(range(2005, 2020))
BUST, EXPANSION = list(range(2005, 2010)), list(range(2010, 2020))
FIRST, H = 1990, 5
GRID = [round(-0.5 + 0.005 * i, 4) for i in range(301)]
SEED = 141
NAME = "E141"
HEAD_STATES = ["42", "33"]


def state_rows() -> list[dict]:
    return json.loads((E137 / "state_series.json").read_text())["rows"]


SIG = None


def x_of(o: int, s: str) -> float | None:
    global SIG
    if SIG is None:
        SIG = json.loads((E137 / "signals.json").read_text())["by_start_year"]
    e = SIG.get(str(o), {}).get("states", {}).get(s)
    return None if e is None else e.get("mom")


def F(g: float) -> float:
    return math.log(sum(math.exp(g * h) for h in range(1, H + 1)) / H)


def target(r: dict) -> float:
    return math.log((r["A"] + 1) / (5 * r["L"] + 1))


def fit(rows: list[dict], last_o: int, skip_state: str | None) -> dict:
    """(a, beta, xbar) on rows of start years FIRST..last_o with outcomes and x, other than skip_state."""
    tr = [(target(r), x) for r in rows if FIRST <= r["o"] <= last_o and r["A"] is not None and r["s"] != skip_state
          and (x := x_of(r["o"], r["s"])) is not None]
    if not tr:
        return {"beta": 0.0, "a": 0.0, "xbar": 0.0, "n": 0}
    xbar = sum(x for _, x in tr) / len(tr)
    # every grid beta at once: residual e = y - F(beta (x - xbar)), a = median(e), objective = sum |e - a|
    d = pl.DataFrame({"y": [y for y, _ in tr], "u": [x - xbar for _, x in tr]}).join(pl.DataFrame({"b": GRID}), how="cross")
    g = pl.col("b") * pl.col("u")
    # series form 3g + g^2 (H = 5) near 0, where exp(g) - 1 cancels
    Fg = (pl.when(g.abs() < 1e-6).then(3 * g + g * g)
          .otherwise((g.exp() * ((g * H).exp() - 1) / (H * (g.exp() - 1))).log()))  # log of mean_h exp(g h), h = 1..H
    d = d.with_columns(e=pl.col("y") - Fg).with_columns(a=pl.col("e").median().over("b"))
    v = d.group_by("b").agg(obj=(pl.col("e") - pl.col("a")).abs().sum(), a=pl.col("a").first())
    best = None
    for b, obj, a in sorted(v.iter_rows(), key=lambda t: (abs(t[0]), t[0])):
        if best is None or obj < best[0] - 1e-9 * max(1.0, best[0]):
            best = (obj, b, a)
    return {"beta": best[1], "a": round(best[2], 6), "xbar": round(xbar, 6), "n": len(tr), "at_grid_edge": best[1] in (GRID[0], GRID[-1])}


def prod_rows() -> list[dict]:
    return [r for r in json.loads((OUT / "bt_prod.json").read_text())["rows"] if r["o"] in ORIGINS]


def cmd_fit() -> None:
    rows = state_rows()
    states = sorted({r["s"] for r in rows})
    by_county: dict[int, set[str]] = {}
    for r in prod_rows():
        by_county.setdefault(r["o"], set()).add(r["g"])
    folds, drift = {}, {}
    for o in ORIGINS:
        per = {s: fit(rows, o - H, s) for s in states}
        g = {s: (round(per[s]["beta"] * (x - per[s]["xbar"]), 6) if (x := x_of(o, s)) is not None else 0.0) for s in states}
        drift[str(o)] = {c: g[c[:2]] for c in sorted(by_county.get(o, ())) if c[:2] in g}
        bs = [v["beta"] for v in per.values()]
        folds[str(o)] = {"training_start_years": [FIRST, o - H], "beta_min_median_max": [min(bs), st.median(bs), max(bs)],
                         "xbar_median": st.median(v["xbar"] for v in per.values()), "a_median": st.median(v["a"] for v in per.values()),
                         "n_median": st.median(v["n"] for v in per.values()), "any_at_grid_edge": any(v.get("at_grid_edge") for v in per.values()),
                         "states_without_signal": sum(1 for s in states if x_of(o, s) is None),
                         "mean_drift_over_states": round(st.mean(g.values()), 5)}
    prod = fit(rows, 2020, None)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "drift_E141.json").write_text(json.dumps({"by_origin": drift}))
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({
        "description": "E-141 fits: per scored start year, over held-out states (each fitted on other states' rows of start years 1990..o-5): beta "
                       "(min, median, max), median xbar and discarded intercept a; mean drift over states. Production setting = all states, 1990-2020.",
        "grid": [GRID[0], GRID[-1], 0.005], "production": prod, "folds": folds}, indent=1) + "\n")
    print("production", prod)
    for o, f in folds.items():
        print(o, f["beta_min_median_max"], f["xbar_median"], f["mean_drift_over_states"])


def backtest(origins: list[int], out: str, hr: str, drift: Path | None, rows: bool) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", E.EP,
           "--calibrate-from", E.CAL, "--loo", "--out", out, "--humming-rows", hr]
    cmd += ["--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3"] if rows else ["--rows", "no"]
    if drift:
        cmd += ["--cycle-drift", str(drift.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_score_prod() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    backtest(ORIGINS, "outputs/e141/bt_prod.json", "outputs/e141/hr_prod.json", None, True)


def cmd_score() -> None:
    d = OUT / "drift_E141.json"
    jobs = [lambda: backtest(ORIGINS, f"outputs/e141/bt_{NAME}.json", f"outputs/e141/hr_{NAME}.json", d, True),
            lambda: backtest(E.E058, f"outputs/e141/bench_{NAME}.json", f"outputs/e141/bench_hr_{NAME}.json", d, False)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


def state_counties(state: str, data_dir: Path) -> list[str]:
    from pipeline import sealed
    df = sealed.read_county_permits(data_dir / "permits_county_annual.parquet", ["geoid", "year"])
    return sorted({g for g in df["geoid"].to_list() if g[:2] == state})


def case_drift(case_id: str) -> tuple[dict[str, float], dict]:
    from pipeline.retrocast import load_case
    case = load_case(case_id)
    s, o = E.case_origin(case_id)
    f = fit(state_rows(), o - H, s)
    x = x_of(o, s)
    public = dt.date.fromisoformat(case["as_of_date"]) >= dt.date(o + 1, 6, 1)
    g = round(f["beta"] * (x - f["xbar"]), 6) if (x is not None and public) else 0.0
    return {c: g for c in state_counties(s, ROOT / f"data/asof/{case_id}")}, {"case": case_id, "last_permit_year": o, "beta": f["beta"],
                                                                                "signal_public_by_as_of": public, "drift_is_zero": g == 0.0}


def retro_one(case_id: str, label: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    meta = None
    if label != "C0":
        d, meta = case_drift(case_id)
        f = OUT / f"drift_case_{case_id}.json"
        f.write_text(json.dumps({"all": d}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "candidate": label, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"], "drift_meta": meta}


def cmd_retro() -> None:
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in E.CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    f = fit(state_rows(), 2020, None)

    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e141/headline_{name}"]
        if name == NAME:
            x = x_of(2025, s)
            g = round(f["beta"] * (x - f["xbar"]), 6) if x is not None else 0.0
            p = OUT / f"drift_headline_{s}.json"
            p.write_text(json.dumps({"all": {c: g for c in state_counties(s, ROOT / "data/processed")}}))
            cmd += ["--baseline-cycle-drift", str(p.relative_to(ROOT))]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode not in (0, 2):
            raise SystemExit(r.stderr[-2000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in HEAD_STATES]))


def cmd_gates() -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    prod, cand, hp, hc = load("bt_prod.json"), load(f"bt_{NAME}.json"), load("hr_prod.json"), load(f"hr_{NAME}.json")
    le = E.le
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
    retro = load("retro.json")
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in E.CASES), st.mean(c1[k]["is_over_actual"] for k in E.CASES)
    left = [k for k in E.CASES if c0[k]["inside_80"] and not c1[k]["inside_80"]]
    t1 = pooled["reduction"] > pooled["bootstrap_se"] or (abs(pooled["candidate"]) <= 0.05 and abs(pooled["candidate"]) <= abs(pooled["production"]) + 0.01)
    gates = {
        "T1_pooled_bias": t1,
        "T2_bias_bust_and_expansion_each_reduced_by_1se": bust["reduction"] > bust["bootstrap_se"] and expn["reduction"] > expn["bootstrap_se"],
        "T3_county_skill_vs_last3_up_by_1se": cp["gain"] > cp["se"],
        "T4_state_skill_vs_last1_up_by_1se": sp["gain"] > sp["se"],
        "N1_coverage_80_county_and_state": all(abs(cov[f"{l}_80"]["candidate"] - 0.8) <= abs(cov[f"{l}_80"]["production"] - 0.8) + 0.02 for l in ["county", "state"]),
        "N2_coverage_50_county_and_state": all(abs(cov[f"{l}_50"]["candidate"] - 0.5) <= abs(cov[f"{l}_50"]["production"] - 0.5) + 0.02 for l in ["county", "state"]),
        "N3_bias_by_county_type": all(abs(bt_c[t]) <= abs(bt_p[t]) + 0.02 for t in E.TYPES),
        "N4_retrocasts_1_05": is1 <= 1.05 * is0 and not left,
        "N5_downturn_guard": dm <= 0.05,
    }
    heads = {}
    for n in ["before", NAME]:
        for s in HEAD_STATES:
            f = OUT / f"headline_{n}/run_{s}.json"
            if not f.exists():
                raise SystemExit(f"{f.relative_to(ROOT)} missing: run `headlines` first")
            b = json.loads(f.read_text())["baseline"]["five_year_total"]
            heads[f"{n}_{s}"] = {k: round(b[k]) for k in ("p10", "p50", "p90")}
    bias_o = lambda rs: {o: round(st.median(le(r["a"], r["m"]) for r in rs if r["o"] == o), 4) for o in ORIGINS}
    fits = json.loads((VAL / "fits.json").read_text())
    doc = {"id": "E-141", "decision_record": "D-181", "follows": "E-137 (D-177)", "production_setting": fits["production"],
           "bias_pooled": pooled, "bias_bust": bust, "bias_expansion": expn, "county": cp, "state": sp, "coverage": cov,
           "bias_by_type": {"production": bt_p, "candidate": bt_c}, "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
           "bias_by_start_year": {"production": bias_o(P), "candidate": bias_o(C)},
           "retrocasts": {"mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4)}, "left_80_range": left,
                          "cases": [{k: r[k] for k in ("case", "candidate", "is_over_actual", "inside_80", "drift_meta")} for r in retro]},
           "headlines_pa_nh_five_year": heads, "gates": gates, "passes_all": all(gates.values()),
           "inputs": {**{f: sha256_of(OUT / f) for f in ["bt_prod.json", "hr_prod.json", f"bt_{NAME}.json", f"hr_{NAME}.json", "drift_E141.json", "retro.json",
                                                          *[f"drift_case_{c}.json" for c in E.CASES], *[f"drift_headline_{s}.json" for s in HEAD_STATES]]},
                      **{str(f.relative_to(ROOT)): sha256_of(f) for f in [VAL / "fits.json", E137 / "signals.json", E137 / "state_series.json"]}}}
    doc["decision"] = "ADOPT" if doc["passes_all"] else "REJECT: production unchanged"
    (VAL / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change", "retrocasts", "headlines_pa_nh_five_year"]}, indent=1, default=str))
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
    doc = {"description": "E-141 humming: before = committed validation/humming.json; after = the same report in a shadow tree whose E-058 benchmark table "
                          "and humming rows come from the candidate (the E-058 command, no builder column, so criterion 2-3 use the E-058 comparators). Reported only. "
                          "Criterion 4's 'over the cycle' figures come from the production cycle-bias file (E-108b), not re-run: they are production's.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:180])


def cmd_builder() -> None:
    """E-138 builder rule (frozen) on the long state rows, start years 1990-2019: comparator only, pooled figures."""
    br = json.loads((ROOT / "validation/builder_rule.json").read_text())
    fac = {int(k): v for k, v in br["factor_by_start_year"].items()}
    rows = [r for r in state_rows() if FIRST <= r["o"] <= 2019 and r["A"] is not None]
    groups = {"1990_2004": range(1990, 2005), "bust_2005_2009": range(2005, 2010), "expansion_2010_2019": range(2010, 2020), "all_1990_2019": range(1990, 2020)}
    out = {}
    cache = {}
    for name, yrs in groups.items():
        rs = [r for r in rows if r["o"] in yrs]
        def mae(f):
            return round(st.mean(abs(E.le(r["A"], f(r))) for r in rs), 4)
        def e141(r):
            k = (r["o"], r["s"])
            if k not in cache:
                f = fit(rows, r["o"] - H, r["s"])
                x = x_of(r["o"], r["s"])
                g = f["beta"] * (x - f["xbar"]) if x is not None and f["n"] else 0.0
                cache[k] = (5 * r["L"] + 1) * math.exp(f["a"] + F(g)) - 1
            return cache[k]
        out[name] = {"n": len(rs), "builder": mae(lambda r: 5 * r["last1"] * fac[r["o"]]), "last1": mae(lambda r: 5 * r["last1"]),
                     "last3": mae(lambda r: 5 * r["L"]), "e141_state_fit_with_intercept": mae(e141),
                     "builder_bias": round(st.median(E.le(r["A"], 5 * r["last1"] * fac[r["o"]]) for r in rs), 4)}
    trig = sorted(o for o in range(FIRST, 2020) if fac[o] != 1.0)
    doc = {"description": "E-138 builder rule (frozen definition, validation/builder_rule.json) scored on the E-137 long state rows "
                          "(statewide five-year totals, start years 1990-2019; mean absolute log error log((A+1)/(forecast+1))); comparator only, "
                          "reported, not gated. e141_state_fit_with_intercept = the E-141 state-level fit used as a forecast (5L exp(a + F(g)), "
                          "rolling origin, leave-state-out; start years before 1995 train on few rows). The production model has no state rows "
                          "before start year 2005 (its 15-year county fit window needs county files from 1990), so it is not in this table.",
           "start_years_triggering_the_cut": trig, "rate_change_1994": br["rate_change_by_start_year"]["1994"],
           "threshold_points": br["threshold_points"], "by_period": out}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "builder_long.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc, indent=1))


def cmd_noise() -> None:
    """Paul (2026-10-18): is the pooled-bias change within its noise? Signed change candidate minus production of the
    pooled median signed log error (rows paired by county and start year), SE from a state-block bootstrap (2,000
    resamples, seed 141; the skill SEs' clustering), and the same for each phase and county type (median signed error
    cells only; coverage, retrocast and downturn-guard noise are not measured here). Pooled figures only. This SE is of
    the SIGNED change; the gate's T1 SE (e121 bias_reduction) is of |production| - |candidate|, which is not smooth when
    production's median is near 0 and comes out larger (0.0062); both put the change well outside 1 SE."""
    import random
    le = E.le
    load = lambda f: json.loads((OUT / f).read_text())
    P = {(r["o"], r["g"]): r for r in load("bt_prod.json")["rows"] if r["o"] in ORIGINS}
    C = {(r["o"], r["g"]): r for r in load(f"bt_{NAME}.json")["rows"] if r["o"] in ORIGINS}
    pairs = [(le(P[k]["a"], P[k]["m"]), le(C[k]["a"], C[k]["m"]), P[k]["s"], P[k]["o"], P[k]["t"]) for k in P if k in C]
    by_s: dict[str, list] = {}
    for p in pairs:
        by_s.setdefault(p[2], []).append(p)
    states = sorted(by_s)

    def change(ps, keep=lambda p: True):
        q = [p for p in ps if keep(p)]
        return st.median(p[1] for p in q) - st.median(p[0] for p in q)
    cells = {"pooled": lambda p: True, "bust_2005_2009": lambda p: p[3] in BUST, "expansion_2010_2019": lambda p: p[3] in EXPANSION,
             **{f"type_{t}": (lambda t: lambda p: p[4] == t)(t) for t in E.TYPES}}
    rng = random.Random(SEED)
    boots = {k: [] for k in cells}
    for _ in range(2000):
        ps = [p for s in (rng.choice(states) for _ in states) for p in by_s[s]]
        for k, f in cells.items():
            boots[k].append(change(ps, f))
    out = {}
    for k, f in cells.items():
        ch, se = change(pairs, f), st.pstdev(boots[k])
        out[k] = {"production": round(st.median(p[0] for p in pairs if f(p)), 4), "candidate": round(st.median(p[1] for p in pairs if f(p)), 4),
                  "change_candidate_minus_production": round(ch, 4), "se_state_block_bootstrap": round(se, 4), "ratio": round(ch / se, 2) if se else None}
    tolf = ROOT / "validation/noise_tolerances.json"  # the standing placebo-pair noise (second number, shown alongside)
    if not tolf.exists():
        raise SystemExit("validation/noise_tolerances.json missing: run pipeline.noise_placebo first")
    if True:
        tc = json.loads(tolf.read_text())["tolerances"]["county"]
        for k in out:
            se = tc.get(f"bias_{k}")
            out[k]["placebo_pair_se"] = se
            out[k]["ratio_to_placebo_se"] = round(out[k]["change_candidate_minus_production"] / se, 2) if se else None
    doc = {"description": cmd_noise.__doc__, "n_pairs": len(pairs), "states": len(states), "cells": out,
           "noise_tolerances_sha256": sha256_of(tolf),
           "second_basis": "placebo_pair_se = one state-clustered SE of the change in a no-signal placebo pair (validation/noise_tolerances.json, pipeline/noise_placebo.py); the first basis (se_state_block_bootstrap) is E-141's own pair, as Paul asked",
           "decision_rule": "Paul 2026-10-18: if |pooled change| <= 1 SE adopt E-141 as a logged deviation; else keep it rejected and draft a retest with noise-based tolerances",
           "within_one_se": abs(out["pooled"]["ratio"]) <= 1.0}
    (VAL / "noise_check.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc["cells"], indent=1), "within one SE:", doc["within_one_se"])


def cmd_nh(raw: str | None) -> None:
    """Paul (2026-10-18): is New Hampshire's headline baseline shift real signal or small-state noise? NH's signal path,
    its drift and the shift by forecast year, the leave-NH-out fit, and NH's own history of the signal against its
    outcomes. New Hampshire (33) only; other states enter as pooled percentiles over unmasked states only."""
    from pipeline import e137_longbt as L
    rows = state_rows()
    path = {o: x_of(o, "33") for o in range(FIRST, 2026)}
    unmasked = sorted(x for s in sorted({r["s"] for r in rows}) if s not in L.MASKED and (x := x_of(2025, s)) is not None)
    x = path[2025]
    out: dict = {"signal_path_2010_2025": {o: path[o] for o in range(2010, 2026)},
                 "x_2025_rank_among_unmasked_states": [unmasked.index(x) + 1, len(unmasked)],
                 "unmasked_2025_p10_median_p90": [round(unmasked[len(unmasked) // 10], 4), round(st.median(unmasked), 4), round(unmasked[9 * len(unmasked) // 10], 4)]}
    if raw:
        rp = Path(raw)
        ytd = {y: L.parse_state_file(rp / f"st{y % 100:02d}04y.txt", y).get("33") for y in (2023, 2024, 2025, 2026)}
        out["nh_jan_apr_units_as_posted"] = ytd
        out["nh_jan_apr_2026_vs_2024"] = round(math.log((ytd[2026] + 1) / (ytd[2024] + 1)), 4)
    fits = {"all_states_1990_2020": fit(rows, 2020, None), "leave_nh_out_1990_2020": fit(rows, 2020, "33")}
    for k, f in fits.items():
        g = f["beta"] * (x - f["xbar"])
        f["g"] = round(g, 5)
        f["factor_by_year_2027_2031"] = [round(math.exp(g * s), 4) for s in range(2, 7)]  # 2026 is s = 1 (bridge year)
        f["five_year_factor_flat_path"] = round(sum(math.exp(g * s) for s in range(2, 7)) / 5, 4)
    out["fits"] = fits
    heads = {n: json.loads((OUT / f"headline_{n}/run_33.json").read_text())["baseline"] for n in ("before", NAME)}
    yb = [y["p50"] for y in heads["before"]["by_year"]] if "by_year" in heads["before"] else None
    yc = [y["p50"] for y in heads[NAME]["by_year"]] if "by_year" in heads[NAME] else None
    tb, tc = heads["before"]["five_year_total"]["p50"], heads[NAME]["five_year_total"]["p50"]
    out["headline_p50"] = {"before": round(tb), "candidate": round(tc), "change": round(tc / tb - 1, 4)}
    if yb and yc:
        d = [c - b for b, c in zip(yb, yc)]
        out["shift_share_years_1_2"] = round(sum(d[:2]) / sum(d), 4) if sum(d) else None
        out["shift_by_year_p50"] = [round(v) for v in d]
    nh = [(target(r), xx) for r in rows if r["s"] == "33" and r["o"] <= 2019 and r["A"] is not None and (xx := x_of(r["o"], "33")) is not None]
    ys, xs = [a for a, _ in nh], [b for _, b in nh]
    mx, my = st.mean(xs), st.mean(ys)
    corr = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    allx = [xx for r in rows if r["s"] not in L.MASKED and r["o"] <= 2019 and (xx := x_of(r["o"], r["s"])) is not None]
    out["nh_own_history"] = {"start_years": "1990-2019 (both figures)", "rows": len(nh), "corr_x_with_five_year_outcome_vs_last3": round(corr, 3),
                             "sd_x_nh": round(st.pstdev(xs), 4), "sd_x_unmasked_states_pooled_across_states": round(st.pstdev(allx), 4)}
    out["notes"] = ["2024 is null: the April 2025 year-to-date file was posted 25 June 2025, after the 1 June information date (E-137 rule)",
                    "leave-NH-out is a weak test: NH is about 2% of the fit rows and beta sits on a 0.005 grid",
                    "a constant level shift would put 60% of a five-year shift in 2029-2031 (3 of 5 years); the compounding drift puts 76% there",
                    "headlines apply the drift at s = 2..6 (2026 is a bridge year); the back-test validated s = 1..5, so the headline factor (1.18) exceeds the back-tested five-year factor F(g) (about 1.13)"]
    (VAL / "nh_check.json").write_text(json.dumps({"description": cmd_nh.__doc__, **out}, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"fit": cmd_fit, "score-prod": cmd_score_prod, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines,
            "gates": cmd_gates, "humming": cmd_humming, "builder": cmd_builder, "noise": cmd_noise}
    ap.add_argument("cmd", choices=[*cmds, "nh"])
    ap.add_argument("--raw", help="nh: folder with E-137's raw BPS April files (data/raw_asof/e137 of the E-137 fetch)")
    a = ap.parse_args()
    if a.cmd == "nh":
        cmd_nh(a.raw)
        return 0
    cmds[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
