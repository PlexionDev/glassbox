# New Hampshire (NH) — Data Card
**Assigned tier:** parcels T2 · zoning R (atlas) · land use T2 (SLU codes) · overall T2
**Primary portal(s):** NH GRANIT https://www.nhgeodata.unh.edu/ (services: https://nhgeodata.unh.edu/hosting/rest/services/Hosted/CAD_ParcelMosaic/FeatureServer)
**On official challenge list:** yes

## Parcels
- **NH Parcel Mosaic** (`NH-parcels-mosaic`), from NH DRA via GRANIT. Polygons layer 1: **617,124** records, EPSG:3437. Points are layer 0 and additional lines layer 2.
- **Fields:** nh_gis_id, pid, townid, town, countyid, **slu/sluc/slum** (state land use), nbc, streetaddress.
- **PII caution:** field `name` may be the owner name; treat as PII until confirmed.
- **Coverage:** the 2012 edition held >95% of parcels across 235 taxing jurisdictions (Esri UC 2012 abstract). The current share is unverified.
- **License:** "estimation/planning purposes only; not for legal use" (disclaimer) → yes. The full ~50-attribute CAMA set is held by DRA; only a subset is published.

## Zoning
No statewide GIS zoning. The **NH Zoning Atlas** (Saint Anselm College Initiative for Housing Policy and Practice, with NH Housing and BEA) is part of the National Zoning Atlas collaborative. Data were frozen 1 Jun 2024. Downloads are offered, but no separate NH license was found → **restricted** (`NH-zoning-atlas`).

## Land use / land cover
SLU codes on the parcel mosaic. Land cover: NLCD (national).

## Building permits (beyond Census BPS)
Not found.

## Transit (GTFS feeds for major agencies)
Small agencies (Manchester MTA, COAST, Nashua); not checked.

## Other useful (housing inventory, assessments, state housing dashboards)
NH Housing data dashboards (not checked).

## Restrictions & red flags
- www.nhgeodata.unh.edu sets Crawl-delay 60. The service host nhgeodata.unh.edu has no robots.txt.
- Possible owner name in `name`.

## Gaps and fallback plan
Parcels plus SLU land use gives T2. Zoning only via the restricted atlas, so the tool runs without zoning.

## Notes for the tool (field mappings, quirks)
- Join to towns on townid.
- Multi-structure parcels may lack attributes.
_Checked: 2026-10-15 by official (metadata only)_
