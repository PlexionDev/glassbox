# Vermont (VT) — Data Card
**Assigned tier:** parcels T1 · zoning R (state-hosted atlas, no license) · land cover T2 · overall **T2** (T1 if ACCD licenses the zoning atlas)
**Primary portal(s):** VCGI / Vermont Open Geodata https://geodata.vermont.gov (services1.arcgis.com/BkFxaEFNwHqX3tAw)
**On official challenge list:** no

## Parcels
- Statewide Standardized Parcel Data: 344,029 polygons, edited 2026-10. Grand-list fields CAT, RESCODE, REAL_FLV, HSDECL, E911ADDR.
- PII: OWNER1/2, ADDRGL1/2. `VT-parcels-vcgi`
- A Data Status layer gives per-town currency.

## Zoning
- Vermont Zoning Public View (ACCD): 1,746 districts with housing-typology permissions, min lot and max density by 1–5+ family, and water/transit connection flags. `VT-zoning-accd-atlas`
- It derives from UVM volunteers using NZA methodology and carries no license. Treat as restricted until confirmed. The UVM copy on VCGI has 1,736 rows.

## Land use / land cover
- Base Land Cover 2016 (0.5 m) and impervious change 2016–2022 polygons. `VT-land_cover-baselc2016`

## Building permits (beyond Census BPS)
- None found. Vermont has no statewide building code permit system for 1–2 family homes, so BPS coverage is weak.

## Transit (GTFS)
- Statewide GTFS reportedly at vermont-gtfs.org (unverified). Low priority. `VT-transit-gtfs`

## Other useful
- E911 site/address points on VCGI (not probed).

## Restrictions & red flags
- The zoning atlas license is unknown and NZA-derived; this is the main blocker.

## Gaps and fallback plan
- T2: parcels × land cover.
- Ask ACCD for an explicit open license on the zoning view. That would lift VT to T1.

## Notes for the tool (field mappings, quirks)
- SPAN is the parcel key. JXTN = jurisdiction in the zoning view. CRS EPSG:32145 / 6589.
_Checked: 2026-10-15 by northeast (metadata only)_
