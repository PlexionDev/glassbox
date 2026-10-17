# app/

Static Vite + React build with MapLibre (and deck.gl when layers need it); reads the pipeline Parquet files in the browser with DuckDB-WASM; no server, no database. Built in the Experience phase (CLAUDE.md section 8). Until the full app lands, `make app` runs the command-line baseline in `cli/`.

## What is here (Phase 4 scaffold)

- `lib/contract.ts`: types for a **frozen-run bundle** (manifest, draws or summaries, district table, crosswalk, geometry).
- `lib/loader.ts`: reads and checks a bundle. It rejects a bundle whose district draws do not add up to the state total in every draw, per chamber and bill. District and crosswalk column names are matched through alias lists, so the tables from `phase4/districts` can arrive later without code changes. Ids must match the district table and shapes, both chambers are required (unless the manifest says `unicameral`), draws cannot be negative, and summaries-only bundles are accepted only when `draws` is null. Parquet tables go through an injected reader (DuckDB-WASM in the browser; not wired yet).
- `index.html`, `chamber/index.html`, `map/index.html` and `src/`: three static pages built by Vite (no router, no server). `/chamber/` (House and Senate districts, HB 2186 and SB 1346 side by side, median and 80% range) and `/map/` (districts shaded by median, either end of the range, or range width). MapLibre only, no basemap and no tile service.
- `public/fixtures/frozen-run-fixture/`: a **fixture** bundle of synthetic numbers on invented rectangles, labelled "Fixture, not model output" on screen. Regenerate with `npm --prefix app run fixture`. It reads no model run and no validation output.

## Bundle layout

`manifest.json` names the run ID, model version, freeze tag, scenarios and files. `draws.json` holds `state_total` and `districts[chamber][district][scenario]` as one value per draw (or p10, p50, p90 summaries). Optional: `districts` (district, chamber, name, population), `crosswalk` (district, chamber, target geography, population share, weight method), `geometry` (a GeoJSON FeatureCollection in a .json file, property `district` and `chamber`).

## Run locally

```
npm --prefix app ci            # app dependencies live in app/node_modules
npm --prefix app run build     # static build to app/dist (also copies MapLibre's worker files to dist/vendor)
npm --prefix app run serve     # http://localhost:4173/chamber/ and /map/
npm test                       # loader tests, and the build test when app dependencies are installed

Set `VITE_BASE=/some/path/` at build time to serve under a sub-path. App dependencies have their own `app/package-lock.json`; the Rules Gate license check (R2) reads it along with the root lockfile and `uv.lock`.
```
