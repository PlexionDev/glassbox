# app/

Static Vite + React build with MapLibre; no server, no database, no telemetry, and no fetch outside the site's own files (D-094, PRIVACY RULES §00). Built in the Experience phase (CLAUDE.md §7, Phase 5).

## Pages

| Page | What | Status |
| ---- | ---- | ------ |
| `/` | Landing (what Glassbox is) and the **guided answer** in three clicks: state → bill or reform → economic conditions. Ends in one sentence with the 80% range, median, the two odds, the confidence label, a "why" line, separate lines (SB 1346's 14-day clause, manufactured placements, single-stair site feasibility), the literature benchmark for rents and values, limits, and the reproduce line. Below it, **About these labels** and **Change an assumption**. | Done; typical, expansion and downturn (E-134 block in every run; single-stair typical only) |
| `/compare/` | **Scenario comparison**: two to four bills or reforms side by side, ranges relative to current law on one scale, odds, confidence, what drives the difference. | Done |
| `/chamber/` | Pennsylvania House (203) and Senate (50) districts, HB 2186 beside SB 1346. | Done (table; hemicycle not built) |
| `/map/` | District map (PA House 203, Senate 50; TIGER/Line 2026 boundaries, simplified for display) and side panel with the long-range note (E-094). | Done |
| `/workspace/` | **Workspace** (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 to 8): question bar, the **answer sentence**, timeline, five-year results, the **policy levers** (Phase F, D-350: live levers from stored full-model runs, "your assumptions" marked everywhere with one click back to official, a labelled straight-line estimate between stored settings with its measured error, "Run full model" command; unmodeled levers marked "coming later" and options "not yet available"), the **results** (funnel stages, three-part story, fan chart, policy against the current path, homes by building type, sensitivity, economies, two policies side by side, "why this number", Five Lenses, accuracy with the failed blind tests), the **map and scoping** panel (Phase D, D-349), funnel and outputs. Choosing an area on the map or in either list scopes every panel. Each panel keeps the file and pointer it reads behind "Show sources" (and "Show all sources" in the bar); every figure has its source on hover; internal codes are in plain words on screen and listed in the sources view. Missing outputs read "not available". | Done for PA (counties, districts) and NH (state, districts; no live levers) |
| Public budgets | In the workspace (Pennsylvania, state and counties) and on the Indiana and Kansas state pages (D-357): revenue and costs by level of government (state, county, municipality, school district) from `bundles/<abbr>/fiscal.json` (`node app/scripts/build-fiscal.ts`, a pruned copy of `validation/fiscal/` checked by R14), two readings side by side (new residents only, every occupant counted), a per-level net only inside the reading that stores one, no sum across levels, state costs "not counted", sensitivities, formulas and labelled assumptions on demand. Districts, Oklahoma and New Hampshire read "not available". The district report, memo and paper carry the same section. | Done |
| `/scorecard/` | **Test record** (D-427): every pre-registered test of the model scored once, passes and fails alike, and the registered tests waiting for data. Each shows its question, result (Pass, Fail or Not enough evidence, one style for all three), key figures, a one-line takeaway, when the forecast was fixed and when the answer was read, and its result and registration files. Data: `bundles/scorecard.json` (`node app/scripts/build-scorecard.ts`), every anchor checked by R14 (`tools/brief_check.py scorecard_problems`). | Done |
| `/outputs/` | **Outputs** (spec Section 11, Phase I, D-352): for the workspace's address (area, policy, economy, lever settings), the district report, briefing memo, plain-language summary (with the chart as a shareable SVG or PNG image), research paper, draft legislation (the law package's starter bill with the floor clause and the counsel caveat, or "coming later" with the reason) and data downloads (a CSV per table and chart with each figure's file and pointer). Built in the browser by `lib/outputs` from the committed bundles; every figure is an anchor that names its file and JSON Pointer, re-read by the number check before the page shows it (and by R14 on the committed samples, `docs/generated/outputs`). Your assumptions: a banner on top and a line repeated on every printed page. Print to PDF from the browser. Without a document: the standing index, every county, House and Senate district and the state for each tracked bill. | Done for PA |

Every figure is a button: one click opens **Show the math** (equation, calculation chain with inputs, method notes, top counties, sources with vintages and table SHA-256, reproduce block with run ID, command, model code hash, assumption versions and the run file's SHA-256). Choices are kept in the query string, so links can be shared.

**Editable assumptions** read the run's precomputed sensitivity panel (one assumption pinned at its 10th or 90th percentile, others varying). Live rerun in the browser is not wired yet; the panel says so on screen.

**Display rules** (D-174; `app/display_rules.json`, copied into every bundle and printed under "About these labels"; not model outputs): two odds, the chance the result adds any homes (above zero) and the chance it clears the meaningful threshold (at least 1% of the current-law median homes over the five years, about 5% of one average year's permits), read from the run's percentile grid; confidence high / medium / low is the lowest of three grades: range width (high end ÷ low end of the 80% range: ≤ 1.5 high, ≤ 3 medium, above that or a low end at or below zero low), data tier (State Data Availability Ledger tier, and for ADU, missing-middle and TOD the counties' eligible-lot confidence) and checks against past reforms (humming report retrocasts and lever checks). Methods: docs/MODEL_AND_ASSUMPTIONS.md, "How to read the odds and confidence labels". **Stand-ins:** a choice's `stand_in` is shown with its label wherever it appears; HB 2186 is shown as "stand-in: ADU benchmark until HB 2186's own bill run is built" (Paul, 2026-10-18).

## Bundles

`app/bundles.config.json` lists the states. `node app/scripts/build-bundles.ts [--run] [--only PA]` reads `outputs/app-runs/<abbr>-<run>/run_<fips>.json` (with `--run` it first runs any missing run, `node cli/run.ts --state <fips> <args> --out-dir <folder>`) and writes, per state, `public/bundles/<abbr>/answers.json` (contract: `lib/answers.ts`) and, where configured, a district bundle `public/bundles/<abbr>/districts/` (contract: `lib/contract.ts`), plus `public/bundles/index.json`.

- **Adding a state is a configuration change:** add `{ "fips", "abbr", "name" }` to `states`; it gets `default_choices` from its default run. Bills, extra runs (bill overlays) and district bundles are optional fields.
- **No-inspection rule (D-157):** the builder refuses any state in `validation/no_inspection.json` before reading its runs, and the Vite build check (`scripts/no-inspection-check.ts`) refuses any bundle that names one. Today the config lists Pennsylvania and New Hampshire only; the rule was lifted for WA, NC, MI and MT (D-284), and the submission build lists all 50 states and DC.
- **District shapes** (`districts.shapes` in the config): `make districts` (or `uv run python -m districts.build --states PA`), then `uv run python -m districts.app_shapes --state PA` writes `outputs/app-districts/pa/` (simplified boundaries keeping shared borders identical, district table, D-081 county shares); the builder copies `shapes.json` and `districts.json` into the district bundle and states how far the run's ACS district shares are from the block crosswalk. Without them the map page says the shapes are absent.
- **District figures** allocate each county's P10 / P50 / P90 to districts by the district's share of the county's people (ACS, from the run's `long_range_context`), as if counties move together: exact for medians in that case, wider than the true range otherwise. The bundle is summaries-only, so the draw-by-draw sum check does not run, and the screens say so.
- **Economic conditions (D-169, E-134):** `run_flags` (`--economy typical`) is added to every run, so each run carries `economy_conditions.conditions.<economy>` (statewide baseline and each benchmark's increment); the builder reads them (typical from the main block, which must agree with the block's typical entry) and the app enables each economy a choice has. Scenarios outside the block (single-stair, separate lines) are typical only. A run made before a configured flag was added is refused.

## Swapping the theme

All visual styling lives in `src/theme/`:

- `tokens.css`: design tokens (CSS variables for colour, type, spacing, radius, map colours), with a dark-mode block;
- `theme.css`: the rules for the semantic class names the components use (`.answer`, `.step`, `.option`, `.figure-link`, `.math-dialog`, `.compare-card`, `.data-table`, …);
- `map.css`: MapLibre's own stylesheet, for the map page;
- `map-colors.ts`: reads the map tokens at runtime for MapLibre, which needs colour values.

Components carry structure and behaviour only. To apply the designer's layouts and styling, replace `tokens.css` and `theme.css` (keep the class names, or rename them in the components in one pass). `tests/app/theme-lint.test.ts` fails on any hard-coded colour, font, inline style or stylesheet import outside `src/theme/`.

## Run locally

```
npm --prefix app ci            # app dependencies live in app/node_modules
uv run python -m districts.build --states PA && uv run python -m districts.app_shapes --state PA   # optional: district shapes
node app/scripts/build-bundles.ts --run   # state bundles from cli/run.ts outputs (about 1 minute per run)
node app/scripts/lever-grid.ts --data-dir data/processed   # optional: the stored lever runs (live path, 5,000 draws; about 1 minute each)
node app/scripts/build-levers.ts && node app/scripts/build-accuracy.ts   # levers.json (official runs must reproduce the published figures) and accuracy.json
npm --prefix app run build     # static build to app/dist (also copies MapLibre's worker files to dist/vendor)
npm --prefix app run serve     # http://localhost:4173/
node packages/law/src/cli.ts starter-variants --out app/public/bundles/pa/bills.json   # draft legislation data (the law package's starter bills)
node app/scripts/build-outputs.ts --sample      # the R14-checked samples in docs/generated/outputs (--check: fail if stale)
node app/scripts/build-outputs.ts --all         # standing pages for every PA area and tracked bill, with CSVs and chart images, to outputs/app-outputs
npm test                       # loader, answers, bundle, theme-lint tests, and the build test when app dependencies are installed
```

Set `VITE_BASE=/some/path/` at build time to serve under a sub-path. `public/fixtures/frozen-run-fixture/` is a synthetic bundle used by the loader tests (`npm --prefix app run fixture`). App dependencies have their own `app/package-lock.json`; the Rules Gate license check (R2) reads it.
