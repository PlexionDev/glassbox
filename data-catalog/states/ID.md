# Idaho (ID) — Data Card
**Assigned tier:** parcels T3 · zoning T4 · land use T3 · overall T3
**Primary portal(s):** Idaho Geospatial Office https://gis.idaho.gov ; ArcGIS service https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Public_Idaho_Parcels_/FeatureServer
**On official challenge list:** no

## Parcels
- Public Idaho Parcels: layer 7 polygons **381,144**, layer 0 centroids 380,988, table 8 Improvement Table. Idaho State Tax Commission reports ~1.15M parcels statewide, so about one third is loaded; counties covered not enumerated (unverified). Last edit 2025-04-22. EPSG:8826.
- Fields: PARCEL_ID, County, ASR_CATS, ASR_ACRES, VAL_LAND, VAL_IMPVTS, VAL_TOTAL, HOME_EXMPT; Improvement table: YEAR_BLD, EFF_YR_BLD, IMP_TYPE, NUM_STORY, NUM_BED, TOT_SQFT. PII: OWNER1, OWNER2, MAIL_ADD1/2, MAIL_CITY, MAIL_ZIP, SITE_ADD.
- Terms: disclaimer; Idaho Code 74-120 (no mailing-list use).
## Zoning
None statewide.
## Land use / land cover
ASR_CATS assessor category.
## Building permits (beyond Census BPS)
Not checked.
## Transit (GTFS feeds for major agencies)
Valley Regional Transit (Boise): producer URL per Mobility Database; snapshot range expired; terms not read; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
Idaho Tax Commission parcel counts by county: https://tax.idaho.gov/taxes/property/appraisers/parcel-count/ (cross-check coverage).
## Restrictions & red flags
Owner/mailing fields. Layer may not be authoritative; coverage incomplete.
## Gaps and fallback plan
Fallback to county portals (Ada, Canyon) for missing counties; not probed.
## Notes for the tool (field mappings, quirks)
Join improvements on PARCEL_ID/FP_ID for year built.
_Checked: 2026-10-14 by west (metadata only). Rows: ID-parcels-public, ID-transit-vrt_
