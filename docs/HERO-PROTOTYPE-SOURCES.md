# Hero prototype: data sources, licences and values not shown

Local prototype of the home page hero (docs/HERO-PROTOTYPE.md), route `/hero-prototype/`. Local only (D-258): nothing here is deployed or published. Version 3 (Paul's rulings, 2026-10-24 and 2026-10-25): compact extract from the existing freeze-3 runs, terrain styling, Census 1:500,000 boundaries.

## Figures (all from the committed freeze-3 outputs; nothing computed or invented; no model was run)

| What is shown | Source | How it is read |
|---|---|---|
| Answer sentence, 80% range, middle half (P25 to P75), years, economy, confidence label, biggest driver, caveats | `app/public/bundles/pa/answers.json` (freeze tag model-freeze-3; runs `4ae0c06a1d4e` HB 2186, `52ba7a0e764d` SB 1346, `5dd96e640c00` HB 2185) | The app's reader and confidence rules (`app/lib/answers.ts`, D-174) through `app/lib/hero.ts` |
| House and Senate district columns, HB 2186 and SB 1346 | `app/public/bundles/pa/districts/draws.json` (district split E-181) | `app/lib/loader.ts`; districts SB 1346 does not reach are shown as "not reached" |
| National columns: current-law five-year baseline, all 50 states and DC | `app/public/bundles/hero.json` `baselines`: median, P10 and P90 copied from the A13 all-states runs at model-freeze-3 (`outputs/all_states/run_<code>.json` in the freeze-3 worktree, D-284), pointer `/baseline/five_year_total`, each with its run ID and the run file's SHA-256 | These are the all-states check runs (`cli/run.ts --live`, 1,000 simulated futures), not the 5,000 the published results use, and the page says so. Pennsylvania and New Hampshire show their published production runs instead (`docs/generated/runs/pa.json`, `nh.json`, 5,000 draws; medians 138,620 and 26,678, equal to their answer bundles), so each state shows one number across the app. Their check runs had 138,036 and 26,633. R14 checks that these two come from the committed published runs |
| PA county columns, 67 counties, HB 2186, SB 1346 and HB 2185, typical (and expansion, which each run marks as the same) | `hero.json` `counties.PA`, copied from the bill runs the committed PA bundle was built from (`outputs/app-runs/pa-<bill>/run_42.json`): HB 2186 run `4ae0c06a1d4e` (SHA-256 f95ebadf59109e80...), SB 1346 run `52ba7a0e764d` (3e0ebb16e3eae831...), HB 2185 run `5dd96e640c00` (6ebfa44dd5acb186...) | Before use, the builder checks: each file's SHA-256 equals the `run_json_sha256` the committed bundle recorded (so the file is byte for byte the run behind the committed outputs); the statewide P10, P50, P90 and percentile grid equal the bundle's; all 253 House and Senate district figures and reached flags equal the committed district bundle (HB 2186 and SB 1346); the 5 top counties equal the bundle's; HB 2185's 67 counties equal the committed run extract. All passed. No run was regenerated |
| D-287 sensitivity note beside HB 2185 | `answers.json` `choices[hb2185].sensitivity_note` | Shown exactly as committed |

`app/public/bundles/hero.json` (79,280 bytes) is written by `node app/scripts/build-hero-bundles.ts --outputs <freeze-3 outputs>`. It reads the committed bundles with the app's reader (`parseAnswers`, `loadBundle`), requires the freeze-3 model code hash (`d986c6a7b92e24af`) in every run file, runs the checks above, and runs the no-inspection check. The app reads the extract through its same-origin reader. The Rules Gate's number check (R14, `tools/brief_check.py` `hero_problems`) now covers the extract. Every figure must be an ordered P10, P50, P90 triple citing a recorded run. Each bill run's ID and SHA-256 must equal the PA bundle's record. The top counties must equal the bundle. HB 2185's counties must equal its committed run extract. With `GLASSBOX_FREEZE3_OUTPUTS` set to the freeze-3 outputs, every run file's SHA-256 and every figure at its pointer are checked too (run on 2026-10-25: 0 problems). Tests: `tests/app/hero.test.ts`, `tests/python/test_hero_extract.py`. Column height is linear in the median, one scale per level for every bill, and the page states it with the tallest value.

## Boundaries (Census cartographic boundary files, 1:500,000, 2024)

| File | Size (bytes) | SHA-256 (first 16) | Used for |
|---|---|---|---|
| `cb_2024_us_state_500k.zip` | 3,242,450 | 3e81cbb6cf5f60d9 | State land and outlines, the national outline (water mask), Alaska and Hawaii insets |
| `cb_2024_us_county_500k.zip` | 11,626,066 | da4051717caec55c | Pennsylvania's 67 counties |
| `cb_2024_42_sldu_500k.zip` | 213,083 | 8e0b6aa4e9099cd9 | Pennsylvania Senate districts (50) |
| `cb_2024_42_sldl_500k.zip` | 431,780 | 167882e419774262 | Pennsylvania House districts (203) |

Publisher: U.S. Census Bureau, `https://www2.census.gov/geo/tiger/GENZ2024/shp/`. Licence: public domain (U.S. Government work, 17 U.S.C. 105; terms basis already recorded for www2.census.gov in pipeline/sources.yaml). Fetched by `pipeline/hero_sources.py` through `pipeline.http` (terms and robots guard, bandwidth protection) on 2026-10-25 UTC, with release-archive entries in `validation/release_archive/hero_cb_500k.json`. `pipeline/hero_geo.py` (pyshp, MIT; no GEOS) simplifies each ring with Douglas-Peucker: states 0.004 degrees (about 400 m), counties 0.0008 (about 80 m), districts 0.0007 (about 70 m). It drops state islands under about 20 km2 and writes `app/public/hero/geo.json` (1,566,170 bytes; about 444 KB compressed). Rings are simplified one at a time, so neighbouring lines can part by up to that distance. The district outlines are the Census 2024 cartographic files. The district figures' IDs (`001` to `203`, `001` to `050`) match them.

## Terrain styling

| Item | Source | Licence | Fetch | Output |
|---|---|---|---|---|
| Land cover | NLCD 2021, conterminous United States (`NLCD_2021_Land_Cover_L48`), MRLC consortium (USGS) | Public domain (U.S. Government work) | MRLC GeoServer WMS GetMap, `image/png8`, Web Mercator, two downsampled views: national 2400 x 1333 (725,808 bytes, SHA-256 e312b019...) and Pennsylvania 2400 x 1468 (923,664 bytes, f816c469...) | Each NLCD class is recoloured to the theme's natural palette (`app/src/theme/terrain-palette.json`), and no-data is made transparent: `us-landcover.png` 623,095 bytes, `pa-landcover.png` 787,932 bytes |
| Shaded relief | USGS, The National Map small-scale collection: grayscale shaded relief of the conterminous United States, 200 m (`srgy48i200a`), made from the National Elevation Dataset (the 3D Elevation Program's predecessor layer) | Public domain (U.S. Government work, 17 U.S.C. 105) | `prd-tnm.s3.amazonaws.com/StagedProducts/Small-scale/data/Elevation/srgy48i200a_nt00311.tar.gz` (174,027,132 bytes, SHA-256 5d41455c...) | Resampled from Albers to the same Web Mercator grids (3 x 3 box average) and quantised to 64 greys: `us-relief.png` 1,249,484 bytes, `pa-relief.png` 2,126,667 bytes |

Both are fetched by `pipeline/hero_sources.py` through the guard (robots checked; terms bases recorded in `pipeline/access_extra.yaml` for `www.mrlc.gov` and `prd-tnm.s3.amazonaws.com`), with release-archive entries (`validation/release_archive/hero_nlcd.json`, `hero_usgs_shaded_relief.json`). `pipeline/hero_terrain.py` (pure Python) builds the images and `app/public/hero/terrain/terrain.json` (corners, sizes, checksums). The app draws them as MapLibre image layers from its own origin, with no tile server. A water-coloured mask (the nation's outline from the state file) hides them outside the United States.

**Why not the 3DEP service:** the 3DEP ImageServer (`elevation.nationalmap.gov`) was refused by the source guard, because its robots.txt answers HTTP 403. The 1-arc-second 3DEP tiles would mean about 1 GB for Pennsylvania alone. The National Map's own 200 m shaded relief is the USGS elevation product at the scale the map needs.

## Map library and logo

MapLibre GL JS 6.14.0 (BSD-3-Clause), already a dependency. No new dependency, no deck.gl. Logo: supplied by Paul; derived web asset (`app/src/theme/assets/glassbox-logo-bar-1x.png`, `-2x.png`, the mark and wordmark without the tagline, transparent background, alt text "Glassbox"; `glassbox-logo-full.png` with the tagline, an optional theme variant not used in the bar). The originals stay in the private folder, unmodified and not committed.

## Gaps (shown as nothing, with a note on screen)

- **Published-precision national baselines:** the national columns use the all-states check runs (1,000 draws). Production runs at 5,000 draws exist only for Pennsylvania and New Hampshire. The other states' published-precision figures would need new production runs, which were not made.
- **House and Senate district figures for HB 2185:** the committed district bundle covers the two ADU bills only. HB 2185's run file carries district rows, but no committed output carries them to check them against, so they are not used.
- **Any area figure under a downturn economy:** the run files carry county and district figures for the typical economy only. Under downturn the statewide answer is shown and no columns are drawn.
- **Housing-type split by area:** the outputs split the ADU bills by ADU type statewide only, so each bill's columns take its one housing type (accessory units; duplexes to quadplexes for HB 2185).
- **Terrain for Alaska and Hawaii insets:** the relief and land cover cover the conterminous United States only, so the insets are drawn in flat natural colour.
