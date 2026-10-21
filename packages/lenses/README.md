# glassbox-lenses — Five Lenses review (packages/lenses)

The Five Lenses package (spec: `docs/LENSES-MOTOR-BUILD.md`, D-237) reviews each Glassbox result through the five tests a housing project must pass, in order:

1. **Rules:** is it allowed?
2. **Site:** can the land support it?
3. **Market:** is there demand?
4. **Money:** can it be funded?
5. **Builder:** will anyone choose to build it?

The checks are calculated from documented thresholds. They do not forecast, and they never change a model number.

**Status (0.1.0):** steps V1 (skeleton and contracts) and V2 (threshold register) are done. No lens is computed yet; that is step V3.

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
  - For a no-inspection state (D-157, `masked-states.json`), no result value is read and every lens shows **pass/fail only**.
- **Model goldens unchanged.** `tests/golden.test.ts` runs the offline golden check in two copies of the repo, one with this package and one without. Both copies must match the committed goldens, and their run files must be byte-identical.

## Threshold register (V2)

`thresholds.yaml` defines every check:

- its formula over named published fields (each input is checked against the schemas);
- its green / yellow / red thresholds;
- its source (published standard, lending convention, literature, model assumption or labeled judgment) and how that source was verified;
- its evidence grade;
- its plausible range, used later by the sensitivity report.

Builder and lender thresholds set by judgment are marked **proposed, awaiting Paul**. The readable copy, `docs/LENSES-THRESHOLDS.md`, is generated from the YAML; edit the YAML, never the copy.

## Commands

```
node packages/lenses/src/cli.ts inputs --run <run file> [--law-reach f] [--law-loopholes f] [--law-durability f]
node packages/lenses/src/cli.ts thresholds-check
node packages/lenses/src/cli.ts thresholds-md          # regenerates docs/LENSES-THRESHOLDS.md
node packages/lenses/src/cli.ts status
make test-lenses                                       # typecheck, tests, rules (part of make test)
```
