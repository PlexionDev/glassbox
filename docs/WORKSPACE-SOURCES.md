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

## Current path and policy line (`app/public/bundles/pa/workspace.json`, built by `app/scripts/build-workspace.ts`; Phase G, D-320)

- **Source:** the published runs the committed PA answer bundle was built from (model freeze 3 with the approved Phase B shared-lot accounting, D-292; model `b67b851601879d76`): current law `ccaee06ec856`, HB 2186 `dca794b68431`, SB 1346 `306d07aa3e0a`, HB 2185 `de3bd27bcb7d` (`outputs/app-runs/pa-<run>/run_42.json`), and each run's D-318 `yearly_outputs` block, committed as `validation/yearly/pa_<run>_yearly_outputs.json`.
- **Guards:** each run file has the SHA-256, run ID and model hash the bundle recorded; each yearly block names that run, matches its recorded text SHA-256, and with the run file rebuilds the D-318 rerun byte for byte (recorded SHA-256); a passing D-318 check block; every yearly five-year sum equals the five-year figure beside it; statewide figures equal the bundle's under each economy.
- **Format:** every figure is a cite (run, JSON Pointer, P10/P50/P90). Every by-year series points into `yearly_outputs`.
- **Number check:** R14 checks every run record against the bundle and every by-year cite against the committed yearly block, always; every other cite against its run when `GLASSBOX_FREEZE3_OUTPUTS` points to the folder holding `app-runs/`. Checked 2026-11-05: 0 problems.
- **D-287:** the sensitivity note sits beside HB 2185's results, exactly as committed.

| Geography | By year | Five years |
|---|---|---|
| State | Current law, added homes and the line with the bill, each economy (the line's range from per-draw differences, D-318) | Current law, added homes and the total with the bill, each economy |
| Counties | Current law, added homes and the line with the bill (typical) | The same (typical); added homes under expansion where the run marks the increment the same as typical |
| House and Senate districts | Current law, added homes and the line with the bill (typical) | The same (typical, same rule); "0 homes, not reached" where the bill reaches no home |

## Funnel (`app/public/bundles/pa/next_funnel.json`, built by `app/scripts/build-next-funnel.ts`; D-320)

- **Official side:** the published run's eligible single-family lots (county ranges; for the state, the answer bundle's own line, a sum of county medians) and the five-year added homes. These stay the official figures.
- **Next version:** the Part A stack L0 to L8 (D-319) copied from `validation/parta/next_version/funnel_pa.json` with each block's pointer and the source SHA-256, labelled "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)" (D-334). Steps with no data (hazards, special review, protected land) show "not available", never 0. Stand-alone counts shown. Judgment values read-only with their registered low, central and high results; adjustable settings are Phase H.
- **Number check:** R14 (`next_funnel_problems`) compares every copied value with the source.

## Not available (shown as "not available", never as a placeholder)

- **Year-by-year paths for counties and districts under expansion or downturn.** The runs carry their figures for the typical economy only; the five-year box stands over the forecast years, labelled.
- **County and district figures under a downturn** (and under expansion for current law).
- **The next-version stack for districts.**
- **2026:** the runs simulate it but do not report it.
- **ADUs in the history:** not measured.
