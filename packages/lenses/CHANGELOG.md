# Changelog — glassbox-lenses (packages/lenses)

The lenses package has its own version, independent of the forecasting model and the law package (LENSES-MOTOR-BUILD.md §4).

## 0.1.0 — 2026-10-20 (D-237)

- V1 skeleton and contracts. The package reads only published outputs, through its own schemas in `schemas/`:
  - the model's run files (`run-file.schema.json`);
  - the law package's reach, loophole and durability outputs (`law-reach`, `law-loopholes`, `law-durability`).
  `src/inputs.ts` validates and hashes each one and writes an input record (`lens-inputs.schema.json`) with each lens's basis:
  - Rules is "limited" when the state has no law-package output;
  - Money and Builder are on "interim basis" until the developer-choice layer (turbocharger) is adopted;
  - masked states (D-157) carry no values, and every lens shows pass/fail only.
- Contract tests:
  - the package has no imports outside itself;
  - the model, app and law package never import or name it;
  - the published run extracts, fixture runs and durability comparison all match the schemas;
  - the masked-state list matches `validation/no_inspection.json`;
  - the model's fixture goldens are byte-identical with the package present or absent (`tests/golden.test.ts`).
- V2 threshold register (`thresholds.yaml`). It covers 29 checks across the five lenses, plus the parameters and the roll-up rule. Each check has:
  - a formula over named published fields, checked against the schemas;
  - green / yellow / red thresholds;
  - a source and its verification;
  - an evidence grade;
  - a plausible range.
  Builder and lender thresholds set by judgment are marked "proposed, awaiting Paul". `docs/LENSES-THRESHOLDS.md` is generated from the register. No lens is computed yet (V3).
- The package's own rules (`tools/rules.ts`): banned words, emails, neutrality, and a check that the register is complete and its readable copy is current.
- Review fixes:
  - the reach schema accepts uncertain rows, and the law package's committed goldens are validated in a test that is never skipped;
  - a law output must be for the run's state;
  - the YAML reader refuses YAML 1.1-ambiguous scalars;
  - each check records `published_in`, verified against a fresh fixture run and the committed extracts;
  - re-pointed checks: five-year balance, reach and parking (split in two);
  - approval time and the single-family comparison are not assessed until the turbocharger;
  - ties to the model's assumptions and to `max_ltv` are tested;
  - the masked record shape is enforced in the schema;
  - the readable register has a "What it means" column and shows shares as percentages.
