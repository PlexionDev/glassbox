# New Jersey (NJ) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T2 · overall **T2**
**Primary portal(s):** NJGIN / NJOGIS https://njogis-newjersey.opendata.arcgis.com ; NJDEP GIS (services1.arcgis.com/QWdNfRs7lkPq4g4Q)
**On official challenge list:** no

## Parcels
- Parcels and MOD-IV Composite: all 21 counties, 3,481,240 polygons, edited 2026-08.
- Useful fields: PROP_CLASS, BLDG_CLASS, DWELL, COMM_DWELL, YR_CONSTR, CALC_ACRE.
- PII: OWNER_NAME, ST_ADDRESS. Bulk file via NJOGIS hub. `NJ-parcels-modiv-composite`

## Zoning
- No statewide zoning layer found (zoning is set by 564 municipalities).

## Land use / land cover
- NJDEP LU/LC 2020: 699,777 polygons. Residential density classes, impervious, and 2015→2020 change. `NJ-land_use-lulc2020`

## Building permits (beyond Census BPS)
- DCA Construction Reporter (municipal permits and COs, monthly).
- The page says the program is changing and points to a "Development Trend Viewer". Scriptability unverified. `NJ-permits-dca-construction`

## Transit (GTFS)
- NJ TRANSIT developer tools need registration/login. `NJ-transit-njtransit` (R)

## Other useful
- MOD-IV DWELL counts give a parcel-level housing inventory.

## Restrictions & red flags
- NJDEP Data Distribution Agreement:
  - redistribute only with full metadata
  - mandatory credit/disclaimer sentence
  - keep the CRS
  - Attribution-type terms; flag for review.
- NJOGIS asks for acknowledgement.

## Gaps and fallback plan
- T2: MOD-IV parcels × LULC 2020.
- Zoning effects via land-use density proxies. Permits from BPS until the DCA viewer is confirmed.

## Notes for the tool (field mappings, quirks)
- PAMS_PIN is the key. PROP_CLASS 2 = residential, 4C = apartments.
- LULC codes 1110–1140 = residential density bands. CRS EPSG:3424 (NJ ft).
_Checked: 2026-10-15 by northeast (metadata only)_
