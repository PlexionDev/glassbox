# F5 wiring note, group B: single_stair (D-379)

Lever entry: `levers/f4/levers_f4.yaml` `single_stair`; design: `docs/F4-LEVER-DESIGN.md` Section 4.6. Branch `f5/lever-B`, cut from `origin/f5/build` at a6e01dda.

## What group B built

- `model/src/singleStair.ts`: three Pennsylvania what-if rows in `SINGLE_STAIR_VARIANTS`: `pa_whatif_4`, `pa_whatif_5`, `pa_whatif_6` (coverage `statewide`, `noncombustibleOnly: false`, `register: []` because Pennsylvania has no single-stair bill in the library). Same mechanism and parameters as the six statute rows; no new mechanism.
- New exports (all re-exported through `model/index.ts` by its existing `export *`, so `model/index.ts` is not edited):
  - `type SingleStairStatuteVariant`, `type SingleStairPaVariant` (`SingleStairVariant` is now their union).
  - `SINGLE_STAIR_STATUTE_VARIANTS`: the six statute rows in published order.
  - `type SingleStairLeverSetting = "off" | 4 | 5 | 6`, `SINGLE_STAIR_LEVER_SETTINGS`, `SINGLE_STAIR_LEVER_OFFICIAL` (`"off"`).
  - `singleStairLeverVariant(setting)`: `"off"` returns `null` (official: run nothing), 4, 5, 6 return the Pennsylvania row.
  - `SINGLE_STAIR_LEVER_DISCLOSURE`: the register's disclosure text, verbatim (tested against the register). Bias: unknown.
- `runSingleStair` is unchanged except the notes line, which says `register none (what-if, no statute)` when a row has no register id (the six statute rows' notes are byte-identical).
- `assumptions/levers/single_stair.yaml` is not changed (the lever's input is that file as it stands, per the register), so its bytes, and the run ID contribution at `cli/run.ts` line 3041, are unchanged.

## Exact call

```ts
import { runSingleStair, singleStairLeverVariant, SINGLE_STAIR_VARIANTS, SINGLE_STAIR_LEVER_DISCLOSURE } from "./model/index.ts";
const variant = singleStairLeverVariant(setting);           // null for "off": no run, no block, no flag
if (variant) {
  // sp: production draws plus assumptions/levers/single_stair.yaml, exactly as runSingleStairLever builds it today (cli/run.ts 2035)
  const r = runSingleStair({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, variant, years, draws, params: sp });
  r.costChannel;      // the headline (D-126): channel A, the stair-and-corridor saving
  r.smallLotChannel;  // possible_additional_effect, "possible additional effect, evidence limited"; never added to the headline
}
```

## Flags and defaults

- CLI: the existing flag works unchanged, because `cli/run.ts` line 571 validates against `Object.keys(SINGLE_STAIR_VARIANTS)`: `--single-stair pa_whatif_4|pa_whatif_5|pa_whatif_6`. Default: no flag (setting `"off"`, official).
- Lever grid (`app/scripts/lever-grid.ts`) and `app/lib/levers.ts`: settings `off`, 4, 5, 6; discrete, one full run per setting, no straight line between runs (register `emulator`). `off` is the existing run with no `--single-stair` flag. State: Pennsylvania (42) only; the rows are what-if rows with no statute.

## Integrator changes required in `cli/run.ts` (integrator-owned; not edited here)

1. **Keep published runs identical:** lines 2054 and 2060 iterate `Object.keys(SINGLE_STAIR_VARIANTS)` for `others` and the `mt_sb213_not_below_*` ordering checks. Replace both with `SINGLE_STAIR_STATUTE_VARIANTS`, otherwise every existing `--single-stair` run gains three `other_variants` rows and three plausibility keys. (Whether a Pennsylvania run lists the statute rows as its other variants is the integrator's call; the statute runs must not list the Pennsylvania rows.)
2. **Empty register:** lines 3418 to 3420 read `register[0]!.slice(0, 2)`, which throws for the Pennsylvania rows. For `register.length === 0`, set `what_if` to `SINGLE_STAIR_LEVER_DISCLOSURE`; `register_ids` becomes `[]`.
3. **Lever direction check (register):** on a Pennsylvania run, also run the other two Pennsylvania rows on the same draws and record `channel_a_4_le_5_le_6`: `costChannel.countyYearDraws` at 4 ≤ 5 ≤ 6 in every county, year and draw (tolerance 1e-9).
4. The `lower` check at line 2043 (story limit minus one) works for the new rows: `pa_whatif_4` minus one is three stories, which gives zero homes (tested).
5. Interaction with max_stories (group F): the second-stair cost in `storyCostFactor` is skipped at a height h when the single_stair setting is not `"off"` and `SINGLE_STAIR_VARIANTS[singleStairLeverVariant(setting)!].maxStories >= h`.

## Published runs that must stay identical in value at the official setting

- `off` adds no flag and calls nothing in this module, so every run without `--single-stair` is untouched: workspace and answer bundles for every state, district figures, every `combos.json` cite, law-package pins and goldens.
- Published runs that do use the module (statute rows, identical in value; tested with pinned output hashes from the pre-lever code):
  - `app/public/bundles/nh/answers.json`: the `--single-stair nh_sb282` run (its `single_stair_scenario` block, `other_variants` and `plausibility_checks_by_draw` included, once item 1 above is done).
  - `outputs/tests/bundle_repro/33-sb282/run_33.json`.
- Run IDs and the model code hash change (D-373 ruling C1); values do not.

## Full-run checks the integrator must run (no full published runs were made here)

1. `node cli/run.ts --state 33 --single-stair nh_sb282` (with the NH bundle's other flags as recorded in its `command`): `single_stair_scenario` equal in value to the published NH bundle block, `other_variants` listing the same six-minus-one statute rows.
2. `node cli/run.ts --state 42` with no flag: every published Pennsylvania figure identical in value; no `single_stair_scenario` block.
3. `node cli/run.ts --state 42 --single-stair pa_whatif_4`, `pa_whatif_5`, `pa_whatif_6` (same seed and draws): channel A at 4 ≤ 5 ≤ 6 in every county and draw; `five_year_total` taken from `costChannel` only; `possible_additional_effect` present and not added; `pa_whatif_6` equal to the `mt_sb213` what-if on the same Pennsylvania draws, and `pa_whatif_4` equal to `nh_sb282` (same terms); counties sum to the state; P10 ≤ P50 ≤ P90; output ≥ 0.
4. Other scenarios unchanged: every other scenario block in a `--single-stair pa_whatif_*` run equals the no-flag run.
5. `combos.json` unchanged at the official setting; `make test` and the Rules Gate.

## Tests added (`tests/model/single-stair-lever.test.ts`)

Settings and disclosure match the register; `off` returns no row and a three-story limit gives zero homes everywhere; the Pennsylvania rows are statewide with no statute id; the six statute rows' terms (SHA-256 pinned) and full outputs (SHA-256 of every county, year and draw, pinned from the pre-lever code) are unchanged; the Pennsylvania rows equal the statewide statute rows with the same story limit; channel A at 4 ≤ 5 ≤ 6 in every county, year and draw (strictly 6 above 4); channel A unchanged by the small-lot gain and below the total; channel A never above the small-apartment flow times the uplift, never negative.
