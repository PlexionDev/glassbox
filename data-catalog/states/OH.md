# Ohio (OH) — Data Card
**Assigned tier:** parcels T2 · zoning T3 · land use T2 (StateLUC) · overall T2
**Primary portal(s):** OGRIP statewide parcels https://ohioparcels-geohio.hub.arcgis.com ; ODNR landbase https://gis.ohiodnr.gov/arcgis/rest/services/OIT_Services/odnr_landbase/MapServer
**On official challenge list:** no

## Parcels
- OGRIP Ohio Statewide Parcels Public View: 6,313,610 features, EPSG:3735, maxRecordCount 2000. https://services2.arcgis.com/MlJ0G8iWUyC7jAmu/arcgis/rest/services/OhioStatewidePacels_full_view/FeatureServer/0 (row OH-parcels-statewide)
- Fields: StateParcelID, LocalParcelID, County, StateLUC, LandArea, SitusAddressAll, CurrentTo, CAMADataSite. No year built or unit count.
- Second live service (ODNR landbase layer 4, 6,318,338 features, PIN+acres only): row OH-parcels-odnr-live.

## Zoning
- No statewide layer found. City layers: Columbus base zoning (18,877 polys, CC0) OH-zoning-columbus; Cincinnati zoning (2,471, as-is) OH-zoning-cincinnati.

## Land use / land cover
- StateLUC in the parcel layer is the statewide land-use proxy. No separate statewide land-cover layer checked beyond NLCD (unverified).

## Building permits (beyond Census BPS)
- Cleveland issued permits: 201,649 records, ODbL (restricted) OH-permits-cleveland. Columbus and Cincinnati permit datasets not located (unverified; one Cincinnati hit was code enforcement, not permits).

## Transit (GTFS feeds for major agencies)
- GCRTA https://www.riderta.com/sites/default/files/gtfs/latest/google_transit.zip (17.9 MB, HEAD ok); SORTA https://www.go-metro.com/wp-content/uploads/2024/12/google_transit-1.zip (6.8 MB); COTA https://www.cota.com/data/ . Terms not retrieved (unverified).

## Other useful (housing inventory, assessments, state housing dashboards)
- OHFA https://ohiohome.org/ (root only; no dashboard verified).

## Restrictions & red flags
- MailAddressAll and Mail* fields (owner mailing address) in OGRIP layer; OWNER1/OWNER2 in ODNR layer. Drop on ingest. Cleveland permits ODbL share-alike.

## Gaps and fallback plan
- Fallback for unit counts/year built: county auditor CAMA (not cataloged).

## Notes for the tool (field mappings, quirks)
- Query by County to chunk; use StateLUC code table from OGRIP (not retrieved). CurrentTo gives county currency date.

_Checked: 2026-10-14 by midwest (metadata only)_
