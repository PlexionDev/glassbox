# Iowa (IA) — Data Card
**Assigned tier:** parcels T3 (stale statewide 2017) · zoning T4 · land use T4 · overall T3
**Primary portal(s):** Iowa Geodata hub https://geodata.iowa.gov ; Univ. of Iowa parcel list https://iro.uiowa.edu/esploro/outputs/dataset/Iowa-Parcel-Geospatial-Data/9984572782802771
**On official challenge list:** no

## Parcels
- Statewide parcels exist only as a frozen Nov 2017 snapshot: 2,450,589 features, fields COUNTYNAME, STATEPARID, PARCELNUMB, PARCELCLAS, DEEDHOLDER IA-parcels-statewide-2017. Source server deprecated.
- Current data: county services listed on the Univ. of Iowa page (not enumerated). Iowa DOT hosts only auction parcels.

## Zoning
- None found.

## Land use / land cover
- High Resolution Land Cover 2009 (county downloads) on geodata.iowa.gov IA-landcover-hires-2009 (not probed).

## Building permits (beyond Census BPS)
- Not searched beyond Des Moines (nothing found).

## Transit (GTFS feeds for major agencies)
- DART/other feeds: guessed URLs 404; unverified.

## Other useful (housing inventory, assessments, state housing dashboards)
- Iowa Finance Authority not checked.

## Restrictions & red flags
- DEEDHOLDER is an owner-name field.

## Gaps and fallback plan
- Fallback: 2017 baseline + per-county services for target counties.

## Notes for the tool (field mappings, quirks)
- PARCELCLAS gives coarse class (R/C/I/A) probably; code list not retrieved.

_Checked: 2026-10-14 by midwest (metadata only)_
