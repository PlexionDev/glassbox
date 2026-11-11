# F5 wiring note, lane P (Pencils): what the rebuilt layer needs from the integrator (D-393)

Plan: docs/F5-FUNNEL-PLAN.md section 2.2 item 3 and section 4 (lane 2b). Lane P edits no integrator file (`cli/run.ts`, `model/index.ts`, `model/src/benchmarks.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`).

## The lever cost hook (change C10)

`turbo/src/rebuild/v2.ts` exports two pure functions:

- `leverCostTerms(settings, { params, treasury10y, draws, parkingRequired, parkingShareDropped })` returns `null` at the official settings, otherwise per draw the terms on plain lots and on reviewed lots and the reviewed share of lots.
- `applyLeverCosts(county, draw, terms)` returns the same objects when `terms` is `null` (official settings: every number identical bit for bit, tested in `tests/model/rebuild-f5.test.ts` C10a and C10b).

`settings` is a `LeverSettings` object:

| Field | Lever group | Official | What it changes in the layer, and why |
| --- | --- | --- | --- |
| `by_right` | E | `"by_right"` | extra approval months (schedule) and the approval premium added to the hurdle; the carry cost ratio is not applied, because the rebuilt basis charges no interest line (R2 fix 1) |
| `design_standards`, `design_cost_premium` | E | `"objective"`, 0.02 | reviewed lots (share `f4_design_review_share`) carry the premium on hard cost and the reviewed delay |
| `parking_per_home` | G | `null` (no cap in force) | spaces built per home = `parkingSpacesBuilt(R, s, cap)` |
| `single_stair`, `max_stories` | B, F | `"off"`, 3 | none for 2 to 4 unit buildings: `storyCostFactor` is 1 at 3 stories or fewer (tested, C10e) |
| `fee_scale` | fees | 1 | fee per home times the scale |

`params` are the production draws with `assumptions/levers/approval_process.yaml` and `assumptions/levers/approval_clocks.yaml`; `parkingRequired` and `parkingShareDropped` are the draws of `parking_spaces_required_per_unit` and `parking_share_dropped` (`assumptions/scenarios.yaml`).

## What lane P needs (not built here)

1. **The stored grid's lever settings by run id.** `app/lib/levers.ts` `LEVER_RUN_SETTINGS` names the runs; lane P needs, per run id, the resolved `LeverSettings` above (a JSON map written by the integrator, for example `app/public/bundles/pa/levers.json` `runs.<id>.settings`). `tools/pencils_check.ts --levers '<json>'` reads one setting today.
2. **Fits lots per county and lot class** from `app/public/bundles/pa/funnel_geo/` (lane U/F), to compute Pencils lots = Fits lots x S once a tranche passes. Until then nothing reads them.
3. **No change to `cli/run.ts`, `model/index.ts` or `model/src/benchmarks.ts` is needed for the hook itself**: it imports `approvalProcessEffect` (exported) and `parkingSpacesBuilt` and `storyCostFactor` from `model/src/` directly. If the integrator prefers them exported from `model/index.ts`, the import lines in `turbo/src/rebuild/v2.ts` are the only change.

## Isolation

Until a pass is recorded, nothing outside `turbo/src/rebuild/` imports it (the isolation test in `tests/model/rebuild-r2.test.ts`). `tools/pencils_check.ts` is a development and scoring tool outside the scanned folders. After a pass the one permitted importer is `app/scripts/pencils-stage.ts` (E-193 registration `scoring.after_pass`).

## The Pencils bundle

`app/public/bundles/pa/pencils/` holds the observed measure (coordinator ruling 4) for every area, `status: "not_passed"`, `pass_record: null`, built by `uv run --frozen python -m pipeline.builder_econ_inputs observed`. No `modelled` block is written before a recorded pass.
