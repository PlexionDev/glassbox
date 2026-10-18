"""E-117 (D-150): the centring correction by series family, each family's weight set by its own out-of-sample evidence.

What:   One mechanism (model/src/baseline.ts BaselineSettings.anchor with no share pull, pooling_k 0): each series'
        draws are multiplied by ((no-shock path + 1) / (simulated median + 1))^w, which moves the median toward the
        recent level (w = 1: median-matched, the E-115 correction with +1 offsets; w = 0: production).
          county totals  w = 1 (fixed: E-105's out-of-sample fits chose 1 in every fold; median-matched, Paul)
          city series    w_place in 0-1, step 0.05, fitted on the city 2-4 unit back-test pools of the three city
                         retrocast refits (E-117 diagnosis), minimising pooled city mean absolute log error; ties to 0
                         (production). Reported leave-one-region-out (each region scored with w fitted on the other
                         two) for gate N6; production w_place = the fit on all three pools.
        The same rule for every county and every city series (D-136): no case-specific code.
Gates:  the E-117 entry of validation/experiments.json (new gate style: improves the target, no worse elsewhere).
Inputs: the diagnosis pools (outputs/seal2/place/<case>/bt_mean.json); back-test, retrocast and headline runs below.
Output: validation/experiments/e117/result.json; runs under outputs/e117/ (git-ignored).
Usage:  uv run python -m pipeline.e117_family fit | score | retro | headlines | gates
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.e105_anchor import CASES, DOWNTURN, E058, SEALED_NEVER, TYPES, actual, backtest, bias_reduction, clustered, le, metrics, zero_anchor
from pipeline.retrocast import extract, interval_score, load_case, run_command

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e117"
VAL = ROOT / "validation/experiments/e117"
POOLS = ["mpls_2040_2019", "portland_rip_2020", "austin_home_2023"]
W_GRID = [round(0.05 * i, 2) for i in range(21)]


def pool_rows(c: str) -> list[dict]:
    return json.loads((ROOT / "outputs/seal2/place" / c / "bt_mean.json").read_text())["rows"]


def cand(r: dict, w: float) -> float:
    return r["m"] * ((r["last3"] + 1) / (r["m"] + 1)) ** w if r["m"] > 0 else r["m"]


def mae(rows: list[dict], w: float) -> float:
    return st.mean(abs(le(r["a"], cand(r, w))) for r in rows)


def fit_w(rows: list[dict]) -> float:
    best = None
    for w in W_GRID:  # ascending: ties stay at the smaller w
        s = mae(rows, w)
        if best is None or s < best[0] - 1e-12:
            best = (s, w)
    return best[1]


def cmd_fit() -> None:
    by = {c: pool_rows(c) for c in POOLS}
    loo = {c: fit_w([r for o in POOLS if o != c for r in by[o]]) for c in POOLS}
    w_all = fit_w([r for c in POOLS for r in by[c]])
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({"county_weight": 1.0, "place_weight_all_pools": w_all, "place_weight_leave_one_region_out": loo, "grid": W_GRID}, indent=1) + "\n")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "anchor_county.json").write_text(json.dumps({"all": {"weight": 1.0, "pooling_k": 0}}))
    (OUT / "anchor_candidate.json").write_text(json.dumps({"all": {"weight": 1.0, "pooling_k": 0}, "place": {"weight": w_all}}))
    print(json.dumps({"w_place": w_all, "loo": loo}))


def cmd_score() -> None:
    jobs = [(n, a, lab, os) for n, a in [("prod", None), ("cand", OUT / "anchor_county.json")] for lab, os in [("e058", E058), ("down", DOWNTURN)]]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda j: backtest(j[3], OUT / f"bt_{j[0]}_{j[2]}.json", j[1]), jobs))


def retro_one(case_id: str, name: str) -> dict:
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    cmd += ["--baseline-anchor", str((OUT / "anchor_candidate.json" if name == "cand" else zero_anchor()).relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {name}: run failed\n{p.stderr or p.stdout}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = actual(case_id)
    return {"case": case_id, "candidate": name, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro() -> None:
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", "cand"] for c in CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e117/headline_{name}"]
        cmd += ["--baseline-anchor", "outputs/e117/anchor_candidate.json" if name == "cand" else str(zero_anchor().relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", "cand"] for s in ["42", "33"]]))


def cmd_gates() -> None:
    load = lambda n: json.loads((OUT / f"bt_{n}.json").read_text())
    pe, pdn, ce, cdn = load("prod_e058"), load("prod_down"), load("cand_e058"), load("cand_down")
    mp, mc = metrics(pe), metrics(ce)
    key = lambda r: (r["o"], r["g"])
    pm = {key(r): r for r in pe["rows"]}
    both = [r for r in ce["rows"] if key(r) in pm]
    t1m, t1se = clustered([abs(le(pm[key(r)]["a"], pm[key(r)]["m"])) - abs(le(r["a"], r["m"])) for r in both], [r["s"] for r in both])
    br = bias_reduction(pe["rows"], ce["rows"])
    pd_ = {key(r): r for r in pdn["rows"]}
    bd = [r for r in cdn["rows"] if key(r) in pd_]
    dm, dse = clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in bd], [r["s"] for r in bd])
    retro = json.loads((OUT / "retro.json").read_text())
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    cr = {r["case"]: r for r in retro if r["candidate"] == "cand"}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in CASES), st.mean(cr[k]["is_over_actual"] for k in CASES)
    left = [k for k in CASES if c0[k]["inside_80"] and not cr[k]["inside_80"]]
    fits = json.loads((VAL / "fits.json").read_text())
    city_mean = [r for c in POOLS for r in pool_rows(c)]
    city_loo = [(r, fits["place_weight_leave_one_region_out"][c]) for c in POOLS for r in pool_rows(c)]
    city_mae0 = st.mean(abs(le(r["a"], r["m"])) for r in city_mean)
    city_mae1 = st.mean(abs(le(r["a"], cand(r, w))) for r, w in city_loo)
    cov = lambda x: abs(x - 0.80)
    gates = {
        "T1_county_mae_improves_by_more_than_1se": t1m > t1se,
        "T2_pooled_abs_bias_falls_by_more_than_1se": br["reduction"] > br["bootstrap_se"],
        "N1_no_county_type_abs_bias_worse_by_more_than_0_02": all(abs(mc["bias_by_type"][t]) <= abs(mp["bias_by_type"][t]) + 0.02 for t in TYPES),
        "N2_coverage_county_and_statewide_not_further_from_80_by_more_than_0_02": cov(mc["county_coverage_80"]) <= cov(mp["county_coverage_80"]) + 0.02 and cov(mc["statewide_coverage_80"]) <= cov(mp["statewide_coverage_80"]) + 0.02,
        "N3_statewide_mae_not_worse_by_more_than_0_01": mc["statewide_mae"] <= mp["statewide_mae"] + 0.01,
        "N4_retrocasts_within_1_05x_and_none_leaves_range": is1 <= 1.05 * is0 and not left,
        "N5_downturn_mae_not_worse_by_more_than_0_05": dm <= 0.05,
        "N6_city_pools_mae_not_worse_by_more_than_0_01": city_mae1 <= city_mae0 + 0.01,
    }
    heads = {}
    for n in ["before", "cand"]:
        for s in ["42", "33"]:
            run = json.loads((OUT / f"headline_{n}/run_{s}.json").read_text())
            b, v = run["baseline"]["five_year_total"], (run.get("value_gap", {}).get("net_homes_five_year", {}) or {}).get("total")
            heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")},
                                 "net_homes": {k: round(v[k]) for k in ("p10", "p50", "p90")} if v else None}
    res = {"id": "E-117", "decision_record": "D-150", "fits": fits, "production": {"e058": mp, "downturn": metrics(pdn)}, "candidate": {"e058": mc, "downturn": metrics(cdn)},
           "county_mae_gain": {"mean": round(t1m, 4), "se_clustered_by_state": round(t1se, 4)}, "bias_reduction": br,
           "downturn_mae_change": {"mean": round(dm, 4), "se_clustered_by_state": round(dse, 4)},
           "city_pools_mae": {"mean_centring": round(city_mae0, 4), "candidate_leave_one_region_out": round(city_mae1, 4)},
           "retrocasts": {"C0": list(c0.values()), "candidate": list(cr.values()), "mean_is_over_actual": {"C0": round(is0, 4), "candidate": round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "headlines_pa_nh_five_year": heads, "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ["gates", "county_mae_gain", "bias_reduction", "downturn_mae_change", "city_pools_mae", "headlines_pa_nh_five_year"]}, indent=1))
    print(json.dumps(res["retrocasts"]["mean_is_over_actual"]), {k: (mp[k], mc[k]) for k in ["county_mae", "bias_pooled", "bias_by_type", "county_coverage_80", "statewide_mae", "statewide_coverage_80", "county_vs_last3"]})
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "score", "retro", "headlines", "gates"])
    {"fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
