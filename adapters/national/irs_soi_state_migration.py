"""IRS Statistics of Income migration data — state net domestic migration by filing-year pair, AS PUBLISHED.

What:   For each filing-year pair (A-1, A) from 2011-2012 on, each state's inflow and outflow of personal exemptions
        (n2, which approximate people) from and to other states (the sum of its state-to-state rows; the total rows are not used, as their labels and coverage vary by year), and
        net domestic migration = inflow - outflow. Read from the stateinflow/stateoutflow CSVs inside the year's
        migration zip ({yy}{yy}migrationdata.zip), the same release as the county-to-county files: summing the
        county-to-county files would count moves between counties of one state, so the state files are the state
        aggregate of the county-to-county series.
Why:    E-122 (D-156): a second, independent-release measure of the domestic part of net migration, as a cross-check
        on the Census estimates (whose domestic component is itself built mostly from IRS returns). Not an input to
        the candidate.
As-of:  IRS does not revise a released year and posts no first-release date. File dates inside a zip usually precede
        the web posting, so they are a LOWER bound on the release; a pair counts as public only from the 1st of the month
        six months after the latest file date inside its zip (margin chosen before any IRS-based figure was looked at
        again; cross-check only, never an input). Pairs before 2011-2012 are Excel 97 (.xls) only; no permissive .xls reader is in the
        locked dependencies, so they are not read (documented exclusion).
Source: https://www.irs.gov/pub/irs-soi/{yy}{yy}migrationdata.zip (IRS SOI Tax Stats, Migration Data; U.S. Government
        work, public domain, 17 U.S.C. 105; keyless).
        The 2017-2018 zip lacks its outflow file; the loose stateoutflow1718.csv of the same release is read.
Output: table `irs_state_migration` (outputs/e122/ only): pair (e.g. "1213"), filing_year (A), state (2-digit),
        inflow_exemptions, outflow_exemptions, net_domestic.
"""

from __future__ import annotations

import datetime as dt
import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "irs_state_migration"
BASE = "https://www.irs.gov/pub/irs-soi/"
# The 2017-2018 zip has no stateoutflow1718.csv; the loose CSV posted beside it is used (dated by the zip).
LOOSE = {"1718": ["stateoutflow1718.csv"]}
PAIRS = tuple(f"{a % 100:02d}{(a + 1) % 100:02d}" for a in range(2011, 2020))  # 1112 ... 1920


def filing_year(pair: str) -> int:
    return 2000 + int(pair[2:])


def files(pair: str) -> list[tuple[str, str]]:
    if pair not in PAIRS:
        raise ValueError(f"pair {pair}: not read (CSV pairs: {PAIRS})")
    out = [(f"{BASE}{pair}migrationdata.zip", f"{pair}migrationdata.zip")]
    if pair in LOOSE:  # the zip lacks this member; the same release's loose CSV is read instead
        out += [(f"{BASE}{name}", name) for name in LOOSE[pair]]
    return out


MARGIN_MONTHS = 6


def public_date(zip_path: Path) -> dt.date:
    with zipfile.ZipFile(zip_path) as z:
        y, m, *_ = max(i.date_time for i in z.infolist())
    k = y * 12 + (m - 1) + 1 + MARGIN_MONTHS
    return dt.date(k // 12, k % 12 + 1, 1)


def _member(z: zipfile.ZipFile, name: str) -> bytes:
    hits = [i for i in z.namelist() if i.rsplit("/", 1)[-1].lower() == name]
    if len(hits) != 1:
        raise ValueError(f"{name}: {len(hits)} members in zip")
    return z.read(hits[0])


def clean(raw_dir: Path, pair: str) -> pl.DataFrame:
    name = files(pair)[0][1]
    def read(member: str) -> pl.DataFrame:
        if member in LOOSE.get(pair, []):
            return pl.read_csv(raw_dir / member, infer_schema=False, encoding="utf8-lossy")
        with zipfile.ZipFile(raw_dir / name) as z:
            return pl.read_csv(io.BytesIO(_member(z, member)), infer_schema=False, encoding="utf8-lossy")
    inf, out = read(f"stateinflow{pair}.csv"), read(f"stateoutflow{pair}.csv")
    inf.columns = [c.lower() for c in inf.columns]
    out.columns = [c.lower() for c in out.columns]
    fips = lambda c: pl.col(c).str.zfill(2)
    real = lambda c: fips(c).cast(pl.Int32) <= 56  # states and DC; 57-98 are foreign and total rows
    # interstate flows only: sum the state-to-state rows (other state -> this state), never the total rows, whose
    # labels and coverage vary by year (some years add a "Same State" county-mover row coded 97)
    i = (inf.filter(real("y1_statefips") & real("y2_statefips") & (fips("y1_statefips") != fips("y2_statefips")))
         .group_by(fips("y2_statefips").alias("state")).agg(pl.col("n2").cast(pl.Int64).sum().alias("inflow_exemptions")))
    o = (out.filter(real("y1_statefips") & real("y2_statefips") & (fips("y1_statefips") != fips("y2_statefips")))
         .group_by(fips("y1_statefips").alias("state")).agg(pl.col("n2").cast(pl.Int64).sum().alias("outflow_exemptions")))
    df = i.join(o, on="state", how="full", coalesce=True).fill_null(0).filter(pl.col("state").cast(pl.Int32) <= 56)
    if df.height < 51:
        raise ValueError(f"pair {pair}: {df.height} states")
    return (df.with_columns(pl.lit(pair).alias("pair"), pl.lit(filing_year(pair), dtype=pl.Int32).alias("filing_year"),
                            (pl.col("inflow_exemptions") - pl.col("outflow_exemptions")).alias("net_domestic"))
            .select("pair", "filing_year", "state", "inflow_exemptions", "outflow_exemptions", "net_domestic").sort("state"))
