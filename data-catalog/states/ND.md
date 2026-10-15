# North Dakota (ND) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T2 (PrimaryParcelUse) · overall T2
**Primary portal(s):** ND GIS Hub https://www.gis.nd.gov ; services https://services1.arcgis.com/GOcSXpzwBHyk2nog/arcgis/rest/services/NDGISHUB_Parcels/FeatureServer
**On official challenge list:** no

## Parcels
- NDGISHUB Parcels layer 0: 742,310 polygons (EPSG:3857); table 1 Parcels_TaxRoll: 749,004 rows with PrimaryParcelUse, NumberStructures, residential/commercial land+structure values (ND-parcels-statewide, ND-assessment-taxroll).
- Compiled from all 53 counties; maintained by state with weekly refresh attempts (varies by county).

## Zoning
- None found.

## Land use / land cover
- Hub LandUse/LandCover MapServer: GAP 2005/2010, NASS CDL 1997-2021, NLCD, USFWS (ND-landcover-hub).

## Building permits (beyond Census BPS)
- Fargo 2025 building permits item exists (id f139db9dd8974713b84207484ca733a0), not probed.

## Transit (GTFS feeds for major agencies)
- MATBUS guessed URL 404; unverified.

## Other useful (housing inventory, assessments, state housing dashboards)
- None checked.

## Restrictions & red flags
- Tax roll table has OwnerName/OwnerMailingAddress/Owner2* PII fields; request only needed columns.

## Gaps and fallback plan
- Fallback not needed for parcels; zoning from cities.

## Notes for the tool (field mappings, quirks)
- Join parcels to tax roll via GISID. Item last modified 2026-10.

_Checked: 2026-10-14 by midwest (metadata only)_
