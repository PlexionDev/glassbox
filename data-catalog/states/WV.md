# West Virginia (WV) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T4 · overall T2
**Primary portal(s):** WV GIS Technical Center https://www.wvgis.wvu.edu/ ; https://services.wvgis.wvu.edu/arcgis/rest/services/Planning_Cadastre/WV_Parcels/MapServer
**On official challenge list:** no

## Parcels
Row: WV-parcels-wvgistc. Layer 0: 1,394,081 records, EPSG:3857, maxRecordCount 2000, tax year 2023 per metadata. Fields: CleanParcelID, CountyID, COUNTY, CALC_ACRE, FullPhysicalAddress. No values, use codes, year built.
## Zoning
No statewide government zoning layer found (web search only; unverified). Use county layers where scriptable; otherwise T4 national.
## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
Not researched (small agencies).
## Other useful (housing inventory, assessments, state housing dashboards)
None.
## Restrictions & red flags
Owner fields (FullOwnerName, FullOwnerAddress, OWNER1, OWNER2). Terms are a disclaimer only. Possible incomplete county coverage not verified (1.39M seems low for the state).
## Gaps and fallback plan
No attributes for housing analysis; fall back to national data for land use.
## Notes for the tool (field mappings, quirks)
Use Planning_Cadastre path, not Test folder.
_Checked: 2026-10-14 by southeast (metadata only)_
