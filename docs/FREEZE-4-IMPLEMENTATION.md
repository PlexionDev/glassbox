# FREEZE-4-IMPLEMENTATION.md: how E-188 is built (D-326)

**Status (2026-11-07, D-326).** The five registered changes C1 to C5, the E-188 gate evaluator and the confirmation scoring command are implemented on branch stageF4/build exactly as registered in validation/accuracy/e188_registration.json (D-323) and amended by validation/accuracy/e188_amendment_1.json (D-325). Production is unchanged: every change sits behind a flag or an option that defaults to freeze-3, and the golden outputs of the default production run are unchanged in both modes. Nothing at origins 1995 to 2004 has been run, read or scored; the confirmation command refuses without the scoring unlock, which does not exist. Development runs on origins 2005 to 2020 (already seen) are reported in section 5, labelled development, and changed no fixed value.

Where this note and the registration differ, the registration governs. Every place where the registration left a choice open is listed in section 3 with the reading taken, the one closest to its text; none was chosen by looking at a score.

## 1. What was built

| Piece | Where | Default |
|---|---|---|
| C1 units fix: `calibrateDraws(..., { mapping: "log1p", median: M })` maps max(0, (M + 1) exp(q) - 1) with the explicit median; `anchorToMedian` rescales the draws by M / m (m = 0: M / H a year) | model/src/baseline.ts, model/src/e188.ts | freeze-3 mapping M exp(q), median re-read from the draws |
| C2 two-level ranges: `calibrateDrawsTwoLevel` (county residual by type and as-of size band, one state shock per state, origin and draw shared by the state's counties; seeded permutations, seeds seed XOR hash('e188\|S\|' + state + '\|' + origin) and seed XOR hash('e188\|r\|' + geoid + '\|' + origin)); `stateShockDraws` | model/src/e188.ts | not used |
| C3, C4, C5 point rules and the county median M (`pointC3`, `momentumShift`, `pullC5`, `e188Point`, k = 2 and 2.5, size bands, phase rule) | model/src/e188.ts | not used |
| Settings path: `BaselineSettings.e188 = { pointRule: "e188", rangeModel: "two_level", ... }` in runBaseline | model/src/baseline.ts | absent |
| Pools, signals and fits: g(j, o), beta(o, h) by least absolute deviations on the registered grid, every county median, the county residual pools with the 200-row floor and its fallbacks, the no_C2 type-only pools, the long-history state shock pool | pipeline/e188_pools.py | outputs/e188/ (git-ignored) |
| Back-test arms: `--e188 <pools> --e188-rows <out>` scores freeze-3, the champion and the five ablations on one simulation per state and origin | cli/baseline-backtest.ts | off |
| Refusing reader: origins before 2005 refused unless validation/accuracy/e188_scoring_unlock.json is valid | pipeline/e188_unlock.py, cli/e188-unlock.ts | locked |
| Gate evaluator: G1, the 22 checks, Holm, amendment 1's cap, state-cluster paired bootstrap (2,000, seed 20261107), v2 and D-211 readings, leave-one-macro-episode-out, strictly unseen subset, ablations, humming criteria 1 to 4, size-band breakdown | pipeline/e188_gate.py | - |
| Scoring command: `make e188-score` (confirmation, once) and `make e188-development` | pipeline/e188_score.py, Makefile | refuses |
| Production opt-in: `node cli/run.ts --baseline-e188 validation/baseline_range_errors_e188.json` | cli/run.ts | off |
| Production pools for that flag: `pipeline/e188_pools.py production`, refused unless validation/accuracy/e188_result.json records a PASS | pipeline/e188_pools.py | refuses |
| Inputs: BPS state files st1980a-st1999a and county files co1990a-co1999a copied without a fetch | validation/accuracy/e188_inputs.json | - |
| Tests | tests/model/e188.test.ts, tests/model/range-roundtrip.test.ts (xfail removed), tests/python/test_e188.py | - |

**How the arms share one simulation.** For each state and origin the back-test simulates the county draws once with production settings and no range calibration. Freeze-3 is then calibrated exactly as runBaseline does (same errors, independence and seed; a test checks the two paths give identical draws), so its outputs equal a run without `--e188`. Each E-188 arm takes a copy of the same simulated draws: anchorToMedian to its median M, then its range rule. The settings path (runBaseline with `e188`) and this post-processing path give identical draws (tested). The medians in the pools file are recomputed in the back-test from its own permit series with model/src/e188.ts and must agree to 1e-6; in the development runs every one of the 43,187 (years 1 to 5) and 40,453 (years 2 to 6) county-origin medians checked agreed (the few counties with a successor-mapped year are skipped, because the back-test's successor rule maps units_total only).

**Inputs copied, not fetched.** The 30 BPS files the state shock pool needs were copied from ~/Projects/permit-d-longbt/data/raw_asof/e137 into data/raw_asof/e137 (git-ignored). validation/accuracy/e188_inputs.json records for each its source URL, access date and posting time from that folder's fetch log, bytes, SHA-256 (equal to the fetch log's and to the source file) and schema (header fields, field count of data rows). Only existence, schema and SHA-256 were checked; no permit value for 1995 to 2004 was read. pipeline/e188_pools.py checks every SHA-256 before use.

**The round-trip test.** C1 is behind an option, so tests/model/range-roundtrip.test.ts now runs the round trip on the C1 mapping, where it passes for medians 5,000, 2 and 0; the xfail mark and its strict guard are removed, as the guard required. A new test pins the freeze-3 default: on the old mapping the small-count cases still fail and a median of 0 still gets [0, 0]. The test stays in that file (D-324 placed it there) rather than in tests/model/forecast-eval.test.ts, which the registration names.

## 2. Scoring once

```
make e188-score        # = uv run --frozen python -m pipeline.e188_score
```

It refuses unless validation/accuracy/e188_scoring_unlock.json exists with experiment "E-188", a decision "D-nnn", merge_sha (the implementation merge into phase3/cross-validation, a commit that is an ancestor of HEAD), registration_sha256 (now 4a4417afedef6ad8bda7e38b4c8f2b4fd3f1a690d98391d3c4843ba09bd83151) and protocol_sha256 (383561961faa1376d35610ca6eee51dd9023fdad13f0df8fde75a316dc99f002), and unless validation/accuracy/e188_result.json does not exist. Then, once: the input SHA-256 check, the confirmation pools, per window the freeze-3 calibration rows at origins 1994 to 2004 - h and the scored run at origins 1995 to 2004, and the gate, writing validation/accuracy/e188_result.json with every command and file SHA-256. The calibration rows and back-test summaries go to validation/accuracy/e188/; the gate rows exceed the 5 MB limit (R4) and go to outputs/e188/confirmation/ (git-ignored), named by SHA-256 in the result, as data/eval is. A run that cannot be computed as registered (interval origins other than 1999-2004 and 2000-2004, or point origins other than 1995-2004, or a check with no rows) ends STOPPED and goes to Paul.

## 3. Readings where the registration left a choice (closest to its text; none chosen from a score)

1. **Development pools.** The registered pools use county rows from origin 1994, C5 fit rows from 1995 and state rows from 1984, all of which reach origins 1995 to 2004. The development runs must not compute any error at those origins, so in development every origin 1995-2004 is removed from every pool and fit; county pools, C5 fits and the freeze-3 pools use origins from 2005 on (the D-324 development set and its committed calibration rows, validation/scoring_v4/cal_*), and the state shock pool uses origins 1984-1994 and from 2005 on. Development readings therefore rest on thinner and different pools than the confirmation run will (for example, at origin 2010 the C5 coefficient is fitted on the bust windows of origin 2005 alone), and are not a forecast of the confirmation result.
2. **Fit window before 2005.** The freeze-3 code needs a 15-year fit window; at origins 1994 to 2004 the data start in 1990, so the fit window is capped at the years available (5 at 1994, 15 from 2004). This is the "back-test's alignment" the registration's row counts allow for; at development origins nothing changes. It applies to the year profile of every arm.
3. **Point forecasts.** Bias and mean absolute log error use each arm's point forecast: freeze-3's is the median of its draws before range calibration (its point rule, 5 x last3 through anchor weight 1); the E-188 arms' is M. Range checks (WIS, coverage) use the quantiles p10, p25, p50, p75, p90 of the draws. Point checks therefore run on every confirmation origin and range checks on the origin-safe ones, as the registration's table separates them.
4. **State point for N11.** The sum of the county points over the state's scored counties (the only state point available at every confirmation origin). State ranges (N7, N9) are the quantiles of the per-draw sums, as registered.
5. **Medians.** E-188 quantities (s(j, o'), the centring of the county and state pools) use the usual sample median (mean of the two middle values for an even count). The freeze-3 arm keeps production's own centring (the upper middle).
6. **Row set for g.** The counties of the state with every year o-4..o present and a county type, read from input data only (no outcome presence).
7. **Successors.** The pools builder maps retired county codes for every series (1 to 4 units, 5+ and total) by the production shares; the back-test's rule (D-324) maps units_total only.
8. **County type.** A county without an ACS row has no type and is no E-188 row (the registration's untyped rows), rather than the back-test's default of rural.
9. **no_C2.** The champion's medians with type-only pools of the champion's own errors e (centred), counties independent (range_independence 1), mapped with C1 and the explicit median ("refits everything that depends on it from its own errors").
10. **no_C1.** The champion's pools and state shock with the multiplicative mapping; the draws are still rescaled to M first (the anchor), which with two-level ranges only matters for zero draws.
11. **Benchmark ranges with C1.** Only under `--e188` (criterion 2 for E-188), from each benchmark's own pool errors by type, so every D-324 output is unchanged.
12. **Four states in the freeze-3 pool.** Under `--e188` the freeze-3 pool rows of WA, NC, MI and MT are left out ("every E-188 fit, pool, signal and scored row").
13. **Seeds.** The draw streams use the baseline seed (assumptions/baseline.yaml, 20261014) as freeze-3 does; the bootstrap uses 20261107.
14. **Bootstrap.** One list of states (all states in the point rows of both windows); each replicate draws one multiset of states used by G1 and every check, window and arm; the one-sided 95% lower bound is the 5th percentile of the replicates (protocol_v2.one_sided). A check whose SE is 0 has p = 0 if D > m, else 1.
15. **Mean absolute log error beside.** Protocol v2 has no such test; its reading uses the v2 relative rule (as for WIS) on absolute log errors, labelled.
16. **Production opt-in.** `--baseline-e188` reads its own file (validation/baseline_range_errors_e188.json), so validation/baseline_range_errors.json keeps the freeze-3 widths until adoption. Production data start in 2000, so each county's normal (from 1990) is carried in that file.
17. **Prospective ledger.** The origin-2025 forecasts frozen at the scoring commit need the production pools, which need the confirmation origins; they are built at the scoring commit, not here.
18. **Calibration rows in one run.** Scoring is one run, so the confirmation freeze-3 calibration rows are written and read in the same run (the back-test warns they are not yet committed); their SHA-256 is in the result.

## 4. Fixes during development

None. No genuine bug against the specification was found in the development runs, and no fixed value was changed. (Two build problems before any run, not tuning: the pools builder was first written with numpy, which is not a project dependency, and was rewritten in plain Python with the same rules; it first read the county permit table directly, and now reads it through pipeline/sealed.py as the sealed-data test requires.)

## 5. Development readings (origins 2005 to 2020, already seen; development only)

Source: validation/accuracy/e188_development.json (`make e188-development`, then `--gate-only` for the full report; rows files named by SHA-256 there). Development (seen): origins 2005 to 2020 (years 2 to 6: 2005 to 2019) were seen by the accuracy review; these readings show that the code runs end to end and are never a verdict. Ranges exist from 2010 (years 1 to 5) and 2011 (years 2 to 6), the first origins with an origin-safe pool on the development basis (section 3, reading 1). Rows: years 1 to 5, 43225 county-origin point rows and 29751 with ranges, 727 state-origin rows; years 2 to 6, 40491, 24331 and 681. Every arm is scored on the same rows; the medians check of section 1 passed on 43187 and 40453 rows.

**G1, county WIS gain over freeze-3 (one-sided 95% lower bound), development only:**

| Arm | Years 1 to 5 | Years 2 to 6 | No-worse checks failing (of 22) |
|---|---|---|---|
| champion | +0.062 (+0.025) | -0.017 (-0.079) | 11: N3_y1_5, N4_y1_5, N7_y1_5, N8_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N6_y2_6, N7_y2_6, N9_y2_6, N10_y2_6 |
| no_C1 | +0.048 (+0.012) | -0.028 (-0.089) | 10: N3_y1_5, N4_y1_5, N7_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N6_y2_6, N7_y2_6, N9_y2_6, N10_y2_6 |
| no_C2 | +0.020 (-0.020) | -0.070 (-0.137) | 10: N3_y1_5, N4_y1_5, N7_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N6_y2_6, N7_y2_6, N9_y2_6, N10_y2_6 |
| no_C3 | +0.036 (-0.002) | -0.037 (-0.098) | 12: N3_y1_5, N4_y1_5, N7_y1_5, N8_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N6_y2_6, N7_y2_6, N8_y2_6, N9_y2_6, N10_y2_6 |
| no_C4 | +0.064 (+0.041) | +0.074 (+0.043) | 10: N3_y1_5, N4_y1_5, N7_y1_5, N8_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N7_y2_6, N8_y2_6, N9_y2_6 |
| no_C5 | +0.096 (+0.075) | +0.084 (+0.053) | 12: N3_y1_5, N4_y1_5, N5_y1_5, N7_y1_5, N8_y1_5, N9_y1_5, N3_y2_6, N4_y2_6, N5_y2_6, N7_y2_6, N8_y2_6, N9_y2_6 |

Development reading of the gate: **FAIL** (G1 fails for years 2 to 6, and 11 checks fail). Not a verdict.

**Champion's no-worse checks, development only** (D = deterioration against freeze-3; margins: bias 0.02, WIS and error 1% county and 3% state, coverage 2 and 3 points):

| Check | Years 1 to 5: D (SE), champion vs freeze-3 | Years 2 to 6: D (SE), champion vs freeze-3 |
|---|---|---|
| N1 bias, expansion | -0.113 (0.038), -0.089 vs +0.202, pass | -0.066 (0.050), -0.157 vs +0.223, pass |
| N2 bias, bust | -0.357 (0.027), -0.269 vs -0.626, pass | -0.271 (0.036), -0.498 vs -0.768, pass |
| N3 bias, rural | +0.084 (0.016), -0.104 vs -0.019, fail | +0.104 (0.021), -0.135 vs -0.031, fail |
| N4 bias, suburban | +0.057 (0.045), -0.112 vs +0.055, fail | +0.079 (0.059), -0.146 vs +0.068, fail |
| N5 bias, urban | -0.009 (0.033), -0.036 vs +0.045, pass | -0.019 (0.051), -0.069 vs +0.088, pass |
| N6 WIS county | -0.062 (0.020), 0.380 vs 0.405, pass | +0.017 (0.034), 0.457 vs 0.450, fail |
| N7 WIS state | +0.157 (0.079), 0.165 vs 0.143, fail | +0.416 (0.106), 0.240 vs 0.169, fail |
| N8 80% coverage county | +2.690 (2.156), 85.2 vs 77.5, fail | +1.946 (2.214), 84.8 vs 77.1, pass |
| N9 80% coverage state | +16.733 (1.815), 97.8 vs 81.1, fail | +14.209 (2.692), 95.4 vs 78.8, fail |
| N10 abs log error county | -0.065 (0.016), 0.558 vs 0.597, pass | +0.015 (0.020), 0.682 vs 0.672, fail |
| N11 abs log error state | -0.196 (0.027), 0.296 vs 0.368, pass | +0.029 (0.033), 0.443 vs 0.431, pass |

What the development rows show, read only as a check of the code: the champion's ranges are wider than freeze-3's and over-cover, most at the state level (state 80% coverage near 95 to 98%), and its rural and suburban medians run high; the C5 pull and the C4 momentum lower the years 2 to 6 gain (no_C5 and no_C4 pass G1 in both windows on these rows). On the development basis the C5 coefficient and the pools rest on few, bust-heavy origins (2005 on, and state rows 1984-1994 with 2005 on), unlike the confirmation pools; nothing here was used to change a value.

## 6. Disclosures

The gate amendments of D-323 were made after results were seen. Adoption rests on 2 independent periods (1 for the years 2 to 6 ranges), below protocol v2's minimum of 4 (amendment 1). C5 is inactive by rule at confirmation origins before 2000 (years 1 to 5) and 2001 (years 2 to 6). State totals at the confirmation origins were seen at the benchmark level. The development readings above were seen before the scoring commit and change nothing in the registration.

## 7. Hardening before the score (D-328)

An internal review (2026-11-07) found that the build matches the registration and amendment 1, and named four gaps to close before the score. All four are closed here, with tests; nothing at origins 1995 to 2004 was computed, and no unlock or start marker was written.

1. **The unlock binds the specification and the code.** Besides the registration and protocol SHA-256s and the merge commit, a valid unlock now names `amendment_sha256` (the SHA-256 of every file validation/accuracy/e188_amendment_<n>.json present, drafts included, exactly that set), `code_manifest` (the SHA-256 of at least model/src/e188.ts, model/src/baseline.ts, pipeline/e188_pools.py, pipeline/e188_gate.py, pipeline/e188_score.py, cli/baseline-backtest.ts, pipeline/e188_unlock.py, cli/e188-unlock.ts and pipeline/e137_longbt.py) and the adopted `specification_id` and `state_splice`. Every reader re-checks the unlock when it runs (the scorer at start, the pools builder and the back-test on every confirmation call), so an amendment added or edited, or a code file changed, after the unlock was written refuses the run. `uv run --frozen python -m pipeline.e188_unlock fields` prints the values for the current checkout without writing anything. Tests: tests/python/test_e188.py `test_unlock_binds_amendments_code_manifest_and_specification` (a valid unlock in a throwaway git checkout, then 14 ways to break it and a second valid case after an adoption; Python and the back-test's reader agree on every case).
2. **The adopted alternative is read, not hard-coded.** pipeline/e188_unlock.py `adopted_specification` reads the amendment files: the registered rule until an amendment whose status begins "ADOPTED", with a decided decision (D-nnn), names `adopted_specification` (registered, c5_half or c5_within) or `adopted_state_splice`; a later amendment overrides an earlier one, and an unknown ID refuses. Amendment 2 is a draft (D-327 pending), so the registered rule is in force. The confirmation plan passes the adopted rule's flags to the pools build, the pools build refuses any other rule in confirmation mode, and the back-test refuses a pools file built for another rule at an origin before 2005. Tests: `test_adopted_specification_is_registered_until_an_amendment_adopts_one`, `test_each_specification_id_gives_its_pools_flags` (every ID and state rule gives its flags, and the pools parser reads them back as that rule), `test_confirmation_pools_must_be_the_adopted_specification`.
3. **The back-test refuses every origin before 2005 on any data folder.** The refusal no longer depends on `--data-dir` or `--geography`; it comes before any file is read. Test: tests/model/e188.test.ts "refusing reader (D-328)", with `--data-dir data/asof/ca_adu_2017` (county years 1990 to 2015) at origins 1994, 1999, 2000 and 2001, and the place geography. Consequence: the Houston retrocast refit (data/asof/houston_lot_size_2013, refit origins 2001, 2003, 2005 and 2006 by the rule in pipeline/retrocast.py) can no longer be rerun without the unlock; its committed outputs are unchanged.
4. **Scored once, even after a crash.** The scorer writes validation/accuracy/e188_scoring_started.json (HEAD, the unlock's SHA-256, the specification, the time) before the first confirmation command, prints its SHA-256 and records it in the result; the scoring commit commits the marker with the result. It refuses if the result exists, if the marker exists, or if outputs/e188/confirmation/ holds any file. Recovery from a crash needs an explicit decision: a decision D-nnn in docs/DECISIONS.md and validation/accuracy/e188_scoring_recovery.json naming that decision, the failed marker's SHA-256 and a reason. The scorer then sets the old marker and outputs aside under names that carry the marker's hash, writes a new marker that records the recovery, and runs once more; the record fits one marker only, and the result discloses the rerun as a second look at the confirmation set. Tests: `test_start_marker_is_written_before_any_computation_and_a_crash_cannot_be_rerun`, `test_score_refuses_when_the_result_or_confirmation_outputs_exist`.

The state series splice the review also named is investigated in docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md section 9; the recommended fix is behind `--state-splice ratio_1993`, off by default, and the data are unchanged.

**Disclosure carried from the review.** The development runs read inputs from the confirmation years: the development state shock pool uses state origins 1990 to 1994, whose windows are state totals for 1995 to 2000, and the C5 normals and freeze-3 fit windows read county inputs for 1995 to 2004. These are inputs and state totals already marked as seen, not errors at a confirmation origin, but the registration's statement that no 1995 to 2004 permit value was read holds only for its data check before registration.
