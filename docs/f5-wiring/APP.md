# F5 wiring note, lane A (app): the funnel, Pencils and lens bundles the app reads (D-392)

Plan: F5-FUNNEL-PLAN.md sections 0, 1.4, 3 and 4 (lane 2d). Coordinator ruling 4: if no Pencils tranche passes before the freeze-5 lock, the funnel shows a pre-declared observed measure in place of the modelled Pencils stage, and the modelled stage is never shown as working.

The app reads bundles only. This note is the contract for lanes U/F (funnel_geo), P (pencils) and L (lenses). The JSON Schemas in `app/schemas/` are the binding form; `tests/app/f5-funnel.test.ts` validates every file against them, for the fixtures always and for the shipped bundles as soon as they exist.

## Files

| Lane | Path (under `app/public/bundles/pa/`) | Schema |
| --- | --- | --- |
| U/F | `funnel_geo/index.json` | `app/schemas/funnel-geo-index.schema.json` |
| U/F | `funnel_geo/<kind>/<id>.json` for every area listed in the index (with lever settings: packed, format `f5-funnel-geo-2`, read by `app/lib/funnelPacked.ts`; decoded, the schema; D-411) | `app/schemas/funnel-geo-area.schema.json` |
| P | `pencils/index.json` | `app/schemas/pencils-index.schema.json` |
| P | `pencils/<kind>/<id>.json` for every area in `funnel_geo/index.json` | `app/schemas/pencils-area.schema.json` |
| L | `lenses/index.json` | `app/schemas/lenses-index.schema.json` |
| L | `lenses/<kind>/<id>.json` for every area in `funnel_geo/index.json` (packed, format `f5-lenses-2`; decoded, `app/schemas/lenses-area.schema.json`) | `app/schemas/lenses-area.schema.json` |

Shared definitions (trio, share trio, ids, setting keys) are in `app/schemas/common.schema.json`.

- `<kind>` is `state`, `county`, `house`, `senate` or `municipality`; `<id>` is `42` (state), the 5-digit county FIPS, the 3-digit zero-padded district, or the 10-digit municipality code (state, county, county subdivision), the same ids as `places/`.
- One file per area (about 2,880 areas), like the place bundles. Keep each file small: only the bills and settings that exist.
- Settings never mix: the funnel shows a stored run only if every file in view (the area's funnel file, its modelled Pencils block once passed, its lens result, and a picked municipality's files) holds that setting; otherwise every stage shows `official` with a note.
- Setting keys: `official`, or a stored lever run id from `levers.json` `runs` (as `app/lib/levers.ts` `LEVER_RUN_SETTINGS` names them, for example `adu_min_800`, `mm_u3_market`). `funnel_geo/index.json` `settings` maps each key to its `lever_run`. When the user's settings resolve to an exact stored run that the area file holds, the funnel shows that block; anything else shows `official` with a note.
- Every trio is `{p10, p50, p90}`, the area's own median and 80% range over the run's draws (medians do not add). Counts are whole numbers. Shares are in [0, 1].
- `fixture` is `true` only in `tests/app/fixtures/f5/`; a shipped bundle has `false` (tested). The fixtures are synthetic and never copied into `app/public`.

## The lens area files are packed (D-410)

The lens bundle covers every stored lever run (265 at freeze-5), so a plain file per area would come to 1.6 GB. The shipped area files use format `f5-lenses-2`, written by `packages/lenses/src/f5pack.ts` and read by `app/lib/lensFormat.ts` `decodeLensArea`:

- `results.<policy>.settings.official` is plain, exactly the `f5-lenses-1` result, so every document anchor (`/results/<policy>/settings/official/...`, R14) resolves in the file itself and the headline result can be read by hand.
- Every other setting is in `packed`: `strings` (each distinct string once), `checks` (each distinct check as a row of string numbers, its value as built: a number, `null`, or `[string number]`; then `used`, the reason and the county mark, `-1` where absent), `results` (strip rows, the bottleneck, and the check rows in order), and `settings.<policy>.<key>`, the result a stored setting reads. A packed source names its run as `outputs/levers/{run}/`; the run is the setting key.
- Nothing is rounded or recomputed: `decodeLensArea` gives the builder's `f5-lenses-1` document byte for byte (key order included). `packages/lenses/tests/f5.test.ts` checks that for every area and run against a fresh build, and on the fixtures and a synthetic area always. A plain `f5-lenses-1` file (the synthetic fixtures) is read as it is.
- Every reader goes through `decodeLensArea`: the workspace (`Funnel.tsx`), the guided answer (`AnswerCard.tsx`), the document samples (`app/scripts/build-outputs.ts`), the answer bundles' lens lines (`app/scripts/build-bundles.ts` `lensesFor`) and the tests. The JSON Schema describes the decoded document.

## Lever settings (D-411)

The workspace shows the stored lever run the user's levers resolve to in the funnel and the lenses too, at the state, counties and districts: the setting key is `app/lib/levers.ts` `f5SettingKey` (the run id, or `<run>__detached` for an all-types ADU run shown on its detached benchmark), the funnel index lists each key with its `lever_run` and `run_id`, and the lens bundle holds the same keys. Since D-413 every setting the workspace can show is stored, the levers that move reach, homes per lot or transit stops included. A picked municipality reads official settings and says so in one line (`MUNI_OFFICIAL_NOTE`). How the funnel builds each setting and checks it against the run: `docs/f5-wiring/UF.md`, Lever settings.

## What the app shows for every area

For the state, each county, House and Senate district, and each municipality (picked inside the funnel card under the area in scope), for each bill (HB 2186, SB 1346, HB 2185, HB 2155) and stored setting:

1. **Homes the bill allows** (Unlocked): `unlocked.homes` with its range, on `unlocked.lots` lots, homes per lot from `homes_per_lot`. `reach: not_reached` reads "0 homes: <bill> does not reach <area>" on every stage. `partly_reached` and `uncertain` add a note; `uncertain` needs `other_reading` (the second reading, shown beside the first).
2. **Homes that fit on the land** (Fits): `fits.homes` on `fits.lots`, then six step rows in this order and words: deed rules (`q2`), room on the lot (`room`), flood zone (`q4`), historic district review (`q5`), sewer (`q7`), protected land (`q8`). Each row: lots removed with range, share removed, and its basis label from `basis` (`measured`: "measured from county parcel records"; `modelled`; `proxy`: "estimated from a related measure, with range", for every proxy step alike, as the plan's table now reads; `judgment`: "estimated (no measured source)") plus "county rate" where `county_rate` is true. A step with `applies: false` reads "does not apply to this bill" with `why_not_applied` (required by the schema then).
3. **Pencils** (the pass gate, coordinator review ruling 1): the modelled stage "Homes that pay to build" shows if and only if `pencils/index.json` has `status: "passed"`, a `tranche`, and a `pass_record` object with `path` (under `validation/builder_econ/`), `registration` and `tranche` equal to the index's, and `sha256` of that file. The record file must be JSON with top-level `registration`, `tranche` and `pass: true`; the test resolves it, checks the hash and those fields for any shipped index that says passed, and `lenses/index.json` `money_builder_basis` must be `fallback` unless the gate passes. The modelled card honours `not_reached`. Otherwise the observed stand-in, labelled exactly "Where small buildings were permitted in the last five years (observed, not a model estimate)" (also stored in `pencils/index.json` `observed.label`, the only field allowed to carry it): `observed.buildings` buildings with two to four homes (`observed.homes` homes), `first_year` to `last_year`, and for areas larger than a municipality `places_with_any` of `places_total` municipalities. Its note reads the registration id from the index: "has not passed" before a pass, or, after a pass, that this area and setting have no modelled block. The app never reads `modelled` before a pass, and the test fails if a shipped area file carries `modelled` while the index says `not_passed`.
4. **Homes likely to be built in five years**: the stored run's five-year added homes. State, counties and districts read the workspace extract (the official cite, or the stored lever run), so the funnel matches the headline; municipalities read `likely_built` from their funnel file. Municipalities: "Shared from the county by homes that fit." (D-391).
5. **Five Lenses**: five lenses in order (Rules, Site, Market, Money, Builder), each green, yellow or red (read as clear, a partial barrier, a barrier) or `limited` with its named basis; Money and Builder on the fallback read "limited: does not test whether the building pays"; checks not used for the colour list their reason; county values in a municipal result are marked "county value"; the bottleneck sentence as stored.

Every figure, including those in notes (the second reading, the split-municipality count), carries its file and JSON Pointer on hover and in the panel's sources view (with the run id, SHA-256, draws and seed from the index). The generated documents (district report, memo, paper) read the same files with anchored figures (`app/lib/outputs/generate.ts` funnel lines), so R14 checks them; `tools/brief_check.py` quotes the index's `registration` (QUOTE_FIELDS) and the lens result's `/results/<policy>/settings/<key>/bottleneck/text` (by pointer), and `tests/app/f5-funnel.test.ts` runs R14 on fixture-generated documents.

## Words a bundle must never carry

No string in these bundles may contain "not available", "not yet available", "interim", "uncolored", "not assessed", "coming later", "not graded" or "not a model estimate" (the observed label is the app's own constant, the only allow-listed text), an en or em dash, or any word on the copy guide's banned list (`tools/rules/config.yaml` `banned_copy_patterns`, plus the three the app's own copy check adds in `tests/app/f5-funnel.test.ts`), even inside a longer word. The lens schema has no "interim, uncolored" or "not assessed" outcome at all (plan L3).

## What each lane needs to write (beyond the plan)

- **U/F:** `likely_built` in every area file (`basis: "run"` copied from the run for state, counties and districts; `shared_from_county_by_fits` for municipalities: the county's figure shared in proportion to the municipality's homes that fit, draw by draw, D-391; the app labels it "Shared from the county by homes that fit."). `split_municipalities` on district files. `county` on municipality files. The index's `areas.municipality` entries with each municipality's House and Senate districts (the funnel card lists a district's municipalities from them).
- **P:** the observed measure for every area, including districts (municipalities shared out by 2020 block housing units, counted whole in `places_with_any` where any part lies in the district), and the index's `observed` years and source. Write `modelled` only after a recorded pass.
- **L:** one file per area with `results.<policy>.settings.<key>`, `money_builder_basis` in the index, `not_used_reason` on every check with `used: false`, `basis_label` on every lens whose `basis` is not `full`.

## Until the bundles exist

Fold-in done for the funnel (D-395): with `funnel_geo` and `pencils` in `app/public`, the legacy funnel card (`FunnelLegacy.tsx`, the next-version Part A stack), `funnelStages` and `pencilsWhy` in `app/lib/results.ts`, the old helpers in `app/lib/funnel.ts` (`funnelFor`, `stages`, `judgmentFor`, `judgmentScope`) and the `next_funnel.json` load in `Workspace.tsx` are removed; `next_funnel.json` and its builder stay as a record. The legacy lens strip from `answers.json` (`lensItems`) stays while `lenses` is absent from the build, and goes when that bundle lands.

## Checking a bundle

```
node --import ./tests/model/no-network.ts --test tests/app/f5-funnel.test.ts
```

To see the app on the fixtures: build (`npm run build` in `app/`), copy `dist` to a scratch folder, copy `tests/app/fixtures/f5/bundles/pa/{funnel_geo,pencils,lenses}` into its `bundles/pa/`, and run `npx vite preview --outDir <that folder>`. The fixture is marked on screen as synthetic. The fixtures are rebuilt with `python3 tests/app/fixtures/f5/make_fixtures.py tests/app/fixtures/f5/bundles/pa`.
