"""Census County Business Patterns — county establishment counts for new-housing builders, AS PUBLISHED each year.

What:   Number of establishments per county in NAICS 236115 (new single-family housing construction, general
        contractors), 236116 (new multifamily housing construction, general contractors) and 236117 (new housing
        for-sale builders), from one CBP county file (cbp{yy}co.zip) per data year.
Why:    E-070 (Stage F, the single market-signals test): does growth in a county's residential builders add to the
        baseline out of sample? Each back-test origin may use only the CBP year public on its information date.
Input:  cbp{yy}co.txt inside cbp{yy}co.zip: fipstate, fipscty, naics, est (layouts differ by year in the other
        columns; only these four are read).
Output: table `cbp_builders_county_asof` (never written to data/processed; E-070 writes it under outputs/):
        year, geoid (5-digit), naics, est. Cells with est < MIN_EST are dropped in every year: from CBP 2017 on the
        Census Bureau no longer publishes county x industry cells with fewer than 3 establishments, so applying the
        same threshold to earlier years keeps the series comparable.
Source: https://www2.census.gov/programs-surveys/cbp/datasets/{Y}/cbp{yy}co.zip (U.S. Census Bureau, County Business
        Patterns; public domain, 17 U.S.C. 105; keyless bulk download, no API). Release dates in RELEASE, from Census
        press releases where found and otherwise the file's posting date (an upper bound on the release date).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "cbp_builders_county_asof"
BASE = "https://www2.census.gov/programs-surveys/cbp/datasets/"
NAICS = ("236115", "236116", "236117")
MIN_EST = 3
YEARS = tuple(range(2005, 2024))
# (year, month) each data year was public by. Press releases: 2009 cb11-119 (30 Jun 2011); 2010 cb12-115
# (26 Jun 2012); 2011 30 Apr 2013; 2012 26 Jun 2014; 2017 CB19-TPS.52 (21 Nov 2019); 2018 CB20-TPS.36 (25 Jun 2020);
# 2020 CB22-TPS.42 (28 Apr 2022); 2021 CB23-TPS.47 (27 Apr 2023); 2022 CB24-TPS.64 (27 Jun 2024); 2023 (26 Jun 2025).
# 2008: press release cb10-114 (summer 2010; cited by beSpacific on 3 Aug 2010), so August 2010 as the bound.
# 2014 Apr 2016, 2015 May 2017 (posting date 9 May 2017), 2016 19 Apr 2018 (posting date), 2019 22 Apr 2021 (posting).
# Base years 2005-2007 and 2013 (no release date found): bounded by the next documented release, since the annual
# series is released in order (2005-2007 by CBP 2008's August 2010 bound; 2013 by CBP 2014's April 2016 release).
RELEASE = {2005: (2010, 8), 2006: (2010, 8), 2007: (2010, 8), 2013: (2016, 4), 2008: (2010, 8), 2009: (2011, 6), 2010: (2012, 6), 2011: (2013, 4), 2012: (2014, 6), 2014: (2016, 4),
           2015: (2017, 5), 2016: (2018, 4), 2017: (2019, 11), 2018: (2020, 6), 2019: (2021, 4), 2020: (2022, 4),
           2021: (2023, 4), 2022: (2024, 6), 2023: (2025, 6)}


def files(source: dict) -> list[tuple[str, str]]:
    y = int(source["fetch"]["year"])
    if y not in YEARS:
        raise ValueError(f"CBP {y}: not in {YEARS[0]}-{YEARS[-1]}")
    yy = f"{y % 100:02d}"
    return [(f"{BASE}{y}/cbp{yy}co.zip", f"cbp{yy}co.zip")]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    y = int(source["fetch"]["year"])
    (_, name), = files(source)
    with zipfile.ZipFile(raw_dir / name) as z:
        members = [m for m in z.namelist() if m.lower().endswith(".txt")]
        if len(members) != 1:
            raise ValueError(f"{name}: expected one .txt member, found {members}")
        data = z.read(members[0])
    df = pl.read_csv(io.BytesIO(data), infer_schema=False, encoding="utf8-lossy", columns=["fipstate", "fipscty", "naics", "est"])
    out = (df.filter(pl.col("naics").is_in(NAICS))
           .select(pl.lit(y, dtype=pl.Int32).alias("year"),
                   (pl.col("fipstate").str.zfill(2) + pl.col("fipscty").str.zfill(3)).alias("geoid"),
                   pl.col("naics"), pl.col("est").cast(pl.Int64))
           .filter((pl.col("est") >= MIN_EST) & ~pl.col("geoid").str.ends_with("999"))  # 999 = statewide, no county
           .sort("geoid", "naics"))
    if out.height == 0:
        raise ValueError(f"{name}: no rows for {NAICS}")
    return out
