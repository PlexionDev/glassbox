"""Office counts and aggregates behind the office-conversion lever (P1 lever 7; E-091, D-127; Philadelphia E-092, D-128).

What:   Counts of Allegheny County parcels by office use code, in Pittsburgh wards 1 and 2 (downtown, municipality codes
        101 and 102) and county-wide, from the county's property assessment table on the Western Pennsylvania Regional
        Data Center (WPRDC; dataset licence Creative Commons CCZero). Writes validation/office_stock.json (counts only).
Why:    The lever needs the convertible office floor area of downtown Pittsburgh. County office inventories are
        commercial data (not used). The assessment table has no commercial floor area or building class, so the floor
        area stays a labelled judgment (assumptions/levers/office_conversion.yaml, oc_stock_gsf_pittsburgh); these
        counts anchor it.
        Philadelphia (E-092): aggregate SQL on the City of Philadelphia's OPA property table (phl.carto.com,
        opa_properties_public; OpenDataPhilly, "City of Philadelphia License": as-is, public use): office building
        floor area in Center City and the spread of office sale prices per square foot since 2022 (counts, sums and
        percentiles only).
Method: CKAN datastore_search with exact-match filters and limit=0, reading only the "total" the service returns: no
        parcel record, address, owner or value is requested or kept. Carto: one aggregate row per query.
Usage:  uv run python -m pipeline.office_stock
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
from datetime import date
from pathlib import Path

from pipeline import release_archive
from pipeline.http import open_url

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/office_stock.json"
API = "https://data.wprdc.org/api/3/action/datastore_search"
DATASET = "https://data.wprdc.org/dataset/property-assessments"
RESOURCE = "65855e14-549e-4992-b5be-d629afc676fa"
USES = ["OFFICE-ELEVATOR -3 + STORIES", "OFFICE-WALKUP -3 + STORIES", "OFFICE - 1-2 STORIES", "CONDOMINIUM OFFICE BUILDING"]
DOWNTOWN = {"101": "Pittsburgh ward 1", "102": "Pittsburgh ward 2"}


def query_url(filters: dict[str, str]) -> str:
    """The count-only query: limit=0 returns the matching total and no records."""
    return API + "?" + urllib.parse.urlencode({"resource_id": RESOURCE, "filters": json.dumps(filters, sort_keys=True), "limit": 0})


def total(payload: dict) -> int:
    """The service's match count; refuses a payload that carries records (counts only)."""
    if not payload.get("success"):
        raise SystemExit(f"WPRDC query failed: {payload.get('error')}")
    result = payload["result"]
    if result.get("records"):
        raise SystemExit("WPRDC returned records for a count-only query; refusing to keep them")
    return int(result["total"])


def _get_json(url: str) -> dict:
    """GET with a few retries on 5xx (the services return 502 under load)."""
    for attempt in range(4):
        try:
            with open_url(url, timeout=60) as r:
                body = r.read()
            release_archive.on_fetch(url, body, "pipeline.office_stock")  # the response as fetched (Paul, 2026-10-21)
            payload = json.loads(body)
            time.sleep(1.0)
            return payload
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))
    raise AssertionError("unreachable")


def fetch(filters: dict[str, str]) -> int:
    return total(_get_json(query_url(filters)))


CARTO = "https://phl.carto.com/api/v2/sql"
PHL_WHERE = ("zip_code IN ('19102','19103','19106','19107') AND building_code_description ILIKE 'OFF BLD%' "
             "AND total_livable_area > 20000")
PHL_QUERIES = {
    "stock": f"SELECT count(*) n, sum(total_livable_area) sqft, sum(CASE WHEN year_built::int < 1980 THEN total_livable_area ELSE 0 END) sqft_pre1980 FROM opa_properties_public WHERE {PHL_WHERE}",
    "sales_since_2022": ("SELECT count(*) n, percentile_cont(0.1) WITHIN GROUP (ORDER BY sale_price/total_livable_area) p10, "
                         "percentile_cont(0.5) WITHIN GROUP (ORDER BY sale_price/total_livable_area) p50, "
                         "percentile_cont(0.9) WITHIN GROUP (ORDER BY sale_price/total_livable_area) p90 "
                         f"FROM opa_properties_public WHERE {PHL_WHERE} AND sale_date >= '2022-01-01' AND sale_price > 100000"),
}


def aggregate(payload: dict) -> dict:
    """The single aggregate row of a Carto response; refuses anything else (no records kept)."""
    rows = payload.get("rows")
    if not isinstance(rows, list) or len(rows) != 1:
        raise SystemExit(f"Carto query did not return one aggregate row: {str(payload)[:200]}")
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in rows[0].items()}


def carto(sql: str) -> dict:
    return aggregate(_get_json(CARTO + "?" + urllib.parse.urlencode({"q": sql})))


def main() -> None:
    rows = []
    for use in USES:
        by_ward = {code: fetch({"MUNICODE": code, "USEDESC": use}) for code in DOWNTOWN}
        rows.append({"use": use, "downtown_wards_1_2": sum(by_ward.values()), "by_ward": by_ward, "county": fetch({"USEDESC": use})})
    doc = {
        "what": "Allegheny County parcels by office use code: downtown Pittsburgh (wards 1 and 2) and county-wide (E-091)",
        "source": "Allegheny County Office of Property Assessments via WPRDC, 'Allegheny County Property Assessments' "
                  "(API resource); dataset licence Creative Commons CCZero",
        "dataset": DATASET, "resource_id": RESOURCE, "licence": "CC0 (Creative Commons CCZero, per the dataset's CKAN metadata)",
        "retrieved": date.today().isoformat(),
        "method": "CKAN datastore_search, exact filters on MUNICODE and USEDESC, limit=0: the service's total only; no records kept",
        "rows": rows,
        "use_in_model": "scale check only for Pittsburgh (parcels are not buildings; the table has no commercial floor area or class); "
                        "the stock is the Allegheny Institute's class B inventory × a judgment share (E-092)",
        "philadelphia": {
            "source": "City of Philadelphia, Office of Property Assessment, opa_properties_public via phl.carto.com (OpenDataPhilly)",
            "licence": "City of Philadelphia License (OpenDataPhilly): as-is, public use; aggregate queries only",
            "filter": PHL_WHERE,
            "queries": {k: {"sql": q, "result": carto(q)} for k, q in PHL_QUERIES.items()},
            "use_in_model": "oc_stock_base_gsf_philadelphia (pre-1980 floor area) and oc_acq_psf_philadelphia (10th percentile to median sale price per sq ft)",
        },
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: " + ", ".join(f"{r['use']} {r['downtown_wards_1_2']} downtown / {r['county']} county" for r in rows))


if __name__ == "__main__":
    main()
