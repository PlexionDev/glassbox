# Parcel-truth terms, November 2026 (D-363 phase 1: the copy search)

**Asked by:** Paul, 2026-11-08, recorded as D-363. Phase 1 only: search for a same-publisher copy of each refused or unclear parcel-truth dataset on a host that passes the source guard with clearly open terms, and record what was found. Phases 2 and 3 (drop, hold out, refit, fallback, freeze 3.3, disclosure) are pending.
**Access date for every page below:** 2026-11-08 (US Eastern). The evidence file records each read in UTC, so the times there read 2026-11-09T01Z to 03Z.
**Evidence:** every page was read, and every data URL judged, through the source guard (`pipeline/source_access.py` and `pipeline/http.py`: project User-Agent, no email in any header, robots, the AI-agent rule and Crawl-delay) by `pipeline/terms_hunt.py --run d363`. Data and download URLs were only judged (`--check`: the guard reads robots.txt and nothing else). Each read or check is in [`validation/parcel_terms/evidence.json`](../validation/parcel_terms/evidence.json) with URL, UTC time, bytes, SHA-256 and the guard's verdict; the page bytes are in the release archive (`validation/release_archive/parcel_terms.json`). A robots refusal or an HTTP 403 was final. Web search was used only to find pages.
**Nothing was downloaded** and no truth row, fit, model input, assumption, golden or run changed. The copies found are recorded in `pipeline/access_extra.yaml` (hosts list: the terms basis the guard reads; datasets list: one row per copy with publisher, URL, licence, quote, access date and guard verdict).

> **Not legal advice.** The author of this review is not a lawyer. Verdicts read the stated terms as written.

## Rules applied

- **Same publisher only.** A copy counts only when the publisher of the original dataset publishes it: its own server, its own download file, or its own item record in its state's portal. No third-party mirrors, user re-uploads, aggregators, vendors or caches.
- **Passes the guard.** The copy's URL must pass `source_access.check()` once its host has a recorded terms basis.
- **Clearly open terms** (D-334): the terms allow use, redistribution of derived numbers and commercial use, or state only a disclaimer with no use limit (the "open" and "disclaimer-only" classes already used in `pipeline/access_extra.yaml`).
- **Not used, on purpose:**
  - **ArcGIS Hub exports.** A Hub site's "download" builds a file from the same feature service the guard refuses, on Esri's side. That is a cache of a refused host, so it is not counted as a copy (Ohio, Utah, Indiana).
  - **Non-HTTP channels.** Utah's Open SGID database is a public PostgreSQL server. The guard covers HTTP fetches only, so reading it would step around the guard rather than pass it.
  - **Other user agents, caches, archives.** None was tried. One shell check with a generic user agent was blocked by the session's permission check before it ran; nothing was read that way.

## Per dataset

The 368 rows in scope: 338 the guard refuses today and 30 whose terms were unclear (private recheck, 2026-11-08). The 43 clear rows (gisservices.its.ny.gov, PASDA, gis.ccpa.net) are not in scope.

| # | Dataset (publisher) | States, rows | Original host and verdict | Same-publisher copy found | Copy's guard verdict (2026-11-08) | Copy's terms (quote, page) |
|---|---|---|---|---|---|---|
| 1 | Parcel Boundaries of Indiana Current (Indiana Geographic Information Office, IndianaMap) | IN, 92 counties | gisdata.in.gov: robots.txt redirects inside in.gov to an HTML page, so unreadable: **refused** (confirmed through the guard today) | **None.** Every IndianaMap item for the layer, current and yearly editions, points to gisdata.in.gov (ArcGIS item search, owner IndianaMap). The other copies found are user re-uploads (not the publisher). The IGIO Data Harvest hub offers only a Hub export (a cache). | n/a | n/a (original: "requested, but not required" citation; as is) |
| 2 | Current Parcels (Washington State Geoportal, WaTech; Washington State Parcels Project) | WA, 39 counties | services.arcgis.com: robots HTTP 403: **refused** | **Yes.** The Geoportal's own file item "Current Parcels (GDB)", `Current_Parcels.gdb.zip` (527 MB), item 0f4c2ca4b589499c8df7779a01bef002 (owner WAGeoservices), at `https://www.arcgis.com/sharing/rest/content/items/0f4c2ca4b589499c8df7779a01bef002/data` | **Allows** (www.arcgis.com already recorded; robots allow). The file may redirect to a storage host; the guard checks every redirect at download, so phase 2 may still meet a refusal. | Informational, as-is disclaimer, no use limit: "makes these data and services available as a convenience to the public" (item licence field) |
| 3 | Utah Housing Unit Inventory (UGRC with WFRC and MAG) | UT, 6 counties | services1.arcgis.com: robots HTTP 403: **refused** | **None.** UGRC's product page (gis.utah.gov/products/sgid/planning/housing-unit-inventory/) offers only the refused feature service, a Hub export and the Open SGID database (not HTTP). No file item. | n/a | n/a (original: CC BY 4.0 with a hold-harmless clause, item licence field) |
| 4 | Statewide Standardized Parcel Data (Vermont Center for Geographic Information) | VT, 14 counties | services1.arcgis.com: robots HTTP 403: **refused** | **Yes.** VCGI's own snapshot archive, `SNAPSHOT_VTPARCELS_20260309.zip` (2024 Grand List) at archives.vcgi.vermont.gov. Older than the 2026-10-15 live-layer counts: phase 2 must say so or wait for the fall 2026 snapshot. | **Allows** | Planning-purposes and no-warranty disclaimer, no use or redistribution limit: "is intended for planning purposes only" (VCGI item 09cf47e1cf82465e99164762a04f3ce6). vcgi.vermont.gov itself is refused by the AI-agent rule and maps.vcgi.vermont.gov robots were unavailable, so neither was read. |
| 5 | Massachusetts Property Tax Parcels (MassGIS) | MA, 14 counties | services1.arcgis.com: robots HTTP 403: **refused** | **Candidate, not confirmed.** MassGIS's own ArcGIS Server, arcgisserver.digital.mass.gov (`AGOL/L3Parcels_feature_service`, named in MassGIS's item c39ade0cbac74989be797ac5fda0b1aa). www.mass.gov and the MassGIS download bucket (s3.us-east-1.amazonaws.com) answer robots with HTTP 403: refused. | robots.txt **unavailable** (HTTP 502 on repeated tries): not a pass. No host basis recorded. | Disclaimer only (item licence field: parcel mapping "is a representation of property boundaries"); not recorded, since no copy passed |
| 6 | Ohio Statewide Parcels Public View (OGRIP, Ohio Department of Administrative Services) | OH, 71 counties | services2.arcgis.com: robots HTTP 403: **refused** | **None.** OGRIP's items (owner ogrip_agol) list the refused feature service and the Ohio Parcels Hub site (exports only). OGRIP's own download site (gis1.oit.ohio.gov/geodatadownload/) carries imagery, elevation and address data, no parcels. | n/a | n/a (original: as-is disclaimer, "available for public use at the user's own risk") |
| 7 | Parcels and MOD-IV Composite of New Jersey (NJ Office of GIS, NJOGIS) | NJ, 21 counties | services2.arcgis.com: robots HTTP 403: **refused** | **Yes.** NJOGIS's own statewide download, `https://geoapps.nj.gov/njgin/parcel/parcels_MOD4_Statewide.gdb.zip` (linked from njgin.nj.gov/njgin/edata/parcels and NJOGIS item 406cf6860390467d9f328ed19daa359d), and the same layer on NJOGIS's own server, `https://maps.nj.gov/arcgis/rest/services/Framework/Cadastral/MapServer/0` (item 852937c223e94fcf8e167a23b500935d), where the count queries can be rerun | **Allows** (both) | As is; acknowledgement of NJOGIS requested; the licence incorporates the nj.gov Legal Statement: "anyone may view, copy or distribute State information found here without obligation to the State" (www.nj.gov/nj/legal.shtml) |
| 8 | Connecticut CAMA and Parcel Layer (Office of Policy and Management, CT GIS Office) | CT, 9 planning regions | services3.arcgis.com: robots HTTP 403: **refused** | **Yes.** OPM's 2026 parcel layer file attached to its own data.ct.gov dataset "2026 Connecticut Parcel and CAMA Data" (ibe8-9i3q): `2026_Parcel_Layer.zip` | **Allows** | "CC0" (licence field of the CT GIS Office's layer item 82a733423a244c43a9d4bf552954cea9). The data.ct.gov record names OPM and leaves its licence field empty; no conflicting term was found. **One judgment for Paul:** whether the publisher's CC0 on the layer covers its own file copy on data.ct.gov. |
| 9 | Wisconsin Statewide Parcels V12 (State Cartographer's Office for the Land Information Program, Department of Administration) | WI, 72 counties | services3.arcgis.com: robots HTTP 403: **refused** | **Yes.** SCO's own V12 statewide file, `https://web.s3.wisc.edu/parcels/v12_parcels/V12.0.0_Wisconsin_Parcels_2026_10.3_Compressed.zip` (linked from www.sco.wisc.edu/parcels/data/; same UW-Madison domain as SCO) | **Allows** | "This data is provided free of charge" with a no-warranty statement (SCO data page); item licence "free for public consumption" |
| 10 | Maryland Property Data, Parcel Points (Department of Planning and SDAT, MD iMAP) | MD, 24 counties | mdgeodata.md.gov: robots 404 (no rules); terms page unreadable: **unclear** | **Terms confirmed on the original host** (no copy needed). MD iMAP's own catalog item 042c633a05df48fa8561f245fccdd750 (owner mdimapdatacatalog) and opendata.maryland.gov record 8dzc-9xpq ("Public Domain") | **Allows** | "can be freely distributed as long as the metadata entry is not modified or deleted"; derived data acknowledge the State of Maryland |
| 11 | PLUTO on NYC Open Data (City of New York; PLUTO by the Department of City Planning) | NY, 5 boroughs | data.cityofnewyork.us: robots allowed in the private recheck; terms page not found: **unclear** | **Terms confirmed on the original host.** NYC Open Data FAQ, www.nyc.gov/opendata/get-started/FAQs | robots.txt **unavailable** through the guard (URLError on repeated tries): not a pass yet. Host basis recorded, so a later read can pass. | "There are no restrictions on the use of Open Data." The general nyc.gov terms reserve rights in site content; the Open Data FAQ is the program's own statement on the datasets. |
| 12 | Owner Polygons (Common Ownership Layer) (District of Columbia, OCTO DC GIS) | DC, 1 | maps2.dcgis.dc.gov: robots 404 (no rules); terms page script-rendered: **unclear** | **Terms confirmed on the original host.** The layer's own metadata (MapServer/40/metadata) and DCGISopendata item 1f6708b1f3774306bef2fa81e612a725 | **Allows** | "This work is licensed under a Creative Commons Attribution 4.0 International License" |

### Notes for phase 2

- **Files, not queries.** The Washington, Vermont, Wisconsin, Connecticut and New Jersey copies are files, so the 2026-10-15 counts would be rebuilt from the file (the same filters on the same fields, lot bins from polygon area) rather than reread from a query. New Jersey can also be rerun as count queries on maps.nj.gov. Maryland, the District of Columbia and New York City stay count queries on their original hosts.
- **Vintages.** Vermont's newest snapshot predates the counts; Wisconsin's file is the same V12 release as the refused service; Connecticut's file is the 2026 collection; Washington's file is the Geoportal's current release. Each phase 2 row must carry its own vintage.
- **Massachusetts and New York City** depend on robots that were unavailable today (a transient failure, not a refusal). Each can be checked again once before phase 2 acts; if Massachusetts is still unavailable it is dropped, and New York City stays held out.
- **Indiana** has no recoverable copy, so all 92 rows drop and D-353's full-data reading of Indiana (84 of 91 counties with measured eligible lots) no longer holds; phase 3 relabels it under the D-353 data-mode rule.
- **E-189 dry run.** `pipeline/access_extra.yaml` is in the E-189 code manifest, so this change marks that file stale for the E-189 unlock (as `pipeline/sources.yaml` already was). A fresh dry run is needed before any E-189 scoring.

## Totals

| Outcome | Rows | By state |
|---|---|---|
| **Recoverable** (same-publisher copy or original host passes the guard, terms recorded) | **180** | WI 72, WA 39, MD 24, NJ 21, VT 14, CT 9, DC 1 |
| **To drop** (no copy passes the guard) | **183** | IN 92, OH 71, MA 14 (candidate server unavailable today), UT 6 |
| **Held out** (terms confirmed, guard verdict pending) | **5** | NY (New York City) 5 |
| Total in scope | 368 | 338 refused + 30 unclear |

Of the 338 refused rows, 155 are recoverable (WI 72, WA 39, NJ 21, VT 14, CT 9) and 183 drop. Of the 30 unclear rows, 25 are recoverable (MD 24, DC 1) and 5 are held out (NYC).

## Phases 2 and 3 (applied 2026-11-08, coordinator's rulings under D-363)

**Rulings:** Hub exports stay excluded (a cache of a refused service). Connecticut counts: the publisher's CC0 on its own layer covers its own file; the empty licence field on the data.ct.gov record is disclosed. Massachusetts and New York City were checked once more through the guard before phase 2: MassGIS's server still answered robots with HTTP 502, so Massachusetts is dropped; New York City's robots.txt still could not be read, so it stays held out.

**Phase 2 (data).** The five files were downloaded through `pipeline/http.py` only (`pipeline/parcel_truth_files.py download`; SHA-256 and download time in the release archive, sources `parcel_truth_wa`, `_vt`, `_wi`, `_ct`, `_nj`), plus the Census 2020 Vermont county subdivision list (town to county) and Connecticut's CAMA use-code columns (data.ct.gov `ibe8-9i3q`, only link, state use, description, occupancy and model). Each file's attribute table is read by `pipeline/fgdb.py` (standard library; attributes only, geometry never decoded) and counted by `pipeline/parcel_truth_count.py` with the original query's `where` clause, read from the row's `query_url` and evaluated by `pipeline/where_clause.py`, and the original county key; `tests/python/test_parcel_truth_files.py` checks that the clause and key applied are the recorded ones. Results are in `validation/parcel_truth_files/counts.json`; the truth rows carry `counted_from_file_d363`, and `removed_d363` lists every dropped and held-out row with its old counts.

| State | Rows | File | Single-family parcels, file vs 2026-10-15 service |
|---|---|---|---|
| WA | 39 | `Current_Parcels.gdb.zip` (Geoportal) | equal in every county, lot bins and totals too |
| NJ | 21 | `parcels_MOD4_Statewide.gdb.zip` (NJOGIS) | equal in every county, lot bins and totals too |
| WI | 72 | `V12.0.0_Wisconsin_Parcels_2026_10.3_Uncompressed.zip` (SCO) | equal in every county; lot bins from the file's true area, a few lots per county move between bins |
| VT | 14 | `SNAPSHOT_VTPARCELS_20260309.zip` (VCGI; older vintage, 2024 Grand List) | 214,308 vs 215,189 (0.4% fewer) |
| CT | 9 | `2026_Parcel_Layer.zip` with the CAMA table (OPM) | 860,742 vs 849,721 (1.3% more; Western region 5.4%); parcel totals equal |

**Phase 3 (model and outputs).** The eligible-lot validation is refitted on the 232 remaining rows (72 tuning counties in six states for the detached ratio), keeping the model forms freeze-3 chose; `eligible_k_rural` 0.9034 to 0.9912, `eligible_k_suburban` 0.9619 to 0.9630, `eligible_k_urban` 0.8906 to 0.9629 (two urban tuning counties left). Every published run, brief, block and bundle is remade; before-and-after figures for Pennsylvania, New Hampshire, Indiana, Kansas and Oklahoma are in `validation/accuracy/d363_before_after.json`. Current-law baselines are unchanged in all 51 published state runs.

| Outcome | Rows | By state |
|---|---|---|
| Recovered from files | 155 | WI 72, WA 39, NJ 21, VT 14, CT 9 |
| Kept, terms confirmed | 25 | MD 24, DC 1 |
| Dropped | 183 | IN 92, OH 71, MA 14, UT 6 |
| Held out | 5 | NY (New York City) 5 |
