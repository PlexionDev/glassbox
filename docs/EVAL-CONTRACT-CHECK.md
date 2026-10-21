# Evaluation contract check (P0)

Spec: docs/MODEL-V2-SPEC.md, sections 0 and P0. Registry: validation/eval_contract.json. Saved forecasts: data/eval/ (git-ignored), with SHA-256 hashes in validation/eval_forecasts_manifest.json. Command: `make eval-recompute`.

This file records the check that came before the build. For every number on the humming scorecard (`make humming`, docs/HUMMING.md) and every result of T3 (E-174), T3b (E-178) and E-177, it gives the definitions behind the number, whether its forecasts were saved, and whether it could be recomputed from saved forecasts. Each number has two answers: **before** P0 (as of 1b5ccbcc) and **after** P0 (this branch).

- **yes**: recomputes from saved forecasts (or, for a number that is not a forecast score, from its committed evidence file).
- **partly**: recomputes only from saved aggregates or from part of the forecasts, or the saved file sits outside the repository with no recorded hash.
- **no**: needs a rerun.

No stored score was changed. Each forecast file was saved from a **reproduction** run with the recorded seed and code, and every reproduction matched its stored result exactly (see "Reproductions"). No sealed data was opened, nor the locked test set, Raleigh, Grand Rapids or the Spokane note. Masked states (WA, NC, MI, MT) appear only inside the back-test forecasts. For those states the recompute prints pass/fail and a salted hash, never a value.

## Summary

| | yes | partly | no | total |
|---|---|---|---|---|
| Before P0 | 5 | 22 | 10 | 37 |
| After P0 | 34 | 3 | 0 | 37 |
| After P0b (placebos saved) | 36 | 1 | 0 | 37 |

`make eval-recompute` checks 99 contract entries (numbers and whole blocks) against their stored values, plus one pass/fail line for each masked state. All match. Of these entries:

- 94 recompute from saved forecasts.
- 5 are not forecast scores (kind `committed`): humming criteria 5 to 8 and E-177's golden check. They are rebuilt from their committed evidence and counted separately.

The recomputed documents hold only the rebuilt blocks; nothing is copied from a stored file into a compared value. Humming's other inputs are read as committed and listed under each number's provenance: lots, releases, city, card, E-107/E-108c, Sobol, levers and the D-207 breakdowns.

Still **partly** after P0, and why (items 2 and 3 resolved in P0b, below):
1. **Humming criterion 2, "retrocasts beat their simple benchmark in 3 of 6."** The model side recomputes from saved quantiles. The benchmark side is a stored interval score whose point comparator appears only in text (validation/calibration_card.json `no_reform_comparator`).
2. **Humming criterion 7 (a) and (c): placebo centring and power.** These are placebo effect estimates (E-107, E-108c), not forecast scores. Only their summaries are saved (validation/experiments/e108c/power.json). Saving the placebo distributions would need an E-107 rerun with a dump.
3. **The humming status roll-up (2 met, 4 not met, 2 not yet measurable).** It recomputes end to end, but its criterion 7 input is the placebo summary from item 2.

## Definitions per test

| Test (registry id) | Outcome | Horizon | Data vintage | Score formula | Weights | Case set |
|---|---|---|---|---|---|---|
| Baseline back-test, all origins (`backtest_loo`): E-058 table, D-143 cells, E-138 builder table | Census BPS county permits, all sizes; five-year total and each year; state = sum over counties with five actual years | 5 years after the origin; years 1-5 | permits_county_annual.parquet 94ed0d88…; early permits 3d0d9ae5…; calibration rows b22597f1…; baseline.yaml 8e00a937…; sealed list 60c85d1f… | mean/median abs log error; median signed log error; MASE; 80% interval score on log(units + 1); pinball; coverage of central ranges 10-90%; mid-rank PIT; paired differences, SE clustered by state, block bootstrap (2,000, seed 58); E-058 verdict | equal per county-origin (state rows per state-origin) | origins 2010-2014, 2016, 2018, 2019; sealed county-years dropped; 1,000 draws, production seed |
| Rolling-origin back-test (`backtest_rolling`): the gating rows of criterion 1 | as above | as above | as above | as above | as above | origins 2016, 2018, 2019; widths only from outcomes seen by each origin (D-206) |
| Cycle bias (`cycle_bias`, E-108b) | five-year county totals | 5 years | as above | median signed log error, by window and type; state-cluster bootstrap (2,000, seed 143) | equal per county-origin | origins 2005-2020; windows full, bust, expansion, E-058 |
| Humming report (`humming`) | per criterion (docs/TUNING-PROGRAM.md) | per criterion | committed inputs hashed in validation/humming.json | pipeline/humming.py (state-cluster bootstraps, 2,000, seed 143) | per criterion | held-out rows gate; tuning retrocasts shown apart |
| Tuning retrocasts (`retrocasts`) | each case's quantity (card) | case window | each case's as-of folder | linear 80% interval score vs the stated comparator | one per case | six tuning cases (in-sample) |
| T3 (`t3_e174`) | BPS county permits by type (1, 2, 3-4), 3-year sums; levels: 5-year totals; rate: 1-4 unit log change 2021 to 2023 | 3 years / 5 years / 2021-2023 | data/t3_acs manifest 1c546db4…; permits 94ed0d88…; Treasury c9711d5b…; HPI 4737e6b4… | D-211 gates via turbo/src/t3.ts noWorse: interval score (1% county, 3% state), bias (0.02), coverage gap (2 / 3 points), 2-SE guard; rate check; k test | equal per county-origin-type | origins 2012, 2014-2021; 45 states; masked states never run; locked and sealed dropped; seed 20261021, 100 draws |
| T3b (`t3b_e178`) | as T3 | as T3 | as T3 | as T3, no k test | as T3 | as T3; registration d6ed0ad8 |
| E-177 (`e177`) | each held-out place's share of its county's 2020-2024 permits | 2020-2024 | BPS place files 2020-2024 (concatenated 596444b9…); block assignment b5c30ac4…; ACS density c0cff966… / 49fc0816… | randomized-PIT 80% coverage pooled and by class, SE clustered by state; pass rule; D-229 district comparison | equal per place | places wholly inside one House district with a 2020 population; sealed and masked dropped on identifiers; seed 177, 2,000 simulations |

Full hashes, commands and seeds are in validation/eval_contract.json.

## Numbers

Paths: BT = validation/baseline_benchmarks*.json; HR = validation/baseline_humming_rows*.json; DE = data/eval/.

| # | Number (stored value) | Test | Forecasts saved before | Before | After | Saved forecasts after |
|---|---|---|---|---|---|---|
| H1 | Criterion 1: county five-year 80% coverage, gating (0.780) | backtest_rolling | no: per-state hit counts only (HR rolling `cells`) | partly | yes | DE/backtest_rolling/forecasts.jsonl.gz |
| H2 | Criterion 1: state five-year 80% coverage, gating (0.940) | backtest_rolling | partly: state p10/p90 rounded to 0.001 (HR rolling `state_rows`) | partly | yes | same |
| H3 | Criterion 1: state five-year 50% coverage (0.617) | backtest_rolling | no: p25/p75 not saved; hit counts only | partly | yes | same |
| H4a | Criterion 1 beside figure: county 80%, all origins (0.727) | backtest_loo | no: hit counts only (HR `cells`) | partly | yes | DE/backtest_loo/forecasts.jsonl.gz |
| H4b | Criterion 1 beside figure: state 80%, all origins (0.749) | backtest_loo | partly: state rows | partly | yes | same |
| H5 | Criterion 2: county 80% interval score vs avg5, last3, last1, drift, trend10, builder (ties, beats ×5) | backtest_loo | no: summary table only (BT) | no | yes | same |
| H6 | Criterion 2: retrocasts beat their simple benchmark in 3 of 6 | retrocasts | yes, model side: validation/retrocasts/<case>/quantiles.json; benchmark: stored scores | partly | partly | committed quantiles (unchanged) |
| H7 | Criterion 3: state, model - last1 = -0.0356 (SE 0.0073) | backtest_loo | yes: state rows (HR `state_rows`) | yes | yes | DE/backtest_loo (state rows rebuilt from unrounded forecasts) |
| H8 | Criterion 3: county, model - last3 = -0.0014 (SE 0.0008, ties) | backtest_loo | no | no | yes | DE/backtest_loo |
| H9 | Criterion 4: bias overall +0.184, rural +0.154, suburban +0.256, urban +0.315 | backtest_loo | partly: the E-108b rows file in another checkout's outputs/ reproduces it (hash recorded) | partly | yes | DE/backtest_loo; DE/cycle_bias |
| H10 | Criterion 4 cycle: full +0.000, bust -0.581, expansion +0.188 | cycle_bias | partly: rows file outside the repo; SHA-256 in validation/baseline_cycle_bias.json | partly | yes | DE/cycle_bias/backtest_2005_2020.json.gz |
| H11 | Criterion 5: directions 5 of 6; conclusive estimates 0 of 0 | humming | not a forecast score: card actuals, no-reform references (pipeline/humming.py), E-107 labels | yes | yes | committed evidence |
| H12 | Criterion 7: (a) centred 5 of 9; (c) powered none, separating 0 | e107_placebos | not a forecast score: placebo summaries only (validation/experiments/e108c/power.json) | partly | yes (P0b) | DE/e107_placebos/placebos.json.gz |
| H13 | Criterion 7: seeds 12 of 12 panels | humming | not a forecast score: validation/sensitivity_sobol.json | yes | yes | committed evidence |
| H14 | Criterion 8: 9 of 9 modeled levers pass | humming | not a forecast score: levers/*.yaml | yes | yes | committed evidence |
| H15 | Roll-up: 2 met, 4 not met, 2 not yet measurable | humming | derived | partly | yes (P0b) | (follows H1-H14) |
| H16 | Criterion 1 other gating rows: city 0.789; eligible lots; releases | humming | yes: validation/e056_city_quantiles.json, eligible_lots_validation.json production_ranges, release_validation_states.json holdout ranges | yes | yes | committed saved quantiles |
| T3-1 | T3 county gates: interval score 4.3911 vs 3.0724, bias -0.1549 vs 0.0967, coverage 0.6136 vs 0.8482 | t3_e174 | partly: outputs/turbo/t3/rows.json in the stageT/t3b checkout (git-ignored, no hash) | partly | yes | DE/t3_e174/rows.json.gz |
| T3-2 | T3 state gates (interval score 1.9917 vs 1.889) and missing-middle state rows | t3_e174 | partly: same rows.json | partly | yes | same |
| T3-3 | T3 levels arm: 3.1341 vs 3.0388 | t3_e174 | partly: same rows.json | partly | yes | same |
| T3-4 | T3 rate check: inside 30 of 42 (0.714); 1.4494 vs 0.8722 | t3_e174 | no: per-state ranges only rounded in the results; draws need data-derived noise | no | yes | DE/t3_e174/extra.json.gz |
| T3-5 | T3 pass-through k test: 4.4447 / 4.3698 vs 4.4; centre 0.75 | t3_e174 | no: per-row k-arm ranges not saved | no | yes | DE/t3_e174/ktest.json.gz |
| T3-6 | T3 no-apartments check: pass | t3_e174 | not a forecast score (5+ share 0 by construction); observed excesses not saved | no | yes | DE/t3_e174/extra.json.gz |
| T3-7 | T3 retrocasts: log errors and interval scores, four cases | t3_e174 | partly: ranges rounded in the results | partly | yes | same |
| T3-8 | T3 verdict: primary gates fail (primary_pass_d211 false) | t3_e174 | derived | partly | yes | (follows T3-1, T3-2) |
| T3b-1 | T3b county gates: 3.3152 vs 3.0724, bias 0.0554 vs 0.0967, coverage 0.6499 vs 0.8482 | t3b_e178 | partly: outputs/turbo/t3b/rows.json, same checkout | partly | yes | DE/t3b_e178/rows.json.gz |
| T3b-2 | T3b state gates: 1.8945 vs 1.889; coverage 87% vs 89%; bias fails | t3b_e178 | partly | partly | yes | same |
| T3b-3 | T3b levels arm: 3.0754 vs 3.0388 | t3b_e178 | partly | partly | yes | same |
| T3b-4 | T3b rate check: 39 of 42 (0.929); 0.9189 vs 0.8722 | t3b_e178 | no | no | yes | DE/t3b_e178/extra.json.gz |
| T3b-5 | T3b no-apartments check: pass | t3b_e178 | not a forecast score | no | yes | same |
| T3b-6 | T3b retrocasts: log errors and interval scores, four cases | t3b_e178 | partly: rounded | partly | yes | same |
| T3b-7 | T3b verdict: fails, layer shelved | t3b_e178 | derived | partly | yes | (follows T3b-1, T3b-2) |
| E-1 | E-177 randomized-PIT 80% coverage: pooled 0.7253 (SE 0.0096); rural 0.7483, suburban 0.6859, urban 0.6855 | e177 | no: summaries only | no | yes | DE/e177/units.jsonl.gz |
| E-2 | E-177 reported: closed interval 0.733; zero-permit units 2,081 (0.9149, 0.6977) | e177 | no | no | yes | same |
| E-3 | E-177 D-229: 0 districts where SB 1346 exceeds HB 2186 | e177 | partly: bill runs in the stageG/e177 checkout's outputs/e177_d229, no hash at score time | partly | yes | DE/e177/d229_districts.json.gz (run hashes inside) |
| E-4 | E-177 sums per draw ok; goldens identical | e177 | check records, not forecast scores: run checks (other checkout), validation/experiments/e177/golden_field_diff.json | partly | yes | same; committed diff file |
| E-5 | E-177 pass | e177 | derived | no | yes | (follows E-1 to E-4) |

## Reproductions

Every save reran the stored score with its recorded seed and code and compared the result with the stored file. Every reproduction matched. Commands, commits and hashes are in validation/eval_forecasts_manifest.json.

| Test | Rerun | Result |
|---|---|---|
| backtest_loo | the builder-table command plus `--eval-forecasts`, then the same command without the builder rule | validation/baseline_benchmarks_builder.json and validation/baseline_benchmarks.json byte-identical; both humming rows files identical except their recorded output path |
| backtest_rolling | the rolling command plus `--eval-forecasts` | byte-identical; humming rows as above |
| cycle_bias | pipeline/cycle_bias.py COMMAND | rows file SHA-256 equals the recorded cc2d9885… |
| e177 | score_e177's loop with seed 177 (pipeline/eval_forecasts.py) | score blocks equal the stored ones |
| t3_e174 | at d7647017 with the stored draws: k test pass, then score pass, with write-only dump lines | t3_results.json byte-identical; centre.json byte-identical. A rerun without the dump lines was also byte-identical |
| t3b_e178 | tree of 34589be9 plus tools/eval/t3b_dump.patch, score pass on the stored draws | byte-identical once code_commit and registration_commit are swapped back (see finding 2). A rerun at 34589be9 without the dump lines was byte-identical |

## Findings

1. **validation/humming.json has stale input hashes.** Its hashes for validation/locked_test_set.json and validation/retrocasts/fresh_cases.json do not match the committed files: those files changed after the last `make humming`. The criteria, rows and summaries recompute exactly, so no scorecard number is affected. The contract compares the criteria and summary, not the hash list. A fresh `make humming` would refresh the hashes.
2. **T3b's guard needed a scratch repository.** T3b's score pass refuses an uncommitted change and any dependency that differs from its registration commit. The rerun with the dump lines therefore used a fresh local repository: the tree of 34589be9, verified file by file, plus 10 added lines (hash in the manifest). In the rerun's results, only code_commit and registration_commit differ, because they name that repository's commit.
3. **T3's results do not record a code commit.** The contract uses the results commit d7647017. cli/turbo-t3.ts has not changed since the scoring run.
4. **E-177's D-229 runs were not hashed when scored.** The district ranges were saved from the runs at the recorded runs_dir, and their hashes are recorded now.
5. **The T3b dump is a patch file.** The dump lines are kept in tools/eval/t3b_dump.patch and applied only in the scratch repository, so cli/turbo-t3b.ts on this branch stays as registered and its guard still passes. cli/turbo-t3.ts, which has no such guard, carries its dump lines directly, gated by `EVAL_FORECASTS_OUT`.
6. **Saving requires a clean tracked tree, and the recompute checks each save.** The manifest's code_commit for the back-test, cycle and E-177 saves names the committed code. The recompute refuses any file whose last save was not an exact reproduction. Hashes are recorded both for each compressed file and for its content, so a different gzip build does not break the check.
7. **The T3/T3b draws were reused, not regenerated.** They come from the stageT/t3b checkout's outputs. Their hashes are recorded in the manifest (`stored_inputs_sha256`), and the reruns' byte-identical results tie them to the stored scores.

## P0b (2026-10-21)

1. **Placebos.** E-107 was rerun with its scored code (pipeline/e107_pooled.py, unchanged since the E-108c score) and seed 107, through `pipeline/e108c_placebo_power.rerun_e107`. The rerun reproduced validation/experiments/e107/results.json exactly, for cases and pools in both variants. The E-108c document built from the saved placebo effects equals validation/experiments/e108c/power.json exactly, so centring and power match. The placebo effects are saved as data/eval/e107_placebos/placebos.json.gz, with their hash in the manifest. `make eval-recompute` now rebuilds criterion 7 from them (test `e107_placebos`). The scoring script was split into `rerun_e107` and `build` with no change to its computation.
2. **Humming hashes.** The two stale input hashes in validation/humming.json are refreshed. The cause is recorded beside them in `inputs_notes`: the D-232 commits 4e40c2e4 and 8fafad87 changed both files. Neither file was inspected for this.
3. **Both standards (D-243).** Every coverage row of criterion 1 now carries a `standards` field, as do the D-207 breakdown rows and the non-inferiority part of criterion 3. Each shows D-211 (band 70-90% with the 2-SE guard; the SE is taken from the 95% state-cluster interval) and protocol v2 (75-85% for 80% ranges, judged on the point estimate; no 50% target). docs/HUMMING.md shows both, labelled, beside the status as scored. The registry tags each coverage and non-inferiority number with its standard, and `make eval-recompute` prints both beside it. Every past result, all registered before D-243, shows "v2: margin not declared (registered before D-243)". No status or verdict changed.
