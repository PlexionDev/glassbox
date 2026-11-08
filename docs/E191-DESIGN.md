# E-191: missing-middle uptake refit (design and development readings; closed, NOT registered)

**Status (2026-11-08, D-347): closed. Stopped at the development gate; not registered, not scored; Spokane not spent and kept in reserve; freeze-3's rate stays.** Paul chose option 1 of section 8 ("1, then what's next"; D-347). A disclosure line now sits beside the D-287 sensitivity note (Model and Assumptions limit 66, the Model and Assumptions Overview, the Policy Scenario Comparison and the calibration card), every number from `validation/accuracy/e191/dev_readings.json`. The earlier status follows, as written.

*Earlier status (D-346):* not registered. Nothing is scored, no seal is opened, production is unchanged. The design below was written, and its development rule coded in `pipeline/e191_uptake.py`, before any development run. The development gate it sets returned **STOP**, so no registration file was written and the sealed Spokane case is not requested. The rule was written before the runs but not committed before them; this is disclosed. Paul decides what happens next (section 8).

Records: `validation/accuracy/e191/dev_readings.json` (development readings, recomputed by `tests/python/test_e191.py`), `validation/accuracy/e191/posthoc.json` (post hoc, labelled so). Code: `pipeline/e191_uptake.py`, `cli/e191-candidate.ts` (the opt-in flag `--e191-mm-rate`, off by default).

## 1. Ruling

Paul (2026-11-08), verbatim: "1", in reply to: "do the registered reform-uptake refit, then the cycle signal" (D-346).

## 2. The problem

Every scored missing-middle case ran high: the Raleigh blind test central 1,055 against an actual 301, and Grand Rapids also high (both D-281, quoted only; neither is used here); Portland about 8x, Austin 2.3x and Minneapolis 1.4x (E-074). E-074 refitted the rate on the three tuning cases, passed its leave-one-case-out rule, and was held (D-113). The Census-basis correction of revision candidate 1 (D-286, D-287) overcorrected: four of five cases then ran low. Paul's stated view: the true effect likely lies between freeze-3 and that correction.

## 3. Design (as written before any run)

**One change, two arms (guard G-B).**
- `freeze3` (the fallback, guard G-C): production as it is. `mm_portland_rate_per_1000` triangular 1 / 2 / 4.
- `uptake` (the candidate): the same triangular shape at mode r: r/2 / r / 2r. Nothing else changes. The anchor share (`mm_share_penciling_portland`), the ramp (`mm_ramp_years`) and the start level (`start_level_years` 3) stay production's. The candidate is reached only through `cli/run.ts --e191-mm-rate r`, which stamps the run "E-191 candidate arm, not production", so it can never be published or scored by any other path. At r = 2 the flag reproduces freeze-3 exactly on all three cases (checked by the harness).

**Fitted only on the three tuning cases** (Minneapolis 2040, Portland RIP, Austin HOME). Each is run as of its date on production settings only (D-252, D-253: no overlay), with its own committed command and range-error files, and scored on the actual already in its `score.json`. Raleigh, Grand Rapids, Spokane, the Montana reserve and the locked set are never run or read (`pipeline/e191_uptake.py` whitelist).

**Measure.** Census BPS units in 2-4 unit buildings in the city over each case's registered window: the measure every scored missing-middle case uses, and production's outcome measure (BPS units authorized).

**Loss.** Weighted interval score on log(units + 1) (protocol v2's scale), equal case weights, so the largest city does not dominate.

**Estimate (guard G-D, estimated with a cap).** r* = the grid rate with the lowest mean loss over the three cases (ties to the rate nearest production's 2). Grid: 0.05, 0.075, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4. Cap: 4 (production's maximum); floor: 0.05.

**Identification.** r* and every leave-one-case-out fold's choice must lie strictly inside the grid.

**Development gate (written before the runs).** Proceed to a registration that would spend the Spokane case only if the rate is identified AND the leave-one-case-out mean loss is below freeze-3's on the same three cases. Otherwise stop, keep freeze-3, and report.

**Confirmation (would need Paul's written approval; not requested).** No unseen historical missing-middle case is left except the sealed Spokane case (spokane_boca_2022: Building Opportunity and Choices for All, interim ordinance July 2022, duplexes to fourplexes in single-family zones; BPS 2-4 units in the city, post years 2023 to 2025). It would be scored once, as an individual blind case under protocol v2's P9 route (`blind_test: "P9"`, the only route the protocol allows for a sealed case), with both arms' forecasts built from pre-reform data and frozen in the forecast ledger before the seal is opened, like D-281's A10. A prospective, non-gating ledger entry would freeze both arms' PA and NH missing-middle figures (`pipeline/e191_uptake.py prospective`; not run).

## 4. How each E-074 hold reason is answered

| E-074 hold (D-113) | E-191 answer |
|---|---|
| 1. Every fold sat at the grid floor 0.5, so the rate was not identified | The grid reaches 0.05, and identification is a written condition of the gate, not a reading after the fact |
| 2. The BPS 2-4 count misses most middle housing as Portland counts it (about 2 per 1,000 lots a year vs about 0.5) | The scored and fitted quantity is stated: BPS 2-4 units, the model's outcome measure. A refitted rate would be a BPS-basis rate, with the K6 gap to Portland's own count disclosed as a measure difference |
| 3. About 27% of the gain came from the start level, kept out of production | The start level and the anchor stay at production in both arms; the rate is the only change |
| 4. Production's missing middle would fall about 75% | Stated in advance as a likely consequence of any low rate; it would be disclosed with any adoption |

## 5. Development readings (development data, all three cases seen before)

From `validation/accuracy/e191/dev_readings.json`.

**Full fit:** r* = 0.3 (inside the grid). Mean loss 0.522 against freeze-3's 0.684. The loss curve is flat from 0.15 to 0.5 (0.524 to 0.530).

**Leave one case out:**

| Held-out case (actual) | Rate chosen on the other two | Held-out P10 / P50 / P90 | Loss | Freeze-3 P10 / P50 / P90 | Freeze-3 loss |
|---|---|---|---|---|---|
| Minneapolis (266) | 0.05 (grid floor) | 28 / 121 / 1,035 | 0.541 | 115 / 300 / 1,179 | 0.221 |
| Portland (315) | 1.5 | 668 / 1,587 / 12,720 | 1.346 | 793 / 1,893 / 13,070 | 1.509 |
| Austin (507, 2024-25) | 0.15 | 75 / 433 / 4,874 | 0.389 | 322 / 766 / 5,127 | 0.321 |
| Mean | | | **0.759** | | **0.684** |

**Gate: STOP.** One fold sits at the grid floor (not identified), and leave-one-case-out is worse than freeze-3 (0.759 against 0.684).

**Sensitivity (reported only):** under the 80% interval score in units (E-074's loss) the estimate is 0.05, the floor; under mean absolute log error it is 0.6. The fold choices span 0.05 to 1.5.

**Why.** The cases disagree. Portland's no-reform baseline alone runs above its actual (E-074: median 707 against 315), so it pulls the rate toward zero whatever else holds; Minneapolis and Austin each do best near 1.25 to 1.5. A single shared rate fitted on these three does not carry from one case to the next.

## 6. A post hoc reading (decided after the result; decides nothing)

`validation/accuracy/e191/posthoc.json`. Without Portland (because no rate can fix its baseline), the two other cases give r* = 1.5; leave-one-case-out 0.261 against freeze-3's 0.271 (Minneapolis's own fold slightly worse, 0.228 against 0.221; Austin's better, 0.294 against 0.321). Each fold rests on one case. This is not a registered rule: it was chosen after seeing the result, and any registration built on it would have to say so.

## 7. Spokane: is it workable as the one-shot test?

It is a 2-4 unit reform case, and it is the only unseen historical one left. Three cautions, each from the repository's own records (no sealed file was opened):
- D-077: production's `mm_ramp_years` was informed by Spokane's post-reform middle-housing share of permits before Spokane was chosen, so Spokane was relabelled a tuning case and is not fully blind. The ramp is the same in both arms, so this does not favour either arm, but any reading would carry a "not fully blind" label.
- D-118 and D-142: two other sightings were judged not recoverable.
- No Spokane case file, as-of build or forecast exists yet. Building one reads only pre-reform data, but needs the ordinance's effective date and a network fetch through the source guard.

Spending Spokane on a candidate whose development gate says STOP would use the last unseen case on a change the tuning cases do not support.

## 8. For Paul

**Decided (D-347): option 1, close.**

1. **Close:** keep freeze-3; record E-191 as not registered (development gate STOP). The existing disclosure (limit 66, D-287) stands.
2. **Redesign:** a new registration that leaves out cases whose no-reform baseline already runs above the actual (Portland), stated as post hoc; it would test a rate near 1.5 on Spokane once, labelled not fully blind.
3. **Register as written** despite STOP: Spokane would test r* = 0.3.

## 9. Reproduce

```
uv run --frozen python -m pipeline.e191_uptake dev       # 57 as-of runs on the three tuning cases (needs data/asof/<case>)
uv run --frozen python -m pipeline.e191_uptake posthoc   # from the stored loss table only
```
