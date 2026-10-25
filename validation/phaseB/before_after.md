# Phase B before/after, final (D-292)

Final Phase B before/after: every published figure that changed, freeze-3 (as committed at 02be7210, before regeneration) against the files regenerated from the merged code (D-292). Compared value by value; reproduce metadata and timings set aside.

Published files compared: 2,923; unchanged: 2,910. Added: none. Removed: none.

## Summary

| Figure | File | Pointer | Freeze-3 | New | Difference | Percent |
|---|---|---|---|---|---|---|
| HB 2186, all ADU types, five-year P50 (brief run) | docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p50 | 7,098 | 7,084 | -14 | -0.2% |
| SB 1346, all ADU types, five-year P50 (brief run) | docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p50 | 6,935 | 6,924 | -11 | -0.16% |
| HB 2186, all ADU types, five-year P50 (bill results file) | bills/results/pa_adu_runs.json | /runs/HB 2186/total/p50 | 7,100 | 7,084 | -16 | -0.23% |
| SB 1346, all ADU types, five-year P50 (bill results file) | bills/results/pa_adu_runs.json | /runs/SB 1346/total/p50 | 6,943 | 6,924 | -19 | -0.27% |

| Group | Result |
|---|---|
| Counties and districts (medians) | 48 change; difference from -2 to 1 homes |
| States, all ADU types (diagnostic scale, carried from the D-288 list) | -0.42% to 0.0% |
| New Hampshire published files | 0 figures change; 19 values added (the single-stair site-feasibility line's quantile set) |
| Single-lever published files (lever_pins_42.json, nh.json, pa.json, pa_hb2185.json, pa_hb2185_reach_uncertain.json, pa_levers.json) | 0 figures change |
| File-size metadata (_extract/full_run_bytes, in the full list) | 6 values change |

A blank Freeze-3 or New cell means the value is not in that file: run extracts keep only the paths their briefs cite, so the all-types parts now cite the shared-lot parts, and every line in the app bundles now carries the full quantile set (P05 to P95), so the ADU type lines and New Hampshire's site-feasibility line gain values.

## Retrocasts: diagnostics

Each row is a diagnostic, not a published result and not a score. Registered records stay frozen. From the record to today's code without Phase B is the part from code changes since the record; the rest is J5 (these packages share no lots, so shared-lot removal contributes nothing). No published result pairs the parking repeal with missing middle.

| Retrocast (diagnostic) | Quantile | Record | Today's code, without Phase B | Today's code, with Phase B (J5) | Split: from code changes since record | Split: from J5 | Total difference |
|---|---|---|---|---|---|---|---|
| Portland (Residential Infill Project, 2020): diagnostic, not a published result and not a score | P50 | 2,508 | 2,591 | 2,687 | 83 | 96 | 179 |
| Portland (Residential Infill Project, 2020): diagnostic, not a published result and not a score | P10 | 992 | 991 | 1,041 | -1 | 50 | 49 |
| Portland (Residential Infill Project, 2020): diagnostic, not a published result and not a score | P90 | 13,533 | 13,765 | 13,881 | 232 | 116 | 348 |
| Minneapolis (2040 Plan, 2019): diagnostic, not a published result and not a score | P50 | 378 | 369 | 382 | -9 | 13 | 4 |
| Minneapolis (2040 Plan, 2019): diagnostic, not a published result and not a score | P10 | 118 | 117 | 122 | -1 | 5 | 4 |
| Minneapolis (2040 Plan, 2019): diagnostic, not a published result and not a score | P90 | 1,304 | 1,324 | 1,341 | 20 | 17 | 37 |

Record: validation/retrocasts/(case)/quantiles.json, registered_80pct. Today's code: validation/phaseB/retro/(case).after.json and (case).diag.json, each run with its record's command, seed and draw count (with the override-settings label that D-252 requires of these overlays).

## States, all ADU types (diagnostic scale, carried from the D-288 list)

| State FIPS | P50 freeze-3 code | P50 Phase B | Percent |
|---|---|---|---|
| 06 | 90,200 | 89,819 | -0.42% |
| 50 | 342 | 341 | -0.29% |
| 35 | 1,511 | 1,507 | -0.26% |
| 10 | 1,283 | 1,280 | -0.23% |
| 46 | 454 | 453 | -0.22% |
| 48 | 27,371 | 27,310 | -0.22% |
| 24 | 6,147 | 6,135 | -0.2% |
| 51 | 9,475 | 9,456 | -0.2% |
| 47 | 5,729 | 5,718 | -0.19% |
| 42 | 7,139 | 7,127 | -0.17% |
| 08 | 5,652 | 5,643 | -0.16% |
| 12 | 16,727 | 16,700 | -0.16% |
| 34 | 8,711 | 8,697 | -0.16% |
| 32 | 3,302 | 3,297 | -0.15% |
| 37 | 8,752 | 8,739 | -0.15% |
| 13 | 10,303 | 10,289 | -0.14% |
| 44 | 739 | 738 | -0.14% |
| 54 | 1,481 | 1,479 | -0.14% |
| 28 | 2,362 | 2,359 | -0.13% |
| 36 | 7,174 | 7,165 | -0.13% |
| 30 | 812 | 811 | -0.12% |
| 53 | 6,915 | 6,907 | -0.12% |
| 04 | 7,387 | 7,379 | -0.11% |
| 16 | 1,769 | 1,767 | -0.11% |
| 17 | 5,687 | 5,681 | -0.11% |
| 45 | 3,757 | 3,753 | -0.11% |
| 49 | 2,842 | 2,839 | -0.11% |
| 09 | 2,085 | 2,083 | -0.1% |
| 23 | 984 | 983 | -0.1% |
| 25 | 3,863 | 3,859 | -0.1% |
| 41 | 2,927 | 2,924 | -0.1% |
| 05 | 2,132 | 2,130 | -0.09% |
| 26 | 6,948 | 6,942 | -0.09% |
| 55 | 2,331 | 2,329 | -0.09% |
| 01 | 3,683 | 3,680 | -0.08% |
| 22 | 2,624 | 2,622 | -0.08% |
| 31 | 1,197 | 1,196 | -0.08% |
| 39 | 6,254 | 6,249 | -0.08% |
| 18 | 4,410 | 4,407 | -0.07% |
| 19 | 1,447 | 1,446 | -0.07% |
| 21 | 2,969 | 2,967 | -0.07% |
| 40 | 2,730 | 2,728 | -0.07% |
| 20 | 1,784 | 1,783 | -0.06% |
| 27 | 3,258 | 3,256 | -0.06% |
| 29 | 3,488 | 3,486 | -0.06% |
| 02 | 427 | 427 | 0.0% |
| 11 | 114 | 114 | 0.0% |
| 15 | 747 | 747 | 0.0% |
| 33 | 48 | 48 | 0.0% |
| 38 | 309 | 309 | 0.0% |
| 56 | 360 | 360 | 0.0% |

## Full list

| File | Pointer | Freeze-3 | New | Difference | Percent |
|---|---|---|---|---|---|
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p05 |  | 10 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p10 |  | 14 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p15 |  | 17 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p20 |  | 20 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p25 |  | 22 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p30 |  | 25 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p35 |  | 27 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p40 |  | 29 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p45 |  | 32 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p50 |  | 34 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p55 |  | 37 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p60 |  | 39 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p65 |  | 43 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p70 |  | 46 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p75 |  | 50 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p80 |  | 55 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p85 |  | 61 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p90 |  | 69 |  |  |
| app/public/bundles/nh/answers.json | /choices/5/separate_lines/0/five_year/quantiles/p95 |  | 83 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/by_year/1/p90 | 1,987 | 1,986 | -1 | -0.05% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/2/p10 | 865 | 864 | -1 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/2/p50 | 1,546 | 1,545 | -1 | -0.06% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/2/p90 | 2,688 | 2,682 | -6 | -0.22% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/3/p10 | 1,102 | 1,101 | -1 | -0.09% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/3/p50 | 1,862 | 1,859 | -3 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/3/p90 | 3,010 | 3,000 | -10 | -0.33% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/4/p10 | 1,224 | 1,222 | -2 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/4/p50 | 2,032 | 2,025 | -7 | -0.34% |
| app/public/bundles/pa/answers.json | /choices/0/by_year/4/p90 | 3,171 | 3,156 | -15 | -0.47% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/downturn/five_year/p10 | 3,100 | 3,097 | -3 | -0.1% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/downturn/five_year/p50 | 5,545 | 5,539 | -6 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/downturn/five_year/p90 | 9,384 | 9,359 | -25 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/p10 | 4,149 | 4,146 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/p50 | 7,098 | 7,084 | -14 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/p90 | 11,672 | 11,640 | -32 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p05 | 3,536 | 3,533 | -3 | -0.08% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p10 | 4,149 | 4,146 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p15 | 4,600 | 4,595 | -5 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p20 | 4,994 | 4,987 | -7 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p25 | 5,375 | 5,367 | -8 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p30 | 5,743 | 5,735 | -8 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p35 | 6,083 | 6,075 | -8 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p40 | 6,391 | 6,379 | -12 | -0.19% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p45 | 6,748 | 6,738 | -10 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p50 | 7,098 | 7,084 | -14 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p55 | 7,454 | 7,441 | -13 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p60 | 7,832 | 7,820 | -12 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p65 | 8,209 | 8,195 | -14 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p70 | 8,706 | 8,691 | -15 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p75 | 9,219 | 9,198 | -21 | -0.23% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p80 | 9,854 | 9,825 | -29 | -0.29% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p85 | 10,652 | 10,618 | -34 | -0.32% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p90 | 11,672 | 11,640 | -32 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/expansion/five_year/quantiles/p95 | 13,217 | 13,168 | -49 | -0.37% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/p10 | 4,149 | 4,146 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/p50 | 7,098 | 7,084 | -14 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/p90 | 11,672 | 11,640 | -32 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p05 | 3,536 | 3,533 | -3 | -0.08% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p10 | 4,149 | 4,146 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p15 | 4,600 | 4,595 | -5 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p20 | 4,994 | 4,987 | -7 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p25 | 5,375 | 5,367 | -8 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p30 | 5,743 | 5,735 | -8 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p35 | 6,083 | 6,075 | -8 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p40 | 6,391 | 6,379 | -12 | -0.19% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p45 | 6,748 | 6,738 | -10 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p50 | 7,098 | 7,084 | -14 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p55 | 7,454 | 7,441 | -13 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p60 | 7,832 | 7,820 | -12 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p65 | 8,209 | 8,195 | -14 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p70 | 8,706 | 8,691 | -15 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p75 | 9,219 | 9,198 | -21 | -0.23% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p80 | 9,854 | 9,825 | -29 | -0.29% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p85 | 10,652 | 10,618 | -34 | -0.32% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p90 | 11,672 | 11,640 | -32 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/conditions/typical/five_year/quantiles/p95 | 13,217 | 13,168 | -49 | -0.37% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/p10 | 1,812 | 1,810 | -2 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/p50 | 3,325 | 3,320 | -5 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/p90 | 5,701 | 5,689 | -12 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p05 | 1,507 | 1,506 | -1 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p10 | 1,812 | 1,810 | -2 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p15 | 2,051 | 2,049 | -2 | -0.1% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p20 | 2,237 | 2,235 | -2 | -0.09% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p25 | 2,431 | 2,429 | -2 | -0.08% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p30 | 2,625 | 2,622 | -3 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p35 | 2,798 | 2,795 | -3 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p40 | 2,975 | 2,972 | -3 | -0.1% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p45 | 3,149 | 3,144 | -5 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p50 | 3,325 | 3,320 | -5 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p55 | 3,516 | 3,511 | -5 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p60 | 3,704 | 3,699 | -5 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p65 | 3,916 | 3,908 | -8 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p70 | 4,178 | 4,172 | -6 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p75 | 4,471 | 4,465 | -6 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p80 | 4,771 | 4,761 | -10 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p85 | 5,167 | 5,156 | -11 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p90 | 5,701 | 5,689 | -12 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/0/five_year/quantiles/p95 | 6,500 | 6,480 | -20 | -0.31% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/p10 | 1,142 | 1,140 | -2 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/p50 | 2,011 | 2,008 | -3 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/p90 | 3,419 | 3,409 | -10 | -0.29% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p05 |  | 966 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p10 |  | 1,140 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p15 |  | 1,281 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p20 |  | 1,389 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p25 |  | 1,505 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p30 |  | 1,602 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p35 |  | 1,708 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p40 |  | 1,798 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p45 |  | 1,907 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p50 |  | 2,008 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p55 |  | 2,122 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p60 |  | 2,252 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p65 |  | 2,368 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p70 |  | 2,505 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p75 |  | 2,652 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p80 |  | 2,861 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p85 |  | 3,081 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p90 |  | 3,409 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/1/five_year/quantiles/p95 |  | 3,899 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/p10 | 457 | 456 | -1 | -0.22% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/p50 | 816 | 814 | -2 | -0.25% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/p90 | 1,417 | 1,412 | -5 | -0.35% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p05 |  | 385 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p10 |  | 456 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p15 |  | 515 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p20 |  | 565 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p25 |  | 608 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p30 |  | 649 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p35 |  | 688 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p40 |  | 728 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p45 |  | 769 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p50 |  | 814 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p55 |  | 861 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p60 |  | 904 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p65 |  | 953 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p70 |  | 1,015 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p75 |  | 1,078 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p80 |  | 1,166 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p85 |  | 1,269 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p90 |  | 1,412 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/2/five_year/quantiles/p95 |  | 1,641 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/p10 | 446 | 445 | -1 | -0.22% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/p50 | 852 | 849 | -3 | -0.35% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/p90 | 1,523 | 1,518 | -5 | -0.33% |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p05 |  | 360 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p10 |  | 445 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p15 |  | 507 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p20 |  | 562 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p25 |  | 612 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p30 |  | 658 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p35 |  | 704 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p40 |  | 754 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p45 |  | 801 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p50 |  | 849 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p55 |  | 905 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p60 |  | 958 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p65 |  | 1,018 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p70 |  | 1,081 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p75 |  | 1,153 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p80 |  | 1,240 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p85 |  | 1,354 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p90 |  | 1,518 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/separate_lines/3/five_year/quantiles/p95 |  | 1,774 |  |  |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/0/five_year/p50 | 968 | 966 | -2 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/0/five_year/p90 | 2,371 | 2,363 | -8 | -0.34% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/1/five_year/p50 | 868 | 867 | -1 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/1/five_year/p90 | 2,174 | 2,165 | -9 | -0.41% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/2/five_year/p50 | 753 | 751 | -2 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/2/five_year/p90 | 1,994 | 1,984 | -10 | -0.5% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/3/five_year/p90 | 1,055 | 1,054 | -1 | -0.09% |
| app/public/bundles/pa/answers.json | /choices/0/top_counties/4/five_year/p90 | 649 | 648 | -1 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/1/p90 | 1,944 | 1,942 | -2 | -0.1% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/2/p50 | 1,508 | 1,507 | -1 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/2/p90 | 2,622 | 2,618 | -4 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/3/p10 | 1,072 | 1,071 | -1 | -0.09% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/3/p50 | 1,822 | 1,819 | -3 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/3/p90 | 2,944 | 2,935 | -9 | -0.31% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/4/p10 | 1,192 | 1,190 | -2 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/4/p50 | 1,989 | 1,983 | -6 | -0.3% |
| app/public/bundles/pa/answers.json | /choices/1/by_year/4/p90 | 3,104 | 3,088 | -16 | -0.52% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/downturn/five_year/p10 | 3,035 | 3,033 | -2 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/downturn/five_year/p50 | 5,420 | 5,413 | -7 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/downturn/five_year/p90 | 9,170 | 9,149 | -21 | -0.23% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/p10 | 4,053 | 4,050 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/p50 | 6,935 | 6,924 | -11 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/p90 | 11,416 | 11,389 | -27 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p05 | 3,460 | 3,456 | -4 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p10 | 4,053 | 4,050 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p15 | 4,492 | 4,489 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p20 | 4,874 | 4,867 | -7 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p25 | 5,262 | 5,255 | -7 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p30 | 5,595 | 5,586 | -9 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p35 | 5,955 | 5,944 | -11 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p40 | 6,249 | 6,240 | -9 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p45 | 6,592 | 6,579 | -13 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p50 | 6,935 | 6,924 | -11 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p55 | 7,284 | 7,271 | -13 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p60 | 7,652 | 7,638 | -14 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p65 | 8,018 | 8,005 | -13 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p70 | 8,518 | 8,500 | -18 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p75 | 9,041 | 9,022 | -19 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p80 | 9,639 | 9,613 | -26 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p85 | 10,420 | 10,381 | -39 | -0.37% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p90 | 11,416 | 11,389 | -27 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/expansion/five_year/quantiles/p95 | 12,935 | 12,888 | -47 | -0.36% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/p10 | 4,053 | 4,050 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/p50 | 6,935 | 6,924 | -11 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/p90 | 11,416 | 11,389 | -27 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p05 | 3,460 | 3,456 | -4 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p10 | 4,053 | 4,050 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p15 | 4,492 | 4,489 | -3 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p20 | 4,874 | 4,867 | -7 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p25 | 5,262 | 5,255 | -7 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p30 | 5,595 | 5,586 | -9 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p35 | 5,955 | 5,944 | -11 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p40 | 6,249 | 6,240 | -9 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p45 | 6,592 | 6,579 | -13 | -0.2% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p50 | 6,935 | 6,924 | -11 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p55 | 7,284 | 7,271 | -13 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p60 | 7,652 | 7,638 | -14 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p65 | 8,018 | 8,005 | -13 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p70 | 8,518 | 8,500 | -18 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p75 | 9,041 | 9,022 | -19 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p80 | 9,639 | 9,613 | -26 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p85 | 10,420 | 10,381 | -39 | -0.37% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p90 | 11,416 | 11,389 | -27 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/conditions/typical/five_year/quantiles/p95 | 12,935 | 12,888 | -47 | -0.36% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/p10 | 1,786 | 1,784 | -2 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/p50 | 3,263 | 3,259 | -4 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/p90 | 5,592 | 5,584 | -8 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p10 | 1,786 | 1,784 | -2 | -0.11% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p15 | 2,012 | 2,009 | -3 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p20 | 2,192 | 2,190 | -2 | -0.09% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p25 | 2,383 | 2,380 | -3 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p30 | 2,572 | 2,569 | -3 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p35 | 2,745 | 2,743 | -2 | -0.07% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p40 | 2,920 | 2,915 | -5 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p45 | 3,088 | 3,083 | -5 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p50 | 3,263 | 3,259 | -4 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p55 | 3,451 | 3,446 | -5 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p60 | 3,636 | 3,631 | -5 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p65 | 3,836 | 3,831 | -5 | -0.13% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p70 | 4,110 | 4,102 | -8 | -0.19% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p75 | 4,379 | 4,371 | -8 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p80 | 4,675 | 4,667 | -8 | -0.17% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p85 | 5,065 | 5,057 | -8 | -0.16% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p90 | 5,592 | 5,584 | -8 | -0.14% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/0/five_year/quantiles/p95 | 6,365 | 6,350 | -15 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/p10 | 1,107 | 1,105 | -2 | -0.18% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/p50 | 1,955 | 1,952 | -3 | -0.15% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/p90 | 3,331 | 3,322 | -9 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p05 |  | 939 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p10 |  | 1,105 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p15 |  | 1,243 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p20 |  | 1,349 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p25 |  | 1,462 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p30 |  | 1,559 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p35 |  | 1,659 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p40 |  | 1,749 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p45 |  | 1,850 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p50 |  | 1,952 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p55 |  | 2,067 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p60 |  | 2,190 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p65 |  | 2,308 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p70 |  | 2,439 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p75 |  | 2,582 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p80 |  | 2,785 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p85 |  | 2,999 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p90 |  | 3,322 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/1/five_year/quantiles/p95 |  | 3,816 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/p50 | 793 | 791 | -2 | -0.25% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/p90 | 1,379 | 1,375 | -4 | -0.29% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p05 |  | 375 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p10 |  | 443 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p15 |  | 499 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p20 |  | 549 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p25 |  | 590 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p30 |  | 632 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p35 |  | 669 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p40 |  | 709 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p45 |  | 749 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p50 |  | 791 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p55 |  | 836 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p60 |  | 880 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p65 |  | 928 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p70 |  | 985 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p75 |  | 1,050 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p80 |  | 1,134 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p85 |  | 1,233 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p90 |  | 1,375 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/2/five_year/quantiles/p95 |  | 1,604 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/p10 | 438 | 437 | -1 | -0.23% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/p50 | 833 | 831 | -2 | -0.24% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/p90 | 1,499 | 1,494 | -5 | -0.33% |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p05 |  | 354 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p10 |  | 437 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p15 |  | 498 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p20 |  | 550 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p25 |  | 600 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p30 |  | 647 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p35 |  | 688 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p40 |  | 739 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p45 |  | 785 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p50 |  | 831 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p55 |  | 885 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p60 |  | 938 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p65 |  | 997 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p70 |  | 1,059 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p75 |  | 1,130 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p80 |  | 1,217 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p85 |  | 1,324 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p90 |  | 1,494 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/separate_lines/3/five_year/quantiles/p95 |  | 1,739 |  |  |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/0/five_year/p50 | 968 | 966 | -2 | -0.21% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/0/five_year/p90 | 2,371 | 2,363 | -8 | -0.34% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/1/five_year/p50 | 868 | 867 | -1 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/1/five_year/p90 | 2,174 | 2,165 | -9 | -0.41% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/2/five_year/p50 | 753 | 751 | -2 | -0.27% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/2/five_year/p90 | 1,994 | 1,984 | -10 | -0.5% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/3/five_year/p90 | 834 | 833 | -1 | -0.12% |
| app/public/bundles/pa/answers.json | /choices/1/top_counties/4/five_year/p90 | 649 | 648 | -1 | -0.15% |
| app/public/bundles/pa/districts/draws.json | /districts/house/008/hb2186/p90 | 81 | 80 | -1 | -1.23% |
| app/public/bundles/pa/districts/draws.json | /districts/house/008/sb1346/p90 | 81 | 80 | -1 | -1.23% |
| app/public/bundles/pa/districts/draws.json | /districts/house/013/hb2186/p90 | 257 | 256 | -1 | -0.39% |
| app/public/bundles/pa/districts/draws.json | /districts/house/013/sb1346/p90 | 257 | 256 | -1 | -0.39% |
| app/public/bundles/pa/districts/draws.json | /districts/house/018/hb2186/p90 | 247 | 246 | -1 | -0.4% |
| app/public/bundles/pa/districts/draws.json | /districts/house/018/sb1346/p90 | 247 | 246 | -1 | -0.4% |
| app/public/bundles/pa/districts/draws.json | /districts/house/026/hb2186/p50 | 107 | 106 | -1 | -0.93% |
| app/public/bundles/pa/districts/draws.json | /districts/house/026/hb2186/p90 | 400 | 398 | -2 | -0.5% |
| app/public/bundles/pa/districts/draws.json | /districts/house/026/sb1346/p50 | 107 | 106 | -1 | -0.93% |
| app/public/bundles/pa/districts/draws.json | /districts/house/026/sb1346/p90 | 400 | 398 | -2 | -0.5% |
| app/public/bundles/pa/districts/draws.json | /districts/house/027/sb1346/p90 | 41 | 42 | 1 | 2.44% |
| app/public/bundles/pa/districts/draws.json | /districts/house/029/hb2186/p90 | 289 | 287 | -2 | -0.69% |
| app/public/bundles/pa/districts/draws.json | /districts/house/029/sb1346/p90 | 289 | 287 | -2 | -0.69% |
| app/public/bundles/pa/districts/draws.json | /districts/house/031/hb2186/p90 | 245 | 244 | -1 | -0.41% |
| app/public/bundles/pa/districts/draws.json | /districts/house/031/sb1346/p90 | 245 | 244 | -1 | -0.41% |
| app/public/bundles/pa/districts/draws.json | /districts/house/033/hb2186/p90 | 70 | 69 | -1 | -1.43% |
| app/public/bundles/pa/districts/draws.json | /districts/house/043/hb2186/p90 | 78 | 77 | -1 | -1.28% |
| app/public/bundles/pa/districts/draws.json | /districts/house/043/sb1346/p90 | 78 | 77 | -1 | -1.28% |
| app/public/bundles/pa/districts/draws.json | /districts/house/053/hb2186/p90 | 178 | 177 | -1 | -0.56% |
| app/public/bundles/pa/districts/draws.json | /districts/house/053/sb1346/p90 | 178 | 177 | -1 | -0.56% |
| app/public/bundles/pa/districts/draws.json | /districts/house/061/hb2186/p90 | 216 | 215 | -1 | -0.46% |
| app/public/bundles/pa/districts/draws.json | /districts/house/061/sb1346/p90 | 216 | 215 | -1 | -0.46% |
| app/public/bundles/pa/districts/draws.json | /districts/house/074/hb2186/p90 | 230 | 229 | -1 | -0.43% |
| app/public/bundles/pa/districts/draws.json | /districts/house/074/sb1346/p90 | 230 | 229 | -1 | -0.43% |
| app/public/bundles/pa/districts/draws.json | /districts/house/086/hb2186/p90 | 52 | 51 | -1 | -1.92% |
| app/public/bundles/pa/districts/draws.json | /districts/house/086/sb1346/p90 | 52 | 51 | -1 | -1.92% |
| app/public/bundles/pa/districts/draws.json | /districts/house/087/hb2186/p90 | 138 | 137 | -1 | -0.72% |
| app/public/bundles/pa/districts/draws.json | /districts/house/087/sb1346/p90 | 138 | 137 | -1 | -0.72% |
| app/public/bundles/pa/districts/draws.json | /districts/house/089/hb2186/p50 | 26 | 27 | 1 | 3.85% |
| app/public/bundles/pa/districts/draws.json | /districts/house/089/sb1346/p50 | 26 | 27 | 1 | 3.85% |
| app/public/bundles/pa/districts/draws.json | /districts/house/113/hb2186/p90 | 20 | 21 | 1 | 5.0% |
| app/public/bundles/pa/districts/draws.json | /districts/house/113/sb1346/p90 | 20 | 21 | 1 | 5.0% |
| app/public/bundles/pa/districts/draws.json | /districts/house/129/hb2186/p90 | 80 | 79 | -1 | -1.25% |
| app/public/bundles/pa/districts/draws.json | /districts/house/129/sb1346/p90 | 80 | 79 | -1 | -1.25% |
| app/public/bundles/pa/districts/draws.json | /districts/house/138/hb2186/p90 | 146 | 145 | -1 | -0.68% |
| app/public/bundles/pa/districts/draws.json | /districts/house/138/sb1346/p90 | 146 | 145 | -1 | -0.68% |
| app/public/bundles/pa/districts/draws.json | /districts/house/141/hb2186/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/house/141/sb1346/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/house/142/hb2186/p90 | 240 | 239 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/house/142/sb1346/p90 | 240 | 239 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/house/143/hb2186/p90 | 354 | 353 | -1 | -0.28% |
| app/public/bundles/pa/districts/draws.json | /districts/house/143/sb1346/p90 | 354 | 353 | -1 | -0.28% |
| app/public/bundles/pa/districts/draws.json | /districts/house/144/hb2186/p90 | 255 | 253 | -2 | -0.78% |
| app/public/bundles/pa/districts/draws.json | /districts/house/144/sb1346/p90 | 255 | 253 | -2 | -0.78% |
| app/public/bundles/pa/districts/draws.json | /districts/house/145/hb2186/p90 | 214 | 213 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/house/145/sb1346/p90 | 214 | 213 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/house/149/hb2186/p90 | 308 | 307 | -1 | -0.32% |
| app/public/bundles/pa/districts/draws.json | /districts/house/149/sb1346/p90 | 308 | 307 | -1 | -0.32% |
| app/public/bundles/pa/districts/draws.json | /districts/house/151/hb2186/p90 | 210 | 209 | -1 | -0.48% |
| app/public/bundles/pa/districts/draws.json | /districts/house/151/sb1346/p90 | 210 | 209 | -1 | -0.48% |
| app/public/bundles/pa/districts/draws.json | /districts/house/152/hb2186/p90 | 239 | 238 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/house/152/sb1346/p90 | 239 | 238 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/house/154/hb2186/p90 | 212 | 211 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/house/154/sb1346/p90 | 212 | 211 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/house/155/hb2186/p90 | 278 | 277 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/house/155/sb1346/p90 | 278 | 277 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/house/156/hb2186/p50 | 51 | 50 | -1 | -1.96% |
| app/public/bundles/pa/districts/draws.json | /districts/house/156/hb2186/p90 | 213 | 211 | -2 | -0.94% |
| app/public/bundles/pa/districts/draws.json | /districts/house/156/sb1346/p50 | 51 | 50 | -1 | -1.96% |
| app/public/bundles/pa/districts/draws.json | /districts/house/156/sb1346/p90 | 213 | 211 | -2 | -0.94% |
| app/public/bundles/pa/districts/draws.json | /districts/house/157/hb2186/p90 | 263 | 262 | -1 | -0.38% |
| app/public/bundles/pa/districts/draws.json | /districts/house/157/sb1346/p90 | 263 | 262 | -1 | -0.38% |
| app/public/bundles/pa/districts/draws.json | /districts/house/158/hb2186/p90 | 327 | 325 | -2 | -0.61% |
| app/public/bundles/pa/districts/draws.json | /districts/house/158/sb1346/p90 | 327 | 325 | -2 | -0.61% |
| app/public/bundles/pa/districts/draws.json | /districts/house/167/hb2186/p90 | 256 | 255 | -1 | -0.39% |
| app/public/bundles/pa/districts/draws.json | /districts/house/167/sb1346/p90 | 256 | 255 | -1 | -0.39% |
| app/public/bundles/pa/districts/draws.json | /districts/house/178/hb2186/p90 | 260 | 259 | -1 | -0.38% |
| app/public/bundles/pa/districts/draws.json | /districts/house/178/sb1346/p90 | 260 | 259 | -1 | -0.38% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/004/hb2186/p90 | 434 | 433 | -1 | -0.23% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/004/sb1346/p90 | 430 | 428 | -2 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/006/hb2186/p50 | 314 | 313 | -1 | -0.32% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/006/hb2186/p90 | 926 | 924 | -2 | -0.22% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/006/sb1346/p50 | 314 | 313 | -1 | -0.32% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/006/sb1346/p90 | 926 | 924 | -2 | -0.22% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/hb2186/p10 | 67 | 66 | -1 | -1.49% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/hb2186/p50 | 216 | 215 | -1 | -0.46% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/hb2186/p90 | 573 | 570 | -3 | -0.52% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/sb1346/p10 | 67 | 66 | -1 | -1.49% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/sb1346/p50 | 216 | 215 | -1 | -0.46% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/009/sb1346/p90 | 573 | 570 | -3 | -0.52% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/010/hb2186/p50 | 318 | 317 | -1 | -0.31% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/010/hb2186/p90 | 960 | 955 | -5 | -0.52% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/010/sb1346/p50 | 318 | 317 | -1 | -0.31% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/010/sb1346/p90 | 960 | 955 | -5 | -0.52% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/012/hb2186/p50 | 239 | 238 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/012/hb2186/p90 | 740 | 738 | -2 | -0.27% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/012/sb1346/p50 | 239 | 238 | -1 | -0.42% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/012/sb1346/p90 | 740 | 738 | -2 | -0.27% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/015/hb2186/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/015/sb1346/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/016/hb2186/p90 | 664 | 661 | -3 | -0.45% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/016/sb1346/p90 | 664 | 661 | -3 | -0.45% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/017/hb2186/p90 | 693 | 691 | -2 | -0.29% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/017/sb1346/p90 | 693 | 691 | -2 | -0.29% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/018/hb2186/p90 | 447 | 446 | -1 | -0.22% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/018/sb1346/p90 | 447 | 446 | -1 | -0.22% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/019/hb2186/p90 | 850 | 845 | -5 | -0.59% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/019/sb1346/p90 | 850 | 845 | -5 | -0.59% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/020/hb2186/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/020/sb1346/p90 | 275 | 274 | -1 | -0.36% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/024/hb2186/p50 | 212 | 211 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/024/hb2186/p90 | 610 | 609 | -1 | -0.16% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/024/sb1346/p50 | 212 | 211 | -1 | -0.47% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/024/sb1346/p90 | 610 | 609 | -1 | -0.16% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/025/hb2186/p90 | 186 | 185 | -1 | -0.54% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/025/sb1346/p90 | 186 | 185 | -1 | -0.54% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/028/hb2186/p90 | 284 | 283 | -1 | -0.35% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/028/sb1346/p90 | 284 | 283 | -1 | -0.35% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/029/hb2186/p50 | 59 | 58 | -1 | -1.69% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/029/sb1346/p50 | 59 | 58 | -1 | -1.69% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/034/hb2186/p90 | 390 | 389 | -1 | -0.26% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/034/sb1346/p90 | 390 | 389 | -1 | -0.26% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/039/hb2186/p90 | 147 | 146 | -1 | -0.68% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/039/sb1346/p90 | 147 | 146 | -1 | -0.68% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/040/hb2186/p90 | 333 | 332 | -1 | -0.3% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/040/sb1346/p90 | 333 | 332 | -1 | -0.3% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/041/hb2186/p90 | 109 | 108 | -1 | -0.92% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/041/sb1346/p90 | 109 | 108 | -1 | -0.92% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/044/hb2186/p50 | 401 | 400 | -1 | -0.25% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/044/hb2186/p90 | 1,069 | 1,065 | -4 | -0.37% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/044/sb1346/p50 | 401 | 400 | -1 | -0.25% |
| app/public/bundles/pa/districts/draws.json | /districts/senate/044/sb1346/p90 | 1,069 | 1,065 | -4 | -0.37% |
| app/public/bundles/pa/districts/draws.json | /state_total/hb2186/p10 | 4,149 | 4,146 | -3 | -0.07% |
| app/public/bundles/pa/districts/draws.json | /state_total/hb2186/p50 | 7,098 | 7,084 | -14 | -0.2% |
| app/public/bundles/pa/districts/draws.json | /state_total/hb2186/p90 | 11,672 | 11,640 | -32 | -0.27% |
| app/public/bundles/pa/districts/draws.json | /state_total/sb1346/p10 | 4,053 | 4,050 | -3 | -0.07% |
| app/public/bundles/pa/districts/draws.json | /state_total/sb1346/p50 | 6,935 | 6,924 | -11 | -0.16% |
| app/public/bundles/pa/districts/draws.json | /state_total/sb1346/p90 | 11,416 | 11,389 | -27 | -0.24% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/attached_addition/p10 | 447 | 445 | -2 | -0.45% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/attached_addition/p50 | 852 | 849 | -3 | -0.35% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/attached_addition/p90 | 1,523 | 1,518 | -5 | -0.33% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/detached/p10 | 1,819 | 1,810 | -9 | -0.49% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/detached/p50 | 3,311 | 3,320 | 9 | 0.27% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/detached/p90 | 5,730 | 5,689 | -41 | -0.72% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/garage_conversion/p10 | 1,146 | 1,140 | -6 | -0.52% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/garage_conversion/p50 | 2,009 | 2,008 | -1 | -0.05% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/garage_conversion/p90 | 3,406 | 3,409 | 3 | 0.09% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/interior_conversion_or_junior_adu/p10 | 458 | 456 | -2 | -0.44% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/interior_conversion_or_junior_adu/p50 | 813 | 814 | 1 | 0.12% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/parts/interior_conversion_or_junior_adu/p90 | 1,419 | 1,412 | -7 | -0.49% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/total/p10 | 4,134 | 4,146 | 12 | 0.29% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/total/p50 | 7,100 | 7,084 | -16 | -0.23% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/HB 2186/total/p90 | 11,689 | 11,640 | -49 | -0.42% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/approval_clock_separate/p90 | 214 | 215 | 1 | 0.47% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/attached_addition/p50 | 835 | 831 | -4 | -0.48% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/detached/p10 | 1,781 | 1,784 | 3 | 0.17% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/detached/p50 | 3,248 | 3,259 | 11 | 0.34% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/detached/p90 | 5,612 | 5,584 | -28 | -0.5% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/garage_conversion/p10 | 1,112 | 1,105 | -7 | -0.63% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/garage_conversion/p50 | 1,955 | 1,952 | -3 | -0.15% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/garage_conversion/p90 | 3,323 | 3,322 | -1 | -0.03% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/interior_conversion_or_junior_adu/p10 | 445 | 443 | -2 | -0.45% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/parts/interior_conversion_or_junior_adu/p90 | 1,381 | 1,375 | -6 | -0.43% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/total/p10 | 4,032 | 4,050 | 18 | 0.45% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/total/p50 | 6,943 | 6,924 | -19 | -0.27% |
| bills/definitions/adu_hb2186_vs_sb1346.json | /results/runs/SB 1346/total/p90 | 11,426 | 11,389 | -37 | -0.32% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/attached_addition/p10 | 447 | 445 | -2 | -0.45% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/attached_addition/p50 | 852 | 849 | -3 | -0.35% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/attached_addition/p90 | 1,523 | 1,518 | -5 | -0.33% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/detached/p10 | 1,819 | 1,810 | -9 | -0.49% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/detached/p50 | 3,311 | 3,320 | 9 | 0.27% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/detached/p90 | 5,730 | 5,689 | -41 | -0.72% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/garage_conversion/p10 | 1,146 | 1,140 | -6 | -0.52% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/garage_conversion/p50 | 2,009 | 2,008 | -1 | -0.05% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/garage_conversion/p90 | 3,406 | 3,409 | 3 | 0.09% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/interior_conversion_or_junior_adu/p10 | 458 | 456 | -2 | -0.44% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/interior_conversion_or_junior_adu/p50 | 813 | 814 | 1 | 0.12% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/parts/interior_conversion_or_junior_adu/p90 | 1,419 | 1,412 | -7 | -0.49% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/total/p10 | 4,134 | 4,146 | 12 | 0.29% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/total/p50 | 7,100 | 7,084 | -16 | -0.23% |
| bills/results/pa_adu_runs.json | /runs/HB 2186/total/p90 | 11,689 | 11,640 | -49 | -0.42% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/approval_clock_separate/p90 | 214 | 215 | 1 | 0.47% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/attached_addition/p50 | 835 | 831 | -4 | -0.48% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/detached/p10 | 1,781 | 1,784 | 3 | 0.17% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/detached/p50 | 3,248 | 3,259 | 11 | 0.34% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/detached/p90 | 5,612 | 5,584 | -28 | -0.5% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/garage_conversion/p10 | 1,112 | 1,105 | -7 | -0.63% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/garage_conversion/p50 | 1,955 | 1,952 | -3 | -0.15% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/garage_conversion/p90 | 3,323 | 3,322 | -1 | -0.03% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/interior_conversion_or_junior_adu/p10 | 445 | 443 | -2 | -0.45% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/parts/interior_conversion_or_junior_adu/p90 | 1,381 | 1,375 | -6 | -0.43% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/total/p10 | 4,032 | 4,050 | 18 | 0.45% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/total/p50 | 6,943 | 6,924 | -19 | -0.27% |
| bills/results/pa_adu_runs.json | /runs/SB 1346/total/p90 | 11,426 | 11,389 | -37 | -0.32% |
| docs/generated/runs/nh.json | /_extract/full_run_bytes | 4,780,434 | 4,780,057 | -377 | -0.01% |
| docs/generated/runs/pa.json | /_extract/full_run_bytes | 9,121,282 | 9,120,905 | -377 | -0.0% |
| docs/generated/runs/pa_durability.json | /estimates/1/p50 | 163 | 160 | -3 | -1.84% |
| docs/generated/runs/pa_durability.json | /estimates/1/p90 | 256 | 251 | -5 | -1.95% |
| docs/generated/runs/pa_hb2185.json | /_extract/full_run_bytes | 9,122,096 | 9,121,719 | -377 | -0.0% |
| docs/generated/runs/pa_hb2186.json | /_extract/full_run_bytes | 9,215,424 | 9,218,770 | 3,346 | 0.04% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/1/five_year_total/p90 | 1,055 | 1,054 | -1 | -0.09% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/13/five_year_total/p90 | 209 | 208 | -1 | -0.48% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/14/five_year_total/p50 | 753 | 751 | -2 | -0.27% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/14/five_year_total/p90 | 1,994 | 1,984 | -10 | -0.5% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/22/five_year_total/p90 | 563 | 562 | -1 | -0.18% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/24/five_year_total/p50 | 27 | 26 | -1 | -3.7% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/30/five_year_total/p90 | 28 | 27 | -1 | -3.57% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/35/five_year_total/p90 | 649 | 648 | -1 | -0.15% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/39/five_year_total/p90 | 176 | 175 | -1 | -0.57% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/45/five_year_total/p50 | 968 | 966 | -2 | -0.21% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/45/five_year_total/p90 | 2,371 | 2,363 | -8 | -0.34% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/47/five_year_total/p90 | 551 | 550 | -1 | -0.18% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/5/five_year_total/p90 | 452 | 451 | -1 | -0.22% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/50/five_year_total/p90 | 114 | 113 | -1 | -0.88% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/66/five_year_total/p10 | 78 | 77 | -1 | -1.28% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/66/five_year_total/p90 | 464 | 463 | -1 | -0.22% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/8/five_year_total/p50 | 868 | 867 | -1 | -0.12% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/counties/8/five_year_total/p90 | 2,174 | 2,165 | -9 | -0.41% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/1/p90 | 1,987 | 1,986 | -1 | -0.05% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/2/p10 | 865 | 864 | -1 | -0.12% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/2/p50 | 1,546 | 1,545 | -1 | -0.06% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/2/p90 | 2,688 | 2,682 | -6 | -0.22% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p10 | 1,102 | 1,101 | -1 | -0.09% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p50 | 1,862 | 1,859 | -3 | -0.16% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p90 | 3,010 | 3,000 | -10 | -0.33% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p10 | 1,224 | 1,222 | -2 | -0.16% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p50 | 2,032 | 2,025 | -7 | -0.34% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p90 | 3,171 | 3,156 | -15 | -0.47% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p10 | 4,149 | 4,146 | -3 | -0.07% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p50 | 7,098 | 7,084 | -14 | -0.2% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p90 | 11,672 | 11,640 | -32 | -0.27% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/quantiles/p05 | 3,536 | 3,533 | -3 | -0.08% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/quantiles/p95 | 13,217 | 13,168 | -49 | -0.37% |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p10 |  | 445 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p50 |  | 849 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p90 |  | 1,518 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p10 |  | 1,810 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p50 |  | 3,320 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p90 |  | 5,689 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p10 |  | 1,140 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p50 |  | 2,008 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p90 |  | 3,409 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p10 |  | 456 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p50 |  | 814 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p90 |  | 1,412 |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/attached_addition/five_year_total/p10 | 446 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/attached_addition/five_year_total/p50 | 852 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/attached_addition/five_year_total/p90 | 1,523 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/garage_conversion/five_year_total/p10 | 1,142 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/garage_conversion/five_year_total/p50 | 2,011 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/garage_conversion/five_year_total/p90 | 3,419 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p10 | 457 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p50 | 816 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p90 | 1,417 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/140/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 275 | 274 | -1 | -0.36% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/142/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 354 | 353 | -1 | -0.28% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/148/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 308 | 307 | -1 | -0.32% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/154/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 278 | 277 | -1 | -0.36% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/155/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 51 | 50 | -1 | -1.96% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/156/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 263 | 262 | -1 | -0.38% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/157/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 327 | 325 | -2 | -0.61% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/166/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 256 | 255 | -1 | -0.39% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/177/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 260 | 259 | -1 | -0.38% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/25/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 107 | 106 | -1 | -0.93% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/25/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 400 | 398 | -2 | -0.5% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/28/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 289 | 287 | -2 | -0.69% |
| docs/generated/runs/pa_hb2186.json | /district_increments/lower/88/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 26 | 27 | 1 | 3.85% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/11/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 239 | 238 | -1 | -0.42% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/11/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 740 | 738 | -2 | -0.27% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/15/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 664 | 661 | -3 | -0.45% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/16/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 693 | 691 | -2 | -0.29% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/17/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 447 | 446 | -1 | -0.22% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/18/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 850 | 845 | -5 | -0.59% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/23/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 212 | 211 | -1 | -0.47% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/23/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 610 | 609 | -1 | -0.16% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/28/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 59 | 58 | -1 | -1.69% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/43/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 401 | 400 | -1 | -0.25% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/43/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 1,069 | 1,065 | -4 | -0.37% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/5/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 314 | 313 | -1 | -0.32% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/5/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 926 | 924 | -2 | -0.22% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p10 | 67 | 66 | -1 | -1.49% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 216 | 215 | -1 | -0.46% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 573 | 570 | -3 | -0.52% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/9/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 318 | 317 | -1 | -0.31% |
| docs/generated/runs/pa_hb2186.json | /district_increments/upper/9/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 960 | 955 | -5 | -0.52% |
| docs/generated/runs/pa_hb2186.json | /scenarios/0/increment_vs_baseline/five_year_total/p10 | 1,812 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /scenarios/0/increment_vs_baseline/five_year_total/p50 | 3,325 |  |  |  |
| docs/generated/runs/pa_hb2186.json | /scenarios/0/increment_vs_baseline/five_year_total/p90 | 5,701 |  |  |  |
| docs/generated/runs/pa_lenses.json | /results/6/checks/10/homes_share/red | 0.036 | 0.037 | 0.001 | 2.78% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/10/value | 0.9706675231243578 | 0.9706551783264747 | -1.2e-05 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/11/value | 0.01722432339842412 | 0.017223079561042524 | -1e-06 | -0.01% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/13/value | 0.023748699946503495 | 0.023750376593188613 | 2e-06 | 0.01% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/18/value | 0.4630926086320113 | 0.46307114993256004 | -2.1e-05 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/19/value | 0.7015615444960732 | 0.7016444100228346 | 8.3e-05 | 0.01% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/21/value | 0.9633137389531381 | 0.9633220406124994 | 8e-06 | 0.0% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/23/value | -5.341521515690624 | -5.3417347067270065 | -0.000213 | 0.0% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/24/value | -0.06458344592383101 | -0.06447295735994471 | 0.00011 | -0.17% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/28/value | 0.056155063291139236 | 0.05604430379746835 | -0.000111 | -0.2% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/3/value | 0.011552550014088475 | 0.011575381140598532 | 2.3e-05 | 0.2% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/5/value | 0.9622084264052936 | 0.9621958984483504 | -1.3e-05 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/8/value | -0.006855429941760881 | -0.006854766803840881 | 1e-06 | -0.01% |
| docs/generated/runs/pa_lenses.json | /results/6/checks/9/value | -157.584789311408 | -157.64163237311385 | -0.056843 | 0.04% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/districts/0/most_homes/0/homes_p50/value | 107 | 106 | -1 | -0.93% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/districts/1/most_homes/0/homes_p50/value | 401 | 400 | -1 | -0.25% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/districts/1/most_homes/1/homes_p50/value | 318 | 317 | -1 | -0.31% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/districts/1/most_homes/2/homes_p50/value | 314 | 313 | -1 | -0.32% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/homes_added/p10/value | 4,149 | 4,146 | -3 | -0.07% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/homes_added/p50/value | 7,098 | 7,084 | -14 | -0.2% |
| docs/generated/runs/pa_lenses.json | /results/6/impact/homes_added/p90/value | 11,672 | 11,640 | -32 | -0.27% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/10/value | 0.9720204939569101 | 0.972009293354375 | -1.1e-05 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/11/value | 0.016899859870380105 | 0.0168982465369104 | -2e-06 | -0.01% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/13/value | 0.024046177482556347 | 0.02404820502397033 | 2e-06 | 0.01% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/18/value | 0.46482224073805206 | 0.46480211635745183 | -2e-05 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/19/value | 0.7013231518083107 | 0.7014076409185941 | 8.4e-05 | 0.01% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/21/value | 0.9671729847186191 | 0.9671855343858097 | 1.3e-05 | 0.0% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/23/value | -5.333980102055096 | -5.3341901812489185 | -0.00021 | 0.0% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/24/value | -0.06490127659763498 | -0.0647886232010819 | 0.000113 | -0.17% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/28/value | 0.054865506329113925 | 0.054778481012658226 | -8.7e-05 | -0.16% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/3/value | 0.02350396539293439 | 0.023108030040439053 | -0.000396 | -1.68% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/5/value | 0.9663135960472683 | 0.9663051036700916 | -8e-06 | -0.0% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/8/value | -0.006873708180066565 | -0.006873049272312821 | 1e-06 | -0.01% |
| docs/generated/runs/pa_lenses.json | /results/7/checks/9/value | -156.91329479768785 | -156.97071716640366 | -0.057422 | 0.04% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/districts/0/most_homes/0/homes_p50/value | 107 | 106 | -1 | -0.93% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/districts/1/most_homes/0/homes_p50/value | 401 | 400 | -1 | -0.25% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/districts/1/most_homes/1/homes_p50/value | 318 | 317 | -1 | -0.31% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/districts/1/most_homes/2/homes_p50/value | 314 | 313 | -1 | -0.32% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/homes_added/p10/value | 4,053 | 4,050 | -3 | -0.07% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/homes_added/p50/value | 6,935 | 6,924 | -11 | -0.16% |
| docs/generated/runs/pa_lenses.json | /results/7/impact/homes_added/p90/value | 11,416 | 11,389 | -27 | -0.24% |
| docs/generated/runs/pa_levers.json | /_extract/full_run_bytes | 9,832,263 | 9,832,339 | 76 | 0.0% |
| docs/generated/runs/pa_sb1346.json | /_extract/full_run_bytes | 9,318,342 | 9,321,686 | 3,344 | 0.04% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/1/five_year_total/p90 | 834 | 833 | -1 | -0.12% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/13/five_year_total/p90 | 209 | 208 | -1 | -0.48% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/14/five_year_total/p50 | 753 | 751 | -2 | -0.27% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/14/five_year_total/p90 | 1,994 | 1,984 | -10 | -0.5% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/22/five_year_total/p90 | 563 | 562 | -1 | -0.18% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/24/five_year_total/p50 | 27 | 26 | -1 | -3.7% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/30/five_year_total/p90 | 28 | 27 | -1 | -3.57% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/35/five_year_total/p90 | 649 | 648 | -1 | -0.15% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/39/five_year_total/p90 | 176 | 175 | -1 | -0.57% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/45/five_year_total/p50 | 968 | 966 | -2 | -0.21% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/45/five_year_total/p90 | 2,371 | 2,363 | -8 | -0.34% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/47/five_year_total/p90 | 551 | 550 | -1 | -0.18% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/5/five_year_total/p90 | 452 | 451 | -1 | -0.22% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/66/five_year_total/p10 | 78 | 77 | -1 | -1.28% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/66/five_year_total/p90 | 464 | 463 | -1 | -0.22% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/8/five_year_total/p50 | 868 | 867 | -1 | -0.12% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/counties/8/five_year_total/p90 | 2,174 | 2,165 | -9 | -0.41% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/1/p90 | 1,944 | 1,942 | -2 | -0.1% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/2/p50 | 1,508 | 1,507 | -1 | -0.07% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/2/p90 | 2,622 | 2,618 | -4 | -0.15% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p10 | 1,072 | 1,071 | -1 | -0.09% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p50 | 1,822 | 1,819 | -3 | -0.16% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/3/p90 | 2,944 | 2,935 | -9 | -0.31% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p10 | 1,192 | 1,190 | -2 | -0.17% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p50 | 1,989 | 1,983 | -6 | -0.3% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/by_year/4/p90 | 3,104 | 3,088 | -16 | -0.52% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p10 | 4,053 | 4,050 | -3 | -0.07% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p50 | 6,935 | 6,924 | -11 | -0.16% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/p90 | 11,416 | 11,389 | -27 | -0.24% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/quantiles/p05 | 3,460 | 3,456 | -4 | -0.12% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/increment_vs_baseline/five_year_total/quantiles/p95 | 12,935 | 12,888 | -47 | -0.36% |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p10 |  | 437 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p50 |  | 831 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/attached_addition/five_year_total/p90 |  | 1,494 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p10 |  | 1,784 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p50 |  | 3,259 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p90 |  | 5,584 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p10 |  | 1,105 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p50 |  | 1,952 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/garage_conversion/five_year_total/p90 |  | 3,322 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p10 |  | 443 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p50 |  | 791 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_all_types_scenario/parts_on_shared_lots/interior_conversion_or_junior_adu/five_year_total/p90 |  | 1,375 |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/attached_addition/five_year_total/p10 | 438 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/attached_addition/five_year_total/p50 | 833 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/attached_addition/five_year_total/p90 | 1,499 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/garage_conversion/five_year_total/p10 | 1,107 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/garage_conversion/five_year_total/p50 | 1,955 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/garage_conversion/five_year_total/p90 | 3,331 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p10 | 443 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p50 | 793 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /adu_types_variant/components/interior_conversion_or_junior_adu/five_year_total/p90 | 1,379 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/140/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 275 | 274 | -1 | -0.36% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/142/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 354 | 353 | -1 | -0.28% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/148/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 308 | 307 | -1 | -0.32% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/154/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 278 | 277 | -1 | -0.36% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/155/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 51 | 50 | -1 | -1.96% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/156/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 263 | 262 | -1 | -0.38% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/157/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 327 | 325 | -2 | -0.61% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/166/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 256 | 255 | -1 | -0.39% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/177/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 260 | 259 | -1 | -0.38% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/25/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 107 | 106 | -1 | -0.93% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/25/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 400 | 398 | -2 | -0.5% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/28/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 289 | 287 | -2 | -0.69% |
| docs/generated/runs/pa_sb1346.json | /district_increments/lower/88/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 26 | 27 | 1 | 3.85% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/11/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 239 | 238 | -1 | -0.42% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/11/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 740 | 738 | -2 | -0.27% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/15/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 664 | 661 | -3 | -0.45% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/16/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 693 | 691 | -2 | -0.29% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/17/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 447 | 446 | -1 | -0.22% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/18/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 850 | 845 | -5 | -0.59% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/23/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 212 | 211 | -1 | -0.47% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/23/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 610 | 609 | -1 | -0.16% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/28/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 59 | 58 | -1 | -1.69% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/43/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 401 | 400 | -1 | -0.25% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/43/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 1,069 | 1,065 | -4 | -0.37% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/5/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 314 | 313 | -1 | -0.32% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/5/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 926 | 924 | -2 | -0.22% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p10 | 67 | 66 | -1 | -1.49% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 216 | 215 | -1 | -0.46% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/8/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 573 | 570 | -3 | -0.52% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/9/homes_added_five_year/adu_all_types/homes_added_five_year/p50 | 318 | 317 | -1 | -0.31% |
| docs/generated/runs/pa_sb1346.json | /district_increments/upper/9/homes_added_five_year/adu_all_types/homes_added_five_year/p90 | 960 | 955 | -5 | -0.52% |
| docs/generated/runs/pa_sb1346.json | /scenarios/0/increment_vs_baseline/five_year_total/p10 | 1,786 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /scenarios/0/increment_vs_baseline/five_year_total/p50 | 3,263 |  |  |  |
| docs/generated/runs/pa_sb1346.json | /scenarios/0/increment_vs_baseline/five_year_total/p90 | 5,592 |  |  |  |
