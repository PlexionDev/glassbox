# Wisconsin (WI) — Data Card
**Assigned tier:** parcels T2 · zoning T3 (county-administered 2016 only) · land use T2 (PROPCLASS; Wiscland 2) · overall T2
**Primary portal(s):** SCO Statewide Parcel Map Initiative https://www.sco.wisc.edu/parcels/data/ ; https://www.sco.wisc.edu/data/parcels/
**On official challenge list:** yes

## Parcels
- **V12 (2026) statewide parcels** (`WI-parcels-v12`): **3,574,646** records, all 72 counties.
  - Polygons collected Jan–May 2026; tax roll year mostly 2025. Next release, V13, is planned for about 30 Jun 2027.
  - Downloads: direct S3 file GDB, 515,810,191 B compressed / 759,926,092 B uncompressed (HEAD, Last-Modified 30 Jun 2026). County shp/gdb also available.
  - REST: Wisconsin_Statewide_Parcels_DB/FeatureServer/0 (layer V1200_WisconsinParcels_2026). The other link on the page (`Wisconsin_Statewide_Parcels/FeatureServer/0`) returns "Invalid URL".
- **Fields:** STATEID, PARCELID, TAXROLLYEAR, **PROPCLASS**, **AUXCLASS**, CNTASSDVALUE, LNDVALUE, IMPVALUE, ESTFMKVALUE, GISACRES, CONAME, PARCELFIPS, LATITUDE/LONGITUDE, SITEADRESS.
- **PII:** OWNERNME1, OWNERNME2, PSTLADRESS.
- **License:** "free for public consumption" plus a no-warranty disclaimer. SCO asks for an optional feedback form. → yes.

## Zoning
SCO says zoning cannot be cleanly aggregated statewide. The 2016 V3 "Statewide County Administered Zoning" release keeps local class definitions and is not crosswalked. It covers county-administered (mostly unincorporated) zoning only (`WI-zoning-county-2016`). City/village/town zoning has to come from municipalities or RPCs (SEWRPC etc.).

## Land use / land cover
Wiscland 2 (WDNR, 2016) land cover (`WI-land_cover-wiscland2`; terms not read). PROPCLASS (classes 1–7, e.g. 1 = residential) is the parcel use signal.

## Building permits (beyond Census BPS)
Not found at state level.

## Transit (GTFS feeds for major agencies)
MCTS google_transit.zip HEAD 200, 9.3 MB (`WI-transit-mcts`). Madison Metro not checked.

## Other useful (housing inventory, assessments, state housing dashboards)
Assessment values are on the parcels.

## Restrictions & red flags
Owner PII in the parcel layer.

## Gaps and fallback plan
Municipal zoning is the gap. Pilot with SEWRPC or Madison zoning if needed.

## Notes for the tool (field mappings, quirks)
- PROPCLASS can be multi-valued (comma-separated).
- Use the S3 GDB rather than paging 3.57M records at 2000 per request.
_Checked: 2026-10-15 by official (metadata only)_
