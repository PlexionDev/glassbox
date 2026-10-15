# Maryland (MD) — Data Card
**Assigned tier:** parcels T1 · zoning T1 (generalized) · land use T2 (dated) · overall **T1**
**Primary portal(s):** MD iMAP https://geodata.md.gov (mdgeodata.md.gov); MD Dept of Planning (mdpgis.mdp.state.md.us)
**On official challenge list:** no

## Parcels
- MD Parcel Boundaries (SDAT + MDP): 24/24 jurisdictions, 2,288,725 polygons.
- Useful fields: ZONING (local code), LU, RESITYP, YEARBLT, BLDG_UNITS, CT2020.
- PII: owner address fields. `MD-parcels-imap-boundaries`
- Parcel Points (MD_PropertyData/0): 2,396,022.

## Zoning
- MDP Generalized Zoning 2021: 5,774 polygons; GENZONE, GENZONE_CAT, JURSCODE.
- 2025 draft: 2,257 polygons, adds ZONING and OVERLAY.
- Planning-use caveat only. `MD-zoning-mdp-generalized`

## Land use / land cover
- MDP LU/LC 2010 (old). The county summary layer has 24 rows. `MD-land_use-mdp2010`

## Building permits (beyond Census BPS)
- None verified. MDP publishes residential permit reports (format unverified). County Accela feeds exist (e.g., Carroll).

## Transit (GTFS)
- MDOT MTA local bus GTFS: HEAD 200, 12 MB, 2026-09. Terms unverified. `MD-transit-mdotmta`

## Other useful
- Parcel CT2020/BG2020 fields allow direct ACS joins.

## Restrictions & red flags
- geodata.md.gov returned 503 (maintenance) once; mdgeodata.md.gov worked.
- MapServer maxRecordCount 1000 on parcels.

## Gaps and fallback plan
- T1: parcels × generalized zoning. Land use is dated, so use parcel LU or NLCD.

## Notes for the tool (field mappings, quirks)
- Key ACCTID + JURSCODE. GENZONE categories are harmonized statewide.
- The 2025 draft CRS is EPSG:26985.
_Checked: 2026-10-15 by northeast (metadata only)_
