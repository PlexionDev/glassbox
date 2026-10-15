# Oregon (OR) — Data Card
**Assigned tier:** parcels T3 (Metro RLIS + county patchwork) · zoning T2 (DLCD statewide generalized) · land use T3 · overall T3
**Primary portal(s):** RLIS Discovery https://rlisdiscovery.oregonmetro.gov/ ; Oregon GEOHub https://geohub.oregon.gov/
**On official challenge list:** yes

## Parcels
- **RLIS taxlots** (`OR-parcels-rlis-taxlots`): FeatureServer `Taxlots_(Public)/FeatureServer/3`, **647,192** records, covering Clackamas, Multnomah and Washington counties. No login is needed: the /signin page is optional, and the shapefile item downloads via arcgis.com /data (HEAD 200, 219,957,775 B).
  Fields: LANDUSE, PROP_CODE, STATECLASS, YEARBUILT, BLDGSQFT, JURIS_CITY, values, OWNERTYPE. Owner names are excluded.
- **RLIS license:** the "RLIS Open Database End User License Agreement" (Hub page item 43a73dbe…). It allows copying, distributing and adapting the data with required attribution text and a link. It says it is compatible with CC-BY 4.0 / ODC-By. It is **not ODbL and not share-alike**, but it is revocable. → license_ok = yes.
- **Statewide** (`OR-parcels-geohub-statewide`): the GEOHub Parcels page (Statewide Parcels Initiative, Sep 2023) resolves. Its viewer embeds county parcel apps (Coos, Benton, Marion, Morrow, Josephine, Harney…). No public statewide parcel feature service was found in the Oregon GEO org. A 2024 GEO deck notes some counties charge fees. → county patchwork.

## Zoning
- **DLCD statewide zoning 2023** (`OR-zoning-dlcd`): FeatureServer `Zoning/FeatureServer/0`, 114,823 polygons.
  Fields: orZCode/orZDesc (OGIC statewide classes), plus localZCode/localZDesc where the local custodian allowed them. License is disclaimer-only → yes.
  Caveat from the metadata: under HB 2001 (middle housing), residential density classes cannot be classified accurately.
- RLIS regional zoning: `Zoning/FeatureServer/1`, 17,576 polygons (`OR-zoning-rlis`).
- Official link `geohub-oregon-geo.hub.arcgis.com/maps/oregon-geo::low/explore` returns 200, but the slug "low" did not resolve to any item. It was likely meant to point to the DLCD Zoning layer (`OR-zoning-geohub-low-link`, unverified).

## Land use / land cover
RLIS LANDUSE on taxlots; NLCD elsewhere (national).

## Building permits (beyond Census BPS)
Not found at state level.

## Transit (GTFS feeds for major agencies)
TriMet gtfs.zip HEAD 200, 43 MB (`OR-transit-trimet`). Terms not read.

## Other useful (housing inventory, assessments, state housing dashboards)
RLIS Building Footprint Database (`OR-building_footprints-rlis`).

## Restrictions & red flags
- RLIS requires attribution text and the license is revocable.
- Hub sites set Crawl-delay 60, so do bulk work via services2/services8.arcgis.com.

## Gaps and fallback plan
Statewide zoning plus Metro parcels gives a strong Portland-metro T3 pilot. Outside Metro, use the DLCD zoning classes with national parcels/footprints.

## Notes for the tool (field mappings, quirks)
- orZCode is the harmonized zoning class to use; localZCode is often blank.
- RLIS uses EPSG:2913; DLCD uses EPSG:3857.
_Checked: 2026-10-15 by official (metadata only)_
