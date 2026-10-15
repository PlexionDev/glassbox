# District of Columbia (DC) — Data Card
**Assigned tier:** parcels T1 · zoning T1 · land use T1 · overall **T1**
**Primary portal(s):** Open Data DC https://opendata.dc.gov (maps2.dcgis.dc.gov/dcgis/rest/services)
**On official challenge list:** no

## Parcels
- Owner Polygons (Common Ownership Layer): 137,400 lots; SSL, USECODE, LANDAREA, ASSESSMENT.
- PII: OWNERNAME, ADDRESS1/2. `DC-parcels-ownerpoly`
- Record, Tax and Parcel Lots are also in Property_and_Land_WebMercator.

## Zoning
- Zoning 2016 (ZR16): 937 polygons; ZONE_DISTRICT, IZ_DESIGNATION. CC BY 4.0. `DC-zoning-zr16`
- Also available: overlays, PUDs, map amendments, zoning cases.

## Land use / land cover
- Existing Land Use: 132,202 lots (PRIMARYLU).
- Comp Plan 2021 future land use.

## Building permits (beyond Census BPS)
- DOB Building Permits: yearly layers 2009–2026 plus last 30 days (2025: 50,086). Includes ZONING per permit.
- Units are not a field; parse DESC_OF_WORK. `DC-permits-dob`

## Transit (GTFS)
- WMATA needs developer sign-up and an API key. `DC-transit-wmata` (R)
- Check Mobility Database mirrors.

## Other useful
- Affordable Housing points, Certificate of Occupancy points, Vacant/Blighted, Planimetrics footprints (2023).

## Restrictions & red flags
- CC BY 4.0 (attribution). Permit and owner layers carry PII fields; drop them.

## Gaps and fallback plan
- None material besides the WMATA key.

## Notes for the tool (field mappings, quirks)
- SSL is the universal lot key (parcels, land use, permits).
_Checked: 2026-10-15 by northeast (metadata only)_
