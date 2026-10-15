"""BLS Producer Price Index — inputs to new residential construction.

What:   Annual averages of the PPI for net inputs to new residential
        construction (all, single-family, multifamily); Dec 2014 = 100.
Why:    Escalates construction costs over time and supports the "costs vs home
        values" economic condition (baseline v1). These index input prices
        (materials, energy, services) and exclude labor, so they are used for
        changes over time, not cost levels.
Input:  JSON from the official BLS Public Data API v1 (keyless; at most 10
        years per request, 25 requests a day), fetched by POST in windows.
Output: table `ppi_residential_inputs_annual`, one row per year.
Source: https://www.bls.gov/ppi/ (public domain).
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

TABLE = "ppi_residential_inputs_annual"
API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
SERIES = {
    "WPUIP231100": "ppi_res_inputs_all",
    "WPUIP231110": "ppi_res_inputs_single_family",
    "WPUIP231120": "ppi_res_inputs_multifamily",
}
WINDOW_YEARS = 10  # API v1 limit per request


def _windows(source: dict) -> list[tuple[int, int]]:
    first, last = source["fetch"]["years"]
    return [(y, min(y + WINDOW_YEARS - 1, last)) for y in range(first, last + 1, WINDOW_YEARS)]


def requests(source: dict) -> list[tuple[str, str, dict]]:
    return [(API, f"bls_ppi_{a}_{b}.json", {"seriesid": list(SERIES), "startyear": str(a), "endyear": str(b)})
            for a, b in _windows(source)]


def files(source: dict) -> list[tuple[str, str]]:
    return [(url, name) for url, name, _ in requests(source)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows = []
    for _, name in files(source):
        path = raw_dir / name
        if not path.exists():
            continue  # fixtures may cover fewer windows
        payload = json.loads(path.read_text())
        if payload.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError(f"{name}: BLS API returned {payload.get('status')}: {payload.get('message')}")
        for series in payload["Results"]["series"]:
            col = SERIES[series["seriesID"]]
            for obs in series["data"]:
                if obs["period"].startswith("M") and obs["period"] != "M13" and obs["value"] not in ("-", ""):
                    rows.append({"series": col, "year": int(obs["year"]), "month": int(obs["period"][1:]), "value": float(obs["value"])})
    if not rows:
        raise FileNotFoundError(f"no BLS PPI files in {raw_dir}")
    monthly = pl.DataFrame(rows).unique(["series", "year", "month"]).sort("series", "year", "month")
    annual = (
        monthly.group_by("year", "series", maintain_order=True)
        .agg(pl.col("value").mean())
        .pivot(on="series", index="year", values="value", aggregate_function="first")
    )
    months = monthly.group_by("year", maintain_order=True).agg(months=pl.col("month").n_unique())
    # Fixed column order so the output file is byte-identical between runs.
    return (
        annual.join(months, on="year")
        .select("year", *SERIES.values(), "months")
        # A year with fewer than 12 months is a partial average.
        .with_columns(pl.col("year").cast(pl.Int32), partial_year=pl.col("months") < 12)
        .sort("year")
    )
