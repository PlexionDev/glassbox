# F5 wiring note, lane A (app): the funnel, Pencils and lens bundles the app reads (D-392)

Plan: F5-FUNNEL-PLAN.md sections 0, 1.4, 3 and 4 (lane 2d). Coordinator ruling 4: if no Pencils tranche passes before the freeze-5 lock, the funnel shows a pre-declared observed measure in place of the modelled Pencils stage, and the modelled stage is never shown as working.

The app reads bundles only. This note is the contract for lanes U/F (funnel_geo), P (pencils) and L (lenses). The JSON Schemas in `app/schemas/` are the binding form; `tests/app/f5-funnel.test.ts` validates every file against them, for the fixtures always and for the shipped bundles as soon as they exist.

## Files

| Lane | Path (under `app/public/bundles/pa/`) | Schema |
| --- | --- | --- |
| U/F | `funnel_geo/index.json` | `app/schemas/funnel-geo-index.schema.json` |
| U/F | `funnel_geo/<kind>/<id>.json` for every area listed in the index | `app/schemas/funnel-geo-area.schema.json` |
| P | `pencils/index.json` | `app/schemas/pencils-index.schema.json` |
| P | `pencils/<kind>/<id>.json` for every area in `funnel_geo/index.json` | `app/schemas/pencils-area.schema.json` |
| L | `lenses/index.json` | `app/schemas/lenses-index.schema.json` |
| L | `lenses/<kind>/<id>.json` for every area in `funnel_geo/index.json` | `app/schemas/lenses-area.schema.json` |

Shared definitions (trio, share trio, ids, setting keys) are in `app/schemas/common.schema.json`.

- `<kind>` is `state`, `county`, `house`, `senate` or `municipality`; `<id>` is `42` (state), the 5-digit county FIPS, the 3-digit zero-padded district, or the 10-digit municipality code (state, county, county subdivision), the same ids as `places/`.
- One file per area (about 2,880 areas), like the place bundles. Keep each file small: only the bills and settings that exist.
- Setting keys: `official`, or a stored lever run id from `levers.json` `runs` (as `app/lib/levers.ts` `LEVER_RUN_SETTINGS` names them, for example `adu_min_800`, `mm_u3_market`). `funnel_geo/index.json` `settings` maps each key to its `lever_run`. When the user's settings resolve to an exact stored run that the area file holds, the funnel shows that block; anything else shows `official` with a note.
- Every trio is `{p10, p50, p90}`, the area's own median and 80% range over the run's draws (medians do not add). Counts are whole numbers. Shares are in [0, 1].
- `fixture` is `true` only in `tests/app/fixtures/f5/`; a shipped bundle has `false` (tested). The fixtures are synthetic and never copied into `app/public`.

## What the app shows for every area

For the state, each county, House and Senate district, and each municipality (picked inside the funnel card under the area in scope), for each bill (HB 2186, SB 1346, HB 2185, HB 2155) and stored setting:

1. **Homes the bill allows** (Unlocked): `unlocked.homes` with its range, on `unlocked.lots` lots, homes per lot from `homes_per_lot`. `reach: not_reached` shows 0 homes, "Not reached by the bill". `partly_reached` and `uncertain` add a note; `uncertain` needs `other_reading` (the second reading, shown beside the first).
2. **Homes that fit on the land** (Fits): `fits.homes` on `fits.lots`, then six step rows in this order and words: deed rules (`q2`), room on the lot (`room`), flood zone (`q4`), historic district review (`q5`), sewer (`q7`), protected land (`q8`). Each row: lots removed with range, share removed, and its basis label from `basis` (`measured`: "measured from county parcel records"; `modelled`; `proxy`: "estimated from a related measure, with range", for `q4` "estimated from the share of land in the flood zone, not of homes, with range"; `judgment`: "estimated (no measured source)") plus "county rate" where `county_rate` is true. A step with `applies: false` reads "does not apply to this bill" with `why_not_applied`.
3. **Pencils**: if and only if `pencils/index.json` has `status: "passed"`, a `tranche` and a `pass_record`, the modelled stage "Homes that pay to build" from `modelled.bills.<bill>.settings.<key>`. Otherwise the observed stand-in, labelled exactly "Where small buildings were permitted in the last five years (observed, not a model estimate)": `observed.buildings` buildings with two to four homes (`observed.homes` homes), `first_year` to `last_year`, and for areas larger than a municipality `places_with_any` of `places_total` municipalities. The app never reads `modelled` before a pass, and the test fails if a shipped area file carries `modelled` while the index says `not_passed`.
4. **Homes likely to be built in five years**: the stored run's five-year added homes. State, counties and districts read the workspace extract (the official cite, or the stored lever run), so the funnel matches the headline; municipalities read `likely_built` from their funnel file.
5. **Five Lenses**: five lenses in order (Rules, Site, Market, Money, Builder), each green, yellow or red (read as clear, a partial barrier, a barrier) or `limited` with its named basis; Money and Builder on the fallback read "limited: does not test whether the building pays"; checks not used for the colour list their reason; county values in a municipal result are marked "county value"; the bottleneck sentence as stored.

Every figure carries its file and JSON Pointer on hover and in the panel's sources view (with the run id, SHA-256, draws and seed from the index). The generated documents (district report, memo, paper) read the same files with anchored figures (`app/lib/outputs/generate.ts` funnel lines), so R14 checks them.

## Words a bundle must never carry

No string in these bundles may contain "not available", "not yet available", "interim", "uncolored", "not assessed", "coming later", "not graded" or "not a model estimate" (the observed label is the app's own constant, the only allow-listed text), an en or em dash, or any word on the copy guide's banned list (`tools/rules/config.yaml` `banned_copy_patterns`, plus the three the app's own copy check adds in `tests/app/f5-funnel.test.ts`), even inside a longer word. The lens schema has no "interim, uncolored" or "not assessed" outcome at all (plan L3).

## What each lane needs to write (beyond the plan)

- **U/F:** `likely_built` in every area file (`basis: "run"` copied from the run for state, counties and districts; `shared_from_county` for municipalities, with the sharing rule recorded in your decision row; the plan does not fix that rule). `split_municipalities` on district files. `county` on municipality files. The index's `areas.municipality` entries with each municipality's House and Senate districts (the funnel card lists a district's municipalities from them).
- **P:** the observed measure for every area, including districts (municipalities shared out by 2020 block housing units, counted whole in `places_with_any` where any part lies in the district), and the index's `observed` years and source. Write `modelled` only after a recorded pass.
- **L:** one file per area with `results.<policy>.settings.<key>`, `money_builder_basis` in the index, `not_used_reason` on every check with `used: false`, `basis_label` on every lens whose `basis` is not `full`.

## Until the bundles exist

The app shows the legacy funnel card (`app/src/components/workspace/FunnelLegacy.tsx`, the next-version Part A stack) and the legacy lens strip from `answers.json` while `funnel_geo` and `pencils` (and, for the lenses, `lenses`) are absent from the build. At fold-in (plan step 5), once the bundles are in `app/public`, the legacy card, `funnelStages`, `pencilsWhy` and `lensItems` in `app/lib/results.ts`, and the `next_funnel.json` load in `Workspace.tsx` can be removed.

## Checking a bundle

```
node --import ./tests/model/no-network.ts --test tests/app/f5-funnel.test.ts
```

To see the app on the fixtures: build (`npm run build` in `app/`), copy `dist` to a scratch folder, copy `tests/app/fixtures/f5/bundles/pa/{funnel_geo,pencils,lenses}` into its `bundles/pa/`, and run `npx vite preview --outDir <that folder>`. The fixture is marked on screen as synthetic. The fixtures are rebuilt with `python3 tests/app/fixtures/f5/make_fixtures.py tests/app/fixtures/f5/bundles/pa`.
