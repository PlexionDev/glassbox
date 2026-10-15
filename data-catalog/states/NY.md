# New York (NY) — Data Card
**Assigned tier:** parcels T3 · zoning T3 (NYC only) · land use T4 · overall **T3**
**Primary portal(s):** NYS GIS Clearinghouse https://gis.ny.gov (gisservices.its.ny.gov); NYC Open Data https://data.cityofnewyork.us
**On official challenge list:** no

## Parcels
- NYS Tax Parcels Public (2025 roll): 38 of 62 counties gave permission to share; 3,827,530 polygons.
- Useful fields: PROP_CLASS, YR_BLT, SQFT_LIVING, SEWER_TYPE, WATER_SUPPLY.
- PII: PRIMARY_OWNER, MAIL_ADDR.
- Non-sharing counties must be obtained from each county. `NY-parcels-nys-public`
- NYC: PLUTO (Socrata 64uk-42ks, updated 2026-08) has ZoneDist1-4, UnitsRes, ResidFAR, BuiltFAR. `NY-parcels-nyc-pluto`

## Zoning
- No statewide zoning. NYC zoning comes via PLUTO and the DCP zoning districts.
- Elsewhere zoning is local only (not cataloged).

## Land use / land cover
- No state product found. Use NLCD (national).

## Building permits (beyond Census BPS)
- NYC DOB Permit Issuance (ipu4-2q9a) and DOB NOW Approved Permits (rbx6-tga4), daily. Applicant/owner fields are PII. `NY-permits-nyc-dob`

## Transit (GTFS)
- MTA subway GTFS: HEAD 200, 5.6 MB, downloadable without a key. Terms page returned 403 (unverified). `NY-transit-mta`

## Other useful
- NYS Building Footprints (62-county overview; sources: Microsoft, open data, NYSERDA). `NY-building_footprints-nys`

## Restrictions & red flags
- About 24 counties withhold parcels. NYC Open Data has no per-view license field; the NYC Terms of Use apply.

## Gaps and fallback plan
- NYC runs near T1 (PLUTO).
- The 38 sharing counties run at T3 parcels with no zoning.
- The rest falls back to T4.

## Notes for the tool (field mappings, quirks)
- Parcel key is SWIS+SBL. maxRecordCount 50000 (large).
- PROP_CLASS 2xx = residential (210 1-family, 220 2-family, 230 3-family, 411 apartments).
_Checked: 2026-10-15 by northeast (metadata only)_
