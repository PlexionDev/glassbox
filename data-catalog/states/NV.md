# Nevada (NV) — Data Card
**Assigned tier:** parcels R · zoning T4 · land use T4 · overall R
**Primary portal(s):** NV Division of Water Resources https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers ; NDOT https://gis.dot.nv.gov/agsphs/rest/services/Reference/Statewide_Parcels/MapServer
**On official challenge list:** no

## Parcels
- County_Parcels_in_Nevada layer 0: **1,394,188** polygons, EPSG:26911, maxRecordCount 5000; fields only APN, PIN, County, Acres, SiteCity, SourceDate, Website. Source: State Demographer.
- Service text: GIS data for county parcels cannot be shared outside the department under NRS 250; cannot be downloaded. => restricted.
- NDOT 'All Parcels 2018-12-31': 1,293,373; fields include OwnerName, SiteAddress; stale snapshot.
## Zoning
None statewide.
## Land use / land cover
None (no land-use field).
## Building permits (beyond Census BPS)
Not checked (Las Vegas/Clark County, Reno portals not probed).
## Transit (GTFS feeds for major agencies)
RTC Southern Nevada: per Mobility Database; realtime requires registration; terms not read; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
None checked.
## Restrictions & red flags
NRS 250 limits sharing: red flag. Esmeralda County source noted as Regrid in service text (paid aggregator).
## Gaps and fallback plan
Per-county assessor portals (Clark, Washoe) as T3 alternatives: not probed.
## Notes for the tool (field mappings, quirks)
Layer is metadata-visible but not usable; treat as T4 baseline.
_Checked: 2026-10-14 by west (metadata only). Rows: NV-parcels-dwr, NV-parcels-ndot-2018, NV-transit-rtcsnv_
