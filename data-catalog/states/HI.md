# Hawaii (HI) — Data Card
**Assigned tier:** parcels R (data T1-grade geometry; license ambiguous) · zoning R (4/4 counties) · land use R · overall R pending license review (T1 if cleared, though parcels lack use attributes)
**Primary portal(s):** Hawaii Statewide GIS Geoportal https://geoportal.hawaii.gov/ (services: https://geodata.hawaii.gov/arcgis/rest/services/ParcelsZoning/MapServer)
**On official challenge list:** yes

## Parcels
`HI-parcels-statewide-tmk`: "Parcels - Hawaii Statewide" = ParcelsZoning/MapServer/25 (Statewide TMKs).
- **384,035** features, EPSG:3750, maxRecordCount 1000.
- Fields: tmk, county, island, zone/section/plat/parcel, gisacres, qpub_link. No owner, use, value or year-built fields; those live on county qPublic sites.
- Per-county layers also exist: Oahu 171,953 (layer 11), Hawaii 5, Kauai 9, Maui 30.

## Zoning
`HI-zoning-counties`: zoning for all 4 counties in the same service.
- Counts: Hawaii (layer 2) 7,721; Honolulu (3) 1,965; Kauai (29) 1,953; Maui (33) 3,274.
- Schemas differ by county: zone/district, zone_class/zoning_des, zoning/description, zone_code/zone_dist.
- The "cadastral" search link resolves (Hub SPA; robots Crawl-delay 60).

## Land use / land cover
- State Land Use Districts (layer 20, 906 polygons; ludcode).
- Also: LUPAG (Hawaii County), Maui Island Plan growth boundaries, DHHL lands, Special Management Areas (`HI-land_use-sld`).

## Building permits (beyond Census BPS)
Not checked (county permit portals).

## Transit (GTFS feeds for major agencies)
TheBus google_transit.zip HEAD 200, 12.3 MB (`HI-transit-thebus`).

## Other useful (housing inventory, assessments, state housing dashboards)
Government Lands and DHHL layers in the same service.

## Restrictions & red flags
- The item licenseInfo says the contents are "public domain" but points to the State of Hawaii Terms of Use (portal.ehawaii.gov).
- Those Terms say users may not access "Services" by automated means (scripts, crawlers, screen scrapers) except under a written agreement.
- They also prohibit duplication or use of content for commercial purposes.
- It is unclear whether the ArcGIS REST data counts as a "Service". Marked **restricted** until a human or legal review settles it.

## Gaps and fallback plan
If the license is cleared: statewide TMK parcels plus zoning for all 4 counties gives T1 geometry. Use attributes would then need county qPublic (not scriptable) or footprints. Otherwise run T4.

## Notes for the tool (field mappings, quirks)
- Join on tmk (9-digit TMK).
- Harmonizing the 4 zoning schemas needs a hand-built crosswalk.
- maxRecordCount is 1000.
_Checked: 2026-10-15 by official (metadata only)_
