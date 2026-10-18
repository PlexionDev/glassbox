# Changelog — glassbox-law (packages/law)

The law package has its own version, independent of the forecasting model (LAW-MOTOR-BUILD.md §1.4).

## 0.1.0 — 2026-10-18

- L1 skeleton and contracts (D-186): `schemas/lever-settings.schema.json` (law → model) and
  `schemas/run-bundle-ref.schema.json` (model → law); `src/contract.ts` maps a lever-settings document onto the
  model's existing `node cli/run.ts` options and reads a run file back into a run-bundle reference; impact sections
  read "impact not computed" without a run; masked states (D-157) carry a hash, never values.
- Contract tests: no cross-imports in either direction; both documents validated; bill fixtures give the same
  command as the bill layer's overlays; the package runs from a copy with no model present.
- Own rules check (`tools/rules.ts`): banned words, emails, neutrality of data, terms recorded per source.
- Pinned model: `model-pin.json` (model code 99eac08e40e383d7, commit 85ee157).
