"""Census Building Permits Survey (BPS) — county annual files.

What:   Housing units authorized by building permits, by county and year.
Why:    Glassbox's outcome measure (CLAUDE.md §4.1) and the history the
        baseline forecast is fitted to.
Input:  co{YYYY}a.txt — comma-separated, two header rows then a blank row;
        per county: buildings / units / value for 1, 2, 3–4 and 5+ unit
        structures (imputed totals), then the same four groups "reported only".
Output: table `permits_county_annual`, one row per county-year.
Source: https://www2.census.gov/econ/bps/County/ (public domain).

Connecticut: the county files carry CT under the 8 old counties (09001–09015)
        for 2000–2022 and under the 9 planning regions (09110–09190) from 2023,
        so no CT geography is continuous. For every year where CT appears under
        old counties, those rows are dropped and rebuilt from the town-level
        place files ne{YYYY}a.txt (https://www2.census.gov/econ/bps/Place/Northeast%20Region/),
        summing each town into its planning region with the Census Bureau's
        published crosswalk ct_cou_to_cousub_crosswalk.txt
        (https://www2.census.gov/geo/docs/reference/ct_change/). Regions
        published by BPS (2023 on) are kept as published. A town is matched by,
        in order: the place file's FIPS MCD code (2007 on; boroughs carry their
        parent town's code), else the BPS place ID looked up in the files that
        have the code (2000–2006 files have no MCD column; a few place names are
        misspelled there, the ID is not). Rows with permits that cannot be
        placed raise an error. Checked: 2007–2022 town sums equal the
        old-county totals exactly; 2023–2025 town sums equal BPS's region rows.
"""

from __future__ import annotations

import csv
from pathlib import Path

import polars as pl

TABLE = "permits_county_annual"
BASE_URL = "https://www2.census.gov/econ/bps/County/"
GROUPS = ["1", "2", "34", "5p"]  # structure sizes, in file order
PLACE_URL = "https://www2.census.gov/econ/bps/Place/Northeast%20Region/"
CROSSWALK_URL = "https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.txt"
CROSSWALK = "ct_cou_to_cousub_crosswalk.txt"
CT = "09"
MEASURES = [f"{m}_{g}" for g in GROUPS for m in ("bldgs", "units", "value")]  # file order


def files(source: dict) -> list[tuple[str, str]]:
    first, last = source["fetch"]["years"]
    out = [(f"{BASE_URL}co{y}a.txt", f"co{y}a.txt") for y in range(first, last + 1)]
    out += [(f"{PLACE_URL}ne{y}a.txt", f"ne{y}a.txt") for y in range(first, last + 1)]
    return out + [(CROSSWALK_URL, CROSSWALK)]


def parse_crosswalk(path: Path) -> dict[str, tuple[str, str]]:
    """COUSUBFP -> (planning-region GEOID, region name). Drops the 'not defined' water rows."""
    out = {}
    with path.open(encoding="utf-8-sig") as f:
        next(f)  # header (its field names span lines)
        for ln in f:
            c = ln.rstrip("\r\n").split("|")
            if len(c) > 8 and c[5] != "00000":
                out[c[5]] = (CT + c[3], c[4].strip())
    return out


def parse_place_file(path: Path) -> list[dict]:
    """Connecticut rows of a Northeast place file. Layout differs by year, so the FIPS MCD column
    is found from the header; the 12 imputed measures are the 12 fields before the 12 'reported only'."""
    with path.open(newline="", encoding="latin-1") as f:
        recs = list(csv.reader(f))
    mcd_col = recs[0].index("FIPS MCD") if "FIPS MCD" in recs[0] else None
    rows = []
    for rec in recs:
        if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip() != CT:
            continue
        row = {"year": int(rec[0]), "place_id": rec[2].strip(), "name": rec[-25].strip(),
               "mcd": rec[mcd_col].strip() if mcd_col is not None else ""}
        row.update(zip(MEASURES, (int(x) for x in rec[-24:-12])))
        rows.append(row)
    return rows


def ct_regions(place_rows: dict[int, list[dict]], crosswalk: dict) -> list[dict]:
    """Sum Connecticut place rows into planning regions, year by year."""
    # BPS place ID -> MCD code, from the years that have one (IDs are stable; 2000–2006 files lack the code).
    id_to_mcd = {r["place_id"]: r["mcd"] for y in sorted(place_rows) for r in place_rows[y]
                 if r["mcd"] not in ("", "9999", "99999", "00000")}
    out = []
    for year, rows in sorted(place_rows.items()):
        sums: dict[str, dict] = {}
        for r in rows:
            mcd = r["mcd"] if r["mcd"] in crosswalk else id_to_mcd.get(r["place_id"], "")
            if mcd not in crosswalk:
                if sum(r[f"units_{g}"] for g in GROUPS) or sum(r[f"value_{g}"] for g in GROUPS):
                    raise ValueError(f"CT {year}: cannot place {r['name']!r} (ID {r['place_id']}) in a planning region")
                continue  # no permits and no way to place it
            region, rname = crosswalk[mcd]
            acc = sums.setdefault(region, {"year": year, "state_fips": CT, "geoid": region, "county_name": rname,
                                           **dict.fromkeys(MEASURES, 0)})
            for m in MEASURES:
                acc[m] += r[m]
        out += sums.values()
    return out


def parse_file(path: Path) -> list[dict]:
    rows = []
    with path.open(newline="", encoding="latin-1") as f:
        for rec in csv.reader(f):
            # Data rows start with the 4-digit survey year; headers and blanks don't.
            if len(rec) < 18 or not rec[0].strip().isdigit():
                continue
            row = {
                # 1990s files carry a survey date like "9099" (two-digit year + "99"); later ones the year.
                "year": int(rec[0]) if 1900 <= int(rec[0]) <= 2100 else 1900 + int(rec[0]) // 100,
                "state_fips": rec[1].strip().zfill(2),
                "geoid": rec[1].strip().zfill(2) + rec[2].strip().zfill(3),
                "county_name": rec[5].strip(),
            }
            for i, g in enumerate(GROUPS):
                bldgs, units, value = rec[6 + 3 * i: 9 + 3 * i]
                row[f"bldgs_{g}"] = int(bldgs)
                row[f"units_{g}"] = int(units)
                row[f"value_{g}"] = int(value)
            rows.append(row)
    return rows


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    # Fixtures cover fewer years than a live run, so parse whichever files are present.
    paths = [raw_dir / name for _, name in files(source) if name.startswith("co") and (raw_dir / name).exists()]
    if not paths:
        raise FileNotFoundError(f"no BPS files in {raw_dir}")
    rows = [r for p in paths for r in parse_file(p)]
    # Connecticut: replace old-county rows (county code < 100) with town sums by planning region.
    old_ct_years = {r["year"] for r in rows if r["state_fips"] == CT and int(r["geoid"][2:]) < 100}
    if old_ct_years:
        place_rows = {y: parse_place_file(raw_dir / f"ne{y}a.txt") for y in sorted(old_ct_years)}
        if (raw_dir / CROSSWALK).exists() and all(place_rows.values()):
            rows = [r for r in rows if not (r["state_fips"] == CT and r["year"] in old_ct_years)]
            rows += ct_regions(place_rows, parse_crosswalk(raw_dir / CROSSWALK))
        else:
            raise FileNotFoundError(f"Connecticut place files or crosswalk missing in {raw_dir}")
    df = pl.DataFrame(rows)
    return (
        df.with_columns(
            units_total=pl.sum_horizontal(f"units_{g}" for g in GROUPS),
            value_total=pl.sum_horizontal(f"value_{g}" for g in GROUPS),
        )
        .with_columns(pl.col("year").cast(pl.Int32))
        .sort("geoid", "year")
    )
