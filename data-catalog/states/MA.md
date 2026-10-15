# Massachusetts (MA) — Data Card
**Assigned tier:** parcels T1 · zoning T3 (local codes in parcels + 3A atlas) · land use T2 · overall **T2** (T1 inside MBTA Communities)
**Primary portal(s):** MassGIS (ArcGIS org `services1.arcgis.com/hGdibHYSPO59RG1h`; `arcgisserver.digital.mass.gov`)
**On official challenge list:** no

## Parcels
- MassGIS Level 3 Property Tax Parcels: all 351 municipalities, 2,559,636 polygons, edited 2026-10.
- Useful fields: ZONING (local code), UNITS, USE_CODE, YEAR_BUILT, RES_AREA, LOT_SIZE, STORIES.
- PII: OWNER1/OWN_ADDR. License: disclaimer only. `MA-parcels-massgis-l3`

## Zoning
- No harmonized statewide base zoning layer found. L3 `ZONING` is an unharmonized local code.
- MBTA Communities 3A District Atlas (EOHLC/MassGIS): 487 districts with DU_CAP, DUAC_CM, MXDUPAC, FAR, STORIES, PRKNPDU, plus a parcels-in-district layer and station radii. "Data are public". This is direct evidence of a housing law's effect. `MA-zoning-mbta3a-atlas`
- The NZA MA atlas is restricted (not cataloged).

## Land use / land cover
- LCLU 2016: 22.8M polygons. C-CAP cover plus assessor-derived use. Use the bulk file. `MA-land_cover-lclu2016`

## Building permits (beyond Census BPS)
- No statewide dataset. Boston Approved Building Permits (CKAN, PDDL, daily). `MA-permits-boston`

## Transit (GTFS)
- MBTA GTFS: HEAD 200, 24.4 MB, daily. MassDOT Developers License Agreement. `MA-transit-mbta`

## Other useful
- Building Structures 2-D: 2,678,977 roofprints. `MA-building_footprints-massgis`

## Restrictions & red flags
- mass.gov returned 403 to our UA, so license pages couldn't be read. Licenses come from item metadata.
- MBTA license needs acceptance; review the redistribution terms.

## Gaps and fallback plan
- Run T2 statewide: L3 parcels plus a crosswalk from local ZONING strings.
- Use the 3A atlas for T1-style capacity in the 177 MBTA Communities (only compliant towns are listed).

## Notes for the tool (field mappings, quirks)
- Join on TOWN_ID + LOC_ID. Condos create stacked/duplicate rows (POLY_TYPE).
- The 3A atlas is in EPSG:26986.
_Checked: 2026-10-15 by northeast (metadata only)_
