# Freeze-5 published-figure diff

Against the freeze-3.3 tag (381080cc8). Every changed number, added file and removed file in docs/generated/runs, app/public/bundles, bills/results and bills/definitions, with its decision row; the full list is in figure_diff_changes_<n>.json (one row per change).

| Reason | Decision rows | Numbers changed | Files | Files added | Files removed |
|---|---|---|---|---|---|
| Combined bills rebuilt (HB 2185 on its 602(d) tiers) | D-367, D-405, D-406 | 0 | 1 | 1 | 0 |
| District public budgets, one file per scenario | D-402 | 0 | 10 | 10 | 0 |
| Funnel bundle (Unlocked, Fits, Likely built) added by lane U/F | D-391, D-405, D-406 | 0 | 2,894 | 2,894 | 0 |
| Five Lenses bundle added by lane L | D-397 | 0 | 2,894 | 2,894 | 0 |
| The F5 lever file's per-run blocks, in shards under 5 MB | D-387, D-406 | 0 | 7 | 7 | 0 |
| New Hampshire public budgets from Census and ACS inputs; every benchmark and the statutory transfer tax on the state line (D-416) | D-404, D-406, D-416 | 0 | 1 | 1 | 0 |
| Oklahoma public budgets from Census and ACS inputs, its published run and the Tax Commission's published rates | D-416, D-417 | 0 | 1 | 1 | 0 |
| Pencils observed-measure bundles added (Pennsylvania and New Hampshire) | D-389, D-401, D-403 | 0 | 3,394 | 3,394 | 0 |
| Indiana and Kansas budgets read the run their answers show | D-402, D-406 | 13,896 | 2 | 0 | 0 |
| Kansas county sales tax on materials from Publication KS-1700 (county one-time amounts, their sums and the parameter rows) | D-417 | 1,441 | 1 | 0 | 0 |
| Pennsylvania budgets on the regenerated runs (Westmoreland flood share, HB 2185) | D-402, D-405, D-406 | 11,662 | 1 | 0 | 0 |
| HB 2185 runs on its section 602(d) reading | D-405, D-406 | 15,917 | 4 | 0 | 0 |
| HB 2185 runs on its section 602(d) reading (answer choice 2 is HB 2185) | D-405, D-406 | 233 | 1 | 0 | 0 |
| HB 2185 runs on its section 602(d) reading | D-405, D-406 | 623 | 3 | 0 | 0 |
| Kansas law rows restructured: HB 2088's 60-day clock added, both acts' clocks together, and what SB 418's 30-day clock adds (D-375; New Sec. 2 dropped at its second review) | D-375 | 9 | 1 | 0 | 0 |
| Kansas SB 418 lot-size cap effect on the nested lot-share draws (D-380; the panel was built before D-380 merged) | D-380, D-375 | 2 | 1 | 0 | 0 |
| Lever file rebuilt on the 265-run F5 grid | D-387, D-400, D-405, D-406 | 49,930 | 1 | 0 | 0 |
| Pennsylvania bundles regenerated (Westmoreland's flood share) | D-405 (E-195), D-406 | 1,768 | 3 | 0 | 0 |
| Pennsylvania runs regenerated (Westmoreland's flood share moves statewide sums) | D-405 (E-195), D-406 | 910 | 6 | 0 | 0 |
| Lever pin panel: nested lot shares pinned together | D-380, D-406 | 80 | 1 | 0 | 0 |
| Westmoreland's flood share over its land | D-405 (E-195) | 130 | 1 | 0 | 0 |
| Westmoreland's flood share over its land (row 64 is 42129) | D-405 (E-195) | 12 | 1 | 0 | 0 |

No recorded reason: 0.

## Indiana and Kansas budgets read the run their answers show

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/by_attribution/gross/one_time_five_year/state/p90 | 0 | 663362231 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/one_time_five_year/state/total/p90 | 0 | 663362231 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/sensitivities/average_aid/one_time_five_year/state/p90 | 0 | 663362231 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/sensitivities/gross_attribution/one_time_five_year/state/p90 | 0 | 663362231 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/sensitivities/gross_marginal/one_time_five_year/state/p90 | 0 | 663362231 |

## Kansas county sales tax on materials from Publication KS-1700 (county one-time amounts, their sums and the parameter rows)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/one_time_five_year/sum_across_levels_not_a_budget_result/p90 | 0 | 772615949 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/one_time_five_year/sum_across_levels_not_a_budget_result/p50 | 0 | 578969286 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/one_time_five_year/sum_across_levels_not_a_budget_result/p10 | 0 | 456402776 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/by_attribution/gross/one_time_five_year/county/p90 | 0 | 109104244 |
| app/public/bundles/ks/fiscal.json | /scenarios/current_law/state/one_time_five_year/county/total/p90 | 0 | 109104244 |

## Pennsylvania budgets on the regenerated runs (Westmoreland flood share, HB 2185)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/fiscal.json | /scenarios/missing_middle_benchmark/counties/42129/one_time_five_year/municipality/total/p90 | 3611113 | 3861245 |
| app/public/bundles/pa/fiscal.json | /scenarios/missing_middle_benchmark/state/one_time_five_year/sum_across_levels_not_a_budget_result/p90 | 156061050 | 156234249 |
| app/public/bundles/pa/fiscal.json | /scenarios/missing_middle_benchmark/counties/42129/one_time_five_year/municipality/total/p50 | 893972 | 998523 |
| app/public/bundles/pa/fiscal.json | /scenarios/hb2186/counties/42129/one_time_five_year/state/total/p90 | 666136 | 764079 |
| app/public/bundles/pa/fiscal.json | /scenarios/sb1346/counties/42129/one_time_five_year/state/total/p90 | 670577 | 768326 |

## HB 2185 runs on its section 602(d) reading

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/fiscal.json | /scenarios/hb2185/state/one_time_five_year/sum_across_levels_not_a_budget_result/p90 | 164251177 | 126453923 |
| app/public/bundles/pa/fiscal.json | /scenarios/hb2185/state/by_attribution/gross/one_time_five_year/municipality/p90 | 125936530 | 96016046 |
| app/public/bundles/pa/fiscal.json | /scenarios/hb2185/state/by_attribution/net_new/one_time_five_year/municipality/p90 | 125936530 | 96016046 |
| app/public/bundles/pa/fiscal.json | /scenarios/hb2185/state/one_time_five_year/municipality/total/p90 | 125936530 | 96016046 |
| app/public/bundles/pa/fiscal.json | /scenarios/hb2185/state/sensitivities/average_aid/one_time_five_year/municipality/p90 | 125936530 | 96016046 |

## HB 2185 runs on its section 602(d) reading (answer choice 2 is HB 2185)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/answers.json | /choices/2/conditions/expansion/five_year/quantiles/p95 | 11063 | 8630 |
| app/public/bundles/pa/answers.json | /choices/2/conditions/typical/five_year/quantiles/p95 | 11063 | 8630 |
| app/public/bundles/pa/answers.json | /choices/2/conditions/expansion/five_year/p90 | 9876 | 7694 |
| app/public/bundles/pa/answers.json | /choices/2/conditions/expansion/five_year/quantiles/p90 | 9876 | 7694 |
| app/public/bundles/pa/answers.json | /choices/2/conditions/typical/five_year/p90 | 9876 | 7694 |

## HB 2185 runs on its section 602(d) reading

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| docs/generated/runs/pa_hb2185.json | /scenarios/1/increment_vs_baseline/five_year_total/p90 | 9876 | 7694 |
| docs/generated/runs/pa_hb2185_reach_uncertain.json | /five_year_total/full/p90 | 9876 | 7694 |
| docs/generated/runs/pa_hb2185_reach_uncertain.json | /five_year_total/without_the_two_cities/p90 | 9515 | 7349 |
| docs/generated/runs/pa_hb2185.json | /sensitivity/scenarios/middle/tornado/6/result_at_low | 6426 | 4526 |
| docs/generated/runs/pa_hb2185.json | /sensitivity/scenarios/middle/tornado/0/result_at_high | 8809 | 6954 |

## Kansas law rows restructured: HB 2088's 60-day clock added, both acts' clocks together, and what SB 418's 30-day clock adds (D-375; New Sec. 2 dropped at its second review)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/ks/state_panel.json | /laws/1/effect/q/2 | 472 | 1287 |
| app/public/bundles/ks/state_panel.json | /laws/1/effect/q/1 | 143 | 480 |
| app/public/bundles/ks/state_panel.json | /laws/1/effect/q/0 | 37 | 142 |

## Kansas SB 418 lot-size cap effect on the nested lot-share draws (D-380; the panel was built before D-380 merged)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/ks/state_panel.json | /laws/0/effect/q/2 | 1624 | 1642 |
| app/public/bundles/ks/state_panel.json | /laws/0/effect/q/1 | 354 | 355 |

## Lever file rebuilt on the 265-run F5 grid

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/levers.json | /emulator/adu_min_size/checks/0/full_state/2 | 14548 | 14572 |
| app/public/bundles/pa/levers.json | /emulator/adu_min_size/checks/2/full_state/2 | 13288 | 13305 |
| app/public/bundles/pa/levers.json | /emulator/adu_min_size/checks/0/full_state/1 | 8579 | 8593 |
| app/public/bundles/pa/levers.json | /emulator/adu_min_size/checks/2/estimate_state/2 | 13300 | 13314 |
| app/public/bundles/pa/levers.json | /emulator/adu_min_size/checks/0/estimate_state/2 | 14639.5 | 14652.5 |

## Pennsylvania bundles regenerated (Westmoreland's flood share)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/answers.json | /choices/0/assumptions/25/high_value | 8041.046241208226 | 0.9192712829712072 |
| app/public/bundles/pa/answers.json | /choices/0/assumptions/24/high_value | 0.9503494529286399 | 8041.046241208226 |
| app/public/bundles/pa/answers.json | /choices/0/assumptions/24/low_value | 0.5530087775783613 | 3827.6788544394612 |
| app/public/bundles/pa/answers.json | /choices/0/assumptions/25/low_value | 3827.6788544394612 | 0.6885751087969242 |
| app/public/bundles/pa/answers.json | /choices/0/assumptions/15/result_at_high | 3898 | 3940 |

## Pennsylvania runs regenerated (Westmoreland's flood share moves statewide sums)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| docs/generated/runs/pa.json | /sensitivity/scenarios/adu/tornado/25/high_value | 8041.046241208226 | 0.9192712829712072 |
| docs/generated/runs/pa_hb2186.json | /sensitivity/scenarios/adu/tornado/25/high_value | 8041.046241208226 | 0.9192712829712072 |
| docs/generated/runs/pa.json | /sensitivity/scenarios/adu/tornado/24/high_value | 0.9503494529286399 | 8041.046241208226 |
| docs/generated/runs/pa_hb2186.json | /sensitivity/scenarios/adu/tornado/24/high_value | 0.9503494529286399 | 8041.046241208226 |
| docs/generated/runs/pa.json | /sensitivity/scenarios/adu/tornado/24/low_value | 0.5530087775783613 | 3827.6788544394612 |

## Lever pin panel: nested lot shares pinned together

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| docs/generated/runs/lever_pins_42.json | /levers/commercial_by_right_scenario/pins/0/result_at_high | 15216 | 15219 |
| docs/generated/runs/lever_pins_42.json | /levers/commercial_by_right_scenario/pins/5/result_at_high | 10323 | 10326 |
| docs/generated/runs/lever_pins_42.json | /levers/commercial_by_right_scenario/pins/0/swing | 7760 | 7762 |
| docs/generated/runs/lever_pins_42.json | /levers/commercial_by_right_scenario/pins/2/result_at_high | 9014 | 9016 |
| docs/generated/runs/lever_pins_42.json | /levers/commercial_by_right_scenario/pins/2/result_at_low | 12358 | 12360 |

## Westmoreland's flood share over its land

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/pa/workspace.json | /counties/42129/policy/hb2186/added_five_year/expansion/q/2 | 150 | 172 |
| app/public/bundles/pa/workspace.json | /counties/42129/policy/hb2186/added_five_year/typical/q/2 | 150 | 172 |
| app/public/bundles/pa/workspace.json | /counties/42129/policy/sb1346/added_five_year/expansion/q/2 | 150 | 172 |
| app/public/bundles/pa/workspace.json | /counties/42129/policy/sb1346/added_five_year/typical/q/2 | 150 | 172 |
| app/public/bundles/pa/workspace.json | /counties/42129/policy/middle/added_five_year/expansion/q/2 | 243 | 259 |

## Westmoreland's flood share over its land (row 64 is 42129)

| File | Pointer | Freeze-3.3 | Freeze-5 |
|---|---|---|---|
| app/public/bundles/hero.json | /counties/PA/hb2186/expansion/rows/64/p90 | 150 | 172 |
| app/public/bundles/hero.json | /counties/PA/hb2186/typical/rows/64/p90 | 150 | 172 |
| app/public/bundles/hero.json | /counties/PA/sb1346/expansion/rows/64/p90 | 150 | 172 |
| app/public/bundles/hero.json | /counties/PA/sb1346/typical/rows/64/p90 | 150 | 172 |
| app/public/bundles/hero.json | /counties/PA/hb2186/expansion/rows/64/p50 | 52 | 62 |
