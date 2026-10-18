"""E-123 (D-160): lagged state rental vacancy, as published, as a baseline cycle driver (Paul, 2026-10-17).

What:   fetch    downloads Census HVS Annual Statistics Table 3 (rental vacancy rates by state) from every annual report
                 2005-2025 (adapters/national/census_hvs_state_rvr_asof.py) into data/raw_asof/e123/ (git-ignored;
                 cached), logging URL, bytes, SHA-256 and the file's own saved date.
        build    writes validation/experiments/e123/signal.json (and outputs/e123/signal.json): for every back-test start
                 year 2005-2019 (information date 1 June of the year after, when that year's county permits are public,
                 pipeline/retrocast.py SERIES), every tuning retrocast (its as-of date) and today (headline runs), each
                 state's rental vacancy gap from the one annual report public then:
                     x = mean(rate(Y-1), rate(Y)) - mean(rate(Y-14) ... rate(Y)),  Y = the report's last year,
                 in percentage points (above its own 15-year mean = slack rental market); and
                 validation/experiments/e123/provenance.json, plus a revision check (each report's figures vs the next).
        score    production back-test rows (start years 2005-2019), then (after fit) the candidate's.
        fit      the coefficient out of sample (see the E-123 registration).
        retro / headlines / humming / gates  (registered; see the entry in validation/experiments.json).
Mechanism (one, everywhere; D-136): production (E-117 anchor) plus an annual log drift g_s = beta_r* x x_s on every
        county and city series of state s (the E-105 anchor drift keyed by state, `drift_state`, as E-122): every county
        of a state moves by the same factor, so county shares within the state are kept. Partial pooling: beta by Census
        region pooled toward the national beta, beta_r* = (n_r beta_r + 2000 beta) / (n_r + 2000).
ACS:    not used. Its 1-year state rental vacancy for year Y is released in September of Y + 1, after the information
        date (1 June Y + 1), so at each start year it is one year staler than HVS; it starts in 2005, so no state has a
        15-year own mean before 2019; and the keyless route to it is the Census API, which the repo rules bar.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import shutil
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from adapters.national import census_hvs_state_rvr_asof as hvs
from pipeline.e122_migration import (BUST, E058, EXPANSION, REGION, RETRO, STATES, TYPES, bias_change, clustered,
                                     coverage, drift_factor, le, paired_mae, state_rows, summary)
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/e123"
OUT = ROOT / "outputs/e123"
VAL = ROOT / "validation/experiments/e123"
START_YEARS = list(range(2005, 2020))
PRODUCTION_DATE = dt.date(2026, 10, 17)
PERMITS_PUBLIC_MONTH = 6  # pipeline/retrocast.py SERIES["permits_county_annual"]
MEAN_YEARS = 15
H = 5
BETA_GRID = [round(-0.15 + 0.0025 * i, 4) for i in range(101)]  # -0.15 ... +0.10 per percentage point
N0 = 2000
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
NAME = "E123"
SEED = 123


def info_date(start_year: int) -> dt.date:
    return dt.date(start_year + 1, PERMITS_PUBLIC_MONTH, 1)


def _log() -> list[dict]:
    return json.loads((RAW / "fetch_log.json").read_text())


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    old = {r["file"]: r for r in (_log() if (RAW / "fetch_log.json").exists() else [])}
    log = []
    for v in hvs.VINTAGES:
        name = hvs.file_name(v)
        dest = RAW / name
        if dest.exists() and name in old and old[name]["sha256"] == sha256_of(dest):
            r = old[name]
        else:
            r = {"report": v, "file": name, **download(hvs.url(v), dest), "accessed": dt.date.today().isoformat()}
        saved, source = hvs.file_date(dest), hvs.clean(RAW, v)["source_date"]
        r["file_saved"] = saved.isoformat() if saved else None
        r["source_date"] = source.isoformat() if source else None
        r["public_from"] = hvs.public_date(v, saved, source).isoformat()
        log.append(r)
    (RAW / "fetch_log.json").write_text(json.dumps(log, indent=1))
    print(f"{len(log)} files")


def reports() -> tuple[dict[int, dict], dict[int, dt.date], list[dict]]:
    log = _log()
    for r in log:  # cached files must still match what was logged
        if sha256_of(RAW / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: SHA-256 changed since fetch")
    tabs = {r["report"]: hvs.clean(RAW, r["report"]) for r in log}
    pub = {r["report"]: dt.date.fromisoformat(r["public_from"]) for r in log}
    return tabs, pub, log


def report_as_of(d: dt.date, pub: dict[int, dt.date]) -> int:
    ok = [v for v, p in pub.items() if p <= d]
    if not ok:
        raise ValueError(f"no HVS annual report public by {d}")
    return max(ok)


def gaps(tab: dict) -> dict[str, dict]:
    y = tab["last_year"]
    out = {}
    for s in STATES:
        r = tab["rates"][s]
        lvl = (r[y - 1] + r[y]) / 2
        mean = sum(r[t] for t in range(y - MEAN_YEARS + 1, y + 1)) / MEAN_YEARS
        out[s] = {"x": round(lvl - mean, 4), "rate_last": r[y], "rate_two_year": round(lvl, 3), "own_mean_15y": round(mean, 3)}
    return out


def cmd_build() -> None:
    tabs, pub, log = reports()

    def at(d: dt.date) -> dict:
        v = report_as_of(d, pub)
        return {"information_date": d.isoformat(), "report": v, "report_public_from": pub[v].isoformat(),
                "last_year": tabs[v]["last_year"], "states": gaps(tabs[v])}

    sig = {"description": "E-123 state rental vacancy gap as published on each information date: x = mean of the report's last two "
                          "annual rates minus the mean of its last 15 (percentage points; Census HVS Annual Statistics Table 3)",
           "start_years": {str(o): at(info_date(o)) for o in START_YEARS},
           "retrocasts": {c: at(dt.date.fromisoformat(d)) for c, d in RETRO.items()},
           f"as_of_{PRODUCTION_DATE.isoformat().replace('-', '_')}": at(PRODUCTION_DATE)}
    # revision check: every year a report shares with the next report (reported; the input never mixes reports)
    rev = []
    for v in hvs.VINTAGES[:-1]:
        a, b = tabs[v]["rates"], tabs[v + 1]["rates"]
        d = [abs(a[s][y] - b[s][y]) for s in STATES for y in range(1986, v + 1)]
        last = [abs(a[s][v] - b[s][v]) for s in STATES]
        rev.append({"report": v, "next": v + 1, "values": len(d), "changed": sum(x > 1e-9 for x in d), "max_abs_change": round(max(d), 3),
                    "last_year_changed": sum(x > 1e-9 for x in last)})
    sig["revisions_report_vs_next"] = rev
    sig["revised_columns_by_report"] = {str(v): tabs[v]["revised_years"] for v in hvs.VINTAGES}
    OUT.mkdir(parents=True, exist_ok=True)
    VAL.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(sig, indent=1) + "\n"
    (OUT / "signal.json").write_text(txt)
    (VAL / "signal.json").write_text(txt)
    prov = {"description": "E-123 raw files (data/raw_asof/e123/, git-ignored; re-fetch with `uv run python -m pipeline.e123_rental_vacancy fetch`)",
            "terms": {"census_hvs_annual": "U.S. Census Bureau, CPS/Housing Vacancy Survey Annual Statistics: public domain (17 U.S.C. 105), keyless; "
                                           "https://www.census.gov/about/policies/open-gov/open-data.html"},
            "public_rule": "a report counts as public from the later of 1 June of the year after its last year and the 1st of the month after the file's own saved date (xls Last Saved, xlsx dcterms:modified; text files carry none) and after its footnoted release date (reports 2017 on)",
            "files": log}
    (VAL / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    for o, x in sig["start_years"].items():
        xs = [v["x"] for v in x["states"].values()]
        print(o, x["report"], x["report_public_from"], "median gap", round(st.median(xs), 2))
    print("revisions:", [(r["report"], r["changed"], r["max_abs_change"]) for r in rev])


# ---------------------------------------------------------------------------------------------------------------------
# Experiment (registered before any result; rule in the E-123 entry of validation/experiments.json)
# ---------------------------------------------------------------------------------------------------------------------


def _yaml_anchor() -> dict:
    import yaml
    ps = {q["id"]: q["value"] for q in yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"]}
    if "anchor_weight" not in ps:
        raise SystemExit("assumptions/baseline.yaml has no anchor_weight: E-123 is registered against the production baseline with E-117")
    return {"weight": ps["anchor_weight"], "pooling_k": ps.get("anchor_pooling_k", 0), "place_weight": ps.get("anchor_weight_place")}


def backtest(origins: list[int], name: str, anchor: Path | None, bench: bool = False) -> None:
    if bench:  # the E-058 benchmark-table command (validation/baseline_benchmarks.json, baseline_humming_rows.json)
        cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), "--early-permits", EP, "--exclude-sealed",
               "--calibrate-from", CAL, "--loo", "--rows", "no", "--out", f"outputs/e123/bench_{name}.json",
               "--humming-rows", f"outputs/e123/bench_hr_{name}.json"]
    else:
        cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP,
               "--calibrate-from", CAL, "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3",
               "--out", f"outputs/e123/bt_{name}.json", "--humming-rows", f"outputs/e123/hr_{name}.json"]
    if anchor:
        cmd += ["--anchor", str(anchor.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def signal() -> dict:
    return json.loads((VAL / "signal.json").read_text())


def cell_sums(rows: list[dict], sig: dict) -> dict:
    """Sum of |log error| over each (start year, state) cell for every beta on the grid (production rows, 2005-2019)."""
    cells: dict = {}
    for r in rows:
        x = sig["start_years"][str(r["o"])]["states"][r["s"]]["x"]
        c = cells.setdefault((r["o"], r["s"]), [0.0] * len(BETA_GRID) + [0])
        for i, b in enumerate(BETA_GRID):
            c[i] += abs(le(r["a"], r["m"] * drift_factor(r["ym"], b * x)))
        c[-1] += 1
    return cells


def fit_beta(cells: dict, origins: list[int], exclude_state: str | None) -> dict:
    """National beta and regional betas (partially pooled) minimising pooled county MAE on the given cells."""
    def best(keys):
        n = sum(cells[k][-1] for k in keys)
        if n == 0:
            return None, 0
        tot = [sum(cells[k][i] for k in keys) for i in range(len(BETA_GRID))]
        order = sorted(range(len(BETA_GRID)), key=lambda i: (round(tot[i] / n, 12), abs(BETA_GRID[i])))  # ties: smaller |beta|
        return BETA_GRID[order[0]], n
    keys = [k for k in cells if k[0] in origins and k[1] != exclude_state]
    b, n = best(keys)
    by_r = {}
    for reg in sorted(set(REGION.values())):
        br, nr = best([k for k in keys if REGION[k[1]] == reg])
        by_r[reg] = {"own": br, "n": nr, "pooled": round((nr * (br if br is not None else 0) + N0 * b) / (nr + N0), 5)}
    return {"national": b, "n": n, "regions": by_r}


def cmd_fit() -> None:
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    sig = signal()
    cells = cell_sums(rows, sig)
    folds, files = {}, {}
    prodA = _yaml_anchor()
    for o in START_YEARS:
        fit_os = [x for x in START_YEARS if abs(x - o) >= H]
        per = {}
        for s in STATES:
            f = fit_beta(cells, fit_os, s)
            beta = f["regions"][REGION[s]]["pooled"]
            x = sig["start_years"][str(o)]["states"][s]["x"]
            per[s] = {"beta": beta, "national": f["national"], "x": x, "g": round(beta * x, 6)}
        folds[str(o)] = {"fit_start_years": fit_os, "states": per}
        files[str(o)] = {"weight": prodA["weight"], "pooling_k": prodA["pooling_k"], "drift_state": {s: v["g"] for s, v in per.items()}}
    allfit = fit_beta(cells, START_YEARS, None)
    loso = {s: fit_beta(cells, START_YEARS, s)["regions"][REGION[s]]["pooled"] for s in STATES}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({
        "description": "E-123 coefficients (annual log drift per percentage point of rental vacancy gap): per scored start year and state, fitted on start years 2005-2019 whose outcome windows do not overlap it, OTHER states only; regional beta pooled toward national: (n_r beta_r + N0 beta) / (n_r + N0)",
        "grid": [BETA_GRID[0], BETA_GRID[-1], 0.0025], "pooling_n0": N0, "regions": REGION,
        "all_start_years_all_states": allfit, "all_start_years_leave_state_out": loso, "by_start_year": folds}, indent=1) + "\n")
    (OUT / f"anchor_{NAME}.json").write_text(json.dumps({"by_origin": files}, indent=1))
    print(json.dumps({"all": allfit, "betas_by_start_year": {o: [min(v["beta"] for v in f["states"].values()), max(v["beta"] for v in f["states"].values())] for o, f in folds.items()}}, indent=1))


def cmd_score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "bt_prod.json").exists():
        backtest(START_YEARS, "prod", None)
    if (OUT / f"anchor_{NAME}.json").exists():
        backtest(START_YEARS, NAME, OUT / f"anchor_{NAME}.json")


def case_anchor(case_id: str, state: str, sig_states: dict, beta: float) -> Path:
    a = _yaml_anchor()
    f = {"all": {"weight": a["weight"], "pooling_k": a["pooling_k"], "drift_state": {state: round(beta * sig_states[state]["x"], 6)}}}
    if a["place_weight"] is not None:
        f["place"] = {"weight": a["place_weight"], "pooling_k": 0}
    p = OUT / f"anchor_case_{case_id}.json"
    p.write_text(json.dumps(f, indent=1))
    return p


def retro_one(case_id: str, name: str) -> dict:
    from pipeline.e105_anchor import SEALED_NEVER, actual
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in RETRO and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if name == NAME:
        fits = json.loads((VAL / "fits.json").read_text())
        s = case["state"]
        cmd += ["--baseline-anchor", str(case_anchor(case_id, s, signal()["retrocasts"][case_id]["states"], fits["all_start_years_leave_state_out"][s]).relative_to(ROOT))]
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
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in RETRO]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    fits = json.loads((VAL / "fits.json").read_text())
    sig = signal()[f"as_of_{PRODUCTION_DATE.isoformat().replace('-', '_')}"]["states"]

    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e123/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-anchor", str(case_anchor(f"headline_{s}", s, sig, fits["all_start_years_all_states"]["regions"][REGION[s]]["pooled"]).relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr[-3000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


def cmd_humming() -> None:
    """Humming before (make humming on this tree) and after (a shadow tree whose E-058 benchmark files come from the
    candidate's benchmark-table run); the cycle-bias rows (E-108b, start years 2005-2020) are not re-run."""
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda j: backtest(E058, *j, bench=True), [("prod", None), (NAME, OUT / f"anchor_{NAME}.json")]))
    # the production benchmark-table command must reproduce the committed files' headline figures
    want, got = json.loads((ROOT / "validation/baseline_benchmarks.json").read_text()), json.loads((OUT / "bench_prod.json").read_text())
    if json.dumps(want["all"], sort_keys=True) != json.dumps(got["all"], sort_keys=True):
        raise SystemExit("production benchmark-table run does not reproduce validation/baseline_benchmarks.json")
    hw, hg = json.loads((ROOT / "validation/baseline_humming_rows.json").read_text()), json.loads((OUT / "bench_hr_prod.json").read_text())
    if json.dumps([hw["cells"], hw["state_rows"]], sort_keys=True) != json.dumps([hg["cells"], hg["state_rows"]], sort_keys=True):
        raise SystemExit("production benchmark-table run does not reproduce validation/baseline_humming_rows.json")
    def run(cmd, cwd):
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"{' '.join(cmd)} failed\n{p.stderr[-3000:]}")
    run(["make", "humming", "HUMMING_DIR=outputs/e123/humming_before"], ROOT)
    sh = OUT / "shadow"
    if sh.exists():
        shutil.rmtree(sh)
    sh.mkdir(parents=True)
    try:
        for p in ROOT.iterdir():
            if p.name in ("validation", "pipeline", "outputs", ".git", ".venv"):
                continue
            (sh / p.name).symlink_to(p)
        shutil.copytree(ROOT / "pipeline", sh / "pipeline", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "validation", sh / "validation")
        shutil.copy(OUT / f"bench_{NAME}.json", sh / "validation/baseline_benchmarks.json")
        shutil.copy(OUT / f"bench_hr_{NAME}.json", sh / "validation/baseline_humming_rows.json")
        after = (OUT / "humming_after").resolve()
        after.mkdir(parents=True, exist_ok=True)
        run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], sh)
    finally:
        shutil.rmtree(sh, ignore_errors=True)
    pick = lambda f: {str(c["id"]): {"status": c["status"], "summary": c["summary"]} for c in json.loads(f.read_text())["criteria"]}
    doc = {"description": "E-123 humming scorecard: before = make humming on the branch (production, committed inputs); after = the same report in a shadow tree whose "
                          "validation/baseline_benchmarks.json and baseline_humming_rows.json come from the E-058 benchmark-table command with the candidate's "
                          "drift (outputs/e123/bench_E123.json); the cycle-bias rows (E-108b) were not re-run for the candidate. Reported only.",
           "before": pick(OUT / "humming_before/humming.json"), "after": pick(after / "humming.json")}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1) + "\n")
    for k in doc["before"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"])


def cmd_gates() -> None:
    load = lambda n: (json.loads((OUT / f"bt_{n}.json").read_text()), json.loads((OUT / f"hr_{n}.json").read_text()))
    (pb, ph), (cb, ch) = load("prod"), load(NAME)
    P, C = summary(pb, ph), summary(cb, ch)
    pr, cr = pb["rows"], cb["rows"]
    key = lambda r: (r["o"], r["g"])
    T = {
        "T1_pooled_bias_full_cycle": bias_change(pr, cr, lambda r: True, seed=SEED),
        "T2a_bias_bust_2005_2009": bias_change(pr, cr, lambda r: r["o"] in BUST, seed=SEED),
        "T2b_bias_expansion_2010_2019": bias_change(pr, cr, lambda r: r["o"] in EXPANSION, seed=SEED),
        "T3_county_skill_vs_last3": paired_mae(pr, cr, key, lambda r: le(r["a"], r["m"])),
        "T4_state_skill_vs_last1": paired_mae(state_rows(ph), state_rows(ch), lambda r: (r["o"], r["s"]), lambda r: le(r["a"], r["p50"])),
    }
    retro = json.loads((OUT / "retro.json").read_text())
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in RETRO), st.mean(c1[k]["is_over_actual"] for k in RETRO)
    left = [k for k in RETRO if c0[k]["inside_80"] and not c1[k]["inside_80"]]
    pd_ = {key(r): r for r in pr if r["o"] in BUST}
    dd = [(abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])), r["s"]) for r in cr if key(r) in pd_]
    dm, dse = clustered([x for x, _ in dd], [s for _, s in dd])
    cov_ok = lambda lev: all(abs(C[f"coverage_{lev}"][k] - float(k) / 100) <= abs(P[f"coverage_{lev}"][k] - float(k) / 100) + 0.02 for k in ("50", "80"))
    gates = {
        "T1_pooled_bias_reduced_by_more_than_1se": T["T1_pooled_bias_full_cycle"]["reduction"] > T["T1_pooled_bias_full_cycle"]["bootstrap_se"],
        "T2a_bust_bias_reduced_by_more_than_1se": T["T2a_bias_bust_2005_2009"]["reduction"] > T["T2a_bias_bust_2005_2009"]["bootstrap_se"],
        "T2b_expansion_bias_reduced_by_more_than_1se": T["T2b_bias_expansion_2010_2019"]["reduction"] > T["T2b_bias_expansion_2010_2019"]["bootstrap_se"],
        "T3_county_mae_gain_more_than_1se": T["T3_county_skill_vs_last3"]["production_minus_candidate"] > T["T3_county_skill_vs_last3"]["se_clustered_by_state"],
        "T4_statewide_mae_gain_more_than_1se": T["T4_state_skill_vs_last1"]["production_minus_candidate"] > T["T4_state_skill_vs_last1"]["se_clustered_by_state"],
        "N1_coverage_50_80_county_within_0_02": cov_ok("county"),
        "N2_coverage_50_80_statewide_within_0_02": cov_ok("state"),
        "N3_bias_by_type_no_worse_than_0_02": all(abs(C["bias_by_type"][t]) <= abs(P["bias_by_type"][t]) + 0.02 for t in TYPES),
        "N4_retrocasts_1_05x_and_none_leaves_range": is1 <= 1.05 * is0 and not left,
        "N5_downturn_mae_not_worse_than_0_05": dm <= 0.05,
    }
    heads = {}
    for n in ["before", NAME]:
        for s in ["42", "33"]:
            f = OUT / f"headline_{n}/run_{s}.json"
            if f.exists():
                run = json.loads(f.read_text())
                b = run["baseline"]["five_year_total"]
                heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")}}
    res = {"id": "E-123", "decision_record": "D-160",
           "candidate": "annual log drift g = beta_region* x lagged state rental vacancy gap (HVS as published), on top of production (E-117 anchor)",
           "production": P, "candidate_summary": C, "targets": T, "downturn_mae_change": {"mean": round(dm, 4), "se_clustered_by_state": round(dse, 4)},
           "retrocasts": {"C0": list(c0.values()), NAME: list(c1.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "headlines_pa_nh_five_year": heads, "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    res["inputs"] = {"commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
                     **{f.name: sha256_of(f) for f in [OUT / "bt_prod.json", OUT / f"bt_{NAME}.json", OUT / "hr_prod.json", OUT / f"hr_{NAME}.json", OUT / "retro.json", OUT / f"anchor_{NAME}.json"]}}
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"gates": gates, "targets": T, "P": {k: P[k] for k in P if k != "bias_by_start_year"}, "C": {k: C[k] for k in C if k != "bias_by_start_year"},
                      "retro": res["retrocasts"]["mean_is_over_actual"], "down": res["downturn_mae_change"], "heads": heads}, indent=1))
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build", "score", "fit", "retro", "headlines", "humming", "gates"])
    {"fetch": cmd_fetch, "build": cmd_build, "score": cmd_score, "fit": cmd_fit, "retro": cmd_retro, "headlines": cmd_headlines,
     "humming": cmd_humming, "gates": cmd_gates}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
