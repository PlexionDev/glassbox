# Connecticut (CT) — Data Card
**Assigned tier:** parcels T1 · zoning T1 (town zone code per parcel; no district polygons) · land use T1 (State_Use) · overall T1
**Primary portal(s):** CT GeoData https://geodata.ct.gov/ ; CT Open Data https://data.ct.gov/
**On official challenge list:** yes

## Parcels
`CT-parcels-cama`: Connecticut CAMA and Parcel Layer, FeatureServer/0 (services3.arcgis.com/3FL1kr7L4LvwA2Kb), **1,320,686** records, EPSG:6434, maxRecordCount 2000, item size ~4.8 GB. **License CC0-1.0** (confirmed in ArcGIS item licenseInfo and Hub structuredLicense). Also available as WFS, plus 2023 and 2024 vintages.
Key fields: Parcel_ID, Town_Name, COG, **Zone**, **State_Use**, State_Use_Description, **AYB**, EYB, **Living_Area**, Effective_Area, Total_Rooms, Number_of_Bedroom, Occupancy, Land_Acres, Assessed_*/Appraised_*, Sale_Price/Date, CAMA_Collection_Year.
PII fields: Owner, Co_Owner, Mailing_Address, Mailing_City, Mailing_State, Mailing_Zip. Drop these on ingest.
Fill rates (count-only queries): Zone non-empty 1,245,141 (94%); State_Use non-null 1,272,688 (96%); AYB>0 1,149,807 (87%); Living_Area>0 1,147,031 (87%).
Tabular copy on Socrata: rny9-6ak2 (2025, 1,358,338 rows). Its Socrata license field is blank, so the CC0 GIS layer is the one to cite (`CT-parcels-cama-2025-table`).

## Zoning
No statewide zoning-district polygon layer among the CT GIS Office items. The parcel `Zone` field is the statewide zoning signal, but its codes are town-specific and need a per-town crosswalk. The CT Zoning Atlas (Desegregate CT, now part of the National Zoning Atlas) is **restricted** (`CT-zoning-atlas`).

## Land use / land cover
State_Use on parcels. Impervious Surface 2023 is CC0 (`CT-land_cover-impervious-2023`). Other CC0 layers: vacant, public-use and open-space parcel subsets.

## Building permits (beyond Census BPS)
DECD Annual Housing Permit Data By Town, 1990–2025 (stm9-38x4, Public Domain, 170 rows) (`CT-permits-decd-town`). There is also a monthly units-in-structure series (5vjm-esav), last updated in 2022.

## Transit (GTFS feeds for major agencies)
CTtransit: guessed URL 404; unverified (`CT-transit-cttransit`).

## Other useful (housing inventory, assessments, state housing dashboards)
- Affordable Housing by Town 2011–2023 (3udy-56vi, PD), the 8-30g baseline.
- DOH Housing Production Report (6urm-da9a, PD, 555 projects).
- CT Housing Data Hub federated links.

## Restrictions & red flags
Owner PII in the parcel layer. The zoning atlas is restricted.

## Gaps and fallback plan
The town zone-code crosswalk is the main build task. For allowed-use rules, use town ordinances or a hand-built table rather than the atlas.

## Notes for the tool (field mappings, quirks)
- Zone → local_zone, State_Use → use code, AYB → year_built, Living_Area → sqft.
- Paging: 2000 records per request (~661 pages), or use the Hub/Socrata bulk export.
- Town_Name joins to the town layer.
_Checked: 2026-10-15 by official (metadata only)_
