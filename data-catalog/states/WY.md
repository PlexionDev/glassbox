# Wyoming (WY) — Data Card
**Assigned tier:** parcels T3 · zoning T4 · land use T4 · overall T3
**Primary portal(s):** Wyoming Geospatial Hub (framework layers); WY DEQ GIS https://gis.deq.wyo.gov/arcgis/rest/services
**On official challenge list:** no

## Parcels
- WY_PRIVATE_PARCELS MapServer (DEQ) advertises 'all private parcels across Wyoming' (copyright: county assessors + state DOR) but the service JSON lists zero layers and a layer-0 metadata/count request errors (HTTP 500/400): **unverified/unusable**.
- Geospatial Hub lists no parcels in search snippets. 23 counties self-publish; none probed.
- Gap pass: Laramie County assessor parcels (45,920) public REST at maps.laramiecounty.com; 'display purposes only' disclaimer (WY-parcels-laramie). Casper (Natrona) has a Parcel MapServer, not counted (WY-parcels-natrona-teton). Teton: nothing confirmed.

## Zoning
None found.
- Gap pass: Not probed.

## Land use / land cover
None found.
## Building permits (beyond Census BPS)
Not checked.
## Transit (GTFS feeds for major agencies)
Not checked (Cheyenne, Casper, Jackson START Bus not probed).
## Other useful (housing inventory, assessments, state housing dashboards)
None checked.
## Restrictions & red flags
Aggregators only (not usable). DEQ service may be internal.
## Gaps and fallback plan
Fallback T4.
## Notes for the tool (field mappings, quirks)
Nothing to map.
_Checked: 2026-10-14 by west (metadata only). Rows: WY-parcels-deq_
_Gap pass: 2026-10-14 by gaps (metadata only)_
