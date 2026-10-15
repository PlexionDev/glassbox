# Florida (FL) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T3 · overall T2
**Primary portal(s):** FL DOR PTO https://floridarevenue.com/property/Pages/DataPortal_RequestAssessmentRollGISData.aspx ; FDACS service https://gis.fdacs.gov/mapping/rest/services/GIO_Parcels_for_OAWP_Optimized/FeatureServer ; FGDL https://www.fgdl.org
**On official challenge list:** no

## Parcels
Rows: FL-parcels-dor-fdacs, FL-parcels-dor-download. FDACS layer 0: 10,814,744 parcels, 67 counties, EPSG:3087, maxRecordCount 2000, fields CO_NO, PARCEL_ID, DOR_UC, PA_UC, JV_CLASS_U, AV_CLASS_U, OWN_NAME. Full attributes (year built, residential units) come from DOR NAL tax-roll files joined on PARCELNO=PARCEL_ID (field names from DOR guide not verified here). Shapefiles are annual (April submission).
## Zoning
No statewide zoning. FL-land_use-flu-geoplan: statewide generalized Future Land Use 2020 (Level 2) compiled by UF GeoPlan (FGDL) from comprehensive plans; service URL not confirmed.
## Land use / land cover
DOR land-use code (DOR_UC) on parcels; FLU as above. NLCD national.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
FL-transit-miamidade (mdb-331), FL-transit-jta (tld-764). Terms not read.
## Other useful (housing inventory, assessments, state housing dashboards)
FL-housing-shimberg: Florida Housing Data Clearinghouse (Shimberg Center). Bulk access unverified.
## Restrictions & red flags
OWN_NAME and NAL owner/address fields. Public-records basis (ch. 119), no license text. Some counties omit confidential parcels.
## Gaps and fallback plan
Zoning via FLU as proxy; verify FGDL license.
## Notes for the tool (field mappings, quirks)
Condo records for Miami-Dade and St. Johns are separate files. Join key formatting issues in CSV; use DBF.
_Checked: 2026-10-14 by southeast (metadata only)_
