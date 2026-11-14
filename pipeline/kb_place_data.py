"""Knowledge base D, place data (docs/GENERATORS-SPEC.md Part 1 and Part 3 section 1; D-291): one JSON file per
place for Pennsylvania (the state, 67 counties, every municipality, 203 House and 50 Senate districts).

What:   Population and household trends, age, incomes, tenure, housing costs and building history by type, each
        value with its 90% margin of error (ACS), coefficient of variation and reliability label, vintage, source file
        SHA-256, geography basis and a comparison with the state. Values Census does not publish are "not available"
        with the reason.
        Sources (all public domain, U.S. Government work):
          - ACS 2020-2024 5-year, table-based Summary File (census_acs5_county, census_acs5_households, census_acs5_kb):
            state 040, counties 050, municipalities (county subdivisions) 060, Senate 610 and House 620 districts,
            all as Census publishes them ("census_published"). The ACS 2024 districts are checked against the
            TIGER/Line 2026 districts the model uses (codes and land area, census_tiger_sld_2024).
          - 2010 and 2020 census, PL 94-171 (census_pl_occupancy zips): population, housing units and occupied units
            for 040, 050 and 060 as published; for districts, 2020 blocks summed with the 2026 block equivalency
            assignment (data/processed/districts/sld_block_assignment.parquet, "census_blocks_summed"). 2010 district
            figures are not built (2022 plans; no 2010 to 2020 block allocation yet).
          - Population estimates Vintage 2025 (census_popest_county for counties is not needed: sub-est2025 carries
            state, county and municipality rows; census_popest_subcounty).
          - Building Permits Survey 1990-2025: state, counties and districts from pipeline/workspace_history.py (county
            files; districts by E-181's location basis, D-269, "allocated_e181"); municipalities from the place files'
            FIPS MCD code (2007 on), earlier rows linked by 6-digit BPS ID ("bps_place_by_mcd").
        Derived values (sums, shares, means) use the ACS Handbook formulas for margins: sums by root sum of squares
        (only the largest margin among zero estimates), proportions by the proportion formula (the ratio formula when
        the proportion formula's radicand is negative), ratios by the ratio formula. Medians are never derived.
        Reliability (Paul, 2026-10-25): coefficient of variation under 15% "reliable", 15% to 30% "caution", over 30%
        "low". Comparison with the state: "higher" or "lower" when the difference exceeds 1.645 times the combined
        standard error (90%), else "not_different"; counts are not compared.
Seals:  BPS rows of sealed counties and places are dropped unread by pipeline.district_allocation_e181's rules (the
        Spokane and Montana reserve seals and the locked set stay closed, D-284); no state is masked (D-284).
Output: app/public/bundles/pa/places/index.json (sources with SHA-256, geographies, years) and
        app/public/bundles/pa/places/<kind>/<id>.json. Read through the app reader; checked by R14
        (tools/brief_check.py place_problems).
Run:    uv run --frozen python -m pipeline.kb_place_data build | check | checks
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE, USPS = "42", "pa"
OUT = ROOT / "app" / "public" / "bundles" / USPS / "places"
RAW = ROOT / "data" / "raw"
CHECKS = ROOT / "validation" / "kb_place_data"
ACS_DIRS = ("census_acs5_county", "census_acs5_households", "census_acs5_kb")
ACS_VINTAGE, ACS_PERIOD, DOLLARS_YEAR = 2024, "2020-2024", 2024
PREFIX = {"state": "0400000US", "county": "0500000US", "municipality": "0600000US", "senate": "610U900US",
          "house": "620L900US"}
Z90 = 1.645
STATUSES = {"ok", "controlled", "open_interval", "no_margin", "not_available"}
COMPARED = {"share", "median", "mean", "dollars", "percent", "rate"}
YEARS = list(range(1990, 2026))
TYPES = ("1", "2-4", "5+")

# Census annotation codes in the table-based Summary File (ACS technical documentation, "Notes on ACS annotation").
EST_CODES = {
    "-666666666": "Census publishes no estimate: too few sample observations to compute it",
    "-999999999": "Census publishes no estimate: too few sample cases",
    "-888888888": "not applicable to this geography",
    "-222222222": "Census publishes no estimate: too few sample observations",
    "-333333333": "Census publishes no estimate: the median falls in an open-ended interval",
}
MOE_CODES = {
    "-555555555": ("controlled", "controlled by Census to an official estimate, so no sampling error is shown"),
    "-333333333": ("open_interval", "the median falls in the lowest or highest interval; Census shows the interval's bound"),
    "-222222222": ("no_margin", "Census publishes no margin: too few sample observations"),
    "-999999999": ("no_margin", "Census publishes no margin: too few sample cases"),
    "-888888888": ("no_margin", "Census publishes no margin: not applicable"),
}

# key, section, kind, table, formula, numerator lines, denominator lines (minus lines prefixed "-"), shell label check
# Labels are checked against ACS20245YR_Table_Shells.txt (the line's own label, case-insensitive substring).
F = [
    ("population", "population", "count", "b01003", "cell", [1], [], "Total"),
    ("households", "households", "count", "b11001", "cell", [1], [], "Total"),
    ("household_size", "households", "mean", "b25010", "cell", [1], [], "Total"),
    ("household_size_owner", "households", "mean", "b25010", "cell", [2], [], "Owner occupied"),
    ("household_size_renter", "households", "mean", "b25010", "cell", [3], [], "Renter occupied"),
    ("median_age", "age", "median", "b01002", "cell", [1], [], "Total"),
    ("age_under_18_share", "age", "share", "b01001", "share", [3, 4, 5, 6, 27, 28, 29, 30], [1], None),
    ("age_18_34_share", "age", "share", "b01001", "share", [7, 8, 9, 10, 11, 12, 31, 32, 33, 34, 35, 36], [1], None),
    ("age_35_64_share", "age", "share", "b01001", "share", [13, 14, 15, 16, 17, 18, 19, 37, 38, 39, 40, 41, 42, 43], [1], None),
    ("age_65_plus_share", "age", "share", "b01001", "share", [20, 21, 22, 23, 24, 25, 44, 45, 46, 47, 48, 49], [1], None),
    ("median_household_income", "income", "dollars", "b19013", "cell", [1], [], "Median household income"),
    ("median_income_owner", "income", "dollars", "b25119", "cell", [2], [], "Owner occupied"),
    ("median_income_renter", "income", "dollars", "b25119", "cell", [3], [], "Renter occupied"),
    ("mean_household_income", "income", "dollars", "b19025", "ratio", [1], ["b19001:1"], "Aggregate household income"),
    ("income_under_35k_share", "income", "share", "b19001", "share", [2, 3, 4, 5, 6, 7], [1], None),
    ("income_150k_plus_share", "income", "share", "b19001", "share", [16, 17], [1], None),
    ("occupied_units", "tenure", "count", "b25003", "cell", [1], [], "Total"),
    ("owner_occupied", "tenure", "count", "b25003", "cell", [2], [], "Owner occupied"),
    ("renter_occupied", "tenure", "count", "b25003", "cell", [3], [], "Renter occupied"),
    ("renter_share", "tenure", "share", "b25003", "share", [3], [1], None),
    ("vacant_units", "tenure", "count", "b25002", "cell", [3], [], "Vacant"),
    ("vacancy_rate", "tenure", "share", "b25002", "share", [3], [1], None),
    ("median_gross_rent", "housing_costs", "dollars", "b25064", "cell", [1], [], "Median gross rent"),
    ("median_value", "housing_costs", "dollars", "b25077", "cell", [1], [], "Median value"),
    ("median_owner_costs_mortgage", "housing_costs", "dollars", "b25088", "cell", [2], [], "with a mortgage"),
    ("median_owner_costs_no_mortgage", "housing_costs", "dollars", "b25088", "cell", [3], [], "without a mortgage"),
    ("median_rent_share_of_income", "housing_costs", "percent", "b25071", "cell", [1], [], "Median gross rent as a percentage"),
    ("renters_cost_burdened_share", "housing_costs", "share", "b25070", "share", [7, 8, 9, 10], [1, -11], None),
    ("owners_cost_burdened_share", "housing_costs", "share", "b25091", "share", [8, 9, 10, 11, 19, 20, 21, 22], [1, -12, -23], None),
    ("housing_units", "stock", "count", "b25001", "cell", [1], [], "Total"),
    ("units_1_detached_share", "stock", "share", "b25024", "share", [2], [1], None),
    ("units_1_attached_share", "stock", "share", "b25024", "share", [3], [1], None),
    ("units_2_4_share", "stock", "share", "b25024", "share", [4, 5], [1], None),
    ("units_5_19_share", "stock", "share", "b25024", "share", [6, 7], [1], None),
    ("units_20_plus_share", "stock", "share", "b25024", "share", [8, 9], [1], None),
    ("units_mobile_other_share", "stock", "share", "b25024", "share", [10, 11], [1], None),
    ("built_2020_later_share", "stock", "share", "b25034", "share", [2], [1], None),
    ("built_2010_2019_share", "stock", "share", "b25034", "share", [3], [1], None),
    ("built_2000_2009_share", "stock", "share", "b25034", "share", [4], [1], None),
    ("built_1980_1999_share", "stock", "share", "b25034", "share", [5, 6], [1], None),
    ("built_1960_1979_share", "stock", "share", "b25034", "share", [7, 8], [1], None),
    ("built_1940_1959_share", "stock", "share", "b25034", "share", [9, 10], [1], None),
    ("built_before_1940_share", "stock", "share", "b25034", "share", [11], [1], None),
]
# Every line a share or sum reads, with the label it must carry in the shells (checked at build time).
LINE_LABELS = {
    ("b01001", 1): "Total", ("b01001", 3): "Under 5", ("b01001", 6): "15 to 17", ("b01001", 7): "18 and 19",
    ("b01001", 12): "30 to 34", ("b01001", 13): "35 to 39", ("b01001", 19): "62 to 64", ("b01001", 20): "65 and 66",
    ("b01001", 25): "85 years and over", ("b01001", 27): "Under 5", ("b01001", 30): "15 to 17", ("b01001", 31): "18 and 19",
    ("b01001", 36): "30 to 34", ("b01001", 37): "35 to 39", ("b01001", 43): "62 to 64", ("b01001", 44): "65 and 66",
    ("b01001", 49): "85 years and over",
    ("b19001", 1): "Total", ("b19001", 2): "Less than $10,000", ("b19001", 7): "$30,000 to $34,999",
    ("b19001", 16): "$150,000 to $199,999", ("b19001", 17): "$200,000 or more",
    ("b25003", 1): "Total", ("b25003", 3): "Renter occupied", ("b25002", 1): "Total", ("b25002", 3): "Vacant",
    ("b25070", 1): "Total", ("b25070", 7): "30.0 to 34.9", ("b25070", 10): "50.0 percent or more", ("b25070", 11): "Not computed",
    ("b25091", 1): "Total", ("b25091", 2): "with a mortgage", ("b25091", 8): "30.0 to 34.9", ("b25091", 11): "50.0 percent or more",
    ("b25091", 12): "Not computed", ("b25091", 13): "without a mortgage", ("b25091", 19): "30.0 to 34.9",
    ("b25091", 22): "50.0 percent or more", ("b25091", 23): "Not computed",
    ("b25024", 1): "Total", ("b25024", 2): "1, detached", ("b25024", 3): "1, attached", ("b25024", 4): "2",
    ("b25024", 5): "3 or 4", ("b25024", 6): "5 to 9", ("b25024", 7): "10 to 19", ("b25024", 8): "20 to 49",
    ("b25024", 9): "50 or more", ("b25024", 10): "Mobile home", ("b25024", 11): "Boat, RV, van",
    ("b25034", 1): "Total", ("b25034", 2): "2020 or later", ("b25034", 3): "2010 to 2019", ("b25034", 4): "2000 to 2009",
    ("b25034", 5): "1990 to 1999", ("b25034", 6): "1980 to 1989", ("b25034", 7): "1970 to 1979", ("b25034", 8): "1960 to 1969",
    ("b25034", 9): "1950 to 1959", ("b25034", 10): "1940 to 1949", ("b25034", 11): "1939 or earlier",
}


# --------------------------------------------------------------------------- helpers


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def acs_file(table: str) -> Path:
    for d in ACS_DIRS:
        p = RAW / d / f"acsdt5y{ACS_VINTAGE}-{table}.dat"
        if p.is_file():
            return p
    raise FileNotFoundError(f"ACS table {table}: no acsdt5y{ACS_VINTAGE}-{table}.dat in data/raw/{{{','.join(ACS_DIRS)}}}")


def tables_used() -> list[str]:
    t = {f[3] for f in F} | {d.split(":")[0] for f in F for d in f[6] if isinstance(d, str)}
    return sorted(t)


def read_acs(table: str, states: tuple[str, ...] = (STATE,)) -> dict[str, dict[str, str]]:
    from adapters.national.census_acs import read_raw
    return read_raw(acs_file(table), tuple(PREFIX.values()), states)


def shell_labels() -> dict[tuple[str, int], str]:
    """(table, line) -> label from the ACS table shells (Table ID|Line|Indent|Unique ID|Label|Title|Universe|Type)."""
    p = RAW / "census_acs5_kb" / "ACS20245YR_Table_Shells.txt"
    out = {}
    with p.open(encoding="utf-8-sig", errors="replace") as f:
        r = csv.reader(f, delimiter="|")
        if next(r)[:5] != ["Table ID", "Line", "Indent", "Unique ID", "Label"]:
            raise ValueError(f"{p.name}: unexpected header")
        for row in r:
            try:
                ln = float(row[1])
            except (ValueError, IndexError):
                continue
            if ln == int(ln):
                out[(row[0].strip().lower(), int(ln))] = row[4].strip()
    return out


def num_or_code(s: str) -> tuple[float | None, str | None]:
    s = s.strip()
    if s in EST_CODES or s in MOE_CODES or (s.startswith("-") and s.lstrip("-").isdigit() and len(s) >= 10):
        return None, s
    if s in ("", "null", "N", "(X)"):
        return None, "empty"
    return float(s), None


def rss(parts: list[tuple[float, float]]) -> float:
    """ACS Handbook sum of margins: root sum of squares, counting only the largest margin among zero estimates."""
    nz = [m for e, m in parts if e != 0]
    z = [m for e, m in parts if e == 0]
    return math.sqrt(sum(m * m for m in nz) + (max(z) ** 2 if z else 0.0))


def reliability(v: float | None, moe: float | None, status: str) -> tuple[float | None, str]:
    if status == "controlled":
        return 0.0, "reliable"
    if v is None or moe is None:
        return None, "not_rated"
    if v == 0:
        return None, "not_rated"
    cv = (moe / Z90) / abs(v)
    return cv, "reliable" if cv < 0.15 else "caution" if cv <= 0.30 else "low"


def rnd(kind: str, x: float | None) -> float | int | None:
    if x is None:
        return None
    if kind == "share":
        return round(x, 4)
    if kind in ("count", "dollars"):
        return int(round(x))
    return round(x, 2)


def compare(a: dict, s: dict) -> str:
    if a["kind"] not in COMPARED:
        return "not_compared"
    if a["status"] not in ("ok", "controlled") or s["status"] not in ("ok", "controlled"):
        return "not_available"
    if a["v"] is None or s["v"] is None or a["moe"] is None or s["moe"] is None:
        return "not_available"
    se = math.hypot(a["moe"], s["moe"]) / Z90
    d = a["v"] - s["v"]
    if se == 0:
        return "higher" if d > 0 else "lower" if d < 0 else "not_different"
    return "higher" if d > Z90 * se else "lower" if d < -Z90 * se else "not_different"


# --------------------------------------------------------------------------- ACS facts


def cell(row: dict[str, str] | None, table: str, line: int) -> tuple[float | None, float | None, str, str | None]:
    """(estimate, margin, status, reason) for one published cell."""
    if row is None:
        return None, None, "not_available", "Census publishes no record for this geography in this table"
    t = table.upper()
    e_raw, m_raw = row.get(f"{t}_E{line:03d}", ""), row.get(f"{t}_M{line:03d}", "")
    e, ecode = num_or_code(e_raw)
    if e is None:
        return None, None, "not_available", EST_CODES.get(ecode or "", "Census publishes no estimate")
    m, mcode = num_or_code(m_raw)
    if m is None:
        status, reason = MOE_CODES.get(mcode or "", ("no_margin", "Census publishes no margin"))
        return e, (0.0 if status == "controlled" else None), status, reason
    return e, m, "ok", None


def acs_fact(spec, rows: dict[str, dict[str, dict[str, str]]], geo: str) -> dict:
    key, section, kind, table, formula, num, den, _label = spec
    base = {"key": key, "kind": kind, "src": f"acs:{table}", "f": formula, "num": num, "den": den,
            "basis": "census_published" if formula == "cell" else "derived"}
    if formula == "cell":
        e, m, status, reason = cell(rows[table].get(geo), table, num[0])
        v, moe = e, m
    else:
        comps = [cell(rows[table].get(geo), table, ln) for ln in num]
        dcomps = []
        for d in den:
            if isinstance(d, str):
                t, ln = d.split(":")
                dcomps.append((1, cell(rows[t].get(geo), t, int(ln))))
            else:
                dcomps.append((1 if d > 0 else -1, cell(rows[table].get(geo), table, abs(d))))
        bad = [c for c in comps + [c for _, c in dcomps] if c[2] in ("not_available", "no_margin", "open_interval")]
        if bad:
            st = "not_available"
            return {**base, "v": None, "moe": None, "cv": None, "rel": "not_rated", "status": st,
                    "reason": "Census publishes no value or no margin for a component"}
        x = sum(c[0] for c in comps)
        mx = rss([(c[0], c[1]) for c in comps])
        y = sum(s * c[0] for s, c in dcomps)
        my = rss([(c[0], c[1]) for _, c in dcomps])
        if y <= 0:
            return {**base, "v": None, "moe": None, "cv": None, "rel": "not_rated", "status": "not_available",
                    "reason": "the denominator is zero"}
        r = x / y
        if formula == "share":
            rad = mx * mx - r * r * my * my
            moe = math.sqrt(rad if rad >= 0 else mx * mx + r * r * my * my) / y
        else:  # ratio
            moe = math.sqrt(mx * mx + r * r * my * my) / y
        v, status, reason = r, "ok", None
        if all(c[2] == "controlled" for c in comps + [c for _, c in dcomps]):
            status, reason, moe = "controlled", MOE_CODES["-555555555"][1], 0.0
    v, moe = rnd(kind, v), (None if moe is None else round(moe, 4 if kind == "share" else 2))
    cv, rl = reliability(v, moe, status)
    out = {**base, "v": v, "moe": moe, "cv": None if cv is None else round(cv, 3), "rel": rl, "status": status}
    if reason:
        out["reason"] = reason
    return out


# --------------------------------------------------------------------------- decennial


def pl_records(zip_path: Path, year: int, sumlevs: set[str]) -> dict[str, dict]:
    """GEOID -> {name, pop, hu, occupied} for whole-geography records (component 00) of the given summary levels;
    with "750" in sumlevs, 2020 blocks too (keyed by the 15-digit block GEOID)."""
    st = USPS
    recs: dict[str, dict] = {}
    by_log: dict[str, str] = {}
    with zipfile.ZipFile(zip_path) as z:
        with io.TextIOWrapper(z.open(f"{st}geo{year}.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                if year == 2010:
                    sl, comp = line[8:11], line[11:13]
                    if sl not in sumlevs or comp != "00":
                        continue
                    stc, co, cs = line[27:29], line[29:32], line[36:41]
                    geo = {"040": stc, "050": stc + co, "060": stc + co + cs}[sl]
                    recs[sl + ":" + geo] = {"name": line[226:316].strip(), "pop": int(line[318:327]),
                                            "hu": int(line[327:336])}
                    by_log[line[18:25]] = sl + ":" + geo
                else:
                    p = line.rstrip("\r\n").split("|")
                    if p[2] not in sumlevs or p[4] != "00":
                        continue
                    recs[p[2] + ":" + p[9]] = {"name": p[87], "pop": int(p[90]), "hu": int(p[91])}
                    by_log[p[7]] = p[2] + ":" + p[9]
        sep = "," if year == 2010 else "|"
        with io.TextIOWrapper(z.open(f"{st}00002{year}.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.rstrip("\r\n").split(sep)
                k = by_log.get(p[4])
                if k is None:
                    continue
                total, occ, vac = int(p[-3]), int(p[-2]), int(p[-1])
                if total != occ + vac or total != recs[k]["hu"]:
                    raise ValueError(f"{zip_path.name} {k}: H1 layout check failed")
                recs[k]["occupied"] = occ
    return recs


def district_sums(blocks2020: dict[str, dict]) -> tuple[dict[str, dict[str, dict]], dict]:
    import polars as pl
    b = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet",
                        columns=["block", "state_fips", "pop", "sldl_district", "sldu_district"]).filter(
        pl.col("state_fips") == STATE)
    out = {"house": defaultdict(lambda: {"pop": 0, "hu": 0, "occupied": 0}),
           "senate": defaultdict(lambda: {"pop": 0, "hu": 0, "occupied": 0})}
    missing = 0
    pop_mismatch = 0
    for block, _st, pop, lo, up in b.iter_rows():
        r = blocks2020.get("750:" + block)
        if r is None:
            missing += 1
            continue
        if r["pop"] != pop:
            pop_mismatch += 1
        for ch, d in (("house", lo), ("senate", up)):
            if d and d != "ZZZ":
                for k in ("pop", "hu", "occupied"):
                    out[ch][d][k] += r[k]
    return {ch: dict(v) for ch, v in out.items()}, {"blocks": b.height, "blocks_missing_in_pl": missing,
                                                     "block_pop_mismatch": pop_mismatch}


# --------------------------------------------------------------------------- population estimates


def pep_rows(path: Path) -> dict[str, dict]:
    """sub-est2025: GEOID (040 state, 050 county, 061 county subdivision) -> base 2020 and July 2025 estimates."""
    out = {}
    with path.open(encoding="latin-1", newline="") as f:
        for r in csv.DictReader(f):
            sl = r["SUMLEV"]
            if r["STATE"] != STATE:
                continue
            if sl == "040":
                g = STATE
            elif sl == "050":
                g = STATE + r["COUNTY"]
            elif sl == "061":
                g = STATE + r["COUNTY"] + r["COUSUB"]
            else:
                continue
            out[g] = {"base2020": int(r["ESTIMATESBASE2020"]), "est2025": int(r["POPESTIMATE2025"]), "name": r["NAME"]}
    return out


# --------------------------------------------------------------------------- building history


def municipal_history() -> tuple[dict[str, dict[str, list[int]]], dict[str, list[int]], dict]:
    """County subdivision (FIPS MCD) -> units by type and year from the BPS place files; earlier files (no FIPS MCD
    column) linked by 6-digit BPS ID to the latest MCD code. Sealed and masked rows dropped unread (E-181 rules).
    Returns (by municipality, unlinked units by county and year, stats)."""
    from pipeline.district_allocation_e181 import RAW as BPS, REGIONS, _sealed_places, is_masked, sealed_rules
    sc = {r["prefix"] for r in sealed_rules()}
    sp = _sealed_places()
    link: dict[str, str] = {}
    raw: dict[int, list] = {}
    for y in sorted(YEARS, reverse=True):  # latest first, so the link holds each ID's latest MCD code
        recs = []
        for _, rr in REGIONS:
            with (BPS / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                mc = h.index("FIPS MCD") if "FIPS MCD" in h else None
                fc = h.index("FIPS Place") if "FIPS Place" in h else None
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip().zfill(2) != STATE:
                        continue
                    county = STATE + rec[3].strip().zfill(3)
                    id6 = STATE + rec[2].strip()
                    mcd = (county + rec[mc].strip().zfill(5)) if mc is not None and rec[mc].strip().strip("0") else None
                    fp = (STATE + rec[fc].strip().zfill(5)) if fc is not None else None
                    if mcd and id6 not in link:
                        link[id6] = mcd
                    recs.append((county, id6, mcd, fp, rec))
        raw[y] = recs
    out: dict[str, dict[str, list[int]]] = {}
    unlinked: dict[str, list[int]] = defaultdict(lambda: [0] * len(YEARS))
    dropped = 0
    for i, y in enumerate(YEARS):
        for county, id6, mcd, fp, rec in raw[y]:
            if any(county.startswith(p) for p in sc) or (fp and fp in sp) or f"state:{STATE}" in sp or is_masked(STATE) \
                    or county.endswith("000"):
                dropped += 1
                continue
            u = [int(rec[k]) for k in (-23, -20, -17, -14)]
            g = mcd or link.get(id6)
            if g is None:
                unlinked[county][i] += sum(u)
                continue
            m = out.setdefault(g, {t: [0] * len(YEARS) for t in TYPES})
            m["1"][i] += u[0]
            m["2-4"][i] += u[1] + u[2]
            m["5+"][i] += u[3]
    return out, dict(unlinked), {"rows_dropped_by_seals_or_county_offices": dropped}


# --------------------------------------------------------------------------- build


def tiger_districts(path: Path) -> dict[str, int]:
    import shapefile  # pyshp
    with zipfile.ZipFile(path) as z:
        dbf = next(n for n in z.namelist() if n.endswith(".dbf"))
        r = shapefile.Reader(dbf=io.BytesIO(z.read(dbf)))
        f = [x[0] for x in r.fields[1:]]
        code = next(c for c in f if c.startswith("SLD") and c.endswith("ST"))
        return {rec[f.index(code)]: int(rec[f.index("ALAND")]) for rec in r.records()}


def boundary_check() -> dict:
    out = {}
    for ch, name in (("sldl", "house"), ("sldu", "senate")):
        new = RAW / "census_tiger_sld_2024" / f"tl_2024_{STATE}_{ch}.zip"
        old = next((ROOT / "data/archive/census_tiger_sld").glob(f"*/tl_2026_{STATE}_{ch}.zip"))
        a, b = tiger_districts(new), tiger_districts(old)
        a.pop("ZZZ", None), b.pop("ZZZ", None)
        diffs = {d: (a.get(d), b.get(d)) for d in sorted(set(a) | set(b))
                 if a.get(d) is None or b.get(d) is None or abs(a[d] - b[d]) > 0.005 * max(b[d], 1)}
        out[name] = {"districts_2024": len(a), "districts_2026": len(b), "codes_equal": set(a) == set(b),
                     "max_land_area_change_share": round(max(abs(a[d] - b[d]) / max(b[d], 1) for d in a if d in b), 6),
                     "districts_over_half_percent": sorted(diffs),
                     "files": {"tiger_2024": {"file": rel(new), "sha256": sha256(new)},
                               "tiger_2026": {"file": rel(old), "sha256": sha256(old)}}}
    return out


def build() -> tuple[dict, dict[str, dict]]:
    from pipeline import workspace_history

    shells = shell_labels()
    problems = []
    for (t, ln), lab in LINE_LABELS.items():
        if lab.lower() not in shells.get((t, ln), "").lower():
            problems.append(f"{t} line {ln}: shells say {shells.get((t, ln))!r}, expected {lab!r}")
    for spec in F:
        if spec[7] and spec[4] in ("cell", "ratio") and spec[7].lower() not in shells.get((spec[3], spec[5][0]), "").lower():
            problems.append(f"{spec[3]} line {spec[5][0]}: shells say {shells.get((spec[3], spec[5][0]))!r}, expected {spec[7]!r}")
    if problems:
        raise ValueError("table shell check failed:\n" + "\n".join(problems))

    tabs = tables_used()
    rows = {t: read_acs(t) for t in tabs}
    sources: dict[str, dict] = {}
    for t in tabs:
        p = acs_file(t)
        sources[f"acs:{t}"] = {"source_id": p.parent.name, "table": t.upper(), "file": rel(p), "sha256": sha256(p),
                               "vintage": f"ACS {ACS_PERIOD} 5-year", "dollars_year": DOLLARS_YEAR,
                               "moe_level": 90, "licence": "Public domain (U.S. Government work, 17 U.S.C. 105)"}

    # geographies: ACS records present for PA
    geos: dict[str, list[str]] = {k: sorted({g for g in rows["b25001"] if g.startswith(PREFIX[k])}) for k in PREFIX}

    pl20 = ROOT / "data/raw/census_pl_occupancy/pa2020.pl.zip"
    pl10 = ROOT / "data/raw/census_pl_occupancy/pa2010.pl.zip"
    d20 = pl_records(pl20, 2020, {"040", "050", "060", "750"})
    d10 = pl_records(pl10, 2010, {"040", "050", "060"})
    dsum, dstats = district_sums(d20)
    pep = ROOT / "data/raw/census_popest_subcounty" / f"sub-est2025_{STATE}.csv"
    pe = pep_rows(pep)
    for k, p, label in (("pl2020", pl20, "2020 Census Redistricting Data (PL 94-171), tables P1 and H1"),
                        ("pl2010", pl10, "2010 Census Redistricting Data (PL 94-171), tables P1 and H1"),
                        ("pep2025", pep, "Population estimates Vintage 2025, sub-county totals")):
        sources[k] = {"source_id": {"pep2025": "census_popest_subcounty"}.get(k, "census_pl_occupancy"), "file": rel(p),
                      "sha256": sha256(p), "vintage": label, "licence": "Public domain (U.S. Government work, 17 U.S.C. 105)"}
    bl = ROOT / "data/processed/districts/sld_block_assignment.parquet"
    sources["blocks2026"] = {"source_id": "census_sld_bef", "file": rel(bl), "sha256": sha256(bl),
                             "vintage": "2026 block equivalency files, 2020 blocks (D-081)",
                             "licence": "Public domain (U.S. Government work, 17 U.S.C. 105)"}

    hist = workspace_history.build()
    mh, unlinked, mstats = municipal_history()
    sources["bps"] = {"source_id": "census_bps_county, census_bps_county_1990s, census_bps_place_national",
                      "files": hist["files"], "vintage": "Building Permits Survey annual files 1990 to 2025, imputed totals",
                      "licence": "Public domain (U.S. Government work, 17 U.S.C. 105)"}

    def name_of(kind: str, g: str) -> str:
        code = g.split("US")[1]
        if kind == "state":
            return "Pennsylvania"
        if kind in ("house", "senate"):
            return f"{'House' if kind == 'house' else 'Senate'} District {int(code[2:])}"
        r = d20.get(("050:" if kind == "county" else "060:") + code)
        return r["name"] if r else "name not in the Census file"

    def decennial(kind: str, code: str) -> list[dict]:
        out = []
        sl = {"state": "040", "county": "050", "municipality": "060"}.get(kind)
        for year, d in ((2010, d10), (2020, d20)):
            if sl:
                r = d.get(f"{sl}:{code}")
                basis = "census_published"
            elif year == 2020:
                r = dsum[kind].get(code[2:])
                basis = "census_blocks_summed"
            else:
                r, basis = None, "not_built"
            for k, field in (("population", "pop"), ("housing_units", "hu"), ("occupied_units", "occupied")):
                f = {"key": f"{k}_{year}", "kind": "count", "src": f"pl{year}", "basis": basis}
                if r is None:
                    reason = ("2010 counts are not built for the 2022 district plans (no 2010 to 2020 block allocation yet)"
                              if basis == "not_built" else "no record with this code in that census (boundary or code change)")
                    out.append({**f, "v": None, "status": "not_available", "reason": reason})
                else:
                    out.append({**f, "v": r[field], "status": "ok"})
        a = next(x for x in out if x["key"] == "population_2010")
        b = next(x for x in out if x["key"] == "population_2020")
        ch = {"key": "population_change_2010_2020_share", "kind": "share", "src": "pl2010,pl2020", "basis": "derived"}
        if a["v"] and b["v"] is not None:
            out.append({**ch, "v": round((b["v"] - a["v"]) / a["v"], 4), "status": "ok"})
        else:
            out.append({**ch, "v": None, "status": "not_available", "reason": "Census publishes no value for one of the two counts"})
        return out

    acs_munis = {g.split("US")[1] for g in geos["municipality"]}
    pep_only = sorted(g for g in pe if len(g) == 10 and g not in acs_munis)
    munis_by_county = defaultdict(list)
    for g in geos["municipality"]:
        munis_by_county[g.split("US")[1][:5]].append(g)

    def estimates(kind: str, code: str) -> list[dict]:
        r = pe.get(code) if kind in ("state", "county", "municipality") else None
        note = None
        if r is None and kind == "municipality" and len(munis_by_county[code[:5]]) == 1:
            r = pe.get(code[:5])  # a county with one municipality (Philadelphia): the county row is the municipality
            note = "the county's estimate: the county and the municipality are the same area"
        if r is None and kind == "municipality":
            # a code Census changed between ACS 2024 and Vintage 2025: the only estimate in the same county, not under
            # any ACS code, with the same name apart from its last word (e.g. "Penn Hills township" and "Penn Hills
            # municipality")
            base = name_of(kind, PREFIX["municipality"] + code).rsplit(" ", 1)[0]
            cands = [g for g in pep_only if g[:5] == code[:5] and pe[g]["name"].rsplit(" ", 1)[0] == base]
            if len(cands) == 1:
                r = pe[cands[0]]
                note = f"Vintage 2025 files this municipality under code {cands[0][5:]} ({pe[cands[0]]['name']})"
        keys = (("population_estimate_base_2020", "base2020"), ("population_estimate_2025", "est2025"))
        if r is None:
            reason = ("Census publishes population estimates for states, counties and municipalities, not districts"
                      if kind in ("house", "senate") else
                      "no Vintage 2025 estimate under this municipality's ACS 2024 code (the code or the municipality changed)")
            return [{"key": k, "kind": "count", "src": "pep2025", "basis": "census_published", "v": None,
                     "status": "not_available", "reason": reason} for k, _ in keys] + [
                {"key": "population_change_2020_2025_share", "kind": "share", "src": "pep2025", "basis": "derived",
                 "v": None, "status": "not_available", "reason": reason}]
        out = [{"key": k, "kind": "count", "src": "pep2025", "basis": "census_published", "v": r[f], "status": "ok",
                **({"note": note} if note else {})} for k, f in keys]
        out.append({"key": "population_change_2020_2025_share", "kind": "share", "src": "pep2025", "basis": "derived",
                    "v": round((r["est2025"] - r["base2020"]) / r["base2020"], 4) if r["base2020"] else None,
                    "status": "ok" if r["base2020"] else "not_available",
                    **({} if r["base2020"] else {"reason": "estimates base is zero"})})
        return out

    def history(kind: str, code: str) -> dict:
        if kind == "state":
            h, basis, inc = hist["state"], "sum_of_county_files", []
        elif kind == "county":
            h, basis = hist["counties"].get(code), "census_published"
            inc = []
        elif kind in ("house", "senate"):
            h, basis = hist["districts"][kind].get(code[2:]), "allocated_e181"
            cs = hist["district_counties"][kind].get(code[2:], [])
            inc = sorted({YEARS[i] for c in cs for i, x in enumerate(hist["unplaced_by_county"].get(c, [])) if x})
        else:
            h, basis = mh.get(code), "bps_place_by_mcd"
            inc = sorted({YEARS[i] for i, x in enumerate(unlinked.get(code[:5], [])) if x})
        if h is None:
            return {"basis": basis, "status": "not_available",
                    "reason": "no permit office reports for this place in the Building Permits Survey place files"}
        out = {"basis": basis, "status": "ok", **{t: [None if x is None else int(x) for x in h[t]] for t in TYPES}}
        if inc:
            out["incomplete_years"] = inc
        return out

    # facts
    files: dict[str, dict] = {}
    state_geo = PREFIX["state"] + STATE
    state_facts = {s[0]: acs_fact(s, rows, state_geo) for s in F}
    for kind, gl in geos.items():
        for g in gl:
            code = g.split("US")[1]
            facts = []
            for s in F:
                a = acs_fact(s, rows, g) if g != state_geo else state_facts[s[0]]
                st = state_facts[s[0]]
                a["st"], a["st_moe"] = st["v"], st["moe"]
                a["vs"] = "is_state" if kind == "state" else compare(a, st)
                facts.append(a)
            sec = defaultdict(list)
            for s, fct in zip(F, facts):
                sec[s[1]].append(fct)
            sec["population"] += decennial(kind, code) + estimates(kind, code)
            hh = history(kind, code)
            hu = next(x for x in facts if x["key"] == "housing_units")
            st_hu = state_facts["housing_units"]
            five = hist["state"]
            st5 = sum(sum(five[t][i] for t in TYPES) for i in range(len(YEARS) - 5, len(YEARS)))
            bfact = {"key": "units_permitted_2021_2025_per_1000_homes", "kind": "rate", "src": "bps,acs:b25001",
                     "basis": "derived" if hh["status"] == "ok" else hh["basis"]}
            if hh["status"] == "ok" and hu["status"] in ("ok", "controlled") and hu["v"]:
                u5 = sum(sum(hh[t][i] or 0 for t in TYPES) for i in range(len(YEARS) - 5, len(YEARS)))
                r = 1000 * u5 / hu["v"]
                moe = r * (hu["moe"] or 0) / hu["v"]
                sr = 1000 * st5 / st_hu["v"]
                smoe = sr * (st_hu["moe"] or 0) / st_hu["v"]
                bfact.update({"v": round(r, 2), "moe": round(moe, 2), "status": "ok", "st": round(sr, 2), "st_moe": round(smoe, 2)})
                cv, rl = reliability(bfact["v"], bfact["moe"], "ok")
                bfact.update({"cv": None if cv is None else round(cv, 3), "rel": rl})
                bfact["vs"] = "is_state" if kind == "state" else compare(bfact, {"kind": "rate", "status": "ok", "v": bfact["st"], "moe": bfact["st_moe"]})
                if hh.get("incomplete_years") and any(y >= 2021 for y in hh["incomplete_years"]):
                    bfact["note"] = "some permit offices in this county could not be placed in these years"
            else:
                bfact.update({"v": None, "status": "not_available", "reason": "no permit history or housing-unit count for this area"})
            sec["building_history"] = [bfact]
            files[f"{kind}/{code if kind in ('state', 'county', 'municipality') else code[2:]}"] = {
                "geo": {"id": g, "kind": kind, "name": name_of(kind, g), "code": code},
                "sections": {k: sec[k] for k in ("population", "households", "age", "income", "tenure", "housing_costs",
                                                 "stock", "building_history")},
                "history": hh,
            }
    index = {
        "about": "Place data knowledge base (D-291; pipeline/kb_place_data.py). Values as Census publishes them; "
                 "left blank where Census publishes none. ACS margins are 90% margins of error.",
        "state": STATE,
        "built_by": "uv run --frozen python -m pipeline.kb_place_data build",
        "years": YEARS,
        "types": {"1": "Single-family (1 unit)", "2-4": "2 to 4 units", "5+": "5 or more units"},
        "reliability": {"reliable": "coefficient of variation under 15%", "caution": "15% to 30%", "low": "over 30%",
                        "not_rated": "no margin, or an estimate of zero"},
        "comparison": "higher or lower than the state when the difference exceeds 1.645 combined standard errors (90%); counts not compared",
        "bases": {"census_published": "as Census publishes it for this geography",
                  "census_blocks_summed": "2020 census blocks summed with the 2026 block equivalency files",
                  "allocated_e181": "Building Permits Survey place files allocated to districts by E-181's location basis (D-269)",
                  "bps_place_by_mcd": "Building Permits Survey place files summed by FIPS MCD code (earlier files linked by BPS ID)",
                  "sum_of_county_files": "sum of the 67 county files",
                  "derived": "computed from published values with the ACS Handbook margin formulas",
                  "not_built": "not built"},
        "dollars": "ACS dollar figures are in 2024 inflation-adjusted dollars (each figure in its own vintage's dollars; D-291)",
        "noise": "2020 census counts carry the Census Bureau's disclosure-avoidance noise",
        "sources": sources,
        "facts": fact_specs(),
        "geographies": {k: len(v) for k, v in geos.items()},
        "district_blocks": dstats,
        "municipal_history": mstats,
        "pep_codes_without_acs_municipality": pep_only,
        "boundary_check": boundary_check(),
        "files": sorted(files),
    }
    return index, files


SPEC_FIELDS = ("kind", "src", "f", "num", "den")


def fact_specs() -> dict[str, dict]:
    """What each fact is (index.json "facts"): section, kind, source, formula and the published lines it reads."""
    out = {s[0]: {"section": s[1], "kind": s[2], "src": f"acs:{s[3]}", "f": s[4], "num": s[5], "den": s[6],
                  "basis": "census_published" if s[4] == "cell" else "derived"} for s in F}
    for y in (2010, 2020):
        for k in ("population", "housing_units", "occupied_units"):
            out[f"{k}_{y}"] = {"section": "population", "kind": "count", "src": f"pl{y}", "f": "cell",
                               "basis": "census_published"}
    out["population_change_2010_2020_share"] = {"section": "population", "kind": "share", "src": "pl2010,pl2020",
                                                 "f": "change", "basis": "derived"}
    for k in ("population_estimate_base_2020", "population_estimate_2025"):
        out[k] = {"section": "population", "kind": "count", "src": "pep2025", "f": "cell", "basis": "census_published"}
    out["population_change_2020_2025_share"] = {"section": "population", "kind": "share", "src": "pep2025",
                                                 "f": "change", "basis": "derived"}
    out["units_permitted_2021_2025_per_1000_homes"] = {"section": "building_history", "kind": "rate",
                                                        "src": "bps,acs:b25001", "f": "rate", "basis": "derived"}
    return out


def compact(doc: dict, specs: dict[str, dict]) -> dict:
    """The file as written: what a fact is lives once in index.json; the state's values live in state/<fips>.json."""
    secs = {}
    for name, facts in doc["sections"].items():
        out = []
        for f in facts:
            sp = specs[f["key"]]
            g = {k: v for k, v in f.items() if k not in SPEC_FIELDS + ("st", "st_moe")}
            if g.get("basis") == sp["basis"]:
                g.pop("basis")
            if g.get("status") == "ok":
                g.pop("status")
            if g.get("vs") == "not_compared":
                g.pop("vs")
            out.append({"fact": g.pop("key"), **g})  # "fact", not "key": a "key" field reads as a secret to gitleaks
        secs[name] = out
    return {**doc, "sections": secs}


def dumps(doc: dict) -> str:
    return json.dumps(doc, separators=(",", ":"), sort_keys=False, allow_nan=False) + "\n"


def write(index: dict, files: dict[str, dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for k, doc in files.items():
        p = OUT / f"{k}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(dumps(compact(doc, index["facts"])))
    (OUT / "index.json").write_text(json.dumps(index, indent=1) + "\n")


def check_files(index: dict, files: dict[str, dict]) -> list[str]:
    probs = []
    if (OUT / "index.json").read_text() != json.dumps(index, indent=1) + "\n":
        probs.append("index.json differs from a rebuild")
    for k, doc in files.items():
        p = OUT / f"{k}.json"
        if not p.is_file() or p.read_text() != dumps(compact(doc, index["facts"])):
            probs.append(f"{k}.json differs from a rebuild")
    have = {p.relative_to(OUT).as_posix()[:-5] for p in OUT.rglob("*.json")} - {"index"}
    probs += [f"{k}.json is not built by a rebuild" for k in sorted(have - set(files))]
    return probs


# --------------------------------------------------------------------------- reconciliation and spot checks


def reconcile(index: dict, files: dict[str, dict]) -> dict:
    """Sum and identity checks (docs/KB-PLACE-DATA.md): returns the check report."""
    def fact(doc, key):
        for sec in doc["sections"].values():
            for f in sec:
                if f["key"] == key:
                    return f
        raise KeyError(key)

    by_kind = defaultdict(list)
    for k, d in files.items():
        by_kind[d["geo"]["kind"]].append(d)
    state = by_kind["state"][0]
    rep: dict = {"identities": {}, "additivity": {}, "margins": {}, "history": {}}
    rows = {t: read_acs(t) for t in ("b25001", "b25002", "b25003", "b01001", "b01003", "b19001", "b11001", "b25024", "b25034")}
    ident = [("b25003 owner + renter = total", "b25003", [2, 3], "b25003", 1),
             ("b25002 occupied = b25003 total", "b25002", [2], "b25003", 1),
             ("b25002 occupied + vacant = total", "b25002", [2, 3], "b25002", 1),
             ("b25001 total = b25002 total", "b25001", [1], "b25002", 1),
             ("b01001 total = b01003 total", "b01001", [1], "b01003", 1),
             ("b01001 male + female = total", "b01001", [2, 26], "b01001", 1),
             ("b19001 brackets = total", "b19001", list(range(2, 18)), "b19001", 1),
             ("b19001 total = b11001 households", "b19001", [1], "b11001", 1),
             ("b25024 types = total", "b25024", list(range(2, 12)), "b25024", 1),
             ("b25034 periods = total", "b25034", list(range(2, 12)), "b25034", 1)]
    geos = [g for t in rows["b25001"] for g in [t]]
    for name, t1, lines, t2, l2 in ident:
        bad = []
        for g in geos:
            a = [cell(rows[t1].get(g), t1, ln)[0] for ln in lines]
            b = cell(rows[t2].get(g), t2, l2)[0]
            if None in a or b is None:
                continue
            if abs(sum(a) - b) > 0.5:
                bad.append(g)
        rep["identities"][name] = {"geographies": len(geos), "failures": len(bad), "examples": bad[:5]}

    def sum_check(kind, key, parent_of=None):
        parts = by_kind[kind]
        if parent_of:
            groups = defaultdict(list)
            for d in parts:
                groups[parent_of(d)].append(d)
            out = {"groups": len(groups), "exact": 0, "within_combined_margin": 0, "outside": []}
            parents = {d["geo"]["code"]: d for d in by_kind["county"]}
            for pc, ds in groups.items():
                pf = fact(parents[pc], key)
                vals = [fact(d, key) for d in ds]
                if pf["v"] is None or any(v["v"] is None for v in vals):
                    continue
                s = sum(v["v"] for v in vals)
                m = math.sqrt(sum((v.get("moe") or 0) ** 2 for v in vals) + (pf.get("moe") or 0) ** 2)
                if s == pf["v"]:
                    out["exact"] += 1
                elif abs(s - pf["v"]) <= m:
                    out["within_combined_margin"] += 1
                else:
                    out["outside"].append({"parent": pc, "sum": s, "parent_value": pf["v"], "combined_moe": round(m, 1)})
            return out
        vals = [fact(d, key) for d in parts]
        sf = fact(state, key)
        if any(v["v"] is None for v in vals):
            return {"parts": len(parts), "status": "Census publishes no value for a part"}
        s = sum(v["v"] for v in vals)
        m = math.sqrt(sum((v.get("moe") or 0) ** 2 for v in vals) + (sf.get("moe") or 0) ** 2)
        return {"parts": len(parts), "sum": s, "state": sf["v"], "difference": s - sf["v"],
                "combined_moe": round(m, 1), "result": "exact" if s == sf["v"] else
                "within_combined_margin" if abs(s - sf["v"]) <= m else "outside"}

    for key in ("population", "households", "housing_units", "occupied_units", "owner_occupied", "renter_occupied",
                "vacant_units", "population_2020", "housing_units_2020", "occupied_units_2020", "population_2010",
                "housing_units_2010", "population_estimate_2025"):
        for kind in ("county", "house", "senate", "municipality"):
            if kind in ("house", "senate") and key.endswith(("2010", "2025")):
                continue
            if kind == "municipality":
                rep["additivity"][f"{key}: municipalities sum to their county"] = sum_check(kind, key, lambda d: d["geo"]["code"][:5])
            else:
                rep["additivity"][f"{key}: {kind} sum to the state"] = sum_check(kind, key)
    # margins: every ACS fact carries a margin or a status
    n = defaultdict(int)
    for d in files.values():
        for sec in d["sections"].values():
            for f in sec:
                if f["src"].startswith("acs:"):
                    n["acs_facts"] += 1
                    if f["status"] in ("ok",) and f.get("moe") is None:
                        n["ok_without_margin"] += 1
                    n[f"status_{f['status']}"] += 1
                    n[f"{d['geo']['kind']}_{f.get('rel')}"] += 1
    rep["margins"] = dict(sorted(n.items()))
    # history: municipal and district sums against county files
    years = index["years"]
    hs = by_kind["state"][0]["history"]
    for kind in ("house", "senate", "municipality", "county"):
        tot = [sum(sum((d["history"].get(t) or [0] * len(years))[i] or 0 for t in TYPES) for d in by_kind[kind]
                   if d["history"]["status"] == "ok") for i in range(len(years))]
        st = [sum(hs[t][i] for t in TYPES) for i in range(len(years))]
        rep["history"][f"{kind} sum against state (county files)"] = {
            "by_year": {str(y): {"sum": tot[i], "state": st[i], "gap": tot[i] - st[i]} for i, y in enumerate(years)}}
    return rep


def spot_sample(files: dict[str, dict], seed: int = 291, n_each=None) -> list[dict]:
    """40 facts, stratified, drawn with a fixed seed: the state 3, counties 5, House 10, Senate 5, municipalities 15
    (at least 5 under 2,500 people), building history 2; then each re-read from Census's file by an independent
    reader (tools/brief_check.py acs_cell)."""
    import random
    rnd_ = random.Random(seed)
    by_kind = defaultdict(list)
    for k, d in sorted(files.items()):
        by_kind[d["geo"]["kind"]].append((k, d))
    def pick(kind, n, cond=lambda d: True):
        pool = [x for x in by_kind[kind] if cond(x[1])]
        return rnd_.sample(pool, min(n, len(pool)))
    def pop(d):
        return next((f["v"] for f in d["sections"]["population"] if f["key"] == "population"), None) or 0
    chosen = (by_kind["state"] * 3 + pick("county", 5) + pick("house", 10) + pick("senate", 5)
              + pick("municipality", 5, lambda d: 0 < pop(d) < 2500) + pick("municipality", 10, lambda d: pop(d) >= 2500))
    out = []
    keys = [s[0] for s in F if s[4] == "cell"]
    for i, (k, d) in enumerate(chosen):
        key = keys[rnd_.randrange(len(keys))] if i >= 3 else keys[i * 5 % len(keys)]
        f = next(x for sec in d["sections"].values() for x in sec if x["key"] == key)
        spec = next(s for s in F if s[0] == key)
        out.append({"file": k, "geo_id": d["geo"]["id"], "name": d["geo"]["name"], "key": key, "table": spec[3].upper(),
                    "line": spec[5][0], "value": f["v"], "moe": f.get("moe"), "status": f["status"]})
    for k, d in pick("county", 2):
        y = rnd_.choice([1995, 2005, 2015, 2024])
        out.append({"file": k, "geo_id": d["geo"]["id"], "name": d["geo"]["name"], "key": f"history {y} single-family",
                    "table": "BPS", "line": y, "value": d["history"]["1"][YEARS.index(y)], "moe": None,
                    "status": d["history"]["status"]})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "check", "checks"])
    a = ap.parse_args()
    index, files = build()
    if a.cmd == "check":
        probs = check_files(index, files)
        print("\n".join(probs) or f"place data matches a rebuild ({len(files)} files)")
        return 1 if probs else 0
    if a.cmd == "build":
        write(index, files)
        print(f"wrote {len(files)} place files to {rel(OUT)}; geographies {index['geographies']}")
        return 0
    CHECKS.mkdir(parents=True, exist_ok=True)
    rep = reconcile(index, files)
    (CHECKS / "reconciliation.json").write_text(json.dumps(rep, indent=1) + "\n")
    sample = spot_sample(files)
    sys.path.insert(0, str(ROOT / "tools"))
    import brief_check
    for s in sample:
        if s["table"] == "BPS":
            got = brief_check.bps_county_cell(ROOT, s) if s["file"].startswith("county/") else None
        else:
            got = brief_check.acs_cell(ROOT, index["sources"][f"acs:{s['table'].lower()}"]["file"], s["geo_id"], s["table"], s["line"])
        s["independent_reread"] = got
        s["match"] = None if got is None else (got == [s["value"], s["moe"]] or (s["status"] != "ok" and got[0] is None))
    (CHECKS / "spot_checks.json").write_text(json.dumps({
        "about": "40 facts drawn with seed 291, stratified by geography; each re-read from Census's own file by an "
                 "independent reader (tools/brief_check.py). Column 'paul_data_census_gov' is for Paul's reading of "
                 "the same table on data.census.gov by hand.",
        "facts": [{**s, "paul_data_census_gov": None} for s in sample]}, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rep.items() if k != "history"}, indent=1)[:4000])
    print(f"spot checks: {sum(1 for s in sample if s['match'])} of {len(sample)} match; "
          f"{sum(1 for s in sample if s['match'] is None)} not re-read")
    return 0


if __name__ == "__main__":
    sys.exit(main())
