"""City of Minneapolis — CCS Permits, permit-level truth (W2, D-107).

What:   Residential and commercial building permits issued in the years asked for that add or remove dwelling units,
        plus every residential permit whose comments name an accessory dwelling unit. Requested fields: object id,
        permit type, occupancy type, work type, status, issue date, dwelling units new and eliminated. Names,
        addresses, parcel numbers, coordinates and the comments themselves are never requested (the ADU rows are found
        by a server-side filter on the comments, which returns the same non-personal fields).
Why:    Minneapolis 2040 (mpls_2040_2019) is scored on Census BPS units in 2–4 unit buildings; the city's records add
        conversions (a house converted into two or three homes) and ADUs.
Source: City of Minneapolis, CCS_Permits feature layer (item df4bfccbe60b42a6a93fb7bc1fd84cc0). Licence (item
        licenseInfo): the City of Minneapolis "has waived all copyright and related or neighboring rights" to its open
        data (a CC0-style waiver), with an as-is disclaimer. Records start in December 2016.
Limits: occupancy TFD covers two- and three-family dwellings (the source's own definition), so 2 and 3-unit buildings
        are one class here ("2"); ADUs carry no dwelling-unit count in the source and are counted as one home each;
        the ADU flag rests on the comments naming one.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl

from adapters.city_permits import arcgis_pages, canonical, read_json_pages

CITY = {"id": "minneapolis", "name": "Minneapolis city", "state": "27", "place_fips": "2743000", "county_fips": "27053",
        "source_id": "city_permits_minneapolis"}
LAYER = "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/CCS_Permits/FeatureServer/0"
FIELDS = ["OBJECTID", "permitType", "occupancyType", "workType", "status", "issueDate", "dwellingUnitsNew", "dwellingUnitsEliminated"]
ADU_WHERE = ("(UPPER(comments) LIKE '%ACCESSORY DWELLING%' OR UPPER(comments) LIKE '% ADU %' OR UPPER(comments) LIKE '% ADU' "
             "OR UPPER(comments) LIKE 'ADU %' OR UPPER(comments) LIKE '%(ADU)%' OR UPPER(comments) LIKE '% ADUS%' "
             "OR UPPER(comments) LIKE '% ADU,%' OR UPPER(comments) LIKE '% ADU.%')")  # not 'ADULT'
STRUCTURE = {"SFD": "1", "TH": "1", "TFD": "2", "3to4": "3-4", "MFD": "5+", "Mixed": "5+", "Comm": "5+", "Accessory": "adu"}
TZ = ZoneInfo("America/Chicago")


def _where(y0: int, y1: int, extra: str) -> str:
    # One day wider on each side (the layer stores UTC); `clean` keeps the local (Chicago) years y0..y1.
    return (f"issueDate >= TIMESTAMP '{y0 - 1}-12-31 00:00:00' AND issueDate < TIMESTAMP '{y1 + 1}-01-02 00:00:00' "
            f"AND permitType IN ('Res','Commercial') AND {extra}")


def fetch(raw_dir: Path, y0: int, y1: int) -> list[Path]:
    units = arcgis_pages(LAYER, _where(y0, y1, "(dwellingUnitsNew > 0 OR dwellingUnitsEliminated > 0)"), FIELDS, raw_dir, f"minneapolis_units_{y0}_{y1}")
    adus = arcgis_pages(LAYER, _where(y0, y1, "permitType = 'Res' AND " + ADU_WHERE), FIELDS, raw_dir, f"minneapolis_adu_{y0}_{y1}")
    return [*units, *adus]


def _status(s: str) -> str:
    s = (s or "").strip().lower()
    return "finaled" if s == "closed" else "issued" if s in ("issued", "open", "expired", "stop work", "in process") else "other"


def classify(r: dict, adu: bool) -> dict:
    occ, work = (r.get("occupancyType") or "").strip(), (r.get("workType") or "").strip()
    new, gone = int(r.get("dwellingUnitsNew") or 0), int(r.get("dwellingUnitsEliminated") or 0)
    wc = {"New": "new_building", "Conversion": "conversion", "UnitCon": "conversion", "Addition": "addition"}.get(work, "alteration")
    if adu:
        adu_type = ("detached" if occ == "Accessory" and work == "New" else "attached" if work == "Addition"
                    else "conversion" if work in ("Remodel", "Conversion", "UnitCon", "UnitFinish") else "unspecified")
        return {"work_class": wc, "structure": "adu", "adu_type": adu_type, "units_added": max(1, new - gone), "status": _status(r.get("status"))}
    return {"work_class": wc, "structure": STRUCTURE.get(occ, "unknown"), "adu_type": "none", "units_added": new - gone,
            "status": _status(r.get("status"))}


def _date(ms) -> dt.date:
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).astimezone(TZ).date()


def clean(raw_dir: Path, y0: int, y1: int) -> pl.DataFrame:
    adu = {r["OBJECTID"]: r for r in read_json_pages(sorted(raw_dir.glob(f"minneapolis_adu_{y0}_{y1}_*.json")))}
    rows = []
    for r in read_json_pages(sorted(raw_dir.glob(f"minneapolis_units_{y0}_{y1}_*.json"))):
        if r["OBJECTID"] not in adu and r.get("issueDate") and y0 <= _date(r["issueDate"]).year <= y1:
            rows.append({**classify(r, False), "issue_date": _date(r["issueDate"]), "permit_type": f"{r.get('permitType')}/{r.get('occupancyType')}/{r.get('workType')}"})
    for r in adu.values():
        if r.get("issueDate") and y0 <= _date(r["issueDate"]).year <= y1:
            rows.append({**classify(r, True), "issue_date": _date(r["issueDate"]), "permit_type": f"{r.get('permitType')}/{r.get('occupancyType')}/{r.get('workType')}"})
    return canonical(rows, CITY)
