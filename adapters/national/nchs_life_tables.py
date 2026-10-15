"""NCHS life tables — U.S. State Life Tables 2022 and U.S. Life Tables 2024.

What:   Period life tables by single year of age 0-100 (100 = 100 and over) for
        each of the 50 states and DC (2022) and for the United States (2024),
        for the total population, males and females.
Why:    Mortality is the largest reason an older owner's home comes up for
        sale: the probability of dying within the year at each age sets how
        many owners remain, state by state.
Input:  State workbooks {ST}1.xlsx (total), {ST}2.xlsx (male), {ST}3.xlsx
        (female), NVSR 74-12; U.S. workbooks Table01.xlsx (total), Table02.xlsx
        (male), Table03.xlsx (female), NVSR 75-05. Each has one sheet; age rows
        carry qx, lx, dx, Lx, Tx, ex in columns B-G.
Output: table `life_tables_state`, one row per area x sex x age: state_fips
        ('00' = United States), sex ('T' | 'M' | 'F'), age (0-100), qx
        (probability of dying within the year), lx (survivors of 100,000
        births), ex (remaining life expectancy, years), table_year (2022 for
        states, 2024 for the U.S.). qx at age 100 is 1 by construction.
Source: National Center for Health Statistics, National Vital Statistics System
        — https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/NVSR/
        (public domain; CDC asks that NCHS be cited).
"""

from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import polars as pl

TABLE = "life_tables_state"
BASE = "https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/NVSR/"
STATE_DIR, STATE_YEAR = "74-12/", 2022
US_DIR, US_YEAR = "75-05/", 2024
SEXES = ("T", "M", "F")  # file suffix 1, 2, 3 (state) or Table01-03 (U.S.)
STATES = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11",
    "FL": "12", "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21",
    "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30",
    "NE": "31", "NV": "32", "NH": "33", "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39",
    "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49",
    "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55", "WY": "56",
}


def _state_name(abbr: str, i: int) -> str:
    return f"{abbr}{i}.xlsx"


def _us_name(i: int) -> str:
    return f"Table{i:02d}.xlsx"


def files(source: dict) -> list[tuple[str, str]]:
    out = [(BASE + STATE_DIR + _state_name(st, i), _state_name(st, i)) for st in STATES for i in (1, 2, 3)]
    out += [(BASE + US_DIR + _us_name(i), _us_name(i)) for i in (1, 2, 3)]
    return out


def read_table(path: Path) -> list[tuple[int, float, float, float]]:
    """(age, qx, lx, ex) for each age row; the label is '0-1' ... '99-100', then '100 and over'."""
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = []
    for r in ws.iter_rows(values_only=True):
        m = re.match(r"^(\d+)(?:\s*[-–]\s*\d+|\s+and\s+(?:over|older))$", str(r[0] or "").strip())
        if m:
            rows.append((int(m.group(1)), float(r[1]), float(r[2]), float(r[6])))
    return rows


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    records = []
    areas = [(abbr, fips, _state_name, STATE_YEAR) for abbr, fips in STATES.items()] + [("US", "00", None, US_YEAR)]
    for abbr, fips, namer, year in areas:
        for i, sex in enumerate(SEXES, start=1):
            path = raw_dir / (namer(abbr, i) if namer else _us_name(i))
            if not path.exists():
                continue  # fixtures hold only a few states
            for age, qx, lx, ex in read_table(path):
                records.append((fips, sex, age, qx, lx, ex, year))
    df = pl.DataFrame(records, schema=["state_fips", "sex", "age", "qx", "lx", "ex", "table_year"], orient="row")
    return df.sort("state_fips", "sex", "age")
