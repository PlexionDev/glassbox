"""E-126 (D-161): mortgage delinquency (CFPB Mortgage Performance Trends) as a baseline downturn signal (Paul, 2026-10-17).

Paul: "county 30-89 and 90+ day delinquency (CFPB Mortgage Performance Trends), tested mainly as a downturn signal."

What:   fetch    downloads every archived CFPB vintage (state and county files, 30-89 and 90+ days delinquent;
                 adapters/national/cfpb_mortgage_delinquency.py) into data/raw_asof/e126/ (git-ignored; cached),
                 logging URL, bytes and SHA-256 (pipeline.http); files no longer served are logged as missing.
        build    writes validation/experiments/e126/signal.json and provenance.json: for every back-test start year
                 2005-2020 (information date 1 June of the year after, when that year's county permits are public;
                 pipeline/retrocast.py SERIES), every tuning retrocast (its as-of date) and the production date, each
                 state's delinquency rise x (below), from the one vintage public then (or the stand-in, below).
        score / fit / retro / headlines / humming / gates   (registered; see E-126 in validation/experiments.json).
Signal: D = share of mortgages 30 or more days delinquent = (30-89) + (90+), percent, state rows. Y = the latest year
        whose August value is public on the information date. rise = mean(D, June-August Y) - mean(D, January-March Y)
        (percentage points; the same calendar months every year, so the seasonal pattern is the same in every year);
        x = max(0, rise): one-sided, the response acts only when delinquency rises. No data before January 2008, so
        x = 0 (no signal, no drift) whenever Y < 2008 (start years 2005-2007).
Vintage: CFPB first published the series in October 2017; every release since is archived. An information date on
        or after the first vintage's public date (1 November 2017) uses the latest vintage public then (public from
        the 1st of the month after its publication month). Earlier dates (start years 2008-2016, three retrocasts)
        have NO real-time vintage: they use the first published vintage (thru 2017-03, published October 2017) as a
        stand-in, truncated to the months that would have been public under the longest publication lag observed
        across all 31 vintages (LMAX = 9 months; month M counts public from the 1st of month M + LMAX + 1). This is
        look-ahead in publication (the numbers were published later), not in the data months; it is disclosed and
        is a judgment call for Paul if the candidate passes.
Mechanism (one, everywhere; D-136): each county's simulated futures are multiplied by exp(g x s), g = -beta_r* x x_state,
        an annual log drift from its state's delinquency rise, s = years from the last data year (the E-105 anchor
        drift keyed by state, as E-122: every county and city series of a state moves by the same factor, shares
        kept). beta >= 0: a rise lowers the drift.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import signal as _signal
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from adapters.national import cfpb_mortgage_delinquency as mpt
from pipeline.e122_migration import (E058, REGION, STATES, TYPES, _yaml_anchor, bias_change, clustered, drift_factor, le,
                                     paired_mae, state_rows, summary)
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/e126"
OUT = ROOT / "outputs/e126"
VAL = ROOT / "validation/experiments/e126"
START_YEARS = list(range(2005, 2020))   # scored
CYCLE_YEARS = list(range(2005, 2021))   # humming criterion 4 (pipeline/cycle_bias.py), reported only
BUST = [2005, 2006, 2007, 2008, 2009]
EXPANSION = list(range(2010, 2020))
PRODUCTION_DATE = dt.date(2026, 10, 17)
PERMITS_PUBLIC_MONTH = 6  # pipeline/retrocast.py SERIES["permits_county_annual"]
RETRO = {"ca_adu_2017": "2016-12-31", "mpls_2040_2019": "2019-11-07", "nh_adu_2017": "2016-12-31",
         "houston_lot_size_2013": "2013-04-23", "portland_rip_2020": "2020-08-11", "austin_home_2023": "2023-12-06"}
STANDIN = "2017-03"  # first published vintage (October 2017); state files complete
LMAX = max(mpt.publication_lag_months(v) for v in mpt.VINTAGES)
FIRST_DATA_YEAR = 2008
BETA_GRID = [round(0.01 * i, 2) for i in range(101)]  # 0 ... 1.00 per percentage point per year; beta >= 0 (one-sided)
N0 = 2000  # regional pooling toward national, county-start-years with a signal (E-105 / E-122 constant)
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
NAME = "E126"
SEED = 126


def info_date(start_year: int) -> dt.date:
    return dt.date(start_year + 1, PERMITS_PUBLIC_MONTH, 1)


# ---------------------------------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------------------------------
def _get(url: str, dest: Path, old: dict) -> dict:
    if dest.exists() and dest.name in old and old[dest.name].get("sha256") == sha256_of(dest):
        return {k: old[dest.name][k] for k in ("url", "bytes", "sha256", "accessed")}
    return {**download(url, dest), "accessed": dt.date.today().isoformat()}


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    prev = json.loads((RAW / "fetch_log.json").read_text()) if (RAW / "fetch_log.json").exists() else []
    old = {r["file"]: r for r in prev}
    log = []
    for v in mpt.VINTAGES:
        for url, name in mpt.files(v):
            rec = {"source": "cfpb_mortgage_performance_trends", "vintage": v, "published": mpt.VINTAGES[v], "file": name}
            try:
                got = _get(url, RAW / name, old)
            except RuntimeError as e:  # no longer served (404/403): recorded; the vintage is incomplete at that level
                log.append({**rec, "url": url, "missing": str(e)})
                continue
            head = (RAW / name).read_bytes()[:64].lstrip().lower()
            if head.startswith(b"<!doctype") or head.startswith(b"<html"):  # served as an HTML page, not the CSV
                (RAW / name).unlink()
                log.append({**rec, "url": url, "missing": "HTML page instead of the CSV"})
                continue
            log.append({**rec, **got})
    (RAW / "fetch_log.json").write_text(json.dumps(log, indent=1))
    missing = [r for r in log if "missing" in r]
    if any(r["file"].startswith("State") for r in missing):
        raise SystemExit(f"state files missing: {[r['file'] for r in missing if r['file'].startswith('State')]}")
    if {r["vintage"] for r in missing} != mpt.INCOMPLETE:
        raise SystemExit(f"county files missing for {sorted({r['vintage'] for r in missing})}; adapter INCOMPLETE is {sorted(mpt.INCOMPLETE)}")
    print(f"{len(log)} files, {len(missing)} county files not served")


def _month_index(ym: str) -> int:
    return int(ym[:4]) * 12 + int(ym[5:7]) - 1


def _ym(k: int) -> str:
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def last_public_month(d: dt.date) -> tuple[str, str, bool]:
    """(vintage, last data month usable on d, stand-in?) for information date d."""
    v = mpt.vintage_as_of(d, "state")
    if v is not None:
        return v, v, False
    # stand-in: month M usable from the 1st of month M + LMAX + 1
    k = d.year * 12 + d.month - 1 - (LMAX + 1)
    return STANDIN, min(_ym(k), STANDIN), True


def rise_for(series: dict[str, float], year: int) -> float:
    """mean(D, June-August year) - mean(D, January-March year), percentage points."""
    m = lambda months: sum(series[f"{year}-{mm:02d}"] for mm in months) / len(months)
    return m((6, 7, 8)) - m((1, 2, 3))


def state_series(table: pl.DataFrame) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for r in table.iter_rows(named=True):
        if r["d30_89"] is None or r["d90"] is None:
            continue
        out.setdefault(r["geoid"], {})[r["month"]] = r["d30_89"] + r["d90"]
    return out


def signal_at(d: dt.date, tables: dict[str, dict[str, dict[str, float]]]) -> dict:
    v, last, standin = last_public_month(d)
    lk = _month_index(last)
    y = (lk - 7) // 12  # latest year whose August (month index y*12 + 7) is <= last
    rec = {"information_date": d.isoformat(), "vintage": v, "vintage_public": mpt.public_date(v).isoformat(),
           "standin": standin, "last_month_used": last, "year": y if y >= FIRST_DATA_YEAR else None}
    states = {}
    for s in STATES:
        if y < FIRST_DATA_YEAR:
            states[s] = {"x": 0.0, "rise": None}
            continue
        ser = tables[v][s]
        r = rise_for(ser, y)
        states[s] = {"x": round(max(0.0, r), 4), "rise": round(r, 4), "d_jun_aug": round(sum(ser[f"{y}-{m:02d}"] for m in (6, 7, 8)) / 3, 3)}
    rec["states"] = states
    return rec


def cmd_build() -> None:
    log = json.loads((RAW / "fetch_log.json").read_text())
    for r in log:  # cached files must still match what was logged
        if "missing" not in r and sha256_of(RAW / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: SHA-256 changed since fetch")
    tables = {v: state_series(mpt.clean(RAW, v, "state")) for v in mpt.VINTAGES}
    for v, t in tables.items():
        if set(t) != set(STATES):
            raise SystemExit(f"vintage {v}: states {sorted(set(STATES) ^ set(t))} missing or extra")
    sig = {"description": "E-126 delinquency rise by state as published on each information date: x = max(0, mean(D, Jun-Aug Y) - mean(D, Jan-Mar Y)), "
                          "D = % of mortgages 30+ days delinquent (30-89 plus 90+), Y = latest year whose August is public; x = 0 before 2008 data",
           "lmax_months": LMAX, "standin_vintage": STANDIN,
           "start_years": {str(o): signal_at(info_date(o), tables) for o in CYCLE_YEARS},
           "retrocasts": {c: signal_at(dt.date.fromisoformat(d), tables) for c, d in RETRO.items()},
           "as_of_2026_10_17": signal_at(PRODUCTION_DATE, tables)}
    # revisions: the rise of each year 2008-2016 in the stand-in vs later vintages (reported)
    rev = []
    for later in ("2019-12", "2025-12"):
        for y in range(2008, 2017):
            d = [abs(rise_for(tables[STANDIN][s], y) - rise_for(tables[later][s], y)) for s in STATES]
            dx = [abs(max(0, rise_for(tables[STANDIN][s], y)) - max(0, rise_for(tables[later][s], y))) for s in STATES]
            rev.append({"year": y, "standin": STANDIN, "later": later, "mean_abs_rise_revision": round(sum(d) / len(d), 4),
                        "max_abs_rise_revision": round(max(d), 4), "mean_abs_x_revision": round(sum(dx) / len(dx), 4)})
    sig["revisions_standin_vs_later"] = rev
    sig["coverage"] = {"start_years_no_data_x0": [o for o in CYCLE_YEARS if sig["start_years"][str(o)]["year"] is None],
                       "start_years_standin": [o for o in CYCLE_YEARS if sig["start_years"][str(o)]["standin"] and sig["start_years"][str(o)]["year"] is not None],
                       "start_years_real_time": [o for o in CYCLE_YEARS if not sig["start_years"][str(o)]["standin"]]}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "signal.json").write_text(json.dumps(sig, indent=1) + "\n")
    prov = {"description": "E-126 raw files (data/raw_asof/e126/, git-ignored; re-fetch with `uv run python -m pipeline.e126_delinquency fetch`)",
            "source": "CFPB Mortgage Performance Trends (National Mortgage Database, joint FHFA-CFPB), "
                      "https://www.consumerfinance.gov/data-research/mortgage-performance-trends/download-the-data/",
            "terms": "consumerfinance.gov legal notices: 'Information created by the CFPB is in the public domain and you may reproduce, publish, "
                     "or otherwise use it without the Bureau's permission' (checked 2026-10-17); keyless",
            "vintages": {v: {"published": mpt.VINTAGES[v], "public_from": mpt.public_date(v).isoformat(), "lag_months": mpt.publication_lag_months(v),
                             "county_complete": v not in mpt.INCOMPLETE} for v in mpt.VINTAGES},
            "files": log}
    (VAL / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    print(json.dumps(sig["coverage"]), "LMAX", LMAX)
    for o in CYCLE_YEARS:
        x = sig["start_years"][str(o)]
        xs = [v["x"] for v in x["states"].values()]
        print(o, x["vintage"], x["last_month_used"], x["year"], "standin" if x["standin"] else "real-time",
              "states x>0:", sum(v > 0 for v in xs), "median x:", round(st.median(xs), 3))


# ---------------------------------------------------------------------------------------------------------------------
# Experiment (registered before any result; rule in the E-126 entry of validation/experiments.json)
# ---------------------------------------------------------------------------------------------------------------------
def signal() -> dict:
    return json.loads((VAL / "signal.json").read_text())


def backtest(origins: list[int], name: str, anchor: Path | None) -> None:
    out = OUT / f"bt_{name}.json"
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP,
           "--calibrate-from", CAL, "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3",
           "--out", str(out.relative_to(ROOT)), "--humming-rows", str((OUT / f"hr_{name}.json").relative_to(ROOT))]
    if anchor:
        cmd += ["--anchor", str(anchor.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "bt_prod.json").exists():
        backtest(START_YEARS, "prod", None)
    if (OUT / f"anchor_{NAME}.json").exists():
        backtest(START_YEARS, NAME, OUT / f"anchor_{NAME}.json")


def cell_sums(rows: list[dict], sig: dict) -> dict:
    """Sum of |log error| over each (start year, state) cell with a signal, for every beta (production rows)."""
    cells: dict = {}
    for r in rows:
        x = sig["start_years"][str(r["o"])]["states"][r["s"]]["x"]
        if x <= 0:
            continue  # every beta gives the production median: no information about beta
        c = cells.setdefault((r["o"], r["s"]), [0.0] * len(BETA_GRID) + [0])
        for i, b in enumerate(BETA_GRID):
            c[i] += abs(le(r["a"], r["m"] * drift_factor(r["ym"], -b * x)))
        c[-1] += 1
    return cells


def fit_beta(cells: dict, origins: list[int], exclude_state: str | None) -> dict:
    """National and regional beta (regional pooled toward national) minimising pooled county MAE on the given cells."""
    def best(keys):
        n = sum(cells[k][-1] for k in keys)
        if n == 0:
            return None, 0
        tot = [sum(cells[k][i] for k in keys) for i in range(len(BETA_GRID))]
        order = sorted(range(len(BETA_GRID)), key=lambda i: (round(tot[i] / n, 12), BETA_GRID[i]))  # ties: smaller beta
        return BETA_GRID[order[0]], n
    keys = [k for k in cells if k[0] in origins and k[1] != exclude_state]
    b, n = best(keys)
    b = b if b is not None else 0.0
    by_r = {}
    for reg in sorted(set(REGION.values())):
        br, nr = best([k for k in keys if REGION[k[1]] == reg])
        by_r[reg] = {"own": br, "n": nr, "pooled": round((nr * (br if br is not None else 0) + N0 * b) / (nr + N0), 4)}
    return {"national": b, "n": n, "regions": by_r}


def cmd_fit() -> None:
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    sig = signal()
    cells = cell_sums(rows, sig)
    prodA = _yaml_anchor()
    folds, files = {}, {}
    for o in CYCLE_YEARS:
        fit_os = [x for x in START_YEARS if x != o]  # leave-start-year-out and leave-state-out (below)
        per = {}
        for s in STATES:
            f = fit_beta(cells, fit_os, s)
            beta = f["regions"][REGION[s]]["pooled"]
            x = sig["start_years"][str(o)]["states"][s]["x"]
            per[s] = {"beta": beta, "national": f["national"], "x": x, "g": round(-beta * x, 6)}
        folds[str(o)] = {"fit_start_years": fit_os, "states": per}
        files[str(o)] = {"weight": prodA["weight"], "pooling_k": prodA["pooling_k"], "drift_state": {s: v["g"] for s, v in per.items()}}
    allfit = fit_beta(cells, START_YEARS, None)
    loso = {s: fit_beta(cells, START_YEARS, s)["regions"][REGION[s]]["pooled"] for s in STATES}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({
        "description": "E-126 coefficients: per start year and state, fitted on the OTHER start years 2005-2019 and OTHER states (leave-state-out, "
                       "leave-start-year-out; outcome windows may overlap: only 2008 and 2009 carry a signal, so the 2008 fold is fitted mostly on 2009 and the 2009 fold on 2008); regional beta pooled toward national: (n_r beta_r + N0 beta) / (n_r + N0), "
                       "n = county-start-years with a signal; g = -beta x",
        "grid": [BETA_GRID[0], BETA_GRID[-1], 0.01], "pooling_n0": N0, "regions": REGION,
        "all_start_years_all_states": allfit, "all_start_years_leave_state_out": loso, "by_start_year": folds}, indent=1) + "\n")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"anchor_{NAME}.json").write_text(json.dumps({"by_origin": files}, indent=1))
    print(json.dumps({"all": allfit, "betas_by_start_year": {o: sorted({v["beta"] for v in f["states"].values()}) for o, f in folds.items()}}, indent=1))


def case_anchor(case_id: str, state: str, sig_states: dict, beta: float) -> Path:
    a = _yaml_anchor()
    f = {"all": {"weight": a["weight"], "pooling_k": a["pooling_k"], "drift_state": {state: round(-beta * sig_states[state]["x"], 6)}}}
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
    """PA and NH only (no Washington, North Carolina, Michigan or Montana output is run or read)."""
    fits = json.loads((VAL / "fits.json").read_text())
    sig = signal()["as_of_2026_10_17"]["states"]
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e126/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-anchor", str(case_anchor(f"headline_{s}", s, sig, fits["all_start_years_all_states"]["regions"][REGION[s]]["pooled"]).relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr[-3000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


SWAP = ["validation/baseline_benchmarks.json", "validation/baseline_humming_rows.json", "validation/baseline_cycle_bias.json"]


def cmd_humming() -> None:
    """`make humming` before (committed inputs) and after (the candidate's back-test files swapped in, then restored)."""
    OUT.mkdir(parents=True, exist_ok=True)
    def hum(dest: str) -> None:
        p = subprocess.run(["make", "humming", f"HUMMING_DIR={dest}"], cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:])
    hum("outputs/e126/humming_before")
    anchor = OUT / f"anchor_{NAME}.json"
    bench, hrows, cyc_rows = OUT / "cand_baseline_benchmarks.json", OUT / "cand_baseline_humming_rows.json", OUT / "cand_cycle_rows.json"
    common = ["--early-permits", EP, "--exclude-sealed", "--calibrate-from", CAL, "--loo", "--anchor", str(anchor.relative_to(ROOT))]
    jobs = [["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), *common, "--rows", "no", "--out", str(bench.relative_to(ROOT)), "--humming-rows", str(hrows.relative_to(ROOT))],
            ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, CYCLE_YEARS)), *common, "--rows", "yes", "--row-decimals", "6", "--out", str(cyc_rows.relative_to(ROOT))]]
    with ThreadPoolExecutor(2) as ex:
        for p in ex.map(lambda c: subprocess.run(c, cwd=ROOT, capture_output=True, text=True), jobs):
            if p.returncode:
                raise SystemExit(p.stderr[-3000:])
    if subprocess.run(["git", "diff", "--quiet", "--", *SWAP], cwd=ROOT).returncode:  # a killed earlier run left a swap behind
        raise SystemExit(f"humming: {SWAP} differ from the commit before the swap; restore them (outputs/e126/swap_backup) first")
    saved = {f: (ROOT / f).read_bytes() for f in SWAP}
    backup = OUT / "swap_backup"
    backup.mkdir(parents=True, exist_ok=True)
    for f, b in saved.items():
        (backup / Path(f).name).write_bytes(b)  # restore by hand from here if the process is killed hard
    def restore(*_a) -> None:
        for f, b in saved.items():
            (ROOT / f).write_bytes(b)
        raise SystemExit("humming: interrupted; committed validation files restored")
    prev = _signal.signal(_signal.SIGTERM, restore)
    try:
        (ROOT / SWAP[0]).write_bytes(bench.read_bytes())
        h = json.loads(hrows.read_text())
        h["main_output"] = SWAP[0]  # the swapped-in table is the file the rows were written with (same bytes)
        (ROOT / SWAP[1]).write_text(json.dumps(h) + "\n")
        p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.cycle_bias", "--rows", str(cyc_rows.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:] + p.stdout[-2000:])
        hum("outputs/e126/humming_after")
    finally:
        _signal.signal(_signal.SIGTERM, prev)
        for f, b in saved.items():
            (ROOT / f).write_bytes(b)
    if subprocess.run(["git", "diff", "--quiet", "--", *SWAP], cwd=ROOT).returncode:
        raise SystemExit(f"humming: {SWAP} differ from the commit after the swap; restore from {backup}")


def humming_compare() -> dict:
    out = {}
    for k in ("before", "after"):
        f = OUT / f"humming_{k}/humming.json"
        if not f.exists():
            raise SystemExit(f"{f}: run `uv run python -m pipeline.e126_delinquency humming` first")
        out[k] = json.loads(f.read_text())
    crit = lambda h: {str(c["id"]): {"status": c["status"], "summary": c.get("summary", "")} for c in h["criteria"]}
    b, a = crit(out["before"]), crit(out["after"])
    count = lambda c: {s: sum(v["status"] == s for v in c.values()) for s in sorted({v["status"] for v in c.values()})}
    return {"method": "make humming HUMMING_DIR=outputs/e126/humming_{before,after}; after = validation/baseline_benchmarks.json, baseline_humming_rows.json "
                      "and baseline_cycle_bias.json regenerated with the candidate (--anchor outputs/e126/anchor_E126.json), then restored",
            "summary": {"before": count(b), "after": count(a)},
            "criteria": {k: {"before": b[k], "after": a.get(k)} for k in b}}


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
    # Secondary reading, registered as REPORTED ONLY (cannot adopt): a bust-only signal judged with the pooled and
    # expansion bias as no-worse checks (|bias| no more than production's + 0.02) instead of targets.
    secondary = {"T1_as_no_worse": abs(C["bias_full_cycle"]) <= abs(P["bias_full_cycle"]) + 0.02,
                 "T2b_as_no_worse": abs(C["bias_expansion"]) <= abs(P["bias_expansion"]) + 0.02}
    secondary["all_other_gates_and_these"] = all(v for k, v in gates.items() if not k.startswith(("T1", "T2b"))) and all(secondary.values())
    heads = {}
    for n in ["before", NAME]:
        for s in ["42", "33"]:
            f = OUT / f"headline_{n}/run_{s}.json"
            if f.exists():
                run = json.loads(f.read_text())
                b = run["baseline"]["five_year_total"]
                heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")}}
    res = {"id": "E-126", "decision_record": "D-161",
           "candidate": "annual log drift g = -beta_region* x max(0, state delinquency rise Jun-Aug vs Jan-Mar), as published (stand-in vintage before Nov 2017), on top of production (E-117 anchor)",
           "production": P, "candidate_summary": C, "targets": T, "downturn_mae_change": {"mean": round(dm, 4), "se_clustered_by_state": round(dse, 4)},
           "retrocasts": {"C0": list(c0.values()), NAME: list(c1.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "headlines_pa_nh_five_year": heads, "gates": gates, "passes_all": all(gates.values()),
           "secondary_bust_reading_reported_only": secondary,
           "humming_before_after": humming_compare()}
    res["decision"] = ("PASS under the registered rule; NOT adopted here: the 2008-2016 inputs are a later-published stand-in vintage (Paul's ruling)"
                       if res["passes_all"] else "REJECT: production unchanged")
    res["inputs"] = {"commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
                     **{f.name: sha256_of(f) for f in [OUT / "bt_prod.json", OUT / f"bt_{NAME}.json", OUT / "hr_prod.json", OUT / f"hr_{NAME}.json",
                                                       OUT / "retro.json", OUT / f"anchor_{NAME}.json", VAL / "signal.json", VAL / "fits.json"]}}
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"gates": gates, "secondary": secondary, "targets": T, "P": {k: P[k] for k in P if k != "bias_by_start_year"},
                      "C": {k: C[k] for k in C if k != "bias_by_start_year"}, "retro": res["retrocasts"]["mean_is_over_actual"],
                      "down": res["downturn_mae_change"], "heads": heads, "humming": res["humming_before_after"]["summary"]}, indent=1))
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build", "score", "fit", "retro", "headlines", "humming", "gates"])
    {"fetch": cmd_fetch, "build": cmd_build, "score": cmd_score, "fit": cmd_fit, "retro": cmd_retro, "headlines": cmd_headlines,
     "humming": cmd_humming, "gates": cmd_gates}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
