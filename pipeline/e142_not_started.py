"""E-142 (D-182): Census New Residential Sales "for sale, not yet started" as a supply-pipeline drift (Paul, 2026-10-18,
substitute for finished-lot supply after E-140 found no permissive lot series).

What:   fetch    Census NRS "Houses Sold and For Sale by Stage of Construction" (stage_cust.xlsx; public domain) through
                 pipeline.http into outputs/e142/raw/ (git-ignored); URL, bytes, SHA-256 in validation/experiments/e142/provenance.json.
        signal   x(o) = ln(months' supply of not-started homes for sale) = ln(NS(y) / (S(y) / 12)), y = o - 1, where NS(y) =
                 new houses for sale at the end of year y that are not yet started and S(y) = new houses sold in year y
                 (thousands; Annual sheet). Geography: the stage-of-construction table is published for the United States
                 only (the regional NRS tables give houses for sale in total, not by stage), so x is national: the same for
                 every state. Coverage: not-started for-sale counts begin in 1973, so every start year 1990-2025 is informed.
                 Real time: year y's December figures are first published late in January y + 1 and revised in later
                 releases; no archived vintage of the stage table is used, so start year o (information date 1 June o + 1)
                 uses year o - 1, one extra year (the documented conservative lag of E-121/E-129; cycle_rules).
        noise    the registered "no worse" tolerances (Paul, 2026-10-18): for each no-worse metric, one state-clustered SE of
                 the paired change, candidate minus production, measured BEFORE this experiment's run on the nearest
                 completed pair on the same path: E-141 (monthly-permits state drift) against production, its scored files
                 (permit-d-e141/outputs/e141, SHA-256 checked against validation/experiments/e141/result.json).
                 Written to validation/experiments/e142/tolerances.json and committed with the registration.
        fit / score-prod / score / retro / headlines / gates / humming   E-141's path, unchanged except the signal,
                 the seed (142), the tolerances and the retrocast public-date rule (year o_c - 1 figures must be public by
                 1 June o_c, the start-year lag; E-141's April files needed 1 June o_c + 1).
Mechanism (one, everywhere, D-136; the shared drift path of E-121/E-133/E-141): production (E-117 anchor) plus an annual
        log drift g = beta (x - xbar) on every county of every state (cli/baseline-backtest.ts --cycle-drift; cli/run.ts
        --baseline-cycle-drift). Centring: E-133's rule, xbar = the mean of x over the fit rows (start years 1990 .. o-5,
        both phases). The fit's intercept a is estimated and discarded (E-141). Fit: rolling origin plus leave-state-out on
        E-137's long state rows (validation/experiments/e137/state_series.json), beta grid -0.50..+1.00 step 0.005.
No-inspection rule: pooled figures only; drift files keyed by county live under outputs/e142/.
Usage:  uv run python -m pipeline.e142_not_started fetch | signal | noise | score-prod | fit | score | retro | headlines | gates | humming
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
VAL = ROOT / "validation/experiments/e142"
OUT = ROOT / "outputs/e142"
RAW = OUT / "raw"
REF = Path(os.environ.get("E141_OUTPUTS", str(Path.home() / "Projects/permit-d-e141/outputs/e141")))  # the E-141 scored pair (noise reference; regenerate with E-141 score-prod/score/retro at 718c760)
NRS_URL = "https://www.census.gov/construction/nrs/xls/stage_cust.xlsx"
ORIGINS = list(range(2005, 2020))
BUST, EXPANSION = list(range(2005, 2010)), list(range(2010, 2020))
FIRST, H = 1990, 5
GRID = [round(-0.5 + 0.005 * i, 4) for i in range(301)]
SEED = 142
NAME = "E142"
HEAD_STATES = ["42", "33"]


def state_rows() -> list[dict]:
    return json.loads((E137 / "state_series.json").read_text())["rows"]


SIG = None


def x_of(o: int, s: str) -> float | None:
    """National signal: the same x for every state (the stage table is published for the United States only)."""
    global SIG
    if SIG is None:
        SIG = json.loads((VAL / "signal.json").read_text())["by_start_year"]
    e = SIG.get(str(o))
    return None if e is None else e["x"]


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
    (OUT / "drift_E142.json").write_text(json.dumps({"by_origin": drift}))
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({
        "description": "E-142 fits: per scored start year, over held-out states (each fitted on other states' rows of start years 1990..o-5): beta "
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
    backtest(ORIGINS, "outputs/e142/bt_prod.json", "outputs/e142/hr_prod.json", None, True)


def cmd_score() -> None:
    d = OUT / "drift_E142.json"
    jobs = [lambda: backtest(ORIGINS, f"outputs/e142/bt_{NAME}.json", f"outputs/e142/hr_{NAME}.json", d, True),
            lambda: backtest(E.E058, f"outputs/e142/bench_{NAME}.json", f"outputs/e142/bench_hr_{NAME}.json", d, False)]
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
    public = dt.date.fromisoformat(case["as_of_date"]) >= dt.date(o, 6, 1)  # year o - 1's figures first published by 1 June o; current vintage, later revisions not removed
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
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e142/headline_{name}"]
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
    tol = json.loads((VAL / "tolerances.json").read_text())["tolerances"]
    gates = {
        "T1_pooled_bias": t1,
        "T2_bias_bust_and_expansion_each_reduced_by_1se": bust["reduction"] > bust["bootstrap_se"] and expn["reduction"] > expn["bootstrap_se"],
        "T3_county_skill_vs_last3_up_by_1se": cp["gain"] > cp["se"],
        "T4_state_skill_vs_last1_up_by_1se": sp["gain"] > sp["se"],
        "N1_coverage_80_county_and_state": all(abs(cov[f"{l}_80"]["candidate"] - 0.8) <= abs(cov[f"{l}_80"]["production"] - 0.8) + tol[f"coverage_80_{l}"] for l in ["county", "state"]),
        "N2_coverage_50_county_and_state": all(abs(cov[f"{l}_50"]["candidate"] - 0.5) <= abs(cov[f"{l}_50"]["production"] - 0.5) + tol[f"coverage_50_{l}"] for l in ["county", "state"]),
        "N3_bias_by_county_type": all(abs(bt_c[t]) <= abs(bt_p[t]) + tol[f"bias_{t}"] for t in E.TYPES),
        "N4_retrocasts_within_1se": is1 <= is0 + tol["retro_is_over_actual"] and not left,
        "N5_downturn_guard": dm <= tol["downturn_mae"],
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
    doc = {"id": "E-142", "decision_record": "D-182", "follows": "E-140 (D-180), E-141 (D-181)", "production_setting": fits["production"],
           "bias_pooled": pooled, "bias_bust": bust, "bias_expansion": expn, "county": cp, "state": sp, "coverage": cov,
           "bias_by_type": {"production": bt_p, "candidate": bt_c}, "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
           "bias_by_start_year": {"production": bias_o(P), "candidate": bias_o(C)},
           "retrocasts": {"mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4)}, "left_80_range": left,
                          "cases": [{k: r[k] for k in ("case", "candidate", "is_over_actual", "inside_80", "drift_meta")} for r in retro]},
           "headlines_pa_nh_five_year": heads, "tolerances": tol, "gates": gates, "passes_all": all(gates.values()),
           "inputs": {**{f: sha256_of(OUT / f) for f in ["bt_prod.json", "hr_prod.json", f"bt_{NAME}.json", f"hr_{NAME}.json", "drift_E142.json", "retro.json",
                                                          *[f"drift_case_{c}.json" for c in E.CASES], *[f"drift_headline_{s}.json" for s in HEAD_STATES]]},
                      **{str(f.relative_to(ROOT)): sha256_of(f) for f in [VAL / "fits.json", VAL / "signal.json", VAL / "tolerances.json", E137 / "state_series.json"]}}}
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
    doc = {"description": "E-142 humming: before = committed validation/humming.json; after = the same report in a shadow tree whose E-058 benchmark table "
                          "and humming rows come from the candidate (the E-058 command, no builder column, so criterion 2-3 use the E-058 comparators). Reported only. "
                          "Criterion 4's 'over the cycle' figures come from the production cycle-bias file (E-108b), not re-run: they are production's.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:180])


def cmd_fetch() -> None:
    from pipeline.http import download
    RAW.mkdir(parents=True, exist_ok=True)
    r = download(NRS_URL, RAW / "stage_cust.xlsx")
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "provenance.json").write_text(json.dumps({
        "description": "E-142 raw file (outputs/e142/raw/, git-ignored; re-fetch with `uv run python -m pipeline.e142_not_started fetch`)",
        "files": [{**r, "file": "stage_cust.xlsx", "name": "Census New Residential Sales: houses sold and for sale by stage of construction (United States)",
                   "publisher": "U.S. Census Bureau and HUD (Survey of Construction)", "accessed": dt.date.today().isoformat(),
                   "license": "Public domain (U.S. Government work, 17 U.S.C. 105)",
                   "terms_note": "Checked 2026-10-18: Census open-data policy, keyless; https://www.census.gov/about/policies/open-gov/open-data.html"}],
        "vintage": "current file only (no archived vintage of the stage table used); start year o uses year o - 1 (one extra year)"}, indent=1) + "\n")
    print(r)


def cmd_signal() -> None:
    import openpyxl
    prov = json.loads((VAL / "provenance.json").read_text())["files"][0]
    if sha256_of(RAW / "stage_cust.xlsx") != prov["sha256"]:
        raise SystemExit("stage_cust.xlsx: SHA-256 differs from provenance")
    wb = openpyxl.load_workbook(RAW / "stage_cust.xlsx", read_only=True)
    rows = list(wb["Annual"].iter_rows(values_only=True))
    head = rows[5]
    if not (rows[4][1] == "Sold during period" and rows[4][5] == "For sale at end of period" and head[1] == "Total" and head[6] == "Not Started"):
        raise SystemExit(f"stage_cust.xlsx Annual: unexpected layout {rows[4]} {head}")
    yr = {int(r[0]): (float(r[1]), float(r[6])) for r in rows[6:] if isinstance(r[0], int) and isinstance(r[1], (int, float)) and isinstance(r[6], (int, float))}
    sig = {"description": "E-142 signal: x(o) = ln(12 x not-started houses for sale at the end of year o - 1 / houses sold in year o - 1), Census NRS, United States",
           "first_year_with_not_started": min(yr), "by_start_year": {}}
    for o in range(FIRST, 2026):
        y = o - 1
        if y in yr:
            sold, ns = yr[y]
            sig["by_start_year"][str(o)] = {"year": y, "not_started_for_sale_k": ns, "sold_k": sold, "months_supply": round(12 * ns / sold, 4), "x": round(math.log(12 * ns / sold), 6)}
    (VAL / "signal.json").write_text(json.dumps(sig, indent=1) + "\n")
    print("informed start years", min(map(int, sig["by_start_year"])), "-", max(map(int, sig["by_start_year"])))


def _cov_change_se(hp: dict, hc: dict, level: str, L: float, origins: list[int]) -> float:
    """State-clustered SE of the paired change in coverage (candidate minus production), from the humming cells'
    per-state counts (the same county-years on both sides)."""
    i = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9].index(L)
    S, n = {}, {}
    for o in origins:
        cp, cc = hp["cells"].get(f"{level}|total|origin={o}"), hc["cells"].get(f"{level}|total|origin={o}")
        if not cp:
            continue
        if not cc or set(cc["clusters"]) != set(cp["clusters"]):
            raise SystemExit(f"{level} origin {o}: candidate cell missing or with other states than production's")
        for s, v in cp["clusters"].items():
            w = cc["clusters"][s]
            if w[0] != v[0]:
                raise SystemExit(f"{level} origin {o}: production and candidate cells differ in size")
            S[s] = S.get(s, 0) + w[1 + i] - v[1 + i]
            n[s] = n.get(s, 0) + v[0]
    N, G = sum(n.values()), len(n)
    if G < 2:
        raise SystemExit(f"{level}: fewer than two states, no clustered SE")
    D = sum(S.values()) / N
    return math.sqrt(G / (G - 1) * sum((S[s] - n[s] * D) ** 2 for s in n)) / N


def _median_change_se(P: list[dict], C: list[dict], keep, reps: int = 2000) -> float:
    import random
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in C}
    by: dict[str, list] = {}
    for r in P:
        if keep(r) and key(r) in nb:
            by.setdefault(r["s"], []).append((E.le(r["a"], r["m"]), E.le(nb[key(r)]["a"], nb[key(r)]["m"])))
    states = sorted(by)
    rng = random.Random(SEED)
    out = []
    for _ in range(reps):
        ps = [p for s in (rng.choice(states) for _ in states) for p in by[s]]
        out.append(st.median(c for _, c in ps) - st.median(p for p, _ in ps))
    return st.pstdev(out)


def cmd_noise() -> None:
    """Registered tolerances: one state-clustered SE of each no-worse metric's paired change, on the E-141 pair."""
    ref = json.loads((ROOT / "validation/experiments/e141/result.json").read_text())["inputs"]
    files = ["bt_prod.json", "hr_prod.json", "bt_E141.json", "hr_E141.json", "retro.json"]
    for f in files:
        if sha256_of(REF / f) != ref[f]:
            raise SystemExit(f"{REF / f}: not the file E-141 scored")
    load = lambda f: json.loads((REF / f).read_text())
    P = [r for r in load("bt_prod.json")["rows"] if r["o"] in ORIGINS]
    C = [r for r in load("bt_E141.json")["rows"] if r["o"] in ORIGINS]
    hp, hc = load("hr_prod.json"), load("hr_E141.json")
    tol = {f"coverage_{int(L * 100)}_{lvl}": round(_cov_change_se(hp, hc, lvl, L, ORIGINS), 4) for lvl in ["county", "state"] for L in [0.8, 0.5]}
    for t in E.TYPES:
        tol[f"bias_{t}"] = round(_median_change_se(P, C, lambda r, t=t: r["t"] == t), 4)
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in P if r["o"] in BUST}
    both = [r for r in C if r["o"] in BUST and key(r) in pd_]
    tol["downturn_mae"] = round(E.clustered([abs(E.le(r["a"], r["m"])) - abs(E.le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])[1], 4)
    retro = load("retro.json")
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == "E141"}
    from pipeline.retrocast import load_case
    tol["retro_is_over_actual"] = round(E.clustered([c1[k]["is_over_actual"] - c0[k]["is_over_actual"] for k in E.CASES], [load_case(k)["state"] for k in E.CASES])[1], 4)
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "tolerances.json").write_text(json.dumps({
        "rule": "Paul, 2026-10-18: every 'no worse' tolerance = one state-clustered SE of the metric's paired change (candidate minus production), measured before the run",
        "reference_pair": "E-141 candidate vs production (same drift path, start years 2005-2019, same draws and LOO widths), files SHA-256-checked against validation/experiments/e141/result.json",
        "methods": {"coverage": "per-state counts from the humming cells (county-years, or state-years at state level), clustered SE of the mean paired change",
                    "bias_by_type": "state-block bootstrap SD (2,000 resamples, seed 142) of the change in the median signed log error",
                    "downturn_mae": "SE clustered by state of the paired county absolute-log-error change, start years 2005-2009",
                    "retro_is_over_actual": "SE clustered by the cases' states of the paired change in interval score / actual over the six tuning cases"},
        "replaces": "E-133 N1-N3 +0.02, N4 1.05x C0, N5 0.05", "tolerances": tol}, indent=1) + "\n")
    print(json.dumps(tol))

def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"fetch": cmd_fetch, "signal": cmd_signal, "noise": cmd_noise, "fit": cmd_fit, "score-prod": cmd_score_prod, "score": cmd_score,
            "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates, "humming": cmd_humming}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
