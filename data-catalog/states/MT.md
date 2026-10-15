# Montana (MT) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T4 · overall T2
**Primary portal(s):** Montana State Library https://msl.mt.gov/geoinfo/ ; MSL service https://gisservice.mt.gov/ArcGIS/rest/services/msdi_cadastral_map_v1/MapServer ; DNRC mirror https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0
**On official challenge list:** no

## Parcels
- Montana Cadastral Framework, layer 1 'Montana Parcels': **921,301** polygons (DNRC mirror 921,006), EPSG:6514/32100, maxRecordCount 2000. 'Most of the state'; state DOR data plus Ravalli, Silver Bow, Missoula, Flathead, Yellowstone county data.
- Fields: PARCELID, COUNTYCD, PropType, AssessmentCode, TaxYear, TotalBuildingValue, TotalLandValue, TotalAcres, Township/Range/Section, PropAccess. No year_built or units. PII: OwnerName, OwnerAddress1-3, OwnerCity, OwnerZipCode, DbaName, CareOfTaxpayer, AddressLine1.
- License: none stated (convenience disclaimer).
## Zoning
No statewide zoning (county-level only, e.g., Flathead; not probed).
## Land use / land cover
MSL Land Cover (MSDI) exists per search; not verified. PropType gives property class.
## Building permits (beyond Census BPS)
Not checked.
## Transit (GTFS feeds for major agencies)
Mountain Line (Missoula): producer URL per Mobility Database (mountainline.com/files/MUTD_GTFS.zip); terms not read; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
None checked.
## Restrictions & red flags
gisservice.mt.gov robots.txt: 'Disallow: /arcgis/*' -> do not script that host (I made metadata requests to /ArcGIS/ paths before reading robots; none after). gis.dnrc.mt.gov robots 404.
## Gaps and fallback plan
Zoning: T4. Use MSL FTP/GDB downloads for bulk (not verified) or the DNRC mirror.
## Notes for the tool (field mappings, quirks)
PropType/AssessmentCode are DOR classes; building value >0 is a proxy for improved parcels.
_Checked: 2026-10-14 by west (metadata only). Rows: MT-parcels-msl, MT-parcels-dnrc-mirror, MT-land_cover-msdi, MT-transit-mountainline_
