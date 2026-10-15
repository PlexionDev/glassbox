# Washington (WA) — Data Card
**Assigned tier:** parcels T2 · zoning T1 · land use T2 · overall T1
**Primary portal(s):** WA Geospatial Open Data https://geo.wa.gov ; Commerce WAZA https://www.commerce.wa.gov/growth-management/data-research/waza/
**On official challenge list:** no

## Parcels
- Current_Parcels (Parcels_2026): https://services.arcgis.com/jsIt88o09Q0r1j8h/ArcGIS/rest/services/Current_Parcels/FeatureServer/0 ; **3,321,859** polygons, all 39 counties per item text, EPSG:2927, 8.6 GB item, edited 2026-10-09.
- Fields: PARCEL_ID_NR, FIPS_NR, COUNTY_NM, LANDUSE_CD (DOR codes), ORIG_LANDUSE_CD, VALUE_LAND, VALUE_BLDG, DATA_LINK, SITUS_* (property address only). No owner fields in this layer.
- License: disclaimer-only.
## Zoning
- WAZA Zones layer: https://services6.arcgis.com/tboeqGwETr5ppr5Q/arcgis/rest/services/WAZA_Prototype_Layers/FeatureServer/0 ; **470,130** zones; fields WAZAZoneGeneral/Specific, UseResidential, DenMaxDensity, DenMinLotSizeSqFt, DenNumAdusAllowed, DimMaxHeight, DimMaxFar, MinParkingResApt, BonusAH... Collected Apr 2024-Jun 2025.
- Terms (item licenseInfo): as-is, no warranty; commercial-use clause concerns lists of individuals only. Government-run; not the National Zoning Atlas.
## Land use / land cover
DOR land-use code on parcels; Ecology 2010 statewide land use (draft) and 2021-22 land cover raster exist (unverified).
## Building permits (beyond Census BPS)
Seattle Building Permits (Socrata 76t5-zqzr): 193,613 rows, Public Domain; housingunitsadded/removed, zoning, dwellingunittype.
## Transit (GTFS feeds for major agencies)
King County Metro: county Terms of Use apply; Sound Transit terms not located; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
Commerce housing-needs dashboards not checked.
## Restrictions & red flags
WAZA accepted-by-use terms. WAZA service name 'Prototype_Layers' may change; item last modified 2026-07-02.
## Gaps and fallback plan
Only Seattle checked for permits; add Spokane/Tacoma later.
## Notes for the tool (field mappings, quirks)
Join WAZA to parcels by spatial overlay (EPSG:2927 vs 3857). Parcels have no year_built; WAZA gives density/ADU rules.
_Checked: 2026-10-14 by west (metadata only). Rows: WA-parcels-state, WA-zoning-waza, WA-permits-seattle, WA-land_use-ecology2010, WA-transit-kcmetro_
