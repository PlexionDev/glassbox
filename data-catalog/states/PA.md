# Pennsylvania (PA) — Data Card
**Assigned tier:** parcels T3 (near-T2 via PASDA compiled layer) · zoning T3 (county patchwork) · land use T3 · overall T3
**Primary portal(s):** PASDA https://www.pasda.psu.edu/ (services: https://mapservices.pasda.psu.edu/server/rest/services/pasda , https://apps.pasda.psu.edu/arcgis/rest/services); WPRDC https://data.wprdc.org ; OpenDataPhilly https://opendataphilly.org ; DVRPC https://catalog.dvrpc.org
**On official challenge list:** yes (PASDA DCNR originator link resolves: 170 DCNR datasets, geology/forests/parks — none housing-relevant)

## Parcels
- No state-agency parcel layer (PEMA, PennDOT, DCNR, data.pa.gov: none found). Parcels are a county function.
- PASDA compiles **"Pennsylvania Parcels (Available)"**: 4,396,176 polygons, fields PIN/Source/Date only, county-by-county as available (Philadelphia, Adams, Franklin, etc. included; 12 of the 34 counties checked have 0 records). `PA-parcels-pasda-statewide`
- PASDA also hosts ~47 county parcel datasets with full attributes (MapServer + direct zip). Rows `PA-parcels-{county}`.
- Several counties sell parcels or forbid redistribution (Beaver, Armstrong, Greene, Berks, Chester, Juniata — see red flags).

## Zoning
- **No government-run statewide PA zoning atlas exists.** The "Pennsylvania Zoning Atlas" is the National Zoning Atlas project (restricted; Pittsburgh metro in progress). PHFA's 2024 Housing Forum session 12A was an NZA presentation. DCED's Housing Action Plan proposes model zoning provisions but publishes no zoning data layer. `PA-zoning-nza-pa`
- No statewide municipal zoning-ordinance inventory found as data. DCED Municipal Statistics (munstats.pa.gov) collects land-use/planning answers but the host did not resolve at check time (unverified). Center for Rural PA: research reports only (1999 survey: ~57% of municipalities zoned).
- County compiled zoning polygons (scriptable): Bucks, Delaware, Centre, Carbon (2020), Adams (county server); Clinton (county-administered munis only). Also on PASDA (other agent's counties): Montgomery, York, Snyder, Union. Chester County has a working zoning layer but restrictive terms. Allegheny: WPRDC municipal land-use ordinance table (CC0) + Pittsburgh zoning.

## Land use / land cover
- Chesapeake Bay LULC 1 m (USGS 2024 edition, CC0) covers PA's Susquehanna/Potomac counties. `PA-land_cover-chesbay-lulc`
- DVRPC Land Use 2023 (Bucks, Chester, Delaware, Montgomery, Philadelphia; disclaimer + attribution). `PA-land_use-dvrpc-2023`
- SPC Land Use/Land Cover 2010 for 10 SW counties on PASDA (license blank). `PA-land_use-spc-2010`
- County: Centre Land Use (2026), Allegheny Landuse 2006; Berks Future Land Use only.

## Building permits (beyond Census BPS)
- No statewide permit data (UCC enforced locally; L&I has no open permit dataset found). `PA-permits-statewide-none`
- Philadelphia L&I Building & Zoning Permits 2007– (City of Philadelphia license). Pittsburgh PLI Permits (CC-BY, contains owner_name). `PA-permits-phila-li`, `PA-permits-pgh-pli`

## Transit (GTFS feeds for major agencies)
- SEPTA GTFS on GitHub septadev/GTFS — license not specified. PRT GTFS archive on WPRDC (CC-BY); PRT developer page now 404. rabbittransit (Harrisburg/York) and LANTA feeds via Mobility Database, terms unread.

## Other useful (housing inventory, assessments, state housing dashboards)
- Allegheny assessments (WPRDC, CC0); Allegheny building footprints 601,869 (PASDA); PennDOT municipal boundaries 2,567 polygons with DCED_ID/FIPS. DEP Act 537 plan-status map (municipal level; no statewide sewer service areas). Adams sewer service area layer (county server).

## Restrictions & red flags
- Chester: county GIS Access Policy forbids duplication/sharing without written consent, while PASDA metadata says "None" — treat as restricted.
- Berks: original-format data may not be redistributed. Juniata: educational/demo only, no redistribution. Greene: bulk parcels sold. Beaver: fee, purchaser-only. Armstrong: request form (unverified).
- Robots: WPRDC and DVRPC CKAN disallow `/api/` (DVRPC crawl-delay 10). Use dataset HTML pages or the ArcGIS services.
- National Zoning Atlas: restricted, not core.

## Gaps and fallback plan
- Parcels: use PASDA compiled layer for geometry, county PASDA layers for attributes; for Elk, Jefferson, Beaver, Armstrong (and Delaware/Clarion/Clearfield until verified) fall back to national data.
- Zoning: county patchwork only; elsewhere fall back to land-use proxies (Chesapeake LULC/DVRPC/SPC) or national.

## Notes for the tool (field mappings, quirks)
- PASDA county layers are NAD83 (EPSG:4269), maxRecordCount 2000 typical; layer names carry YYYYMM vintages and service layer ids change with updates — resolve by name.
- Direct zips: `https://www.pasda.psu.edu/download/{org}/{File}{YYYYMM}.zip` (Allegheny parcels 115 MB). No login; PASDA robots.txt absent.
- Cameron County republishes parcels under a new AGOL URL periodically.
- Zoning field names: Bucks ZoningAbbr/GenZoning; Delaware Zoning_Cod/OVERALL_CA; Centre Code/Category; Carbon ZONE/ZNDESC; Adams ZONING/Zoning_Type.

## County coverage
See [../pa-counties.md](../pa-counties.md) for the 67-county table.
- Parcels scriptable: **50 of 67** — open or disclaimer-only terms: 35; no terms published: 9 (Cameron, Clinton, Huntingdon, Lackawanna, Lawrence, Northampton, Pike, Sullivan, Susquehanna); restrictive terms: 6 (Berks, Chester, Greene, Juniata, Lehigh, Wyoming).
- Parcels blocked (sold / form / login): 9 (Armstrong, Beaver, Lebanon, Luzerne, Potter, Schuylkill, Tioga, Wayne, Westmoreland). None found or unverified: 8 (Clarion, Clearfield, Delaware, Elk, Jefferson, McKean, Northumberland, Somerset).
- Countywide or compiled zoning, scriptable: **10** (Adams, Bucks, Carbon, Centre, Delaware, Montgomery, Philadelphia, Snyder, Union, York); partial: 7 (Allegheny, Clinton, Erie, Schuylkill, Venango, Warren, Wyoming). Blocked: Chester, Lancaster, Lehigh.
- Existing land use layer, scriptable: **20** (Allegheny, Armstrong, Beaver, Bucks, Butler, Centre, Chester, Delaware, Fayette, Greene, Indiana, Lancaster, Lawrence, Montgomery, Philadelphia, Snyder, Union, Washington, Westmoreland, York). Statewide fallback: NLCD; the 1 m Chesapeake Bay land use (CC0) covers the Susquehanna/Potomac-basin counties.
- No statewide parcel attributes, no state-run zoning atlas, no statewide permit data (Census BPS is the statewide permit source).

_Checked: 2026-10-15 by pa-a (metadata only)_
