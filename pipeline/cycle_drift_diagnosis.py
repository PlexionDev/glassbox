"""Cycle-drift diagnosis (Paul's clue, 2026-10-18): why E-121, E-123, E-130 and E-131 all move pooled bias to about -0.15.

Read-only analysis: no fit, no setting, no production change. Nothing here is a registered experiment.
What:   (1) Level / slope decomposition of each candidate's drift as the path uses it: g per county-row (start years
            2005-2019, the drift files the candidates ran with); level = the row-weighted mean of g over the scored
            rows (the signal's mean x beta); slope = g - level. Each part is scored post hoc on the production rows
            (median x year-weighted exp(g h), h = 1..5, as the E-105/E-121 fits) and the full drift is checked against
            the candidate's own scored back-test.
        (2) Path offset: the shared drift path (cli/baseline-backtest.ts --cycle-drift -> model/src/baseline.ts anchor
            drift, on the E-117 anchor) RUN with placebo drifts: constant 0; E-130's level alone; E-130's slope alone
            (mean 0); and a mean-zero permutation (E-130's state-mean drifts per start year, demeaned with row weights,
            shuffled across states, seed 157, re-demeaned).
        (3) Why the nested shrinkage picks c near 1: post-hoc pooled MAE and bias of c x drift for c in 0..1, for the
            full drift and for its slope part.
Inputs: outputs/e130/bt_prod.json (production rows, identical to E-121's and E-123's production rows), the candidates'
        drift files and scored rows (copied to outputs/cycle_diag/inputs from the E-121 and E-123 worktrees; SHA-256
        recorded). Sealed county-years are dropped by the back-test at load; only pooled aggregates are written.
Output: validation/experiments/cycle_drift_diagnosis.json; runs under outputs/cycle_diag/ (git-ignored).
Usage:  uv run python -m pipeline.cycle_drift_diagnosis placebos   # placebo drift files and back-test runs
        uv run python -m pipeline.cycle_drift_diagnosis analyse
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics as st
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import e121_price_cost as E

ROOT = E.ROOT
OUT = ROOT / "outputs/cycle_diag"
INP = OUT / "inputs"
DEST = ROOT / "validation/experiments/cycle_drift_diagnosis.json"
ORIGINS = E.ORIGINS
BUST, EXP = E.BUST, E.EXPANSION
CANDS = {
    "E-121": {"drift": INP / "drift_E121.json", "scored": INP / "bt_E121.json", "kind": "county"},
    "E-123": {"drift": INP / "anchor_E123.json", "scored": INP / "bt_E123.json", "kind": "state"},
    "E-130": {"drift": ROOT / "outputs/e130/drift_e130.json", "scored": ROOT / "outputs/e130/bt_e130.json", "kind": "county"},
    "E-131": {"drift": ROOT / "outputs/e130/drift_e131.json", "scored": ROOT / "outputs/e130/bt_e131.json", "kind": "county"},
}
key = lambda r: (r["o"], r["g"])


def prod_rows() -> list[dict]:
    return [r for r in json.loads((ROOT / "outputs/e130/bt_prod.json").read_text())["rows"] if r["o"] in ORIGINS]


def drift_of(name: str):
    c = CANDS[name]
    d = json.loads(c["drift"].read_text())["by_origin"]
    if c["kind"] == "state":
        return lambda o, g: d[str(o)]["drift_state"].get(g[:2], 0.0)
    return lambda o, g: d[str(o)].get(g, 0.0)


def bias(rows, med) -> float:
    return st.median(E.le(r["a"], med(r)) for r in rows)


def mae(rows, med) -> float:
    return sum(abs(E.le(r["a"], med(r))) for r in rows) / len(rows)


def post_hoc(rows: list[dict], g) -> dict:
    """Pooled and phase bias of the production rows with drift g(row)."""
    med = lambda r: E.cand_median(r["m"], r["ym"], g(r))
    return {"pooled": round(bias(rows, med), 4), "bust": round(bias([r for r in rows if r["o"] in BUST], med), 4),
            "expansion": round(bias([r for r in rows if r["o"] in EXP], med), 4), "mae": round(mae(rows, med), 4)}


def scored_bias(path: Path) -> dict:
    rows = [r for r in json.loads(path.read_text())["rows"] if r["o"] in ORIGINS]
    m = lambda r: r["m"]
    return {"pooled": round(bias(rows, m), 4), "bust": round(bias([r for r in rows if r["o"] in BUST], m), 4),
            "expansion": round(bias([r for r in rows if r["o"] in EXP], m), 4), "mae": round(mae(rows, m), 4)}


def cmd_placebos() -> None:
    rows = prod_rows()
    g = drift_of("E-130")
    gs = {key(r): g(r["o"], r["g"]) for r in rows}
    level = sum(gs.values()) / len(gs)
    allg = json.loads(CANDS["E-130"]["drift"].read_text())["by_origin"]
    OUT.mkdir(parents=True, exist_ok=True)
    files = {"zero": {"by_origin": {str(o): {} for o in ORIGINS}},
             "level": {"by_origin": {str(o): {c: round(level, 6) for c in allg[str(o)]} for o in ORIGINS}},
             "slope": {"by_origin": {str(o): {c: round(v - level, 6) for c, v in allg[str(o)].items()} for o in ORIGINS}}}
    rng = random.Random(157)
    perm = {}
    for o in ORIGINS:
        ro = [r for r in rows if r["o"] == o]
        n_s, sum_s = defaultdict(int), defaultdict(float)
        for r in ro:
            n_s[r["s"]] += 1
            sum_s[r["s"]] += gs[key(r)]
        states = sorted(n_s)
        means = [sum_s[s] / n_s[s] for s in states]
        shuffled = means[:]
        rng.shuffle(shuffled)
        val = dict(zip(states, shuffled))
        mu = sum(val[s] * n_s[s] for s in states) / sum(n_s.values())  # re-demean with row weights: mean 0 exactly
        perm[str(o)] = {c: round(val[c[:2]] - mu, 6) for c in allg[str(o)] if c[:2] in val}
    files["perm"] = {"by_origin": perm}
    for n, doc in files.items():
        (OUT / f"drift_{n}.json").write_text(json.dumps(doc))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda n: E.backtest(ORIGINS, OUT / f"bt_{n}.json", OUT / f"drift_{n}.json"), list(files)))
    print("level drift", round(level, 5))


def cmd_analyse() -> None:
    rows = prod_rows()
    base = {"pooled": round(bias(rows, lambda r: r["m"]), 4), "bust": round(bias([r for r in rows if r["o"] in BUST], lambda r: r["m"]), 4),
            "expansion": round(bias([r for r in rows if r["o"] in EXP], lambda r: r["m"]), 4), "mae": round(mae(rows, lambda r: r["m"]), 4)}
    out = {"description": __doc__.split("\n\n")[0], "error": "log((actual + 1)/(median + 1)), five-year county totals, + = model too low; median over county-rows, start years 2005-2019 (44,548 rows)",
           "production": base, "decomposition": {}, "placebo_runs": {}, "shrinkage_c": {},
           "inputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(INP.iterdir())}}
    for name in CANDS:
        g = drift_of(name)
        gs = {key(r): g(r["o"], r["g"]) for r in rows}
        level = sum(gs.values()) / len(gs)
        by_o = {o: st.mean(gs[key(r)] for r in rows if r["o"] == o) for o in ORIGINS}
        out["decomposition"][name] = {
            "level_drift_per_year": round(level, 5),
            "level_five_year_log_effect": round(math.log(sum(math.exp(level * h) for h in range(1, 6)) / 5), 4),
            "mean_drift_by_start_year": {o: round(v, 4) for o, v in by_o.items()},
            "mean_drift_bust": round(st.mean(gs[key(r)] for r in rows if r["o"] in BUST), 5),
            "mean_drift_expansion": round(st.mean(gs[key(r)] for r in rows if r["o"] in EXP), 5),
            "post_hoc_full": post_hoc(rows, lambda r: gs[key(r)]),
            "post_hoc_level_only": post_hoc(rows, lambda r: level),
            "post_hoc_slope_only": post_hoc(rows, lambda r: gs[key(r)] - level),
            "scored_candidate": scored_bias(CANDS[name]["scored"]),
        }
    for n in ["zero", "level", "slope", "perm"]:
        out["placebo_runs"][n] = scored_bias(OUT / f"bt_{n}.json")
    zr = {key(r): r["m"] for r in json.loads((OUT / "bt_zero.json").read_text())["rows"]}
    out["placebo_runs"]["zero_rows_identical_to_production"] = all(abs(zr[key(r)] - r["m"]) < 1e-9 for r in rows)
    g = drift_of("E-130")
    gs = {key(r): g(r["o"], r["g"]) for r in rows}
    level = sum(gs.values()) / len(gs)
    for lab, fn in [("full", lambda r: gs[key(r)]), ("slope_only", lambda r: gs[key(r)] - level)]:
        out["shrinkage_c"][lab] = {str(c / 10): {k: v for k, v in post_hoc(rows, lambda r, c=c: c / 10 * fn(r)).items() if k in ("pooled", "mae")} for c in range(11)}
    DEST.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ["production", "placebo_runs"]}, indent=1))
    for n, v in out["decomposition"].items():
        print(n, {k: v[k] for k in ["level_drift_per_year", "level_five_year_log_effect", "mean_drift_bust", "mean_drift_expansion", "post_hoc_full", "post_hoc_level_only", "post_hoc_slope_only", "scored_candidate"]})
    print(json.dumps(out["shrinkage_c"]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["placebos", "analyse"])
    {"placebos": cmd_placebos, "analyse": cmd_analyse}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
