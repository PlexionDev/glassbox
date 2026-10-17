"""City of Austin — Issued Construction Permits (building permits only), permit-level truth (W2, D-107).

What:   Building permits (permittype BP) issued in the years asked for, for new residential buildings by Census
        building class (R-101 single family, R-102 secondary apartment, R-103/C-103 two family, C-104 three and four
        family, C-105 five or more, C-106 mixed use) and every building permit whose description names an accessory
        dwelling unit. Only class, work class, units, status, issue date and a server-side ADU flag are requested: the
        description, addresses, parcel ids, names and phone numbers never leave the portal.
Why:    Austin's HOME retrocast (austin_home_2023) is scored on Census BPS 2–4 unit buildings; this source separates
        secondary apartments (ADUs) and conversions.
Source: data.austintexas.gov dataset 3syk-w9eu (Socrata). Licence: "Public Domain U.S. Government"
        (https://www.usa.gov/government-works), from the dataset's own metadata.
Limits: secondary apartments are not split into detached and attached; conversions are recognised only from the
        description (garage or space converted to an ADU) or a remodel/addition permit on a multi-unit class; housing
        units on remodel permits count the building's homes, not homes added, so they are not used.
Sealing: Austin's 2024–2025 outcome years were sealed until austin_home_2023 was scored (score.json on
        phase3/cross-validation 2026-10-17); `pipeline.city_permits.load` enforces the gate.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from adapters.city_permits import canonical, read_json_pages, socrata_pages, year_bounds

CITY = {"id": "austin", "name": "Austin city", "state": "48", "place_fips": "4805000", "county_fips": "48453",
        "source_id": "city_permits_austin"}
DOMAIN, DATASET = "data.austintexas.gov", "3syk-w9eu"
NEW_CLASSES = {"R- 101": "1", "C- 101": "1", "R- 102": "adu", "R- 103": "2", "C- 103": "2", "C- 104": "3-4",
               "C- 105": "5+", "C- 106": "5+"}
ADU_TEXT = "upper(description) like '%ACCESSORY DWELLING%' OR upper(description) like '%ADU %' OR upper(description) like '% ADU'"
SELECT = f"issue_date,permit_class,work_class,housing_units,status_current,case({ADU_TEXT}, 'Y', true, 'N') as adu_text"


def _stem(y0: int, y1: int) -> str:
    return f"austin_{y0}_{y1}"


def fetch(raw_dir: Path, y0: int, y1: int) -> list[Path]:
    a, b = year_bounds(y0, y1)
    classes = " OR ".join(f"permit_class like '{c}%'" for c in NEW_CLASSES)
    where = f"permittype='BP' AND issue_date between '{a}' and '{b}' AND ({classes} OR {ADU_TEXT})"
    return socrata_pages(DOMAIN, DATASET, SELECT, where, ":id", raw_dir, _stem(y0, y1))


def classify(r: dict) -> dict | None:
    cls = str(r.get("permit_class") or "")
    code = next((c for c in NEW_CLASSES if cls.startswith(c)), None)
    work = str(r.get("work_class") or "")
    adu_text = r.get("adu_text") == "Y"
    st = str(r.get("status_current") or "").lower()
    status = "finaled" if st == "final" else "issued" if st in ("active", "expired", "closed", "inactive pending revision", "on hold", "suspended") else "other"
    units = int(float(r.get("housing_units") or 0))
    if code and work in ("New", "Shell"):
        structure = NEW_CLASSES[code]
        units = 1 if structure in ("1", "adu") else units
        return {"work_class": "new_building", "structure": structure, "adu_type": "unspecified" if structure == "adu" else "none",
                "units_added": units, "status": status}
    if code in ("R- 102", "R- 103", "C- 103", "C- 104") and work in ("Remodel", "Addition and Remodel", "Addition"):
        structure = NEW_CLASSES[code]
        return {"work_class": "conversion", "structure": structure, "adu_type": "conversion" if structure == "adu" else "none",
                "units_added": 1 if structure == "adu" else 0, "status": status}  # homes added unknown: counted as permits only
    if adu_text and work in ("Remodel", "Addition and Remodel", "Addition", "Repair"):
        return {"work_class": "conversion", "structure": "adu", "adu_type": "conversion", "units_added": 1, "status": status}
    return None  # a new-class row with another work class (repair, demolition): not a home added


def clean(raw_dir: Path, y0: int, y1: int) -> pl.DataFrame:
    rows = []
    for r in read_json_pages(sorted(raw_dir.glob(_stem(y0, y1) + "_*.json"))):
        c = classify(r)
        if c:
            rows.append({**c, "issue_date": r["issue_date"], "permit_type": r.get("permit_class")})
    return canonical(rows, CITY)
