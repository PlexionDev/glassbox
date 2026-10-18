"""E-130 (D-163) damped price-to-cost retest and E-131 (D-164) asymmetry test (Paul, 2026-10-18), each pre-registered
with this code before any result. E-130 FOLLOWS A FAILED VERSION: E-121 (D-155) was rejected under the same gates.

Common: the E-121 signal x per county and start year, unchanged (validation/experiments/e121/signal.json: log FHFA
        all-transactions index minus log BPS 1-unit valuation per unit at year o - 1, against its 15-year mean; metro
        division or MSA pooled toward the state by lam = N/(N + 500); method and vintages in pipeline/e121_price_cost.py).
        Response, as E-121: each county's draws x exp(g s), g an annual log drift, s = years since the last data year,
        on top of the production baseline (E-117 anchor), through cli/baseline-backtest.ts --cycle-drift and cli/run.ts
        --baseline-cycle-drift. Production rows (start years 2005-2019, --annual-rows) give each county-row's absolute log
        error at every candidate drift (approximation as E-121: m x year-weighted exp(g h)); scoring RUNS the candidate.
        Folds as E-121: a scored state S at start year o is fitted on the other states at start years whose outcome
        windows do not overlap o (|o' - o| >= 5). Beta grid WIDENED (E-121's fitted beta reached its -0.50 edge):
        -1.50..+1.50 step 0.01; ties to smaller |beta|.
E-130:  g = c x beta x, beta fitted on the fold as E-121 (widened grid), c the shrinkage toward 0 in {0, 0.1, ..., 1.0},
        fitted by NESTED leave-state-out inside the fold: for each training state s', beta is refitted without S and
        s' (same start years) and c x beta (snapped to the 0.01 grid) is scored on s''s rows; c minimises the pooled
        held-out absolute error over all s' (ties to the smaller c). Production: beta on all states and start years
        2005-2019, c by leave-one-state-out on the same rows.
E-131:  separate coefficients by regime: g = beta_r x, r = contracting if the county's STATE permits fell over the two
        years to the last data year, log((P_o + 1)/(P_{o-2} + 1)) < 0 (BPS total units, counties with records in both
        years, sealed county-years dropped and guarded), else expanding. As published at the forecast date: no
        look-ahead. beta_r fitted on the fold's rows of regime r; partial pooling (D-136) toward the fold's single
        beta (both regimes): beta_r* = (n_r beta_r + 2000 beta_pool) / (n_r + 2000), n_r the fold's county-rows in r.
        Production: the same on all states and start years 2005-2019.
Gates:  E-121's registered rule unchanged (T1-T4, N1-N5; pipeline.e121_price_cost.evaluate), each candidate ALONE
        against production; rule text in the E-130 and E-131 entries of validation/experiments.json.
Output: validation/experiments/{e130,e131}/{fits,result,humming_compare}.json; runs under outputs/e130/ (git-ignored).
Usage:  uv run python -m pipeline.e130_cycle_retest rows                 # production back-test rows 2005-2019
        uv run python -m pipeline.e130_cycle_retest fit e130|e131
        uv run python -m pipeline.e130_cycle_retest score e130|e131
        uv run python -m pipeline.e130_cycle_retest retro e130|e131      # (C0 runs once, shared)
        uv run python -m pipeline.e130_cycle_retest headlines e130|e131  # PA and NH only
        uv run python -m pipeline.e130_cycle_retest gates e130|e131
        uv run python -m pipeline.e130_cycle_retest humming e130|e131    # shadow-tree humming after
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline import e121_price_cost as E
from pipeline.sealed import assert_unsealed_years, drop_sealed

ROOT = E.ROOT
OUT = ROOT / "outputs/e130"
VALS = {"e130": ROOT / "validation/experiments/e130", "e131": ROOT / "validation/experiments/e131"}
IDS = {"e130": ("E-130", "D-163"), "e131": ("E-131", "D-164")}
SIGNAL = ROOT / "validation/experiments/e121/signal.json"
GRID = [round(-1.5 + 0.01 * i, 2) for i in range(301)]
C_GRID = [round(0.1 * i, 1) for i in range(11)]
N0 = 2000
ORIGINS = E.ORIGINS
HEAD_STATES = ["42", "33"]  # PA and NH only (no-inspection rule: never WA, NC, MI, MT production outputs)


def gi(b: float) -> int:
    """Index of the grid point nearest b (clipped to the grid)."""
    return max(0, min(len(GRID) - 1, round((b - GRID[0]) / 0.01)))


def signals() -> dict[str, dict[str, float]]:
    return {o: v["county"] for o, v in json.loads(SIGNAL.read_text())["by_origin"].items()}


# ---------------------------------------------------------------- regime (E-131)


def regimes(origins: list[int]) -> dict[str, dict[str, str]]:
    """{origin: {state: 'contracting'|'expanding'}} from BPS total units, years o and o-2, fixed composition."""
    cols = ["geoid", "state_fips", "year", "units_total"]
    main = pl.read_parquet(ROOT / E.PERMITS, columns=cols).with_columns(pl.col("year").cast(pl.Int64))
    early = pl.read_parquet(ROOT / E.EP, columns=cols).with_columns(pl.col("year").cast(pl.Int64)).filter(pl.col("year") < main["year"].min())
    df = drop_sealed(pl.concat([early, main])).filter(pl.col("units_total").is_not_null())
    out: dict[str, dict[str, str]] = {}
    for o in origins:
        sub = df.filter(pl.col("year").is_in([o, o - 2]))
        both = sub.group_by("geoid").agg(pl.len().alias("n")).filter(pl.col("n") == 2)["geoid"].to_list()
        for g in both:
            assert_unsealed_years(g, [o - 2, o], f"E-131 regime {o}")
        sums = sub.filter(pl.col("geoid").is_in(both)).group_by(["state_fips", "year"]).agg(pl.col("units_total").sum())
        d: dict[str, dict[int, float]] = {}
        for s, y, u in sums.iter_rows():
            d.setdefault(s, {})[y] = float(u)
        out[str(o)] = {s: ("contracting" if math.log((v[o] + 1) / (v[o - 2] + 1)) < 0 else "expanding") for s, v in d.items() if o in v and o - 2 in v}
    return out


# ---------------------------------------------------------------- tables and fits


def table(rows: list[dict], xs: dict, reg: dict | None = None) -> dict:
    """{(state, origin, regime): [abs-error sums at every GRID beta, n]} (regime 'all' when reg is None)."""
    tab: dict[tuple, list] = {}
    for r in rows:
        x = xs[str(r["o"])].get(r["g"], 0.0)
        k = reg[str(r["o"])].get(r["s"], "expanding") if reg else "all"
        cell = tab.setdefault((r["s"], r["o"], k), [[0.0] * len(GRID), 0])
        for i, b in enumerate(GRID):
            cell[0][i] += abs(E.le(r["a"], E.cand_median(r["m"], r["ym"], b * x)))
        cell[1] += 1
    return tab


def by_state(tab: dict, origins: list[int], regime: str | None = None) -> dict[str, list]:
    """Per state: [sums over GRID, n] over the given start years (and regime, if given)."""
    out: dict[str, list] = {}
    for (s, o, k), (sums, n) in tab.items():
        if o in origins and (regime is None or k == regime):
            a = out.setdefault(s, [[0.0] * len(GRID), 0])
            for i, v in enumerate(sums):
                a[0][i] += v
            a[1] += n
    return out


_TOTALS: dict[int, tuple[list[float], int]] = {}


def argmin_beta(A: dict[str, list], excl: set[str]) -> tuple[float, int]:
    """Best GRID beta on all states of A except excl; (beta, rows). No rows: (0, 0). Totals cached per A."""
    if id(A) not in _TOTALS:
        tot, n = [0.0] * len(GRID), 0
        for sums, k in A.values():
            n += k
            for i, v in enumerate(sums):
                tot[i] += v
        _TOTALS[id(A)] = (tot, n)
    tot, n = list(_TOTALS[id(A)][0]), _TOTALS[id(A)][1]
    for s in excl:
        if s in A:
            n -= A[s][1]
            for i, v in enumerate(A[s][0]):
                tot[i] -= v
    if n == 0:
        return 0.0, 0
    i = min(range(len(GRID)), key=lambda i: (round(tot[i] / n, 10), abs(GRID[i]), GRID[i]))
    return GRID[i], n


def fit_e130_fold(A: dict[str, list], held: set[str]) -> dict:
    beta, n = argmin_beta(A, held)
    loss = [0.0] * len(C_GRID)
    for s2 in A:
        if s2 in held or A[s2][1] == 0:
            continue
        b_in, _ = argmin_beta(A, held | {s2})
        for j, c in enumerate(C_GRID):
            loss[j] += A[s2][0][gi(c * b_in)]
    j = min(range(len(C_GRID)), key=lambda j: (round(loss[j], 6), C_GRID[j]))
    return {"beta": beta, "c": C_GRID[j], "beta_used": GRID[gi(C_GRID[j] * beta)], "n": n}


def fit_e131_fold(A: dict[str, list], Ar: dict[str, dict[str, list]], held: set[str]) -> dict:
    b_pool, _ = argmin_beta(A, held)
    out = {"beta_pool": b_pool}
    for r in ["expanding", "contracting"]:
        b, n = argmin_beta(Ar[r], held)
        out[r] = {"own": b, "n": n, "pooled": round((n * b + N0 * b_pool) / (n + N0), 4)}
    return out


def cmd_rows() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    E.backtest(ORIGINS, OUT / "bt_prod.json", extra=["--humming-rows", "outputs/e130/hr_prod.json"])


def cmd_fit(exp: str) -> None:
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    xs = signals()
    states = sorted({r["s"] for r in rows})
    folds, drift = {}, {}
    reg = regimes(sorted(set(ORIGINS) | {E.case_origin(c)[1] for c in E.CASES} | {2025})) if exp == "e131" else None
    tab = table(rows, xs, reg)
    for o in ORIGINS + ["all"]:
        fs = ORIGINS if o == "all" else E.fit_sets(o)
        _TOTALS.clear()  # the cache is keyed by id(); every fold's tables stay alive until the next clear
        A = by_state(tab, fs)
        Ar = {r: by_state(tab, fs, r) for r in ["expanding", "contracting"]} if exp == "e131" else None
        f, d = {}, {}
        for s in (["*"] if o == "all" else states):
            held = set() if s == "*" else {s}
            f[s] = fit_e130_fold(A, held) if exp == "e130" else fit_e131_fold(A, Ar, held)
            if o == "all":
                continue
            for g, x in xs[str(o)].items():
                if g[:2] == s:
                    b = f[s]["beta_used"] if exp == "e130" else f[s][reg[str(o)].get(s, "expanding")]["pooled"]
                    d[g] = round(b * x, 6)
        folds[str(o)] = {"fit_origins": fs, "by_held_out_state": f}
        if o != "all":
            drift[str(o)] = d
    VALS[exp].mkdir(parents=True, exist_ok=True)
    doc = {"description": f"{IDS[exp][0]} fitted settings per scored start year and held-out state ('all' = production: every state, start years 2005-2019)",
           "beta_grid": [GRID[0], GRID[-1], 0.01], **({"c_grid": C_GRID} if exp == "e130" else {"regime_rule": "contracting if state BPS total units fell over the two years to the last data year", "pooling_n0": N0, "regimes": reg}),
           "signal_file": str(SIGNAL.relative_to(ROOT)), "signal_sha256": hashlib.sha256(SIGNAL.read_bytes()).hexdigest(), "folds": folds}
    (VALS[exp] / "fits.json").write_text(json.dumps(doc, indent=1) + "\n")
    (OUT / f"drift_{exp}.json").write_text(json.dumps({"by_origin": drift}))
    print(json.dumps(folds["all"]["by_held_out_state"]["*"]))


def cmd_score(exp: str) -> None:
    drift = OUT / f"drift_{exp}.json"
    rel = str(drift.relative_to(ROOT))
    jobs = [lambda: E.backtest(ORIGINS, OUT / f"bt_{exp}.json", drift, ["--humming-rows", f"outputs/e130/hr_{exp}.json"]),
            lambda: subprocess.run(["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E.E058)), "--early-permits", E.EP, "--exclude-sealed",
                                    "--calibrate-from", E.CAL, "--loo", "--rows", "no", "--out", f"outputs/e130/bench_{exp}.json",
                                    "--humming-rows", f"outputs/e130/bench_hr_{exp}.json", "--cycle-drift", rel], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


def production_drift(exp: str, origin: int) -> dict[str, float]:
    fits = json.loads((VALS[exp] / "fits.json").read_text())
    f = fits["folds"]["all"]["by_held_out_state"]["*"]
    xs = signals()[str(origin)]
    if exp == "e130":
        return {g: round(f["beta_used"] * x, 6) for g, x in xs.items()}
    reg = regimes([origin])[str(origin)]  # recomputed (fits.json masks the WA, NC, MI and MT labels)
    return {g: round(f[reg.get(g[:2], "expanding")]["pooled"] * x, 6) for g, x in xs.items()}


def retro_one(case_id: str, label: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if label != "C0":
        f = OUT / f"drift_case_{label}_{case_id}.json"
        f.write_text(json.dumps({"all": production_drift(label, E.case_origin(case_id)[1])}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "candidate": label, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro(exp: str) -> None:
    labels = ([] if (OUT / "retro_C0.json").exists() else ["C0"]) + [exp]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in labels for c in E.CASES]))
    for n in labels:
        (OUT / f"retro_{n}.json").write_text(json.dumps([r for r in res if r["candidate"] == n], indent=1))


def cmd_headlines(exp: str) -> None:
    f = OUT / f"drift_production_{exp}.json"
    f.write_text(json.dumps({"all": production_drift(exp, 2025)}))

    def one(j):
        name, s = j
        if name == "before" and (OUT / f"headline_before/run_{s}.json").exists():
            return
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e130/headline_{name}"]
        if name != "before":
            cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr[-2000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", exp] for s in HEAD_STATES]))


def cmd_gates(exp: str) -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    retro = load("retro_C0.json") + [{**r, "candidate": E.NAME} for r in load(f"retro_{exp}.json")]
    res = E.evaluate(load("bt_prod.json"), load(f"bt_{exp}.json"), load("hr_prod.json"), load(f"hr_{exp}.json"), retro)
    res["retrocasts"][exp] = res["retrocasts"].pop(E.NAME)
    res["retrocasts"]["mean_is_over_actual"][exp] = res["retrocasts"]["mean_is_over_actual"].pop(E.NAME)
    heads = {}
    for n in ["before", exp]:
        for s in HEAD_STATES:
            run = load(f"headline_{n}/run_{s}.json")
            b = run["baseline"]["five_year_total"]
            heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")}}
    fits = json.loads((VALS[exp] / "fits.json").read_text())
    doc = {"id": IDS[exp][0], "decision_record": IDS[exp][1], "follows_failed_version": "E-121 (D-155)" if exp == "e130" else None,
           "production_settings": fits["folds"]["all"]["by_held_out_state"]["*"], **res, "headlines_pa_nh_five_year": heads}
    doc["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (VALS[exp] / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change", "production_settings"]}, indent=1))
    print(json.dumps(doc["retrocasts"]["mean_is_over_actual"]), json.dumps(heads))
    print(doc["decision"])


def cmd_humming(exp: str) -> None:
    """`make humming` in a shadow tree whose E-058 benchmark table and humming rows come from the candidate."""
    sh = OUT / f"shadow_{exp}"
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
    shutil.copy(OUT / f"bench_{exp}.json", sh / "validation/baseline_benchmarks.json")
    shutil.copy(OUT / f"bench_hr_{exp}.json", sh / "validation/baseline_humming_rows.json")
    after = OUT / f"humming_after_{exp}"
    subprocess.run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], cwd=sh, check=True, stdout=subprocess.DEVNULL)

    def lines(h):
        c = h.get("criteria", h)
        c = c if isinstance(c, list) else list(c.values())
        return {str(x.get("id", x.get("number"))): {"status": x.get("status"), "summary": x.get("summary", x.get("line"))} for x in c}
    doc = {"description": f"{IDS[exp][0]} humming scorecard: before = committed validation/humming.json (make humming on the branch); after = the same report in a shadow tree whose E-058 benchmark table and humming rows come from the candidate (--cycle-drift); the cycle-bias rows (E-108b) are not re-run for the candidate. Reported only.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VALS[exp] / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:200])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["rows", "fit", "score", "retro", "headlines", "gates", "humming"])
    ap.add_argument("exp", nargs="?", choices=["e130", "e131"])
    a = ap.parse_args()
    if a.cmd == "rows":
        cmd_rows()
    else:
        if not a.exp:
            raise SystemExit("give e130 or e131")
        {"fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates, "humming": cmd_humming}[a.cmd](a.exp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
