# Data catalog — index

Human-readable index of `catalog.json` (same rows; the JSON has all 25 schema fields, see `catalog.schema.json`).
Metadata only: no dataset was downloaded and no record values were stored. `license_ok`: yes / restricted / unknown / no. `tier`: the tier the dataset supports (T1–T4, R = restricted).

**398 datasets** · checked 2026-10-14/15 UTC (five rows added 2026-10-17 for the W4 local implementation tracker, D-109).

## US — National datasets

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `US-building_footprints-google` | building_footprints | [Google Open Buildings v3](https://sites.research.google/gr/open-buildings/) | Google Research | none |  | yes | no | no | none |
| `US-building_footprints-msft` | building_footprints | [Microsoft US Building Footprints (v2)](https://github.com/microsoft/USBuildingFootprints) | Microsoft | direct_download | 12,959,185 | restricted | yes | no | R |
| `US-building_footprints-osm` | building_footprints | [OpenStreetMap](https://www.openstreetmap.org/copyright) | OpenStreetMap Foundation | direct_download |  | restricted | yes | no | R |
| `US-building_footprints-overture` | building_footprints | [Overture Maps buildings theme](https://docs.overturemaps.org/attribution/) | Overture Maps Foundation | direct_download |  | restricted | yes | no | R |
| `US-housing_inventory-acs5-sf` | housing_inventory | [ACS 5-year table-based Summary File (B25024,B25034,B25007,B25077,B25064,B25003,B25002)](https://www.census.gov/programs-surveys/acs/data/summary-file.html) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-housing_inventory-ahs` | housing_inventory | [American Housing Survey](https://www.census.gov/programs-surveys/ahs/data.html) | U.S. Census Bureau / HUD | direct_download |  | yes | yes | no | none |
| `US-housing_inventory-hud-usps` | housing_inventory | [HUD Aggregated USPS Administrative Data on Address Vacancies](https://www.huduser.gov/portal/datasets/usps.html) | HUD PD&R | login_required |  | no | no | no | R |
| `US-housing_inventory-mhs` | housing_inventory | [Manufactured Housing Survey (placements by state)](https://www.census.gov/programs-surveys/mhs.html) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-land_cover-annual-nlcd` | land_cover | [Annual NLCD Collection 1.2 (land cover, change, confidence, fractional impervious, impervious descriptor, spectral change DOY)](https://www.mrlc.gov/data/project/annual-nlcd) | USGS / MRLC | direct_download |  | yes | yes | no | T4 |
| `US-land_cover-nasa-lulc` | land_cover | [NASA land cover products (e.g., MODIS MCD12Q1)](https://lpdaac.usgs.gov/) | NASA LP DAAC | login_required |  | restricted | no | no | none |
| `US-other-bea-cainc` | other | [BEA county personal income (CAINC)](https://apps.bea.gov/regional/downloadzip.htm) | Bureau of Economic Analysis | direct_download |  | yes | yes | no | T4 |
| `US-other-bls-oews` | other | [BLS Occupational Employment and Wage Statistics](https://www.bls.gov/oes/) | Bureau of Labor Statistics | direct_download |  | yes | yes | no | T4 |
| `US-other-bls-ppi` | other | [BLS Producer Price Index - lumber and residential construction inputs](https://www.bls.gov/ppi/) | Bureau of Labor Statistics | api |  | yes | yes | no | T4 |
| `US-other-bls-qcew` | other | [BLS Quarterly Census of Employment and Wages](https://www.bls.gov/cew/) | Bureau of Labor Statistics | direct_download |  | yes | yes | no | T4 |
| `US-other-cbp` | other | [County Business Patterns](https://www.census.gov/programs-surveys/cbp.html) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-other-code-host-amlegal` | zoning | [American Legal Publishing Code Library](https://codelibrary.amlegal.com/) | American Legal Publishing | none |  | unknown | no | no | none |
| `US-other-code-host-ecode360` | zoning | [eCode360 municipal code library](https://ecode360.com/) | General Code (ICC Code Solutions) | none |  | restricted | no | no | none |
| `US-other-code-host-municode` | zoning | [Municode Library](https://library.municode.com/) | Municipal Code Corporation (CivicPlus) | none |  | unknown | no | no | none |
| `US-other-code-host-zoninghub` | zoning | [ZoningHub (General Code zoning maps and codes)](https://www.zoninghub.com/) | General Code (ICC Code Solutions) | none |  | unknown | no | no | none |
| `US-other-census-api` | other | [Census Data API (ACS, CBP, etc.)](https://www.census.gov/data/developers.html) | U.S. Census Bureau | api |  | restricted | no | no | none |
| `US-other-earthexplorer` | other | [USGS EarthExplorer](https://earthexplorer.usgs.gov/) | USGS EROS | login_required |  | restricted | no | no | none |
| `US-other-fannie-hpsi` | other | [Fannie Mae Home Purchase Sentiment Index (National Housing Survey)](https://www.fanniemae.com/data-and-insights/surveys-indices/national-housing-survey) | Fannie Mae | none |  | restricted | no | no | none |
| `US-other-fcc-bdc` | other | [FCC National Broadband Map (BDC) availability](https://broadbandmap.fcc.gov/data-download) | FCC | request_form |  | unknown | no | no | none |
| `US-other-fed-h15` | other | [Federal Reserve H.15 Selected Interest Rates (Data Download Program)](https://www.federalreserve.gov/releases/h15/) | Federal Reserve Board | direct_download |  | yes | yes | no | T4 |
| `US-other-fema-nfip` | other | [OpenFEMA NFIP redacted policies (and claims)](https://www.fema.gov/openfema-data-page/fima-nfip-redacted-policies-v2) | FEMA | api | 7,360,180 | yes | yes | no | none |
| `US-other-fema-nri` | other | [FEMA National Risk Index](https://hazards.fema.gov/nri/data-resources) | FEMA | none |  | yes | no | no | none |
| `US-other-fhfa-hpi` | other | [FHFA House Price Index (purchase-only, all-transactions, annual developmental indexes)](https://www.fhfa.gov/data/hpi/datasets) | Federal Housing Finance Agency | direct_download |  | yes | yes | no | T4 |
| `US-other-fred` | other | [FRED (St. Louis Fed) series](https://fred.stlouisfed.org/) | Federal Reserve Bank of St. Louis | api |  | restricted | no | no | none |
| `US-other-furman-lurt` | other | [NYU Furman Center Land Use Reform Tracker](https://furmancenter.org/news/nyu-furman-center-launches-national-land-use-reform-tracker/) | NYU Furman Center | none |  | unknown | no | no | none |
| `US-other-hud-fmr` | other | [HUD Fair Market Rents / Small Area FMRs](https://www.huduser.gov/portal/datasets/fmr.html) | HUD PD&R / HUD eGIS | arcgis_rest |  | yes | yes | no | T4 |
| `US-other-hud-lihtc` | other | [Low-Income Housing Tax Credit Properties](https://www.huduser.gov/portal/datasets/lihtc.html) | HUD PD&R / HUD eGIS | arcgis_rest | 5,056 | yes | yes | yes | T4 |
| `US-other-hud-oz` | other | [Opportunity Zones (designated QOZ tracts)](https://www.arcgis.com/home/item.html?id=ef143299845841f8abb95969c01f88b5) | HUD eGIS (from Treasury/IRS designations) | arcgis_rest |  | yes | yes | no | T4 |
| `US-other-irs-soi-migration` | other | [IRS SOI county-to-county and state-to-state migration](https://www.irs.gov/statistics/soi-tax-stats-migration-data) | IRS Statistics of Income | direct_download |  | yes | yes | no | T4 |
| `US-other-lodes` | other | [LEHD Origin-Destination Employment Statistics (LODES 8)](https://lehd.ces.census.gov/data/) | U.S. Census Bureau (LEHD) | direct_download |  | yes | yes | no | T4 |
| `US-other-nahb-hmi` | other | [NAHB/Wells Fargo Housing Market Index](https://www.nahb.org/news-and-economics/housing-economics/indices/housing-market-index) | National Association of Home Builders | none |  | no | no | no | none |
| `US-other-naip` | other | [USDA NAIP aerial imagery](https://registry.opendata.aws/naip/) | USDA FPAC (AWS copy managed by Esri) | direct_download |  | yes | no | no | none |
| `US-other-nyfed-sce` | other | [NY Fed Survey of Consumer Expectations](https://www.newyorkfed.org/microeconomics/sce) | Federal Reserve Bank of New York | direct_download |  | yes | yes | no | none |
| `US-other-obi-zrt` | other | [Othering & Belonging Institute Zoning Reform Tracker](https://belonging.berkeley.edu/zoning-reform-tracker) | UC Berkeley OBI | none |  | unknown | no | no | none |
| `US-other-openstates` | other | [Open States / Plural bulk bill data](https://open.pluralpolicy.com/data/) | Plural (Open States) | direct_download |  | yes | yes | no | T4 |
| `US-other-pmms` | other | [Freddie Mac Primary Mortgage Market Survey (PMMS)](https://www.freddiemac.com/pmms) | Freddie Mac | direct_download |  | restricted | yes | no | none |
| `US-other-tiger` | other | [TIGER/Line 2025 (state, county, COUSUB, PLACE, TRACT, BG, TABBLOCK20, SLDU, SLDL, CD, UNSD, ZCTA520)](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-other-umich-ics` | other | [University of Michigan Surveys of Consumers (Index of Consumer Sentiment)](https://data.sca.isr.umich.edu/) | University of Michigan Survey Research Center | direct_download |  | no | no | no | none |
| `US-permits-bps-county` | permits | [Building Permits Survey - county files](https://www.census.gov/construction/bps/) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-permits-bps-place` | permits | [Building Permits Survey - place (permit office) files](https://www.census.gov/construction/bps/) | U.S. Census Bureau | direct_download |  | yes | yes | no | T4 |
| `US-transit-mobilitydb` | transit | [Mobility Database catalog (GTFS / GTFS-RT feed list)](https://github.com/MobilityData/mobility-database-catalogs) | MobilityData | direct_download |  | yes | yes | no | T4 |
| `US-transit-ntd` | transit | [National Transit Database (monthly ridership; annual data products)](https://www.transit.dot.gov/ntd) | Federal Transit Administration | socrata |  | yes | yes | no | T4 |
| `US-transit-transitland` | transit | [Transitland (feed registry, archive, APIs)](https://www.transit.land/terms) | Interline Technologies | api |  | restricted | no | no | none |
| `US-zoning-mercatus-nza` | zoning | [Mercatus-hosted state/regional zoning atlas datasets](https://www.mercatus.org/state-and-regional-zoning-atlas-datasets) | Mercatus Center | none |  | restricted | no | no | R |
| `US-zoning-nza` | zoning | [National Zoning Atlas](https://www.zoningatlas.org/) | Land Use Atlas, Inc. / Land Use Labs LLC | none |  | restricted | no | no | R |

## AL — Alabama

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `AL-parcels-baldwin` | parcels | [Baldwin County parcels](https://baldwincountyal.gov/) | Baldwin County Revenue Commission | none |  | unknown | no | unknown | T4 |
| `AL-parcels-jefferson` | parcels | [Basemap Parcels](https://jccgis.jccal.org/server/rest/services/Basemap) | Jefferson County Commission GIS | arcgis_rest | 41,007 | unknown | yes | yes | T3 |
| `AL-parcels-madison` | parcels | [MadisonCountyParcels](https://maps.madisonal.gov/server/rest/services/Development_Dashboard_Base_MIL1/MapServer) | Madison County / City of Madison AL GIS | arcgis_rest | 20,634 | unknown | yes | yes | T3 |
| `AL-parcels-mobile` | parcels | [MCRC_Public_Parcels](https://www.arcgis.com/home/item.html?id=07c93ca64bbf4fb8a8d49b7ea80ef067) | Mobile County Revenue Commission | arcgis_rest | 21,404 | unknown | yes | yes | T3 |
| `AL-parcels-none` | parcels | [No official statewide parcel layer found (Alabama)](https://app.regrid.com/store/us/al) | n/a | none |  | no | no | unknown | T4 |

## AK — Alaska

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `AK-parcels-dffp` | parcels | [Alaska Statewide Parcels (AK_Parcels)](https://services1.arcgis.com/7HDiw78fcUiM2BWn/arcgis/rest/services/AK_Parcels/FeatureServer) | Alaska Division of Forestry & Fire Protection (compiler) | arcgis_hub | 41,565 | restricted | yes | yes | T3 |

## AZ — Arizona

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `AZ-other-azgeo-hub` | other | [AZGeo Data Hub (state clearinghouse)](https://azgeo-data-hub-agic.hub.arcgis.com/) | AGIC / AZ State Land Dept | arcgis_hub |  | unknown | yes | no | none |
| `AZ-parcels-adwr` | parcels | [ADWR General/Parcels (one layer per county)](https://azwatermaps.azwater.gov/arcgis/rest/services/General/Parcels/MapServer) | Arizona Dept of Water Resources (from county assessors) | arcgis_rest | 350,221 | restricted | yes | yes | R |
| `AZ-parcels-maricopa-assessor` | parcels | [Maricopa County Assessor parcel data products](https://maps.mcassessor.maricopa.gov/) | Maricopa County Assessor | request_form |  | no | no | yes | R |
| `AZ-parcels-maricopa-asu` | parcels | [Parcels - Maricopa County, Arizona (2022) and earlier years](https://www.arcgis.com/home/item.html?id=b35db07b81be4d8b8542badfb2e1c420) | ASU Map & Geospatial Hub (source: Maricopa County Assessor) | arcgis_rest | 170,663 | restricted | yes | no | R |
| `AZ-parcels-ng911` | parcels | [Arizona NG911 Statewide Development Parcel Feature Class](https://server.azgeo.az.gov/arcgis/rest/services/az911) | AZ 911 program / AZGeo | none |  | unknown | no | unknown | none |
| `AZ-parcels-pima` | parcels | [Parcels - Regional (Pima County)](https://pima-county-open-data-pimamaps.hub.arcgis.com) | Pima County ITD GIS | arcgis_rest | 44,840 | restricted | yes | yes | T3 |
| `AZ-transit-valleymetro` | transit | [Valley Metro GTFS](https://www.valleymetro.org/) | Valley Metro | direct_download |  | unknown | yes | no | none |

## AR — Arkansas

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `AR-parcels-agiso` | parcels | [Arkansas PARCEL_POLYGON_CAMP](https://geodata.gis.arkansas.gov/) | Arkansas GIS Office | arcgis_rest | 214,944 | unknown | yes | yes | T2 |

## CA — California

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `CA-parcels-none` | parcels | [No statewide parcel layer on gis.data.ca.gov](https://gis.data.ca.gov/) | none found | none |  | unknown | no | unknown | T3 |
| `CA-permits-hcd-apr` | permits | [CA HCD Housing Element Annual Progress Report data](https://data.ca.gov/dataset/housing-element-annual-progress-report-apr-data-by-jurisdiction-and-year) | California HCD | ckan |  | unknown | yes | unknown | none |
| `CA-permits-la-city` | permits | [Building and Safety - Building Permits Issued from 2020 to Present (N)](https://data.lacity.org/d/pi9x-tg5x) | City of Los Angeles LADBS (Socrata) | socrata | 41,774 | unknown | yes | no | T4 |
| `CA-permits-sf` | permits | [Building Permits](https://data.sfgov.org/d/i98e-djp9) | SF Department of Building Inspection (Socrata) | socrata |  | yes | yes | no | T4 |
| `CA-transit-sfmta` | transit | [SFMTA GTFS](https://www.sfmta.com/reports/gtfs-transit-data) | SFMTA | direct_download |  | restricted | yes | no | none |
| `CA-zoning-opr-north` | zoning | [California Statewide Zoning North](https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-north) | California Governor's Office of Land Use and Climate Innovation (OPR) | arcgis_hub | 26,441 | unknown | yes | no | T1 |
| `CA-zoning-opr-south` | zoning | [California Statewide Zoning South](https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-south) | California Governor's Office of Land Use and Climate Innovation (OPR) | arcgis_hub | 30,432 | unknown | yes | no | T1 |

## CO — Colorado

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `CO-parcels-oit` | parcels | [Colorado Public Parcels (Colorado_Public_Parcel_Composite)](https://gis.colorado.gov/Public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/MapServer) | Colorado Governor's Office of Information Technology GIS | arcgis_rest | 260,002 | restricted | yes | yes | T2 |
| `CO-transit-rtd` | transit | [RTD GTFS static + realtime](https://www.rtd-denver.com/open-records/open-spatial-information/gtfs) | Regional Transportation District | direct_download |  | restricted | yes | no | none |

## CT — Connecticut

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `CT-parcels-cama-2025-table` | assessment | [2025 Connecticut Parcel and CAMA Data (table)](https://data.ct.gov/d/rny9-6ak2) | CT OPM | socrata | 135,833 | unknown | yes | yes | T1 |
| `CT-housing_inventory-affordable` | housing_inventory | [Affordable Housing by Town 2011-2023](https://data.ct.gov/d/3udy-56vi) | CT DOH | socrata | 219 | yes | yes | no | T1 |
| `CT-housing_inventory-doh-production` | housing_inventory | [Housing Production Report (DOH-funded projects)](https://data.ct.gov/d/6urm-da9a) | CT DOH | socrata | 55 | yes | yes | no | T1 |
| `CT-land_cover-impervious-2023` | land_cover | [Impervious Surface Land Connecticut 2023](https://www.arcgis.com/home/item.html?id=47852599266047c69a0a017dd42462cc) | CT GIS Office | arcgis_rest |  | yes | yes | no | T1 |
| `CT-parcels-cama` | parcels | [Connecticut CAMA and Parcel Layer](https://geodata.ct.gov/datasets/82a733423a244c43a9d4bf552954cea9_0/about) | CT OPM / CT GIS Office (ctgisoffice) | arcgis_rest | 132,068 | yes | yes | yes | T1 |
| `CT-permits-decd-town` | permits | [Annual Housing Permit Data By Town, 1990-2025](https://data.ct.gov/d/stm9-38x4) | CT DECD | socrata | 17 | yes | yes | no | T1 |
| `CT-transit-cttransit` | transit | [CTtransit GTFS](https://www.cttransit.com/) | CT DOT / CTtransit | direct_download |  | unknown | yes | no | none |
| `CT-zoning-atlas` | zoning | [Connecticut Zoning Atlas (Desegregate CT)](https://www.desegregatect.org/atlas) | Desegregate CT / National Zoning Atlas | none |  | restricted | no | no | R |

## DE — Delaware

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `DE-land_cover-lulc2022` | land_cover | [Delaware Land Use Land Cover (2007/2012/2017/2022)](https://firstmap.delaware.gov/) | Delaware OSPC / UVM Spatial Analysis Lab | arcgis_rest | 6,320 | yes | yes | no | T2 |
| `DE-parcels-firstmap` | parcels | [Delaware State Parcels 2.0](https://www.arcgis.com/home/item.html?id=35154346e73748ef915d863651839ccc) | Delaware FirstMap (DTI) / counties | arcgis_rest | 45,460 | yes | yes | no | T2 |
| `DE-permits-ospc-points` | permits | [Building Permits (2008-present)](https://enterprise.firstmap.delaware.gov/arcgis/rest/services/PlanningCadastre/DE_Planning_Development/FeatureServer) | Delaware Office of State Planning Coordination | arcgis_rest | 7,900 | yes | yes | no | T1 |
| `DE-transit-dart` | transit | [DART First State GTFS](https://mobilitydatabase.org/feeds/gtfs/mdb-1235) | Delaware Transit Corporation | direct_download |  | unknown | yes | no | T2 |
| `DE-zoning-municipal-firstmap` | zoning | [Delaware Municipal Zoning](https://enterprise.firstmap.delaware.gov/arcgis/rest/services/PlanningCadastre/DE_Municipal_Zoning/MapServer) | Delaware FirstMap / municipalities | arcgis_rest | 275 | yes | yes | no | T3 |

## DC — District of Columbia

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `DC-parcels-ownerpoly` | parcels | [Owner Polygons (Common Ownership Layer)](https://opendata.dc.gov/) | DC Office of the Chief Technology Officer / OTR | arcgis_rest | 13,740 | yes | yes | yes | T1 |
| `DC-permits-dob` | permits | [Building Permits (yearly layers 2009-2026, last 30 days)](https://www.arcgis.com/home/item.html?id=4aeaaa42c5e04b58b87f07e4511766c1) | DC Department of Buildings | arcgis_rest | 5,008 | yes | yes | yes | T1 |
| `DC-transit-wmata` | transit | [WMATA GTFS (rail + bus)](https://developer.wmata.com/) | Washington Metropolitan Area Transit Authority | login_required |  | restricted | no | no | R |
| `DC-zoning-zr16` | zoning | [Zoning 2016 (Zoning Regulations of 2016)](https://www.arcgis.com/home/item.html?id=fd7c1d709bca4a9295b6fa5ec7d62446) | DC Office of Zoning / OCTO | arcgis_rest | 93 | yes | yes | no | T1 |

## FL — Florida

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `FL-housing-shimberg` | housing_inventory | [Florida Housing Data Clearinghouse](https://flhousingdata.shimberg.ufl.edu) | Shimberg Center, Univ. of Florida / Florida Housing Finance Corp | api |  | unknown | no | no | none |
| `FL-land_use-flu-geoplan` | land_use | [Statewide Generalized Future Land Use 2020 (Level 2)](https://www.fgdl.org) | UF GeoPlan Center / FGDL | direct_download |  | unknown | no | no | none |
| `FL-parcels-dor-download` | parcels | [DOR PTO GIS parcel shapefiles (PIN/PAR) + NAL/SDF tax roll files](https://floridarevenue.com/property/Pages/DataPortal_RequestAssessmentRollGISData.aspx) | FL Dept of Revenue Property Tax Oversight | direct_download |  | unknown | yes | yes | T2 |
| `FL-parcels-dor-fdacs` | parcels | [GIO Parcels for OAWP (Optimized) - DOR statewide parcels](https://gis.fdacs.gov/mapping/rest/services/GIO_Parcels_for_OAWP_Optimized/FeatureServer) | FDACS GIS (data: FL DOR PTO / county property appraisers) | arcgis_rest | 1,081,474 | unknown | yes | yes | T2 |
| `FL-transit-jta` | transit | [JTA GTFS](https://mobilitydatabase.org/feeds/gtfs/tld-764) | Jacksonville Transportation Authority | direct_download |  | unknown | yes | no | none |
| `FL-transit-miamidade` | transit | [Miami-Dade Transit GTFS](https://www.miamidade.gov/global/transportation/open-data-feeds.page) | Miami-Dade County | direct_download |  | unknown | yes | no | none |

## GA — Georgia

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `GA-parcels-chatham` | parcels | [Parcel Digest 2025 + historic 1998-2024](https://pub.sagis.org/arcgis/rest/services/OpenData/Parcels/MapServer) | SAGIS (Savannah Area GIS) | arcgis_rest | 12,532 | yes | yes | yes | T3 |
| `GA-parcels-cobb` | parcels | [CobbParcels (tax assessor daily)](https://gis.cobbcounty.org/gisserver/rest/services/tax/taxassessorsdaily/mapserver) | Cobb County GIS | arcgis_rest | 27,985 | unknown | yes | yes | T3 |
| `GA-parcels-dekalb` | parcels | [DeKalb County Tax Parcels](https://dcgis.dekalbcountyga.gov/hosted/rest/services/Parcels/MapServer) | DeKalb County GIS | arcgis_rest | 24,642 | unknown | yes | yes | T3 |
| `GA-parcels-fulton` | parcels | [Fulton County Tax Parcels](https://gismaps.fultoncountyga.gov/arcgispub/rest/services/OpenData/Tax_Parcels/MapServer) | Fulton County GIS | arcgis_rest | 37,324 | unknown | yes | yes | T3 |
| `GA-parcels-gwinnett` | parcels | [Land Parcels (Property_and_Tax)](https://www.arcgis.com/home/item.html?id=340cdb68491e49bea5236cecdf66f658) | Gwinnett County GIS | arcgis_rest | 30,981 | yes | yes | no | T3 |
| `GA-parcels-statewide-gio` | parcels | [No statewide parcel layer (Georgia GIO hub)](https://gio.ga.gov/) | Georgia Geospatial Information Office | none |  | unknown | no | unknown | T3 |
| `US-transit-marta` | transit | [MARTA GTFS](https://itsmarta.com/) | MARTA | direct_download |  | unknown | yes | no | none |

## HI — Hawaii

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `HI-land_use-sld` | land_use | [State Land Use Districts](https://geoportal.hawaii.gov/) | Hawaii Land Use Commission / Statewide GIS | arcgis_rest | 90 | restricted | yes | no | R |
| `HI-parcels-statewide-tmk` | parcels | [Parcels - Hawaii Statewide (Statewide TMKs)](https://geoportal.hawaii.gov/datasets/HiStateGIS::parcels-hawaii-statewide/about) | Hawaii Statewide GIS Program (OPSD) + counties | arcgis_rest | 38,403 | restricted | yes | no | R |
| `HI-transit-thebus` | transit | [TheBus GTFS](https://www.thebus.org/) | City & County of Honolulu DTS / OTS | direct_download |  | unknown | yes | no | none |
| `HI-zoning-counties` | zoning | [County Zoning (Hawaii, Honolulu, Kauai, Maui) in ParcelsZoning service](https://geoportal.hawaii.gov/) | Hawaii Statewide GIS Program (from counties) | arcgis_rest | 1,491 | restricted | yes | no | R |

## ID — Idaho

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `ID-parcels-public` | parcels | [Public Idaho Parcels (polygons, centroids, improvement table)](https://gis.idaho.gov/) | Idaho Governor's Office of Information Technology Services | arcgis_hub | 38,114 | yes | yes | yes | T3 |
| `ID-transit-vrt` | transit | [Valley Regional Transit GTFS](https://www.valleyregionaltransit.org/) | Valley Regional Transit | direct_download |  | unknown | yes | no | none |

## IL — Illinois

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `IL-assessment-cook-resid-chars` | assessment | [Cook Assessor - Single and Multi-Family Improvement Characteristics](https://datacatalog.cookcountyil.gov/d/x54s-btds) | Cook County Assessor's Office | socrata |  | unknown | yes | no | T3 |
| `IL-landuse-cmap` | land_use | [CMAP Land Use Inventory (2020/2023)](https://cmap.illinois.gov/data/land-use/land-use-inventory) | Chicago Metropolitan Agency for Planning | none |  | unknown | no | no | none |
| `IL-parcels-cook-universe` | parcels | [Cook County Assessor - Parcel Universe](https://datacatalog.cookcountyil.gov/d/nj4t-kc8j) | Cook County Assessor's Office | socrata |  | unknown | yes | no | T3 |
| `IL-permits-chicago` | permits | [Chicago Building Permits](https://data.cityofchicago.org/d/ydr8-5enu) | City of Chicago | socrata | 84,700 | unknown | yes | yes | T3 |
| `IL-transit-cta` | transit | [CTA GTFS static](https://www.transitchicago.com/developers/) | Chicago Transit Authority | direct_download |  | restricted | yes | no | none |
| `IL-transit-metra` | transit | [Metra GTFS static](https://metrarail.com/developers/) | Metra | direct_download |  | unknown | yes | no | none |

## IN — Indiana

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `IN-parcels-2024` | parcels | [Parcel Boundaries of Indiana 2024 (versioned)](https://gisdata.in.gov) | Indiana Geographic Information Office | arcgis_rest |  | yes | yes | unknown | none |
| `IN-parcels-statewide` | parcels | [Parcel Boundaries of Indiana Current (IndianaMap / IGIO)](https://gisdata.in.gov/portal/home/) | Indiana Geographic Information Office | arcgis_rest | 368,267 | yes | yes | unknown | T2 |
| `IN-transit-note` | transit | [Indiana GTFS (IndyGo etc.) - not confirmed](https://www.indygo.net) | IndyGo | none |  | unknown | no | no | none |

## IA — Iowa

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `IA-landcover-hires-2009` | land_cover | [High Resolution Land Cover in 2009](https://geodata.iowa.gov) | Iowa DNR via Iowa Geodata hub | direct_download |  | unknown | no | no | none |
| `IA-parcels-statewide-2017` | parcels | [Iowa Statewide Parcel Data 2017 (hosted copy)](https://geo.btaa.org/catalog/78ebcce3-6558-430f-8c3c-7be8cb1fbda2) | Univ. of Iowa (originally Iowa HSEMD) | arcgis_rest | 245,058 | yes | yes | yes | T3 |

## KS — Kansas

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `KS-parcels-johnson` | parcels | [AIMS parcels (DDR purchase)](https://aims.jocogov.org/AIMSData/FreeData.aspx) | Johnson County AIMS | request_form |  | no | no | yes | R |
| `KS-parcels-none-statewide` | parcels | [Kansas statewide parcels: no state-run public service confirmed](https://www.kansasgis.org) | Kansas DASC / GIS Policy Board | none |  | unknown | no | unknown | T4 |
| `KS-parcels-sedgwick` | parcels | [ParcelsTrim_Dynamic_SP](https://www.sedgwickcounty.org/gis/data-layers/?id=14) | Sedgwick County GIS | arcgis_rest |  | unknown | no | yes | T4 |
| `KS-parcels-wyandotte` | parcels | [Wyandotte tax-map parcels](https://gisweb.wycokck.org/arcgis/rest/services/GISPW/PW_Parcels/MapServer) | Unified Government of Wyandotte County/KCK | arcgis_rest |  | restricted | yes | unknown | R |
| `KS-zoning-wichita` | zoning | [Public_Op_Zoning_Dynamic_SP_view](https://www.arcgis.com/home/item.html?id=7810cf51e8ce410089adb42448b432d3) | Sedgwick County GIS | arcgis_rest | 1 | unknown | yes | no | none |

## KY — Kentucky

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `KY-building_footprints-ornl` | building_footprints | [Ky ORNL Building Footprints](https://kygisserver.ky.gov/arcgis/rest/services/WGS84WM_Services/Ky_ORNL_Building_Footprints_WGS84WM/MapServer) | KY Division of Geographic Information | arcgis_rest |  | unknown | yes | no | none |
| `KY-parcels-fayette` | parcels | [LFUCG Parcel](https://www.arcgis.com/home/item.html?id=e4a525d8772741468205e82fc173db22) | Lexington-Fayette Urban County Government GIS | arcgis_rest | 11,443 | unknown | yes | no | T3 |
| `KY-parcels-kygeonet` | parcels | [KyGeoNet PVA parcels (secured statewide collection)](https://technology.ky.gov/GIS/GIAC%20Meeting%20Minutes/GIAC%20agenda%20and%20meeting%20materials%20April%2016%202025.pdf) | KY Commonwealth Office of Technology / GIAC | login_required |  | no | no | unknown | R |
| `KY-parcels-lojic-jefferson` | parcels | [Jefferson County KY Parcels (LOJIC / PVA)](https://catalog.data.gov/dataset/jefferson-county-ky-parcels) | LOJIC / Louisville Metro | arcgis_rest | 29,337 | unknown | yes | no | T3 |

## LA — Louisiana

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `LA-parcels-ebr` | parcels | [EBR Tax Parcel](https://maps.brla.gov/gis/rest/services/Cadastral/Tax_Parcel/MapServer) | EBRGIS / EBR Assessor | arcgis_rest | 20,582 | unknown | yes | yes | T3 |
| `LA-parcels-orleans` | parcels | [Parcels To Join (GEOPIN/TAXBILL)](https://data.nola.gov/d/pzqp-4ri7) | City of New Orleans GIS | socrata |  | unknown | yes | unknown | T3 |

## ME — Maine

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `ME-land_cover-melcd` | land_cover | [Maine Land Cover Dataset (1999-2001; 2004 county pieces)](https://www.maine.gov/geolib/) | MEGIS | arcgis_rest |  | unknown | yes | no | none |
| `ME-parcels-organized-towns` | parcels | [Maine Parcels Organized Towns](https://www.arcgis.com/home/item.html?id=346131b710a645ffb624f448a9cba6d4) | Maine Office of GIS (MEGIS) / Maine GeoLibrary | arcgis_rest | 70,838 | yes | yes | no | T3 |
| `ME-transit-gpmetro` | transit | [Greater Portland METRO GTFS](https://mobilitydatabase.org/feeds/gtfs/mdb-2642) | Greater Portland Transit District | direct_download |  | unknown | yes | no | T2 |

## MD — Maryland

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MD-land_use-mdp2010` | land_use | [Maryland Land Use Land Cover 2010](https://geodata.md.gov/) | MD Dept of Planning / MD iMAP | arcgis_rest |  | yes | yes | no | T2 |
| `MD-parcels-imap-boundaries` | parcels | [Maryland Parcel Boundaries (SDAT + MDP)](https://www.arcgis.com/home/item.html?id=b33e5f03d50844b8819a4046ecfe0d97) | MD iMAP / MD Dept of Planning / SDAT | arcgis_rest | 228,872 | yes | yes | yes | T1 |
| `MD-transit-mdotmta` | transit | [MDOT MTA GTFS (local bus; light rail, metro, MARC separate)](https://www.mta.maryland.gov/developer-resources) | Maryland Transit Administration | direct_download |  | unknown | yes | no | T2 |
| `MD-zoning-mdp-generalized` | zoning | [Generalized Zoning (2021; 2025 draft)](https://www.arcgis.com/home/item.html?id=a0f36166353b4375a7af73eff610a887) | Maryland Department of Planning | arcgis_rest | 577 | yes | yes | no | T1 |

## MA — Massachusetts

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MA-building_footprints-massgis` | building_footprints | [Building Structures (2-D)](https://www.arcgis.com/home/item.html?id=607d9827695341deb11b44a686b45fa4) | MassGIS | arcgis_rest | 267,897 | yes | yes | no | T2 |
| `MA-land_cover-lclu2016` | land_cover | [Land Cover-Land Use (2016)](https://www.arcgis.com/home/item.html?id=0fe545e5b58f4082a1a9132f5f7b3c15) | MassGIS (C-CAP land cover + assessor land use) | arcgis_rest | 2,278,652 | yes | yes | no | T2 |
| `MA-parcels-massgis-l3` | parcels | [Massachusetts Property Tax Parcels (MassGIS Level 3)](https://www.arcgis.com/home/item.html?id=73d4c766167848b795f1048cad3919c7) | MassGIS | arcgis_rest | 255,963 | yes | yes | yes | T1 |
| `MA-permits-boston` | permits | [Approved Building Permits](https://data.boston.gov/dataset/approved-building-permits) | City of Boston (Analyze Boston) | ckan |  | yes | yes | unknown | T3 |
| `MA-transit-mbta` | transit | [MBTA GTFS](https://www.mbta.com/developers) | MBTA | direct_download |  | yes | yes | no | T2 |
| `MA-zoning-mbta3a-atlas` | zoning | [MBTA Communities (3A) District Atlas](https://www.arcgis.com/home/item.html?id=8ba86e99e59d4f20a75e3860e46a8ed8) | MA EOHLC / MassGIS | arcgis_rest | 48 | yes | yes | no | T1 |

## MI — Michigan

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MI-parcels-statewide-internal` | parcels | [Michigan statewide parcel layer (state internal use)](https://www.michigan.gov/dtmb/services/maps/mgf-data-hub/boundaries-and-mgf/boundary-faqs) | DTMB Center for Shared Solutions | none |  | no | no | unknown | R |
| `MI-permits-detroit` | permits | [Detroit Building Permits (BSEED)](https://data.detroitmi.gov) | City of Detroit | arcgis_rest | 4,760 | unknown | yes | no | T3 |
| `MI-zoning-detroit` | zoning | [Detroit Zoning](https://data.detroitmi.gov) | City of Detroit (D3 org) | arcgis_rest |  | restricted | yes | no | none |

## MN — Minnesota

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MN-landcover-mlccs` | land_cover | [Minnesota Land Cover Classification System (MLCCS)](https://gisdata.mn.gov) | MN DNR | arcgis_rest | 8 | unknown | yes | no | none |
| `MN-landuse-metc-2025` | land_use | [Metropolitan Council Generalized Land Use 2025 / 2020](https://gisdata.mn.gov) | Metropolitan Council | arcgis_rest | 2 | yes | yes | no | T3 |
| `MN-parcels-opt-in` | parcels | [Parcels, Compiled from Opt-In Open Data Counties, Minnesota](https://gisdata.mn.gov/dataset/plan-parcels-open) | MnGeo / Minnesota Geospatial Commons | arcgis_rest | 271,020 | unknown | yes | yes | T2 |
| `MN-permits-minneapolis` | permits | [Minneapolis CCS Permits](https://opendata.minneapolismn.gov) | City of Minneapolis | arcgis_rest | 40,963 | yes | yes | yes | T3 |
| `MN-permits-stpaul` | permits | [Saint Paul Building Permits](https://information.stpaul.gov) | City of Saint Paul | arcgis_rest | 8,659 | yes | yes | yes | T3 |
| `MN-transit-metrotransit` | transit | [Metro Transit GTFS static](https://www.metrotransit.org/developer-resources) | Metropolitan Council Metro Transit | direct_download |  | unknown | yes | no | none |
| `MN-zoning-minneapolis` | zoning | [Minneapolis Planning Primary Zoning](https://opendata.minneapolismn.gov) | City of Minneapolis | arcgis_rest | 130 | yes | yes | no | T3 |

## MS — Mississippi

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MS-parcels-maris-2024` | parcels | [MS Parcels August 2024 (East/West MDEQ parcels)](https://maris.mississippi.edu/) | MARIS / Mississippi State Univ (MDEQ) | arcgis_rest | 200,604 | unknown | yes | yes | T2 |

## MO — Missouri

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MO-parcels-jackson-kc` | parcels | [Jackson County Cadastral / KCMO parcels](https://jcgis.jacksongov.org/arcgis/rest/services/Cadastral) | Jackson County GIS; City of Kansas City MO | arcgis_rest |  | unknown | yes | unknown | T4 |
| `MO-parcels-none-statewide` | parcels | [No statewide Missouri parcel layer found](https://msdis.missouri.edu/) | MSDIS / state | none |  | no | no | unknown | T4 |
| `MO-parcels-stlcity` | parcels | [St_Louis_Parcels PARCELS](https://www.stlouis-mo.gov/data/parcels.cfm) | City of St. Louis | arcgis_rest | 13,434 | unknown | yes | yes | T3 |
| `MO-parcels-stlcounty` | parcels | [St. Louis County parcels](https://www.stlouiscountymo.gov/) | St. Louis County GIS | none |  | unknown | no | unknown | T4 |
| `MO-permits-kcmo` | permits | [Permits - CPD Dataset (KCMO)](https://data.kcmo.org/d/ntw8-aacc) | City of Kansas City, MO | socrata | 68,103 | unknown | yes | yes | T3 |
| `MO-transit-metrostl` | transit | [Metro St. Louis developer resources](https://www.metrostlouis.org/developer-resources/) | Bi-State Development | none |  | unknown | no | no | none |

## MT — Montana

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `MT-land_cover-msdi` | land_cover | [Montana Land Cover (MSDI framework)](https://msl.mt.gov/GIS/LandUse) | Montana State Library | arcgis_rest |  | unknown | no | no | none |
| `MT-parcels-dnrc-mirror` | parcels | [Cadastral Parcels (DNRC mirror)](https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0) | Montana DNRC | arcgis_rest | 92,100 | unknown | yes | yes | T2 |
| `MT-parcels-msl` | parcels | [Montana Cadastral Framework: Montana Parcels](https://msl.mt.gov/geoinfo/) | Montana State Library / state DOR | arcgis_rest | 92,130 | unknown | no | yes | T2 |
| `MT-transit-mountainline` | transit | [Mountain Line GTFS](https://mountainline.com/) | Missoula Urban Transportation District | direct_download |  | unknown | yes | no | none |

## NE — Nebraska

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NE-parcels-statewide` | parcels | [Statewide Parcels Current (2024)](https://giscat.ne.gov) | Nebraska OCIO / GIS Council | arcgis_rest | 115,489 | unknown | yes | yes | T1 |
| `NE-zoning-omaha` | zoning | [Omaha Zoning](https://dcgis.org) | City of Omaha Planning / Douglas County GIS | arcgis_rest | 1,975 | unknown | yes | no | T3 |

## NV — Nevada

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NV-parcels-dwr` | parcels | [County Parcels in Nevada](https://arcgis.water.nv.gov/arcgis/rest/services/BaseLayers/County_Parcels_in_Nevada/MapServer) | Nevada Division of Water Resources (source: State Demographer) | arcgis_rest | 139,418 | no | yes | no | R |
| `NV-parcels-ndot-2018` | parcels | [Statewide Parcels (All Parcels -2018-12-31)](https://gis.dot.nv.gov/agsphs/rest/services/Reference/Statewide_Parcels/MapServer) | Nevada DOT / Division of State Lands | arcgis_rest | 129,337 | unknown | yes | yes | R |
| `NV-transit-rtcsnv` | transit | [RTC Southern Nevada GTFS](https://www.rtcsnv.com/) | RTC of Southern Nevada | direct_download |  | unknown | yes | no | none |

## NH — New Hampshire

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NH-parcels-mosaic` | parcels | [NH Parcel Mosaic - Polygons](https://www.arcgis.com/home/item.html?id=46ef5d95fd1848498d8bfb95b1010a34) | NH Dept of Revenue Administration via NH GRANIT | arcgis_rest | 61,712 | yes | yes | unknown | T2 |
| `NH-zoning-atlas` | zoning | [New Hampshire Zoning Atlas](https://anselm.edu/nh-zoning-atlas) | Saint Anselm College + NH Housing (part of National Zoning Atlas) | none |  | restricted | no | no | R |

## NJ — New Jersey

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NJ-land_use-lulc2020` | land_use | [Land Use/Land Cover of New Jersey 2020](https://www.arcgis.com/home/item.html?id=2deaaa3cadd94166bdbff92a44ade284) | NJDEP Bureau of GIS | arcgis_rest | 69,977 | yes | yes | no | T2 |
| `NJ-parcels-modiv-composite` | parcels | [Parcels and MOD-IV Composite of NJ](https://www.arcgis.com/home/item.html?id=533599bbfbaa4748bf39faf1375a8a9c) | NJ OIT Office of GIS (NJOGIS) | arcgis_rest | 348,124 | yes | yes | yes | T2 |
| `NJ-permits-dca-construction` | permits | [Construction Reporter / Development Trend Viewer](https://www.nj.gov/dca/codes/reporter/) | NJ Department of Community Affairs | none |  | unknown | no | unknown | T3 |
| `NJ-transit-njtransit` | transit | [NJ TRANSIT GTFS](https://developer.njtransit.com/) | NJ TRANSIT | login_required |  | no | no | no | R |

## NM — New Mexico

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NM-parcels-none` | parcels | [No statewide parcel layer found (RGIS/EDAC; NM Taxation dept)](https://rgis.unm.edu/about/) | UNM EDAC RGIS | none |  | unknown | no | unknown | T4 |
| `NM-parcels-santafe` | parcels | [TaxParcels (assessor)](https://sfcomaps.santafecountynm.gov/restsvc/rest/services/TaxParcelsDB/MapServer) | Santa Fe County Assessor GIS | arcgis_rest | 9,072 | unknown | yes | yes | T3 |
| `NM-transit-abqride` | transit | [ABQ RIDE GTFS](https://www.cabq.gov/transit/bus-routes-and-schedules) | City of Albuquerque | direct_download |  | unknown | yes | no | none |
| `NM-zoning-abq` | zoning | [IDO Zoning](https://www.arcgis.com/home/item.html?id=ba5fb01294614f51a4346546002cb030) | City of Albuquerque AGIS | arcgis_rest | 1,613 | unknown | yes | no | T3 |

## NY — New York

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NY-building_footprints-nys` | building_footprints | [NYS Building Footprints](https://gis.ny.gov/) | NYS ITS Geospatial Services | arcgis_rest |  | unknown | yes | no | T2 |
| `NY-parcels-nyc-pluto` | parcels | [Primary Land Use Tax Lot Output (PLUTO)](https://data.cityofnewyork.us/d/64uk-42ks) | NYC Department of City Planning | socrata |  | yes | yes | unknown | T1 |
| `NY-parcels-nys-public` | parcels | [NYS Tax Parcels Public (2025 roll)](https://gis.ny.gov/parcels) | NYS ITS Geospatial Services / ORPTS | arcgis_rest | 382,753 | yes | yes | yes | T3 |
| `NY-permits-nyc-dob` | permits | [DOB Permit Issuance / DOB NOW: Build - Approved Permits](https://data.cityofnewyork.us/d/ipu4-2q9a) | NYC Department of Buildings | socrata |  | yes | yes | yes | T3 |
| `NY-transit-mta` | transit | [MTA GTFS (subway; bus, LIRR, MNR separate)](https://www.mta.info/developers) | Metropolitan Transportation Authority | direct_download |  | unknown | yes | no | T2 |

## NC — North Carolina

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `NC-parcels-statewide` | parcels | [NC1Map Parcels (polys)](https://www.nconemap.gov/) | NC OneMap / NC CGIA | arcgis_rest | 593,890 | unknown | yes | yes | T2 |
| `NC-transit-cats` | transit | [CATS GTFS](https://mobilitydatabase.org/feeds/gtfs/mdb-2265) | Charlotte Area Transit System | direct_download |  | unknown | yes | no | none |
| `NC-zoning-ncatlas` | zoning | [Code for the Carolinas NC zoning (National Zoning Atlas methodology)](https://zenodo.org/records/10028554) | Code for the Carolinas / Zenodo | direct_download |  | restricted | no | no | R |
| `NC-zoning-ncstate-ml` | zoning | [Predicted statewide zoning (random forest, 30 m raster)](https://zenodo.org/records/8136886) | NC State / NC Sea Grant / UNC | direct_download |  | unknown | yes | no | none |

## ND — North Dakota

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `ND-assessment-taxroll` | assessment | [NDGISHUB Parcels_TaxRoll (table)](https://www.gis.nd.gov/news/north-dakota-statewide-parcels) | ND GIS Hub | arcgis_rest | 74,900 | yes | yes | yes | T2 |
| `ND-landcover-hub` | land_cover | [ND GIS Hub Land Use Land Cover (GAP 2005/2010, NASS CDL 1997-2021, NLCD, USFWS)](https://ndgishub.nd.gov/arcgis/rest/services/All_LanduseLandcover/MapServer) | ND GIS Hub | arcgis_rest |  | yes | yes | no | none |
| `ND-parcels-statewide` | parcels | [NDGISHUB Parcels (boundaries)](https://www.gis.nd.gov/news/north-dakota-statewide-parcels) | ND GIS Hub / ND Information Technology | arcgis_rest | 74,231 | yes | yes | no | T2 |

## OH — Ohio

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `OH-parcels-odnr-live` | parcels | [Ohio Statewide Parcels - Live (ODNR landbase)](https://gis.ohiodnr.gov/arcgis/rest/services/OIT_Services/odnr_landbase/MapServer) | Ohio DNR / OIT | arcgis_rest | 631,833 | unknown | yes | yes | none |
| `OH-parcels-statewide` | parcels | [Ohio Statewide Parcels Public View](https://ohioparcels-geohio.hub.arcgis.com) | OGRIP / State of Ohio | arcgis_rest | 631,361 | yes | yes | yes | T2 |
| `OH-permits-cleveland` | permits | [Cleveland Issued Building Permits](https://opendata.clevelandohio.gov) | City of Cleveland (opendataCLE) | arcgis_rest | 20,164 | restricted | yes | yes | none |
| `OH-transit-cota` | transit | [COTA open data page (GTFS)](https://www.cota.com/data/) | Central Ohio Transit Authority | direct_download |  | unknown | no | no | none |
| `OH-transit-gcrta` | transit | [GCRTA GTFS static](https://www.riderta.com/developers) | Greater Cleveland RTA | direct_download |  | unknown | yes | no | none |
| `OH-transit-sorta` | transit | [Cincinnati Metro (SORTA) GTFS static](https://www.go-metro.com) | SORTA / Cincinnati Metro | direct_download |  | unknown | yes | no | none |
| `OH-zoning-cincinnati` | zoning | [Cincinnati Zoning - Open Data (CAGIS)](https://cagisonline.hamilton-co.org) | CAGIS / City of Cincinnati | arcgis_rest | 247 | yes | yes | no | T3 |
| `OH-zoning-columbus` | zoning | [Columbus Base Zoning Districts](https://maps2.columbus.gov/arcgis/rest/services/Schemas/BuildingZoning/MapServer) | City of Columbus Dept of Building and Zoning Services | arcgis_rest | 1,887 | yes | yes | no | T3 |

## OK — Oklahoma

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `OK-parcels-none` | parcels | [No statewide parcel layer found (OKMaps lists framework layers, parcels not among them)](https://atlas.co/data-portals/okmaps-oklahoma/) | none found | none |  | unknown | no | unknown | T4 |
| `OK-parcels-oklahoma-tulsa` | parcels | [Oklahoma County / Tulsa County parcels](https://www.esri.com/en-us/lg/industry/government/stories/oklahoma-countys-assessors-office-modernizes-workflows-with-gis) | Oklahoma County Assessor; Tulsa County Assessor | none |  | unknown | no | unknown | T4 |

## OR — Oregon

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `OR-building_footprints-rlis` | building_footprints | [Building Footprint Database (RLIS)](https://www.arcgis.com/home/item.html?id=2703b31894cd4065bfd30c4706e0fc76) | Oregon Metro (RLIS) | arcgis_rest |  | yes | yes | unknown | T3 |
| `OR-parcels-geohub-statewide` | parcels | [Oregon Statewide Parcels Initiative (GEOHub parcels page / Oregon Parcels Viewer)](https://geohub.oregon.gov/pages/9f4e2fffa6bb4328913a7adb7401d2b1) | Oregon GEO (DAS) | none |  | unknown | no | unknown | T3 |
| `OR-parcels-rlis-taxlots` | parcels | [Taxlots (Public) - RLIS](https://rlisdiscovery.oregonmetro.gov/datasets/9d3c396ffad44649bc7451465aa300f0/about) | Oregon Metro (RLIS) | arcgis_rest | 64,719 | yes | yes | no | T3 |
| `OR-transit-trimet` | transit | [TriMet GTFS](https://developer.trimet.org/) | TriMet | direct_download |  | unknown | yes | no | none |
| `OR-zoning-dlcd` | zoning | [Oregon Statewide Zoning (DLCD 2023)](https://www.arcgis.com/home/item.html?id=72416393747c4cdf9110920656f90f83) | Oregon DLCD via Oregon GEO (OR_FRAMEWORK) | arcgis_rest | 11,482 | yes | yes | no | T2 |
| `OR-zoning-geohub-low-link` | zoning | [GEOHub map link 'oregon-geo::low'](https://geohub-oregon-geo.hub.arcgis.com/maps/oregon-geo::low/explore) | Oregon GEO | none |  | unknown | no | unknown | none |
| `OR-zoning-rlis` | zoning | [Zoning (RLIS regional)](https://www.arcgis.com/home/item.html?id=f7eb5e81c0b947ca96d62af048a54b11) | Oregon Metro (RLIS) | arcgis_rest | 1,757 | yes | yes | no | T3 |

## PA — Pennsylvania

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `PA-assessment-allegheny` | assessment | [Allegheny County Property Assessments](https://data.wprdc.org/dataset/property-assessments) | Allegheny County via WPRDC | ckan |  | yes | yes | unknown | T3 |
| `PA-assessment-philadelphia-history` | assessment | [Philadelphia Assessment History](https://opendataphilly.org/datasets/philadelphia-properties-and-assessment-history/) | City of Philadelphia, OPA | arcgis_rest | 747,631 | yes | yes | no | T3 |
| `PA-assessment-philadelphia-opa` | assessment | [Philadelphia OPA Properties (public)](https://opendataphilly.org/datasets/philadelphia-properties-and-assessment-history/) | City of Philadelphia, Office of Property Assessment | arcgis_rest | 58,369 | yes | yes | yes | T3 |
| `PA-building_footprints-allegheny` | building_footprints | [Allegheny County Building Footprints](https://www.pasda.psu.edu/) | Allegheny County | arcgis_rest | 60,186 | yes | yes | no | T3 |
| `PA-building_footprints-philadelphia` | building_footprints | [Philadelphia Building Footprints](https://opendataphilly.org/datasets/buildings/) | City of Philadelphia | arcgis_rest | 54,590 | yes | yes | no | T3 |
| `PA-land_cover-chesbay-lulc` | land_cover | [Chesapeake Bay Land Use/Land Cover 1 m (2022 Edition; 2024 USGS release)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1888) | USGS / Chesapeake Conservancy / UVM SAL | direct_download |  | yes | yes | no | T2 |
| `PA-land_use-allegheny` | land_use | [Allegheny County Landuse 2006 (PASDA)](https://www.pasda.psu.edu/) | Allegheny County | arcgis_rest | 2,152 | yes | yes | no | T3 |
| `PA-land_use-berks-flu` | land_use | [Berks County Future Land Use 2030](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2249) | Berks County | arcgis_rest | 4 | restricted | yes | no | none |
| `PA-land_use-centre` | land_use | [Centre County Land Use (2026-01)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2657) | Centre County | arcgis_rest | 3,803 | yes | yes | yes | T3 |
| `PA-land_use-dvrpc-2023` | land_use | [DVRPC Land Use 2023](https://catalog.dvrpc.org/dataset/land-use-2023) | Delaware Valley Regional Planning Commission | arcgis_rest | 33,946 | yes | yes | no | T3 |
| `PA-land_use-lancaster` | land_use | [Lancaster County - Land Use Types (Lulc)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1265) | Lancaster County (via PASDA) | arcgis_rest | 5,157 | yes | yes | no | T3 |
| `PA-land_use-lawrence-spc2010` | land_use | [Lawrence County Land Use/Land Cover 2010 (SPC)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1610) | Southwestern Pennsylvania Commission (via PASDA) | direct_download |  | unknown | yes | no | T3 |
| `PA-land_use-montgomery` | land_use | [Montgomery County Land Use 2025](https://www.arcgis.com/home/item.html?id=17d0b7667daf4af68338f5a7a85b4bba) | Montgomery County Planning Commission / DVRPC | arcgis_rest | 2,139 | yes | yes | no | T3 |
| `PA-land_use-philadelphia` | land_use | [Philadelphia Land Use](https://opendataphilly.org/datasets/land-use/) | City of Philadelphia, DPD | arcgis_rest | 55,907 | yes | yes | no | T3 |
| `PA-land_use-snyder` | land_use | [Snyder County - Current Land Use](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1970) | Snyder County (via PASDA) | arcgis_rest | 2,016 | unknown | yes | no | T3 |
| `PA-land_use-spc-2010` | land_use | [SPC County Land Use/Land Cover 2010 (PASDA)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1604) | Southwestern Pennsylvania Commission | direct_download |  | unknown | yes | no | T3 |
| `PA-land_use-union` | land_use | [Union County - Current Land Use](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=) | Union County (via PASDA) | arcgis_rest | 3,268 | unknown | yes | no | T3 |
| `PA-land_use-washington-spc2010` | land_use | [Washington County Land Use/Land Cover 2010 (SPC)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1611) | Southwestern Pennsylvania Commission (via PASDA) | direct_download |  | unknown | yes | no | T3 |
| `PA-land_use-westmoreland-spc2010` | land_use | [Westmoreland County Land Use/Land Cover 2010 (SPC)](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1612) | Southwestern Pennsylvania Commission (via PASDA) | direct_download |  | unknown | yes | no | T3 |
| `PA-land_use-york` | land_use | [York County - LANDUSE Landcover](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1781) | York County (via PASDA) | arcgis_rest | 8,227 | yes | yes | no | T3 |
| `PA-other-dep-act537` | other | [DEP Act 537 Official Plan Status map / Municipal On-lot Sewage Service Areas](https://www.pa.gov/agencies/dep/programs-and-services/water/clean-water/wastewater-management/act-537-sewage-facilities-program) | PA DEP | none |  | unknown | no | no | none |
| `PA-other-pasda-countyservices` | other | [PASDA county MapServices (mapservices.pasda.psu.edu/server/rest/services/pasda)](https://www.pasda.psu.edu/) | Penn State PASDA | arcgis_rest |  | unknown | yes | unknown | T3 |
| `PA-other-penndot-munis` | other | [PennDOT Pa Municipalities (via PASDA)](https://www.pasda.psu.edu/) | PennDOT | arcgis_rest | 256 | unknown | yes | no | none |
| `PA-parcels-adams` | parcels | [Adams County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1918) | Adams County | arcgis_rest | 4,690 | yes | yes | no | T3 |
| `PA-parcels-allegheny` | parcels | [Allegheny County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1214) | Allegheny County | arcgis_rest | 58,704 | yes | yes | no | T3 |
| `PA-parcels-armstrong` | parcels | [Armstrong County Parcels](https://www.co.armstrong.pa.us) | Armstrong County | request_form |  | unknown | no | unknown | R |
| `PA-parcels-beaver` | parcels | [Beaver County Parcels](https://beavercountypa.gov/getmedia/0180d3ff-552a-49cc-a037-ab6e074a625a/GIS_DataDistribution.pdf) | Beaver County | request_form |  | no | no | unknown | R |
| `PA-parcels-bedford` | parcels | [Bedford County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1695) | Bedford County | arcgis_rest | 3,422 | yes | yes | yes | T3 |
| `PA-parcels-berks` | parcels | [Berks County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2251) | Berks County | arcgis_rest | 15,683 | restricted | yes | yes | T3 |
| `PA-parcels-blair` | parcels | [Blair County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2037) | Blair County | arcgis_rest | 6,612 | yes | yes | no | T3 |
| `PA-parcels-bradford` | parcels | [Bradford County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1916) | Bradford County | arcgis_rest | 3,493 | yes | yes | yes | T3 |
| `PA-parcels-bucks` | parcels | [Bucks County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2084) | Bucks County | arcgis_rest | 23,754 | yes | yes | yes | T3 |
| `PA-parcels-butler` | parcels | [Butler County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1378) | Butler County | arcgis_rest | 9,658 | yes | yes | yes | T3 |
| `PA-parcels-cambria` | parcels | [Cambria County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2168) | Cambria County | arcgis_rest | 8,506 | yes | yes | no | T3 |
| `PA-parcels-cameron` | parcels | [Cameron County Parcels](https://www.arcgis.com/home/item.html?id=8b5ec8a907c94811ad781a33c14f3428) | Cameron County | arcgis_rest | 542 | unknown | yes | yes | T3 |
| `PA-parcels-carbon` | parcels | [Carbon County Parcels](https://carbon-county-open-data-portal-carbongis.hub.arcgis.com) | Carbon County | arcgis_rest | 4,866 | yes | yes | yes | T3 |
| `PA-parcels-centre` | parcels | [Centre County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1276) | Centre County | arcgis_rest | 6,203 | no | yes | no | T3 |
| `PA-parcels-chester` | parcels | [Chester County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1694) | Chester County | arcgis_rest | 19,476 | restricted | yes | yes | T3 |
| `PA-parcels-clarion` | parcels | [Clarion County Parcels](https://gis.co.clarion.pa.us/hosting/rest/services/Parcel_CAMA_/FeatureServer/0) | Clarion County | arcgis_rest |  | unknown | no | unknown | none |
| `PA-parcels-clearfield` | parcels | [Clearfield County Parcels](https://clearfieldco.org/arcgis/rest/services/PV3/MapServer/6) | Clearfield County | arcgis_rest |  | unknown | no | unknown | none |
| `PA-parcels-clinton` | parcels | [Clinton County Parcels](https://www.arcgis.com/home/item.html?id=84e63ee51d8b4689a858d5509455f8ee) | Clinton County | arcgis_rest | 3,335 | unknown | yes | yes | T3 |
| `PA-parcels-columbia` | parcels | [Columbia County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2554) | Columbia County | arcgis_rest | 3,424 | yes | yes | no | T3 |
| `PA-parcels-crawford` | parcels | [Crawford County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1727) | Crawford County | arcgis_rest | 5,920 | no | yes | no | T3 |
| `PA-parcels-cumberland` | parcels | [Cumberland County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2026) | Cumberland County | arcgis_rest | 10,474 | yes | yes | no | T3 |
| `PA-parcels-dauphin` | parcels | [Dauphin County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1789) | Dauphin County | arcgis_rest | 11,676 | no | yes | yes | T3 |
| `PA-parcels-delaware` | parcels | [Delaware County Parcels](https://delcopa.gov/odmi/data.html) | Delaware County | arcgis_rest |  | unknown | no | unknown | none |
| `PA-parcels-elk` | parcels | [Elk County Parcels](https://countyofelkpa.gov/elk-county-offices/it-gis/current-projects) | Elk County | none |  | unknown | no | unknown | none |
| `PA-parcels-erie` | parcels | [Erie County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1742) | Erie County | arcgis_rest | 11,273 | yes | yes | no | T3 |
| `PA-parcels-fayette` | parcels | [Fayette County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2627) | Fayette County | arcgis_rest | 7,800 | yes | yes | no | T3 |
| `PA-parcels-forest` | parcels | [Forest County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2647) | Forest County | arcgis_rest | 1,132 | yes | yes | yes | T3 |
| `PA-parcels-franklin` | parcels | [Franklin County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1794) | Franklin County | arcgis_rest |  | unknown | yes | yes | T3 |
| `PA-parcels-fulton` | parcels | [Fulton County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2067) | Fulton County | arcgis_rest | 2,031 | yes | yes | no | T3 |
| `PA-parcels-greene` | parcels | [Greene County Parcels](https://www.arcgis.com/home/item.html?id=309facd1e6724990ac7ed8eee8a80e69) | Greene County | arcgis_rest | 3,076 | restricted | yes | no | T3 |
| `PA-parcels-huntingdon` | parcels | [Huntingdon County Parcels](https://www.arcgis.com/home/item.html?id=abb199124cbb4b6b8808afaf3eb4b62a) | Huntingdon County | arcgis_rest | 3,012 | unknown | yes | yes | T3 |
| `PA-parcels-indiana` | parcels | [Indiana County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1943) | Indiana County | arcgis_rest | 4,399 | yes | yes | yes | T3 |
| `PA-parcels-jefferson` | parcels | [Jefferson County Parcels](https://www.jeffersoncountypa.gov/) | Jefferson County | none |  | unknown | no | unknown | none |
| `PA-parcels-juniata` | parcels | [Juniata County Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=457) | Juniata County | arcgis_rest | 1,362 | restricted | yes | yes | T3 |
| `PA-parcels-lackawanna` | parcels | [Lackawanna County Parcels (GIS viewer service)](https://www.arcgis.com/home/item.html?id=3603177b799147a48eaa370cbfabf51a) | Lackawanna County GIS | arcgis_rest | 10,315 | unknown | yes | yes | T3 |
| `PA-parcels-lancaster` | parcels | [Lancaster County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2215) | Lancaster County (via PASDA) | arcgis_rest | 18,899 | restricted | yes | no | T3 |
| `PA-parcels-lancaster-hub` | parcels | [Lancaster County Parcels (County GIS Hub)](https://lancastercountypa.gov/1215/GIS-Data) | Lancaster County GIS | arcgis_rest | 18,898 | yes | yes | yes | T3 |
| `PA-parcels-lawrence` | parcels | [Lawrence County Tax Parcels CAMA](https://gis.leoc.net:6443/arcgis/rest/services/LAWRENCEGIS/TaxParcelCAMA/MapServer) | Lawrence County GIS | arcgis_rest | 5,873 | unknown | yes | yes | T3 |
| `PA-parcels-lebanon` | parcels | [Lebanon County Tax Parcels](https://www.lebanoncountypa.gov/getmedia/c45d151b-f681-4a40-8279-b5a40581e8cf/LebCo_GIS_Countywide_DataRequestForm.pdf) | Lebanon County GIS | request_form | 5,438 | no | yes | yes | R |
| `PA-parcels-lehigh` | parcels | [Lehigh County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2065) | Lehigh County (via PASDA) | arcgis_rest | 12,531 | yes | yes | no | T3 |
| `PA-parcels-lehigh-assessment` | parcels | [Lehigh County Assessment Parcels (points)](https://www.arcgis.com/home/item.html?id=2a45759ec4fb4a9fbd1d75d6d43fc4b5) | Lehigh County GIS | arcgis_rest | 13,592 | restricted | yes | yes | R |
| `PA-parcels-luzerne` | parcels | [Luzerne County Tax Parcels](https://pa-luzernecounty.civicplus.com/1229/How-do-I-get-GIS-Data) | Luzerne County GIS/Mapping | request_form | 17,638 | no | yes | yes | R |
| `PA-parcels-lycoming` | parcels | [Lycoming County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1278) | Lycoming County (via PASDA) | arcgis_rest | 5,143 | yes | yes | no | T3 |
| `PA-parcels-mckean` | parcels | [McKean County Parcels (BPV2 viewer service)](https://www.mckeancountypa.gov/departments/gis/) | McKean County GIS | arcgis_rest |  | unknown | no | unknown | none |
| `PA-parcels-mercer` | parcels | [Mercer County - Tax Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1793) | Mercer County (via PASDA) | arcgis_rest | 5,800 | yes | yes | yes | T3 |
| `PA-parcels-mifflin` | parcels | [Mifflin County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1791) | Mifflin County (via PASDA) | arcgis_rest | 2,454 | yes | yes | no | T3 |
| `PA-parcels-monroe` | parcels | [Monroe County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2024) | Monroe County (via PASDA) | arcgis_rest | 9,864 | yes | yes | no | T3 |
| `PA-parcels-montgomery` | parcels | [Montgomery County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1960) | Montgomery County (via PASDA) | arcgis_rest | 30,973 | yes | yes | yes | T3 |
| `PA-parcels-montour` | parcels | [Montour County - Tax Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2558) | Montour County (via PASDA) | arcgis_rest | 898 | yes | yes | no | T3 |
| `PA-parcels-northampton` | parcels | [Northampton County Parcels (Land_Records_LGM)](https://gis.northamptoncounty.org/arcgisweb/rest/services/Assessment_Services/Land_Records_LGM/MapServer) | Northampton County Assessment/GIS | arcgis_rest | 12,336 | unknown | yes | yes | T3 |
| `PA-parcels-northumberland` | parcels | [Northumberland County Parcels](https://www.arcgis.com/home/item.html?id=0118dc924041498d96e7bf0541f60f6a) | Northumberland County GIS | arcgis_rest |  | unknown | no | unknown | none |
| `PA-parcels-pasda-statewide` | parcels | [Pennsylvania Parcels (Available) — PASDA compiled](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1696) | Penn State PASDA (compiled from county submissions) | arcgis_rest | 439,617 | yes | yes | no | T2 |
| `PA-parcels-perry` | parcels | [Perry County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1910) | Perry County (via PASDA) | arcgis_rest | 2,469 | yes | yes | no | T3 |
| `PA-parcels-philadelphia-dor` | parcels | [Philadelphia DOR Parcels](https://opendataphilly.org/datasets/department-of-records-property-parcels/) | City of Philadelphia, Dept. of Records | arcgis_rest | 60,808 | yes | yes | no | T3 |
| `PA-parcels-pike` | parcels | [Pike County Parcels](https://gis.pikepa.org/arcgis/rest/services/PikeCo_Parcels/MapServer) | Pike County GIS | arcgis_rest | 6,282 | unknown | yes | yes | T3 |
| `PA-parcels-potter` | parcels | [Potter County Tax Parcels](https://www.PotterCountyPA.net/post/_docs/GIS_Assessment_Agreement.pdf) | Potter County GIS/Assessment | request_form | 1,783 | no | yes | yes | R |
| `PA-parcels-schuylkill` | parcels | [Schuylkill County Parcels](http://www.co.schuylkill.pa.us) | Schuylkill County GIS | request_form |  | no | no | unknown | R |
| `PA-parcels-snyder` | parcels | [Snyder County - Parcel Polygons](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1975) | Snyder County (via PASDA) | arcgis_rest | 2,419 | unknown | yes | no | T3 |
| `PA-parcels-somerset` | parcels | Somerset County (PA) parcels | Somerset County | none |  | unknown | no | unknown | none |
| `PA-parcels-sullivan` | parcels | [Sullivan County Parcels](https://www.arcgis.com/home/item.html?id=4b99cf7c9f1d4d2f80f8b925c8053e46) | Sullivan County (AGOL org sullcopa) | arcgis_rest | 899 | unknown | yes | no | T3 |
| `PA-parcels-susquehanna` | parcels | [Susquehanna County Parcels](https://www.arcgis.com/home/item.html?id=82849f70aa0949fa829b33226842cb2c) | Susquehanna County (hosted; via PA AgMaps reference) | arcgis_rest | 2,847 | unknown | yes | yes | T3 |
| `PA-parcels-tioga` | parcels | [Tioga County (PA) parcels](https://tiogacountypa.us/Departments/GIS/Fee-Schedule) | Tioga County GIS Dept | request_form |  | no | no | no | R |
| `PA-parcels-union` | parcels | [Union County - Tax Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1993) | Union County (via PASDA) | arcgis_rest | 2,040 | unknown | yes | unknown | T3 |
| `PA-parcels-venango` | parcels | [Venango County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1998) | Venango County (via PASDA) | arcgis_rest | 3,847 | yes | yes | no | T3 |
| `PA-parcels-warren` | parcels | [Warren County - Tax Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1949) | Warren County (via PASDA) | arcgis_rest | 3,123 | yes | yes | no | T3 |
| `PA-parcels-washington` | parcels | [Washington County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1928) | Washington County (via PASDA) | arcgis_rest | 12,194 | no | yes | yes | T3 |
| `PA-parcels-wayne` | parcels | [Wayne County (PA) parcels](https://aging.waynecountypa.gov/303/Mapping-Services) | Wayne County Planning/GIS | request_form |  | no | no | unknown | R |
| `PA-parcels-westmoreland` | parcels | [Westmoreland County parcels](https://www.westmorelandcountypa.gov/144/GIS-Fee-Schedule) | Westmoreland County GIS/Tax Mapping | request_form |  | no | no | yes | R |
| `PA-parcels-wyoming` | parcels | [Wyoming County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2056) | Wyoming County (via PASDA) | arcgis_rest | 1,668 | restricted | yes | yes | T3 |
| `PA-parcels-york` | parcels | [York County - Parcels](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1783) | York County (via PASDA) | arcgis_rest | 17,406 | restricted | yes | yes | T3 |
| `PA-permits-pgh-pli` | permits | [PLI Permits (2019-present)](https://data.wprdc.org/dataset/pli-permits) | City of Pittsburgh via WPRDC | ckan |  | yes | yes | yes | none |
| `PA-permits-phila-li` | permits | [L&I Building & Zoning Permits 2007-present](https://opendataphilly.org/datasets/licenses-and-inspections-building-and-zoning-permits/) | City of Philadelphia L&I | api |  | unknown | yes | unknown | none |
| `PA-permits-philadelphia-li` | permits | [Philadelphia L&I Building and Zoning Permits](https://opendataphilly.org/datasets/licenses-and-inspections-building-permits/) | City of Philadelphia, Dept. of Licenses and Inspections | arcgis_rest | 93,829 | unknown | yes | yes | T3 |
| `PA-permits-statewide-none` | permits | [No statewide PA building permit dataset found (UCC enforced locally)](https://www.dli.pa.gov/ucc) | PA L&I | none |  | unknown | no | no | none |
| `PA-transit-lanta` | transit | [LANTA GTFS](https://mobilitydatabase.org/feeds/gtfs/mdb-506) | LANTA | direct_download |  | unknown | yes | no | none |
| `PA-transit-prt` | transit | [Pittsburgh Regional Transit GTFS (WPRDC archive)](https://data.wprdc.org/dataset/gtfs-archive) | Pittsburgh Regional Transit via WPRDC | ckan |  | yes | yes | no | none |
| `PA-transit-rabbittransit` | transit | [rabbittransit GTFS (Capital Region, York/Adams)](https://rabbittransit.org/about/developer-resources) | rabbittransit | direct_download |  | unknown | yes | no | none |
| `PA-transit-septa` | transit | [SEPTA GTFS (bus/trolley/subway + regional rail)](https://opendataphilly.org/datasets/septa-gtfs/) | SEPTA | direct_download |  | unknown | yes | no | none |
| `PA-zoning-municipal-adu-tracker` | zoning | Pennsylvania municipal zoning ordinances and fee schedules (official municipal websites) | Pennsylvania municipalities | none |  | yes | no | no | none |
| `PA-zoning-adams` | zoning | [Adams County compiled municipal zoning](https://www.arcgis.com/home/item.html?id=391cd8f940da474f867607a5869f25f5) | Adams County | arcgis_rest | 61 | yes | yes | no | T3 |
| `PA-zoning-bucks` | zoning | [Bucks County compiled municipal zoning](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1929) | Bucks County | arcgis_rest | 242 | yes | yes | no | T3 |
| `PA-zoning-carbon` | zoning | [Carbon County compiled municipal zoning](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2047) | Carbon County | arcgis_rest | 33 | yes | yes | no | T3 |
| `PA-zoning-centre` | zoning | [Centre County compiled municipal zoning](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2662) | Centre County | arcgis_rest | 38 | yes | yes | no | T3 |
| `PA-zoning-chester` | zoning | [Chester County Zoning_Edit_Working](https://www.arcgis.com/home/item.html?id=95f86bb3633344139ac2a8e5992dc230) | Chester County Planning Commission | arcgis_rest |  | no | yes | unknown | R |
| `PA-zoning-clinton` | zoning | [Clinton County compiled municipal zoning](https://www.arcgis.com/home/item.html?id=100898e5a7df45048e6ff8eef7872c08) | Clinton County | arcgis_rest | 7 | unknown | yes | no | T3 |
| `PA-zoning-delaware` | zoning | [Delaware County compiled municipal zoning](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=2174) | Delaware County | arcgis_rest | 52 | yes | yes | no | T3 |
| `PA-zoning-lancaster` | zoning | [Lancaster County Zoning (Premium Data Hub)](https://lancastercountypa.gov/143) | Lancaster County GIS | login_required |  | no | no | unknown | R |
| `PA-zoning-montgomery` | zoning | [Montgomery County Municipal Zoning](https://www.arcgis.com/home/item.html?id=4c79f738eae542c79896e651ef1930df) | Montgomery County Planning Commission / GIS | arcgis_rest | 339 | yes | yes | no | T3 |
| `PA-zoning-nza-pa` | zoning | [Pennsylvania Zoning Atlas (National Zoning Atlas)](https://www.zoningatlas.org/pennsylvania) | National Zoning Atlas (non-government) | none |  | restricted | no | no | R |
| `PA-zoning-philadelphia-base` | zoning | [Philadelphia Zoning Base Districts](https://opendataphilly.org/datasets/zoning-base-districts/) | City of Philadelphia, Dept. of Planning and Development | arcgis_rest | 2,920 | yes | yes | no | T3 |
| `PA-zoning-philadelphia-overlays` | zoning | [Philadelphia Zoning Overlays](https://opendataphilly.org/datasets/zoning-overlays/) | City of Philadelphia, DPD | arcgis_rest | 19 | yes | yes | no | T3 |
| `PA-zoning-pittsburgh` | zoning | [Pittsburgh Zoning (via PASDA PittsburghCity)](https://data.wprdc.org/dataset/zoning) | City of Pittsburgh | arcgis_rest | 105 | unknown | yes | no | T3 |
| `PA-zoning-schuylkill` | zoning | [Schuylkill County Zoning Boundaries](https://www.arcgis.com/home/item.html?id=02453e85924d453cb48ae45a07c9e601) | Schuylkill County GIS | arcgis_rest | 30 | unknown | yes | no | T3 |
| `PA-zoning-snyder` | zoning | [Snyder County - Zoning District](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1983) | Snyder County (via PASDA) | arcgis_rest | 131 | unknown | yes | no | T3 |
| `PA-zoning-union` | zoning | [Union County - Zoning District](https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset=1997) | Union County (via PASDA) | arcgis_rest | 22 | unknown | yes | no | T3 |
| `PA-zoning-venango` | zoning | [Venango County Zoning](https://www.arcgis.com/home/item.html?id=4604a27f264e403cb6d0998fba821b6b) | Venango County Regional Planning Commission | arcgis_rest | 23 | unknown | yes | no | T3 |
| `PA-zoning-wprdc-alle-ordinances` | zoning | [Allegheny County Municipal Land Use Ordinances](https://data.wprdc.org/dataset/allegheny-county-municipal-land-use-ordinances) | Allegheny County Economic Development via WPRDC | ckan |  | yes | yes | unknown | T3 |
| `PA-zoning-wyoming-munis` | zoning | [Wyoming County municipal zoning (Benton, Factoryville, Tunkhannock)](https://www.arcgis.com/home/item.html?id=f8bf06d88794448e97a51d08e611d366) | Wyoming County GIS | arcgis_hub |  | unknown | yes | no | T3 |
| `PA-zoning-york` | zoning | [York County Zoning (YCPC Open Data)](https://arcweb1.ycpc.org/server/rest/services/OPEN_DATA/Zoning/MapServer/0) | York County Planning Commission | arcgis_rest | 170 | restricted | yes | no | T3 |

## RI — Rhode Island

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `RI-building_footprints-rigis2022` | building_footprints | [Building Footprints (2022, from RI 2022 Lidar)](https://www.arcgis.com/home/item.html?id=58445d31693b4f80846c6f0e837c2859) | RIGIS / USGS / Fugro | arcgis_rest | 46,274 | yes | yes | no | T2 |
| `RI-housing_inventory-dashboard` | housing_inventory | [State Incentivized Housing Development Dashboard](https://housing.ri.gov/housing-dashboard) | RI Department of Housing | none |  | unknown | no | no | none |
| `RI-permits-housingworks-factbook` | housing_inventory | [Housing Fact Book (annual)](https://www.housingworksri.org/) | HousingWorks RI at Roger Williams University | none |  | unknown | no | no | none |
| `RI-land_cover-lulc2020` | land_cover | [Land Use and Land Cover (2020)](https://www.arcgis.com/home/item.html?id=af22130a825e4299822e67480cf0aa10) | RI DOA Division of Statewide Planning / RIDEM / RIGIS | arcgis_rest | 6,861 | yes | yes | no | T2 |
| `RI-land_use-clu-statewide` | land_use | [Rhode Island Statewide Current Land Use (PLAN_Statewide_CLU)](https://www.arcgis.com/home/item.html?id=48811992b9bc464591bf98819bccfe8f) | RI Division of Statewide Planning / RIGIS | arcgis_rest | 4,803 | yes | yes | no | T2 |
| `RI-land_use-lu2025-plan` | land_use | [Land Use 2025 (State Guide Plan future land use)](https://www.rigis.org/) | RI Statewide Planning Program / RIGIS | arcgis_rest | 2,636 | yes | yes | no | none |
| `RI-other-e911-addresspoints` | other | [E-911 Address Points (2026)](https://www.arcgis.com/home/item.html?id=26c8df834cbb4aa49ed571ad35c5647f) | RI E 9-1-1 / RIGIS | arcgis_rest | 42,044 | yes | yes | no | T2 |
| `RI-other-munigis-index` | other | [Municipal GIS Resources (Digital Parcels - Year Updated)](https://www.rigis.org/pages/municipal-gis-resources) | RIGIS / RI DOA | arcgis_rest | 3 | unknown | yes | yes | none |
| `RI-other-sewered-areas` | other | [Sewered Areas](https://www.arcgis.com/home/item.html?id=d1f22828f48946be88e8c30c422ec61b) | RIDEM / RIGIS | arcgis_rest | 2 | yes | yes | no | T2 |
| `RI-parcels-cranston` | parcels | [Parcels_RIGIS (Cranston parcels in RIGIS format, with CAMA)](https://www.arcgis.com/home/item.html?id=6644bd27394f4ae5a7dd59294d409293) | City of Cranston | arcgis_rest | 3,663 | unknown | yes | yes | T3 |
| `RI-parcels-eastgreenwich` | parcels | [ParcelsStacked (East Greenwich)](https://www.arcgis.com/home/item.html?id=356d5b6fba14408ba9b3bd4965191628) | Town of East Greenwich (unverified owner org) | arcgis_rest | 560 | unknown | yes | unknown | T3 |
| `RI-parcels-providence` | parcels | [Parcel_Zoning_FL - Parcels with CAMA (+ base zoning, overlays)](https://www.arcgis.com/home/item.html?id=41ccf74c50ab494cb2931015e26be646) | City of Providence GIS | arcgis_rest | 4,434 | unknown | yes | yes | T3 |
| `RI-parcels-ridoh-compilation` | parcels | [RI parcels map (town-level parcel compilation, 2014-2021 vintages)](https://www.arcgis.com/home/item.html?id=a6834b0213e4406c933fca13352beda0) | RI Department of Health GIS | login_required |  | no | no | unknown | R |
| `RI-parcels-southkingstown` | parcels | [SK Parcels](https://www.arcgis.com/home/item.html?id=d505d5798c4444b5b6845c8ac89683b1) | Town of South Kingstown | arcgis_rest | 1,270 | unknown | yes | no | T3 |
| `RI-parcels-statewide-initiative` | parcels | [Statewide Parcel Initiative / Municipal Parcel Survey Progress](https://risegis.ri.gov/hosting/rest/services/RIDOA/Municipal_Parcel_Survey_Progress/MapServer) | RI DOA Division of Statewide Planning / RIGIS | none | 3 | unknown | no | no | none |
| `RI-parcels-westerly` | parcels | [Westerly_Parcels](https://www.arcgis.com/home/item.html?id=8d2ee4e8ad9b4a03ac57ddc37f6ef467) | Town of Westerly | login_required |  | no | no | unknown | R |
| `RI-transit-ripta` | transit | [RIPTA GTFS](https://mobilitydatabase.org/feeds/gtfs/mdb-624) | Rhode Island Public Transit Authority | direct_download |  | unknown | yes | no | T2 |
| `RI-zoning-nza` | zoning | [Rhode Island Zoning Atlas](https://www.zoningatlas.org/rhode-island) | National Zoning Atlas / HousingWorks RI | none |  | restricted | no | no | R |
| `RI-zoning-overlays-dsp` | zoning | [Rhode Island Zoning Overlay Areas](https://www.arcgis.com/home/item.html?id=c8d4094c9141466eb6d3e9d82c349dd8) | RI Division of Statewide Planning / RIGIS | arcgis_rest | 163 | yes | yes | no | T1 |
| `RI-zoning-providence-socrata` | zoning | [Base Zoning / Overlay Zoning (Socrata)](https://data.providenceri.gov/) | City of Providence | socrata |  | yes | yes | no | none |
| `RI-zoning-statewide-dsp` | zoning | [Rhode Island Zoning and Overlay Zones (PLAN_Statewide_Zoning + PLAN_Overlays)](https://www.arcgis.com/home/item.html?id=c8d4094c9141466eb6d3e9d82c349dd8) | RI Division of Statewide Planning / RIGIS (Land Use 2050) | arcgis_rest | 1,573 | yes | yes | no | T1 |

## SC — South Carolina

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `SC-parcels-charleston` | parcels | [CDC_ParcelMap PARCELS_W_ATTR](https://gisccapps.charlestoncounty.org/arcgis/rest/services) | Charleston County GIS | arcgis_rest | 19,777 | unknown | yes | yes | T3 |
| `SC-parcels-greenville` | parcels | [Greenville County GIS parcels (sale only)](https://www.gcgis.org/website/Docs/DataOrderForm.pdf) | Greenville County GIS | request_form |  | no | no | yes | R |
| `SC-parcels-horry` | parcels | [OpenData Parcels (geometry only)](https://gisportal.horrycounty.org/server/rest/services/OpenData) | Horry County GIS | arcgis_rest | 30,240 | unknown | yes | no | T3 |
| `SC-parcels-none` | parcels | [No official statewide parcel layer found (SC RFA / DNR)](https://rfa.sc.gov/) | SC Revenue and Fiscal Affairs | none |  | unknown | no | unknown | T4 |
| `SC-parcels-richland` | parcels | [Richland County GIS parcels (licensed)](https://www.richlandcountysc.gov/Property-Business/Mapping-and-Records/Geographic-Information-Systems) | Richland County GIS | request_form |  | no | no | yes | R |
| `SC-parcels-scdot-statewide` | parcels | [SCDOT SC_Parcels MapServer](https://smpesri.scdot.org/arcgis/rest/services/GISMapping/SC_Parcels/MapServer) | SCDOT | login_required |  | no | no | unknown | R |
| `SC-zoning-horry` | zoning | [Horry County Zoning (OpenData)](https://www.arcgis.com/home/item.html?id=20dab486f39844cb82c83240f2a563df) | Horry County GIS (MapManager) | arcgis_rest |  | unknown | yes | no | T3 |

## SD — South Dakota

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `SD-parcels-none-statewide` | parcels | [No state-run statewide South Dakota parcel service found](https://gis.sd.gov) | State of South Dakota | none |  | no | no | unknown | T4 |
| `SD-parcels-pennington` | parcels | [Pennington TaxParcels (AGOL item)](https://www.arcgis.com/home/item.html?id=4aa550a853fe47afa3be4f52f4e800ca) | Pennington County / Rapid City | arcgis_rest |  | unknown | no | unknown | T4 |
| `SD-parcels-siouxfalls` | parcels | [Sioux Falls Parcels](https://www.arcgis.com/home/item.html?id=d57efdf717064169a21c70b8b380e387) | City of Sioux Falls GIS | arcgis_rest | 6,712 | yes | yes | yes | T3 |
| `SD-permits-siouxfalls` | permits | [Sioux Falls Building Permits](https://gis.siouxfalls.gov) | City of Sioux Falls | arcgis_rest | 18,225 | yes | yes | yes | T3 |

## TN — Tennessee

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `TN-land_use-comptroller-maps` | land_use | [Comptroller Land Use Maps (by county/city/year)](https://www.comptroller.tn.gov/office-functions/pa/gisredistricting/redistricting-and-land-use-maps/land-use-maps.html) | TN Comptroller | none |  | restricted | no | no | R |
| `TN-parcels-comptroller` | parcels | [Comptroller Parcel Data (county shapefile downloads)](https://comptroller.tn.gov/office-functions/pa/gisredistricting/redistricting-and-land-use-maps/parcel-data.html) | TN Comptroller, Division of Property Assessments | request_form |  | restricted | no | yes | R |
| `TN-parcels-nashville` | parcels | [Parcels (Metro Nashville)](https://www.arcgis.com/home/item.html?id=fa26cd9326c446179be059e00449cb1f) | Metro Nashville Planning / Assessor of Property | arcgis_rest | 28,758 | unknown | yes | yes | T3 |
| `TN-parcels-tnmap` | parcels | [Tennessee Property Boundaries Public Use (TNMap)](https://www.arcgis.com/home/item.html?id=e356f1a241844d6f9025f2fa4e977df3) | TN Comptroller via TN OIR / TNMap | arcgis_rest | 214,128 | restricted | yes | yes | R |
| `TN-transit-wego` | transit | [WeGo Public Transit GTFS](https://www.wegotransit.com/) | WeGo (Nashville MTA) | direct_download |  | unknown | yes | no | none |
| `TN-zoning-nashville` | zoning | [Zoning (Metro Nashville)](https://www.arcgis.com/home/item.html?id=63c8e2dc5e94428ab46e817e28154ddd) | Metro Nashville Planning | arcgis_rest | 601 | unknown | yes | no | T3 |

## TX — Texas

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `TX-parcels-stratmap` | parcels | [StratMap Land Parcels (annual releases 2019-2026)](https://geographic.texas.gov/stratmap/land-parcels.html) | TxGIO (Texas Water Development Board) | direct_download |  | yes | yes | yes | T2 |
| `TX-parcels-stratmap-mapserver` | parcels | [StratMap Land Parcels 48 Most Recent (MapServer + WMS)](https://feature.geographic.texas.gov/arcgis/rest/services/Parcels/stratmap_land_parcels_48_most_recent/MapServer) | TxGIO | arcgis_rest |  | yes | no | yes | none |
| `TX-permits-austin` | permits | [Issued Construction Permits](https://data.austintexas.gov/d/3syk-w9eu) | City of Austin (Socrata) | socrata | 238,011 | yes | yes | yes | T4 |
| `TX-transit-dart` | transit | [DART GTFS (fixed route)](https://www.ridedart.com/developer-resources) | Dallas Area Rapid Transit | direct_download |  | unknown | yes | no | none |

## UT — Utah

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `UT-parcels-sgid-lir` | assessment | [Utah Parcels LIR (Land Information Records)](https://gis.utah.gov/products/sgid/cadastre/parcels/) | UGRC + county assessors | arcgis_rest | 399,432 | yes | yes | no | T2 |
| `UT-housing_inventory-hui` | housing_inventory | [Utah Housing Unit Inventory](https://gis.utah.gov/products/sgid/) | WFRC, MAG, UGRC | arcgis_rest | 70,246 | yes | yes | no | T2 |
| `UT-land_use-wrlu` | land_use | [Utah Water Related Land Use](https://www.arcgis.com/home/item.html?id=e3e7fc9316bb4ad09474401ff46e734f) | Utah DWRe via UGRC | arcgis_rest |  | yes | yes | no | T2 |
| `UT-parcels-sgid-basic` | parcels | [Utah County Parcels (SGID cadastre, basic)](https://gis.utah.gov/products/sgid/cadastre/parcels/) | UGRC + county stewards | arcgis_rest | 153,871 | yes | yes | no | T2 |
| `UT-transit-uta` | transit | [UTA GTFS](https://www.rideuta.com/) | Utah Transit Authority | direct_download |  | unknown | yes | no | none |

## VT — Vermont

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `VT-land_cover-baselc2016` | land_cover | [Base Land Cover 2016 (+ impervious change 2016-2022)](https://geodata.vermont.gov/) | VCGI / UVM SAL | direct_download |  | yes | yes | no | T2 |
| `VT-parcels-vcgi` | parcels | [VT Data - Statewide Standardized Parcel Data - parcel polygons](https://www.arcgis.com/home/item.html?id=09cf47e1cf82465e99164762a04f3ce6) | VCGI / VT Dept of Taxes | arcgis_rest | 34,402 | yes | yes | yes | T1 |
| `VT-transit-gtfs` | transit | [Vermont GTFS (statewide providers)](https://vermont-gtfs.org/) | VTrans | none |  | unknown | no | no | none |
| `VT-zoning-accd-atlas` | zoning | [Vermont Zoning Public View (Vermont Zoning Atlas)](https://www.arcgis.com/home/item.html?id=29b302e7fed44aefb8041776c7610ef8) | VT Agency of Commerce and Community Development (from UVM volunteer atlas) | arcgis_rest | 174 | unknown | yes | no | R |

## VA — Virginia

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `VA-parcels-vgin-localschema` | assessment | [Virginia Parcels: Local Schema Tables](https://www.arcgis.com/home/item.html?id=523d89ebf23d4d84957f9fe5b9158bd9) | VGIN / VDEM | direct_download |  | yes | yes | unknown | T3 |
| `VA-land_cover-vgin` | land_cover | [Virginia Land Cover / Land Use (VGIN 1m, 2016 + updates)](https://www.arcgis.com/home/item.html?id=b3436f08523243b29d6e2f5b3d81ad11) | VGIN / VDEM | direct_download |  | unknown | yes | no | T2 |
| `VA-parcels-vgin` | parcels | [Virginia Parcels (VGIN statewide)](https://www.arcgis.com/home/item.html?id=29627d7c051a47dc8ce71b4484531ab3) | VGIN / VDEM | direct_download | 417,436 | yes | yes | no | T2 |
| `VA-zoning-atlas` | zoning | [Virginia Zoning Atlas](https://www.zoningatlas.org/virginia) | HousingForward Virginia (part of National Zoning Atlas) | none |  | restricted | no | no | R |

## WA — Washington

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `WA-land_use-ecology2010` | land_use | [Washington State Land Use 2010](https://opennetzero.org/the-washington-state-department-of-ecology/washington-state-land-use-2010) | WA Department of Ecology | direct_download |  | unknown | no | unknown | none |
| `WA-parcels-state` | parcels | [Washington State Parcels - Current Parcels (Parcels_2026)](https://geo.wa.gov/) | WaTech / WA Geospatial Open Data (county-sourced) | arcgis_hub | 332,185 | yes | yes | no | T2 |
| `WA-permits-seattle` | permits | [Building Permits](https://data.seattle.gov/d/76t5-zqzr) | City of Seattle SDCI (Socrata) | socrata | 19,361 | yes | yes | no | T4 |
| `WA-transit-kcmetro` | transit | [King County Metro GTFS](https://kingcounty.gov/en/dept/metro/rider-tools/mobile-and-web-apps) | King County | direct_download |  | unknown | yes | no | none |
| `WA-zoning-waza` | zoning | [Washington State Zoning Atlas (WAZA) - Zones layer](https://www.commerce.wa.gov/growth-management/data-research/waza/) | WA Department of Commerce | arcgis_hub | 47,013 | yes | yes | no | T1 |

## WV — West Virginia

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `WV-parcels-wvgistc` | parcels | [WV Statewide Parcels](https://www.wvgis.wvu.edu/) | WV GIS Technical Center (WVU) | arcgis_rest | 139,408 | yes | yes | yes | T2 |

## WI — Wisconsin

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `WI-land_cover-wiscland2` | land_cover | [Wiscland 2 Land Cover (2016)](https://www.sco.wisc.edu/data/land-use-land-cover/) | WI DNR | direct_download |  | unknown | yes | no | T2 |
| `WI-parcels-v12` | parcels | [Wisconsin Statewide Parcels V12 (2026)](https://www.sco.wisc.edu/parcels/data/) | WI State Cartographer's Office / DOA WLIP | arcgis_rest | 357,464 | yes | yes | yes | T2 |
| `WI-transit-mcts` | transit | [MCTS GTFS](https://www.ridemcts.com/) | Milwaukee County Transit System | direct_download |  | unknown | yes | no | none |
| `WI-zoning-county-2016` | zoning | [Statewide County Administered Zoning (V3, 2016)](https://www.sco.wisc.edu/data/zoning/) | WI SCO / Statewide Parcel Map Initiative | direct_download |  | yes | yes | no | T3 |

## WY — Wyoming

| id | type | title | publisher | access | records | license_ok | scriptable | PII | tier |
|---|---|---|---|---|---|---|---|---|---|
| `WY-parcels-deq` | parcels | [WY_PRIVATE_PARCELS MapServer](https://gis.deq.wyo.gov/arcgis/rest/services/WY_PRIVATE_PARCELS/MapServer) | Wyoming DEQ (copyright: county assessors, state DOR) | arcgis_rest |  | unknown | no | unknown | T4 |
| `WY-parcels-laramie` | parcels | [Assessor Parcels (CountyBaseMapFeatures)](https://maps.laramiecounty.com/arcgis/rest/services/features/CountyBaseMapFeatures/MapServer) | Cheyenne/Laramie County Cooperative GIS | arcgis_rest | 4,592 | unknown | yes | yes | T3 |
| `WY-parcels-natrona-teton` | parcels | [Casper Parcel_Ownership services](https://maps.casperwy.gov/nrgisc/rest/services/Parcel_Ownership) | City of Casper | arcgis_rest |  | unknown | yes | unknown | T4 |
