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

## Note: what U5's failure means (diagnosis only, nothing changed; U5 stays a strict xfail until the coordinator rules)

Asked by the coordinator after D-391: a staffer would read "more unlocked lots than detached houses" as an error, so find what it means before any amendment. Figures below are from `outputs/funnel_geo/l0_draws.json` (the run's eligible-lot draws, 5,000) against the group D county file's ACS 2020-2024 B25024 detached homes, which equal the `acs_detached` the model itself reads in 67 of 67 counties.

**1. At the median, the lot base sits below ACS detached homes almost everywhere.** P50 of Unlocked lots (with every municipality reached, which is the lot base E_c) over ACS detached homes:

| County basis (eligibility.ts) | Counties | P50 ratio, median (min to max) | P50 above 1 | P90 ratio, median | P90 above ACS plus its 90% margin | P10 below ACS minus its margin |
|---|---|---|---|---|---|---|
| national estimate (ACS detached x validated error) | 62 | 0.945 (0.941 to 0.963) | 0 | 1.038 | 57 | |
| parcel count (parcels / k, no range) | 4 | 0.988 (0.842 to 1.044) | 1 | 0.988 | 1 | |
| rowhouse-dominant or dense core | 1 | 0.512 | 0 | 0.900 | 0 | |
| all | 67 | | **1 of 67** | | **58 of 67** | **65 of 67** |

The statewide base (P50 3,127,124) is 95% of ACS detached homes (3,287,467). So the P50 shown to staff is fewer lots than detached houses in 66 of 67 counties; only the upper end of the range goes above.

**2. What the base counts, by definition.** `model/src/eligibility.ts` counts "single-family detached lots on the ACS basis": the number of lots holding a single-family detached home, expressed in ACS-equivalent units so that rates measured per ACS home apply (D-042, D-046). Where a county's own parcel count is usable it is parcels coded as holding a detached single-family home (`validation/eligible_lots_truth.json` definitions: count queries on state or local land-use codes; vacant lots, condominium units and multi-unit parcels are not in those codes), divided by the validated ratio k (0.93 to 0.96 by class; parcels run a few percent below ACS detached homes, since ACS counts detached homes on farm and other non-residential parcels and one parcel can hold more than one home). Elsewhere it is ACS detached homes times exp(e), e drawn from the method's validated errors (D-046 hide-one-county errors, with E-119 state pooling: Pennsylvania's pooled shift -0.048, between-state variance 0.00175, and the class's within-state errors). Rowhouse-dominant and dense-core counties draw a wide factor range (D-042: ACS over-reports detached homes in rowhouse cities; Philadelphia parcels were 0.43 x ACS). Mobile homes are a separate B25024 category and are in neither count. D-057 adds only the locked-test discipline, not a change of definition.

**3. Is ACS B25024 detached homes the right comparison?** For the unit, yes: the base is defined on the ACS basis, and the model reads the same B25024 figure. For the bound, no: U5 tests the base's 80% range against ACS's **sampling** margin (median 2.5% of the estimate at county level), but the base does not carry ACS sampling error at all; its range is the **method** error of estimating a county's parcel count from ACS (typical 4 to 5%, 80% of counties within about -9% to +6% in D-042, wider in D-046's suburban test set). A range set by a method error of 4 to 7% will exceed a 2.5% sampling margin at its upper end in most counties, whatever the law does.

**4. Does the error term alone explain the P90 excess?** Yes. For the 62 national-estimate counties, P90 / ACS = exp(-0.048 + 90th percentile of (0.042 z + w)); the pooled normal term alone gives about +5.4% at its 90th percentile and the within-state errors (exp p90: rural 1.075, suburban 1.047) add to it, which against the -4.8% shift lands near the observed median P90 ratio of 1.038. The same terms put P10 below ACS minus its margin in 65 of 67 counties, so the range is roughly centred about 5% below ACS and wider than ACS's margin on both sides. The one parcel-count county above 1 at P50 (ratio 1.044, no range) is a measured count divided by k. Districts and municipality parts inherit the county's range, plus the drawn municipal shares.

**Recommendation** (reason from the definitions, not from U5's result): U5's second clause compares a method-error range with a sampling margin, so it cannot hold for a base defined as in D-042 and D-046, and it does not test what it was written to test (that the law-only count never exceeds the lots that exist). Replace it with: (a) P10 <= P50 <= P90 (unchanged); (b) Unlocked lots <= the lot base E_c in every draw and area (the count can never exceed the lots it is drawn from; U3 already proves the base is the run's own); (c) for each county, P50 of the base within the base method's own validated error band around ACS detached homes (exp of the pooled error's 10th and 90th percentiles). For staff, show the lots with the line "estimated from Census detached homes and county parcel records; the range reflects how well Census counts match parcel records (about 4% typical error)", so a range reaching above the Census count reads as uncertainty, not as more lots than houses. This is the coordinator's call; nothing is amended.

**Disclosure.** The table's parcel-count row includes Cumberland County (42041), which is on the F2 list given to this lane and is also one of D-042's validation counties (so outside the plan's F2 evidence rule). No county row for it was printed, but the top-ratio listing skipped the four F2 counties, and the skipped row showed that the one parcel-count county above 1 at P50 is an F2 county. That is a lot count (eligible lots), not a lot-room value; no lot-room or parcel lot-area value was read for any F2 county.

## U5 replaced (coordinator ruling, recorded in D-391)

U5 as written stays in the tests as a strict xfail (its failure is the record). Its replacement: **U5a** ranges ordered in every area (pass); **U5b** Unlocked lots never above the lot base in any draw or area, both readings (pass); **U5c** each county's P50 lot base within the base method's own validated band around ACS detached homes: reported, not gating (coordinator ruling): 2 of 67 outside, both parcel-count counties, where it tests the ACS method against measured counts rather than the funnel. The staff text "estimated from Census detached homes and county parcel records; the range reflects how well Census counts match parcel records (about 4% typical error)" is carried in each Unlocked `source` string, the only free text the area schema allows there. **Ask (app lane, routed by the coordinator):** add an optional `note` string to `lots_homes` in `app/schemas/funnel-geo-area.schema.json` (shown under the lots and homes figures); lane U/F will then move the text there from `source`.

## E-192 (F2) tooling

- `tools/f2_model_ranges.ts`: the model side (no parcel value), written to `validation/accuracy/e192/model_ranges.json`, for G-E and the scorer.
- `tools/f2_room_counts.py`: `codemap` (offline, from the metadata and the use field's value list), `score` (behind the shared scoring unlock; count-only queries), `dry-run` (G-F). `tools/f2_score.py`: the registered pass rule.
- Before the real dry run that precedes scoring: read each layer's use-field value list (one distinct-values query per layer through the guard, no counts) and the MN county-code list, run `codemap` for MN, and commit `validation/accuracy/e192/code_maps.json`; then set the registration's G-F `dry_run_commit` to the dry run's commit (the latest synthetic dry run ran on e9c4ba6d07ee34920609515e7d85169b9e6fd7ed).
- The registration lives on `f5/funnel-reg`; the dry run used its draft as a clone-only copy (dummy G-E readings, status REGISTERED only in the clone).

## Revision after independent review (D-391)

- **Official block = the model's official setting.** Setbacks "local rules" (g = 1), so Fits sits on the same lots as Likely built. The bills' 4 ft cap is the lever setting `f5_setbacks_bill_4ft_hb2186` / `_sb1346` (and `f5_setbacks_none_*`, `f5_adu_per_lot_2_*`, `f5_max_stories_{1,2,4}_hb2185`): their Unlocked and Fits are computed (`outputs/funnel_geo/grid.json`); a settings block is written for each once its stored lever run exists, since the block needs that run's Likely built.
- **Homes.** `homes` is homes added for every bill; `homes_gross` (HB 2185: including the existing house) is beside it. **Ask (app lane, routed by the coordinator):** add `homes_gross` (a trio) to `lots_homes` in `app/schemas/funnel-geo-area.schema.json`; it is the only field the bundle fails f5/build's schema on (17,658 occurrences, nothing else).
- **Likely built <= Fits added homes** is checked in every county draw. Forest County fails for HB 2185 (and, by P50, Forest County and Tionesta borough), labelled in their files: the published HB 2185 run applies the bill everywhere, while Unlocked and Fits apply section 602(d). **Integrator:** run HB 2185 with its 602(d) reach at freeze-5 (`--reach-population hb2185`, D.md), as the coordinator has ruled.
- **Ask (registration lane, routed by the coordinator):** record `enterprise.gisdata.mn.gov` and `services.nconemap.gov` in the guard's sources on the branch the scorer runs from (`pipeline/access_extra.yaml` hosts, as on `f5/funnel-reg`), so the scorer's pre-marker `source_access.check` passes; without them the scorer refuses to start.
- **Integrator, hazard add-on (freeze-5):** use the same partial-map flood share for Westmoreland (42129) that the funnel uses: its digital flood map covers about 2% of its land and its mapped-area SFHA share is 0.895, so the add-on now charges flood costs to about half its new buildings. Taking the share of the county's land (SFHA land over county land) is a published figure change; disclose it with the freeze-5 regeneration.
- **Integrator, eligibility dump:** write unrounded draws (parta/l0.ts rounds each draw to a whole lot, so the funnel's county quantiles can differ from the run's by 1 lot).

## E-192 G-G review revision (D-391)

- The funnel's ADU room is the share of lots at or above T_adu (room x S(T(setting)) / S(0.115 acre)); `tools/f2_model_ranges.ts` uses the same basis for E-192. HB 2185 stays at 0.115 acre. The published model's ADU uptake path is not changed.
- `node tools/f2_model_ranges.ts --dev` writes the development ranges for G-E (D-042/D-046 truth counties with bins) to `validation/accuracy/e192/dev_ranges.json` only.
- Count queries longer than 1,800 characters go as POST forms; retries, the query log and the per-request unlock check are in `tools/f2_room_counts.py`.

## Benchmark funnels: missing middle and transit-oriented density (D-391)

- **Missing middle** (`middle`): every municipality (statewide), lots zoned single-family only (the D-045 share), 2 to 6 homes per lot (assumptions/benchmarks.yaml), room at 0.115 acre, the sewer step over every block group, Fits homes by homesThatFit at 6 homes and the story setting (3 official). Likely built: the run's five-year added homes (workspace cites, run `current`); municipal parts shared by Fits added homes from the county draws of the run's ledger dump (scenario `middle`; equal to the current run's cites in 67 of 67 counties).
- **TOD** (`tod`): eligible single-family lots in station areas, each county part's station-area share from its 2020 blocks weighted by their tract's share of land within 0.5 mile of a major stop (model/src/tod.ts stationAreas, called as cli/run.ts calls it: rail without street-running stops, frequent bus stops, dense tracts excluded; station-area homes 865,140 statewide, equal to the run's). Room at 0.115 acre; sewer over block groups by station share; no single-family-only share (the upzoning applies near stations whatever the zone). Homes per lot: the benchmark names no height or unit count, so the form here is **4 stories with at most the model's mid-rise building per lot** (midrise_units_per_building, assumptions/hazards.yaml, drawn with the run's seed): a stated assumption, labelled.
- **Fees and parking** unlock no lots, so they have no funnel (the integrator rewords the workspace line).
- **Asks:**
  - App lane (schema, routed by the coordinator): allow `middle` and `tod` as keys under `bills` in `funnel-geo-area.schema.json` (today `bill_id` lists the four bills only) and `kind: "tod"` in the index's `bills` (today `adu` or `middle`). Until then these two blocks fail the schema; nothing else does except `homes_gross`.
  - Integrator: write the TOD county-year draws in the ledger dump (`cli/bill-package.ts` `LedgerDump.economy`, beside `middle`), so municipal TOD Likely built can be shared draw by draw like the others; until then each county quantile is shared by the part's share of Fits added homes at P50, labelled.
- **Disclosure:** TOD Likely built sits above the Fits homes on single-family lots in many dense House districts, because the benchmark adds homes over all station-area homes (row houses and apartments included) while the funnel counts single-family lots; each such area says so.

## After the freeze (candidates)

- Station-area parcel areas from a cleared parcel source, to replace census land per home in the TOD lot bins (D-391: the typical station lot holds about 15 homes at 4 stories, while the average used for the totals is about 26).

## Freeze-5, step 1 (D-405)

- Done by the integrator: HB 2185 runs on its 602(d) reading (`--reach-population hb2185`); the eligibility dump writes unrounded draws with the grid key; the run file lists each tier's excluded county parts (`excluded_places.reach_population.excluded_county_subdivisions_by_tier`); the ledger dump writes the TOD county-year draws (`tod/<county>/<year>`); Westmoreland's add-on takes the partial-map flood share.

## Lever settings (D-411, phase 1)

The funnel now holds, at the state, every county and every House and Senate district, one more setting for each stored lever run the workspace can show for a bill: its key is the run id (`app/lib/levers.ts` `f5SettingKey`; an ADU run that holds the all-types block and is shown on its detached ADU benchmark, "Kinds of ADU counted: detached only", is a result of its own, keyed `<run>__detached`). Which runs a bill can show comes from the app's own resolver (`app/scripts/funnel-lever-plan.ts` writes `outputs/funnel_geo/lever_plan.json`), so the funnel, the lenses and the figures are built for the same settings. A picked municipality reads official settings, as the lens bundle does at municipal level, and the funnel card says so in one line.

`pipeline/funnel_levers.py` builds each setting with `pipeline/funnel_geo.py` at the run's own settings and checks it against the run first; a failed check stops the build, and no setting is written on a reading the run does not make:

| Group | Levers | Unlocked and Fits | Check against the run |
| --- | --- | --- | --- |
| A | the deadline, owner occupancy, a hearing and its approval odds, design review and its cost, parking, the kinds of ADU counted, the smallest ADU allowed | the official ones: these levers move how many projects go ahead and what they cost, not which lots a bill unlocks or whether the homes fit. The smallest ADU allowed changes cost in the model, not lots: the funnel's room test uses the lot-fit footprint (`f4_adu_footprint_sqft`), as the run's own lot-room draws do | the run's eligible-lot and lot-room draws are identical to the official run's, county by county and draw by draw |
| B | ADUs per lot, ADU setbacks, stories | the funnel's own settings (its GRID) | eligible lots identical; lot room official's, or for setbacks official's times the setback factor (`model/src/lotFit.ts`, capped at 1) to the dump's five decimals |
| B | Philadelphia and Pittsburgh covered or not | both ADU bills read HB 2186's reach rows (covered) or SB 1346's (not covered) | the run's excluded places are exactly the municipalities on which the two readings differ |

Likely built, every setting: the county five-year draws come from the run's own dump (`outputs/levers/<run>/scenario_draws_42/<scenario>.f32`), checked against the lever file's county cites (P10, P50 and P90 within one home; the dump is Float32); the state and district figures cite the lever file's blocks for the run, as the workspace's results do. Each check is recorded in `outputs/funnel_geo/lever_checks.json`.

The area files that hold lever settings are packed losslessly (format `f5-funnel-geo-2`, `app/scripts/pack-funnel.ts`, read by `app/lib/funnelPacked.ts`): official settings stay plain, so every document anchor resolves in the file; each lever setting is a table of distinct strings, object shapes and objects, with its run name and run id written as `{run}` and `{run_id}`. The packer decodes every file again before writing, and `tests/app/funnel-format.test.ts` checks that every shipped file decodes to the plain document recorded in `app/scripts/funnel-packed-record.json`. `tests/app/f5-lever-settings.test.ts` checks, for every setting the workspace can show and every area above the municipality, that the figures, the funnel and the lenses read the same run.

Rebuild: `node app/scripts/funnel-lever-plan.ts`, then `uv run --frozen python -m pipeline.funnel_levers --phase 1`, then `node app/scripts/pack-funnel.ts`.

## Lever settings, phase 2 (D-413)

Every lever setting the workspace can show for a bill now has its own funnel at the state, counties and districts; none falls back to official (`tests/app/f5-lever-settings.test.ts` requires it). The levers that move reach, homes per lot or transit stops (group C) are laid over the funnel's inputs as the run reads them, and each is checked against what the run records and against the model's own code before it is used (`tools/f5_lever_reach.ts` calls `model/src/exclusions.ts` as `cli/run.ts` does, on the same frozen census tables, seed and town tracker); a mismatch stops that setting and nothing is written:

| Lever | What the funnel takes from the run | Checks |
| --- | --- | --- |
| Only towns above a population (5,000, 10,000, 20,000) | the county parts the run leaves out (`excluded_places.reach_population.excluded_county_subdivisions`), whole municipalities | the model's `reachExclusions` gives the same list; each county's share of single-family lots reached equals the run's record |
| HB 2185 in every municipality (the what-if off its section 602(d) tiers) | every municipality the law reaches, at the run's homes per lot | as above (no part left out) |
| Towns opting out (with or without the floor clause, three seeded choices) | the opted-out municipalities keep the floor share of the reform (0 without the floor) | the model's `optOutExclusions`, with the run's selection stream, gives the same municipalities in the same order and the same opted-out share; county reach equals the record; on HB 2185's tiers, each tier's excluded county parts equal the funnel's |
| Missing-middle homes per lot | the run's homes per lot (the lot-fit table now holds 5 homes as well; the other entries are unchanged) | the run's setting |
| Transit radius and stops | `model/src/tod.ts` `stationAreas` at the run's radius, with the run's bus table (`frequent_bus_stops_h<h>`, or none for rail only) | each county's station-area homes equal the run's (`scenario_draws_42/index.json`) |

A municipality left out by the run has no Unlocked lots for that bill; an opted-out one under the floor clause keeps the floor share, and the area's reach reads reached where any of its towns keeps a share. HB 2185's sewer step and the benchmark's are weighted by the block groups the run's reach keeps. Each setting is computed in a spawned worker (`--jobs`), and the parent lays the same overlay again, so every check runs twice and must agree.
