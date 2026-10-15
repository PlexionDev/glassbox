"""Census Building Permits Survey (BPS) — county annual files.

What:   Housing units authorized by building permits, by county and year.
Why:    Glassbox's outcome measure (CLAUDE.md §4.1) and the history the
        baseline forecast is fitted to.
Input:  co{YYYY}a.txt — comma-separated, two header rows then a blank row;
        per county: buildings / units / value for 1, 2, 3–4 and 5+ unit
        structures (imputed totals), then the same four groups "reported only".
Output: table `permits_county_annual`, one row per county-year.
Source: https://www2.census.gov/econ/bps/County/ (public domain).
"""

from __future__ import annotations

import csv
from pathlib import Path

import polars as pl

TABLE = "permits_county_annual"
BASE_URL = "https://www2.census.gov/econ/bps/County/"
GROUPS = ["1", "2", "34", "5p"]  # structure sizes, in file order


def files(source: dict) -> list[tuple[str, str]]:
    first, last = source["fetch"]["years"]
    return [(f"{BASE_URL}co{y}a.txt", f"co{y}a.txt") for y in range(first, last + 1)]


def parse_file(path: Path) -> list[dict]:
    rows = []
    with path.open(newline="", encoding="latin-1") as f:
        for rec in csv.reader(f):
            # Data rows start with the 4-digit survey year; headers and blanks don't.
            if len(rec) < 18 or not rec[0].strip().isdigit():
                continue
            row = {
                "year": int(rec[0]),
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
    paths = [raw_dir / name for _, name in files(source) if (raw_dir / name).exists()]
    if not paths:
        raise FileNotFoundError(f"no BPS files in {raw_dir}")
    df = pl.DataFrame([r for p in paths for r in parse_file(p)])
    return (
        df.with_columns(
            units_total=pl.sum_horizontal(f"units_{g}" for g in GROUPS),
            value_total=pl.sum_horizontal(f"value_{g}" for g in GROUPS),
        )
        .with_columns(pl.col("year").cast(pl.Int32))
        .sort("geoid", "year")
    )
