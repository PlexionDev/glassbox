# TURBO-T0-DESIGN.md: developer-choice layer, Phase T0 design memo (D-238)

> **Note (2026-10-25, D-298):** dated design memo, kept as written. Raleigh and Grand Rapids were pre-registered from model-freeze-3 and scored once (D-280, D-281); the layer was shelved for freeze-3 (D-275). Current state: docs/DECISIONS.md.

## What Paul is signing

**The idea.** For each kind of lot in each county, Glassbox compares every option a builder has (do nothing, fix up what is there, a new house, an ADU, a lot split, a duplex, a triplex or fourplex, a 5–19 or 20+ unit building) and the return each would earn against a hurdle that moves with interest rates. Options that beat both the hurdle and the alternatives get built more often.

**The eight recommendations, in plain words.**
1. **How builders choose.** Better options win more often, not always. Builders first decide whether to build at all; then a new small product (2–4 units) competes mainly with a single-family house on the same lot, not with doing nothing. How often the best option wins is learned from permits before 2022.
2. **What is decided on.** Groups of similar lots in each county (by lot size, what is on the lot now, and price range). County lot records we have a license to use only help count the lots, where they exist.
3. **Which options are physically possible** on each kind of lot. A table you check (P3).
4. **The hurdle.** The 10-year Treasury yield as published, with between half and all of each change passed through (about three quarters; P5), plus a required premium per product that you supply (P4). Approval delay and financing are counted as costs, not in the premium.
5. **Zoning (your rule).** Three categories: forbidden (state law, deed restrictions, floodways, no legal path: zero odds); a legal relief path exists (small odds, from evidence only); by right. Apartments (5+ units) on ordinary single-family lots are forbidden by default, because single-lot rezonings to multifamily are legally vulnerable as spot zoning. They move to the relief category only on sites with clear signs a rezoning would hold up, which today means larger or combined lots, or a lot next to commercial property, in counties whose lot records we have a license to use.
6. **Ease and complexity.** Every factor is counted once: time and denial risk as cost, code steps as cost, how hard it is to sell or refinance in the premium.
7. **Limits on output.** Lots available, how much the market will take up (with room for unmet demand), and how fast builders have grown output before.
8. **How it fits in.** It replaces today's "does one product pay, times how fast that product catches on" step, and starts from the same totals as today's tested model. Interest-rate changes can then move totals; that is tested before it is used against a simple rule (permits fall 15% the year after mortgage rates jump at least 0.75 points).

**Departures from your spec, as decided (2026-10-20).**
- **P5 (your decision, 2026-10-20). How much do required returns move with interest rates?** Not fixed at one for one: it is a setting between half and all of a Treasury change, centred at three quarters. Example: if the 10-year Treasury goes from 4% to 5% and a builder needs 4 points on top, the required return goes from 8% to between 8.5% and 9%, most likely about 8.75%. The centre comes from published evidence: over the long run, property yields move nearly one for one with required returns, though that study does not separate the Treasury from the risk premium; and in the 2022–23 rate rise, property yields rose less than inflation-adjusted Treasury yields. The setting is then tested against the history of building types (§9), and the test can move the centre toward either end.
- **P12 (approved as written, 2026-10-20). Does profit raise the odds of approval, or only who applies?** In the memo, profit decides which builders bother to apply for a variance or rezoning; the board's odds depend only on the kind of relief and the type of place. Example: a project with $100,000 profit after all costs if approved (including the $20,000 spent before the hearing), and 30% odds, is worth 0.3 × $100,000 − 0.7 × $20,000 = $16,000 on average, so builders are likely to apply; a project with $30,000 profit is worth −$5,000, so they are unlikely to. If the odds were also raised because the first project is profitable, the same profit would count twice, once in deciding to apply and again in winning. Your spec had the odds rise with profit; you approved the memo's approach.
- **P7 (resolved by you, 2026-10-20).** Your three-category zoning rule replaces the memo's earlier default; 5+ units on ordinary single-family lots are forbidden by default, with relief only on sites with clear signs a rezoning would hold up (§5). What remains is the size threshold for a qualifying lot or assembled site.

**Your questions** (§10): P1 lot sizes and teardown proxy · P2 cost of each code step · P3 feasibility table and lot assembly · P4 required return by product · P5 decided (pass-through 0.5–1.0) · P6 where to find recorded approval data · P7 lot or assembled-site size that qualifies 5+ for relief · P8 money at risk before a decision · P9 builder capacity by product · P10 unmet demand where vacancy is low · P11 yearly lot turnover · P12 approved as written.

**How it will be judged.** It is adopted only if it beats the current model on past permits by building type, on years it was not fitted to, under the existing rules, and does well when re-running past reforms, with a review by outsiders acting as critics before the next locked version of the model.

---


Status: **signed off by Paul, 2026-10-20, with the P5 change (rate pass-through as a parameter, 0.5–1.0); P12 approved as written.** Design only; no model code in this memo (docs/TURBO-BUILD.md §2). The model is unfrozen for this one addition (D-235), and nothing here changes a production number.

How to read it:
- Each of the eight T0 questions gives the options, the evidence, a recommendation, a **Data** line (source, licence, robots), and what stays **labeled judgment** for Paul's builder input (§10).
- Every outside factual claim was checked on 2026-10-20 against official or primary documentation, read through the project's source guard (pipeline/source_access.py: recorded terms basis plus robots). Each check is in validation/turbo/t0_sources.json with its URL, date and a quote under 15 words.
- Facts about Glassbox cite the repository file or decision that holds them.
- Decision numbers D-236 and D-237 are held by the separate judge sweep and its follow-up (docs/TUNING-PROGRAM.md); this memo is D-238.

**Integrity.**
- No sealed county-year, locked-set row or sealed note was read for this memo.
- No masked-state output (Washington, North Carolina, Michigan, Montana) was read.
- In T1 to T3:
  - fits use only rows outside the sealed county-years (validation/sealed_county_years.json; D-151);
  - the locked test set is never read;
  - masked states' production outputs are never read, printed or shown, and are reported as pass or fail only;
  - their input rows enter fits only as any state's inputs do, never their outputs.
- No data was downloaded for this memo. The only pages read were documentation pages.
- No fresh-case pre-registration exists from model-freeze-1 or model-freeze-2 (D-235, b82b1b2). Raleigh and Grand Rapids are therefore unused, stay sealed, and are run only after the next freeze tag.
- The Spokane sealed note (D-232) is off-limits to design, fitting and validation.
- A red-team review of the layer comes before the next freeze tag (model-freeze-3 or later), as in TURBO-BUILD §9.

## 0. One definition used throughout: the margin m

For option j in a cell, the **margin** is m_j = ln(R_j / H_j). Here R_j is the option's annualised return on total cost and H_j its hurdle (§4).

- **Rentals** (ADU, duplex, 3–4, 5–19, 20+ kept as rentals): R = stabilised net operating income ÷ total development cost, which is the yield on cost the current pencil test uses (model/src/proforma.ts).
- **For sale** (new single-family, lot split, owner-occupied duplex): R = ((sale value − total cost) ÷ total cost) annualised over the months from land purchase to sale. This puts for-sale and rental exits on the same "return on cost per year" basis. Capitalising rent at the hurdle would be the alternative; T1 shows both as a cross-check.
- **Expected return, for options that need relief or risk denial.** R is the expected annualised return on total cost: P × R_if_approved − (1 − P) × (money spent before the decision ÷ total cost), annualised over the same months (P from §5). For options built by right, P = 1.
- **Losses.** If the expected R is zero or below, the option's share is zero: no builder pursues an option expected to lose money. The log is taken only for R > 0.
- **Do nothing** has m = 0 by definition, which is the outside option. Rehab or keep is its own option with its own margin.

The current pencil test is a probit in this margin: the share of projects that pay is Φ(m/σ) (σ = yield_dispersion). A logistic curve with scale s = σ·√3/π has the same variance. That is an approximation, not an identity, so this memo does not claim the current test is an exact special case.

---

## 1. Choice rule

**Options.**
- (a) **Best option wins** in each cell.
- (b) **Multinomial logit** over all options, with do nothing as the outside option.
- (c) **Nested logit.** Top level: a keep nest (do nothing, rehab or keep the existing building) vs build. Within build: a 1–4 unit nest (new single-family, ADU, lot split, duplex, triplex or fourplex) and a 5+ unit nest (5–19, 20+, lot assembly for 20+).

**Evidence.**
- A winner-take-all cell flips wholesale at one margin. In most large counties the Building Permits Survey (BPS) shows several building types every year (§9). That favours a probabilistic rule.
- A plain logit (b) has the independence of irrelevant alternatives: a newly legal fourplex draws from each option in proportion to that option's share. Do nothing has by far the largest share, so most of the new fourplexes would come from "nothing", not from single-family homes. Legalising a product would then add output almost whether or not it beats single-family. That is the overstatement this layer is meant to remove.
- Nesting (c) makes a new 1–4 unit product draw mainly from the other 1–4 unit products on the same lots, single-family first. That is the substitution Paul describes ("a product gets built only where it beats the alternatives"; TURBO-BUILD §0).

**Recommendation: (c), the nested logit, as the primary design.**
- (b) is the registered alternative in T3; (a) is a diagnostic in the gap tables (T4).
- The nest scales and the within-nest scale s are estimated from the pre-2022 BPS type mix, out of sample (§9). They are **not** tied to σ, because σ was fitted to California ADU permits in 2022–2023 (assumptions/scenarios.yaml:yield_dispersion). Tying them would contaminate the rate check (§9.4).
- Each scale gets its own uncertainty draws (bootstrap over counties), like every other parameter.
- T3 adds an explicit **substitution test**: in the tuning cities where 2–4 unit permits rose after a reform (Minneapolis, Portland), did single-family permits fall by the amount the nesting implies?

**Data:** BPS county files by type (§9.1). U.S. Government work, public domain (pipeline/sources.yaml:census_bps_county); robots checked by the guard at every fetch.

**Labeled judgment:** the nest structure itself (which products share a nest).

---

## 2. Unit of decision

**Options.**
- (a) Parcels where parcel data exist.
- (b) Lot-type cells per county.
- (c) Cells everywhere, with parcel data used only to count lots into cells.

**Evidence.**
- Glassbox counts eligible lots from county parcel counts where they are usable and from ACS single-family homes elsewhere (D-042).
- It models the share of lots with room (5,000 square feet or more) with a fitted model (D-046). That model's errors are large in some urban counties (validation/eligible_lots_validation.json), and urban counties matter most for missing middle.
- Parcel coverage and licences differ by county. Choosing at parcel level in some counties and at cell level in others would make reforms incomparable.

**Recommendation: (c), with only the cuts the data support.**
- **Lot size.** One cut at 5,000 square feet everywhere (the lot-room model). A second cut at 10,000 only in counties with usable parcel data. The lot-room model's error range is carried into the cell counts as draws.
- **Existing use.** Vacant, or occupied single-family by structure age (ACS year built), as a proxy for teardown candidates.
- **Value band.** County terciles of home value (ACS).
- Each dimension's source is named below. Where a dimension has no source in a county, that county has fewer cells; nothing is invented.

**Data:**
- ACS 5-year (pipeline/sources.yaml:census_acs5_county; public domain; robots by the guard).
- FHFA land prices (pipeline/sources.yaml:fhfa_land_county, fhfa_land_tract; approved D-218).
- Parcel counts only where their licence is recorded (D-042).

**Labeled judgment:** the 10,000 square foot cut, and the structure-age proxy for teardowns (P1).

---

## 3. Option set: physical feasibility by lot type

This table is **physical and code feasibility only**. Zoning status (by right, relief, forbidden) is a separate layer per county (§5). Do nothing and rehab are separate options; 20+ units on small and medium lots require lot assembly.

| Lot type | Do nothing | Rehab / keep | New SF | ADU | Lot split | Duplex | 3–4 units | 5–19 units | 20+ units |
|---|---|---|---|---|---|---|---|---|---|
| Under 5,000 sq ft | yes | yes (if occupied) | yes | only with room (lot-room model) | no | yes | rarely (height, setbacks) | no | only by assembly |
| 5,000–10,000 sq ft (parcel counties) or 5,000+ (elsewhere) | yes | yes | yes | yes | where halves meet the local minimum lot size | yes | yes | wide or corner lots | only by assembly |
| Over 10,000 sq ft (parcel counties) | yes | yes | yes | yes | yes | yes | yes | yes | yes |

**Lot assembly** (combining adjacent lots for 20+ units) is an option with an added acquisition cost and lower odds of assembly (P3).

**Code and accessibility thresholds that change cost by product** (validation/turbo/t0_sources.json):
- **Model codes (IRC vs IBC).** The International Residential Code's stated scope is "one- and two-family dwellings and townhouses not more than three stories above grade" (ICC IRC page, read 2026-10-20). The IRC is "in use or adopted in 49 states", and the International Building Code in 50 (ICC pages). So under the model codes, a building of three or more dwelling units that is not townhouses falls outside the IRC's scope. Townhouses of up to three stories stay within it. As model codes they apply only as each state adopts them, and "some jurisdictions amend the code in the process" (ICC IBC page).
  - **Not read:** the IBC's own scope section (codes.iccsafe.org robots unreadable, HTTP 403) and Pennsylvania's adoption regulation (refused by the guard).
  - So "designed under the IBC-family provisions" for such buildings is an inference from the IRC's scope, not a quoted rule. It must be sourced from an official page (for example Pennsylvania Labor & Industry's Uniform Construction Code pages, through the guard) before T1 uses it.
  - The ICC adoption counts come from the ICC's own product pages.
- **Federal accessibility (Fair Housing Act).** HUD's regulation defines covered multifamily dwellings as buildings with "4 or more dwelling units if such buildings have one or more elevators". It also covers the "ground floor dwelling units in other buildings consisting of 4 or more" units (24 CFR 100.201, HUD, 2024 edition). Its design requirements apply to "covered multifamily dwellings for first occupancy after March 13, 1991" (24 CFR 100.205).
  - These are HUD's own regulations, read in the Government Publishing Office's official copy. HUD's web pages on the subject returned "not found" (404) at the addresses tried, and eCFR's page redirected to a bot check, so the CFR text is the HUD documentation cited.
  - A fourplex without an elevator therefore carries accessibility requirements on its ground-floor units; a triplex does not.
- **Single-stair rules** have a lever with a cost channel (docs/MODEL_AND_ASSUMPTIONS.md, optional lever scenarios), which T1 reuses.
- **Elevator rules for small buildings** are in the limits register as not modeled.

**Recommendation:** adopt the table as T1's starting point. Each "no" is a hard zero. Lot split and ADU use the existing lot-room and minimum-lot rules.

**Data:**
- Lot-room and eligible-lot estimates (D-042, D-046).
- Code cost steps: **no construction-cost study has yet been read and verified for the IBC, sprinkler, accessibility or elevator steps.** T1 must name one per step, check its terms through the guard, and cite it without copying. Until then each step is labeled judgment (P2).

**Labeled judgment:** every cell of the table, the lot-assembly odds, and the code cost steps (P2, P3).

---

## 4. Hurdle rate

**Paul's rule (P5, 2026-10-20):** H_j = T_0 + **k** × (T − T_0) + p_j, where T is the 10-year Treasury yield as published at the forecast date, T_0 is the yield at the calibration date the premiums p_j refer to, and p_j is the product premium (P4). Here **k, the rate pass-through, is a parameter with a range of 0.5–1.0** (a triangular distribution: 0.5, 0.75, 1.0; its draw median equals its centre, 0.75).

**Where the centre comes from (validation/turbo/t0_sources.json, read 2026-10-20):**
- **Long run, close to one for one.** In Duca and Ling's study of U.S. commercial real estate cap rates (Federal Reserve Bank of Dallas Working Paper 1504), required returns relate to cap rates "with magnitudes not far from the one-for-one theoretical effect". The same paper finds that risk premia move with credit conditions, and they do not split a Treasury change from a premium change (docs/EVIDENCE-BASE.md, K9).
- **Short run, less than one for one.** In October 2023 the Federal Reserve Board reported that cap rates "have not increased as much as real Treasury yields" (Financial Stability Report, October 2023). That comparison is with inflation-adjusted yields, while H uses the nominal 10-year yield; T3's test (§9.4a) is what settles the centre.
- **Midpoint.** Glassbox's horizon is five years, between the short and the long run. So the centre is the midpoint, 0.75. This is a reasoned centre from two pieces of evidence, not an estimate, and it is labeled so.
- **Brokerage sensitivities** (about 0.4–0.8 point per point) are closed-licence. They are context only and do not set the centre (K9, excluded list).
- The existing rate_passthrough parameter (0.3–0.7) is not used by the layer.

**Test (§9.4a).** The centre is tested against the building-type history before adoption, under a rule fixed now.

**Treasury source:**
- Treasury's daily par yield curve files, 1990 to date (pipeline/sources.yaml:treasury_daily_yields; terms in home.treasury.gov site policies; robots by the guard).
- Back-tests and retrocasts use only yields published by the origin date (existing as-of builds).

**What the premium contains, so nothing is counted twice.** The repository says the current small-builder premium "covers market, construction, financing and approval risk" (assumptions/levers/approval_clocks.yaml). In the choice layer:

| Risk | Where it enters |
|---|---|
| Approval risk: time and denial | cost (§6); not in the premium |
| Financing: loan rate and terms by financing class (1–4 residential, 5+ commercial) | cost (§6); not in the premium |
| Market and construction risk | premium |
| Exit liquidity: thin comps, appraisal gaps, small buyer pool | premium |

So p_j = market-and-construction premium + exit-liquidity premium. Paul gives p_j as **one total figure per product, in points over the 10-year Treasury, excluding approval and financing** (P4).

**Evidence.**
- The repository's evidence base (docs/EVIDENCE-BASE.md, K9) holds two verified estimates of a premium over the 10-year Treasury: an institutional apartment survey mean of 5.0 points (Duca and Ling 2020) and a long-run realised housing premium over bonds of 3.24 points (Jordà et al. 2019).
- Both include risks that this layer prices as costs, so they are shown to Paul as reference ranges, not used as the base.
- No open, keyless series of product-specific required returns was found. Brokerage cap-rate surveys are closed-licence and context only (K9, excluded list).

**Size and approval risk:**
- Size enters through financing class (cost) and exit liquidity (premium).
- Approval risk enters only as cost.

**Data:** Treasury as above; K9 for reference only.

**Labeled judgment:** p_j by product (P4). The pass-through k has a centre reasoned from evidence and is tested in T3 (§9.4a).

---

## 5. Zoning: three categories, and relief (Paul's rule, 2026-10-20)

**Paul's rule (resolves P7):** every option on every lot type falls into one of three categories.

| Category | Meaning | Odds |
|---|---|---|
| 1. Legally forbidden | state law, a recorded deed restriction, a floodway, or no legal approval path | **zero**; no workaround |
| 2. Not allowed today, legal relief path exists | variance, special exception or rezoning | **small, and taken from evidence, never assumed**. Until evidence is found and verified, a category-2 option is not given odds by judgment; it stays out of the choice set and the gap is reported |
| 3. By right | allowed under current rules | 1 |

**5+ units on ordinary single-family lots: category 1 by default.**
- Rezoning a single lot to multifamily is legally vulnerable as spot zoning in Pennsylvania. The Commonwealth's own planning guide describes unlawful spot zoning as "a singling out of one lot or small area for different treatment" (DCED, *Zoning*, Planning Series #4, 10th edition, April 2015, p. 24, read 2026-10-20; validation/turbo/t0_sources.json). This makes such rezonings legally vulnerable; it is not an absolute bar.
- Pennsylvania appellate opinions were not read for this memo; the DCED guide is the official summary cited.
- Other states' doctrine varies. Each state's default is set from its own official sources before the layer runs there; until then the Pennsylvania default is used and labeled.

**The only route into category 2 for 5+ units on single-family lots: objective rezoning markers.**

| Marker | Measurable today from permissive data? | Where it is not |
|---|---|---|
| Lot size or assembled site at or above a stated threshold (P7) | **yes, only in counties with usable, licensed parcel data** (parcel lot areas; D-042) | elsewhere: not measurable, so the option stays category 1 (the lot-room model gives only the share of lots of 5,000 sq ft or more, D-046) |
| Edge of a commercial corridor (the lot adjoins a commercially used parcel) | **yes, only where those licensed parcel files carry land-use codes**; adjacency is computed from parcel geometry | elsewhere: not measurable (Glassbox's commercial-land input is a county count of commercial parcels, not adjacency), so category 1 |
| Comprehensive-plan support for higher density | **no**: no permissive, machine-readable source of comprehensive-plan land-use designations was found | not measurable, so category 1 everywhere until a source with checked terms is found |

**Current status by county for 2–4 units and other products.**
- Pennsylvania: the local implementation tracker's records for its large towns (assumptions/local_implementation/42.json, W4; D-109), and each bill's reform-reach data.
- Elsewhere: a national zoning dataset only if T1 finds one whose terms allow automated use, checked through the guard first. None is relied on here.
- Where no source exists, the product's category is unknown. It is labeled and run both ways (category 2 and category 3) as a reported range, not silently assumed.

**How relief odds enter (category 2).**
- Odds depend on the kind of relief and the type of place, from evidence. They enter once, through the option's expected return (§0).
- The decision to apply follows profit through the choice rule. The odds themselves do not rise with profit (P12, approved as written 2026-10-20), to avoid counting profit twice. A margin-dependent form, solved by iterating until odds and margin agree (a fixed point), is the T3 alternative.
- **Evidence:** no published approval rate by relief type with open, automatable data was found and verified for this memo. Approval rates published by some cities' zoning boards are a T1 search item, each checked for terms before use. Until such evidence exists, category-2 options have no odds (above).

**Data:** licensed parcel files for lot area, assembly and land-use adjacency (D-042); the PA tracker and reform-reach files; the DCED guide for the Pennsylvania doctrine.

**Labeled judgment:** only the lot-size or assembly threshold for 5+ units (P7). The categories are Paul's rule; category-2 odds come from evidence, not judgment.

---

## 6. Ease and complexity: each factor once

| Factor | Enters as | How |
|---|---|---|
| Time to approve | cost | carrying cost of land and pre-development spending over the approval months, at the construction loan rate (approval-clock lever terms, assumptions/levers/approval_clocks.yaml) |
| Probability of denial | cost | (1 − P(relief)) × pre-development spending, inside the expected outcome (§5) |
| Code complexity (IRC/IBC model-code step at 3+ units (IBC scope not read, §3), sprinklers, accessibility at 4+ units, elevators, single stair) | cost | per-unit hard-cost steps by product (§3) |
| Financing | cost | loan rate and terms by class (1–4 vs 5+) |
| Exit liquidity | premium | inside p_j (§4) |
| Builder effort and management burden | premium | inside p_j (§4) |

**Consequences:**
- Today's approval-clock lever moves a judged share of the premium for permit-timing risk (approval_clocks.yaml:ac_permit_risk_share). In this layer that share is zero, because timing is a cost.
- A T1 test checks that no factor id appears in both the cost list and the premium's stated contents.

**Data:** the approval-clock lever's sourced terms (repository); code cost steps per §3.

**Labeled judgment:** pre-development money at risk (P8); exit liquidity sits inside P4.

---

## 7. Capacity limits

**What exists:**
- Demand absorption, the share of feasible homes the market takes up, with a floor of 0.4–0.6 (assumptions/scenarios.yaml:demand_absorption_floor; docs/EVIDENCE-BASE.md K8).
- A programme capacity for office conversion (D-145).
- Paul's direction for project choice: "Make the demand cap an explicit, uncertain assumption that allows for latent demand" (D-216).

**Recommendation: three limits, in this order.**
1. **Lot inventory per cell (identity).** A cell cannot change the use of more lots than it holds. If a cell's chosen builds exceed its lots, the excess returns to do nothing in that cell. There is no reallocation across cells.
2. **Demand cap, explicit and uncertain, allowing latent demand (D-216).** Absorption gets a drawn range that can exceed today's market take-up where vacancy is low. It replaces "absorption as now".
3. **Builder capacity per county (measured).** The maximum year-over-year growth of total permits by county size class, from tuning rows only (BPS 2000–2025 in the repository, rows up to 2021 for the rate check; sealed county-years dropped, D-151). The choice of upper percentile (for example the 95th) is labeled judgment.
   - If Paul says capacity differs by product (P9), the cap applies within the build nest by product as well.

**Data:** BPS county files in the repository; vacancy and jobs inputs of the existing demand block.

**Labeled judgment:** the latent-demand range (P10), the capacity percentile, and product-specific capacity (P9).

---

## 8. Integration and anchoring

**What exists today.**
- For a reform scenario: eligible lots × the share that pencil (σ) × uptake × ramp × absorption.
- The baseline is a statistical forecast of permits. Glassbox does not forecast the housing cycle (docs/MODEL_AND_ASSUMPTIONS.md limit 37).
- The fee and parking levers scale the baseline and carry its errors (limit 23; D-216). Parking and fee effects could run high or low. Higher parking costs would make the effects larger; fee savings that partly go into land prices would make them smaller. Net direction uncertain.

**Options.**
- (a) Replace pencil and uptake.
- (b) Sit between eligible lots and ramp and absorption.
- (c) Report beside the model.

**Recommendation: (b), anchored at the origin.**
- **Constants.** Each option gets a **county** constant, set so that, at the origin, current-law choice shares reproduce that county's own building-type mix over the three years before the origin (BPS; origin-safe). One flow scalar per county cannot match four type shares, so the constants are explicit. The nest scales are shared and fitted leave-one-state-out (§9.3). County-group constants are used only where a county's own mix is too thin (fewer than 20 homes in a type over the three years), with the county residual reported.
- **Do-nothing normalisation.** The do-nothing share is set from lot turnover: the share of a cell's lots that change use or are rebuilt in a year. ACS year-built gives a measured range where it supports one; otherwise it is labeled judgment. Reform increments depend on this normalisation, so T3 reports their sensitivity to it.
- **Banned products.** Where a product is not allowed today, it has no observed share to calibrate its constant. Its constant is borrowed from the nearest county group where it is allowed, labeled, with that borrowing's spread in the draws. The legalisation increment (the Portland case) therefore rests partly on judgment, and the brief says so.
- **Anchor fixed at the origin.** Constants are not re-fitted each year. Through the horizon, changes in the Treasury path, costs or prices move the margins and so the totals. That is the testable rate mechanism the spec asks for.
  - It interacts with limit 37 and the economy selector. Under a non-typical economy (expansion or downturn), the layer uses **either** the economy's baseline multiplier **or** its own response to that economy's rates and costs, never both. The recommendation is the multiplier, until T3 shows the rate response does better; the choice is registered before T3.
  - Whether that response improves bust-year and expansion-year error is exactly what §9.4 and §9.6 test against the builder rule (D-178).
  - If it fails, the layer is re-anchored to the baseline each year (no rate response), and limit 37 stands unchanged.
- **Baseline.** The current statistical baseline is kept as the origin level, so the layer inherits its low bias (limit 23), which is disclosed. Every scenario's increment = Σ over cells of (reform shares − current-law shares) × the same flow and draws.

**Data:** BPS type mix (§9.1); ACS year built.

**Labeled judgment:** borrowed constants for banned products, and the do-nothing share where ACS does not support it (P11).

**Compute.** About 3,100 counties × up to 18 cells (parcel counties: 3 lot bands × 2 uses × 3 value bands) × 10 options × 1,000 draws is roughly 560 million option evaluations per run. That is feasible in the TypeScript model in minutes if it is vectorised by option. T1 measures it before adoption.

---

## 9. Validation plan for T3

1. **Data: BPS by building type, county, annual.**
   - Census documents county annual files with buildings, units and valuation for items 101, 103, 104 and 105, each as "estimates with imputation" and "reported only" (County ASCII documentation, dated February 9, 2022). The repository's adapter reads them as 1, 2, 3–4 and 5+ unit structures from the imputed estimates (adapters/national/census_bps.py).
   - That documentation says annual county files run "1991 Forward". The file directory also lists co1990a.txt, through co2025a.txt (read 2026-10-20). **T3 starts at 1991**, and uses 1990 only after its layout is checked.
   - BPS tabulates "2 units, 3 and 4 units combined, and 5 or more". Its one-unit category includes "row houses, and townhouses" (BPS definitions). So townhouse and lot-split products are scored in the 1-unit count.
   - The 1990s county files were already read for E-137 (D-177), and T3 reuses that pipeline.
2. **Breaks.**
   - G0 (D-206; validation/g0/g0_summary.json) confirmed universe changes in 2004 and 2014, a sample redesign in 2022, an annually updated universe from January 2023, and an imputation change in 2025.
   - **Before any 1991–2003 row is used,** a G0-style audit reads Census's methodology documentation for universe changes in those years, through the guard.
   - Each metric is reported on all rows and on the stable-reporter subset (E-155: low imputation, units reported every year).
3. **Out of sample, origin-safe.**
   - Leave-one-state-out for the nest scales; county constants from each county's own pre-origin mix (§8); rolling origin by start year for levels.
   - Inputs as published by each origin; widths from rolling-origin pools (E-157).
   - Sealed county-years are dropped (D-151), the locked set is never read, and masked states are pass or fail only.
4. **Rate check (2021→2023), not fitted to it.** Every parameter that enters the layer, and its fitting window:

| Parameter | Window | Status for the check |
|---|---|---|
| Nest scales, option constants | BPS rows before 2022 | clean |
| Hurdle | Treasury as published × pass-through k + p_j | **k's centre is informed by evidence published in 2023 about the rate rise** (the Fed's October 2023 report), so the check is labeled "not fitted, centre informed after the event"; the k test (§9.4a) uses years before 2022 only |
| p_j | Paul's judgment, given in 2026 | **informed by 2022–23 experience**: the check is labeled "not fitted, judgment given after the event" |
| σ | California ADU 2022–2023 | **not used** in the layer (§1) |
| Costs, fees, prices | as published by the origin | clean |
| Builder-capacity cap (§7) | BPS rows up to 2021 for the check (2000–2025 otherwise) | clean once refitted |
| ACS year built (do-nothing normalisation, teardown proxy) | the ACS vintage published by the origin | clean |
| Paul's inputs P2, P6, P8, P10, P11, P12 | judgment given in 2026 | **given after the event**, as p_j |

   - The check scores the change in total permits and in the 5+ share from 2021 to 2023 by state, on the stable-reporter subset, because the 2022 and 2023 breaks fall inside the window.
   - **Rule:** observed change inside the layer's 80% range in at least 70% of scored states (count rule fixed now), **and** an interval score (a single number that rewards a narrow 80% range and penalises outcomes outside it) for the layer score better than the builder rule's (D-178) on the same states.
4a. **Rate pass-through test (Paul's P5).**
   - Run the layer with k fixed at 0.5, 0.75 and 1.0 on the rolling-origin back-test of building-type shares and levels, using start years before 2022 only (origin-safe; as-of Treasury yields).
   - **Rule, fixed now.** "Beats" means a better weighted interval score on the building-type back-test by more than a margin for building-type scores, registered under D-207's procedure before any k run, after the 2-standard-error guard. Then:
     - neither end beats 0.75: the centre stays 0.75;
     - exactly one end beats 0.75: the centre moves halfway to that end (0.625 or 0.875);
     - both ends beat 0.75: the centre stays 0.75 (the evidence points both ways), as signed off on 2026-10-20.
     The range stays 0.5–1.0 in every case.
   - The 2021→2023 check (4) is then run once with the chosen centre.
4b. **No apartments on single-family streets (Paul's check).**
   - **Unit test (by construction):** the layer places zero 5+ unit buildings in any category-1 cell (ordinary single-family lots without a measured marker), in every run.
   - **Back-test against building-type history:** in counties where at least 80% of homes are in single-unit structures (ACS units in structure, B25024), the layer's current-law 5+ unit share of permits over each back-test horizon may exceed the county's observed BPS 5+ share for the same years by no more than 2 percentage points in the median county, and by no more than 5 points in 90% of those counties.
   - **Reforms:** for every reform scenario, the 5+ units drawn from single-family-lot cells are reported separately. Any increase outside marker cells fails the run.
   - Fixed now, before any result.
5. **Retrocasts (tuning cases, not evidence):** Portland, Minneapolis, Austin, Houston and the California ADU case, against the current model.
   - G0's caveat applies: Portland's missing-middle uptake may include conversions while it is scored on new 2–4 unit buildings, which bears on the "about 8× high" target.
   - Raleigh and Grand Rapids: no freeze-1 pre-registration exists (D-235, b82b1b2), so both are unused and stay sealed. They are pre-registered and scored only after the red-team review and the next freeze tag (model-freeze-3 or later). The Spokane sealed note (D-232) is never read.
6. **Benchmarks and gates.**
   - Comparators: the current model, persistence (last year's type mix and level), and the builder rule (D-178).
   - Gates: D-211 (fixed margins plus a 2-SE guard: a change counts as worse unless it is within the fixed margin and also more than two standard errors from a real loss) with D-191's values beside.
   - Margins for building-type shares do not exist yet. They are fixed under D-207's procedure and registered before any T3 result.
   - The layer is adopted only if it passes. Goldens change only through the adopted experiment, with a field-by-field report.

---

## 10. Questions for Paul (builder input, recorded as expert validation)

Answers apply to every state unless Paul gives regional values. T3 checks them by state.

- **P1.** Is 10,000 square feet a useful second lot-size cut where parcel data exist? Is a house's age (for example, built before 1950) a fair proxy for a teardown candidate?
- **P2.** In your experience, what does each code step add per home, as a low–high range: going from a duplex to a triplex (from the residential code to the building code used for larger buildings), sprinklers, ground-floor accessibility at four units, and an elevator? (The legal rule itself will be sourced from official pages, not asked of you.)
- **P3.** Which cells of the §3 table are wrong? How often can a builder assemble adjacent lots for 20+ units, and at what extra cost?
- **P4.** Total required return over the 10-year Treasury, in points, **excluding approval and financing costs but including exit difficulty**, for: single-family for sale; 2–4 units; 5–19 units; 20+ units. Give a low, typical and high value for each. For reference, the evidence base shows 3.2–5.0 points with all risks included.
- **P5 (decided, 2026-10-20).** Pass-through is a parameter, 0.5–1.0, centred at 0.75 from published evidence, and tested in T3 (§4, §9.4a). No further answer needed.
- **P6.** Category-2 odds must come from evidence, not judgment (your rule). Do you know of recorded approval data we could use, such as zoning hearing board decisions a county or city publishes, for variances, special exceptions and rezonings?
- **P7.** For 5+ units on single-family lots, what lot or assembled-site size counts as an objective rezoning marker (for example, half an acre or more)? (Your three-category rule itself is recorded as decided, §5.)
- **P8.** Money at risk before a zoning or permit decision (design, applications, legal), per project, by product: a low–high range.
- **P9.** Does a small builder's yearly capacity differ by product, for example fourplexes vs single-family homes a year?
- **P10.** Where vacancy is very low, how much more would the market absorb than it does today (latent demand), as a percentage range?
- **P11.** Roughly what share of single-family lots in a typical county is rebuilt or changes use in a year, as a range?
- **P12 (approved as written, 2026-10-20).** Approval odds depend on the kind of relief and the place; profit acts through the decision to apply (§5).

---

## 11. What happens next

Paul signed off this memo on 2026-10-20 (with the P5 change); T1 to T5 (TURBO-BUILD §3–§7) follow. Every choice above that changes a production number is pre-registered as an experiment, gated under D-211, reviewed and logged before adoption.
