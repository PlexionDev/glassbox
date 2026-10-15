# Rhode Island (RI) — Data Card
**Assigned tier:** parcels T3 · zoning T1 (statewide, open) · land use T2 · overall **T2** (statewide zoning + land use, parcel-free)
**Primary portal(s):** RIGIS https://www.rigis.org/ (hosted on ArcGIS org `services2.arcgis.com/S8zZg9pg23JUEexQ`, 466 services); RI DOA server https://risegis.ri.gov/hosting/rest/services
**On official challenge list:** yes (demo state)

## Parcels
- **No statewide public parcel layer — confirmed.** RIGIS/DSP "Statewide Parcel Initiative" (`RIDOA/Municipal_Parcel_Survey_Progress`, 39 rows) is a survey toward aggregating 39 town layers into the RI Digital Parcel Standard. `RI-parcels-statewide-initiative`
- RIDOH compiled 37/39 town layers (2014–2021 vintages; no Warwick, Little Compton), but the service returns **499 Token Required**. `RI-parcels-ridoh-compilation` (R)
- Scriptable municipal parcels (public ArcGIS REST, counts via returnCountOnly):
  - Providence 44,346, with NumUnits/YearBuilt/ZONING/StateUse. `RI-parcels-providence`
  - Cranston 36,632 (RIGIS-format CAMA). `RI-parcels-cranston`
  - South Kingstown 12,706 (Zone, ResUnits_2024, holding capacity). `RI-parcels-southkingstown`
  - East Greenwich 5,604. `RI-parcels-eastgreenwich`
  - Westerly needs a token. `RI-parcels-westerly`
  - Pawtucket's public CAMA layer holds only 63 rows, so it is not usable.
- Providence also posts a full GIS file-geodatabase package (item 7e359fc5…, 56 MB). Its Socrata parcels are stale (2014–2017, ODC-PDDL).
- The per-town vintage index is `RIDOA/MuniGIS_Resources` (39 rows, Aug 2021). It includes contact fields (PII), so use only the vintage/URL fields. `RI-other-munigis-index`

## Zoning
- **Statewide generalized zoning exists and is open** (Land Use 2050 project, DSP + HR&A/Go Consulting):
  - `RI_Zoning/FeatureServer/1`: 15,733 district polygons. Fields CZONE_CODE (statewide class), ZONE_CODE, DENSITY, MIN_LOT_SF, MIN_LOT_CAT, MUNI_CODE. Edited 2026-03.
  - Layer 0: 1,639 overlays.
  - Rows: `RI-zoning-statewide-dsp`, `RI-zoning-overlays-dsp`
  - RIGIS license (as-is; acknowledge RIGIS + producer) → license_ok=yes.
- Local copies: Providence base zoning 479 + TOD overlay; Cranston zoning 2,482 with ordinance refs.
- The RI Zoning Atlas (NZA/HousingWorks RI, 2023) exists for all 39 towns but is restricted. `RI-zoning-nza`
- No municipal-level zoning compilation from the 2024–25 reforms was found beyond the DSP layer.

## Land use / land cover
- LULC 2020: 68,618 polygons, Anderson L-III. Prior vintages 1988/1995/2003-04/2011. `RI-land_cover-lulc2020`
- Statewide Current Land Use (CLU): 48,033 polygons, merged from municipal submissions; GENCAT_2050. `RI-land_use-clu-statewide`
- Land Use 2025 plan (2006): `RI-land_use-lu2025-plan`
- Sewered Areas (21; RIDEM) `RI-other-sewered-areas`. Also on the RIGIS org: Urban Services Boundary and Growth Centers.
- Impervious surface (RIGIS 2011 raster): not probed (rigis.org Crawl-delay 60).

## Building permits (beyond Census BPS)
- No scriptable statewide permit dataset.
- Press reports BPS undercounts RI: Providence 2023 BPS 5 units vs 331 locally (unverified directly).
- HousingWorks RI Fact Book compiles local counts (PDF). `RI-permits-housingworks-factbook`
- A statutory annual CO snapshot exists (location unverified).
- Providence DIS permits 2009–2018 on Socrata (PDDL, stale).
- RI Dept of Housing dashboard covers state-funded projects only. `RI-housing_inventory-dashboard`

## Transit (GTFS)
- RIPTA: Mobility Database mdb-624 (official, ~59 routes), producer URL ripta.com/RIPTA-GTFS.zip.
- ripta.com returns 403 to our UA, so the license is unverified. `RI-transit-ripta`

## Other useful
- E-911 Address Points 2026: 420,441 points with unitid and parcelid. This is the best statewide stand-in for parcels and units. `RI-other-e911-addresspoints`
- RIGIS 2022 lidar building footprints: 462,745. `RI-building_footprints-rigis2022`

## Restrictions & red flags
- Every RIGIS item carries a "preliminary planning purposes only" caveat. Attribution is required.
- StoryMapWebLayer item (zoning × land cover, RIPTA ½-mi buffers) is labeled "DO NOT MAKE AVAILABLE FOR DOWNLOAD", so don't use it.
- Municipal parcel layers expose owner name/address fields (PII). Drop them on ingest.
- RIDOH and Westerly layers need a token. rigis.org robots: Crawl-delay 60.

## Gaps and fallback plan
- Parcel-free path: statewide zoning polygons (density/min-lot) × LULC 2020/CLU × E-911 address points (units) × footprints × sewer areas.
- Add municipal parcels where public (Providence, Cranston, SK, EG) as a T3 overlay.
- Use BPS place-level files for permits (Census NE region place files exist through 2608; ne2025a.txt 848 KB). Flag the undercount.

## Notes for the tool (field mappings, quirks)
- CRS EPSG:3438 (RI State Plane ft). maxRecordCount 2000. MUNI_CODE joins zoning, CLU and E-911 (municipality).
- CZONE_CODE is the harmonized class; DENSITY + MIN_LOT_SF give capacity.
- Municipal parcels follow RI Digital Parcel Standard names (MuniUseCode, StateUse, NumUnits).
_Checked: 2026-10-15 by northeast (metadata only)_

## Outcome data caveat
Census BPS undercounts Rhode Island permits by roughly a third to a half (2023–2025), unevenly by town; see `../ledger.md` (outcome-data quality notes) and docs/DECISIONS.md D-037. New Hampshire is the flagged fallback demo state.
