"""California HCD Annual Progress Reports — ADU building permits by county and year (aggregates only).

What:   Accessory dwelling units given building permits, summed by county and
        report year, counting only permits issued in the report year.
Why:    Calibrates σ, the spread of project returns (D-051): across California
        counties, how strongly ADU rates follow local rents and costs.
Input:  An aggregate SQL query to the data.ca.gov CKAN datastore (keyless).
        The underlying table holds parcel numbers and addresses; this adapter
        never requests a record — only county × year sums.
Output: table `ca_adu_county_year`, one row per county and year.
Source: HCD, Housing Element APR data by jurisdiction and year (Table A2).
Terms:  data.ca.gov lists "No restrictions on public use" and no license;
        written confirmation requested from HCD.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "ca_adu_county_year"
RESOURCE = "fe505d9b-8c36-42ba-ba30-08bc4f34e022"
SQL = (
    f'SELECT "CNTY_NAME" county, "YEAR" yr, SUM("NO_BUILDING_PERMITS") adu_permits FROM "{RESOURCE}" '
    "WHERE \"UNIT_CAT\"='ADU' AND LEFT(\"BP_ISSUE_DT1\"::text,4)=\"YEAR\"::text GROUP BY 1,2 ORDER BY 1,2"
)
FILENAME = "hcd_apr_adu_county_year.json"


def files(source: dict) -> list[tuple[str, str]]:
    return [(f"https://data.ca.gov/api/3/action/datastore_search_sql?{urlencode({'sql': SQL})}", FILENAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    payload = json.loads((raw_dir / FILENAME).read_text())
    if not payload.get("success"):
        raise ValueError(f"data.ca.gov query failed: {payload.get('error')}")
    rows = [{"county_name": r["county"], "year": int(r["yr"]), "adu_permits": int(r["adu_permits"] or 0)}
            for r in payload["result"]["records"] if r["county"]]
    return pl.DataFrame(rows, schema_overrides={"year": pl.Int32}).sort("county_name", "year")
