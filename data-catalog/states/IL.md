# Illinois (IL) — Data Card
**Assigned tier:** parcels T3 (Cook only verified) · zoning T4 · land use T3 (CMAP metro) · overall T3
**Primary portal(s):** Cook County data catalog https://datacatalog.cookcountyil.gov ; Chicago https://data.cityofchicago.org ; state portal https://data.illinois.gov
**On official challenge list:** no

## Parcels
- No statewide parcel layer (search of ISGS clearinghouse/state portal found none; unverified exhaustively).
- Cook County Assessor Parcel Universe (nj4t-kc8j, 124 columns incl. class, township, lon/lat) IL-parcels-cook-universe; geometry via Clerk 'ccgisdata - Parcel 2021' (77tz-riq7, terms: see Terms of Use).

## Zoning
- No statewide layer. Chicago zoning dataset id p8va-airx is deprecated (2014); current layer not located.

## Land use / land cover
- CMAP Land Use Inventory (parcel-derived, 7 counties, 2020 and 2023 vintages) IL-landuse-cmap; terms unverified.

## Building permits (beyond Census BPS)
- Chicago Building Permits: 847,004 records, 122 columns IL-permits-chicago; terms of use not confirmed permissive.

## Transit (GTFS feeds for major agencies)
- CTA (restricted developer agreement) IL-transit-cta; Metra https://schedules.metrarail.com/gtfs/schedule.zip (716 KB) IL-transit-metra.

## Other useful (housing inventory, assessments, state housing dashboards)
- Cook Assessor residential characteristics (x54s-btds): char_yrblt, char_apts, char_bldg_sf IL-assessment-cook-resid-chars. IHDA https://www.ihda.org/ (root only).

## Restrictions & red flags
- CTA agreement required. Chicago permits have applicant/contractor name columns.

## Gaps and fallback plan
- Fallback: collar-county open data (not cataloged); Cook + Chicago cover large share of state population.

## Notes for the tool (field mappings, quirks)
- Join Cook parcels via pin/pin10 across Assessor datasets.

_Checked: 2026-10-14 by midwest (metadata only)_
