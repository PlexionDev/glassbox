# MODEL-V2-SPEC.md — Accuracy program: audit, repair, then a rebuilt developer-choice layer
Build spec for Claude Code. Combines: the T3/T3b diagnosis, the T4 "fourplex never pays" red flag, the independent outside review of Glassbox, the outside blind design, and items parked earlier (dated rules register, vintage audit, builder's-view panel).

**Guiding principle:** preserve what already forecasts well (local history), repair the accounting, and make every added economic mechanism prove an independent gain.

---

## 0. Ground rules for this whole program
- **Nothing here reinterprets past experiments.** T3, T3b, E-074 and every earlier verdict stand. New rules apply only to experiments registered from now on, as a separately versioned protocol.
- **Sealed and locked data stay untouched:** Raleigh, Grand Rapids, the locked test set, the Spokane sealed note, masked-state outputs (WA, NC, MI, MT) until lifted (lifted by D-284 after the fresh cases were scored; the Spokane and Montana reserve seals are kept).
- **Every model change** is pre-registered, pushed before scoring, scored once, reviewed, and logged. Diagnosis runs on development data only.
- **Production stays as is** until a fix is adopted through its own experiment. Bug fixes follow the bug-fix rule (disclosed, golden diff reported).
- **The freeze after this program was `model-freeze-3`** (approved and cut, D-280); the blind tests ran only on that freeze and were scored once (D-281).
- **Open, keyless, as-published data; terms and robots checked;** Fannie Mae materials excluded (terms bar scripted/AI use); Freddie Mac stated, not quoted.
- **Freddie Mac rule (D-250, Paul 2026-10-21):** stated in our own words, not quoted, and never fetched by script (its terms bar automated access; freddiemac.com is on the source guard's denylist). Each Freddie-cited figure gets an allowed second source where one exists: official, keyless and permissive U.S. Government material (HUD, FDIC, OCC, Federal Reserve, Census) or a published, citable study. Where the second source gives a different number, both are recorded and the threshold does not change. Where none exists, the record says "Freddie Mac (stated) is the sole citation; no allowed second source found" and lists what was searched. Fannie Mae and the other restricted sources stay excluded.

---

## P0 — Evaluation contract (do first)
**Goal:** every reported score can be recomputed exactly.
- Freeze, in one registry: outcome definitions, horizons, data vintages, score formulas, weights, and common case sets per test.
- Save all forecasts (draws or quantiles) for every scored experiment so scores can be recomputed without rerunning models.
- **Done when:** every number on the humming scorecard and every T3/T3b/E-177 result recomputes from saved forecasts with a single command.

## P1 — End-to-end trace and bug audit (T1/T2 economics and production funnel)
**Goal:** distinguish implementation defects from measurement error, unidentified parameters, or a mechanism that simply doesn't help.
Trace one forecast draw end to end (eligibility → baseline → costs → revenue → hurdle → choice → timing → capacity → substitution → aggregation) for: Allegheny, Minneapolis and Austin retrocasts, and one PA county that recently permitted 3–4 unit buildings. Report, for each check below, **confirmed / ruled out / unclear**, with evidence:

1. **Best-of-nine noise:** does each option on the same lot get independent land/revenue/cost draws, so picking the best inflates feasibility? Fix: shared draws per lot, with option-specific components only where justified.
2. **Return vs hurdle definition:** are the modeled return and the hurdle the same financial measure (profit on cost, unlevered annual return, equity IRR, cash-on-cash, cap rate)? Is financing charged once? Reconstruct full cash flows for the Allegheny example.
3. **Builder-type split scope:** the Census 57/34/9 split (for sale / owner-built / rental) describes single-family starts only. Confirm it isn't applied to ADUs, 2–4 or 5+ options, and that completed-start shares aren't treated as shares of all potential deciders.
4. **Correlated revenue and cost:** are rents/prices and costs/land drawn with realistic correlation, not independently?
5. **Vintage of constants:** no 2023–25 builder split, no FHFA land paper (first published 2019), and no later-published study or prior enters earlier forecast origins.
6. **Land accounting by case:** teardown (buying an improved property, not just its land plus demolition), existing-owner ADU (no second land purchase), vacant/assembled site. FHFA land data describe land under single-family homes only.
7. **Permit valuation as hard cost:** treat as a noisy measurement with jurisdiction/type/vintage bias (not independent noise per parcel); check code premiums aren't double counted on top of valuations.
8. **Revenue matches the product:** new-unit rents and new-home prices for the modeled product, not county medians of existing stock.
9. **Uptake double filtering:** if an uptake rate was estimated as permits ÷ all newly eligible sites, multiplying it by a separate feasible share double-filters.
10. **Reality check:** in counties that actually permitted 2–4 unit buildings in a given period, the economics (with that period's inputs) must show such projects clearing the hurdle on at least some lot types. Report which inputs drive any failure.
- **Done when:** a written audit with each item resolved, and a list of fixes, each tagged bug fix (disclosed) or model change (registered experiment).

## P2 — Production accounting repairs (each a registered experiment unless a pure bug fix)
**Status (D-266, 2026-10-22):** classified under Paul's ruling of 2026-10-22. Items 2 and 3 are done as documentation (docs/P2-CONTRACTS.md). Item 6 and the capacity limiter (P1 fix 14) are closed as disclosures (Model and Assumptions limits 48 and 49), and today's summed package results are disclosed as limit 50. Item 1, item 4, the ADU rate base (D-252), parking by building type (D-257) and P2-CONTRACTS mismatches 1, 2, 3, 4, 8, 9 and 10 are future work (§ Future work): each needs reform-episode evidence to be adopted. Items 5 and 7 can be judged on observed permits and wait for Paul.
1. **Shared site inventory.** One parcel/cohort inventory shared by ADU, missing middle, lot-size, single-stair, TOD and parking levers. Evaluate complete project plans (or sequential lawful actions such as lot split then ADU), deplete/transform inventory across years.
   Tests: repeating a policy adds nothing; order of compatible policies doesn't matter; incompatible projects can't consume the same site; lawful combinations remain possible; package effects come from the combined run, not summed standalone effects.
2. **Uptake parameter contracts.** Every uptake/participation parameter documents numerator, denominator, exposure period, unit (buildings, units, parcels, applications), legal scope, and whether it measures gross activity or causal additional activity. If only a combined permit rate per eligible site is identified, estimate that directly.
3. **Target reconciliation and classification bridge (resolves E-074's measure mismatch).** For every retrocast and reform estimate, reconcile unit (buildings vs homes), stage (application/permit/start/completion), period (annual vs five-year), scope (whole municipality vs newly affected sites), classification (local category vs Census structural category; townhouses count as single-family attached in Census), and effect (all qualifying vs additional caused).
4. **Three ledgers.** (a) New-construction authorizations in the Census permit universe; (b) conversions/additions (where many ADUs live; Census excludes them); (c) demolitions/losses. Don't subtract demolitions from a gross-permit target; don't apply a generic substitution factor where the project model already captures displacement.
5. **Current-law bridge.** Three objects: historical anchor; current-law forecast including enacted laws still rolling out at the forecast date; proposed-law forecast. Bill effect = proposed minus current law. Validate the bridge separately.
   - **Status (2026-10-22, D-268): disclosed future work.** Designed (docs/P2-BRIDGE.md); E-180 not registered because the P7 adequacy check failed (held-out reform episodes 7 of 8). Under protocol 2.3 (D-303) the count is 0 of 8: every candidate's post-reform years were inside a fitted baseline back-test window, so all are `seen`. Production unchanged; disclosed as Model and Assumptions limit 51.
6. **Partial-reach bills.** Direct legal exposure only where a bill applies; any spillover shown separately.
7. **District allocation by construction location.** Allocate baseline permits using historical construction locations by type; allocate policy increments using affected municipalities and eligible opportunities; uncertainty from measured allocation errors. Two tests: (i) actual county totals supplied, allocation alone; (ii) full county-plus-district forecast. Validate against independently observed locations, never against a truth built from the same crosswalk.
- **Done when:** each repair is adopted or rejected under the current gates, with golden diffs and disclosures; known overshoots (Minneapolis, Austin, Maryland's ~14× missing-middle) have a reconciled explanation.

## P3 — Dated rules register (part of the legal system, motor #1)
Every rule the model relies on lives in a register with: what it is; where it applies (federal/state/municipal); effective date and end date; official source citation; and which model step it controls. The model asks "what was in force here on this date?"
- **Building codes:** state adoption editions and amendments (e.g., Pennsylvania Uniform Construction Code adoption dates; residential code scope = detached one- and two-family dwellings and townhouses ≤3 stories; IBC otherwise).
- **Lending:** 1–4 unit residential mortgage eligibility vs 5+ multifamily; minimum down payments for 2–4 units; owner-occupant rules; FHA 3–4 unit self-sufficiency; construction-loan vs permanent-loan terms kept separate.
- **Annual items:** conforming and FHA loan limits by county (FHFA/HUD), with a test that fails if the current year is missing.
- **Federal law:** Fair Housing Act accessibility design requirements for buildings with 4+ units (cite the regulation and its elevator/floor distinctions).
- **Zoning statutes, fees, taxes:** existing law-package and fee sources.
- Change watching: scheduled re-pull and diff where terms allow; otherwise entered with citation and a review cadence.
- **Done when:** every code, lending or accessibility threshold the model uses comes from the register with a date and citation, and back-tests use the rules in force at each origin.

## P4 — Vintage audit
Apply "a current file that contains a 2008 row is not what was published in 2008" to everything: time series, scalar constants, priors, studies, legal maps, and fitted parameters. Record original publication evidence; where original vintages are unavailable, mark the origin ineligible for strict historical validation (or label results "revised-history diagnostic").
- **Done when:** every input used at each back-test origin has publication evidence before that origin, or the origin/test is relabeled.

## P5 — Simple response benchmark (the bar the new layer must beat)
For existing building types with positive baseline activity:
expected activity = baseline expected activity × exp(small set of shrunk coefficients × origin-available changes in financing, costs, demand and exposure), fitted in nested development folds, coefficients shrunk toward zero.
Newly legal products get a separate **entry hazard** estimated from newly eligible risk sets and reform evidence, never borrowed single-family counts.
- **Done when:** the benchmark is fitted, registered, and scored on the response test set (P7), and its result is recorded as the bar for P6.

## P6 — Developer-choice layer v2 (hybrid)
**Architecture:** anchored to the baseline, economics only moves changes.
1. **Calibrate to the baseline.** For parcel cohorts and development plans (including "keep / wait / no project"), calibrate current-law choice probabilities so implied activity by building type matches the baseline's expected activity for that county.
2. **Exact null recovery.** Edit baseline projects within each draw: with unchanged conditions the transition rule is the identity, so the baseline draw is reproduced exactly (no added noise, no clipping).
3. **Economics drives change.** For available options, shift weights by the change in financial surplus; normalize jointly across competing plans; allow stay, switch type, delay, cancel, or enter.
4. **Newly legal products** use the P5 entry hazard for the product family, then allocate among plans (adding near-identical plan variants must not raise entry).
5. **Shrinkage dial:** blend between "no change" and the full economics response with a weight λ (0–1) estimated across development events by a pre-specified rule. If λ repeatedly approaches zero, accept that result.
6. **Economics inputs (from P1 fixes):** shared, correlated draws per lot; one consistent return/hurdle definition; pass-through range 0.5–1.0; product-specific new-unit revenue; land by case; permit-valuation measurement model; separate construction and permanent financing; builder types including the **owner-occupant** (lives in one unit, residential financing up to four units); **triplex and fourplex as separate options** (accessibility at 4+); **townhouse configuration** as its own path (residential code, counted as single-family attached); the thin-comps brake (comps density from existing 2–4 unit stock and recent permits).
7. **Return dispersion:** separate persistent parcel/builder differences, measurement uncertainty in costs/revenues, parameter uncertainty, and common market shocks; preserve correlations. Report that dispersion and uptake are not separately identified from counts alone, and show sensitivity.
8. **Zoning categories — decision for Paul (see §Decisions):** current rule treats 5+ units on ordinary single-family lots as forbidden by default; the outside review argues this should be "relief path exists with very low, evidence-based odds" because spot-zoning analysis is fact-specific.
- **Done when:** baseline preservation (exact null recovery), nonnegativity, and aggregation checks pass; the layer is registered and scored under P7 against P5.

## P7 — Validation protocol v2 (prospective; applies to experiments registered from now on)
**Status (D-260, 2026-10-21):** written in full and in force: docs/VALIDATION-PROTOCOL-V2.md, rules in validation/protocol_v2.json, checks in pipeline/protocol_v2.py (make test scans every new registration).
**Two scoreboards:**
- **A. Observed permitting:** all years, plus pre-specified reform, rate-shock and cost-shock subsets; every building type and county class; weighted interval score with decomposition (width, under/over penalties), median error, share below P10 / above P90, zeros.
- **B. Additional permits caused by reforms:** compare modeled effects with independently estimated effects (group-time difference-in-differences or synthetic control), modeling the estimate as true effect + identification bias + sampling error; test sensitivity to counterfactual-trend violations.
**Rules:**
- Hold out **whole reform episodes** (and states/markets where appropriate); equal episode weights for the primary response comparison.
- Label clearly: historical forecast (info at issue date only) vs conditional hindcast (supplied realized path, e.g., actual 2023 rates) vs pure sensitivity test. Re-label the earlier 2021→2023 rate test as a conditional hindcast in its record (label only).
- **Dependence-aware uncertainty:** block resampling by origin (≥5-year blocks), paired loss differences, leave-one-macro-episode-out; report "insufficient evidence" when independent periods are too few.
- **Non-inferiority:** replace "not worse by more than 2 SE" with "upper confidence bound on deterioration below a pre-declared margin" for new experiments.
- **Calibration target:** 80% ranges should cover 75–85% in adequately supported groups, with enough evidence to assess it.
- **Adoption gate for the response layer (proposed):** ≥5% improvement in the primary response score over P5, dependence-aware evidence the gain exceeds zero, existing no-harm gates for ordinary totals and building mix, calibration across pre-specified groups, no place-specific exceptions.
- Results: PASS / FAIL / INSUFFICIENT EVIDENCE.

## P8 — Explanation outputs (only after validation; otherwise labeled diagnostic)
- **T4 gap tables and fourplex waterfall:** stay internal until P1/P6 economics pass; then shown as explanations, never with a home count that differs from production.
- **Builder's-view panel** (expanded Builder lens): for each option, "chance it beats investing the money safely instead" (does not sum to 100%), plus which option wins on most lots; plain third person ("From a builder's point of view here…"); generated from computed numbers; links to Show-the-math.
- Lenses: Money/Builder checks switch from interim only when P6 is adopted; otherwise remain "interim, likely understated" / "not assessed".

## P9 — Freeze-3 and blind tests
Red-team review of all changes, golden re-run, tag `model-freeze-3`, then pre-register, timestamp, unseal and score Raleigh and Grand Rapids once; score the locked set once; publish the calibration card.

## Shelving rule for the developer-choice layer
Shelve it as a numerical forecasting component (keep as an explanatory scenario model) if, after one bounded round of P6 with a limited pre-registered set of ablations:
- it can't beat the P5 response benchmark; or
- λ repeatedly shrinks toward zero; or
- it needs place-specific exceptions; or
- ordinary forecasts deteriorate; or
- gains come mainly from wider ranges; or
- policy effects stay dominated by unidentified tail/uptake assumptions.

## Build order and "done when"
| Order | Phase | Done when |
|---|---|---|
| 1 | P0 evaluation contract | All reported scores recompute from saved forecasts |
| 2 | P1 trace and bug audit | Every check resolved; fixes tagged bug vs experiment |
| 3 | P4 vintage audit | Every input dated or origin relabeled |
| 4 | P3 rules register | All thresholds dated and cited; back-tests use rules in force |
| 5 | P2 production repairs | Each adopted/rejected; overshoots reconciled |
| 6 | P5 response benchmark | Fitted, registered, scored; sets the bar |
| 7 | P6 hybrid layer | Null recovery and checks pass; scored against P5 |
| 8 | P7 protocol v2 | In force for all new experiments (written before P5/P6 scoring) |
| 9 | P8 explanations | Only after validation, or labeled diagnostic |
| 10 | P9 freeze-3 + blind tests | Tagged; blind tests scored once |

## Future work (disclosed, D-266)
Recorded on 2026-10-22 under Paul's ruling: an item that needs reform-episode evidence to be adopted stops here and is disclosed. **Why each stops:** its adoption gate is a comparison on held-out reform episodes, and the frozen episode register (D-264) holds 7 eligible episodes against protocol v2's minimum of 8, so no registration could reach a PASS (VALIDATION-PROTOCOL-V2 §10). No minimum is lowered.

| Item | What it would change | Status of the work |
|---|---|---|
| P2.1 shared site inventory (P1 fix 12) | Package effects from one combined run; lots shared across ADU, missing middle, lot splits, single-stair, TOD and parking | Applied to the all-ADU-types headline as a disclosed accounting fix (D-288, Phase B; J1-J5 at defaults; approved as is, including J5, with published outputs regenerated, D-292; before/after list validation/phaseB/before_after.md); still future work as a validated model change. Limit 50 |
| ADU rate base (D-252, P2-CONTRACTS mismatch 16) | California's level applied to the base it was measured on | Diagnosis committed (validation/p2_adu_base). Limit 47 |
| Parking by building type (D-257, mismatch 17) | Ordinance parking by building size | Facts recorded for Grand Rapids, unused |
| P2.4 three ledgers (with mismatch 6) | New construction, conversions and additions, and demolitions kept apart | Not started |
| Mismatch 1 | Portland's middle-housing categories bridged to Census structure types | Not started |
| Mismatch 2 | Portland's rate split into pre- and post-reform years | Not started |
| Mismatch 3 | Substitution from each place's own pre-reform activity | Not started |
| Mismatch 4 (P1 fix 4) | Borrowed rates divided by the reference place's own absorption | Not started |
| Mismatch 8 | Lot-split counts on one stage and exposure base | Not started |
| Mismatch 9 | Florida's homes under construction converted to permits | Not started |
| Mismatch 10 | Houston's reference rate measured, not judged | Not started |
| Single-stair CO-scope proxy (A13, 2026-10-24) | `co_hb1273` coverage from each place's population (municipalities of 100,000+) in place of the county density class, which gives all-rural states such as Montana (Billings) zero | Disclosed coverage gap (validation/freeze3/post_freeze_bugs.md); not changed under freeze-3 |
| Revision candidate 1 (D-286): Census-basis missing-middle rate, homes per project, coverage as a case fact, HB 2185 population tiers, ADU cells need a terms basis | Missing-middle results fall (Pennsylvania about 5,700 to 2,100; HB 2185 about 6,200 to 1,300; New Hampshire about 720 to 270); ADU results outside California move with the flat prior | Not adopted (D-287): kept on branch stageR/revision1 with its report docs/REVISION-1-RESULTS.md (as on that branch) under the rules of D-286; untested on unseen cases and overcorrected on the cases checked; disclosed as Model and Assumptions limit 66; not merged |
| P5 response benchmark and P6 developer-choice layer | The response comparison itself | P5's register is frozen (D-264); shelved for freeze-3, replacing the P6 cutoff of D-259 (D-275) |

## Decisions for Paul
1. **Zoning default for 5+ on ordinary single-family lots:** decided by D-242: "relief path with very low, evidence-based odds" (for the rebuilt developer-choice layer only).
2. **Protocol v2 thresholds:** decided: protocol v2 written in full and in force for experiments registered after D-243 (D-260); version 2.1 from D-294 and version 2.2 in force since D-297 (docs/VALIDATION-PROTOCOL-V2.md).

## Status and future work
- **Revision candidate 1 (D-286, D-287):** future work, not adopted. Branch stageR/revision1 (report docs/REVISION-1-RESULTS.md as on that branch, rules D-286); not merged. Paul kept freeze-3 and disclosed the sensitivity (Model and Assumptions limit 66). Its register-v2 scoring used up the held-out register, so a future P5/P6 test needs new episodes.
- **P2.5 current-law bridge (D-267, D-268):** future work, disclosed. The design (docs/P2-BRIDGE.md) stays for later; it becomes testable only when the episode register holds 8 eligible held-out reform episodes; under protocol 2.3 (D-303) it holds 0 of 8, and the historical record cannot supply them (every candidate's post-reform years were inside a fitted baseline back-test window). Until then, production's current-law forecasts do not separately model enacted laws still rolling out at the forecast date (Model and Assumptions limit 51; docs/DISCLOSURES.md).
- **Truth set with clear terms only (D-297, D-299, D-302, D-334):** applied to the model (D-334). <!-- gen:v2_truth_terms start -->
Applied by <span class="k" data-lit="ref">D-334</span> (Paul's ruling), no longer future work: the truth set keeps only rows of the <span class="k" data-lit="ref">D-042</span> truth set with clear terms. It removes <span class="n" data-src="terms" data-path="/next_version/removed" data-rule="int">15</span> Pennsylvania rows: restricted (<span class="n" data-src="terms" data-path="/known_terms_limitation/items/2/county" data-rule="str">Cambria</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/8/county" data-rule="str">Franklin</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/9/county" data-rule="str">Lancaster</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/10/county" data-rule="str">Mercer</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/15/county" data-rule="str">York</span>); needs ruling (<span class="n" data-src="terms" data-path="/known_terms_limitation/items/0/county" data-rule="str">Allegheny</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/4/county" data-rule="str">Centre</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/5/county" data-rule="str">Crawford</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/6/county" data-rule="str">Dauphin</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/12/county" data-rule="str">Snyder</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/13/county" data-rule="str">Union</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/14/county" data-rule="str">Washington</span>); not reachable (<span class="n" data-src="terms" data-path="/known_terms_limitation/items/1/county" data-rule="str">Blair</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/7/county" data-rule="str">Erie</span>, <span class="n" data-src="terms" data-path="/known_terms_limitation/items/11/county" data-rule="str">Mifflin</span>). Of the six rows first left unchecked, read through the source guard (<span class="k" data-lit="ref">D-302</span>; pipeline/access_extra.yaml, rows PA-truth-*), <span class="n" data-src="terms" data-path="/known_terms_limitation/items/3/county" data-rule="str">Carbon</span> clears and is kept; anything else is excluded. The eligible-lot validation, the eligible_k values and the lot-size cap bins are refitted, and the published runs remade (Model and Assumptions <span class="k" data-lit="ref">limit 67</span>; calibration card known_terms_problems). Effect sizes: validation/accuracy/truth_terms_review.json, removal set (c). **Validation flag:** the <span class="n" data-src="terms" data-path="/next_version/flag_rows/0/class" data-rule="str">urban</span> lot-count class sits at the minimum pool of <span class="n" data-src="terms" data-path="/next_version/flag_rows/0/pool" data-rule="int">5</span> when a state is held out (<span class="n" data-src="terms" data-path="/next_version/flag_rows/0/held_out_state" data-rule="str">Massachusetts</span>).
<!-- gen:v2_truth_terms end -->
- **ADU transfer factor refit on openly licensed city series (D-342):** backlog, not started. D-342 removed the Oregon and New Hampshire cells (no source URL, terms cannot be read) and switched every state but California to the flat prior (Model and Assumptions limit 65). A refit on city ADU permit series with open terms (Austin: Public Domain; Minneapolis: City copyright waiver; Seattle: PDDL in its catalog record) is a model change: it needs its own registration with guards G-A to G-G (docs/TEST-GUARDS.md) before any data is fetched or fitted.
- **Freeze-3 county ranges ran slightly wide in 2026 (D-345):** backlog note, no change made. On E-189's one partial year (2026 county year-to-date permits), freeze-3's county ranges held 91.0% of outcomes inside the 80% range, just above the 70 to 90% band (inconclusive under the registered reading; validation/accuracy/e189_result.json). A narrowing of freeze-3's county ranges is a possible future change only. It is a model change, so it needs its own registration with guards G-A to G-G (docs/TEST-GUARDS.md), tested on outcomes not yet seen (the E-189 rows are spent), before any use.
- **A guard for the case records in validation/retrocasts/fresh_cases.json (D-347):** backlog question, no change made. The file is on protocol v2's list of sealing files, but no seal guard protects it, and the E-191 helper read its Spokane case-record entries (no outcomes; docs/DISCLOSURES.md). Should a guard (like pipeline/sealed.py for county-years) refuse reads of a sealed case's records outside a registered P9 blind test? For Paul.
