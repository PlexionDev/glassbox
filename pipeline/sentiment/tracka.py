"""Track A of the sentiment family (D-193): does one signal, alone, improve the first two forecast years? E-146..E-150.

What:   One mechanism for every signal (D-136): production's county paths (E-117 anchor) times a flat state level factor
        exp(c) in forecast years 1 and 2 only (the shared drift path, cli/baseline-backtest.ts --cycle-drift with
        "shape": {"kind": "level", "max_years": 2}; model/src/baseline.ts driftShape), c = gamma (x - xbar) / sd, x the
        signal of pipeline/sentiment/signals.py for the state and last permit year o; c = 0 where x is missing.
        Fit (rolling origin plus leave-state-out): for scored origin o and state s, (a, gamma) minimise
            sum |y - a - gamma u|,  y = log((A + 1) / (M + 1)), u = (x - xbar) / sd,
        over OTHER states' production rows (state, o', h) with o' covered by the signal, h in {1, 2} and o' + h <= o
        (outcome public before the forecast), x present; A = the state's permits in year o' + h (counties with that
        year's outcome), M = the median of production's summed county draws for that year (--short-rows state rows);
        xbar and sd = mean and SD of x over the fit rows (sd = 0 or fewer than two rows: gamma = 0). gamma on a grid
        -1.00 .. +1.00 step 0.005; a = median(y - gamma u) for each gamma and then DISCARDED (E-141's rule: the signal
        moves states relative to each other and over time; production keeps its own level); ties to the smaller |gamma|,
        then the negative one; a later grid point replaces the best only if better by a relative 1e-9.
        Scored origins: covered origins o <= 2024 with at least one fit row (the first covered origin has none).
        Retrocasts: the six tuning cases, case state left out, rows o' + h <= o_c, x(o_c) if public by the case's as-of
        date (signals of year o_c are public by 1 February o_c + 1); headlines (adoption only): all states, x(2025).
Gate (D-191, fixed in each registration): see validation/experiments.json E-146..E-150 and evaluate() below.
No-inspection (D-157): only pooled figures are printed or committed; per-state values stay under outputs/sentiment/.
Usage:  uv run python -m pipeline.sentiment.tracka score-prod                 (once, shared by all five)
        uv run python -m pipeline.sentiment.tracka {fit|score|retro|gates} E-146   (each signal alone)
"""

from __future__ import annotations

import argparse
import json
import random
import statistics as st
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.e121_price_cost import CAL, EP  # the E-058 back-test inputs (early permits, calibration rows); sealed rows dropped by the back-test
from pipeline.http import sha256_of
from pipeline.sentiment import signals as G

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "sentiment"
VAL = ROOT / "validation" / "sentiment"
TOLF = ROOT / "validation" / "noise_tolerances.json"
K = 2
LAST_ORIGIN = 2024  # year-1 outcome 2025 is the last annual BPS year
PROD_ORIGINS = list(range(2014, LAST_ORIGIN + 1))
SHAPE = {"kind": "level", "max_years": K}
GRID = [round(-1.0 + 0.005 * i, 4) for i in range(401)]
REPS, SEED = 2000, 193
TYPES = ["rural", "suburban", "urban"]
NOMINAL = {"80": (0.1, 0.9, "p10", "p90"), "50": (0.25, 0.75, "p25", "p75")}


def le(a: float, m: float) -> float:
    import math
    return math.log((a + 1) / (m + 1))


# --------------------------------------------------------------------------- back-test runs


def backtest(origins: list[int], tag: str, drift: Path | None) -> Path:
    short = OUT / f"short_{tag}.json"
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP, "--calibrate-from", CAL,
           "--loo", "--rows", "no", "--out", str((OUT / f"bt_{tag}.json").relative_to(ROOT)), "--short-rows", str(short.relative_to(ROOT)),
           "--short-years", str(K)]
    if drift:
        cmd += ["--cycle-drift", str(drift.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")
    return short


def cmd_score_prod() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    backtest(PROD_ORIGINS, "prod", None)


def load_short(tag: str) -> dict:
    return json.loads((OUT / f"short_{tag}.json").read_text())


# --------------------------------------------------------------------------- fit


def covered(eid: str) -> list[int]:
    x = G.SIGNALS[eid]()
    return sorted(o for o in x if o <= LAST_ORIGIN)


def scored_origins(eid: str) -> list[int]:
    c = covered(eid)
    return [o for o in c if any(o2 + 1 <= o for o2 in c)]


def fit(state_rows: list[dict], x: dict[int, dict[str, float]], cov: set[int], o: int, skip: str | None) -> dict:
    tr = [(le(r["a"], r["m"]), x[r["o"]][r["s"]]) for r in state_rows
          if r["o"] in cov and r["h"] <= K and r["o"] + r["h"] <= o and r["s"] != skip and r["s"] in x.get(r["o"], {})]
    if len(tr) < 2:
        return {"gamma": 0.0, "xbar": 0.0, "sd": 0.0, "n": len(tr)}
    xbar = st.mean(v for _, v in tr)
    sd = st.pstdev(v for _, v in tr)
    if sd == 0:
        return {"gamma": 0.0, "xbar": xbar, "sd": 0.0, "n": len(tr)}
    ys, us = [y for y, _ in tr], [(v - xbar) / sd for _, v in tr]
    best = None
    for g in sorted(GRID, key=lambda b: (abs(b), b)):
        e = [y - g * u for y, u in zip(ys, us)]
        a = st.median(e)
        obj = sum(abs(v - a) for v in e)
        if best is None or obj < best[0] - 1e-9 * max(1.0, best[0]):
            best = (obj, g, a)
    return {"gamma": best[1], "a_discarded": round(best[2], 6), "xbar": round(xbar, 6), "sd": round(sd, 6), "n": len(tr),
            "at_grid_edge": best[1] in (GRID[0], GRID[-1])}


def level(f: dict, xv: float | None) -> float:
    return round(f["gamma"] * (xv - f["xbar"]) / f["sd"], 6) if (xv is not None and f["sd"] > 0) else 0.0


def cmd_fit(eid: str) -> None:
    prod = load_short("prod")
    x = G.SIGNALS[eid]()
    cov = set(covered(eid))
    origins = scored_origins(eid)
    counties: dict[int, set[str]] = defaultdict(set)
    for r in prod["county_rows"]:
        counties[r["o"]].add(r["g"])
    states = sorted({r["s"] for r in prod["state_rows"]})
    drift, folds = {}, {}
    for o in origins:
        per = {s: fit(prod["state_rows"], x, cov, o, s) for s in states}
        c = {s: level(per[s], x.get(o, {}).get(s)) for s in states}
        drift[str(o)] = {g: c[g[:2]] for g in sorted(counties[o]) if g[:2] in c}
        gs = [v["gamma"] for v in per.values()]
        folds[str(o)] = {"gamma_min_median_max": [min(gs), st.median(gs), max(gs)], "n_fit_rows_median": st.median(v["n"] for v in per.values()),
                         "any_at_grid_edge": any(v.get("at_grid_edge") for v in per.values()),
                         "states_without_signal": sum(1 for s in states if x.get(o, {}).get(s) is None),
                         "mean_abs_level": round(st.mean(abs(v) for v in c.values()), 5)}
    name = eid.replace("-", "")
    (OUT / f"drift_{name}.json").write_text(json.dumps({"shape": SHAPE, "by_origin": drift}))
    VAL.mkdir(parents=True, exist_ok=True)
    doc = {"id": eid, "description": "Fits per scored origin over held-out states (pooled summaries only, D-157).", "grid": [GRID[0], GRID[-1], 0.005],
           "shape": SHAPE, "covered_origins": sorted(cov), "scored_origins": origins, "folds": folds,
           "production_setting": fit(prod["state_rows"], x, cov, LAST_ORIGIN + K, None)}
    (VAL / f"{name}_fits.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: doc[k] for k in ("covered_origins", "scored_origins", "folds")}, indent=1))


def cmd_score(eid: str) -> None:
    name = eid.replace("-", "")
    backtest(scored_origins(eid), name, OUT / f"drift_{name}.json")


# --------------------------------------------------------------------------- retrocasts


def case_level(eid: str, case_id: str) -> tuple[float, dict]:
    import datetime as dt
    from pipeline import e121_price_cost as E
    from pipeline.retrocast import load_case
    case = load_case(case_id)
    s, o = E.case_origin(case_id)
    x = G.SIGNALS[eid]()
    cov = set(covered(eid))
    f = fit(load_short("prod")["state_rows"], x, cov, o, s)
    public = dt.date.fromisoformat(case["as_of_date"]) >= dt.date(o + 1, 2, 1)
    xv = x.get(o, {}).get(s) if (public and o in cov) else None
    c = level(f, xv)
    return c, {"case": case_id, "last_permit_year": o, "signal_covers_case": o in cov, "gamma": f["gamma"], "n_fit_rows": f["n"], "level_is_zero": c == 0.0}


def retro_one(eid: str, case_id: str, label: str) -> dict:
    from pipeline import e121_price_cost as E
    from pipeline import e141_mom_drift as M
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    meta = None
    if label != "C0":
        c, meta = case_level(eid, case_id)
        s, _ = E.case_origin(case_id)
        f = OUT / f"drift_case_{label}_{case_id}.json"
        f.write_text(json.dumps({"shape": SHAPE, "all": {g: c for g in M.state_counties(s, ROOT / f"data/asof/{case_id}")}}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "state": case["state"], "candidate": label, "is_over_actual": round(interval_score(q, y) / y, 4),
            "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"], "level_meta": meta}


def cmd_retro(eid: str) -> None:
    from pipeline import e121_price_cost as E
    name = eid.replace("-", "")
    c0 = OUT / "retro_C0.json"
    jobs = [(eid, c, name) for c in E.CASES] + ([] if c0.exists() else [(eid, c, "C0") for c in E.CASES])
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), jobs))
    if not c0.exists():
        c0.write_text(json.dumps([r for r in res if r["candidate"] == "C0"], indent=1))
    (OUT / f"retro_{name}.json").write_text(json.dumps([r for r in res if r["candidate"] == name], indent=1))


# --------------------------------------------------------------------------- the rule


def boot(stat, rows_by_state: dict[str, list], reps: int = REPS, seed: int = SEED) -> float:
    """SD over state-block bootstrap resamples of stat(rows) (D-191: bootstrapped by state)."""
    rng = random.Random(seed)
    keys = sorted(rows_by_state)
    vals = []
    for _ in range(reps):
        rs = [r for k in (rng.choice(keys) for _ in keys) for r in rows_by_state[k]]
        v = stat(rs)
        if v is not None:
            vals.append(v)
    return st.pstdev(vals) if len(vals) > 1 else float("nan")


def paired(P: list[dict], C: list[dict], key, metric) -> list[tuple]:
    cm = {key(r): r for r in C}
    return [(r, cm[key(r)]) for r in P if key(r) in cm and metric(r) is not None]


def evaluate(eid: str, prod: dict, cand: dict, retro0: list[dict], retro1: list[dict], tol_placebo: dict) -> dict:
    origins = set(scored_origins(eid))
    ck = lambda r: (r["o"], r["g"], r["h"])
    sk = lambda r: (r["o"], r["s"], r["h"])
    cp = paired([r for r in prod["county_rows"] if r["o"] in origins], cand["county_rows"], ck, lambda r: r)
    sp = paired([r for r in prod["state_rows"] if r["o"] in origins], cand["state_rows"], sk, lambda r: r)
    by_state = lambda pairs: {s: [p for p in pairs if p[0]["s"] == s] for s in {p[0]["s"] for p in pairs}}
    cps, sps = by_state(cp), by_state(sp)
    smed = lambda r: r.get("m", r.get("p50"))

    def mae(pairs, i):
        return st.mean(abs(le(p[i]["a"], smed(p[i]))) for p in pairs) if pairs else None

    def absbias(pairs, i):
        return abs(st.median(le(p[i]["a"], smed(p[i])) for p in pairs)) if pairs else None

    def cov(pairs, i, lvl):
        _, _, lo, hi = NOMINAL[lvl]
        return st.mean(1.0 if p[i][lo] <= p[i]["a"] <= p[i][hi] else 0.0 for p in pairs) if pairs else None

    def item(fn, pairs, groups, better_is_lower=True):
        d = lambda ps: (None if not ps else (fn(ps, 1) - fn(ps, 0)))
        v = d(pairs)
        se = boot(d, groups)
        return {"production": round(fn(pairs, 0), 5), "candidate": round(fn(pairs, 1), 5), "change": round(v, 5), "se_state_bootstrap": round(se, 5)}

    nom = {"80": 0.8, "50": 0.5}
    covdev = lambda lvl: (lambda ps, i: abs(cov(ps, i, lvl) - nom[lvl]))
    target = item(mae, sp, sps)
    res = {
        "T1_state_annual_mae_years_1_2": target,
        "N1_county_annual_mae": item(mae, cp, cps),
        "N2_pooled_bias_county": item(absbias, cp, cps),
        "N3_bias_by_type": {t: item(absbias, [p for p in cp if p[0]["t"] == t], by_state([p for p in cp if p[0]["t"] == t])) for t in TYPES},
        "N4_coverage_deviation": {f"{lvl_}_{lvl}": item(covdev(lvl), pairs, grp) for lvl_, pairs, grp in (("county", cp, cps), ("state", sp, sps)) for lvl in ("80", "50")},
    }
    # retrocasts: five-year totals of the six tuning cases (cases bootstrapped by state)
    r0 = {r["case"]: r for r in retro0}
    r1 = {r["case"]: r for r in retro1}
    cases = sorted(r0)
    rp = [(r0[c] | {"s": r0[c]["state"]}, r1[c]) for c in cases]
    isf = lambda ps, i: st.mean(p[i]["is_over_actual"] for p in ps)
    ret = item(isf, rp, by_state(rp))
    left = [c for c in cases if r0[c]["inside_80"] and not r1[c]["inside_80"]]
    ret |= {"ratio_to_C0": round(isf(rp, 1) / isf(rp, 0), 4), "left_80_range": left, "cases_with_nonzero_level": [c for c in cases if not r1[c]["level_meta"]["level_is_zero"]]}
    res["N5_retrocasts"] = ret
    gates = {
        "T1_target_improves_by_more_than_1se": -target["change"] > target["se_state_bootstrap"],
        "N1_county_annual_mae": res["N1_county_annual_mae"]["change"] <= res["N1_county_annual_mae"]["se_state_bootstrap"],
        "N2_pooled_bias": res["N2_pooled_bias_county"]["change"] <= res["N2_pooled_bias_county"]["se_state_bootstrap"],
        "N3_bias_by_type": all(v["change"] <= v["se_state_bootstrap"] for v in res["N3_bias_by_type"].values()),
        "N4_coverage": all(v["change"] <= v["se_state_bootstrap"] for v in res["N4_coverage_deviation"].values()),
        "N5_retrocasts": ret["change"] <= (ret["se_state_bootstrap"] if ret["se_state_bootstrap"] == ret["se_state_bootstrap"] else 0.0)
                         and ret["ratio_to_C0"] <= 1.05 and not left,
    }
    t = tol_placebo
    res["placebo_values_shown_not_gating"] = {
        "note": "validation/noise_tolerances.json values (five-year metrics, origins 2005-2019, E-141-size drifts): a different scope from these "
                "two-year metrics on origins 2014-2024; shown for transparency only (D-191).",
        "county_bias_pooled": t["county"].get("bias_pooled"), "county_coverage_80": t["county"].get("coverage_80"), "county_coverage_50": t["county"].get("coverage_50"),
        "state_coverage_80": t["state"].get("coverage_80"), "state_coverage_50": t["state"].get("coverage_50"),
        "bias_type": {ty: t["county"].get(f"bias_type_{ty}") for ty in TYPES}, "retrocasts_is_over_actual": t.get("retrocasts_is_over_actual")}
    res["not_applicable"] = {"downturn_guard": "no bust start year (2005-2009) is covered by any signal", "years_3_to_5": "unchanged by construction (level shift capped at 2 years)"}
    res["counts"] = {"scored_origins": sorted(origins), "independent_origin_years": len(origins), "states": len(sps), "state_rows": len(sp), "county_rows": len(cp)}
    res["gates"] = gates
    res["passes_all"] = all(gates.values())
    return res


def cmd_gates(eid: str) -> None:
    name = eid.replace("-", "")
    tol = json.loads(TOLF.read_text())["tolerances"]
    res = evaluate(eid, load_short("prod"), load_short(name), json.loads((OUT / "retro_C0.json").read_text()),
                   json.loads((OUT / f"retro_{name}.json").read_text()), tol)
    doc = {"id": eid, "decision_record": "D-193", "tolerance_rule": "D-191", **res,
           "decision": "ADOPT" if res["passes_all"] else "REJECT: production unchanged",
           "inputs": {f: sha256_of(OUT / f) for f in ["short_prod.json", f"short_{name}.json", f"drift_{name}.json", "retro_C0.json", f"retro_{name}.json"]}
           | {str(p.relative_to(ROOT)): sha256_of(p) for p in [VAL / f"{name}_fits.json", TOLF]}}
    (VAL / f"{name}_result.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: doc[k] for k in ("counts", "gates", "T1_state_annual_mae_years_1_2", "N1_county_annual_mae", "N2_pooled_bias_county",
                                          "N3_bias_by_type", "N4_coverage_deviation", "N5_retrocasts")}, indent=1))
    print(doc["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score-prod", "fit", "score", "retro", "gates"])
    ap.add_argument("eid", nargs="?", choices=sorted(G.SIGNALS))
    a = ap.parse_args()
    if a.cmd == "score-prod":
        cmd_score_prod()
    else:
        if not a.eid:
            ap.error("an experiment id is needed")
        {"fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "gates": cmd_gates}[a.cmd](a.eid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
