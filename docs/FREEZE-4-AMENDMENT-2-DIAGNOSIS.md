# FREEZE-4-AMENDMENT-2-DIAGNOSIS.md: why the E-188 development reading fails, and a draft amendment (D-327 pending)

**Status (2026-11-07).** DRAFT for Paul. Every number here is from development origins 2005 to 2020 (years 2 to 6: 2005 to 2019), already seen, with the development pool rule of docs/FREEZE-4-IMPLEMENTATION.md section 3 reading 1. **The confirmation set (county origins 1995 to 2004) remains unscored:** no score, error, outcome or pool at those origins was computed. **Every change proposed here was chosen after the development readings were seen.** The draft amendment is validation/accuracy/e188_amendment_2.json; its decision field reads "D-327 (pending)". The registration and amendment 1 are unchanged.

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
3. If D-327 is accepted, the confirmation plan in pipeline/e188_score.py must pass `--alt c5_half` to the pools build before the scoring commit; today `--amend2` is refused outside development, so the registered rule is what would run.

## 8. Disclosures

The amendment was drafted after the development readings, including the ablation readings that showed the effect of removing C4 or C5. Six alternatives were examined, all listed above with full results; none was dropped. The development basis rests on thinner, bust-heavy pools than the confirmation run will use. Development origins were also seen by the internal accuracy review. The confirmation set remains unscored and is the protection against these forking paths.
