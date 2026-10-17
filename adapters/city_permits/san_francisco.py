"""City and County of San Francisco — DBI Building Permits, permit-level truth (W2, D-107).

What:   Building permits issued in the years asked for that are new construction (permit types 1 and 2), carry the
        ADU flag, or propose more dwelling units than exist. Requested fields: permit number (used only to drop the
        duplicate rows a permit gets for each address, then discarded), permit type, issue date, status, ADU flag,
        existing and proposed units. Addresses, block and lot, descriptions and locations are never requested.
Why:    California's ADU case (ca_adu_2017) is scored on HCD county counts. San Francisco's own records show what
        kind of ADU was permitted — most are new homes inside existing buildings, which Census BPS does not see.
Source: data.sfgov.org dataset i98e-djp9 (Socrata). Licence: Open Data Commons Public Domain Dedication and License
        (PDDL) 1.0, from the dataset metadata.
Limits: junior ADUs are not identified; a new-construction ADU is taken as detached, an ADU on an alteration permit
        as a conversion; units added = proposed − existing units (never negative).
D-082:  2024–2025 are part of the ADU final test set for every California county; `pipeline.city_permits.load`
        refuses those years for this city.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from adapters.city_permits import canonical, read_json_pages, socrata_pages, year_bounds

CITY = {"id": "san_francisco", "name": "San Francisco city", "state": "06", "place_fips": "0667000", "county_fips": "06075",
        "county_name": "San Francisco", "source_id": "city_permits_san_francisco"}
DOMAIN, DATASET = "data.sfgov.org", "i98e-djp9"
SELECT = "permit_number,permit_type,issued_date,status,adu,existing_units,proposed_units"


def _stem(y0: int, y1: int) -> str:
    return f"san_francisco_{y0}_{y1}"


def fetch(raw_dir: Path, y0: int, y1: int) -> list[Path]:
    a, b = year_bounds(y0, y1)
    where = f"issued_date between '{a}' and '{b}' AND (adu='Y' OR permit_type in ('1','2') OR proposed_units > existing_units)"
    return socrata_pages(DOMAIN, DATASET, SELECT, where, ":id", raw_dir, _stem(y0, y1))


def _structure(units: int) -> str:
    return "1" if units <= 1 else "2" if units == 2 else "3-4" if units <= 4 else "5+"


def classify(r: dict) -> dict | None:
    pt = str(r.get("permit_type") or "")
    ex, pr = int(float(r.get("existing_units") or 0)), int(float(r.get("proposed_units") or 0))
    st = str(r.get("status") or "").lower()
    status = "finaled" if st == "complete" else "issued" if st in ("issued", "expired", "reinstated", "suspend") else "other"
    adu = r.get("adu") == "Y"
    added = max(0, pr - ex)
    if pt in ("1", "2"):
        return {"work_class": "new_building", "structure": "adu" if adu else _structure(pr), "adu_type": "detached" if adu else "none",
                "units_added": max(added, 1) if adu else added, "status": status}
    if adu:
        return {"work_class": "conversion", "structure": "adu", "adu_type": "conversion", "units_added": max(added, 1), "status": status}
    if added > 0:
        return {"work_class": "conversion", "structure": _structure(pr), "adu_type": "none", "units_added": added, "status": status}
    return None


def clean(raw_dir: Path, y0: int, y1: int) -> pl.DataFrame:
    seen, rows = set(), []
    for r in read_json_pages(sorted(raw_dir.glob(_stem(y0, y1) + "_*.json"))):
        if r.get("permit_number") in seen or not r.get("issued_date"):
            continue
        seen.add(r.get("permit_number"))
        c = classify(r)
        if c:
            rows.append({**c, "issue_date": r["issued_date"], "permit_type": f"type {r.get('permit_type')}"})
    return canonical(rows, CITY)
