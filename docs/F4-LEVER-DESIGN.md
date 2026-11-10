# F4 Lever Design: evidence register and build plan for the 13 "coming later" levers

Decision D-373. Machine-readable register: `levers/f4/levers_f4.yaml` (checked by `tests/python/test_levers_f4.py`).

**What this is.** Before any model code is written for the 13 levers marked "coming later" in `app/lib/levers.ts`, this page fixes, for each lever: what it changes and which model part it acts on, every input with its label, source, central value and range, the checks it must pass, its disclosure text, and its dependencies and build order. **No model code is written or changed here.**

**Values rule.** Every central value, range and check threshold on this page comes from the sources listed with it, or is labelled assumed. None was chosen, moved or narrowed after looking at a retrocast, an E-series result, a blind test or any other scored validation result. Sealed material was not opened. Where an existing lever file carries a value that came from a retrocast overlay (one parameter of the lot-size lever), the page says so and does not reuse it to set anything new.

**Fetches.** None were made for this register. Citations marked "not yet read" are candidate sources: no value is taken from them until their primary text is read and recorded.

## 1. How to read it

**Input labels.**
- **measured**: counted in an open dataset for the places the model runs (Census, GTFS, parcels, the local ADU tracker).
- **borrowed**: a figure from a published study, a statute or another place, used here as stated.
- **assumed**: no source gives it; a judgment with the widest honest range.

**Model parts** (named from `model/src`).
- **Site inventory and eligibility**: which lots or stops a rule reaches (`eligibility.ts`, `siteInventory.ts`, `lotSizeCap.ts` channel 1, the TOD stop table).
- **Builder economics**: the pro forma and the share of projects that pencil (`proforma.ts`, `approvalClock.ts`, `singleStair.ts`, `benchmarks.ts` `runFeeBenchmark` and `runParkingBenchmark`).
- **Uptake**: how many penciling lots build each year (`scenario.ts` `adoptionIncrement`, `benchmarks.ts` `runAduBenchmark` and `runMissingMiddleBenchmark`).
- **Reach**: which places a rule covers (`exclusions.ts` `reformReach`, coverage shares in `singleStair.ts` and `approvalClock.ts`).

**Checks every lever must pass** (on top of its own):
- the official setting reproduces the published run bit for bit (same run file pointers, same seed);
- same seed gives identical results; P10 ≤ P50 ≤ P90 in every county and year; counties and districts sum to the state;
- output ≥ 0, and homes added never exceed the lots or homes the setting reaches;
- every new parameter has a source or a judgment label and passes the assumptions validator.

**Full model against the fast estimate (the error bar), fixed now for every lever.** Every discrete setting is a stored full run, with no straight line. A continuous setting gets a grid of full runs plus held-out full runs. The straight-line estimate between stored runs is shown only where, at every held-out setting, the error of the statewide five-year median is at most one tenth of the P10 to P90 width of the full run at that setting; county errors are reported beside it. Otherwise grid points are added until it holds, or the lever shows full runs only. This threshold comes from one principle (the approximation error must be small next to the stated uncertainty), not from the errors measured for the live levers.

## 2. Summary

| Lever | Model part | Inputs (labels) | Lever check | Needs model change | Depends on |
| --- | --- | --- | --- | --- | --- |
| adu_per_lot | Site inventory (ledger), uptake | second-ADU rate (assumed); California second-unit share (assumed); unit cost and rent (borrowed); lots with room (measured) | 0 gives zero; 2 ≥ 1; rate 0 makes 2 equal 1 | yes | lot ledger (D-288, D-367); ADU types (D-175) |
| owner_occupancy | Uptake, reach | renter share (measured); adopting share (borrowed); blocked share (assumed); owner-lot drag (assumed) | allowed ≤ barred; renter share 0 makes them equal | yes | ADU benchmark; local ADU law (D-109) |
| max_stories | Site inventory, builder economics | lot areas (measured); floor area per home (measured, table not yet read); coverage (assumed); fourth-story premium (assumed) | non-decreasing in stories; floor area ≤ stories × lot × coverage | yes | setbacks (shared lot-fit); homes_per_lot |
| min_lot_size | Site inventory, builder economics, uptake | lot-size lever file (borrowed); sewered share (assumed); local minimum above cap (assumed) | smaller cap ≥ larger cap; four existing variants unchanged | no (variant table edit) | lot-size lever (D-114) |
| setbacks | Site inventory | bill 4 ft cap (borrowed); local setbacks (assumed); lot shape (assumed); separation (assumed) | smaller setbacks never reduce lots with room | yes | max_stories (shared lot-fit); lot room (D-046) |
| single_stair | Builder economics, site inventory | single-stair lever file (borrowed and measured, some judgment) | 4 ≤ 5 ≤ 6 stories; six existing variants unchanged | no (variant table edit) | single-stair lever (D-122) |
| parking_per_home | Builder economics | spaces required (assumed); share dropped (borrowed); cost per space (borrowed) | cap 0 equals today's benchmark; cap ≥ requirement gives zero; non-increasing in cap | yes | parking benchmark; HB 2185 market parking |
| fee_amount | Builder economics | fee level (borrowed); PA documented fees (measured); output response (borrowed) | $0 gives zero; non-decreasing in amount | no (run-time pin) | fee benchmark |
| reach_population | Reach | municipal population, homes, land area (measured); dense-district share (assumed) | non-increasing in threshold; municipal homes sum to county | no for one threshold; yes for HB 2185 tiers | place exclusions (D-082) |
| tod_frequency | Site inventory (stops) | GTFS stops (measured); headway rule (borrowed); TOD rate (borrowed) | longer headway gives a superset of stops; rail-only nests | no (stop table rebuild) | TOD benchmark (D-050, D-239) |
| opt_out | Reach | opt-out share (assumed); restrictive-town weight (assumed); floor credit (assumed) | non-increasing in opt-out share; share 1, floor 0 gives zero | yes | reach_population (same file) |
| by_right | Builder economics, uptake | approval odds (assumed); extra months (assumed); deterrence (assumed); permit-risk share (assumed) | hearing ≤ by right; odds 1, months 0, deterrence 0 nests | yes | approval-clock lever (D-116); design_standards |
| design_standards | Builder economics | design cost premium (assumed); review share (assumed); time share (assumed) | objective ≥ local review; zero premium and time give no change | yes | by_right (shared terms) |

## 3. The levers

Each section gives (1) what it changes and where, (2) inputs, (3) checks, (4) disclosure, (5) dependencies. For every lever, its values came from the sources listed, not from validation.

### 3.1 adu_per_lot: ADUs per lot (0, 1 or 2)

1. **What it changes.** How many ADUs one lot may hold. Setting 0 means the bill allows none; 1 is HB 2186 and the contest definition; 2 adds a second ADU on lots that already hold one. Acts on the **site inventory** (`siteInventory.ts` `runLedger`, `aduLedgerCase`: a new lot status for a house with two ADUs) and **uptake** (`benchmarks.ts` `runAduBenchmark`: a yearly second-unit rate on lots in status A).
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Second-ADU yearly rate relative to the first-ADU rate | assumed | Judgment. Candidate measured sources not yet read: City of Seattle OPCD, 2024 ADU Annual Report (Seattle allows two ADUs per lot since 2019); HCD Annual Progress Report Table A2 parcel numbers (needs D-051 widened) | 0.1 | 0 to 0.4 |
| Share of California's reference rate already from second units (ADU plus junior ADU, Cal. Gov. Code 66323) | assumed | Judgment, to remove a double count (the California rate was fitted on all ADU permits); measurable from HCD APR parcels under the same condition | 0.05 | 0 to 0.15 |
| Cost, size and rent of the second unit | borrowed | `assumptions/scenarios.yaml` `adu_types_*` (sources there) | as recorded | as recorded |
| Lots with room | measured | ACS B25024 and parcel lot areas (`eligibility.ts`) | per county | validated error |

3. **Checks.** Setting 1 equals the official run bit for bit. Setting 0 gives zero ADU increment everywhere. Setting 2 ≥ setting 1 in every county, year and draw. With the second-ADU rate at 0, setting 2 equals setting 1 exactly. ADUs never exceed 2 × lots with room; the ledger conserves lots each year. **Published comparison:** the year-five share of ADU lots holding two ADUs against Seattle's published counts once read, as a comparison, not a fit; until then the lever stays labelled untested. **Error bar:** three full runs, no straight line.
4. **Disclosure (Model and Assumptions Overview).** "A second ADU per lot rests on an assumed rate: no published per-lot rate for second units was read. California's reference rate already includes some second units, which the model removes by an assumed share." **Likely bias: high**, because Pennsylvania lots take far fewer first ADUs than the places that allow two.
5. **Dependencies.** The Phase B lot ledger (D-288) and the combined-bills ledger (D-367); the ADU types variant (D-175). Shares `runAduBenchmark` with owner_occupancy.

### 3.2 owner_occupancy: owner must live on site

1. **What it changes.** Whether a bill lets towns require the owner to live in the house or the ADU. All three Pennsylvania lot bills bar the requirement (HB 2186 § 6305(10), SB 1346 § 603.2(l), HB 2185 § 603(a)(6)), so the official setting is "barred"; the lever shows what the clause itself is worth. (The source line in `app/lib/levers.ts`, "Not in HB 2186 or SB 1346 as read", should say the bills bar it.) Acts on **uptake** and **reach**: `runAduBenchmark` applies the factor 1 − renter share × blocked share × adopting share to the reform's own lots, the terms `localLawShare` and `AduCurrentLaw` already use for current law.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Renter share of occupied single-family detached homes | measured | ACS 5-year B25032 (public domain) | per county | ACS margins |
| Share of lots in towns that would impose the rule | borrowed | NH Office of Planning and Development, State of Local Land Use Regulations in NH, 2024 update: 179 of 227 jurisdictions (0.79). Pennsylvania check, measured: 19 of 20 tracked towns that allow ADUs and record an occupancy rule impose an owner or family rule (`assumptions/local_implementation/42.json`; larger towns, not a random sample) | 0.79 | 0.5 to 0.95 |
| Share of renter-occupied lots where the rule stops an ADU | assumed | `adu_owner_rule_blocks_share` (judgment) | 0.75 | 0.5 to 1.0 |
| Fall in uptake on owner-occupied lots (resale and lending value) | assumed | Judgment; no published estimate read | 0 | 0 to 0.15 |

3. **Checks.** "Barred" equals the official run bit for bit. "Towns may require" ≤ "barred" everywhere. Renter share 0 and drag 0 make the two equal. Adopting share 1, blocked share 1 and drag 0 leave renter-occupied lots adding nothing. The New Hampshire current-law path is unchanged. **Published comparison:** none convertible; California suspended owner rules for ADUs from 2020 (AB 881, 2019; citation to be verified) but no study isolates the effect. **Error bar:** two full runs per ADU bill.
4. **Disclosure.** "Where a bill would let towns require owners to live on site, the model removes ADUs on rented houses by an assumed blocked share and an adopting share taken from New Hampshire's town survey; Pennsylvania's own adopting share is known only for its larger tracked towns." **Likely bias: unknown**; the zero central owner-lot drag leans high.
5. **Dependencies.** ADU benchmark; local ADU law path (D-109). Same function as adu_per_lot.

### 3.3 max_stories: maximum stories

1. **What it changes.** The height limit for 2 to 6 home buildings. Today `middle_max_stories` (3) is recorded but unused, and setbacks and coverage are assumed not to bind. Acts on the **site inventory** and **builder economics** through a new lot-fit function (`model/src/lotFit.ts`): homes that fit = floor(stories × lot area × coverage after setbacks ÷ gross floor area per home), which caps homes per project in `runMissingMiddleBenchmark`. This also removes the `homes_per_lot` caveat (settings 4 to 6 giving nearly the same result).
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Lot-area distribution by density class | measured | `validation/lot_size_cap_bins.json` (parcel aggregates, training-split counties only) and the lot-room model where parcels are missing | per class | per class |
| Gross floor area per home, circulation included | measured (table not yet read) | U.S. Census Bureau, Survey of Construction, Characteristics of New Housing, multifamily units by square feet (public domain); the central value is a placeholder until the table is read | 1,150 sq ft | 800 to 1,400 |
| Largest building coverage in single-family districts | assumed | Judgment; no Pennsylvania survey found | 0.35 | 0.25 to 0.5 |
| Hard-cost premium for a fourth story | assumed | Judgment; `mm_hard_cost_per_unit_portland` already spans townhomes to 40-home buildings (BAE 2024) | 0.03 | 0 to 0.1 |

3. **Checks.** With the lot-fit switch off every setting equals today's run, and 3 stories equals the official run bit for bit. Homes per project are non-decreasing in stories and never exceed homes per lot. Floor area never exceeds stories × lot area × coverage. One story gives no more than three. **Published comparison:** none found. **Error bar:** one full run per setting.
4. **Disclosure.** "Whether a building fits rests on an assumed coverage limit and a typical lot shape; Pennsylvania's local height and coverage rules were not surveyed." **Likely bias: unknown**: today's "does not bind" runs high; an assumed coverage may then bind too often or too rarely.
5. **Dependencies.** setbacks (same function); homes_per_lot.

### 3.4 min_lot_size: minimum lot size

1. **What it changes.** A cap on the smallest lot towns may require for a home (3,000, 5,000 or 10,000 sq ft). Acts on the **site inventory**, **builder economics** and **uptake** through `lotSizeCap.ts` `runLotSizeCap` (channel 1 lot splits via `runMinLotSizeScenario`; channel 2 new subdivisions). **No mechanism change**: a Pennsylvania what-if needs a variant row in `LOT_SIZE_CAP_VARIANTS` (a table in `model/src/lotSizeCap.ts`) and its coverage shares; the three caps match the lot bins already built.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Every channel parameter (split rate prior, homes per split lot, land share, take, delay) | borrowed | `assumptions/levers/lot_size_caps.yaml`: Wegmann, Baqai and Conrad (2023), Cityscape 25(2); published SB 9 split counts; ACS; FHFA land prices. `lsc_share_penciling_split` is a judgment carried from a retrocast overlay: not reused here, and a Pennsylvania build should restate it as judgment at its present width (0.02 to 0.20) | as recorded | as recorded |
| Share of splittable lots with public sewer (Act 537 plans govern capacity) | assumed | Judgment by density class; no open county table found | 0.6 | 0.3 to 0.95 |
| Share of splittable lots whose local minimum is above the cap | assumed | Judgment; Pennsylvania minimums not surveyed | 0.7 | 0.4 to 0.95 |

3. **Checks.** "None" equals the official run bit for bit, and the four existing variants (TX, ME, KS, ID) are unchanged bit for bit. A smaller cap never gives fewer homes. Splits never exceed lots at least twice the cap; homes per split lot stay within 2 to 4. A local-minimum share of 0 gives zero. **Published comparison:** implied homes per split lot against Houston's published counts (Wegmann et al. 2023: 1,392 redevelopments, 5,359 homes), as a comparison only; the Houston retrocast score is not used. **Error bar:** one full run per cap.
4. **Disclosure.** "No Pennsylvania bill sets a lot-size cap; the setting is a what-if. Splits also need subdivision approval and sewer capacity, which the model carries only as assumed coverage shares." **Likely bias: high.**
5. **Dependencies.** Lot-size cap lever (E-079, D-114).

### 3.5 setbacks: setbacks and lot coverage

1. **What it changes.** How far buildings sit from lot lines and how much of the lot they cover. Acts on the **site inventory**: in `eligibility.ts`, the lot-room threshold (`lot_room_min_acres`, fixed at about 5,000 sq ft) becomes a function of setbacks, the ADU footprint and the separation from the house; for 2 to 6 home buildings it feeds the lot-fit function shared with max_stories.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Largest side and rear setback for a new ADU under the bills | borrowed | HB 2186 § 6305(6), SB 1346 § 603.2(h): at most 4 ft, none for conversions | 4 ft | fixed |
| Typical local side setback | assumed | Judgment; no statewide survey | 10 ft | 5 to 15 |
| Typical local rear setback for an accessory building | assumed | Judgment; no statewide survey | 10 ft | 4 to 35 |
| Lot depth over width | assumed | Judgment; parcel shapes not in the model | 2.5 | 1.5 to 4.0 |
| Distance kept between house and detached ADU | assumed | Judgment informed by residential fire-separation practice; code text not read here | 10 ft | 6 to 20 |

3. **Checks.** At "local rules" the derived threshold is held at `lot_room_min_acres`, so the run equals the official run bit for bit. Smaller setbacks never reduce lots with room; lots with room never exceed eligible lots. The threshold never falls below footprint plus separation. **Published comparison:** none convertible. **Error bar:** one full run per setting.
4. **Disclosure.** "Setbacks are turned into a smallest usable lot through assumed lot shapes and typical local setbacks; Pennsylvania setbacks were not surveyed." **Likely bias: unknown**: today the bills' 4-foot cap is not counted (low); once counted, the assumed lot shape decides how many small lots open.
5. **Dependencies.** max_stories (shared function); eligibility lot room (D-046).

### 3.6 single_stair: single-stair buildings

1. **What it changes.** Small apartment buildings above three stories with one stairway. Acts on **builder economics** (channel A, the cost of a second stair and corridor) and the **site inventory** (channel B, small lots) in `singleStair.ts` `runSingleStair`. **No mechanism change**: a Pennsylvania statewide what-if needs a variant row in `SINGLE_STAIR_VARIANTS` at 4, 5 or 6 stories.
2. **Inputs.** Every parameter in `assumptions/levers/single_stair.yaml`: stair and corridor cost 6% to 13% of construction (borrowed: The Pew Charitable Trusts, 2025 report summary); share of multi-home homes in 10 to 29 home buildings (measured: Census SOC, Northeast mode 0.143, range 0.08 to 0.227); midrise share, story split, small-lot gain and ramp (assumed, ranges as recorded there).
3. **Checks.** "Off" equals the official run bit for bit, and the six existing variants are unchanged. Output at 4 ≤ 5 ≤ 6 stories. Homes added never exceed the small-apartment flow times the largest uplift. **Published comparison:** Pew's cost range only; no output study found. **Error bar:** one full run per setting.
4. **Disclosure.** "Pennsylvania has no single-stair bill in the library; the setting is a what-if. The cost saving is from one public report; how much of today's building could use it is a judgment." **Likely bias: unknown.**
5. **Dependencies.** Single-stair lever (E-086, D-122).

### 3.7 parking_per_home: parking per home (0, 0.5, 1 or 2)

1. **What it changes.** A cap on spaces a town may require per home. Acts on **builder economics** in `runParkingBenchmark` (the saving term) and `runMissingMiddleBenchmark` (`spacesPerHome`). Spaces saved per home = clamp(R − max(c, R(1 − s)), 0, R s), with R the spaces required today, s the share builders drop without a minimum and c the cap; at c = 0 this is today's R s.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Spaces required per home today (R) | assumed | `parking_spaces_required_per_unit` (judgment; consistent with K3 code reviews, 1.0 to 2.0) | 1.5 | 1.0 to 2.0 |
| Share of spaces builders drop without a minimum (s) | borrowed | Hess and Rehler (2021), JAPA 87(3), Buffalo; Gabbe, Pierce and Clowers (2020), Land Use Policy 91, Seattle (K3) | 0.30 | 0.21 to 0.40 |
| Cost per space | borrowed | K2: Shoup (2014); Litman (2026); WGI (2024); Schwartz (2026); BAE (2024) | $10,000 | $5,000 to $52,000 |

3. **Checks.** c = 0 equals the parking benchmark and the HB 2185 market-parking run bit for bit. c ≥ R gives zero. Output is non-increasing in c. Spaces saved lie in [0, R s]. **Published comparison:** at c = 0 the K3 range applies; no study of partial caps was found (London's switch to maximums, Guo and Ren 2013, is context only). **Error bar:** one full run per setting.
4. **Disclosure.** "A partial cap saves only the spaces between the cap and what builders would build anyway. One representative project per county and draw gives a kink where the cap meets builders' own choice." **Likely bias: low** for caps near builders' typical choice.
5. **Dependencies.** Parking benchmark (D-026, D-086); HB 2185 market parking (D-082).

### 3.8 fee_amount: fees per home before the cut

1. **What it changes.** The fee level the cut applies to. Acts on **builder economics** in `runFeeBenchmark` (`fee_baseline_per_unit_usd`). **No model change**: a run-time pin (`--set fee_baseline_per_unit_usd=X`); `assumptions/benchmarks.yaml` keeps $50,000 (manual check M6).
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Fee level per home | borrowed | Contest definition, $50,000 (docs/CHALLENGE_SPEC.md); other settings are the user's | $50,000 | $0 to $100,000 |
| Documented Pennsylvania fees (to mark the typical setting) | measured | `assumptions/fees_pooled.json` (`pipeline/fee_pool.py`, E-101 sample and published surveys) | per class | per class |
| Output response to a cost cut | borrowed | K1 (`yield_dispersion`, `share_penciling_now`) | as recorded | as recorded |

3. **Checks.** $50,000 equals the official run bit for bit; $0 gives zero; output is non-decreasing in the amount at a fixed cut share; the implied response per 1% cost cut stays inside the band the run reports. **Published comparison:** implied response against K1 short run (1.00 to 2.77) at each setting; K7 land incidence as a disclosed lean. **Error bar:** continuous; grid at $10,000, $25,000, $50,000, $75,000 and $100,000 with held-out runs at $37,500 and $62,500, under the rule in Section 1.
4. **Disclosure.** "A higher fee level means a larger dollar cut at the same share. The response comes from the spread of project returns fitted across California counties; the full cut is assumed to reach builders." **Likely bias: high** (part of a cut may go to land sellers, K7: $0.16 to $1.00 per $1).
5. **Dependencies.** Fee benchmark.

### 3.9 reach_population: only towns above a population, or chosen counties

1. **What it changes.** Limits a policy to larger municipalities or to chosen counties. Acts on **reach** through `exclusions.ts` `reformReach`. One threshold needs **no mechanism change**: `ExcludedPlace` must take county subdivisions (10-digit codes; Pennsylvania townships are county subdivisions, not places) as well as places, a data-path widening. HB 2185's three tiers (duplex from 5,000 residents, triplex from 10,000, quadplex from 20,000) need homes per project capped by the municipality's tier in `runMissingMiddleBenchmark`: **a model change**, built with the lot-fit group.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Municipal population | measured | Census Population Estimates Vintage 2025, sub-county (`census_popest_subcounty`; public domain) | per municipality | no margins |
| Single-family detached and all homes by municipality | measured | ACS 5-year B25024, county subdivisions (public domain) | per municipality | ACS margins |
| Municipal land area (HB 2185 density test) | measured | Census Gazetteer, county subdivisions | exact | exact |
| Share of lots in smaller towns sitting in districts dense enough to qualify | assumed | Judgment; zoning district maps not in the model | 0.05 | 0 to 0.25 |

3. **Checks.** "Statewide" equals the official run bit for bit; the Philadelphia and Pittsburgh exclusion nests. A threshold above the largest municipality gives zero. Output is non-increasing in the threshold. Municipal homes sum to the county's ACS total within rounding. **Published comparison:** not needed (measured coverage). **Error bar:** one full run per threshold.
4. **Disclosure.** "HB 2185's density test applies to zoning districts, which the model cannot see; it uses the municipality's population and an assumed share of qualifying dense districts in smaller towns." **Likely bias: low.**
5. **Dependencies.** Place exclusions (D-082). opt_out edits the same file and follows it.

### 3.10 tod_frequency: transit frequency that counts

1. **What it changes.** How often buses must run for a stop to count (rail only, or a peak headway of 10, 15, 20 or 30 minutes). Acts on the **site inventory** (station areas). **No model change**: `adapters/national/gtfs_frequent_stops.py` rebuilds the stop table at each headway; `runTodBenchmark` reads it unchanged.
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Bus and BRT stops with peak departures | measured | FTA NTD GTFS weblinks and their feeds (D-239, D-241; public domain; restricted feeds skipped, D-272, D-278) | per stop | one weekday's schedule |
| Headway that makes a stop count | borrowed | California Public Resources Code 21155(b), 15 minutes (today's rule); other settings are the user's | 15 min | 10 to 30 |
| Added homes in five years, share of station-area stock | borrowed | K10: Greenaway-McGrevy and Phillips (2023), JUE 136; Kestelman (2025), JCHS working paper; Liao; Peng; Büchler and Lutz (2024) | 0.033 | 0 to 0.05 |

3. **Checks.** 15 minutes reproduces the official stop table hash and run bit for bit. A longer headway gives a superset of stops, so station-area homes and output never fall. "Rail only" equals the `--allow-rail-only-tod` run. Station-area homes never exceed county homes. **Published comparison:** K10 range; Kestelman (2025) found no permitted-home effect in Los Angeles incentive areas, many defined by bus service, so wider settings are read against a zero-effect case. **Error bar:** one full run per setting.
4. **Disclosure.** "Looser frequency rules add bus stops whose areas take a rate measured mostly around rail and citywide upzonings; Los Angeles's bus-defined incentive areas showed no permitted-home effect." **Likely bias: high.**
5. **Dependencies.** TOD benchmark (D-050, D-053, D-239).

### 3.11 opt_out: local opt-out and the floor clause

1. **What it changes.** Whether towns may opt out, and the minimum they must still allow. Acts on **reach**: in `exclusions.ts`, a per-draw share of each county's lots opts out, with more weight on towns whose current rules restrict the use; opted-out lots keep a floor credit (the `local_adu_partial_credit` pattern in `localLawShare`). **Model change.**
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Share of lots in towns that opt out | assumed | Judgment. Candidate source not yet read: Connecticut's official record of towns that opted out of Public Act 21-29's ADU provisions before 2023 | 0.25 | 0 to 0.7 |
| Odds that a town restricting the use today opts out | assumed | Judgment; restrictive status measured for tracked towns (`42.json`) | 2.0 | 1.0 to 4.0 |
| Share of the reform an opted-out town still allows | assumed | Judgment; set from the floor text when a bill has one | 0.2 | 0 to 0.5 |

3. **Checks.** "No opt-out" equals the official run bit for bit. Opt-out share 0 equals "no opt-out"; share 1 with floor 0 gives zero. Output is non-increasing in the share and non-decreasing in the floor. Excluded places are never counted twice. **Published comparison:** Connecticut's opt-out count for an ADU bill, once read. **Error bar:** one full run per setting.
4. **Disclosure.** "How many towns opt out, and which, is assumed; the result moves almost one for one with that share." **Likely bias: unknown.**
5. **Dependencies.** reach_population (same file, built first); local ADU law (D-109).

### 3.12 by_right: by right or a relief path

1. **What it changes.** Whether approval is automatic or needs a hearing. Acts on **builder economics** (the `approvalClock.ts` `clockEffect` terms run in reverse: carry cost of extra months and the timing part of the risk premium) and **uptake** (approval odds and deterrence on eligible lots before `adoptionIncrement`). **Model change.**
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Share of hearing applications approved | assumed | Judgment; no Pennsylvania hearing board data read | 0.8 | 0.5 to 0.95 |
| Months a hearing adds | assumed | Judgment. Candidate sources not yet read: Manville, Monkkonen, Gray and Phillips (2023), "Does Discretion Delay Development?", JAPA 89(3); D'Amico, Soltas and Wang (2026) durations paper | 3 | 1 to 9 |
| Share of would-be projects never proposed | assumed | Judgment; no published estimate read | 0.2 | 0 to 0.5 |
| Timing part of the small builder's risk premium | assumed | `ac_permit_risk_share` (approval-clock lever, judgment) | 0.075 | 0 to 0.15 |

3. **Checks.** "By right" equals the official run bit for bit. "Hearing" ≤ "by right" everywhere. Odds 1, months 0 and deterrence 0 give exactly the by-right run. The approval-clock bounds hold (cost ratio ≥ 1; premium cut ≤ the timing part). **Published comparison:** none convertible read; Manville et al. (2023) as a direction check once read. **Error bar:** two full runs per bill.
4. **Disclosure.** "Approval odds, delay and the share of owners a hearing deters are assumptions; no Pennsylvania hearing data were read." **Likely bias: unknown.**
5. **Dependencies.** Approval-clock lever (E-080, D-116); shares time and risk terms with design_standards.

### 3.13 design_standards: objective design standards

1. **What it changes.** Clear written design rules instead of case-by-case review. Acts on **builder economics**: a design cost premium in `proforma.ts` `CostTerms`, and part of by_right's review time and risk (`approvalClock.ts`). **Model change.**
2. **Inputs.**

| Input | Label | Source | Central | Range |
| --- | --- | --- | --- | --- |
| Hard-cost premium from discretionary design requirements | assumed | Judgment; no convertible published estimate found | 0.02 | 0 to 0.08 |
| Share of lots in towns with case-by-case design review | assumed | Judgment by density class; the tracker does not record it | 0.3 | 0.05 to 0.7 |
| Share of by_right's extra time and risk caused by design review | assumed | Judgment | 0.3 | 0 to 0.6 |

3. **Checks.** "Local review" equals the official run bit for bit. "Objective standards only" ≥ "local review" everywhere. Premium 0 and time share 0 give no change. Output is non-decreasing in the premium removed. **Published comparison:** none found. **Error bar:** two full runs per bill.
4. **Disclosure.** "The cost and delay of case-by-case design review are assumptions; no study measuring them was read. This is the lever with the least evidence." **Likely bias: unknown.**
5. **Dependencies.** by_right (shared terms).

## 4. Bills each lever would let us run fully

"Already" means the bill's clause is in today's runs and the lever only shows its effect; "partly" means the lever helps but a further input is missing.

| Lever | Pennsylvania | Kansas | Indiana |
| --- | --- | --- | --- |
| adu_per_lot | SB 1346 § 603.2(a) "at least one" (partly); HB 2186 § 6302 (already) | none | none recorded |
| owner_occupancy | HB 2186, SB 1346, HB 2185 owner bars (already) | SB 418 silent (partly) | none recorded |
| max_stories | HB 2185 sets no height limit (partly: local limit drawn) | none | none recorded |
| min_lot_size | none | SB 418 New Sec. 3(a)(4) (already, variant ks_sb418) | none recorded |
| setbacks | **HB 2186 § 6305(6) and (4), SB 1346 § 603.2(h): yes** | SB 418 New Sec. 3(a)(4) and Sec. 5(c), no number (partly) | none recorded |
| single_stair | none | none | none recorded |
| parking_per_home | HB 2155 § 511 (already) | SB 418 New Sec. 3(a)(2) single-car garages (partly: one-home permits) | none recorded |
| fee_amount | HB 2185 § 603(f) park fees (partly: needs a park-fee share) | none | none recorded |
| reach_population | **HB 2185 § 602(d)(1) to (3): yes**, with the tier cap | none | none recorded |
| tod_frequency | none | none | none recorded |
| opt_out | none | SB 418 New Sec. 2 opt-in review (already, approval-clock lever) | none recorded |
| by_right | HB 2186, SB 1346, HB 2185 (already) | SB 418 New Sec. 1(c)(1) (partly: discretionary share today assumed) | none recorded |
| design_standards | **HB 2186 § 6305(7): yes; HB 2185 § 602(a): yes with lot-fit** | SB 418 New Sec. 3(a)(3) one-side finish (partly) | none recorded |

**Net effect for the library.** HB 2186 and SB 1346 become complete on setbacks and design (two clauses each now `not_modeled`). HB 2185 becomes complete on its population thresholds, objective standards and height (with lot-fit), leaving infrastructure review, concurrency, permitting parity and its 60-day deadline. Kansas SB 418 gains its garage, finish and by-right clauses in part.

**Indiana.** No Indiana bill text is in the repository, the statute register or `bills/definitions`; Indiana runs today are the benchmark scenarios only. No Indiana bill is listed for any lever until its text is read through the registered fetch path and recorded in the statute register.

## 5. Dependencies and build order

**Shared by every lever** (one integrator owns them; builders hand over a flag or `--set` spec): `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` exports. **Model files touched:** `benchmarks.ts` by parking_per_home, the lot-fit group and the ADU group, so those three run in different waves.

| Wave | Group (parallel within a wave, no shared model file) | Levers | Files | Model change |
| --- | --- | --- | --- | --- |
| 1 | stop table | tod_frequency | `adapters/national/gtfs_frequent_stops.py`, pipeline stop tables | no |
| 1 | fee grid | fee_amount | grid rows only | no |
| 1 | single-stair variant | single_stair | `singleStair.ts` table, `assumptions/levers/single_stair.yaml` | no |
| 1 | lot-size variant | min_lot_size | `lotSizeCap.ts` table, `assumptions/levers/lot_size_caps.yaml` | no |
| 1 | municipal reach | reach_population (one threshold) | `exclusions.ts`, pipeline sub-county tables | no |
| 2 | parking cap | parking_per_home | `benchmarks.ts` (`runParkingBenchmark`, `spacesPerHome`) | yes |
| 2 | approval process | by_right, design_standards | `approvalClock.ts`, `proforma.ts` | yes |
| 2 | opt-out | opt_out | `exclusions.ts` (after wave 1's reach) | yes |
| 3 | lot fit | setbacks, max_stories, HB 2185 tier cap | `lotFit.ts` (new), `eligibility.ts`, `benchmarks.ts` (`runMissingMiddleBenchmark`) | yes |
| 4 | ADU ledger | adu_per_lot, owner_occupancy | `siteInventory.ts`, `benchmarks.ts` (`runAduBenchmark`) | yes |

Why this order: wave 1 needs no mechanism change and rests on the strongest data; wave 2's changes are each confined to one formula; the lot-fit group changes what fits on a lot for two scenarios at once; the ADU ledger goes last because it touches the shared lot ledger behind the combined-bills result (D-367), where an error would move every combined figure.

## 6. Where honest evidence is thinnest

1. **design_standards**: every input is assumed; no study of the cost or delay of case-by-case design review was found.
2. **by_right**: approval odds, hearing delay and deterrence are assumed; the candidate delay study is not yet read.
3. **opt_out**: the opt-out share drives the result almost one for one and is assumed; Connecticut's record is a candidate, not read.
4. **adu_per_lot**: the second-unit rate is assumed; Seattle and California could measure it, not yet read or permitted.
5. **max_stories and setbacks**: lot shape, coverage and local setbacks are assumed for Pennsylvania; the floor-area table is a placeholder until read.
6. **owner_occupancy**: the blocked share is a judgment; the adopting share is borrowed from New Hampshire with a small Pennsylvania check.

Strongest: fee_amount, reach_population and tod_frequency (measured data or the contest's own figure), though the TOD rate itself is borrowed and wide.
