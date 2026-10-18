"""E-133 (D-167): cycle signals centred on their fit rows (pipeline/cycle_centring.py), re-tested each ALONE.

DESIGNED AFTER THE CYCLE-DRIFT DIAGNOSIS (validation/experiments/cycle_drift_diagnosis.json), which followed the failed
E-121 (D-155), E-123 (D-160), E-130 (D-163) and E-131 (D-164). Paul approved the draft (2026-10-18).

Signals (unchanged from their original tests):
  ptc  price-to-cost (E-121): validation/experiments/e121/signal.json, county x by start year (FHFA all-transactions
       index over BPS 1-unit valuation at year o - 1 against its 15-year mean; metro pooled toward state). One beta,
       E-130's widened grid -1.50..+1.50 step 0.01. Production setting (retrocasts, PA/NH headlines): fit on all
       states and start years 2005-2019.
  rvr  rental vacancy (E-123): validation/experiments/e123/signal.json, state x by start year (Census HVS as published;
       percentage points above the state's own 15-year mean). E-123's grid -0.15..+0.10 step 0.0025; regional beta
       pooled toward the all-row beta with n0 = 2000 (as E-123). Every county of a state takes the state's drift.
       Production settings as E-123: retrocasts use the leave-state-out fit on all start years for the case state;
       headlines the all-state fit with the state's regional beta.
Rule (both): g = beta (x - xbar), xbar the mean of x over the rows beta is fitted on (pipeline/cycle_centring.py).
Folds (both, as E-121/E-123): scored state S at start year o fitted on the other states at start years with
       non-overlapping outcome windows; the same fold's xbar centres S's signal. Drift enters through the shared path
       (cli/baseline-backtest.ts --cycle-drift, cli/run.ts --baseline-cycle-drift; inert when absent) on the
       production baseline at 9e11777 (E-117 anchor).
Gates:  E-121's unchanged (pipeline.e121_price_cost.evaluate), each signal alone against production.
Output: validation/experiments/e133/{ptc,rvr}/{fits,result,humming_compare}.json; runs under outputs/e133/ (git-ignored).
Usage:  uv run python -m pipeline.e133_centred rows
        uv run python -m pipeline.e133_centred {fit,score,retro,headlines,gates,humming} {ptc,rvr}
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline import cycle_centring as C
from pipeline import e121_price_cost as E
from pipeline.e122_migration import REGION

ROOT = E.ROOT
OUT = ROOT / "outputs/e133"
VAL = ROOT / "validation/experiments/e133"
ORIGINS = E.ORIGINS
HEAD_STATES = ["42", "33"]  # PA and NH only (no-inspection rule)
GRIDS = {"ptc": [round(-1.5 + 0.01 * i, 2) for i in range(301)], "rvr": [round(-0.15 + 0.0025 * i, 4) for i in range(101)]}
N0 = {"ptc": None, "rvr": 2000}
PTC = json.loads((ROOT / "validation/experiments/e121/signal.json").read_text())["by_origin"]
RVR = json.loads((ROOT / "validation/experiments/e123/signal.json").read_text())


def x_row(sig: str, o: int, geoid: str) -> float | None:
    if sig == "ptc":
        return PTC[str(o)]["county"].get(geoid)
    v = RVR["start_years"][str(o)]["states"].get(geoid[:2])
    return None if v is None else v.get("x")


def counties(o: int) -> list[str]:
    """Every county that can carry a drift at start year o (the E-121 signal's county universe and the scored rows)."""
    return sorted(set(PTC[str(o)]["county"]) | ROWS_G.get(o, set()))


ROWS_G: dict[int, set[str]] = {}


def prod_rows() -> list[dict]:
    rows = [r for r in json.loads((OUT / "bt_prod.json").read_text())["rows"] if r["o"] in ORIGINS]
    for r in rows:
        ROWS_G.setdefault(r["o"], set()).add(r["g"])
    return rows


def beta_for(f: dict, sig: str, state: str) -> float:
    if sig == "rvr":
        g = f["groups"].get(REGION[state])
        return g["pooled"] if g else f["beta"]
    return f["beta"]


def cmd_rows() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    E.backtest(ORIGINS, OUT / "bt_prod.json", extra=["--humming-rows", "outputs/e133/hr_prod.json"])


def cmd_fit(sig: str) -> None:
    rows = prod_rows()
    df = C.frame(rows, lambda r: x_row(sig, r["o"], r["g"]), (lambda r: REGION[r["s"]]) if sig == "rvr" else None)
    states = sorted(df["s"].unique().to_list())
    folds, drift = {}, {}
    for o in ORIGINS:
        fs = E.fit_sets(o)
        base = df.filter(pl.col("o").is_in(fs))
        per = {}
        for s in states:
            f = C.fit(base.filter(pl.col("s") != s), GRIDS[sig], N0[sig])
            per[s] = {"xbar": f["xbar"], "beta": beta_for(f, sig, s), "beta_all_rows": f["beta"], "n": f["n"]}
        folds[str(o)] = {"fit_origins": fs, "by_held_out_state": per}
        d = {}
        for g in counties(o):
            s = g[:2]
            if s in per:
                x = x_row(sig, o, g)
                if x is not None:
                    d[g] = round(C.drift(per[s]["beta"], x, per[s]["xbar"]), 6)
        drift[str(o)] = d
    allfit = C.fit(df, GRIDS[sig], N0[sig])
    loso = {s: C.fit(df.filter(pl.col("s") != s), GRIDS[sig], N0[sig]) for s in states} if sig == "rvr" else None
    out = VAL / sig
    out.mkdir(parents=True, exist_ok=True)
    doc = {"description": f"E-133 ({sig}) fitted settings: per scored start year and held-out state, xbar (the signal's mean over the fit rows) and beta fitted on the centred signal; 'all' = every state and start year 2005-2019",
           "grid": [GRIDS[sig][0], GRIDS[sig][-1], round(GRIDS[sig][1] - GRIDS[sig][0], 4)], "pooling_n0": N0[sig],
           "all": allfit, **({"all_leave_state_out": loso} if loso else {}), "folds": folds}
    (out / "fits.json").write_text(json.dumps(doc, indent=1) + "\n")
    (OUT / f"drift_{sig}.json").write_text(json.dumps({"by_origin": drift}))
    print(json.dumps({"all": {k: allfit[k] for k in ("xbar", "beta", "n")}, **({"groups": allfit["groups"]} if sig == "rvr" else {})}))
    for o, v in folds.items():
        bs = [p["beta"] for p in v["by_held_out_state"].values()]
        xs = [p["xbar"] for p in v["by_held_out_state"].values()]
        print(o, "beta", min(bs), max(bs), "xbar", round(min(xs), 4), round(max(xs), 4))


def cmd_score(sig: str) -> None:
    d = OUT / f"drift_{sig}.json"
    rel = str(d.relative_to(ROOT))
    jobs = [lambda: E.backtest(ORIGINS, OUT / f"bt_{sig}.json", d, ["--humming-rows", f"outputs/e133/hr_{sig}.json"]),
            lambda: subprocess.run(["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E.E058)), "--early-permits", E.EP, "--exclude-sealed",
                                    "--calibrate-from", E.CAL, "--loo", "--rows", "no", "--out", f"outputs/e133/bench_{sig}.json",
                                    "--humming-rows", f"outputs/e133/bench_hr_{sig}.json", "--cycle-drift", rel], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


def production_drift(sig: str, state: str, where: str, origin: int | None = None) -> dict[str, float]:
    """Drift for the counties of one state in a production-style run (retrocast case or headline)."""
    fits = json.loads((VAL / sig / "fits.json").read_text())
    if sig == "ptc":
        f = fits["all"]
        xs = PTC[str(origin)]["county"]
        return {g: round(C.drift(f["beta"], x, f["xbar"]), 6) for g, x in xs.items() if g[:2] == state}
    if where == "headline":
        f = fits["all"]
        x = RVR["as_of_2026_10_17"]["states"][state]["x"]
    else:
        f = fits["all_leave_state_out"][state]
        x = RVR["retrocasts"][where]["states"][state]["x"]
    g = round(C.drift(beta_for(f, sig, state), x, f["xbar"]), 6)
    return {c: g for c in counties_any(state)}


def counties_any(state: str) -> list[str]:
    return sorted({g for o in PTC for g in PTC[o]["county"] if g[:2] == state})


def retro_one(case_id: str, label: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if label != "C0":
        f = OUT / f"drift_case_{label}_{case_id}.json"
        f.write_text(json.dumps({"all": production_drift(label, case["state"], case_id, E.case_origin(case_id)[1])}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "candidate": label, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro(sig: str) -> None:
    labels = ([] if (OUT / "retro_C0.json").exists() else ["C0"]) + [sig]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in labels for c in E.CASES]))
    for n in labels:
        (OUT / f"retro_{n}.json").write_text(json.dumps([r for r in res if r["candidate"] == n], indent=1))


def cmd_headlines(sig: str) -> None:
    def one(j):
        name, s = j
        if name == "before" and (OUT / f"headline_before/run_{s}.json").exists():
            return
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e133/headline_{name}"]
        if name != "before":
            f = OUT / f"drift_production_{sig}_{s}.json"
            f.write_text(json.dumps({"all": production_drift(sig, s, "headline", 2025)}))
            cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr[-2000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", sig] for s in HEAD_STATES]))


def cmd_gates(sig: str) -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    retro = load("retro_C0.json") + [{**r, "candidate": E.NAME} for r in load(f"retro_{sig}.json")]
    res = E.evaluate(load("bt_prod.json"), load(f"bt_{sig}.json"), load("hr_prod.json"), load(f"hr_{sig}.json"), retro)
    res["retrocasts"][sig] = res["retrocasts"].pop(E.NAME)
    res["retrocasts"]["mean_is_over_actual"][sig] = res["retrocasts"]["mean_is_over_actual"].pop(E.NAME)
    heads = {}
    for n in ["before", sig]:
        for s in HEAD_STATES:
            b = load(f"headline_{n}/run_{s}.json")["baseline"]["five_year_total"]
            heads[f"{n}_{s}"] = {k: round(b[k]) for k in ("p10", "p50", "p90")}
    fits = json.loads((VAL / sig / "fits.json").read_text())
    doc = {"id": "E-133", "signal": sig, "decision_record": "D-167",
           "designed_after": "cycle-drift diagnosis, following failed E-121, E-123, E-130, E-131",
           "production_setting": {k: fits["all"][k] for k in ("xbar", "beta", "n", "groups")}, **res, "headlines_pa_nh_five_year": heads}
    doc["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (VAL / sig / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change"]}, indent=1))
    print(json.dumps(doc["retrocasts"]["mean_is_over_actual"]), json.dumps(heads))
    print(doc["decision"])


def cmd_humming(sig: str) -> None:
    sh = OUT / f"shadow_{sig}"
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
    shutil.copy(OUT / f"bench_{sig}.json", sh / "validation/baseline_benchmarks.json")
    shutil.copy(OUT / f"bench_hr_{sig}.json", sh / "validation/baseline_humming_rows.json")
    after = OUT / f"humming_after_{sig}"
    subprocess.run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], cwd=sh, check=True, stdout=subprocess.DEVNULL)

    def lines(h):
        c = h.get("criteria", h)
        c = c if isinstance(c, list) else list(c.values())
        return {str(x.get("id", x.get("number"))): {"status": x.get("status"), "summary": x.get("summary", x.get("line"))} for x in c}
    doc = {"description": f"E-133 ({sig}) humming: before = committed validation/humming.json; after = the same report in a shadow tree whose E-058 benchmark table and humming rows come from the candidate; cycle-bias rows (E-108b) not re-run. Reported only.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / sig / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:180])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["rows", "fit", "score", "retro", "headlines", "gates", "humming"])
    ap.add_argument("sig", nargs="?", choices=["ptc", "rvr"])
    a = ap.parse_args()
    if a.cmd == "rows":
        cmd_rows()
        return 0
    if not a.sig:
        raise SystemExit("give ptc or rvr")
    {"fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates, "humming": cmd_humming}[a.cmd](a.sig)
    return 0


if __name__ == "__main__":
    sys.exit(main())
