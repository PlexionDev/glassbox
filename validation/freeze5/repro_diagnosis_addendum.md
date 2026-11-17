# Addendum to repro_diagnosis.md (D-424, round 3)

validation/freeze5/repro_diagnosis.md is kept exactly as committed at ec39bb2c4 (the Spokane registration cites it; its
"D-422" means D-424). This addendum records what changed after it, on the coordinator's rulings.

## The live run's ID and reproduce command (fixed)

cli/run.ts now gives a `--live` run its own run ID (the flag enters the run ID only when given, so every production run
keeps its ID) and writes `--live` into its reproduce command. A run file's command also names `--sensitivity skip` and
the lever-grid key (`GLASSBOX_GRID_KEY=<id>`) when the run used them; neither enters the run ID, since no figure depends
on them. A plain `node cli/run.ts --state 42 --live` now reports run 1010e784499a (was cefc59635355, the production
run's) with `... node cli/run.ts --state 42 --live`.

## Every affected file regenerated; no figure moved

Remade at this code, in the freeze regeneration's own order (pipeline/freeze_regenerate.py STEPS): the 291 lever-grid
runs, the combined-bills, funnel and district-part runs, the brief runs, the 51 hero baselines and the app runs, then
every published file built from them. Compared with freeze-5 (bc172f6a1 and its recorded run files):

- The 291 grid runs: each differs only in `/run_id` and `/reproduce/command` (checked pointer by pointer).
- 2,934 published and record files (app/public/bundles, docs/generated, validation/combos, validation/fiscal, the run
  and grid records, the funnel pack record): identical once run IDs, file SHA-256 values and the reproduce commands'
  `--live`, `--sensitivity skip` and grid-key parts are set aside.
- The rest: the build date (`created`) of the five answer bundles and their district manifests (2026-11-14 to the
  rebuild date); packages/lenses/f5-record.json now records the law snapshot the lens bundle read (2026-10-23; the
  committed record said none); validation/hero/baseline_publish.json records
  `published_reproduced: true` for each state. None of these is a figure.
- Of the 80 runs in validation/freeze5/run_record.json, the 10 app runs and 7 of 8 brief runs are byte for byte as
  published; the lever pin panel (its commands gain `--sensitivity skip`), the 51 hero baselines (likewise), the 8
  combined-bills and 3 funnel runs (live, so new run IDs and commands) changed in those fields only. The Pencils, places
  and freeze-5 lens result files are byte for byte; R14 (tools/brief_check.py) passes over 1,280,797 anchored numbers in 156 files and 81 PDFs.

So no published figure moved. The regeneration record (validation/regeneration_record.json) now says one published run
file changed since the freeze-5 tag: docs/generated/runs/lever_pins_42.json, whose reproduce commands gained
`--sensitivity skip`. Its `--check` fails on that by design until a tag is cut on the merged tree.
