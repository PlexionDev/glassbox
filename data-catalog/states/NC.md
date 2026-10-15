# North Carolina (NC) — Data Card
**Assigned tier:** parcels T2 · zoning R · land use T4 · overall T2
**Primary portal(s):** NC OneMap https://www.nconemap.gov/ ; services https://services.nconemap.gov/secure/rest/services/NC1Map_Parcels/FeatureServer
**On official challenge list:** no

## Parcels
Rows: NC-parcels-statewide. Layer 1 (polys) 5,938,900 records, all 100 counties + EBCI, maxRecordCount 5000, EPSG:2264. Fields: parno, parusecode/parusedesc, parusecd2, landval, improvval, parval, structyear, struct, gisacres, saledate, cntyfips. No unit count. Layer 0 = centroid points.
## Zoning
Rows: NC-zoning-ncatlas (restricted), NC-zoning-ncstate-ml. Code for the Carolinas CSV (488 jurisdictions) follows National Zoning Atlas methodology: restricted. NC State ML model gives a 30 m modeled raster (unofficial). No government statewide zoning found on NC OneMap (unverified). County zoning exists (Mecklenburg, Iredell, Moore; Buncombe has use restrictions).
## Land use / land cover
NLCD (national) only; no state-specific land cover verified. parusecode gives parcel land use.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
NC-transit-cats (CATS, Mobility Database mdb-2265). Terms not read.
## Other useful (housing inventory, assessments, state housing dashboards)
None verified.
## Restrictions & red flags
Owner/mail fields present. No explicit license on service; terms page not read. Layer path is /secure/ but anonymous queries returned 200.
## Gaps and fallback plan
Zoning: use county layers or national fallback.
## Notes for the tool (field mappings, quirks)
Fields lower-case. structyear is year built proxy. Points layer duplicates attributes.
_Checked: 2026-10-14 by southeast (metadata only)_
