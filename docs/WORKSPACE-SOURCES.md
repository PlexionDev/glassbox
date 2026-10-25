# Workspace (Phase C): data sources, method and values not shown

Local workspace at `/workspace/` (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3, Phase C). Local and private only (D-258).

## Permit history (`app/public/bundles/pa/history.json`, built by `pipeline/workspace_history.py`)

| Item | Source | Licence | Notes |
|---|---|---|---|
| Counties, 1990 to 1999 | Census Building Permits Survey, annual county files `co1990a.txt` to `co1999a.txt`, `https://www2.census.gov/econ/bps/County/` (source `census_bps_county_1990s`) | Public domain (U.S. Government work, 17 U.S.C. 105) | Fetched for this work on 2026-10-25 through `pipeline.http` (terms and robots guard, bandwidth protection), with release-archive entries in `validation/release_archive/census_bps_county_1990s.json`. They match the copies the retrocasts used byte for byte. |
| Counties, 2000 to 2025 | Same survey, `co2000a.txt` to `co2025a.txt` (production source `census_bps_county`) | Public domain | Already acquired by the pipeline |
| Districts, 1990 to 2025 | Same survey, annual place files `ne1990a.txt` to `ne2025a.txt` (source `census_bps_place_national`, D-269), with the 2020 census block assignment `data/processed/districts/sld_block_assignment.parquet` (TIGER/Line 2026 districts, D-081) | Public domain | Allocation below |

- **Measure:** units authorized, imputed totals. The building types are single-family (1 unit), 2 to 4 units (2 units plus 3 to 4 units), and 5 or more units. ADUs are not measured: the BPS does not count them, and Pennsylvania publishes no ADU count. The state figure is the sum of the 67 county files.
- **District method (E-181 location basis, D-269):** the same rule the published district split uses (`pipeline/district_allocation_e181.py` `production()`), applied to every year.
  - Each permit-issuing place's units are spread over the district parts of its 2020 census blocks with people, by block population.
  - A place with no FIPS place code in the block file (a township or county permit office) is spread over the county's blocks outside that year's placed places.
  - Places in files before 2007 carry no FIPS code. They are linked to the 2007 and later files by their 6-digit BPS ID. A place with no later row cannot be placed: its units are left out of the district series and counted per county and year. The district's timeline names those years, and hovering a year shows the count.
  - District values are allocations, rounded to whole homes. The place files' totals can differ slightly from the county files'; in 2024 the House districts sum to 24,811 against 24,810.
- **Check:** the Rules Gate's number check (R14, `tools/brief_check.py` `workspace_problems`) compares every county and state figure with the county files wherever those files are present with the recorded SHA-256. `tests/python/test_workspace_history.py` rebuilds the whole file, districts included, from its inputs and requires it to be identical.

## Current path and policy line (`app/public/bundles/pa/workspace.json`, built by `app/scripts/build-workspace.ts`)

- **Source:** the freeze-3 run files the committed PA answer bundle was built from: current law `ec627fb74275`, HB 2186 `4ae0c06a1d4e`, SB 1346 `52ba7a0e764d`, HB 2185 `5dd96e640c00`, model `d986c6a7b92e24af`.
- **Guards:** each file's SHA-256 must equal the `run_json_sha256` the bundle recorded, and the statewide figures must equal the bundle's under each economy.
- **Format:** every figure is a cite (run, JSON Pointer, P10/P50/P90).
- **Number check:** R14 checks every run record against the bundle, and every cite against its run when `GLASSBOX_FREEZE3_OUTPUTS` points to the run files. Checked 2026-10-25: 0 problems.
- **Pending accounting update:** bill figures are the model freeze 3 values. A note beside them says they may change slightly under the pending accounting fix (Phase B).
- **D-287:** the sensitivity note sits beside HB 2185's results, exactly as committed.

What the runs carry, and what the workspace shows:

| Geography | Current law | Bill |
|---|---|---|
| State | By year (typical economy), five-year totals for each economy | Added homes by year (typical), five-year added homes and the five-year total with the bill for each economy |
| Counties | By year and five-year (typical) | Five-year added homes (typical; expansion where the run marks the increment the same as typical) |
| House and Senate districts | Five-year (typical) | Five-year added homes (same rule); "0 homes, not reached" where the bill reaches no home |

## Not available (shown as "not available", never as a placeholder)

- **Year-by-year paths under expansion or downturn**, for any area. The runs give five-year totals per economy, and year-by-year paths for the typical economy only.
- **County and district paths by year with a bill**, and **district current-law paths by year**. The runs carry five-year totals for these, shown in a box over the forecast years.
- **County and district figures under a downturn** (and under expansion for current law).
- **The total with a bill, by year, with its own range.** The chart shades the added homes' median above the current-path median. Hovering a year shows both figures and their ranges, and says that the total's own range by year is not computed.
- **2026:** the runs simulate it but do not report it.
- **ADUs in the history:** not measured.
