# F5 wiring note, group F: setbacks and max_stories (D-382)

For the integrator, who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`. Group F built the functions, the parameter file, the bins and the tests; nothing below is wired yet. Spec: `docs/F4-LEVER-DESIGN.md` 4.3 and 4.5, `levers/f4/levers_f4.yaml` (D-373).

## What group F handed over

| File | What |
| --- | --- |
| `model/src/lotFit.ts` (new) | `storyCostShare`, `storyCostShareDraws` and `homesPerProject` (coordinator rulings F1, F2), `twoPieceUniform` and `drawLotFitParameters` (D-384 draws, local until `rng.ts` has the type), `shareAtLeast`, `smallestLotForAdu` (T), `setbackRoomFactor` and `setbackRoomFactorDraws` (g), `homesOnLot`, `homesThatFit` (f), `storiesFactor` and `storiesFactorDraws` (f(setting) / f(official)), `storyCostFactor`, `geometryAt`, `buildingFitAt`, `binsForClass`, `SETBACK_SETTINGS`, `OFFICIAL_SETBACKS`, `STORY_SETTINGS`, `OFFICIAL_STORIES` |
| `model/src/eligibility.ts` | `roomShareWithSetbacks(room, g)`: room x g capped at 1, a new array; at g = 1 every draw is returned unchanged |
| `assumptions/levers/lot_fit.yaml` (new) | the register's 13 `f4_` inputs (ranged ones as `two_piece_uniform: {low, high}` beside a fixed distribution) and 15 fixed `lf_bin_share_<class>_<bin>` values; read only with these levers |
| `pipeline/lot_size_cap_bins.py`, `validation/lot_size_cap_bins.json` | new thresholds 4,000, 5,000, 6,500, 8,000 and 12,000 sq ft and `bin_shares_mean` per class; the 6,000, 10,000 and 20,000 values are unchanged (tested) |

## 1. Exports (`model/index.ts`)

```ts
export * from "./src/lotFit.ts";
```

`roomShareWithSetbacks` is already exported through `./src/eligibility.ts` once `model/index.ts` exports that file as today. No lotFit.ts export name is exported by any other `model/src` file on this branch (checked); check again after other groups merge, and export the lotFit names explicitly if one collides.

## 2. Flags (`cli/run.ts`)

| Flag | Values | Default (official) |
| --- | --- | --- |
| `--setbacks` | `local`, `bill-4ft`, `none` mapping to `"local rules"`, `"4 ft side and rear for ADUs (HB 2186, SB 1346)"`, `"no side or rear setback for the ADU"` | `local` |
| `--max-stories` | `1`, `2`, `3`, `4` | `3` |

Rules, as for the other lever files:
- `const LF_PARAMS = "assumptions/levers/lot_fit.yaml";` loaded, validated (`validateAssumptions`) and drawn only when either flag is given at a non-official value. With both flags at official, the file is not read and the run ID is unchanged apart from the code hash.
- When it is read: `runId.update(readFileSync(LF_PARAMS))` and `runId.update(readFileSync("validation/lot_size_cap_bins.json"))`.
- Draw with `drawLotFitParameters(lotFitFile, D, seed)` (lotFit.ts), **not** `drawParameters`: the ranged inputs are D-384 two-piece uniforms written as `two_piece_uniform: {low, high}` beside a fixed distribution, which `drawParameters` would hold at the central value. It uses the same per-id streams as `drawParameters` (seed XOR the id's hash), so adding these ids moves no other parameter's draws.
- **Unify with group H:** once `model/src/rng.ts` carries the two-piece uniform type (group H), rewrite each `two_piece_uniform` entry in `lot_fit.yaml` as that distribution type, replace `twoPieceUniform` and `drawLotFitParameters` with the shared sampler and `drawParameters`, keep the test `D-384 draws` in `tests/model/lot-fit.test.ts` (half the mass on each side of the central value) and regenerate `validation/input_medians.json` and the documents it feeds once (they list only non-fixed distributions, so the new inputs appear only then).
- `--max-stories 4` also needs `ss_cost_saving_share` from `assumptions/levers/single_stair.yaml` (not repeated in `lot_fit.yaml`); draw it with the same `drawParameters` call and seed so it equals the single-stair run's draws.
- Neither flag with `--place` or `--as-of` (county and state results only), as `--single-stair`.

## 3. setbacks: where g is applied

After `eligibility` is built (today `cli/run.ts` near line 1356, where `c.roomShareDraws = e.roomShare`), for ADU runs only:

```ts
const setting = SETBACK_FLAG[values.setbacks ?? "local"]; // "local rules" when absent
const gByClass = new Map((["rural", "suburban", "urban"] as const).map((k) => [k, setbackRoomFactorDraws(lf, k, setting, D)]));
const aduContexts = setting === OFFICIAL_SETBACKS ? contexts
  : contexts.map((c) => ({ ...c, roomShareDraws: c.roomShareDraws && roomShareWithSetbacks(c.roomShareDraws, gByClass.get(c.densityClass!)!) }));
```

- Pass `aduContexts` as `counties` to every ADU run: the `adu` benchmark (line 1689), the ADU type runs (line 2076), the HB 2186 and SB 1346 bill runs and the bill-package ledger (`cli/bill-package.ts` reads `c.roomShareDraws`).
- Never pass it to `aduRef` (`aduRef.roomShare`, California's reference room share, stays as it is in every setting), never to the California calibration rows (`aduCalibration`), and never to the missing-middle, TOD, parking or fee runs: T is the house-plus-ADU lot, so other scenarios stay unchanged.
- g is applied to every county's room share draws, modelled or parcel-measured: both are the share of lots with room, and g is a ratio of shares, not a refit.
- Sensitivity on the within-bin shape (register input `f4_within_bin_shape`): `setbackRoomFactorDraws(lf, k, setting, D, "uniform")`.

## 4. max_stories: where f and storyCostFactor are applied (`runMissingMiddleBenchmark`)

Add two optional arguments to `runMissingMiddleBenchmark` so the official call is unchanged:

```ts
/** D-382: f(setting) / f(official) per county and draw (lotFit.ts storiesFactorDraws); absent = 1. */
storiesFactor?: Float64Array[];
/** D-382: hard-cost factor of the taller form per draw (lotFit.ts storyCostFactor, share 1); absent = 1. */
storyCostFactor?: Float64Array;
```

In the caller:

```ts
const stories = Number(values["max-stories"] ?? OFFICIAL_STORIES);
const units = get(q, "mm_units_per_project");
const u = (d: number) => Math.min(maxUnits, Math.max(minUnits, Math.round(units[d]!)));
const homesPerLot = Float64Array.from({ length: D }, (_, d) => u(d));
const storiesFactor = stories === OFFICIAL_STORIES ? undefined
  : contexts.map((c) => storiesFactorDraws(lf, c.densityClass!, stories, homesPerLot, D));
const premium = get(lf, "f4_cost_premium_above_3_stories") /* lf = drawLotFitParameters(lotFitFile, D, seed) */, stair = get(q, "ss_cost_saving_share");
const singleStairStories = /* the PA single_stair lever setting in stories, or null when off */ null;
// The taller form carries the full premium and stair (share 1); chooseStoryForm (below) keeps it only where it is the
// better form. storyCostShareDraws is reported (share of projects using the extra height), not applied to cost.
const storyCost = stories <= OFFICIAL_STORIES ? undefined
  : Float64Array.from({ length: D }, (_, d) => storyCostFactor(stories, singleStairStories, premium[d]!, stair[d]!, 1));
const storyShareReported = stories <= OFFICIAL_STORIES ? undefined
  : contexts.map((c) => storyCostShareDraws(lf, c.densityClass!, stories, homesPerLot, D));
```

Inside `runMissingMiddleBenchmark`, county `ci`, draw `d`:

1. **Two forms, the better one taken (coordinator ruling: a height permission never lowers homes).** For county `ci`, draw `d`:
   - 3-story form: `pOff` = today's `pCounty` (official cost, `k = 1`), `uOff = u`.
   - Setting form: `yC` with the hard-cost scaler times `args.storyCostFactor?.[d] ?? 1` (the full premium and stair), so the third argument of the county `yieldOf` call (today line 700) becomes `(c.costScaler / refScaler) * (c.hazard?.costMultiplier.middle[d] ?? 1) * storyCost`; `pSet` from it as today; `uSet = homesPerProject(u, k, args.maxUnits)` = `min(u * k, maxUnits)` with `k = args.storiesFactor?.[ci]?.[d] ?? 1` (ruling F2).
   - `const form = chooseStoryForm(stories, { pencil: pOff, homesPerProject: uOff }, { pencil: pSet, homesPerProject: uSet })`: above 3 stories the higher share that pencils with that form's homes per project (a tie goes to the taller form); at 3 stories or fewer the setting's own form (a lower limit is a restriction, not an option).
   - Use `form.pencil` as `pPencil` and `uEff = form.homesPerProject` below. Do not apply the cost factor to `yRef` (Portland's own buildings sit under Portland's own rules), and do not touch `proforma.ts` (group E's file). Report `storyShareReported` (the lot-weighted share of projects using the extra height) and the share of county draws where `form.usesHeight`.
2. **Homes per project.** With `uEff` from step 1. Keep `uptake = rate / 1000 / u / anchor` (projects per lot do not change) and the pro forma at `u` homes. Use `netNewUnits: Math.max(0, uEff - 1)` in `adoptionIncrement`, and `uEff` in place of `u` in the two gross totals (`grossCountyTotal` and `grossNetSubCountyTotal`, guarded by `uEff > 1`). With `k = 1` every expression is the one in use today, so the official run is identical in value.

The `single_stair` setting skips the second stair only when it allows at least that many stories with one stair (`storyCostFactor(4, 4, ...)` charges the premium alone).

**Cost basis (open question (ii)).** `ss_cost_saving_share` is Pew's share of construction cost. `singleStair.ts` (`singleStairEffect`, line 119) has no explicit hard cost, so it turns the share into a cut in total development cost as saving x (1 minus land share), soft costs scaling with construction. Here the share multiplies the pro forma's hard (construction) cost directly; `proForma` then adds soft cost as a share of hard cost and keeps land, parking and fees separate. Both treat the stair as a share of construction cost with soft costs scaling; they differ only in that singleStair.ts stands in for every non-construction cost by the land share, while the missing-middle pro forma has land, parking and fees as separate lines, so applying it to hard cost is the same basis, not a second one.

## 5. Published runs that must stay identical in value

With both flags absent or official (`--setbacks local`, `--max-stories 3`): every workspace and answer bundle, every district figure, every `combos.json` cite, the HB 2186, SB 1346 and HB 2185 runs (HB 2185's market-parking run included), the ADU, missing-middle, TOD, parking and fee benchmarks, the place runs and the as-of runs. Run IDs and the model code hash change; values do not. This holds by construction (`setting === OFFICIAL_SETBACKS` passes `contexts` itself; `storiesFactor` and `storyCostFactor` are absent) and must be shown by a full run, below.

## 6. Full-run checks (integrator, after wiring; no published run is made by group F)

1. Official: a Pennsylvania run with no flags and one with `--setbacks local --max-stories 3`: every scenario's county and state P10, P50 and P90 equal the published freeze-3.3 values, and `combos.json` cites are unchanged.
2. Setbacks, one full run per setting: ADU and ADU-bill homes satisfy local <= bill-4ft <= none in every county and draw; missing-middle, TOD, parking and fee results identical to the official run; California's reference room share printed in the run equal in all three; no county's room share x g above 1.
3. Max stories, one full run per setting (1, 2, 3, 4): ADU, TOD, parking and fee results identical to the official run; the 3-story run identical to the published one; homes per project min(u x k, maxUnits) never above maxUnits and non-decreasing 1 <= 2 <= 3 <= 4 in every county and draw; **missing-middle homes non-decreasing in stories (mandatory)** in every county and draw, 1 <= 2 <= 3 <= 4; the taller form's storyCostFactor equal to 1 + premium + stair with single_stair off and 1 + premium with single_stair at 4 or more; the reported share s in [0, 1] and 0 at 3 stories or fewer. The non-decreasing check holds by construction (chooseStoryForm; function-level test in tests/model/lot-fit.test.ts); a failure in the full run means the wiring departs from section 4 and is a failed check (D-370 rule 6), not a reason to tune.
4. Common checks: same seed gives identical results; P10 <= P50 <= P90; counties and districts sum to the state; outputs >= 0.
5. Labels: the on-screen "assumption-driven: shows direction, not size" label beside both levers' results (register M11), and the disclosure texts of 4.3 and 4.5.

## 7. Grid rows (`app/scripts/lever-grid.ts`, `app/lib/levers.ts`)

Discrete levers: one stored full run per setting, no straight line between them (register emulator rule). setbacks: 3 runs; max_stories: 4 runs.

## 8. Building rear setback (coordinator ruling)

The 2 to 6 home building's buildable rectangle (footprint = min(coverage x lot, the rectangle inside the front setback, both side setbacks and the rear setback)) uses its own input, `f4_local_principal_rear_setback_ft` (assumed, 25 ft, 15 to 35 ft), never the ADU's `f4_local_rear_setback_ft`. No bill setting changes these, so f does not move with the setbacks lever.

## 9. Records left for the integrator

- `validation/input_medians.json` and the documents that cite it by position are unchanged on this branch; regenerate once after all groups merge (section 2).
- The law package's model pin fails on this branch by design; the f5/build merge step re-pins.
- `validation/vintage_register.json` registers the 28 `lot_fit.yaml` parameters; other groups' branches add theirs to the same file, so expect a merge conflict there and regenerate it (`tools/vintage_register.py`).
