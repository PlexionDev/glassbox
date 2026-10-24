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
| Austin HOME (BPS 2–4, 2024–25, directional) | 507 | 502 / 1,174 / 5,319 (−0.84) | 323 / 769 / 5,138 (−0.42) | 107 / 469 / 4,908 (+0.08) |
| California ADUs 2017 | 21,618 | 6,848 / 12,618 / 22,442 (+0.54) | 6,270 / 12,294 / 23,055 (+0.56) | identical |
| New Hampshire ADUs 2017 | 31 | 4 / 14 / 39 (+0.76) | 3 / 12 / 33 (+0.90) | identical |
| Houston lot size 2013 | 25,422 | 7,891 / 15,653 / 33,908 (+0.48) | 7,999 / 15,758 / 33,912 (+0.48) | identical |

80% interval scores, frozen → revised:
- Portland: 17,220 → 11,885;
- Minneapolis: 1,069 → 1,004;
- Austin: 4,815 → 4,801.

J-9 was not applied to Austin. No SF-1/SF-2 count or reading exists, so its overlay share still includes SF-3 lots.

## 3. The seven register-v2 episodes

| Episode | Family | Frozen against revised |
| --- | --- | --- |
| dc_zr16_adu_2016 | ADU | identical by construction |
| vt_act179_2020 | ADU | identical by construction |
| ut_hb82_2021 | ADU | identical by construction |
| tucson_casitas_2022 | ADU | identical by construction |
| saint_paul_parking_2021 | parking | identical by construction |
| fl_impact_fee_caps_2021 | fees | identical by construction |
| **bloomington_plexes_2021** | **missing middle** | **not scored: bounded** |

**Why six are identical by construction.**
- As-of runs admit no ADU transfer cell (aduPool.ts `admissibleCells`), so rule (d) changes nothing as of a date.
- Rules (a)–(c) touch only the missing-middle benchmark.

So the revision's score difference on these six is zero, whatever the outcomes. **Their outcomes were not opened.** No P5 episode run exists, and opening them would spend the held-out set without testing the revision.

**Bloomington, bounded (not scored).** The bound is for Monroe County's net new missing-middle homes over five years. It uses today's inputs, cap 2, and fallback coverage (no Bloomington reading exists).
- Relief odds 0: 0.
- Relief odds 1: 9 (P10 1, P90 20), about 18 gross units. That is under 0.5% of the county's no-reform baseline (P50 4,112).
- The 15-duplex-a-year quota does not bind.

**Scoreboard A on reform episodes: 7 eligible, against a minimum of 8. INSUFFICIENT EVIDENCE under protocol v2 (D-264).**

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
| Austin (tuning, directional) | −0.42 | +0.08 | better; J-9 not applied |
| CA ADU, NH ADU, Houston (tuning) | — | identical | no change |
| Mean abs log error, 5 missing-middle cases | 0.85 | 0.73 | small gain; now 4 low and 1 high, instead of all high |
| Register v2 (7 of 8 episodes) | INSUFFICIENT EVIDENCE | INSUFFICIENT EVIDENCE | 6 identical; Bloomington bounded |
| Golden, baselines, back-tests, scorecard, humming | — | baselines identical; only MM and non-CA ADU medians move | no harm found outside the two changed components |
| PA missing middle; HB 2185; PA ADU | 5,745; 6,197; 3,325 | 2,131; 1,275; 3,873 | large moves in published figures |

## 7. How much of this could be fitting to known answers

**Most of the improvement could be.** There is no independent test of this revision.

- **Raleigh and Grand Rapids were seen before the rules were written.** The diagnosis of these two misses named all three fixes. Rule (c) in particular addresses Raleigh's 2-home cap. A better Raleigh result is what writing rules from its diagnosis would produce, so it is not evidence. Grand Rapids got worse, which suggests the rules were not tuned to it. But its revised median is now far too low, and the cause is the baseline (which the revision does not touch), not skill.
- **Portland is both the source and a test case.** The rate and the homes per project come from Portland's own 2022–2025 Census counts, inside the Portland retrocast's scored window. Its improvement is built in. It still runs high (median 3.2×), because the no-reform baseline alone (median about 700) exceeds the outcome (315).
- **The coverage readings for the blind cases were done blind, before scoring.** Raleigh's 0.60 (D-210) and Grand Rapids' blind derivation (v2) were fixed before any outcome was opened, so those inputs are not fitted. The decision to use them (rule b) was made after seeing that the share of 1.0 ran high.
- **The other choices were made knowing the direction.** Every missing-middle retrocast ran high before the rules were written. The base years, the denominator, the Census basis and H_src all push down. Four of the five now run low (Raleigh, Grand Rapids, Minneapolis, Austin) and only Portland runs high. That is consistent with removing a shared upward bias, and also with overshooting it.
- **No held-out missing-middle evidence exists.** Bloomington is the only one; it is bounded, not scored, and its effect is too small to tell.

## Bottom line

The revision removes most of the missing-middle overstatement, and Raleigh's error shrinks. But both seen cases still fail D-083, and Grand Rapids and Minneapolis get worse. The only reform-episode verdict available is INSUFFICIENT EVIDENCE. Because every missing-middle case informed the rules, the gain cannot be told apart from fitting to known answers, while the published PA figures would move a lot (HB 2185 from 6,197 to 1,275).
