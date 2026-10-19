# G1 design: short-horizon dynamic baseline

Status: design and data only (D-209, E-155). Nothing in this document has been fitted to, or scored on, real permit
data. G1 is pre-registered only after G0 (the measurement audit) reports (D-208). Sealed county-years and the locked
set are untouched. No production output for the masked states (D-157) is read or shown.

**Paul's specification (2026-10-19), summarised.** A hierarchical national, state and county model of monthly or
quarterly permit transitions, simulated forward to five years. The influence of current signals is damped over the
horizon, and county responses are partially pooled. It starts with permit history alone. The economy selector stays as
scenario mode, and "typical" becomes the forecast that integrates economic uncertainty. (The verbatim wording is in
the task record; one of its words is on the R19 list, so it is not repeated here.)

## 1. What Census publishes (verified from the BPS documentation, 2026-10-19)

Sources were fetched on 2026-10-19 by `uv run python -m pipeline.g1_data fetch`, through `pipeline.http`. Each is
archived with its SHA-256 in `validation/g1/provenance.json`:

- **BPS methodology page,** "How the Data are Collected":
  https://www.census.gov/construction/bps/methodology.html (SHA-256 `df483630…05d0a70a`). The page is generated
  dynamically, so a later fetch may differ in markup. Every quote below was checked as a string against this copy.
- **County ASCII documentation,** dated February 9, 2022:
  https://www2.census.gov/econ/bps/Documentation/cntyasc.pdf (`21653ec1…1f30b2e8`).
- **State ASCII documentation,** dated February 9, 2022:
  https://www2.census.gov/econ/bps/Documentation/stateasc.pdf (`c80b3311…d41a8cb4`).
- **Directory listings** of https://www2.census.gov/econ/bps/County/ and https://www2.census.gov/econ/bps/State/,
  which give file names and posting times. 1,436 BPS files were fetched, about 87 MiB.

The G0 audit reached the same findings on the same pages (coordinator note, 2026-10-19). Quotes are under 15 words.

| Question | Finding | Quote (source) |
|---|---|---|
| County frequency, first year | Monthly county files from January 2000 (current month and year to date). Annual county files from 1991 in the documentation; from 1990 on the server | "2000 forward: CO<YYMM>C.TXT" and "1991 Forward: CO<YYYY>A" (county documentation) |
| What a county monthly file covers | Before 2022, only counties whose permit offices are asked to report monthly | "County totals for all counties in which permit offices are requested to report" (county documentation) |
| State monthly | Current month and year to date; on the server from January 1988 | "Current month - data tabulated for only that survey period." (state documentation) |
| County monthly: survey-based or imputed? | Before January 2022, a tally of places asked to report monthly, with no estimate for the rest. From January 2022, every place in the universe, with non-reporters imputed | "for counties not fully covered by monthly reporters, county totals will be incomplete" and "all aggregates include data on all places in the current universe" (methodology) |
| State monthly before 2022 | A probability-sample estimate for the whole state, subject to sampling error | "monthly estimates were based on a probability sample and subject to sampling error" (methodology) |
| Imputed vs reported | Every file carries two blocks: estimates with imputation, and reported only | "Reported Only - includes only reported data for respondents." (county documentation) |
| Annual county totals | Complete: every permit office | "Annual county totals include estimates for all permit offices." (methodology) |
| Annual vs monthly sums | Annual data replace monthly data. Year-to-date files carry late reports, so monthly files do not sum to year to date | "If both monthly and annual data exist, the annual data are used." and "summing the published monthly data will not generate the published year-to-date estimate" (methodology) |
| Revisions | Monthly files are not revised below the national and regional level | "Monthly data are not revised except for the highest aggregates" (methodology) |
| Breaks | 2004 and 2014 universes (about 19,300 and 20,100 places); annual universe updates from January 2023; monthly redesign January 2022; imputation by region to December 2024, by division plus CA, FL and TX from January 2025 | "imputed by factors calculated at the region level" (methodology: before January 2025) |

**What the files show** (`validation/g1/data_summary.json`; the masked states are excluded from every figure and
appear only as pass/fail):

- **Before 2022:** monthly county files list only about 720–830 counties a year; the January 2000 file lists 726.
  In 2000–2021, 26% of annual county-years have a monthly row. Those rows hold 71% of permitted units.
  - Where a county does appear, its December year-to-date is close to the annual total (10th–90th percentile
    0.98–1.02), so the listed counties are effectively complete.
- **From 2022:** monthly files list about 3,020 counties, and 91% of county-years have a monthly row.
  - The December year-to-date (imputed) and the annual total (annual reports) differ more (10th–90th percentile
    0.63–1.25).
  - The median imputed share of state quarterly totals is 0.23.

**One cleaning step.** A few files list one county code on two rows. In Alaska, 2012–2016, a borough and a
municipality share one code. Those rows are summed, and the number of source rows is kept.

**Real-time vintages.** Monthly files are first releases, because they are not revised below the regional level.
Their availability date is set as follows:

- **Posted October 2016 or later:** the posting time on the listing.
- **Re-posted in bulk on 2016-09-30:** the release date is not on the listing, so the first day of the second month
  after the reference month is used. This is a conservative assumption; G0 is asked to confirm it.
- **Annual files:** 1 June of the next year, E-137's rule.
- **Quarterly rows** take the later of the current-month and year-to-date files' dates.
- **No annual field on a quarterly row.** Quarterly rows never carry an annual-file field (annual total, monthly
  coverage, imputed share). Those fields live only in the annual frames, with the annual date. The build asserts this
  (`assert_no_annual_fields`), and a test checks it.

Annual files carry only their current vintage. Two carry update notices (`co1807updatednotice.txt`,
`co2022aupdatednotice.txt`), and earlier annual vintages are not archived on the server. This is disclosed.

## 2. Frequency choice

**Choice.** National and state transitions run by quarter. Counties enter as annual shares of their state, observed
on the complete annual county totals, which is the champion's target. They take a current-year signal from the
quarter-end year-to-date files.

**Why not monthly.** County monthly files cover only about a quarter of counties before 2022, and are complete only
from 2022. That is four years and no full cycle. State monthly series are complete but noisy and strongly seasonal,
and a month's current-month file misses late reports. Quarters average out most of this and still give 20 or more
steps over the horizon.

**Why counties are annual.** A pre-2022 county quarter exists only for the roughly 800 counties listed monthly, so
a county quarterly model would cover a quarter of counties for most of the history. Annual county totals are complete
from 1990 for every county.

**The current-year county signal.** It is the same-months year-to-date growth, set to 0 for counties without monthly
rows, and weighted by the county's monthly coverage in year A0. The current year's coverage needs its own annual
file, which is not public at the origin. Before 2022 it is the growth over the year-ago tally. This is consistent
within a county, because the counties listed monthly change little from year to year.

**How the bridge-year nowcast handles the 2000–2021 incompleteness.** Before 2022, a county's monthly files tally
only the places asked to report monthly, and 74% of county-years have no monthly row at all. The nowcast therefore
uses each county's tally only against itself:

1. **The signal** is log(YTD(A0+1, Q1) + 1) − log(YTD(A0, Q1) + 1). It uses the same months from two
   year-to-date files of the same county, each dated by its own posting (section 1). A level is never read from a
   pre-2022 monthly file.
2. **The county must be listed in both years' files.** Otherwise the signal is 0 and its weight is 0. Such a county's
   bridge-year share then moves only through its pooled response to the state path and its residual, as in any other
   year.
3. **Weight.** The weight is the county's monthly coverage in A0 (December year-to-date ÷ the A0 annual file, both
   public at the origin), capped at 1. It is set to 0 below 0.9, where the tally misses a material part of the county.
   The threshold is fixed here; its sensitivity at 0.8 and 0.95 is reported.
4. **Two regimes, two weights.** The pooled weight γ is estimated separately before 2022 (γ_tally) and from 2022 on
   (γ_census, imputed universe). The same tally means different things in the two regimes.
5. **No signal across the redesign.** When the bridge year is 2022, the two files lie on opposite sides of the
   January 2022 redesign, so the signal is 0 for every county.
6. **The state level is unaffected.** State monthly series are whole-state estimates in both regimes, and only their
   residual scale differs by regime (section 3).

**Universe changes (2004, 2014, annually from 2023) and the 2022 redesign: level adjustments decided from training data
only.**

- **Default.** No level adjustment. Each break is carried as a regime indicator (`BREAKS`).
- **The test, at each break b with its first quarter t_b (Q1 of 2004, 2014, 2022 and each year from 2023):** compute
  each state's seasonally adjusted growth residual at t_b. Compare it with that state's Q1 residuals in non-break
  years. The step is the precision-weighted mean of these differences across states, pooled under D-136 with each
  state's step shrunk toward it.
- **When an adjustment is made.** Only if the pooled step's absolute value exceeds two SEs (state-block bootstrap).
  The adjustment then shifts the pre-break levels by each state's shrunk step, so growth across the break is not
  counted as a shock.
- **Counties.** The same test runs on annual county log shares at the break year. Its unit is the county-year, and
  pooling runs within the state.
- **Origin safety.** A break enters the test only once its first quarter and four later quarters are public at the
  fold's information date. Before that, the break quarter's residual is excluded from the residual pool and from φ
  estimation, which is conservative and needs no adjustment. The decision is re-made in every fold.
- **Cross-check, not an input.** Census's "Building Permits Universe Overlap table" (units under the new and old
  universes in the update year; methodology page) is reported beside the estimate where it is available by the
  information date.

**Which quarterly series.** The state quarterly series is the sum of the current-month files (first releases,
`units_cm`). The year-to-date difference version (`units_ytd_diff`) is kept as a sensitivity. The level gap between
quarterly sums and annual-file totals is calibrated (section 3).

## 3. The hierarchical transition model

All series are in logs. Quarterly series are seasonally adjusted with quarter-of-year factors, estimated from
training data only and partially pooled from each state toward the national pattern.

**National driver.** The national series is observed, not latent. It sums a fixed set of 47 states: every state that
holds no sealed county in any year. That keeps the composition constant over time and keeps every sealed value out of
every aggregate. Let g_N(t) be quarterly log growth and y_N(t) the adjusted log level:

    g_N(t) = m_N + φ_N · (g_N(t−1) − m_N) − κ · (y_N(t−1) − A_N(t−1)) + e_N(t)

**State.** For state s:

    g_s(t) = α_s + λ_s · g_N(−s)(t) + u_s(t),   u_s(t) = φ_s · u_s(t−1) + e_s(t)

- **The national term,** g_N(−s), excludes state s itself, so large states do not load mechanically on themselves.
  In simulation, the full national path drives every state. For the 47 states inside it, a state's own shock
  therefore enters twice, bounded by its share of the national total. This is accepted for simplicity, and the share
  is reported.
- **Defaults** that keep the champion's level-holding behaviour (D-068: trend carry-over hurt): m_N = 0, α_s = 0 and
  κ = 0. A nonzero value is adopted only if it beats the default by more than one SE in the fold's inner loop, under
  the program's one-standard-error rule.
- **Bridge-year level.** With these defaults and no momentum, the forecast holds the level the bridge year's published
  quarters show.
- **Residual scale by regime.** State residuals before 2022 also carry sampling error (methodology). Residuals are
  therefore divided by their regime's robust scale (pre-2022 or 2022 on), and multiplied by the current regime's scale
  when they are drawn.

**Annual calibration.** Each state's simulated annual total is the sum of its quarters times exp(calib_s). calib_s is
the median log ratio of annual-file totals to quarterly sums over the training years. It is partially pooled across
states and origin-safe, using only years whose annual file was public at the origin.

**County.** For county i in state s and calendar year Y, the log share is z_i(Y) = log(C_i(Y)+1) − log(S_s(Y)+1):

    z_i(Y) = z̄_i + ρ · (z_i(Y−1) − z̄_i) + (β_i − 1) · (G_s(Y) − Ḡ_s) + η_i(Y)  [+ γ · ytd_i in the bridge year]

- **ρ** defaults to 1: no pull toward a long-run share. E-152 found the urban shortfall is growth, and its share pull
  was set to 0 in every fold. ρ < 1 is adopted only under the one-SE rule, with z̄_i the mean share of the 15-year fit
  window (assumptions/baseline.yaml fit_window_years).
- **β_i** is the county's response to the state cycle: β_i > 1 means the county swings more than its state.
- **Identification.** The shares pass through a softmax within the state, so only differences in β matter. The pooled
  β are centred so that their share-weighted mean within the state is 1.
- **Coherence.** The softmax also renormalises the "+1" in log(C+1), so the counties sum to the state exactly in every
  draw. The county level adds no level of its own.

**Current signals at the origin.** There are three:

- the latest national quarterly momentum, g_N;
- each state's latest deviation, u_s;
- each county's year-to-date signal, which enters the bridge year with a pooled weight γ.

## 4. Damping of current signals over the horizon

**Functional form.** The influence of a current signal at forecast step h is exponential: w(h) = φ^h. This applies
to national momentum (φ_N) and to state deviations (φ_s). The county signal enters the bridge year only. The half-life
is ln 0.5 / ln φ steps. φ = 0 means no momentum, and φ = 1 means the signal is carried undamped. Damping applies to
growth, so a level already reached persists.

**Estimation.**

1. **φ_N and κ, jointly.** A grid search (φ from 0 to 0.99 in steps of 0.01; κ from 0 to 0.10 in steps of 0.005)
   minimises the mean absolute error of the cumulative log level over steps h = 1 to 20 quarters. The error is taken
   over rolling inner origins whose targets end on or before the fold's information date. Ties go to the smaller value.
   This is a multi-step loss, not a one-step likelihood: the five-year total is the target, and one-step fits tend to
   over-carry momentum.
2. **λ_s.** A least-absolute-deviation regression of g_s on g_N(−s) over the training quarters.
3. **φ_s.** The same multi-step grid search, run on the state's deviation u_s = g_s − α_s − λ_s g_N(−s).
4. **Standard errors.** Each φ_s (and κ) gets a moving-block bootstrap SE over its inner origins: blocks of 8
   quarters, 200 resamples (`phiBootstrapSe`).
5. **Pooling.** φ_s is pooled across states toward their precision-weighted mean (section 5), not toward φ_N, which
   measures a different quantity.

**Why pooling is needed.** On synthetic AR(1) growth with true φ = 0.6, the specified estimator (H = 20) gives
10th–90th percentile estimates of:

- 0.17–0.83 on 68 quarters, the state history available at the 2005 origin;
- 0.36–0.76 on 148 quarters.

Pooling 51 states (true spread 0.08) with bootstrap SEs cut the mean squared error from 0.029 to 0.018
(`validation/g1/feasibility.json`). The pooling under-shrinks, though: the estimated τ² is 0.049 against a true
0.0064. The median bootstrap SE (0.137) sits just below the estimator's real spread (about 0.15 on 148 quarters).
Before pre-registration, the bootstrap SEs are therefore calibrated by simulation: they are multiplied by the ratio of
the simulated spread to the bootstrap SE at the same series length and H, and this is re-checked in the feasibility
file.

## 5. Partial pooling (D-136)

One mechanism everywhere. Every place-level coefficient is shrunk toward its group mean in proportion to its noise:

    θ̂_i(pooled) = w_i · θ̂_i + (1 − w_i) · θ̄_g,   w_i = τ_g² / (τ_g² + se_i²)

The between-unit variance τ_g² is estimated by the method of moments (DerSimonian and Laird 1986), and θ̄_g is the
precision-weighted mean. Groups and SEs are fixed before use:

| Coefficient | Group pooled over | SE |
|---|---|---|
| λ_s, φ_s, calib_s, seasonal factors | All states | Block-bootstrap SE |
| β_i | County type (rural, suburban, urban, from `countyTypeLookup` in model/src/eligibility.ts) within the state; cells with fewer than 10 counties borrow the national type mean | Regression SE from the county's annual share series, plus a measurement term |
| γ (year-to-date weight) | One pooled value | Bootstrap SE |

The measurement term grows with the county's imputed share (from the "reported only" block) and with low monthly
coverage, so heavily imputed counties are pulled harder toward their group. Its scale comes from G0 (section 12).

Zero-permit years keep log(units + 1). Sparse counties take their β almost wholly from the group. Nothing is city- or
state-specific beyond the sealed filters and data gaps D-136 allows.

## 6. Forward simulation, common random numbers and aggregation within each draw

**Calendar.** Output year 0 is the bridge year A0+1, where A0 is the last year with a public annual file. The bridge
year holds its published quarters plus simulated ones; years 1 to 5 follow.

| | Information date | Bridge year | Published quarters | Reported years |
|---|---|---|---|---|
| Back-test, champion geometry | 1 June of A0+1 | A0+1 | 1 (Q1) | A0+1 to A0+5: the bridge year is the champion's year 1 |
| Back-test, production geometry | 1 October of A0+1 | A0+1 | 2 | A0+2 to A0+6, with the bridge year not reported (both arms) |
| Production | October 2026 | 2026 | 2 | 2027–2031 |

The county shares step once per calendar year from A0, starting with the bridge year, which is where the year-to-date
signal enters. Year indices are pinned to calendar years, and a test checks this for 0 to 3 published quarters.

**Shocks.** Shocks come from a block bootstrap of whole historical calendar years, Q1 to Q4 in order:

- **Residuals:** the one-step residuals of the fitted transitions, centred to median zero within regime. The same
  historical year supplies the national, state and county residuals in a draw, so booms and busts move together, as
  in the champion's shared-year bootstrap.
- **Block length** L is 1, 2 or 3 years. It is chosen in the inner loop as the length whose five-year-total interval
  score is lowest on the training origins. Longer blocks keep multi-year persistence that one-year blocks cut.
- **Missing residuals.** A unit missing a residual for the drawn year (a sealed state-year, or an absent county-year)
  uses its own residual from one other complete year. That year is chosen once per (seed, draw, output year, unit),
  at the same quarter position, so a substituted year stays whole. A residual index
  outside the pool throws an error, and so do pool lengths that do not match.

**Ranges.** Ranges are the quantiles of the simulated draws. If the inner-loop 80% coverage of the five-year total
falls outside 70–90%, one width factor, pooled across states and estimated in the inner loop (origin-safe), scales
the centred log draws. It is reported by fold.

**Common random numbers.** The historical year for draw d and block b depends only on (seed, d, b), through a
counter-based generator (`crnUniform`). So:

- Extending the horizon leaves the earlier years' periods unchanged.
- Changing one state's parameters, or adding a county to it, leaves every other state unchanged. Within the changed
  state, the softmax moves the sibling counties.
- Typical and the scenario conditions use the same seeds but draw different historical years.
- The champion uses its own generator, so G1 against the champion is paired by row (county and start year), not by
  draw.

**Aggregation.** County totals are shares of the state draw, so counties sum to the state within each draw, to
floating-point precision (measured: 1.6 × 10⁻¹⁵ relative). District totals use the existing D-205 county-part
shares, draw by draw, so districts sum to the state in every draw. Quantiles are taken only after summing; a test
checks that a sum of county medians differs from the state median.

## 7. Origin-safe training

- **Every row carries an availability date** (`available`) under the section 1 rules. `originSafe` throws on a row
  without one and on any usable row whose period ends after the origin.
- **Everything is re-estimated in each back-test fold,** using only rows available by the fold's information date and
  inner origins whose h-step targets end by then: seasonal factors, φ, κ, λ, β, ρ, γ, calib, the pooling variances,
  the block length, the residual pools and the width factor.
- **State held out:**
  - All pooled hyperparameters, and the fold-level choices (κ, L, width factor), are fitted without the held-out
    state.
  - The held-out state's own pre-origin history is used as its starting data (its u_s, y_s and shares), and it stays
    inside the national driver series, as data, not as a fitted target.
  - Sealed county-years never enter.
- **Sealed states (masked under D-157 as well):**
  - *Back-test state rows,* in both arms, are scored against the sum of unsealed counties, as the champion's D-151
    state target is. G1 forms that sum draw by draw from its county draws.
  - *State-origins whose state quarterly series is cut by the seal before the bridge year* are dropped from both arms
    (paired), with the number reported without values.
  - *Production:* G1 does not run for these states while the no-inspection rule stands; they keep the champion. Their
    treatment after the fresh cases are scored is a decision for Paul.

## 8. "Typical" and the economy selector

**Typical (default).** Block starts are drawn from every training year, so the forecast integrates economic
uncertainty over the historical mix of expansions and contractions in the training window. The damped current signals
add the near-term momentum known at the origin. It is a probabilistic five-year forecast. It still does not forecast
turns of the housing cycle beyond what the damped signals carry.

**Wording, drafted now and applied only if G1 is adopted, as part of the adoption** (coordinator, 2026-10-19). It
would replace the D-169 sentence:

> "Under a typical economy, the range covers the ups and downs of past housing cycles. The expansion and downturn
> settings show the comparison if the coming years resemble one of those periods. Glassbox does not forecast when the
> housing cycle will turn."

Until then, the D-169 sentence stays unchanged.

**Expansion and downturn (scenario mode, D-169 kept).**

- **Paths.** A path starts in a historical year of that phase and then follows the actual historical sequence, so a
  downturn includes its recovery, as D-169's periods do. Past the end of the training years, typical blocks continue.
  The same seeds as typical are used.
- **Phase labels.** Years are labelled with E-151's turning-point rule, applied to the annual national series of the
  fixed composition: local extrema with moves of at least 0.15 in log terms, alternating peak and trough. Bust years
  run from peak to trough, and expansion years from trough to peak. Labels are computed with data to the origin only,
  and the last, unconfirmed phase stays unlabelled.
- **Downturn** keeps the E-043 stress path for the ADU, missing-middle and TOD increments (D-173). Expansion has no
  stress path. Every result stays labelled "under a <condition> economy".

**Credit.** G1 uses permit history alone, so no Senior Loan Officer Survey series enters. A later credit signal must
keep the construction and land development questions (from 2013:Q4) and the discontinued combined CRE series as
separate series, and never cumulate net tightening into a level (G0, E-154).

## 9. Feasibility on synthetic data (done)

The code is `cli/g1-sim.ts` (simulator), `cli/g1-feasibility.ts` and `tests/model/g1-sim.test.ts`, plus
`tests/python/test_g1_data.py`. These use synthetic parameters or fixture files only; no real permit value is read.
Results are in `validation/g1/feasibility.json`:

- calendar alignment for 0 to 3 published quarters, with published quarters entering the bridge year unchanged;
- identical draws for the same seed;
- counties and districts summing to the state in every draw;
- misaligned pools throwing, and missing residuals replaced, with no NaN;
- common random numbers holding as stated in section 6;
- downturn paths starting in bust years and following history;
- damping weights of φ^h;
- county-response pooling cutting mean squared error from 0.158 to 0.042 (400 units; τ² 0.09 true, 0.098 estimated);
- the damping estimator's spread and the state pooling in section 4;
- origin safety refusing undated rows;
- sealed county-years and state-years dropped at parse, with poison values;
- the national series using never-sealed states only.

The simulator lives outside `model/src`, so production run IDs and golden outputs do not change.

## 10. How G1 differs from E-137, E-141 and E-143

Those experiments kept production's county paths and added one state-level term from one signal:

- **E-137:** the April year-to-date permits against a year earlier, with county shares from E-120.
- **E-141:** the same signal as a compounding state drift.
- **E-143:** the same signal as a flat, capped level shift.

Each scalar was fitted on annual state rows. All three improved bust bias and skill but moved pooled and rural bias
beyond noise (D-184).

G1 replaces the baseline's dynamics rather than adding a drift:

- quarterly national and state transitions, with damping rates estimated by multi-step loss and pooled;
- county responses estimated and partially pooled, so rural counties are not forced to follow the state signal one for
  one (E-141 and E-143 applied one drift to every county in the state);
- a coherent top-down share model in place of independent county paths;
- a calendar-pinned bridge year that uses the published quarters;
- a joint block bootstrap of historical years;
- a "typical" forecast that integrates economic uncertainty.

The failure mode that stopped E-141 and E-143 is named in the gate: full-cycle pooled bias, bust bias and bias by
county type are no-worse checks (N0, N2), under D-211's 0.02 log-point margin and 2-SE guard.

## 11. Pre-registration plan (registered after G0, before any fit)

**Registered 2026-10-19 as `validation/g1/e155_prereg.json`.** That file is binding where it differs from this
section. It differs in four places:

- N4 (retrocasts) and N6 (scenario coverage) are not run in the first scoring, and both are required before any
  adoption.
- Bust targets T4–T5 are reported separately.
- Coverage and WIS are gated on the origin-safe origins 2016, 2018 and 2019.
- The defaults (γ = 0, L = 2, no width factor) and the start-level choices are fixed.

**Gate rule.** D-211 (Paul, 2026-10-19; commit 25985b9) applies to experiments registered from now on, so it
governs G1:

- No-worse checks use fixed margins (table below).
- A 2-SE guard sits on top: a check fails if G1 is worse by more than two state-clustered SEs of its own paired change
  against the champion, even inside the margin.
- The D-191 value (one SE of the paired change) is reported beside every check and does not gate.
- Placebo values from `validation/noise_tolerances.json` are also shown, for transparency only.

**Champion.** The production baseline at the pre-registration commit (E-117 anchor, typical economy). Its back-test
rows come from `cli/baseline-backtest.ts --row-quantiles`, as in D-207.

**Rows.**

- *Horizon, size and type breakdowns:* the E-058 rows (start years 2010–2014, 2016, 2018, 2019), the humming
  criterion 1 and 4 basis.
- *Full cycle and phase:* the E-108b rows (start years 2005–2020), which is D-207's cycle-phase basis. Bust is
  2005–2009 and expansion 2010–2019.
- *Sealed county-years* are dropped, and masked-state rows dropped under section 7 are dropped from both arms.
- *Champion geometry:* information dates and targets are the champion's (section 6).
- *Production geometry* is a second row set: A0+2 to A0+6, information date 1 October of A0+1. The champion arm runs
  with its production bridge-year setting (D-019).
- *Bridge year:* its share of G1's change is reported separately, so no adoption can rest on a year production never
  shows.

**Breakdown groups.** These are D-207's groups, now in `validation/humming.json`, with bins as fixed in
`validation/experiments/d207/spec.json`: horizon year, county size bin, county type and cycle phase.

**WIS.** WIS is D-207's definition: Bracher et al. (2021), K = 2 (the median and the 80% and 50% ranges), on
log(units + 1), averaged over rows. A 19-quantile WIS is reported beside it.

**Targets.** All three must improve by more than one state-block bootstrap SE of the improvement (2,000 resamples):

- **T1:** |pooled median signed log error| on the E-058 rows.
- **T2:** county mean absolute log error, paired by county and start year, on the E-058 rows. County skill against
  last3 is reported.
- **T3:** state mean absolute log error, paired by state and start year, on the E-058 rows. State skill against last1
  is reported.

**No-worse checks (D-211 margins plus the 2-SE guard; D-191 value beside each).**

| Check | What | Margin |
|---|---|---|
| N0 | Full-cycle pooled \|bias\|, and bust \|bias\| | 0.02 log points |
| N1 | Distance of 80% and 50% coverage from nominal, county and state, five-year total; and in every D-207 breakdown group (horizon, size bin, county type, cycle phase) | 2 points county, 3 points state |
| N2 | \|bias\| for rural, suburban and urban counties, on the E-058 rows and on the full cycle | 0.02 log points |
| N3 | WIS, county and state, overall and in every D-207 breakdown group | 1% county, 3% state |
| N4 | Six tuning retrocasts: mean interval score relative to the actual change; and no case inside the champion's 80% range falls outside | 5% (the case rule has no margin) |
| N5 | Downturn guard: county mean absolute log error for start years 2005–2009 (E-152 NW7) | 1% |
| N6 | Scenario mode: county 80% coverage of the expansion and downturn conditions on their phase start years (D-169's G3 check) | 2 points |
| N7 | Release rows: `validation/release_validation_states.json` unchanged (G1 does not touch them) | none (identity) |
| N8 | Production geometry: T1–T3 on the production-geometry rows | Bias 0.02 log points; error 1% county, 3% state |

The number of checks is fixed at registration from the D-207 bin list. For each check, the record shows:

- the margin;
- the 2-SE guard value;
- the D-191 value;
- the verdict.

**Reported, not gating:**

- PA and NH baseline headlines (a baseline replacement aimed at a known low bias is expected to move them);
- bias by type and phase;
- κ, L, φ and the width factor by fold;
- the humming table before and after, with exact coverage beside each 80% target.

**Adoption.** Only if every target and check passes out of sample. Otherwise G1 is recorded as not adopted, and the
goldens stay byte-identical.

## 12. What G1 needs from G0; questions for Paul

**Needed from G0 before pre-registration:**

1. Confirmation that pre-October-2016 monthly files are first releases, and the release lag to use where no posting
   date exists (now the reference month plus two months).
2. Per county-year reporting metadata (imputed share, monthly coverage, response) and its conversion into the
   measurement variance in section 5.
3. Whether the 2014 and 2023 universe changes and the 2022 redesign need level adjustments, or only the regime
   indicators G1 carries (`BREAKS` in `pipeline/g1_data.py`).
4. The effect of the January 2025 imputation change on 2025–2026 imputed shares.
5. Any change to the outcome measure or the champion.

**Settled (coordinator, 2026-10-19, under existing rules):**

- **Locked set: kept flagged, never fitted or scored.**
  - 543 counties listed in a county-keyed locked family are flagged `in_locked_family` in the county data.
  - No G1 fit or score row may hold one. `pipeline/g1_data.py` `fit_rows` drops them, and `assert_no_locked` refuses
    them, by flag or by geoid; `tests/python/test_g1_data.py` checks both.
  - In the comparison, the same counties are dropped from the champion arm (paired).
  - In simulation, a flagged county takes pooled parameters only. Its origin share is used, as a starting level, so
    its state still sums correctly.
  - State series come from the state files and are not affected.
- **On-screen wording:** drafted in section 8; it changes only if G1 is adopted.

**Open for Paul:**

- **Masked states.** How should they be treated in production after the fresh cases are scored (section 7)?

## 13. Expected compute time

Measured on synthetic data (Node 24, one thread, this laptop):

| Task | Time |
|---|---|
| Simulation: 5,000 draws, 51 states, 3,162 counties, 6 calendar years (`simulate_seconds`) | 3.1 s |
| One state such as Pennsylvania | about 0.15 s |
| Estimating and bootstrapping 51 state damping rates (148 quarters, 50 resamples) | 1.4 s |

Back-test estimate (15 start years; state held out):

- **Done once per start year:** the state-level φ_s estimates and their bootstrap SEs (200 resamples), and the county
  regressions. They use only pre-origin data, and each state's own estimate does not depend on which other state is
  held out. Cost: about 6 s × 15 = about 1.5 min.
- **Done once per fold:** the pooling and fold-level choices (765 folds, closed form and short grids), in under a
  minute in all.
- **Simulation:** only the held-out state's counties are simulated in each fold. Every county is therefore simulated
  once per start year: about 1.3 s at 2,000 draws, × 15, = about 20 s.
- **Block-length and width choices:** these add inner-loop simulations of about 3 × 15 × 1.3 s, about 1 min.

| Task | Time |
|---|---|
| Full back-test, total, run for both geometries | about 5–10 minutes |
| Six retrocasts | under a minute |
| Production state run | under 0.5 s added, within the speed targets in TUNING-PROGRAM §2 |
| `pipeline.g1_data build` | 30 s |
| Fresh fetch (1,441 requests at 1 s or more each) | about 30 minutes |
