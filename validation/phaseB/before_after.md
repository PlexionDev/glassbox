# Phase B before/after (D-288)

Phase B before/after: every run-file figure that differs between the freeze-3 code (origin/phase3/cross-validation 9958878f) and the shared-lot code (stageB/shared-lots), same data, seed and draws; --sensitivity skip; reproduce metadata set aside. Not yet approved: published briefs and bundles are not regenerated (Paul approves this list first).

## Single-lever runs

- HB 2185 (missing middle, unit cap 4, market parking: one lever): identical
- Pennsylvania current law and the five benchmark presets (each one lever): identical
- New Hampshire current law and the five benchmark presets (each one lever): identical

## Combined results

### HB 2186 (every ADU type)

238 values change. Five-year totals and parts (P10 / P50 / P90):

| Figure | Before | After |
|---|---|---|
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p10 | 4149 | 4146 |
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p50 | 7098 | 7084 |
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p90 | 11672 | 11640 |
| adu_all_types_scenario.parts.attached_addition.p10 | 446 | 445 |
| adu_all_types_scenario.parts.attached_addition.p50 | 852 | 849 |
| adu_all_types_scenario.parts.attached_addition.p90 | 1523 | 1518 |
| adu_all_types_scenario.parts.detached.p10 | 1812 | 1810 |
| adu_all_types_scenario.parts.detached.p50 | 3325 | 3320 |
| adu_all_types_scenario.parts.detached.p90 | 5701 | 5689 |
| adu_all_types_scenario.parts.garage_conversion.p10 | 1142 | 1140 |
| adu_all_types_scenario.parts.garage_conversion.p50 | 2011 | 2008 |
| adu_all_types_scenario.parts.garage_conversion.p90 | 3419 | 3409 |
| adu_all_types_scenario.parts.interior_conversion_or_junior_adu.p10 | 457 | 456 |
| adu_all_types_scenario.parts.interior_conversion_or_junior_adu.p50 | 816 | 814 |
| adu_all_types_scenario.parts.interior_conversion_or_junior_adu.p90 | 1417 | 1412 |

### SB 1346 (every ADU type on the lots it reaches, plus the 14-day clause)

229 values change. Five-year totals and parts (P10 / P50 / P90):

| Figure | Before | After |
|---|---|---|
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p10 | 4053 | 4050 |
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p50 | 6935 | 6924 |
| adu_all_types_scenario.increment_vs_baseline.five_year_total.p90 | 11416 | 11389 |
| adu_all_types_scenario.parts.attached_addition.p10 | 438 | 437 |
| adu_all_types_scenario.parts.attached_addition.p50 | 833 | 831 |
| adu_all_types_scenario.parts.attached_addition.p90 | 1499 | 1494 |
| adu_all_types_scenario.parts.detached.p10 | 1786 | 1784 |
| adu_all_types_scenario.parts.detached.p50 | 3263 | 3259 |
| adu_all_types_scenario.parts.detached.p90 | 5592 | 5584 |
| adu_all_types_scenario.parts.garage_conversion.p10 | 1107 | 1105 |
| adu_all_types_scenario.parts.garage_conversion.p50 | 1955 | 1952 |
| adu_all_types_scenario.parts.garage_conversion.p90 | 3331 | 3322 |
| adu_all_types_scenario.parts.interior_conversion_or_junior_adu.p50 | 793 | 791 |
| adu_all_types_scenario.parts.interior_conversion_or_junior_adu.p90 | 1379 | 1375 |

### New Hampshire, every ADU type (the NH starter ADU bill's setting)

31 values change. Five-year totals and parts (P10 / P50 / P90):

| Figure | Before | After |
|---|---|---|

- HB 2186 (every ADU type): 4 county medians and 10 district medians change, largest 2 homes.
- SB 1346 (every ADU type on the lots it reaches, plus the 14-day clause): 4 county medians and 10 district medians change, largest 2 homes.
- New Hampshire, every ADU type (the NH starter ADU bill's setting): 0 county medians and 0 district medians change.

District medians can move either way by a home: each district's range is a quantile of its own draws, and the package lowers every county-draw while the order of draws shifts.

## App bundle runs (--economy typical)

- HB 2186 (every ADU type), app bundle setting (--economy typical: three economies): 256 values change (the changes above, under each of the three economies).
- SB 1346 (every ADU type on the lots it reaches, plus the 14-day clause), app bundle setting (--economy typical: three economies): 247 values change (the changes above, under each of the three economies).

## Every state, all ADU types (1,000 draws, diagnostic scale)

| State | P50 before | P50 after | Change |
|---|---|---|---|
| 06 | 90200 | 89819 | -0.42% |
| 50 | 342 | 341 | -0.29% |
| 35 | 1511 | 1507 | -0.26% |
| 10 | 1283 | 1280 | -0.23% |
| 46 | 454 | 453 | -0.22% |
| 48 | 27371 | 27310 | -0.22% |
| 24 | 6147 | 6135 | -0.2% |
| 51 | 9475 | 9456 | -0.2% |
| 47 | 5729 | 5718 | -0.19% |
| 42 | 7139 | 7127 | -0.17% |
| 08 | 5652 | 5643 | -0.16% |
| 12 | 16727 | 16700 | -0.16% |
| 34 | 8711 | 8697 | -0.16% |
| 32 | 3302 | 3297 | -0.15% |
| 37 | 8752 | 8739 | -0.15% |
| 13 | 10303 | 10289 | -0.14% |
| 44 | 739 | 738 | -0.14% |
| 54 | 1481 | 1479 | -0.14% |
| 28 | 2362 | 2359 | -0.13% |
| 36 | 7174 | 7165 | -0.13% |
| 30 | 812 | 811 | -0.12% |
| 53 | 6915 | 6907 | -0.12% |
| 04 | 7387 | 7379 | -0.11% |
| 16 | 1769 | 1767 | -0.11% |
| 17 | 5687 | 5681 | -0.11% |
| 45 | 3757 | 3753 | -0.11% |
| 49 | 2842 | 2839 | -0.11% |
| 09 | 2085 | 2083 | -0.1% |
| 23 | 984 | 983 | -0.1% |
| 25 | 3863 | 3859 | -0.1% |
| 41 | 2927 | 2924 | -0.1% |
| 05 | 2132 | 2130 | -0.09% |
| 26 | 6948 | 6942 | -0.09% |
| 55 | 2331 | 2329 | -0.09% |
| 01 | 3683 | 3680 | -0.08% |
| 22 | 2624 | 2622 | -0.08% |
| 31 | 1197 | 1196 | -0.08% |
| 39 | 6254 | 6249 | -0.08% |
| 18 | 4410 | 4407 | -0.07% |
| 19 | 1447 | 1446 | -0.07% |
| 21 | 2969 | 2967 | -0.07% |
| 40 | 2730 | 2728 | -0.07% |
| 20 | 1784 | 1783 | -0.06% |
| 27 | 3258 | 3256 | -0.06% |
| 29 | 3488 | 3486 | -0.06% |
| 02 | 427 | 427 | 0.0% |
| 11 | 114 | 114 | 0.0% |
| 15 | 747 | 747 | 0.0% |
| 33 | 48 | 48 | 0.0% |
| 38 | 309 | 309 | 0.0% |
| 56 | 360 | 360 | 0.0% |

Changes outside the all-types block and its district rows: none.

## Retrocasts (diagnostic only; records frozen)

- mpls_2040_2019: registered record 378 (frozen); today's code, record command 369 (identical before and after: True; the diagnostic flag changes only its own block: True); shared-lot diagnostic 382 (122 to 1341).
- portland_rip_2020: registered record 2508 (frozen); today's code, record command 2591 (identical before and after: True; the diagnostic flag changes only its own block: True); shared-lot diagnostic 2687 (1041 to 13881).

Raleigh (blind test) uses the same components but was not run: blind-test results stay untouched.
