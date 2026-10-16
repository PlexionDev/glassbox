# Data Provenance

Every dataset the tool uses. The code license does **not** relicense data — each dataset carries its own terms. No raw or large data is committed; `make data` downloads each source from its publisher, and only small Pennsylvania extracts for offline tests live in `data/sample/`.

> **Status:** Foundation phase — six federal sources. The machine-readable registry is [`pipeline/sources.yaml`](../pipeline/sources.yaml); every run also writes `data/processed/provenance.json` with the URL, byte size, SHA-256 checksum and fetch time of every file. The Rules Gate (R6/R7) fails if any source lacks these fields or needs a manual step.

# Dataset Inventory

| Dataset | Source | Version / vintage | Access date | License / terms | Category |
| ------- | ------ | ----------------- | ----------- | --------------- | -------- |
| Building Permits Survey, county annual | U.S. Census Bureau — https://www2.census.gov/econ/bps/County/ | Survey years 2000–2025 | 2026-10-14 | Public domain (U.S. Government work) | Public |
| American Community Survey 5-year: B25001, B25024, B25077, B25064 (plus B25002–B25004, B25032, B25034, B19013, B19080, B25103, B25107 for vacancy, tenure, year built, income, taxes and new-home values; and the 2017–2021 5-year B25002/B25004 for the change in long-term vacant homes, D-061) | U.S. Census Bureau — ACS table-based Summary File | 2020–2024 5-year | 2026-10-14 | Public domain (U.S. Government work) | Public |
| House Price Index, county annual (developmental) | Federal Housing Finance Agency — https://www.fhfa.gov/data/hpi | Updated 2026-03-31, through 2025 | 2026-10-14 | Public domain (U.S. Government work) | Public |
| H.15 Treasury constant-maturity yields (daily → annual) | Federal Reserve Board — Data Download Program | Daily from 1962, refreshed each business day | 2026-10-14 | Public domain; reuse with attribution | Public |
| BLS PPI — net inputs to new residential construction (all, single-family, multifamily) | U.S. Bureau of Labor Statistics — keyless Public Data API v1 | Monthly from Dec 2014 (= 100), averaged to years | 2026-10-15 | Public domain (U.S. Government work) | Public |
| Census Gazetteer — county land area | U.S. Census Bureau — 2024 Gazetteer files | 2024 | 2026-10-15 | Public domain (U.S. Government work) | Public |
| NTD Annual Data — Service (by Agency) | Federal Transit Administration — data.transportation.gov `6y83-7vuw` | Report years 2022–2025 | 2026-10-14 | Public domain (U.S. Government work) | Public |
| Housing Element Annual Progress Reports, ADU building permits (county × year sums) | California HCD via data.ca.gov — CKAN datastore resource fe505d9b-8c36-42ba-ba30-08bc4f34e022 (aggregate SQL query only) | Report years 2018–2025 | 2026-10-15 | No restrictions on public use (data.ca.gov); written confirmation requested | Public (conditional — documented) |
| Pennsylvania development fee sample (16 municipalities; validation/pa_fee_sample.json) | Official municipal fee schedules and ordinances, municipal authority rate schedules (URLs per row) | 2023–2026 schedules (per row) | 2026-10-15 | Public government records; figures transcribed (facts), no documents redistributed | Public |
| IECC 2021 climate zone by county (PNNL-33270) | Pacific Northwest National Laboratory for the U.S. Department of Energy — https://www.pnnl.gov/main/publications/external/technical_reports/PNNL-33270.pdf (also OSTI 1893981) | September 2022 | 2026-10-15 | DOE-funded report, standard government disclaimer, no copyright notice; county zone assignments are facts | Public |
| Manufactured-home wind and roof-load zones by county, 24 CFR 3280.305(c); Florida High-Velocity Hurricane Zone (Broward, Miami-Dade; Florida Building Code 2023 §202) | HUD via eCFR — https://www.ecfr.gov (title 24, section 3280.305) | As in force 2026-09-28 | 2026-10-15 | Public domain (federal regulation, 17 U.S.C. 105) | Public |
| National Risk Index, county table (building expected annual loss and risk ratings: hurricane, strong wind, tornado, coastal and inland flooding, earthquake, wildfire, winter weather) | FEMA — bulk download https://www.fema.gov/about/reports-and-data/openfema/nri/v120/NRI_Table_Counties.zip (data.gov FEMA-0630) | v1.20, December 2025 | 2026-10-15 | U.S. Government Works (data.gov); FEMA terms: attribution, "not endorsed by FEMA", no reverse engineering of underlying datasets, FEMA may request deletion — published county values only | Public (conditional — documented) |
| National Flood Hazard Layer — share of mapped land in A and V zones by county (server-side area statistics; community IDs rolled up to counties) | FEMA — https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28 | Live layer, queried 2026-10-15 | 2026-10-15 | Public domain (U.S. Government work); no service terms published | Public |
| Seismic design values (S_DS, S_D1, design category) at county population centers, ASCE 7-16, Risk Category II, Site Class D (2018/2021 IRC basis) | U.S. Geological Survey Seismic Design Web Services — https://earthquake.usgs.gov/ws/designmaps/asce7-16.json; Census 2020 county population centers | Service as of 2026-10-15 (provisional) | 2026-10-15 | Public domain ("USGS-authored or produced data and information are considered to be in the U.S. Public Domain"); credit requested | Public |
| Wildfire Risk to Communities — housing-weighted risk to potential structures, burn probability and exposure shares by county | USDA Forest Service Research Data Archive: Scott et al. (2024) https://doi.org/10.2737/RDS-2020-0016-2 and Jaffe et al. (2024) https://doi.org/10.2737/RDS-2020-0060-2 (county figures computed from the rasters; not the wildfirerisk.org spreadsheet) | 2nd edition (2024) | 2026-10-15 | "These data were collected using funding from the U.S. Government and can be used without additional permissions or fees"; archive datasets released under CC-BY | Public (attribution) |
| NFIP flood insurance policies, county aggregates by occupancy and flood-zone group | FEMA OpenFEMA API v3 — https://www.fema.gov/api/open/v3/NfipPolicies | Data refreshed 2026-09-09; policies effective 2025-09-01 to 2026-08-31 | 2026-10-15 | Public domain; OpenFEMA terms: "not endorsed by FEMA" notice, no re-identification — county aggregates only, cells under 10 policies suppressed, raw pages never committed | Public (conditional — documented) |
| Homeowners insurance metrics by ZIP (premium per policy, loss ratio, nonrenewals), 2022, allocated to counties | U.S. Treasury Federal Insurance Office — Supporting Underlying Metrics … Homeowners Insurance Markets 2018–2022 (xlsx); Census 2020 ZCTA–county relationship file; ACS 2020–2024 B25003 owner-occupied homes by ZCTA (weights) | 2018–2022 (2022 used) | 2026-10-15 | Public domain (U.S. Government work); Treasury no-warranty disclaimer | Public |

| Single-family parcel counts and lot-size bins for validation (184 counties in PA, CT, MD, OH, NY, DC, UT; 124 usable; 2 PA counties dropped for restricted service terms) | County / city parcel and assessment services (PASDA, WPRDC, OpenDataPhilly, county ArcGIS), Connecticut CAMA and Parcel Layer — count-only queries | Queried 2026-10-15 | 2026-10-15 | Counts are facts derived by query; source terms recorded per row (`validation/eligible_lots_truth.json`) | Team-created |
| Validation truth, added 2026-10-15 (D-057): single-family parcel counts and lot-size bins by county — MA (MassGIS Level 3 assessor parcels, USE_CODE 101), NJ (NJOGIS Parcels and MOD-IV Composite, class 2 with one dwelling), VT (VCGI statewide standardized parcels, R1/R2); DE, ME, WV parcel totals only | Each state GIS ArcGIS REST service; count/statistics queries only (no records, geometry, owner or address fields) | 2025–2026 layers | 2026-10-15 | Terms read per item: disclaimer-only public items; NJOGIS requests acknowledgement ("Acknowledgement of the service provider, NJ Office of Information Technology, Office of GIS (NJOGIS), is requested") | Public (counts only) |
| County boundaries (cartographic, 1:20,000,000) for maps of misses | U.S. Census Bureau — https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_20m.zip | 2024 | 2026-10-15 | Public domain (U.S. Government work) | Public |

# Cleaning and Preparation

| Dataset | Steps | Assumptions embedded |
| ------- | ----- | -------------------- |
| Building permits | Parse each year's file; keep the Census imputed totals (not "reported only"); 5-digit county GEOID; `units_total` = units in 1-, 2-, 3–4- and 5+-unit structures | Imputed totals are the best estimate for places that did not report |
| ACS | Keep state and county rows; readable column names; negative Census annotation codes → missing | Five-year pooled estimates describe the period, not 2024 alone |
| FHFA HPI | Read the table below FHFA's notes; "." → missing; 5-digit GEOID | — |
| H.15 | Drop metadata rows; "ND" → missing; annual mean of daily yields; trading days recorded so partial years are visible | The current year is a partial-year average until December |
| BLS PPI | Monthly values averaged to years; partial years flagged | Input prices exclude labor: used for changes over time, not cost levels |
| NTD | Select identity, location, urbanized area, service and ridership columns; numbers cast from text | — |

All cleaning code is in `adapters/national/`, one module per source, each with a header stating its inputs and outputs and tests in `tests/python/test_adapters.py` that check parsed values against the published files.

# Known Limitations

- **Permits are not completions.** Some permitted units are never built and completion lags vary; the tool reports permits as its outcome and says so wherever a number appears.
- **One-off surges.** Philadelphia's permit total jumped in 2021 ahead of a change to its property-tax abatement (Pennsylvania total 47,894 vs about 25,000 in nearby years). The v0 baseline treats that year as one of the historical shocks it resamples, which widens Philadelphia's range; handling of policy-driven surges is reviewed in v1.
- **Partial current year** in the Treasury series (shown with its trading-day count).
- **County definitions change** (e.g. Connecticut's 2022 planning regions); cross-year comparisons follow each year's geography.
- **Transit:** agency totals only; stop locations for the TOD scenario arrive with GTFS feeds in the Core model phase.

# Restricted, Sensitive, or Personal Data

None. All five datasets are aggregate public statistics (county, state or agency level); none describes individuals, households or addresses. The pipeline nevertheless drops any owner-name or mailing-address column from every table (`pipeline/pii.py`, tested), because later parcel sources (e.g. Connecticut CAMA) publish them, and the Rules Gate (R5) scans committed fixtures for personal data.
