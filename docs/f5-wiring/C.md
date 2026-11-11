# F5 wiring note, group C: min_lot_size (D-380)

For the integrator (owner of `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts`, `model/src/benchmarks.ts`). Spec: `docs/F4-LEVER-DESIGN.md` 4.4 and `levers/f4/levers_f4.yaml` (`min_lot_size`), D-373. Group C changed only `model/src/lotSizeCap.ts`, `assumptions/levers/lot_size_caps.yaml` (header comment only; no parameter, value or version changed) and added `tests/model/min-lot-size-f4.test.ts`.

## What group C built

- Three Pennsylvania what-if rows in `LOT_SIZE_CAP_VARIANTS`: `pa_cap_3000`, `pa_cap_5000`, `pa_cap_10000`. Each puts its cap in both channels (lot splits and new subdivisions) with coverage `sewered` (the `lsc_sewered_share_*` parameters, as the Kansas row), the split threshold at twice the cap (`lsc_share_ge_6000|10000|20000_*`), the existing `lsc_binding_share` on splits, no size condition, and an empty statute register list. No new parameter, mechanism or input.
- `MinLotSizeSetting` (`"none" | 3000 | 5000 | 10000`) and `minLotSizeVariant(setting)`: `"none"` returns `null` (official, current law: nothing runs); each cap returns its row.
- `MIN_LOT_SIZE_LEVER`: settings and official value (equal to the register), the six Houston overlay parameter ids, the five split-prior ids (`lsc_sim_weight_value`, `lsc_sim_weight_density`, `lsc_sim_weight_land`, `lsc_sim_bandwidth`, `lsc_split_rate_z`), the disclosure text, bias (`over`) and bias reason, and the comparison text ("None available: Houston is the mechanism's tuning case, so a comparison with it would be circular."). All equal the register's text (tested).

All are exported through `model/index.ts` already (`export * from "./src/lotSizeCap.ts"`); no change to `model/index.ts` is needed.

## Exact call

The rows run through the existing path, unchanged:

```ts
const variant = minLotSizeVariant(setting);          // null for "none": do not run the lever at all
if (variant) runLotSizeCap({ counties, baselineCountyYear, variant, years, draws, params, treasury10y,
  placeShare, feesPerHome, splitPrior, rateShift, costFactor, premiumShift });   // as cli/run.ts runLotSizeCapLever does today
```

`params` are the production draws plus `assumptions/levers/lot_size_caps.yaml` drawn with the run's seed, exactly as `runLotSizeCapLever` builds `lp` now. `placeShare` is not read by the Pennsylvania rows (no `covered_places` tier).

## Flags and defaults

- `cli/run.ts` already accepts every key of `LOT_SIZE_CAP_VARIANTS`, so `--lot-size-cap pa_cap_3000|pa_cap_5000|pa_cap_10000` runs today with no CLI edit. Default: flag absent (setting `"none"`).
- Lever grid: one full run per cap (discrete; register `emulator: "Discrete: one full run per cap."`), state 42, no straight-line fill between caps. Setting `"none"` maps to the existing published run, not to a new run.
- `app/lib/levers.ts`: `min_lot_size` moves from "coming later" to live with values `none` (official), 3000, 5000, 10000 sq ft; show `MIN_LOT_SIZE_LEVER.disclosure` in full (it names the five split-prior parameters; the register's input source names all six Houston overlay parameters, also in `MIN_LOT_SIZE_LEVER.houstonOverlayParameters`), bias `over`, and the comparison text. No published comparison exists, so no "disagrees with published evidence" label can apply.

## Integrator edits needed in `cli/run.ts` (so published runs stay identical)

1. **`other_variants` list.** `runLotSizeCapLever` builds `others` from every key of `LOT_SIZE_CAP_VARIANTS`. Without a filter, `pa_levers.json` (`--lot-size-cap tx_sb15`) and `lever_pins_42.json` would gain three new `other_variants` rows on regeneration. Restrict it to the statute rows, for example `.filter((x) => LOT_SIZE_CAP_VARIANTS[x].register.length > 0)`, so the list stays `me_ld1829`, `ks_sb418`, `id_s1352` and every existing value is unchanged.
2. **`what_if` text** in `lot_size_cap_scenario` says Texas, Maine, Kansas and Idaho law; for a `pa_cap_*` run use the disclosure instead ("No Pennsylvania bill sets a lot-size cap; the setting is a what-if. ...") and an empty `register_ids`.
3. **`smaller_cap_not_lower` check** (halved subdivision caps) works unchanged for the Pennsylvania rows.
4. Optionally `tools/judge_sweep.py` keeps its four statute variants; nothing there needs the new rows.

## Published runs that must stay identical in value

At setting `"none"` nothing runs, so every published figure is unchanged. In particular, after the integrator's edits and a rerun:

- `docs/generated/runs/pa_levers.json`: `/lot_size_cap_scenario` (tx_sb15) and its `other_variants` (me_ld1829, ks_sb418, id_s1352) identical in value, with no added rows.
- `docs/generated/runs/lever_pins_42.json` (`--lot-size-cap tx_sb15`).
- `outputs/app-runs/ks-sb418` (`--lot-size-cap ks_sb418 --approval-clock ks_sb418`) and the Kansas state panel built from it (`app/scripts/build-state-panels.ts`).
- `docs/generated/runs/pa_lenses.json` and `nh_lenses.json` (`min_lot_size_caps` lens rows), `docs/generated/pa-lever-lot-size-cap/` brief, and every other run, bundle and `combos.json` cite (none reads the new rows).

The four statute rows' terms and results are pinned in `tests/model/min-lot-size-f4.test.ts` against values recorded from the code before this change.

## Full-run checks for the integrator (wave 2)

1. `"none"`: no lever run; every published figure identical in value (compare against the freeze-3.3 files as the D-377 regeneration does).
2. Smaller cap never gives fewer homes. **Read this before writing the check.** The lot-share parameters `lsc_share_ge_6000|10000|20000_*` are drawn independently (one random stream per parameter id, `model/src/params.ts drawParameters`), so in a full run a single draw can have more lots of at least 10,000 sq ft than of at least 6,000 sq ft. On a synthetic county with the lever file's real distributions (2,000 draws, seed 42; not a Pennsylvania result) the 3,000 cap gave fewer total homes than the 5,000 cap in up to 0.2% of draws and the 5,000 cap fewer than the 10,000 cap in up to 0.9% (split channel alone up to 1.7% and 7.9%). The function-level check (nested shares, every county, year, draw and channel) passes. In full runs, check the state and every county at P10, P50 and P90 (for every density class the smaller cap's share distribution has a higher minimum, mode and maximum than the larger cap's, so these quantiles are expected to keep the order; a failure is reported, never re-tuned), not draw by draw; a draw-by-draw check would need the three shares drawn from one shared quantile, a model change outside this spec (see D-380).
3. Splits never exceed the lots at least twice the cap: `eligible_lots_for_splits` at most `sfDetached x lsc_share_ge_(2 x cap)` summed over counties, and the split homes over the five years at most those lots times (homes per split lot minus one).
4. Homes per split lot within 2 to 4 (`roundHomes`, `MAX_HOMES = 4`).
5. Binding share 0 gives zero split homes (pin `lsc_binding_share` to 0). The subdivision channel has no binding share in the existing mechanism, so the total at binding share 0 equals the subdivision channel alone (D-380).
6. Same seed gives identical results; P10 <= P50 <= P90; counties sum to the state; outputs >= 0 (the existing `non_negative` and `m2_direction` checks cover the new rows).
7. `combos.json` unchanged at official settings; other scenarios in a `pa_cap_*` run identical to the run without the flag.
