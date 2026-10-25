# Hero prototype: data sources, licences and values not shown

Local prototype of the home page hero (docs/HERO-PROTOTYPE.md), route `/hero-prototype/`. Local only (D-258): nothing here is deployed or published. Version 2 (Paul's ruling, 2026-10-24): hero bundle from the committed run files, terrain styling, Census 1:500,000 boundaries.

## Figures (all from the committed freeze-3 outputs; nothing computed or invented; no model was run)

| What is shown | Source | How it is read |
|---|---|---|
| Answer sentence, 80% range, middle half (P25 to P75), years, economy, confidence label, biggest driver, caveats | `app/public/bundles/pa/answers.json` (freeze tag model-freeze-3; runs `4ae0c06a1d4e` HB 2186, `52ba7a0e764d` SB 1346, `5dd96e640c00` HB 2185) | The app's reader and confidence rules (`app/lib/answers.ts`, D-174) through `app/lib/hero.ts` |
| House and Senate district columns, HB 2186 and SB 1346 | `app/public/bundles/pa/districts/draws.json` (district split E-181) | `app/lib/loader.ts`; districts SB 1346 does not reach are shown as "not reached" |
| National columns: current-law five-year baseline | `app/public/bundles/hero.json` `baselines`, copied from `docs/generated/runs/pa.json` (run `9d4ada5781cd`) and `nh.json` (run `9369a2556b88`), pointer `/baseline/five_year_total` | Pennsylvania median 138,620, New Hampshire median 26,678 |
| HB 2185 county columns, 67 counties, typical (and expansion, which the run marks as the same) | `hero.json` `counties.PA.hb2185`, copied from `docs/generated/runs/pa_hb2185.json` (run `331b1bf4fe5a`), `/scenarios/1/counties/<i>/five_year_total` | Used because its statewide range equals the bundle's (3,432, 6,197, 10,192) |
| HB 2186 and SB 1346 county columns | `answers.json` `choices[].top_counties` (5 counties each) | Shown for those counties only, with a note |
| D-287 sensitivity note beside HB 2185 | `answers.json` `choices[hb2185].sensitivity_note` | Shown exactly as committed |

`app/public/bundles/hero.json` (32,570 bytes) is written by `node app/scripts/build-hero-bundles.ts`. It reads the state answer bundles with the app's reader (`parseAnswers`), uses a run file only when its model code hash is the freeze-3 hash (`d986c6a7b92e24af`, validation/freeze_regeneration.json) and its figures equal the committed bundle's, and runs the no-inspection check. Every number carries its run file and JSON Pointer. `tests/app/hero.test.ts` checks each one against the file it cites, the way the Rules Gate's R14 checks the briefs, and checks that the committed file is exactly what the builder writes. Column height is linear in the median, one scale per level for every bill, and the page states it with the tallest value.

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

- **National baseline for 49 states and DC:** no committed freeze-3 run file. No column is drawn for AK, AL, AR, AZ, CA, CO, CT, DC, DE, FL, GA, HI, IA, ID, IL, IN, KS, KY, LA, MA, MD, ME, MI, MN, MO, MS, MT, NC, ND, NE, NJ, NM, NV, NY, OH, OK, OR, RI, SC, SD, TN, TX, UT, VA, VT, WA, WI, WV, WY. No model was run to fill them. The only all-states run files on this machine (outputs/all_states, 2026-10-16) predate the freeze (model code d54efe9adf299ef9) and are not committed.
- **County figures for HB 2186 and SB 1346** beyond each bill's top 5 counties: their committed run files (`pa_hb2186.json`, `pa_sb1346.json`) are extracts without county rows. The full run files are not committed (about 9 MB each, above the Rules Gate's 5 MB file limit) and are not on this machine.
- **House and Senate district figures for HB 2185:** the run extract's district rows carry medians without district IDs, and the district bundle covers the two ADU bills only.
- **Any area figure under a downturn economy**, and county figures under expansion for the ADU bills: not in the committed run files. Under downturn the statewide answer is shown and no columns are drawn.
- **Housing-type split by area:** the outputs split the ADU bills by ADU type statewide only, so each bill's columns take its one housing type (accessory units; duplexes to quadplexes for HB 2185).
- **Terrain for Alaska and Hawaii insets:** the relief and land cover cover the conterminous United States only, so the insets are drawn in flat natural colour.
