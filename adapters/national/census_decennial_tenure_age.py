"""Census decennial — occupied housing units by tenure and age of householder, by county.

What:   Owner- and renter-occupied housing units by age of householder for every
        county in the chosen states, from the 2010 and 2020 censuses.
Why:    The back-test of housing releases (D-044 follow-on): owners aged 65-74 in
        2010 are compared with owners aged 75-84 in 2020 to measure how many
        older-owner homes were released over ten years, using ten-year bands
        that line up between the two counts.
Input:  Keyless state bulk files on www2.census.gov, one pair per state:
        - 2010 Summary File 1: <State>/<st>2010.sf1.zip (about 450 MB for
          Pennsylvania): fixed-width geographic header `<st>geo2010.sf1` plus
          comma-delimited segment files; table H17 "Tenure by Age of
          Householder" is cells 120-140 of segment 44 (found with the
          `<st>2010.sf1.prd.packinglist.txt` inside the zip).
        - 2020 Demographic and Housing Characteristics File (DHC):
          <State>/<st>2020.dhc.zip: pipe-delimited geographic header
          `<st>geo2020.dhc` plus segment files; the same table is numbered H13
          (2020 DHC table matrix crosswalk H13 = 2010 H17) and is cells 103-123
          of segment 2. Layout from `2020-dhc-table-matrix.xlsx` and
          `geoheader-2020-dhc-state.xlsx` in the DHC technical documentation.
        The 21 cells are: total, owner occupied, owner x 9 age bands, renter
        occupied, renter x 9 age bands. County rows are summary level 050,
        geographic component 00 (the whole county).
Output: table `decennial_tenure_by_age`, one row per county x year x tenure x
        age band: geoid (5-digit county), year (2010 or 2020), tenure
        ('owner_occupied' or 'renter_occupied'), age_band ('15_24', '25_34',
        '35_44', '45_54', '55_59', '60_64', '65_74', '75_84', '85_plus'),
        households (occupied housing units).
Source: https://www2.census.gov/census_2010/04-Summary_File_1/ and
        https://www2.census.gov/programs-surveys/decennial/2020/data/demographic-and-housing-characteristics-file/
        (U.S. Census Bureau; public domain, 17 U.S.C. 105).
Config: fetch.states: USPS abbreviations to download (default PA and NH).
Note:   Offline runs read the committed tidy extract (`FIXTURE_FILES`) instead
        of the zips.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "decennial_tenure_by_age"
BASE_2010 = "https://www2.census.gov/census_2010/04-Summary_File_1/"
BASE_2020 = "https://www2.census.gov/programs-surveys/decennial/2020/data/demographic-and-housing-characteristics-file/"
EXTRACT = "decennial_tenure_by_age_extract.csv"  # committed fixture: the tidy output for PA and NH
FIXTURE_FILES = [EXTRACT]
DEFAULT_STATES = ["PA", "NH"]

# Table cell positions (1-based): (segment, first cell). Cell 1 is the total, 2 owner total, 3-11 owner
# bands, 12 renter total, 13-21 renter bands.
CELLS = {2010: (44, 120), 2020: (2, 103)}
BANDS = ["15_24", "25_34", "35_44", "45_54", "55_59", "60_64", "65_74", "75_84", "85_plus"]
NCELLS = 21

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


def _states(source: dict) -> list[str]:
    states = [s.upper() for s in source.get("fetch", {}).get("states", DEFAULT_STATES)]
    unknown = [s for s in states if s not in FOLDERS]
    if unknown:
        raise ValueError(f"unknown state abbreviation(s): {unknown}")
    return states


def _zip_name(st: str, year: int) -> str:
    return f"{st.lower()}{year}.sf1.zip" if year == 2010 else f"{st.lower()}{year}.dhc.zip"


def files(source: dict) -> list[tuple[str, str]]:
    out = []
    for st in _states(source):
        out.append((f"{BASE_2010}{FOLDERS[st]}/{_zip_name(st, 2010)}", _zip_name(st, 2010)))
        out.append((f"{BASE_2020}{FOLDERS[st]}/{_zip_name(st, 2020)}", _zip_name(st, 2020)))
    return out


def _county_rows(z: zipfile.ZipFile, st: str, year: int) -> dict[str, str]:
    """LOGRECNO -> 5-digit county GEOID for summary level 050, geographic component 00."""
    out = {}
    if year == 2010:
        with z.open(f"{st}geo2010.sf1") as f:
            for raw in f:
                line = raw.decode("latin-1")
                if line[8:11] == "050" and line[11:13] == "00":
                    out[line[18:25]] = line[27:29] + line[29:32]
    else:
        with z.open(f"{st}geo2020.dhc") as f:
            for raw in f:
                p = raw.decode("latin-1").split("|")
                if p[2] == "050" and p[4] == "00":
                    out[p[7]] = p[8][-5:]  # GEOID "0500000US42003" -> "42003"
    return out


def _parse(zip_path: Path, st: str, year: int) -> list[dict]:
    seg, first = CELLS[year]
    seg_name = f"{st}{seg:05d}{year}.sf1" if year == 2010 else f"{st}{seg:05d}{year}.dhc"
    sep = "," if year == 2010 else "|"
    rows = []
    with zipfile.ZipFile(zip_path) as z:
        counties = _county_rows(z, st, year)
        with z.open(seg_name) as f:
            for raw in f:
                p = raw.decode("latin-1").rstrip("\r\n").split(sep)
                geoid = counties.get(p[4])
                if geoid is None:
                    continue
                cells = [int(v) for v in p[4 + first : 4 + first + NCELLS]]
                if len(cells) != NCELLS or cells[0] != cells[1] + cells[11]:
                    raise ValueError(f"{geoid} {year}: table layout check failed (total != owner + renter)")
                for tenure, start in (("owner_occupied", 2), ("renter_occupied", 12)):
                    for band, n in zip(BANDS, cells[start : start + 9]):
                        rows.append({"geoid": geoid, "year": year, "tenure": tenure, "age_band": band, "households": n})
    if not rows:
        raise ValueError(f"{zip_path.name}: no county rows found")
    return rows


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows = []
    zips = [(st.lower(), y, raw_dir / _zip_name(st, y)) for st in _states(source) for y in (2010, 2020)]
    if any(p.exists() for _, _, p in zips):
        for st, year, path in zips:
            rows += _parse(path, st, year)
        df = pl.DataFrame(rows, schema={"geoid": pl.Utf8, "year": pl.Int32, "tenure": pl.Utf8, "age_band": pl.Utf8, "households": pl.Int64})
    else:
        df = pl.read_csv(raw_dir / EXTRACT, schema_overrides={"geoid": pl.Utf8, "year": pl.Int32, "households": pl.Int64})
    return df.select("geoid", "year", "tenure", "age_band", "households").sort("geoid", "year", "tenure", "age_band")
