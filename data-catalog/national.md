# National (US) — Data Card
**Scope:** datasets that cover every state (state=US). 46 rows in `rows-national.jsonl` (ids `US-*`, plus `CA-permits-hcd-apr`).
**Checked:** 2026-10-14/15 UTC by national (metadata only: HEAD, directory listings, terms pages, Socrata/ArcGIS/OpenFEMA metadata, returnCountOnly).

## What each dataset gives the tool
| Need | Dataset (row id) | Gives |
|---|---|---|
| Permits baseline | BPS county + place (`US-permits-bps-county`, `-place`) | Units/buildings/valuation by 1, 2, 3-4, 5+ units; monthly to Aug 2026, annual to 2025 |
| Housing stock | ACS 5-yr Summary File 2020-2024 (`US-housing_inventory-acs5-sf`) | B25024 units in structure, B25034 year built, B25007 tenure by age, B25077 value, B25064 rent, B25003 tenure, B25002 occupancy, down to tract/place |
| Geography / bill districts | TIGER/Line 2025 (`US-other-tiger`) | state, county, COUSUB, PLACE, TRACT, BG, blocks, SLDU/SLDL, CD |
| Land | Annual NLCD C1.2 (`US-land_cover-annual-nlcd`) | 30 m land cover, impervious % and change for 1985-2025 (CONUS only) |
| Prices / rates / costs | FHFA HPI (`US-other-fhfa-hpi`), Fed H.15 (`US-other-fed-h15`), BLS PPI WPU081 + WPUIP2311001 (`US-other-bls-ppi`) | price trend (tract-level annual too), Treasury yields, lumber and residential-input cost indexes |
| Demand / jobs | LODES 8 (`US-other-lodes`), IRS SOI migration (`US-other-irs-soi-migration`), BEA CAINC (`US-other-bea-cainc`), CBP (`US-other-cbp`), QCEW/OEWS (`US-other-bls-qcew`, `-oews`) | jobs access, household flows, income, construction labor |
| Transit | NTD (`US-transit-ntd`), Mobility Database CSV (`US-transit-mobilitydb`) | service/ridership by agency and UZA; list of GTFS feeds per state |
| Subsidy / overlays | HUD LIHTC (50,566 records), FMR/SAFMR, Opportunity Zones; OpenFEMA NFIP | existing assisted stock, rent benchmarks, incentive and flood overlays |
| Bills | Open States bulk (`US-other-openstates`) | bill text/status/votes per session |
| Manufactured homes | MHS (`US-housing_inventory-mhs`) | state placements, which BPS does not cover |

## Access
- Census `www2.census.gov`: open directories. BPS county `co{YYMM}c/y.txt`, annual `co{YYYY}a.txt`. Place files are by region (`ne/mw/so/we{YYMM}c/y/r`, `{YYYY}a`). File layouts are in `econ/bps/Documentation/placeasc.pdf` and `cntyasc.pdf`.
- ACS: `programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b250xx.dat` (pipe-delimited, all geographies in one file per table; join with the Geos file). Sizes: 16–79 MB per table.
- FHFA: CSV/TXT/XLSX/JSON from `/data/hpi/datasets`. The county and ZIP annual files are XLSX; the tract file is CSV.
- Fed DDP: keyless CSV. NTD: data.transportation.gov Socrata (`8bui-9xvu`). HUD: eGIS ArcGIS Online feature services (keyless). OpenFEMA: keyless API.
- Microsoft footprints: the per-state zips have moved to `minedbuildings.z5.web.core.windows.net/legacy/usbuildings-v2/` (PA zip is 177 MB). The old blob host returns 409.

## License
- Public domain (federal): BPS, ACS, TIGER, LODES, CBP, MHS, AHS, NLCD, FHFA, H.15 (Board: "public domain unless otherwise indicated"), BLS, BEA, IRS SOI, NTD (Socrata license: Public Domain U.S. Government), HUD (disclaimer-only), FEMA.
- Open: Mobility Database catalog metadata (CC0; each feed keeps its own license), Open States bulk (public-domain dedication), Google Open Buildings (CC BY 4.0 / ODbL, but no US coverage).
- Share-alike (restricted): Microsoft US footprints (ODbL), Overture buildings theme (ODbL), OSM (ODbL).
- Restricted: FRED (copyright on third-party series; S&P series limited to 10 years; 2024 API terms bar caching and ML training), Freddie PMMS (limited revocable license for automatically updated data), Transitland (key plus mandatory visible attribution), Census API (needs a key), Fannie HPSI (copyrighted; FRED lists it as discontinued after Sep 2025).
- Not usable: UMich sentiment (no redistribution without written consent), NAHB HMI (all rights reserved; no license found), HUD USPS vacancy (sublicense, government and nonprofit users only).
- National Zoning Atlas (restricted by project decision): the Terms say all content is owned by LUAI/LUL. Without express written permission you may not use, download, reproduce or distribute it. Even with permission, use must be non-commercial with credit. Screenshots are allowed with credit. Scraping the Editor is banned. Bulk data is now licensed through Land Use Labs. Mercatus-hosted atlas files: terms not readable (Cloudflare 403), and they inherit the NZA restrictions.
- Unknown: CA HCD APR on data.ca.gov ("License not specified"; the sibling RHNA dataset is Public Domain), Furman Land Use Reform Tracker, OBI Zoning Reform Tracker (no license or download found), FCC BDC.

## Key / registration needs (keyless runs)
- **Keyless OK:** BPS, ACS Summary File, TIGER, LODES, CBP, FHFA, H.15 DDP, NTD Socrata, HUD eGIS, OpenFEMA, Mobility Database CSV, Open States bulk, BEA zip CSVs, IRS SOI, NLCD.
- **Key or registration needed (avoid):** Census Data API (keyless calls redirect to `missing_key.html`, confirmed), BEA API (UserID), BLS API v2 (v1 is keyless but limited to 25 queries/day and 10 years), FRED API, Open States API v3, Transitland, Mobility Database API, HUD USPS, FCC BDC API (username + hash), EarthExplorer/M2M, NASA Earthdata, NAIP on AWS (requester pays).

## Caveats
- **Hosts that block our User-Agent** (403/202/timeout): bls.gov (stated bot policy), transit.dot.gov, fema.gov web pages (the API works), broadbandmap.fcc.gov, huduser.gov (202 challenge), fred.stlouisfed.org (timeouts), furmancenter.org and mercatus.org (Cloudflare). The BLS ingest needs a descriptive UA with contact information and a low request rate. That fix is unverified.
- **BPS:** place coverage is about 19,900 permit offices. Place-level source code 5 means "no report, imputed" and 9 means "no report, no imputation". Annual files carry both an "estimates with imputation" column group and a "reported only" group. The tool should show this flag. Starting in Jan 2025, imputation uses division-level factors plus separate factors for CA, FL and TX. Some reports come from a third-party permit vendor.
- **NLCD Annual is CONUS only.** AK and HI need legacy NLCD or NOAA C-CAP.
- **NRI:** `hazards.fema.gov/nri/data-resources` now redirects to a FEMA RAPT page, so the current download location is unverified.
- **BEA:** the site banner says "lapse in appropriations, not being updated" (2026-10-14).
- **IRS SOI:** 2022-2023 starts a new series, so it is not comparable with 2011-2022.
- **PPI:** WPUIP2312301 is *nonresidential* construction inputs. Use WPUIP2311001 for residential inputs.
- **LIHTC:** includes contact/company fields (CONTACT, COMPANY, CO_ADD, CO_TEL). Drop them on ingest.
- **NZA coverage** (from state pages, 2026-10-14):
  - Rhode Island: all 39 zoning jurisdictions analyzed (complete).
  - New Hampshire: all 247 analyzed (complete).
  - Pennsylvania: in progress. The NZA is analyzing all 2,560 jurisdictions and currently working in the Pittsburgh metro; a Zoning Report: Pittsburgh is listed as forthcoming in fall 2026.
  - Live % counters load dynamically and were not captured.
  - Site-wide: 11K+ jurisdictions published, 224M+ people.

## Can every state run at T4 using only these? — Yes, with two caveats
All 50 states + DC can run at T4 using only keyless, license-OK national data. **T4 needs exactly:**
1. BPS county + place files, with source codes and the imputed vs reported-only groups (permits baseline and trend).
2. ACS 5-yr Summary File tables B25024, B25034, B25007, B25077, B25064, B25003, B25002 (stock, vacancy, tenure, value, rent), plus the Geos file.
3. TIGER/Line PLACE/COUSUB/TRACT/COUNTY + SLDU/SLDL (jurisdictions and bill districts).
4. Land supply proxy: Annual NLCD developed and impervious share. AK and HI use legacy NLCD or C-CAP (caveat 1).
5. Price and cost context: FHFA HPI (state/county/tract), H.15 rates, BLS PPI WPU081 / WPUIP2311001. The BLS fetch needs a compliant UA or a cached copy (caveat 2).

Optional and still T4-clean: LODES, NTD + Mobility Database GTFS list (each feed's license applies), HUD LIHTC/FMR/OZ, CBP, IRS SOI, BEA zips, Open States bulk for bill text.

Not needed and not used for T4: building footprints (ODbL), NZA/Mercatus (restricted), FRED, PMMS, sentiment indexes, HUD USPS, FCC.
