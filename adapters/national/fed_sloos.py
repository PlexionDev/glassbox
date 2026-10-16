"""Federal Reserve Senior Loan Officer Opinion Survey (SLOOS) — lending standards for construction lending.

What:   Net percentage of domestic banks tightening standards on commercial real estate loans, as one series
        1990–present: the survey's commercial real estate series (SUBLPDRCS_N.Q, 1990–2013) spliced with its
        successor for construction and land development purposes (SUBLPDRCSC_N.Q, from 2013 Q4). Quarterly values
        and calendar-year averages.
Why:    The baseline's credit channel (E-044): when banks tighten standards on construction lending, fewer homes get
        permitted (2007–2010). The survey is the longest consistent public measure of lending standards.
Input:  FRB_SLOOS_xml.zip from the Federal Reserve Board (keyless), XML file SLOOS_data.xml.
Output: table `credit_tightening_annual`: year, tightening_net_pct (calendar-year mean of quarterly values),
        quarters, series (which survey series the year comes from), partial_year.
Source: https://www.federalreserve.gov/data/sloos.htm (Board of Governors of the Federal Reserve System; public
        information that may be copied and distributed, per the Board's website policies).
Note:   Offline runs read the committed tidy extract (`FIXTURE_FILES`) instead of the zip.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import polars as pl

TABLE = "credit_tightening_annual"
ZIP = "FRB_SLOOS_xml.zip"
EXTRACT = "sloos_credit_tightening_extract.csv"
FIXTURE_FILES = [EXTRACT]
OLD, NEW = "SUBLPDRCS_N.Q", "SUBLPDRCSC_N.Q"


def files(source: dict) -> list[tuple[str, str]]:
    return [(source["url"], ZIP)]


def quarterly(xml: str) -> pl.DataFrame:
    rows = []
    for name in (OLD, NEW):
        m = re.search(rf'<kf:Series [^>]*SERIES_NAME="{re.escape(name)}"[^>]*>(.*?)</kf:Series>', xml, re.S)
        if not m:
            raise ValueError(f"SLOOS series {name} not found")
        for v, d in re.findall(r'OBS_VALUE="([^"]+)" TIME_PERIOD="([^"]+)"', m.group(1)):
            if v not in ("", "NA", "ND"):
                rows.append({"date": d, "series": name, "value": float(v)})
    q = pl.DataFrame(rows).with_columns(pl.col("date").str.to_date())
    # Splice: the successor series from its first quarter on, the older series before it.
    first_new = q.filter(pl.col("series") == NEW)["date"].min()
    return q.filter((pl.col("series") == NEW) | (pl.col("date") < first_new)).sort("date")


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    if (raw_dir / ZIP).exists():
        with zipfile.ZipFile(raw_dir / ZIP) as z:
            xml = z.read(next(n for n in z.namelist() if n.endswith("_data.xml"))).decode("utf-8", errors="ignore")
        q = quarterly(xml)
    else:
        q = pl.read_csv(raw_dir / EXTRACT, try_parse_dates=True)
    return (q.group_by(year=pl.col("date").dt.year().cast(pl.Int32))
            .agg(tightening_net_pct=pl.col("value").mean().round(2), quarters=pl.len(), series=pl.col("series").last())
            .with_columns(partial_year=pl.col("quarters") < 4).sort("year"))


def extract(raw_dir: Path) -> str:
    """Tidy quarterly CSV for the offline fixture."""
    with zipfile.ZipFile(raw_dir / ZIP) as z:
        xml = z.read(next(n for n in z.namelist() if n.endswith("_data.xml"))).decode("utf-8", errors="ignore")
    buf = io.StringIO()
    quarterly(xml).write_csv(buf)
    return buf.getvalue()
