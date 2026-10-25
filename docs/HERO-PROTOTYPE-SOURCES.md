# Hero prototype: data sources, licences and values not shown

Local prototype of the home page hero (docs/HERO-PROTOTYPE.md), route `/hero-prototype/`. Local only (D-258): nothing here is deployed or published.

## Figures (all from the committed freeze-3 outputs; nothing computed or invented)

| What is shown | Source | How it is read |
|---|---|---|
| Answer sentence, 80% range, middle half (P25 to P75), years, economy, confidence label, biggest driver, caveats | `app/public/bundles/pa/answers.json` (freeze tag model-freeze-3; runs `4ae0c06a1d4e` HB 2186, `52ba7a0e764d` SB 1346, `5dd96e640c00` HB 2185) | `app/lib/answers.ts` (the app's existing loader and confidence rules, D-174) through `app/lib/hero.ts` |
| House and Senate district columns, HB 2186 and SB 1346 | `app/public/bundles/pa/districts/draws.json` (district split E-181) | `app/lib/loader.ts`; districts SB 1346 does not reach are shown as "not reached" |
| HB 2185 county columns (67 counties) | `docs/generated/runs/pa_hb2185.json` (run `331b1bf4fe5a`), `/scenarios/1/counties` | Used only when its statewide P10, P50 and P90 equal the bundle's HB 2185 figures (they do: 3,432, 6,197, 10,192); otherwise the hero falls back to the bundle's top counties |
| HB 2186 and SB 1346 county columns | `answers.json`, `choices[].top_counties` (5 counties each) | Shown for those counties only, with a note |
| National columns: current-law five-year baseline | `answers.json` `context.baseline_five_year` for Pennsylvania (median 138,620) and `app/public/bundles/nh/answers.json` for New Hampshire (median 26,678) | Only these two states have a committed result |
| D-287 sensitivity note beside HB 2185 | `answers.json` `choices[hb2185].sensitivity_note` | Shown exactly as committed (test: `tests/app/hero.test.ts`) |

Column height is linear in the median, one scale per level for every bill (stated on screen with the tallest value).

## Boundaries and map styling

| Item | Source | Licence | Notes |
|---|---|---|---|
| State land, state outlines, Pennsylvania's 67 counties, Alaska and Hawaii insets | U.S. Census Bureau cartographic boundary file, counties 1:20,000,000, 2024 (`cb_2024_us_county_20m.zip`, SHA-256 `c9a54fd9...a135ff`), already fetched by the pipeline as source `census_cb_counties` (pipeline/sources.yaml) | Public domain (U.S. Government work, 17 U.S.C. 105) | `pipeline/hero_geo.py` merges counties into states by cancelling shared edges (pyshp, MIT; no GEOS) and writes `app/public/hero/geo.json`. Insets are moved and scaled and labelled "not to scale". |
| House (203) and Senate (50) districts | TIGER/Line 2026 state legislative districts, simplified (`app/public/bundles/pa/districts/shapes.json`, D-081) | Public domain | Existing district bundle |
| Map colours | Flat natural colours from the theme tokens (`app/src/theme/tokens.css`, "Hero prototype tokens") | n/a | **No terrain, elevation, land-cover or satellite layer.** USGS 3DEP or NASA SRTM hillshade and NLCD land cover were not fetched in this pass; they would go through `pipeline.http` and the source guard with their licences recorded. No tile server, no Google, Mapbox or other restricted source. Neighbouring countries are not drawn (no boundary source for them in the repo), so they read as water-coloured background. |
| Map library | MapLibre GL JS 6.14.0 (BSD-3-Clause), already a dependency | BSD-3-Clause | deck.gl was not needed; columns are MapLibre fill-extrusion layers. No new dependency. |

## Logo

| Item | Source | Notes |
|---|---|---|
| `app/src/theme/assets/glassbox-logo-bar-1x.png`, `-2x.png` (56 and 112 px high) | Logo supplied by Paul; derived web asset | Cropped from Paul's PNG to the mark and wordmark (tagline removed), white background converted to transparency. Alt text "Glassbox". The originals stay in the private folder, unmodified and not committed. |
| `app/src/theme/assets/glassbox-logo-full.png` (with the tagline) | Logo supplied by Paul; derived web asset | Optional variant in the theme layer (`.hero-logo-full`); not used in the bar. |

## Values the outputs do not have (shown as nothing, with a note)

- **National baseline for 49 states and DC:** no committed freeze-3 result outside Pennsylvania and New Hampshire, so no column is drawn for them.
- **County figures for HB 2186 and SB 1346** beyond each bill's top 5 counties: not in the committed bundle or run extracts (the full run files are not committed).
- **House and Senate district figures for HB 2185:** the run extract's district rows carry medians without district IDs, and the district bundle covers the two ADU bills only.
- **Any area figure under a downturn economy:** area figures exist for the typical economy only (and expansion where the run marks the increment `same_as_typical`). Under downturn the statewide answer is shown and no columns are drawn.
- **Housing-type split by area:** the outputs split HB 2186 and SB 1346 by ADU type statewide only, so columns are coloured by the bill's single housing type (accessory units; duplexes to quadplexes for HB 2185). "Small apartments" and "other" categories do not exist in these outputs and are not shown.
