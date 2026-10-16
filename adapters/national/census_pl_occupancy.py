"""Census decennial Redistricting Data (PL 94-171) — housing occupancy status, by county.

What:   Housing units, occupied units and vacant units for every county, from the
        2010 and 2020 censuses.
Why:    Vacancy and housing-stock counts at two census dates, for every state, as
        a base for the decennial back-test and for county vacancy context.
Input:  Keyless state bulk files on www2.census.gov, one zip per state and year:
        - 2010: <State>/<st>2010.pl.zip: fixed-width geographic header
          `<st>geo2010.pl` plus comma-delimited segment files. Table H1
          "Occupancy Status" is the last three cells of segment 2
          (`<st>000022010.pl`), after P3 (71 cells) and P4 (73 cells); layout from
          `<st>2010.pl.prd.packinglist.txt` inside the zip (h1 = 2:3).
        - 2020: <State>/<st>2020.pl.zip: pipe-delimited geographic header
          `<st>geo2020.pl` plus segment files; H1 is again the last three cells
          of segment 2 (`<st>000022020.pl`).
        The three cells are: total housing units, occupied, vacant. County rows are
        summary level 050, geographic component 00 (the whole county).
Output: table `decennial_occupancy_county`: geoid (5-digit county FIPS),
        state_fips, year (2010 or 2020), housing_units, occupied, vacant.
Source: https://www2.census.gov/census_2010/01-Redistricting_File--PL_94-171/ and
        https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/
        (U.S. Census Bureau; public domain, 17 U.S.C. 105).
Config: fetch.states: USPS abbreviations to download (default: 50 states and DC).
Note:   Offline runs read the committed tidy extract (`FIXTURE_FILES`) instead
        of the zips. Geographic headers carry Spanish place names, so they are
        decoded as latin-1. Puerto Rico is not included.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "decennial_occupancy_county"
BASE_2010 = "https://www2.census.gov/census_2010/01-Redistricting_File--PL_94-171/"
BASE_2020 = "https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/"
EXTRACT = "decennial_occupancy_county_extract.csv"  # committed fixture: the tidy output for PA, NH and RI
FIXTURE_FILES = [EXTRACT]

FOLDERS = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District_of_Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New_Hampshire", "NJ": "New_Jersey", "NM": "New_Mexico",
    "NY": "New_York", "NC": "North_Carolina", "ND": "North_Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode_Island", "SC": "South_Carolina", "SD": "South_Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West_Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
SEGMENT_FIELDS = 152  # 5 identifier fields + 147 table cells; H1 is the last three


def _states(source: dict) -> list[str]:
    states = [s.upper() for s in source.get("fetch", {}).get("states", list(FOLDERS))]
    unknown = [s for s in states if s not in FOLDERS]
    if unknown:
        raise ValueError(f"unknown state abbreviation(s): {unknown}")
    return states


def _zip_name(st: str, year: int) -> str:
    return f"{st.lower()}{year}.pl.zip"


def files(source: dict) -> list[tuple[str, str]]:
    out = []
    for st in _states(source):
        out.append((f"{BASE_2010}{FOLDERS[st]}/{_zip_name(st, 2010)}", _zip_name(st, 2010)))
        out.append((f"{BASE_2020}{FOLDERS[st]}/{_zip_name(st, 2020)}", _zip_name(st, 2020)))
    return out


def _county_rows(z: zipfile.ZipFile, st: str, year: int) -> dict[str, str]:
    """LOGRECNO -> 5-digit county GEOID for summary level 050, geographic component 00."""
    out = {}
    with z.open(f"{st}geo{year}.pl") as f:
        for raw in f:
            line = raw.decode("latin-1")
            if year == 2010:
                if line[8:11] == "050" and line[11:13] == "00":
                    out[line[18:25]] = line[27:29] + line[29:32]
            else:
                p = line.split("|")
                if p[2] == "050" and p[4] == "00":
                    out[p[7]] = p[8][-5:]  # GEOID "0500000US42003" -> "42003"
    return out


def _parse(zip_path: Path, st: str, year: int) -> list[dict]:
    sep = "," if year == 2010 else "|"
    rows = []
    with zipfile.ZipFile(zip_path) as z:
        counties = _county_rows(z, st, year)
        with z.open(f"{st}00002{year}.pl") as f:
            for raw in f:
                p = raw.decode("latin-1").rstrip("\r\n").split(sep)
                geoid = counties.get(p[4])
                if geoid is None:
                    continue
                if len(p) != SEGMENT_FIELDS:
                    raise ValueError(f"{geoid} {year}: segment 2 has {len(p)} fields, expected {SEGMENT_FIELDS}")
                total, occupied, vacant = (int(v) for v in p[-3:])
                if total != occupied + vacant:
                    raise ValueError(f"{geoid} {year}: table layout check failed (total != occupied + vacant)")
                rows.append({"geoid": geoid, "state_fips": geoid[:2], "year": year,
                             "housing_units": total, "occupied": occupied, "vacant": vacant})
    if not rows:
        raise ValueError(f"{zip_path.name}: no county rows found")
    return rows


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows = []
    zips = [(st.lower(), y, raw_dir / _zip_name(st, y)) for st in _states(source) for y in (2010, 2020)]
    if any(p.exists() for _, _, p in zips):
        for st, year, path in zips:
            rows += _parse(path, st, year)
        df = pl.DataFrame(rows, schema={"geoid": pl.Utf8, "state_fips": pl.Utf8, "year": pl.Int32,
                                        "housing_units": pl.Int64, "occupied": pl.Int64, "vacant": pl.Int64})
    else:
        df = pl.read_csv(raw_dir / EXTRACT, schema_overrides={
            "geoid": pl.Utf8, "state_fips": pl.Utf8, "year": pl.Int32,
            "housing_units": pl.Int64, "occupied": pl.Int64, "vacant": pl.Int64})
    return df.select("geoid", "state_fips", "year", "housing_units", "occupied", "vacant").sort("geoid", "year")
