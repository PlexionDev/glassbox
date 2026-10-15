# Delaware (DE) — Data Card
**Assigned tier:** parcels T2 · zoning T3 · land use T2 · overall **T2** (with point-level permits)
**Primary portal(s):** Delaware FirstMap https://firstmap.delaware.gov (enterprise.firstmap.delaware.gov)
**On official challenge list:** no

## Parcels
- Delaware State Parcels 2.0: 3/3 counties, 454,603 polygons. Geometry only (PIN, ACRES, COUNTY). `DE-parcels-firstmap`
- Attributes are in the county services (New Castle, Kent, Sussex), listed in FirstMap; not verified here.

## Zoning
- The state DE_Municipal_Zoning service holds only Lewes (2,751). `DE-zoning-municipal-firstmap`
- County zoning lives on county servers (not verified).

## Land use / land cover
- LULC 2007/2012/2017/2022 (2022: 63,200 polygons; UVM SAL). Impervious polygons in a separate service. `DE-land_cover-lulc2022`

## Building permits (beyond Census BPS)
- **OSPC Building Permits 2008–present:** 79,000 points with R_UNITS, NR_SF, P_YEAR, JURISDICTION, PARCEL_ID, statewide. Strong calibration source. `DE-permits-ospc-points`

## Transit (GTFS)
- DART First State: Mobility Database mdb-1235 (official). Agency URL returned 403; terms unverified. `DE-transit-dart`

## Other useful
- Same service as the permits: Development Applications, PLUS project areas, Downtown Development Districts.

## Restrictions & red flags
- State disclaimer only; no license problems found.

## Gaps and fallback plan
- T2 statewide (parcels + LULC + permits).
- Add county zoning (3 jurisdictions plus municipalities) for T1-like coverage. Only 3 counties, so the effort is small.

## Notes for the tool (field mappings, quirks)
- PIN joins permits↔parcels. CRS EPSG:3857 in REST.
_Checked: 2026-10-15 by northeast (metadata only)_
