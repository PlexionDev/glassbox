"""E-115 (D-148): the baseline's centring correction alone, gated with E-105's gates (Paul, 2026-10-17).

What:   One candidate, no fitted parameter: each county's simulated futures are median-matched to its recent level
        (model/src/baseline.ts centre "median", E-062's mechanism: after simulation every draw of a county is scaled
        by one factor so the median five-year total equals the no-shock path, the last-3-year average x 5 at trend
        damping 0; range calibration then maps widths around it). Same in every county and place series (D-136); no
        long-run share pull, no drift. It removes the centring gap the E-105 diagnosis found (+0.046 pooled, positive
        at all 16 start years 2005-2020), nothing else.
        Same data and folds as E-105: eight E-058 origins scored, downturn origins 2005-2009 for the guard, range
        widths leave-one-origin-out from the committed production calibration input (validation/baseline_backtest.json),
        sealed county-years dropped at load; the six scored tuning cases re-run as of their dates on today's code
        without (C0) and with the candidate, scored against the actual in each score.json (no outcome loaded again).
Gates:  E-105's G1a, G1b, G2, G3, G4, G5 unchanged (rule in the E-115 entry of validation/experiments.json).
Output: validation/experiments/e115/result.json; run files under outputs/e115/ (git-ignored).
Usage:  uv run python -m pipeline.e115_centre score      # back-test runs, production and candidate
        uv run python -m pipeline.e115_centre retro      # six tuning cases, C0 and candidate
        uv run python -m pipeline.e115_centre headlines  # PA and NH production runs, before and candidate
        uv run python -m pipeline.e115_centre gates      # the rule -> validation/experiments/e115/result.json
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

from pipeline.e105_anchor import CASES, DOWNTURN, E058, SEALED_NEVER, actual, backtest, bias_reduction, clustered, le, metrics, zero_anchor
from pipeline.retrocast import extract, interval_score, load_case, run_command

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e115"
VAL = ROOT / "validation/experiments/e115"
NAME = "E115"


def cmd_score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(n, extra, lab, os) for n, extra in [("prod", []), (NAME, ["--centre", "median"])] for lab, os in [("e058", E058), ("down", DOWNTURN)]]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda j: backtest(j[3], OUT / f"bt_{j[0]}_{j[2]}.json", None, j[1]), jobs))


def retro_one(case_id: str, name: str) -> dict:
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    cmd += ["--baseline-centre", "median" if name == NAME else "mean", "--baseline-anchor", str(zero_anchor().relative_to(ROOT))]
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
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e115/headline_{name}"]
        cmd += ["--baseline-anchor", str(zero_anchor().relative_to(ROOT))] + (["--baseline-centre", "median"] if name == NAME else [])
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


def cmd_gates() -> None:
    load = lambda n: json.loads((OUT / f"bt_{n}.json").read_text())
    retro = json.loads((OUT / "retro.json").read_text())
    prod_e, prod_d, e, d = load("prod_e058"), load("prod_down"), load(f"{NAME}_e058"), load(f"{NAME}_down")
    me = metrics(e)
    sw = me["statewide_vs_last3"]
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    cr = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in CASES), st.mean(cr[k]["is_over_actual"] for k in CASES)
    left = [k for k in CASES if c0[k]["inside_80"] and not cr[k]["inside_80"]]
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in prod_d["rows"]}
    both = [r for r in d["rows"] if key(r) in pd_]
    dm, dse = clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])
    gates = {"G1a_statewide_beats_last3_by_1se": sw["benchmark_minus_model"] > sw["se_clustered_by_state"],
             "G1b_county_ties_or_beats_last3": me["county_vs_last3"]["verdict"] in ("beats", "ties"),
             "G2_bias_within_10pct_pooled_and_every_type": abs(me["bias_pooled"]) <= 0.10 and all(abs(x) <= 0.10 for x in me["bias_by_type"].values()),
             "G3_coverage_county_and_statewide_70_90": 0.70 <= me["county_coverage_80"] <= 0.90 and 0.70 <= me["statewide_coverage_80"] <= 0.90,
             "G4_retrocast_tolerance": is1 <= 1.10 * is0 and not left,
             "G5_downturn_mae_not_worse_than_0_05": dm <= 0.05}
    heads = {}
    for n in ["before", NAME]:
        for s in ["42", "33"]:
            run = json.loads((OUT / f"headline_{n}/run_{s}.json").read_text())
            b, v = run["baseline"]["five_year_total"], (run.get("value_gap", {}).get("net_homes_five_year", {}) or {}).get("total")
            heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")},
                                 "net_homes": {k: round(v[k]) for k in ("p10", "p50", "p90")} if v else None}
    res = {"id": "E-115", "decision_record": "D-148", "candidate": "centre median (median-matched shocks), no fitted parameter",
           "production": {"e058": metrics(prod_e), "downturn_2005_2009": metrics(prod_d)},
           "candidate_e058": me, "candidate_downturn_2005_2009": metrics(d),
           "downturn_mae_change_vs_production": {"mean": round(dm, 4), "se_clustered_by_state": round(dse, 4)},
           "bias_reduction_vs_production": bias_reduction(prod_e["rows"], e["rows"]),
           "retrocasts": {"C0": list(c0.values()), NAME: list(cr.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "headlines_pa_nh_five_year": heads, "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"gates": gates, "e058": {k: me[k] for k in ["county_mae", "county_vs_last3", "bias_pooled", "bias_by_type", "county_coverage_80", "statewide_mae", "statewide_vs_last3", "statewide_coverage_80"]},
                      "retro": res["retrocasts"]["mean_is_over_actual"], "downturn": res["downturn_mae_change_vs_production"], "heads": heads}, indent=1))
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score", "retro", "headlines", "gates"])
    {"score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
