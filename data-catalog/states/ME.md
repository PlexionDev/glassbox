# Maine (ME) — Data Card
**Assigned tier:** parcels T3 (partial statewide) · zoning T4 · land use T4 · overall **T3**
**Primary portal(s):** Maine GeoLibrary / MEGIS https://www.maine.gov/geolib/ (services1.arcgis.com/RbMX0mRVOFNTdLzd)
**On official challenge list:** no

## Parcels
- Maine Parcels Organized Towns: 708,382 polygons, edited 2026-08. Voluntary town contributions, so partial.
- Fields: TOWN, MAP_BK_LOT, PROP_LOC. Ownership is in a separate ADB table (not checked). License: "Public; user assumes risk". `ME-parcels-organized-towns`
- Unorganized Territory parcels are a separate product (not checked).

## Zoning
- No statewide zoning. Shoreland zoning layers exist piecemeal (third-party hosted).

## Land use / land cover
- MELCD 1999–2001 image service (dated). `ME-land_cover-melcd` Use NLCD.

## Building permits (beyond Census BPS)
- None found.

## Transit (GTFS)
- Greater Portland METRO: Mobility Database mdb-2642. `ME-transit-gpmetro`

## Other useful
- None verified.

## Restrictions & red flags
- None on license. Coverage gaps by town (count of participating towns not determined).

## Gaps and fallback plan
- T3 in participating towns. National data elsewhere.

## Notes for the tool (field mappings, quirks)
- No use or value fields on polygons, so parcels give geometry only. CRS EPSG:26919.
_Checked: 2026-10-15 by northeast (metadata only)_
