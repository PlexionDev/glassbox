# Freeze-5 full validation: the plan (written before any item was run)

Branch f5/validation, cut from tag freeze-5 (bc172f6a1). Written 2026-11-15, before any validation command ran on this
worktree (the one command already started is `make test` on the clean tree, item V1).

Paul's instruction: "When the build is complete, lock it as freeze 4, rerun the full validation (marking any sealed
test already seen, and adding fresh held-out checks where possible)". Freeze-5 replaced freeze 4 (D-377) and is locked.

## Where the list comes from

"Full validation" at the last freeze is the union of:

- the freeze-3 checks on the candidate commit (docs/FREEZE-3-PLAN.md section 4, Phase 0 step 7): `make test`,
  `npm test`, `make rules-check`, `make golden`, `make golden-ci`, `make eval-recompute`,
  `make freeze-regenerate-dry-run`, `make prereg-fresh-status`, `make prereg-fresh-dry-run`;
- the freeze-3 Phase 6 sweep (same file): `make all-states`, `make lenses-all-states`, the judge sweep, `make humming`;
- the freeze-3.3 regeneration list (D-363, phase 3): validation, miss maps, input medians, vintage register, external
  benchmarks, humming, scorecard, regeneration record, goldens in both modes;
- the scorecard areas (docs/TUNING-PROGRAM.md section 2) and the eight humming criteria (same file; pipeline/humming.py);
- the Makefile validation targets: `validate`, `scorecard`, `golden`, `golden-ci`, `sensitivity`, `sensitivity-sobol`,
  `all-states`, `profile`, `humming`, `scoring-v4`, `eval-recompute`, `eval-breakdowns`, `replicate`,
  `lenses-validate`, `law-replicate`, `law-health`, `final-accuracy`, `regeneration-record`;
- the freeze-5 step 4 checks already on record (D-415): the number check, the grid and regeneration records.

## Rules this lane follows

- Sealed paths are never opened, read, listed, hashed, searched or looked up in git history by this lane:
  validation/locked_test_set.json, validation/sealed_county_years.json, validation/retrocasts/*,
  validation/fresh_adu/, data/asof/, data/partc_parcels/, ~/Projects/permit-private/sealed-cases/. data/asof and
  data/partc_parcels are not linked into this worktree.
- The production code reads the sealed county-year list and the locked-unit lists only through its guard modules
  (pipeline/sealed.py, cli/sealed.ts, pipeline/crossval.py, and cli/run.ts's locked ADU identifier list). A command
  whose only sealed read is such a guard call is run. A command that reads the content of a sealed path outside a guard
  (a retrocast record, an as-of table) is not run, and the reason is written beside it.
- Results already scored once are SEEN. They are not rescored; the registered scorers refuse a second score in any case.
  Where this report restates them they are labelled "seen, informational, not a fresh test". No original record is
  overwritten.
- Commands that write committed validation files are run, their output is copied to
  validation/freeze5/rerun/, compared with the committed file, and the committed file is restored. Nothing is tuned and
  no model, assumption or record is changed to make a check pass.
- Montana stays sealed and is not run. Spokane is not run (the f5/spokane lane).
- Fetches go only through pipeline/source_access.py and pipeline/http.py.

## The items

Status key: RUN (rerun on freeze-5), NOT RUN (with the reason), SEEN (scored once; not rescored).

### A. Gates and internal consistency

| Id | Item | Command | Plan |
|---|---|---|---|
| V1 | Full test suite (pytest, TypeScript, app typecheck, node tests, law, lenses) | `make test` | RUN on the clean freeze-5 tree, and again on the final tree before the commit |
| V2 | Rules Gate (R1 to R20 incl. the registration lint), no-inspection scan, law rules, lens rules | `make rules-check` | RUN |
| V3 | Golden runs on fixtures | `make golden-ci` | RUN |
| V4 | Golden runs on live data (CA, FL, NH, OH, PA, TX, WA and the rest of the golden set) | `make golden` | RUN |
| V5 | Regeneration record: every published run file and the model code hash match the tag | `uv run --frozen python -m pipeline.regeneration_record --check` | RUN |
| V6 | Lever grid record (291 runs) | `node tools/f5_grid_record.ts --check-only --runs <f5build outputs>` | RUN (read-only on the build worktree's runs) |
| V7 | Number check R14 and page limits R16 over every generated document | `uv run --frozen python tools/brief_check.py` | RUN |
| V8 | Input medians record current | `uv run --frozen python -m pipeline.input_medians --check` | RUN |
| V9 | Law corpus reproduces its manifests; all-jurisdiction health | `make law-replicate`, `make law-health` | RUN |
| V10 | PA and NH production runs reproduce the published figures | `node cli/run.ts --state 42` and `--state 33` into outputs/f5valid/runs, compared with docs/generated/runs | RUN |
| V11 | Speed: full PA build | `make profile` | RUN |
| V12 | Sensitivity panel (tornado, variance shares) PA and NH | `make sensitivity` | RUN |
| V13 | Sobol indices, parking and fees | `make sensitivity-sobol` | RUN |
| V14 | Stress tests (outputs move the right way, PA and NH) | `uv run --frozen python -m pipeline.stress_tests` | RUN |
| V15 | All-states health (51 runs, no impossible values) | `make all-states` | RUN |
| V16 | Freeze regeneration rehearsal (every published file remade, code hash checked) | `make freeze-regenerate-dry-run` | RUN last if time allows; the published folders are restored after it |

### B. Component accuracy (make validate, less its lock step)

| Id | Item | Command | Plan |
|---|---|---|---|
| V17 | Eligible lots and lot room, hide-one-county and hide-one-state | `uv run --frozen python -m pipeline.eligible_lots` | RUN |
| V18 | Sibling zoning share, hide-one-place and hide-one-state | `uv run --frozen python -m pipeline.zoning_siblings` | RUN |
| V19 | Fee prior, hide-one-county | `uv run --frozen python -m pipeline.fee_validation` | RUN |
| V20 | ADU uptake σ calibration and miss factor, hide-one-county (California tuning counties) | `node cli/calibrate-sigma.ts` | RUN (default mode; the final-test mode is never used) |
| V21 | Miss maps | `uv run --frozen python -m pipeline.miss_maps` | RUN |
| V22 | `pipeline.crossval lock` (first step of `make validate`) | | NOT RUN: it writes the lock file, it is not a check |
| V23 | Demand layer (E-029) and the decennial absorption target | `pipeline.demand_validation`, `pipeline.demand_validation_decennial` | RUN |
| V24 | Older-owner releases back-test (PA and NH tuning) | `uv run --frozen python -m pipeline.release_backtest` | RUN; the eight held-out-state rows (`--validation`) need the E-145 fresh table, which is not on this machine: NOT RUN |
| V25 | Cost floor against the builder elicitation and the Survey of Construction | `uv run --with xlrd --with pandas python -m pipeline.cost_floor_check` | RUN (two SOC files through pipeline.http) |
| V26 | Labour cost term | `uv run --frozen python -m pipeline.cost_labour_validation` | RUN |
| V27 | Value gap calibration | `node cli/calibrate-cost.ts` | RUN |
| V28 | External benchmarks (PA and NH headlines against published studies) | `uv run --frozen python -m pipeline.external_benchmarks` | RUN after V10 |
| V29 | Five Lenses validation (Oregon and California sanity runs, consistency, thresholds) | `make lenses-validate` | RUN |

### C. Baseline back-tests and the summary reports

| Id | Item | Command | Plan |
|---|---|---|---|
| V30 | Outside replication of the E-058 baseline benchmark table from public data | `make replicate` in a fresh clone (the target refuses symlinked data) | RUN (downloads about 0.47 GB through the pipeline) |
| V31 | Rolling-origin back-test, origins 2005 to 2020 | `make scoring-v4` | NOT RUN: reads data/asof/ca_adu_2017 (sealed path) |
| V32 | D-207 breakdowns of the back-test | `make eval-breakdowns` | NOT RUN: reads data/asof (sealed path) |
| V33 | Cycle bias over the full cycle | `pipeline.cycle_bias` | NOT RUN: reads data/asof (sealed path) |
| V34 | Evaluation contract recompute | `make eval-recompute` | NOT RUN: data/eval (git-ignored saved forecasts) is not on this machine, and its retrocast part reads validation/retrocasts (sealed path) |
| V35 | Judge sweep | `tools/judge_sweep.py` | NOT RUN: reads data/asof (sealed path) |
| V36 | Humming report (eight criteria) | `make humming` | NOT RUN: pipeline/humming.py reads validation/retrocasts/* and the locked set's content (sealed paths). The committed report (freeze-3.3, 2026-11-08) is shown with what freeze-5 changes in its inputs |
| V37 | Scorecard | `uv run --frozen python -m pipeline.scorecard --label freeze5` | RUN after V3, V4, V10, V11, V14, V15 and B |
| V38 | Fresh-case pre-registration rehearsal | `make prereg-fresh-dry-run`, `make prereg-fresh-status` | NOT RUN: pipeline/prereg_fresh.py reads the fresh-case records under validation/retrocasts (sealed path); no fresh case is pre-registered by this lane |
| V39 | Lenses for every state | `make lenses-all-states` | RUN if time allows |

### D. Tests already scored once (SEEN; never rescored)

| Id | Test | Scored | Plan |
|---|---|---|---|
| S1 | Raleigh blind test (E-182) | once, FAIL (D-281) | SEEN. Not rerun: the scorer reads validation/retrocasts (sealed) and refuses a second score |
| S2 | Grand Rapids blind test (E-183) | once, FAIL (D-281) | SEEN. Same |
| S3 | Locked ~20% test set and the locked ADU set | once at model-freeze-3 (D-282) | SEEN. `make final-accuracy` refuses once scored and reads the locked set; not run |
| S4 | E-106 ADU transfer on the locked years | not run (D-283) | not run then; not run now |
| S5 | E-181 district allocation | once, PASS (D-269) | SEEN. pipeline/district_allocation.py reads validation/retrocasts/fresh_cases.json (sealed path); not rerun |
| S6 | Turbo T3 and T3b (E-174, E-178) | once each, reject | SEEN. Not rerun (scorers refuse; T3 reads sealed records) |
| S7 | E-188 freeze-4 confirmation | once, FAIL (D-332) | SEEN. `make e188-score` refuses; never scored again by its own fail rule |
| S8 | E-189 2026 year to date, January to September | once, inconsistent; freeze-3 ranges restored (D-345) | SEEN. `make e189-score` refuses |
| S9 | E-192 Fits lot room on fresh Minnesota counties | once, PASS (D-398) | SEEN. Scorer refuses |
| S10 | E-194 Market five-year balance against later rent growth | once, FAIL (validation/accuracy/e194/result.json) | SEEN. Scorer refuses |
| S11 | E-184, E-185, E-186, E-193 | retired, closed or registered and unscored | not scored by this lane |
| S12 | Spokane reserve case | sealed, unspent | NOT RUN (f5/spokane lane) |
| S13 | Montana reserve cases | sealed | NOT RUN |

### E. Fresh held-out checks

| Id | Check | Plan |
|---|---|---|
| F1 | Freeze-5's 2026 county and state forecasts against the October 2026 Building Permits Survey month (the year-to-date files through October less those through September), which Census had not posted when this plan was written | Registered with guards G-A to G-G, committed and pushed BEFORE any October value is read; then STOP for Paul's pre-registration email. Not scored by this lane |

Why only F1: the vintage register shows annual county permits through 2025 as the latest release, and freeze-5 fits on
them, so no newly released year exists. January to September 2026 was scored by E-189. No unseen held-out state is
left: Washington, North Carolina and Michigan were spent by E-189 and E-194, Montana is sealed and Spokane belongs to
another lane. The only permit data no one has read is what Census has not yet posted: October 2026 onward.
