"""E-121 (D-155): the lagged price-to-cost ratio as a cycle signal for the baseline (pre-registered with this code).

What:   Signal. For a forecast whose last permit year is o (forecast years o+1..o+5), t = o - 1 (one year of lag on
        top of the permit data, see Vintages). For a market m (a metropolitan division where OMB defines one, else a
        metropolitan statistical area; OMB July 2023 delineation, Census list1_2023.xlsx) and for each state:
          value  P(y) = FHFA all-transactions house price index, annual mean of the four quarters (metro file for a
                 market, state file for a state);
          cost   V(y) = BPS 1-unit permit valuation per unit, sum of value_1 / sum of units_1 over the market's (state's)
                 counties: the cost floor's own construction-cost input (D-061);
          ratio  r(y) = log P(y) - log V(y);
          signal x = r(t) - mean of r over the 15 years t-14..t (the ratio against the market's own 15-year norm; the
                 index base and the land share, which differ between markets, cancel).
        Counties enter a market's (state's) sums only if they have a 1-unit record in every year of the window (fixed
        composition); sealed county-years (D-087) are dropped at load and checked with assert_unsealed_years. A market
        needs all 15 FHFA years and at least one 1-unit permit each year, else its counties use the state signal.
        A county with neither a market nor a state signal gets x = 0, no drift (Connecticut at start years 2005-2014,
        whose BPS county records begin in 2000; Montana at 2025, whose 2024-2025 permits are sealed); a county with a
        market signal but no state signal (DC before start year 2012) takes the market signal at full weight.
        Partial pooling (D-136): county signal x_c = lam x_market + (1 - lam) x_state, lam = N / (N + K), N the
        market's mean 1-unit permits a year over the window, K = 500 (fixed, judgment: a market with 500 a year gets
        half weight); counties outside a metro area (or in a market without the full window) take x_state.
        Response (one mechanism everywhere): each county's simulated draws are multiplied by exp(g s), g = beta x_c an
        annual log drift, s = years from the last data year (model/src/baseline.ts anchor drift, the E-105 C2 path),
        on top of the production baseline (with its anchor, if any). One coefficient beta for every county.
        Fitting (out of sample): for a scored state S and start year o, beta minimises pooled county mean absolute log
        error on production back-test rows of the OTHER states at start years o' in 2005-2019 with |o' - o| >= 5
        (outcome windows do not overlap the scored one): leave-state-out and leave-overlapping-windows-out. Grid
        -0.50..+0.50 step 0.01; ties to the smaller |beta|. The fit uses the rows' annual medians (approximate, as
        E-105); scoring RUNS the candidate in cli/baseline-backtest.ts. Production beta (retrocasts, PA and NH
        headlines) = the fit on all states and start years 2005-2019.
Vintages: FHFA publishes quarter q about two months after it ends; BPS annual county files for year o appear in
        spring o+1 and are not revised. A forecast made when year o's permits are out could use FHFA through year o;
        the signal uses year o-1 only (one extra year). FHFA's all-transactions indexes are revised each quarter as
        repeat sales arrive and no archived vintage is used (the current file, through 2026Q2, is downloaded); the
        extra year of lag is the documented conservative substitute (cycle rules). The 2023 delineation is applied to
        every year (FHFA's metro indexes exist only on current delineations); disclosed.
Inputs: outputs/e121/raw/{hpi_at_state.csv, hpi_at_metro.csv, list1_2023.xlsx} (`fetch`, SHA-256 in
        validation/experiments/e121/provenance.json); data/processed/permits_county_annual.parquet and
        data/asof/ca_adu_2017/permits_county_annual.parquet (1990-1999), sealed county-years dropped;
        data/processed/hpi_county_annual.parquet (state FIPS <-> postal code only).
Output: validation/experiments/e121/{provenance,signal,fits,result}.json; run files under outputs/e121/ (git-ignored).
Usage:  uv run python -m pipeline.e121_price_cost fetch       # FHFA state and metro indexes, OMB delineation (R7)
        uv run python -m pipeline.e121_price_cost signal   # signals by start year -> signal.json
        uv run python -m pipeline.e121_price_cost rows        # production back-test rows 2005-2019 (before)
        uv run python -m pipeline.e121_price_cost fit         # leave-state-out betas -> fits.json, drift files
        uv run python -m pipeline.e121_price_cost score       # candidate back-test 2005-2019; E-058 humming run
        uv run python -m pipeline.e121_price_cost retro       # six tuning cases, C0 and candidate
        uv run python -m pipeline.e121_price_cost headlines   # PA and NH, before and candidate
        uv run python -m pipeline.e121_price_cost gates       # the rule -> result.json
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import random
import statistics as st
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline.sealed import assert_unsealed_years, drop_sealed

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e121"
RAW = OUT / "raw"
VAL = ROOT / "validation/experiments/e121"
NAME = "E121"
ORIGINS = list(range(2005, 2020))
BUST = list(range(2005, 2010))
EXPANSION = list(range(2010, 2020))
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
TYPES = ["rural", "suburban", "urban"]
H = 5
WINDOW = 15
LAG = 1
K_POOL = 500.0
BETA_GRID = [round(-0.5 + 0.01 * i, 2) for i in range(101)]
REPS, SEED = 2000, 121
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
PERMITS = "data/processed/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
CASES = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "houston_lot_size_2013", "portland_rip_2020", "austin_home_2023"]
SEALED_NEVER = {"grand_rapids_housing_now_2018", "raleigh_missing_middle_2021", "spokane_boca_2022"}
SOURCES = [
    {"id": "fhfa_hpi_at_state", "name": "FHFA House Price Index, all-transactions, states (quarterly)", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/hpi/download/quarterly_datasets/hpi_at_state.csv", "file": "hpi_at_state.csv",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": "https://www.fhfa.gov/data/hpi"},
    {"id": "fhfa_hpi_at_metro", "name": "FHFA House Price Index, all-transactions, metropolitan areas and divisions (quarterly)", "publisher": "Federal Housing Finance Agency",
     "url": "https://www.fhfa.gov/hpi/download/quarterly_datasets/hpi_at_metro.csv", "file": "hpi_at_metro.csv",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": "https://www.fhfa.gov/data/hpi"},
    {"id": "omb_cbsa_delineation_2023", "name": "OMB core based statistical area delineation, July 2023 (Census list 1)", "publisher": "U.S. Census Bureau / OMB",
     "url": "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx", "file": "list1_2023.xlsx",
     "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_url": "https://www.census.gov/data/developers/about/terms-of-service.html"},
]


# ---------------------------------------------------------------- acquisition


def cmd_fetch() -> None:
    from pipeline.http import download, sha256_of
    RAW.mkdir(parents=True, exist_ok=True)
    out = []
    for s in SOURCES:
        dest = RAW / s["file"]
        info = download(s["url"], dest)
        out.append({**s, "fetched_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "bytes": info["bytes"], "sha256": sha256_of(dest)})
    VAL.mkdir(parents=True, exist_ok=True)
    doc = {"description": "E-121 sources (downloaded by `uv run python -m pipeline.e121_price_cost fetch`; files kept under outputs/e121/raw, git-ignored). "
                          "Also read: BPS county permits and FHFA county table already in data/processed (see data/processed/provenance.json: census_bps_county, fhfa_hpi_county; state codes only).",
           "sources": out}
    (VAL / "provenance.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def check_raw() -> None:
    from pipeline.http import sha256_of
    prov = json.loads((VAL / "provenance.json").read_text())["sources"]
    for s in prov:
        if sha256_of(RAW / s["file"]) != s["sha256"]:
            raise SystemExit(f"{s['file']}: SHA-256 differs from validation/experiments/e121/provenance.json; run fetch and review")


# ---------------------------------------------------------------- signal


def read_fhfa_state(path: Path) -> dict[tuple[str, int], float]:
    q: dict[tuple[str, int], list[float]] = defaultdict(list)
    with path.open(newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4 or not row[1].strip().isdigit():
                continue
            try:
                q[(row[0].strip(), int(row[1]))].append(float(row[3]))
            except ValueError:
                continue
    return {k: sum(v) / 4 for k, v in q.items() if len(v) == 4}


def read_fhfa_metro(path: Path) -> dict[tuple[str, int], float]:
    q: dict[tuple[str, int], list[float]] = defaultdict(list)
    with path.open(newline="") as f:
        for row in csv.reader(f):
            if len(row) < 5 or not row[2].strip().isdigit():
                continue
            try:
                q[(row[1].strip(), int(row[2]))].append(float(row[4]))
            except ValueError:
                continue  # "-" = no index that quarter
    return {k: sum(v) / 4 for k, v in q.items() if len(v) == 4}


def read_delineation(path: Path) -> dict[str, dict]:
    """County FIPS -> {market, title} for metropolitan counties (division code where one exists)."""
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True).active
    out = {}
    header = None
    for row in ws.iter_rows(values_only=True):
        if header is None:
            if row and row[0] == "CBSA Code":
                header = list(row)
            continue
        if not row or not row[0] or not row[9]:
            continue
        r = dict(zip(header, row))
        if r["Metropolitan/Micropolitan Statistical Area"] != "Metropolitan Statistical Area":
            continue
        code = str(r["Metropolitan Division Code"] or r["CBSA Code"]).strip()
        out[f"{int(r['FIPS State Code']):02d}{int(r['FIPS County Code']):03d}"] = {"market": code, "title": r["Metropolitan Division Title"] or r["CBSA Title"]}
    return out


def load_permits() -> pl.DataFrame:
    cols = ["geoid", "state_fips", "year", "units_1", "value_1"]
    main = pl.read_parquet(ROOT / PERMITS, columns=cols)
    first = main["year"].min()
    early = pl.read_parquet(ROOT / EP, columns=cols).filter(pl.col("year") < first)
    df = pl.concat([early.with_columns(pl.col("year").cast(pl.Int64)), main.with_columns(pl.col("year").cast(pl.Int64))])
    df = drop_sealed(df).filter(pl.col("units_1").is_not_null() & pl.col("value_1").is_not_null())
    return df


def group_signal(series: dict[str, dict[int, tuple[float, float]]], hpi: dict[int, float], t: int, what: str) -> dict | None:
    """Signal of one market or state at lag year t from its counties' {geoid: {year: (value_1, units_1)}} and its index."""
    years = list(range(t - WINDOW + 1, t + 1))
    if any(y not in hpi for y in years):
        return None
    members = [g for g, s in series.items() if all(y in s for y in years)]
    for g in members:
        assert_unsealed_years(g, years, what)
    r, units = [], []
    for y in years:
        v = sum(series[g][y][0] for g in members)
        u = sum(series[g][y][1] for g in members)
        if u < 1 or v <= 0:
            return None
        r.append(math.log(hpi[y]) - math.log(v / u))
        units.append(u)
    return {"x": r[-1] - sum(r) / len(r), "n_per_year": sum(units) / len(units), "counties": len(members)}


def build_signals(origins: list[int]) -> dict:
    check_raw()
    fs, fm, deli = read_fhfa_state(RAW / "hpi_at_state.csv"), read_fhfa_metro(RAW / "hpi_at_metro.csv"), read_delineation(RAW / "list1_2023.xlsx")
    codes = dict(pl.read_parquet(ROOT / "data/processed/hpi_county_annual.parquet", columns=["state_fips", "state_abbr"]).unique().iter_rows())
    per = load_permits()
    by_state: dict[str, dict[str, dict[int, tuple[float, float]]]] = defaultdict(lambda: defaultdict(dict))
    by_market: dict[str, dict[str, dict[int, tuple[float, float]]]] = defaultdict(lambda: defaultdict(dict))
    for g, s, y, u, v in per.select(["geoid", "state_fips", "year", "units_1", "value_1"]).iter_rows():
        by_state[s][g][y] = (float(v), float(u))
        if g in deli:
            by_market[deli[g]["market"]][g][y] = (float(v), float(u))
    st_hpi = {s: {y: val for (a, y), val in fs.items() if a == codes.get(s)} for s in by_state}
    mk_hpi = defaultdict(dict)
    for (c, y), val in fm.items():
        mk_hpi[c][y] = val
    out = {}
    for o in origins:
        t = o - LAG
        states = {s: group_signal(by_state[s], st_hpi[s], t, f"E-121 state {s}") for s in sorted(by_state)}
        markets = {m: group_signal(by_market[m], mk_hpi.get(m, {}), t, f"E-121 market {m}") for m in sorted(by_market)}
        county = {}
        for s in sorted(by_state):
            xs = states[s]
            for g in sorted(by_state[s]):
                mk = deli.get(g, {}).get("market")
                xm = markets.get(mk) if mk else None
                if xs is None and xm is None:
                    continue
                if xm is None:
                    county[g] = round(xs["x"], 5)
                    continue
                lam = xm["n_per_year"] / (xm["n_per_year"] + K_POOL)
                county[g] = round(lam * xm["x"] + (1 - lam) * (xs["x"] if xs else xm["x"]), 5)
        out[str(o)] = {"lag_year": t, "window": [t - WINDOW + 1, t],
                       "states": {s: (None if v is None else {k: round(x, 5) for k, x in v.items()}) for s, v in states.items()},
                       "markets": {m: (None if v is None else {k: round(x, 5) for k, x in v.items()}) for m, v in markets.items()},
                       "county": county}
    return {"deli": deli, "signals": out}


def case_origin(case_id: str) -> tuple[str, int]:
    from pipeline.retrocast import load_case
    case = load_case(case_id)
    y = pl.read_parquet(ROOT / f"data/asof/{case_id}/permits_county_annual.parquet", columns=["year"])["year"].max()
    return case["state"], int(y)


def cmd_signal() -> None:
    extra = sorted({case_origin(c)[1] for c in CASES} | {2025})
    built = build_signals(sorted(set(ORIGINS) | set(extra)))
    deli = built["deli"]
    doc = {"description": "E-121 price-to-cost signal x by forecast start year (key = last permit year o; lag year o-1): states, markets "
                          "(metropolitan divisions else MSAs, OMB 2023) and counties (x_c = lam x_market + (1 - lam) x_state, lam = N/(N + 500)). "
                          "x = log(FHFA all-transactions index / BPS 1-unit valuation per unit) at the lag year minus its 15-year mean. Method: pipeline/e121_price_cost.py.",
           "settings": {"window_years": WINDOW, "lag_years": LAG, "pooling_k_permits_per_year": K_POOL},
           "markets": {m: next(v["title"] for v in deli.values() if v["market"] == m) for m in sorted({v["market"] for v in deli.values()})},
           "by_origin": built["signals"]}
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "signal.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    for o, v in built["signals"].items():
        xs = [s["x"] for s in v["states"].values() if s]
        nm = sum(1 for m in v["markets"].values() if m)
        print(o, "states", len(xs), "median x", round(st.median(xs), 3), "min", round(min(xs), 3), "max", round(max(xs), 3), "markets", nm, "counties", len(v["county"]))


# ---------------------------------------------------------------- back-test runs


def backtest(origins: list[int], out: Path, drift: Path | None = None, extra: list[str] | None = None) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP,
           "--calibrate-from", CAL, "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3", "--row-quantiles",
           "--out", str(out.relative_to(ROOT))]
    if drift:
        cmd += ["--cycle-drift", str(drift.relative_to(ROOT))]
    cmd += extra or []
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_rows() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    backtest(ORIGINS, OUT / "bt_prod.json", extra=["--humming-rows", "outputs/e121/hr_prod.json"])


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def cand_median(m: float, ym: list[float], g: float) -> float:
    """Candidate five-year median from a production row (back-test: s = 1..5 for horizon years 1..5)."""
    sym = sum(ym)
    if m <= 0 or sym <= 0 or g == 0:
        return m
    return m * sum(y * math.exp(g * (h + 1)) for h, y in enumerate(ym)) / sym


def fit_sets(o: int) -> list[int]:
    return [x for x in ORIGINS if abs(x - o) >= H]


def abs_err_table(rows: list[dict], xs: dict[str, dict[str, float]]) -> dict:
    """{(state, origin): [sum |error| at each beta, n]} from production rows and signals."""
    tab: dict[tuple[str, int], list] = {}
    for r in rows:
        x = xs[str(r["o"])].get(r["g"], 0.0)  # no signal (no state or market window, e.g. Connecticut before 2015): no drift, as in the run
        cell = tab.setdefault((r["s"], r["o"]), [[0.0] * len(BETA_GRID), 0])
        for i, b in enumerate(BETA_GRID):
            cell[0][i] += abs(le(r["a"], cand_median(r["m"], r["ym"], b * x)))
        cell[1] += 1
    return tab


def best_beta(tab: dict, states: set[str], origins: list[int]) -> tuple[float, float]:
    tot, n = [0.0] * len(BETA_GRID), 0
    for (s, o), (sums, k) in tab.items():
        if s in states and o in origins:
            n += k
            for i, v in enumerate(sums):
                tot[i] += v
    order = sorted(range(len(BETA_GRID)), key=lambda i: (round(tot[i] / n, 10), abs(BETA_GRID[i])))
    return BETA_GRID[order[0]], tot[order[0]] / n


def cmd_fit() -> None:
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    pred = json.loads((VAL / "signal.json").read_text())["by_origin"]
    xs = {o: v["county"] for o, v in pred.items()}
    tab = abs_err_table(rows, xs)
    states = sorted({r["s"] for r in rows})
    folds, drift = {}, {}
    for o in ORIGINS:
        fs = fit_sets(o)
        folds[str(o)] = {"fit_origins": fs, "beta_by_held_out_state": {}}
        d = {}
        for s in states:
            b, f = best_beta(tab, set(states) - {s}, fs)
            folds[str(o)]["beta_by_held_out_state"][s] = b
            for g, x in xs[str(o)].items():
                if g[:2] == s:
                    d[g] = round(b * x, 6)
        drift[str(o)] = d
    b_all, f_all = best_beta(tab, set(states), ORIGINS)
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({"description": "E-121 beta (annual log drift per unit of signal) per scored start year and held-out state: fitted on the other states' production rows at start years whose outcome windows do not overlap; 'all' = every state and start year 2005-2019 (production value)",
                                               "grid": [BETA_GRID[0], BETA_GRID[-1], 0.01], "by_origin": folds, "all": {"beta": b_all, "fit_mae": round(f_all, 5)}}, indent=1) + "\n")
    (OUT / "drift_E121.json").write_text(json.dumps({"by_origin": drift}))
    print("all", b_all, round(f_all, 4))
    for o in ORIGINS:
        bs = list(folds[str(o)]["beta_by_held_out_state"].values())
        print(o, "beta median", st.median(bs), "range", min(bs), max(bs))


def cmd_score() -> None:
    drift = OUT / "drift_E121.json"
    jobs = [lambda: backtest(ORIGINS, OUT / "bt_E121.json", drift, ["--humming-rows", "outputs/e121/hr_E121.json"])]
    # E-058 benchmark-table command with the candidate, for `make humming` after (the shadow tree in `gates`).
    jobs.append(lambda: subprocess.run(["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), "--early-permits", EP, "--exclude-sealed",
                                        "--calibrate-from", CAL, "--loo", "--rows", "no", "--out", "outputs/e121/bench_E121.json",
                                        "--humming-rows", "outputs/e121/bench_hr_E121.json", "--cycle-drift", str(drift.relative_to(ROOT))], cwd=ROOT, check=True))
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda f: f(), jobs))


# ---------------------------------------------------------------- retrocasts and headlines


def drift_all(o: int) -> dict[str, float]:
    pred = json.loads((VAL / "signal.json").read_text())["by_origin"][str(o)]["county"]
    b = json.loads((VAL / "fits.json").read_text())["all"]["beta"]
    return {g: round(b * x, 6) for g, x in pred.items()}


def actual(case_id: str) -> float:
    return float(json.loads((ROOT / f"validation/retrocasts/{case_id}/score.json").read_text())["actual"])


def retro_one(case_id: str, name: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if name == NAME:
        f = OUT / f"drift_case_{case_id}.json"
        f.write_text(json.dumps({"all": drift_all(case_origin(case_id)[1])}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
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
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    f = OUT / "drift_production.json"
    f.write_text(json.dumps({"all": drift_all(2025)}))

    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e121/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


# ---------------------------------------------------------------- the rule


def clustered(d: list[float], g: list[str]) -> tuple[float, float]:
    n = len(d)
    m = sum(d) / n
    sums: dict[str, float] = defaultdict(float)
    for x, k in zip(d, g):
        sums[k] += x - m
    G = len(sums)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in sums.values())) / n


def bias_reduction(prod: list[dict], new: list[dict], origins: list[int] | None = None, reps: int = REPS, seed: int = SEED) -> dict:
    """|median signed error| production minus candidate; SE = SD over state-block bootstrap resamples."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    pairs = [(le(r["a"], r["m"]), le(nb[key(r)]["a"], nb[key(r)]["m"]), r["s"]) for r in prod if key(r) in nb and (origins is None or r["o"] in origins)]
    red = lambda ps: abs(st.median(p[0] for p in ps)) - abs(st.median(p[1] for p in ps))
    by_s: dict[str, list] = defaultdict(list)
    for p in pairs:
        by_s[p[2]].append(p)
    states = sorted(by_s)
    rng = random.Random(seed)
    boots = sorted(red([p for s in (rng.choice(states) for _ in states) for p in by_s[s]]) for _ in range(reps))
    return {"production": round(st.median(p[0] for p in pairs), 4), "candidate": round(st.median(p[1] for p in pairs), 4),
            "reduction": round(red(pairs), 4), "bootstrap_se": round(st.pstdev(boots), 4), "n": len(pairs)}


def coverage(hr: dict, level: str, L: float) -> float:
    """Coverage of the central L range pooled over the scored start years, from the humming cells."""
    i = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9].index(L)
    n = hits = 0
    for o in ORIGINS:
        c = hr["cells"].get(f"{level}|total|origin={o}")
        if c:  # per-state counts [n, hits at each level, PIT bins]: exact hits
            for v in c["clusters"].values():
                n += v[0]
                hits += v[1 + i]
    return hits / n


def paired(prod: list[dict], new: list[dict]) -> dict:
    """County MAE production minus candidate, paired by county and start year, SE clustered by state; skill vs last3."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    ps = [(r, nb[key(r)]) for r in prod if key(r) in nb]
    d = [abs(le(a["a"], a["m"])) - abs(le(b["a"], b["m"])) for a, b in ps]
    m, se = clustered(d, [a["s"] for a, _ in ps])
    mae = lambda rs, k: sum(abs(le(r["a"], r[k])) for r in rs) / len(rs)
    pr, nw = [a for a, _ in ps], [b for _, b in ps]
    return {"gain": round(m, 4), "se": round(se, 4), "mae_production": round(mae(pr, "m"), 4), "mae_candidate": round(mae(nw, "m"), 4),
            "mae_last3": round(mae(pr, "last3"), 4), "skill_vs_last3_production": round(mae(pr, "last3") - mae(pr, "m"), 4),
            "skill_vs_last3_candidate": round(mae(nw, "last3") - mae(nw, "m"), 4), "n": len(ps)}


def state_paired(hp: dict, hc: dict) -> dict:
    """Statewide five-year totals: MAE production minus candidate (paired by state and start year, SE by state); skill vs last1."""
    cols = ["o", "s", "a", "p10", "m", "p90", "avg5", "last3", "last1", "drift", "trend10"]
    rp = {(r[0], r[1]): dict(zip(cols, r)) for r in hp["state_rows"] if r[0] in ORIGINS}
    rc = {(r[0], r[1]): dict(zip(cols, r)) for r in hc["state_rows"] if r[0] in ORIGINS}
    ks = sorted(set(rp) & set(rc))
    d = [abs(le(rp[k]["a"], rp[k]["m"])) - abs(le(rc[k]["a"], rc[k]["m"])) for k in ks]
    m, se = clustered(d, [k[1] for k in ks])
    mae = lambda rs, f: sum(abs(le(r["a"], r[f])) for r in rs) / len(rs)
    P, C = [rp[k] for k in ks], [rc[k] for k in ks]
    return {"gain": round(m, 4), "se": round(se, 4), "mae_production": round(mae(P, "m"), 4), "mae_candidate": round(mae(C, "m"), 4),
            "mae_last1": round(mae(P, "last1"), 4), "skill_vs_last1_production": round(mae(P, "last1") - mae(P, "m"), 4),
            "skill_vs_last1_candidate": round(mae(C, "last1") - mae(C, "m"), 4), "n": len(ks)}


def bias_types(rows: list[dict]) -> dict:
    return {t: round(st.median(le(r["a"], r["m"]) for r in rows if r["t"] == t), 4) for t in TYPES}


def evaluate(prod: dict, cand: dict, hp: dict, hc: dict, retro: list[dict]) -> dict:
    """The pre-registered rule (E-121 entry of validation/experiments.json)."""
    P, C = [r for r in prod["rows"] if r["o"] in ORIGINS], [r for r in cand["rows"] if r["o"] in ORIGINS]
    pooled, bust, expn = bias_reduction(P, C), bias_reduction(P, C, BUST), bias_reduction(P, C, EXPANSION)
    cp, sp = paired(P, C), state_paired(hp, hc)
    cov = {f"{lvl}_{int(L * 100)}": {"production": round(coverage(hp, lvl, L), 4), "candidate": round(coverage(hc, lvl, L), 4)} for lvl in ["county", "state"] for L in [0.8, 0.5]}
    bt_p, bt_c = bias_types(P), bias_types(C)
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in P if r["o"] in BUST}
    both = [r for r in C if r["o"] in BUST and key(r) in pd_]
    dm, dse = clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    cr = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in CASES), st.mean(cr[k]["is_over_actual"] for k in CASES)
    left = [k for k in CASES if c0[k]["inside_80"] and not cr[k]["inside_80"]]
    t1 = pooled["reduction"] > pooled["bootstrap_se"] or (abs(pooled["candidate"]) <= 0.05 and abs(pooled["candidate"]) <= abs(pooled["production"]) + 0.01)
    gates = {
        "T1_pooled_bias": t1,
        "T2_bias_bust_and_expansion_each_reduced_by_1se": bust["reduction"] > bust["bootstrap_se"] and expn["reduction"] > expn["bootstrap_se"],
        "T3_county_skill_vs_last3_up_by_1se": cp["gain"] > cp["se"],
        "T4_state_skill_vs_last1_up_by_1se": sp["gain"] > sp["se"],
        "N1_coverage_80_county_and_state": all(abs(cov[f"{l}_80"]["candidate"] - 0.8) <= abs(cov[f"{l}_80"]["production"] - 0.8) + 0.02 for l in ["county", "state"]),
        "N2_coverage_50_county_and_state": all(abs(cov[f"{l}_50"]["candidate"] - 0.5) <= abs(cov[f"{l}_50"]["production"] - 0.5) + 0.02 for l in ["county", "state"]),
        "N3_bias_by_county_type": all(abs(bt_c[t]) <= abs(bt_p[t]) + 0.02 for t in TYPES),
        "N4_retrocasts_1_05": is1 <= 1.05 * is0 and not left,
        "N5_downturn_guard": dm <= 0.05,
    }
    return {"bias_pooled": pooled, "bias_bust": bust, "bias_expansion": expn, "county": cp, "state": sp, "coverage": cov,
            "bias_by_type": {"production": bt_p, "candidate": bt_c}, "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
            "retrocasts": {"C0": list(c0.values()), NAME: list(cr.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
            "gates": gates, "passes_all": all(gates.values())}


def cmd_gates() -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    res = evaluate(load("bt_prod.json"), load("bt_E121.json"), load("hr_prod.json"), load("hr_E121.json"), load("retro.json"))
    heads = {}
    for n in ["before", NAME]:
        for s in ["42", "33"]:
            run = json.loads((OUT / f"headline_{n}/run_{s}.json").read_text())
            b = run["baseline"]["five_year_total"]
            heads[f"{n}_{s}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")}}
    fits = json.loads((VAL / "fits.json").read_text())
    doc = {"id": "E-121", "decision_record": "D-155", "beta_production": fits["all"]["beta"], **res, "headlines_pa_nh_five_year": heads}
    doc["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    (VAL / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change", "beta_production"]}, indent=1))
    print(json.dumps(doc["retrocasts"]["mean_is_over_actual"]), json.dumps(heads))
    print(doc["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"fetch": cmd_fetch, "signal": cmd_signal, "rows": cmd_rows, "fit": cmd_fit, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
