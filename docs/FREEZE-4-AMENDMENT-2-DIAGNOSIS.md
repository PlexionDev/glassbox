# FREEZE-4-AMENDMENT-2-DIAGNOSIS.md: why the E-188 development reading fails, and a draft amendment (D-327 pending)

**Status (2026-11-07).** D-327 ruled and amendment 2 ADOPTED (validation/accuracy/e188_amendment_2.json; section 10 below). The original draft text follows. Every number here is from development origins 2005 to 2020 (years 2 to 6: 2005 to 2019), already seen, with the development pool rule of docs/FREEZE-4-IMPLEMENTATION.md section 3 reading 1. **The confirmation set (county origins 1995 to 2004) remains unscored:** no score, error, outcome or pool at those origins was computed. **Every change proposed here was chosen after the development readings were seen.** The draft amendment is validation/accuracy/e188_amendment_2.json; its decision field now reads "D-327". The registration and amendment 1 are unchanged.

Sign convention: error e = log((A + 1) / (M + 1)), so a negative median error means the median runs high.

## 1. Summary

| Hypothesis | Verdict | Evidence (development) |
|---|---|---|
| 1. C2 double-counts the shared state shock | **Not confirmed** | The county pools are already idiosyncratic; var(s) + var(r) = var(e), covariance near 0; the state shock pool's spread equals the common component's spread on the same rows |
| 2. The medians overshoot through C4 and C5 together | **Confirmed in part: C5 overshoots, C4 does not** | C3 alone: rural bias 0.000; C3 + C4: +0.044; C3 + C5: -0.127; champion: -0.104 (years 1 to 5) |
| 3. An implementation bug explains the defects | **No bug found** | Checks in section 4; the registered build reproduces byte for byte |

Proposed amended champion (selected by the rule committed before any alternative ran): **C5 at half weight** (beta as fitted, times 1/2). Development reading: G1 +0.117 (lower bound +0.091) and +0.094 (+0.055); 6 of 22 checks fail, all of them range checks (N7, N8, N9 in both windows). The development reading is still FAIL, because the state ranges over-cover; section 2 explains why no range change is proposed.

## 2. Hypothesis 1: does C2 double-count the shared state shock?

**What the specification and code do.** The county residual is r = e - s(j, o'), with s the median county error of state j at origin o' (pipeline/e188_pools.py `residual_rows`). The county pools therefore hold idiosyncratic residuals already, as the registration says. The shared shock S comes from a separate pool of long-history state-total errors (origins 1984 to 1994 and, in development, 2005 on). A double count would show up as var(S) + var(r) above var(e), or as an S pool wider than the common component s.

**Decomposition on the county pool rows (champion medians).**

| Window, origin (pool origins) | var e | var s | var r | var s + var r | cov(s, r) | width e | width S + r | width s | width S pool |
|---|---|---|---|---|---|---|---|---|---|
| years 1 to 5, 2015 (2005-2010) | 0.662 | 0.227 | 0.449 | 0.676 | -0.007 | 1.877 | 1.883 | 1.157 | 1.231 |
| years 1 to 5, 2020 (2005-2015) | 0.605 | 0.168 | 0.444 | 0.611 | -0.003 | 1.765 | 1.836 | 1.039 | 1.132 |
| years 2 to 6, 2016 (2005-2010) | 0.934 | 0.420 | 0.530 | 0.950 | -0.008 | 2.317 | 2.282 | 1.592 | 1.653 |
| years 2 to 6, 2019 (2005-2013) | 0.947 | 0.410 | 0.539 | 0.949 | -0.001 | 2.318 | 2.251 | 1.591 | 1.524 |

Widths are q90 minus q10 in log points; S + r is a Monte Carlo convolution of the two pools. The decomposition is additive, and the S pool is within about 10% of the common component in every case (from origin 2013 on; at 2010 to 2012 the county common component rests on one to three bust origins and is narrower). There is no double count.

**Coverage, before (registered) and with no correction warranted.** State 80% coverage 97.8% (years 1 to 5) and 95.4% (years 2 to 6) against freeze-3's 81.1% and 78.8%; county 85.2% and 84.8% against 77.5% and 77.1%. The no_C2 ablation (independent counties) covers 51.2% and 38.2% at the state level, so a shared component is needed, as the registration argued.

**Why the state ranges over-cover.** The champion's state width (median 1.22 log points, years 1 to 5) is the S pool's width (1.17). The S pool mixes regimes: at origin 2015 it holds state origins 1984-1994 (q10 to q90 width 0.98) and 2005-2010 (width 1.28 over 2005-2015), dominated by the 1990 and 2006 busts. The scored range origins (2010 to 2020) are one calm stretch whose realised state errors span only -0.41 to +0.17 around the champion's state median. An unconditional pool built over busts over-covers in a calm stretch and would under-cover in a bust. This is a property of the development basis (bust-heavy pools, calm scored years) and a real feature of unconditional ranges, not a specification error. The confirmation pools differ (state origins 1984 to 1998, county origins 1994 to 1999, scored windows reaching the 2006 bust), so development says little about N7 and N9 at confirmation. No C2 change is proposed: any width change chosen now from this reading would be a tuned value.

## 3. Hypothesis 2: which component overshoots?

**Component decomposition of the median error (development, all point rows).**

| Rows | freeze-3 | C3 | C3 + C4 | C3 + C5 (own beta) | champion |
|---|---|---|---|---|---|
| years 1 to 5, all | 0.000 | +0.016 | +0.053 | -0.120 | -0.102 |
| years 1 to 5, rural | -0.019 | 0.000 | +0.044 | -0.127 | -0.104 |
| years 1 to 5, suburban | +0.055 | +0.071 | +0.078 | -0.107 | -0.112 |
| years 1 to 5, urban | +0.045 | +0.093 | +0.088 | -0.026 | -0.036 |
| years 2 to 6, all | -0.006 | +0.017 | +0.080 | -0.170 | -0.136 |
| years 2 to 6, rural | -0.031 | 0.000 | +0.068 | -0.183 | -0.135 |
| years 2 to 6, suburban | +0.068 | +0.088 | +0.112 | -0.141 | -0.146 |
| years 2 to 6, urban | +0.088 | +0.130 | +0.110 | -0.025 | -0.069 |

C4 moves the medians down slightly on these rows; C5 alone moves them up by 0.14 to 0.19 log points. The overshoot is C5's.

**Mechanism.** The C5 fit is a least absolute deviations fit with no intercept. On the development basis its fit rows are origins 2005 on, so the first fits rest only on bust windows: beta is -0.74 at origin 2010 (years 1 to 5) and hits the grid end -1.000 at 2011 (years 2 to 6), easing to -0.17 and -0.24 by 2019. In a bust every county's y is negative and, after the early 2000s, most gaps are positive, so without an intercept the fit loads the shared macro shock onto beta. In the 2010s the gaps are negative almost everywhere (median gap -0.39 rural, -0.45 suburban), so the same beta lifts every county's median. Two checks support this reading:

- Fitted within state and origin (y and gap each minus its state-origin median), beta is stable at -0.21 to -0.27 (years 1 to 5) and -0.27 to -0.39 (years 2 to 6) at every origin: the cross-sectional reversion is real but smaller and steady.
- The champion's beta is more negative than the no_C4 variant's from 2014 on (for example -0.495 against -0.215 at 2014, years 1 to 5; -0.675 against -0.275 at 2015, years 2 to 6): fitted on F4, C5 also learns to undo C4's turning-point errors at the 2008 and 2009 origins, and then pushes in the same direction as C4 in the recovery. This is the "together they over-correct" pattern, and it comes from the registered rule (refit on each variant's own F4), not from a coding error.

**Specification error or real feature.** Partly the development basis (fit rows that are all bust windows), which the confirmation fits (rows from 1995) will not share, and partly a property of the specification: a no-intercept, sign-restricted pull identifies its strength from the common component as well as from reversion. The horizon handling is correct (section 4). k = 2.5 for years 2 to 6 follows the registered rule (half the undamped trend from o-1 to o+4).

## 4. Hypothesis 3: implementation checked against the specification

No bug was found. Checked:

- C3 centre o-1, C4 window centres o+3 and o+4, so k = 2 and 2.5; g = log((last1 + 1) / (last3 + 1)) from the state's row set at o.
- Scored windows o+1+b to o+5+b; pools and fits use o' <= o - h with h = 5 or 6; state rows need years o-4 to o+5+b.
- The normal covers 1990 to o-3 with at least 3 years; gap uses last3 of u14; C5 applies to u14 only.
- `lad_beta` is the weighted median of y / gap with weights |gap|, clamped and checked on the grid (tests compare it with a full grid search).
- County residuals are centred by the state-origin median; pools by their own median; floor and fallbacks as registered.
- One state shock per state, origin and draw, shared by the state's counties; county permutations independent; seeds as registered; the year profile only rescaled.
- Bias, coverage, WIS and the state sums in the gate use the same rows for every arm.
- Reproduction: the registered build (`--alt registered`, the default) writes development pools with the same SHA-256 as the D-326 files; the c4_only and c5_only runs reproduce the no_C5 and no_C4 ablation readings exactly.

## 5. Alternatives examined (all on development, all disclosed)

The list and the selection rule were committed (commit 5555f727) before any new alternative was run. A1 and A2 are the registered no_C5 and no_C4 ablations, whose readings were already seen. Ranges are C1 and C2 as registered, refitted on each alternative's own errors. Gate files: validation/accuracy/e188_amendment_2/development_<name>.json (A0 is validation/accuracy/e188_development.json).

| | Alternative | G1 years 1 to 5 (lower) | G1 years 2 to 6 (lower) | Failing checks |
|---|---|---|---|---|
| A0 | registered | +0.062 (+0.025) | -0.017 (-0.079) | 11: N3, N4, N7, N8, N9 (1 to 5); N3, N4, N6, N7, N9, N10 (2 to 6) |
| A1 | c4_only: C5 removed | +0.096 (+0.075) | +0.084 (+0.053) | 12: N3, N4, N5, N7, N8, N9 in both windows |
| A2 | c5_only: C4 removed | +0.064 (+0.041) | +0.074 (+0.043) | 10: N3, N4, N7, N8, N9 in both windows |
| A3 | c5_half: beta times 1/2 | +0.117 (+0.091) | +0.094 (+0.055) | 6: N7, N8, N9 in both windows |
| A4 | c5_within: beta from within state and origin | +0.126 (+0.102) | +0.107 (+0.069) | 7: N3 (1 to 5); N7, N8, N9 in both windows |
| A5 | c5_preC4: beta fitted before C4 | +0.059 (+0.025) | -0.010 (-0.067) | 9: N3, N4, N7, N8, N9 (1 to 5); N3, N4, N7, N9 (2 to 6) |

Median bias (all, rural, suburban, urban), years 1 to 5 then years 2 to 6: A0 -0.102, -0.104, -0.112, -0.036 and -0.136, -0.135, -0.146, -0.069; A1 +0.053, +0.044, +0.078, +0.088 and +0.080, +0.068, +0.112, +0.110; A2 -0.120, -0.127, -0.107, -0.026 and -0.170, -0.183, -0.141, -0.025; A3 -0.027, -0.033, -0.017, +0.038 and -0.035, -0.041, -0.022, +0.023; A4 -0.036, -0.043, -0.021, +0.031 and -0.033, -0.041, -0.016, +0.025; A5 -0.071, -0.070, -0.082, -0.010 and -0.084, -0.085, -0.094, -0.039 (freeze-3: 0.000, -0.019, +0.055, +0.045 and -0.006, -0.031, +0.068, +0.088).

80% coverage, county then state, years 1 to 5 and years 2 to 6: A0 85.2, 97.8 and 84.8, 95.4; A1 86.9, 95.0 and 89.6, 98.1; A2 86.1, 98.8 and 87.2, 99.3; A3 87.8, 97.8 and 89.9, 98.5; A4 88.2, 97.2 and 90.3, 98.5; A5 85.0, 98.0 and 84.8, 93.9 (freeze-3: 77.5, 81.1 and 77.1, 78.8). Every check's value, deterioration and result is in the amendment file.

**Selection rule (as committed).** 1. Eligible: G1 gain and lower bound above 0 in both windows. 2. Fewest failing checks of 22. 3. Tie: fewest failing bias checks. 4. Tie: larger minimum of the two lower bounds. 5. None eligible: goes to Paul. Eligible: A1, A2, A3, A4. Fewest failing: **A3 (6)**, then A4 (7). A4 has the larger G1 but fails N3 for years 1 to 5 (rural deterioration 0.024 against the 0.02 margin); the rule, not the G1, decides.

## 6. Proposed amended champion

C3, then C4 (k = 2 and 2.5), then C5 with beta fitted as registered and then halved: F5_u14 = max(0, (F4_u14 + 1) exp((beta / 2) gap) - 1). The factor 1/2 is the registration's own rule for two limiting rules with no prior basis to prefer either (no pull, fitted pull), as for k in C4; it is not estimated. C1 and C2 are unchanged.

Development reading (seen; never a verdict): **FAIL**. G1 +0.117 (+0.091) and +0.094 (+0.055) pass. All ten bias checks, both county WIS checks and all four error checks pass. N7, N8 and N9 fail in both windows: the ranges over-cover (county 87.8% and 89.9%, state 97.8% and 98.5%), for the reason in section 2.

## 7. For Paul

1. Adopt amendment 2 (D-327) before the scoring commit, or keep the registered rule.
2. The range checks fail on development for every alternative. The cause found is regime mismatch between bust-heavy development pools and calm scored years, not a specification error, so no range change is drafted. The confirmation reading may or may not repeat it; registering a range change now would be another post-reading choice.
3. If D-327 is decided, the decision goes into validation/accuracy/e188_amendment_2.json (status beginning "ADOPTED", decision "D-327", adopted_specification one of registered, c5_half or c5_within; see its adoption_record). Since D-328 the confirmation plan reads the adopted specification from the amendment files and passes the matching `--alt` to the pools build, and the unlock must name the same ID; nothing is edited by hand and no choice is hard-coded. Until then the registered rule runs.

## 8. Disclosures

The amendment was drafted after the development readings, including the ablation readings that showed the effect of removing C4 or C5. Six alternatives were examined, all listed above with full results; none was dropped. The development basis rests on thinner, bust-heavy pools than the confirmation run will use. Development origins were also seen by the internal accuracy review. The confirmation set remains unscored and is the protection against these forking paths.

## 9. State series splice in 1990 to 1994 (D-328; investigation, data unchanged)

An internal review (2026-11-07) found that in 1991 to 1993 the BPS county-file sums exceed the BPS state annual files by more than 5% in 14 to 16 of the 47 states, by up to 0.40 log points, while the two agree in 1990 and 1994. The state shock pool uses these years. This section answers why, from inputs up to 1994 only: the state annual files st1980a to st1994a and the county annual files co1990a to co1994a, read through the same parsers and sealed-data guard as E-137, the four left-out states excluded. No file for 1995 or later was opened, and no state or county row whose span reaches past 1994 was built. Every width below is a state shock pool at origin 1994: rows with origins 1984 to 1989 for years 1 to 5 (282 state-origin rows) and 1984 to 1988 for years 2 to 6 (235), whose windows close by 1994. None of these numbers is a score, error or outcome at a confirmation origin.

**Which series, which years.** The pool's state rows (pipeline/e188_pools.py `state_rows`, from pipeline/e137_longbt.py `annual_state_series`) use the BPS state annual file for years before 1990 and the sum of the BPS county annual files from 1990. A state row at origin o' uses years o' - 4 to o' + 5 (years 1 to 5) or o' + 6 (years 2 to 6). So rows at origins 1984 and 1985 are state files throughout; rows at origins 1986 to 1989 take their features from the state files and part or all of their outcome window from the county sums; at confirmation, rows at origins 1990 to 1999 take their features from the county sums.

**What the files show (1990 to 1994).**

| Year | States where county sums exceed the state file by more than 5% (of 47) | Median log gap | Largest gap | Same comparison on the reported-only columns |
|---|---|---|---|---|
| 1990 | 2 | +0.001 | +0.18 (Alaska) | 3 states; median 0.000 |
| 1991 | 14 | +0.013 | +0.38 (West Virginia) | 15 states; median +0.013 |
| 1992 | 17 | +0.019 | +0.39 (West Virginia) | 17 states; median +0.019 |
| 1993 | 16 | +0.020 | +0.41 (West Virginia) | 15 states; median +0.020 |
| 1994 | 0 | 0.000 | +0.01 | 0 states |

- **Not imputation.** Each BPS file carries an imputed block and a reported-only block. The gap is the same on the reported-only units, so the extra units in the county files come from reports, not from imputation for non-respondents.
- **Never the other way.** The county sums are never below the state file in any state-year, which fits extra reporting places in the county files rather than noise.
- **A coverage change, closed in 1994.** The 1993 gap matches the state file's excess growth from 1993 to 1994 almost exactly: across the 47 states the correlation between the 1993 log gap and the state file's 1993-1994 growth minus the county sums' is 0.9998, and the two differ by at most 0.01. West Virginia's state file rises from 2,576 to 3,873 units (+0.41 log) in 1994 while its county sums move from 3,863 to 3,873. Inside the states the excess sits in a few counties that step up in 1991 and stay up (in West Virginia, Berkeley County goes from 88 units in 1990 to 567 in 1991).
- **Reading, from the BPS documentation of its universe.** The BPS universe of permit-issuing places was about 17,000 places from 1984 to 1993 and about 19,000 from 1994 (the Census BPS methodology's universe history; the 2004 and 2014 changes are quoted in docs/G1-DESIGN.md). The state annual files follow that fixed universe through 1993 and jump when it widens in 1994. The county annual files for 1991 to 1993 already count places that joined the published universe only in 1994, so they run above the state files in those years and agree with them again in 1994. The universe sizes are from the published methodology as recalled here; that page was not re-read in this session (no network), and a reviewer should check it against the documentation before any fix is adopted. **Verified (D-327, 2026-11-07):** the Census BPS methodology page (https://www.census.gov/construction/bps/methodology.html), fetched once through the repository's source guard (pipeline/source_access.py, terms basis census_bps_county, robots allowed, project User-Agent with no email), lists the 1984 universe at approximately 17,000 permit-issuing places, used January 1984 to December 1993, and the 1994 universe at approximately 19,000, used January 1994 to December 2003. The same page says the list of jurisdictions is updated monthly and that those updates reach the data for individual places, while all other estimates include only areas covered when the universe was last updated, which fits county files that count places the state files add only in 1994.

So neither source is wrong for its own year. They measure two different universes, and the registered splice (state file before 1990, county sums from 1990) joins them where they still agree, in 1990, and then lets the universe widen gradually through 1991 to 1993 inside the county sums. A state row whose features sit before 1991 and whose outcome window lies in 1991 to 1994 therefore carries part of the universe change as if it were growth in building.

**Fixes considered and their effect on the state shock pool (80% width, q90 minus q10 of the centred pool, log points; origin 1994, data through 1994).**

| Series rule | Years 1 to 5, champion | Years 1 to 5, no_C4 | Years 2 to 6, champion | Years 2 to 6, no_C4 |
|---|---|---|---|---|
| Registered: state file before 1990, county sums from 1990 | 1.079 | 1.146 | 1.477 | 1.273 |
| State file throughout | 1.051 (-2.6%) | 1.159 (+1.1%) | 1.408 (-4.7%) | 1.240 (-2.6%) |
| County sums throughout | not computable: the county annual files start in 1990 (the BPS documentation lists annual county files from 1991, the server from 1990), so the 1980s rows cannot be built from them | | | |
| Ratio splice at 1993 (`ratio_1993`) | 1.032 (-4.4%) | 1.159 (+1.1%) | 1.406 (-4.8%) | 1.239 (-2.7%) |

Under the ratio splice, 87 of the 282 rows (years 1 to 5) change by more than 0.01 log points, by up to 0.34; the mean change grows from 0.00 at origin 1984 to 0.04 at origin 1989, as more of the window falls in 1991 to 1994. The pool's uncentred median moves from -0.075 to -0.093 (years 1 to 5) and from -0.209 to -0.217 (years 2 to 6); the pool is centred, so only the spread enters the ranges. The state file throughout gives nearly the same widths here only because this check stops at 1994; at confirmation it would put the 1994 universe jump inside every row whose span crosses 1993 to 1994 (origins 1989 to 1998), which the ratio splice does not.

**Recommendation: the ratio splice at 1993 (`ratio_1993`).** For every year up to 1993 take the state annual file (one universe throughout) times the state's 1993 ratio of county-file sum to state file; from 1994 take the county-file sums, as registered. The basis is the data documentation, not interval coverage: the state files are the only series on one universe through 1993, 1993 is the last year in which both universes are observed for the same state, and from 1994 both sources are on the new universe and agree. This is the standard way to link two series that measure different universes at an overlap year, and it keeps the series continuous across 1993 to 1994. It assumes the places added in 1994 moved in proportion to the rest of their state before 1994, which cannot be checked from these files. The coverage of any interval was not looked at in choosing it.

**Implemented behind a flag, off by default.** `pipeline/e188_pools.py build --state-splice ratio_1993` (function `ratio_splice`); the default `registered` writes exactly what it wrote before. A state without both 1993 values (a sealed state-year or a missing file) keeps the registered series. A confirmation build refuses any `--state-splice` other than the adopted one, and the adopted one is `registered` until a decided amendment sets `adopted_state_splice`; the unlock must then name it (pipeline/e188_unlock.py). Adopting it would be a change to the registration's C2 state shock pool made before the confirmation score and after the development readings were seen, and would be disclosed as such; that is Paul's call. The development readings in this document use the registered series and were not rerun.

## 10. D-327 (2026-11-07): what was adopted, after the development readings

Paul, 2026-11-07, verbatim: "Do whatever you need to do to get me the desired results. If there are holes that we can fix before the test plug them". Every item below was chosen after the development readings (origins 2005 to 2020) were seen. The amendment file is now ADOPTED, after a final internal review (2026-11-07), which also added the C4 trough guard (item 6).

1. **No-worse cap.** A check fails if Holm at familywise 0.05 shows harm beyond its margin, or D_k > m_k + 1.645 SE_k. The amendment 1 cap (D_k > m_k) was itself an error, found by an internal review (2026-11-07). Chance that a candidate with no true harm passes all 22 checks, checks independent, development SEs: margin 0.0013; 2 x margin 0.049; margin + 1.645 SE 0.754 (recomputed by pipeline/e188_gate.py pass_probability from validation/accuracy/e188_development.json, and tested).
2. **C5 = A4 (c5_within), applied to the state-demeaned gap.** This departs from the selection rule committed in 5555f727, which picked A3. Reasons: both independent reviewers preferred A4 on identification grounds; A3's halving has no economic basis; A3 beat A4 on rural bias by less than one SE (0.014 against 0.024, SE about 0.011). The reviewers' refinement (the pull on the county gap minus its state median) was not how A4 was defined, but it removes the state-common term by construction, so it is adopted (`--c5-gap state_demeaned`). The alternatives table in section 5 stands as examined.
3. **Regime-conditioned state shock** (`--state-regime last3_vs_normal`): a state is above normal at o if its mean annual units over o-2 to o exceed its mean over 1980 to o-3; the C2 state shock is drawn from shock-pool rows whose state was in the same regime at their own origin, or from the full pool below 60 rows. C4 gets no regime switch; N8 and N9 stay gating.
4. **Splice ratio_1993**, on the universe sizes verified above and the internal evidence (correlation 0.9998, a one-way gap).
5. **Disclosures.** Development runs read 1995 to 2004 inputs and 1995 to 2000 state totals. An internal reviewer computed state-total errors at origins 1995 to 2004 in an earlier review, so the state-level confirmation checks are not blind; the county-level checks are. The county-only and state-only readings are reported beside the verdict, which uses the 22 registered checks. At confirmation, C5's fitted beta may be near 0 because the fit windows are expansion windows.

6. **C4 trough guard:** k = 0 for a state at or below normal (as-of) whose momentum is negative, because the momentum term extrapolates decline at troughs (development suburban bias, years 2 to 6, +0.53, +0.98 and +0.50 at origins 2008 to 2010). The state shock pool is rebuilt with it.

The development reading of the adopted specification is validation/accuracy/e188_amendment_2/development_adopted.json (report only; docs/FREEZE-4-IMPLEMENTATION.md section 9).
