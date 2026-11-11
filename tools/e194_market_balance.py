"""E-194: the Market lens's five-year balance rebuilt as a stock-plus-flow measure, checked once against real rent growth
in fresh counties (Washington, North Carolina, Michigan). Registration: validation/registrations/e194_registration.json
(where this file and the registration differ, the registration governs). Decision D-397.

What:   pool      the evidence counties from identifiers and the guards' calls only (pipeline.sealed.is_sealed,
                  pipeline.crossval.locked): every county of the three states less every sealed county and every county
                  locked in any family; writes validation/accuracy/e194/pool.json with the SHA-256 of the sorted list.
                  No value of any county is read.
        score     the one scoring run. Calls pipeline.scoring_unlock.require_scoring_unlock first and refuses without it;
                  refuses if a start marker or result is in history (scored once); release archive off. Writes and
                  pushes the start marker, reads the inputs (ACS 5-year sequence files from www2.census.gov through
                  pipeline.http, the county permit table through pipeline.sealed, ACS 2020-2024 rent from
                  data/processed, the CPI file named in the registration), computes the measure and the test, writes and
                  pushes the result. --stub answers every input from a synthetic file (the dry run's clone only).
        synthetic the dry run's synthetic inputs (seed 194; not a measurement).
        dry-run   guard G-F: the scoring path in a throwaway clone with its own bare remote (branch tracking
                  phase3/cross-validation, hooks, a dummy review record and unlock that exist only there).
Measure (registration "measure"): for each county, 5,000 seeded draws of
            balance = headship gap + rental vacancy gap + (household growth - homes permitted)
        headship gap  = max(0, sum over the eight householder age bands of population x national householders per
                        person - the county's householders), the national rate a per-draw mix (uniform weight) of the
                        ACS 2015-2019 national rates (the nation row of the 2019 United States sequence files, B25007
                        over B01001 per band; contemporaneous with the window, amendment 1) and the Census 2000 rates
                        (validation/lenses/market_stock.json national_rates.census_2000), ACS 2015-2019 county cells;
        vacancy gap   = max(0, 0.05 x renter units - homes vacant for rent), renter units = renter occupied + rented not
                        occupied + for rent (B25003, B25004), ACS 2015-2019;
        flow          = households ACS 2015-2019 - households ACS 2010-2014 (B25003 total, the two periods' midpoints
                        mid-2012 to mid-2017) - units permitted 2013 to 2017 (Building Permits Survey, all structure types);
        each ACS estimate drawn normal with its margin of error / 1.645 (band sums with the root-sum-square margin),
        floored at zero; permits fixed. Shortage: P10 > 0. Positive means shortage.
Outcome: real change in median gross rent, ACS 2015-2019 (B25064, 2019 dollars) to ACS 2020-2024 (2024 dollars), over the
        CPI-U all items 2024/2019 annual-average ratio. Test: one-sided Mann-Whitney (shortage counties higher), alpha 0.05;
        Spearman reported, not a gate.
Usage:  uv run --frozen python tools/e194_market_balance.py pool | synthetic | score [--stub FILE] | dry-run --registration FILE
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPERIMENT = "E-194"
DECISION = "D-397"
REGISTRATION = "validation/registrations/e194_registration.json"
UNLOCK = "validation/accuracy/e194_scoring_unlock.json"
STARTED = "validation/accuracy/e194_scoring_started.json"
RESULT = "validation/accuracy/e194/result.json"
POOL = "validation/accuracy/e194/pool.json"
DRY_RUN = "validation/accuracy/e194/dry_run.json"
SYNTHETIC = "validation/accuracy/e194/dry_run/synthetic_inputs.json"
STOCK = "validation/lenses/market_stock.json"
INTEGRATION = "phase3/cross-validation"
STATES = {"53": ("wa", "Washington"), "37": ("nc", "NorthCarolina"), "26": ("mi", "Michigan")}
SEED, DRAWS, ALPHA, NATURAL_RENTAL_VACANCY, MIN_GROUP = 20261111, 5000, 0.05, 0.05, 10
PERMIT_YEARS = range(2013, 2018)
GUARD_YEARS = range(2010, 2026)  # inputs 2010-2019, outcome 2020-2024, permits to 2017
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/{v}"
CPI_SERIES = ("CUUR0000SA0",)  # CPI-U all items (coordinator ruling 1, 2026-11-11; rank-invariant)
BANDS = ["15_24", "25_34", "35_44", "45_54", "55_64", "65_74", "75_84", "85_plus"]
# B01001 line numbers (male; female = +24) per band; B25007 owner lines per band (renter = +10)
POP_LINES = {"15_24": [6, 7, 8, 9, 10], "25_34": [11, 12], "35_44": [13, 14], "45_54": [15, 16], "55_64": [17, 18, 19], "65_74": [20, 21, 22],
             "75_84": [23, 24], "85_plus": [25]}
HH_LINES = {"15_24": [3], "25_34": [4], "35_44": [5], "45_54": [6], "55_64": [7, 8], "65_74": [9], "75_84": [10], "85_plus": [11]}
TABLES = {2014: ["B25003"], 2019: ["B25003", "B25004", "B25007", "B01001", "B25064", "B25001"]}
NATION_TABLES = ["B25007", "B01001"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git(root: Path, *a: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(a)} failed:\n{p.stderr[-2000:]}")
    return p


# --------------------------------------------------------------------------------------------- the pool (identifiers only)


def pool(root: Path) -> dict:
    """Every county of the three states (identifiers from the ACS county list), less sealed and locked counties through
    the guards' own calls. Only the identifier columns are read."""
    import polars as pl
    from pipeline import crossval, sealed
    ids = (pl.scan_parquet(root / "data/processed/acs5_housing.parquet").select("geoid", "state_fips", "summary_level")
           .filter(pl.col("state_fips").is_in(list(STATES)) & (pl.col("summary_level") == "050")).collect())
    counties = sorted(str(g) for g in ids["geoid"])
    locked = {f: crossval.locked(f) for f in crossval.FAMILIES}
    drop_sealed = {g for g in counties if any(sealed.is_sealed(g, y) for y in GUARD_YEARS)}
    drop_locked = {g for g in counties if g not in drop_sealed and any(g in locked[f] for f in crossval.FAMILIES)}
    kept = [g for g in counties if g not in drop_sealed and g not in drop_locked]
    return {"experiment": EXPERIMENT, "what": "E-194 evidence counties: every county of WA, NC and MI less sealed counties (pipeline.sealed.is_sealed, any year "
            f"{GUARD_YEARS.start} to {GUARD_YEARS.stop - 1}) and counties locked in any family (pipeline.crossval.locked); identifiers only, no value read",
            "states": {k: v[1] for k, v in STATES.items()}, "counties_in_states": len(counties), "dropped": {"sealed": len(drop_sealed), "locked": len(drop_locked)},
            "kept": len(kept), "by_state": {s: sum(1 for g in kept if g.startswith(s)) for s in STATES},
            "counties": kept, "counties_sha256": hashlib.sha256(",".join(kept).encode()).hexdigest()}


# --------------------------------------------------------------------------------------------- reading the ACS sequence files


def lookup_positions(text: str, tables: list[str]) -> dict[str, dict]:
    """{table: {seq, start, lines: {line: title}}} from ACS_5yr_Seq_Table_Number_Lookup.txt."""
    out: dict[str, dict] = {}
    rows = csv.reader(io.StringIO(text))
    head = [h.strip().lower() for h in next(rows)]
    col = {k: head.index(k) for k in ("table id", "sequence number", "line number", "start position", "table title")}
    for r in rows:
        t = r[col["table id"]].strip().upper()
        if t not in tables:
            continue
        e = out.setdefault(t, {"lines": {}})
        start, line = r[col["start position"]].strip(), r[col["line number"]].strip()
        if start and start.replace(".", "").isdigit():
            e["seq"], e["start"] = int(r[col["sequence number"]]), int(float(start))
        elif line and line.isdigit():
            e["lines"][int(line)] = r[col["table title"]].strip()
    for t in tables:
        if "seq" not in out.get(t, {}):
            raise SystemExit(f"e194: table {t} not in the sequence lookup")
    return out


def county_logrecnos(geo_csv: str, state: str) -> dict[str, str]:
    """LOGRECNO -> 5-digit county geoid for summary level 050, component 00."""
    out = {}
    for r in csv.reader(io.StringIO(geo_csv)):
        if len(r) > 10 and r[2] == "050" and r[3] == "00" and r[9] == state:
            out[r[4]] = state + r[10]
    return out


def seq_cells(zbytes: bytes, logrec: dict[str, str]) -> dict[str, tuple[list[str], list[str]]]:
    """geoid -> (estimate fields, margin fields) from one sequence zip (e*.txt and m*.txt)."""
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = z.namelist()
    def rows(prefix: str) -> dict[str, list[str]]:
        name = next(n for n in names if Path(n).name.lower().startswith(prefix))
        return {r[5]: r for r in csv.reader(io.TextIOWrapper(z.open(name), encoding="latin-1")) if len(r) > 6 and r[5] in logrec}
    e, m = rows("e"), rows("m")
    return {logrec[k]: (e[k], m.get(k, [])) for k in e}


def num(x: str | None) -> float | None:
    try:
        v = float(x) if x not in (None, "", ".") else None
    except ValueError:
        return None
    return v


def read_acs(fetch, state: str, vintage: int, counties: set[str]) -> dict[str, dict[str, tuple[float | None, float]]]:
    """geoid -> {"B25003_001": (estimate, moe), ...} for the vintage's tables, from the sequence files."""
    abbr, folder = STATES.get(state) or DEV_STATES[state]
    base = BASE.format(v=vintage)
    look = lookup_positions(fetch(f"{base}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt").decode("latin-1"), TABLES[vintage])
    d = f"{base}/data/5_year_seq_by_state/{folder}/All_Geographies_Not_Tracts_Block_Groups"
    logrec = {k: v for k, v in county_logrecnos(fetch(f"{d}/g{vintage}5{abbr}.csv").decode("latin-1"), state).items() if v in counties}
    out: dict[str, dict] = {g: {} for g in logrec.values()}
    for t, spec in look.items():
        cells = seq_cells(fetch(f"{d}/{vintage}5{abbr}{spec['seq']:04d}000.zip"), logrec)
        for g, (e, m) in cells.items():
            for line in spec["lines"]:
                i = spec["start"] + line - 2  # Start Position counts from 1 and includes the six leading fields
                mo = num(m[i]) if i < len(m) else None
                out[g][f"{t}_{line:03d}"] = (num(e[i]), mo if mo is not None and mo >= 0 else 0.0)
    return out


DEV_STATES = {"42": ("pa", "Pennsylvania"), "33": ("nh", "NewHampshire")}


def national_rates_2019(fetch) -> dict[str, float]:
    """ACS 2015-2019 national householders per person by band: the nation row (summary level 010, component 00) of the
    2019 United States sequence files, B25007 (owner and renter lines) over B01001 (male and female lines)."""
    base = BASE.format(v=2019)
    look = lookup_positions(fetch(f"{base}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt").decode("latin-1"), NATION_TABLES)
    d = f"{base}/data/5_year_seq_by_state/UnitedStates/All_Geographies_Not_Tracts_Block_Groups"
    logrec = {r[4]: "US" for r in csv.reader(io.StringIO(fetch(f"{d}/g20195us.csv").decode("latin-1"))) if len(r) > 4 and r[2] == "010" and r[3] == "00"}
    if len(logrec) != 1:
        raise SystemExit(f"e194: {len(logrec)} nation rows in the 2019 United States geography file")
    c: dict[str, tuple[float | None, float]] = {}
    for t, spec in look.items():
        e, _m = seq_cells(fetch(f"{d}/20195us{spec['seq']:04d}000.zip"), logrec)["US"]
        for line in spec["lines"]:
            c[f"{t}_{line:03d}"] = (num(e[spec["start"] + line - 2]), 0.0)
    out = {}
    for b in BANDS:
        pop = _band(c, "B01001", POP_LINES[b] + [l + 24 for l in POP_LINES[b]])[0]
        hh = _band(c, "B25007", HH_LINES[b] + [l + 10 for l in HH_LINES[b]])[0]
        if not (pop > 0 and hh > 0):
            raise SystemExit(f"e194: no national ACS 2015-2019 rate for band {b}")
        out[b] = hh / pop
    return out


# --------------------------------------------------------------------------------------------- the measure


def _band(c: dict, table: str, lines: list[int]) -> tuple[float, float]:
    est = sum((c.get(f"{table}_{l:03d}", (0.0, 0.0))[0] or 0.0) for l in lines)
    moe = math.sqrt(sum((c.get(f"{table}_{l:03d}", (0.0, 0.0))[1] or 0.0) ** 2 for l in lines))
    return est, moe


def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    h = (len(s) - 1) * q
    lo = math.floor(h)
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (h - lo)


VACANCY_SENSITIVITY = (0.04, 0.06)  # G-D, reported only (amendment 2)


def required_cells() -> list[str]:
    """Every ACS 2015-2019 cell the measure reads: a missing one makes the county missing input (amendment 2), never 0."""
    pop = [f"B01001_{l:03d}" for b in BANDS for l in POP_LINES[b] + [x + 24 for x in POP_LINES[b]]]
    hh = [f"B25007_{l:03d}" for b in BANDS for l in HH_LINES[b] + [x + 10 for x in HH_LINES[b]]]
    return pop + hh + ["B25003_001", "B25003_003", "B25004_002", "B25004_003"]


def measure(geoid: str, c19: dict, c14: dict, permits: float, rates: dict) -> dict:
    """The balance's draws for one county (registration measure); P10, P50, P90, the shortage and surplus flags, and,
    from the same draws, the report-only readings: the vacancy rate at 0.04 and 0.06 and the household-growth-only
    classifier."""
    for k in required_cells():
        if c19.get(k, (None, 0))[0] is None:
            return {"geoid": geoid, "missing": f"input cell {k}"}
    if c14.get("B25003_001", (None, 0))[0] is None:
        return {"geoid": geoid, "missing": "input cell B25003_001 (2010-2014)"}
    cells = {}
    for b in BANDS:
        cells[f"pop_{b}"] = _band(c19, "B01001", POP_LINES[b] + [l + 24 for l in POP_LINES[b]])
        cells[f"hh_{b}"] = _band(c19, "B25007", HH_LINES[b] + [l + 10 for l in HH_LINES[b]])
    ru = ("B25003_003", "B25004_003", "B25004_002")  # renter occupied, rented not occupied, for rent
    cells["renter_units"] = (sum(c19[k][0] for k in ru), math.sqrt(sum((c19[k][1] or 0.0) ** 2 for k in ru)))
    cells["for_rent"] = c19["B25004_002"]
    cells["hh19"], cells["hh14"] = c19["B25003_001"], c14["B25003_001"]
    r = random.Random(f"{SEED}:{geoid}")
    keys = sorted(cells)
    out, sens, growth = [], {v: [] for v in VACANCY_SENSITIVITY}, []
    parts = {"headship": [], "vacancy": [], "flow": []}
    now, r2000 = rates["acs_2015_2019"], rates["census_2000"]
    for _ in range(DRAWS):
        v = {k: max(0.0, r.gauss(cells[k][0] or 0.0, (cells[k][1] or 0.0) / 1.645)) for k in keys}
        w = r.random()
        hg = max(0.0, sum(v[f"pop_{b}"] * (w * r2000[b] + (1 - w) * now[b]) - v[f"hh_{b}"] for b in BANDS))
        vg = max(0.0, NATURAL_RENTAL_VACANCY * v["renter_units"] - v["for_rent"])
        fl = (v["hh19"] - v["hh14"]) - permits
        out.append(hg + vg + fl)
        for rate in VACANCY_SENSITIVITY:
            sens[rate].append(hg + max(0.0, rate * v["renter_units"] - v["for_rent"]) + fl)
        growth.append(v["hh19"] - v["hh14"])
        parts["headship"].append(hg)
        parts["vacancy"].append(vg)
        parts["flow"].append(fl)
    q = {k: round(quantile(out, p), 1) for k, p in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))}
    return {"geoid": geoid, **q, "shortage": q["p10"] > 0, "surplus": q["p90"] < 0,
            "sensitivity_shortage": {f"{k:.2f}": quantile(x, 0.1) > 0 for k, x in sens.items()},
            "household_growth_only_shortage": quantile(growth, 0.1) > 0,
            "parts_p50": {k: round(quantile(x, 0.5), 1) for k, x in parts.items()}, "permits": permits}


# --------------------------------------------------------------------------------------------- the test


def ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    rk = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            rk[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return rk


def mann_whitney_greater(a: list[float], b: list[float]) -> dict:
    """One-sided Mann-Whitney U (a stochastically greater than b): normal approximation with the tie correction and a
    continuity correction of 0.5."""
    n1, n2 = len(a), len(b)
    rk = ranks(a + b)
    u = sum(rk[:n1]) - n1 * (n1 + 1) / 2
    n = n1 + n2
    counts: dict[float, int] = {}
    for x in a + b:
        counts[x] = counts.get(x, 0) + 1
    tie = sum(t ** 3 - t for t in counts.values())
    var = n1 * n2 / 12 * ((n + 1) - tie / (n * (n - 1)))
    z = (u - n1 * n2 / 2 - 0.5) / math.sqrt(var) if var > 0 else 0.0
    p = 0.5 * math.erfc(z / math.sqrt(2))
    return {"u": u, "z": round(z, 4), "p_one_sided": round(p, 6), "rank_biserial": round(2 * u / (n1 * n2) - 1, 4), "n_shortage": n1, "n_other": n2}


def spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3:
        return None
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx, sy = math.sqrt(sum((a - mx) ** 2 for a in rx)), math.sqrt(sum((b - my) ** 2 for b in ry))
    return round(sxy / (sx * sy), 4) if sx and sy else None


def van_elteren_greater(rows: list[tuple[str, float, bool]]) -> dict:
    """Van Elteren test (Wilcoxon rank sums stratified, each stratum weighted 1/(N_s + 1)), one-sided: the flagged group
    higher. rows: (stratum, value, flagged). Normal approximation with the tie correction; a stratum holding one group
    only adds nothing."""
    t = var = 0.0
    used = []
    for s in sorted({x[0] for x in rows}):
        a = [x[1] for x in rows if x[0] == s and x[2]]
        b = [x[1] for x in rows if x[0] == s and not x[2]]
        if not a or not b:
            continue
        n = len(a) + len(b)
        rk = ranks(a + b)
        counts: dict[float, int] = {}
        for x in a + b:
            counts[x] = counts.get(x, 0) + 1
        tie = sum(c ** 3 - c for c in counts.values())
        t += (sum(rk[:len(a)]) - len(a) * (n + 1) / 2) / (n + 1)
        var += len(a) * len(b) / 12 * ((n + 1) - tie / (n * (n - 1))) / (n + 1) ** 2
        used.append(s)
    z = t / math.sqrt(var) if var > 0 else 0.0
    return {"z": round(z, 4), "p_one_sided": round(0.5 * math.erfc(z / math.sqrt(2)), 6), "strata_used": used}


def _test(ok: list[dict], flag) -> dict:
    a = [r for r in ok if flag(r)]
    b = [r for r in ok if not flag(r)]
    ve = van_elteren_greater([(r["geoid"][:2], r["rent_growth"], bool(flag(r))) for r in ok])
    return {"n_flagged": len(a), "n_other": len(b), "share_flagged": round(len(a) / len(ok), 4) if ok else None, "van_elteren": ve}


APP_SENTENCE = ("In one past window (2012 to 2017, rents 2017 to 2022, including the pandemic years), counties this measure marked short on homes in "
                "three other states saw higher later rent growth. This shows a pattern, not cause.")
APP_SENTENCE_IF_HOUSEHOLDS_ALSO = ("In one past window (2012 to 2017, with rents from 2017 to 2022, including the pandemic years), counties this check marked "
                                   "short on homes in three other states saw faster rent growth afterwards. Counties picked by household growth alone showed "
                                   "nearly the same pattern, so this test does not show that the housing-gap part of the check adds anything beyond household "
                                   "growth. This shows a pattern, not cause.")


def app_sentence(household_only_p: float | None) -> str:
    """Amendment 3, a fixed rule: the conditional sentence when the household-growth-only classifier also has p < 0.05,
    else the registered sentence. Shown with the check only after a pass."""
    return APP_SENTENCE_IF_HOUSEHOLDS_ALSO if household_only_p is not None and household_only_p < ALPHA else APP_SENTENCE


def evaluate(rows: list[dict]) -> dict:
    """The registered rule (amendment 2): the van Elteren test stratified by state, one-sided, alpha 0.05, each group at
    least 10 counties pooled; the pooled Mann-Whitney, the per-state rank-biserials and every other reading reported only."""
    ok = [r for r in rows if r.get("rent_growth") is not None and "missing" not in r]
    a = [r["rent_growth"] for r in ok if r["shortage"]]
    b = [r["rent_growth"] for r in ok if not r["shortage"]]
    ve = van_elteren_greater([(r["geoid"][:2], r["rent_growth"], r["shortage"]) for r in ok])
    # amendment 3: the 10-county minimum counts the strata the test used (both groups present)
    used = [r for r in ok if r["geoid"][:2] in ve["strata_used"]]
    n_a, n_b = sum(1 for r in used if r["shortage"]), sum(1 for r in used if not r["shortage"])
    adequate = n_a >= MIN_GROUP and n_b >= MIN_GROUP
    result = "INSUFFICIENT EVIDENCE" if not adequate else "PASS" if ve["p_one_sided"] < ALPHA else "FAIL"
    per_state = {}
    for s in sorted({r["geoid"][:2] for r in ok}):
        sa = [r["rent_growth"] for r in ok if r["geoid"].startswith(s) and r["shortage"]]
        sb = [r["rent_growth"] for r in ok if r["geoid"].startswith(s) and not r["shortage"]]
        per_state[s] = {"n_shortage": len(sa), "n_other": len(sb), **({"rank_biserial": mann_whitney_greater(sa, sb)["rank_biserial"]} if sa and sb else {})}
    hh = _test(ok, lambda r: r["household_growth_only_shortage"])
    agree = sum(1 for r in ok if r["shortage"] == r["household_growth_only_shortage"])
    dis = [r for r in ok if r["shortage"] != r["household_growth_only_shortage"]]
    rest = [r["rent_growth"] for r in ok if not r["surplus"]]
    sur = [r["rent_growth"] for r in ok if r["surplus"]]
    missing: dict[str, int] = {}
    for r in rows:
        if "missing" in r:
            k = r["missing"].split(" (")[0] if not r["missing"].startswith("input cell") else "input cell"
            missing[k] = missing.get(k, 0) + 1
        elif r.get("rent_growth") is None:
            missing["outcome"] = missing.get("outcome", 0) + 1
    return {"result": result, "rule": f"shortage counties (P10 > 0) show higher real rent growth than the others: van Elteren test stratified by state, "
            f"one-sided, p < {ALPHA}; each group at least {MIN_GROUP} counties pooled, else INSUFFICIENT EVIDENCE (not passed)",
            "van_elteren": ve, "n_shortage": len(a), "n_other": len(b), "in_strata_used": {"n_shortage": n_a, "n_other": n_b},
            "counties_scored": len(ok), "excluded": missing,
            "app_sentence": app_sentence(hh["van_elteren"]["p_one_sided"]),
            "reported_not_gating": {
                "pooled_mann_whitney": mann_whitney_greater(a, b) if a and b else None,
                "per_state_rank_biserial": per_state,
                "median_growth": {"shortage": round(quantile(a, 0.5), 4) if a else None, "other": round(quantile(b, 0.5), 4) if b else None},
                "sign_at_median": {"positive": sum(1 for r in ok if r["p50"] > 0), "not_positive": sum(1 for r in ok if r["p50"] <= 0)},
                "spearman": {"balance_p50": spearman([r["p50"] for r in ok], [r["rent_growth"] for r in ok]),
                             "balance_p50_per_1000_homes": spearman([1000 * r["p50"] / r["units"] for r in ok if r.get("units")], [r["rent_growth"] for r in ok if r.get("units")])},
                "surplus_test": {"rule": "P90 < 0 counties show lower real rent growth than the rest: one-sided Mann-Whitney", "n_surplus": len(sur), "n_rest": len(rest),
                                 "mann_whitney": mann_whitney_greater(rest, sur) if rest and sur else None},
                "vacancy_sensitivity": {k: _test(ok, lambda r, k=k: r["sensitivity_shortage"][k]) for k in (f"{v:.2f}" for v in VACANCY_SENSITIVITY)},
                "household_growth_only_classifier": hh,
                "classifier_agreement": {"share": round(agree / len(ok), 4) if ok else None, "agree": agree, "disagree": len(dis)},
                "disagreement_test": {"rule": "counties where the two classifiers disagree: balance-only shortage counties against household-growth-only "
                                              "shortage counties, van Elteren stratified by state, one-sided (balance-only higher)",
                                      "n_balance_only": sum(1 for r in dis if r["shortage"]), "n_household_growth_only": sum(1 for r in dis if not r["shortage"]),
                                      "van_elteren": van_elteren_greater([(r["geoid"][:2], r["rent_growth"], r["shortage"]) for r in dis])}}}


# --------------------------------------------------------------------------------------------- inputs (real or stub)


def cpi_ratio(path: Path, expect_sha: dict) -> dict:
    """2024 over 2019 annual average (period M13) of the first series in CPI_SERIES the file holds; the file's SHA-256
    must be one the registration names."""
    h = sha(path)
    if h not in expect_sha:
        raise SystemExit(f"e194: CPI file {path} (SHA-256 {h}) is not one the registration names")
    vals: dict[tuple[str, int], float] = {}
    for line in path.read_text().splitlines()[1:]:
        f = line.split("\t")
        if len(f) >= 4 and f[2].strip() == "M13":
            vals[(f[0].strip(), int(f[1]))] = float(f[3])
    for s in CPI_SERIES:
        if (s, 2019) in vals and (s, 2024) in vals:
            return {"series": s, "file_sha256": h, "y2019": vals[(s, 2019)], "y2024": vals[(s, 2024)], "ratio": vals[(s, 2024)] / vals[(s, 2019)]}
    raise SystemExit(f"e194: no CPI series of {CPI_SERIES} with 2019 and 2024 annual averages in {path}")


RENT = "data/processed/acs5_housing.parquet"
PERMITS_TABLE = "data/processed/permits_county_annual.parquet"
RETRY_CODES = (429, 500, 502, 503, 504)
SLEEP = time.sleep
FETCH_BOUND_BYTES = 600 * 2**20  # the evidence fetch's upper bound against the month's budget (preflight)


def fetch_with_retry(get, url: str, retries: int = 4) -> bytes:
    """get(url) with the back-off pipeline.http.download uses: HTTP 429 and 5xx, timeouts and dropped connections are
    retried after 2, 4, 8 and 16 seconds; anything else, or the last failure, is raised (amendment 2)."""
    import urllib.error
    for attempt in range(retries + 1):
        try:
            return get(url)
        except urllib.error.HTTPError as e:
            if e.code in RETRY_CODES and attempt < retries:
                SLEEP(2 ** attempt * 2)
                continue
            raise
        except Exception as e:  # timeouts (TimeoutError), dropped connections, URLError, IncompleteRead
            transient = isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionResetError)) or type(e).__name__ == "IncompleteRead"
            if transient and attempt < retries:
                SLEEP(2 ** attempt * 2)
                continue
            raise
    raise RuntimeError(f"{url}: no response after {retries + 1} attempts")


def make_fetch(log: list[dict]):
    from pipeline import http
    cache: dict[str, bytes] = {}

    def fetch(url: str) -> bytes:
        if url not in cache:
            b = fetch_with_retry(lambda u: http.fetch_bytes(u, timeout=300), url)
            cache[url] = b
            log.append({"url": url, "utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()})
        return cache[url]
    return fetch


def evidence_urls(look: dict[int, dict], states) -> list[str]:
    out = []
    for st in states:
        abbr, folder = STATES.get(st) or DEV_STATES[st]
        for v in (2014, 2019):
            d = f"{BASE.format(v=v)}/data/5_year_seq_by_state/{folder}/All_Geographies_Not_Tracts_Block_Groups"
            out.append(f"{d}/g{v}5{abbr}.csv")
            out += sorted({f"{d}/{v}5{abbr}{spec['seq']:04d}000.zip" for spec in look[v].values()})
    return out


def preflight(root: Path, reg: dict, states, cpi_path: Path | None, fetch, stub: bool = False) -> dict:
    """Before the start marker (amendment 2): every input that can be checked without reading an evidence county's value.
    Any failure refuses the run with no marker written. Stub: the local checks only (no network, the stub's CPI)."""
    import polars as pl
    from pipeline import bandwidth, source_access
    checks: list[str] = []
    out: dict = {}
    if not stub:
        cp = cpi_path or Path(reg["outcome"]["deflator"]["path"])
        cp = cp if cp.is_absolute() else root / cp
        if not cp.exists():
            raise SystemExit(f"e194 preflight: refused: the CPI file {cp} is missing")
        out["cpi"] = cpi_ratio(cp, set(reg["outcome"]["deflator"]["accepted_sha256"]))
        checks.append(f"CPI file SHA-256 {out['cpi']['file_sha256'][:12]}, ratio {out['cpi']['ratio']:.6f}")
    stock = json.loads((root / STOCK).read_text())
    r2000 = stock["national_rates"]["census_2000"]
    if not all(isinstance(r2000.get(b), (int, float)) and r2000[b] > 0 for b in BANDS):
        raise SystemExit("e194 preflight: refused: market_stock.json lacks a Census 2000 national rate")
    checks.append("market_stock.json Census 2000 rates for all eight bands")
    psha = sha(root / PERMITS_TABLE)
    if psha != reg["measure"]["permits_table_sha256"]:
        raise SystemExit(f"e194 preflight: refused: {PERMITS_TABLE} SHA-256 {psha} is not the registered one")
    out["permits_table_sha256"] = psha
    want = {"year", "geoid", "units_total"}
    if not want <= set(pl.read_parquet_schema(root / PERMITS_TABLE)):
        raise SystemExit("e194 preflight: refused: the permits table lacks year, geoid or units_total")
    checks.append("permits table opens with year, geoid, units_total (no evidence row read)")
    rent_sha = sha(root / RENT)
    if rent_sha != reg["outcome"]["rent_parquet_sha256"]:
        raise SystemExit(f"e194 preflight: refused: {RENT} SHA-256 {rent_sha} is not the registered one")
    rs = pl.scan_parquet(root / RENT).filter((pl.col("vintage") == 2024) & (pl.col("summary_level") == "050")).select("geoid")
    n, u = rs.select(pl.len()).collect().item(), rs.select(pl.col("geoid").n_unique()).collect().item()
    if not n or n != u:
        raise SystemExit(f"e194 preflight: refused: the rent table's vintage 2024 county rows are not one per county ({n} rows, {u} counties)")
    checks.append(f"rent table SHA-256 registered; vintage 2024 holds one row per county ({n})")
    if stub:
        return {"checks": checks, **out}
    out["rates_2019"] = national_rates_2019(fetch)
    look = {v: lookup_positions(fetch(f"{BASE.format(v=v)}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt").decode("latin-1"), TABLES[v]) for v in (2014, 2019)}
    checks.append("ACS 2015-2019 national rates read from the nation row; sequence lookups 2014 and 2019 read")
    urls = evidence_urls(look, states)
    meter = bandwidth.meter()
    from pipeline import http

    def head(u: str) -> int:
        with http.open_url(u, timeout=60, method="HEAD") as r:
            return r.status
    for u in urls:
        source_access.check(u)
        meter.gate(u, "e194_market_balance")
        st = fetch_with_retry(head, u)
        if st != 200:
            raise SystemExit(f"e194 preflight: refused: HEAD {u} answered {st}, not 200")
    budget = meter.cfg["monthly_budget_bytes"]
    if budget is not None and meter.month_used() + FETCH_BOUND_BYTES > budget:
        raise SystemExit("e194 preflight: refused: the month's bandwidth budget cannot hold the evidence fetch")
    checks.append(f"source access and the bandwidth meter allow all {len(urls)} input URLs, and each answers HEAD with 200")
    return {"checks": checks, "evidence_urls": urls, **out}


def real_inputs(root: Path, counties: list[str], states, fetch, pre: dict) -> dict:
    """After the marker: the ACS sequence files (through the fetch preflight used), the county permits through
    pipeline.sealed (sealed county-years dropped at load), the pinned 2020-2024 rents."""
    import polars as pl
    from pipeline import sealed
    cs = set(counties)
    acs = {v: {} for v in (2014, 2019)}
    for s in states:
        for v in (2014, 2019):
            acs[v].update(read_acs(fetch, s, v, cs))
    pm = sealed.read_county_permits(columns=["year", "geoid", "units_total"])
    pm = pm.filter(pl.col("geoid").is_in(counties) & pl.col("year").is_in(list(PERMIT_YEARS)))
    permits = {g: float(t) for g, t in pm.group_by("geoid").agg(pl.col("units_total").sum()).iter_rows()}
    years = {g: n for g, n in pm.group_by("geoid").agg(pl.col("year").n_unique()).iter_rows()}
    rows = (pl.scan_parquet(root / RENT).filter((pl.col("vintage") == 2024) & (pl.col("summary_level") == "050") & pl.col("geoid").is_in(counties))
            .select("geoid", "median_gross_rent_usd").collect())
    if rows["geoid"].n_unique() != rows.height:
        raise SystemExit("e194: more than one 2024 rent row for a county")
    rent24 = {str(g): r for g, r in rows.iter_rows()}
    rates = {"acs_2015_2019": pre["rates_2019"], "census_2000": json.loads((root / STOCK).read_text())["national_rates"]["census_2000"]}
    return {"acs": acs, "permits": permits, "permit_years": years, "rent24": rent24, "cpi": pre["cpi"], "rates": rates,
            "rent_parquet_sha256": sha(root / RENT), "permits_table_sha256": pre["permits_table_sha256"]}


def stub_inputs(path: Path) -> dict:
    d = json.loads(path.read_text())
    tup = lambda m: {k: tuple(v) for k, v in m.items()}  # noqa: E731
    return {"acs": {int(v): {g: tup(c) for g, c in x.items()} for v, x in d["acs"].items()}, "permits": d["permits"],
            "permit_years": {g: 5 for g in d["permits"]}, "rent24": d["rent24"], "cpi": d["cpi"], "rates": d["rates"]}


def compute(inputs: dict, counties: list[str]) -> dict:
    rates = inputs["rates"]
    rows = []
    for g in counties:
        c19, c14 = inputs["acs"][2019].get(g), inputs["acs"][2014].get(g)
        if not c19 or not c14:
            rows.append({"geoid": g, "missing": "ACS rows"})
            continue
        if g not in inputs["permits"] or inputs["permit_years"].get(g, 0) != len(PERMIT_YEARS):
            rows.append({"geoid": g, "missing": "permit years (a year of 2013 to 2017 absent)"})
            continue
        m = measure(g, c19, c14, inputs["permits"][g], rates)
        if "missing" in m:
            rows.append(m)
            continue
        r19, r24 = c19.get("B25064_001", (None, 0))[0], inputs["rent24"].get(g)
        m["units"] = c19.get("B25001_001", (None, 0))[0]
        m["rent_growth"] = round((r24 / r19) / inputs["cpi"]["ratio"] - 1, 6) if (r19 or 0) > 0 and (r24 or 0) > 0 else None
        rows.append(m)
    return {"national_rates": {k: {b: round(v[b], 6) for b in BANDS} for k, v in rates.items()}, "counties": rows, "readings": evaluate(rows)}


# --------------------------------------------------------------------------------------------- scoring (once)


def stub_origin_problem(root: Path) -> str | None:
    o = _git(root, "remote", "get-url", "origin").stdout.strip()
    p = Path(o)
    tmp = Path(tempfile.gettempdir()).resolve()
    if not o or "://" in o or not p.is_dir():
        return f"origin {o!r} is not a local folder"
    p = p.resolve()
    if p.name != "remote.git" or not p.parent.name.startswith("e194-dry-run-") or tmp not in p.parents:
        return f"origin {p} is not the dry run's bare repository"
    return None


def marker_in_history(root: Path) -> bool:
    return any(_git(root, "log", "--all", "--format=%H", "--", p).stdout.strip() for p in (STARTED, RESULT))


def commit_push(root: Path, files: list[str], msg: str) -> str:
    branch = _git(root, "symbolic-ref", "--short", "HEAD", check=True).stdout.strip()
    _git(root, "add", "--", *files, check=True)
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", msg], capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"e194: commit failed; nothing further done\n{(c.stdout + c.stderr)[-2000:]}")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    p = _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    if p.returncode:
        raise SystemExit(f"e194: push of {head} failed; nothing further done\n{p.stderr[-2000:]}")
    return head


def score_cmd(root: Path, stub: str | None) -> dict:
    from pipeline import scoring_unlock
    if stub and (why := stub_origin_problem(root)):
        raise SystemExit(f"e194 score: refused: --stub runs only inside the dry run's throwaway clone ({why})")
    info = scoring_unlock.require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=root)
    if _git(root, "fetch", "-q", "origin").returncode:
        raise SystemExit("e194 score: refused: git fetch origin failed, so the scored-once check cannot be trusted")
    if marker_in_history(root):
        raise SystemExit("e194 score: refused: E-194 has a start marker or result in history (scored once)")
    os.environ["GLASSBOX_ARCHIVE"] = "0"
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("e194 score: refused: the release archive is not off")
    reg = json.loads((root / REGISTRATION).read_text())
    pl_ = json.loads((root / POOL).read_text())
    if hashlib.sha256(",".join(pl_["counties"]).encode()).hexdigest() != reg["test_set"]["counties_sha256"]:
        raise SystemExit("e194 score: refused: the pool is not the registered county set")
    log: list[dict] = []
    fetch = make_fetch(log)
    pre = preflight(root, reg, list(STATES), None, fetch, stub=bool(stub))  # refuses before any marker
    (root / STARTED).write_text(json.dumps({"experiment": EXPERIMENT, "unlock": info, "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                                            "pool_sha256": sha(root / POOL), "stub": bool(stub), "preflight": pre["checks"]}, indent=1) + "\n")
    marker = commit_push(root, [STARTED], "E-194 start marker: the one scoring run has started (scored once; tools/e194_market_balance.py)")
    try:
        inputs = stub_inputs(Path(stub)) if stub else real_inputs(root, pl_["counties"], list(STATES), fetch, pre)
        inputs["fetch_log"] = log if not stub else [{"stub": "no request leaves the process"}]
        out = compute(inputs, pl_["counties"])
    except BaseException as e:
        (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
        (root / RESULT).write_text(json.dumps({"experiment": EXPERIMENT, "stub": bool(stub), "start_marker": {"commit": marker}, "unlock": info,
                                               "stopped": f"{type(e).__name__}: {e}"[:500], "readings": None}, indent=1) + "\n")
        commit_push(root, [RESULT], f"E-194 stopped after the start marker ({type(e).__name__}); scored once, not rerun")
        raise
    res = {"experiment": EXPERIMENT, "stub": bool(stub), "start_marker": {"commit": marker}, "unlock": info, "release_archive": "off",
           "preflight": pre["checks"], "cpi": inputs["cpi"], "rent_parquet_sha256": inputs.get("rent_parquet_sha256"),
           "permits_table_sha256": inputs.get("permits_table_sha256"), "fetch_log": inputs["fetch_log"], **out}
    (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
    (root / RESULT).write_text(json.dumps(res, indent=1) + "\n")
    commit_push(root, [RESULT], f"E-194 scored once{' (stub)' if stub else ''}: {out['readings']['result']}")
    return res


# --------------------------------------------------------------------------------------------- synthetic file and dry run


def synthetic(counties: list[str], seed: int = 194) -> dict:
    """SYNTHETIC inputs for the pool counties (seed 194): ACS cells, permits, rents and a CPI ratio. Not a measurement."""
    r = random.Random(seed)
    acs = {"2014": {}, "2019": {}}
    permits, rent24 = {}, {}
    for g in counties:
        size = r.randint(2_000, 300_000)
        c19: dict[str, list[float]] = {}
        for b in BANDS:
            for line in POP_LINES[b]:
                for off in (0, 24):
                    c19[f"B01001_{line + off:03d}"] = [round(size * r.uniform(0.005, 0.02)), round(size * 0.003)]
            for line in HH_LINES[b]:
                for off in (0, 10):
                    c19[f"B25007_{line + off:03d}"] = [round(size * r.uniform(0.002, 0.01)), round(size * 0.002)]
        hh = round(size * 0.4)
        c19.update({"B25003_001": [hh, round(hh * 0.01)], "B25003_003": [round(hh * r.uniform(0.2, 0.45)), round(hh * 0.01)],
                    "B25004_002": [round(hh * r.uniform(0.005, 0.04)), round(hh * 0.004)], "B25004_003": [round(hh * 0.004), round(hh * 0.002)],
                    "B25064_001": [r.randint(700, 1600), 30], "B25001_001": [round(hh * 1.1), round(hh * 0.01)]})
        acs["2019"][g] = c19
        acs["2014"][g] = {"B25003_001": [round(hh * r.uniform(0.94, 1.0)), round(hh * 0.01)]}
        permits[g] = round(hh * r.uniform(0.0, 0.5))
        rent24[g] = round(c19["B25064_001"][0] * r.uniform(1.1, 1.4))
    rates = {"acs_2015_2019": {b: round(r.uniform(0.1, 0.6), 4) for b in BANDS}, "census_2000": {b: round(r.uniform(0.1, 0.6), 4) for b in BANDS}}
    return {"what": "SYNTHETIC inputs for the E-194 dry run (seed 194); not a measurement", "seed": seed, "acs": acs, "permits": permits, "rent24": rent24,
            "cpi": {"series": "synthetic", "ratio": 1.2}, "rates": rates}


def dry_run(root: Path, registration: Path, keep: bool = False) -> dict:
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e194 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    branch = "e194-dry-run"
    tmp = Path(tempfile.mkdtemp(prefix="e194-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-500:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e194 dry-run: step {name} failed\n{detail[-3000:]}")
    try:
        bare, clone = tmp / "remote.git", tmp / "clone"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
        for link in ("node_modules", "app/node_modules", "data/processed"):
            if (root / link).exists():
                (clone / link).parent.mkdir(parents=True, exist_ok=True)
                if (clone / link).exists() or (clone / link).is_symlink():
                    continue
                os.symlink((root / link).resolve(), clone / link)
        _git(clone, "checkout", "-q", "-B", branch, head, check=True)
        _git(clone, "remote", "set-url", "origin", str(bare), check=True)
        _git(clone, "config", "core.hooksPath", ".githooks", check=True)
        _git(clone, "push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}", check=True)
        _git(clone, "fetch", "-q", "origin", check=True)
        _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch, check=True)
        step("clone, bare remote, branch tracks origin/phase3/cross-validation", True)
        reg = json.loads(registration.read_text())
        for row in reg["guards"]["G-E"]["component_audit"]:
            row["readings"] = {k: 0.0 for k in row["readings"]}
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["status"] = "REGISTERED (dry-run clone copy with dummy G-E readings; never in the repository)"
        (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
        log = clone / "docs/AI-USE-LOG.md"
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-194 dry run: registration copy (throwaway clone) | never in the repository |\n")
        _git(clone, "add", "--", REGISTRATION, "docs/AI-USE-LOG.md", check=True)
        c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"E-194 dry run: registration copy\n\n{coauthor}\n"], capture_output=True, text=True)
        step("commit through the hooks (Rules Gate with gitleaks and the R20 lint)", c.returncode == 0, c.stdout + c.stderr)
        rc = _git(clone, "rev-parse", "HEAD", check=True).stdout.strip()
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        step("push to the bare remote", p.returncode == 0, p.stderr)
        from pipeline.scoring_unlock import unlock_problems
        before = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=clone)
        step("unlock refused before the review record and unlock exist", bool(before), "; ".join(before)[:400])
        refused = subprocess.run(["uv", "run", "--frozen", "python", "tools/e194_market_balance.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True)
        step("the scorer refuses to run without the scoring unlock", refused.returncode != 0 and "refused" in (refused.stdout + refused.stderr).lower(), (refused.stdout + refused.stderr)[-400:])
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps({"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
                                                                          "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}, indent=1) + "\n")
        (clone / UNLOCK).write_text(json.dumps({"experiment": EXPERIMENT, "decision": DECISION, "scoring_commit": rc, "dry_run_commit": head,
                                                "registration": REGISTRATION, "registration_sha256": sha(clone / REGISTRATION)}, indent=1) + "\n")
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-194 dry run: G-G review record and scoring unlock (throwaway clone) | dummy review; never in the repository |\n")
        _git(clone, "add", "--", f"validation/reviews/{rc}.json", UNLOCK, "docs/AI-USE-LOG.md", check=True)
        c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"E-194 dry run: review record and scoring unlock\n\n{coauthor}\n"], capture_output=True, text=True)
        step("review and unlock commit through the hooks", c.returncode == 0, c.stdout + c.stderr)
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        after = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=clone)
        step("the shared unlock accepts it", p.returncode == 0 and not after, "; ".join(after)[:400])
        env = {k: v for k, v in os.environ.items() if k != "GLASSBOX_ARCHIVE"}
        pf = subprocess.run(["uv", "run", "--frozen", "python", "tools/e194_market_balance.py", "score"], cwd=clone, capture_output=True, text=True, env=env)
        _git(clone, "fetch", "-q", "origin")
        step("a real run with the CPI file absent is refused by the preflight before any marker (amendment 2)",
             pf.returncode != 0 and "preflight: refused" in (pf.stdout + pf.stderr) and not marker_in_history(clone) and not _git(clone, "status", "--porcelain").stdout.strip(),
             (pf.stdout + pf.stderr)[-400:])
        s = subprocess.run(["uv", "run", "--frozen", "python", "tools/e194_market_balance.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True, env=env)
        step("score on the synthetic inputs: marker commit and push, measure, test, result commit and push", s.returncode == 0, s.stdout + s.stderr)
        res = json.loads((clone / RESULT).read_text())
        step("the result holds every pool county and a reading; tree clean", len(res["counties"]) == len(json.loads((clone / POOL).read_text())["counties"])
             and res["readings"]["result"] in ("PASS", "FAIL", "INSUFFICIENT EVIDENCE") and not _git(clone, "status", "--porcelain").stdout.strip(), res["readings"]["result"])
        remote = _git(bare, "log", "--format=%s", branch).stdout
        step("marker and result are on the remote branch", "E-194 start marker" in remote and "E-194 scored once" in remote, remote[:300])
        s2 = subprocess.run(["uv", "run", "--frozen", "python", "tools/e194_market_balance.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True, env=env)
        step("a second run is refused (scored once)", s2.returncode != 0 and "refused" in (s2.stdout + s2.stderr), (s2.stdout + s2.stderr)[-300:])
        return {"experiment": EXPERIMENT, "result": "pass", "commit": head, "ran_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "what": "tools/e194_market_balance.py dry-run: the scoring path on the synthetic inputs (seed 194) in a throwaway clone with a bare remote",
                "registration_draft_sha256": sha(registration), "pool_sha256": sha(root / POOL), "synthetic_sha256": sha(root / SYNTHETIC),
                "code_sha256": {"tools/e194_market_balance.py": sha(root / "tools/e194_market_balance.py")},
                "dummy_result": {"result": res["readings"]["result"], "counties_scored": res["readings"]["counties_scored"], "preflight": res["preflight"]}, "steps": steps}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


DEVELOPMENT = "validation/accuracy/e194/development.json"


def develop(root: Path, cpi_path: Path | None) -> dict:
    """G-E: the registered measure and rule on the development counties (Pennsylvania and New Hampshire, never evidence
    counties), sealed and locked counties dropped through the same guard calls. Not a scoring run: no unlock, no marker."""
    import polars as pl
    from pipeline import crossval, sealed
    reg = json.loads((root / REGISTRATION).read_text())
    ids = (pl.scan_parquet(root / "data/processed/acs5_housing.parquet").select("geoid", "state_fips", "summary_level")
           .filter(pl.col("state_fips").is_in(list(DEV_STATES)) & (pl.col("summary_level") == "050")).collect())
    allc = sorted(str(g) for g in ids["geoid"])
    locked = {f: crossval.locked(f) for f in crossval.FAMILIES}
    keep = [g for g in allc if not any(sealed.is_sealed(g, y) for y in GUARD_YEARS) and not any(g in locked[f] for f in crossval.FAMILIES)]
    log: list[dict] = []
    fetch = make_fetch(log)
    pre = preflight(root, reg, list(DEV_STATES), cpi_path, fetch)
    inputs = real_inputs(root, keep, list(DEV_STATES), fetch, pre)
    inputs["fetch_log"] = log
    out = compute(inputs, keep)
    return {"experiment": EXPERIMENT, "what": "G-E development reading: the registered measure and rule on Pennsylvania and New Hampshire counties (development, never evidence)",
            "registration_sha256": sha(root / REGISTRATION), "code_sha256": sha(Path(__file__)), "counties_in_states": len(allc), "kept": len(keep),
            "preflight": pre["checks"], "cpi": inputs["cpi"], "rent_parquet_sha256": inputs["rent_parquet_sha256"],
            "permits_table_sha256": inputs["permits_table_sha256"], "fetch_log": inputs["fetch_log"], **out}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pool")
    sub.add_parser("synthetic")
    dv = sub.add_parser("develop")
    dv.add_argument("--cpi", default=None, help="the CPI snapshot file, where it is kept (its SHA-256 is checked)")
    s = sub.add_parser("score")
    s.add_argument("--stub", default=None)
    d = sub.add_parser("dry-run")
    d.add_argument("--registration", required=True)
    d.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    if a.cmd == "pool":
        (ROOT / POOL).parent.mkdir(parents=True, exist_ok=True)
        rec = pool(ROOT)
        (ROOT / POOL).write_text(json.dumps(rec, indent=1) + "\n")
        print(POOL, rec["kept"], "counties", rec["counties_sha256"])
    elif a.cmd == "synthetic":
        (ROOT / SYNTHETIC).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / SYNTHETIC).write_text(json.dumps(synthetic(json.loads((ROOT / POOL).read_text())["counties"]), indent=1) + "\n")
        print(SYNTHETIC)
    elif a.cmd == "develop":
        rec = develop(ROOT, Path(a.cpi) if a.cpi else None)
        (ROOT / DEVELOPMENT).write_text(json.dumps(rec, indent=1) + "\n")
        print(DEVELOPMENT, rec["readings"]["result"], json.dumps(rec["readings"]["van_elteren"]))
    elif a.cmd == "score":
        res = score_cmd(ROOT, a.stub)
        print("E-194", res["readings"]["result"], "(stub)" if res["stub"] else "")
    else:
        rec = dry_run(ROOT, Path(a.registration), a.keep)
        (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
        print(DRY_RUN, rec["result"], rec["commit"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
