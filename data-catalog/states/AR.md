# Arkansas (AR) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T4 · overall T2
**Primary portal(s):** Arkansas GIS Office https://geodata.gis.arkansas.gov/ ; https://gis.arkansas.gov/arcgis/rest/services/FEATURESERVICES/Planning_Cadastre/FeatureServer
**On official challenge list:** no

## Parcels
Row: AR-parcels-agiso. Layer 6: 2,149,448 records, EPSG:26915, maxRecordCount 200. Fields: parcelid, parceltype, assessvalue, impvalue, landvalue, totalvalue, taxcode, subdivision, nbhd, pubdate. Description warns county listing does not mean full coverage.
## Zoning
No statewide government zoning layer found (web search only; unverified). Use county layers where scriptable; otherwise T4 national.
## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
Not researched.
## Other useful (housing inventory, assessments, state housing dashboards)
None.
## Restrictions & red flags
ownername, adrlabel. No license text. Not legal boundaries (A.C.A. 15-21-504).
## Gaps and fallback plan
Coverage uneven by county.
## Notes for the tool (field mappings, quirks)
maxRecordCount 200 is slow; prefer bulk download from the hub (not tested).
_Checked: 2026-10-14 by southeast (metadata only)_
