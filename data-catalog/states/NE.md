# Nebraska (NE) — Data Card
**Assigned tier:** parcels T2 (T1 candidate: Zoning field present, terms ambiguous) · zoning T3 (parcel Zoning field; fill rate unverified) · land use T2 · overall T2
**Primary portal(s):** Nebraska GIS Catalog https://giscat.ne.gov ; service https://giscat.ne.gov/enterprise/rest/services/StatewideParcelsExternal/MapServer/0
**On official challenge list:** no

## Parcels
- Statewide Parcels Current (2024): 1,154,898 features, EPSG:3857, maxRecordCount 2000 NE-parcels-statewide. Fields include Classification_Code, Zoning, Total_Assessed_Value, Land_Value, Improvements_Value, BuildingYear, ImpSF, Sales_Date/Value, Ownership_Type, Parcel_URL. No owner name field seen.
- Terms: 'general use and analysis within the state; authority lies with counties'; description says compiled for official internal use. Treat as unknown until clarified.

## Zoning
- Parcel Zoning field present (coverage unverified without row queries). Omaha zoning layer (19,752 polys) NE-zoning-omaha.

## Land use / land cover
- Not checked.

## Building permits (beyond Census BPS)
- Omaha/Lincoln permits not located.

## Transit (GTFS feeds for major agencies)
- Omaha Metro site reachable; feed not confirmed.

## Other useful (housing inventory, assessments, state housing dashboards)
- None.

## Restrictions & red flags
- Terms ambiguity. HistoricalParcels FeatureServer holds 2018-2022 tax parcels (not probed). TaxParcels2023 path 404 (moved).

## Gaps and fallback plan
- Clarify terms with state office before relying; Omaha zoning as fallback.

## Notes for the tool (field mappings, quirks)
- Request a few fields only; ownership/situs present but no owner name. Zoning textual codes vary by county.

_Checked: 2026-10-14 by midwest (metadata only)_
