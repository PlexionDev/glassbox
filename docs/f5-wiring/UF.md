# F5 wiring note, lane U/F: Unlocked and Fits by area (D-391)

Spec: the F5 funnel plan, section 1 (adopted, D-389) and section 4 lane 2a. This note is for the integrator, who owns `cli/run.ts`, `model/index.ts`, `model/src/benchmarks.ts`, `app/scripts/lever-grid.ts` and `app/lib/levers.ts`. Lane U/F changed none of them.

## What lane U/F built

- `pipeline/parta/reach_muni.py`: reach and homes per lot for HB 2186, SB 1346 and HB 2185 in each of the 2,560 municipalities (2,572 county parts), under the run's reading and the other reading where reach is a question for counsel. Classes come from the law package's reach output (`outputs/law/reach/reach.json`, from `make law-reach`; without a PA law snapshot the law CLI's `reach --fixture` writes the same file from the fixture snapshot, as used here; pipeline code never names the law package, per its contract test); HB 2185 section 602(d) tiers come from `model/src/exclusions.ts` `hb2185MaxHomes` on the group D file, called through node.
- `pipeline/funnel_geo.py`: Unlocked and Fits (lots and homes) per draw for 67 counties, 2,572 municipality county parts (2,560 municipalities; ids are the 10-digit codes of `places/municipality`), 203 House and 50 Senate districts and the state, with each Fits step's removed lots and share, and Likely built; writes `app/public/bundles/pa/funnel_geo/` in the app lane's schema (`app/schemas/funnel-geo-index.schema.json`, `funnel-geo-area.schema.json`, docs/f5-wiring/APP.md): `index.json` and `<kind>/<id>.json`. Definitions, bases, judgment values and input SHA-256 that the schema has no field for go to `outputs/funnel_geo/funnel_geo_meta.json` and are listed below. `--grid` writes `outputs/funnel_geo/grid.json` (state and county ranges at each lever setting in `GRID`).
- **Likely built** (coordinator ruling): state, counties and districts copy the bill run's five-year added homes as `workspace.json` cites them (`basis: "run"`; districts keep the run's own district split). A municipality county part gets its county's five-year added homes from the same bill run, draw by draw (the run's ledger dump, `--ledger-dump`, scenario `adu_all` for the ADU bills and `middle` for HB 2185), times its share of the county's Fits homes for the same bill and setting in that draw; in a draw where the county has no Fits homes, its share of the county's detached homes. Parts add to the county in every draw (tested). Labelled "shared from the county by homes that fit" (`basis: "shared_from_county"`). The three bill runs were rerun locally with `--ledger-dump` (`outputs/funnel_geo/runs/`); their county five-year ranges equal the workspace cites.
- `pipeline/parta/funnel.py`: step 2 moved into `q2_draws` (Part A output byte-identical before and after, checked on the same inputs) and `Inputs(l0_path)`.
- `tests/python/test_funnel_geo.py`: checks U1 to U5 and F1.

## What the funnel reads today, and what it needs from the wiring

| Needed | Today (before wiring) | After wiring |
|---|---|---|
| Eligible lots and room share per county and draw, at the lever setting | `node parta/l0.ts --draws 5000 --out outputs/funnel_geo/l0_draws.json` (eligibleLots with the settings and seed streams cli/run.ts builds; county P50 equal to a fresh `node cli/run.ts --state 42 --economy typical` run in 67 of 67 counties, and that run equal to the published workspace figures in 67 of 67) | **Ask:** a run flag (for example `--dump-eligibility <path>`) that writes the same shape as `parta/l0.ts` (`draws`, `seed`, `counties.<geoid>.{l0, room_share, density_class, basis}`) from the run's own `c.eligibleLotsDraws` and `c.roomShareDraws` at the run's lever settings, or the same fields inside the run file. `funnel_geo.Base(l0_path=...)` reads it unchanged. |
| Ledger dumps for each bill run (Likely built, municipal sharing) | run locally with `--ledger-dump outputs/funnel_geo/runs/<bill>/ledger` | **Ask:** keep `--ledger-dump` available on every bill and lever run the grid stores, or store the county five-year draws beside the run. |
| Lever settings of each run | `funnel_geo.OFFICIAL` and `GRID` (setbacks, max_stories, adu_per_lot, min_lot_size) | **Ask:** the run file records every lever setting and its grid key (from `app/scripts/lever-grid.ts`), so the funnel bundles can be keyed by the same grid key. |
| Setback factor g, homes that fit, flood-avoidance draws | node helper inside `funnel_geo.py` importing `./model/src/lotFit.ts` and `./model/src/params.ts` (local path) | **Ask:** `export * from "./src/lotFit.ts";` in `model/index.ts`; the helper then imports `./model/index.ts`. No other change. |
| HB 2185 reach | the funnel applies section 602(d) by whole municipality (law reading, district share 0, since the bill computes zoning-district density with the municipality's land area) | **Note:** the published HB 2185 run applies the bill in every municipality (bills/definitions/hb2185.json overlay note). D.md proposes `--reach-population hb2185` for the bill's own run; once that is the bill's run, Likely built and Unlocked read the same reach. Until then the funnel's Unlocked for HB 2185 is narrower than the run's reach. |
| reach_population lever (other than the bill's own reach) | not in the funnel grid | **Ask:** the run file lists the 10-digit county-subdivision codes `reachExclusions` returns (or writes them to a sidecar), so the funnel sets R = 0 for exactly those parts. |
| min_lot_size | not applied | The lever changes lot splits and new subdivisions (model/src/lotSizeCap.ts), not the room of existing lots, so Unlocked and Fits of existing single-family lots do not move with it. Confirm, or say which run field carries a changed lot base. |

## Judgment values (no measured source cleared)

| Step | Value | Range (min, median, max) | Reason |
|---|---|---|---|
| q5 historic district review | share of detached homes inside a local historic district with design review | 0.002, 0.01, 0.03 | local historic districts cover older town centres, a small part of the Commonwealth's detached homes |
| q5 | omega5 (Part A, unchanged) | 0, 1, 1 | review is a procedure, not a ban: 1 = counted, not removed |
| q8 protected land | share of detached homes on preserved farms, conservation easements or protected fee land | 0.001, 0.004, 0.012 | easements hold few homes each; protected fee land holds almost no private single-family lots |

Each is drawn from a two-piece uniform, one stream per value, the same in every county (labelled "estimated (no measured source)"). Candidate sources to clear later through the source guard: PASDA historic district layers and PASDA state forest, game land and park layers (terms accepted for PASDA in D-342).

**Flood (q4).** Where a county's digital flood map covers under 90% of its land (mapped area over the county's 2020 block land area in square degrees), the Special Flood Hazard Area share is taken of the county's land, not of its mapped area: the mapped share alone would put most of a county in a flood zone where only flood zones are digitised.

## Rerun on the wired grid

1. For each grid setting the integrator runs, dump the eligibility draws (above) to `outputs/funnel_geo/l0_<gridkey>.json`.
2. `uv run --frozen python -m pipeline.funnel_geo` reads `outputs/funnel_geo/l0_draws.json` for the official bundle; for a grid setting, `compute(Base(l0_path), settings)` with the setting's `setbacks`, `max_stories` and `adu_per_lot`.
3. `uv run --frozen pytest tests/python/test_funnel_geo.py` reruns U2 to U5 and F1 on whatever lot base is in place; F1 loops over `GRID`.

## Cost

A first `Base()` draws and caches the municipal detached-home draws and steps 2 and 7 (`outputs/funnel_geo/draws_cache.parquet`, keyed by the inputs' SHA-256; about a minute); later builds load it in about 2 seconds. The node lot-fit helper is cached the same way (`outputs/funnel_geo/lotfit_draws.json`).
