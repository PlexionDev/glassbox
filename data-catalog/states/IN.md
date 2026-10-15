# Indiana (IN) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T2 (DLGF class code) · overall T2
**Primary portal(s):** IndianaMap/IGIO https://gisdata.in.gov/portal/home/ ; Data Harvest https://dataharvest.gio.in.gov/pages/data-access
**On official challenge list:** no

## Parcels
- Parcel_Boundaries_of_Indiana_Current layer 0: 3,682,675 features, EPSG:4326, maxRecordCount 2000, released 2024-11-13. https://gisdata.in.gov/server/rest/services/Hosted/Parcel_Boundaries_of_Indiana_Current/FeatureServer/0 (row IN-parcels-statewide). Versioned 2024 service: IN-parcels-2024.
- Fields: state_parcel_id, parcel_id, prop_add, prop_city, prop_zip, dlgf_prop_class_code, county_fips, tax_county/township/city/school, latitude, longitude, loaddate, source_originator. No year built/units/owner names seen.
- License: citation requested not required; as-is disclaimer. API open without sign-in.

## Zoning
- No statewide zoning layer found on IndianaMap (search only). Bloomington and Indianapolis publish local zoning (not probed).

## Land use / land cover
- IndianaMap hosts an old NLCD 1992 grid (search result); nothing newer verified.

## Building permits (beyond Census BPS)
- Indianapolis permits not located by search (unverified).

## Transit (GTFS feeds for major agencies)
- IndyGo static feed URL guesses returned 404; feed location unverified.

## Other useful (housing inventory, assessments, state housing dashboards)
- IHCDA https://www.in.gov/ihcda/ (root only).

## Restrictions & red flags
- Property address fields are present (property, not owner). dlgf_* fields were blank in the 2024 vintage per metadata but present in Current layer schema; population not verified.

## Gaps and fallback plan
- Zoning: city layers only. Permits: none verified.

## Notes for the tool (field mappings, quirks)
- DLGF property class codes (e.g., 5xx residential) map to land use; code table not retrieved.

_Checked: 2026-10-14 by midwest (metadata only)_
