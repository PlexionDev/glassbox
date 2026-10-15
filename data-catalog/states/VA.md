# Virginia (VA) — Data Card
**Assigned tier:** parcels T2 (geometry only; local attrs T3) · zoning R (atlas) · land use/cover T2 · overall T2
**Primary portal(s):** VGIN Clearinghouse https://vgin.vdem.virginia.gov/pages/clearinghouse ; data download https://vgin.vdem.virginia.gov/pages/cl-data-download
**On official challenge list:** yes

## Parcels
- **VGIN Virginia Parcels** (`VA-parcels-vgin`): **4,174,364** parcels, statewide from localities that submit in the bi-annual data call.
  - Core fields only: VGIN_QPID, FIPS, LOCALITY, PARCELID, PTM_ID, LASTUPDATE.
  - File GDB via arcgis.com item 29627d7c… /data (HEAD 200, 991,292,611 B, no login).
  - License: VGIN disclaimer (cartographic/analysis use, no warranty) → yes.
- **Local Schema Tables** (`VA-parcels-vgin-localschema`): 373 MB GDB of locality-native attributes, joined by VGIN_QPID. Not harmonized; PII unknown.
- **Robots:** vginmaps.vdem.virginia.gov/robots.txt has `Disallow: /arcgis/`. Three metadata requests (service json, layer json, count) were made in the same batch before robots was read. The tool must use the arcgis.com item downloads, not the REST service. The vgin hub sets Crawl-delay 60.

## Zoning
No statewide zoning layer. **Virginia Zoning Atlas** is run by HousingForward Virginia, funded by Virginia Housing, and part of the National Zoning Atlas. Per Virginia Housing (Nov 2025) it is complete for 321 jurisdictions → **restricted** (`VA-zoning-atlas`).

## Land use / land cover
VGIN Virginia Land Cover / Land Use (1 m; 2016 plus updates), via a per-locality download app (`VA-land_cover-vgin`). License not stated on the item → unknown.

## Building permits (beyond Census BPS)
Not found at state level.

## Transit (GTFS feeds for major agencies)
GRTC: guessed URL 404. WMATA requires an API key (not checked). HRT not checked. All unverified.

## Other useful (housing inventory, assessments, state housing dashboards)
VGIN also distributes statewide address points, building footprints and road centerlines (not cataloged here).

## Restrictions & red flags
REST service disallowed by robots. The zoning atlas is restricted.

## Gaps and fallback plan
Parcel geometry plus land cover, with use attributes taken from local schema tables where feasible. No zoning, so T2.

## Notes for the tool (field mappings, quirks)
- Join local tables on VGIN_QPID.
- Edges are not matched across locality boundaries.
_Checked: 2026-10-15 by official (metadata only)_
