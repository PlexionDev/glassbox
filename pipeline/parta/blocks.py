"""Part A 2020 Census blocks for Pennsylvania (E-185; D-319): the proxy overlay unit.

What:   From the 2020 PL 94-171 file already acquired (sources.yaml census_pl_occupancy, pa2020.pl.zip): every PA block's
        GEOID, county, county subdivision, block group, land area, population, housing units and internal point.
        Registration §2 steps 4 and 8: in proxy mode a block counts by its internal point, weighted by its housing.
Output: outputs/parta/blocks_pa.csv (git-ignored; public-domain Census counts, no lot or person record).
Usage:  uv run --frozen python -m pipeline.parta.blocks
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PL = ROOT / "data/raw/census_pl_occupancy/pa2020.pl.zip"
OUT = ROOT / "outputs/parta/blocks_pa.csv"
# 2020 PL geographic header, zero-based positions (pipe-delimited, 97 fields).
SUMLEV, GEOCODE, COUNTY, COUSUB, TRACT, BLKGRP, AREALAND, POP100, HU100, LAT, LON = 2, 9, 14, 17, 32, 33, 84, 90, 91, 92, 93
FIELDS = ("block", "county", "cousub", "bg", "aland_m2", "pop", "hu", "lat", "lon")


def rows(path: Path = PL, st: str = "42", usps: str = "pa"):
    """Every 2020 block of the state's PL file (Pennsylvania by default; New Hampshire for its observed Pencils measure)."""
    with zipfile.ZipFile(path) as z, io.TextIOWrapper(z.open(f"{usps}geo2020.pl"), encoding="latin-1", newline="") as f:
        for line in f:
            p = line.rstrip("\r\n").split("|")
            if p[SUMLEV] != "750":
                continue
            st_co = st + p[COUNTY]
            yield {"block": p[GEOCODE], "county": st_co, "cousub": st_co + p[COUSUB], "bg": st_co + p[TRACT] + p[BLKGRP],
                   "aland_m2": int(p[AREALAND]), "pop": int(p[POP100]), "hu": int(p[HU100]), "lat": float(p[LAT]), "lon": float(p[LON])}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows():
            w.writerow(r)
            n += 1
    print(f"{OUT.relative_to(ROOT)}: {n} blocks")


if __name__ == "__main__":
    main()
