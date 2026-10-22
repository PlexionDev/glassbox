"""E-181 (P2.7, D-269): district allocation by construction location, scored on independently observed permit locations.

What:   Within a county, where do its new homes go? Candidate (P2.7): each part's mean share comes from where homes were
        built before, by building type: m_j = (H5_j + A x P_j) / (H5 + A), with H5_j the part's permits of that type in
        the five years up to the origin and P_j = (H10_j + B / n) / (H10 + B) its share of all permits over the ten years up
        to the origin (from 1990; n parts); A = 5, B = 1. The county's homes are split by cli/district-split-e181.ts
        residualSplit: each part's expected homes x = m x N moved by a measured log error, then rescaled to the county
        total. The errors are measured on the same rule one window earlier (origin - 5, outcome years origin - 4 ..
        origin): r = ln(y + 1) - ln(x + 1) for every place of the counties with 2+ places and 20+ permits, percentile
        grids by building type, county density class and band of x (bins under 50 errors pool classes, then bands), widened
        about their median by 10% (SPREAD, fixed on development data). Nothing is fitted on a scored window.
        Benchmark: E-177's adopted split (validation/district_allocation_e177.json, parameters unchanged), on start-year
        population shares.
Data:   Census BPS annual place files 1990-2024 (data/raw/census_bps_place_national; release archive). Files before 2007
        carry no FIPS place and no population (2007 is the first file with both): places are linked by the BPS 6-digit ID
        to the loaded 2007-2024 files (identifiers only), which give the FIPS place code (latest) and, for the benchmark,
        the population (the earliest positive value, for a window starting before 2007; disclosed). A place with no
        2007+ row cannot be placed and is left out of its county's split (both methods).
Test:   test (i): the actual five-year county total (the places of the split) is supplied; each tested place's homes
        against the two methods' 80% and 50% ranges and medians. Tested places: 2020 blocks with people wholly inside one
        state House district (FIPS place), a 12-month report in each outcome year. Counties: 2+ places, total >= 20.
        Held-out origins 1999-2014 (outcome years 2000-2019); 2020-2024 is development data (Paul, 2026-10-22).
Seals:  sealed counties (every year), sealed places (by FIPS place, or by 6-digit ID through the link) and masked states
        dropped on identifiers before any value is read.
Usage:  uv run --frozen python -m pipeline.district_allocation_e181 dev | score | counts | production | finalize RUNS_DIR GOLDEN_DIFF GOLDEN_RUN_DIR...
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from pipeline import protocol_v2 as P
from pipeline.district_allocation import E177_BASIS, RAW, REGIONS, _sealed_places, county_class, wholly_in_one_district
from pipeline.no_inspection import is_masked
from pipeline.sealed import sealed_rules

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/district_allocation_e181.json"
DEV_OUT = ROOT / "validation/p2/e181_development.json"
REGISTRATION = ROOT / "validation/registrations/e181_registration.json"
EVAL_DIR = ROOT / "data/eval/e181"
E177 = ROOT / "validation/district_allocation_e177.json"
A_PRIOR, B_PRIOR = 5.0, 1.0
SIMS, SEED = 2000, 181
MIN_TOTAL = 20
TEST_II_WHY = ("Paul (2026-10-22) judges P2.7 on test (i); and the saved county forecasts (cycle_bias) are all building types only, at origins 2005-2014 "
               "within the held-out years: 2 independent periods, under the 4 a PASS needs")
FIRST_YEAR = 1990
HELD_OUT_ORIGINS = list(range(1999, 2015))
TEST_II_ORIGINS = list(range(2005, 2015))  # the saved county back-test (cycle_bias) origins whose outcomes end by 2019
CYCLE_BIAS = ROOT / "data/eval/cycle_bias/backtest_2005_2020.json.gz"
DEV_ORIGIN = 2019
HORIZON = 5
TYPES = ("all", "1", "2", "3-4", "5+")
BAND_EDGES = (1, 5, 25, 125)  # cli/district-split-e181.ts BAND_EDGES
MIN_BIN = 50
SPREAD = 1.1  # measured errors widened about their median by 10% (development choice: 80% coverage on 2020-2024)
GRID = [i / 100 for i in range(101)]
DEV_VARIANTS = [  # development data only (origin 2019, outcome years 2020-2024), all-types rows, n = 4,853; benchmark E-177 WIS 0.999, coverage 77.2%
    {"variant": "Dirichlet-multinomial, concentration by moments on the earlier window's errors", "wis": 0.960, "coverage_80": 0.670, "kept": False},
    {"variant": "measured log errors, spread 1.0", "wis": 0.510, "coverage_80": 0.771, "kept": False},
    {"variant": "measured log errors, spread 1.15", "wis": 0.508, "coverage_80": 0.814, "kept": False},
    {"variant": "measured log errors, spread 1.3", "wis": 0.511, "coverage_80": 0.846, "kept": False},
    {"variant": "measured log errors, spread 1.1 (registered)", "wis": 0.508, "coverage_80": 0.800, "kept": True},
]


def _years_needed(origins: list[int]) -> range:
    return range(max(FIRST_YEAR, min(origins) - 14), max(origins) + HORIZON + 1)


def load(years: range, values: bool = True) -> dict[int, list[dict]]:
    """Rows per year: county, id6, fips (2008+), pop, months and (values=True) units by type. Sealed and masked rows
    dropped unread; with values=False no units, buildings or value column is read."""
    sc = {r["prefix"] for r in sealed_rules()}
    sp = _sealed_places()
    raw: dict[int, list[tuple]] = {}
    link: dict[str, tuple[int, str, int]] = {}  # id6 -> (year, fips, pop) from 2007+ files: fips latest, pop earliest positive
    for y in sorted(set(years) | set(range(2008, 2025))):  # 2007 joins when loaded (both score and development load it)
        recs = []
        for _, rr in REGIONS:
            with (RAW / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                fc = h.index("FIPS Place") if "FIPS Place" in h else None
                pc = h.index("Pop") if "Pop" in h else None
                mc = h.index("Number of")
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit():
                        continue
                    st = rec[1].strip().zfill(2)
                    recs.append((st, st + rec[3].strip().zfill(3), st + rec[2].strip(),
                                 st + rec[fc].strip().zfill(5) if fc is not None else None,
                                 rec[pc].strip() if pc is not None else None, rec[mc].strip(), rec))
                    if fc is not None:
                        pop = int(rec[pc].strip()) if rec[pc].strip().isdigit() else 0
                        old = link.get(st + rec[2].strip())
                        link[st + rec[2].strip()] = (y, st + rec[fc].strip().zfill(5), old[2] if old and old[2] > 0 else pop)
        raw[y] = recs
    out: dict[int, list[dict]] = {}
    for y in years:
        rows = []
        for st, county, id6, fips, pop, months, rec in raw[y]:
            fp = fips or (link.get(id6) or (None, None, 0))[1]
            if (any(county.startswith(p) for p in sc) or (fp and fp in sp) or f"state:{st}" in sp or is_masked(st)
                    or county.endswith("000")):
                continue  # identifiers only: nothing below is read for a dropped row
            ln = link.get(id6)
            p = (int(pop) if pop and pop.isdigit() else 0) if pop is not None else (ln[2] if ln else 0)
            u = [int(rec[i]) for i in (-23, -20, -17, -14)] if values else None  # units: 1, 2, 3-4, 5+ (imputed where not reported)
            rows.append({"county": county, "id6": id6, "fips": fp, "pop": p, "months": months, "u": u, "linked": ln is not None})
        out[y] = rows
    return out


def _tcount(u: list[int], t: str) -> int:
    return sum(u) if t == "all" else u[("1", "2", "3-4", "5+").index(t)]


class Data:
    def __init__(self, years: range):
        self.rows = load(years)
        self.hist: dict[str, dict[int, list[int]]] = defaultdict(dict)
        self.months: dict[str, dict[int, str]] = defaultdict(dict)
        for y, rs in self.rows.items():
            for r in rs:
                self.hist[r["id6"]][y] = r["u"]
                self.months[r["id6"]][y] = r["months"]

    def total(self, id6: str, years: range, t: str) -> int:
        h = self.hist.get(id6, {})
        return sum(_tcount(h[y], t) for y in years if y in h)

    def universe(self, start_year: int) -> dict[str, list[dict]]:
        """County -> places of the window's start-year file that can be placed and have a population (both methods)."""
        g = defaultdict(list)
        for r in self.rows[start_year]:
            if r["linked"] and r["pop"] > 0:
                g[r["county"]].append(r)
        return {c: sorted(v, key=lambda r: r["id6"]) for c, v in g.items() if len(v) >= 2}

    def mean_shares(self, places: list[dict], origin: int, t: str) -> list[float]:
        n = len(places)
        h5 = [self.total(p["id6"], range(origin - 4, origin + 1), t) for p in places]
        h10 = [self.total(p["id6"], range(max(FIRST_YEAR, origin - 9), origin + 1), "all") for p in places]
        H5, H10 = sum(h5), sum(h10)
        prior = [(x + B_PRIOR / n) / (H10 + B_PRIOR) for x in h10]
        return [(a + A_PRIOR * q) / (H5 + A_PRIOR) for a, q in zip(h5, prior)]


def _band(x: float) -> int:
    return sum(1 for e in BAND_EDGES if x >= e)


def residual_grids(d: Data, origin: int, cls: dict[str, str]) -> dict[str, list[float]]:
    """Measured allocation errors of the rule one window earlier: for each place of the counties with 2+ places and a
    total of 20+, r = ln(y + 1) - ln(x + 1), x = m x N its expected homes; percentile grids (0..100) by building type,
    density class and band of x. A bin with fewer than MIN_BIN errors takes the type's all-class bin of the same band,
    then the type's all-class, all-band errors."""
    o0 = origin - HORIZON
    res = defaultdict(list)
    for county, places in d.universe(o0 + 1).items():
        c = cls.get(county, "rural")
        for t in TYPES:
            y = [d.total(p["id6"], range(o0 + 1, o0 + HORIZON + 1), t) for p in places]
            N = sum(y)
            if N < MIN_TOTAL:
                continue
            for mj, yj in zip(d.mean_shares(places, o0, t), y):
                x = mj * N
                r = math.log(yj + 1) - math.log(x + 1)
                for k in ((t, c, _band(x)), (t, "all", _band(x)), (t, "all", "any")):
                    res[k].append(r)
    out = {}
    for t in TYPES:
        for c in ("rural", "suburban", "urban", "all"):
            for b in range(len(BAND_EDGES) + 1):
                v = next((res[k] for k in ((t, c, b), (t, "all", b), (t, "all", "any")) if len(res[k]) >= MIN_BIN), res[(t, "all", "any")])
                v = sorted(v)
                if not v:
                    raise SystemExit(f"E-181: no measured errors for type {t} at origin {origin} (registered: stop, never a zero grid)")
                med = P.quantile(v, 0.5)
                out[f"{origin}|{t}|{c}|{b}"] = [med + SPREAD * (P.quantile(v, q) - med) for q in GRID]
    return out


def build(d: Data, origins: list[int]) -> tuple[list[dict], list[dict], dict]:  # noqa: C901
    """Simulation tasks (no outcomes) and the scored rows' identities and actuals (kept on the Python side)."""
    cls = county_class()
    units = wholly_in_one_district()
    e177 = json.loads(E177.read_text())
    tasks, rows, grids = [], [], {}
    for o in origins:
        grids |= residual_grids(d, o, cls)
        out_years = range(o + 1, o + HORIZON + 1)
        for county, places in sorted(d.universe(o + 1).items()):
            test = [j for j, p in enumerate(places) if p["fips"] in units
                    and all(d.months[p["id6"]].get(y) == "12" for y in out_years)]
            if not test:
                continue
            c = cls.get(county, "rural")
            pops = [p["pop"] for p in places]
            P_ = sum(pops)
            comps = None
            if county in E177_BASIS:
                ins = [j for j, p in enumerate(places) if p["fips"] in E177_BASIS[county]]
                comps = [x for x in ([j for j in range(len(places)) if j not in ins], ins) if x]
            for t in TYPES:
                y = [d.total(p["id6"], out_years, t) for p in places]
                N = sum(y)
                if N < MIN_TOTAL:
                    continue
                key = f"{o}:{county}:{t}"
                tasks.append({"key": key, "N": N, "m": d.mean_shares(places, o, t), "grid": f"{o}|{t}|{c}",
                              "p": [x / P_ for x in pops], "zl": e177["zero_logit"].get(c, e177["zero_logit"]["all"]),
                              "kp": e177["kappa_positive"].get(c, e177["kappa_positive"]["all"]), "comps": comps, "test": test})
                for i, j in enumerate(test):
                    rows.append({"key": key, "i": i, "origin": o, "county": county, "state": county[:2], "class": c, "type": t,
                                 "id6": places[j]["id6"], "y": y[j]})
    return tasks, rows, grids


def build_test_ii(d: Data, tasks_i: list[dict], rows_i: list[dict]) -> tuple[list[dict], list[dict]]:
    """Test (ii), reported only: the same tested places and splits (all building types), with the county total drawn from
    the saved production back-test (cycle_bias: median and 80% range of the county's five-year BPS total, a lognormal on
    log(units + 1) through them) times the places' share of the county's permits in the five years up to the origin."""
    from pipeline.sealed import read_county_permits
    fc = {(r["g"], r["o"]): r for r in json.load(gzip.open(CYCLE_BIAS))["rows"]}
    cp = read_county_permits(columns=["geoid", "year", "units_total"])
    ctot = {(g, y): u for g, y, u in cp.iter_rows()}
    tasks, rows = [], []
    by_key = defaultdict(list)
    for r in rows_i:
        by_key[r["key"]].append(r)
    for t in tasks_i:
        o, county, ty = t["key"].split(":")
        o = int(o)
        f = fc.get((county, o))
        if ty != "all" or o not in TEST_II_ORIGINS or not f:
            continue
        hist_c = sum(ctot.get((county, y), 0) for y in range(o - 4, o + 1))
        places = [p for p in d.universe(o + 1)[county]]
        hist_p = sum(d.total(p["id6"], range(o - 4, o + 1), "all") for p in places)
        r_ = min(1.0, hist_p / hist_c) if hist_c > 0 else 1.0
        lo, md, hi = (math.log1p(max(0.0, f[k])) for k in ("p10", "m", "p90"))
        sig = max(1e-6, (hi - lo) / (2 * 1.2815515655446004))
        tasks.append({**t, "key": "ii:" + t["key"], "ln": [md, sig, r_]})
        rows += [{**r, "key": "ii:" + t["key"]} for r in by_key[t["key"]]]
    return tasks, rows


def simulate(tasks: list[dict], grids: dict) -> dict:
    with tempfile.TemporaryDirectory() as td:
        inp, outp = Path(td) / "tasks.json", Path(td) / "out.json"
        inp.write_text(json.dumps({"sims": SIMS, "seed": SEED, "tasks": tasks, "grids": grids}))
        subprocess.run(["node", str(ROOT / "cli/district-allocation-e181.ts"), str(inp), str(outp)], check=True, cwd=ROOT)
        return json.loads(outp.read_text())


def scored_rows(rows: list[dict], sims: dict) -> list[dict]:
    lv = (0.1, 0.25, 0.5, 0.75, 0.9)
    out = []
    for r in rows:
        s = sims[r["key"]]
        out.append({**r, "qc": dict(zip(lv, s["cand"][r["i"]])), "qb": dict(zip(lv, s["bench"][r["i"]]))})
    return out


def _paired(rows: list[dict], metric: str) -> list[dict]:
    def val(y, q):
        if metric == "wis":
            return P.wis(y, q)["wis"]
        if metric == "coverage":
            return 1.0 if q[0.1] <= y <= q[0.9] else 0.0
        return math.log((y + 1) / (max(0.0, q[0.5]) + 1))
    return [{"origin": r["origin"], "state": r["state"], "cand": val(r["y"], r["qc"]), "bench": val(r["y"], r["qb"])} for r in rows]


def metrics(rows: list[dict]) -> dict:
    def sr(sel, k):
        return P.score_rows([{"y": r["y"], "q": r[k]} for r in sel])
    out = {}
    groups = {"all_types_rows": [r for r in rows if r["type"] == "all"], "building_type_rows": [r for r in rows if r["type"] != "all"]}
    groups |= {f"type {t}": [r for r in rows if r["type"] == t] for t in TYPES}
    groups |= {f"class {c}": [r for r in rows if r["type"] == "all" and r["class"] == c] for c in ("rural", "suburban", "urban")}
    for g, sel in groups.items():
        out[g] = {"n": len(sel), "states": len({r["state"] for r in sel}), "candidate": sr(sel, "qc"), "benchmark": sr(sel, "qb")} if sel else {"n": 0}
    return out


def dev() -> dict:
    d = Data(_years_needed([DEV_ORIGIN]))
    tasks, rows, grids = build(d, [DEV_ORIGIN])
    rs = scored_rows(rows, simulate(tasks, grids))
    rep = {"experiment": "E-181", "what": "development run: origin 2019, outcome years 2020-2024 (development data, Paul 2026-10-22); "
           "the rule reads 2005-2019 place permits as inputs (history and the error-measuring window), as at any origin; no held-out window is scored",
           "constants": {"A": A_PRIOR, "B": B_PRIOR, "sims": SIMS, "seed": SEED, "spread": SPREAD, "band_edges": BAND_EDGES, "min_bin": MIN_BIN},
           "development_variants": DEV_VARIANTS, "tasks": len(tasks), "metrics": metrics(rs)}
    DEV_OUT.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


GUARDED = ["validation/registrations/e181_registration.json", "pipeline/district_allocation_e181.py", "cli/district-split-e181.ts",
           "cli/district-allocation-e181.ts", "validation/district_allocation_e181.json"]


def _git(*a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def score() -> dict:
    rep = json.loads(OUT.read_text())
    if "score" in rep or "score_started" in rep or (EVAL_DIR / "rows.json.gz").exists():
        raise SystemExit("E-181 is scored once: a score was already started or written")
    reg = json.loads(REGISTRATION.read_text())
    if P.check_registration(reg):
        raise SystemExit("E-181 registration does not pass the protocol v2 check")
    if _git("status", "--porcelain", "--", *GUARDED).stdout.strip():
        raise SystemExit("E-181: the registration, scorer, split or result file has uncommitted changes")
    head = _git("rev-parse", "HEAD").stdout.strip()
    if _git("merge-base", "--is-ancestor", "HEAD", "origin/stageV/p2-districts").returncode != 0:
        raise SystemExit("E-181: HEAD is not on the pushed branch; push the registration before scoring")
    import hashlib
    rep["score_started"] = {"commit": head, "registration_sha256": hashlib.sha256(REGISTRATION.read_bytes()).hexdigest()}
    OUT.write_text(json.dumps(rep, indent=1) + "\n")  # the once-only marker, before any held-out value is read
    d = Data(_years_needed(HELD_OUT_ORIGINS))
    tasks, rows, grids = build(d, HELD_OUT_ORIGINS)
    t2, r2 = build_test_ii(d, tasks, rows)
    sims = simulate(tasks + t2, grids)
    rs, rs2 = scored_rows(rows, sims), scored_rows(r2, sims)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    with gzip.open(EVAL_DIR / "rows.json.gz", "wt") as f:  # saved forecasts (P0): every scored row's quantiles and actual
        json.dump([{k: v for k, v in r.items()} | {"qc": [r["qc"][x] for x in (0.1, 0.25, 0.5, 0.75, 0.9)],
                                                    "qb": [r["qb"][x] for x in (0.1, 0.25, 0.5, 0.75, 0.9)]} for r in rs], f)
    adequate = reg["adequacy"]["pass_possible"] is True
    margins = reg["margins"]
    tests = {}
    for n in reg["noninferiority"]:
        sel = [r for r in rs if (r["type"] == "all") == (n["subset"] == "all_years")]
        mg = margins[n["margin"]]["value"]
        tests[n["id"]] = P.noninferiority(_paired(sel, n["metric"]), mg, metric=n["metric"], horizon=HORIZON,
                                          adequate=adequate, seed=SEED)
    bias = [r for r in rs if r["type"] == "all"]
    reported = {"bias_county_test_i": P.noninferiority(_paired(bias, "bias"), 0.02, metric="bias", horizon=HORIZON, adequate=adequate, seed=SEED),
                "test_ii": {"why_not_gated": TEST_II_WHY, "origins": [TEST_II_ORIGINS[0], TEST_II_ORIGINS[-1]], "rows": len(rs2),
                            "metrics": metrics(rs2),
                            "wis_all_types": P.noninferiority(_paired(rs2, "wis"), 0.01, metric="wis", horizon=HORIZON, adequate=False, seed=SEED),
                            "coverage_all_types": P.noninferiority(_paired(rs2, "coverage"), 2, metric="coverage", horizon=HORIZON, adequate=False, seed=SEED)}}
    result = P.combine([t["result"] for t in tests.values()])
    rep["score"] = {**rep["score_started"], "origins": [HELD_OUT_ORIGINS[0], HELD_OUT_ORIGINS[-1]], "sims": SIMS, "seed": SEED, "rows": len(rs),
                    "tasks": len(tasks),
                    "noninferiority": tests, "reported_not_gated": reported, "metrics": metrics(rs),
                    "test_i_result": result,
                    "pending": "D-229 on the Pennsylvania bill runs with the split, per-draw county and state sums and the golden field diff (finalize)"}
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def counts() -> dict:
    """Structure only (identifiers, months reported, population): the registration's test-set counts."""
    units = wholly_in_one_district()
    out = {}
    data = Data.__new__(Data)
    data.rows = load(_years_needed(HELD_OUT_ORIGINS), values=False)
    data.months = defaultdict(dict)
    for y, rs in data.rows.items():
        for r in rs:
            data.months[r["id6"]][y] = r["months"]
    for o in HELD_OUT_ORIGINS:
        uni = data.universe(o + 1)
        n = sum(1 for places in uni.values() for p in places if p["fips"] in units
                and all(data.months[p["id6"]].get(y) == "12" for y in range(o + 1, o + HORIZON + 1)))
        states = sorted({c[:2] for c, places in uni.items() if any(p["fips"] in units for p in places)})
        unlinked = sum(1 for r in data.rows[o + 1] if not r["linked"])
        out[o] = {"tested_places_before_total_filter": n, "counties_2plus": len(uni), "states": states, "start_year_rows_not_linked": unlinked}
    return out


PROD_DIR = ROOT / "validation/district_allocation_e181"
PROD_ORIGIN = 2025  # mean shares from 2021-2025 (prior 2016-2025); errors measured at origin 2020 (outcome years 2021-2025)


def production_grids(grids: dict[str, list[float]]) -> dict[str, list[list[float]]]:
    """The all-types grids at PROD_ORIGIN by density class, one per band in band order (cli/district-split-e181.ts band())."""
    return {c: [grids[f"{PROD_ORIGIN}|all|{c}|{k}"] for k in range(len(BAND_EDGES) + 1)] for c in ("rural", "suburban", "urban", "all")}


def production() -> dict:
    """The inputs the district results use once E-181 is adopted (registered `change` (a), (b)), built by the scorer's
    own functions: per county and chamber, each district part's mean share from where homes were built: the mean share
    of every place of the 2025 file (linked, with a population; Data.mean_shares at PROD_ORIGIN, all building types)
    spread over the district parts of its 2020 blocks with people by block population (a place with a FIPS place code in
    the block file), or by the population of the county's blocks outside those places (townships, county permit
    offices); in a D-229 basis county kept apart for the outside and inside places ("out", "in"; otherwise "all"); and the
    all-types error grids by density class (residual_grids at PROD_ORIGIN). One file per state."""
    import polars as pl
    d = Data(range(PROD_ORIGIN - 14, PROD_ORIGIN + 1))
    cls = county_class()
    grids = residual_grids(d, PROD_ORIGIN, cls)
    b = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["county", "place", "pop", "sldl_district", "sldu_district"])
    b = b.filter(pl.col("pop") > 0)
    blocks: dict[str, list[tuple]] = defaultdict(list)
    for county, place, pop, lo, up in b.iter_rows():
        blocks[county].append((place if place and not place.endswith("99999") else None, pop, lo, up))
    by_county = defaultdict(list)
    for r in d.rows[PROD_ORIGIN]:
        if r["linked"] and r["pop"] > 0:
            by_county[r["county"]].append(r)

    def frac(bl):
        out = {}
        for ch, k in (("lower", 2), ("upper", 3)):
            tot = defaultdict(float)
            for x in bl:
                if x[k] and x[k] != "ZZZ":
                    tot[x[k]] += x[1]
            s_ = sum(tot.values())
            out[ch] = {dd: round(v / s_, 6) for dd, v in sorted(tot.items())} if s_ > 0 else {}
        return out

    states: dict[str, dict] = defaultdict(lambda: {"counties": {}})
    for county, places in sorted(by_county.items()):
        bl = blocks.get(county)
        if not bl:
            continue
        places = sorted(places, key=lambda r: r["id6"])
        m = d.mean_shares(places, PROD_ORIGIN, "all")
        have = {x[0] for x in bl if x[0]}
        placed = {p["fips"] for p in places if p["fips"] in have}
        rest = [x for x in bl if x[0] not in placed] or bl
        basis = E177_BASIS.get(county, set())
        parts: dict[str, dict[str, dict[str, float]]] = {"lower": defaultdict(lambda: defaultdict(float)), "upper": defaultdict(lambda: defaultdict(float))}
        for p, mj in zip(places, m):
            own = [x for x in bl if x[0] == p["fips"]] if p["fips"] in placed else rest
            comp = ("in" if p["fips"] in basis else "out") if basis else "all"
            for ch, fr in frac(own).items():
                for dd, f in fr.items():
                    parts[ch][dd][comp] += mj * f
        states[county[:2]]["counties"][county] = {"class": cls.get(county, "rural"), "places": len(places),
            "parts": {ch: {dd: {k: round(v, 9) for k, v in sorted(c.items())} for dd, c in sorted(v_.items())} for ch, v_ in parts.items()}}
    PROD_DIR.mkdir(parents=True, exist_ok=True)
    g = production_grids(grids)
    for st in sorted({c[:2] for c in blocks}):  # every state of the block file: a state with no place rows gets the grids only
        states[st]  # noqa: B018 (creates the entry)
    for st, v in sorted(states.items()):
        (PROD_DIR / f"{st}.json").write_text(json.dumps({"experiment": "E-181", "origin": PROD_ORIGIN, "spread": SPREAD, "band_edges": BAND_EDGES,
                                                         "grids": g, **v}, separators=(",", ":")) + "\n")
    return {"states": len(states), "counties": sum(len(v["counties"]) for v in states.values())}


NOT_APPLICABLE = "not applicable"


def run_sum_check(run: dict) -> str:
    """One run's per-draw sums (Paul, 2026-10-22): "pass" only if it carries E-181 and both per-draw checks (districts add
    to their county, and to the state) hold for every chamber and scenario; "not applicable" for a run with no district
    results; otherwise "fail". Only booleans are inspected: no value of any state is used or printed."""
    di = run.get("district_increments") or {}
    if not di:
        return NOT_APPLICABLE
    au = di.get("allocation_uncertainty") or {}
    state = (di.get("checks") or {}).get("districts_sum_to_state_per_draw") or {}
    county = au.get("districts_sum_to_county_per_draw") or {}
    ok = au.get("experiment") == "E-181" and bool(state) and bool(county) and all(state.values()) and all(county.values())
    return "pass" if ok else "fail"


def sums_check(results: dict[str, str]) -> bool:
    """Every run with district results passes, and at least one run has district results."""
    with_districts = [v for v in results.values() if v != NOT_APPLICABLE]
    return bool(with_districts) and all(v == "pass" for v in with_districts)


def finalize(runs_dir: str, golden_diff: str, *golden_runs: str) -> dict:
    """The registered hard conditions, once, after the score: D-229 on the Pennsylvania bill runs made with the E-181
    split (SB 1346 <= HB 2186 at p10, p50 and p90 in every State House and Senate district), both runs carry E-181,
    districts add to their county and to the state in every draw, and the golden field diff (county and state fields
    byte-identical, both modes, with the split applied: the diff record names E-181). The per-draw sums are also checked in
    every run_*.json of the golden run folders made with the split (golden_runs; booleans only, so a masked state's
    values are never read; a run with no district results is "not applicable"; every run with district results must
    pass, and at least one must have district results). Sets score.pass = test (i) PASS and every hard condition; never sets adopted."""
    rep = json.loads(OUT.read_text())
    sc = rep["score"]
    if "pass" in sc:
        raise SystemExit("E-181 already finalized")
    hb = json.loads((Path(runs_dir) / "pa_hb2186/run_42.json").read_text())["district_increments"]
    sb = json.loads((Path(runs_dir) / "pa_sb1346/run_42.json").read_text())["district_increments"]
    exceed, compared = [], 0
    for ch in ("lower", "upper"):
        H = {r["district"]: r for r in hb[ch]}
        for r in sb[ch]:
            b = (r["homes_added_five_year"].get("adu_all_types") or {}).get("homes_added_five_year")
            a_ = (H[r["district"]]["homes_added_five_year"].get("adu_all_types") or {}).get("homes_added_five_year")
            if not (a_ and b):
                exceed.append(f"{ch} {r['district']}: a bill has no adu_all_types figure")
                continue
            compared += 1
            exceed += [f"{ch} {r['district']} {q}" for q in ("p10", "p50", "p90") if b[q] > a_[q]]
    carries = all((x.get("allocation_uncertainty") or {}).get("experiment") == "E-181" for x in (hb, sb))
    gd = json.loads(Path(golden_diff).read_text())
    golden_ok = gd.get("experiment") == "E-181" and set(gd["modes"]) == {"live", "fixtures"} and all(m.get("exit") == 0 for m in gd["modes"].values())
    files = [Path(runs_dir) / "pa_hb2186/run_42.json", Path(runs_dir) / "pa_sb1346/run_42.json"]
    golden_files = [f for gdir in golden_runs for f in sorted(Path(gdir).glob("run_*.json"))]
    missing = [g for g in golden_runs if not any(Path(g).glob("run_*.json"))]
    files += golden_files
    golden_sums = {str(f): run_sum_check(json.loads(f.read_text())) for f in files}  # full paths: no two runs share a key
    # the registered condition covers the golden runs: at least one golden folder, each with a run
    sums = sums_check(golden_sums) and bool(golden_runs) and not missing
    sc["d229"] = {"runs_dir": runs_dir, "districts_compared": compared, "districts_where_sb1346_exceeds_hb2186": exceed,
                  "count": len(exceed), "runs_carry_e181": carries}
    sc["sums_per_draw_ok"] = sums
    sc["sums_per_draw_by_run"] = golden_sums
    sc["golden_county_state_identical"] = golden_ok
    sc["pass"] = bool(sc["test_i_result"] == "PASS" and not exceed and compared == 253 and carries and sums and golden_ok)
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["dev", "score", "counts", "production", "finalize"])
    ap.add_argument("args", nargs="*", help="finalize: RUNS_DIR GOLDEN_DIFF_JSON")
    a = ap.parse_args()
    if a.cmd == "dev":
        rep = dev()
        print(json.dumps({k: rep["metrics"][k] for k in ("all_types_rows", "building_type_rows")}, indent=1))
    elif a.cmd == "score":
        rep = score()
        print(json.dumps({k: v["result"] for k, v in rep["score"]["noninferiority"].items()}, indent=1), rep["score"]["test_i_result"])
    elif a.cmd == "finalize":
        rep = finalize(*a.args)
        print(json.dumps({k: rep["score"][k] for k in ("d229", "sums_per_draw_ok", "golden_county_state_identical", "pass")}, indent=1))
    elif a.cmd == "production":
        print(json.dumps(production()))
    else:
        print(json.dumps(counts(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
