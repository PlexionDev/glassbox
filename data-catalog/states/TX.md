# Texas (TX) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T2 · overall T2
**Primary portal(s):** TxGIO DataHub https://data.geographic.texas.gov ; StratMap program https://geographic.texas.gov/stratmap/land-parcels.html
**On official challenge list:** no

## Parcels
- Statewide StratMap Land Parcels compiled from county appraisal districts (annual; 2026-09-25 release listed in the DataHub collection API https://api.tnris.org/api/v1/collections?search=land%20parcels). License **CC0-1.0** per collection metadata. Bulk GDB/SHP only via DataHub (automated HEAD got HTTP 403; size unverified).
- Fields (MapServer layer 0): prop_id, geo_id, stat_land_use, loc_land_use, year_built, land_value, imp_value, mkt_value, situs_*, county, fips, tax_year. PII field names: owner_name, name_care, mail_addr, mail_line1/2, mail_city, mail_zip.
- Web service https://feature.geographic.texas.gov/arcgis/rest/services/Parcels/stratmap_land_parcels_48_most_recent/MapServer/0 : returnCountOnly NOT supported, so no record count (unverified).
## Zoning
No statewide zoning layer exists (Texas municipalities zone; many counties do not). Not probed per city. Tier T4.
## Land use / land cover
Parcel stat_land_use gives a statewide land-use code (state category). No separate statewide land-use layer checked; NLCD covered by the National agent.
## Building permits (beyond Census BPS)
- Austin Issued Construction Permits (Socrata 3syk-w9eu): 2,380,118 non-null rows (view metadata), Public Domain U.S. Government. Includes housing_units. Contains applicant/contractor contact columns (strip).
- Houston, Dallas, San Antonio permit portals not checked.
## Transit (GTFS feeds for major agencies)
- DART developer page https://www.ridedart.com/developer-resources (terms not read). Capital Metro (Austin) and Houston METRO terms not located; unverified.
## Other useful (housing inventory, assessments, state housing dashboards)
Texas has no state housing-permit dashboard checked. TX counties' appraisal data are the assessment source (embedded in parcels).
## Restrictions & red flags
- Parcel owner/mailing fields present: drop on ingest. Parcels are not survey grade (TxGIO). Data are 'as-is' from appraisal districts; some appraisal districts withhold fields (nulls).
## Gaps and fallback plan
Zoning: no statewide source; fall back to national-only (T4) or city-by-city (Austin/Houston have none-standard). Bulk download needed; MapServer is not meant for bulk.
## Notes for the tool (field mappings, quirks)
Use fips + county for joins to Census BPS places. year_built available (null rate unknown). Schema is the TxGIO common schema.
_Checked: 2026-10-14 by west (metadata only). Rows: TX-parcels-stratmap, TX-parcels-stratmap-mapserver, TX-permits-austin, TX-transit-dart_
