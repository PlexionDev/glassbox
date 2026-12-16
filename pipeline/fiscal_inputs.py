"""Fiscal inputs (W8a, D-354): builds validation/fiscal/inputs_<fips>.json, the committed inputs of pipeline/fiscal.py.

What:   Reads the files pipeline/fiscal_fetch.py downloaded through the source guard (data/raw/<source id>/) and the
        published full model run of the state (outputs/briefs/runs/pa/run_42.json for Pennsylvania,
        outputs/hero_baselines/run_<fips>.json for other states; checked byte for byte against
        the SHA-256 its committed extract records), and writes one small JSON of aggregates with every value's source:
          per county: new-home value and effective property tax rate (the run's own fields) with ACS margins; the
            run's fee per new home; current-law homes (the run's baseline county ranges); construction value per home
            by building size, per year (BPS); the mix of new homes by building size (BPS); spending per resident and
            property tax by level of government (2022 Census of Governments); school spending per pupil and the state
            and local revenue shares (FY 2023 school finance survey); the local sales tax rate;
          statewide: persons and public-school pupils per home by building type and owner turnover (ACS PUMS, replicate
            weights); materials and construction-wage shares of construction value (2022 Economic Census); state
            spending per resident; published tax rates (pipeline/fiscal_rates.yaml, each checked against its page);
            ADU cost parameters read from assumptions/scenarios.yaml (never changed here);
          a cross-check: school property tax rate from school district mills and common level ratios (Pennsylvania).
Why:    pipeline/fiscal.py must run offline and reproduce the committed outputs from committed inputs. Only aggregates
        are written; no microdata record and no individual government's figures are stored.
State:  nothing here is specific to Pennsylvania except the files a state supplies (pipeline/fiscal_fetch.py STATE_FILES,
        pipeline/fiscal_rates.yaml). A missing file or rate is written as null with the reason, never filled in.
Run:    uv run --frozen python -m pipeline.fiscal_inputs --state 42 [--outputs DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import yaml

from pipeline.fiscal_states import NAMES, SEALED, check_not_sealed
from pipeline.fiscal_states import USPS as USPS_ALL

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT_DIR = ROOT / "validation" / "fiscal"
EXTRACTS = ROOT / "docs" / "generated" / "runs"
Z90 = 1.645  # ACS margins of error are 90 percent intervals
# D-460 (fiscal states lane): every covered state (pipeline/fiscal_states.py; Montana sealed and left out)
STATE_NAMES = dict(NAMES)
USPS = dict(USPS_ALL)

# Census of Governments item-code groups (first character) and the codes read on their own (see cog()).
REVENUE_PREFIXES = ("T", "A", "U", "B", "C", "D")
INTERGOVERNMENTAL_PREFIXES = ("B", "C", "D")
SPENDING_PREFIXES = ("E", "F", "G", "I", "J", "L", "M", "S")
DEBT_ISSUED, DEBT_RETIRED = "2", "3"  # long-term debt issued and retired (item codes 2xx and 3xx)
TRANSFER_TAX_CODE = "T51"
# The marginal-cost sensitivity (D-356): current spending on functions that vary with residents: corrections (04, 05),
# fire (24), judicial and legal (25), health (32), regular highways (44), parks (61), police (62) and public welfare
# (74 vendor payments, 77 institutions, 79 other: county human services).
VARIABLE_FUNCTIONS = ("04", "05", "24", "25", "32", "44", "61", "62", "74", "77", "79")

# Building types the calculation uses and the PUMS codes behind them (BLD: 02 one-family detached, 03 attached, 04
# two homes, 05 three or four, 06 to 09 five or more).
PUMS_TYPES = {"sf": ("02", "03"), "mm": ("04", "05"), "mf": ("06", "07", "08", "09")}


class InputError(RuntimeError):
    pass


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def file_record(sid: str, name: str) -> dict:
    p = RAW / sid / name
    return {"source": sid, "file": name, "sha256": sha256(p), "bytes": p.stat().st_size}


# ------------------------------------------------------------------------------------------------- full model runs
RUN_FILES = {"42": ("pa", "briefs/runs/pa/run_42.json"), "33": ("nh", "briefs/runs/nh/run_33.json")}  # extract key and full-run path under outputs/ (others: hero_baselines)


def run_paths(fips: str, outputs: Path) -> tuple[str, Path]:
    key, rel = RUN_FILES.get(fips, (USPS.get(fips, fips), f"hero_baselines/run_{fips}.json"))
    return key, outputs / rel


def full_run(key: str, p: Path) -> tuple[dict, dict]:
    ext = json.loads((EXTRACTS / f"{key}.json").read_text())
    if not p.is_file():
        raise InputError(f"{p}: the published full run is needed ({ext['_extract'].get('remake', 'make briefs-runs')}), and is not here")
    got = sha256(p)
    want = ext["_extract"]["full_run_sha256"]
    if got != want:
        raise InputError(f"{p}: SHA-256 {got} is not the published full run's {want} (docs/generated/runs/{key}.json)")
    return json.loads(p.read_text()), {"run_id": ext["run_id"], "full_run_sha256": want, "extract": f"docs/generated/runs/{key}.json"}


def run_county_fields(run: dict) -> dict:
    """Per county: the run's new-home value, effective property tax rate, fee per home (where the run has the fee
    companion) and current-law homes."""
    out = {}
    vgl = run["value_gap"]["counties"]
    fee_block = next((s for s in run["scenarios"] if s["scenario"] == "fee_companion_documented_fees"), None)
    fees = {c["geoid"]: c for c in fee_block["fee_level_by_county"]} if fee_block else {}
    base = {c["geoid"]: c for c in run["baseline"].get("counties", [])}
    for i, c in sorted(enumerate(vgl), key=lambda x: x[1]["geoid"]):
        g = c["geoid"]
        f, b = fees.get(g), base.get(g)
        out[g] = {
            "name": c["name"],
            "market_value_new_home": c["market_value_new_home"]["p50"],
            "market_value_new_home_ptr": f"/value_gap/counties/{i}/market_value_new_home/p50",
            "property_tax_rate": c["property_tax_rate"]["pooled"],
            "property_tax_rate_ptr": f"/value_gap/counties/{i}/property_tax_rate/pooled",
            "density_class": f["density_class"] if f else None,
            "fee_per_home": {q: f["fee_per_home"][q] for q in ("p10", "p50", "p90")} if f else None,
            "current_law_homes_five_year": {q: b["five_year_total"][q] for q in ("p10", "p50", "p90")} if b else None,
        }
    return out


def run_scenarios(run: dict) -> dict:
    """The benchmark scenarios' homes added (state quantiles and county ranges), copied with their full-run pointers,
    for states whose committed extract keeps only the baseline."""
    out = {}
    for i, s in enumerate(run["scenarios"]):
        if "counties" not in s or "increment_vs_baseline" not in s:
            continue
        if isinstance(s.get("not_available"), str):  # D-545: published with no figure (Colorado's rail stops); the reason is kept
            out[s["scenario"]] = {"pointer": f"/scenarios/{i}/not_available", "not_available": s["not_available"]}
            continue
        t = s["increment_vs_baseline"]["five_year_total"]
        out[s["scenario"]] = {"pointer": f"/scenarios/{i}/increment_vs_baseline/five_year_total", "county_pointer": f"/scenarios/{i}/counties",
                              "five_year_total": {k: t[k] for k in ("p10", "p50", "p90")} | dict(t.get("quantiles", {})),
                              "counties": [{"geoid": c["geoid"], "five_year_total": {k: c["five_year_total"][k] for k in ("p10", "p50", "p90")}} for c in s["counties"]],
                              **({"saving_per_home": s["saving_per_home"]} if "saving_per_home" in s else {})}
    return out


# ------------------------------------------------------------------------------------------------------------ ACS
def acs_county(fips: str) -> tuple[dict, list[dict]]:
    """County estimate and standard error of median value (B25077), median taxes (B25103), median value of homes built
    2020 or later (B25107_002)."""
    cells = {"b25077": "B25077_E001", "b25103": "B25103_E001", "b25107": "B25107_E002"}
    out: dict[str, dict] = defaultdict(dict)
    recs = []
    for t, col in cells.items():
        name = f"acsdt5y2024-{t}.dat"
        recs.append(file_record("fiscal_acs5_values", name))
        with (RAW / "fiscal_acs5_values" / name).open() as f:
            r = csv.reader(f, delimiter="|")
            head = next(r)
            ie, im = head.index(col), head.index(col.replace("_E", "_M"))
            for row in r:
                if row[0].startswith(f"0500000US{fips}"):
                    g = row[0][-5:]
                    e, m = row[ie], row[im]
                    ok = e not in ("", "null") and not e.startswith("-") and m not in ("", "null") and not m.startswith("-")
                    out[g][t] = {"est": float(e), "se": float(m) / Z90} if ok else None
    return dict(out), recs


def income_basis(fips: str) -> tuple[dict, list[dict]]:
    """After D-402: each county's median household income (B19013) and married-couple share of households (B11001), the
    household an income tax with brackets is worked out for (pipeline/fiscal.py)."""
    out: dict[str, dict] = defaultdict(dict)
    recs = []
    for t, cols in (("b19013", ("B19013_E001",)), ("b11001", ("B11001_E001", "B11001_E003"))):
        name = f"acsdt5y2024-{t}.dat"
        recs.append(file_record("fiscal_acs5_values", name))
        with (RAW / "fiscal_acs5_values" / name).open() as f:
            r = csv.reader(f, delimiter="|")
            head = next(r)
            idx = [head.index(c) for c in cols]
            for row in r:
                if row[0].startswith(f"0500000US{fips}"):
                    v = [row[i] for i in idx]
                    if any(x in ("", "null") or x.startswith("-") for x in v):
                        continue
                    if t == "b19013":
                        out[row[0][-5:]]["median_household_income"] = float(v[0])
                    elif float(v[0]) > 0:
                        out[row[0][-5:]]["married_couple_share"] = round(float(v[1]) / float(v[0]), 4)
    return {"source": "ACS 2020-2024 5-year, tables B19013 and B11001 (fiscal_acs5_values)", "counties": dict(out)}, recs


# ------------------------------------------------------------------------------------------------------------ BPS
BPS_GROUPS = {"sf": (6, 7, 8), "u2": (9, 10, 11), "u34": (12, 13, 14), "u5": (15, 16, 17)}  # (bldgs, units, value) columns


def _bps_rows(name: str):
    with (RAW / "fiscal_bps_valuation" / name).open(encoding="latin-1") as f:
        for line in f:
            row = line.rstrip("\n").split(",")
            if row and row[0].strip().isdigit() and len(row) > 17:
                yield row


def bps(fips: str, years) -> tuple[dict, dict, list[dict]]:
    """Units and valuation by county, year and building size (imputed totals); the same for every state (rows by state
    FIPS) so a cross-state scale can be formed."""
    county: dict = defaultdict(lambda: defaultdict(dict))
    state: dict = defaultdict(lambda: defaultdict(dict))
    recs = []
    for y in years:
        recs.append(file_record("fiscal_bps_valuation", f"co{y}a.txt"))
        for row in _bps_rows(f"co{y}a.txt"):
            if row[1] == fips:
                g = row[1] + row[2]
                for k, (_, u, v) in BPS_GROUPS.items():
                    county[g][str(y)][k] = [int(row[u]), int(row[v])]  # county files: dollars
        recs.append(file_record("fiscal_bps_valuation", f"st{y}a.txt"))
        for row in _bps_rows(f"st{y}a.txt"):
            st = row[1]
            if st in SEALED:  # D-460: no sealed state's permits are kept, even in memory
                continue
            # state file: date, fips, region, division, name, then the groups start one column earlier
            for k, (_, u, v) in BPS_GROUPS.items():
                state[st][str(y)][k] = [int(row[u - 1]), int(row[v - 1]) * 1000]  # state files: thousands of dollars
    return {g: dict(v) for g, v in county.items()}, {s: dict(v) for s, v in state.items()}, recs


# --------------------------------------------------------------------------------------------- Census of Governments
def cog(fips: str, run_population: dict | None = None) -> tuple[dict, dict, list[dict]]:
    """By county and level (county, type 1; municipality, types 2 and 3; school district, type 5) and for the state
    government: population and, from the item codes (2006 classification manual),
      general revenue = taxes (T), charges and utility revenue (A), miscellaneous (U) and intergovernmental revenue from
        the federal (B), state (C) and local (D) governments; insurance trust items and borrowing are not revenue here;
      property tax = T01; transfer tax = T51 (documentary and stock transfer taxes);
      non-property revenue = general revenue minus property tax minus transfer tax;
      general spending = current operations (E), construction (F), other capital outlay (G), interest (I), assistance and
        subsidies (J) and payments to other governments (L, M, S), every function, utilities included on both sides;
      long-term debt issued (2xx) and retired (3xx), so spending paid by net new borrowing can be set apart;
      variable spending = current operations only on VARIABLE_FUNCTIONS (corrections, fire, courts, health, highways,
        parks, police and public welfare).
    Summed over the governments the Bureau codes to each county."""
    rec = file_record("fiscal_cog_finance_2022", "2022_Individual_Unit_File.zip")
    z = zipfile.ZipFile(RAW / "fiscal_cog_finance_2022" / "2022_Individual_Unit_File.zip")
    names = {Path(n).name: n for n in z.namelist()}
    pid = {}
    for line in io.TextIOWrapper(z.open(names["Fin_PID_2022.txt"]), encoding="latin-1"):
        if line[:2] == fips:
            pid[line[:12]] = int(line[116:125].strip() or 0)
    level = {"0": "state", "1": "county", "2": "municipality", "3": "municipality", "5": "school_district"}
    agg: dict = defaultdict(lambda: defaultdict(float))
    data_name = next(n for n in names if n.startswith("2022FinEstDAT"))
    for line in io.TextIOWrapper(z.open(names[data_name]), encoding="latin-1"):
        if line[:2] != fips:
            continue
        t, code = line[2], line[12:15]
        if t not in level:
            continue
        amount = float(line[15:27]) * 1000
        key = "state" if t == "0" else fips + line[3:6]
        lv = level[t]
        if code[0] in REVENUE_PREFIXES:
            agg[key][f"{lv}_general_revenue"] += amount
            if code == "T01":
                agg[key][f"{lv}_property_tax"] += amount
            elif code == TRANSFER_TAX_CODE:
                agg[key][f"{lv}_transfer_tax"] += amount
            if code[0] in INTERGOVERNMENTAL_PREFIXES:
                agg[key][f"{lv}_intergovernmental_revenue"] += amount
        elif code[0] == DEBT_ISSUED:
            agg[key][f"{lv}_debt_issued"] += amount
        elif code[0] == DEBT_RETIRED:
            agg[key][f"{lv}_debt_retired"] += amount
        elif code[0] in SPENDING_PREFIXES:
            agg[key][f"{lv}_general_spending"] += amount
            if code[0] == "E" and code[1:] in VARIABLE_FUNCTIONS:
                agg[key][f"{lv}_variable_spending"] += amount
    pop_county = {}
    for k, p in pid.items():
        if k[2] == "1":
            pop_county[fips + k[3:6]] = p
    pop_basis = {g: "Census of Governments directory, county government" for g in pop_county}
    for g, p in (run_population or {}).items():  # no county government (Philadelphia, Marion): the run's county population
        if g not in pop_county and p:
            pop_county[g], pop_basis[g] = p, "the run's demographics/counties/*/population/2025 (no county government in the Census of Governments)"
    state_pop = next((p for k, p in pid.items() if k[2] == "0"), None)
    state = {"population": state_pop}
    if state_pop is None:  # D-460: the District of Columbia has no state government row; its own government serves everyone
        state = {"population": max(pid.values(), default=None), "population_basis": "no state government in the Census of Governments: the largest government's population (the District's own)"}
    counties = {g: {**{k: round(v) for k, v in agg[g].items()}, "population": pop_county.get(g), "population_basis": pop_basis.get(g)}
                for g in sorted(k for k in agg if k != "state")}
    return counties, state, [rec]


def jobs(fips: str) -> tuple[dict, list[dict]]:
    """Mid-March employment by county, all industries (County Business Patterns 2023)."""
    rec = file_record("fiscal_cbp_jobs", "cbp23co.zip")
    out = {}
    with zipfile.ZipFile(RAW / "fiscal_cbp_jobs" / "cbp23co.zip") as z:
        with z.open(z.namelist()[0]) as f:
            for row in csv.DictReader(io.TextIOWrapper(f, encoding="latin-1")):
                if row["fipstate"] == fips and row["naics"].strip() == "------":
                    out[fips + row["fipscty"]] = int(row["emp"] or 0)
    return out, [rec]


def school_finance(fips: str) -> tuple[dict, list[dict]]:
    rec = file_record("fiscal_school_finance_2023", "elsec23.txt")
    agg: dict = defaultdict(lambda: defaultdict(float))
    with (RAW / "fiscal_school_finance_2023" / "elsec23.txt").open(encoding="latin-1") as f:
        for row in csv.DictReader(f):
            if row["FIPST"] != fips:
                continue
            g = row["CONUM"]
            for k in ("V33", "TCURELSC", "TOTALREV", "TFEDREV", "TSTREV", "TLOCREV", "T06"):
                v = float(row[k] or 0)
                agg[g][k] += max(v, 0)
    out = {}
    for g, a in sorted(agg.items()):
        if a["V33"] <= 0 or a["TOTALREV"] <= 0:
            continue
        out[g] = {"pupils": round(a["V33"]), "current_spending": round(a["TCURELSC"] * 1000), "revenue": round(a["TOTALREV"] * 1000),
                  "state_revenue": round(a["TSTREV"] * 1000), "local_revenue": round(a["TLOCREV"] * 1000), "federal_revenue": round(a["TFEDREV"] * 1000)}
    return out, [rec]


# ----------------------------------------------------------------------------------------------------------- PUMS
def pums(fips: str) -> tuple[dict | None, list[dict], str | None]:
    import polars as pl
    st = USPS.get(fips)
    hz, pz = RAW / "fiscal_acs_pums" / f"csv_h{st}.zip", RAW / "fiscal_acs_pums" / f"csv_p{st}.zip"
    if not st or not hz.is_file() or not pz.is_file():
        return None, [], "no ACS PUMS files are fetched for this state"
    reps = [f"WGTP{i}" for i in range(1, 81)]
    preps = [f"PWGTP{i}" for i in range(1, 81)]
    with zipfile.ZipFile(hz) as z:
        n = next(x for x in z.namelist() if x.endswith(".csv"))
        h = pl.read_csv(z.read(n), columns=["SERIALNO", "TYPEHUGQ", "NP", "BLD", "YRBLT", "TEN", "MV", "BDSP", "WGTP", *reps],
                        schema_overrides={"SERIALNO": pl.Utf8, "BLD": pl.Utf8, "TEN": pl.Utf8, "MV": pl.Utf8})
    allh = h.filter((pl.col("TYPEHUGQ") == 1) & (pl.col("WGTP") > 0))
    h = allh.filter(pl.col("NP") > 0)
    with zipfile.ZipFile(pz) as z:
        n = next(x for x in z.namelist() if x.endswith(".csv"))
        p = pl.read_csv(z.read(n), columns=["SERIALNO", "SCH", "SCHG", "MIG", "MIGSP", "PWGTP", *preps], schema_overrides={"SERIALNO": pl.Utf8})
    pupil = p.filter((pl.col("SCH") == 2) & (pl.col("SCHG") >= 2) & (pl.col("SCHG") <= 14))
    pw = pupil.group_by("SERIALNO").agg([pl.col(c).sum() for c in ["PWGTP", *preps]])
    pw = pw.rename({c: f"K_{c}" for c in ["PWGTP", *preps]})
    hh = h.join(pw, on="SERIALNO", how="left").fill_null(0)
    bld = pl.col("BLD").cast(pl.Utf8).str.zfill(2)
    yr = pl.col("YRBLT").cast(pl.Int64)
    groups = {k: (bld.is_in(list(v))) & (yr >= 2010) for k, v in PUMS_TYPES.items()}
    groups["adu_proxy"] = bld.is_in(["02", "03", "04", "05"]) & (pl.col("BDSP").cast(pl.Int64) <= 1)

    def ratio(df, num, den):
        est = df[num[0]].sum() / df[den[0]].sum()
        r = [df[a].sum() / df[b].sum() for a, b in zip(num[1:], den[1:])]
        se = math.sqrt(4 / 80 * sum((x - est) ** 2 for x in r))
        return {"est": round(est, 5), "se": round(se, 5)}

    out = {}
    for k, cond in groups.items():
        d = hh.filter(cond)
        d = d.with_columns([(pl.col(w) * pl.col("NP")).alias(f"N_{w}") for w in ["WGTP", *reps]])
        out[k] = {"homes_weighted": round(d["WGTP"].sum()), "sample_homes": d.height,
                  "persons_per_home": ratio(d, [f"N_{w}" for w in ["WGTP", *reps]], ["WGTP", *reps]),
                  "pupils_per_home": ratio(d, [f"K_{w}" for w in ["PWGTP", *preps]], ["WGTP", *reps])}
    groups["all_homes"] = pl.lit(True)
    d = hh.with_columns([(pl.col(w) * pl.col("NP")).alias(f"N_{w}") for w in ["WGTP", *reps]])
    out["all_homes"] = {"homes_weighted": round(d["WGTP"].sum()), "sample_homes": d.height,
                        "persons_per_home": ratio(d, [f"N_{w}" for w in ["WGTP", *reps]], ["WGTP", *reps]),
                        "pupils_per_home": ratio(d, [f"K_{w}" for w in ["PWGTP", *preps]], ["WGTP", *reps])}
    # vacancy (the occupancy sensitivity): weighted share of homes of the type with no one living there, every vacancy status
    for k, cond in groups.items():
        if k == "all_homes":
            continue
        d = allh.filter(cond).with_columns([(pl.col(w) * (pl.col("NP") == 0).cast(pl.Int64)).alias(f"V_{w}") for w in ["WGTP", *reps]])
        out[k]["vacant_share"] = ratio(d, [f"V_{w}" for w in ["WGTP", *reps]], ["WGTP", *reps])
    for name, ten in (("owner_turnover_per_year", ["1", "2"]), ("renter_turnover_per_year", ["3"])):
        d = hh.filter(pl.col("TEN").is_in(ten)).with_columns([(pl.col(w) * (pl.col("MV") == "1").cast(pl.Int64)).alias(f"M_{w}") for w in ["WGTP", *reps]])
        out[name] = ratio(d, [f"M_{w}" for w in ["WGTP", *reps]], ["WGTP", *reps])
    # reference for the new-resident share: residents of homes built 2020 or later who moved in the last year, share whose
    # home a year earlier was in another state or abroad (the first link of a moving chain only)
    newp = p.join(hh.filter(yr >= 2020).select("SERIALNO"), on="SERIALNO", how="inner").filter(pl.col("MIG").is_in([2, 3]))
    newp = newp.with_columns([(pl.col(w) * ((pl.col("MIG") == 2) | (pl.col("MIGSP").fill_null(int(fips)) != int(fips))).cast(pl.Int64)).alias(f"O_{w}")
                              for w in ["PWGTP", *preps]])
    out["movers_into_homes_built_2020_on_from_another_state"] = ratio(newp, [f"O_{w}" for w in ["PWGTP", *preps]], ["PWGTP", *preps])
    return out, [file_record("fiscal_acs_pums", hz.name), file_record("fiscal_acs_pums", pz.name)], None


# -------------------------------------------------------------------------------------------------- Economic Census
EC_NAICS = {"sf": "236115", "mf": "236116", "remodel": "236118", "trades": "238"}


def econ_census(fips: str) -> tuple[dict | None, list[dict]]:
    rec = file_record("census_econ_census_construction", "EC2223BASIC.zip")
    with zipfile.ZipFile(RAW / "census_econ_census_construction" / "EC2223BASIC.zip") as z:
        text = z.read("EC2223BASIC.dat").decode("latin-1").splitlines()
    head = [c.lstrip("#") for c in text[0].split("|")]
    ix = {k: i for i, k in enumerate(head)}
    rows = {}
    for line in text[1:]:
        r = line.split("|")
        if r[ix["ST"]] == fips and r[ix["GEOTYPE"]] == "02" and r[ix["NAICS2022"]] in EC_NAICS.values():
            rows[r[ix["NAICS2022"]]] = {k: float(r[ix[k]] or 0) for k in ("RCPCWRK", "PAYANCW", "CSTMPRT", "CSTSCNT")}
    if EC_NAICS["trades"] not in rows or rows[EC_NAICS["trades"]]["RCPCWRK"] <= 0:  # D-460: withheld for the state (Rhode Island, Vermont)
        return None, [rec]
    t = rows[EC_NAICS["trades"]]
    t_mat, t_wage = t["CSTMPRT"] / t["RCPCWRK"], t["PAYANCW"] / t["RCPCWRK"]
    out = {"trades_materials_share": round(t_mat, 5), "trades_wage_share": round(t_wage, 5)}
    for k in ("sf", "mf", "remodel"):
        r = rows.get(EC_NAICS[k])
        if not r or r["RCPCWRK"] <= 0:
            out[k] = None
            continue
        sub = r["CSTSCNT"] / r["RCPCWRK"]
        mat, wage = r["CSTMPRT"] / r["RCPCWRK"], r["PAYANCW"] / r["RCPCWRK"]
        out[k] = {"naics": EC_NAICS[k], "materials_share": {"low": round(mat, 5), "high": round(mat + sub * t_mat, 5)},
                  "wage_share": {"low": round(wage, 5), "high": round(wage + sub * t_wage, 5)}, "subcontracted_share": round(sub, 5)}
    return out, [rec]


# -------------------------------------------------------------------------------------------------- published rates
def page_text(p: Path) -> str:
    if p.suffix == ".pdf":  # item 15: a published booklet (the Kansas rate schedule), its text extracted page by page
        import pypdf
        return re.sub(r"\s+", " ", " ".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(p)).pages))
    s = p.read_text(encoding="utf-8", errors="replace").replace('\\"', '"').replace("\\r\\n", " ").replace("\\n", " ")
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))


def county_sales_table(fips: str, t: dict, sid: str, names: dict[str, str]) -> tuple[dict, list[str]]:
    """D-417: each county's own sales tax rate from the state revenue department's published rate table,
    matched to the run's counties by name. Oklahoma (format ok_copo): the Tax Commission's current rate table, sales
    rows (STS) whose code ends in 88 (a county), the latest rate listed (one scheduled from 2027 is the one for the
    model's years). Kansas (format ks_pub1700): Publication KS-1700, its county rows (code ending CO), the County column.
    A county at zero is kept at zero (the table's own figure); a table county not in the run is listed, never matched
    by guess."""
    path = RAW / sid / t["page"]
    key = lambda x: re.sub(r"[^a-z]", "", x.lower())  # noqa: E731  ("LEFLORE" is "Le Flore County")
    by_name = {key(v.replace(" County", "")): g for g, v in names.items()}
    found: dict[str, float] = {}
    if t["format"] == "ok_copo":
        with path.open(encoding="latin-1") as f:
            for r in csv.reader(f):
                if len(r) >= 4 and r[0] == "STS" and r[1].endswith("88") and len(r[1]) >= 3 and r[2].upper().endswith(" COUNTY"):
                    found[r[2][: -len(" COUNTY")].lower().strip()] = round(float(r[3].rstrip("%")) / 100, 6)
    elif t["format"] == "ks_pub1700":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
        cover = " ".join(str(c) for row in wb.worksheets[0].iter_rows(values_only=True) for c in row if c)
        if t["must_contain"] not in cover:
            raise InputError(f"local sales tax table {t['page']}: cover no longer says {t['must_contain']!r}")
        ws = wb["Sales Tax Rates"]
        head = None
        for row in ws.iter_rows(values_only=True):
            if head is None:
                if row and row[0] == "Special Jurisdiction and Address Range(s)":
                    head = list(row)
                continue
            name, code = row[0], row[2]
            if name and isinstance(code, str) and code.endswith("CO") and str(name).strip().endswith(" County"):
                found[str(name).strip()[: -len(" County")].lower()] = round(float(row[head.index("County")] or 0), 6)
        if head is None:
            raise InputError(f"local sales tax table {t['page']}: no header row")
    else:
        raise InputError(f"unknown local sales tax table format {t['format']!r}")
    out, unmatched = {}, []
    for nm, v in sorted(found.items()):
        g = by_name.get(key(nm))
        if g is None:
            unmatched.append(nm)
        else:  # a county at zero is kept: the table says it levies none, so its line reads zero from the table
            out[g] = v
    if len(found) < t["min_counties"]:
        raise InputError(f"local sales tax table {t['page']}: {len(found)} counties read, fewer than {t['min_counties']}")
    return out, unmatched


RATES_DIR = ROOT / "pipeline/fiscal_rates.d"


def rate_spec(fips: str) -> dict | None:
    """The state's published-rate entry: pipeline/fiscal_rates.d/<fips>.yaml where a state's rates have been read
    (D-460 follow-up: one file per state, with its pages and registry entries), else pipeline/fiscal_rates.yaml."""
    frag = RATES_DIR / f"{fips}.yaml"
    if frag.is_file():
        return yaml.safe_load(frag.read_text())["rates_entry"]
    return (yaml.safe_load((ROOT / "pipeline/fiscal_rates.yaml").read_text())["states"] or {}).get(fips)


def rates(fips: str, county_names: dict[str, str] | None = None) -> tuple[dict | None, list[dict]]:
    spec = rate_spec(fips)
    if not spec:
        return None, []
    sid = "fiscal_pa_tax_rates" if fips == "42" else f"fiscal_{USPS.get(fips, fips)}_tax_rates"
    texts, recs = {}, []

    def text(page):
        if page not in texts:
            p = RAW / sid / page
            if not p.is_file():
                raise InputError(f"{p}: rate page not fetched")
            texts[page] = page_text(p)
            recs.append(file_record(sid, page))
        return texts[page]
    out = {"rates": {}, "local_sales_tax": {}, "local_transfer_tax_split": spec.get("local_transfer_tax_split")}

    def checked(k: str, r: dict) -> None:
        """Every must_contain string on its page (and on each `also` page); no must_not_match on the page."""
        pages = [(r["page"], r["must_contain"] if isinstance(r["must_contain"], list) else [r["must_contain"]])]
        pages += [(pg, v if isinstance(v, list) else [v]) for pg, v in (r.get("also") or {}).items()]
        for pg, mcs in pages:
            for mc in mcs:
                if mc not in text(pg):
                    raise InputError(f"{k}: page {pg} no longer says {mc!r}")
        if r.get("must_not_match") and (m := re.search(r["must_not_match"], text(r["page"]))):
            raise InputError(f"{k}: page {r['page']} now says {m.group(0)!r}")
    for k, r in (spec.get("rates") or {}).items():
        checked(k, r)
        out["rates"][k] = {x: r[x] for x in ("value", "label", "source", "citation", "brackets", "standard_deduction", "exemption", "income_basis", "why_estimated", "screen_note") if x in r} | ({"note": r["note"]} if r.get("note") else {})
    # D-416: taxes the state levies none of, each said so from a checked page; and taxes whose rate is
    # not read, each with its one-line reason (shown on screen in place of a figure)
    for k, r in (spec.get("levies_none") or {}).items():
        checked(k, r)
        out.setdefault("levies_none", {})[k] = {x: r[x] for x in ("why", "source", "citation")}
    if spec.get("not_read"):
        out["not_read"] = dict(spec["not_read"])
    if (t := spec.get("local_sales_tax_table")) and county_names:
        tab, unmatched = county_sales_table(fips, t, sid, county_names)
        recs.append(file_record(sid, t["page"]))
        for g, v in tab.items():
            out["local_sales_tax"][g] = {"value": v, "level": t["level"], "label": t["label"], "source": t["source"]}
        out["local_sales_tax_table"] = {"source": t["source"], "page": t["page"], "note": t["note"], "counties_with_a_rate": len(tab),
                                        "table_counties_not_in_the_run": unmatched}
    for g, r in (spec.get("local_sales_tax") or {}).items():
        if r["must_contain"] not in text(spec["local_sales_tax_page"]):
            raise InputError(f"local sales tax {g}: page no longer says {r['must_contain']!r}")
        out["local_sales_tax"][g] = {"value": r["value"], "level": r["level"], "label": r["label"], "source": spec["local_sales_tax_source"]}
    return out, recs


# ------------------------------------------------------------------------------------- ADU cost (model assumptions)
ADU_IDS = ("adu_all_in_cost_per_sqft_ca", "adu_types_cost_ratio_garage", "adu_types_cost_ratio_interior", "adu_types_cost_ratio_attached")


def adu_params() -> dict:
    out = {}
    for f in ("assumptions/scenarios.yaml", "assumptions/benchmarks.yaml"):
        for p in yaml.safe_load((ROOT / f).read_text())["parameters"]:
            if p["id"] in ADU_IDS or p["id"] == "adu_min_size_sqft":
                out[p["id"]] = {"value": p["value"], "distribution": p.get("distribution"), "source": f, "evidence": p.get("evidence", "rule")}
    return out


# ------------------------------------------------------------------------------- cross-check (Pennsylvania only)
def school_millage_check(fips: str, county_names: dict) -> dict | None:
    """Median across a county's school districts of mills / 1000 / CLR factor (a rate on market value)."""
    mp, cp = RAW / "fiscal_pa_school_millage" / "retaxrates_2025_2026.xlsx", RAW / "fiscal_pa_clr" / "clr_factor_current.pdf"
    if fips != "42" or not mp.is_file() or not cp.is_file():
        return None
    import openpyxl
    import pypdf
    text = " ".join(pg.extract_text() for pg in pypdf.PdfReader(str(cp)).pages)
    body = text.split("FACTOR", 3)[-1].split("(1)")[0]
    factors = {}
    for name, val, flag in re.findall(r"([A-Z][a-z]+)1?\s+(\d+\.\d\d)([ab]?)", body):
        if flag == "a":
            continue  # Philadelphia: the factor for documents after December 31, 2026 is the one marked (b)
        factors[name] = float(val)
    by_name = {v.replace(" County", ""): g for g, v in county_names.items()}
    wb = openpyxl.load_workbook(mp, read_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))[1:]
    per: dict = defaultdict(dict)
    for aun, _sd, county, other, mills, _cc in rows:
        if not aun or mills is None or county not in by_name or county not in factors:
            continue
        if other and str(other).strip().lower() == "land":
            continue
        per[by_name[county]][aun] = float(mills) / 1000 / factors[county]
    out = {}
    for g, d in sorted(per.items()):
        v = sorted(d.values())
        out[g] = {"districts": len(v), "median_school_rate_on_market_value": round(v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2, 6)}
    return {"what": "School district real estate mills (FY 2025-26) / 1000 / the county's 2025 common level ratio factor, median across the county's districts (building rate where land and buildings differ): a school property tax rate on market value, for comparison with the effective school rate the calculation uses (the run's effective rate x the school districts' share of property tax). Not an input to any amount.",
            "files": [file_record("fiscal_pa_school_millage", mp.name), file_record("fiscal_pa_clr", cp.name)], "counties": out, "clr_factors_read": len(factors)}


# ------------------------------------------------------------------------------------------------ public inputs
def source_dates(files: list[dict]) -> dict:
    """D-460: for each source the files come from, its registry entry (pipeline/sources.yaml: name, publisher, version,
    access date, url, terms) and each file's local copy date (UTC, from the file), so every number traces to a dated
    public source."""
    import datetime as dt
    reg = {s["id"]: s for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"]}
    out: dict = {}
    for f in files:
        sid = f["source"]
        r = reg.get(sid, {})
        e = out.setdefault(sid, {k: str(r[k]) for k in ("name", "publisher", "version", "access_date", "url", "terms_url", "license") if k in r})
        p = RAW / sid / f["file"]
        e.setdefault("files", {})[f["file"]] = dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc).strftime("%Y-%m-%d")
    return out


def reproduce_block(fips: str) -> dict:
    return {"fetch": f"uv run --frozen python -m pipeline.fiscal_fetch --state {fips}",
            "build": f"uv run --frozen python -m pipeline.fiscal_inputs --state {fips} --public-only",
            "check": "each file's SHA-256 under files; pipeline/fiscal_fetch.py re-downloads through the source guard (pipeline/source_access.py, pipeline/http.py)"}


def public_inputs(fips: str) -> dict:
    """D-460 (fiscal states lane): every input that does not come from the model run, for one state, from the public
    files alone: ACS county values and margins, building permits by county and year, Census of Governments by county
    and level, school finance, County Business Patterns jobs, ACS PUMS persons and pupils per home, Economic Census
    shares, the published tax rates (where a state's rates are recorded) and the ADU cost parameters. Written to
    validation/fiscal/public_inputs_<fips>.json so the whole build can finish as soon as the state's run exists
    (build() reads it and adds the run's fields; the run's county names are matched there)."""
    check_not_sealed(fips)
    years = (2020, 2021, 2022, 2023, 2024)
    acs, acs_recs = acs_county(fips)
    bps_c, bps_s, bps_recs = bps(fips, years)
    cog_c, cog_s, cog_recs = cog(fips)
    sch, sch_recs = school_finance(fips)
    jb, jb_recs = jobs(fips)
    pm, pm_recs, pm_why = pums(fips)
    ec, ec_recs = econ_census(fips)
    # a school district that crosses a state line can carry the other state's county code: kept to the state's own
    counties = sorted(g for g in set(acs) | set(bps_c) | set(cog_c) | set(sch) | set(jb) if g.startswith(fips))
    rt, rt_recs = rates(fips)  # a county rate table is matched to the run's county names in build(), not here
    ib, ib_recs = income_basis(fips) if rt and any("brackets" in r for r in rt["rates"].values()) else (None, [])
    return {
        "what": "Inputs of the fiscal calculation that do not depend on the model run (D-460): aggregates only, every block names its source files with SHA-256. The run's fields (new-home value, effective tax rate, fees, current-law and scenario homes) are added by pipeline/fiscal_inputs.py when the state's published run exists.",
        "decision": "D-460 (fiscal states lane)", "state_fips": fips, "state_name": STATE_NAMES.get(fips, fips),
        "built_by": f"uv run --frozen python -m pipeline.fiscal_inputs --state {fips} --public-only",
        "bps_years": list(years),
        "counties": {g: {"acs": acs.get(g, {}), "bps": bps_c.get(g), "cog": cog_c.get(g), "school": sch.get(g), "jobs": jb.get(g)} for g in counties},
        "state": {"bps": bps_s.get(fips), "bps_california": bps_s.get("06"), "cog": cog_s, "pums": pm, "pums_not_available": pm_why, "econ_census": ec},
        "rates": rt, "rates_not_available": None if rt else "no published tax rates are recorded for this state in pipeline/fiscal_rates.yaml",
        **({"income_basis": ib} if ib else {}),
        "adu_cost": adu_params(),
        "files": (files := acs_recs + bps_recs + cog_recs + sch_recs + jb_recs + pm_recs + ec_recs + rt_recs + ib_recs),
        "sources": source_dates(files),
        "reproduce": reproduce_block(fips),
        "cautions": COG_CAUTIONS,
    }


# ------------------------------------------------------------------------------------------------------------- build
def build(fips: str, full_dir: Path) -> dict:
    check_not_sealed(fips)
    key, path = run_paths(fips, full_dir)
    run, run_ref = full_run(key, path)
    rc = run_county_fields(run)
    acs, acs_recs = acs_county(fips)
    years = (2020, 2021, 2022, 2023, 2024)
    bps_c, bps_s, bps_recs = bps(fips, years)
    run_pop = {c["geoid"]: (c.get("population") or {}).get("2025") for c in (run.get("demographics") or {}).get("counties", [])}
    cog_c, cog_s, cog_recs = cog(fips, run_pop)
    sch, sch_recs = school_finance(fips)
    jb, jb_recs = jobs(fips)
    pm, pm_recs, pm_why = pums(fips)
    ec, ec_recs = econ_census(fips)
    rt, rt_recs = rates(fips, {g: c["name"] for g, c in rc.items()})
    ib, ib_recs = income_basis(fips) if rt and any("brackets" in r for r in rt["rates"].values()) else (None, [])
    counties = {}
    for g, c in rc.items():
        counties[g] = {**c, "acs": acs.get(g, {}), "bps": bps_c.get(g), "cog": cog_c.get(g), "school": sch.get(g), "jobs": jb.get(g)}
    ca = bps_s.get("06")  # California: the reference the model's ADU cost per square foot comes from
    return {
        "what": "Committed inputs of the fiscal calculation (pipeline/fiscal.py). Aggregates only; every block names its source files with SHA-256.",
        "decision": "D-354", "state_fips": fips, "state_name": STATE_NAMES.get(fips, fips),
        "built_by": f"uv run --frozen python -m pipeline.fiscal_inputs --state {fips}",
        "run": run_ref, "bps_years": list(years), "run_scenarios": run_scenarios(run),
        "counties": counties,
        "state": {"bps": bps_s.get(fips), "bps_california": ca, "cog": cog_s, "pums": pm, "pums_not_available": pm_why, "econ_census": ec},
        "rates": rt, "rates_not_available": None if rt else "no published tax rates are recorded for this state in pipeline/fiscal_rates.yaml",
        **({"income_basis": ib} if ib else {}),
        "adu_cost": adu_params(),
        "crosscheck_school_millage": school_millage_check(fips, {g: c["name"] for g, c in rc.items()}),
        "files": acs_recs + bps_recs + cog_recs + sch_recs + jb_recs + pm_recs + ec_recs + rt_recs + ib_recs,
        "cautions": COG_CAUTIONS,
    }


COG_CAUTIONS = [
    "Census of Governments figures: the U.S. Census Bureau is the source of the original data only; it has not sanctioned, conducted or reviewed this analysis.",
    "The Census Bureau has not reviewed the individual unit data as separate time series, so caution must be exercised in their use and interpretation.",
    "These data may contain high levels of non-sampling error (coverage, nonresponse, interpretation, recording and processing).",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="42")
    ap.add_argument("--outputs", default=str(ROOT / "outputs"), help="folder holding briefs/runs/ and hero_baselines/ (the published full runs)")
    ap.add_argument("--public-only", action="store_true", help="D-460: write validation/fiscal/public_inputs_<fips>.json, the inputs that do not depend on the model run")
    ap.add_argument("--rates-only", action="store_true", help="item 15 after D-396: re-read only the published rates (pipeline/fiscal_rates.yaml) into the committed inputs file; every other block is kept as committed")
    a = ap.parse_args()
    check_not_sealed(a.state)
    if a.public_only:
        try:
            out = public_inputs(a.state)
        except InputError as e:
            print(f"fiscal inputs: {e}", file=sys.stderr)
            return 1
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        p = OUT_DIR / f"public_inputs_{a.state}.json"
        p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
        print(f"wrote {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes)")
        return 0
    if a.rates_only:
        p = OUT_DIR / f"inputs_{a.state}.json"
        out = json.loads(p.read_text())
        try:
            rt, rt_recs = rates(a.state, {g: c["name"] for g, c in out["counties"].items()})
        except InputError as e:
            print(f"fiscal inputs: {e}", file=sys.stderr)
            return 1
        out["rates"] = rt
        if rt and any("brackets" in r for r in rt["rates"].values()):
            ib, ib_recs = income_basis(a.state)
            out["income_basis"] = ib
            rt_recs = rt_recs + ib_recs
        out["rates_not_available"] = None if rt else "no published tax rates are recorded for this state in pipeline/fiscal_rates.yaml"
        # D-417: replace only the files re-read here (by source and file), so the other files of a shared
        # source (the ACS value tables beside the income basis) keep their records
        src = {r.get("source") for r in rt_recs if r.get("source", "").endswith("_tax_rates")}
        got = {(r.get("source"), r.get("file")) for r in rt_recs}
        out["files"] = [f for f in out.get("files", []) if f.get("source") not in src and (f.get("source"), f.get("file")) not in got] + rt_recs
        out["rates_built_by"] = f"uv run --frozen python -m pipeline.fiscal_inputs --state {a.state} --rates-only"
        p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
        print(f"rates re-read into {p.relative_to(ROOT)}")
        return 0
    try:
        out = build(a.state, Path(a.outputs))
    except InputError as e:
        print(f"fiscal inputs: {e}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / f"inputs_{a.state}.json"
    p.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"wrote {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
