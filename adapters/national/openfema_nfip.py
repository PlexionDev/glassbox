"""FEMA OpenFEMA NFIP policies — county flood-insurance cost aggregates.

What:   For each county, occupancy class (single family, 2-4 units, 5+ units) and
        flood-zone group (V, A, X): the number of National Flood Insurance
        Program policies in force-year terms effective in a 12-month window, the
        median amount the policyholder pays, the mean Risk Rating 2.0 full-risk
        premium, and total paid per $1,000 of building coverage.
Why:    Flood insurance is a recurring operating cost in a rental pro forma and
        varies by an order of magnitude between zones (D-0xx hazard costs).
Input:  OpenFEMA v3 `NfipPolicies` API pages (JSON, 10,000 rows each, keyless),
        one request series per state (or per listed county), `$select` limited
        to six fields; plus the OpenFEMA data-set record for the data-as-of date.
        A pre-aggregated file (`aggregated.json`, or the "aggregated" member of
        nfip_dataset.json) replaces the pages; the committed fixtures use it
        because they never hold policy-level rows.
Output: table `flood_insurance_county`, columns geoid ('SS000' = state row),
        occupancy ('sf' | '2_4' | '5plus'), zone_group ('V' | 'A' | 'X'),
        n_policies, median_policy_cost, mean_full_risk_premium,
        cost_per_1k_coverage, data_as_of, window_start, window_end.
        Cells with fewer than 10 policies are dropped (privacy: OpenFEMA terms
        bar releasing facts that could identify individuals).
Source: https://www.fema.gov/api/open/v3/NfipPolicies
Terms:  https://www.fema.gov/about/openfema/terms-conditions — "This product uses
        the Federal Emergency Management Agency's OpenFEMA API, but is not
        endorsed by FEMA." Cite the endpoint and version (v3).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import quote

import polars as pl

TABLE = "flood_insurance_county"
BASE = "https://www.fema.gov/api/open/v3/NfipPolicies"
DATASET_URL = "https://www.fema.gov/api/open/v1/DataSets?$filter=" + quote("name eq 'NfipPolicies'")
DATASET_FILE = "nfip_dataset.json"
AGGREGATED = "aggregated.json"
FIELDS = "occupancyType,ratedFloodZone,policyCost,fullRiskPremium,totalBuildingInsuranceCoverage,censusGeoid"
PAGE = 10_000
MIN_CELL = 10
OCCUPANCY = {11: "sf", 12: "2_4", 13: "5plus"}
COLUMNS = ["geoid", "occupancy", "zone_group", "n_policies", "median_policy_cost",
           "mean_full_risk_premium", "cost_per_1k_coverage"]


def _units(source: dict) -> list[tuple[str, str | None, int]]:
    """(state, county geoid or None, pages) for every request series."""
    f = source["fetch"]
    # Demo states by default; every state only when asked (`make data-flood-national`).
    pages = f["pages_national"] if os.environ.get("GLASSBOX_NFIP_NATIONAL") == "1" and f.get("pages_national") else f["pages"]
    out: list[tuple[str, str | None, int]] = []
    for st, n_pages in pages.items():
        counties = (f.get("counties") or {}).get(st)
        if counties:
            out += [(st, c, n_pages) for c in counties]
        else:
            out.append((st, None, n_pages))
    return out


def _url(source: dict, state: str, county: str | None, page: int) -> str:
    f = source["fetch"]
    flt = f"propertyState eq '{state}'"
    if county:
        flt += f" and startswith(censusGeoid,'{county}')"
    flt += f" and policyEffectiveDate ge '{f['window_start']}' and policyEffectiveDate lt '{f['window_end']}'"
    return f"{BASE}?$filter={quote(flt)}&$select={FIELDS}&$top={PAGE}&$skip={page * PAGE}"


def _name(state: str, county: str | None, page: int) -> str:
    return f"nfip_{county or state}_{page:03d}.json"


def files(source: dict) -> list[tuple[str, str]]:
    out = [(DATASET_URL, DATASET_FILE)]
    for st, county, pages in _units(source):
        out += [(_url(source, st, county, p), _name(st, county, p)) for p in range(pages)]
    return out


def _zone_group(zone: str | None) -> str | None:
    z = (zone or "").strip().upper()
    if z.startswith("V"):
        return "V"
    if z.startswith("A"):
        return "A"
    if z[:1] in ("B", "C", "X", "D"):
        return "X"
    return None


def _aggregate(rows: list[dict]) -> pl.DataFrame:
    schema = {"occupancyType": pl.Int64, "ratedFloodZone": pl.Utf8, "policyCost": pl.Float64,
              "fullRiskPremium": pl.Float64, "totalBuildingInsuranceCoverage": pl.Float64, "censusGeoid": pl.Utf8}
    df = pl.DataFrame(rows, schema=schema, strict=False) if rows else pl.DataFrame(schema=schema)
    df = df.with_columns(
        occupancy=pl.col("occupancyType").replace_strict(OCCUPANCY, default=None, return_dtype=pl.Utf8),
        zone_group=pl.col("ratedFloodZone").map_elements(_zone_group, return_dtype=pl.Utf8),
        county=pl.col("censusGeoid").str.slice(0, 5),
    ).filter(
        pl.col("occupancy").is_not_null() & pl.col("zone_group").is_not_null()
        & (pl.col("policyCost") > 0) & (pl.col("county").str.len_chars() == 5)
    )
    def agg(frame: pl.DataFrame, key: str) -> pl.DataFrame:
        return frame.group_by(key, "occupancy", "zone_group").agg(
            n_policies=pl.len(),
            median_policy_cost=pl.col("policyCost").median(),
            mean_full_risk_premium=pl.col("fullRiskPremium").mean(),
            cost_per_1k_coverage=pl.col("policyCost").sum() / pl.col("totalBuildingInsuranceCoverage").sum() * 1000,
        ).rename({key: "geoid"})
    state = df.with_columns(state_geoid=pl.col("county").str.slice(0, 2) + "000")
    return pl.concat([agg(df, "county"), agg(state, "state_geoid")])


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    fetch = source["fetch"]
    meta = {"data_as_of": None, "window_start": fetch.get("window_start"), "window_end": fetch.get("window_end")}
    ds_path, agg_path = raw_dir / DATASET_FILE, raw_dir / AGGREGATED
    ds = json.loads(ds_path.read_text()) if ds_path.exists() else {}
    # Pre-aggregated input: aggregated.json, or an "aggregated" member of nfip_dataset.json
    # (fixture mode copies only the files listed in files(), and nfip_dataset.json is one).
    doc = json.loads(agg_path.read_text()) if agg_path.exists() else ds.get("aggregated")
    if doc:
        meta |= {k: doc.get(k) or meta[k] for k in meta}
        out = pl.DataFrame(doc["rows"], infer_schema_length=None)
    else:
        rows: list[dict] = []
        for st, county, pages in _units(source):
            last_full = False
            for p in range(pages):
                path = raw_dir / _name(st, county, p)
                if not path.exists():
                    last_full = False
                    break
                batch = json.loads(path.read_text()).get("NfipPolicies", [])
                rows += batch
                last_full = len(batch) == PAGE
            if last_full:
                raise ValueError(f"{county or st}: last page was full — raise fetch.pages in pipeline/sources.yaml")
        sets = ds.get("DataSets", [])
        if sets:
            meta["data_as_of"] = str(sets[0].get("lastDataSetRefresh", ""))[:10] or None
        out = _aggregate(rows)
    return (
        out.select(COLUMNS)
        .with_columns(pl.col("n_policies").cast(pl.Int64),
                      *[pl.col(c).cast(pl.Float64).round(2) for c in COLUMNS[4:]])
        .filter(pl.col("n_policies") >= MIN_CELL)
        .with_columns(data_as_of=pl.lit(meta["data_as_of"]), window_start=pl.lit(meta["window_start"]),
                      window_end=pl.lit(meta["window_end"]))
        .sort("geoid", "occupancy", "zone_group")
    )
