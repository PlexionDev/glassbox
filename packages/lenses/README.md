# glassbox-lenses — Five Lenses review (packages/lenses)

The Five Lenses package (spec: `docs/LENSES-MOTOR-BUILD.md`, D-237) reviews each Glassbox result through the five tests a housing project must pass, in order:

1. **Rules:** is it allowed?
2. **Site:** can the land support it?
3. **Market:** is there demand?
4. **Money:** can it be funded?
5. **Builder:** will anyone choose to build it?

The checks are calculated from documented thresholds. They do not forecast, and they never change a model number.

**Status (0.5.0):** steps V1 to V7 are done, except Paul's usability check. V8 is waiting on masking being lifted, and V9 on the developer-choice layer, which is shelved.
- **V1:** skeleton and contracts.
- **V2:** the threshold register. Paul signed it off on 2026-10-20 with five changes (D-237 amendment).
- **V3:** the five lenses, computed for PA and NH.
- **V4:** the bottleneck of every result and the levers that would change it.
- **V5:** the public impact summary on top of every state-level result.
- **V6:** the published lens results, read by the briefs and the app.
- **V7:** validation, in `docs/LENSES-VALIDATION.md`.
- **V8 (machinery):** every state and DC, with coverage per lens. Masking was lifted for WA, NC, MI and MT (D-284), so no state is withheld today.
- **0.6.0, the freeze-5 lens bundle:** `node packages/lenses/src/cli.ts f5-bundle` writes `app/public/bundles/pa/lenses/` (index and one file per area: the state, counties, House and Senate districts, municipalities) for the four bills, the benchmarks and every stored lever run of the policy's family, from the stored runs in `outputs/levers/`. Money and Builder read on the pre-declared fallback basis ("limited: does not test whether the building pays"), never colored, their checks keeping their own colors; rolled-up checks state the share of homes behind each color; the five-year balance is listed as not used, with its reason. Checks L1 to L4 are in `tests/f5.test.ts`; the build record is `f5-record.json`. The area files are written packed (format `f5-lenses-2`, `src/f5pack.ts`, D-410): each policy's official setting plain, every stored lever setting in a string table and tables of distinct checks and results, decoded byte for byte by the app's `app/lib/lensFormat.ts` (tested against a fresh build for every area and run). Each all-types ADU run is also stored shown on its detached ADU benchmark, keyed `<run>__detached` (D-414), as the workspace shows it when Kinds of ADU counted is detached only.
- **V9 (not built):** the turbocharger hookup. The developer-choice layer was shelved after T3 and T3b failed (E-174, E-178, D-240), so Money and Builder stay on interim basis.

## Separation rules (LENSES-MOTOR-BUILD.md §4)

- **Own package.** It has its own tests (`tests/`), its own rules (`tools/rules.ts`), its own version (`package.json`) and its own `CHANGELOG.md`. It has no dependencies.
- **Reads only published outputs, through the schemas in `schemas/`:**

  | Input | Schema | Published at |
  | --- | --- | --- |
  | model run file | `run-file.schema.json` | `outputs/**/run_<fips>.json`, `docs/generated/runs/*.json` |
  | law reach check | `law-reach.schema.json` | `outputs/law/reach/[<state>/]reach.json` |
  | law loophole findings | `law-loopholes.schema.json` | `outputs/law/loopholes/[<state>/]loopholes.json` |
  | law durability comparison | `law-durability.schema.json` | `docs/generated/runs/pa_durability.json` |
  | turbocharger | none yet | not adopted (V9) |

  The lenses read **full run files**. The `docs/generated/runs` extracts carry only the fields the briefs read, so each check records which files carry its run fields (`published_in`).
  A law-package output is refused unless its home jurisdiction (`law_inputs[0]`) is the run's state.
  The package never imports model or law code. `tests/contract.test.ts` checks this in both directions.
- **Partial inputs:**
  - Money and Builder are labeled **"interim basis"** until the developer-choice layer is adopted.
  - Rules is labeled **"limited"** when the state has no law-package reach or loophole output.
  - For a no-inspection state (D-157, `masked-states.json`), no run file is read and no lens is computed: results show **"withheld until the no-inspection rule lifts (D-157)"**. After the rule lifts, a lens shows pass/fail only. The list has been empty since D-284.
- **Model goldens unchanged.** `tests/golden.test.ts` runs the offline golden check in two copies of the repo, one with this package and one without. Both copies must match the committed goldens, and their run files must be byte-identical.

## Threshold register (V2)

`thresholds.yaml` defines every check:

- its formula over named published fields (each input is checked against the schemas);
- its green / yellow / red thresholds;
- its source (published standard, lending convention, literature, model assumption or labeled judgment) and how that source was verified;
- its evidence grade;
- its plausible range, used later by the sensitivity report.

Builder and lender judgment values carry Paul's sign-off of 2026-10-20 (a reviewer's approval, not expert confirmation). The readable copy, `docs/LENSES-THRESHOLDS.md`, is generated from the YAML; edit the YAML, never the copy.

## Lenses (V3)

`src/lenses.ts` computes every check in the register for each block in `results.json`, for the state and for every county and district.

`results.json` lists the full runs, the result blocks and the building type each block uses. The building-type mapping is judgment.

A check gives one of these outcomes:

- a color;
- "interim, likely understated" (no color);
- not assessed;
- not colored;
- no input;
- not applicable.

Each outcome comes with a one-line reason. While Money and Builder are on interim basis, every check in them is shown "interim, uncolored", with its value, and counts in no tally. County checks roll up by homes, and a result is marked "mixed" when red counties hold 10% or more of its homes. A lens's status is its worst colored check. Masked states are withheld until the no-inspection rule lifts (D-157).

## Bottleneck and what would change it (V4)

`src/bottleneck.ts` names a bottleneck for every result:

- It is the earliest red lens in the sequence Rules, Site, Market, Money, Builder.
- When several lenses are red, it is the most severe: the lens with the largest share of the result's homes behind a red check. A result-level red check counts as the whole result, and a tie goes to the earlier lens. This rule is approved by Paul (D-244).
- When no lens is red, the result says there is no bottleneck, and names any lens still on interim basis.

The levers that address the bottleneck lens come from the lever library (`levers/*.yaml`). `changes.json` lists which mechanisms address each lens. That mapping is the project mapping, approved by Paul (D-244); the briefs label it "project mapping".

The levers are listed by name in library order. They are never ranked, and nothing is recommended. Each lever shows its effect from a paired model run that is already published, at the result's own geography:

- the state increment;
- the county's five-year total;
- the district's homes.

Each effect carries the JSON Pointer it was read from. The effect is the lever's own run against current law; it is not added to the result. The result under review is never offered as its own option.

## Public impact summary (V5)

`src/impact.ts` puts a summary on top of every state-level result (benchmark scenario, bill or lever). It gives:

- **Homes added:** against current law over five years (P10, P50, P90), with current law's own five-year homes.
- **Where:** for each chamber, the districts where the median adds homes, and the five with the most homes. These are listed as places, not ranked for action.
- **Public cost per added home:** only where the run itself publishes public money (office conversion today). Otherwise, the fee cut included, "not estimated in this version".
- **Who benefits:** "not estimated in this version".
- **Limits:** the limits and notes the run states for the block, plus each lens that is not on full basis.

Every number carries its run and JSON Pointer. `compute` re-reads each one from its run (`validateNumbers`) and fails on any difference.

## Briefs and app (V6)

`compute --publish` (`make lenses-publish`) writes `docs/generated/runs/<abbr>_lenses.json`. The model's freeze regeneration remakes it (`pipeline/freeze_regenerate.py`). The file holds the state-level results:

- the strip;
- the bottleneck, with the register's band text;
- every check, with its outcome word, value, band text, citation and source type;
- the options, with their paired-run effects;
- the public impact summary;
- per chamber, how many districts have each lens as their bottleneck.

Outcome words carry no digits. Numbers travel as values, so the briefs anchor each one (R14).

The briefs (`pipeline/briefs.py`) and the app bundles (`app/scripts/build-bundles.ts`) read this file as data, as they read the law package's durability comparison. Neither names this package.

- **One-page briefs:** one line with the strip and the bottleneck lens. HB 2185's page has room for the bottleneck lens only (R16 one-page limit). The ADU bills carry the line inside their durability pointer.
- **Full briefs:** a "Five Lenses: feasibility review" section. It gives the strip, the bottleneck with its band text, and a table of every colored or interim check (outcome, value, band, homes shares, source type). Checks with no input or not yet assessed are listed by name. It then gives the levers that address the bottleneck, with paired-run effects (listed, never ranked), and the district bottleneck counts per chamber. The state briefs show the strip and bottleneck for each benchmark reform.
- **The app:** each choice with a lens result shows the strip and the bottleneck line under the confidence line (`AnswerCard`).

There is no separate district report yet. District results appear as the bottleneck counts in the full brief.

## Validation (V7)

`node packages/lenses/src/cli.ts validate` (`make lenses-validate`) writes `docs/LENSES-VALIDATION.md` and `outputs/lenses/validation.json`. It covers four things.

- **Consistency:**
  - flags recompute identically;
  - no lens is green with a red check of its own;
  - counts of Money shown green while the interim debt coverage is below 1, and of Builder shown green while the interim margin is below 0.
- **Sanity cases:** tuning cases, not blind tests:
  - Portland missing middle (Multnomah County, from an Oregon run);
  - California ADUs (from a California run);
  - value-gap counties.
- **Threshold sensitivity:** each numeric line and parameter is moved to both ends of its documented range. The report counts the results whose colors or bottleneck change.
- **Fragility (approved, D-244):** a lens color is fragile when it changes anywhere within the approved ranges. It is marked "(fragile)" in every strip, and the lines that change it are listed.
- **Usability check:** one strip and sentence per state-level result, for Paul's check with a first-time reader.

Nothing in the validation changes a threshold.

## All states (V8)

`make lenses-all-states` makes one run per state with `node cli/run.ts --state <fips>` into `outputs/lenses/states/<fips>/`, then runs `node packages/lenses/src/cli.ts all-states`. That writes `outputs/lenses/all_states.json` with each state's five benchmark reforms at state level: the strip, the bottleneck, and each lens's coverage (its basis, and how many applicable checks had an input).

- **No-inspection states (D-157):** never run. They are listed as withheld before any path is formed. The masking of WA, NC, MI and MT was lifted after the fresh cases were scored (D-284), so the list is empty and those states run like the others.
- **Rules:** "limited" outside PA and NH, because the law package has no other state yet.

## Market balance (D-246)

The Market lens's five-year balance uses option D: the model's flow balance for 2027–2031, less the county's headship gap.

- **The gap:** the households the county would have at national householder rates by age, floored at zero.
- **The range:** P10 less the gap at Census 2000 national rates, to P90 less the gap at current ACS 2020–2024 rates. It is colored by P10 and P90 against zero.
- **The cross-check:** the vacancy gap (option A) is shown beside it, uncolored.
- **Inputs:** `validation/lenses/market_stock.json` (`make lenses-market-stock`).
- **Known biases:** disclosed in the register and in the full brief.
- **Sanity rule:** the rule and its single result are in `validation/lenses/` and `docs/LENSES-VALIDATION.md`. It failed (26 of 92 counties, against a bar of 50%), so the check is "not assessed". The range and the vacancy gap stay in the full brief as an uncolored diagnostic.

## Commands

```
node packages/lenses/src/cli.ts inputs --run <run file> [--law-reach f] [--law-loopholes f] [--law-durability f]
node packages/lenses/src/cli.ts thresholds-check
node packages/lenses/src/cli.ts thresholds-md          # regenerates docs/LENSES-THRESHOLDS.md
node packages/lenses/src/cli.ts status
node packages/lenses/src/cli.ts compute [--state 42|33] [--publish]  # -> outputs/lenses/<abbr>.json (make lenses); --publish also docs/generated/runs/<abbr>_lenses.json (make lenses-publish)
node packages/lenses/src/cli.ts validate               # -> docs/LENSES-VALIDATION.md (make lenses-validate)
node packages/lenses/src/cli.ts all-states [--runs-dir outputs/lenses/states]   # -> outputs/lenses/all_states.json (make lenses-all-states)
make test-lenses                                       # typecheck, tests, rules (part of make test)
```
