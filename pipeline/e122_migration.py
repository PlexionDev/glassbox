"""E-122 (D-156): lagged net migration, as published, as a baseline cycle driver (Paul, 2026-10-17).

What:   fetch    downloads every Census county totals vintage with components of change (V2005-V2009, V2011-V2022;
                 adapters/national/census_popest_components_asof.py), its file layout, and the IRS SOI migration zips
                 2011-2012 ... 2019-2020 (adapters/national/irs_soi_state_migration.py) into data/raw_asof/e122/
                 (git-ignored; cached), logging URL, bytes and SHA-256.
        build    writes outputs/e122/signal.json and validation/experiments/e122/signal.json: for every back-test start
                 year 2005-2019 (information date 1 June of the year after, when that year's county permits are public,
                 pipeline/retrocast.py SERIES) and every tuning retrocast (its as-of date), each state's lagged net
                 migration rate m = mean over the vintage's last (up to) three full July-to-July years of
                 net migration / population on the July 1 before, from the one Census vintage public then; plus the
                 IRS net domestic rate from the latest IRS pair public then (cross-check only), and
                 validation/experiments/e122/provenance.json.
        fit      the coefficient, out of sample (see the E-122 registration): for each scored start year o and state
                 s, beta from rows of OTHER states on E-058 start years whose outcome windows do not overlap o;
                 beta by Census region partially pooled toward the national beta.
        score / retro / headlines / humming / gates  (registered; see the entry in validation/experiments.json).
Mechanism (one, everywhere; D-136): each county's simulated futures are multiplied by exp(g x s), g = beta_r* x m_state
        an annual log drift from its state's lagged net migration rate, s = years from the last data year (the E-105
        anchor drift, keyed by state): every county of a state moves by the same factor, so county shares within the
        state are kept.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import statistics as st
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

from adapters.national import census_popest_components_asof as pep
from adapters.national import irs_soi_state_migration as irs
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/e122"
OUT = ROOT / "outputs/e122"
VAL = ROOT / "validation/experiments/e122"
START_YEARS = list(range(2005, 2020))
PRODUCTION_DATE = dt.date(2026, 10, 17)  # headline runs: the vintage public today (V2025)
PERMITS_PUBLIC_MONTH = 6  # pipeline/retrocast.py SERIES["permits_county_annual"]
LAG_YEARS = 3
RETRO = {"ca_adu_2017": "2016-12-31", "mpls_2040_2019": "2019-11-07", "nh_adu_2017": "2016-12-31",
         "houston_lot_size_2013": "2013-04-23", "portland_rip_2020": "2020-08-11", "austin_home_2023": "2023-12-06"}
STATES = sorted(["01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21",
                 "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39",
                 "40", "41", "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"])


def info_date(start_year: int) -> dt.date:
    return dt.date(start_year + 1, PERMITS_PUBLIC_MONTH, 1)


def _get(url: str, dest: Path) -> dict:
    prev = json.loads((RAW / "fetch_log.json").read_text()) if (RAW / "fetch_log.json").exists() else []
    old = {r["file"]: r for r in prev}
    if dest.exists() and dest.name in old and old[dest.name]["sha256"] == sha256_of(dest):
        return {k: old[dest.name][k] for k in ("url", "bytes", "sha256", "accessed")}
    return {**download(url, dest), "accessed": dt.date.today().isoformat()}


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    log = []
    for v in pep.VINTAGES:
        for url, name in [*pep.files(v), (pep.layout_url(v), f"layout_{v}_" + pep.layout_url(v).rsplit("/", 1)[-1])]:
            log.append({"source": "census_popest_components", "vintage": v, "file": name, **_get(url, RAW / name)})
    for p in irs.PAIRS:
        for url, name in irs.files(p):
            log.append({"source": "irs_soi_migration", "pair": p, "file": name, **_get(url, RAW / name)})
    (RAW / "fetch_log.json").write_text(json.dumps(log, indent=1))
    print(f"{len(log)} files")


def state_rates(v: int, tables: dict[int, pl.DataFrame]) -> dict[str, dict]:
    """Mean annual net migration rate over the vintage's last (up to) LAG_YEARS full July-to-July years."""
    t = tables[v].filter(pl.col("level") == "state")
    years = [y for y in range(v - LAG_YEARS + 1, v + 1) if y > pep.decade_base(v)]  # drop the partial April-July column
    out = {}
    for s in STATES:
        ts = t.filter(pl.col("geoid") == s)
        pop = dict(zip(ts["year"].to_list(), ts["population"].to_list()))
        rows = {r["year"]: r for r in ts.iter_rows(named=True)}
        rate = lambda k: sum(rows[y][k] / pop[y - 1] for y in years) / len(years)
        out[s] = {"m": round(rate("net_mig"), 6), "m_domestic": round(rate("domestic_mig"), 6),
                  "m_international": round(rate("international_mig"), 6), "years": years,
                  "population_last": pop[v]}
    return out


def cmd_build() -> None:
    log = json.loads((RAW / "fetch_log.json").read_text())
    for r in log:  # cached files must still match what was logged
        if sha256_of(RAW / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: SHA-256 changed since fetch")
    tables = {v: pep.clean(RAW, v) for v in pep.VINTAGES}
    irs_t = {p: irs.clean(RAW, p) for p in irs.PAIRS}
    irs_pub = {p: irs.public_date(RAW / irs.files(p)[0][1]) for p in irs.PAIRS}

    def at(d: dt.date) -> dict:
        v = pep.vintage_as_of(d)
        rates = state_rates(v, tables)
        ok = [p for p in irs.PAIRS if irs_pub[p] <= d]
        pair = max(ok, key=irs.filing_year) if ok else None
        if pair:
            it = {r["state"]: r["net_domestic"] for r in irs_t[pair].iter_rows(named=True)}
            fy = irs.filing_year(pair)
            # exemptions moving between filing years fy-1 and fy, per person: population from the same Census vintage,
            # July 1 of fy-1 if the vintage has it, else its last year
            for s in STATES:
                py = min(max(fy - 1, pep.decade_base(v)), v)
                pop = tables[v].filter((pl.col("level") == "state") & (pl.col("geoid") == s) & (pl.col("year") == py))["population"].item()
                rates[s]["irs_m_domestic"] = round(it[s] / pop, 6)
        return {"information_date": d.isoformat(), "vintage": v, "vintage_public": pep.public_date(v).isoformat(),
                "irs_pair": pair, "irs_public": irs_pub[pair].isoformat() if pair else None, "states": rates}

    sig = {"description": "E-122 lagged net migration rate by state as published on each information date (annual, per person; "
                          "m = net domestic + international; mean of the vintage's last up-to-3 full July-to-July years / population July 1 before)",
           "start_years": {str(o): at(info_date(o)) for o in START_YEARS},
           "retrocasts": {c: at(dt.date.fromisoformat(d)) for c, d in RETRO.items()},
           "as_of_2026_10_17": at(PRODUCTION_DATE)}
    # revision check: the same calendar year's rate as first published vs in Vintage 2019 / 2009 (reported)
    rev = []
    for v in pep.VINTAGES:
        last = {2000: 2009, 2010: 2020, 2020: 2025}[pep.decade_base(v)]
        if v == last:
            continue
        a, b = state_rates(v, tables), state_rates(last, tables)
        ya = a["06"]["years"][-1]
        tb = tables[last].filter((pl.col("level") == "state") & (pl.col("year").is_in([ya - 1, ya])))
        d = []
        for s in STATES:
            r = {x["year"]: x for x in tb.filter(pl.col("geoid") == s).iter_rows(named=True)}
            later = r[ya]["net_mig"] / r[ya - 1]["population"]
            first = tables[v].filter((pl.col("level") == "state") & (pl.col("geoid") == s) & (pl.col("year") == ya))["net_mig"].item() / \
                tables[v].filter((pl.col("level") == "state") & (pl.col("geoid") == s) & (pl.col("year") == ya - 1))["population"].item()
            d.append(abs(later - first))
        rev.append({"vintage": v, "year": ya, "compared_with": last, "mean_abs_revision_rate": round(sum(d) / len(d), 6), "max_abs_revision_rate": round(max(d), 6)})
    sig["revisions_first_published_vs_last_vintage_of_decade"] = rev
    # IRS vs Census domestic, across start-year x state (cross-check)
    xs = [(r["m_domestic"], r["irs_m_domestic"]) for o in sig["start_years"].values() for r in o["states"].values() if "irs_m_domestic" in r]
    if xs:
        n = len(xs); mx = sum(a for a, _ in xs) / n; my = sum(b for _, b in xs) / n
        cov = sum((a - mx) * (b - my) for a, b in xs); va = sum((a - mx) ** 2 for a, _ in xs); vb = sum((b - my) ** 2 for _, b in xs)
        sig["irs_cross_check"] = {"pairs": n, "correlation_census_domestic_vs_irs_domestic": round(cov / (va * vb) ** 0.5, 3),
                                  "note": "IRS lags the Census vintage public on the same date by one to three years; cross-check only, not an input"}
    OUT.mkdir(parents=True, exist_ok=True)
    VAL.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(sig, indent=1) + "\n"
    (OUT / "signal.json").write_text(txt)
    (VAL / "signal.json").write_text(txt)
    prov = {"description": "E-122 raw files (data/raw_asof/e122/, git-ignored; re-fetch with `uv run python -m pipeline.e122_migration fetch`)",
            "terms": {"census_popest_components": "U.S. Census Bureau, Population Estimates Program: public domain (17 U.S.C. 105), keyless",
                      "irs_soi_migration": "IRS Statistics of Income, Migration Data: U.S. Government work, public domain (17 U.S.C. 105), keyless"},
            "vintage_public_dates": {str(v): {"release": pep.RELEASE[v], "public_from": pep.public_date(v).isoformat()} for v in pep.VINTAGES},
            "irs_public_dates": {p: irs_pub[p].isoformat() for p in irs.PAIRS},
            "files": log}
    (VAL / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    for o, x in sig["start_years"].items():
        print(o, x["vintage"], x["irs_pair"])
    print(sig.get("irs_cross_check"))


# ---------------------------------------------------------------------------------------------------------------------
# Experiment (registered before any result; rule in the E-122 entry of validation/experiments.json)
# ---------------------------------------------------------------------------------------------------------------------
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
BUST = [2005, 2006, 2007, 2008, 2009]
EXPANSION = list(range(2010, 2020))
H = 5
TYPES = ["rural", "suburban", "urban"]
BETA_GRID = [round(-10 + 0.25 * i, 2) for i in range(121)]  # -10 ... +20
N0 = 2000  # regional pooling: county-start-years worth of the national coefficient (E-105's drift pooling constant)
REGION = {s: r for r, ss in {
    "northeast": ["09", "23", "25", "33", "34", "36", "42", "44", "50"],
    "midwest": ["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"],
    "south": ["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"],
    "west": ["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"]}.items() for s in ss}
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
NAME = "E122"


def _yaml_anchor() -> dict:
    """Production anchor settings from assumptions/baseline.yaml (E-117); the candidate keeps them and adds the drift."""
    import yaml
    ps = {q["id"]: q["value"] for q in yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"]}
    if "anchor_weight" not in ps:
        raise SystemExit("assumptions/baseline.yaml has no anchor_weight: E-122 is registered against the production baseline with E-117")
    return {"weight": ps["anchor_weight"], "pooling_k": ps.get("anchor_pooling_k", 0), "place_weight": ps.get("anchor_weight_place")}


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


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def drift_factor(ym: list[float], g: float) -> float:
    """Five-year-total factor of an annual log drift g applied to year h (1..5) of the annual medians (approximate)."""
    t = sum(ym)
    return sum(y * math.exp(g * (h + 1)) for h, y in enumerate(ym)) / t if t > 0 else 1.0


def signal() -> dict:
    return json.loads((VAL / "signal.json").read_text())


def cell_sums(rows: list[dict], sig: dict) -> dict:
    """Sum of |log error| over each (start year, state) cell for every beta on the grid (production rows, E-058 years)."""
    cells: dict = {}
    for r in rows:
        if r["o"] not in E058:
            continue
        m = sig["start_years"][str(r["o"])]["states"][r["s"]]["m"]
        c = cells.setdefault((r["o"], r["s"]), [0.0] * len(BETA_GRID) + [0])
        for i, b in enumerate(BETA_GRID):
            c[i] += abs(le(r["a"], r["m"] * drift_factor(r["ym"], b * m)))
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
        by_r[reg] = {"own": br, "n": nr, "pooled": round((nr * (br if br is not None else 0) + N0 * b) / (nr + N0), 4)}
    return {"national": b, "n": n, "regions": by_r}


def cmd_fit() -> None:
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    sig = signal()
    cells = cell_sums(rows, sig)
    folds, files = {}, {}
    prodA = _yaml_anchor()
    for o in START_YEARS:
        fit_os = [x for x in E058 if x != o and abs(x - o) >= H]
        per = {}
        for s in STATES:
            f = fit_beta(cells, fit_os, s)
            beta = f["regions"][REGION[s]]["pooled"]
            per[s] = {"beta": beta, "national": f["national"], "m": sig["start_years"][str(o)]["states"][s]["m"],
                      "g": round(beta * sig["start_years"][str(o)]["states"][s]["m"], 6)}
        folds[str(o)] = {"fit_start_years": fit_os, "states": per}
        files[str(o)] = {"weight": prodA["weight"], "pooling_k": prodA["pooling_k"], "drift_state": {s: v["g"] for s, v in per.items()}}
    allfit = fit_beta(cells, E058, None)
    loso = {s: fit_beta(cells, E058, s)["regions"][REGION[s]]["pooled"] for s in STATES}  # retrocasts and headlines: own state out
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "fits.json").write_text(json.dumps({
        "description": "E-122 coefficients: per scored start year and state, fitted on E-058 start years whose outcome windows do not overlap it, OTHER states only; regional beta pooled toward national: (n_r beta_r + N0 beta) / (n_r + N0)",
        "grid": [BETA_GRID[0], BETA_GRID[-1], 0.25], "pooling_n0": N0, "regions": REGION,
        "all_e058_all_states": allfit, "all_e058_leave_state_out": loso, "by_start_year": folds}, indent=1) + "\n")
    (OUT / "anchor_E122.json").write_text(json.dumps({"by_origin": files}, indent=1))
    print(json.dumps({"all": allfit, "betas_by_start_year": {o: sorted({v["beta"] for v in f["states"].values()}) for o, f in folds.items()}}, indent=1))


def cmd_score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "bt_prod.json").exists():
        backtest(START_YEARS, "prod", None)
    if (OUT / "anchor_E122.json").exists():
        backtest(START_YEARS, NAME, OUT / "anchor_E122.json")


def case_anchor(case_id: str, state: str, sig_states: dict, beta: float) -> Path:
    a = _yaml_anchor()
    f = {"all": {"weight": a["weight"], "pooling_k": a["pooling_k"], "drift_state": {state: round(beta * sig_states[state]["m"], 6)}}}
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
        st = case["state"]
        cmd += ["--baseline-anchor", str(case_anchor(case_id, st, signal()["retrocasts"][case_id]["states"], fits["all_e058_leave_state_out"][st]).relative_to(ROOT))]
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
    sig = signal()["as_of_2026_10_17"]["states"]
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e122/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-anchor", str(case_anchor(f"headline_{s}", s, sig, fits["all_e058_all_states"]["regions"][REGION[s]]["pooled"]).relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr[-3000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


def clustered(d: list[float], g: list[str]) -> tuple[float, float]:
    n = len(d)
    m = sum(d) / n
    sums: dict[str, float] = {}
    for x, k in zip(d, g):
        sums[k] = sums.get(k, 0.0) + x - m
    G = len(sums)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in sums.values())) / n


def bias_change(prod: list[dict], new: list[dict], keep, reps: int = 2000, seed: int = 122) -> dict:
    """|median signed log error| production minus candidate on the paired rows kept; SE from a state-block bootstrap."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    pairs = [(le(r["a"], r["m"]), le(nb[key(r)]["a"], nb[key(r)]["m"]), r["s"]) for r in prod if keep(r) and key(r) in nb]
    red = lambda ps: abs(st.median(p[0] for p in ps)) - abs(st.median(p[1] for p in ps))
    by_s: dict = {}
    for p in pairs:
        by_s.setdefault(p[2], []).append(p)
    states = sorted(by_s)
    rng = random.Random(seed)
    boots = sorted(red([p for s in (rng.choice(states) for _ in states) for p in by_s[s]]) for _ in range(reps))
    return {"production": round(st.median(p[0] for p in pairs), 4), "candidate": round(st.median(p[1] for p in pairs), 4),
            "reduction": round(red(pairs), 4), "bootstrap_se": round(st.pstdev(boots), 4), "n": len(pairs), "states": len(states)}


def paired_mae(prod: list[dict], new: list[dict], keyf, pf, keep=lambda r: True) -> dict:
    nb = {keyf(r): r for r in new}
    d, g = [], []
    for r in prod:
        k = keyf(r)
        if keep(r) and k in nb:
            d.append(abs(pf(r)) - abs(pf(nb[k])))
            g.append(r["s"] if isinstance(r, dict) else r[1])
    m, se = clustered(d, g)
    return {"production_minus_candidate": round(m, 4), "se_clustered_by_state": round(se, 4), "n": len(d)}


def coverage(hr: dict, level: str) -> dict:
    c = hr["cells"][f"{level}|total|all"]["coverage"]
    lv = hr["levels"]
    return {"50": c[lv.index(0.5)], "80": c[lv.index(0.8)], "n": hr["cells"][f"{level}|total|all"]["n"]}


def state_rows(hr: dict) -> list[dict]:
    cols = hr["state_columns"]
    return [dict(zip(cols, r)) for r in hr["state_rows"]]


def summary(bt: dict, hr: dict) -> dict:
    rows = bt["rows"]
    sub = lambda os: [r for r in rows if r["o"] in os]
    b = lambda rs: round(st.median(le(r["a"], r["m"]) for r in rs), 4)
    srows = state_rows(hr)
    return {"county_mae": round(st.mean(abs(le(r["a"], r["m"])) for r in rows), 4),
            "county_mae_last3": round(st.mean(abs(le(r["a"], r["last3"])) for r in rows), 4),
            "statewide_mae": round(st.mean(abs(le(r["a"], r["p50"])) for r in srows), 4),
            "statewide_mae_last1": round(st.mean(abs(le(r["a"], r["last1"])) for r in srows), 4),
            "bias_full_cycle": b(rows), "bias_bust": b(sub(BUST)), "bias_expansion": b(sub(EXPANSION)), "bias_e058": b(sub(E058)),
            "bias_by_type": {t: b([r for r in rows if r["t"] == t]) for t in TYPES},
            "bias_by_type_e058": {t: b([r for r in sub(E058) if r["t"] == t]) for t in TYPES},
            "coverage_county": coverage(hr, "county"), "coverage_state": coverage(hr, "state"),
            "downturn_county_mae": round(st.mean(abs(le(r["a"], r["m"])) for r in sub(BUST)), 4),
            "bias_by_start_year": {o: b(sub([o])) for o in START_YEARS}, "rows": len(rows), "states": len({r["s"] for r in rows})}


def cmd_gates() -> None:
    load = lambda n: (json.loads((OUT / f"bt_{n}.json").read_text()), json.loads((OUT / f"hr_{n}.json").read_text()))
    (pb, ph), (cb, ch) = load("prod"), load(NAME)
    P, C = summary(pb, ph), summary(cb, ch)
    pr, cr = pb["rows"], cb["rows"]
    key = lambda r: (r["o"], r["g"])
    T = {
        "T1_pooled_bias_full_cycle": bias_change(pr, cr, lambda r: True),
        "T2a_bias_bust_2005_2009": bias_change(pr, cr, lambda r: r["o"] in BUST),
        "T2b_bias_expansion_2010_2019": bias_change(pr, cr, lambda r: r["o"] in EXPANSION),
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
    res = {"id": "E-122", "decision_record": "D-156", "candidate": "annual log drift g = beta_region* x lagged state net migration rate (as published), on top of production (E-117 anchor)",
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
    ap.add_argument("cmd", choices=["fetch", "build", "score", "fit", "retro", "headlines", "gates"])
    {"fetch": cmd_fetch, "build": cmd_build, "score": cmd_score, "fit": cmd_fit, "retro": cmd_retro, "headlines": cmd_headlines,
     "gates": cmd_gates}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
