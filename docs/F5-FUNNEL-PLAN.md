# F5-FUNNEL-PLAN.md: the funnel stages (Unlocked, Fits, Pencils) and Five Lenses results for freeze-5

**Status:** plan only, written under D-370 (freeze lifted for feature work) and D-377 (model changes integrate on `f5/build`). Nothing in this plan has been computed. Every check below is written before any of its results exist. No sealed or locked file, retrocast, fresh-ADU folder, as-of folder or past version of `assumptions/scenarios.yaml` was opened, listed or searched to write it.

**Rules this plan follows (D-370, coordinator rules 1 to 6):**
- every change gives its reason from law text, published evidence or data, never from an already-seen validation result;
- each feature's check is written down before its results are seen;
- nothing ships labelled "coming later" or "not available";
- a feature that fails its check is rebuilt and re-checked on fresh, unseen evidence, and is never shown as working until it passes;
- every registration carries test guards G-A to G-G (docs/TEST-GUARDS.md, D-338) and is scored through `pipeline/scoring_unlock.py`.

## 0. Where things stand today (from the repository)

| Stage | What the app shows today | Where it comes from |
|---|---|---|
| Unlocked | Eligible single-family lots for a county or the state, the same figure for every bill; "not available for districts" | `app/lib/results.ts` `funnelStages`; county figure `ws.counties[id].eligible_lots` (`app/lib/workspace.ts`), state figure from the answer's `eligible_lots` math step (`app/src/components/workspace/Workspace.tsx` lines 267 to 268) |
| Fits | "not available: the published model does not report this stage on its own" | `app/lib/results.ts` line 116; `app/lib/outputs/generate.ts` line 380 |
| Pencils | "not available: the published model does not test each lot for whether a building pays off" | `pencilsWhy()` in `app/lib/results.ts`; `generate.ts` line 381 |
| Likely built | Five-year added homes with 80% range | the stored run (unchanged by this plan) |
| Next-version stack | Part A stack L0 to L8, counties and state only, three bills (HB 2186, SB 1346, HB 2185), labelled "next version, not validated (E-185 deferred)" | `app/public/bundles/pa/next_funnel.json` (D-319, D-320), read by `app/lib/funnel.ts`; steps 4 (hazards), 5 (special review) and 8 (protected land) "not available" because their sources were refused by the source guard |
| Five Lenses | One strip per bill or scenario, statewide only, official settings; Money and Builder "interim, uncolored" | `choices[].lenses` in `app/public/bundles/pa/answers.json`, copied from `docs/generated/runs/pa_lenses.json` |

The dashboard spec (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8, item 2) defines the funnel as: unlocked (homes the policy legally allows, from eligible lots), fits (lots where they physically fit), pencils (where they make financial sense), likely built (the forecast). Section 8 item 5 asks for the same chain in "Why this number". Section 9 (builder view) is superseded by docs/BUILDER-ECONOMICS-REBUILD.md (D-289).

---

## 1. Unlocked and Fits

### 1.1 Geographies

- **County:** the 67 Pennsylvania counties.
- **Place:** the municipality (county subdivision: city, borough, township, town), 2,560 municipalities in 2,572 county parts, as in `data/frozen/census_cousub_reach/cousub_reach_pa.csv` (group D, D-381). This matches the place bundles in `app/public/bundles/pa/places/municipality/` (2,573 files). A municipality in more than one county is reported whole, with each county part also counted in its own county.
- **District:** the 203 House and 50 Senate districts of the 2026 session plans (TIGER/Line 2026, as `make districts` already uses). A municipality wholly inside one district goes to it whole. A split municipality is shared out by its 2020 Census block housing units inside each district (the block counts `pipeline/parta/blocks.py` already builds); the share is labelled "split by 2020 block housing units".
- **State:** the sum of the counties.
- Sums are exact: places add to counties, counties to the state, districts to the state, in every draw.

### 1.2 Unlocked: exact definition

**Unlocked lots** in an area, for a bill and lever settings, per draw:

`U_lots(area) = sum over municipality parts m in the area of E_c × w_m × R_m(bill)`

- `E_c`: the county's eligible single-family detached lots in that draw, exactly as the published model draws them (`model/src/eligibility.ts`; parcel count times the validated ratio k where the county's own parcels are usable, otherwise ACS detached homes times the class error; D-042, D-046, D-057). Using the model's own lots keeps Unlocked on the same base as Likely built.
- `w_m`: the municipality part's share of its county's ACS 2020 to 2024 detached single-family homes (B25024, with its 90% margin carried into the draws as a normal on the count, floored at 0), from the group D file.
- `R_m(bill)`: 1 if the bill reaches the municipality, 0 if it does not, read from law text: the law package's reach output for the bill (`outputs/law/reach/`), HB 2185 section 602(d) population and land-area rule with 2020 decennial population and Census land area (D-381), and the exclusions the runs already apply (SB 1346 does not reach Philadelphia or Pittsburgh under the MPC section 107 reading). Where the reach is a question for counsel, both readings are computed and shown, the run's reading first, as the bundles already do for HB 2185 (`reach_note`).

**Unlocked homes:** `U_homes = U_lots × h(bill, settings)`, where `h` is the homes per lot the bill allows: 1 ADU per lot for HB 2186 and SB 1346, or 2 where the `adu_per_lot` lever is set to 2 (group H, `model/src/aduRules.ts`); for HB 2185, the homes per lot the bill allows on a qualifying lot (2 to 6) from the law package. The app shows lots and homes both, homes first, as the spec asks.

**Ranges:** 80% range across the model's draws (the same 5,000 draws, seed and county error as the run). Medians do not add; each area's range is its own.

### 1.3 Fits: exact definition

**Fits lots** are Unlocked lots that no private rule or physical barrier stops, per draw:

`F_lots(area) = sum over m of U_lots(m) × (1 − q2_c) × room_c × (1 − q4_c) × (1 − q5_c) × (1 − q7_c) × (1 − q8_c)`

| Step | Meaning | Value used | Source already in the repository | Basis label |
|---|---|---|---|---|
| q2 | Private covenants that bar the homes | Part A step 2 share (AHS 2015 to 2023 share times judgment r_t; 0 where the bill voids such covenants) | `pipeline/parta/proxies.py`; Part A judgment list | estimated from proxy, with range |
| room | Lots with room for the building at the bill's setbacks | the model's lot-room share times the setback factor g, capped at 1: `roomShareWithSetbacks(room, g)` (`model/src/eligibility.ts` line 131) with `setbackRoomFactorDraws` (`model/src/lotFit.ts`, group F, D-382); with the `min_lot_size` lever (group C) where set | `eligibility.ts`, `lotFit.ts`, `assumptions/levers/lot_fit.yaml`, `validation/lot_size_cap_bins.json` | measured where the county's parcels are usable, otherwise modelled |
| q4 | Lots in a mapped flood hazard area | the county's Special Flood Hazard Area land share times the flood-avoidance factor, the same share the hazard cost add-on uses | source `fema_nfhl_county` in `pipeline/sources.yaml` (fetched 2026-10-15, licence ok) and `assumptions/hazards.yaml` | proxy: share of land, not of homes, with range |
| q5 | Lots inside a local historic district with design review | a cleared source if the guard admits one (candidates to clear: historic-district layers published by PASDA, whose terms were accepted in D-342, or by the county itself); otherwise the Part A judgment value `omega5` (0, 1, 1) as a range | `pipeline/parta/terms_check.py`, `validation/parta/terms_review.json` | judgment with range until a source clears |
| q7 | Lots without public sewer, for buildings that need it (HB 2185 only; ADUs are kept) | Part A step 7 proxy (1990 sewer fit on density and age, uncalibrated) | `pipeline/parta/proxies.py` | estimated from proxy, with range |
| q8 | Lots under a conservation easement or in protected land | a cleared source if the guard admits one (candidates to clear: state forest, park and game land layers on PASDA); otherwise the Part A judgment `protected_share` range | Part A judgment list | judgment with range until a source clears |

**Fits homes:** for the ADU bills, `F_lots × h`. For HB 2185, `sum over lot-area bins of F_lots in the bin × homesThatFit(bins, stories, building)` (`model/src/lotFit.ts` line 192), so the `max_stories` lever (group F) and the setback geometry decide how many homes each lot holds.

**Place and district rule:** steps q2, room, q4, q5, q7 and q8 are county shares; a municipality and a district take their county's shares, labelled "county rate". The room model was fit and validated on counties (D-042, D-046), so it is not evaluated on municipal inputs. Only Unlocked (reach and detached homes) is municipal.

**Invariants:** `F_lots ≤ U_lots` in every draw and area; every step share is in [0, 1]; at official lever settings and the bill's central values the setback factor g is 1 (tested in group F), so Fits equals Part A L8 for the same draws where the Part A step definitions are unchanged.

### 1.4 Plain-language labels for staff

| Stage | Headline label | One-line explanation (shown under the number) |
|---|---|---|
| Unlocked | **Homes the bill allows** | "Single-family lots where this bill lets an owner add homes, and how many homes that allows. It counts the law only, not whether the homes fit or pay." |
| Fits | **Homes that fit on the land** | "Of those lots, the ones with room for the homes at the bill's setbacks, with no deed rule, flood zone, missing sewer or protected land in the way. Some of these barriers are estimated, as marked." |
| Pencils | **Homes that pay to build** | "Of those lots, the ones where at least one common kind of builder would earn enough to go ahead at today's costs and rents." |
| Likely built | **Homes likely to be built in five years** | unchanged |

Step rows under Fits use these words: "deed rules", "room on the lot", "flood zone", "historic district review", "sewer", "protected land". A step shown with a judgment range says "estimated (no measured source)", never "not available".

### 1.5 The checks, written now

**Unlocked (a legal count on the validated lot base; no outcome to score against).**
- **U1, independent law reading.** A second script, written apart from the law package, recomputes `R_m` for all 2,560 municipalities from the statute text and the group D file. Pass: agreement on 100% of municipalities for each bill. Any disagreement is resolved by citation, recorded in the decision log, and both readings kept until resolved.
- **U2, sums.** Places add to counties and counties to the state exactly in every draw; districts add to the state exactly; each split municipality's district parts add to the municipality. Pass: zero mismatches (integer lots after rounding at the last step only).
- **U3, base unchanged.** At each county, `sum of U_lots over its municipalities` with `R = 1` everywhere equals the run's `eligible_lots` draw by draw. Pass: exact equality.
- **U4, reach zero where the law says so.** Every municipality the law package marks as not reached has `U_lots = 0`; districts wholly inside such municipalities show 0, labelled "not reached by the bill" (as D-241 does for added homes).
- **U5, range sanity.** For every area, P10 ≤ P50 ≤ P90 and P90 ≤ the area's ACS detached homes plus their 90% margin. Pass: zero violations.
- Unlocked's lot base is the freeze-3.3 component already validated (D-042, D-046, D-057); it is not re-tuned here and is re-checked in the freeze-5 full validation like every other component.

**Fits.**
- **F1, invariants** (section 1.3) and the U2 sums. Pass: zero violations in 5,000 draws for every bill, county and lever setting in the grid.
- **F2, lot room on fresh evidence (registered as a new experiment, E-192 or the next free id, with guards G-A to G-G).**
  - *Evidence:* counties whose parcel layers are on hosts the source guard admits with clear terms (today: PASDA, gis.ccpa.net, gisservices.its.ny.gov; D-342, D-363), excluding every county listed in `validation/eligible_lots_validation.json` (the D-042 and D-046 fit and test counties), every D-057 locked unit (checked through the guard's membership call, never by opening the locked file), and the three E-185 development counties (Bedford, Forest, Montgomery). The E-185 test counties with a documented lot-area field and no D-057 conflict (Adams, Bradford, Cumberland, Venango; Indiana and Bucks are D-057 locked units, and Philadelphia inputs were removed in D-342) are included only if Paul agrees to spend them (decision 2 below), because E-185 cannot pass by construction (D-315, D-334).
  - *How each is unseen:* no measured lot-room value has been read for any of them (D-334 records that no E-185 test-county value was read; the other counties appear in no fit, validation or locked list).
  - *Measured value:* count queries only (no record, geometry or owner field downloaded): single-family residential parcels with lot area at least the bill's room threshold T (the central T at the bill's setbacks from `smallestLotForAdu`, and 0.115 acre for HB 2185 as Part A uses), divided by single-family residential parcels with a usable area. The residential-clause and area-field code maps are fixed from layer metadata before any count is read.
  - *Metric:* for each county, whether the measured share lies inside the stage's 80% range for that county's room share; and the log ratio of measured to the central value.
  - *Pass rule:* at least 10 evidence counties; coverage of the 80% ranges of at least 0.6 (with a true rate of 0.8, a lower reading has under 4% chance at n = 10); and median log ratio within ±0.15. Reported per density class (rural, suburban, urban) for G-A, margin 0.2 on coverage per class. Fewer than 10 counties is INSUFFICIENT EVIDENCE, which counts as not passed.
  - *Fail path:* rebuild the room step for reasons from data or published evidence only (for example a lot-area source or a documented method error), then check on a second evidence set fixed now: counties on admitted hosts in states not used in F2's first set, chosen by the same rule, read only after the first result is recorded.
- Steps q2, q4, q5, q7 and q8 have no fresh outcome to check against today; each is shown with its basis label and range, and their direction of bias (Fits runs high where hazards and protected land are judgment) is stated in the disclosure entry.

---

## 2. Pencils

### 2.1 Why the earlier builder view failed (from the records)

From docs/BUILDER-ECONOMICS-R1.md, R2-R3.md, REBUILD.md and decisions D-289 to D-314:
- **The original contradiction.** The freeze-3 pro forma said 2 to 4 unit buildings never clear their return hurdle in any Pennsylvania county, yet they are built every year. The P1 audit traced six defects (inconsistent return and hurdle with financing charged twice; costs and revenues drawn independently; existing-stock rents in place of new-unit rents; land not priced by case; no owner-occupant or for-sale path; a wrong builder mix).
- **R2 (D-308)** fixed the six defects as a separate next-version module (`turbo/src/rebuild/`). The registered reality check G0 needed 18 of the 35 Pennsylvania counties with 2 to 4 permits to clear for at least one realistic builder type; after R2, 8 cleared.
- **R3 (D-309)** added six builder types. G0 read 29 of 35, but that pass rested entirely on the patient long-term holder, whose return added 4.28% a year of U.S. city-average rent growth on top of a yield-basis hurdle that already nets growth: rent growth was counted twice.
- **The correction (D-311)** put every type on the yield basis with no rent growth. G0 then read **15 of 35 against 18: FAIL**. What cleared was carried by for-sale condominiums (15 counties by sales alone; rentals alone cleared 1).
- **Fail path (D-312, D-314):** the builder view stays hidden, shared lots keep the neutral allocation, E-184 and E-186 stay unscored, no third G0. Two method corrections were recorded but not applied (rule 1: no rent aging on the yield basis, since the hurdle already prices the building's life; rule 2: count owner-occupant shares by buildings, with no second qualifying factor on top of the FHA gates). A development diagnostic (finding (c)) found the layer's county ranking added nothing measurable beyond county size. Any future builder layer needs a re-specified test registered fresh.
- **Lenses:** Money and Builder have stayed "interim, uncolored" since the earlier developer-choice layer was shelved (T3 and T3b, E-174, E-178, D-240), and no rebuilt layer has passed since.

These readings explain why the stage is hidden. None of them is used below to set a parameter, choose a builder type, pick a threshold or pick evidence.

### 2.2 What the rebuilt version must change

Each change gives its reason from law text, published evidence or a method error, never from a G0 reading:
1. **Apply D-314 rules 1 and 2.** Reasons recorded before any rerun: rule 1 removes a double count of building age; rule 2 counts the unit the FHA gates apply to (the building).
2. **Rules 3 and 4 (developer fee inside soft cost; structured parking for small buildings):** applied only if a published source is fetched through the guard that states the fee's place in soft cost and the parking form for 2 to 4 unit buildings; otherwise left out and listed as a limit. Neither is chosen for its effect on any count.
3. **Read lever cost terms.** The layer prices each option with the same cost terms the run uses at the chosen lever settings: design premium and process delay (group E, `approvalClock.ts`, `proforma.ts` `CostTerms`), parking spaces built (group G, `parkingCap.ts`), single-stair saving (group B), fourth-story and stair cost (`storyCostFactor`, group F) and fees. At official settings every term equals today's, so the official layer is unchanged by this step (tested bit for bit).
4. **Work at place level.** The stage needs a share per lot class in each county, applied to the Fits lots; the test unit is a place-year (section 2.4), so the layer must accept place inputs from ACS releases published before the origin, with one input path for every place.
5. **The stage, defined:** Pencils lots = Fits lots × S, where S is the mix-weighted share of lots on which the best legal option's margin over its hurdle is positive for the builder types present (each type weighted by its share by place, types below 0.05 of the mix not counted as realistic), averaged over draws. Pencils homes = Pencils lots × homes per lot from Fits. The stage is labelled "at today's costs and rents" and is not applied at any later horizon (G-D).
6. **No feed into Likely built.** Passing this test lets the stage and the builder view show; it does not change the five-year headline or the shared-lot rule. Those need their own registered tests (Part 4 items 1 and 2 of the rebuild brief stay out of scope).
7. **Isolation.** Until the pass is recorded, the isolation test (nothing outside `turbo/src/rebuild/` imports it) stays. The one permitted exception after a pass (the bundle script that writes the Pencils stage) is named in the registration now.

### 2.3 Unseen evidence: candidates and how each is unseen

The test needs data not already used in any scored test. Candidates under open terms (U.S. Government works, 17 U.S.C. 105), each checked against the experiment ledger (`validation/experiments.json`) and the seal guard before registration:

| Candidate | Use | How it is unseen | Limits |
|---|---|---|---|
| **A. Census BPS annual place file, outcome year 2025**, places of 5,000 or more people in the R1 universe | primary outcome, tranches A and B | The builder layer has read no BPS place row (R2-R3 doc, section 5; the E-184 reader refuses values from 2010 on). E-181 read place rows only to outcome year 2024 (P2-DISTRICTS.md: development 2020 to 2024). **Not usable (ledger check, D-389):** the four 2025 region files were fetched on 2026-10-22 (commit 3a9c1b94, release archive SHA-256s) and their value columns were read nationally by the adopted E-181 district split (`pipeline/district_allocation_e181.py`, PROD_ORIGIN 2025: mean shares from 2021 to 2025 and error grids on outcome years 2021 to 2025, in `validation/district_allocation_e181/*.json`); evidence record `validation/f5_ledger_check.json` | none as an outcome; the files are not used as inputs either, to keep the vintage strict (section 2.4) |
| **B. Census BPS monthly place files, January to September 2026** | primary outcome, tranches A and B (D-389) | Unseen (ledger check): no monthly place file appears in the release archive or on disk; E-189 read 2026 county and state totals, not place rows. Terms and robots checked through the guard on 2026-11-11 (allowed, census.gov open-data basis) without reading any file | only places in the monthly sample; nine months; strongly tied to the same places' 2025 outcome |
| **C. Census Survey of Construction public use file (new single-family sale prices by division, 2024 to 2025)** | component check of the new-unit value used by the for-sale paths | Not fetched in R3 (R2-R3 doc, section 4: "not needed") | single-family only; checks one input, not the outcome |

**Not usable:** E-184's registered test window, outcome years 2010 to 2025 at place level. It is unscored, but E-181 (scored, 43 states) read place rows by building type for outcome years 2000 to 2024, so it is not unseen evidence under D-370. E-184 is therefore retired unscored (decision 3), not scored. Also not usable: Pennsylvania (P1 and G0), Hennepin, Travis, Multnomah and Harris (tuning retrocasts), Wake, Durham and Kent (case counties), the Spokane and Montana reserves (sealed; Spokane is kept for freeze-5's own validation under D-374), and anything the seal guard drops. These are dropped by identifiers before any value column is parsed.

### 2.4 Pre-registration (rerouted under D-389; registered as E-193, `validation/registrations/e193_registration.json`, where the JSON governs)

The ledger check (validation/f5_ledger_check.json) found candidate A not unseen, so the coordinator rerouted the test (D-389): the primary evidence is candidate B, the BPS monthly place files for January to September 2026.

- **Question.** Does the rebuilt layer's pencil share S add information, beyond simple rules, about where 2 to 4 unit buildings are actually permitted?
- **Unit and outcome.** Place, one outcome period. Built = 1 if the place authorized at least one building with 2 units or with 3 to 4 units in January to September 2026, read from the September 2026 year-to-date place files (all four regions), among places in the monthly sample (present in those files). Universe: places with a FIPS place code and population of 5,000 or more in the identifier fields of the 2025 annual place files, after the exclusions of section 2.3.
- **Origin and inputs.** Origin 2025: only inputs published by 31 December 2025. Permit history comes from the annual place files for 2024 and earlier (2024 posted in 2025); the 2025 annual files (posted 14 May 2026) are not used as inputs, although the ruling allows them, so that the vintage stays strict. ACS: the latest 5-year release published by 31 December 2025. BPS county valuation, Treasury and FHFA at their 2025 vintage.
- **Fit (development, allowed to be seen).** The probability maps are fit on outcome years 2010 to 2024 with the same lag as the test: for outcome year y, permit rows through y minus 2 and other inputs published by 31 December of y minus 1. The outcome in the fit is the September year-to-date place file of year y where it exists, so the fit and the test measure the same nine months; a year with no such file is left out and recorded. No economics parameter is set from any permit outcome.
- **Tranches, by a seeded hash of state FIPS:** u = int(sha256("<seed>|<state fips>")[:12], 16) / 16^12; u below 0.5 is tranche A, otherwise tranche B, on the same 2026 rows. Tranche B is opened only if tranche A fails, under a fresh registration pushed first. There is no third tranche. With seed 20261110 half B had 7 urban clusters, under the minimum of 10, so the split was redrawn once with the next seed, 20261111, before any value was read (both halves then meet every minimum; recorded in the registration).
- **Adequacy, identifiers only.** Each tranche needs at least 10 states and 200 places, and each gating group at least 100 places in at least 10 states (protocol v2.4). Counted now on the 2025 identifier fields (an upper bound). At scoring, before any value column is parsed, the reader counts places present in the 2026 files per tranche; if either half then falls short, one tranche with every eligible state is used, and the registration says so; if that also falls short, the result is INSUFFICIENT EVIDENCE and ruling 4 applies.
- **Benchmark (one combined model, fixed now):** logit P = a + b1 × past share (share of the five years y minus 6 to y minus 2 in which the place authorized a 2 to 4 unit building) + b2 × log population growth over the latest five years between ACS releases + b3 × log housing units (place size, ruling 5).
- **Candidate:** the benchmark plus b4 × logit(S), same fit window.
- **Metrics:** Brier skill of the candidate over the benchmark; mean within-state AUC gain; C1 calibration (observed ÷ estimated); C2 slope of log(2 to 4 buildings per 1,000 single-family detached homes, ACS) on log S.
- **Uncertainty:** state-cluster bootstrap, 2,000 draws, seed 20261110; one-sided 95% bounds (protocol v2.4 section 6a).
- **Pass rule (all gating components must pass; FAIL if any fails, otherwise INSUFFICIENT EVIDENCE if any lacks evidence, otherwise PASS):**
  - Brier skill at least 0.02 with lower bound above 0;
  - AUC gain lower bound above 0;
  - C1 in [0.90, 1.11] pooled and [0.80, 1.25] in each supported group (rural, suburban, urban county class; 2 unit and 3 to 4 unit);
  - C2 slope in [0.67, 1.5] with lower bound above 0;
  - no Census region with a Brier skill below minus 0.01 or an AUC gain below minus 0.02;
  - the component check: the layer's new single-family value within a factor of 1.25 of the SOC public use file median new-home sale price in at least 7 of 9 Census divisions;
  - no place-specific exception (D-136).
- **Reported, not gating for the stage:** results with and without WA, NC, MI and MT; L5, the place-level grade of `builder.margin` against observed building (gating only for colouring Builder from the layer, section 3.4).
- **Disclosed overlap:** E-189 read the 2026 county year-to-date totals through September; county sums of the outcome are therefore seen, the place rows are not. No input of either model reads a 2026 county total.

**Test guards:**
- **G-A:** metrics Brier skill and AUC gain; one period, January to September 2026 (origin 2025, phase "high-rate expansion"); Census regions as the gating unit; margins 0.01 and 0.02; made gating above.
- **G-B:** arms `incumbent` (benchmark only) and `rebuilt` (benchmark plus S). Changes C1 to C6 (the six R2 fixes), C7 (R3 builder types), C8 (rule 1), C9 (rule 2), C10 (lever cost terms) each carry a change gate: their unit test in `tests/model/rebuild-*.test.ts` and their G-E development reading. No single-change arm is scored.
- **G-C:** primary `rebuilt`, fallback `incumbent`: Pencils is not shown as working; the funnel shows the observed measure of ruling 4; the neutral shared-lot rule is kept; Money and Builder use their fallback basis (section 3.4).
- **G-D:** probability map coefficients `estimated_capped` (|b| at most 3 per unit of each standardized input), horizon 1 at the test's lag, tested at horizon 1; every builder judgment in `turbo/assumptions/` `reasoned_with_sensitivity` with its registered range, filled before the status turns REGISTERED.
- **G-E:** a component audit table of C1 to C10 on the fit window (2010 to 2024), by region, each with a reading on both metrics, written before scoring.
- **G-F:** full dry run (commit, push, gitleaks, branch tracking to `phase3/cross-validation`, unlock) on synthetic place files in the BPS layout; the dry-run commit recorded.
- **G-G:** review record `validation/reviews/<commit>.json` with "cleared for scoring" from an independent review of the scoring commit.

**Fail path (fixed now).** If tranche A fails: the result is reported as it fell; the stage stays hidden; the rebuild changes only for reasons from law text, published evidence or development data (2010 to 2024), never from tranche A's rows; a fresh registration for tranche B is pushed before tranche B is opened. If tranche B fails, or the single tranche fails, ruling 4 applies: the funnel shows the observed measure and the modelled stage is never shown as working.

After each registration push and before scoring, the coordinator prepares the pre-registration email for Paul (hash, branch, push time, path, SHA-256).

---

## 3. Five Lenses

### 3.1 What a lens result is

For one result block (an area, at state, county or district level, and one bill, scenario or lever setting), the lenses package (`packages/lenses`, D-237) computes five lenses in order, Rules, Site, Market, Money, Builder. Each lens has calculated checks against documented thresholds (`packages/lenses/thresholds.yaml`, register lenses-thresholds-v1): each check has an id, value, units, a green, yellow or red band, its source and whether it is fragile. A lens shows its worst coloured check, or "limited", "interim, uncolored" or "not assessed" with its reason. The bottleneck is the earliest red lens (ties by homes covered, then order), and `changes.json` lists the levers that address it. The package reads only published run files and law outputs and never changes a model number.

### 3.2 Where none is stored today, and why

- **Only statewide strips reach the app.** `docs/generated/runs/pa_lenses.json` publishes 15 state-level results (6 scenarios, 3 bills, 6 levers); the app copies them into `answers.json` `choices[].lenses`. The CLI also computes every county and district block (`packages/lenses/src/cli.ts compute`, 5,490 results reviewed in V7), but writes them to `outputs/lenses/<abbr>.json`, which is build output and not bundled.
- **No municipal result.** The package reads full run files; there is no run file at municipal level.
- **Missing result blocks:** HB 2155 (no lens run), the combined bills (D-367), and the 13 F4 levers (not wired yet).
- **Money and Builder are uncolored.** Of their checks, `money.loan_type`, `money.dscr`, `money.ltv`, `money.thin_comps`, `builder.margin`, `builder.vs_single_family`, `builder.approval_time` and `builder.code_cost_jump` need the developer-choice layer (`needs_turbo: true`), as do `site.teardown` and `market.substitution`. The layer was shelved (V9), so these run on interim inputs, shown uncolored by rule (D-237 amendment).
- **`market.five_year_balance` is "not assessed".** It failed its registered sanity rule (D-246) and the option D diagnosis, which recorded a design limit (the measure counts flows and cannot see an existing shortage).

### 3.3 What it takes to store one for every place

1. **Publish county and district blocks** to a new bundle, `app/public/bundles/pa/lenses/{county,house,senate}/<id>.json` (one file per area, like the place bundles), with a schema and every figure an anchor for the R14 number check.
2. **Run files for every result:** HB 2155, every combined bill, and every lever setting in the stored grid, in the run-file schema the package reads (from the integrator, section 4).
3. **Municipal blocks:** a municipal input file per bill and setting built from the funnel (Unlocked, Fits, Pencils by municipality) plus county inputs labelled "county value" (market, cost, hazard). Rules uses the municipality's own reach; Site uses its Fits shares (county rate, labelled); Market, Money and Builder use the county's values, labelled. About 2,880 areas (67 + 203 + 50 + 2,560) times roughly 30 results.
4. **Money and Builder coloured:** if Pencils passes, the rebuilt layer supplies the product's own yield, margin and loan terms to the ten layer checks (V9 hookup, with the thresholds unchanged). If it has not passed, the pre-declared fallback (3.4) applies.
5. **Rebuild `market.five_year_balance`:** a stock-plus-flow measure (the existing vacancy gap, `market.vacancy_gap`, plus the five-year flow), with its reason from the recorded design limit, and a fresh sanity rule registered before computing, on counties held out of the D-246 diagnosis if the ledger confirms none of their outcomes was read; otherwise on a fresh state set fixed by hash.

### 3.4 The lens checks, written now

- **L1:** recompute identically from the same runs (V7 consistency). **L2:** no lens green with a red check; Money never green with debt coverage below 1; Builder never green with margin below 0, at every area. **L3, complete:** every area and result has five lenses, each coloured or "limited" with its named basis; zero "interim, uncolored" and zero "not assessed" in the shipped bundles. **L4:** every figure passes the R14 anchor check.
- **L5 (Money and Builder on the rebuilt layer, scored inside the Pencils registration, tranche in use):** among test place-years, the observed share that built a 2 to 4 building is higher where `builder.margin` grades green than where it grades red, one-sided 95% lower bound > 0. Gating for colouring Builder from the layer.
- **Fallback, fixed now (G-C for the lenses):** if Pencils has not passed, Money and Builder are coloured from the checks that do not need the layer (`money.buyer_affordability`, `money.subsidy_layers`, `builder.value_gap`, `builder.capacity`) and labelled "limited: does not test whether the building pays"; the layer checks are listed as not used, with the reason.

---

## 4. Order of work, parallel lanes, and what each needs from the lever wiring

**Ownership.** The integrator owns `cli/run.ts`, `model/index.ts`, `model/src/benchmarks.ts`, `app/scripts/lever-grid.ts` and `app/lib/levers.ts`; no lane edits them. `docs/DECISIONS.md` and `pipeline/sources.yaml` are edited by the coordinator only (lanes send rows).

| Order | Lane | Files it owns (no overlap) | Needs from the lever wiring |
|---|---|---|---|
| 1 (now, before any lane computes) | **Coordinator: checks and registrations** | this plan; `validation/registrations/e192_*.json` (Fits F2) and `e193_*.json` (Pencils); a decision row retiring E-184 unscored; the lens check list in `packages/lenses/CHANGELOG.md` entry text sent to lane L | none |
| 2a (parallel) | **U/F: funnel data** | new `pipeline/parta/reach_muni.py`, `pipeline/funnel_geo.py`; `pipeline/parta/funnel.py` and `proxies.py`; new `app/public/bundles/pa/funnel_geo/`; `tests/python/test_funnel_geo.py` | run file per county and draw: eligible lots (exists), reach under each bill with group D's section 602(d) rule and the exclusions; `adu_per_lot` homes per lot (H); room share after `roomShareWithSetbacks` with g (F); `homesThatFit` under `max_stories` (F); the `min_lot_size` cap (C); lever settings recorded in the run file; `lotFit.ts` exported from `model/index.ts` |
| 2b (parallel) | **P: Pencils rebuild and test** | `turbo/src/rebuild/**`, a new terms file `turbo/assumptions/rebuild_r2r3_v2.yaml` (the old one kept), new reader `pipeline/e193_place_reader.py`, `pipeline/builder_econ_inputs.py`, new `tools/pencils_check.ts`, `tests/model/rebuild-*.test.ts`, `validation/builder_econ/e193/` | a pure, exported cost-terms function taking lever settings (E design premium and delay, G parking built, B single-stair saving, F story cost, fees), unchanged at official settings; the stored grid's lever settings by run id |
| 2c (parallel) | **L: lenses** | `packages/lenses/**`, `docs/generated/runs/*_lenses.json`, new `app/public/bundles/pa/lenses/` | run files for HB 2155, the combined bills and every lever setting in the grid, with county and district blocks, in the run-file schema |
| 2d (parallel, against fixture bundles) | **A: app** | `app/lib/funnel.ts`, `app/lib/results.ts`, `app/src/components/workspace/Funnel.tsx`, `Results.tsx`, `app/lib/outputs/generate.ts` (funnel lines), `app/lib/workspace.ts` types, `tests/app/*` | the lever ids and grid keys from `app/lib/levers.ts` (read only) |
| 3 | U/F and L rerun on the wired lever grid; P adds the lever cost hook | as above | the wiring above merged on `f5/build` |
| 4 | **Scoring, once each:** F2; then Pencils: G-E audit, G-F dry run, G-G review, tranche A | registrations and results only | none |
| 5 | Fold in: Pencils shown if passed, lenses switched to the layer basis, app removes every "not available" and "interim" string (a test fails if any remains in a shipped bundle); otherwise the fail paths above | A, L, P | none |
| 6 | All of it is in the build before the freeze-5 lock, then the full validation (D-370) | | |

U/F and P meet only through the bundle (P reads Fits lots per county and lot class from `funnel_geo`, never its code). L reads U/F and P output files only. A reads bundles only.

---

## 5. Risks to the deadline (2026-12-16), stated plainly

1. **Pencils may fail again.** The layer failed once, and its development diagnostic found nothing beyond county size. Two more tranches exist (B, then C). If none passes before the freeze-5 lock, the rules "never shipped unfinished" and "nothing coming later" cannot both be met for this stage; decision 4 settles what shows, and it must be made before tranche A is scored.
2. **The new test has one outcome period.** Independence rests on states and places, under protocol v2.4 (cross-section with state clusters, D-389), recorded before any value is read. The adequacy counts may leave the urban group short in a half-state tranche, which would give INSUFFICIENT EVIDENCE.
3. **Data build.** The place-level ACS inputs for origins 2009 to 2024 (R2-R3 doc, section 4, items 1, 3, 4 and 9 not yet fetched) and place linking must be built before the dry run. Dropping the 1990 and 2000 census inputs (fit now starts at 2010) removes items 2, 13 and 14, but the rest is still the largest single block of work.
4. **Integrator dependency.** Lanes U/F, P and L all wait on the lever wiring for step 3. Any slip there moves every stage at once.
5. **Unseen status must be proven, not assumed.** The ledger check showed the 2025 place rows were read (candidate A lost); the 2026 monthly place rows and the SOC public use file are unseen, and the test was rerouted to them (D-389). There is no third tranche.
6. **Fits rests partly on judgment.** Hazards use a land-area proxy; historic review and protected land stay judgment ranges unless a source clears the guard. The F2 check covers lot room only, and needs at least 10 fresh counties on admitted hosts. Applying the exclusion rule through the guards' calls leaves no unseen county on the three named hosts: every remaining PA, NY, WI and NJ candidate has measured lot-size bins in `validation/eligible_lots_truth.json` (queried 2026-10-14 and 15). E-192 therefore takes its evidence from the states the Part C multistate survey (D-306) found with clear terms and no truth row (Minnesota and North Carolina; Nebraska was removed because its terms are not clearly open), first set Minnesota by the seeded state hash, second set North Carolina (E-192 registration).
7. **Independent review.** E-185 stopped for lack of an independent reviewer. G-G needs a review record for each scoring commit; without a reviewer, nothing can be scored.
8. **Branch rule.** The scoring helper requires tracking `phase3/cross-validation`, while the build integrates on `f5/build`; the scoring branch must be set up and dry-run (G-F) early.
9. **Size.** Lens and funnel bundles for about 2,880 areas, each bill and each lever setting, add load time and R14 anchor checks; the bundle format must be per area, like the place bundles.
10. **Runway after the lock.** Everything here lands before freeze-5 is locked, and the full validation, the internal review, the documents, the deck and the video all follow the lock. Any slip in Pencils eats directly into that runway.

---

## 6. Rulings (coordinator, lead developer, 2026-11-10)

The five questions this section first put to Paul were ruled by the coordinator as lead developer. They are recorded in D-389 (plan adopted with rulings 1 to 5) and D-390 (E-184 and E-185).

1. **Order: approved.** Checks and registrations first, then the four parallel lanes, in the order of section 4.
2. **E-185 test counties: spent on F2.** The unread E-185 test counties Adams, Bradford, Cumberland and Venango are spent on the Fits lot-room check F2. Indiana and Bucks (D-057 locked units) and Philadelphia (inputs removed, D-342) are not used. E-185, deferred (D-334) and unable to pass by construction (D-315), is closed unscored.
3. **E-184: retired unscored.** E-181 read its test window (place rows by building type for outcome years to 2024), so it is not fresh evidence.
4. **If no Pencils tranche passes before the freeze-5 lock:** the funnel shows, in place of the modelled Pencils stage, a pre-declared observed measure labelled "Where small buildings were permitted in the last five years (observed, not a model estimate)". The modelled stage is never shown as working.
5. **Place size: included** in the Pencils benchmark (section 2.4), the stricter test.
6. **Pencils rerouted (D-389, coordinator ruling after the ledger check).** Candidate A is not usable. The primary evidence becomes the BPS monthly place files for January to September 2026, with origin 2025 and inputs published by the end of 2025; tranches A and B by the seeded state hash on the same 2026 rows, B opened only if A fails; no third tranche, so if B fails ruling 4 applies. Section 2.4 is rewritten to match.
7. **Applying ruling 2 through the guards (D-390).** None of the four E-185 test counties is unseen for lot room, so none can be spent on F2. All four have measured lot-size bins in `validation/eligible_lots_truth.json` since 2026-10-14 (the D-042 truth set); in addition Cumberland (42041) is a D-042/D-046 lot-room fit county (`validation/eligible_lots_validation.json`), Venango (42121) is a D-057 locked lot-room unit and Bradford (42015) a D-057 locked eligible-lots unit (the guard's membership call, `pipeline/crossval.locked`). E-185 is closed unscored all the same, and its counties stay out of F2.
