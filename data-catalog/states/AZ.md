# Arizona (AZ) — Data Card
**Assigned tier:** parcels R (statewide) / T3 (Pima) · zoning T3 (Pima field only) · land use T4 · overall T3 (Pima pilot; else T4)
**Primary portal(s):** AZGeo Data Hub https://azgeo-data-hub-agic.hub.arcgis.com/ (backing server https://server.azgeo.az.gov/arcgis/rest/services)
**On official challenge list:** yes

## Parcels
- AZGeo hub resolves (200) but lists no public statewide parcel layer; "searchable by county" means links to county sites. Hub robots: Crawl-delay 60 (searched via arcgis.com instead).
- AZ NG911 Statewide Development Parcel service exists on server.azgeo.az.gov but returns "not started"; hosted CAMA tables 404 → not public (`AZ-parcels-ng911`).
- Found: ADWR `General/Parcels/MapServer` with one layer per county, all 15 counties, **3,502,212** parcels total; fields APN/site address/acres only; PII OWNER_NAME. ADWR data disclaimer reportedly asks recipients not to redistribute → restricted (`AZ-parcels-adwr`). Disclaimer page returned 403 to the helper; wording from search summary → verify.
- Pima County "Parcels - Regional" (LandRecords/MapServer/12): 448,404; PARCEL_USE + CURZONE_OL (current zoning); PII MAIL1–MAIL5. Use note: not for use as a live service in another public app → restricted, but offline derived use looks OK (`AZ-parcels-pima`).
- Maricopa: Assessor sells parcel data (Parcel Data Sales Policy) (`AZ-parcels-maricopa-assessor`). ASU annual snapshots 2004–2022 (2022: 1,706,631; APN+address only) carry a "non-commercial use only" clause (`AZ-parcels-maricopa-asu`).

## Zoning
No statewide zoning. Pima has CURZONE_OL on its parcels. City layers (Tucson ZoomTucson, Tempe, Mesa) exist and were not probed.

## Land use / land cover
No state product found; NLCD (national agent).

## Building permits (beyond Census BPS)
None found at state level.

## Transit (GTFS feeds for major agencies)
Valley Metro: guessed URL 404; unverified (`AZ-transit-valleymetro`). Sun Tran not checked.

## Other useful (housing inventory, assessments, state housing dashboards)
None found on AZGeo.

## Restrictions & red flags
ADWR no-redistribution request; Maricopa non-commercial use or fee; Pima live-service limit.

## Gaps and fallback plan
Run AZ at T4 statewide. Pima can be a T3 pilot (parcels + zoning code) if the Pima use terms are accepted for offline use.

## Notes for the tool (field mappings, quirks)
Pima: PARCEL_USE → use, CURZONE_OL → zone; EPSG:2868; maxRecordCount 2000. ADWR layers EPSG:26912.
_Checked: 2026-10-15 by official (metadata only)_
