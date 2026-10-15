# California (CA) — Data Card
**Assigned tier:** parcels T3 · zoning T1 · land use T4 · overall T3
**Primary portal(s):** California Open Data https://data.ca.gov ; State GIS https://gis.data.ca.gov ; OPR zoning https://services8.arcgis.com/Xr1lDrwMv89PhjD9
**On official challenge list:** no

## Parcels
No statewide parcel layer found (searches of gis.data.ca.gov; ParcelQuest is paid). County assessor layers (e.g., LA County Assessor parcels mirrored on agency servers) not probed - unverified.
## Zoning
- California Statewide Zoning North/South (OPR/Land Use and Climate Innovation): 264,417 + 304,324 polygons, 535 of 539 jurisdictions, EPSG:3857, fields County, Jurisdiction, Code, Description, Classkey, ucd_number, ucd_description, New_Class, Source, Date, Version. Item license blank; informational/no-warranty text; edited 2024-12-19.
- https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-north (and -south).
## Land use / land cover
New_Class harmonized zone class is the closest statewide land-use proxy.
## Building permits (beyond Census BPS)
- HCD Housing Element APR dataset (Tables A, A2, C, D...): https://data.ca.gov/dataset/housing-element-annual-progress-report-apr-data-by-jurisdiction-and-year ; license 'not specified'; Table A 91 MB, A2 293 MB. Stage-by-stage unit pipeline.
- LA City permits 2020+ (pi9x-tg5x) 417,744 rows, license none stated; SF Building Permits (i98e-djp9) PDDL.
## Transit (GTFS feeds for major agencies)
SFMTA GTFS: click-through Transit Data License Agreement (revocable). BART developer license; LA Metro developer.metro.net (HTTP 403): not read; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
HCD APR Dashboard exists (per HCD presentation); not probed. RHNA Progress Report dataset on data.ca.gov also exists.
## Restrictions & red flags
data.ca.gov robots.txt disallows /api/; I used one CKAN package_show call on that path for metadata before checking robots (3 calls). No further use.
## Gaps and fallback plan
Parcels: county-level only. Zoning license should be clarified before publishing derived layers.
## Notes for the tool (field mappings, quirks)
APR is self-reported jurisdiction-level; use to validate permit outcomes. Zoning files are dissolved polygons: not parcel-level.
_Checked: 2026-10-14 by west (metadata only). Rows: CA-parcels-none, CA-zoning-opr-north, CA-zoning-opr-south, CA-permits-hcd-apr, CA-permits-la-city, CA-permits-sf, CA-transit-sfmta_
