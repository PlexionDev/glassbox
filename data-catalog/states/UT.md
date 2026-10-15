# Utah (UT) — Data Card
**Assigned tier:** parcels T2 · zoning T4 (none statewide) · land use T2 (LIR PROP_CLASS) · overall T2
**Primary portal(s):** UGRC SGID https://gis.utah.gov/products/sgid/ ; parcels https://gis.utah.gov/products/sgid/cadastre/parcels/
**On official challenge list:** yes

## Parcels
- **Basic parcels** (`UT-parcels-sgid-basic`): one FeatureServer per county for all 29 counties (services1.arcgis.com/99lidPhWCzftIe9K/…/Parcels_{County}). The sum of 28 county counts is ≈1,538,715 (one count request failed). Open SGID (PostGIS) mirrors it.
- **LIR parcels** (`UT-parcels-sgid-lir`): 29 Parcels_{County}_LIR services, with LIR vintages from 2020 to 2026 depending on county. Salt Lake LIR has 399,432 records.
  - Standard fields: PROP_CLASS, PROP_TYPE, PRIMARY_RES, HOUSE_CNT, BUILT_YR, EFFBUILT_YR, BLDG_SQFT, FLOORS_CNT, TOTAL_MKT_VALUE, PARCEL_ACRES.
  - No owner fields → has_pii no.
- **License:** UGRC as-is disclaimer only → yes.

## Zoning
No statewide zoning in SGID (searched UtahAGRC items). Any Utah Zoning Atlas would fall under the National Zoning Atlas → restricted; not verified here.

## Land use / land cover
Water Related Land Use (`UT-land_use-wrlu`, coarse). LIR PROP_CLASS is the main parcel-level use signal.

## Building permits (beyond Census BPS)
Not checked at state level.

## Transit (GTFS feeds for major agencies)
UTA: guessed URL 404; unverified (`UT-transit-uta`).

## Other useful (housing inventory, assessments, state housing dashboards)
**Housing Unit Inventory** (`UT-housing_inventory-hui`):
- **702,461** records; WFRC/MAG/UGRC; EPSG:3857.
- Fields: UNIT_ID, TYPE, SUBTYPE, UNIT_COUNT, DUA, ACRES, TOT_BD_FT2, TOT_VALUE, APX_BLT_YR, BLT_DECADE, CITY, COUNTY, SUBCOUNTY, IS_OUG, EVAL_DATE.
- Covers the most urban counties (exact list not enumerated). An excellent calibration target.

## Restrictions & red flags
None beyond the as-is disclaimer.

## Gaps and fallback plan
Zoning is the gap. Use HUI DUA/TYPE as a proxy for existing density, and LIR PROP_CLASS as land use.

## Notes for the tool (field mappings, quirks)
- LIR schema is standard across counties, but quality and vintage vary.
- Services are per county, so loop over 29.
_Checked: 2026-10-15 by official (metadata only)_
