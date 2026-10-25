# TURBO-BUILD.md — Developer-choice layer ("turbocharger")

> **Note (2026-10-25, D-298):** dated build spec, kept as written. The developer-choice layer (P6) was shelved for freeze-3 (D-275); model-freeze-3 was cut without it (D-280) and the Raleigh and Grand Rapids blind tests were scored on it (D-281). Current state: docs/DECISIONS.md.

> **Repository note (D-238).** Added from Paul's spec of 2026-10-20 with the copy guide's word substitutions (R19) and no change of meaning: the word for a machine that powers a car reads "driver" or "model", and the spec's word for a statement about the future reads "forecast". The spec's "model-freeze-2" is already taken by a superseded tag (D-235), so the next freeze tag will be model-freeze-3 or later; the text below says so where the spec named it. Phase T0's answers are in docs/TURBO-T0-DESIGN.md.

Build spec for Claude Code. Functional only.

## 0. Why this exists
The model currently asks "does this project pencil?" one product type at a time, then applies an uptake rate. Builders don't decide that way. They ask: **"Of everything I could build on this lot — or doing nothing and putting the money in safe investments — which gives the best return for the risk and effort?"**

Two principles from Paul (builder/developer experience), to be encoded:
1. **Zoning is a ceiling, not a driver.** It can stop a project; it cannot make one happen. When a project is profitable enough, developers often obtain zoning relief (variances, rezonings, special permits). Zoning binds absolutely only where it flatly forbids a use.
2. **The forecast is weighted toward the developer side.** A product gets built only where it **beats the alternatives** (single-family, larger buildings, doing nothing) on risk-adjusted return, and clears a **hurdle rate** that moves with interest rates and bond yields.

Expected payoff: fix the missing-middle overstatement (Portland ~8× high), make every reform result reflect real builder behavior, and add a testable mechanism for rate-driven booms and busts.

---

## 1. Sequencing and integrity (read first)
- **Blind tests:** Raleigh and Grand Rapids stay sealed and are **not** run on freeze-1 if pre-registration hasn't been pushed. They are run on the final model (the next freeze tag, model-freeze-3 or later; see the note above) after this layer is built, validated and red-teamed. If freeze-1 pre-registration was already pushed, keep it as a freeze-1 record and report it honestly.
- **No sealed or locked data** is read for design, fitting or validation (Wake, Durham, Kent post-cutoff years; locked test set; Spokane note; masked-state outputs).
- All changes pre-registered, gated under the current rule (fixed margins + 2-SE guard), reviewed, and logged.
- Golden outputs change only through the adopted experiment, with a field-by-field report.

## 2. Phase T0 — Design decisions (answer with evidence before writing model code)
Produce a short design memo answering each, with sources, then wait for Paul's sign-off:
1. **Choice rule:** pure "pick the best" (highest risk-adjusted return wins) vs a probabilistic choice (better options win more often, with a spread reflecting builder differences and local knowledge). Recommend one, with reasoning.
2. **Unit of decision:** parcel-level where parcels exist, vs lot-type cells per county (lot size × existing-use × value band) elsewhere.
3. **Option set:** do nothing · rehab/keep existing · new single-family · ADU · lot split · duplex · triplex/fourplex · 5–19 unit building · 20+ unit building (where allowed or rezonable). Confirm which are feasible per lot type.
4. **Hurdle rate:** formula = 10-year Treasury (as published at the forecast date) + product-specific risk premium. Source for premiums (published cap-rate/return spreads, builder surveys, labeled judgment), and whether premiums vary with approval risk and project size.
5. **Zoning relief:** how the probability of approval for a not-by-right option rises with its profit margin (shape and evidence), and where relief is impossible (flat prohibitions).
6. **Ease / complexity:** how time to approve, code complexity, financing difficulty and exit liquidity enter (as cost, as risk premium, or both) without double counting.
7. **Capacity limits:** builder capacity, lot inventory, absorption (how many units a market absorbs per year) — how they cap total output.
8. **Integration:** whether this layer **replaces** the current pencil-test + uptake stages for affected scenarios, or sits **between** them; how the baseline and every reform scenario share it.

## 3. Phase T1 — Option economics (per option, per lot type, per county)
For each option, compute a risk-adjusted return:

| Component | What to include | Notes |
|---|---|---|
| **Revenue (comps)** | Sale value or capitalized rent per unit, by product type | Product-specific where data allows; small multifamily often has thin comps |
| **Construction cost** | Per-unit hard cost by product type | Include code thresholds: residential code for 1–2 units vs commercial building code at 3+ in many states; sprinklers; **federal Fair Housing Act accessibility requirements for buildings with 4+ units**; elevators above 3 stories; single-stair rules |
| **Land / acquisition** | Land value, plus purchase of existing structure and demolition where needed | Use FHFA land-price data and existing value-gap inputs |
| **Fees and hookups** | Per-unit impact/tap fees | From the pooled fee model |
| **Parking** | Required spaces × cost per space | Respect the parking scenario |
| **Soft costs** | Design, permits, legal, financing fees | Share of hard cost, by product |
| **Financing** | Loan terms by product: residential 1–4 unit financing (incl. owner-occupant options) vs commercial 5+; rates from published market rates | Rates enter here **and** in the hurdle rate |
| **Time and risk** | Approval time, construction time, carrying cost, probability of denial | Permit deadlines, by-right status and the economy selector change these |
| **Exit difficulty** | Penalty or premium for thin comps, appraisal difficulty, buyer pool | Labeled judgment where evidence is thin |
| **Taxes and insurance** | County effective property-tax rate; current insurance cost | Already scheduled for the pencil test |

**Output per option:** expected profit, risk-adjusted return, and the gap to the hurdle rate. Show every component (Show-the-math).

## 4. Phase T2 — Choice and zoning
- For each lot type: options allowed by right; options possible with relief (probability from T0 #5); options forbidden.
- Apply the choice rule (T0 #1): the chosen option must beat "do nothing" (the hurdle rate) and the other feasible options.
- Apply capacity limits (T0 #7).
- Reforms work by changing the inputs: legalizing a use (by right), removing parking, cutting fees, faster approvals, code changes (e.g., single-stair), financing programs, tax abatements.
- **First slice (D-240, 2026-10-20):** cli/turbo-t2.ts for PA and NH (`make turbo-t2`), writing validation/turbo/t2_slice_<fips>.json. Diagnostic only: compared with the recent BPS mix, not scored. Pre-registration: no T2 output is scored; the T3 scoring rules (memo §9) are registered before any scoring, and no parameter in turbo/assumptions/t2_judgment.yaml is tuned to the BPS comparison.

## 5. Phase T3 — Validation (the reason to trust it)
- **Registered (E-174, 2026-10-21):** validation/turbo/t3_prereg.json, run by `make turbo-t3`. National rolling origins (as built: 2012 and 2014–2021) from the ACS county releases (tools/turbo_t3_acs.py, approved by Paul 2026-10-21); declared data limits are listed in the registration.
- **Result (2026-10-21):** not adopted: the primary gates against persistence, the levels arm and the rate check fail; the no-apartments check passes; the pass-through centre stays 0.75 (validation/turbo/t3_results.json; E-174, D-240).
- **T3b (E-178, second look, 2026-10-21):** fails the county mix, state bias, levels and rate-check gates; the layer is shelved as a disclosed diagnostic and is not wired into production (validation/turbo/t3b_results.json; docs/TURBO-T3-DIAGNOSIS.md).
1. **Building-type mix back-test (primary):** Census Building Permits Survey reports permits by building type (1 unit, 2 units, 3–4 units, 5+ units) for counties since 1990. Test, out of sample by state and by start year (origin-safe), whether the layer forecasts **the share and level of each type** and how the mix shifted as rates, costs and prices changed.
2. **Rate sensitivity check:** does the layer reproduce the drop in building after rate spikes (e.g., 2022–23) without being fitted to it?
3. **Retrocasts (tuning cases):** Portland, Minneapolis, Austin, Houston, California ADUs — report against the current model. Missing-middle overstatement is the key target.
4. **Benchmarks:** compare with the current model and simple benchmarks under the current gates (bias, coverage, interval scores, by building type and county group).
5. **Blind tests:** after model-freeze-3 (or later) only (Raleigh, Grand Rapids).

## 6. Phase T4 — Explanation outputs ("why it does or doesn't get built")
- **Gap table per county and lot type:** each option's risk-adjusted return vs the hurdle, and the winner.
- **Missing-middle gap waterfall:** how far a fourplex falls short of the winning option, broken down by cause (revenue/comps, code cost jump, per-unit fees, parking, approval risk, financing, exit), and **what closes it** (each lever's contribution, from the same model).
- Wired into the Full brief, the district view, the HB 2185 brief and the starter-bill appendix; plain-language summary first.
- **Built (2026-10-21), explanation only:** turbo/src/gap.ts and cli/turbo-t4.ts for PA and NH (`make turbo-t4`), writing validation/turbo/t4_slice_<fips>.json, plain-language summary first. Built on the adopted T1 option economics and T2 zoning categories only: **the developer-choice step is not applied** (T3 and T3b failed; the layer is shelved, E-178). The winner is the memo's best-option diagnostic (TURBO-T0-DESIGN §1(a)). **Not yet wired** into the briefs or the app: that waits for Paul's decision, because the shelved layer is not wired into production.

## 7. Phase T5 — Judge sweep (before the next freeze)
Run every state × every benchmark scenario, bill and lever, as a judge clicking around would. List every output that is blank, "not estimated," "limited," or implausible (e.g., building-type shares far outside history). Fix or explain each before the next freeze.

## 8. Data rules
Open data only, keyless, terms and robots checked, as-published vintages, no large data in repo. Candidate sources: Census BPS by building type; ACS (values, rents, units in structure); FHFA prices and land prices; Treasury yields; published construction-cost studies (cite, don't copy); pooled fee data; parcel data where licensed. Where evidence is thin (exit penalty, some premiums), use labeled judgment ranges, including Paul's builder inputs recorded as expert validation.

## 9. Done when
| Phase | Done when |
|---|---|
| **T0** | Design memo answers all eight questions with sources; Paul signs off |
| **T1** | Option economics computed for every option, lot type and county, each component traceable |
| **T2** | Choice + zoning-relief + capacity working; every reform expressed as input changes |
| **T3** | Building-type mix back-test and retrocasts reported; adopted only if it passes the current gates against the current model |
| **T4** | Gap tables and missing-middle waterfall live in briefs and app |
| **T5** | Judge sweep clean or every gap explained |
| **Next freeze** | Red-team review of changes, golden re-run, tag model-freeze-3 (or later), then Raleigh and Grand Rapids blind tests |
