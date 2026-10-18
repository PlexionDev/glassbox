"""OMB metropolitan statistical area delineations (CBSA to county), AS PUBLISHED in each vintage, for E-120.

What:   For each delineation vintage, the counties that belong to a Metropolitan Statistical Area and its CBSA code.
        Micropolitan areas and counties outside any CBSA are NOT listed: E-120 treats them as non-metro (each state's
        remainder group). Vintages and the OMB bulletin month (when the grouping became public):
          2005-12 (Bulletin 06-01), 2006-12 (07-01), 2007-11 (08-01), 2008-11 (09-01), 2009-12 (10-02),
          2013-02 (13-01), 2015-07 (15-01), 2017-08 (17-01), 2018-09 (18-04), 2023-07 (23-01).
Why:    E-120 (D-154, metro-first baseline structure): a back-test origin may only use a delineation published by the
        end of its origin year (real-time rule, Paul's cycle rules), and the production run uses the latest one.
Input:  2005-2009: the Census Bureau's text list "Metropolitan Statistical Areas and Components" (list4.txt;
        fixed columns: CBSA code 1-5, division code 9-13, county FIPS 17-21; area and division title lines carry no
        county FIPS). 2013 onward: the Population Estimates Program's CBSA totals file of the vintage that uses the
        delineation (cbsa-est{V}-alldata.csv: CBSA, STCOU, LSAD), because the Census List 1 files of 2013-2018 are
        legacy .xls workbooks that the pinned dependencies cannot read; the CSVs list the same CBSA-county pairs.
        Estimates vintage used per delineation: Feb 2013 -> V2013, Jul 2015 -> V2015, Aug 2017 -> V2017,
        Sep 2018 -> V2018, Jul 2023 -> V2023 (each vintage's documentation names its delineation).
Output: {vintage: {county_geoid: cbsa_code}} for metropolitan counties only (no table in data/processed).
Source: https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/ and
        https://www2.census.gov/programs-surveys/popest/datasets/ (U.S. Census Bureau; public domain, 17 U.S.C. 105).
"""

from __future__ import annotations

import csv
from pathlib import Path

BASE_DELIN = "https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/"
BASE_POP = "https://www2.census.gov/programs-surveys/popest/datasets/"
# vintage label -> (OMB bulletin year, month, kind, url, local file name)
VINTAGES: dict[str, tuple[int, int, str, str, str]] = {
    "2005-12": (2005, 12, "list4", f"{BASE_DELIN}2005/historical-delineation-files/list4.txt", "list4_2005.txt"),
    "2006-12": (2006, 12, "list4", f"{BASE_DELIN}2006/historical-delineation-files/list4.txt", "list4_2006.txt"),
    "2007-11": (2007, 11, "list4", f"{BASE_DELIN}2007/historical-delineation-files/list4.txt", "list4_2007.txt"),
    "2008-11": (2008, 11, "list4", f"{BASE_DELIN}2008/historical-delineation-files/list4.txt", "list4_2008.txt"),
    "2009-12": (2009, 12, "list4", f"{BASE_DELIN}2009/historical-delineation-files/list4.txt", "list4_2009.txt"),
    "2013-02": (2013, 2, "popest", f"{BASE_POP}2010-2013/metro/totals/cbsa-est2013-alldata.csv", "cbsa-est2013-alldata.csv"),
    "2015-07": (2015, 7, "popest", f"{BASE_POP}2010-2015/metro/totals/cbsa-est2015-alldata.csv", "cbsa-est2015-alldata.csv"),
    "2017-08": (2017, 8, "popest", f"{BASE_POP}2010-2017/metro/totals/cbsa-est2017-alldata.csv", "cbsa-est2017-alldata.csv"),
    "2018-09": (2018, 9, "popest", f"{BASE_POP}2010-2018/metro/totals/cbsa-est2018-alldata.csv", "cbsa-est2018-alldata.csv"),
    "2023-07": (2023, 7, "popest", f"{BASE_POP}2020-2023/metro/totals/cbsa-est2023-alldata.csv", "cbsa-est2023-alldata.csv"),
}

def vintage_for_origin(origin: int) -> str:
    """The latest vintage whose OMB bulletin was out by December 31 of the origin year (real-time rule)."""
    ok = [v for v, (y, _m, *_r) in VINTAGES.items() if y <= origin]
    if not ok:
        raise ValueError(f"origin {origin}: no delineation vintage published by then (first: 2005-12)")
    return max(ok)


def parse_list4(text: str) -> dict[str, str]:
    """Counties of a 2003-2009 list4.txt (metropolitan areas only): fixed columns, county FIPS in columns 17-21."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        if len(line) >= 21 and line[:5].isdigit() and line[16:21].isdigit() and line[5:16].strip(" 0123456789") == "":
            cbsa, county = line[:5], line[16:21]
            if county in out and out[county] != cbsa:
                raise ValueError(f"county {county} in two metro areas ({out[county]}, {cbsa})")
            out[county] = cbsa
    return out


def parse_popest(path: Path) -> dict[str, str]:
    """Metropolitan counties of a cbsa-est{V}-alldata.csv (rows with STCOU set and a metropolitan CBSA)."""
    out: dict[str, str] = {}
    metro: set[str] = set()
    with path.open(encoding="latin-1", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if not (r.get("STCOU") or "").strip() and (r.get("LSAD") or "").strip() == "Metropolitan Statistical Area":
            metro.add(r["CBSA"].strip())
    for r in rows:
        st, cb = (r.get("STCOU") or "").strip(), (r.get("CBSA") or "").strip()
        if st and cb in metro:
            st = st.zfill(5)  # some files drop the leading zero of state codes 01-09
            if len(st) != 5 or not st.isdigit():
                raise ValueError(f"{path.name}: bad STCOU {st!r}")
            if st in out and out[st] != cb:
                raise ValueError(f"{path.name}: county {st} in two metro areas")
            out[st] = cb
    return out


def parse(vintage: str, path: Path) -> dict[str, str]:
    kind = VINTAGES[vintage][2]
    if kind == "list4":
        return parse_list4(path.read_text(encoding="latin-1"))
    return parse_popest(path)
