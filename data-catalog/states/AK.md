# Alaska (AK) — Data Card
**Assigned tier:** parcels T3 · zoning T4 · land use T4 · overall T3
**Primary portal(s):** Alaska DFFP statewide compilation https://services1.arcgis.com/7HDiw78fcUiM2BWn/arcgis/rest/services/AK_Parcels/FeatureServer ; DNR OpenData https://arcgis.dnr.alaska.gov/arcgis/rest/services/OpenData
**On official challenge list:** no

## Parcels
- AK_Parcels (DFFP compiler): **415,656** polygons, EPSG:3857, 933 MB item, active edits Oct 2026. Fields: parcel_id, owner, alt_owner (PII), property_type, property_use, land_value, building_value, total_value, local_gov. Not authoritative; originating local governments retain licensing/attribution.
- DNR OpenData layers cover state-owned/managed land only.
## Zoning
None statewide.
## Land use / land cover
property_use field.
## Building permits (beyond Census BPS)
Not checked (Anchorage permit portal not probed).
## Transit (GTFS feeds for major agencies)
Anchorage People Mover GTFS not located (Mobility Database 'People Mover' entry is an Oregon feed: do not use).
## Other useful (housing inventory, assessments, state housing dashboards)
None checked.
## Restrictions & red flags
Per-borough licensing varies; credit originating agency.
## Gaps and fallback plan
Boroughs included not enumerated (unverified). Fallback T4 for missing ones.
## Notes for the tool (field mappings, quirks)
local_gov field identifies source borough/municipality.
_Checked: 2026-10-14 by west (metadata only). Rows: AK-parcels-dffp_
