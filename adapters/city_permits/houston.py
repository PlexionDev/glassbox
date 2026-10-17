"""City of Houston — Residential Building Permits by Month (city summary, not permit-level) (W2, D-107).

What:   The city's own monthly counts of single-family and multi-family building permits applied for, 2004 on, from
        one spreadsheet on data.houstontx.gov. It is a summary: no permit-level record, no ADU or conversion field.
Why:    Houston's 2013 lot-size retrocast (houston_lot_size_2013) is scored on Census BPS units in 1-unit buildings;
        the city's own single-family count is an independent check on that outcome. Houston publishes no open
        permit-level dataset on its portal (checked 2026-10-17).
Source: data.houstontx.gov dataset residential-building-permits. Licence: Open Data Commons Attribution License
        (ODC-BY 1.0), from the dataset metadata; attribution: City of Houston.
Limits: permits APPLIED FOR, not issued; multi-family is a permit count with no units; each single-family permit is
        taken as one home. Rows carry status "other" (an application) and granularity monthly_summary.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import polars as pl

from adapters.city_permits import canonical

CITY = {"id": "houston", "name": "Houston city", "state": "48", "place_fips": "4835000", "county_fips": "48201",
        "source_id": "city_permits_houston_summary", "summary_only": True,
        "file_years": (2004, 9999)}  # one spreadsheet holding every year: the gate covers them all
URL = ("https://data.houstontx.gov/dataset/525772a1-0b4b-4d55-9b43-4d3b589fe1b7/resource/"
       "c9cef716-4d81-4dac-9b05-d19acddf159f/download/summary_residential_permits.xlsx")
FILENAME = "houston_summary_residential_permits.xlsx"


def _resolve(url: str) -> str:
    """The portal answers with a redirect to a pre-signed storage URL written with an explicit ':443'; the signature
    covers the bare host name, so the port is dropped before downloading (otherwise HTTP 403)."""
    import urllib.error
    import urllib.request

    from pipeline.http import user_agent

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, headers={"User-Agent": user_agent()}), timeout=60):
            return url
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") or ""
        if e.code in (301, 302, 303, 307, 308) and loc:
            if not loc.startswith("https://s3.amazonaws.com"):
                raise RuntimeError(f"houston summary: unexpected redirect target {loc.split('?')[0]}") from e
            return loc.replace("amazonaws.com:443/", "amazonaws.com/")
        raise


def fetch(raw_dir: Path, y0: int, y1: int) -> list[Path]:
    from pipeline.http import download
    p = raw_dir / FILENAME
    download(_resolve(URL), p)
    return [p]


def clean(raw_dir: Path, y0: int, y1: int) -> pl.DataFrame:
    import openpyxl
    wb = openpyxl.load_workbook(raw_dir / FILENAME, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(h).strip() for h in next(it)]
    if header[:4] != ["Year", "Month", "Single Family", "Multi-Family"]:
        raise ValueError(f"houston summary: unexpected header {header}")
    rows = []
    for rec in it:
        if rec[0] is None or not (y0 <= int(rec[0]) <= y1):
            continue
        d = dt.date(int(rec[0]), int(rec[1]), 1)
        sf, mf = int(rec[2] or 0), int(rec[3] or 0)
        base = {"issue_date": d, "work_class": "new_building", "adu_type": "none", "status": "other", "granularity": "monthly_summary"}
        rows.append({**base, "permit_type": "single-family (applied for)", "structure": "1", "units_added": sf, "permits": sf})
        rows.append({**base, "permit_type": "multi-family (applied for)", "structure": "unknown", "units_added": 0, "permits": mf})
    return canonical(rows, CITY)
