"""E-139 (D-179): H-1B worksite exposure by county as a local demand signal in the baseline (Paul, 2026-10-18).

What:   fetch        DOL OFLC LCA disclosure files (H-1B, H-1B1, E-3), one per fiscal year (FY2009: legacy eFile and
                     iCERT), and the Census 2020 code lists used to place worksites in counties, into outputs/e139/raw/
                     (git-ignored); URL, bytes and SHA-256 in validation/experiments/e139/provenance.json.
        signal       per fiscal year, certified positions by county at each case's primary worksite (cached per file
                     in outputs/e139/counts/), mapping coverage, and the signal by start year:
                         x_c(o) = ln(1 + 1000 E_c(o - 1) / J_c(o - 1)),  centred on the mean over that start year's counties,
                     E = workers requested on CERTIFIED or CERTIFIED-WITHDRAWN cases (each case number once), J = QCEW
                     annual county employment (data/processed/qcew_county_annual.parquet).
        feasibility  the registered stop rule (E-139 in validation/experiments.json); reads no outcome.
        rows / fit / score / retro / humming / gates   only if feasible (registered; the E-121 path).
Worksites: the county name in the file when it has one and it matches a county of the worksite's state; else the
        city as a Census 2020 place of that state (incorporated places before CDPs; a place in several counties goes to
        its county with the most QCEW jobs in 2010); else a county subdivision of that state (census county divisions
        excluded); else unmapped. Names: upper case, '&' as AND, punctuation dropped, leading ST/FT/MT expanded, Census
        descriptors (the trailing lower-case words, parentheses) dropped; a city not found as written is tried again
        without a trailing CITY, TOWN, VILLAGE, TOWNSHIP or BOROUGH.
Real time: start year o (information date 1 June o + 1) uses FY o - 1 (ended 30 September o - 1). DOL posts no
        original release dates (the files were re-posted in 2020), so one extra year is the conservative lag (as E-121,
        E-129); the files are DOL's final versions. QCEW is the data/processed vintage (revised little; disclosed).
Mechanism (one, everywhere, D-136): production (E-117 anchor) plus an annual log drift g_c = beta_r* (x_c - mean) per
        county (cli/baseline-backtest.ts --cycle-drift; cli/run.ts --baseline-cycle-drift), beta by Census region
        partially pooled toward national, beta_r* = (n_r beta_r + 2000 beta) / (n_r + 2000), fitted out of sample.
Usage:  uv run python -m pipeline.e139_h1b fetch | signal | feasibility | rows | fit | score | retro | humming | gates
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import shutil
import statistics as st
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import polars as pl

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e139"
RAW = OUT / "raw"
COUNTS = OUT / "counts"
VAL = ROOT / "validation/experiments/e139"
NAME = "E139"
SEED = 139
REPS = 2000
H = 5
LAG = 1  # start year o uses FY o - 1
START_YEARS = list(range(2005, 2020))
BUST = list(range(2005, 2010))
EXPANSION = list(range(2010, 2020))
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
TYPES = ["rural", "suburban", "urban"]
N0 = 2000
MASKED = {"53", "37", "26", "30"}  # no-inspection states (Paul, 2026-10-18; D-157)
BETA_GRID = [round(-0.10 + 0.0025 * i, 4) for i in range(81)]
MIN_INFORMED, MIN_BUST, MIN_MAPPED = 10, 1, 0.90  # registered feasibility thresholds (F1, F2, F4)
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
BUILDER = "validation/builder_rule.json"  # the committed benchmark table carries it (E-138, D-178)
QCEW = ROOT / "data/processed/qcew_county_annual.parquet"
DOL = "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/"
FILES = {  # fiscal year -> disclosure files (dol.gov performance-data page, checked 2026-10-18)
    2008: ["H-1B_Case_Data_FY2008.xlsx"], 2009: ["H-1B_Case_Data_FY2009.xlsx", "Icert_%20LCA_%20FY2009.xlsx"],
    2010: ["H-1B_FY2010.xlsx"], 2011: ["H-1B_iCert_LCA_FY2011_Q4.xlsx"], 2012: ["LCA_FY2012_Q4.xlsx"], 2013: ["LCA_FY2013.xlsx"],
    2014: ["H-1B_FY14_Q4.xlsx"], 2015: ["H-1B_Disclosure_Data_FY15_Q4.xlsx"], 2016: ["H-1B_Disclosure_Data_FY16.xlsx"],
    2017: ["H-1B_Disclosure_Data_FY17.xlsx"], 2018: ["H-1B_Disclosure_Data_FY2018_EOY.xlsx"],
    2021: [f"LCA_Disclosure_Data_FY2021_Q{q}.xlsx" for q in (1, 2, 3, 4)],
}
CENSUS = "https://www2.census.gov/geo/docs/reference/codes2020/"
CODE_LISTS = ["national_place_by_county2020.txt", "national_cousub2020.txt", "national_county2020.txt"]
DOL_TERMS = ("Checked 2026-10-18: the OFLC performance-data page states the disclosure files 'provide public access' to "
             "the program data; no other terms; DOL is a federal agency and the files are U.S. Government works "
             "(17 U.S.C. 105), public domain. https://www.dol.gov/agencies/eta/foreign-labor/performance")
CENSUS_TERMS = "U.S. Census Bureau code lists: public domain (17 U.S.C. 105), keyless; https://www.census.gov/about/policies/open-gov/open-data.html"


def _raw_name(f: str) -> str:
    return f.replace("%20", "")


# ---------------------------------------------------------------- acquisition


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    prov_f = VAL / "provenance.json"
    old = {r["file"]: r for r in json.loads(prov_f.read_text())["files"]} if prov_f.exists() else {}
    log = []
    jobs = [(DOL + f, _raw_name(f), fy) for fy, fs in FILES.items() for f in fs] + [(CENSUS + f, f, None) for f in CODE_LISTS]
    for url, name, fy in jobs:
        dest = RAW / name
        if dest.exists() and name in old and old[name]["sha256"] == sha256_of(dest):
            r = old[name]
        else:
            r = {"file": name, "fiscal_year": fy, **download(url, dest, timeout_s=900), "accessed": dt.date.today().isoformat(),
                 "license": "Public domain (U.S. Government work, 17 U.S.C. 105)", "terms_note": DOL_TERMS if fy else CENSUS_TERMS}
        log.append(r)
        print(name, r["bytes"])
    VAL.mkdir(parents=True, exist_ok=True)
    prov_f.write_text(json.dumps({"description": "E-139 raw files (outputs/e139/raw/, git-ignored; re-fetch with `uv run python -m pipeline.e139_h1b fetch`)",
                                  "not_used": "flcdatacenter.com (older LCA years, a DOL contractor site): not used; the dol.gov files start in FY2008",
                                  "files": log}, indent=1) + "\n")


def _check(name: str) -> Path:
    prov = {r["file"]: r for r in json.loads((VAL / "provenance.json").read_text())["files"]}
    p = RAW / name
    if sha256_of(p) != prov[name]["sha256"]:
        raise SystemExit(f"{name}: SHA-256 differs from validation/experiments/e139/provenance.json")
    return p


# ---------------------------------------------------------------- worksite to county

STATE_NAMES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA", "COLORADO": "CO", "CONNECTICUT": "CT",
    "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC", "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL",
    "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE",
    "NEVADA": "NV", "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
}
EXPAND = {"ST": "SAINT", "FT": "FORT", "MT": "MOUNT"}
CITY_SUFFIX = ("CITY", "TOWN", "VILLAGE", "TOWNSHIP", "TWP", "BOROUGH", "BORO")
COUNTY_SUFFIX = ("COUNTY", "PARISH", "BOROUGH", "CENSUS AREA", "MUNICIPALITY", "CITY AND BOROUGH")


def norm(s: object) -> str:
    t = re.sub(r"\(.*?\)", " ", str(s or "")).upper().replace("&", " AND ")
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    w = t.split()
    if w and w[0] in EXPAND:
        w[0] = EXPAND[w[0]]
    return " ".join(w)


def census_base(name: str) -> str:
    """Census place or subdivision name without its descriptor: parentheses and the trailing lower-case words ('city',
    'town', 'CDP', 'metropolitan government')."""
    w = re.sub(r"\(.*?\)", " ", name).split()
    while w and (w[-1] == "CDP" or w[-1].islower()):
        w.pop()
    return norm(" ".join(w))


class Mapper:
    def __init__(self) -> None:
        jobs10 = {r["geoid"]: r["employment"] or 0.0 for r in pl.read_parquet(QCEW).filter(pl.col("year") == 2010).iter_rows(named=True)}

        def rows(f: str):
            lines = _check(f).read_text(encoding="latin-1").splitlines()
            head = lines[0].split("|")
            return [dict(zip(head, ln.split("|"))) for ln in lines[1:] if ln.strip()]
        self.county: dict[tuple[str, str], str] = {}
        stripped: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
        for r in rows("national_county2020.txt"):
            g = r["STATEFP"] + r["COUNTYFP"]
            full = norm(r["COUNTYNAME"])
            self.county[(r["STATE"], full)] = g
            base = full
            for suf in sorted(COUNTY_SUFFIX, key=len, reverse=True):
                if base.endswith(" " + suf):
                    base = base[: -len(suf) - 1]
                    break
            # 'Baltimore County' before 'Baltimore city' for a bare 'BALTIMORE'
            stripped[(r["STATE"], base)].append((0 if full.endswith("COUNTY") or full.endswith("PARISH") else 1, g))
        for k, v in stripped.items():
            self.county.setdefault(k, sorted(v)[0][1])
        cand: dict[tuple[str, str], list[tuple[int, float, str]]] = defaultdict(list)
        raw: list[tuple[str, str, tuple[int, float, str]]] = []
        for r in rows("national_place_by_county2020.txt"):
            g = r["STATEFP"] + r["COUNTYFP"]
            pri = 0 if r["TYPE"].startswith("INCORPORATED") else 1
            cand[(r["STATE"], census_base(r["PLACENAME"]))].append((pri, -jobs10.get(g, 0.0), g))
            raw.append((r["STATE"], r["PLACENAME"], (pri, -jobs10.get(g, 0.0), g)))
        for r in rows("national_cousub2020.txt"):
            if r["CLASSFP"] == "Z5":  # census county divisions: statistical areas, not places people name
                continue
            g = r["STATEFP"] + r["COUNTYFP"]
            cand[(r["STATE"], census_base(r["COUSUBNAME"]))].append((2, -jobs10.get(g, 0.0), g))
            raw.append((r["STATE"], r["COUSUBNAME"], (2, -jobs10.get(g, 0.0), g)))
        # Aliases (amendment before any fit or outcome, E-139): consolidated and statistical names that people shorten,
        # e.g. 'Nashville-Davidson', 'Lexington-Fayette', 'Louisville/Jefferson County', 'Urban Honolulu', 'Boise City'
        # -> NASHVILLE, LEXINGTON, LOUISVILLE, HONOLULU, BOISE; used only where the short name is not itself a name.
        alias: dict[tuple[str, str], list[tuple[int, float, str]]] = defaultdict(list)
        for stt, name, (p, j, g) in raw:
            base = census_base(name)
            shorts = set()
            if re.search(r"[-/]", name):
                shorts.add(norm(re.split(r"[-/]", name)[0]))
            if base.startswith("URBAN "):
                shorts.add(base[6:])
            if base.endswith(" CITY"):
                shorts.add(base[:-5])
            for sh in shorts:
                if sh and (stt, sh) not in cand:
                    alias[(stt, sh)].append((p + 3, j, g))
        self.city = {k: sorted(v)[0][2] for k, v in {**alias, **cand}.items()}

    def __call__(self, city: object, state: object, county: object) -> tuple[str | None, str]:
        s = str(state or "").strip().upper()
        s = STATE_NAMES.get(norm(s), s)
        if county:
            c = norm(county)
            for k in (c, *[c[: -len(x) - 1] for x in COUNTY_SUFFIX if c.endswith(" " + x)]):
                if (s, k) in self.county:
                    return self.county[(s, k)], "county name"
        c = norm(city)
        if (s, c) in self.city:
            return self.city[(s, c)], "city"
        for suf in CITY_SUFFIX:
            if c.endswith(" " + suf) and (s, c[: -len(suf) - 1]) in self.city:
                return self.city[(s, c[: -len(suf) - 1])], "city"
        return None, "unmapped"


# ---------------------------------------------------------------- counts per file

COLS = {
    "case": ["CASE_NUMBER", "CASE_NO", "LCA_CASE_NUMBER"],
    "status": ["CASE_STATUS", "STATUS", "APPROVAL_STATUS", "LCA_CASE_STATUS"],
    "workers": ["TOTAL_WORKER_POSITIONS", "TOTAL_WORKERS", "TOTAL WORKERS", "NBR_IMMIGRANTS"],
    "city": ["WORKSITE_CITY", "WORKSITE_CITY_1", "CITY_1", "LCA_CASE_WORKLOC1_CITY", "WORK_LOCATION_CITY1", "WORKLOC1_CITY"],
    "state": ["WORKSITE_STATE", "WORKSITE_STATE_1", "STATE_1", "LCA_CASE_WORKLOC1_STATE", "WORK_LOCATION_STATE1", "WORKLOC1_STATE"],
    "county": ["WORKSITE_COUNTY", "WORKSITE_COUNTY_1"],
}


def count_file(name: str) -> dict:
    """Certified positions by county at the primary worksite, for one disclosure file (cached)."""
    import openpyxl
    COUNTS.mkdir(parents=True, exist_ok=True)
    path = _check(name)
    cache = COUNTS / f"{name}.json"
    sha = sha256_of(path)
    if cache.exists():
        c = json.loads(cache.read_text())
        if c["sha256"] == sha:
            return c
    mp = Mapper()
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb[wb.sheetnames[0]]
    it = ws.iter_rows(values_only=True)
    head = [str(h or "").strip().upper() for h in next(it)]
    idx = {}
    for k, names in COLS.items():
        hit = next((head.index(n) for n in names if n in head), None)
        if hit is None and k != "county":
            raise SystemExit(f"{name}: no column for {k} in {head}")
        idx[k] = hit
    seen: set = set()
    by: dict[str, float] = defaultdict(float)
    tot = mapped = cases = dup = 0
    how: dict[str, float] = defaultdict(float)
    unmapped: dict[str, float] = defaultdict(float)
    for row in it:
        if not row or row[idx["case"]] is None:
            continue
        if not str(row[idx["status"]] or "").strip().upper().startswith("CERTIFIED"):
            continue
        cn = str(row[idx["case"]]).strip()
        if cn in seen:
            dup += 1
            continue
        seen.add(cn)
        try:
            w = float(row[idx["workers"]])
        except (TypeError, ValueError):
            w = 1.0
        w = w if w > 0 else 1.0
        g, kind = mp(row[idx["city"]], row[idx["state"]], row[idx["county"]] if idx["county"] is not None else None)
        cases += 1
        tot += w
        how[kind] += w
        if g:
            mapped += w
            by[g] += w
        else:
            unmapped[f"{norm(row[idx['city']])}|{str(row[idx['state']] or '').strip().upper()}"] += w
    wb.close()
    top = sorted(unmapped.items(), key=lambda kv: -kv[1])[:25]
    c = {"file": name, "sha256": sha, "columns": {k: (head[i] if i is not None else None) for k, i in idx.items()},
         "certified_cases": cases, "duplicate_case_rows_skipped": dup, "positions": tot, "positions_mapped": mapped,
         "mapped_share": round(mapped / tot, 4) if tot else None, "positions_by_method": dict(how),
         "top_unmapped": top, "by_county": {g: round(v, 1) for g, v in sorted(by.items())}}
    cache.write_text(json.dumps(c) + "\n")
    return c


def cmd_signal() -> None:
    names = [_raw_name(f) for fs in FILES.values() for f in fs]
    with ProcessPoolExecutor(4) as ex:
        res = dict(zip(names, ex.map(count_file, names)))
    qcew = pl.read_parquet(QCEW)
    jobs = {(r["geoid"], r["year"]): r["employment"] for r in qcew.iter_rows(named=True)}
    fy_counts, fy_cov = {}, {}
    for fy, fs in FILES.items():
        by: dict[str, float] = defaultdict(float)
        tot = mapped = 0.0
        for f in fs:
            c = res[_raw_name(f)]
            tot += c["positions"]
            mapped += c["positions_mapped"]
            for g, v in c["by_county"].items():
                by[g] += v
        fy_counts[fy] = by
        fy_cov[fy] = {"files": [_raw_name(f) for f in fs], "positions": round(tot), "mapped_share": round(mapped / tot, 4),
                      "columns": [res[_raw_name(f)]["columns"] for f in fs],
                      "positions_by_method": [res[_raw_name(f)]["positions_by_method"] for f in fs]}

    def x_for(fy: int) -> dict:
        xs = {}
        for (g, y), j in jobs.items():
            if y == fy and j and j > 0:
                xs[g] = math.log1p(1000 * fy_counts[fy].get(g, 0.0) / j)
        m = sum(xs.values()) / len(xs)
        return {"fiscal_year": fy, "qcew_year": fy, "centre": round(m, 5), "counties": len(xs),
                "county": {g: round(v - m, 5) for g, v in sorted(xs.items())}}
    sig = {"description": "E-139 signal: x = ln(1 + 1000 certified LCA positions at the primary worksite in FY o - 1 / QCEW jobs in o - 1), "
                          "centred on that start year's county mean; start year o uses FY o - 1 (registered lag)",
           "by_origin": {}, "coverage_by_fiscal_year": fy_cov}
    for o in START_YEARS:
        if (o - LAG) in fy_counts and any(y == o - LAG for _, y in jobs):
            sig["by_origin"][str(o)] = x_for(o - LAG)
    from pipeline.e121_price_cost import case_origin
    sig["retrocasts"] = {}
    for case in ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "houston_lot_size_2013", "portland_rip_2020", "austin_home_2023"]:
        s, o = case_origin(case)
        sig["retrocasts"][case] = {"state": s, "start_year": o, **(x_for(o - LAG) if (o - LAG) in fy_counts else {"fiscal_year": o - LAG, "county": None})}
    VAL.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "signal.json").write_text(json.dumps(sig) + "\n")
    summ = {k: v for k, v in sig.items() if k not in ("by_origin", "retrocasts")}
    summ["by_origin"] = {o: {k: v[k] for k in ("fiscal_year", "centre", "counties")} for o, v in sig["by_origin"].items()}
    summ["retrocasts"] = {c: {k: v.get(k) for k in ("state", "start_year", "fiscal_year", "centre")} for c, v in sig["retrocasts"].items()}
    # D-157: masked states' names and counts left out of the committed summary (full list in outputs/e139/counts/)
    abbr = {"WA", "NC", "MI", "MT"}
    summ["unmapped_top_by_file"] = {n: [u for u in c["top_unmapped"] if u[0].rsplit("|", 1)[-1] not in abbr][:10] for n, c in res.items()}
    summ["unmapped_masked_states_omitted"] = "WA, NC, MI, MT (D-157)"
    (VAL / "signal_summary.json").write_text(json.dumps(summ, indent=1) + "\n")
    for fy, c in fy_cov.items():
        print(fy, c["positions"], c["mapped_share"])


def cmd_feasibility() -> None:
    sig = json.loads((OUT / "signal.json").read_text())
    qyears = set(pl.read_parquet(QCEW, columns=["year"])["year"].unique().to_list())
    informed = [o for o in START_YEARS if str(o) in sig["by_origin"]]
    used_fy = sorted({o - LAG for o in informed} | {v["fiscal_year"] for v in sig["retrocasts"].values()})
    cov = sig["coverage_by_fiscal_year"]
    f = {
        "F1_at_least_10_of_15_start_years_informed": {"value": len(informed), "pass": len(informed) >= MIN_INFORMED},
        "F2_at_least_1_bust_start_year_informed": {"value": [o for o in informed if o in BUST], "pass": sum(o in BUST for o in informed) >= MIN_BUST},
        "F3_every_informed_start_year_has_a_non_overlapping_training_year": {
            "value": {str(o): [x for x in informed if abs(x - o) >= H] for o in informed},
            "pass": all(any(abs(x - o) >= H for x in informed) for o in informed)},
        "F4_at_least_90pct_positions_mapped_every_fiscal_year_used": {
            "value": {str(fy): cov.get(str(fy), {}).get("mapped_share") for fy in used_fy},
            "pass": all(cov.get(str(fy)) and cov[str(fy)]["mapped_share"] >= MIN_MAPPED for fy in used_fy)},
        "F5_qcew_for_every_informed_start_year": {"value": sorted(o - LAG for o in informed), "pass": all((o - LAG) in qyears for o in informed)},
    }
    doc = {"id": "E-139", "rule": "registered feasibility (E-139); failure stops: no fit, no back-test, no outcome read",
           "informed_start_years": informed, "fiscal_years_used": used_fy, "checks": f, "feasible": all(v["pass"] for v in f.values())}
    (VAL / "feasibility.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: v["pass"] for k, v in f.items()}), "feasible:", doc["feasible"], "informed:", informed)


# ---------------------------------------------------------------- experiment (only if feasible)


def _feasible() -> list[int]:
    d = json.loads((VAL / "feasibility.json").read_text())
    if not d["feasible"]:
        raise SystemExit("E-139 is not feasible under the registered rule: stopped (no fit, no back-test)")
    return d["informed_start_years"]


def backtest(origins: list[int], out: str, drift: Path | None, hr: str | None, bench: bool = False) -> None:
    from pipeline.e121_price_cost import EP as _EP  # same early-permits file
    assert _EP == EP
    if bench:
        cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), "--early-permits", EP, "--exclude-sealed",
               "--calibrate-from", CAL, "--loo", "--rows", "no", "--builder-rule", BUILDER, "--out", out, "--humming-rows", hr]
    else:
        cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP,
               "--calibrate-from", CAL, "--loo", "--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3",
               "--out", out] + (["--humming-rows", hr] if hr else [])
    if drift:
        cmd += ["--cycle-drift", str(drift.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_rows() -> None:
    informed = _feasible()
    backtest(informed, "outputs/e139/bt_prod.json", None, "outputs/e139/hr_prod.json")


def _region() -> dict[str, str]:
    from pipeline.e122_migration import REGION as R
    return R


def cmd_fit() -> None:
    from pipeline.e121_price_cost import cand_median, le
    informed = _feasible()
    REG = _region()
    rows = json.loads((OUT / "bt_prod.json").read_text())["rows"]
    sig = json.loads((OUT / "signal.json").read_text())["by_origin"]
    # sum |error| per (state, start year) at each beta; a county with no signal gets no drift (as in the run)
    tab: dict[tuple[str, int], list] = {}
    for r in rows:
        x = sig[str(r["o"])]["county"].get(r["g"], 0.0)
        cell = tab.setdefault((r["s"], r["o"]), [[0.0] * len(BETA_GRID), 0])
        for i, b in enumerate(BETA_GRID):
            cell[0][i] += abs(le(r["a"], cand_median(r["m"], r["ym"], b * x)))
        cell[1] += 1

    def best(states: set[str], origins: list[int]) -> tuple[float | None, int]:
        tot, n = [0.0] * len(BETA_GRID), 0
        for (s, o), (sums, k) in tab.items():
            if s in states and o in origins:
                n += k
                for i, v in enumerate(sums):
                    tot[i] += v
        if n == 0:
            return None, 0
        i = min(range(len(BETA_GRID)), key=lambda i: (round(tot[i] / n, 10), abs(BETA_GRID[i])))
        return BETA_GRID[i], n

    states = sorted({r["s"] for r in rows})

    def pooled(st_set: set[str], origins: list[int]) -> dict:
        b, n = best(st_set, origins)
        regs = {}
        for reg in sorted(set(REG.values())):
            br, nr = best({s for s in st_set if REG.get(s) == reg}, origins)
            regs[reg] = {"own": br, "n": nr, "pooled": round((nr * (br if br is not None else 0) + N0 * b) / (nr + N0), 5)}
        return {"national": b, "n": n, "regions": regs}
    folds, drift = {}, {}
    for o in informed:
        fs = [x for x in informed if abs(x - o) >= H]
        per, d = {}, {}
        for s in states:
            f = pooled(set(states) - {s}, fs)
            per[s] = f["regions"][REG[s]]["pooled"]
            for g, x in sig[str(o)]["county"].items():
                if g[:2] == s:
                    d[g] = round(per[s] * x, 6)
        folds[str(o)] = {"fit_start_years": fs, "beta_by_held_out_state": per}
        drift[str(o)] = d
    allfit = pooled(set(states), informed)
    loso = {s: pooled(set(states) - {s}, informed)["regions"][REG[s]]["pooled"] for s in states}
    # D-157: the committed record omits the masked states' fold betas (kept in outputs/e139/fits_full.json, git-ignored).
    (OUT / "fits_full.json").write_text(json.dumps({"all_start_years_leave_state_out": loso, "by_start_year": folds}) + "\n")
    loso = {s: v for s, v in loso.items() if s not in MASKED}
    folds = {o: {**f, "beta_by_held_out_state": {s: v for s, v in f["beta_by_held_out_state"].items() if s not in MASKED}} for o, f in folds.items()}
    (VAL / "fits.json").write_text(json.dumps({"masked_states_omitted": "WA, NC, MI, MT fold betas not written here (D-157)",
        "description": "E-139 beta (annual log drift per unit of centred ln(1 + LCA positions per 1,000 jobs)): per scored start year and held-out state, fitted on OTHER states at informed start years whose windows do not overlap; region pooled toward national, (n_r beta_r + 2000 beta) / (n_r + 2000)",
        "grid": [BETA_GRID[0], BETA_GRID[-1], 0.0025], "pooling_n0": N0, "all_start_years_all_states": allfit,
        "all_start_years_leave_state_out": loso, "by_start_year": folds}, indent=1) + "\n")
    (OUT / f"drift_{NAME}.json").write_text(json.dumps({"by_origin": drift}))
    print("all", json.dumps(allfit))
    for o, f in folds.items():
        bs = list(f["beta_by_held_out_state"].values())
        print(o, "beta median", st.median(bs), "range", min(bs), max(bs))


def cmd_score() -> None:
    informed = _feasible()
    d = OUT / f"drift_{NAME}.json"
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda j: backtest(*j), [
            (informed, f"outputs/e139/bt_{NAME}.json", d, f"outputs/e139/hr_{NAME}.json"),
            (E058, "outputs/e139/bench_prod.json", None, "outputs/e139/bench_hr_prod.json", True),
            (E058, f"outputs/e139/bench_{NAME}.json", d, f"outputs/e139/bench_hr_{NAME}.json", True)]))


CASES = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "houston_lot_size_2013", "portland_rip_2020", "austin_home_2023"]


def retro_one(case_id: str, name: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    from pipeline.e121_price_cost import actual
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if name == NAME:
        sig = json.loads((OUT / "signal.json").read_text())["retrocasts"][case_id]
        beta = json.loads((OUT / "fits_full.json").read_text())["all_start_years_leave_state_out"][case["state"]]
        f = OUT / f"drift_case_{case_id}.json"
        f.write_text(json.dumps({"all": {g: round(beta * x, 6) for g, x in (sig["county"] or {}).items()}}))
        cmd += ["--baseline-cycle-drift", str(f.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {name}: run failed\n{(p.stderr or p.stdout)[-3000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = actual(case_id)
    return {"case": case_id, "candidate": name, "q": q, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro() -> None:
    _feasible()
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: retro_one(*j), [(c, n) for n in ["C0", NAME] for c in CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_humming() -> None:
    """Before = make humming on the branch; after = a shadow tree whose E-058 benchmark files come from the candidate's
    benchmark-table run (as E-123). The production benchmark-table run must reproduce the committed files."""
    _feasible()
    # the benchmark-table runs here carry --builder-rule, so they reproduce the builder table (E-138, D-178)
    for a, b in [("validation/baseline_benchmarks_builder.json", "outputs/e139/bench_prod.json"), ("validation/baseline_humming_rows_builder.json", "outputs/e139/bench_hr_prod.json")]:
        x, y = json.loads((ROOT / a).read_text()), json.loads((ROOT / b).read_text())
        x.pop("main_output", None), y.pop("main_output", None)
        x.pop("main_output_sha256", None), y.pop("main_output_sha256", None)
        if x.get("settings", {}).get("calibration"):
            x["settings"]["calibration"].pop("committed_unchanged", None); y["settings"]["calibration"].pop("committed_unchanged", None)
        if json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True):
            raise SystemExit(f"production benchmark-table run does not reproduce {a}")

    def run(cmd, cwd):
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"{' '.join(cmd)} failed\n{p.stderr[-3000:]}")
    run(["make", "humming", "HUMMING_DIR=outputs/e139/humming_before"], ROOT)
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
    doc = {"description": "E-139 humming: before = make humming on the branch; after = the same report in a shadow tree whose benchmark files come "
                          "from the E-058 benchmark-table command with the candidate's drift; the cycle-bias rows (E-108b) not re-run. Reported only.",
           "before": pick(OUT / "humming_before/humming.json"), "after": pick(after / "humming.json")}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1) + "\n")
    for k in doc["before"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"])


def cmd_gates() -> None:
    from pipeline.e121_price_cost import bias_reduction, bias_types, clustered, coverage, le, paired, state_paired
    informed = _feasible()
    load = lambda f: json.loads((OUT / f).read_text())
    want = ["o", "s", "a", "p10", "p50", "p90", "avg5", "last3", "last1", "drift", "trend10"]  # e121.state_paired reads these by position
    for f in ("hr_prod.json", f"hr_{NAME}.json"):
        if load(f)["state_columns"] != want:
            raise SystemExit(f"{f}: state columns are not the 11 e121.state_paired expects")
    prod, cand, hp, hc, retro = load("bt_prod.json"), load(f"bt_{NAME}.json"), load("hr_prod.json"), load(f"hr_{NAME}.json"), load("retro.json")
    P, C = prod["rows"], cand["rows"]
    bust = [o for o in informed if o in BUST]
    pooled = bias_reduction(P, C, informed, REPS, SEED)
    b_bust = bias_reduction(P, C, bust, REPS, SEED)
    b_exp = bias_reduction(P, C, [o for o in informed if o in EXPANSION], REPS, SEED)
    cp, sp = paired(P, C), state_paired(hp, hc)
    cov = {f"{lvl}_{int(L * 100)}": {"production": round(coverage(hp, lvl, L), 4), "candidate": round(coverage(hc, lvl, L), 4)}
           for lvl in ["county", "state"] for L in [0.8, 0.5]}
    bt_p, bt_c = bias_types(P), bias_types(C)
    key = lambda r: (r["o"], r["g"])
    pd_ = {key(r): r for r in P if r["o"] in bust}
    both = [r for r in C if r["o"] in bust and key(r) in pd_]
    dm, dse = clustered([abs(le(r["a"], r["m"])) - abs(le(pd_[key(r)]["a"], pd_[key(r)]["m"])) for r in both], [r["s"] for r in both])
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in CASES), st.mean(c1[k]["is_over_actual"] for k in CASES)
    left = [k for k in CASES if c0[k]["inside_80"] and not c1[k]["inside_80"]]
    cov_ok = lambda lvl: all(abs(cov[f"{lvl}_{L}"]["candidate"] - L / 100) <= abs(cov[f"{lvl}_{L}"]["production"] - L / 100) + 0.02 for L in (50, 80))
    gates = {
        "T1_pooled_bias_reduced_by_more_than_1se": pooled["reduction"] > pooled["bootstrap_se"],
        "T2a_bust_bias_reduced_by_more_than_1se": b_bust["reduction"] > b_bust["bootstrap_se"],
        "T2b_expansion_bias_reduced_by_more_than_1se": b_exp["reduction"] > b_exp["bootstrap_se"],
        "T3_county_mae_gain_more_than_1se": cp["gain"] > cp["se"],
        "T4_statewide_mae_gain_more_than_1se": sp["gain"] > sp["se"],
        "N1_county_coverage_50_80_within_0_02": cov_ok("county"),
        "N2_statewide_coverage_50_80_within_0_02": cov_ok("state"),
        "N3_bias_by_type_no_worse_than_0_02": all(abs(bt_c[t]) <= abs(bt_p[t]) + 0.02 for t in TYPES),
        "N4_retrocasts_1_05x_and_none_leaves_range": is1 <= 1.05 * is0 and not left,
        "N5_downturn_mae_not_worse_than_0_05": dm <= 0.05,
    }
    fits = json.loads((VAL / "fits.json").read_text())
    res = {"id": "E-139", "decision_record": "D-179", "scored_start_years": informed,
           "beta_all": fits["all_start_years_all_states"], "bias_pooled": pooled, "bias_bust": b_bust, "bias_expansion": b_exp,
           "county": cp, "state": sp, "coverage": cov, "bias_by_type": {"production": bt_p, "candidate": bt_c},
           "downturn_mae_change": {"mean": round(dm, 4), "se": round(dse, 4)},
           "retrocasts": {"C0": list(c0.values()), NAME: list(c1.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    res["inputs"] = {"commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
                     **{f: sha256_of(OUT / f) for f in ["bt_prod.json", f"bt_{NAME}.json", "hr_prod.json", f"hr_{NAME}.json", "retro.json", f"drift_{NAME}.json", "signal.json"]}}
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ["gates", "bias_pooled", "bias_bust", "bias_expansion", "county", "state", "coverage", "bias_by_type", "downturn_mae_change"]}, indent=1))
    print(json.dumps(res["retrocasts"]["mean_is_over_actual"]))
    print(res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"fetch": cmd_fetch, "signal": cmd_signal, "feasibility": cmd_feasibility, "rows": cmd_rows, "fit": cmd_fit,
            "score": cmd_score, "retro": cmd_retro, "humming": cmd_humming, "gates": cmd_gates}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
