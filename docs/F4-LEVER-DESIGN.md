# F4 Lever Design: evidence register and build plan for the 13 "coming later" levers

Decision D-373 (revised after independent review). Machine-readable register: `levers/f4/levers_f4.yaml`, checked by `tests/python/test_levers_f4.py` (every input's central value and range below must match the register).

**What this is.** Before any model code is written for the 13 levers marked "coming later" in `app/lib/levers.ts`, this page fixes, for each lever: what it changes and which model part it acts on, every input with its label, source, central value and range, the checks it must pass (including a written pass or fail rule for every published comparison), its disclosure text, and its dependencies and build wave.

**Values rule.** Every central value, range and check threshold comes from the sources listed with it, or is labelled assumed. None was chosen, moved or narrowed after looking at a retrocast, an E-series result, a blind test or any other scored validation result. Sealed material was not opened. One exception is stated, not hidden: the lot-size lever's existing split mechanism was tuned on the Houston T5 case (E-093, E-096, E-098; D-129), and six of its parameters come from that case's overlay; they are carried unchanged and disclosed (Section 4.4).

## 1. Rules for every lever

**Input labels.** **measured**: counted in an open dataset. **borrowed**: a figure from a published study, a statute or another place. **assumed**: no source read gives it; a judgment with the widest honest range. An input counts as read (`verified: true`) only when its value was read from the source, in the repository or through `pipeline/source_access.py`, and frozen in the register; anything not read is labelled assumed. A measured input whose dataset is named but not yet read has the status **to be measured, not yet read** and no number.

**Fetch rule (second review).** From now on F4 work makes no direct `register_gated` calls: a host is fetched only when `pipeline/sources.yaml` or `pipeline/access_extra.yaml` already records its terms basis.

**Model parts.** Site inventory and eligibility (`eligibility.ts`, `siteInventory.ts`, `lotSizeCap.ts` channel 1, the TOD stop table); builder economics (`proforma.ts`, `approvalClock.ts`, `singleStair.ts`, `runFeeBenchmark`, `runParkingBenchmark`); uptake (`scenario.ts` `adoptionIncrement`, `runAduBenchmark`, `runMissingMiddleBenchmark`); reach (`exclusions.ts` `reformReach`, coverage shares).

**Official settings (coordinator ruling C1).** Model code changes are allowed: D-370 lifted the freeze and freeze 4 is a full re-freeze. At official settings every published figure must be identical in value (workspace and answer bundles, district figures, every `combos.json` cite). Run IDs and the model code hash change. Freeze 4 then republishes every run, bundle, `combos.json` cite, law-package pin and golden under one decision row.

**Checks every lever must pass.**
- At official settings every published figure is identical in value.
- Other scenarios unchanged: a lever's run changes only the scenario it acts on (place exclusion excepted, as today).
- `combos.json` unchanged at official settings.
- Same seed gives identical results; P10 ≤ P50 ≤ P90; counties and districts sum to the state.
- Output ≥ 0; homes added never exceed the lots or homes the setting reaches.
- Every new parameter has a source or a judgment label and passes the assumptions validator.

**Full model against the fast estimate.** Every discrete setting is a stored full run. A continuous setting (or a user setting with a range) gets grid runs plus held-out runs. The straight line between stored runs is shown only where, at every held-out setting, (1) the error of the statewide five-year median is at most one tenth of the full run's P10 to P90 width, and (2) every county whose full-run P90 exceeds 10 homes has an error of at most one fifth of its own P10 to P90 width. Otherwise grid points are added, or the lever shows full runs only. **Stated openly:** the live levers' measured errors (D-350: at most 0.3% fee cut, 7.1% transit distance, 1.0% ADU size) were visible to the author when the one-tenth rule was written; the rule rests on one principle (approximation error small next to the stated uncertainty).

**Published comparisons.** Every comparison uses the EVIDENCE-BASE consistency rule on the quantity the lever implies: it fails if the lever's central value lies outside the published range, or its P10 to P90 band excludes the published centre, or (three or more estimates) its band is narrower than their interquartile range. A failure puts an on-screen label beside the result ("disagrees with published evidence: see limits") and a line in the limits. It never triggers a re-tune.

**Draws (D-384).** The frozen central value of every new F4 input is the median of its draws: each new ranged input is drawn from a two-piece uniform, half the mass between low and central and half between central and high. Existing published parameters keep their distributions. The setbacks shares in 4.5 are evaluated with these draws (the D-373 triangle shares kept there as history). Central values are unchanged.

**Evidence label (coordinator ruling M11).** An on-screen label "assumption-driven: shows direction, not size" sits beside any result whose spread is driven by an input marked as such in the register: design_standards, by_right, opt_out, adu_per_lot's California second-unit share, owner_occupancy's blocked share, and the lot-shape inputs of setbacks and max_stories. The opt-out share, the hearing approval odds and the design premium are user settings, shown with their ranges.

## 2. Sources read for this register, how each host was cleared, and what stayed unreadable

Read and frozen in the register:
- **Census SOC**, multifamily units completed by square feet (`mfu_squarefeet_cust.xls`, SHA-256 403be17c…1e17). Cleared at fetch time by the census.gov terms basis already in `pipeline/sources.yaml`. The area is **gross**: all floors on exterior dimensions divided by the units in the building, so common areas are included. Published median (sheet MFUMedAvgSqft), all units: United States 2021 1,046, 2022 1,017, 2023 1,006, 2024 1,006, 2025 1,004; Northeast 2021 1,039, 2022 989, 2023 942, 2024 857, 2025 864 sq ft.
- **Census 2020 Gazetteer**, county subdivisions (SHA-256 2225787f…0c66). Cleared by the same recorded census terms basis; recorded afterwards as `census_gazetteer_cousubs`. 2,573 Pennsylvania rows, one of them Lake Erie water with no land (dropped): 2,572 county-subdivision rows forming 2,560 municipalities, 12 of them in more than one county.
- **City of Seattle OPCD, 2024 ADU Annual Report** (SHA-256 70915fa9…6289). **Cleared by a direct `register_gated` call**, not by a recorded host row: the Terms of Use page and then the report were read under that basis, and the `seattle.gov` rows in `pipeline/access_extra.yaml` were written after the reads (robots checked by the guard). Exhibit 4: 798 ADUs in Neighborhood Residential zones, 18 (2%) on lots that already had one, 182 lots built two at once; Exhibit 5: 28 of 353 ADU-only sites built two.
- **HB 2185 § 602(d)** (repository bill text, no fetch).
- **Census 2020 PL 94-171, Pennsylvania** (`pa2020.pl.zip`, SHA-256 2d33a7da…26ae) and **ACS 2020-2024 B25024** (`acsdt5y2024-b25024.dat`, SHA-256 26ff26c6…d2ef), read on 2026-11-10 (D-381) by `python -m adapters.national.census_cousub_reach freeze` through `pipeline/http.py` and the guard, cleared by the recorded census terms basis; source `census_cousub_reach`. Frozen in `data/frozen/census_cousub_reach/` (listed with SHA-256 in `data/frozen/manifest.json`): 2,572 county-subdivision parts, 2,560 municipalities, 13,002,700 residents, 5,806,452 homes, 3,287,467 single-family detached; each county's parts sum exactly to its population, land and B25024 totals. On whole municipalities, the largest building § 602(d) allows is four homes in 1,102 municipalities, three in 108, two in 158 and none in 1,192.

Probes that gave no value: **portal.ct.gov** (the state privacy page, twice, and a content search for the opt-out record) under a direct `register_gated` basis; portal.ct.gov has no recorded terms basis, the search was a content search, not terms reading, and nothing from it is used (the release-archive rows say so). Census index pages (to find the SOC table). eScholarship and data.ca.gov were refused by the guard before any request.

Unreadable or closed:
- **HCD APR parcels, D-051 tuning split** (California's second-unit share): data.ca.gov's robots file disallows the datastore path for the project User-Agent, and Paul declined a request to HCD (2026-11-10). The share stays assumed (0.1, range 0 to 0.3) under the assumption-driven label; no further HCD reads.
- **Connecticut opt-out record** (Public Act 21-29): no official URL found.
- **Manville, Monkkonen, Gray and Phillips (2023)**, hearing delay: eScholarship's robots file answers 403; the publisher has no recorded open terms basis.
- **California SB 13 (2019), AB 976 (2023) and the 4-foot ADU setback cap**: leginfo answers automated requests with 403.

## 3. Summary

| Lever | Model part | Inputs (labels) | Lever check | Needs model change | Depends on |
| --- | --- | --- | --- | --- | --- |
| adu_per_lot | Site inventory (ledger), uptake | second-ADU rate (borrowed, Seattle); California second-unit share (assumed); unit cost and rent (borrowed) | 0 gives zero; 2 ≥ 1; rate 0 makes 2 equal 1 | yes | lot ledger (D-288, D-367); ADU types (D-175) |
| owner_occupancy | Uptake, reach (ADU runs only) | renter share (measured); adopting share (borrowed, two readings); blocked share (assumed); owner-lot drag (assumed) | allowed ≤ barred; renter share 0 makes them equal | yes | ADU benchmark; local ADU law (D-109) |
| max_stories | Site inventory, builder economics | lot bins (measured); gross floor area per home (measured, SOC basis); coverage, principal rear setback, fourth-story premium (assumed); second stair (borrowed) | official through the same lot-fit, ratio 1; non-decreasing in stories | yes | setbacks (shared lot-fit); single_stair |
| min_lot_size | Site inventory, builder economics, uptake | lot-size lever file (borrowed; Houston-tuned); sewered and binding shares (assumed, existing) | smaller cap ≥ larger cap; existing variants identical | yes (variant table in model/src) | lot-size lever (D-114) |
| setbacks | Site inventory | training-split lot bins (measured); ADU footprint and 4 ft cap (borrowed); within-bin shape, house footprint and shape, setbacks, lot shape, separation (assumed) | g = 1 at official; bill setting gives g = 1 at central values (house width binds); smaller setbacks never lower g | yes | max_stories (shared lot-fit); lot room (D-046), not refit |
| single_stair | Builder economics, site inventory | single-stair lever file (borrowed, measured, some judgment) | channel A at 4 ≤ 5 ≤ 6 stories; existing variants identical | yes (variant table in model/src) | single-stair lever (D-122, D-126) |
| parking_per_home | Builder economics | spaces required (assumed); share dropped (borrowed); cost per space (borrowed) | cap 0 is official; cap ≥ requirement gives zero; non-increasing in cap | yes | parking benchmark; HB 2185 market parking (D-093) |
| fee_amount | Builder economics | fee level (borrowed); PA documented fees (measured); output response (borrowed) | $0 gives zero; non-decreasing in amount | no (run-time pin) | fee benchmark |
| reach_population | Reach | land area by municipality (measured); 2020 population and homes by municipality (measured, read and frozen, D-381); alternative-reading share (assumed) | non-increasing in threshold; municipal sums equal county | yes (exclusions.ts; tiers in benchmarks.ts) | place exclusions (D-093) |
| tod_frequency | Site inventory (stops) | GTFS stops (measured); headway rule (borrowed); TOD rate (borrowed) | longer headway gives a superset of stops; rail-only labelled | no (adapter and flag) | TOD benchmark (D-050, D-239, D-247) |
| opt_out | Reach | opt-out share, restrictive-town odds, floor credit (assumed) | share 1, floor 0 gives zero; monotone | yes | reach_population (same file) |
| by_right | Builder economics, uptake | approval odds, extra months, deterrence, permit-risk share (assumed) | hearing ≤ by right; odds 1, months 0, deterrence 0 nests | yes | approval-clock lever (D-116); design_standards; starts after D-375 |
| design_standards | Builder economics | design premium, review share, time share (assumed) | local review ≤ official (objective) | yes | by_right (shared terms); starts after D-375 |

## 4. The levers

Each section gives (1) what it changes and where, (2) inputs, (3) checks, (4) disclosure with bias, (5) dependencies. For every lever, its values came from the sources listed, not from validation.

### 4.1 adu_per_lot: ADUs per lot (0, 1 or 2)

1. **What it changes.** How many ADUs one lot may hold. Acts on the **site inventory** (`siteInventory.ts` `runLedger`, `aduLedgerCase`: a status for a house with two ADUs) and **uptake** (a second-unit hazard in a new `model/src/aduRules.ts`, wired into `runAduBenchmark` by the integrator). Setting 2 adds a second-unit increment: first-ADU hazard × relative rate × (1 minus California's second-unit share). The California removal applies only to this increment, so setting 1's figures are unchanged.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `f4_second_adu_relative_rate` | borrowed | Seattle 2024 ADU report: 28 of 353 ADU-only sites built two (central); 18 of 798 ADUs added to lots with one (low); 182 two-ADU lots of 598, redevelopment included (high) | 0.08 | 0.02 to 0.3 |
| `f4_ca_second_unit_share` | assumed | Judgment; the HCD parcel source was refused by robots and Paul declined a request to HCD | 0.1 | 0 to 0.3 |
| `adu_types_cost_ratio_attached` | borrowed | Existing `adu_types_*` ratios | per source | as recorded |

3. **Checks.** Setting 1 is official (figures identical). Setting 0 gives zero ADU increment. Setting 2 ≥ setting 1 everywhere; with the rate at 0, or the California share at 1, they are equal. ADUs never exceed 2 × lots with room; lots are conserved. **Published comparison:** none available (Seattle sets the input, so comparing with it would be circular). **Error bar:** three full runs.
4. **Disclosure.** "A second ADU per lot uses Seattle's 2024 share of ADU-only sites that built two (8%). California's reference rate already includes some second units; an assumed share (0 to 30%) is removed from the second-unit increment only." **Bias: high**, because Seattle is a strong market where most two-ADU lots come with full redevelopment.
5. **Dependencies.** Lot ledger (D-288, D-367); ADU types (D-175). Wave 1, group H.

### 4.2 owner_occupancy: owner must live on site

1. **What it changes.** Whether an ADU bill lets towns require the owner to live on site. HB 2186 § 6305(10) and SB 1346 § 603.2(l) bar it, so the official setting is "barred". The lever acts on **ADU runs only** (HB 2185's own bar, § 603(a)(6), is not touched). Family-only rules are a separate clause (HB 2186 § 6305(11), familial relationship) and are not part of this lever. Acts on **uptake** and **reach** through an owner factor (1 minus renter share × blocked share × adopting share) in `aduRules.ts`, the terms `localLawShare` already uses for current law. The source line in `app/lib/levers.ts` is corrected in this branch.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `renter_share_detached` | measured | ACS B25032 by county | per source | ACS margins |
| `f4_owner_rule_adopting_share` | borrowed | Two readings: New Hampshire OPD 2024 survey, 179 of 227 (0.79); Pennsylvania tracker, owner-only rules in 7 of 20 towns (0.35; 12 more family-only, under the separate clause) | 0.55 | 0.3 to 0.85 |
| `adu_owner_rule_blocks_share` | assumed | Existing judgment parameter | 0.75 | 0.5 to 1 |
| `f4_owner_rule_owner_lot_drag` | assumed | Judgment; no estimate read | 0 | 0 to 0.15 |

3. **Checks.** "Barred" is official. "Towns may require" ≤ "barred". Renter share 0 and drag 0 make them equal. Adopting and blocked shares at 1 with drag 0 leave rented lots adding nothing. New Hampshire's current-law path and every non-ADU scenario are unchanged. **Published comparison:** none available. California removed owner rules for ADUs (SB 13, 2019, through 2024; made permanent by AB 976, 2023), but no study isolates the effect and the statute text could not be read. **Error bar:** two full runs per ADU bill.
4. **Disclosure.** "Where an ADU bill would let towns require owners to live on site, the model removes ADUs on rented houses by an assumed blocked share and an adopting share between Pennsylvania's tracked towns (35%) and New Hampshire's survey (79%)." **Bias: unknown**; the zero central owner-lot drag leans high.
5. **Dependencies.** ADU benchmark; D-109. Wave 1, group H.

### 4.3 max_stories: maximum stories

1. **What it changes.** The height limit for 2 to 6 home buildings. Acts on the **site inventory** and **builder economics** through a new lot-fit function (`model/src/lotFit.ts`): f(stories, setbacks) = mean homes that fit per project over the lot-area bins, capped at homes per lot, with homes sized at the published gross floor area (no separate circulation share, so nothing is counted twice). Every setting, the official one included, goes through f, and the run uses homes per project × f(setting) ÷ f(official), so the official figures are unchanged. Homes per project are capped at the building's largest size: min(homes per project × f(setting) ÷ f(official), maxUnits) (ruling F2). A height permission is optional, so above 3 stories a second stair and corridor, and a fourth-story structural premium, are costed on the taller form (`storyCostFactor` in `lotFit.ts`, group F), and the builder takes the better of the 3-story and taller forms (`chooseStoryForm`: the higher share that pencils, with that form's homes), so a height permission never lowers homes; `storyCostShare` reports the share of projects using the extra height; the integrator applies it to hard cost in `runMissingMiddleBenchmark`, so group E's `proforma.ts` is not touched. The second stair is skipped when the single_stair setting covers that height.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `lot_area_bins` | measured | Training-split parcel bins (`validation/lot_size_cap_bins.json`); no refit on the D-046 truth counties | per source | per class |
| `f4_gross_sqft_per_home` | measured | Census SOC, sheet MFUMedAvgSqft: United States 2025 published median (gross); low end just under the Northeast 2024 median (857), high end just above the United States 2023 for-sale median (1,345); 1,400 closes the third bin (1,200 to 1,399) | 1004 | 850 to 1350 |
| `f4_max_building_coverage` | assumed | Judgment; no Pennsylvania survey | 0.35 | 0.25 to 0.5 |
| `f4_local_principal_rear_setback_ft` | assumed | Judgment (coordinator ruling, D-382): the 2 to 6 home building's own rear setback, not the ADU's; 15, 25 and 35 ft as Part A's yards where a bill is silent | 25 | 15 to 35 |
| `f4_cost_premium_above_3_stories` | assumed | Judgment (structure, stairs excluded) | 0.03 | 0 to 0.1 |
| `ss_cost_saving_share` | borrowed | Pew (2025) via the single-stair lever file: second stair and corridor | 0.095 | 0.06 to 0.13 |

3. **Checks.** At 3 stories f(official) ÷ f(official) = 1, so figures are identical. Homes per project are non-decreasing in stories and never exceed homes per lot. Floor area never exceeds stories × lot area × coverage. At 4 stories the taller form carries the second-stair cost unless single_stair is at 4 or more; the better of the two forms is taken, so missing-middle homes are non-decreasing in stories by construction (tested with synthetic pro-forma inputs). Homes per project never exceed the building's largest size. Full run (mandatory): missing-middle homes non-decreasing in stories. **Published comparison:** none available. **Error bar:** one full run per setting.
4. **Disclosure.** "Whether a building fits rests on an assumed coverage limit and typical lot, with homes sized at the published gross floor area; Pennsylvania's local height and coverage rules were not surveyed. Results are relative to the 3-story official fit." **Bias: unknown.**
5. **Dependencies.** setbacks (same function); single_stair (second-stair cost). Wave 1, group F.

### 4.4 min_lot_size: minimum lot size

1. **What it changes.** A cap on the smallest lot towns may require (3,000, 5,000 or 10,000 sq ft). Acts on the **site inventory**, **builder economics** and **uptake** through `lotSizeCap.ts` `runLotSizeCap`. **Model change:** a Pennsylvania variant row in `LOT_SIZE_CAP_VARIANTS`, using the existing `lsc_` coverage and binding parameters; no new mechanism.
2. **Inputs.** The split mechanism was tuned on the Houston T5 case (E-093, E-096, E-098; D-129). Six parameters come from the Houston retrocast overlay: `lsc_share_penciling_split`, `lsc_binding_share`, `lsc_ramp_years`, `lsc_substitution_share`, `lsc_rent_to_median_ratio` and `lsc_land_to_median_value`. They are carried unchanged, not re-chosen. The split-rate prior's similarity pooling (`lsc_sim_weight_value`, `lsc_sim_weight_density`, `lsc_sim_weight_land`, `lsc_sim_bandwidth` and the shared draw `lsc_split_rate_z`; E-099, E-102 to E-104) pools published split counts in which Houston's two areas are evidence places.

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `lot_size_caps_yaml` | borrowed | `assumptions/levers/lot_size_caps.yaml` (Wegmann, Baqai and Conrad 2023; SB 9 counts; ACS; FHFA; lot bins) | per source | as recorded |
| `lsc_sewered_share_suburban` | assumed | Existing judgment (urban and rural rows likewise) | 0.7 | 0.5 to 0.9 |
| `lsc_binding_share` | assumed | Existing judgment from the Houston overlay | 0.5 | 0.25 to 0.75 |

3. **Checks.** "None" is official; the four existing variants are identical. A smaller cap never gives fewer homes. Splits never exceed lots at least twice the cap; homes per split lot stay within 2 to 4. Binding share 0 gives zero split homes; the new-subdivision channel has no binding share (`lsc_lot_shrink_take` stands in for it, a disclosed upward bias), so the total at binding share 0 is that channel alone (D-380). **Published comparison:** none available (Houston is the tuning case, so a comparison would be circular). **Error bar:** one full run per cap.
4. **Disclosure.** "No Pennsylvania bill sets a lot-size cap; the setting is a what-if. The split mechanism was tuned on one place, Houston (T5), six of its parameters come from that case, and its split-rate prior (lsc_sim_weight_value, lsc_sim_weight_density, lsc_sim_weight_land, lsc_sim_bandwidth, lsc_split_rate_z) pools published counts that include Houston; Pennsylvania's sewer limits and subdivision review are carried only as assumed shares. The new-subdivision channel has no binding share: lsc_lot_shrink_take stands in for it, a likely upward bias." **Bias: over** (Houston's market and its lack of zoning favour splits more than most Pennsylvania places; sewer limits slow splits more than a share shows).
5. **Dependencies.** Lot-size lever (D-114). Wave 1, group C.

### 4.5 setbacks: setbacks and lot coverage

1. **What it changes.** How far buildings sit from lot lines. Acts on the **site inventory** as a factor on the fitted lot-room share (`eligibility.ts` `roomShareCentral` and its draws), not a refit: g = S(T(setting)) ÷ S(T(official)), where S(T) is the share of lots at least T sq ft in the training-split bins of the county's density class. g = 1 at the official setting. **California's reference room share** is held at its official value: California already caps ADU side and rear setbacks at 4 feet, so its calibration reflects 4-foot rules (statute text unreadable; stated, not verified). The room model's 5,000 sq ft definition is documentation only; no code reads a threshold.

   **Geometry of T** (`lotFit.ts`). Lot: a rectangle of width w and depth r w. House: a rectangle of footprint H with depth over width q (width sqrt(H ÷ q)), set back F from the street and s_h from each side line; no bill changes these. ADU: a square of footprint A (side sqrt(A)) in the rear yard, separation e behind the house, rear setback r_a, side setback s_a on both sides. The lot fits when w ≥ sqrt(H ÷ q) plus 2 s_h (house width), w ≥ sqrt(A) plus 2 s_a (ADU width) and r w ≥ F plus the house depth plus e plus sqrt(A) plus r_a (depth). T = r × (the largest of the three widths) squared. **The bills' 4-foot cap touches only s_a and r_a.**

   **Evaluated now (2026-11-10), at central values:** the house width binds (51.0 ft, T about 6,498 sq ft) under local rules, the bill setting and no ADU setback alike, so **the bill setting leaves g = 1 at central values**. No effect is forced. Across the assumed ranges, drawn as D-384 two-piece uniforms (20,000 draws, seed 1; D-382), the house width binds in about 57% of draws, depth in about 40% and ADU width in about 3%; the cap lowers T only in the draws where depth or ADU width binds (about 43%). History: with D-373's triangular draws the shares were about 65%, 35% and 0.5% (cap lowering T in about 35%).

   **Approximation (open question (i), D-382).** The fitted room share is defined at the 0.115 acre bin edge (about 5,009 sq ft), not at T(official) (about 6,500 sq ft at central values), yet g scales it in proportion. Because the room share R counts more lots than S(T(official)), the scaling adds R × (g minus 1) lots where the bins add S(T(setting)) minus S(T(official)); the gain is likely overstated (bias high) wherever the cap matters.

   **Lot bins.** `validation/eligible_lots_truth.json`, counties with `room_split` = train (the locked D-057 test counties left out), through `pipeline/lot_size_cap_bins.py`. Bin edges in acres: under 0.115 (lowest lower edge set at 1,000 sq ft), 0.115 to 0.25, 0.25 to 1, 1 to 10, 10 or more. T near 6,500 sq ft falls inside the 0.115 to 0.25 acre bin, so S(T) depends on the assumed within-bin shape (log-uniform, as the pipeline already assumes).
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `lot_area_bins_training` | measured | `eligible_lots_truth.json` training split; edges as above | per source | per class |
| `f4_within_bin_shape` | assumed | Log-uniform within a bin, as the pipeline assumes | per source | a shape |
| `f4_house_footprint_sqft` | assumed | Judgment; SOC covers new homes only | 1200 | 800 to 1800 |
| `f4_house_aspect_ratio` | assumed | Judgment | 1.25 | 1 to 2 |
| `f4_adu_footprint_sqft` | borrowed | Contest ADU definition, 600 sq ft on one floor (two floors halve it) | 600 | 300 to 600 |
| `f4_front_setback_ft` | assumed | Judgment | 25 | 15 to 40 |
| `f4_local_side_setback_ft` | assumed | Judgment (house and, under local rules, ADU) | 10 | 5 to 15 |
| `f4_local_rear_setback_ft` | assumed | Judgment | 10 | 4 to 35 |
| `f4_bill_setback_cap_ft` | borrowed | HB 2186 § 6305(6), SB 1346 § 603.2(h) | 4 | 4 to 4 |
| `f4_lot_depth_to_width` | assumed | Judgment | 2.5 | 1.5 to 4 |
| `f4_building_separation_ft` | assumed | Judgment; code text not read | 10 | 6 to 20 |

3. **Checks.** At "local rules" g = 1, so figures are identical. The bill setting gives g = 1 exactly at central values (a build that gives another value fails). Across draws g at the bill setting is ≥ 1, and above 1 only where an ADU setback is the binding dimension. Smaller ADU setbacks never lower g; g × room share never exceeds 1. Regenerating `lot_size_cap_bins.json` with the new thresholds leaves the 6,000, 10,000 and 20,000 sq ft values identical. California's reference room share is unchanged. **Published comparison:** none available. **Error bar:** one full run per setting.
4. **Disclosure.** "The bills' 4-foot cap on ADU side and rear setbacks opens a lot only where an ADU setback is the binding dimension; where the house's width and its own side setbacks bind, as at central values, the cap changes nothing. Smallest usable lot sizes come from assumed footprints, setbacks and lot shapes, and lot areas inside a size bin are assumed log-uniform. California's reference keeps its official room share." **Bias: unknown** (long, narrow lots make the cap matter; wide lots make it irrelevant).
5. **Dependencies.** max_stories (same function); lot room (D-046), not refit. Wave 1, group F.

### 4.6 single_stair: single-stair buildings

1. **What it changes.** Small apartment buildings above three stories with one stairway. **Model change:** a Pennsylvania variant row in `SINGLE_STAIR_VARIANTS` (`singleStair.ts`). The headline is channel A, the cost channel (D-126); channel B, small lots, is reported apart as "possible additional effect, evidence limited".
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `single_stair_yaml` | borrowed | `assumptions/levers/single_stair.yaml`: Pew (2025) 6% to 13%; Census SOC 10 to 29 unit share; judgment shares | per source | as recorded |

3. **Checks.** "Off" is official; the six existing variants are identical. Channel A at 4 ≤ 5 ≤ 6 stories; channel B never enters the headline. **Published comparison:** none available. **Error bar:** one full run per setting.
4. **Disclosure.** "Pennsylvania has no single-stair bill in the library; the setting is a what-if. The headline is the cost channel only (D-126); the small-lot channel is shown apart as a possible additional effect with limited evidence." **Bias: unknown.**
5. **Dependencies.** D-122, D-126; max_stories. Wave 1, group B.

### 4.7 parking_per_home: parking per home (0, 0.5, 1 or 2)

1. **What it changes.** A cap on spaces a town may require per home. Spaces saved = clamp(R minus max(c, R(1 minus s)), 0, R s), in a new `model/src/parkingCap.ts`, wired into `runParkingBenchmark` and `runMissingMiddleBenchmark` by the integrator. At c = 0 this is today's R s.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `parking_spaces_required_per_unit` | assumed | Existing judgment (K3 consistent) | 1.5 | 1 to 2 |
| `parking_share_dropped` | borrowed | Hess and Rehler (2021); Gabbe, Pierce and Clowers (2020) (K3) | 0.3 | 0.21 to 0.4 |
| `parking_cost_per_space` | borrowed | K2 studies | 10000 | 5000 to 52000 |

3. **Checks.** c = 0 is official (figures identical, the HB 2185 market-parking run included). c ≥ R gives zero. Non-increasing in c. Spaces saved lie in [0, R s]. **Published comparison:** at c = 0, the implied share dropped against K3 (0.205 to 0.540, median 0.400, n 3) under the comparison rule; for partial caps none available. **Error bar:** one full run per setting.
4. **Disclosure.** "A partial cap saves only the spaces between the cap and what builders would build anyway. One representative project per county and draw gives a kink where the cap meets builders' own choice." **Bias: under.** **Published comparison (D-383, coordinator ruling 2026-11-10):** "Two checks give different answers on the share of required parking spaces builders drop when a minimum is removed. The earlier evidence check (docs/EVIDENCE-BASE.md) compared the full assumed range, 0.21 to 0.40, with the published range and called it consistent. The lever check (docs/F4-LEVER-DESIGN.md) compares the model's middle 80% of draws, 0.229 to 0.381, with the published centre, 0.400, and spread (Buffalo 0.205, Seattle 0.400, Champaign 0.540); that band leaves out the centre and is narrower than the published spread. So the model likely assumes builders drop fewer spaces than the evidence suggests, and the parking results likely run low. The assumption is not re-tuned; every result read through this share carries the label "disagrees with published evidence"." The label applies to every published result read through `parking_share_dropped`: the parking benchmark in every state, HB 2155, the HB 2185 market-parking run, the lever rows, and their bundles, briefs and `combos.json` cites.
5. **Dependencies.** Parking benchmark; D-093. Wave 1, group G.

### 4.8 fee_amount: fees per home before the cut

1. **What it changes.** The fee level the cut applies to, in `runFeeBenchmark`. **No model change**: a run-time pin (`--set fee_baseline_per_unit_usd=X`); `assumptions/benchmarks.yaml` keeps $50,000 (manual check M6).
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `fee_baseline_per_unit_usd` | borrowed | Contest definition | 50000 | 0 to 100000 |
| `fees_pooled` | measured | `assumptions/fees_pooled.json` (E-101) | per source | per class |
| `yield_dispersion` | borrowed | K1 | per source | as recorded |

3. **Checks.** $50,000 is official; $0 gives zero; non-decreasing in the amount. **Published comparison:** implied response per 1% cost cut at each grid setting against K1 short run (1.00 to 2.77, median 1.74, n 4) under the comparison rule. **Error bar (grid):** full runs at $0, $10,000, $25,000, $50,000, $75,000 and $100,000; held-out runs at $37,500, $62,500 and $87,500; both thresholds apply.
4. **Disclosure.** "A higher fee level means a larger dollar cut at the same share. The response comes from the spread of project returns fitted across California counties; the full cut is assumed to reach builders." **Bias: high** (K7: $0.16 to $1.00 per $1 may fall on land).
5. **Dependencies.** Fee benchmark. Integrator only.

### 4.9 reach_population: only towns above a population, or chosen counties

1. **What it changes.** Limits a policy to larger municipalities or chosen counties. **Model change:** `exclusions.ts` `ExcludedPlace` takes 10-digit county-subdivision codes; HB 2185's tiers cap homes per project by each municipality's tier in `runMissingMiddleBenchmark` (integrator). Following § 602(d) as written, a municipality qualifies for a building size if its 2020 decennial population meets the threshold or its density (that population over its Census land area) exceeds 300, 400 or 500 per sq mi. The test is applied to whole municipalities: the 12 municipalities that lie in more than one county have population and land summed across their parts first.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `f4_municipal_population_2020` | measured | 2020 Census PL 94-171 P1, county subdivisions (the census the bill names; read and frozen, D-381): 13,002,700 residents in 2,572 parts | per source | exact |
| `f4_municipal_land_area` | measured | 2020 Gazetteer, county subdivisions (read): 2,572 rows after the Lake Erie water row, 2,560 municipalities | per source | exact |
| `f4_municipal_homes` | measured | ACS 2020-2024 B25024, county subdivisions (read and frozen, D-381): parts sum exactly to the county totals | per source | ACS margins |
| `f4_district_reading_share` | assumed | Alternative reading in which a district's own density counts (sensitivity only) | 0 | 0 to 0.5 |

3. **Checks.** "Statewide" is official; the Philadelphia and Pittsburgh exclusion nests. A threshold above the largest municipality gives zero. Non-increasing in the threshold. Municipal homes and land areas sum to the county totals. **Published comparison:** none needed. **Error bar:** one full run per threshold.
4. **Disclosure.** "HB 2185's thresholds are applied with 2020 census population and Census land area by municipality, as the bill reads; if a zoning district's own density were meant instead, more lots would qualify (shown as a sensitivity up to half of the excluded lots)." **Bias: under** (only the alternative reading adds lots).
5. **Dependencies.** D-093. Wave 1, group D.

### 4.10 tod_frequency: transit frequency that counts

1. **What it changes.** The peak headway that makes a bus stop count. **No model change:** the stop table is rebuilt from the feeds already cached (no refetch); `runTodBenchmark` reads it unchanged. "Rail only" is a separate labelled flag (for example `--tod-stops rail`), not `--allow-rail-only-tod`, which stays the D-247 fallback.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `gtfs_frequent_stops` | measured | FTA NTD GTFS feeds (D-239, D-241) | per source | one weekday |
| `f4_headway_threshold` | borrowed | California PRC 21155(b), today's rule | 15 | 10 to 30 |
| `tod_five_year_share_of_stock` | borrowed | K10 | 0.033 | 0 to 0.05 |

3. **Checks.** 15 minutes is official (rows identical at 15 minutes; hash re-recorded at freeze-5; figures identical). A longer headway gives a superset of stops. "Rail only" carries its own label. Station-area homes never exceed county homes. **Published comparison:** implied five-year share of station-area stock against K10 (0 to 4.5%, median 2.4%, n 5) under the comparison rule. **Error bar:** one full run per setting.
4. **Disclosure.** "Looser frequency rules add bus stops whose areas take a rate measured mostly around rail and citywide upzonings; Los Angeles's bus-defined incentive areas showed no permitted-home effect." Pennsylvania, shown on screen at settings other than 15 minutes: "SEPTA and Pittsburgh Regional Transit bus feeds are excluded under their terms; in Pennsylvania rail only, 10 and 15 minutes give the same result, and looser settings add stops in smaller systems only." **Bias: high.**
5. **Dependencies.** D-050, D-239, D-247. Wave 1, group A.

### 4.11 opt_out: local opt-out and the floor clause

1. **What it changes.** Whether towns may opt out, and the floor they must still allow. **Model change:** in `exclusions.ts` a per-draw share of lots opts out, weighted toward towns that restrict the use today; the floor credit is wired in `benchmarks.ts` by the integrator.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `f4_opt_out_share` | assumed | Judgment and user setting; the Connecticut record could not be located | 0.25 | 0 to 0.7 |
| `f4_opt_out_restrictive_weight` | assumed | Judgment; restrictive status measured for tracked towns | 2 | 1 to 4 |
| `f4_floor_credit` | assumed | Judgment; from a bill's floor text when it has one | 0.2 | 0 to 0.5 |

3. **Checks.** "No opt-out" is official. Share 0 equals it; share 1 with floor 0 gives zero. Non-increasing in the share, non-decreasing in the floor. No place counted twice. **Published comparison:** none available. **Error bar:** the share is a user setting: full runs at 0, 0.25, 0.5 and 0.7, held-out at 0.125 and 0.375.
4. **Disclosure.** "How many towns opt out, and which, is assumed and set by the user; the result moves almost one for one with that share." **Bias: unknown.**
5. **Dependencies.** reach_population (same file, first). Wave 2, group I.

### 4.12 by_right: by right or a relief path

1. **What it changes.** Whether approval is automatic or needs a hearing. **Model change:** `approvalClock.ts` terms run in reverse (carry cost of extra months, timing part of the risk premium) and `scenario.ts` `adoptionIncrement` takes approval odds and deterrence.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `f4_relief_approval_odds` | assumed | Judgment and user setting | 0.8 | 0.5 to 0.95 |
| `f4_relief_extra_months` | assumed | Judgment; the candidate study could not be read | 3 | 1 to 9 |
| `f4_relief_deterrence` | assumed | Judgment | 0.2 | 0 to 0.5 |
| `ac_permit_risk_share` | assumed | Existing approval-clock judgment | 0.075 | 0 to 0.15 |

3. **Checks.** "By right" is official. "Hearing" ≤ "by right". Odds 1, months 0 and deterrence 0 give the by-right figures. The approval-clock bounds hold. **Published comparison:** none available. **Error bar:** the odds are a user setting: full runs at 0.5, 0.7, 0.8 and 0.95, held-out at 0.6 and 0.875.
4. **Disclosure.** "Approval odds (set by the user), delay and the share of owners a hearing deters are assumptions; no Pennsylvania hearing data were read." **Bias: unknown.**
5. **Dependencies.** D-116; design_standards. Wave 1, group E, starting only after D-375 merges into f5/build.

### 4.13 design_standards: objective design standards

1. **What it changes.** Case-by-case design review against objective standards. **Official setting (ruling M4): objective standards, no premium**, which is what the published runs carry and what HB 2186 § 6305(7) and HB 2185 § 602(a) require; SB 1346 has no design clause and its official run also carries none. "Local case-by-case review" adds a cost premium (`proforma.ts` `CostTerms`) and part of by_right's time and risk (`approvalClock.ts`) on lots in towns with such review.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| `f4_design_cost_premium` | assumed | Judgment and user setting | 0.02 | 0 to 0.08 |
| `f4_design_review_share` | assumed | Judgment by density class | 0.3 | 0.05 to 0.7 |
| `f4_design_time_share` | assumed | Judgment | 0.3 | 0 to 0.6 |

3. **Checks.** "Objective standards" is official. "Local review" ≤ official everywhere. Premium 0 and time share 0 make them equal. Non-increasing in the premium. **Published comparison:** none available. **Error bar:** the premium is a user setting: full runs at 0, 0.02, 0.05 and 0.08, held-out at 0.035.
4. **Disclosure.** "The cost (set by the user) and delay of case-by-case design review are assumptions; no study measuring them was read. This is the lever with the least evidence." **Bias: unknown.**
5. **Dependencies.** by_right. Wave 1, group E, starting only after D-375 merges into f5/build.

## 5. Bills each lever would let us run fully

"Already" means the clause is in today's runs and the lever shows its own effect; "partly" means a further input is missing.

| Lever | Pennsylvania | Kansas | Indiana |
| --- | --- | --- | --- |
| adu_per_lot | SB 1346 § 603.2(a) "at least one" (partly); HB 2186 § 6302 (already) | none | none recorded |
| owner_occupancy | HB 2186 § 6305(10), SB 1346 § 603.2(l) (already; ADU runs only) | SB 418 silent (partly) | none recorded |
| max_stories | HB 2185 sets no height limit (partly) | none | none recorded |
| min_lot_size | none | SB 418 New Sec. 3(a)(4) (already, variant ks_sb418) | none recorded |
| setbacks | **HB 2186 § 6305(6) and SB 1346 § 603.2(h): modelled, with a limit** (the cap binds only where an ADU setback is the binding dimension; at central values it does not); HB 2186 § 6305(4) impervious cover stays not modeled | SB 418 New Sec. 3(a)(4), Sec. 5(c), no number (partly) | none recorded |
| single_stair | none | none | none recorded |
| parking_per_home | HB 2155 § 511 (already) | SB 418 New Sec. 3(a)(2) single-car garages (partly) | none recorded |
| fee_amount | HB 2185 § 603(f) park fees (partly) | none | none recorded |
| reach_population | **HB 2185 § 602(d)(1) to (3): yes** | none | none recorded |
| tod_frequency | none | none | none recorded |
| opt_out | none (no library bill has an opt-out) | none (SB 418 New Sec. 2 is an opt-in third-party review, already in the approval-clock lever) | none recorded |
| by_right | HB 2186, SB 1346, HB 2185 (already) | SB 418 New Sec. 1(c)(1) (partly) | none recorded |
| design_standards | **HB 2186 § 6305(7): yes; HB 2185 § 602(a): yes with lot-fit** (SB 1346 has no design clause) | SB 418 New Sec. 3(a)(3) one-side finish (partly) | none recorded |

**Net effect.** HB 2186's setbacks clause (§ 6305(6)) becomes modelled with the stated limit and its design clause (§ 6305(7)) complete; its impervious-cover clause (§ 6305(4)) stays not modeled. SB 1346's setbacks clause (§ 603.2(h)) becomes modelled with the same limit. HB 2185 becomes complete on its thresholds (§ 602(d)), objective standards (§ 602(a)) and height (with lot-fit), leaving infrastructure review, concurrency, permitting parity and its 60-day deadline. Kansas SB 418 gains its garage, finish and by-right clauses in part.

**Indiana.** No Indiana bill text is in the repository, the statute register or `bills/definitions`; no Indiana bill is listed until its text is read through the registered fetch path.

## 6. Build waves

One integrator owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`; groups hand over functions, flags and grid rows. No two groups in a wave edit the same file.

| Wave | Group | Levers | Files |
| --- | --- | --- | --- |
| 1 | A | tod_frequency | `adapters/national/gtfs_frequent_stops.py` |
| 1 | B | single_stair | `singleStair.ts`, `assumptions/levers/single_stair.yaml` |
| 1 | C | min_lot_size | `lotSizeCap.ts`, `assumptions/levers/lot_size_caps.yaml` |
| 1 | D | reach_population | `exclusions.ts`, new `adapters/national/census_cousub_reach.py`, `pipeline/sources.yaml` |
| 1 | E | by_right, design_standards | `approvalClock.ts`, `scenario.ts`, `proforma.ts`, new `assumptions/levers/approval_process.yaml`; **starts only after D-375 (stageF4/ks-hb2088) merges into f5/build**, and its identical-figures baseline is the post-D-375 published set |
| 1 | F | setbacks, max_stories | new `lotFit.ts` (f, `storyCostShare` and `storyCostFactor` for the second stair and fourth story), `eligibility.ts`, `pipeline/lot_size_cap_bins.py`, new `assumptions/levers/lot_fit.yaml` |
| 1 | G | parking_per_home | new `parkingCap.ts`, new `assumptions/levers/parking_cap.yaml` |
| 1 | H | adu_per_lot, owner_occupancy | `siteInventory.ts`, new `aduRules.ts`, new `assumptions/levers/adu_rules.yaml` |
| 1 | integrator | fee_amount | `app/scripts/lever-grid.ts` |
| 2 | I | opt_out | `exclusions.ts` (after D), new `assumptions/levers/opt_out.yaml` |
| 2 | integrator | wiring for every lever | `benchmarks.ts`, `cli/run.ts`, `model/index.ts`, `lever-grid.ts`, `levers.ts` |
| 3 | integrator | freeze 4 republish | every run, bundle, `combos.json` cite, law-package pin and golden, under one decision row |

## 7. Where honest evidence is thinnest

1. **design_standards**: every input is assumed.
2. **by_right**: odds, delay and deterrence are assumed; the delay study was unreadable.
3. **opt_out**: the share drives the result almost one for one; the Connecticut record could not be located.
4. **owner_occupancy**: two adopting readings differ by more than double; the blocked share is a judgment.
5. **setbacks and max_stories**: house footprint and shape, setbacks, coverage, lot shape and the within-bin spread are assumed; at central values the bills' setback cap changes nothing.
6. **adu_per_lot**: the second-unit rate is now read (Seattle 2024) but comes from one strong market; California's second-unit share stayed unreadable.
7. **min_lot_size**: the mechanism rests on one tuning place (Houston).

Strongest: fee_amount, reach_population (the bill's own formula with census data, population and homes read and frozen, D-381) and tod_frequency, though the TOD rate itself is borrowed and wide.
