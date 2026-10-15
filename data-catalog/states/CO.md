# Colorado (CO) — Data Card
**Assigned tier:** parcels T2 · zoning T4 · land use T2 · overall T2
**Primary portal(s):** Colorado OIT GIS https://gis.colorado.gov/Public/rest/services/Address_and_Parcel ; AWS Open Data CO basemap (CC0, listed in search, not parcels)
**On official challenge list:** no

## Parcels
- Colorado_Public_Parcel_Composite: https://gis.colorado.gov/Public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/MapServer/0 ; **2,600,023** polygons, EPSG:4326, maxRecordCount 2000, annual.
- Fields: parcel_id, account, countyFips, landUseCde, landUseDsc, zoningCode, zoningDesc, landSqft, landAcres, saleDate, salePrice, apprValTot, asedValTot. PII: owner, owner2, ownerAdd, ownAddCty, ownAddStt, ownAddZip, situsAdd.
- Terms (service description): commercial use allowed with attribution; **resale of this data strictly forbidden**; as-is. Attribution string given.
- Older layer parcels2023 in service GOV/PropertyTaxParels not probed.
## Zoning
No statewide zoning layer found. However, the parcel composite carries zoningCode/zoningDesc fields; non-null rate unverified (cannot query rows). County/city zoning is local (Denver, Jefferson, Douglas...).
## Land use / land cover
landUseCde/landUseDsc in parcels (assessor codes; harmonization unverified).
## Building permits (beyond Census BPS)
Not checked (Denver permit portal not probed).
## Transit (GTFS feeds for major agencies)
RTD GTFS https://www.rtd-denver.com/open-records/open-spatial-information/gtfs : click-through License Agreement required before download; logo/map restrictions.
## Other useful (housing inventory, assessments, state housing dashboards)
Colorado DOLA housing dashboards not checked.
## Restrictions & red flags
Resale prohibition: do not redistribute raw parcels in the repo; ship only derived aggregates. Owner/mail fields present.
## Gaps and fallback plan
Zoning: try zoningCode coverage by sampling later (needs row access: not allowed in this recon) or fall back to T4.
## Notes for the tool (field mappings, quirks)
year_built and units absent; use landUse codes + landAcres. Dates: Updates annually. robots.txt 404 on host.
_Checked: 2026-10-14 by west (metadata only). Rows: CO-parcels-oit, CO-transit-rtd_
