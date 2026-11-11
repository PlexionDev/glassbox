# F5 wiring note, group H: adu_per_lot and owner_occupancy (D-384)

For the integrator who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts` (D-373 build waves). Group H changed none of those files. Spec: `docs/F4-LEVER-DESIGN.md` sections 4.1 and 4.2 and `levers/f4/levers_f4.yaml` (D-373).

## What group H delivers

| File | What |
| --- | --- |
| `model/src/aduRules.ts` (new) | Both levers' mechanics, settings, labels and disclosures. Not yet exported from `model/index.ts`. |
| `model/src/siteInventory.ts` | Lot status `AA` (house plus two ADUs); `AduLotRules`; optional `rules` argument on `aduLedgerCase` and `aduTypesOnOneLedger`. Omitted, the code path is the old one. |
| `model/src/rng.ts` and its consumers | New distribution type `two_piece_uniform` (sampler, validator in `assumptions.ts`, inverse CDFs in `sobol.ts` and `turbo/src/rebuild/market.ts`, range in `rentPrice.ts`, median in `pipeline/input_medians.py`); existing types' draws unchanged (tested). |
| `assumptions/levers/adu_rules.yaml` (new) | `f4_second_adu_relative_rate`, `f4_ca_second_unit_share`, `f4_owner_rule_adopting_share`, `f4_owner_rule_owner_lot_drag`. Read only with the flags below. |
| `tests/model/adu-rules.test.ts`, `tests/model/adu-rules-ledger-frozen.ts` (new) | The register's checks, and the frozen official-settings ledger digests. |

## 1. Export

Add to `model/index.ts`: `export * from "./src/aduRules.ts";` (none of its exported names is exported by another `model/src` module; the tests import the module directly until then).

## 2. Flags and defaults (`cli/run.ts`)

| Flag | Values | Default (official) | Loads `adu_rules.yaml` |
| --- | --- | --- | --- |
| `--adu-per-lot` | `0`, `1`, `2` | `1` | only for `0` or `2` |
| `--owner-occupancy` | `barred`, `may-require` (maps to `"towns may require"`) | `barred` | only for `may-require` |

Follow the existing lever-file pattern (`SST_PARAMS`): parse and `validateAssumptions(ADU_RULES_PARAMS)` only when a flag is away from its default, add the file to `known(...)` for `--set`, `runId.update(readFileSync(ADU_RULES_PARAMS))` only then, add the flag to the reproduce command only then, and draw its parameters with `drawParameters([file], ids, draws, seed)` (per-id streams, so no other parameter's draws move). At the default settings nothing is read, nothing enters the run ID or the reproduce command, and no code path changes. Both flags enter the D-254 sensitivity key (they change the ADU panel).

Refuse:
- `--owner-occupancy may-require` with a state current-law ADU path (`currentLaw`, the New Hampshire starter): the register keeps New Hampshire's current-law path unchanged.
- either flag together with `--ledger-dump` at a non-official setting: `cli/bill-package.ts` builds only U → A ADU actions, so combined bills at these settings are not built (combos stay official only; `app/scripts/build-combos.ts` already refuses non-official run IDs).

## 3. `runAduBenchmark` (`model/src/benchmarks.ts`)

New optional arguments: `aduPerLot?: AduPerLot`, `secondUnitFactor?: Float64Array` (per draw, from `secondUnitFactorDraws(params)`), `ownerFactor?: Float64Array[]` ([county][draw], from `ownerRuleFactors(setting, counties, params, draws)`).

Inside the county and draw loop, replace only the `inc` line and the increment line, keeping the official expression untouched when the arguments are absent:

```ts
// A conversion (variant with needsYardRoom false) cannot repeat on one lot: at setting 2 it keeps setting 1's increment.
const repeats = !v || v.needsYardRoom;
const sf = args.secondUnitFactor?.[d];
if (args.aduPerLot === 2 && repeats && sf === undefined) throw new Error("runAduBenchmark: two ADUs per lot needs secondUnitFactor (no silent zero)");
const inc = args.aduPerLot === undefined || args.aduPerLot === 1 || (args.aduPerLot === 2 && !repeats)
  ? adoptionIncrement(ai, years.length)
  : aduPerLotIncrement(ai, years.length, args.aduPerLot, sf); // setting 0 ignores sf; aduPerLotIncrement also throws at 2 without it
const of = args.ownerFactor?.[ci]?.[d];
// ...
yd[h]![d] = of === undefined ? inc[h]! * (1 - lawShare) : inc[h]! * (1 - lawShare) * of;
```

Only detached and attached units take a second (review H2); `aduLedgerCase` applies the same rule on the shared ledger. Leave `lawAlone` (current law alone) and `covered` as they are (`covered` takes `inc`). In the `captureLedgerInputs` block nothing changes: the ledger gets the setting through `aduTypesOnOneLedger`'s `rules` (section 4). Setting 2 throws if `secondUnitFactor` is missing (`aduLedgerCase`); pass it explicitly.

Stated simplifications (for the limits text): the second unit's increment over current law uses the first ADU's current-law share (second units on lots whose first ADU current law already allows are credited to current law; leans under); the owner factor multiplies the bill's increment, so a town that already requires owners has its rule applied to its remaining increment once more (leans under, small: it touches only tracked owner-rule towns, 7 in Pennsylvania).

## 4. All-ADU-types headline (`cli/run.ts`, `sumAllTypes`)

```ts
const rules = { aduPerLot, secondUnitFactor: secondUnitFactorDraws(params), ownerFactor: ownerRuleFactors(ownerSetting, contexts, params, draws) };
const shared = aduTypesOnOneLedger(parts.map(...), years.length, draws, official ? undefined : rules);
```

Pass `undefined` at official settings (the frozen digests in `tests/model/adu-rules.test.ts` also hold with `{ aduPerLot: 1 }` and an owner factor of exactly 1, but `undefined` keeps the path visibly unchanged). The detached and per-type standalone runs (`main.adu`, `runTypes`) take the same `aduPerLot`, `secondUnitFactor` and `ownerFactor` arguments, so `parts_standalone` matches. `checkAduLedgerOnRealInputs` stays an official-settings check.

Owner factor counties: `ownerRuleFactor` throws when a county has no `renterShareDetached` under `may-require` (no silent zero). Pennsylvania's live tables carry it for every county (`cli/run.ts` near line 1246); fixture runs may not, so test fixtures at `may-require` need it set.

## 5. Lever grid (`app/scripts/lever-grid.ts`) and app (`app/lib/levers.ts`)

- Discrete: adu_per_lot three full runs (0, 1, 2) per ADU bill (HB 2186, SB 1346); owner_occupancy two full runs per ADU bill. No straight line between them (register emulator rule).
- Labels: `aduRulesEvidenceLabel("adu_per_lot", 2)` and `aduRulesEvidenceLabel("owner_occupancy", "towns may require")` return `ASSUMPTION_DRIVEN_LABEL` ("assumption-driven: shows direction, not size"); official settings and setting 0 return none. The flagged inputs are the register's `label_assumption_driven` ones: `f4_ca_second_unit_share` and `adu_owner_rule_blocks_share`.
- Disclosure and bias: `ADU_RULES_DISCLOSURE` (register text, tested equal).
- Owner readings reported separately beside the owner_occupancy result: `OWNER_RULE_READINGS` (Pennsylvania tracker 7 of 20 owner-only, 0.35; New Hampshire survey 179 of 227, 0.79). The 12 Pennsylvania family-only towns are HB 2186 § 6305(11), a separate clause this lever leaves alone; say so on screen.
- `app/lib/levers.ts` source line for owner_occupancy (the register says it is corrected in the lever's branch; that file is integrator-owned, so here is the text): "HB 2186 § 6305(10) and SB 1346 § 603.2(l) bar towns from requiring it; ADU runs only (HB 2185's own bar, § 603(a)(6), is untouched; family-only rules are § 6305(11), not this lever)".
- Settings shown: adu_per_lot 0, 1 (official), 2; owner_occupancy "barred" (official), "towns may require".

## 5a. Limits lines (for the limits list when the levers are published)

`ADU_RULES_LIMITS` in `model/src/aduRules.ts` (tested) holds the text; add both to the limits section of `docs/MODEL_AND_ASSUMPTIONS.md` with the lever's publication (not added here, so the published document and its limit numbering stay as they are while other groups add theirs):
- Seattle's counts mostly reflect lots that built both units at once, but the model uses them as a yearly rate on lots already holding one ADU. Likely bias: over.
- Only detached and attached ADUs may add a second unit on a lot; garage and interior conversions cannot repeat on one lot, so they add no second unit.

## 6. Published figures that must stay identical in value at official settings

Every run, bundle and cite below must be identical in value with both flags at default (run IDs and the model code hash change because `model/src` changed):
- the four combined-bills runs (lever grid's official path): HB 2186, SB 1346, HB 2185 and the current-law run (HB 2155's parking), under every economy;
- `app/public/bundles/pa/combos.json`: every cite's value (rebuild with `make bill-combos`; its guards already compare each bill alone with the published figures);
- the workspace and answer bundles, district figures, every lever-grid run, the New Hampshire starter, the law-package pin and the goldens (`make golden-ci`).

Function-level guard already in `make test`: `tests/model/adu-rules.test.ts` holds the D-367 combined-bills ledger (ADU types with missing middle, each alone) and the D-288 all-ADU-types ledger bit for bit against digests taken on origin/f5/build before any group H change; `tests/model/bill-package.test.ts` and `tests/model/ledger-dump-fixture.test.ts` still pass unchanged.

## 6a. Records left to the merge step

- `packages/law/model-pin.json`: not re-pinned here (coordinator). At merge: re-pin to the merged model/src hash (`node packages/law/src/cli.ts status`) and accept the four starter-bill goldens (`GLASSBOX_LAW_ACCEPT_GOLDEN=1`); on this branch they differ in `model_code_sha256` only (checked).
- `validation/input_medians.json`: not regenerated here. `uv run python -m pipeline.input_medians` adds the four parameters inside the indexed list, which shifts the `med/parameters/<n>` pointers cited by `docs/MODEL_AND_ASSUMPTIONS.md` and the generated briefs; after it, run `uv run python -m pipeline.doc_blocks` and `make briefs` (tests/python/test_briefs.py, test_doc_blocks.py). Do it once, after every group's lever file is merged.
- `validation/vintage_register.json`: regenerated here for the four parameters (`uv run python tools/vintage_register.py`); regenerate again after merging other groups' lever files.
- Distribution rule (D-384): for F4 inputs the frozen central is the median of the draws. Every input in `adu_rules.yaml` is a `two_piece_uniform` (half the mass from the low end to the central, half from the central to the high end; `model/src/rng.ts`), so draw medians equal the register's centrals (0.08, 0.1, 0.55, 0) and the ranges are unchanged. Other groups' F4 inputs follow the same rule.

## 6b. Two-piece uniform: one type at integration (review H4)

Group F has a local `twoPieceUniform` helper and its own file format (`two_piece_uniform: {low, high}` beside `value`). Group H's type is `distribution: { type: two_piece_uniform, min, median, max }` with `value` equal to `median`, sampled in `model/src/rng.ts` `sample()`. Both draw half the mass uniform from the low end to the central and half from the central to the high end from one uniform per draw, so they give identical draws for the same stream (F's `low`/`value`/`high` are H's `min`/`median`/`max`), provided F's helper maps u below 0.5 onto the lower half as `rng.ts` does. At integration F's inputs move to this type and the helper is removed; check one input's draws equal before and after. Consumers already reading the type: the validator (`assumptions.ts`), `sobol.ts` and `turbo/src/rebuild/market.ts` inverse CDFs, `rentPrice.ts` (`spansZeroWidely`, `bounds`), `pipeline/input_medians.py`, `pipeline/evidence.py`, `pipeline/brief_runs.py`, `levers/validate.py`, `app/lib/fiscal.ts` and `app/lib/outputs/generate.ts` (tests: `tests/model/adu-rules.test.ts`, `tests/python/test_two_piece_uniform.py`).

## 7. Full-run checks for wave 2 (integrator; not run by group H)

1. Official: both flags at default give run files identical in value to the published ones (all of section 6).
2. `--adu-per-lot 0`: the ADU increment is 0 in every county, year and draw; other scenarios unchanged.
3. `--adu-per-lot 2` ≥ `--adu-per-lot 1` in every county, year and draw (same seed, paired draws).
4. `--adu-per-lot 2 --set f4_second_adu_relative_rate=0`, and `--adu-per-lot 2 --set f4_ca_second_unit_share=1`: equal to setting 1 in value.
5. ADUs added ≤ 2 × lots with room for detached and attached, ≤ lots for conversions (no second unit), per county and draw; conversion figures at setting 2 equal setting 1's.
6. `--owner-occupancy may-require` ≤ `barred` in every county, year and draw; `--set f4_owner_rule_adopting_share=0` (or drag 0 with zero renter shares) equal to `barred`.
7. Non-ADU scenarios (missing middle, parking, fees, TOD and every other block) identical in value at every setting of both levers; the New Hampshire current-law path unchanged (and `may-require` refused there).
8. Same seed gives identical results; P10 ≤ P50 ≤ P90; counties and districts sum to the state.
