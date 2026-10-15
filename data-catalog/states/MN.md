# Minnesota (MN) — Data Card
**Assigned tier:** parcels T2 (opt-in, 59 counties) · zoning T4 · land use T3 (metro) · overall T2
**Primary portal(s):** MnGeo / Geospatial Commons https://gisdata.mn.gov ; hub https://gis.data.mn.gov
**On official challenge list:** no

## Parcels
- Parcels Compiled from Opt-In Open Data Counties: 2,710,201 features, EPSG:26915, quarterly snapshot; 59 counties listed opted-in (87 county rows in metadata layer). https://enterprise.gisdata.mn.gov/aghost/rest/services/us_mn_state_mngeo/plan_parcels_open/FeatureServer/1 (row MN-parcels-opt-in)
- Fields: useclass1-4, dwell_type, year_built, num_units, fin_sq_ft, emv_land/bldg, sale_date, homestead, tax_year.
- Item shows no license (Commons: 'License not specified').

## Zoning
- Minneapolis primary zoning (1,308 polys, rights waiver) MN-zoning-minneapolis. No statewide zoning.

## Land use / land cover
- Met Council Generalized Land Use 2025/2020 (metro; public domain) MN-landuse-metc-2025. DNR MLCCS land cover MN-landcover-mlccs.

## Building permits (beyond Census BPS)
- Minneapolis CCS permits 409,633 with dwellingUnitsNew/Eliminated MN-permits-minneapolis; Saint Paul 86,593 MN-permits-stpaul.

## Transit (GTFS feeds for major agencies)
- Metro Transit https://svc.metrotransit.org/mtgtfs/gtfs.zip (23 MB, HEAD ok) MN-transit-metrotransit; terms unverified.

## Other useful (housing inventory, assessments, state housing dashboards)
- Minnesota Housing https://www.mnhousing.gov/ (root only; research-and-data URL 404).

## Restrictions & red flags
- owner_name, own_add_l1-4, tax_name, tax_add_l1-4 are PII. License unspecified; metro regional dataset has a separate license (MetroGIS 2012). Some date fields empty.

## Gaps and fallback plan
- Missing counties: use county open data directly (unverified).

## Notes for the tool (field mappings, quirks)
- gisdata.mn.gov CKAN API path no longer valid (redirect to hub); use ArcGIS REST. Dev endpoint returned 502.

_Checked: 2026-10-14 by midwest (metadata only)_
