"""Office parcel counts behind the office-conversion lever's Pittsburgh stock judgment (P1 lever 7; E-091, D-127).

What:   Counts of Allegheny County parcels by office use code, in Pittsburgh wards 1 and 2 (downtown, municipality codes
        101 and 102) and county-wide, from the county's property assessment table on the Western Pennsylvania Regional
        Data Center (WPRDC; dataset licence Creative Commons CCZero). Writes validation/office_stock.json (counts only).
Why:    The lever needs the convertible office floor area of downtown Pittsburgh. County office inventories are
        commercial data (not used). The assessment table has no commercial floor area or building class, so the floor
        area stays a labelled judgment (assumptions/levers/office_conversion.yaml, oc_stock_gsf_pittsburgh); these
        counts anchor it.
Method: CKAN datastore_search with exact-match filters and limit=0, reading only the "total" the service returns: no
        parcel record, address, owner or value is requested or kept.
Usage:  uv run python -m pipeline.office_stock
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from pipeline.http import user_agent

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


def fetch(filters: dict[str, str]) -> int:
    req = urllib.request.Request(query_url(filters), headers={"User-Agent": user_agent()})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
        payload = json.load(r)
    time.sleep(1.0)
    return total(payload)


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
        "use_in_model": "anchor for the judgment oc_stock_gsf_pittsburgh (1.0-4.0 million gross sq ft): parcels are not buildings "
                        "and the table has no commercial floor area or class, so the floor area is not derived from these counts",
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: " + ", ".join(f"{r['use']} {r['downtown_wards_1_2']} downtown / {r['county']} county" for r in rows))


if __name__ == "__main__":
    main()
