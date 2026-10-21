# Five Lenses threshold register

*Generated from packages/lenses/thresholds.yaml (lenses-thresholds-v1, D-237, as of 2026-10-20) by `node packages/lenses/src/cli.ts thresholds-md`; edit the YAML, not this page. Status: proposed. A register only: no lens is computed yet (LENSES-MOTOR-BUILD.md step V3).*

Each check the five lenses will compute (Rules, Site, Market, Money, Builder) is listed with its formula over named published fields, its green / yellow / red thresholds, the source of each threshold, its evidence grade, and the plausible range the sensitivity report will move it across. A threshold changes only through a logged decision with its source, never to make a case look better.

## For Paul's review

12 builder and lender thresholds, 4 lending parameters and the roll-up rule are set by judgment and marked **proposed, awaiting Paul**. Nothing below is final until you rule on them.

| Check | Threshold | Plausible range | Source |
| --- | --- | --- | --- |
| Market: Share of added homes the market absorbs (`market.absorption`) | higher is better; green ≥ 0.92, red < 0.85 share | green 0.9–0.95; red 0.8–0.88 | Red line: assumptions/value_gap.yaml vg_weak_demand_absorption (0.85, modeling judgment). Green line: labeled judgment. |
| Money: Loan type (`money.loan_type`) | green: residential 1-4; yellow: commercial 5+; red: none | commercial shown green for institutional builders | Labeled judgment. The 1–4 / 5+ split is the usual residential / multifamily line; no underwriting guide is cited yet. |
| Money: Debt-service coverage at current rates (`money.dscr`) | higher is better; green ≥ 1.25, red < 1.1 ratio | green 1.2–1.35; red 1–1.2 | Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency multifamily and bank minimum coverage ratios. |
| Money: Loan needed against appraised value (`money.ltv`) | lower is better; green ≤ 0.75, red > 0.8 ratio | green 0.7–0.8; red 0.8–0.9 | Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency and bank maximum loan-to-value limits. |
| Money: Appraisal risk from thin comparable sales (`money.thin_comps`) | not assessed (no published input yet) | set with the input | Labeled judgment; threshold to be set with its input. |
| Money: Can a local buyer finance it (`money.buyer_affordability`) | higher is better; green ≥ 1, red < 0.9 ratio | green 0.95–1.05; red 0.85–0.95 | Labeled judgment; the affordable price is the model's (assumptions/value_gap.yaml vg_front_end_dti: conventional 28%, HUD 30%, FHA 31%). |
| Builder: Return against the hurdle rate (`builder.margin`) | higher is better; green ≥ 1, red < 0 percentage points | green 0.5–1.5; red -0.5–0.5 | Labeled judgment (the margin above the hurdle). The hurdle itself is the model's (parameter required_return_premium). |
| Builder: Cost against value (`builder.value_gap`) | lower is better; green ≤ 0, red > 0.05 share of value | green -0.05–0.02; red 0.03–0.1 | Labeled judgment; the gap is the model's (D-061). |
| Builder: Against a single-family house on the same lot (`builder.vs_single_family`) | green: the product pays; yellow: neither pays; red: single-family pays and the product does not | neither pays shown red | Labeled judgment. |
| Builder: Time to approval (`builder.approval_time`) | lower is better; green ≤ 3.7, red > 8.4 months | green 3–5; red 8–12 | Gyourko, J., Hartley, J.S. and Krimmel, J. (2021), The local residential land use regulatory environment across U.S. housing markets: Evidence from a new Wharton index, Journal of Urban Economics 124:103337 (average approval times by regulation level, 2018 survey). |
| Builder: Building-code cost jump (`builder.code_cost_jump`) | green: residential code; yellow: commercial code; red: none | commercial code shown red where the model's building-code limit applies (packages/law model-limits) | International Code Council, International Residential Code (2021), Section R101.2 (scope: detached one- and two-family dwellings and townhouses). |
| Builder: Builder and labor capacity (`builder.capacity`) | lower is better; green ≤ 0.1, red > 0.25 ratio to recent pace | green 0.05–0.15; red 0.2–0.4 | Labeled judgment. |
| Parameter: Permanent-loan rate minus the 10-year Treasury yield (percentage points) (`lender_spread`) | 2 | 1.5–3 | Labeled judgment. For scale only: the model's 30-year mortgage spread over the 10-year Treasury is 1.8 points (assumptions/value_gap.yaml vg_mortgage_spread_over_10y, Freddie Mac PMMS and Federal Reserve H.15, 2000–2026); loans on small rentals usually price above owner-occupied mortgages. |
| Parameter: Loan amortization period (years) (`amortization_years`) | 30 | 25–30 | Labeled judgment: 30 years for 1–4 unit loans; 25–30 for 5+ unit loans. |
| Parameter: Builder's cash equity as a share of total cost (`equity_share`) | 0.2 | 0.1–0.3 | Labeled judgment. |
| Parameter: Largest loan a lender makes as a share of appraised value (`max_ltv`) | 0.75 | 0.65–0.8 | Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency multifamily and bank construction-to-permanent loan limits. |
| Roll-up of county checks to a state, district or bill | A county-level check on a state, district or bill result: each county's color is weighted by the homes the result adds there (run:/scenarios/*/counties/*/five_year_total/p50; for a district, run:/district_increments); the check shows the color holding the largest share of those homes, with the three shares listed. | Worst color in any county holding at least 10% of the homes; or the median county. | Labeled judgment. |

## How to read it

- **Colors.** Each check returns green, yellow or red with a one-line reason; "not colored" checks are shown for context only; "not assessed" means no published input exists yet. A lens's status is the worst colored check that applies to the result. Bottleneck rules are V4.
- **No-inspection states.** For a no-inspection state (D-157: WA, NC, MI, MT) every lens shows pass or fail only: pass = green or yellow, fail = red. No value, reason with a number, or threshold position is shown until the rule is lifted.
- **Inputs.** An input is written doc:/path. "*" stands for every element of an array; "[scenario]" for the result's own scenario key (e.g. adu_benchmark), "[product]" for its building type (adu, middle or midrise, as the model's hazard block names them), "[bill]" for the bill's key in the law package's findings (e.g. HB 2186; a starter bill's findings sit under targets/*/findings, keyed by its name).
  - `run`: A model run file (schemas/run-file.schema.json): outputs/**/run_<fips>.json and the extracts in docs/generated/runs/.
  - `law_reach`: The law package's reach check (schemas/law-reach.schema.json): outputs/law/reach/reach.json, outputs/law/reach/<state>/reach.json.
  - `law_loopholes`: The law package's loophole findings (schemas/law-loopholes.schema.json): outputs/law/loopholes/loopholes.json, outputs/law/loopholes/<state>/loopholes.json.
  - `law_durability`: The law package's durability comparison (schemas/law-durability.schema.json): docs/generated/runs/pa_durability.json.
  - `lever_library`: The lever library (levers/*.yaml, schema levers/schema/lever.schema.json): read for listing options only, never for a number.
  - `turbo`: The developer-choice layer (turbocharger): not adopted yet; no schema. Checks that need it say what they use meanwhile (interim basis).
- **Source types.** `published_standard`: A code, statute or agency standard, cited by section. `lending_convention`: A lender or agency underwriting rule, cited by document and section. `literature`: A published study, cited in full (authors, year, title, journal, volume, pages); verified to exist; cited, never copied. `model_assumption`: The same value the model already uses (assumptions/*.yaml), so the lens and the model agree; its own source and grade carry over. `judgment`: Labeled judgment: no cited source sets the value.
- **Evidence grades.** `sourced`: The threshold is a value a cited source states. `derived`: Computed from cited sources. `judgment`: Set by judgment; the plausible range is what the sensitivity report moves it across.
- **Interim basis.** A check marked "needs the turbocharger" uses the interim input named in its row until the developer-choice layer is adopted (V9), and says so on every result.

## Checks that need the turbocharger

| Check | Meanwhile |
| --- | --- |
| Site: Teardown required (`site.teardown`) | The product implied by the scenario key (the model's prototypes); the turbocharger will report teardowns per lot choice. |
| Market: Homes that would be built anyway (`market.substitution`) | current_law_alone_five_year where the run publishes it (ADU scenarios); other results not assessed until the turbocharger reports substitution. |
| Money: Loan type (`money.loan_type`) | The model's prototype for the scenario (ADU: 1 home; missing middle: up to 4 per lot; mid-rise: 5+). |
| Money: Debt-service coverage at current rates (`money.dscr`) | County median gross rent of all rentals (ACS) and the cost floor of a new single-family home: both describe the county, not the product's prototype. New homes usually rent above the all-rentals median, so the interim DSCR is likely low. The turbocharger will supply the prototype's own rent, cost and loan. |
| Money: Loan needed against appraised value (`money.ltv`) | The county's new single-family cost floor and new-home value; the turbocharger will supply the product's own. |
| Money: Appraisal risk from thin comparable sales (`money.thin_comps`) | No open sales-by-building-type source; not assessed until the turbocharger or a vetted source supplies it. |
| Builder: Return against the hurdle rate (`builder.margin`) | County rent and single-family cost floor (likely low, as in money.dscr); the turbocharger will supply the product's own yield. |
| Builder: Against a single-family house on the same lot (`builder.vs_single_family`) | The single-family value gap from the run against builder.margin; interim basis. |
| Builder: Time to approval (`builder.approval_time`) | The bill's clock only; the run does not publish approval months by county. |
| Builder: Building-code cost jump (`builder.code_cost_jump`) | The model's prototype for the scenario. |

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
- **Applies to:** bill, lever (computed for the result)
- **Formula:** Share of the state's homes in places the bill does not reach (rows with covered = n) or reaches only on a reading that is a question for counsel (rows with a counsel caveat and no ruling); the places come from the law package's rows and the homes from the run's excluded places.
- **Inputs:** `law_reach:/results/*/reach/rows/*/covered`, `law_reach:/results/*/reach/rows/*/confidence`, `run:/excluded_places`
- **Thresholds:** lower is better; green ≤ 0, red > 0.25 share of the state's homes
  - green: Reaches every class of local government.
  - yellow: Leaves out, or may leave out, places holding under 25% of the state's homes.
  - red: Leaves out, or may leave out, places holding 25% or more of the state's homes.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0–0.02; red 0.15–0.35
- **Turbocharger:** not needed. No input: A state with no law-package reach output: limited.

### Open loopholes and homes at stake (`rules.open_loopholes`)

- **Review:** proposed
- **Applies to:** bill (computed for the result)
- **Formula:** Homes at stake = the sum of the law package's estimates for the bill's open loopholes (p50), divided by the bill's added homes (p50); open and partly open categories are counted.
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`, `law_loopholes:/estimates/*/p50`, `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`
- **Thresholds:** lower is better; green ≤ 0, red > 0.1 share of the bill's added homes
  - green: No open or partly open loophole.
  - yellow: Loopholes remain open, with homes at stake under 10% of the bill's added homes or not estimated.
  - red: Open loopholes put 10% or more of the bill's added homes at stake.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0–0; red 0.05–0.2
- **Turbocharger:** not needed. No input: Loopholes without an estimate count toward yellow only; the reason says they are not estimated.

### Parking required per home (`rules.parking`)

- **Review:** proposed
- **Applies to:** state, county, scenario, lever, bill (computed for the result)
- **Formula:** Spaces required per added home under the rules being modeled (parking scenario); for a bill, its parking loophole status.
- **Inputs:** `run:/scenarios/*/spaces_required_per_home/p50`, `law_loopholes:/findings/[bill]/*/status`
- **Thresholds:** lower is better; green ≤ 0.5, red > 1 spaces per home
  - green: Half a space per home or less (bill: parking loophole closed).
  - yellow: More than half and up to one space per home (bill: partly open).
  - red: More than one space per home (bill: open).
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.25–0.75; red 1–1.5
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
- **Thresholds:** lower is better; green ≤ 0.02, red > 0.05 share of hard cost
  - green: Under 2% of hard cost.
  - yellow: 2–5%.
  - red: 5% or more.
- **Source (judgment):** Labeled judgment; the add-ons are the model's (assumptions/hazards.yaml). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.01–0.03; red 0.04–0.08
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
- **Turbocharger:** not needed

## 3. Market: Is there demand, at what price or rent?

### Share of added homes the market absorbs (`market.absorption`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** The model's demand absorption (share of added homes absorbed within five years), p50.
- **Inputs:** `run:/demand_absorption/counties/*/absorption/p50`
- **Thresholds:** higher is better; green ≥ 0.92, red < 0.85 share
  - green: 92% or more absorbed.
  - yellow: 85–92%.
  - red: Under 85%: demand, not rules, limits building.
- **Source (model assumption):** Red line: assumptions/value_gap.yaml vg_weak_demand_absorption (0.85, modeling judgment). Green line: labeled judgment. *Verification:* Same value as the model's binding-constraint rule.
- **Evidence grade:** judgment
- **Plausible range:** green 0.9–0.95; red 0.8–0.88
- **Turbocharger:** not needed

### Homes already empty and available (`market.vacancy`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Available vacancy (homes for rent or sale ÷ occupied plus available homes) against the balanced-market rate.
- **Inputs:** `run:/demand_absorption/counties/*/available_vacancy`
- **Thresholds:** lower is better; green ≤ 0.04, red > 0.06 share
  - green: At or below 4% (balanced or tight).
  - yellow: 4–6%.
  - red: Above 6%: homes already sit empty.
- **Source (model assumption):** Green line: assumptions/scenarios.yaml demand_healthy_vacancy (0.04, modeling judgment). Context (rental homes only, evidence table K8): Gabriel, S.A. and Nothaft, F.E. (2001), Rental Housing Markets, the Incidence and Duration of Vacancy, and the Natural Vacancy Rate, Journal of Urban Economics 49(1):121–149; Rosen, K.T. and Smith, L.B. (1983), The Price-Adjustment Process for Rental Housing and the Natural Vacancy Rate, American Economic Review 73(4):779–786. Red line: labeled judgment. *Verification:* K8 table (docs/EVIDENCE-BASE.md): Gabriel and Nothaft read in full; Rosen and Smith through a secondary source.
- **Evidence grade:** judgment
- **Plausible range:** green 0.03–0.05; red 0.05–0.08
- **Turbocharger:** not needed

### Homes against households, 2027–2031 (`market.five_year_balance`)

- **Review:** proposed
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Probability that homes reaching the market meet or exceed household growth by 2031 with the result's added homes (the model's long-range block).
- **Inputs:** `run:/long_range_context/counties/*/[scenario]/p_surplus_by_year/2031`
- **Thresholds:** lower is better; green ≤ 0.333, red > 0.667 probability
  - green: A shortage likely remains (surplus probability under 1 in 3).
  - yellow: Either way.
  - red: A surplus is likely (2 in 3 or more).
- **Source (model assumption):** Red line: assumptions/reporting/long_range.yaml lr_surplus_probability_threshold (0.667, registered before any run, E-094). Green line: its mirror, labeled judgment. *Verification:* Same value as the model's surplus flag.
- **Evidence grade:** judgment
- **Plausible range:** green 0.25–0.4; red 0.6–0.75
- **Turbocharger:** not needed. No input: A run extract without the long-range block: not assessed.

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
- **Turbocharger:** not needed

### Homes that would be built anyway (`market.substitution`)

- **Review:** proposed
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Homes current law already produces ÷ (those homes + the result's added homes), where the run publishes them (ADU scenarios).
- **Inputs:** `run:/scenarios/*/current_law_alone_five_year/p50`, `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`, `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 0.25, red > 0.5 share
  - green: Under a quarter would be built anyway.
  - yellow: 25–50%.
  - red: Half or more would be built anyway.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.15–0.35; red 0.4–0.6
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
- **Turbocharger:** not needed. No input: Scenarios the model marks not estimated.

## 4. Money: Can it be funded?

### Loan type (`money.loan_type`)

- **Review:** **proposed, awaiting Paul**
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
- **Turbocharger:** needed; meanwhile The model's prototype for the scenario (ADU: 1 home; missing middle: up to 4 per lot; mid-rise: 5+).

### Debt-service coverage at current rates (`money.dscr`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** DSCR = NOI ÷ annual debt service. NOI = 12 × monthly rent × (1 − opex_share). Debt service = loan × the annual payment factor at rate = 10-year Treasury + lender_spread over amortization_years. Loan = the lower of (1 − equity_share) × cost (cost floor per home) and max_ltv × value (market value of a new home).
- **Inputs:** `run:/rent_price_effects/context/rent_cross_check/counties/*/acs_median_gross_rent_usd`, `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`, `run:/treasury_10y_used/pct`, `turbo:(not adopted)`
- **Thresholds:** higher is better; green ≥ 1.25, red < 1.1 ratio
  - green: Income covers the payment 1.25 times or more.
  - yellow: 1.10–1.25.
  - red: Under 1.10: rent does not cover the loan at current rates.
- **Source (judgment):** Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency multifamily and bank minimum coverage ratios. *Verification:* None yet.
- **Evidence grade:** judgment
- **Plausible range:** green 1.2–1.35; red 1–1.2
- **Turbocharger:** needed; meanwhile County median gross rent of all rentals (ACS) and the cost floor of a new single-family home: both describe the county, not the product's prototype. New homes usually rent above the all-rentals median, so the interim DSCR is likely low. The turbocharger will supply the prototype's own rent, cost and loan.

### Loan needed against appraised value (`money.ltv`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Loan-to-value needed = cost floor per home × (1 − equity_share) ÷ market value of a new home (the appraisal); above the lender's limit, the appraisal does not support the loan the cost needs.
- **Inputs:** `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`, `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 0.75, red > 0.8 ratio
  - green: The appraisal supports the loan (75% or less).
  - yellow: 75–80%: more equity needed.
  - red: Over 80%: cost runs ahead of value (thin comps or a value gap).
- **Source (judgment):** Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency and bank maximum loan-to-value limits. *Verification:* None yet.
- **Evidence grade:** judgment
- **Plausible range:** green 0.7–0.8; red 0.8–0.9
- **Turbocharger:** needed; meanwhile The county's new single-family cost floor and new-home value; the turbocharger will supply the product's own.

### Appraisal risk from thin comparable sales (`money.thin_comps`)

- **Review:** **proposed, awaiting Paul**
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
- **Turbocharger:** needed; meanwhile not assessed. No input: No open sales-by-building-type source; not assessed until the turbocharger or a vetted source supplies it.

### Can a local buyer finance it (`money.buyer_affordability`)

- **Review:** **proposed, awaiting Paul**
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

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** Margin = yield on cost − (10-year Treasury + required_return_premium), where yield on cost = NOI (as in money.dscr) ÷ cost floor per home.
- **Inputs:** `run:/rent_price_effects/context/rent_cross_check/counties/*/acs_median_gross_rent_usd`, `run:/value_gap/counties/*/cost_floor_per_home/p50`, `run:/treasury_10y_used/pct`, `turbo:(not adopted)`
- **Thresholds:** higher is better; green ≥ 1, red < 0 percentage points
  - green: Clears the hurdle by a point or more.
  - yellow: Clears it by under a point.
  - red: Below the hurdle rate.
- **Source (judgment):** Labeled judgment (the margin above the hurdle). The hurdle itself is the model's (parameter required_return_premium). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.5–1.5; red -0.5–0.5
- **Turbocharger:** needed; meanwhile County rent and single-family cost floor (likely low, as in money.dscr); the turbocharger will supply the product's own yield.

### Cost against value (`builder.value_gap`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, district, scenario, lever, bill (computed per county, rolled up)
- **Formula:** The model's value gap per home (cost floor − value ceiling), p50, as a share of the market value of a new home.
- **Inputs:** `run:/value_gap/counties/*/gap_per_home/p50`, `run:/value_gap/counties/*/market_value_new_home/p50`
- **Thresholds:** lower is better; green ≤ 0, red > 0.05 share of value
  - green: Value covers cost.
  - yellow: Cost exceeds value by under 5%.
  - red: Cost exceeds value by 5% or more.
- **Source (judgment):** Labeled judgment; the gap is the model's (D-061). *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green -0.05–0.02; red 0.03–0.1
- **Turbocharger:** not needed

### Against a single-family house on the same lot (`builder.vs_single_family`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** scenario, lever, bill (computed per county, rolled up)
- **Formula:** Interim: red when a new single-family home's value gap is at most zero (it pays) while builder.margin is red; yellow when neither pays; green when builder.margin is not red. The turbocharger will compare the options on the same lot directly (single-family, the product, a larger building, doing nothing).
- **Inputs:** `run:/value_gap/counties/*/gap_per_home/p50`, `turbo:(not adopted)`
- **Thresholds:** green: the product pays; yellow: neither pays; red: single-family pays and the product does not
  - green: The product pays.
  - yellow: Neither pays.
  - red: A single-family house earns more on these lots.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** neither pays shown red
- **Turbocharger:** needed; meanwhile The single-family value gap from the run against builder.margin; interim basis.

### Time to approval (`builder.approval_time`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** bill, scenario, lever (computed for the result)
- **Formula:** Months from complete application to approval: the bill's deemed-approval clock where the law package finds one; otherwise not assessed.
- **Inputs:** `law_loopholes:/findings/[bill]/*/status`, `turbo:(not adopted)`
- **Thresholds:** lower is better; green ≤ 3.7, red > 8.4 months
  - green: 3.7 months or less (the average in lightly regulated places).
  - yellow: 3.7–8.4 months.
  - red: Over 8.4 months (the average in highly regulated places).
- **Source (literature):** Gyourko, J., Hartley, J.S. and Krimmel, J. (2021), The local residential land use regulatory environment across U.S. housing markets: Evidence from a new Wharton index, Journal of Urban Economics 124:103337 (average approval times by regulation level, 2018 survey). *Verification:* Cited by the model for vg_approval_months_sf (assumptions/value_gap.yaml); summary numbers read for D-061.
- **Evidence grade:** sourced
- **Plausible range:** green 3–5; red 8–12
- **Turbocharger:** needed; meanwhile The bill's clock only; the run does not publish approval months by county.. No input: Results with no clock: not assessed.

### Building-code cost jump (`builder.code_cost_jump`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** scenario, lever, bill (computed for the result)
- **Formula:** Whether the product leaves the residential code (detached one- and two-family homes and townhouses) for the commercial building code.
- **Inputs:** `run:/scenarios/*/scenario`, `turbo:(not adopted)`
- **Thresholds:** green: residential code; yellow: commercial code; red: none
  - green: Built under the residential code.
  - yellow: Three or more homes in one building: commercial code (sprinklers, accessibility, design by a licensed professional).
  - red: Not used.
- **Source (published standard):** International Code Council, International Residential Code (2021), Section R101.2 (scope: detached one- and two-family dwellings and townhouses). *Verification:* Standard in force in most states; section to be checked against the ICC public-access text before V3.
- **Evidence grade:** sourced
- **Plausible range:** commercial code shown red where the model's building-code limit applies (packages/law model-limits)
- **Turbocharger:** needed; meanwhile The model's prototype for the scenario.

### Builder and labor capacity (`builder.capacity`)

- **Review:** **proposed, awaiting Paul**
- **Applies to:** state, county, scenario, lever, bill (computed for the result)
- **Formula:** Added homes per year (five-year increment ÷ 5) ÷ the recent annual pace of permits.
- **Inputs:** `run:/scenarios/*/increment_vs_baseline/five_year_total/p50`, `run:/baseline/recent_annual_mean`
- **Thresholds:** lower is better; green ≤ 0.1, red > 0.25 ratio to recent pace
  - green: Adds 10% or less to the recent pace.
  - yellow: 10–25%.
  - red: More than 25%: builders and trades would need to grow.
- **Source (judgment):** Labeled judgment. *Verification:* Not applicable.
- **Evidence grade:** judgment
- **Plausible range:** green 0.05–0.15; red 0.2–0.4
- **Turbocharger:** not needed

## Parameters

Values the formulas need that are not thresholds. Where the model already has the value, the lens uses the same assumption so the two agree.

| Parameter | Value | Plausible range | Source | Grade | Review |
| --- | --- | --- | --- | --- | --- |
| Vacancy and operating costs as a share of gross rent (`opex_share`) | 0.32 | 0.25–0.4 | assumptions/scenarios.yaml opex_vacancy_share (modeling judgment) *Verification:* Same id and value as the model's assumption. | judgment | proposed |
| Return a small builder needs above the 10-year Treasury (percentage points) (`required_return_premium`) | 3.5 | 3–4 | assumptions/scenarios.yaml risk_premium_small_builder; evidence table K9 (docs/EVIDENCE-BASE.md): Duca, J.V. and Ling, D.C. (2020), The Other (Commercial) Real Estate Boom and Bust: The Effects of Risk Premia and Regulatory Capital Arbitrage, Journal of Banking and Finance 112:105317; Jordà, Ò., Knoll, K., Kuvshinov, D., Schularick, M. and Taylor, A.M. (2019), The Rate of Return on Everything, 1870–2015, Quarterly Journal of Economics 134(3):1225–1298. *Verification:* Both studies read in full for the K9 table (docs/EVIDENCE-BASE.md, verified: fulltext). | judgment | proposed |
| Permanent-loan rate minus the 10-year Treasury yield (percentage points) (`lender_spread`) | 2 | 1.5–3 | Labeled judgment. For scale only: the model's 30-year mortgage spread over the 10-year Treasury is 1.8 points (assumptions/value_gap.yaml vg_mortgage_spread_over_10y, Freddie Mac PMMS and Federal Reserve H.15, 2000–2026); loans on small rentals usually price above owner-occupied mortgages. *Verification:* The mortgage spread is the model's derived value; no lender rate sheet is cited. | judgment | **proposed, awaiting Paul** |
| Loan amortization period (years) (`amortization_years`) | 30 | 25–30 | Labeled judgment: 30 years for 1–4 unit loans; 25–30 for 5+ unit loans. *Verification:* No underwriting guide is cited yet. | judgment | **proposed, awaiting Paul** |
| Builder's cash equity as a share of total cost (`equity_share`) | 0.2 | 0.1–0.3 | Labeled judgment. *Verification:* None yet. | judgment | **proposed, awaiting Paul** |
| Largest loan a lender makes as a share of appraised value (`max_ltv`) | 0.75 | 0.65–0.8 | Labeled judgment. Candidate conventions for Paul to confirm (not yet verified, so not cited): agency multifamily and bank construction-to-permanent loan limits. *Verification:* None yet. | judgment | **proposed, awaiting Paul** |

## Roll-up

A county-level check on a state, district or bill result: each county's color is weighted by the homes the result adds there (run:/scenarios/*/counties/*/five_year_total/p50; for a district, run:/district_increments); the check shows the color holding the largest share of those homes, with the three shares listed. Alternatives for the sensitivity report: Worst color in any county holding at least 10% of the homes; or the median county. Review: **proposed, awaiting Paul**.
