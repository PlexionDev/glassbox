# Kentucky (KY) — Data Card
**Assigned tier:** parcels T3 · zoning T4 · land use T4 · overall T3
**Primary portal(s):** KyGeoNet https://kygeonet.ky.gov ; https://kygisserver.ky.gov/arcgis/rest/services/WGS84WM_Services
**On official challenge list:** no

## Parcels
Rows: KY-parcels-lojic-jefferson, KY-parcels-kygeonet. Jefferson Co. (Louisville) 293,371 polygons (geometry and IDs only). State has collected PVA parcels for 105 of 120 counties (GIAC agenda, Apr 2025) but on a secured site; public folder lists only Webster Co.
- Gap pass: Fayette County (Lexington) LFUCG Parcel FeatureServer 114,433 parcels, current (item modified 2026-10-13), PVANUM/CLASS/PVA_ACRE, no owner fields; LFUCG Terms of Use apply (KY-parcels-fayette). Adds to Jefferson (LOJIC).

## Zoning
No statewide government zoning layer found (web search only; unverified). Use county layers where scriptable; otherwise T4 national.
- Gap pass: Not probed.

## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
Not researched.
## Other useful (housing inventory, assessments, state housing dashboards)
KY-building_footprints-ornl: statewide ORNL footprints service (unprobed).
## Restrictions & red flags
Statewide parcels secured (login). Treated as R.
## Gaps and fallback plan
Use Jefferson plus any county services; else T4.
## Notes for the tool (field mappings, quirks)
LRSN is the Jefferson Co. parcel key.
_Checked: 2026-10-14 by southeast (metadata only)_
_Gap pass: 2026-10-14 by gaps (metadata only)_
