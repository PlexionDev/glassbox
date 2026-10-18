"""Measured noise for "no worse" tolerances: a no-signal placebo pair (coordinator, 2026-10-18; standing gate rule).

What:   The placebo is production against production plus a NULL signal sent through the same drift path (the shared
        anchor-drift path of E-121/E-133/E-141, cli/baseline-backtest.ts --cycle-drift): for every start year, the
        E-141 state drifts (validation/experiments/e141, outputs/e141/drift_E141.json, SHA-256-checked) are permuted
        across states (seeded), so each state gets another state's drift: the same size and spread of adjustment, no
        association with its own outcome (a derangement: no state keeps its own). Retrocasts: each case gets the E-141
        retrocast fit (case's state left out, start years 1990..o-5) applied to the signal of K = 10 seeded random OTHER
        states at the case's last permit year (zero if the case's signal was not public by its as-of date, as E-141);
        the case's change is the mean over its donors. Weak: six cases in five state clusters.
        For each metric, the tolerance is one state-clustered SE of the paired change (placebo minus production):
          county: pooled, bust (2005-2009), expansion (2010-2019) and county-type median signed log error (state-block
                  bootstrap, 2,000 resamples), county mean absolute log error (SE clustered by state), 80% and 50%
                  coverage (clustered by state from the humming cells), downturn-guard MAE (2005-2009);
          state:  statewide median signed log error (state-block bootstrap), statewide mean absolute log error, 80%
                  and 50% statewide coverage;
          retrocasts: interval score / actual over the six tuning cases (SE clustered by the cases' states).
Why:    The SE of a candidate-vs-production pair mixes the candidate's own effect with noise (E-142 used E-141's pair);
        a placebo pair isolates noise. Every pre-registration cites validation/noise_tolerances.json.
No-inspection rule: drift files keyed by county stay under outputs/; only pooled SEs are written or printed.
Usage:  uv run python -m pipeline.noise_placebo build | score | retro | measure
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import e121_price_cost as E
from pipeline import e141_mom_drift as M
from pipeline.http import sha256_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/noise_placebo"
REF = ROOT / "outputs/e141"
TOL = ROOT / "validation/noise_tolerances.json"
PERM_SEED, BOOT_SEED, REPS = 2026, 2026, 2000
ORIGINS, BUST, EXPANSION = M.ORIGINS, M.BUST, M.EXPANSION


def _check_ref() -> None:
    ref = json.loads((ROOT / "validation/experiments/e141/result.json").read_text())["inputs"]
    for f in ["bt_prod.json", "hr_prod.json", "drift_E141.json", "retro.json"]:
        if sha256_of(REF / f) != ref[f]:
            raise SystemExit(f"{REF / f}: not the file E-141 scored (regenerate with pipeline.e141_mom_drift)")


def permute_drifts(by_origin: dict[str, dict[str, float]], seed: int) -> dict[str, dict[str, float]]:
    """Each start year's state drifts (every county of a state carries its state's g) permuted across states by a seeded
    derangement (Sattolo's algorithm: one cycle, so no state keeps its own drift)."""
    rng = random.Random(seed)
    out = {}
    for o in sorted(by_origin, key=int):
        g_state = {c[:2]: g for c, g in by_origin[o].items()}
        states = sorted(g_state)
        perm = states[:]
        for i in range(len(perm) - 1, 0, -1):  # Sattolo's algorithm: a seeded derangement, no state keeps its own drift
            j = rng.randrange(i)
            perm[i], perm[j] = perm[j], perm[i]
        mp = {s: g_state[p] for s, p in zip(states, perm)}
        out[o] = {c: mp[c[:2]] for c in by_origin[o]}
        ASSIGN[o] = dict(zip(states, perm))
    return out


ASSIGN: dict[str, dict[str, str]] = {}


def cmd_build() -> None:
    _check_ref()
    d = json.loads((REF / "drift_E141.json").read_text())["by_origin"]
    out = permute_drifts(d, PERM_SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "drift_placebo.json").write_text(json.dumps({"by_origin": out, "assignment": ASSIGN}))
    print("placebo drift written for", len(out), "start years")


def cmd_score() -> None:
    M.backtest(ORIGINS, "outputs/noise_placebo/bt_placebo.json", "outputs/noise_placebo/hr_placebo.json", OUT / "drift_placebo.json", True)


K_DONORS = 10


def donors(case_id: str, others: list[str]) -> list[str]:
    """K seeded donor states for a case (seed f"{PERM_SEED}|{case_id}"), without replacement."""
    return random.Random(f"{PERM_SEED}|{case_id}").sample(others, min(K_DONORS, len(others)))


def _retro_run(case_id: str, label: str, g: float | None) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    case = load_case(case_id)
    s, _ = E.case_origin(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if g is not None:
        df = OUT / f"drift_case_{case_id}_{label}.json"
        df.write_text(json.dumps({"all": {c: g for c in M.state_counties(s, ROOT / f"data/asof/{case_id}")}}))
        cmd += ["--baseline-cycle-drift", str(df.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "label": label, "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def _jobs() -> list[tuple[str, str, float | None, str | None]]:
    import datetime as dt
    from pipeline.retrocast import load_case
    jobs = []
    for case_id in E.CASES:
        jobs.append((case_id, "C0", None, None))
        s, o = E.case_origin(case_id)
        public = dt.date.fromisoformat(load_case(case_id)["as_of_date"]) >= dt.date(o + 1, 6, 1)
        f = M.fit(M.state_rows(), o - M.H, s)
        others = sorted(t for t in {r["s"] for r in M.state_rows()} if t != s and M.x_of(o, t) is not None)
        for k, donor in enumerate(donors(case_id, others)):
            g = round(f["beta"] * (M.x_of(o, donor) - f["xbar"]), 6) if public else 0.0
            jobs.append((case_id, f"placebo{k}", g, donor))
    return jobs


def cmd_retro() -> None:
    jobs = _jobs()
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: {**_retro_run(j[0], j[1], j[2]), "donor_state": j[3]}, jobs))
    (OUT / "retro_placebo.json").write_text(json.dumps(res, indent=1))


def _boot_median_change(pairs: dict[str, list[tuple[float, float]]]) -> float:
    states = sorted(pairs)
    rng = random.Random(BOOT_SEED)
    out = []
    for _ in range(REPS):
        ps = [p for s in (rng.choice(states) for _ in states) for p in pairs[s]]
        out.append(st.median(c for _, c in ps) - st.median(p for p, _ in ps))
    return st.pstdev(out)


def _cov_change_se(hp: dict, hc: dict, level: str, L: float) -> float:
    i = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9].index(L)
    S, n = {}, {}
    for o in ORIGINS:
        cp, cc = hp["cells"].get(f"{level}|total|origin={o}"), hc["cells"].get(f"{level}|total|origin={o}")
        if not cp:
            continue
        if not cc or set(cc["clusters"]) != set(cp["clusters"]):
            raise SystemExit(f"{level} origin {o}: placebo cell missing or with other states")
        for s, v in cp["clusters"].items():
            w = cc["clusters"][s]
            if w[0] != v[0]:
                raise SystemExit(f"{level} origin {o}: cell sizes differ")
            S[s] = S.get(s, 0) + w[1 + i] - v[1 + i]
            n[s] = n.get(s, 0) + v[0]
    N, G = sum(n.values()), len(n)
    D = sum(S.values()) / N
    return math.sqrt(G / (G - 1) * sum((S[s] - n[s] * D) ** 2 for s in n)) / N


def cmd_measure() -> None:
    _check_ref()
    load = lambda p: json.loads(p.read_text())
    le = E.le
    P = {(r["o"], r["g"]): r for r in load(REF / "bt_prod.json")["rows"] if r["o"] in ORIGINS}
    C = {(r["o"], r["g"]): r for r in load(OUT / "bt_placebo.json")["rows"] if r["o"] in ORIGINS}
    if set(P) != set(C):
        raise SystemExit("production and placebo county rows differ")
    keys = sorted(P)
    hp, hc = load(REF / "hr_prod.json"), load(OUT / "hr_placebo.json")

    def pairs(keep):
        by: dict[str, list] = {}
        for k in keys:
            r = P[k]
            if keep(r):
                by.setdefault(r["s"], []).append((le(r["a"], r["m"]), le(C[k]["a"], C[k]["m"])))
        return by
    cells = {"pooled": lambda r: True, "bust_2005_2009": lambda r: r["o"] in BUST, "expansion_2010_2019": lambda r: r["o"] in EXPANSION,
             **{f"type_{t}": (lambda t: lambda r: r["t"] == t)(t) for t in E.TYPES}}
    county = {f"bias_{k}": round(_boot_median_change(pairs(f)), 4) for k, f in cells.items()}
    d = [abs(le(C[k]["a"], C[k]["m"])) - abs(le(P[k]["a"], P[k]["m"])) for k in keys]
    county["mae"] = round(E.clustered(d, [P[k]["s"] for k in keys])[1], 4)
    bk = [k for k in keys if k[0] in BUST]
    county["downturn_mae"] = round(E.clustered([abs(le(C[k]["a"], C[k]["m"])) - abs(le(P[k]["a"], P[k]["m"])) for k in bk], [P[k]["s"] for k in bk])[1], 4)
    for L in (0.8, 0.5):
        county[f"coverage_{int(L * 100)}"] = round(_cov_change_se(hp, hc, "county", L), 4)
    cols = ["o", "s", "a", "p10", "m", "p90"]
    sp = {(r[0], r[1]): dict(zip(cols, r)) for r in hp["state_rows"] if r[0] in ORIGINS}
    sc = {(r[0], r[1]): dict(zip(cols, r)) for r in hc["state_rows"] if r[0] in ORIGINS}
    if set(sp) != set(sc):
        raise SystemExit("production and placebo state rows differ")
    sk = sorted(sp)
    state = {"mae": round(E.clustered([abs(le(sc[k]["a"], sc[k]["m"])) - abs(le(sp[k]["a"], sp[k]["m"])) for k in sk], [k[1] for k in sk])[1], 4)}
    by: dict[str, list] = {}
    for k in sk:
        by.setdefault(k[1], []).append((le(sp[k]["a"], sp[k]["m"]), le(sc[k]["a"], sc[k]["m"])))
    state["bias_pooled"] = round(_boot_median_change(by), 4)
    for L in (0.8, 0.5):
        state[f"coverage_{int(L * 100)}"] = round(_cov_change_se(hp, hc, "state", L), 4)
    from pipeline.retrocast import load_case
    rp = load(OUT / "retro_placebo.json")
    c0 = {r["case"]: r for r in rp if r["label"] == "C0"}  # C0 re-run at this commit, next to the placebo runs
    c0_ref = {r["case"]: r for r in load(REF / "retro.json") if r["candidate"] == "C0"}
    c0_same = all(abs(c0[k]["is_over_actual"] - c0_ref[k]["is_over_actual"]) < 1e-9 for k in E.CASES)
    mean_change = {k: st.mean(r["is_over_actual"] for r in rp if r["case"] == k and r["label"] != "C0") - c0[k]["is_over_actual"] for k in E.CASES}
    retro = round(E.clustered([mean_change[k] for k in E.CASES], [load_case(k)["state"] for k in E.CASES])[1], 4)
    asg = load(OUT / "drift_placebo.json")["assignment"]  # {start year: {state: donor state}} (state codes only)
    self_assigned = sum(1 for m in asg.values() for a, b in m.items() if a == b)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    doc = {"rule": "Standing gate rule (coordinator, 2026-10-18, routine; TUNING-PROGRAM gate style): every 'no worse' tolerance = one "
                   "state-clustered SE of the paired change in a no-signal placebo pair, measured once per metric at county and state level, "
                   "and cited in every pre-registration. Floors for counts (2% or 2 homes) still apply.",
           "placebo": "production vs production plus a null signal through the same drift path: E-141's state drifts permuted across states "
                      "within each start year; retrocasts get the E-141 production-setting drift from a random other state's signal",
           "basis": "start years 2005-2019, production at c048515 (E-117 baseline), same draws, seeds and LOO widths; E-141 files SHA-256-checked",
           "seeds": {"permutation": PERM_SEED, "permutation_method": "Sattolo derangement per start year (no state keeps its own drift)",
                     "bootstrap": BOOT_SEED, "bootstrap_resamples": REPS, "retro_donors": f"K = {K_DONORS} per case, random.Random(f'{PERM_SEED}|<case id>').sample"},
           "commit": commit, "retro_C0_rerun_matches_E141_C0": c0_same, "self_assigned_state_years": self_assigned,
           "weak": ["retrocasts_is_over_actual: six cases in five state clusters (about 4 degrees of freedom); keep N4's 1.05 x C0 ratio test as a floor"],
           "scope": "valid for candidates on the shared state-drift path with drifts of E-141's size; other mechanisms (county drifts, larger drifts, non-drift changes) need their own placebo before registration",
           "rows": len(keys), "state_rows": len(sk),
           "inputs": {**{f"outputs/e141/{f}": sha256_of(REF / f) for f in ["bt_prod.json", "hr_prod.json", "drift_E141.json", "retro.json"]},
                      **{f"outputs/noise_placebo/{f}": sha256_of(OUT / f) for f in ["bt_placebo.json", "hr_placebo.json", "drift_placebo.json", "retro_placebo.json"]}},
           "tolerances": {"county": county, "state": state, "retrocasts_is_over_actual": retro}}
    TOL.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc["tolerances"], indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"build": cmd_build, "score": cmd_score, "retro": cmd_retro, "measure": cmd_measure}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
