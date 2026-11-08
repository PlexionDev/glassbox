"""Office aggregates behind the office-conversion lever (P1 lever 7; Philadelphia E-092, D-128).

What:   Aggregate SQL on the City of Philadelphia's OPA property table (phl.carto.com, opa_properties_public;
        OpenDataPhilly, "City of Philadelphia License": as-is, public use): office building floor area in Center City
        and the spread of office sale prices per square foot since 2022 (counts, sums and percentiles only). Writes
        validation/office_stock.json.
Why:    The lever needs the convertible office floor area and the acquisition price. County office inventories are
        commercial data (not used).
        The Allegheny County office parcel counts this script once read from WPRDC (E-091, D-127) are removed (D-334):
        WPRDC's data-use agreement is a click-through with an indemnity (D-299). The WPRDC query code is removed too,
        so no WPRDC request can be made from here. Pittsburgh's floor area stays a labelled judgment
        (assumptions/levers/office_conversion.yaml, oc_stock_gsf_pittsburgh) on its published source.
Method: One aggregate row per Carto query; no parcel record, address, owner or value is kept.
Usage:  uv run python -m pipeline.office_stock
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
from pathlib import Path

from pipeline import release_archive
from pipeline.http import open_url

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/office_stock.json"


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
    doc = {
        "what": "Center City Philadelphia office floor area and office sale prices per sq ft since 2022, behind the office-conversion lever (E-092)",
        "removed_d334": "The Allegheny County office parcel counts (downtown Pittsburgh wards 1 and 2 and county-wide, E-091) read "
                        "through WPRDC are removed (D-334, Paul 2026-11-07): WPRDC's data-use agreement is a click-through with an "
                        "indemnity (D-299), so its terms never cleared. They were a scale check only; no lever value was computed from them.",
        "philadelphia": {
            "source": "City of Philadelphia, Office of Property Assessment, opa_properties_public via phl.carto.com (OpenDataPhilly)",
            "licence": "City of Philadelphia License (OpenDataPhilly): as-is, public use; aggregate queries only",
            "filter": PHL_WHERE,
            "queries": {k: {"sql": q, "result": carto(q)} for k, q in PHL_QUERIES.items()},
            "use_in_model": "oc_stock_base_gsf_philadelphia (pre-1980 floor area) and oc_acq_psf_philadelphia (10th percentile to median sale price per sq ft)",
        },
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
