# Five Lenses threshold register

*Generated from packages/lenses/thresholds.yaml (lenses-thresholds-v1, D-237, as of 2026-10-20) by `node packages/lenses/src/cli.ts thresholds-md`; edit the YAML, not this page. Status: approved. The lenses are computed from this register (packages/lenses/src/lenses.ts, LENSES-MOTOR-BUILD.md step V3).*

Each check the five lenses compute (Rules, Site, Market, Money, Builder) is listed with its formula over named published fields, its green / yellow / red thresholds, the source of each threshold, its evidence grade, and the plausible range the sensitivity report will move it across. A threshold changes only through a logged decision with its source, never to make a case look better.

## Paul's ruling

Paul, 2026-10-20 (D-237 amendment): approve as proposed, with five changes, all applied here: (1) interim Money and Builder checks that run low on interim inputs show "interim, likely understated" with no color; (2) the builder's cash equity share centered at 25% (range 10–30%); (3) the roll-up keeps the homes-weighted majority color and adds a "mixed" marker when red counties hold 10% or more of the result's homes; (4) the debt-coverage, loan-to-value and maximum-loan values verified against published agency guides and cited; (5) thin comps and the single-family comparison required from the turbocharger before the next freeze. Paul's approval is a reviewer's sign-off on judgment values, not expert confirmation.

## Lens rules (approved, D-244, 2026-10-21)

- **Levers that address a lens** (`options_mapping`, approved): The lever-library mechanisms that address each lens are the project mapping in packages/lenses/changes.json (Rules M1, M4; Site M1; Market M7; Money M2, M3, M4; Builder M2, M3, M4, M5). Levers are listed by name, never ranked.
- **Bottleneck when several lenses are red** (`most_severe_red`, approved): The earliest red lens in the sequence Rules, Site, Market, Money, Builder; when several are red, the most severe is the one covering the largest share of the result's homes behind a red check (a result-level red check covers the whole result); ties go to the earlier lens.
- **Fragile lens color** (`fragile`, approved): A lens color is fragile when it changes anywhere within the approved threshold ranges: each threshold line and each parameter moved, one at a time, across its plausible range in this register (the equity share 10–30%, the debt-coverage lines between 1.15 and 1.25, and every other range here). Shown as "fragile" beside the lens, with the lines that change it.

## Signed-off judgment values

13 thresholds, 4 parameters and the roll-up rule are judgment values that Paul signed off on 2026-10-20: a reviewer's approval, not expert confirmation. Where a lender or agency guide bears on a value, the guide is cited and was checked on its own page.

| Check | Threshold | What it means | Plausible range | Source |
| --- | --- | --- | --- | --- |
| Market: Share of added homes the market absorbs (`market.absorption`) | higher is better; green ≥ 92%, red < 85% | green: 92% or more absorbed. yellow: 85–92%. red: Under 85%: demand, not rules, limits building. | green 90%–95%; red 80%–88% | Red line: assumptions/value_gap.yaml vg_weak_demand_absorption (0.85, modeling judgment). Green line: labeled judgment. |
| Market: Homes short of a healthy vacancy (cross-check) (`market.vacancy_gap`) | not colored (context only) | green: Shown for context, not colored. yellow: Shown for context, not colored. red: Shown for context, not colored. | not colored | assumptions/scenarios.yaml demand_healthy_vacancy; ACS 2020–2024 vacancy status (US Census Bureau). |
| Money: Loan type (`money.loan_type`) | green: residential 1-4; yellow: commercial 5+; red: none | green: Residential mortgage (1–4 homes). yellow: Commercial loan (5 or more homes): shorter terms, income-based underwriting. red: Not used. | commercial shown green for institutional builders | Labeled judgment. The 1–4 / 5+ split is the usual residential / multifamily line; no underwriting guide is cited yet. |
| Money: Debt-service coverage at current rates (`money.dscr`) | higher is better; green ≥ 1.25, red < 1.15 ratio | green: Income covers the payment 1.25 times or more (the agency conventional minimum). yellow: 1.15–1.25: only the most lenient published minimum (FHA) is met. red: Under 1.15: below every published lender minimum found. Until the turbocharger: shown as "interim, likely understated", with no color. | green 1.15–1.25; red 1.15–1.25 | Red line = the most lenient published minimum found (Paul's ruling, 2026-10-20): HUD Mortgagee Letter 2025-03 (January 8, 2025) sets FHA 221(d)(4) market-rate new construction at 1.15 (previously 1.176), in its table row headed, quoted: "Market Rate (or LIHTC w/o Rent Advantage)", https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf (read 2026-10-20). Green line = the agency conventional minimum, which the federal banking agencies' credit risk retention rule sets as a debt coverage ratio of 1.25 or more for a qualifying multifamily property loan (five or more units), 12 CFR 43.17, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-sec43-17.xml (read 2026-10-21). Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 1.25; that figure is stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md). |
| Money: Loan needed against appraised value (`money.ltv`) | lower is better; green ≤ 75%, red > 80% | green: The appraisal supports the loan (75% or less). yellow: 75–80%: more equity needed. red: Over 80%: cost runs ahead of value (thin comps or a value gap). Until the turbocharger: shown as "interim, likely understated", with no color. | green 70%–80%; red 80%–90% | Red line = the supervisory maximum for construction lending on multifamily property, 80% of value: the federal banking agencies' real estate lending guidelines, 12 CFR Part 34, Subpart D, Appendix A, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-part34-subpartD-appA.xml (read 2026-10-21); the same table gives 85% for improved property, and the credit risk retention rule's own limit for qualifying commercial real estate loans is 65% (12 CFR 43.17), a different test. Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 80%; that figure is stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md). FHA's market-rate 221(d)(4) limit is higher, 87% of cost (HUD Mortgagee Letter 2025-03, https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf, read 2026-10-20). The green line is max_ltv (judgment, below the maximums). |
| Money: Appraisal risk from thin comparable sales (`money.thin_comps`) | not assessed (no published input yet) | Not assessed yet. No open sales-by-building-type source; not assessed until the turbocharger or a vetted source supplies it. | set with the input | Labeled judgment; threshold to be set with its input. |
| Money: Can a local buyer finance it (`money.buyer_affordability`) | higher is better; green ≥ 1, red < 0.9 ratio | green: Local new-home buyers can finance the price. yellow: Within 10%. red: The price is more than 10% above what they can finance. | green 0.95–1.05; red 0.85–0.95 | Labeled judgment; the affordable price is the model's (assumptions/value_gap.yaml vg_front_end_dti: conventional 28%, HUD 30%, FHA 31%). |
| Builder: Return against the hurdle rate (`builder.margin`) | higher is better; green ≥ 1, red < 0 percentage points | green: Clears the hurdle by a point or more. yellow: Clears it by under a point. red: Below the hurdle rate. Until the turbocharger: shown as "interim, likely understated", with no color. | green 0.5–1.5; red -0.5–0.5 | Labeled judgment (the margin above the hurdle). The hurdle itself is the model's (parameter required_return_premium). |
| Builder: Cost against value (`builder.value_gap`) | lower is better; green ≤ 0%, red > 5% | green: Value covers cost. yellow: Cost exceeds value by under 5%. red: Cost exceeds value by 5% or more. | green -5%–2%; red 3%–10% | Labeled judgment; the gap is the model's (D-061). |
| Builder: Against a single-family house on the same lot (`builder.vs_single_family`) | not assessed (no published input yet) | Not assessed yet. Not assessed until the turbocharger: the run's interim data (value gap, cost floor) describe single-family homes only, so a comparison built from them would compare single-family with itself. | no option pays shown red | Labeled judgment. |
| Builder: Time to approval (`builder.approval_time`) | lower is better; green ≤ 3.7, red > 8.4 months | green: 3.7 months or less (the average in lightly regulated places). yellow: 3.7–8.4 months. red: Over 8.4 months (the average in highly regulated places). | green 3–5; red 8–12 | Gyourko, J., Hartley, J.S. and Krimmel, J. (2021), The local residential land use regulatory environment across U.S. housing markets: Evidence from a new Wharton index, Journal of Urban Economics 124:103337 (average approval times by regulation level, 2018 survey). |
| Builder: Building-code cost jump (`builder.code_cost_jump`) | green: residential code; yellow: commercial code; red: none | green: Built under the residential code. yellow: Three or more homes in one building, other than townhouses: commercial code (sprinklers, accessibility, design by a licensed professional). red: Not used. | commercial code shown red where the model's building-code limit applies (packages/law model-limits) | International Code Council, International Residential Code (2021), Section R101.2 (scope: detached one- and two-family dwellings and townhouses). |
| Builder: Builder and labor capacity (`builder.capacity`) | lower is better; green ≤ 10%, red > 25% | green: Adds 10% or less to the recent pace. yellow: 10–25%. red: More than 25%: builders and trades would need to grow. | green 5%–15%; red 20%–40% | Labeled judgment. |
| Parameter: Permanent-loan rate minus the 10-year Treasury yield (percentage points) (`lender_spread`) | 2 | Used in the formulas, not a color line. | 1.5–3 | Labeled judgment. For scale only: the model's 30-year mortgage spread over the 10-year Treasury is 1.8 points (assumptions/value_gap.yaml vg_mortgage_spread_over_10y, derived from Freddie Mac's survey series, stated in our own words and never fetched by script, with Federal Reserve H.15, 2000–2026; D-250: no allowed second source, see docs/LENSES-THRESHOLDS.md); loans on small rentals usually price above owner-occupied mortgages. |
| Parameter: Loan amortization period (years) (`amortization_years`) | 30 | Used in the formulas, not a color line. | 25–30 | Labeled judgment: 30 years for 1–4 unit loans; 25–30 for 5+ unit loans. |
| Parameter: Builder's cash equity as a share of total cost (`equity_share`) | 0.25 | Used in the formulas, not a color line. | 0.1–0.3 | Labeled judgment; centered at 25% by Paul's ruling 2 (2026-10-20). |
| Parameter: Largest loan a lender makes as a share of appraised value (`max_ltv`) | 0.75 | Used in the formulas, not a color line. | 0.65–0.8 | Labeled judgment, below the agency maximums: the supervisory limit for multifamily construction loans is 80% (12 CFR Part 34, Subpart D, Appendix A, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-part34-subpartD-appA.xml, read 2026-10-21); Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 80%, stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md); HUD Mortgagee Letter 2025-03, market-rate 221(d)(4) new construction maximum loan-to-cost 87%, https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf (read 2026-10-20). |
| Roll-up of county checks to a state, district or bill | A county-level check on a state, district or bill result: each county's color is weighted by the homes the result adds there; the check shows the color holding the largest share of those homes, with the three shares listed. The result is also marked mixed, with the green, yellow and red shares, whenever red counties hold 10% or more of its homes (ruling 3). | How a state or district result gets one color from its counties. | Worst color in any county holding at least 10% of the homes; or the median county. | Labeled judgment. |

## How to read it

- **Colors.** Each check returns green, yellow or red with a one-line reason; "not colored" checks are shown for context only; "not assessed" means no published input exists yet. A lens's status is the worst colored check that applies to the result. Bottleneck rules are V4.
- **No-inspection states.** For a no-inspection state (D-157: WA, NC, MI, MT) no run file is read and no lens is computed: every result shows "withheld until the no-inspection rule lifts (D-157)" until the fresh cases are scored and Paul lifts the masking (D-237 amendment). When computed, a masked state's lenses show pass or fail only: pass = green or yellow, fail = red.
- **Inputs.** An input is written doc:/path. "*" stands for every element of an array; "[scenario]" for the result's own scenario key (e.g. adu_benchmark), "[product]" for its building type (adu, middle or midrise, as the model's hazard block names them), "[bill]" for the bill's key in the law package's findings (e.g. HB 2186; a starter bill's findings sit under targets/*/findings, keyed by its name).
  - `run`: A model run file (schemas/run-file.schema.json): outputs/**/run_<fips>.json and the extracts in docs/generated/runs/.
  - `law_reach`: The law package's reach check (schemas/law-reach.schema.json): outputs/law/reach/reach.json, outputs/law/reach/<state>/reach.json.
  - `law_loopholes`: The law package's loophole findings (schemas/law-loopholes.schema.json): outputs/law/loopholes/loopholes.json, outputs/law/loopholes/<state>/loopholes.json.
  - `law_durability`: The law package's durability comparison (schemas/law-durability.schema.json): docs/generated/runs/pa_durability.json.
  - `lever_library`: The lever library (levers/*.yaml, schema levers/schema/lever.schema.json): read for listing options only, never for a number.
  - `market_stock`: Market stock measures (schemas/market-stock.schema.json): validation/lenses/market_stock.json, made by tools/market-stock.ts from ACS 2020–2024 and Census 2000 tables (D-246).
  - `turbo`: The developer-choice layer (turbocharger): not adopted yet; no schema. Checks that need it say what they use meanwhile (interim basis).
- **Source types.** `published_standard`: A code, statute or agency standard, cited by section. `lending_convention`: A lender or agency underwriting rule, cited by document and section. `literature`: A published study, cited in full (authors, year, title, journal, volume, pages); verified to exist; cited, never copied. `model_assumption`: The same value the model already uses (assumptions/*.yaml), so the lens and the model agree; its own source and grade carry over. `judgment`: Labeled judgment: no cited source sets the value.
- **Evidence grades.** `sourced`: The threshold is a value a cited source states. `derived`: Computed from cited sources. `judgment`: Set by judgment; the plausible range is what the sensitivity report moves it across.
- **Run files.** Which published run files carry a check's run inputs: full_run = the full run file (outputs/**/run_<fips>.json, written by node cli/run.ts); state_extract = also both state extracts (docs/generated/runs/pa.json and nh.json), which carry only the fields the briefs read. Bill and lever extracts are not claimed. The lenses read full run files; a test checks each claim against a fixture-mode run and the committed state extracts.
- **Interim basis.** A check marked "needs the turbocharger" uses the interim input named in its row until the developer-choice layer is adopted (V9), and says so on every result. Where the register says the interim input runs low (debt coverage, loan against value, builder margin), the result is shown as "interim, likely understated" with its value and no color (ruling 1).

## Checks that need the turbocharger

| Check | Meanwhile | Shown as |
| --- | --- | --- |
| Site: Teardown required (`site.teardown`) | The product implied by the scenario key (the model's prototypes); the turbocharger will report teardowns per lot choice. | interim basis (colored) |
| Market: Homes that would be built anyway (`market.substitution`) | current_law_alone_five_year where the run publishes it (ADU scenarios); other results not assessed until the turbocharger reports substitution. | interim basis (colored) |
| Money: Loan type (`money.loan_type`) | The model's prototype for the scenario (ADU: 1 home; missing middle: up to 4 per lot; mid-rise: 5+). | interim basis (colored) |
| Money: Debt-service coverage at current rates (`money.dscr`) | County median gross rent of all rentals (ACS) and the cost floor of a new single-family home: both describe the county, not the product's prototype. New homes usually rent above the all-rentals median, so the interim DSCR is likely low. The turbocharger will supply the prototype's own rent, cost and loan. | interim, likely understated (no color) |
| Money: Loan needed against appraised value (`money.ltv`) | The county's new single-family cost floor and new-home value. A whole new single-family home costs more per home than the small homes most blocks add, so the interim loan needed is likely high and feasibility likely understated; the turbocharger will supply the product's own. | interim, likely understated (no color) |
| Money: Appraisal risk from thin comparable sales (`money.thin_comps`) | No open sales-by-building-type source; not assessed until the turbocharger or a vetted source supplies it. | not assessed; required from the turbocharger before the next model freeze (model-freeze-3 or later; freeze-2 is superseded), Paul's ruling 5 |
| Builder: Return against the hurdle rate (`builder.margin`) | County rent and single-family cost floor (likely low, as in money.dscr); the turbocharger will supply the product's own yield. | interim, likely understated (no color) |
| Builder: Against a single-family house on the same lot (`builder.vs_single_family`) | Not assessed until the turbocharger: the run's interim data (value gap, cost floor) describe single-family homes only, so a comparison built from them would compare single-family with itself. | not assessed; required from the turbocharger before the next model freeze (model-freeze-3 or later; freeze-2 is superseded), Paul's ruling 5 |
| Builder: Time to approval (`builder.approval_time`) | No published field gives approval months: the run uses vg_approval_months_sf inside its cost floor but does not publish months by county, and the law package records a deadline's status, not its length. Not assessed until the turbocharger (or the run) publishes them; the bill's deadline is covered meanwhile by rules.decision_deadline. | interim basis (colored) |
| Builder: Building-code cost jump (`builder.code_cost_jump`) | The model's prototype for the scenario. | interim basis (colored) |

## 1. Rules: Is it allowed, and how hard is approval?

### By right or discretionary review (`rules.approval_path`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** The status of the bill's review_type loophole (discretionary review or hearings): closed, partly open or open.
- **Inputs:** `law_loopholes:/findings/[bill]/*/category`, `law_loopholes:/findings/[bill]/*/status`
- **Thresholds:** green: closed; yellow: partly open; red: open
  - green: The bill makes the homes allowed by right.
  - yellow: Some projects can still be sent to hearings.
  - red: Hearings or discretionary review remain.
- **Source (judgment):** Labeled judgment: the mapping of the law package's statuses to colors. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** partly open shown red
- **Turbocharger:** not needed. No input: Benchmark scenarios and levers: not applicable (the model's scenarios assume the permission is by right).

### Decision deadline (`rules.decision_deadline`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** The status of the bill's decision_deadline loophole; homes at stake from its estimate where one exists.
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`, `law_loopholes:/estimates/*/p50`
- **Thresholds:** green: closed; yellow: partly open; red: open
  - green: A deadline with a deemed approval.
  - yellow: A deadline with a weaker remedy, or for some projects only.
  - red: No decision deadline.
- **Source (judgment):** Labeled judgment: the mapping of the law package's statuses to colors. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** open shown yellow when its homes at stake are under 1% of the bill's added homes
- **Turbocharger:** not needed. No input: Benchmark scenarios and levers: not applicable.

### Places the rule reaches (`rules.reach`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** The law package's reach rows for the bill that name places (examples): all covered (y); some uncertain (a question for counsel; the model runs the row's modeled reading); or some not reached (n). Rows that name no place (e.g. counties where municipalities zone, or municipalities with no zoning ordinance) are listed in the reason but do not set the color.
- **Inputs:** `law_reach:/results/*/reach/rows/*/covered`, `law_reach:/results/*/reach/rows/*/modeled_reading`, `law_reach:/results/*/reach/rows/*/examples`
- **Thresholds:** green: all reached; yellow: some uncertain; red: some not reached
  - green: Reaches every class of local government.
  - yellow: Whether it reaches some places is a question for counsel.
  - red: Leaves some classes of local government out.
- **Source (judgment):** Labeled judgment: the mapping of the law package's reach rows to colors. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** uncertain rows whose modeled reading is n shown red
- **Turbocharger:** not needed. No input: A state with no law-package reach output: limited.

### Open loopholes and homes at stake (`rules.open_loopholes`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** Homes at stake = the sum of the law package's estimates for the bill's open loopholes (p50), divided by the bill's added homes (p50); open and partly open categories are counted.
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`, `law_loopholes:/estimates/*/p50`, `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`
- **Thresholds:** lower is better; green ≤ 0%, red > 10%
  - green: No open or partly open loophole.
  - yellow: Loopholes remain open, with homes at stake under 10% of the bill's added homes or not estimated.
  - red: Open loopholes put 10% or more of the bill's added homes at stake.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0%–0%; red 5%–20%
- **Carried by:** full run files and the state extracts (docs/generated/runs/pa.json, nh.json)
- **Turbocharger:** not needed. No input: Loopholes without an estimate count toward yellow only; the reason says they are not estimated.

### Parking required per home (`rules.parking`)

- **Review:** proposed
- **Applies to:** state, scenario, lever (computed for the result)
- **Formula:** Spaces required per home under the result's own parking rule: the scenario's own requirement where it sets one (results.json parking_rule: the ADU and parking benchmarks require none), otherwise current law as the run's parking scenario (parking_benchmark) reads it.
- **Inputs:** `run:/scenarios/*/spaces_required_per_home/p50`
- **Thresholds:** lower is better; green ≤ 0.5, red > 1 spaces per home
  - green: Half a space per home or less.
  - yellow: More than half and up to one space per home.
  - red: More than one space per home.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.25–0.75; red 1–1.5
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed. No input: A run without the parking scenario: not assessed.

### Parking requirements left in place by the bill (`rules.parking_loophole`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** The status of the bill's parking loophole (parking requirements left in place).
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`
- **Thresholds:** green: closed; yellow: partly open; red: open
  - green: The bill limits parking requirements.
  - yellow: Partly limited.
  - red: Not limited.
- **Source (judgment):** Labeled judgment: the mapping of the law package's statuses to colors. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** partly open shown red
- **Turbocharger:** not needed

## 2. Site: Can the land physically support it?

### Lots with room for the building type (`site.lot_fit`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** County lot room (share of lots of about 5,000 sq ft or more) divided by the reference place's lot room for the product (California for ADUs, Portland for missing middle).
- **Inputs:** `run:/eligible_lots/counties/*/lot_room_share/p50`, `run:/eligible_lots/reference_lot_room`
- **Thresholds:** higher is better; green ≥ 0.8, red < 0.5 ratio to the reference place
  - green: At least 80% of the reference place's lot room.
  - yellow: 50–80%.
  - red: Under half the reference place's lot room.
- **Source (judgment):** Labeled judgment; the lot-room measure is the model's (D-042, D-046). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.7–0.9; red 0.4–0.6
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

### Teardown required (`site.teardown`)

- **Review:** proposed
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Whether the product replaces an existing home (missing middle and transit-area redevelopment) or adds to a lot (ADUs).
- **Inputs:** `run:/scenarios/*/scenario`, `turbo:(not adopted)`
- **Thresholds:** green: adds to a lot; yellow: replaces a home; red: none
  - green: Adds homes without demolishing one.
  - yellow: Replaces an existing home (net new homes are fewer than homes built).
  - red: Not used.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** replaces a home shown red where the county's lot room is under half the reference
- **Carried by:** full run files and the state extracts (docs/generated/runs/pa.json, nh.json)
- **Turbocharger:** needed; meanwhile The product implied by the scenario key (the model's prototypes); the turbocharger will report teardowns per lot choice.

### Water, sewer and utility constraints (`site.infrastructure`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** The status of the bill's utility loophole (hookup charges or infrastructure moratoria). Physical capacity has no published input.
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`
- **Thresholds:** green: closed; yellow: partly open; red: open
  - green: Utility charges and moratoria are limited by the bill.
  - yellow: Partly limited.
  - red: Not limited.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** open shown yellow
- **Turbocharger:** not needed. No input: Water and sewer capacity: no open published source yet; shown as not assessed for every result.

### Hazard cost add-on (`site.hazard_cost`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Hazard add-on to hard cost = cost_multiplier (p50) − 1, for the product's building type.
- **Inputs:** `run:/hazards/counties/*/[product]/cost_multiplier/p50`
- **Thresholds:** lower is better; green ≤ 2%, red > 5%
  - green: Under 2% of hard cost.
  - yellow: 2–5%.
  - red: 5% or more.
- **Source (judgment):** Labeled judgment; the add-ons are the model's (assumptions/hazards.yaml). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 1%–3%; red 4%–8%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

### Extra insurance per home (`site.hazard_insurance`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** The model's extra insurance per home per year for the product's building type (central).
- **Inputs:** `run:/hazards/counties/*/[product]/extra_insurance_per_home_year/central`
- **Thresholds:** lower is better; green ≤ 500, red > 1500 USD per home per year
  - green: Under $500 a year.
  - yellow: $500–1,500.
  - red: $1,500 a year or more.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 300–800; red 1000–2500
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

## 3. Market: Is there demand, at what price or rent?

### Share of added homes the market absorbs (`market.absorption`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** The model's demand absorption (share of added homes absorbed within five years), p50.
- **Inputs:** `run:/demand_absorption/counties/*/absorption/p50`
- **Thresholds:** higher is better; green ≥ 92%, red < 85%
  - green: 92% or more absorbed.
  - yellow: 85–92%.
  - red: Under 85%: demand, not rules, limits building.
- **Source (model assumption):** Red line: assumptions/value_gap.yaml vg_weak_demand_absorption (0.85, modeling judgment). Green line: labeled judgment. *Verification:* Same value as the model's binding-constraint rule.
- **Evidence grade:** judgment
- **Plausible range:** green 90%–95%; red 80%–88%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Tied to:** the red line equals the model's `vg_weak_demand_absorption` (assumptions/value_gap.yaml); a test fails if they differ
- **Turbocharger:** not needed

### Homes already empty and available (`market.vacancy`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Available vacancy (homes for rent or sale ÷ occupied plus available homes) against the balanced-market rate.
- **Inputs:** `run:/demand_absorption/counties/*/available_vacancy`
- **Thresholds:** lower is better; green ≤ 4%, red > 6%
  - green: At or below 4% (balanced or tight).
  - yellow: 4–6%.
  - red: Above 6%: homes already sit empty.
- **Source (model assumption):** Green line: assumptions/scenarios.yaml demand_healthy_vacancy (0.04, modeling judgment). Context (rental homes only, evidence table K8): Gabriel, S.A. and Nothaft, F.E. (2001), Rental Housing Markets, the Incidence and Duration of Vacancy, and the Natural Vacancy Rate, Journal of Urban Economics 49(1):121–149; Rosen, K.T. and Smith, L.B. (1983), The Price-Adjustment Process for Rental Housing and the Natural Vacancy Rate, American Economic Review 73(4):779–786. Red line: labeled judgment. *Verification:* K8 table (docs/EVIDENCE-BASE.md): Gabriel and Nothaft read in full; Rosen and Smith through a secondary source.
- **Evidence grade:** judgment
- **Plausible range:** green 3%–5%; red 5%–8%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Tied to:** the green line equals the model's `demand_healthy_vacancy` (assumptions/scenarios.yaml); a test fails if they differ
- **Turbocharger:** not needed

### Homes against households, 2027–2031 (`market.five_year_balance`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Option D (Paul's ruling, D-246): the model's 2027–2031 flow balance for the result's scenario (new homes plus net vacant returns minus net household growth, with the result's added homes) less the county's headship gap, the households it would have at national householders-per-person rates by age (floored at zero). The range runs from the flow's P10 less the gap at Census 2000 national rates (the upper gap) to its P90 less the gap at current ACS 2020–2024 national rates (the lower gap); below zero, across zero, or above zero.
- **Inputs:** `run:/long_range_context/counties/*/[scenario]/balance_2027_2031/p10`, `run:/long_range_context/counties/*/[scenario]/balance_2027_2031/p90`, `market_stock:/counties/*/d_low`, `market_stock:/counties/*/d_high`
- **Thresholds:** not assessed (no published input yet)
  - green: Not assessed.
  - yellow: Not assessed.
  - red: Not assessed: the household-formation measure failed its registered sanity check.
- **Source (judgment):** Paul's ruling, 2026-10-21 (D-246): option D with A beside it, colored by P10 and P90 against zero; the flow balance is the model's (E-094, D-130); headship rates from ACS 2020–2024 and Census 2000 (US Census Bureau). *Verification:* Sanity rule registered before computing (validation/lenses/market_sanity_rule.json, pushed 2026-10-21T17:35:14Z) and run once: fail (validation/lenses/market_sanity_result.json). Under Paul's standing rule for failed checks it is shown as not assessed, with the range as an uncolored diagnostic.
- **Evidence grade:** judgment
- **Plausible range:** the gap at current national rates alone (the lower end)
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Known biases:** Known biases of the headship gap: national householder rates are themselves held down by the national shortage, so the current-rate (lower) end likely understates; places differ for reasons other than shortage, with more multigenerational and immigrant households (which can overstate the gap), college students in dormitories and military areas whose people live in group quarters (which count in population but form no household); the earlier census rates reflect an older age mix within each band.
- **Turbocharger:** not needed. No input: Not assessed: the household-formation measure failed its registered sanity check (26 of 92 low-vacancy counties showed shortage; the bar was 50%). Why: household formation in tight rental counties is not below the national rate (it is at or above it in 56% of the comparable development counties), so the measure cannot see county-level shortage (diagnosis: validation/lenses/market_d_diagnosis.json). The check stays not assessed through model-freeze-3.

### Homes short of a healthy vacancy (cross-check) (`market.vacancy_gap`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Option A beside D (D-246): homes needed to bring vacancy for rent or sale up to the model's healthy vacancy (assumptions/scenarios.yaml demand_healthy_vacancy), as a share of all homes.
- **Inputs:** `market_stock:/counties/*/gap_a`, `market_stock:/counties/*/housing_units`
- **Thresholds:** not colored (context only)
  - green: Shown for context, not colored.
  - yellow: Shown for context, not colored.
  - red: Shown for context, not colored.
- **Source (model assumption):** assumptions/scenarios.yaml demand_healthy_vacancy; ACS 2020–2024 vacancy status (US Census Bureau). *Verification:* Not applicable.
- **Evidence grade:** derived
- **Plausible range:** not colored
- **Turbocharger:** not needed. No input: A county without stock measures: no input.

### Long-range surplus (2030s) (`market.long_range`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Whether the model flags the county as likely to tip into surplus in the 2030s (silver-tsunami timing).
- **Inputs:** `run:/long_range_context/counties/*/[scenario]/likely_tips_into_surplus_2030s`
- **Thresholds:** green: false; yellow: true; red: none
  - green: No likely surplus in the 2030s.
  - yellow: Likely tips into surplus in the 2030s (outside the five-year horizon; context).
  - red: Not used: long-range context never sets red.
- **Source (model assumption):** The model's E-094 flag rule (assumptions/reporting/long_range.yaml). *Verification:* Same flag the model reports.
- **Evidence grade:** judgment
- **Plausible range:** not colored
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

### Homes that would be built anyway (`market.substitution`)

- **Review:** proposed
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Homes current law already produces ÷ (those homes + the result's added homes), where the run publishes them (ADU scenarios).
- **Inputs:** `run:/scenarios/*/current_law_alone_five_year/p50`, `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`, `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 25%, red > 50%
  - green: Under a quarter would be built anyway.
  - yellow: 25–50%.
  - red: Half or more would be built anyway.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 15%–35%; red 40%–60%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** needed; meanwhile current_law_alone_five_year where the run publishes it (ADU scenarios); other results not assessed until the turbocharger reports substitution.

### Rent and value effects (`market.price_effect`)

- **Review:** proposed
- **Applies to:** state, scenario, lever, bill (computed for the result)
- **Formula:** The model's indirect, literature-based rent and value change for the scenario, where estimated.
- **Inputs:** `run:/rent_price_effects/scenarios/*/status`
- **Thresholds:** not colored (context only)
  - green: Not colored.
  - yellow: Not colored.
  - red: Not colored: shown for context; a lower rent is a gain for renters and a cost for owners, so no color is neutral.
- **Source (judgment):** Labeled judgment (neutrality, LENSES-MOTOR-BUILD.md §5). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** not colored
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed. No input: Scenarios the model marks not estimated.

## 4. Money: Can it be funded?

### Loan type (`money.loan_type`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Homes per project of the product: 1–4 homes, a residential mortgage; 5 or more, a commercial (multifamily) loan.
- **Inputs:** `run:/scenarios/*/scenario`, `turbo:(not adopted)`
- **Thresholds:** green: residential 1-4; yellow: commercial 5+; red: none
  - green: Residential mortgage (1–4 homes).
  - yellow: Commercial loan (5 or more homes): shorter terms, income-based underwriting.
  - red: Not used.
- **Source (judgment):** Labeled judgment. The 1–4 / 5+ split is the usual residential / multifamily line; no underwriting guide is cited yet. *Verification:* None yet.
- **Evidence grade:** judgment
- **Plausible range:** commercial shown green for institutional builders
- **Carried by:** full run files and the state extracts (docs/generated/runs/pa.json, nh.json)
- **Turbocharger:** needed; meanwhile The model's prototype for the scenario (ADU: 1 home; missing middle: up to 4 per lot; mid-rise: 5+).

### Debt-service coverage at current rates (`money.dscr`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** DSCR = NOI ÷ annual debt service. NOI = 12 × monthly rent × (1 − opex_share). Debt service = loan × the annual payment factor at rate = 10-year Treasury + lender_spread over amortization_years. Loan = the lower of (1 − equity_share) × cost (cost floor per home) and max_ltv × value (market value of a new home).
- **Inputs:** `run:/rent_price_effects/context/rent_cross_check/counties/*/acs_median_gross_rent_usd`, `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`, `run:/treasury_10y_used/pct`, `turbo:(not adopted)`
- **Thresholds:** higher is better; green ≥ 1.25, red < 1.15 ratio
  - green: Income covers the payment 1.25 times or more (the agency conventional minimum).
  - yellow: 1.15–1.25: only the most lenient published minimum (FHA) is met.
  - red: Under 1.15: below every published lender minimum found.
- **Source (lending convention):** Red line = the most lenient published minimum found (Paul's ruling, 2026-10-20): HUD Mortgagee Letter 2025-03 (January 8, 2025) sets FHA 221(d)(4) market-rate new construction at 1.15 (previously 1.176), in its table row headed, quoted: "Market Rate (or LIHTC w/o Rent Advantage)", https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf (read 2026-10-20). Green line = the agency conventional minimum, which the federal banking agencies' credit risk retention rule sets as a debt coverage ratio of 1.25 or more for a qualifying multifamily property loan (five or more units), 12 CFR 43.17, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-sec43-17.xml (read 2026-10-21). Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 1.25; that figure is stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md). *Verification:* Pages read through the source guard and matched by pattern: validation/citation_checks.json (pipeline/citation_check.py). Fannie Mae's pages are not used: its terms bar programmatic extraction and AI use. Freddie Mac is stated in our own words, not quoted, and never fetched by script (D-250).
- **Evidence grade:** sourced
- **Plausible range:** green 1.15–1.25; red 1.15–1.25
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Guide check:** `cfr_12_43_17_multifamily_dscr`, `cfr_12_34_appA_supervisory_ltv`, `hud_ml_2025_03_market_rate` in validation/citation_checks.json
- **Turbocharger:** needed; meanwhile County median gross rent of all rentals (ACS) and the cost floor of a new single-family home: both describe the county, not the product's prototype. New homes usually rent above the all-rentals median, so the interim DSCR is likely low. The turbocharger will supply the prototype's own rent, cost and loan. (shown as "interim, likely understated", no color)

### Loan needed against appraised value (`money.ltv`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Loan-to-value needed = cost floor per home × (1 − equity_share) ÷ market value of a new home (the appraisal); above the lender's limit, the appraisal does not support the loan the cost needs.
- **Inputs:** `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`, `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 75%, red > 80%
  - green: The appraisal supports the loan (75% or less).
  - yellow: 75–80%: more equity needed.
  - red: Over 80%: cost runs ahead of value (thin comps or a value gap).
- **Source (lending convention):** Red line = the supervisory maximum for construction lending on multifamily property, 80% of value: the federal banking agencies' real estate lending guidelines, 12 CFR Part 34, Subpart D, Appendix A, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-part34-subpartD-appA.xml (read 2026-10-21); the same table gives 85% for improved property, and the credit risk retention rule's own limit for qualifying commercial real estate loans is 65% (12 CFR 43.17), a different test. Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 80%; that figure is stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md). FHA's market-rate 221(d)(4) limit is higher, 87% of cost (HUD Mortgagee Letter 2025-03, https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf, read 2026-10-20). The green line is max_ltv (judgment, below the maximums). *Verification:* Pages read through the source guard and matched by pattern: validation/citation_checks.json (pipeline/citation_check.py). Fannie Mae's pages are not used: its terms bar programmatic extraction and AI use. Freddie Mac is stated in our own words, not quoted, and never fetched by script (D-250).
- **Evidence grade:** derived
- **Plausible range:** green 70%–80%; red 80%–90%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Guide check:** `cfr_12_43_17_multifamily_dscr`, `cfr_12_34_appA_supervisory_ltv`, `hud_ml_2025_03_market_rate` in validation/citation_checks.json
- **Tied to:** the green line equals parameter `max_ltv`; a test fails if they differ
- **Turbocharger:** needed; meanwhile The county's new single-family cost floor and new-home value. A whole new single-family home costs more per home than the small homes most blocks add, so the interim loan needed is likely high and feasibility likely understated; the turbocharger will supply the product's own. (shown as "interim, likely understated", no color)

### Appraisal risk from thin comparable sales (`money.thin_comps`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** scenario, lever, bill (computed per county, rolled up)
- **Formula:** Number of recent sales of the same building type nearby; fewer than a lender's minimum raises appraisal risk.
- **Inputs:** `turbo:(not adopted)`
- **Thresholds:** not assessed (no published input yet)
  - green: Not assessed.
  - yellow: Not assessed.
  - red: Not assessed: no published input yet.
- **Source (judgment):** Labeled judgment; threshold to be set with its input. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** set with the input
- **Required from the turbocharger:** before the next model freeze (model-freeze-3 or later; freeze-2 is superseded), Paul's ruling 5
- **Turbocharger:** needed; meanwhile not assessed. No input: No open sales-by-building-type source; not assessed until the turbocharger or a vetted source supplies it.

### Can a local buyer finance it (`money.buyer_affordability`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Affordable price for a new-home buyer (the model's, at a 28% front-end ratio) ÷ market value of a new home.
- **Inputs:** `run:/value_gap/counties/*/affordable_price_new_home_buyer/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`
- **Thresholds:** higher is better; green ≥ 1, red < 0.9 ratio
  - green: Local new-home buyers can finance the price.
  - yellow: Within 10%.
  - red: The price is more than 10% above what they can finance.
- **Source (judgment):** Labeled judgment; the affordable price is the model's (assumptions/value_gap.yaml vg_front_end_dti: conventional 28%, HUD 30%, FHA 31%). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.95–1.05; red 0.85–0.95
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

### Subsidy layers available (`money.subsidy_layers`)

- **Review:** proposed
- **Applies to:** state, scenario, lever, bill (computed for the result)
- **Formula:** Levers in the library whose mechanisms include M3 (value and subsidy), with their modeling status.
- **Inputs:** `lever_library:/*/mechanisms/*/mechanism`
- **Thresholds:** not colored (context only)
  - green: Not colored.
  - yellow: Not colored.
  - red: Not colored: a list of options, never a recommendation.
- **Source (judgment):** Labeled judgment (neutrality, LENSES-MOTOR-BUILD.md §5). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** not colored
- **Turbocharger:** not needed

## 5. Builder: Is this the best option for the lot, and is it worth the effort?

### Return against the hurdle rate (`builder.margin`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Margin (percentage points) = 100 × yield on cost − (10-year Treasury in percent + required_return_premium), where yield on cost = NOI (as in money.dscr) ÷ cost floor per home.
- **Inputs:** `run:/rent_price_effects/context/rent_cross_check/counties/*/acs_median_gross_rent_usd`, `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/treasury_10y_used/pct`, `turbo:(not adopted)`
- **Thresholds:** higher is better; green ≥ 1, red < 0 percentage points
  - green: Clears the hurdle by a point or more.
  - yellow: Clears it by under a point.
  - red: Below the hurdle rate.
- **Source (judgment):** Labeled judgment (the margin above the hurdle). The hurdle itself is the model's (parameter required_return_premium). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.5–1.5; red -0.5–0.5
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** needed; meanwhile County rent and single-family cost floor (likely low, as in money.dscr); the turbocharger will supply the product's own yield. (shown as "interim, likely understated", no color)

### Cost against value (`builder.value_gap`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** The model's value gap per home (cost floor − value ceiling), p50, as a share of the market value of a new home.
- **Inputs:** `run:/value_gap/counties/*/gap_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`
- **Thresholds:** lower is better; green ≤ 0%, red > 5%
  - green: Value covers cost.
  - yellow: Cost exceeds value by under 5%.
  - red: Cost exceeds value by 5% or more.
- **Source (judgment):** Labeled judgment; the gap is the model's (D-061). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green -5%–2%; red 3%–10%
- **Carried by:** full run files only (not the docs/generated/runs extracts)
- **Turbocharger:** not needed

### Against a single-family house on the same lot (`builder.vs_single_family`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** scenario, lever, bill (computed per county, rolled up)
- **Formula:** Once the turbocharger is adopted: compare the options on the same lot (single-family, the product, a larger building, doing nothing) by risk-adjusted return.
- **Inputs:** `turbo:(not adopted)`
- **Thresholds:** not assessed (no published input yet)
  - green: When assessed: the product pays best.
  - yellow: When assessed: no option pays.
  - red: When assessed: a single-family house earns more on these lots.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** no option pays shown red
- **Required from the turbocharger:** before the next model freeze (model-freeze-3 or later; freeze-2 is superseded), Paul's ruling 5
- **Turbocharger:** needed; meanwhile not assessed. No input: Not assessed until the turbocharger: the run's interim data (value gap, cost floor) describe single-family homes only, so a comparison built from them would compare single-family with itself.

### Time to approval (`builder.approval_time`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** bill, scenario, lever (computed for the result)
- **Formula:** Months from a complete application to approval for the product.
- **Inputs:** `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 3.7, red > 8.4 months
  - green: 3.7 months or less (the average in lightly regulated places).
  - yellow: 3.7–8.4 months.
  - red: Over 8.4 months (the average in highly regulated places).
- **Source (literature):** Gyourko, J., Hartley, J.S. and Krimmel, J. (2021), The local residential land use regulatory environment across U.S. housing markets: Evidence from a new Wharton index, Journal of Urban Economics 124:103337 (average approval times by regulation level, 2018 survey). *Verification:* Cited by the model for vg_approval_months_sf (assumptions/value_gap.yaml); summary numbers read for D-061.
- **Evidence grade:** derived
- **Plausible range:** green 3–5; red 8–12
- **Turbocharger:** needed; meanwhile not assessed. No input: No published field gives approval months: the run uses vg_approval_months_sf inside its cost floor but does not publish months by county, and the law package records a deadline's status, not its length. Not assessed until the turbocharger (or the run) publishes them; the bill's deadline is covered meanwhile by rules.decision_deadline.

### Building-code cost jump (`builder.code_cost_jump`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Whether the product leaves the residential code (detached one- and two-family homes and townhouses, at any count) for the commercial building code (three or more homes in one building).
- **Inputs:** `run:/scenarios/*/scenario`, `turbo:(not adopted)`
- **Thresholds:** green: residential code; yellow: commercial code; red: none
  - green: Built under the residential code.
  - yellow: Three or more homes in one building, other than townhouses: commercial code (sprinklers, accessibility, design by a licensed professional).
  - red: Not used.
- **Source (published standard):** International Code Council, International Residential Code (2021), Section R101.2 (scope: detached one- and two-family dwellings and townhouses). *Verification:* Standard in force in most states; section to be checked against the ICC public-access text before V3.
- **Evidence grade:** derived
- **Plausible range:** commercial code shown red where the model's building-code limit applies (packages/law model-limits)
- **Carried by:** full run files and the state extracts (docs/generated/runs/pa.json, nh.json)
- **Turbocharger:** needed; meanwhile The model's prototype for the scenario.

### Builder and labor capacity (`builder.capacity`)

- **Review:** signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation
- **Applies to:** state, scenario, lever, bill (computed for the result)
- **Formula:** Added homes per year (the result's five-year increment ÷ 5) ÷ the state's recent annual pace of permits.
- **Inputs:** `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`, `run:/baseline/recent_annual_mean`
- **Thresholds:** lower is better; green ≤ 10%, red > 25%
  - green: Adds 10% or less to the recent pace.
  - yellow: 10–25%.
  - red: More than 25%: builders and trades would need to grow.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 5%–15%; red 20%–40%
- **Carried by:** full run files and the state extracts (docs/generated/runs/pa.json, nh.json)
- **Turbocharger:** not needed

## Parameters

Values the formulas need that are not thresholds. Where the model already has the value, the lens uses the same assumption so the two agree.

| Parameter | Value | Plausible range | Source | Grade | Review |
| --- | --- | --- | --- | --- | --- |
| Vacancy and operating costs as a share of gross rent (`opex_share`) | 0.32 (= the model's `opex_vacancy_share`) | 0.25–0.4 | assumptions/scenarios.yaml opex_vacancy_share (modeling judgment) *Verification:* The value of the model's opex_vacancy_share; a test ties the two. | judgment | proposed |
| Return a small builder needs above the 10-year Treasury (percentage points) (`required_return_premium`) | 3.5 (= the model's `risk_premium_small_builder` × 100) | 3–4 | assumptions/scenarios.yaml risk_premium_small_builder; evidence table K9 (docs/EVIDENCE-BASE.md): Duca, J.V. and Ling, D.C. (2020), The Other (Commercial) Real Estate Boom and Bust: The Effects of Risk Premia and Regulatory Capital Arbitrage, Journal of Banking and Finance 112:105317; Jordà, Ò., Knoll, K., Kuvshinov, D., Schularick, M. and Taylor, A.M. (2019), The Rate of Return on Everything, 1870–2015, Quarterly Journal of Economics 134(3):1225–1298. *Verification:* Both studies read in full for the K9 table (docs/EVIDENCE-BASE.md, verified: fulltext). | judgment | proposed |
| Permanent-loan rate minus the 10-year Treasury yield (percentage points) (`lender_spread`) | 2 | 1.5–3 | Labeled judgment. For scale only: the model's 30-year mortgage spread over the 10-year Treasury is 1.8 points (assumptions/value_gap.yaml vg_mortgage_spread_over_10y, derived from Freddie Mac's survey series, stated in our own words and never fetched by script, with Federal Reserve H.15, 2000–2026; D-250: no allowed second source, see docs/LENSES-THRESHOLDS.md); loans on small rentals usually price above owner-occupied mortgages. *Verification:* The mortgage spread is the model's derived value; no lender rate sheet is cited. | judgment | signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation |
| Loan amortization period (years) (`amortization_years`) | 30 | 25–30 | Labeled judgment: 30 years for 1–4 unit loans; 25–30 for 5+ unit loans. *Verification:* No underwriting guide is cited yet. | judgment | signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation |
| Builder's cash equity as a share of total cost (`equity_share`) | 0.25 | 0.1–0.3 | Labeled judgment; centered at 25% by Paul's ruling 2 (2026-10-20). *Verification:* Not applicable. | judgment | signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation |
| Largest loan a lender makes as a share of appraised value (`max_ltv`) | 0.75 | 0.65–0.8 | Labeled judgment, below the agency maximums: the supervisory limit for multifamily construction loans is 80% (12 CFR Part 34, Subpart D, Appendix A, https://www.govinfo.gov/content/pkg/CFR-2025-title12-vol1/xml/CFR-2025-title12-vol1-part34-subpartD-appA.xml, read 2026-10-21); Freddie Mac Multifamily's Optigo Conventional Forwards snapshot (09/25) gives the same 80%, stated in our own words, not quoted, and never fetched by script (D-250), https://mf.freddiemac.com/docs/product/conventional_forwards.pdf (figure first read 2026-10-20, before the ruling; see docs/DISCLOSURES.md); HUD Mortgagee Letter 2025-03, market-rate 221(d)(4) new construction maximum loan-to-cost 87%, https://www.hud.gov/sites/dfiles/OCHCO/documents/2025-03hsgml.pdf (read 2026-10-20). *Verification:* Pages read through the source guard and matched by pattern: validation/citation_checks.json (pipeline/citation_check.py). Fannie Mae's pages are not used: its terms bar programmatic extraction and AI use. Freddie Mac is stated in our own words, not quoted, and never fetched by script (D-250). | judgment | signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation |

## Roll-up

A county-level check on a state, district or bill result: each county's color is weighted by the homes the result adds there; the check shows the color holding the largest share of those homes, with the three shares listed. A scenario's per-county five_year_total is the homes it adds there (the counties sum to the scenario's increment); a district takes its rows of district_increments. Inputs: `run:/scenarios/*/counties/*/five_year_total/p50`, `run:/district_increments/lower/*/homes_added_five_year/[scenario]/homes_added_five_year/p50`, `run:/district_increments/upper/*/homes_added_five_year/[scenario]/homes_added_five_year/p50`. The result is also marked mixed, with the green, yellow and red shares, whenever red counties hold 10% or more of its homes (ruling 3). Alternatives for the sensitivity report: Worst color in any county holding at least 10% of the homes; or the median county. Review: signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation.
