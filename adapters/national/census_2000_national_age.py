"""Census 2000 — national householders and population by age (D-246, the market balance's upper-end headship rates).

What:   For the United States as a whole, householders (occupied housing units, owner + renter) by age of householder
        and population by age, in the eight householder age bands of Census 2000 H16 (15-24 through 85 and over, 55-64 as one band), from Census 2000.
Why:    The Five Lenses market balance (option D, D-246) takes households per person by age at national rates as its
        reference: current (ACS 2020-2024) rates give the lower end of the gap, and 2000 rates, from a less
        constrained year, give the upper end.
Input:  Keyless national bulk files of Census 2000 Summary File 1 on www2.census.gov (0Final_National):
        - usgeo_uf1.zip: fixed-width geographic header; the national record is summary level 010 (columns 9-11),
          geographic component 00 (12-13), logical record number in columns 19-25;
        - us00002_uf1.zip: segment 02 (tables P6-P18), which holds P12 "Sex by Age" (49 cells);
        - us00037_uf1.zip: segment 37 (tables H1-H20), which holds H16 "Tenure by Age of Householder" (19 cells:
          eight householder age bands, 55-64 being one band in 2000).
        Segments per the Census 2000 SF1 README (0README_SF1.txt). Each table is located in its segment by its
        published national total (P12: 281,421,906 persons; H16: 105,480,101 occupied units) and its structure
        (male + female and owner + renter totals equal their bands and the grand total); the parse fails unless
        exactly one block matches.
Output: table `census_2000_national_age`: one row per age band ('15_24', '25_34', '35_44', '45_54', '55_64', '65_74',
        '75_84', '85_plus'): householders, population.
Source: https://www2.census.gov/census_2000/datasets/Summary_File_1/0Final_National/ (U.S. Census Bureau; public
        domain, 17 U.S.C. 105).
Note:   Offline runs read the committed tidy extract (`FIXTURE_FILES`) instead of the zips.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "census_2000_national_age"
BASE = "https://www2.census.gov/census_2000/datasets/Summary_File_1/0Final_National/"
ZIPS = {"geo": "usgeo_uf1.zip", "p12": "us00002_uf1.zip", "h16": "us00037_uf1.zip"}
EXTRACT = "census_2000_national_age_extract.csv"
FIXTURE_FILES = [EXTRACT]
TOTAL_POP, TOTAL_OCC = 281_421_906, 105_480_101  # Census 2000 published national totals (P1, H3 occupied)
BANDS = ["15_24", "25_34", "35_44", "45_54", "55_64", "65_74", "75_84", "85_plus"]  # H16's eight bands (2000: 55-64 is one band)
# P12 cells, as offsets from each sex total (1-23): under 5, 5-9, 10-14, 15-17, 18-19, 20, 21, 22-24, 25-29, 30-34,
# 35-39, 40-44, 45-49, 50-54, 55-59, 60-61, 62-64, 65-66, 67-69, 70-74, 75-79, 80-84, 85+.
P12_BAND = {"15_24": [4, 5, 6, 7, 8], "25_34": [9, 10], "35_44": [11, 12], "45_54": [13, 14], "55_64": [15, 16, 17],
            "65_74": [18, 19, 20], "75_84": [21, 22], "85_plus": [23]}


def files(source: dict) -> list[tuple[str, str]]:
    return [(BASE + z, z) for z in ZIPS.values()]


def _member(z: zipfile.ZipFile) -> str:
    names = [n for n in z.namelist() if not n.endswith("/")]
    if len(names) != 1:
        raise ValueError(f"expected one file in the zip, found {names}")
    return names[0]


def _national_logrecno(geo_zip: Path) -> str:
    with zipfile.ZipFile(geo_zip) as z, z.open(_member(z)) as f:
        hits = [line[18:25].decode("latin-1") for line in f if line[8:11] == b"010" and line[11:13] == b"00"]
    if len(hits) != 1:
        raise ValueError(f"expected one national record (summary level 010, component 00), found {len(hits)}")
    return hits[0]


def _record(seg_zip: Path, logrecno: str) -> list[int]:
    with zipfile.ZipFile(seg_zip) as z, z.open(_member(z)) as f:
        for line in f:
            parts = line.decode("latin-1").rstrip("\r\n").split(",")
            if parts[4] == logrecno:
                return [int(x) if x.lstrip("-").isdigit() else -1 for x in parts[5:]]
    raise ValueError(f"logical record {logrecno} not found in {seg_zip.name}")


def find_p12(v: list[int]) -> int:
    hits = [i for i in range(len(v) - 48) if v[i] == TOTAL_POP and v[i + 1] + v[i + 25] == v[i]
            and v[i + 1] == sum(v[i + 2:i + 25]) and v[i + 25] == sum(v[i + 26:i + 49])]
    if len(hits) != 1:
        raise ValueError(f"P12 (sex by age): {len(hits)} matching blocks in segment 02")
    return hits[0]


def find_h16(v: list[int]) -> int:
    # 19 cells: total, owner total, 8 owner bands, renter total, 8 renter bands.
    hits = [i for i in range(len(v) - 18) if v[i] == TOTAL_OCC and v[i + 1] + v[i + 10] == v[i]
            and v[i + 1] == sum(v[i + 2:i + 10]) and v[i + 10] == sum(v[i + 11:i + 19])]
    if len(hits) != 1:
        raise ValueError(f"H16 (tenure by age of householder): {len(hits)} matching blocks in segment 37")
    return hits[0]


def parse(geo_zip: Path, p_zip: Path, h_zip: Path) -> list[dict]:
    rec = _national_logrecno(geo_zip)
    p = _record(p_zip, rec)
    h = _record(h_zip, rec)
    i, j = find_p12(p), find_h16(h)
    rows = []
    for k, band in enumerate(BANDS):
        pop = sum(p[i + 1 + c] + p[i + 25 + c] for c in P12_BAND[band])
        hh = h[j + 2 + k] + h[j + 11 + k]
        rows.append({"age_band": band, "householders": hh, "population": pop})
    if sum(r["householders"] for r in rows) != TOTAL_OCC:
        raise ValueError("H16 bands do not sum to the occupied total")
    return rows


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    schema = {"age_band": pl.Utf8, "householders": pl.Int64, "population": pl.Int64}
    paths = [raw_dir / z for z in ZIPS.values()]
    if all(p.exists() for p in paths):
        df = pl.DataFrame(parse(*paths), schema=schema)
    else:
        df = pl.read_csv(raw_dir / EXTRACT, schema_overrides=schema)
    return df.select("age_band", "householders", "population")
