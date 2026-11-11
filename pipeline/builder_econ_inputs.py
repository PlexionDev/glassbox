"""Builder economics rebuild R2 and R3: derived inputs of the next-version layer for its development origins.

What:   For each development origin (PA 2025, Minneapolis 2018, Austin 2022; docs/BUILDER-ECONOMICS-R1.md section 5 G0),
        from releases published by that origin, county inputs and builder-type parameters for turbo/src/rebuild:
          fix 3   new-unit premiums: ACS B25111 (rent) and B25107 (value) by year built, age-zero extrapolation, shrunk to
                  the state by precision; PUMS ratios of new 2-4 unit buildings (and new attached single-family homes) to
                  the all-stock median, by PUMA, shrunk to the state and divided among counties by tracts;
          fix 2   loadings rho of rent, value and hard cost on one market factor, from the cross-county correlation of the
                  inputs themselves (one-factor principal-axis fit);
          R3      owner-occupied share of 2-4 unit homes built in the newest bands (B25127), Nonemployer residential
                  builders (NAICS 2361) per home relative to the state, SOC contractor-built and owner-built shares of the
                  region, the RHFS national patient-holder share, the Economic Census general-contractor overhead and
                  profit share, the LIHTC 2-4 unit share, and the CPI rent growth for the patient holder.
Leakage: no BPS place row and no permit count is read here. BPS county valuation enters only as the cost input already
        used by T1 and, for rho, the fit-window years 2005-2009. PA, Hennepin and Travis are development cases (R1 section 6).
Output: validation/builder_econ/r2_inputs.json (derived figures only; no record-level data).
Run:    uv run --frozen python -m pipeline.builder_econ_inputs
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import statistics
import zipfile
from collections import defaultdict
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OUT = ROOT / "validation/builder_econ/r2_inputs.json"
N0 = 200  # rb_shrink_n0 (turbo/assumptions/rebuild_r2r3.yaml)
NEW_YEARS = 10  # "built in the last decade" (R1 section 1 fix 3)

CASES = {
    "pa_2025": {"state": "42", "ab": "pa", "release": 2024, "origin": 2025, "info_date": "2026-06-30", "acs_dir": "data/processed",
                "pums": ("census_pums_bedrooms", "csv_hpa.zip", "2020_Census_Tract_to_2020_PUMA.txt", 2024),
                "nes": "nonemp22co.zip", "rhfs": 2021, "gc_year": 2022, "focus": None},
    "mpls_2018": {"state": "27", "ab": "mn", "release": 2017, "origin": 2018, "info_date": "2019-11-07", "acs_dir": "data/asof/mpls_2040_2019",
                  "pums": ("builder_econ_pums", "2017_csv_hmn.zip", "2010_Census_Tract_to_2010_PUMA.txt", 2017),
                  "nes": "nonemp16co.zip", "rhfs": 2015, "gc_year": 2017, "gc_note": "2017 Economic Census basic statistics were released after the 2019-11-07 as-of date (revised-history input; the 2012 census was not downloaded)", "focus": "27053"},
    "austin_2022": {"state": "48", "ab": "tx", "release": 2021, "origin": 2022, "info_date": "2023-12-06", "acs_dir": "data/asof/austin_home_2023",
                    "pums": ("builder_econ_pums", "2021_csv_htx.zip", "2010_Census_Tract_to_2010_PUMA.txt", 2021),
                    "nes": "nonemp20co.zip", "rhfs": 2021, "gc_year": 2017, "focus": "48453"},
}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v >= 0 else None  # Census annotation codes are negative: missing, never a number


# --------------------------------------------------------------------------------------------- ACS tables (county rows)

def table_based(path: Path, state: str) -> dict[str, dict[str, float | None]]:
    """Table-based Summary File: {county geoid: {"E001": v, "M001": moe, ...}} for one state."""
    out = {}
    with path.open(encoding="latin-1") as f:
        cols = f.readline().rstrip("\r\n").split("|")
        for line in f:
            if not (line.startswith(f"0500000US{state}") or line.startswith(f"0400000US{state}|")):
                continue
            v = line.rstrip("\r\n").split("|")
            key = "state" if v[0].startswith("04") else v[0][9:]
            out[key] = {c.split("_", 1)[1]: num(x) for c, x in zip(cols[1:], v[1:])}
    return out


def seq_tables(raw: Path, release: int, ab: str, tables: tuple[str, ...]) -> tuple[dict[str, dict[str, dict]], dict[str, dict[str, str]]]:
    """Sequence-file Summary File: {table: {county geoid: {"E001": v, "M001": moe}}} and the line labels per table."""
    lookup = list(csv.reader(io.StringIO((raw / f"{release}_ACS_5yr_Seq_Table_Number_Lookup.txt").read_text(encoding="latin-1"))))
    head = {h.strip(): i for i, h in enumerate(lookup[0])}
    tid, seqc, linec, startc, titlec = head["Table ID"], head["Sequence Number"], head["Line Number"], head["Start Position"], head["Table Title"]
    info: dict[str, dict] = {}
    for r in lookup[1:]:
        if len(r) <= titlec or r[tid].lower() not in tables:
            continue
        t = r[tid].lower()
        if r[startc].strip() not in ("", "."):
            info[t] = {"seq": int(r[seqc]), "start": int(r[startc]), "labels": {}}
        elif r[linec].strip() not in ("", ".") and "." not in r[linec] and t in info:
            info[t]["labels"][f"{int(r[linec]):03d}"] = r[titlec].strip()
    geo = {}
    with (raw / f"g{release}5{ab}.csv").open(encoding="latin-1") as f:
        for r in csv.reader(f):
            if r[2] == "050" and r[3] == "00":
                geo[r[4]] = r[48].split("US")[1]
            elif r[2] == "040" and r[3] == "00":
                geo[r[4]] = "state"
    out: dict[str, dict] = {}
    for t, i in info.items():
        name = f"{release}5{ab}{i['seq']:04d}000.zip"
        with zipfile.ZipFile(raw / name) as z:
            est = z.read(f"e{release}5{ab}{i['seq']:04d}000.txt").decode("latin-1")
            moe = z.read(f"m{release}5{ab}{i['seq']:04d}000.txt").decode("latin-1")
        rows: dict[str, dict] = {}
        for kind, text in (("E", est), ("M", moe)):
            for r in csv.reader(io.StringIO(text)):
                g = geo.get(r[5])
                if g is None:
                    continue
                d = rows.setdefault(g, {})
                for ln in i["labels"]:
                    d[f"{kind}{ln}"] = num(r[i["start"] - 1 + int(ln) - 1])
        out[t] = rows
    return out, {t: i["labels"] for t, i in info.items()}


def acs_case(case: dict) -> tuple[dict[str, dict[str, dict]], dict]:
    """B25111, B25107, B25127 by county for the case's release, with band definitions read from the release."""
    st, rel = case["state"], case["release"]
    if rel >= 2021:
        d = RAW / "builder_econ_acs"
        val_path = RAW / "census_acs5_county/acsdt5y2024-b25107.dat" if rel == 2024 else d / "acsdt5y2021-b25107.dat"
        t = {"b25111": table_based(d / f"acsdt5y{rel}-b25111.dat", st), "b25107": table_based(val_path, st),
             "b25127": table_based(d / f"acsdt5y{rel}-b25127.dat", st)}
        bands = {"rent_value": [(rel - 4 if rel == 2024 else 2020, None), (2010, 2019), (2000, 2009), (1990, 1999)],
                 "b25127_newest": [(2020, None), (2000, 2019)]}  # 2021 and 2024 table shells: 2020 or later; 2000 to 2019
        labels = None
    else:
        t, labels = seq_tables(RAW / "builder_econ_acs", rel, case["ab"], ("b25111", "b25107", "b25127"))
        lab = labels["b25111"]
        assert lab["002"].lower().startswith("built 2014 or later") and lab["003"].lower().startswith("built 2010 to 2013"), lab
        l7 = labels["b25127"]
        assert l7["003"].lower().startswith("built 2010 or later") and l7["010"].lower().startswith("built 2000 to 2009") and l7["005"] == "2 to 4" and l7["048"] == "2 to 4", l7
        bands = {"rent_value": [(2014, None), (2010, 2013), (2000, 2009), (1990, 1999)], "b25127_newest": [(2010, None), (2000, 2009)]}
    return t, {"bands": bands, "labels": labels}


def band_age(release: int, lo: int, hi: int | None) -> float:
    return max(0.5, release - 2 - (lo + (hi if hi is not None else release)) / 2)


def age_zero(meds: list[float | None], ages: list[float]) -> float | None:
    """turbo/src/rebuild/revenue.ts ageZero(), the same rule."""
    if not meds or not (meds[0] or 0) > 0:
        return None
    pts = [(a, math.log(m)) for a, m in zip(ages[:3], meds[:3]) if m and m > 0]
    slope = 0.0
    if len(pts) >= 2:
        ma, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        sxx = sum((p[0] - ma) ** 2 for p in pts)
        slope = sum((p[0] - ma) * (p[1] - my) for p in pts) / sxx if sxx > 0 else 0.0
    return meds[0] * math.exp(-slope * ages[0]) if slope < 0 else meds[0]


def age_gradient(meds: list[float | None], ages: list[float]) -> float:
    """D-311: slope of log median on band age over the three newest bands (revenue.ts ageZero's fit), at most 0."""
    pts = [(a, math.log(m)) for a, m in zip(ages[:3], meds[:3]) if m and m > 0]
    if len(pts) < 2:
        return 0.0
    ma, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - ma) ** 2 for p in pts)
    slope = sum((p[0] - ma) * (p[1] - my) for p in pts) / sxx if sxx > 0 else 0.0
    return min(0.0, slope)


def eb_shrink(rows: dict[str, tuple[float | None, float]]) -> tuple[dict[str, dict], float, float]:
    """revenue.ts shrink(): precision shrinkage of log premiums to the state; no estimate -> the state mean."""
    ok = {g: (x, s) for g, (x, s) in rows.items() if x is not None and s and s > 0 and math.isfinite(s)}
    w0 = {g: 1 / s ** 2 for g, (x, s) in ok.items()}
    m0 = sum(w0[g] * ok[g][0] for g in ok) / sum(w0.values())
    v = statistics.variance([x for x, _ in ok.values()]) if len(ok) > 1 else 0.0
    tau2 = max(0.0, v - sum(s ** 2 for _, s in ok.values()) / len(ok))
    w = {g: 1 / (s ** 2 + tau2) for g, (x, s) in ok.items()}
    mean = sum(w[g] * ok[g][0] for g in ok) / sum(w.values())
    out = {}
    for g, (x, s) in rows.items():
        if g in ok:
            k = tau2 / (tau2 + s ** 2)
            out[g] = {"log": k * x + (1 - k) * mean, "weight": k, "source": "county", "raw": x, "se": s}
        else:
            out[g] = {"log": mean, "weight": 0.0, "source": "state", "raw": None, "se": None}
    return out, mean, tau2


def premiums(t: dict[str, dict], table: str, release: int, bands: list) -> tuple[dict[str, dict], dict]:
    """New-unit premium per county: age-zero median of the newest bands / all-stock median (line 001), shrunk."""
    ages = [band_age(release, lo, hi) for lo, hi in bands]
    rows = {}
    for g, d in t[table].items():
        if g == "state":
            continue
        allm = d.get("E001")
        meds = [d.get(f"E{i:03d}") for i in range(2, 2 + len(bands))]
        a0 = age_zero(meds, ages)
        if a0 is None or not allm:
            rows[g] = (None, float("nan"))
            continue
        m0, mm = meds[0], d.get("M002")
        se = math.hypot(mm / 1.645 / m0 if mm else float("nan"), (d.get("M001") or 0) / 1.645 / allm)
        rows[g] = (math.log(a0 / allm), se)
    out, mean, tau2 = eb_shrink(rows)
    st = t[table].get("state", {})
    smeds = [st.get(f"E{i:03d}") for i in range(2, 2 + len(bands))]
    return out, {"state_log_premium": mean, "state_premium": math.exp(mean), "tau2": tau2, "band_ages": ages,
                 "state_row_medians": smeds, "state_age_gradient": age_gradient(smeds, ages)}


# --------------------------------------------------------------------------------------------- PUMS ratios

def weighted_median(pairs: list[tuple[float, float]]) -> float | None:
    if not pairs:
        return None
    pairs.sort()
    tot, acc = sum(w for _, w in pairs), 0.0
    for v, w in pairs:
        acc += w
        if acc >= tot / 2:
            return v
    return pairs[-1][0]


def pums_ratios(case: dict) -> dict:
    """Weighted medians by PUMA and state: gross rent of renter units (cash rent) and value of owner units, all stock and
    built within NEW_YEARS of the release, by units in structure (BLD 03 attached, 04 two apartments, 05 3-4)."""
    src, zname, relfile, rel = case["pums"]
    recs: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    with zipfile.ZipFile(RAW / src / zname) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as fb:
            r = csv.reader(io.TextIOWrapper(fb, encoding="latin-1"))
            h = {c: i for i, c in enumerate(next(r))}
            yb = "YRBLT" if "YRBLT" in h else "YBL"
            pc = "PUMA" if "PUMA" in h else ("PUMA10" if "PUMA10" in h else "PUMA20")
            for row in r:
                w = num(row[h["WGTP"]])
                if not w:
                    continue
                ten, bld = row[h["TEN"]].strip(), row[h["BLD"]].strip().zfill(2)
                new = _built_within(row[h[yb]].strip(), yb, rel)
                puma = row[h[pc]].strip().zfill(5)
                if ten == "3":
                    v = num(row[h["GRNTP"]])
                    if v:
                        for k in _keys("rent", bld, new):
                            recs[puma][k].append((v, w)); recs["state"][k].append((v, w))
                elif ten in ("1", "2"):
                    v = num(row[h["VALP"]])
                    if v:
                        for k in _keys("value", bld, new):
                            recs[puma][k].append((v, w)); recs["state"][k].append((v, w))
    out = {}
    for p, d in recs.items():
        med = {k: weighted_median(list(v)) for k, v in d.items()}
        cnt = {k: len(v) for k, v in d.items()}
        out[p] = {"median": med, "n": cnt}
    return {"release": rel, "year_built_field": yb, "pumas": out}


def _keys(kind: str, bld: str, new: bool) -> list[str]:
    k = [f"{kind}_all"]
    group = {"03": "attached", "04": "u2", "05": "u34"}.get(bld)
    if new:
        k.append(f"{kind}_new_all")
        if group:
            k.append(f"{kind}_new_{group}")
        if bld in ("04", "05", "06", "07", "08", "09"):  # owner units in buildings of 2+ units: condominium units
            k.append(f"{kind}_new_multi")
    return k


def _built_within(code: str, field: str, rel: int) -> bool:
    """True when the record's year built is within NEW_YEARS of the release's last year. YRBLT carries the year (or the
    first year of a band); YBL (releases before 2019) codes bands 01-07 up to 1999 and 2000-2004 as code 08 and single years from code 09 = 2005
    (Census PUMS data dictionary; codes 08 = 2000 to 2004, 09 = 2005 onward, one year each)."""
    if not code or not code.lstrip("-").isdigit():
        return False
    c = int(code)
    if field == "YRBLT":
        return c >= rel - NEW_YEARS + 1
    year = 2005 + (c - 9) if c >= 9 else None  # 08 = 2000-2004, 09 = 2005, ..., 21 = 2017 (codes seen: 01-21)
    return year is not None and year >= rel - NEW_YEARS + 1


def product_adjustment(pr: dict, num_key: str, den_key: str) -> dict:
    """State product adjustment: PUMS weighted median of the product built within NEW_YEARS (num_key) over that of all
    new homes (den_key), shrunk toward 1 in logs by records n / (n + N0). New 2-4 unit rentals are too few in any PUMA
    (21 two-unit and 17 three-four-unit records in PA's 2020-2024 file) for the PUMA ratios R1 names, so the county's
    own B25111 new-construction premium carries the place and this adjustment carries the product."""
    st = pr["pumas"]["state"]
    a, b, n = st["median"].get(num_key), st["median"].get(den_key), st["n"].get(num_key, 0)
    raw = a / b if a and b else None
    w = n / (n + N0) if raw else 0.0
    return {"raw": raw, "records": n, "weight": w, "adjustment": math.exp(w * math.log(raw)) if raw else 1.0,
            "num": a, "den": b, "den_records": st["n"].get(den_key, 0)}


# --------------------------------------------------------------------------------------------- builder-type sources

def soc_shares(state: str, origin: int) -> dict:
    split = json.loads((ROOT / "validation/turbo/builder_split.json").read_text())
    from_t1 = json.loads(json.dumps(split["regions"]))
    region = {"42": "Northeast", "27": "Midwest", "48": "South"}[state]
    yrs = [str(y) for y in range(origin - 2, origin + 1)]
    rows = [from_t1[region][y] for y in yrs if y in from_t1[region]]
    tot = sum(r["sf_starts_thousands"] for r in rows)
    return {"region": region, "years": yrs, "contractor_built_share": sum(r["contractor_built"] for r in rows) / tot,
            "owner_built_share": sum(r["owner_built"] for r in rows) / tot,
            "source": f"{split['source']} ({split['file']}, SHA-256 {split['file_sha256'][:12]}); vintage: {split['vintage']}"}


def nes_ratio(case: dict, homes: dict[str, float]) -> tuple[dict[str, float], dict]:
    """County NAICS 2361 nonemployer establishments per 1,000 homes, relative to the state (shrunk by N0 homes/1000)."""
    est: dict[str, float] = {}
    with zipfile.ZipFile(RAW / "census_nonemployer_county" / case["nes"]) as z:
        name = z.namelist()[0]
        with z.open(name) as fb:
            r = csv.reader(io.TextIOWrapper(fb, encoding="latin-1"))
            h = [c.strip().lower() for c in next(r)]
            st_i, co_i, na_i = h.index("st"), h.index("cty"), h.index("naics")
            e_i = h.index("estab")
            for row in r:
                if row[st_i].zfill(2) == case["state"] and row[na_i].strip() == "2361" and row[co_i] != "000":
                    est[case["state"] + row[co_i].zfill(3)] = float(row[e_i])
    st_rate = sum(est.get(g, 0) for g in homes) / sum(homes.values()) * 1000
    out = {}
    for g, n in homes.items():
        rate = est.get(g, 0) / n * 1000 if n else st_rate
        out[g] = rate / st_rate
    return out, {"file": case["nes"], "state_estab_per_1000_homes": st_rate, "counties_with_rows": len(est)}


RHFS_OLD = {2015: 4, 2021: 5}  # YRPROPACQ_R codes from which the property was acquired more than 10 years before the survey
# (codebooks: 2015 code 4 = 2000-2004; 2021 code 5 = 2005-2009, so 2010-2012 (code 4), which straddles 10 years, is left out)


def rhfs_share(year: int) -> dict:
    """National weighted share of 2-4 unit rental properties (NUMCAT_R 01) owned by an individual investor (OWNENT 1)
    and acquired more than 10 years before the survey (YRPROPACQ_R), among those with both items reported (RHFS public
    use file; codes from the codebook of each year)."""
    name = {2015: "2015_rhfspuf2015final_10162026.csv", 2021: "2021_rhfspuf2021_v1_1.csv"}[year]
    num_t = den = 0.0
    n = 0
    with (RAW / "census_rhfs_puf" / name).open(encoding="latin-1", newline="") as f:
        for row in csv.DictReader(f):
            try:
                cat, own, acq, w = int(row["NUMCAT_R"]), int(row["OWNENT"]), int(row["YRPROPACQ_R"]), float(row["WEIGHT"])
            except (KeyError, ValueError):
                continue
            if cat != 1 or own < 0 or acq < 0:
                continue
            den += w
            n += 1
            if own == 1 and acq >= RHFS_OLD[year]:
                num_t += w
    lo_w = lo_den = 0.0  # D-311: among 2-4 unit properties with OWNENT and HOWACQ reported
    with (RAW / "census_rhfs_puf" / name).open(encoding="latin-1", newline="") as f:
        for row in csv.DictReader(f):
            try:
                cat, own, how, w = int(row["NUMCAT_R"]), int(row["OWNENT"]), int(row["HOWACQ"]), float(row["WEIGHT"])
            except (KeyError, ValueError):
                continue
            if cat == 1 and own > 0 and how > 0:
                lo_den += w
                lo_w += w if (own == 1 and how == 1) else 0.0
    share = num_t / den if den else None
    return {"year": year, "file": name, "share": share, "properties": n,
            "label": "judgment (D-311 (ii)): the holding-period share stands in for who builds; no source records the builder type of new 2-4 unit buildings with 100 or more records",
            "range": {"min": lo_w / lo_den if lo_den else None, "mode": share, "max": share,
                      "min_definition": "weighted share of 2-4 unit rental properties whose current individual owner developed them (OWNENT 1, HOWACQ 1): a sourced lower bound on individuals who build and hold"},
            "definition": "OWNENT 1 (individual investor) and YRPROPACQ_R acquired more than 10 years before the survey, among 2-4 unit properties (NUMCAT_R 01)"}


def gc_share() -> dict:
    """Economic Census, United States, NAICS 236115 + 236116 (new single-family and new multifamily general contractors):
    gross operating surplus (value added VALADD - annual payroll PAYANN - fringe benefits BENEFIT) as a share of total
    receipts RCPTOT (value of business done). This is the general contractor's overhead other than payroll plus profit,
    which a self-performing builder does not pay; payroll is left in (it is partly site labour), so the share is low
    rather than high. The layer uses the latest census published by the origin (2017 until the 2022 basic statistics,
    released 2025); both are reported."""
    out = {}
    for y, name in ((2017, "EC1723BASIC.zip"), (2022, "EC2223BASIC.zip")):
        with zipfile.ZipFile(RAW / "census_econ_census_construction" / name) as z:
            inner = next(n for n in z.namelist() if n.lower().endswith(".dat"))
            text = z.read(inner).decode("latin-1")
        r = csv.DictReader(io.StringIO(text), delimiter="|")
        nk = next(k for k in (r.fieldnames or []) if k.startswith("NAICS20") and not k.endswith(("_TTL", "_F")))
        tot = defaultdict(float)
        rows = []
        for row in r:
            if row["GEO_ID"] != "0100000US" or row[nk] not in ("236115", "236116"):
                continue
            rows.append(row[nk])
            for k in ("VALADD", "PAYANN", "BENEFIT", "RCPTOT"):
                tot[k] += float(row[k] or 0)
        out[y] = {"naics": rows, "gross_operating_surplus_share": (tot["VALADD"] - tot["PAYANN"] - tot["BENEFIT"]) / tot["RCPTOT"],
                  "totals_thousand_dollars": dict(tot), "file": name}
    return out


def lihtc_extract() -> tuple[list[dict], dict]:
    """The HUD LIHTC extract archived by E-116 through the guard (validation/experiments/e116/check.json records its
    SHA-256). The live host now refuses (robots.txt HTTP 403, 2026-10-26), so nothing is fetched here."""
    rec = json.loads((ROOT / "validation/experiments/e116/check.json").read_text())
    want = rec["sources"]["hud_lihtc"]["sha256"]
    p = RAW / "hud_lihtc_e116" / "lihtc_projects.json"
    got = sha(p)
    if got != want:
        raise SystemExit(f"{p}: SHA-256 {got} is not the E-116 archived extract {want}")
    return json.loads(p.read_text()), {"file": "lihtc_projects.json (E-116 archive)", "sha256": got}


def lihtc_share(state: str, origin: int, new_2_4: dict[str, float]) -> tuple[dict[str, float], dict]:
    rows, meta = lihtc_extract()
    homes: dict[str, float] = defaultdict(float)
    for r in rows:
        a = r.get("attributes", r)
        n = int(a["N_UNITS"]) if str(a.get("N_UNITS") or "").isdigit() else None
        yr = int(a["YR_PIS"]) if str(a.get("YR_PIS") or "").isdigit() and a["YR_PIS"] not in ("8888", "9999") else None
        st, co = str(a.get("STATE2KX") or "").zfill(2), str(a.get("CNTY2KX") or "").zfill(3)
        if st != state or not n or not yr or not (2 <= n <= 4) or not (origin - 10 <= yr <= origin - 1):
            continue
        homes[st + co] += n
    out = {g: (homes.get(g, 0) / v if v else 0.0) for g, v in new_2_4.items()}
    return out, {**meta, "projects_2_4_units_counties": len(homes), "window": [origin - 10, origin - 1]}


def rent_growth(origin: int) -> dict:
    c = pl.read_parquet(ROOT / "data/frozen/bls_cpi_ppi/bls_cpi_ppi_series.parquet").filter(
        (pl.col("series_id") == "CUUR0000SEHA") & (pl.col("period") == "M13"))
    lv = dict(zip(c["year"].to_list(), c["value"].to_list()))
    g = (lv[origin] / lv[origin - 10]) ** 0.1 - 1
    return {"series": "CUUR0000SEHA: CPI-U rent of primary residence, U.S. city average, all urban consumers, annual average (data/frozen/bls_cpi_ppi, D-296); a national series, not a state figure",
            "years": [origin - 10, origin], "growth": g, "use": "reported only; not an input (D-311: rb_rent_growth is 0 for every type)"}


def hmda_crosscheck() -> dict:
    """Cross-check only (never a model input): originated first-lien purchase loans for a principal residence on 2-4
    unit properties in PA, 2018-2024 (HMDA public data): median combined loan-to-value (column loan_to_value_ratio) and the FHA share, by year."""
    out = {}
    for y in range(2018, 2025):
        p = RAW / "cfpb_hmda_public" / f"hmda_pa_{y}_2_4_purchase.csv"
        cltv, fha, n = [], 0, 0
        with p.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("action_taken") != "1" or row.get("occupancy_type") != "1" or row.get("lien_status") != "1":
                    continue
                n += 1
                fha += row.get("loan_type") == "2"
                v = num(row.get("loan_to_value_ratio"))  # the public file names combined LTV loan_to_value_ratio
                if v is not None and v <= 150:
                    cltv.append(v)
        out[str(y)] = {"loans": n, "median_cltv": statistics.median(cltv) if cltv else None, "fha_share": fha / n if n else None}
    return {"state": "42", "years": out, "use": "cross-check of the owner-occupant financing gate (FHA 3.5% minimum cash; register fha_minimum_cash_investment); not read by the layer"}


# --------------------------------------------------------------------------------------------- rho (fix 2)

def rho_loadings() -> dict:
    """One-factor principal-axis loadings of four county inputs across all counties: log ACS median gross rent and log
    median value (ACS 2020-2024, data/processed), log BPS 1-unit valuation per unit over the fit-window years 2005-2009,
    log FHFA land value per square foot. rho_x = loading squared."""
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").filter(pl.col("summary_level") == "050")
    from pipeline.sealed import drop_sealed
    p = drop_sealed(pl.read_parquet(ROOT / "data/processed/permits_county_annual.parquet").filter(pl.col("year").is_between(2005, 2009)))
    val = p.group_by("geoid").agg((pl.col("value_1").sum() / pl.col("units_1").sum()).alias("v1"), pl.col("units_1").sum().alias("u1")).filter(pl.col("u1") >= 30)
    land = pl.read_parquet(ROOT / "data/frozen/fhfa_land/fhfa_land_county.parquet").select("geoid", (pl.col("land_value_per_acre") / 43560).alias("land"))
    d = (acs.select("geoid", "median_gross_rent_usd", "median_value_usd").join(val, on="geoid").join(land, on="geoid")
         .drop_nulls().filter((pl.col("median_gross_rent_usd") > 0) & (pl.col("median_value_usd") > 0) & (pl.col("v1") > 0) & (pl.col("land") > 0)))
    X = {k: [math.log(x) for x in d[c].to_list()] for k, c in (("rent", "median_gross_rent_usd"), ("value", "median_value_usd"), ("hard", "v1"), ("land", "land"))}
    keys = list(X)
    R = [[statistics.correlation(X[a], X[b]) for b in keys] for a in keys]
    h = [max(abs(R[i][j]) for j in range(4) if j != i) for i in range(4)]  # initial communalities
    lam = [0.0] * 4
    for _ in range(200):
        M = [[R[i][j] if i != j else h[i] for j in range(4)] for i in range(4)]
        v = [1.0] * 4
        for _ in range(200):  # power iteration for the leading eigenvector
            w = [sum(M[i][j] * v[j] for j in range(4)) for i in range(4)]
            nrm = math.sqrt(sum(x * x for x in w))
            v = [x / nrm for x in w]
        ev = sum(v[i] * sum(M[i][j] * v[j] for j in range(4)) for i in range(4))
        lam = [abs(x) * math.sqrt(ev) for x in v]
        h = [min(0.999, x * x) for x in lam]
    return {"counties": d.height, "correlations": {f"{a}~{b}": round(R[i][j], 4) for i, a in enumerate(keys) for j, b in enumerate(keys) if i < j},
            "rho": {k: round(lam[i] ** 2, 4) for i, k in enumerate(keys)},
            "method": "one-factor principal-axis fit on the cross-county correlation matrix; rho_x = loading squared (R1 fix 2)",
            "vintage": "ACS 2020-2024 and FHFA land v4.0 are later than the fit window (inputs, not permit outcomes); BPS valuation restricted to 2005-2009"}


# --------------------------------------------------------------------------------------------- build

def homes_by_county(case: dict) -> dict[str, float]:
    a = pl.read_parquet(ROOT / case["acs_dir"] / "acs5_housing.parquet").filter((pl.col("summary_level") == "050") & (pl.col("state_fips") == case["state"]))
    return dict(zip(a["geoid"].to_list(), a["housing_units"].to_list()))


def build_case(cid: str, case: dict) -> dict:
    t, meta = acs_case(case)
    rel = case["release"]
    rent, rmeta = premiums(t, "b25111", rel, meta["bands"]["rent_value"])
    value, vmeta = premiums(t, "b25107", rel, meta["bands"]["rent_value"])
    # B25127: owner and renter 2-4 unit homes in the newest bands (lines: owner 2-4 = band header + 2; renter block after)
    own_new, tot_new = {}, {}
    nb = len(meta["bands"]["b25127_newest"])
    for g, d in t["b25127"].items():
        if g == "state":
            continue
        o = sum(d.get(f"E{5 + 7 * i:03d}") or 0 for i in range(nb))
        rr = sum(d.get(f"E{48 + 7 * i:03d}") or 0 for i in range(nb))
        own_new[g], tot_new[g] = o, o + rr
    st_share = sum(own_new.values()) / sum(tot_new.values())
    oo = {g: ((tot_new[g] * own_new[g] / tot_new[g] + N0 * st_share) / (tot_new[g] + N0) if tot_new[g] else st_share) for g in tot_new}
    pr = pums_ratios(case)
    adj = {"rent_u2": product_adjustment(pr, "rent_new_u2", "rent_new_all"), "rent_u34": product_adjustment(pr, "rent_new_u34", "rent_new_all"),
           "value_attached": product_adjustment(pr, "value_new_attached", "value_new_all")}
    homes = homes_by_county(case)
    nes, nmeta = nes_ratio(case, homes)
    lih, lmeta = lihtc_share(case["state"], case["origin"], tot_new)
    counties = {}
    for g in sorted(homes):
        newp = math.exp(rent[g]["log"]) if g in rent else math.exp(rmeta["state_log_premium"])
        vsf = math.exp(value[g]["log"]) if g in value else math.exp(vmeta["state_log_premium"])
        counties[g] = {
            "rent_premium_new": newp, "rent_premium_5p": newp, "rent_premium_source": rent.get(g, {}).get("source", "state"),
            "rent_premium_u2": newp * adj["rent_u2"]["adjustment"], "rent_premium_u34": newp * adj["rent_u34"]["adjustment"],
            "value_premium_sf": vsf, "value_premium_source": value.get(g, {}).get("source", "state"),
            "value_premium_attached": vsf * adj["value_attached"]["adjustment"],
            "owner_occupied_2_4_new_share": oo.get(g, st_share), "homes_2_4_newest_bands": tot_new.get(g, 0),
            "nonemployer_ratio": nes.get(g, 1.0), "lihtc_share": lih.get(g, 0.0),
            "rent_premium_raw": math.exp(rent[g]["raw"]) if g in rent and rent[g]["raw"] is not None else None,
        }
    return {"state": case["state"], "release": rel, "acs_dollar_year": rel, "origin": case["origin"], "information_date": case["info_date"],
            "acs_bands": meta["bands"], "rent_b25111": rmeta, "value_b25107": vmeta, "owner_occupied_state_share": st_share,
            "pums": {"release": pr["release"], "year_built_field": pr["year_built_field"], "new_years": NEW_YEARS, "product_adjustments": adj,
                     "state_medians": pr["pumas"]["state"]},
            "nonemployer": nmeta, "lihtc": lmeta, "soc": soc_shares(case["state"], case["origin"]), "rhfs": rhfs_share(case["rhfs"]),
            "us_city_average_cpi_rent_growth": rent_growth(case["origin"]),
            "rent_age_gradient": rmeta["state_age_gradient"],
            "rent_floor": {"u2": adj["rent_u2"]["adjustment"], "u34": adj["rent_u34"]["adjustment"], "u5p": 1.0},
            "patient_share_search": PATIENT_SEARCH, "gc": {"year": case["gc_year"], "share": GC[case["gc_year"]]["gross_operating_surplus_share"], "note": case.get("gc_note")},
            "counties": counties}


GC: dict = {}
PATIENT_SEARCH = {
    "rule": "D-311 (i): a public file recording the builder or developer type of new 2-4 unit buildings with at least 100 sample records; otherwise (ii)",
    "searched": [
        {"source": "Survey of Construction public use file (download item 5)", "finding": "new single-family houses only (socmicro_info.pdf: houses built for sale, contractor-built, owner-built, built for rent); no 2-4 unit buildings"},
        {"source": "Rental Housing Finance Survey PUF 2015, 2021 (HOWACQ 1: purchased the land then developed)", "finding": "15 (2015) and 17 (2021) 2-4 unit properties developed by their current owner, of any age; year built of the building is recorded only for multi-building properties; under 100 records"},
        {"source": "American Housing Survey", "finding": "not downloaded; it surveys occupied homes and their occupants, not the builder type of new 2-4 unit buildings"},
        {"source": "Nonemployer Statistics and County Business Patterns (NAICS 2361)", "finding": "counts of builders, not who builds 2-4 unit buildings"}],
    "result": "(ii) used: RHFS holding-period share, labelled judgment, with the D-311 range"}


# --------------------------------------------------------------------------------------------- F5 lane P: place inputs (E-193)
# Place-level inputs for origins 2009 to 2025 (docs/F5-FUNNEL-PLAN.md section 2.2 item 4; E-193 fit and test origin).
# Only inputs: ACS 5-year place tables (identifier and value columns of ACS releases; no permit outcome). Every file is
# fetched through pipeline.http (terms basis sources.yaml census rows on www2.census.gov, robots and the AI-agent rule
# through pipeline.source_access); a refusal is final for the file and is recorded. No mirror or cache is used.

PLACE_RAW = RAW / "builder_econ_place"
PLACE_TABLES = ("b01003", "b25001", "b25024", "b25034", "b25064", "b25077", "b19013", "b19080", "b25103", "b25111", "b25107", "b25127")
SEQ_RELEASES = tuple(range(2009, 2020))  # sequence-based summary files (2020: no origin uses it; see release_for_origin)
# Releases 2009 to 2013 enter only as the earlier end of the five-year population growth (benchmark b2), so only B01003
# is fetched for them; every other release used at an origin gets every table.
GROWTH_ONLY_RELEASES = (2009, 2010, 2011, 2012, 2013)


def tables_for(rel: int) -> tuple[str, ...]:
    return ("b01003",) if rel in GROWTH_ONLY_RELEASES else PLACE_TABLES
TB_RELEASES = (2021, 2022, 2023, 2024)  # table-based summary files (national, one file per table)
ACS_SF = "https://www2.census.gov/programs-surveys/acs/summary_file/"
STATE_AB = {"01": "al", "02": "ak", "04": "az", "05": "ar", "06": "ca", "08": "co", "09": "ct", "10": "de", "11": "dc", "12": "fl",
            "13": "ga", "15": "hi", "16": "id", "17": "il", "18": "in", "19": "ia", "20": "ks", "21": "ky", "22": "la", "23": "me",
            "24": "md", "25": "ma", "26": "mi", "27": "mn", "28": "ms", "29": "mo", "30": "mt", "31": "ne", "32": "nv", "33": "nh",
            "34": "nj", "35": "nm", "36": "ny", "37": "nc", "38": "nd", "39": "oh", "40": "ok", "41": "or", "42": "pa", "44": "ri",
            "45": "sc", "46": "sd", "47": "tn", "48": "tx", "49": "ut", "50": "vt", "51": "va", "53": "wa", "54": "wv", "55": "wi", "56": "wy"}


def _listing(url: str) -> list[str]:
    import re
    from pipeline import http
    import time
    import urllib.error
    for attempt in range(6):
        try:
            with http.open_url(url, timeout=120) as r:
                text = r.read().decode("latin-1")
            break
        except urllib.error.HTTPError as e:  # 429 or 5xx: back off and retry, then give up
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(30 * (attempt + 1))
    return [h for h in re.findall(r'href="([^"?/][^"]*)"', text) if not h.startswith(("http", "mailto"))]


def _lookup_url(rel: int) -> str:
    if rel <= 2012:
        return f"{ACS_SF}{rel}/documentation/5_year/user_tools/Sequence_Number_and_Table_Number_Lookup.txt"
    return f"{ACS_SF}{rel}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt"


def _seq_numbers(path: Path, tables: tuple[str, ...]) -> dict[str, int]:
    rows = list(csv.reader(io.StringIO(path.read_text(encoding="latin-1"))))
    head = {h.strip().lower(): i for i, h in enumerate(rows[0])}
    tid = next(i for h, i in head.items() if h in ("table id", "tblid"))
    seq = next(i for h, i in head.items() if h in ("sequence number", "seq"))
    out: dict[str, int] = {}
    for r in rows[1:]:
        if len(r) > max(tid, seq) and r[tid].strip().lower() in tables and r[seq].strip().isdigit():
            out.setdefault(r[tid].strip().lower(), int(r[seq]))
    return out


def place_fetch(releases=None, log=print) -> dict:
    """Download the ACS place inputs; returns {release: {files: [...], refused: [...]}} (also written to fetch_log.json)."""
    from pipeline import bandwidth, http
    from pipeline.source_access import AccessRefused
    rec = _fetch_log()
    rels = releases or (*SEQ_RELEASES, *TB_RELEASES)

    def get(url: str, dest: Path, r: dict) -> None:
        try:
            with bandwidth.source("builder_econ_place"):
                d = http.download(url, dest, timeout_s=900)
            lm = bandwidth.validators(dest).get("last_modified")
            r["files"].append({"url": url, "path": str(dest.relative_to(ROOT)), "bytes": d["bytes"], "sha256": d["sha256"], "last_modified": lm})
        except (AccessRefused, RuntimeError, OSError) as e:  # a refusal is final for this file (no mirror, no cache)
            r["refused"].append({"url": url, "why": str(e)[:300]})
            log(f"REFUSED {url}: {e}")

    for rel in rels:
        key = str(rel)
        if rec.get(key, {}).get("complete"):
            continue
        r = {"files": [], "refused": [], "complete": False}
        base = PLACE_RAW / key
        if rel in TB_RELEASES:
            for t in tables_for(rel):
                get(f"{ACS_SF}{rel}/table-based-SF/data/5YRData/acsdt5y{rel}-{t}.dat", base / f"acsdt5y{rel}-{t}.dat", r)
        else:
            lk = base / "seq_lookup.txt"
            get(_lookup_url(rel), lk, r)
            seqs = sorted(set(_seq_numbers(lk, tables_for(rel)).values())) if lk.exists() else []
            r["sequences"] = seqs
            folders = _listing(f"{ACS_SF}{rel}/data/5_year_seq_by_state/")
            for st, ab in STATE_AB.items():
                folder = next((f for f in folders if f.rstrip("/").lower().replace(" ", "") == _state_folder(st).lower()), None)
                if folder is None:
                    r["refused"].append({"url": f"{ACS_SF}{rel}/data/5_year_seq_by_state/", "why": f"no folder for state {st}"})
                    continue
                u = f"{ACS_SF}{rel}/data/5_year_seq_by_state/{folder}All_Geographies_Not_Tracts_Block_Groups/"
                names = set(_listing(u))
                geo = next((n for n in (f"g{rel}5{ab}.csv", f"g{rel}5{ab}.txt") if n in names), None)
                for n in ([geo] if geo else []) + [f"{rel}5{ab}{s:04d}000.zip" for s in seqs]:
                    get(u + n, base / ab / n, r)
            log(f"{rel}: {len(r['files'])} files, {len(r['refused'])} refused")
        r["complete"] = True
        rec[key] = r
        base.mkdir(parents=True, exist_ok=True)
        (PLACE_RAW / f"fetch_log_{key}.json").write_text(json.dumps({key: r}, indent=1) + "\n")  # one file per release (parallel runs)
    return rec


def _fetch_log() -> dict:
    """The fetch records: the first combined log, then one file per release (later ones win)."""
    rec: dict = {}
    for f in sorted(PLACE_RAW.glob("fetch_log*.json")):
        rec.update(json.loads(f.read_text()))
    return rec


STATE_NAMES = {"01": "Alabama", "02": "Alaska", "04": "Arizona", "05": "Arkansas", "06": "California", "08": "Colorado", "09": "Connecticut",
               "10": "Delaware", "11": "DistrictOfColumbia", "12": "Florida", "13": "Georgia", "15": "Hawaii", "16": "Idaho", "17": "Illinois",
               "18": "Indiana", "19": "Iowa", "20": "Kansas", "21": "Kentucky", "22": "Louisiana", "23": "Maine", "24": "Maryland",
               "25": "Massachusetts", "26": "Michigan", "27": "Minnesota", "28": "Mississippi", "29": "Missouri", "30": "Montana", "31": "Nebraska",
               "32": "Nevada", "33": "NewHampshire", "34": "NewJersey", "35": "NewMexico", "36": "NewYork", "37": "NorthCarolina",
               "38": "NorthDakota", "39": "Ohio", "40": "Oklahoma", "41": "Oregon", "42": "Pennsylvania", "44": "RhodeIsland",
               "45": "SouthCarolina", "46": "SouthDakota", "47": "Tennessee", "48": "Texas", "49": "Utah", "50": "Vermont", "51": "Virginia",
               "53": "Washington", "54": "WestVirginia", "55": "Wisconsin", "56": "Wyoming"}


def _state_folder(st: str) -> str:
    return STATE_NAMES[st]


# --------------------------------------------------------------------------------------------- F5 lane P: place build

PLACE_OUT = ROOT / "outputs/e193"
NES_YEARS = (2012, 2014, 2016, 2018, 2020, 2022)
EC_GC = {2017: "2020-01-01", 2022: "2025-01-01"}  # Economic Census basic statistics usable from (release dates, R2-R3 record)
RHFS = {2015: (2017, 0.4269), 2021: (2023, 0.395058)}  # survey: (usable from origin, share; validation/builder_econ/r2_inputs.json)


def _last_modified(rel: int) -> str | None:
    """Latest Last-Modified among a release's fetched files (the date the files were posted; conservative)."""
    import email.utils
    log = _fetch_log()
    lms = [email.utils.parsedate_to_datetime(f["last_modified"]) for f in log.get(str(rel), {}).get("files", []) if f.get("last_modified")]
    return max(lms).date().isoformat() if lms else None


def release_for_origin(origin: int) -> int | None:
    """The latest full-table ACS 5-year release whose files were posted by 31 December of the origin year."""
    ok = [r for r in (*SEQ_RELEASES, *TB_RELEASES) if r not in GROWTH_ONLY_RELEASES and (lm := _last_modified(r)) and lm <= f"{origin}-12-31"]
    return max(ok) if ok else None


def _labels(rel: int) -> dict[str, dict[str, str]]:
    """{table: {"003": label}} from the release's own sequence lookup or table shells."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    if rel in TB_RELEASES:
        shells = PLACE_RAW / str(rel) / "table_shells.txt"
        if not shells.exists():
            shells = PLACE_RAW / "2023" / "table_shells.txt"  # 2024: the 2023 shells (same lines for these tables, checked by the band parser)
        for r in csv.reader(io.StringIO(shells.read_text(encoding="utf-8-sig")), delimiter="|"):
            if len(r) > 4 and "_" in r[3]:
                t, ln = r[3].split("_")
                out[t.lower()][ln] = r[4].strip().rstrip(":")
        return out
    rows = list(csv.reader(io.StringIO((PLACE_RAW / str(rel) / "seq_lookup.txt").read_text(encoding="latin-1"))))
    head = {h.strip().lower(): i for i, h in enumerate(rows[0])}
    tid = next(i for h, i in head.items() if h in ("table id", "tblid"))
    linec = next(i for h, i in head.items() if h in ("line number", "order"))
    titlec = next(i for h, i in head.items() if h in ("table title", "title"))
    for r in rows[1:]:
        if len(r) > titlec and r[linec].strip() not in ("", ".") and "." not in r[linec]:
            out[r[tid].strip().lower()][f"{int(float(r[linec])):03d}"] = r[titlec].strip().rstrip(":")
    return out


def _band(label: str) -> tuple[int, int | None] | None:
    import re
    lab = label.lower()
    if m := re.search(r"built (\d{4}) or later", lab):
        return int(m.group(1)), None
    if m := re.search(r"built (\d{4}) to (\d{4})", lab):
        return int(m.group(1)), int(m.group(2))
    if m := re.search(r"built (\d{4}) or earlier", lab):
        return 0, int(m.group(1))
    return None


def _acs_release(rel: int) -> dict:
    """{key: {"b25064": {"E001": v, "M001": m}, ...}} for places ("p" + 7 digits), counties ("c" + 5) and states ("s" + 2)
    of one release; cached under outputs/e193 (git-ignored; public Census figures)."""
    cache = PLACE_OUT / f"acs_{rel}.json.gz"
    if cache.exists():
        return json.loads(gzip.decompress(cache.read_bytes()))
    tabs = tables_for(rel)
    out: dict[str, dict] = defaultdict(dict)
    keyof = {"160": "p", "050": "c", "040": "s"}
    if rel in TB_RELEASES:
        for t in tabs:
            with (PLACE_RAW / str(rel) / f"acsdt5y{rel}-{t}.dat").open(encoding="latin-1") as f:
                cols = f.readline().rstrip("\r\n").split("|")
                for line in f:
                    k = keyof.get(line[:3])
                    if k is None or line[3:5] != "00":
                        continue
                    v = line.rstrip("\r\n").split("|")
                    g = v[0].split("US", 1)[1]
                    out[k + g][t] = {c.split("_", 1)[1]: num(x) for c, x in zip(cols[1:], v[1:])}
    else:
        lookup = list(csv.reader(io.StringIO((PLACE_RAW / str(rel) / "seq_lookup.txt").read_text(encoding="latin-1"))))
        head = {h.strip().lower(): i for i, h in enumerate(lookup[0])}
        tid = next(i for h, i in head.items() if h in ("table id", "tblid"))
        seqc = next(i for h, i in head.items() if h in ("sequence number", "seq"))
        linec = next(i for h, i in head.items() if h in ("line number", "order"))
        startc = next(i for h, i in head.items() if h in ("start position", "position"))
        cellc = next(i for h, i in head.items() if h.startswith("total cells in table") or h == "cells")
        info: dict[str, dict] = {}
        for r in lookup[1:]:
            if len(r) <= max(tid, seqc, startc) or r[tid].strip().lower() not in tabs:
                continue
            t = r[tid].strip().lower()
            if r[startc].strip() not in ("", "."):
                import re
                n = re.search(r"\d+", r[cellc] or "")
                info.setdefault(t, {"seq": int(r[seqc]), "start": int(r[startc]), "lines": []})
            elif r[linec].strip() not in ("", ".") and "." not in r[linec] and t in info and int(float(r[linec])) > 0:
                info[t]["lines"].append(int(float(r[linec])))
        import re
        for st, ab in STATE_AB.items():
            d = PLACE_RAW / str(rel) / ab
            geo_f = next((d / n for n in (f"g{rel}5{ab}.csv", f"g{rel}5{ab}.txt") if (d / n).exists()), None)
            if geo_f is None:
                continue
            geo: dict[str, str] = {}
            with geo_f.open(encoding="latin-1") as f:
                for line in f:
                    if geo_f.suffix == ".csv":
                        r = next(csv.reader([line]))
                        sl, comp, lr, gid = r[2], r[3], r[4], r[48] if len(r) > 48 else ""
                    else:
                        sl, comp, lr = line[8:11], line[11:13], line[13:20]
                        m = re.search(r"\d{3}00US(\d+)", line)
                        gid = m.group(0) if m else ""
                    if comp == "00" and sl in keyof and "US" in gid:
                        geo[lr.strip().lstrip("0") or "0"] = keyof[sl] + gid.split("US", 1)[1]
            for t, i in info.items():
                z = d / f"{rel}5{ab}{i['seq']:04d}000.zip"
                if not z.exists():
                    continue
                with zipfile.ZipFile(z) as zf:
                    names = {n.lower(): n for n in zf.namelist()}
                    for kind in ("e", "m"):
                        nm = names.get(f"{kind}{rel}5{ab}{i['seq']:04d}000.txt")
                        if nm is None:
                            continue
                        for r in csv.reader(io.StringIO(zf.read(nm).decode("latin-1"))):
                            key = geo.get(r[5].strip().lstrip("0") or "0")
                            if key is None:
                                continue
                            rec = out[key].setdefault(t, {})
                            for ln in i["lines"]:
                                idx = i["start"] - 1 + ln - 1
                                rec[f"{kind.upper()}{ln:03d}"] = num(r[idx]) if idx < len(r) else None
    PLACE_OUT.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(gzip.compress(json.dumps(out).encode()))
    return out


def _bands_of(labels: dict[str, str]) -> list[tuple[str, tuple[int, int | None]]]:
    """Year-built bands of a table, newest first: [(line, (from, to))]."""
    bs = [(ln, b) for ln, lab in sorted(labels.items()) if (b := _band(lab)) is not None]
    return sorted(bs, key=lambda x: -x[1][0])


def _premium_rows(rows: dict, table: str, labels: dict[str, str], rel: int) -> tuple[dict[str, tuple[float | None, float]], list[float], list[str]]:
    bands = _bands_of(labels)[:4]
    ages = [band_age(rel, lo, hi) for _, (lo, hi) in bands]
    lines = [ln for ln, _ in bands]
    out = {}
    for k, d in rows.items():
        t = d.get(table)
        if not t or not k.startswith("p"):
            continue
        allm = t.get("E001")
        meds = [t.get(f"E{ln}") for ln in lines]
        a0 = age_zero(meds, ages)
        if a0 is None or not allm:
            out[k] = (None, float("nan"))
            continue
        mm = t.get(f"M{lines[0]}")
        se = math.hypot(mm / 1.645 / meds[0] if mm else float("nan"), (t.get("M001") or 0) / 1.645 / allm)
        out[k] = (math.log(a0 / allm), se)
    return out, ages, lines


def place_build(origin: int) -> dict:
    """Place, county and state inputs of the rebuilt layer at one origin (information date 31 December of the origin)."""
    from pipeline.sealed import read_county_permits
    rel = release_for_origin(origin)
    if rel is None:
        raise SystemExit(f"origin {origin}: no full-table ACS release posted by {origin}-12-31")
    partner = rel - 5
    A, P = _acs_release(rel), _acs_release(partner)
    lab = _labels(rel)
    # ---- dollars: CPI-U all items, annual (data/frozen/bls_cpi_ppi, D-296); costs moved to the ACS dollar year rel
    c = pl.read_parquet(ROOT / "data/frozen/bls_cpi_ppi/bls_cpi_ppi_series.parquet").filter((pl.col("series_id") == "CUUR0000SA0") & (pl.col("period") == "M13"))
    cpi = dict(zip(c["year"].to_list(), c["value"].to_list()))
    # ---- county valuation per unit: BPS county annual files rel-2..rel (posted by origin), sealed county-years dropped
    years = [rel - 2, rel - 1, rel]
    assert max(years) <= origin - 1
    perm = read_county_permits().filter(pl.col("year").is_in(years))
    shrink_units = 30.0  # t1_bps_shrink_units (turbo/assumptions/t1_judgment.yaml)
    tot: dict[str, dict[str, list[float]]] = defaultdict(lambda: {t: [0.0, 0.0] for t in ("1", "2", "34", "5p")})
    st_tot: dict[str, dict[str, list[float]]] = defaultdict(lambda: {t: [0.0, 0.0] for t in ("1", "2", "34", "5p")})
    for r in perm.iter_rows(named=True):
        k = cpi[rel] / cpi[int(r["year"])]
        for t in ("1", "2", "34", "5p"):
            v, u = (r[f"value_{t}"] or 0) * k, r[f"units_{t}"] or 0
            tot[r["geoid"]][t][0] += v; tot[r["geoid"]][t][1] += u
            st_tot[r["geoid"][:2]][t][0] += v; st_tot[r["geoid"][:2]][t][1] += u
    nat = {t: sum(x[t][0] for x in st_tot.values()) / max(1, sum(x[t][1] for x in st_tot.values())) for t in ("1", "2", "34", "5p")}
    st_hard = {s: {t: (x[t][0] / x[t][1] if x[t][1] > 0 else nat[t]) for t in x} for s, x in st_tot.items()}
    land = pl.read_parquet(ROOT / "data/frozen/fhfa_land/fhfa_land_county.parquet")
    hpi = pl.read_parquet(ROOT / "data/processed/hpi_county_annual.parquet")
    hv = {(g, int(y)): v for g, y, v in hpi.select("geoid", "year", "hpi").iter_rows() if v is not None}
    area = dict(pl.read_parquet(ROOT / "data/processed/county_land_area.parquet").select("geoid", "land_sqmi").iter_rows())
    nes_y = max(y for y in NES_YEARS if y <= origin - 2) if origin - 2 >= NES_YEARS[0] else NES_YEARS[0]
    nes: dict[str, float] = {}
    with zipfile.ZipFile(RAW / "census_nonemployer_county" / f"nonemp{nes_y % 100:02d}co.zip") as z:
        with z.open(z.namelist()[0]) as fb:
            r = csv.reader(io.TextIOWrapper(fb, encoding="latin-1"))
            h = [x.strip().lower() for x in next(r)]
            si, ci, ni, ei = h.index("st"), h.index("cty"), h.index("naics"), h.index("estab")
            for row in r:
                if row[ni].strip() == "2361" and row[ci] != "000":
                    nes[row[si].zfill(2) + row[ci].zfill(3)] = float(row[ei] or 0)
    counties: dict[str, dict] = {}
    chu = {k[1:]: (d.get("b25001") or {}).get("E001") for k, d in A.items() if k.startswith("c")}
    st_nes: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for g, n in chu.items():
        if n:
            st_nes[g[:2]][0] += nes.get(g, 0.0); st_nes[g[:2]][1] += n
    land_rows = {r["geoid"]: r for r in land.iter_rows(named=True)}
    st_land = {s: statistics.median([r["land_value_per_acre"] / 43560 for g, r in land_rows.items() if g[:2] == s and r["land_value_per_acre"]] or [float("nan")]) for s in STATE_AB}
    st_lot = {s: statistics.median([r["lot_size_sqft"] for g, r in land_rows.items() if g[:2] == s and r["lot_size_sqft"]] or [float("nan")]) for s in STATE_AB}
    for g, n in chu.items():
        x = tot.get(g)
        st = g[:2]
        hp = {}
        for t in ("1", "2", "34", "5p"):
            sv = st_hard.get(st, nat)[t]
            if x and x[t][1] > 0:
                hp[t] = (x[t][0] + shrink_units * sv) / (x[t][1] + shrink_units)
            else:
                hp[t] = sv
        L = land_rows.get(g)
        a, b = hv.get((g, origin - 1)), hv.get((g, 2023))
        scale = a / b if a and b else 1.0
        dens = n / area[g] if n and area.get(g) else float("nan")
        cls = "urban" if dens >= 750 else "suburban" if dens >= 75 else "rural"
        rate = (nes.get(g, 0.0) / n * 1000) if n else float("nan")
        st_rate = st_nes[st][0] / st_nes[st][1] * 1000 if st_nes[st][1] else float("nan")
        counties[g] = {"hard": hp, "landPerSqft": ((L["land_value_per_acre"] / 43560) if L and L["land_value_per_acre"] else st_land.get(st, float("nan"))) * scale,
                       "roomLotSqft": max(5000.0, (L["lot_size_sqft"] if L and L["lot_size_sqft"] else st_lot.get(st, 5000.0))),
                       "cls": cls, "density": dens, "nesRatio": (rate / st_rate) if st_rate and math.isfinite(rate) else 1.0}
    # ---- places
    b11, b07, b27 = lab["b25111"], lab["b25107"], lab.get("b25127", {})
    rent_rows, ages, rent_lines = _premium_rows(A, "b25111", b11, rel)
    val_rows, _, _ = _premium_rows(A, "b25107", b07, rel)
    by_state = defaultdict(dict)
    for k, v in rent_rows.items():
        by_state[k[1:3]][k] = v
    rent_sh, val_sh, st_out = {}, {}, {}
    for s, rows in by_state.items():
        try:
            sh, mean, tau2 = eb_shrink(rows)
        except ZeroDivisionError:  # no usable place estimate in the state: the place keeps no premium (skipped at the stage)
            continue
        rent_sh.update(sh)
        try:
            vs, vmean, _ = eb_shrink({k: val_rows.get(k, (None, float("nan"))) for k in rows})
            val_sh.update(vs)
        except ZeroDivisionError:
            vmean = 0.0  # no value estimate in the state: premium 1 (all-stock value), recorded in states[st]["value_premium"]
        srow = (A.get("s" + s) or {}).get("b25111") or {}
        st_out[s] = {"rent_premium": math.exp(mean), "value_premium": math.exp(vmean), "tau2_rent": tau2,
                     "age_gradient": age_gradient([srow.get(f"E{ln}") for ln in rent_lines], ages)}
    # owner-occupied share of 2-4 unit homes built 2000 or later (B25127), shrunk toward the state by homes (n0 = 200)
    own_lines, all_lines = [], []
    cur_ten = cur_band = None
    for ln, labl in sorted(b27.items()):
        ll = labl.lower()
        if ll.startswith("owner occupied"):
            cur_ten = "own"
        elif ll.startswith("renter occupied"):
            cur_ten = "rent"
        elif _band(labl):
            cur_band = _band(labl)
        elif ll == "2 to 4" and cur_band and cur_band[0] >= 2000 and cur_ten:
            all_lines.append(ln)
            if cur_ten == "own":
                own_lines.append(ln)
    st_own: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    own_raw = {}
    for k, d in A.items():
        if not k.startswith("p"):
            continue
        t = d.get("b25127") or {}
        o = sum(t.get(f"E{ln}") or 0 for ln in own_lines)
        n = sum(t.get(f"E{ln}") or 0 for ln in all_lines)
        own_raw[k] = (o, n)
        st_own[k[1:3]][0] += o; st_own[k[1:3]][1] += n
    places = {}
    for k, d in A.items():
        if not k.startswith("p"):
            continue
        g = k[1:]
        E = lambda t, ln="001": (d.get(t) or {}).get(f"E{ln}")
        b24 = d.get("b25024") or {}
        b34 = d.get("b25034") or {}
        yb = sorted(b34)
        e_lines = sorted(x for x in yb if x.startswith("E") and x != "E001")
        pre1950 = ((b34.get(e_lines[-1]) or 0) + (b34.get(e_lines[-2]) or 0)) / b34["E001"] if len(e_lines) >= 2 and b34.get("E001") else None
        pre1940 = (b34.get(e_lines[-1]) or 0) / b34["E001"] if e_lines and b34.get("E001") else None
        pop, pop0 = E("b01003"), (P.get(k, {}).get("b01003") or {}).get("E001")
        so = st_own[g[:2]]
        o, n = own_raw.get(k, (0, 0))
        st_share = so[0] / so[1] if so[1] else 0.0
        own_share = (o + 200 * st_share) / (n + 200)
        sname = g[:2]
        places[g] = {"pop": pop, "pop_partner": pop0, "hu": E("b25001"), "detached": b24.get("E002"), "u2": b24.get("E004"), "u34": b24.get("E005"),
                     "pre1950": pre1950, "pre1940": pre1940, "rent": E("b25064"), "value": E("b25077"), "income": E("b19013"), "p80": E("b19080", "004"),
                     "tax": E("b25103"),
                     "rentPremium": math.exp(rent_sh[k]["log"]) if k in rent_sh else (st_out.get(sname) or {}).get("rent_premium"),
                     "valuePremium": math.exp(val_sh[k]["log"]) if k in val_sh else (st_out.get(sname) or {}).get("value_premium"),
                     "ownerUnitShareNew2_4": own_share}
    soc = json.loads((ROOT / "validation/turbo/builder_split.json").read_text())["regions"]
    socy = [str(y) for y in (origin - 3, origin - 2, origin - 1)]
    soc_out = {}
    for reg, rows in soc.items():
        rr = [rows[y] for y in socy if y in rows]
        tt = sum(x["sf_starts_thousands"] for x in rr)
        soc_out[reg] = {"contractor_built_share": sum(x["contractor_built"] for x in rr) / tt, "owner_built_share": sum(x["owner_built"] for x in rr) / tt}
    gc_year = max((y for y, d in EC_GC.items() if d <= f"{origin}-12-31"), default=2017)
    gc = json.loads((ROOT / "validation/builder_econ/r2_inputs.json").read_text())["gc"][str(gc_year)]["gross_operating_surplus_share"]
    rh = max((v for v in RHFS.values() if v[0] <= origin), default=RHFS[2015], key=lambda v: v[0])
    tr = pl.read_parquet(ROOT / "data/processed/treasury_yields_annual.parquet").filter(pl.col("year") == origin)
    out = {"origin": origin, "information_date": f"{origin}-12-31", "acs_release": rel, "acs_release_posted": _last_modified(rel),
           "growth_partner_release": partner, "dollar_year": rel, "cost_years": years, "nes_year": nes_y, "gc_year": gc_year, "gc_share": gc,
           "patient_share": rh[1], "soc_years": socy, "soc": soc_out, "treasury10y": float(tr["ust_10y_pct"][0]) / 100,
           "limits": [] + (["Economic Census 2017 basic statistics used before their release (revised-history input)"] if EC_GC[gc_year] > f"{origin}-12-31" else [])
           + (["RHFS 2015 used before its release (revised-history input)"] if rh[0] > origin else [])
           + ["FHFA land: version 4.0 (June 2024) carried to the origin by the county HPI (revised-history input before 2024)" if origin < 2024 else "FHFA land: version 4.0 (June 2024) carried by the county HPI"]
           + ["SOC regional series: Census's current revised file"],
           "states": st_out, "counties": counties, "places": places}
    PLACE_OUT.mkdir(parents=True, exist_ok=True)
    import re
    text = re.sub(r"(?<![\w\"])(NaN|-?Infinity)(?![\w\"])", "null", json.dumps(out, default=float))  # JSON has no NaN: missing is null
    (PLACE_OUT / f"place_inputs_{origin}.json").write_text(text + "\n")
    return out


# --------------------------------------------------------------------------------------------- F5 lane P: observed measure
# Coordinator ruling 4 (D-389): the pre-declared observed measure shown in place of the modelled Pencils stage until a
# tranche passes. Pennsylvania annual place rows 2021 to 2025 (already seen; allowed for this display, never an E-193
# input: pipeline/e193_place_reader.py refuses Pennsylvania). Buildings with 2 units or 3 to 4 units (imputed block).

OBS_YEARS = (2021, 2022, 2023, 2024, 2025)
OBS_LABEL = "Where small buildings were permitted in the last five years (observed, not a model estimate)"
PENCILS_DIR = ROOT / "app/public/bundles/pa/pencils"


def observed_by_municipality() -> tuple[dict[str, dict[str, int]], dict]:
    """{county subdivision geoid (10 digits): {buildings, homes}} from the PA annual place files, sealed county-years,
    sealed places and masked states dropped on identifiers first; rows with no FIPS MCD linked by BPS ID to the latest
    MCD code of that ID (as pipeline/kb_place_data.py)."""
    from pipeline.district_allocation import _sealed_places
    from pipeline.no_inspection import is_masked
    from pipeline.sealed import is_sealed
    sp = _sealed_places()
    out: dict[str, dict[str, int]] = {}
    link: dict[str, str] = {}
    stats = {"rows": 0, "dropped_on_identifiers": 0, "unlinked_buildings": 0}
    recs = []
    for y in sorted(OBS_YEARS, reverse=True):
        for rr in ("ne", "mw", "so", "we"):
            with (RAW / "census_bps_place_national" / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                mc, fc = h.index("FIPS MCD"), h.index("FIPS Place")
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip().zfill(2) != "42":
                        continue
                    county = "42" + rec[3].strip().zfill(3)
                    id6 = "42" + rec[2].strip()
                    mcd = county + rec[mc].strip().zfill(5) if rec[mc].strip().strip("0") else None
                    fp = "42" + rec[fc].strip().zfill(5) if rec[fc].strip().strip("0") else None
                    if mcd and id6 not in link:
                        link[id6] = mcd
                    recs.append((y, county, id6, mcd, fp, rec))
    for y, county, id6, mcd, fp, rec in recs:
        stats["rows"] += 1
        if county.endswith("000") or is_sealed(county, y) or (fp and fp in sp) or "state:42" in sp or is_masked("42"):
            stats["dropped_on_identifiers"] += 1
            continue
        imp = rec[-24:-12]
        b, u = int(imp[3]) + int(imp[6]), int(imp[4]) + int(imp[7])
        g = mcd or link.get(id6)
        if g is None:
            stats["unlinked_buildings"] += b
            continue
        m = out.setdefault(g, {"buildings": 0, "homes": 0})
        m["buildings"] += b
        m["homes"] += u
    return out, stats


def _round_shares(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Largest-remainder rounding: whole numbers that add to `total` exactly."""
    s = sum(shares.values())
    if total == 0 or s <= 0:
        return {k: 0 for k in shares}
    raw = {k: total * v / s for k, v in shares.items()}
    out = {k: int(math.floor(x)) for k, x in raw.items()}
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[: total - sum(out.values())]:
        out[k] += 1
    return out


def write_observed_bundles(dest: Path = PENCILS_DIR) -> dict:
    """Write pencils/index.json and pencils/<kind>/<id>.json for every area (app/schemas/pencils-*.schema.json)."""
    import polars as pl
    from pipeline.parta.blocks import rows as pl_blocks
    places = json.loads((ROOT / "app/public/bundles/pa/places/index.json").read_text())
    munis = sorted(p.stem for p in (ROOT / "app/public/bundles/pa/places/municipality").glob("*.json"))
    name = {}
    for kind in ("county", "house", "senate", "municipality"):
        for f in (ROOT / f"app/public/bundles/pa/places/{kind}").glob("*.json"):
            name[(kind, f.stem)] = json.loads(f.read_text())["geo"]["name"]
    obs, stats = observed_by_municipality()
    # block housing units by municipality part and district (2020 PL 94-171; 2026 SLD block equivalency)
    asg = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips") == "42")
    dist = {b: (l, u) for b, l, u in asg.select("block", "sldl_district", "sldu_district").iter_rows()}
    hu: dict[str, dict[tuple[str, str], int]] = defaultdict(lambda: defaultdict(int))
    muni_hu: dict[str, int] = defaultdict(int)
    for b in pl_blocks():
        l, u = dist[b["block"]]
        hu[b["cousub"]][("house", l)] += b["hu"]
        hu[b["cousub"]][("senate", u)] += b["hu"]
        muni_hu[b["cousub"]] += b["hu"]
    mset = set(munis)
    # a BPS municipality code outside the 10-digit list (a municipality in more than one county) goes to its parts by
    # their 2020 block housing units
    by_code: dict[str, list[str]] = defaultdict(list)
    for m in munis:
        by_code[m[5:]].append(m)
    part: dict[str, dict[str, int]] = {m: {"buildings": 0, "homes": 0} for m in munis}
    whole_any: dict[str, bool] = {m: False for m in munis}
    split_note: set[str] = set()
    for g, v in obs.items():
        parts = [g] if g in mset else by_code.get(g[5:], [])
        if not parts:
            stats["unlinked_buildings"] += v["buildings"]
            continue
        if len(parts) > 1 or g not in mset:
            parts = by_code[g[5:]]
            split_note.update(parts)
        sh = {p: muni_hu.get(p, 0) for p in parts}
        if not any(sh.values()):
            sh = {p: 1.0 for p in parts}
        for k in ("buildings", "homes"):
            for p, x in _round_shares(v[k], sh).items():
                part[p][k] += x
        for p in parts:
            whole_any[p] = whole_any[p] or v["buildings"] > 0
    src_tab = "Census Building Permits Survey annual place files 2021 to 2025 (data/raw/census_bps_place_national), 2-unit and 3-4-unit buildings, imputed estimates"
    areas: dict[tuple[str, str], dict] = {}

    def put(kind: str, aid: str, nm: str, b: int, h: int, anyn: int, tot: int) -> None:
        areas[(kind, aid)] = {"schema_version": "f5-pencils-1", "kind": kind, "id": aid, "name": nm,
                              "observed": {"buildings": b, "homes": h, "places_with_any": anyn, "places_total": tot,
                                           "source": f"pencils/{kind}/{aid}.json#/observed: {src_tab}"}}
    for m in munis:
        put("municipality", m, name[("municipality", m)], part[m]["buildings"], part[m]["homes"], int(whole_any[m]), 1)
    counties = sorted({m[:5] for m in munis})
    for c in counties:
        ms = [m for m in munis if m[:5] == c]
        put("county", c, name[("county", c)], sum(part[m]["buildings"] for m in ms), sum(part[m]["homes"] for m in ms), sum(whole_any[m] for m in ms), len(ms))
    for kind, n in (("house", 203), ("senate", 50)):
        tot: dict[str, dict[str, int]] = defaultdict(lambda: {"buildings": 0, "homes": 0})
        members: dict[str, set[str]] = defaultdict(set)
        for m in munis:
            sh = {d: x for (k, d), x in hu.get(m, {}).items() if k == kind and x > 0}
            for d in sh:
                members[d].add(m)
            for k in ("buildings", "homes"):
                for d, x in _round_shares(part[m][k], sh).items():
                    tot[d][k] += x
        for i in range(1, n + 1):
            d = f"{i:03d}"
            label = f"State {'House' if kind == 'house' else 'Senate'} District {i}"
            put(kind, d, label, tot[d]["buildings"], tot[d]["homes"], sum(whole_any[m] for m in members[d]), max(1, len(members[d])))
    put("state", "42", "Pennsylvania", sum(part[m]["buildings"] for m in munis), sum(part[m]["homes"] for m in munis), sum(whole_any.values()), len(munis))
    index = {"schema_version": "f5-pencils-1", "fixture": False, "status": "not_passed", "registration": "E-193", "tranche": None,
             "pass_record": None,
             "observed": {"label": OBS_LABEL, "first_year": OBS_YEARS[0], "last_year": OBS_YEARS[-1],
                          "source": f"pencils/index.json#/observed: {src_tab}; districts: municipalities shared out by 2020 block housing units (PL 94-171, 2026 block equivalency files); built by pipeline/builder_econ_inputs.py observed"}}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    for (kind, aid), rec in areas.items():
        (dest / kind).mkdir(exist_ok=True)
        (dest / kind / f"{aid}.json").write_text(json.dumps(rec, indent=1) + "\n")
    st = areas[("state", "42")]["observed"]
    summary = {"years": list(OBS_YEARS), "state": st, "areas": {k: sum(1 for a in areas if a[0] == k) for k in ("state", "county", "house", "senate", "municipality")},
               "county_parts_split": sorted(split_note), "stats": stats, "places_index_geographies": places["geographies"],
               "checks": {"counties_add_to_state": sum(areas[("county", c)]["observed"]["buildings"] for c in counties) == st["buildings"],
                          "house_add_to_state": sum(areas[("house", f"{i:03d}")]["observed"]["buildings"] for i in range(1, 204)) == st["buildings"],
                          "senate_add_to_state": sum(areas[("senate", f"{i:03d}")]["observed"]["buildings"] for i in range(1, 51)) == st["buildings"]}}
    out = ROOT / "validation/builder_econ/e193/observed_measure_pa.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main() -> int:
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "place-build":
        for o in sys.argv[2:]:
            r = place_build(int(o))
            print(f"origin {o}: release {r['acs_release']} (posted {r['acs_release_posted']}), {len(r['places'])} places, {len(r['counties'])} counties")
        return 0
    if len(sys.argv) > 1 and sys.argv[1] == "observed":
        print(json.dumps(write_observed_bundles(), indent=1)[:2000])
        return 0
    if len(sys.argv) > 1 and sys.argv[1] == "place-fetch":
        place_fetch([int(x) for x in sys.argv[2:]] or None)
        return 0
    GC.update(gc_share())
    out = {"what": "Derived inputs of the rebuilt builder layer (next version) for its development origins; docs/BUILDER-ECONOMICS-R1.md sections 1-2",
           "made_by": "pipeline/builder_econ_inputs.py", "rho": rho_loadings(), "gc": GC, "hmda_crosscheck": hmda_crosscheck(),
           "cases": {cid: build_case(cid, c) for cid, c in CASES.items()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
