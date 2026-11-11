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

## Integrator edit 0 (coordinator rulings, D-380): lot shares nested within each density class

The nine lot-size shares (`lsc_share_ge_6000|10000|20000_*`) are nested quantities within a density class. `cli/run.ts` draws them through `drawParameters`, one independent stream each, so a draw can give more lots of at least 10,000 sq ft than of at least 6,000. Replace those nine draws with `drawNestedLotShares` (exported from `model/src/lotSizeCap.ts`): within each class one shared uniform per draw on the class's own stream (`LOT_SHARE_STREAM` + `_rural`, `_suburban`, `_urban`), each share from its own distribution's inverse CDF; the classes stay independent. In `runLotSizeCapLever`, change

```ts
const lp: Draws = applyPins(new Map([...params, ...drawParameters([lscFile!], lscFile!.parameters.map((q) => q.id), draws, seed)]));
```

to

```ts
const lp: Draws = applyPins(new Map([...params, ...drawParameters([lscFile!], lscFile!.parameters.map((q) => q.id), draws, seed), ...drawNestedLotShares(lscFile!, draws, seed)]));
```

and add `drawNestedLotShares` to the `model/index.ts` import list in `cli/run.ts`. No other code draws these parameters in a run (`rg lscFile cli/run.ts`).

**Pins are refused if they break the nesting.** `runLotSizeCap` now calls `assertNestedLotShares(params)` and throws ("lot shares not nested for <class> counties in draw d ...") when, in any draw, a class's share at a higher threshold exceeds its share at a lower one. A `--pin` of one lot share (for example the 10,000 share at its maximum) is refused unless the pinned value keeps share(6,000) >= share(10,000) >= share(20,000) in every draw; a tornado or grid that pins a lot share must pin the class's three shares together at one quantile. **Until edit 0 is wired, any `--lot-size-cap` run whose row has a split tier (me_ld1829, ks_sb418, pa_cap_*) throws**, because the old independent streams break the nesting in some draws; tx_sb15 and id_s1352 runs too, since the check reads all nine shares. Wire edit 0 before any lot-size run.

The lever file is now `lever-lot-size-caps-v4`, so every lot-size run's `assumptions_versions` shows the change.

## Published runs: identical in value, or moved by edit 0

At setting `"none"` nothing new runs. Edits 1 and 2 change no published value. Edit 0 moves the statute rows that read the lot shares (scratch reruns at the default draws; "before" reproduced the published files):

| Published figure | Before (P10 / P50 / P90) | After |
| --- | --- | --- |
| `pa_levers.json` `/lot_size_cap_scenario/other_variants` me_ld1829 | 349 / 1,199 / 6,298 | 349 / 1,197 / 6,399 |
| `pa_levers.json` `/lot_size_cap_scenario/other_variants` ks_sb418 | 447 / 1,502 / 8,589 | 448 / 1,504 / 8,558 |
| `docs/generated/pa-lever-lot-size-cap/full` rows (two significant figures) | Maine P90 6,300 | 6,400 (every other cell unchanged) |
| Kansas SB 418 law run (`--state 20 --economy typical --lot-size-cap ks_sb418 --approval-clock ks_sb418`), five-year total; Kansas state panel `effect.q` | 112 / 354 / 1,624 | 112 / 355 / 1,642 |
| same run, lot splits | 13 / 137 / 1,410 | 13 / 137 / 1,408 |
| same run, eligible lots for splits | 104,196 / 176,672 / 271,826 | 104,462 / 176,934 / 272,641 |
| same run, other_variants me_ld1829 | 84 / 291 / 1,230 | 84 / 290 / 1,228 |
| every lot-size run, `assumptions_versions` | lever-lot-size-caps-v3 | lever-lot-size-caps-v4 |

Unchanged in value: the Pennsylvania tx_sb15 headline (16 / 45 / 133) and `lever_pins_42.json` (Texas reads no lot share; its version string shows v4), id_s1352 everywhere, new-subdivision channels, the PA and NH lens rows (`min_lot_size_caps` has no paired run or cites the tx_sb15 headline), `app/public/bundles/ks/answers.json` (no lot-size figure found), and every other run, bundle and `combos.json` cite. The four statute rows' terms, and their results for given draws, are pinned in `tests/model/min-lot-size-f4.test.ts`.

## Full-run checks for the integrator (wave 2)

1. `"none"`: no lever run; every published figure identical in value (compare against the freeze-3.3 files as the D-377 regeneration does).
2. Smaller cap never gives fewer homes, in every county, year and draw (coordinator ruling, D-380). This holds by construction once the nested lot-share draw below is wired; check it draw by draw on the state and every county, for each channel and the total.
3. Splits never exceed the lots at least twice the cap: `eligible_lots_for_splits` at most `sfDetached x lsc_share_ge_(2 x cap)` summed over counties, and the split homes over the five years at most those lots times (homes per split lot minus one).
4. Homes per split lot within 2 to 4 (`roundHomes`, `MAX_HOMES = 4`).
5. Binding share 0 gives zero split homes (pin `lsc_binding_share` to 0). The subdivision channel has no binding share in the existing mechanism, so the total at binding share 0 equals the subdivision channel alone (D-380).
6. Same seed gives identical results; P10 <= P50 <= P90; counties sum to the state; outputs >= 0 (the existing `non_negative` and `m2_direction` checks cover the new rows).
7. `combos.json` unchanged at official settings; other scenarios in a `pa_cap_*` run identical to the run without the flag.
