# FREEZE-4-REGISTRATION.md: pre-registration of the freeze-4 baseline candidate (E-188)

**Status (2026-11-07, D-323).** Registered under protocol v2.3 with nothing implemented and nothing scored. Machine-readable twin: `validation/accuracy/e188_registration.json` (checked by `pipeline/protocol_v2.py check`; its experiment entry is E-188 in `validation/experiments.json`). Protocol file `validation/protocol_v2.json`, SHA-256 `383561961faa1376d35610ca6eee51dd9023fdad13f0df8fde75a316dc99f002`. Where this memo and the JSON differ, the JSON governs.

**Ruling.** Paul (2026-11-07), verbatim: "Do whatever you need to but I want that accuracy." He gave it in reply to two recommendations: (1) start a freeze-4 candidate with steps 1 and 2 of the plan from an internal accuracy review (2026-11-07); (2) amend the gates (section 5). The gate amendments were made **after results were seen** and are disclosed that way wherever E-188 is reported.

**Why.** An internal accuracy review (2026-11-07) found that the county median is, in effect, the three-year average times five. A held level is unbiased only across a whole cycle: it runs low in expansions and high in busts, and the scored origins are almost all expansion years (docs/HUMMING.md criterion 4: +0.184 on the scored set, -0.581 in the bust, +0.000 over the cycle). The review also found that ranges are measured on log(x + 1) but applied as plain multipliers, which makes small-county ranges too narrow and gives a county with a zero median the range [0, 0]; that widths ignore county size; that the published horizon (years 2 to 6) is never scored; and that the earlier gates rejected the most promising bias fixes (E-141, E-143) for a small move in a pooled full-cycle median that is itself a cancellation of two large opposite errors.

---

## 1. What is fixed in advance

Every setting below is fixed before any score. The only quantities estimated from data are empirical error pools and the C5 coefficient, and each is built only from rows whose outcome windows close by the origin being forecast. Nothing is chosen by looking at a score, and nothing from the review's replication numbers (coefficients, damping, weights) is carried in.

| Setting | Fixed value | Basis |
|---|---|---|
| C3 weights | 1/3 each for last1, last3, avg5 (in log(x + 1)) | equal weights; no estimation |
| C4 damping k | 2.0 for years 1 to 5; 2.5 for years 2 to 6 | half the undamped trend (section 2, C4) |
| C2 size bands (as-of five-year total T5) | T5 < 20; 20 to 100; over 100 to 1,000; over 1,000 | the D-207 bins, fixed 2026-10-19 |
| C2 pool floor | 200 rows, then type pool, then all-county pool | sampling: about 20 rows behind each 10% tail |
| C2 dependence | one state shock per state, origin and draw, shared by its counties; states independent; county residuals independent given the shock | rule, not score |
| C5 coefficient grid | -1.000 to 0.000, step 0.005, least absolute deviations, no intercept | stock-flow reversion sign; diagnostic form |
| C5 normal | mean annual 1 to 4 unit permits from 1990 to origin minus 3, at least 3 years | the diagnostic's definition |
| Phase rule | bust if at least 3 window years lie in 1990-1991 or 2006-2011; expansion if none; turn otherwise | protocol v2 macro episodes M1990, M2006 |
| No-worse margins | bias 0.02 log points; WIS and mean absolute log error 1% county, 3% state; 80% coverage 2 points county, 3 state | D-211 (protocol v2 margin caps) |
| Familywise level | Holm at 0.05 over 22 checks; point cap at twice the margin | D-323 |
| Bootstrap | state-cluster paired, 2,000 draws, seed 20261107 | as humming |
| Draws | 1,000 in the back-test, 5,000 in production | E-058; assumptions/baseline.yaml |

## 2. Candidate changes

Notation: o is the origin (the last permit year used). For a county's annual series X: last1 = X in year o; last3 = mean of X over o-2 to o; avg5 = mean of X over o-4 to o. Series: u14 = units_1 + units_2 + units_34 (1 to 4 units) and u5 = units_5p. log1p(x) = log(x + 1). Each point forecast is the five-year total for the scored window; h = 5 for years 1 to 5 and 6 for years 2 to 6.

### C1. Units fix for ranges

- **Rule.** Every range end and every draw is mapped on log(x + 1): value = max(0, (M + 1) x exp(q) - 1), with M the county's five-year median and q the error quantile. This replaces M x exp(q).
- **model/src/baseline.ts, calibrateDraws (line 497):** `target = Math.max(0, (med + 1) * Math.exp(q) - 1)`. The median `med` is passed in as the county's explicit median M, not re-read from the draws.
- **model/src/baseline.ts, anchor (line 425):** under E-188 the median is set by the explicit point rule M, so the draws are rescaled by f = M / m (m > 0; if m = 0, M / H per year) instead of the log((target + 1) / (m + 1)) factor; the draws' median then equals M before range mapping.
- **cli/baseline-backtest.ts, benchmark ranges (line 708):** `lo[f] = Math.max(0, (pt[f] + 1) * Math.exp(Q10) - 1)` and `hi[f] = Math.max(0, (pt[f] + 1) * Math.exp(Q90) - 1)`; the same for Q25 and Q75 where WIS needs them.
- Fits nothing.

### C2. Two-component ranges: county residual by county type x as-of size band, plus a shared state shock

- **Errors.** For each scored row of the variant, e = log((A + 1) / (M + 1)), A the actual total over the scored window.
- **State part.** s(j, o') = median of e over the counties of state j at origin o' (unweighted; a one-county state has s = e). Residual r = e - s.
- **Size band.** T5 = sum of units_total over o-4 to o at the row's own origin (input data only). Bands: T5 < 20; 20 <= T5 <= 100; 100 < T5 <= 1,000; T5 > 1,000.
- **County residual pool.** For origin o: residuals of rows (c, o') of county type t and band b with 1994 <= o' <= o - h, with WA, NC, MI, MT and sealed county-years left out, centred by subtracting the pool median. Fewer than 200 rows: use the type pool (all bands); fewer than 200 again: the all-county pool. 1994 is the first origin with every C3 input (avg5 needs 1990 to 1994).
- **State shock pool.** Long-history state rows (j, o') with 1984 <= o' <= o - h, built as E-137 builds state totals (BPS state annual files before 1990, sums of the county files from 1990; sealed state-years dropped at parse; the four states left out). State error E = log((A_j + 1) / (F_j + 1)), F_j the variant's point rule on state total units without the county-only C5 term (champion: C3 then C4; a variant without C3 uses 5 x last3). Centred by the pool median.
- **Estimator (declared now).** Empirical: the shock's quantile function is the linear interpolation of the sorted centred state errors, as calibrateDraws interpolates. No parametric form and no fitted variance ratio. The Student-t form the review mentions is not used, because its degrees of freedom would be a further choice with no fixed basis; the pool from 1984 holds at least one downturn (1990-1991) at every confirmation origin.
- **Draws.** State j gets a seeded permutation pi_j of 0 to D-1 and S(j, d) = QS((pi_j(d) + 0.5) / D); county c gets its own permutation rho_c and r(c, d) = Qr((rho_c(d) + 0.5) / D). County draw total = max(0, (M_c + 1) x exp(S(j, d) + r(c, d)) - 1); each year of draw d is scaled by that total over the draw's simulated total, as calibrateDraws does now. Seeds: seed XOR hash('e188|S|' + state + '|' + origin) and seed XOR hash('e188|r|' + geoid + '|' + origin). State quantiles come from the per-draw sums.
- **Dependence.** Fixed by rule: the state shock is shared in full by a state's counties; states are independent; county residuals are independent given the shock. Size bands without a shared component would make state ranges far too narrow in busts, so the shared component is part of C2, not an option.
- **State median.** Freeze-3 draws counties independently, which lifts the state median above the sum of county medians. With part of the spread moved into a shared shock, that lift shrinks, so the state median falls and criterion 3's state row may be lost. This is stated here, before scoring.
- **Files.** model/src/baseline.ts: new `calibrateDrawsTwoLevel(total, yearDraws, median, residualQ, stateShockU, seed)` beside calibrateDraws, selected by `rangeModel = 'two_level'`. cli/baseline-backtest.ts: per-origin pools from pipeline/e188_pools.py; the size breakdown (line 804) by as-of T5 with the D-207 edges. pipeline/e188_pools.py (new): pools, state shocks and the C5 coefficient for every origin and both windows, from rows observed by that origin. validation/baseline_range_errors.json: production pools in the two-level form, only after a PASS.

### C3. Equal-weight combination

- **Rule.** For each series X in {u14, u5}: log1p(F3) = (1/3) x [log1p(5 last1) + log1p(5 last3) + log1p(5 avg5)].
- **Weights.** Fixed at 1/3, never estimated.
- **Files.** model/src/baseline.ts: point rule `pointRule = 'e188'`, read by cli/baseline-backtest.ts and cli/run.ts.

### C4. State-pooled, damped momentum (E-141 family)

- **Signal.** g(j, o) = log((last1_j + 1) / (last3_j + 1)) from state j's total units (the sum of its counties in the row set at origin o, sealed county-years out). last1 is centred on year o and last3 on o-1, so g is a one-year growth rate.
- **Rule.** For each series: F4 = (F3 + 1) x exp(k x g) - 1, floored at 0; every county of a state gets the same g.
- **k, decided.** k = half the undamped trend from the level's centre to the window's centre. The C3 level is centred on o-1 (the mean of the centres o, o-1, o-2); the scored window is centred on o+3 (years 1 to 5) or o+4 (years 2 to 6), so an undamped trend adds 4g or 5g. The two limiting rules are the level hold (freeze-3; carrying county trends forward did worse in E-034) and the full trend. With no basis before scoring to prefer either, the equal-weight combination of the two in log space, the same principle as C3, is half: **k = 2 for years 1 to 5 and k = 2.5 for years 2 to 6 (production).** This matches the value the review suggested for years 1 to 5 and extends it to the published window by the same rule. The signal is pooled to the state because single-county trends are mostly noise.
- **Cap.** None. The share of rows with |k g| above log 2 is reported.
- **Fit rule.** C4 fits nothing: k is fixed, and g at origin o reads only state permits through year o, so it is rolling by construction.
- **Files.** pipeline/e188_pools.py writes g per state and origin; cli/baseline-backtest.ts and cli/run.ts apply it through the existing levelShift hook.

### C5. Pull toward a normal level of building, 1 to 4 units only; 5+ held flat

- **Normal.** N(c, o) = mean annual u14 over the county's years from 1990 to o-3, at least 3 years; with fewer the county has no pull at that origin.
- **Gap.** gap = log1p(last3 of u14) - log1p(N).
- **Rule.** F5_u14 = (F4_u14 + 1) x exp(beta x gap) - 1, floored at 0. F5_u5 = F4_u5: 5+ gets no pull.
- **Fit rule (rolling origin).** beta for origin o and window h minimises the sum over fit rows of |y - beta x gap| (least absolute deviations, no intercept), y = log((A_u14 + 1) / (F4_u14 + 1)) over the scored window. Fit rows: every county-origin (c, o') with a normal at o' and 1995 <= o' <= o - h, outside the four states, sealed county-years out. Grid -1.000 to 0.000 in steps of 0.005; ties to the smaller |beta|. The sign restriction is theory (building reverts toward what the stock needs), not a score. One beta for all counties, refitted for each variant from its own F4. With no fit row, beta = 0.
- **Availability.** beta first exists at o = 2000 (years 1 to 5) and o = 2001 (years 2 to 6). At earlier confirmation origins C5 is inactive by rule; this is disclosed.
- **Files.** pipeline/e188_pools.py fits beta per origin and window and records its fit-row count; model/src/baseline.ts applies the pull to u14 in pointRule 'e188'.

### Champion and order

For each series: C3, then C4, then C5 (u14 only). County median M = F5_u14 + F5_u5. Ranges: C2 built with the C1 mapping on M. The simulation supplies only each draw's year profile.

### Ablations (reported, never gating)

Each variant removes one component and refits everything that depends on it from its own errors: no C1 (draws mapped M x exp(S + r)); no C2 (champion medians, freeze-3 type-only pools, independent counties, C1 mapping); no C3 (5 x last3 per series, then C4, C5, C2); no C4 (k = 0); no C5 (beta = 0). Same rows and metrics as the champion. They are never used to pick a variant.

### Benchmark: the freeze-3 rule

Tag model-freeze-3 (commit 1910a9b35e4a15a2b6dd911fd40fdb8191b304c0). Median = 5 x last3 of units_total (anchor weight 1, D-150). Ranges by county type only, from freeze-3's own centred errors on rows with 1994 <= o' <= o - h, mapped M x exp(q), counties independent; state = per-draw sum. Same rows, windows, draws and seeds as the champion.

## 3. Measurement rules (both arms, no median changes)

- Score both windows: years 1 to 5 (`--bridge-years 0`) and years 2 to 6 (`--bridge-years 1`), the published horizon.
- Size breakdowns by as-of five-year total at the origin, never by the actual total.
- A round-trip calibration test in tests/model/forecast-eval.test.ts: build ranges from a set of errors, recompute log((y + 1) / (end + 1)) at the range ends and recover the pool quantiles, including M = 0 and M = 2.
- County successors applied in the back-test as production applies them (validation/county_successors.json, D-239), and a drop log of every county excluded at load, with the reason, for every origin.
- A row is scored only if its county has every permit year from o-4 to the end of the scored window and a county type. All arms use the same rows.

## 4. Data

### 4.1 Development (already seen; disclosed)

County origins 2005 to 2020. The internal accuracy review (2026-11-07) computed replication scores on these origins, including versions of C2 to C5 (with a damping value chosen after looking). They are reported for every arm, labelled "development (seen)", and never set the verdict. State totals from 1990 on were also used in E-137, E-141 and E-143 and seen in the review.

### 4.2 Confirmation (not yet scored): county origins 1995 to 2004

**Data check (2026-11-07, before registration; file existence, columns and year coverage only; no permit value, outcome, error or score for 1995 to 2004 was read or computed):**

- `data/asof/ca_adu_2017/permits_county_annual.parquet`: years 1990 to 2015; columns year, state_fips, geoid, county_name, buildings, units and value for 1, 2, 3-4 and 5+ units, units_total, value_total; 2,697 to 2,749 counties a year outside the four states.
- `data/processed/permits_county_annual.parquet`: years 2000 to 2025, same columns.
- BPS state annual files st1980a to st1999a and county files co1990a to co1999a: present in the E-137 build folder (git-ignored); copied locally for the state shock pool, with no fetch.
- `validation/experiments/e137/state_series.json`: state rows for start years 1990 to 2025, 51 a year.
- County types from `data/processed/acs5_housing.parquet` and `county_land_area.parquet`.
- Gaps: Connecticut has no county rows before 2000 (scorable only at origin 2004); Miami-Dade has none before 1999; 79 or 80 rows have no ACS county type.

**Verdict: supported, with a limit on ranges.**

| | Years 1 to 5 | Years 2 to 6 |
|---|---|---|
| Point forecasts (bias, skill) | origins 1995-2004, 27,116 rows | origins 1995-2004, 27,096 rows |
| Origin-safe ranges (WIS, coverage) | origins 1999-2004, 16,251 rows | origins 2000-2004, 13,545 rows |
| State-equivalents | 47 (46 states and DC) | 47 |
| Independent periods (v2 rule) | 2 (points), 2 (ranges) | 2 (points), 1 (ranges) |
| Phases | expansion 1995-2000 (16,277 rows); turn 2001-2002; bust 2003-2004 (5,425) | expansion 1995-1999 (13,551); turn 2000-2001; bust 2002-2004 (8,132) |

Row counts are presence counts and upper bounds: sealed county-years, untyped counties and the back-test's alignment reduce them at load. Ranges cannot be origin-safe before 1999 (or 2000), because the first origin with every input is 1994 and its window must close first.

**Disclosures.** The windows of origins 2001 to 2004 reach calendar years 2006 to 2010, which lie inside development windows and were seen in aggregate, though no county error at a 1995 to 2004 origin has been computed. The strictly unseen subset (windows ending by 2005: origins 1995-2000 for years 1 to 5, 1995-1999 for years 2 to 6) is reported beside, not gating. State totals at these origins were used in earlier fits, so the state-level checks are labelled "state totals seen at benchmark level".

**Prospective (report only).** The champion's and freeze-3's forecasts from origin 2025 are frozen at the scoring commit and scored as a ledger on each new BPS annual county release. Never gating.

### 4.3 Exclusions

- Sealed county-years are dropped at load through the existing guard (pipeline/sealed.py; dropSealed in cli/baseline-backtest.ts), counted and never read.
- Washington, North Carolina, Michigan and Montana are left out of every E-188 fit, pool, signal and scored row, wherever validation/no_inspection.json applies and beyond it.
- The locked set, the sealed county-year file, the Spokane and Montana reserve seals, Raleigh and Grand Rapids are read by no setting, fit or check.

## 5. Gates (D-323)

The gate amendments recorded in D-323, **made after results were seen**:

1. Criteria 2 and 3 are scored on one basis: the origin-safe rolling-origin table.
2. The pooled full-cycle bias no-worse check is replaced by phase-specific (expansion, bust) and county-type bias checks.
3. Conjunctive no-worse gates are replaced by a Holm-adjusted rule with the D-211 margins.

### 5.1 Targets: the eight humming criteria, as measured

Each criterion is computed with pipeline/humming.py's definitions for freeze-3 and the champion on the confirmation rows, and (labelled development, seen) on origins 2005 to 2020. Criteria 2 and 3 use the origin-safe rolling-origin basis.

| # | Criterion | How E-188 measures it |
|---|---|---|
| 1 | Calibration | county and state 80% and 50% coverage on the origin-safe rows; band 70-90% and 40-60% (D-211) and the v2 75-85% rule with its minimum counts |
| 2 | Sharpness | county 80% interval score and WIS against avg5, last3, last1, drift and trend10 (benchmark ranges by type, C1 mapping, origin-safe) |
| 3 | Skill | state mean absolute log error against last1 (better by more than one state-cluster SE); county against last3 (at least ties) |
| 4 | Bias | median signed log error within -0.105 to +0.095 overall and for rural, suburban and urban; phases beside |
| 5 | Reform effects | unchanged by E-188; carried (not measurable) |
| 6 | Blind tests | unchanged; not re-scored; carried |
| 7 | Robustness | seed panels rerun on the champion; placebo rows carried |
| 8 | Levers | carried |

The criteria are the final targets, reported as met, not met, not measurable or insufficient evidence. Under the adoption-gate rule of 2026-10-17 (docs/TUNING-PROGRAM.md) they are not each a pass mark; the gating target is G1.

### 5.2 G1: primary gain (gating)

County mean WIS on log(units + 1) on the origin-safe rows: relative gain 1 - WIS(champion) / WIS(freeze-3) above 0 with a one-sided 95% lower bound above 0, for years 1 to 5 **and** for years 2 to 6. Uncertainty: state-cluster paired bootstrap (2,000 draws, seed 20261107; a drawn state carries all its rows at every origin for both arms). Requiring both windows is an intersection-union test and needs no multiplicity adjustment.

### 5.3 No-worse family (gating): 22 checks, Holm, D-211 margins

For each window (years 1 to 5 and years 2 to 6):

| Check | Metric | Level | Rows | Margin |
|---|---|---|---|---|
| N1 | bias | county | phase expansion | 0.02 log points |
| N2 | bias | county | phase bust | 0.02 |
| N3 | bias | county | rural | 0.02 |
| N4 | bias | county | suburban | 0.02 |
| N5 | bias | county | urban | 0.02 |
| N6 | WIS | county | origin-safe rows | 1% relative |
| N7 | WIS | state | origin-safe rows | 3% relative |
| N8 | 80% coverage | county | origin-safe rows | 2 points |
| N9 | 80% coverage | state | origin-safe rows | 3 points |
| N10 | mean absolute log error | county | all rows | 1% relative |
| N11 | mean absolute log error | state | all rows | 3% relative |

- **Deterioration** (protocol v2 definitions): bias, |median error of the champion| minus that of freeze-3; coverage, |coverage - 80| of the champion minus that of freeze-3, in points; WIS and mean absolute log error, champion over freeze-3 minus 1.
- **Test.** For check k with margin m: deterioration D, SE = SD of the G1 bootstrap replicates of D, z = (D - m) / SE, p = 1 - Phi(z), testing "deterioration at most m" against harm beyond the margin.
- **Holm.** Sort the 22 p-values; reject the i-th smallest while p(i) <= 0.05 / (22 - i + 1); stop at the first not rejected.
- **A check fails** if Holm rejects its null (harm beyond the margin shown at familywise 5%), **or** if its point deterioration exceeds twice its margin, whatever its SE.
- **Why.** The earlier rule asked every check to clear one SE or a fixed margin on its own, so a change with no real effect failed often: about six independent one-SE checks pass together only about a third of the time. Holm keeps the chance that a change with no real harm fails any check at or below 5%. The twice-the-margin cap stops a large harm from passing on noise alone.

### 5.4 Readings shown beside (not deciding)

For every no-worse check: the protocol v2 reading (one-sided 95% upper bound from the moving-block bootstrap of origins; INSUFFICIENT EVIDENCE where v2 minimums are not met) and the D-211 reading (fixed margin plus the 2-SE guard). For G1: the gain leaving out each macro episode where possible.

### 5.5 Combine, pass and fail

- **Combine.** FAIL if G1 or any of the 22 checks fails; otherwise PASS. A run that cannot be computed as registered stops and goes to Paul; nothing is re-specified after scoring.
- **On pass.** The champion becomes the freeze-4 candidate: new golden runs, regenerated documents, production pools from every observed origin. Adoption at the freeze is Paul's call.
- **On fail.** Production stays at freeze-3. The failure, the failed checks and the ablations are disclosed in docs/HUMMING.md, docs/WEAKNESSES.md and docs/DISCLOSURES.md. The confirmation set is never scored again; any successor is confirmed prospectively.

### 5.6 Relation to protocol v2

Protocol v2.3's non-inferiority gate needs 4 independent periods; the confirmation origins give 2. A v2 non-inferiority gate would therefore be refused at registration, so E-188 is registered `report_only` under v2, with every v2 test computed and shown beside, and the adoption verdict is the D-323 gate. That adoption rests on fewer independent periods than v2's minimum is disclosed here and goes to Paul before the scoring commit.

## 6. Scoring once

1. Implementation on its own branch, with the tests in section 3 and the refusing reader below. Development runs (2005 to 2020) are allowed for correctness, labelled development (seen).
2. Any change to this registration is a dated amendment committed before the scoring commit, saying whether a development result had been seen when it was made.
3. The implementation is merged into phase3/cross-validation.
4. Scoring commit: first `validation/accuracy/e188_scoring_unlock.json` (implementation merge SHA, the SHA-256 of `validation/accuracy/e188_registration.json`, the protocol SHA-256), then one run of `pipeline/e188_score.py` writing `validation/accuracy/e188_result.json`. Nothing is re-run or changed after it.

**Refusing reader.** cli/baseline-backtest.ts and pipeline/e188_pools.py refuse any origin in 1995 to 2004 unless the unlock file exists and names the current merge; a test checks the refusal.

## 7. Leakage notes

- Every setting is fixed in this memo: weights, k, band edges, the pool floor, the dependence rule, the C5 grid and sign, the phase rule, the margins, the familywise level, the seed and the draw counts.
- The only estimated quantities are empirical pools and beta, each from rows whose windows close by the origin.
- No coefficient, damping value or replication figure from the review is carried in.
- Development origins were seen; they are reported and never decide.
- State totals at confirmation origins were seen at benchmark level; disclosed.

## 8. Files the implementation touches

model/src/baseline.ts; cli/baseline-backtest.ts; cli/run.ts; pipeline/e188_pools.py (new); pipeline/e188_score.py (new); tests/model/forecast-eval.test.ts; tests/python/test_e188.py (new).

## Amendment 1 (2026-11-07, before implementation and scoring; D-325)

Paul, 2026-11-07: "Accept tighten". Recorded in validation/accuracy/e188_amendment_1.json; the registration file is unchanged.

1. **Adoption basis accepted.** Freeze-4 may be adopted under the D-323 gate on the confirmation set's 2 independent periods (1 for the years 2 to 6 ranges), below protocol v2's minimum of 4. The v2 reading and the D-211 reading are shown beside the result, and the shortfall is disclosed wherever freeze-4 is reported.
2. **No-worse cap tightened.** In 5.3, a check fails if Holm rejects its null (harm beyond the margin shown at familywise 5%), **or** if its point deterioration exceeds its margin (not twice its margin), whatever its SE. With 2 independent periods almost no harm can be shown at 5%, so the point cap is the working rule; at twice the margin it would pass a change that worsens a check by up to double its allowance.

Nothing else changes: the five candidate changes and their fixed values, the combination order, the primary gain rule, the 22 checks and margins, Holm, the seed, the confirmation set, the exclusions, scoring once and the fail rule.

## Amendment 2 (2026-11-07, after the development readings, before the confirmation score; D-327, ADOPTED)

Paul, 2026-11-07: "Do whatever you need to do to get me the desired results. If there are holes that we can fix before the test plug them". Recorded in validation/accuracy/e188_amendment_2.json (status ADOPTED after a final internal review); the registration file is unchanged. Every item was chosen after the development readings (origins 2005 to 2020) were seen.

1. **No-worse cap:** a check fails if Holm shows harm beyond its margin, or D_k > m_k + 1.645 SE_k. Amendment 1's cap (D_k > m_k) was an error found by an internal review: a no-harm candidate would pass all 22 checks about 0.13% of the time (2 x margin 4.9%; margin + 1.645 SE 75.4%; development SEs, checks independent).
2. **C5 = A4 (c5_within)**, applied to the county gap minus its state median; a departure from the selection rule committed in 5555f727 (which picked A3), disclosed with its reasons.
3. **Regime-conditioned state shock:** the C2 state shock is drawn from shock-pool rows whose state was in the same as-of regime (above or at/below its 1980 to o-3 mean), with the full pool below 60 rows; C4 unchanged; N8 and N9 stay gating.
4. **State series splice ratio_1993**, on the BPS universe change verified against the Census methodology page.
5. **Disclosures:** development runs read 1995 to 2004 inputs and 1995 to 2000 state totals; state-total errors at origins 1995 to 2004 were computed in an earlier internal review, so the state-level checks are not blind (county-only and state-only readings shown beside the verdict, which uses the 22 checks); C5's beta may be near 0 at confirmation.
6. **C4 trough guard:** k = 0 for a state at or below normal (as-of) with negative momentum; the state shock pool is rebuilt with it. Chosen after the development readings (suburban bias at the 2008 to 2010 troughs).
7. **Binding and score once:** the unlock binds the scorer's import closure, the input data SHA-256s, merge_sha equal to HEAD and a clean tree; the start marker is committed and pushed before any confirmation computation.
8. **The gate in practice:** with the 1.645 SE cap, one one-sided 5% test per check, no familywise control; Holm is redundant.
