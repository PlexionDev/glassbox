# Tennessee (TN) — Data Card
**Assigned tier:** parcels R (Comptroller) / T3 (Davidson only) · zoning T3 (Davidson) · land use R · overall T4 (Davidson T3 pilot possible)
**Primary portal(s):** TN Comptroller GIS https://www.comptroller.tn.gov/office-functions/pa/gisredistricting/redistricting-and-land-use-maps.html ; TNMap ; Nashville Open Data
**On official challenge list:** yes

## Parcels
- **Comptroller parcel downloads** (`TN-parcels-comptroller`, RESTRICTED by project decision).
  - Weekly-updated county shapefiles, gated by a form on the page.
  - The page says: "We do not offer historical downloads, nor any recurring extracts or other automated downloads."
  - The shapefiles can be used commercially. The Assessment_Data_##.dbf table joins via GISLINK (owner, building, land use).
  - Excluded counties (not maintained by the Comptroller): Chester, Davidson, Hamilton, Hickman, Knox, Montgomery, Rutherford, Shelby, Williamson. That leaves 86/95 counties.
- **TNMap "Tennessee Property Boundaries Public Use"** (`TN-parcels-tnmap`).
  - 95/95 counties, **2,141,289** parcels, FeatureServer/0.
  - Same Comptroller source. The description says it is intended for state agencies with approved access → restricted.
  - PII: OWNER, OWNER2, ADDRESS. No land use field.
- **Scriptable alternative:** Metro Nashville Parcels (`TN-parcels-nashville`).
  - 287,581 parcels, with LUCode/LUDesc, Zoning and appraisal fields.
  - PII: Owner, OwnAddr1–3, OwnCity/State/Zip.
  - License: governed by the Metro Open Data Executive Order. No explicit license found → unknown.
- Shelby, Knox (KGIS) and Hamilton: no county-wide open parcel feature service turned up in ArcGIS catalog search. Unverified; check the county portals directly.

## Zoning
Nashville Zoning_Vw: 6,014 districts (ZONE_DESC); Zoning Overlay Districts also published (`TN-zoning-nashville`). No statewide zoning.

## Land use / land cover
Comptroller Land Use Maps (by county/city/year) are map documents, not GIS → restricted (`TN-land_use-comptroller-maps`).

## Building permits (beyond Census BPS)
Nashville Planning Development Applications / Development Tracker services exist (not probed).

## Transit (GTFS feeds for major agencies)
WeGo google_transit.zip HEAD 200, 5.3 MB (`TN-transit-wego`). MATA (Memphis) not checked.

## Other useful (housing inventory, assessments, state housing dashboards)
Comptroller assessment data (restricted).

## Restrictions & red flags
Comptroller bans automated downloads and gates them with a form. TNMap carries the same data with an approved-access note.

## Gaps and fallback plan
Statewide: T4 (national). Pilot: Davidson County T3, once the license is clarified.

## Notes for the tool (field mappings, quirks)
- Nashville: LUCode → use, Zoning → zone; EPSG:2274.
_Checked: 2026-10-15 by official (metadata only)_
