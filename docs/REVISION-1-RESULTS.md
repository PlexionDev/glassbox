# REVISION-1-RESULTS.md: revision candidate 1, frozen against revised (D-286)

**Status (2026-10-24): computed on stageR/revision1 under the rules in docs/REVISION-1-RULES.md, as Paul ruled. Nothing is adopted or merged.** Production, model-freeze-3, its tag, the freeze branch and every registered score are unchanged. "Frozen" means model-freeze-3 (1910a9b3), run in a detached worktree. "Revised" means this branch. Records: validation/revision1/*.json.

## What changed in the code (revision branch only)

| Rule | Where | What |
| --- | --- | --- |
| (a) | assumptions/scenarios.yaml | `mm_portland_rate_per_1000` = 0.4414 (triangular 0.2207 / 0.4414 / 0.8828): Portland BPS 2–4 units 2022–2025 (49, 70, 65, 34) over 123,479 covered lots |
| (c) | assumptions/scenarios.yaml; model/src/benchmarks.ts | `mm_source_homes_per_project` = 2.3191 (218 units in 94 buildings, same files and years). Projects per covered lot = rate ÷ (1000 × 2.3191); homes per project = min(drawn size, cap); the reference is priced at the same size as each tier |
| (b) | cli/run.ts; validation/overlay_field_classes.json | A case's documented coverage reading (`place_sf_only_share`) is a case fact. States with no usable layer borrow the pooled PA and NH layers (missing middle only; the value-gap lens keeps its measured layers). `--mm-cap-tiers` gives a county mix of caps |
| (b), (c) for HB 2185 | tools/rev1_hb2185_tiers.py | ACS 2020–2024 county subdivisions. Of 2,573 municipalities, 2,001 have under 5,000 residents and are not reached (34% of detached homes); 310 get a cap of 2, 162 a cap of 3 and 100 a cap of 4 |
| (d) | cli/run.ts | An ADU transfer cell needs a recorded terms basis. None has one, so every state outside California uses the flat prior (centre 0.67) |

Lot splits reuse the missing-middle machinery. They keep their old per-home rule, so Houston is unchanged.

## 1. Raleigh and Grand Rapids: not blind, outcomes already seen

Both cases were scored (D-281) and diagnosed before these rules were written. The revised rows are diagnostics, not tests. The D-083 rule and its benchmarks come from each pre-registration.

| | Raleigh frozen (registered) | Raleigh revised | Grand Rapids frozen (registered) | Grand Rapids revised |
| --- | --- | --- | --- | --- |
| Outcome | 301 | 301 | 117 | 117 |
| P10 / P50 / P90 | 616 / 1,055 / 2,146 | 106 / 233 / 1,379 | 103 / 224 / 443 | 8 / 24 / 189 |
| Inside 80% range | no (below P10) | yes | yes | yes |
| Log error | −1.25 (too high) | +0.26 (low) | −0.65 (too high) | +1.55 (too low) |
| 80% interval score | 4,680 | 1,273 | 340 | 181 |
| D-083: abs log error ≤ 0.693 | fail | pass | pass | **fail** |
| D-083: beats both point benchmarks | fail | pass | pass | pass |
| D-083: PIT in 0.1–0.9 | fail (0.001) | pass (0.57) | pass (0.14) | pass (0.84) |
| D-083: beats no-reform distribution | fail (vs 1,187) | **fail** (1,273 vs 1,187) | **fail** (vs 182) | pass (181 vs 182) |
| D-083 verdict | FAIL, 0 of 4 | FAIL, 3 of 4 | FAIL, 3 of 4 | FAIL, 3 of 4 |
| v2 WIS on log(units+1) | 1.033 | 0.272 | 0.364 | 0.848 |
| v2 result | INSUFFICIENT EVIDENCE | INSUFFICIENT EVIDENCE | INSUFFICIENT EVIDENCE | INSUFFICIENT EVIDENCE |

The no-reform baseline is identical in both versions. The missing-middle gross units added fall:
- Raleigh: 810 → 91;
- Grand Rapids: 177 → 6.

The Grand Rapids revision is worse. Its coverage reading (0.089) and the lower rate leave only the baseline, and that baseline runs low (16 against a persistence level of 73).

## 2. Six tuning retrocasts, on a Census basis (labelled tuning)

The three missing-middle cases run on production settings plus their coverage reading (a case fact). Frozen runs on freeze-3 production settings, so its coverage is 1.0 and its rate 2. "Registered" is the score recorded before D-252, made with overlay settings, shown for context. The three non-missing-middle cases run with their registered overlay in both versions, under the override label (not a validation result).

| Case (scored measure) | Actual | Registered P10/P50/P90 (log error) | Frozen | Revised |
| --- | --- | --- | --- | --- |
| Portland RIP (BPS 2–4, 2021–25) | 315 | 992 / 2,508 / 13,533 (−2.07) | 815 / 1,898 / 13,035 (−1.79), outside | 315 / 1,022 / 12,200 (−1.17), at P10 |
| Minneapolis 2040 (BPS 2–4, 2020–24) | 266 | 118 / 378 / 1,304 (−0.35) | 117 / 308 / 1,186 (−0.15) | 51 / 148 / 1,055 (+0.58) |
| Austin HOME (BPS 2–4, 2024–25, directional) | 507 | 502 / 1,174 / 5,319 (−0.84) | 323 / 769 / 5,138 (−0.42) | 73 / 431 / 4,868 (+0.16), rule (b) in full |
| California ADUs 2017 | 21,618 | 6,848 / 12,618 / 22,442 (+0.54) | 6,270 / 12,294 / 23,055 (+0.56) | identical |
| New Hampshire ADUs 2017 | 31 | 4 / 14 / 39 (+0.76) | 3 / 12 / 33 (+0.90) | identical |
| Houston lot size 2013 | 25,422 | 7,891 / 15,653 / 33,908 (+0.48) | 7,999 / 15,758 / 33,912 (+0.48) | identical |

80% interval scores, frozen → revised:
- Portland: 17,220 → 11,885;
- Minneapolis: 1,069 → 1,004;
- Austin: 4,815 → 4,795.

**Austin, rule (b) in full (read after the outcome was known, tuning case, not blind).**

Why the first report left Austin without a reading: no zone reading of Austin existed in the repository (its overlay's 0.40–0.90 is a judgment that includes SF-3), and any new reading could not be blind, because Austin's outcome had already been scored. So that report ran Austin on the overlay share and said J-9 was not applied.

The reading:
- Source: Ordinance No. 20231207-001, fetched through pipeline.http and the source guard; the city's policy page was read first and holds no reuse bar. Records: validation/revision1/austin_reading.json and austin_reading_sources.json.
- Covered zones: SF-1, SF-2 and SF-3 (Parts 4, 5 and 8: up to three units, minimum lot 5,750 sq ft).
- SF-3 already allowed a duplex, so under J-9 it is left out. This drops HOME's third unit on SF-3 and pushes the forecast low.
- No count of lots by zone was found, in the ordinance or on the city's HOME page. The share is a judgment: the overlay's share without covenant bars (0.40 / 0.65 / 0.90) × the SF-1/SF-2 part (0.20 / 0.35 / 0.50), giving triangular 0.08 / 0.23 / 0.45.

Revised under all the rules: 73 / 431 / 4,868, log error +0.16 (before the reading: +0.08).

## 3. The seven register-v2 episodes, scored as they fall

**Scoring them now uses up the held-out register for any future P5/P6 test** (recorded in D-286).

**How they were scored.** Protocol v2 scoreboard A:
- The quantity is total BPS units authorized in the held-out area over the observed post years (data/processed/permits_county_annual.parquet).
- The forecast is the model's with-reform total (no-reform baseline + the episode's scenario increment, draw by draw), as of the day before adoption, from an as-of build (pipeline.retrocast build) with refit range errors.
- Partial windows are scored on the observed years (D-264).
- Scores: log error, 80% interval score and coverage, and WIS on log(units+1).
- Scenario per family: ADU benchmark, parking benchmark, and none for Florida (the model has no lever for capped fee increases, so its forecast is the current-law baseline).
- DC 2016 borrows the California 2017 tuning case's ADU priors (no California rows before its cutoff), so it carries the override label.
- Frozen = model-freeze-3 with the same reporting-only patch (`GLASSBOX_EPISODE`); revised = this branch. Building-type rows are not scored here.

| Episode | Family | Area, years | Actual | P10 / P50 / P90 (frozen = revised) | Log error | 80% IS | Inside 80% | WIS (log) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dc_zr16_adu_2016 | ADU | DC, 2017–21 | 28,707 | 10,281 / 18,673 / 39,179 | +0.43 | 28,898 | yes | 0.228 |
| vt_act179_2020 | ADU | Vermont, 2021–25 | 12,126 | 8,461 / 11,912 / 20,026 | +0.02 | 11,565 | yes | 0.079 |
| ut_hb82_2021 | ADU | Utah, 2022–25 | 107,787 | 112,729 / 147,551 / 206,567 | −0.31 | 143,258 | **no (below P10)** | 0.204 |
| tucson_casitas_2022 | ADU | Pima, 2023–25 | 15,163 | 6,508 / 15,609 / 34,586 | −0.03 | 28,078 | yes | 0.148 |
| saint_paul_parking_2021 | parking | Ramsey, 2022–25 | 5,454 | 5,172 / 10,325 / 19,497 | −0.64 | 14,325 | yes | 0.364 |
| fl_impact_fee_caps_2021 | fees | Florida, 2022–25 | 755,372 | 658,393 / 771,660 / 931,630 | −0.02 | 273,237 | yes | 0.036 |
| **bloomington_plexes_2021** | **missing middle** | Monroe, 2022–25 | not compared | odds 0: 1,262 / 2,539 / 4,712; odds 1: frozen 1,343 / 2,619 / 4,800, revised 1,269 / 2,550 / 4,715 | — | — | — | **not scored** |

- **The revision changes none of the six scored forecasts.** They are identical draw by draw, checked: as-of runs admit no ADU cell, and rules (a)–(c) touch only missing middle.
- Across the six: 5 of 6 inside the 80% range, mean WIS 0.176, the same frozen and revised.
- Only Bloomington is missing middle. Its net increment is frozen 76 (44–120), revised 9 (1–19), both small against the county baseline.
- **Scoreboard A on reform episodes: 6 scored plus 1 bounded, against a minimum of 8: INSUFFICIENT EVIDENCE.**

## 4. No-harm checks

| Check | Frozen | Revised |
| --- | --- | --- |
| No-reform baselines (PA, NH, every golden state, both fresh cases) | as frozen | identical |
| Back-tests (baseline only; no rule touches the baseline) | as recorded | unchanged: baseline outputs identical |
| Golden live, 7 states | pass | changed in two fields only: `adu_benchmark_five_year_p50` (non-CA states) and `missing_middle_benchmark_five_year_p50`. Washington is masked (hash only) |
| Scorecard (45 rows) | as frozen | 44 rows unchanged. "Golden runs reproduce" reads 3/10, because goldens are not re-accepted for a candidate. Speed 35.2 → 35.1 |
| Humming criteria 1–8 (committed records) | 3 and 8 met; 5 and 6 not measurable at the tag | identical; registered scores stand (criterion 6 "not met" on the freeze branch, D-281) |
| Tests | — | TypeScript 496 of 496 pass. Two tests encoded the old rules and were updated: rule (c) uptake, and coverage as a fact. Python: all pass except two that also fail at freeze-3 in a worktree with symlinked data dirs, and `test_input_medians_file_is_fresh`. That one fails because validation/input_medians.json is left at frozen values, so published documents (Overview, Model and Assumptions, briefs) do not change for a candidate |

Golden median changes (adu / missing middle):

| State | ADU | Missing middle |
| --- | --- | --- |
| CA | — | 59,722 → 14,346 |
| FL | 8,092 → 10,898 | 26,682 → 6,470 |
| NH | 22 → 21 | 755 → 282 |
| OH | 2,603 → 2,994 | 6,133 → 1,467 |
| PA | 3,331 → 3,787 | 5,833 → 2,149 |
| TX | 13,105 → 17,123 | 33,889 → 7,795 |

## 5. Pennsylvania and New Hampshire effects (five-year medians, P10–P90)

| Figure | Frozen | Revised |
| --- | --- | --- |
| PA missing middle (benchmark, up to 6 homes) | 5,745 (2,959–9,720) | 2,131 (1,011–3,939) |
| PA HB 2185 (cap 4, parking market) | 6,197 (3,432–10,192) | 2,172 (1,138–3,709) without tiers; **1,275 (722–2,066)** with the population tiers |
| PA ADU benchmark (rule d) | 3,325 (1,812–5,701) | 3,873 (2,002–6,860), +16% |
| NH missing middle | 719 (319–1,360) | 265 (111–548) |
| NH ADU benchmark (rule d) | 22 (12–41) | 21 (11–43) |
| PA and NH baselines | 138,620; 26,678 | identical |

## 6. Plain summary table

| Case or criterion | Frozen | Revised | Read |
| --- | --- | --- | --- |
| Raleigh (seen) | FAIL 0/4; log error −1.25 | FAIL 3/4; +0.26 | better, but designed after seeing it |
| Grand Rapids (seen) | FAIL 3/4; −0.65 | FAIL 3/4; +1.55 | worse median, better interval score |
| Portland (tuning; source of the rate) | −1.79, outside | −1.17, at P10 | circular |
| Minneapolis (tuning) | −0.15 | +0.58 | worse |
| Austin (tuning, directional) | −0.42 | +0.16 (rule b in full; reading not blind) | better |
| CA ADU, NH ADU, Houston (tuning) | — | identical | no change |
| Mean abs log error, 5 missing-middle cases | 0.85 | 0.74 | small gain; now 4 low and 1 high, instead of all high |
| Register v2, 6 scored episodes | 5/6 inside 80%; mean WIS 0.176 | identical | no evidence either way: the revision does not change them |
| Bloomington (missing middle) | +76 net homes at odds 1 | +9 | not scored |
| Scoreboard A reform verdict | INSUFFICIENT EVIDENCE (6 + 1 of 8) | INSUFFICIENT EVIDENCE | register now spent |
| Golden, baselines, back-tests, scorecard, humming | — | baselines identical; only MM and non-CA ADU medians move | no harm found outside the two changed components |
| PA missing middle; HB 2185; PA ADU | 5,745; 6,197; 3,325 | 2,131; 1,275; 3,873 | large moves in published figures |

## 7. How much of this could be fitting to known answers

**What can count as evidence.** Only the held-out register episodes could, and the revision changes none of the six scored ones. So they say nothing for or against it. Bloomington, the one missing-middle episode, is bounded and not scored, and its effect is too small to tell. **There is no evidence for the revision from held-out data.**

**What cannot count as evidence**, case by case:
- **Raleigh** was seen before the rules were written. The diagnosis of this miss named all three fixes, and rule (c) addresses its 2-home cap directly. Its gain (FAIL 0/4 → 3/4, log error −1.25 → +0.26) is what rules written from its diagnosis would produce. Its coverage reading (0.60) was blind and fixed before scoring, but choosing to use it came after.
- **Grand Rapids** was seen too. It got worse (−0.65 → +1.55): the revision leaves almost nothing above a no-reform baseline that runs low. So the rules were not tuned to it, but the case is not evidence either way. Its blind reading (0.089) was fixed before scoring.
- **Portland** is both the source and a test. The rate and the homes per project come from its 2022–2025 Census counts, inside its scored window, so its gain (−1.79 → −1.17) is built in. It still runs 3.2× high, because its baseline alone (702) exceeds the outcome (315).
- **Minneapolis** is a tuning case. It got worse (−0.15 → +0.58), and its share is a land-area proxy set before scoring.
- **Austin** is a tuning case. Its new reading was made after the outcome was known, and the share is a judgment. Its gain (−0.42 → +0.16) cannot count.
- **California ADU, New Hampshire ADU and Houston** are tuning cases, and they are unchanged.
- **Direction.** Every missing-middle case ran high before; four of five now run low. That is consistent with removing a shared upward bias, and equally with overshooting it. The base years, denominator, Census basis and H_src were all chosen knowing the direction.

## Bottom line

The revision removes most of the missing-middle overstatement on the cases that informed it: mean absolute log error 0.85 → 0.74, and Raleigh 0/4 → 3/4. But both seen cases still fail D-083, and two cases get worse. The six scored held-out episodes are unchanged by it and are now spent, so no held-out evidence supports it, while the published PA figures would move a lot (HB 2185 from 6,197 to 1,275).
