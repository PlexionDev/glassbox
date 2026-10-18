# Model & Assumptions Overview

This is a required deliverable. It is the single most important document for the Transparency & Explainability criterion (30% of scoring). Write it so a policymaker with no technical background can understand what your tool does, what it assumes, and what it cannot tell them.

Replace every [bracketed prompt] with your content. Keep it concise; clarity beats length.

# Purpose and Scope

[What question does this tool answer, for whom, and over what geography? Which of the five benchmark scenarios does it address (at least three are required)? State plainly what is in scope and what is out of scope.]

# Core Assumptions and Their Rationale

[List the assumptions your model makes and why each is reasonable. Be explicit about behavioral, economic, and land-use assumptions. Where you chose a parameter value, say where it came from.]

**Literature vs Glassbox.** For the key parameters, every credible published estimate found, how they combine, and where Glassbox's range sits against them are shown in [EVIDENCE-BASE.md](EVIDENCE-BASE.md) (W1, D-106). Each key parameter in assumptions/*.yaml carries an `evidence_table` pointer to its table.

| Assumption | Value / choice | Rationale | Source |
| ---------- | -------------- | --------- | ------ |
| [e.g., share of eligible parcels that redevelop] | [value] | [why] | [citation] |

# Data Sources and Cleaning Steps

[Summarize the datasets you used and how you prepared them. Full provenance and licensing go in DATA_PROVENANCE.md; summarize here and link to it.]

# Methodological Approach

[Explain how the tool works: the equations, logic flows, or rules; how a scenario changes the inputs; and how outputs are produced. Diagrams or pseudocode are welcome. Someone should be able to follow the reasoning from input to output.]

# Limitations and Known Edge Cases

This section says what Glassbox does not estimate, where its method is simpler than the real world, and how each Pennsylvania bill compares with what the model runs. Each item names the record it rests on: a decision (D-), an experiment (E-), or an assumption (file:id). Items marked "[pending: …]" are being tested now; their results will be added when that work closes. How each Pennsylvania and New Hampshire headline compares with published state projections, and why they differ, is in docs/EXTERNAL-BENCHMARKS.md ("Glassbox vs published projections", D-108).

## What this tool does not estimate

Glassbox estimates how many **homes are permitted** over five years (2027–2031) under current rules and under each reform (D-019; net homes, D-061). Building permits leave out manufactured homes, so every run (except one as of a past date) also reports **manufactured homes placed (not in permit counts)** on its own line beside net homes, with a separate total that includes them; they are never added to permits or to "new permitted" (E-088, D-124; limit 28). It does not estimate:

- **Rents or prices, as a measured effect.** A separate reporting block gives an indirect, literature-based range for county and state rents and home values (see "Indirect rent and price effects" below and limit 27; E-081, D-117). It is not measured, and nothing is estimated for a street, a neighbourhood or a district.
- **Displacement** of current residents.
- **Who lives in the added homes**, by income or by whether they own or rent.
- **Neighborhood effects**, such as traffic, school enrollment or the look of a street.
- **Local fiscal effects**: fees a municipality forgoes, property-tax revenue, or the cost of water, sewer, road and school capacity. The fee scenario changes what a builder pays; it does not count what a municipality collects (D-021, D-054).
- **Effects outside the place where homes are built**, such as chains of moves that free up older homes elsewhere, or households moving between places.
- **Completions.** The outcome is permits. Some permitted homes are built late or never; the tool does not estimate how many or when.

More permits is not the same as more affordable homes. A reform that adds homes may or may not lower rents or prices for a given household, and the tool does not measure that. Supply alone is not an affordability policy: the tool counts homes only, and questions about who can afford them need other tools and other data.

## Known structural limits

Each numbered item below is a simplification in the current model, disclosed as a limit of this version. "Likely bias" says which way the estimate is likely to lean because of it: **over** (too high), **under** (too low), or **unknown**.

**Land and buildings**

1. **Undevelopable land is not removed.** Eligible lots come from parcel counts or from census counts of single-family homes, with a minimum lot size for room (D-042; assumptions/eligibility.yaml:lot_room_min_acres). No step removes lots that are steep, wet or under water. *Likely bias: over*, partly offset because uptake is scaled from reference places that have such land too.
2. **Land prices are held fixed after upzoning.** Land enters as a fixed share of cost or of home value (assumptions/scenarios.yaml:land_share_of_cost, mm_land_to_median_value). If land prices rise once more homes are allowed on a lot, some projects the model counts would no longer pay off. *Likely bias: over.*
3. **No cost step for 3–6 home buildings.** The cost per home for middle housing comes from one Portland range running from 40-unit apartment buildings to townhomes (assumptions/scenarios.yaml:mm_hard_cost_per_unit_portland). Extra building-code and construction costs that apply once a building holds three or more homes are not added as a separate step. *Likely bias: unknown*; the Portland range already reflects the building mix there.
4. **Homes per project do not depend on lot size.** Each middle-housing project adds 2–6 homes (central 4) whatever the lot's size (assumptions/scenarios.yaml:mm_units_per_project). *Likely bias: unknown*: over on small lots, under on large ones.
5. **No conversion or lot-split prototype.** Middle housing is modeled only as tearing down one house and building a new 2–6 home building (assumptions/scenarios.yaml:mm_units_per_project, mm_land_to_median_value). Converting an existing house into a duplex or splitting a lot, often cheaper paths, are not priced. *Likely bias: under.*

**How builders and markets respond**

6. **No reallocation from places that do not reform.** Added homes are counted where they are built. The model does not move building away from places outside a reform, such as the two cities SB 1346 does not reach, or neighboring states. Only homes that would have been built anyway in the same place are subtracted (assumptions/scenarios.yaml:adu_substitution_share, mm_substitution_share). *Likely bias: over* for the reforming area's net gain; *unknown* for the state total.
7. **The shape of the response is the same everywhere.** Each place's response depends on how its values compare with its costs, through the share of projects that pay off (D-021, D-025), but one spread of project returns is used for every place (assumptions/scenarios.yaml:yield_dispersion). The tool reports whether zoning, cost or demand is the binding limit in each county (D-061), but that label does not change how a scenario responds, and places are not sorted into high- and low-response classes. *Likely bias: unknown.*
8. **The demand floor is a judgment value.** In weak markets, added homes are cut by a demand factor that never goes below about one half (assumptions/scenarios.yaml:demand_absorption_floor, range 0.4–0.6; D-048). No published estimate was found for this use. *Likely bias: over* in the weakest markets if real absorption is lower.
9. **The ADU range may not reach near zero.** ADU ranges are built from California's experience scaled to each place (D-020, E-054). Whether the low end is low enough for places where very few ADUs would be built is being tested. [pending: E-060]
10. **Parking left out by builders is a flat share.** When parking minimums are removed, builders are assumed to drop 21–40% of the spaces once required (assumptions/scenarios.yaml:parking_share_dropped, from Buffalo and Seattle; D-026). The share does not vary with local car ownership, transit or lender demands. *Likely bias: unknown*: over in car-dependent places, under where transit is strong.
11. **Required parking is a judgment value.** Today's typical requirement is set at 1–2 spaces per home (assumptions/scenarios.yaml:parking_spaces_required_per_unit); no statewide compilation of Pennsylvania minimums was found. *Likely bias: unknown.*
12. **Review procedure is not a setting.** Whether a project is approved by right or needs a hearing has no parameter; the bill definitions record approval-process clauses as not modeled (branch phase4/bills, bills/definitions/*.json). Reform scenarios carry the procedures of their reference places inside the observed rates. A bill that keeps hearings and one that removes them run the same. *Likely bias: unknown.*
13. **Portland's middle-housing rate comes as a package.** The missing-middle rate is anchored on homes permitted per 1,000 lots after Portland's 2021 reform (assumptions/scenarios.yaml:mm_portland_rate_per_1000; D-025). That reform changed several rules at once; the model cannot say which rule produced the rate. A bill that changes fewer rules still borrows the whole package's rate. *Likely bias: over* for narrower bills.
14. **Transit-oriented density has no back-test.** Its rate comes from one city's upzoning and a judgment-based market factor (D-050, D-053; assumptions/scenarios.yaml:tod_five_year_share_of_stock, tod_anchor_pencil_share). No past reform has been run through the tool to check it. *Likely bias: unknown*; D-053 records the market factor as the decisive assumption.

**Checking and ranges**

15. **No forward test yet.** Every case scored so far is a past reform whose outcome existed when the case was set up (validation/calibration_card.json). Fresh cases have been chosen with their outcomes kept sealed (D-078); none has been scored yet. [pending: Stage E fresh cases]
16. **Sensitivity method is being upgraded.** The current panel moves one input at a time (D-027). A fuller method is being tested. [pending: E-061]
17. **Zoning share is not checked against building.** The share of lots zoned for single homes only is checked against other counties' zoning maps (D-045), but not against whether more restrictive places actually build less. The shares are by land area, not lot count (D-045), and the threshold for calling zoning the binding limit is a judgment value (assumptions/value_gap.yaml:vg_restrictive_zoning_share). *Likely bias: over* where the lot share is lower than the area share; otherwise *unknown*.

**Households and existing homes**

18. **No owner/renter split.** Added homes and the county balance are reported as totals, not split by whether households own or rent; homes released by older households count owners only (D-062). The cost-versus-value lens covers new single-family ownership only (D-061). *Likely bias: none in the totals*; the split is simply not available.
19. **Household formation rates are held constant.** Households are projected as population by age times today's rate of forming a household at each age (D-062). If more homes lead more young adults to live on their own, the tool does not show it. *Likely bias: unknown.*
20. **Approval time is one national value.** Months from application to approval use one national survey range for all places (assumptions/value_gap.yaml:vg_approval_months_sf, 2–12 months, central 5). *Likely bias: unknown*; local times vary widely.
21. **Vacant homes returned to use are a trend, not a reform effect.** "Net homes" adds long-term vacant homes returned to use (D-061). That term carries forward the change between two census survey releases (model/src/valueGap.ts; assumptions/value_gap.yaml:vg_loss_share_of_vacant_exits) and is the same with or without a reform. It should not be read as an effect of any bill.

22. **City ranges are too narrow for low-volume cities.** In the city back-test, about 63% of outcomes for low-volume cities fell inside the 80% range, short of 80%; a fix that set ranges by city volume was tested and rejected (E-056). *Likely bias: ranges too narrow* for small cities. The same pooled errors also make a city's combined median exceed the sum of its component medians (E-055).
23. **The no-reform baseline runs low.** In plain terms: the current-law forecast tends to come in about a fifth too low. For the median county it was about 21% under the actual five-year total; about 6% under in the first year, rising to about 25% under by the fifth; and about 19% under in rural, 26% in suburban and 32% in urban counties. Reform increments are estimated separately: the ADU, missing-middle and transit-oriented increments come from eligible lots and uptake, not from the baseline level, so this gap does not carry into them directly. The parking and fee increments are computed as a change applied to baseline homes, so they inherit the gap roughly in proportion and are likely understated by a similar share. Details: It holds each county's recent permit level flat for five years (D-068). In the back-test it ran low: eight start years from 2010 to 2019, 23,732 county forecasts, outcomes scored out of sample (E-058, D-085). The median county's five-year total was about 21% under the actual (median signed log error +0.23). The gap grows each year: +0.06 in year 1, +0.16, +0.22, +0.25 and +0.29 in year 5. It is larger in denser counties: rural +0.21, suburban +0.30, urban +0.38. Every county type misses the ±0.10 target. It held in seven of the eight start years (+0.23 to +0.30); the exception was the 2010 start, at the bottom of the bust (0.00). With one housing cycle in the data, a flat level held through a long expansion cannot be told apart from a lasting tendency to run low. Two fixes were tried, and both were rejected. Setting each county's median to its recent level (E-062) lowered the gap only to +0.18 and made the ranges worse. Letting counties respond to projected household growth was first run with hindsight (E-066, the 2010–2020 census change): the gap fell to +0.16 and still missed ±0.10 by year 5 (+0.22). It was then run with only the population estimates and survey data public at each start year (E-067, D-091). The gap fell nearly as far, to +0.17 (year 1 0.00, year 5 +0.22; rural +0.17, suburban +0.15, urban +0.24), and accuracy improved (mean absolute log error 0.551 → 0.532). But it did not beat the last-3-year average × 5 by more than its standard error (+0.002 ± 0.003), so under the pre-registered rule it was not adopted; it is promising and is listed as a candidate for after the freeze. On accuracy the baseline ties the last-5-year average and is beaten by the last-3-year average × 5 (D-087). *Likely bias: under*. Baseline permits in 2027–2031 are more likely too low than too high, by about a fifth for the median county if the coming years resemble the 2010s. For how the Pennsylvania and New Hampshire baselines compare with the states' published housing-need figures see docs/EXTERNAL-BENCHMARKS.md. The close matches there are not independent evidence on this bias: Pennsylvania's published build rate also carries recent building forward, and New Hampshire's figure is a target.
24. **County and place ADU ranges sit too high and are still too narrow at the low end.** Before E-065 they carried parameter uncertainty only: in out-of-state place checks, 18% of outcomes fell inside the 80% range and 58% fell below it (E-060). A county-to-county variation term is now in the model (E-065, D-089; adopted in a form chosen after seeing results, so these scores are exploratory): out-of-state coverage rose to 35%, but about half of outcomes (48%) still fall below the range. State totals widen less, because county terms partly cancel. *Likely bias: over*, with county and place ranges still too narrow on the low side.
25. **Missing middle's sensitivity to interest rates is untested.** In the model, a one-point rise in the 10-year Treasury cuts five-year missing-middle output by about 28% and ADU output by about 15%, roughly twice as much (E-048, D-095). No published estimate of how 2–4 unit or ADU construction responds to rates was found to check this against, so the rate scenarios for missing middle rest on the model's own feasibility logic. *Likely bias: unknown*.
26. **Urban redevelopment exposure is checked only loosely.** Missing middle treats every single-family lot with room as a possible teardown in urban and suburban counties alike; its urban-to-suburban uptake per lot (0.99) matches observed pre-reform 2–4 unit building and Portland's zone gradient (range 0.66–2.0, E-069, D-096), but that check is wide and uses building where zoning already allowed it, not a measured teardown rate. *Likely bias: unknown*; the available evidence does not indicate large over- or under-exposure of urban lots, and cannot detect small errors.

27. **Rent and price effects are borrowed, not measured.** The rent-and-price block (E-081, D-117) multiplies each scenario's five-year added homes, as a share of the county's homes, by a published elasticity range (rent: −0.43 to 0, mode −0.10, draw median about −0.16; value: −0.43 to 0, mode −0.26, draw median about −0.24, per 1% more homes; K12 of docs/EVIDENCE-BASE.md; assumptions/reporting/rent_price.yaml). No Glassbox rent or price was fitted or checked against an outcome. The estimates come from New York City, São Paulo and model simulations, not from Pennsylvania or New Hampshire; permits are counted as if built; and effects that spread through chains of moves are reported only for counties and the state. ADUs are "not estimated" (no study of their market effect). Every estimate is graded **limited**. *Likely bias: under* (too small a fall) for rents. Peng's −0.43, which sets the lower end, is a cost-of-living ratio, and K12 notes that the rent effect would be larger. The local estimates behind the mode (Li; Anenberg and Kung) compare with nearby places, so they leave out any city-wide effect. The exception is where the counter-evidence holds (Molloy et al. 2020; Louie et al. 2025): there the true effect is nearer 0. Rent and value elasticities are drawn independently, so read their ranges separately.

28. **Manufactured homes placed are implied from shipments, not counted by state.** The separate line (E-088, D-124, amended by E-090 and D-125; model/src/placements.ts, validation/manufactured_placements.json) is the state's mean 2021–2025 Census manufactured-home shipments × a ratio of placements ÷ shipments drawn from the region's lowest 2021–2025 ratio (Northeast 0.70), its pooled ratio (0.77) and an upper end of 1.0, held flat for 2027–2031, split to counties by mobile-home stock. Census has published placements by state only through 2013; on 2009–2013 the same method matched published state placements within a median 6.5% (Spearman 0.98, 28 states with at least 500 a year; pre-registered pass). Since the survey's 2014 redesign, placements of homes sold for residential use run 0.48–0.80 of shipments, partly because homes still in dealer stock are placed later; in 2009–2013 placements about equalled shipments (regional ratios 0.91–1.18), so the upper end is every shipment placed (E-090). States placing fewer than 500 homes a year (20 today, including New Hampshire and Rhode Island) take the wider spread of small states' 2009–2013 errors (0.29 in logs, 15 states; New Hampshire's was +41%), the others the 0.097 of the 28 evaluated states (E-090). Pennsylvania: 7,496 placed (80% range 6,417–8,882), net homes with them 172,393; New Hampshire: 1,324 (896–1,959), 27,457. *Likely bias: a little over* for large states if the current-survey ratio holds (the range now reaches every shipment placed), *under* if more homes are placed later than it shows. *Small states: possibly over at the centre* (their 2009–2013 errors leaned high, median +5%; the centre is not shifted), with a range that includes the published figures' rounding and so runs wide. The line is held flat (no response to rates or demand) and drawn independently of the permit draws, so the combined total's range is only indicative. The lever's chassis channel uses the same placement draws as its base (E-090).
29. **Long-range context is not a forecast of surpluses.** The long-range block (E-094, D-130) compares homes added with household growth to 2040, beyond the five years the model is built and tested for. Homes after 2031 are held at each draw's 2031 pace by judgment factors. Household growth rests on 2020–2025 migration and constant headship, and both are uncertain over 15 years. The balance starts at zero in 2027, so today's backlog is not counted. A "surplus of additions" can be absorbed by less crowding, more people living alone, second homes or extra in-migration, so it does not by itself mean vacant homes or falling prices. Net vacant returns are held at their recent pace with no cap. *Likely bias: over* (toward flagging surplus).
30. **Fee levels rest on a small evidence base.** Every county's fees per new home come from one pooled prior by county density class, shifted toward the county's own towns with recorded fees in proportion to the share of its single-family homes they cover (E-101, D-138; assumptions/fees_pooled.json). The prior rests on 34 rows from two states (Pennsylvania's documented sample, mostly partial totals that are lower bounds, and one Texas survey); only 5 Pennsylvania rows are complete, and the rural class has two partial rows, so rural levels (about $12,900 at the median) are mostly borrowed from suburban evidence. The data cannot separate Pennsylvania from Texas, so a state with no fee rows, such as New Hampshire, borrows the pooled level with a judgment floor on the between-state spread. The uncovered part of a county is valued at a typical town (the median), not the mean over towns, which would be about 12% higher. Multi-home buildings use the single-family fee per home. The value-gap calibration was fitted with the earlier flat $10,000 and was not refitted.
31. **Outside California, ADU uptake rests on two states' evidence.** California's per-type uptake levels are scaled to other states by a transfer factor pooled by state and county type (E-100, D-137; model/src/aduPool.ts): Oregon and New Hampshire shift toward their own permit counts by a weight set by their number of places (Oregon about 0.85, New Hampshire 0.24–0.38), and every other state borrows the pooled factor of its county type (not urban about 0.87, urban about 0.46 of California's level). The type split is what both states show, but it rests on two states; how much of the spread states share by type (assumptions/scenarios.yaml:adu_transfer_type_share = 0.5) cannot be estimated from two, and the prior was itself set from the same cells (E-022). Washington's place counts are not used (mixed measures). In a leave-one-state-out check, Oregon's urban places still built about 0.44× what the factor pooled from New Hampshire and the prior implies. California's tuning counties now follow their own 2022–2023 permits (weights 0.57–1.00; D-082 hold-out counties stay on the pooled level). **California county ADU ranges are too narrow (in-sample 2023 coverage 34%):** the shrinkage counts count noise but not year-to-year change, so a county's 2022–2023 deviation is treated as lasting; a year-to-year term was withdrawn before the freeze (Paul, 2026-10-17); an out-of-sample test on Oregon and New Hampshire is not feasible (too few later place-years), so its test on the locked 2024–2025 county-years is pre-registered and runs only after the locked set is scored once (E-106, D-144). *Likely bias: unknown*; over in states whose urban counties build like Oregon's or whose rural uptake is weaker than in Oregon and New Hampshire, under where rural uptake is stronger.

## Policy levers not modeled (limits register)

The policy lever catalog (docs/POLICY-LEVER-CATALOG.md) lists levers to disclose rather than model (priority D). Each is described in the lever library (levers/, D-103) as changes to the model's mechanisms; none is run. The table gives the mechanism each would change, the likely bias of leaving it out — **over** (estimates too high), **under** (too low) or **unknown** — for the case stated, and why it is not modeled (D-104). Statute facts behind these levers are unverified until checked against primary text. The table is generated from the lever files (`uv run python -m levers.validate --limits-table`); a test checks that it matches them.

<!-- levers:limits-table:start -->
| Lever | What it would change (mechanism) | Likely bias of leaving it out | Why it isn't modeled |
| ----- | -------------------------------- | ----------------------------- | -------------------- |
| Capital-gains exclusion on home sales (levers/capital_gains_home_exclusion.yaml) | M6 existing stock, M7 demand: long-time owners with gains above the cap sell sooner; more existing homes change hands (turnover) | **unknown** where many long-time owners have gains above the cap (high-appreciation areas) | releases do not respond to taxes in D-062; no county data on owners' gains; E-094's faster-release alternative is a disclosed what-if, not a bound or an estimate |
| Environmental review reform (CEQA/NEPA-style) (levers/ceqa_nepa_reform.yaml) | M4 approval time and risk: shorter approvals and lower litigation risk for exempt projects | **under** in states that streamline review | approval time is not a scenario input (review regime deferred); share of projects subject to review unknown |
| Elevator rules for small buildings (levers/elevator_rules.yaml) | M2 cost: elevator cost per home in small 4-6 story buildings | **under** where elevator rules are eased | proposals only; no 4-6 story small-building prototype |
| Energy and building code cost changes (levers/energy_code_costs.yaml) | M2 cost: cost per home, usually up for stricter cycles | **over** for stricter code cycles adopted after the cost data's last year | adoption varies by state and year; no permissive per-cycle cost table; climate-zone add-ons held at today's codes |
| Homebuyer assistance (demand side) (levers/homebuyer_assistance.yaml) | M7 demand, M3 value and subsidy: what buyers can pay, and through it home values | **under** where a large program is funded | demand-side; buyer budgets enter only the value-gap lens; program size by county is not an input |
| Housing targets with enforcement and builder's remedy (levers/housing_targets_builders_remedy.yaml) | M1 where you can build, M4 approval time and risk: projects allowed where local zoning would block them, in places that miss their targets | **under** in states that enforce targets with a builder's remedy | needs municipal compliance status and a review-procedure setting (deferred); outcomes depend on litigation |
| Investor ownership caps (levers/investor_ownership_caps.yaml) | M7 demand, M3 value and subsidy: investor demand for existing homes, and through it home values | **unknown** where a cap applies | no buyer types or tenure split (limit 18); acts on purchases of existing homes, not permits |
| Migration and immigration (levers/migration_immigration.yaml) | M7 demand, M2 cost: household growth (demand) and construction labour (cost) | **unknown** (lower net migration than in the fitted years: over; higher: under) | future migration is a policy path, not an estimate; enters only as a demographic factor at fitted rates |
| Property-tax portability for older owners (levers/property_tax_portability.yaml) | M6 existing stock, M7 demand: older owners move sooner where assessments reset on sale; more existing homes change hands (turnover) | **unknown** in states with acquisition-value property taxes (not PA or NH) | releases do not respond to tax rules in D-062; the lock-in it removes does not exist in PA or NH; E-094's faster-release alternative is a disclosed what-if, not a bound or an estimate |
| Rent stabilization (levers/rent_stabilization.yaml) | M3 value and subsidy, M6 existing stock: rent growth on older covered stock and conversions out of rental use; new homes exempt for 12-15 years | **unknown** where stabilization covers older stock and exempts new homes | new homes exempt within the horizon; effects on older stock are outside the permit outcome; stress design needs prototype-specific value drift |
| Short-term rental limits and preemption (levers/short_term_rental_limits.yaml) | M6 existing stock, M3 value and subsidy: homes moved between short-term and long-term use; ADU and new-home income in visitor markets | **unknown** in places with short-term rental limits or preemption | no permissively licensed rental counts; homes changing use are not permits; sign depends on the law |
| Vacancy taxes (levers/vacancy_taxes.yaml) | M6 existing stock, M3 value and subsidy: vacant homes returned to use; higher holding cost for empty homes | **unknown** in places with a vacancy tax | vacancy returns are a census trend in the model (limit 21); few implementations; no taxable-vacancy data |
<!-- levers:limits-table:end -->

## Indirect rent and price effects (reporting block, W6)

Every run reports, in `rent_price_effects`, how much each scenario's added homes might lower county and state rents and home values (E-081, D-117; model/src/rentPrice.ts). It is a reporting block: it reads the scenario results and changes none of them.

- **Equation.** Per draw: change (%) = elasticity × 100 × five-year added homes ÷ existing homes (ACS 2020–2024 total housing units). Dollars apply the change to the ACS median gross rent (per month) and median value.
- **Elasticities.** These come from K12 of the evidence base, drawn on their own seeded streams. Rent: triangular −0.43 / −0.10 / 0 (draw median about −0.16). The mode is the two direct US estimates (Li 2022; Anenberg and Kung 2018), the low end is a city-wide model ratio (Peng 2023), and the high end is the edge of Anenberg and Kung's range. Value: triangular −0.43 / −0.26 / 0 (Anagol, Ferreira and Rexer 2021; Peng 2023; Li 2022 for condominiums). Both ranges reach 0 because of counter-evidence (Molloy, Nathanson and Paciorek 2020; Louie, Mondragon and Wieland 2025).
- **Label and grade.** Every figure is marked "indirect, literature-based; not a measured effect", with the evidence grade **limited**. "Not estimated" is reported in four cases: the scenario type has no supply-to-rent evidence (the ADU benchmark); the scenario has no evidence mapping; an elasticity range reaches above zero by more than a quarter of its negative extent; or a county lacks ACS data.
- **Geography and timing.** Results are given for counties and the state only. They are long-run level changes once the 2027–2031 homes are occupied, not a path over those years.
- **Context, never in an estimate.** HUD Fair Market Rents (FY2026, two-bedroom) cross-check the ACS rent base. In PA and NH the ACS-to-FMR ratio is 0.59–0.97, as expected, because the FMR measures recent movers. The FHFA house price index change over 2020–2025 shows the scale of recent price movement.
- **Size.** In PA and NH, five years of added homes are 0.01–0.4% of the existing stock statewide. Median state effects are therefore small: rent changes run from about −0.002% to −0.03%, which is under $1 a month, and value changes from about −0.002% to −0.045%. Recent price growth was 25–87% by county over 2020–2025.

## Long-range context, outside the 5-year horizon (reporting block, E-094)

Every state run reports, in `long_range_context`, how household growth compares with homes added from 2027 to 2040 for each county, each legislative district and the state (E-094, D-130; model/src/longRange.ts; assumptions/reporting/long_range.yaml). It is labelled "long-range context, outside the 5-year horizon" everywhere it appears, and it changes no other number.

- **Balance.** Per draw, cumulative from 2027 to each year: new homes permitted (baseline) + the reform increment (each default scenario, net of substitution) + net vacant homes returned to use − net household growth since 2026 (the D-062 cohort projection). Homes released by older owners are not added: they are turnover, and most come from households that end, which household growth already subtracts (D-062). They are shown beside gross household formation, which leaves the balance unchanged. Districts take each county's balance in proportion to their share of its population (ACS county parts) and add to the state.
- **Horizon and sources.** A 10-year view (2027–2036) and a 14-year view (2027–2040). The projection ends in 2040 and is not extended. After 2031, homes are not projected by the model: each draw repeats its 2031 baseline level × 0.7–1.2 and its 2031 reform increment × 0.5–1.3 (both judgment).
- **Flag (registered before any run).** "Likely" means P(balance ≥ 0) ≥ 0.667. A place "likely tips into surplus in the 2030s" when the first such year falls in 2030–2039. It carries the note "short-term shortage, possible long-term surplus" when its 2027–2031 balance also has a negative median. A companion, which is not part of the rule, marks places whose probability falls back below the threshold.
- **Release-speed stress test.** In the slower alternative (more aging in place), each owner release rate is multiplied by the low end ÷ mode of its D-062 range (0.80, 0.80 and 0.77). In the faster alternative it is multiplied by the high end ÷ mode (1.40, 1.30 and 1.29). Only the share of extra or forgone exits that ends a household or leaves the county changes household growth: 0.35–0.7 (judgment; about 42% of moves by people 65 and over leave the county, per the Census Bureau).
- **Size (PA and NH, production).**
  - Pennsylvania, baseline: 4 of 67 counties likely tip into surplus in the 2030s, and 1 (Centre) carries the note. By district, 3 of 50 Senate and 24 of 203 House districts tip, and 1 and 3 carry the note. 54 counties are likely in surplus of additions before 2030 and 9 are not by 2040. The state balance is +241,000 by 2036 (80% range 188,000–313,000), mostly because household growth is small (about 86,000 summed county medians).
  - New Hampshire, baseline: 1 of 10 counties tips (Merrimack, 2035) and none carries the note. By district, 1 of 24 Senate and 24 of 164 House districts tip.
  - With reform: Pennsylvania has 2–3 counties tipping. The count is lower than at baseline because added homes move tipping counties to "before 2030". The note stays on Centre County only.
  - Release speed: slower releases leave 2 Pennsylvania counties tipping, and faster releases also leave 2, but different ones. In New Hampshire, Hillsborough tips only under faster releases.
  - The registered rule counts a first crossing even when the probability later falls back. Under the companion that requires the crossing to last, 3 Pennsylvania counties and 2 New Hampshire counties show a 2027–2031 shortage followed by a lasting surplus of additions from the 2030s.

## Optional lever scenarios (off by default)

**Housing allowed by right on commercial land** (P1 lever 1; levers/commercial_land_by_right.yaml, E-078, D-111). Run with `node cli/run.ts --state <fips> --commercial-by-right tx|fl|sb6`; no other run reads its parameters (assumptions/levers/commercial_by_right.yaml). Commercial parcels per county (homes × parcels per 1,000 homes, from count queries) × a yearly rate of new homes per commercial parcel observed in Florida's first years under the Live Local Act × a mid-rise market factor against Florida (as the TOD benchmark) × demand absorption × (1 − substitution). The variants follow the statute register: tx (Texas SB 840: by right, no set-aside), fl (Florida Live Local: by right, 40% of homes affordable), sb6 (California SB 6: housing allowed but not by right, so no approval-time gain). Pennsylvania, tx: about 11,700 added homes over five years (80% range 7,300–18,100; 8.6% of baseline); New Hampshire: about 1,200 (670–2,000). Evidence limited: one state's early, undercounted figures set the rate; the variants run statewide, while Texas's law covers only large cities; likely over for both states.

**Statewide minimum-lot-size caps / starter homes** (P1 lever 2; levers/min_lot_size_caps.yaml, E-079, D-114). Run with `node cli/run.ts --state <fips> --lot-size-cap tx_sb15|me_ld1829|ks_sb418|id_s1352`; parameters in assumptions/levers/lot_size_caps.yaml, read only with the flag. Two channels. Lot splits: the Houston scenario (E-071) with each county as its own reference: single-family lots at least twice the cap (parcel lot-size bins by density class) × sewered and growth-area coverage × the share where the cap binds, at a partially pooled split rate (E-099, D-135: splits per eligible lot-year from places with published split counts — Houston's inner Loop and periphery, T5's count among them as a tuning input, and 13 SB 9 cities — similarity-weighted by home value and density since E-102, D-139, with per-place shrunk rates and no exposure weight since E-103, D-140, and FHFA land price since E-104, D-141; counties without local counts borrow from similar places near the evidence and broadly from all 15 far from it), shifted by the county's split yield at its homes per lot vs Houston's. New subdivisions: land cost per home falls with the smaller lot, raising the share of new 1-unit homes that pencil (as the parking benchmark). Variants follow the statute register with its corrections (Maine as amended by P.L. 2026 c. 733; Kansas homes under 2,500 sq ft; Texas and Idaho new subdivisions only); Utah HB 184 did not pass and is not encoded. Pennsylvania and New Hampshire runs are what-if runs; bias likely over (reasoned, D-145: most PA and NH counties lie below the evidence places' density range, so their prior approaches the log-mean of all 15 places, while PA's land prices are below every evidence place's and the cheapest-land places split least; the split mechanism comes from Houston, which has no use zoning). Pennsylvania ks_sb418: about 1,480 homes over five years at the median (80% range 444–8,420; 1.1% of baseline); most counties are less dense than every evidence place, so their rate is close to the log-mean of the 15 evidence places, and no check outside them covers it (D-140).

**Permit shot clocks / deemed approval and third-party review** (P1 lever 3; levers/permit_shot_clocks.yaml, levers/third_party_review.yaml, E-080, D-116; follow-ups E-082, E-083, D-119, E-084, E-085, D-121). Run with `node cli/run.ts --state <fips> --approval-clock wy_hb2|az_sb1353|ks_sb418|ga_sb447|pa_sb1346`; parameters in assumptions/levers/approval_clocks.yaml, read only with the flag. Mechanism M4 only. Building-permit durations are log-normal (mean 1–6 months and log spread 1.3–2.0, centre 1.65, from D'Amico, Soltas & Wang 2026's national figures, E-082, with the upper end 2.0 set by Paul's decision, E-085); a clock can only shorten the tail beyond it. Months saved carry less interest on land and predevelopment spending (the value-gap lens's carry), and a judgment share (0–15%) of the small-builder risk premium falls with certainty; each remedy has its own time cut and certainty factor (deemed approval > third-party review > fee refund). WY, AZ, KS and GA variants (register terms, corrections applied: Georgia has no 60-day clock, only a 45-day land-disturbance clock with a fee refund) shift the share of new 1-unit homes that pencil, as the fee benchmark does; the SB 1346 variant is a **proposal** (pending bill) applied to the ADU benchmark's county pro formas, over every ADU its clause covers (ADUs a current law already allows included, E-083), in Pennsylvania only in Planning Code municipalities (a run needs the overlay's `--exclude-places`). Kansas SB 418 (E-084) runs two clauses: New Sec. 1(c)(2)'s 30-day deemed approval for by-right applications, on a share of new 1-unit homes set by two wide judgment ranges (which approval stage the clock covers, 0–1; the share its by-right exclusions remove, 0.3–0.9), and New Sec. 2's opt-in third-party review on the rest; its 60- and 90-day plat clocks get no credit. Pennsylvania, wy_hb2: about 990 added homes over five years (80% range 290–2,560; 0.7% of baseline); ks_sb418 about 370 (90–1,180); SB 1346's 14-day clause adds about 105 ADUs (24–288) to its overlay's 4,900 covered ADUs. New Hampshire: wy_hb2 about 195 (57–540); ks_sb418 about 75 (19–250); SB 1346 about 10 ADUs (2–29), all from ADUs NH law already allows. The premium share (judgment) drives most of the effect; entitlement time (vg_approval_months_sf) is not shortened by any encoded clock; the spread is derived from figures read off the source's plots (the source supports a centre of about 1.65, not 2; a pinned 2.0 adds about 7% over E-082's range, about 8–9% over E-085's). Evidence limited; bias likely under (no deemed approval of zoning or subdivision steps), partly offset by the certainty judgment; the third-party-review variants likewise likely under, low confidence (reasoned, D-145: Pennsylvania's large cities issue permits more slowly than the national range assumes; partly offset by the Arizona fee and full uptake).

**Single-stair buildings** (P1 lever 4; levers/single_stair.yaml, E-086, D-122). Run with `node cli/run.ts --state <fips> --single-stair mt_sb213|nh_sb282|co_hb1273|tn_sb2834|tx_sb2835|id_h706`; parameters in assumptions/levers/single_stair.yaml, read only with the flag. The rule reaches homes in small apartment buildings (10–29 homes; Census SOC shares of new multi-unit homes, 2019–2025) times the statute's coverage (statewide for MT and NH; large cities and Type I/II/IV construction for CO; a judgment adoption share for the TN, TX and ID local options). Two channels: M2, a second stair and its corridor cost 6–13% of construction (Pew 2025), so more 4–6 story projects pencil, up to the statute's story limit (NH 4, CO and TN as read 5, others 6); M1, small lots too narrow for two stairs take a taller building (judgment). Headline (D-126): the cost channel only. Pennsylvania, mt_sb213: about 170 added homes over five years (80% range 76–416; 0.1% of baseline). New Hampshire, nh_sb282 (its own law; whether the review board has adopted conditions is not checked): about 15 (7–38). The small-lot (site-feasibility) channel is judgment and is shown apart as a possible additional effect, evidence limited (Pennsylvania mt_sb213 about 540, 227–1,104; New Hampshire about 34, 14–69); it may overlap the missing-middle and lot-size levers on the same lots and is never added to the headline. The ROAD Act's HUD guidelines are not encoded. A crude cross-section (5+ unit building size in Seattle, New York and Honolulu) did not confirm smaller buildings where one stair is allowed. Evidence limited; the cost-only headline is likely under, low to medium confidence (reasoned, D-145: the omitted small-lot channel cannot be negative, though it may overlap the missing-middle and lot-size levers), less surely for the 4-floor nh_sb282.

**Manufactured and modular housing** (P1 lever 5; levers/manufactured_housing.yaml, levers/modular_building_code.yaml, E-087, D-123). Run with `node cli/run.ts --state <fips> --manufactured road301|va_hb655|id_h800|ut_sb168`; parameters in assumptions/levers/manufactured_housing.yaml, read only with the flag. Mechanisms M1 and M2. Parity (Virginia's and Idaho's terms, register corrections applied): a manufactured home of the same floor area costs the value-gap lens's structure price × the Census price-per-square-foot ratio (about 0.5, land excluded) plus site work (judgment); its value is lower by a judgment discount; the shift in the share of new 1-unit homes that pencil applies to lots that bar manufactured homes today (judgment by density class) and to the share buyers and lenders take up (judgment). The federal chassis change (Pub. L. 119-101 Sec. 301) lowers the home's price by a judgment saving (0–10,000 USD) on the state's manufactured-home placements (the net-homes line's draws; E-090), after HUD's standards (1–4 years), for the share of shipments that take the chassis-free option (judgment 0.05–0.6, mode 0.2, near the share of placements on permanent foundations or titled as real estate) and with buyers responding at 0.25–1 times the builders' pencil response used as a stand-in (judgment; E-089). Utah's modular code is a judgment saving on the modular share of new homes (Census). **Manufactured homes are not in building-permit counts**, so their results are added placements, not permits; the run's net-homes block shows them as a sub-line under "manufactured homes placed (not in permit counts)" (E-088). Pennsylvania, va_hb655: about 444 added manufactured homes over five years (80% range 0–1,713); road301 12 (3–37; 93 before E-089 added adoption and buyer response, 14 before E-090 put it on placements instead of shipments); ut_sb168 44 modular homes. New Hampshire, va_hb655: 94 (0–365); road301 2 (1–7; 17 before E-089, 3 before E-090). In some draws a manufactured home does not pencil better than a site-built one, so the ranges start at 0. The response is not conditioned on the value gap (deferred), so effects in value-gap counties are likely understated; the gap with a manufactured home is reported as a lens (8 of Pennsylvania's 44 value-gap counties close their median gap). Evidence limited.

**Office-to-residential conversion with gap funding** (P1 lever 7; levers/adaptive_reuse.yaml, E-091, D-127, amended by E-092, D-128 and E-097, D-133). Run with `node cli/run.ts --state 42 --office-conversion market|cap_pdcp|budget_pdcp|full_gap [--office-conversion-layers all]`; parameters in assumptions/levers/office_conversion.yaml, read only with the flag. Mechanisms M6 and M3, for downtown Pittsburgh and Center City Philadelphia (other states, New Hampshire included, are not estimated). A building converts when distressed acquisition plus conversion cost (a building-level mixture: 150-300 USD per gross square foot centred near 200, with a deep-floor tail to 400) is covered by the finished homes' value at the required return, using downtown new-construction rents (ACS); optional layers (federal and Pennsylvania historic credits, 4% LIHTC on a 40% set-aside, Pittsburgh's Downtown LERTA) lower the gap, and the programme pays what remains. Homes from office conversion are shown on their own net-homes line, not as new-construction permits. Nothing pencils without public money; the layers cut Pittsburgh's median gap from about 166,000 to about 113,000 USD a home but do not close it. Programme-funded buildings are not held to the market's yearly pace but to a programme capacity per downtown (108-217 homes a year, from Pittsburgh's programme approvals), smallest gap first; set-aside rent limits are weighted by a unit mix (E-097). With the layers, a budget the size of Pittsburgh's committed programme (16.5 million USD) adds about 380 homes statewide at about 43,000 USD of grant each, or about 260 if spent in Pittsburgh alone at about 63,000 (evidence limited; reasoned, D-145: homes added likely under, medium confidence, from unmodeled layers and, for full_gap and cap_pdcp, a funding-limited capacity; public subsidy per added home likely over, low confidence, from unmodeled layers, and the model's grant per Pittsburgh home is above the programme's own).

## Bill provisions and what the model runs

The four tables below list each operative provision of four Pennsylvania bills and how the tool handles it. They are read from the clause-by-clause bill definitions (bills/definitions/*.json, bills/rules/*.yaml, bill text in bills/sources/*.txt; D-092, D-093). Citations give page (p) and line (l) in the printer's number (PN) shown.

**Status** is one of:
- *set by the bill and modeled*: the run already reflects it;
- *set by the bill, modeled in part*: the run reflects the main rule but not all of it;
- *set by the bill, not modeled*: the run does not reflect it;
- *left to municipalities (current local rules held)*: the bill lets a municipality, or a county or regional agency, decide; the run does not change local rules;
- *not addressed by the bill*: the bill is silent; local rules stay as they are.

**Direction** is which way the estimate would likely move if the provision were modeled: **raises**, **lowers** or **unknown**. "—" means the run already reflects it in full.

Review procedures and deadlines are marked *unknown* throughout: the reference places' own procedures are already inside their observed rates, so the direction depends on how a Pennsylvania procedure compares with theirs (structural limit 12).

### HB 2186 (accessory dwelling units, PN 3373)

The run is the ADU benchmark for Pennsylvania, unchanged.

| Provision | Status | Direction | Citation |
| --- | --- | --- | --- |
| One ADU per lot | set by the bill and modeled | — | § 6302, p2 l29 |
| ADU is a use by right | set by the bill and modeled | — | § 6302, p2 l30 |
| Applies to any lot where a residential building is permitted; the model counts only single-family detached lots with room | set by the bill, modeled in part | raises | § 6302, p3 l1 |
| Reaches every municipality with zoning, Philadelphia and Pittsburgh included | set by the bill and modeled | — | § 6301, p2 l18; § 6302, p3 l1 |
| Deed restrictions, covenants and community rules still apply | set by the bill, not modeled | lowers | § 6302, p3 l2–3 |
| Applications and inspections follow the existing Construction Code Act process; no new deadline | set by the bill, not modeled | unknown | § 6303, p3 l7 |
| Attached, interior and detached ADUs allowed; the model prices detached only | set by the bill, modeled in part | raises | § 6304, p3 l12 |
| Municipality may not require an ADU larger than 200 sq ft | set by the bill, not modeled | raises | § 6305(1), p3 l22 |
| Size cap may not be below 50% of the house or 850 sq ft, whichever is less, or a whole basement or attic floor; the model's 600 sq ft ADU fits where the house is at least 1,200 sq ft | set by the bill, modeled in part | lowers where houses are smaller | § 6305(2), p3 l25–26 |
| Height limit at least 25 ft or the house's height | set by the bill, not modeled | raises | § 6305(3), p3 l30 |
| Building or impervious cover allowance at least 200 sq ft | set by the bill, not modeled | raises | § 6305(4), p4 l3–4 |
| Stormwater standards no stricter than for the house | set by the bill, not modeled | raises | § 6305(5), p4 l6 |
| Side and rear setbacks at most 4 ft; none for conversions | set by the bill, not modeled | raises | § 6305(6), p4 l13 |
| Design rules no stricter than for the house | set by the bill, not modeled | raises | § 6305(7), p4 l19 |
| No required passageway beyond building or fire code | set by the bill, not modeled | raises | § 6305(8), p4 l23 |
| No fix of a nonconforming lot required; no sprinklers unless the house needs them | set by the bill, not modeled | raises | § 6305(9), p4 l27 |
| No owner-occupancy requirement | set by the bill and modeled | — | § 6305(10), p5 l2 |
| No family-relationship requirement | set by the bill and modeled | — | § 6305(11), p5 l5 |
| ADU may be rented separately | set by the bill and modeled | — | § 6305(12), p5 l9 |
| Municipality may bar separate sale | left to municipalities (current local rules held) | unknown | § 6305(12), p5 l10 |
| No added parking; lost garage spaces need not be replaced | set by the bill and modeled | — | § 6305(13), p5 l12 |
| Municipality may bar rentals under 30 days | left to municipalities (current local rules held) | unknown | § 6305(14), p5 l20 |
| ADU does not count against density limits | set by the bill and modeled | — | § 6306, p5 l26 |
| Effective 60 days after enactment | set by the bill, not modeled | lowers (under one model year) | Section 2, p5 l30 |
| Approval deadline, review-fee limits, utility connection fees | not addressed by the bill | unknown | — |

### SB 1346 (accessory dwelling units, PN 1747)

The run is the same ADU benchmark as HB 2186 (see the note on reach below).

| Provision | Status | Direction | Citation |
| --- | --- | --- | --- |
| At least one ADU per single-family detached home (more may be allowed) | set by the bill and modeled | — | § 603.2(a), p3 l24 |
| ADU is a use by right where single-family detached homes are permitted | set by the bill and modeled | — | § 603(m), p3 l15 |
| Applies to single-family detached lots | set by the bill and modeled | — | § 107(a), p2 l7 |
| Reaches municipalities under the Planning Code, which excludes Philadelphia and Pittsburgh | set by the bill and modeled (`--exclude-places`, D-093) | — | Title of Act 247, p1 l2 |
| Municipalities without zoning may regulate through subdivision ordinances | set by the bill, not modeled | unknown | § 503(4.2), p2 l30 |
| Deed restrictions, covenants and community rules still apply | set by the bill, not modeled | lowers | § 603(m), p3 l17 |
| Ministerial approval, no hearing | set by the bill, not modeled | unknown | § 603.2(b), p3 l27 |
| Decision within 14 days or deemed approved | set by the bill; modeled as a proposal input (`--approval-clock pa_sb1346`, E-080, E-083; every ADU permit it covers, current-law ADUs included; a separate increment, not in the ADU benchmark) | raises | § 603.2(b), p4 l12 |
| Review fees limited to cost; no permit renewals | set by the bill, not modeled | raises | § 603.2(b), p4 l13 |
| A denial must list defects and how to fix them | set by the bill, not modeled | unknown | § 603.2(c), p4 l18 |
| Attached, interior and detached ADUs allowed; the model prices detached only | set by the bill, modeled in part | raises | § 603.2(d), p4 l22 |
| Municipality may not require an ADU larger than 150 sq ft | set by the bill, not modeled | raises | § 603.2(e), p4 l28 |
| Size cap may not be below 50% of the house or 1,250 sq ft, whichever is less | set by the bill, modeled in part | lowers where houses are under 1,200 sq ft | § 603.2(f), p5 l2 |
| Height limit at least 25 ft or the house's height | set by the bill, not modeled | raises | § 603.2(g), p5 l5 |
| Side and rear setbacks at most 4 ft; none for conversions | set by the bill, not modeled | raises | § 603.2(h), p5 l12 |
| No required passageway beyond building or fire code | set by the bill, not modeled | raises | § 603.2(i), p5 l16 |
| No fix of a nonconforming lot required; no sprinklers unless the house needs them | set by the bill, not modeled | raises | § 603.2(j), p5 l21 |
| No new-use utility connection fees or separate connection | set by the bill, not modeled | raises | § 603.2(k), p5 l27 |
| No owner-occupancy requirement | set by the bill and modeled | — | § 603.2(l), p6 l5 |
| ADU may be rented separately | set by the bill and modeled | — | § 603.2(m), p6 l8 |
| ADU may not be sold separately (statewide) | set by the bill, not modeled | unknown | § 603.2(m), p6 l9 |
| No added parking; lost garage spaces need not be replaced | set by the bill and modeled | — | § 603.2(n), p6 l12 |
| ADU does not count against density limits | set by the bill and modeled | — | § 603.2(o), p6 l20 |
| Effective 60 days after enactment | set by the bill, not modeled | lowers (under one model year) | Section 5, p6 l24 |
| Cover allowance, stormwater and design parity, family-relationship rules, short-term rentals | not addressed by the bill | unknown | — |

### HB 2185 (duplexes to quadplexes, PN 2841)

The run is the missing-middle benchmark capped at four homes per building.

| Provision | Status | Direction | Citation |
| --- | --- | --- | --- |
| Duplexes, triplexes and quadplexes are a use by right | set by the bill and modeled | — | § 602(a), p3 l2 |
| Applies to every lot where a house is permitted by right; the model counts lots in single-family-only zones | set by the bill, modeled in part | raises | § 602(a), p3 l3 |
| Largest type is a quadplex (four homes) | set by the bill and modeled | — | § 601, p2 l18 |
| Smallest type is a duplex (two homes) | set by the bill and modeled | — | § 601, p2 l10 |
| Rules objective and no stricter than for houses | set by the bill and modeled | — | § 602(a), p3 l6 |
| County or regional planning agency may require infrastructure improvements on a municipality's petition | left to municipalities (current local rules held) | lowers | § 602(b), p3 l16–17 |
| Municipality may require proof of water, sewer, stormwater, road and emergency capacity | left to municipalities (current local rules held) | lowers | § 602(c), p3 l23 |
| Duplexes only in places of 5,000+ residents or districts over 300 per sq mi | set by the bill, not modeled | lowers | § 602(d)(1), p3 l29 |
| Triplexes only from 10,000 residents or 400 per sq mi | set by the bill, not modeled | lowers | § 602(d)(2), p4 l6 |
| Quadplexes only from 20,000 residents or 500 per sq mi | set by the bill, not modeled | lowers | § 602(d)(3), p4 l13 |
| Rules may not stop a home from having at least 500 sq ft | set by the bill, not modeled | unknown | § 603(a)(5), p5 l6 |
| No owner-occupancy requirement | set by the bill and modeled | — | § 603(a)(6), p5 l8 |
| No minimum parking for 2–4 home buildings | set by the bill and modeled (`--middle-parking market`: builders provide the parking scenario's spaces built anyway, D-093) | — | § 603(a)(7), p5 l10 |
| Permitting no stricter than for a similar house | set by the bill, not modeled | raises | § 603(b), p5 l13 |
| Reasonable accommodation required | set by the bill, not modeled | unknown | § 603(c), p5 l17 |
| Administrative approval, no board appearance | set by the bill, not modeled | unknown | § 603(d), p5 l26 |
| Decision within 60 days or deemed approved | set by the bill, not modeled | unknown | § 603(e), p6 l10 |
| No park land or park fees, no traffic study, limits on other impact fees | set by the bill, not modeled | raises | § 603(f), p6 l16 |
| General sewer, water, building, stormwater and historic rules still apply | set by the bill and modeled | — | § 603(g), p6 l30 |
| Reaches all cities, boroughs, incorporated towns and townships | set by the bill and modeled | — | § 601, p2 l16 |
| Effective 180 days after enactment | set by the bill, not modeled | lowers (up to half a year of uptake) | Section 2, p7 l3 |
| Height limit (the bill sets none; the model's 3-story limit is not used by the run) | not addressed by the bill | unknown | — |

### HB 2155 (parking minimums, PN 2789)

The run is the parking benchmark, unchanged.

| Provision | Status | Direction | Citation |
| --- | --- | --- | --- |
| No county or municipality may require a minimum number of parking spaces | set by the bill and modeled | — | § 511, p2 l9 |
| Applies to every development and use; the model counts multi-home buildings only | set by the bill, modeled in part | raises | § 511, p2 l13 |
| Accessible spaces required by the ADA still apply | set by the bill, not modeled | lowers (slight) | § 511, p2 l5 |
| Reaches all counties and municipalities | set by the bill and modeled | — | § 511, p2 l6 |
| Effective one year after enactment | set by the bill, not modeled | lowers (the response is already phased in over 1–3 years) | Section 4, p2 l14 |

None of the four bills has a municipal opt-out, exemption or sunset clause; the bill reader searched each full text for those words.

### SB 1346: which places it reaches

SB 1346 amends the Pennsylvania Municipalities Planning Code. It is presented here as **excluding Philadelphia and Pittsburgh**, following the standard reading that the Planning Code does not govern cities of the first and second class. One caveat: the Planning Code's definition of "municipality" also lists home rule municipalities, and both cities have home rule charters. The reading is being confirmed. The caveat and the Planning Code text it rests on are recorded in bills/definitions/sb1346.json (MPC §107, hashed excerpt bills/sources/MPC_ACT247_P6.txt). The SB 1346 run removes both cities (`--exclude-places`, D-093): all of Philadelphia County and Pittsburgh's share of Allegheny County's homes (ACS 2020–24 B25024).

### HB 2186 and SB 1346: how they differ

In the bill definitions, the main difference the model can act on is **reach**: SB 1346 leaves out Philadelphia (all of Philadelphia County) and Pittsburgh (part of Allegheny County), and HB 2186 does not (bills/definitions/adu_hb2186_vs_sb1346.json). That difference is applied: on the committed sample data, the ADU increment's middle estimate is 5,085 under HB 2186 and 4,970 under SB 1346 (D-093). The other difference the model can act on is SB 1346's 14-day ADU deadline (`--approval-clock pa_sb1346`, E-080, a proposal input): about 90 ADUs over five years on live data, reported separately. The bills also differ in ways the model does not capture:

| Provision | HB 2186 | SB 1346 | Effect on SB 1346 relative to HB 2186, if modeled |
| --- | --- | --- | --- |
| Lots covered | any lot where a residential building is permitted | single-family detached lots | lowers |
| ADUs per lot | one | at least one; more may be allowed | raises (slight) |
| Approval | existing process, no new deadline | ministerial, 14-day deadline, written denial reasons | raises: the 14-day deadline is modeled as a proposal input over every covered ADU (E-080, E-083); ministerial review and denial reasons are not |
| Review fees | not addressed | limited to cost | raises |
| Utility connection fees | not addressed | no new-use fees or separate connection | raises |
| Smallest size a municipality may demand | 200 sq ft | 150 sq ft | raises (slight) |
| Size-cap floor | 50% of house or 850 sq ft | 50% of house or 1,250 sq ft | raises (slight) |
| Separate sale | municipality may bar | barred statewide | unknown |
| Cover allowance, stormwater and design parity | set | not addressed | lowers |
| Family-relationship rule | barred | not addressed | lowers |
| Short-term rentals | municipality may bar under 30 days | not addressed | unknown |
| Municipalities without zoning | by-right rule applies only where there is zoning | may regulate by subdivision ordinance | unknown |

# Sensitivity Notes

[Which inputs move the results the most? Show what happens when key assumptions change. Ranges and sensitivity analysis are preferred over single-point claims.]

# Intended Users and Appropriate Use Cases

Glassbox is built for legislative staff, state housing agencies and analysts who need to compare housing reforms before a vote or a rule change, and who want to see where each number comes from.

**Questions the tool is built to answer**

1. *Roughly how many more homes might be permitted over five years* if a reform passed, compared with current rules, statewide and by county, with a range.
2. *Which reforms, or which provisions within a bill, move the estimate most*, and which assumptions those differences depend on.
3. *What a bill changes and what the model run leaves out*, clause by clause, with the bill text each reading rests on (the tables under Limitations).

**Uses the tool must not be put to**

1. **Counting votes or scoring legislators.** District figures are county and place estimates shared out by population (D-081). They say nothing about a member's position or record.
2. **Single-number fiscal or budget scoring.** The tool does not estimate revenue, fees forgone or infrastructure costs, and its results are ranges, not point values.
3. **Places, reform types or conditions outside the tested range.** The method has been checked on very few past reforms. Results for a reform type with no back-test (transit-oriented density, structural limit 14), for very small places, or under conditions unlike recent years have less support than their ranges suggest.
4. **Missing middle runs high in the city retrocasts.** Minneapolis came in about 1.4× below the forecast median, Portland about 8× below (outside its range) and Austin about 2.3× below (E-074, D-113). Part of the gap is measurement: the scored outcome counts units in 2–4 unit buildings, which misses much of what the model counts as middle housing. A re-tune fitted to that count passed its test but was not adopted for that reason. *Likely bias: over* for missing-middle results.

5. **Reading the long-range block as a forecast.** Long-range results are context only, outside the 5-year horizon: whether a place "likely tips into surplus in the 2030s" depends on judgment factors for homes after 2031 and on migration far ahead. They are not a reason, by themselves, to build more or less.

**How to read the ranges**

Ranges are 80% ranges: about 1 in 5 real outcomes should fall outside them. Baseline ranges are set from the tool's own errors on past years; on held-out years, 77% of county outcomes fell inside (E-036). The track record for reforms is small: two past reforms have been run end to end, and both were used during tuning, so neither is an independent test (validation/calibration_card.json). In both, the outcome fell inside the 80% range. For the California 2017 ADU laws the middle estimate was about 1.7 times too low; for Minneapolis's three-home and parking rules (2020–2021) it was about 1.4 times too high. Fresh cases, chosen without looking at their outcomes, have not yet been scored (D-078). [pending: Stage E fresh cases]
