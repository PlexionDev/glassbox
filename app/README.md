# app/

Static Vite + React build with MapLibre; no server, no database, no telemetry, and no fetch outside the site's own files (D-094, PRIVACY RULES §00). Built in the Experience phase (CLAUDE.md §7, Phase 5).

## Pages

| Page | What | Status |
| ---- | ---- | ------ |
| `/` | Landing (what Glassbox is) and the **guided answer** in three clicks: state → bill or reform → economic conditions. Ends in one sentence with the 80% range, median, odds and confidence, a "why" line, separate lines (SB 1346's 14-day clause, manufactured placements, single-stair site feasibility), the literature benchmark for rents and values, limits, and the reproduce line. Below it, **Change an assumption**. | Done; expansion and downturn are disabled until the run JSON carries the D-169 economy block |
| `/compare/` | **Scenario comparison**: two to four bills or reforms side by side, ranges relative to current law on one scale, odds, confidence, what drives the difference. | Done |
| `/chamber/` | Pennsylvania House (203) and Senate (50) districts, HB 2186 beside SB 1346. | Done (table; hemicycle not built) |
| `/map/` | District map and side panel with the long-range note (E-094). | Panel and table done; shapes absent from the bundle, so the map is not drawn |

Every figure is a button: one click opens **Show the math** (equation, calculation chain with inputs, method notes, top counties, sources with vintages and table SHA-256, reproduce block with run ID, command, model code hash, assumption versions and the run file's SHA-256). Choices are kept in the query string, so links can be shared.

**Editable assumptions** read the run's precomputed sensitivity panel (one assumption pinned at its 10th or 90th percentile, others varying). Live rerun in the browser is not wired yet; the panel says so on screen.

**Display rules** (stated on screen; not model outputs): odds are the chance of more than 1% of the current-law homes, read from the run's quantile grid (5th to 95th percentile); confidence is the 80% range's high end over its low end (≤ 1.5 higher, ≤ 3 medium, > 3 low).

## Bundles

`app/bundles.config.json` lists the states. `node app/scripts/build-bundles.ts [--run] [--only PA]` reads `outputs/app-runs/<abbr>-<run>/run_<fips>.json` (with `--run` it first runs any missing run, `node cli/run.ts --state <fips> <args> --out-dir <folder>`) and writes, per state, `public/bundles/<abbr>/answers.json` (contract: `lib/answers.ts`) and, where configured, a district bundle `public/bundles/<abbr>/districts/` (contract: `lib/contract.ts`), plus `public/bundles/index.json`.

- **Adding a state is a configuration change:** add `{ "fips", "abbr", "name" }` to `states`; it gets `default_choices` from its default run. Bills, extra runs (bill overlays) and district bundles are optional fields.
- **No-inspection rule (D-157):** the builder refuses any state in `validation/no_inspection.json` before reading its runs, and the Vite build check (`scripts/no-inspection-check.ts`) refuses any bundle that names one. Today the config lists Pennsylvania and New Hampshire only; the submission build lists all 50 states and DC once the rule is lifted.
- **District figures** allocate each county's P10 / P50 / P90 to districts by the district's share of the county's people (ACS, from the run's `long_range_context`), as if counties move together: exact for medians in that case, wider than the true range otherwise. The bundle is summaries-only, so the draw-by-draw sum check does not run, and the screens say so.
- **Economic conditions (D-169):** when a run carries `economic_conditions` (or `economy`) with `typical` / `expansion` / `downturn` blocks (each with `baseline` and `scenarios`), the builder reads them and the app enables those choices; otherwise typical only.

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
node app/scripts/build-bundles.ts --run   # state bundles from cli/run.ts outputs (about 1 minute per run)
npm --prefix app run build     # static build to app/dist (also copies MapLibre's worker files to dist/vendor)
npm --prefix app run serve     # http://localhost:4173/
npm test                       # loader, answers, bundle, theme-lint tests, and the build test when app dependencies are installed
```

Set `VITE_BASE=/some/path/` at build time to serve under a sub-path. `public/fixtures/frozen-run-fixture/` is a synthetic bundle used by the loader tests (`npm --prefix app run fixture`). App dependencies have their own `app/package-lock.json`; the Rules Gate license check (R2) reads it.
