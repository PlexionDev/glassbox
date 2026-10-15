# Mississippi (MS) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T4 · overall T2
**Primary portal(s):** MARIS https://maris.mississippi.edu/ ; https://gis.mississippi.edu/server/rest/services/Cadastral/MS_Parcels_August_2024/MapServer
**On official challenge list:** no

## Parcels
Row: MS-parcels-maris-2024. Layers 1 (West, 878,999) and 2 (East, 1,127,050) = 2,006,049, EPSG:6507, maxRecordCount 2000. Fields: PARNO, LANDVAL, IMPVAL1/2, TOTVAL, TAXYEAR, ZONING, TAXACRES, LATDEC/LONGDEC. 82 counties per MARIS.
## Zoning
Parcel ZONING attribute exists; fill rate unverified. No standalone layer.
## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
Not researched.
## Other useful (housing inventory, assessments, state housing dashboards)
None.
## Restrictions & red flags
Owner and mail fields (OWNNAME, MAILADD1/2). Disclaimer PDF could not be parsed; terms unverified. Built for MDEQ.
## Gaps and fallback plan
Check ZONING fill rate via a stats query only if allowed.
## Notes for the tool (field mappings, quirks)
Two layers must be unioned; layer 0 is a county-border helper.
_Checked: 2026-10-14 by southeast (metadata only)_
