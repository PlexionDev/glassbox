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


def main() -> int:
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
