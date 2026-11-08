<!-- glassbox-sources: {"terms": "validation/accuracy/truth_terms_review.json"} -->
# ACCURACY-PARTA-REGISTRATION.md: registration for the eligible-lot stack (Part A, E-185)

**Deferred (D-334, Paul, 2026-11-07).** E-185 stays unscored: the hand checks need one independent human reviewer for about 1,020 lot rows and none is available (an agent cannot be shown the lots blind, and under the counts-only rule it cannot fetch parcel records), and A3 and A4 are INSUFFICIENT EVIDENCE by construction, so it cannot pass. Nothing is unlocked or drawn; every Part A figure is labelled "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)" (docs/E185-SCORING-PLAN.md).

**Status (2026-10-25, D-290; approved by Paul with two clarifications, D-297).** All ten decisions in §8 are approved. Clarification 2 (counts and statistics only for Part A) is written into §1, and clarification 3 (every judgment value has a plausible range, a registered sensitivity test and a dashboard setting labelled "judgment") is §5a. **E-185 is registered (2026-10-25) under protocol v2.2, with nothing scored:** `validation/registrations/e185_registration.json` (renamed from the draft) and its `validation/experiments.json` entry. Version 2.2 (D-297, decision 8) adds the Part A components to protocol v2 as `eligible_lot_test`, built on version 2.1 (D-294), with 2.1 archived byte for byte. No model number, golden, assumption or production output changed, and no data file was downloaded. It is scored once, after the Part C audit fixes the usable counties.

**What this covers.** The first instruction of `docs/GLASSBOX-ACCURACY-SPEC.md`, Part A half:
- for each of the 8 steps: open sources for PA (publisher, URL, terms status, in the repository or a download), the evidence label, how the lots removed are counted, and how the step is tested;
- the HOA proxy and the infrastructure proxy, with formulas and uncertainty;
- the building-footprint licence check;
- the bill check for HOA and deed overrides through `packages/law`;
- the test design, proposed pass thresholds and leakage notes.

The Part C coverage audit plan is in `docs/ACCURACY-PARTC-AUDIT-PLAN.md`. Part A's parcel-based steps depend on it.

**Read for this memo:** the accuracy spec; `docs/BUILDER-ECONOMICS-REBUILD.md`; `docs/BUILDER-ECONOMICS-R1.md` (origin/stageR/builder-econ, D-289); `docs/GLASSBOX-DASHBOARD-SPEC.md` (Section 8 funnel); `packages/law` (reach, loophole finder, lever map); `model/src/eligibility.ts` and `lotsWithRoom` in `model/src/benchmarks.ts`; D-042, D-043, D-045, D-057, D-255, D-282, D-286 (origin/stageR/revision1) and D-287; `validation/protocol_v2.json`; `pipeline/source_access.py`, `pipeline/access_extra.yaml`; `data-catalog/not-usable.md`, `data-catalog/licensing-flags.md`, `data-catalog/pa-counties.md`.

**Integrity.** No permit outcome, sealed case, locked-set row or masked-state output was read. The only network reads were five terms and metadata pages for the Part C dry check, through the guard (Part C memo, §6).

**Known terms limitation, now removed (D-299, D-302, D-334; Paul 2026-10-25, 2026-10-26 and 2026-11-07).** York County's PASDA parcel layer (2022) says in its metadata that the data were developed for internal use and for illustration and demonstration purposes only; our data rules do not allow that (D-297, item 14). York is excluded from both halves of this registration (§6, row 9), and Part C does not allow Allegheny, Centre, Crawford, Dauphin or Washington (D-302; docs/ACCURACY-PARTC-AUDIT-REPORT.md). York is one of the Pennsylvania truth rows whose terms never cleared: <!-- gen:parta_terms start -->
Under <span class="k" data-lit="ref">D-334</span>, the <span class="n" data-src="terms" data-path="/next_version/removed" data-rule="int">15</span> Pennsylvania rows of the <span class="k" data-lit="ref">D-042</span> lot-count truth set whose terms never cleared are removed (Model and Assumptions <span class="k" data-lit="ref">limit 67</span>); before that they were disclosed as one known terms limitation (<span class="k" data-lit="ref">D-302</span>). The Part A universe (its first funnel stage) reads the refitted truth set. The eligible-lot validation, the eligible_k values and the lot-size cap bins are refitted without the removed rows (<span class="n" data-src="terms" data-path="/next_version/removed" data-rule="int">15</span> of the <span class="n" data-src="terms" data-path="/known_terms_limitation/rows" data-rule="int">16</span>; <span class="n" data-src="terms" data-path="/known_terms_limitation/items/3/county" data-rule="str">Carbon</span> stays and holds no counts, so the figures equal those without all of them), from <span class="k" data-lit="ref">model-freeze-3</span> to now: hide-one-county typical error <span class="n" data-src="terms" data-path="/before/hide_one_county_typical_abs/all" data-rule="pct" data-dp="2">4.91%</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/hide_one_county_typical_abs/all" data-rule="pct" data-dp="2">4.95%</span>; suburban <span class="n" data-src="terms" data-path="/before/hide_one_county_typical_abs/suburban" data-rule="pct" data-dp="2">3.24%</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/hide_one_county_typical_abs/suburban" data-rule="pct" data-dp="2">3.03%</span>; urban <span class="n" data-src="terms" data-path="/before/hide_one_county_typical_abs/urban" data-rule="pct" data-dp="2">11.12%</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/hide_one_county_typical_abs/urban" data-rule="pct" data-dp="2">10.94%</span>; hiding a whole state <span class="n" data-src="terms" data-path="/before/hide_one_state_typical_abs/all" data-rule="pct" data-dp="2">5.84%</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/hide_one_state_typical_abs/all" data-rule="pct" data-dp="2">5.84%</span>; urban <span class="n" data-src="terms" data-path="/before/hide_one_state_typical_abs/urban" data-rule="pct" data-dp="2">11.12%</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/hide_one_state_typical_abs/urban" data-rule="pct" data-dp="2">10.33%</span>; eligible_k_suburban <span class="n" data-src="terms" data-path="/before/eligible_k_suburban" data-rule="exact">0.9594</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/eligible_k_suburban" data-rule="exact">0.9619</span>; eligible_k_urban <span class="n" data-src="terms" data-path="/before/eligible_k_urban" data-rule="exact">0.9007</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/eligible_k_urban" data-rule="exact">0.8906</span>; between-state variance <span class="n" data-src="terms" data-path="/before/between_state_variance" data-rule="exact">0.006472</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/between_state_variance" data-rule="exact">0.006571</span>; lot-count tuning counties <span class="n" data-src="terms" data-path="/before/lot_count_tuning_counties" data-rule="int">193</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/lot_count_tuning_counties" data-rule="int">190</span>; lot-room counties with acreage <span class="n" data-src="terms" data-path="/before/lot_room_n_with_acreage" data-rule="int">242</span> to <span class="n" data-src="terms" data-path="/after/c_next_version/lot_room_n_with_acreage" data-rule="int">239</span>. Validation flag: the urban lot-count class now sits at the minimum pool of <span class="n" data-src="terms" data-path="/minimum_class_pool/value" data-rule="int">5</span> when a state is held out (<span class="n" data-src="terms" data-path="/next_version/flag_rows/0/held_out_state" data-rule="str">Massachusetts</span>; <span class="n" data-src="terms" data-path="/before/smallest_hide_one_state_pool_by_class/urban" data-rule="int">6</span> at <span class="k" data-lit="ref">model-freeze-3</span>). The scores made once at <span class="k" data-lit="ref">model-freeze-3</span> (the locked set, where York was a scored lot-room unit; the blind tests; the retrocasts; the calibration card) were computed with these rows and stay as records: rescoring would reopen the locked and sealed sets, so they are not rescored.
<!-- gen:parta_terms end -->

---

## 0. Where the stack starts today

- **Universe (unchanged):** single-family detached lots per county and draw, `eligibleLotsDraws` from `model/src/eligibility.ts` (D-042: county parcel counts where usable, else ACS detached homes × k with validated errors; D-057 cross-validation).
- **Room (unchanged):** `lotsWithRoom` scales lots by the county's share of lots of about 5,000 sq ft or more relative to the reference place (D-043; a logistic on density and pre-1940 share where parcels are not usable).
- **Single-family-only share (missing middle):** D-045 (own open layer, else same-state siblings across their spread). D-255 kept production's standard value where no layer exists. Revision 1 rule (b) (D-286, ordinance coverage by a fixed order of evidence) is written and approved as rules but not adopted (D-287).
- **Not in the model:** private restrictions, hazards at lot level, historic review, existing use beyond the ACS universe, infrastructure and protected land. The law package already marks recorded covenants as "not modeled, overstates" (`packages/law/src/lever_map.ts`, `str_deed`).

The stack replaces "every detached lot with room is eligible" with the eight steps below. It is a next-version layer shown beside freeze-3 (spec ground rule 1). Freeze-3 numbers do not change.

## 1. How every step counts lots

For county c and draw d, L0 = the universe above. Steps run in the spec's order k = 1..8:

- removed R_k = L_(k-1) × q_k, and L_k = L_(k-1) - R_k;
- q_k is the share of the remaining lots that the step removes;
- **measured** where a parcel or layer overlay gives it (Part C usable counties); **estimated from proxy** elsewhere; **judgment** where only a ranged judgment exists; **user-supplied** when a user uploads local data (dashboard spec §10).

**Step 5 removes nothing.** It reports the lots in special-review areas and applies an odds factor ω5 (default 1 until an evidence-based value is registered, as D-286 amendment 2 did for relief odds).

**Overlaps.**
- In parcel counties, the steps are evaluated jointly per parcel, so each lot is removed once, by the first step that removes it.
- In proxy counties, the proxy shares are combined as independent within the county, an assumption that is labelled.
- Each step also reports its stand-alone count (what it would remove alone), so the order of steps never hides a large step.

**Display.** The dashboard funnel shows L0 to L8 with each step's count (P10, P50, P90), source and label. This is the "unlocked" stage of dashboard spec §8.

**Parcel rule (D-297, clarification 2).** Part A uses count and statistics queries only. Under it:
- the parcel steps use server-side counts and statistics (where clauses and grouped counts);
- overlays use spatial-filter count queries whose filter geometry is our own open layer (flood, slope, easement polygons);
- no parcel record, no parcel geometry and no owner field is downloaded; an owner-name filter may sit inside a count query, and no name is ever retrieved (decision 6).

Lot width from geometry, open area net of the footprint, and joint per-parcel overlap would need parcel geometry, so Part A does not compute them from records. Width and open area use the proxies in §3.3 (frontage where the assessor has it, assessor footprint, the room rule and ρ_fit). Joint overlap uses combined where clauses in one count query where the server supports them, and otherwise the independence rule above, labelled.

The counts-only rule is for Part A. Part C may use record-level parcel data for a county only where the county's open data and terms allow it, as the coverage audit decides (`docs/ACCURACY-PARTC-AUDIT-PLAN.md` §3). Such records stay local and are never committed, use non-personal fields only, and never include owner names.

## 2. The eight steps: sources, labels, counts, tests

Terms status uses the repository's classes: **ok** (public domain or an open licence, recorded); **to check** (believed open, terms and robots not yet read through the guard); **pending** (a terms question is open); **not usable**.

### Step 1. Policy reach

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| Reach map by local government class (MPC, SB 1346, HB 2186; Title 53 reading D-175; first- and second-class cities and the home-rule question D-093) | Glassbox law package from palegis.us texts | `packages/law/src/reach.ts`; https://www.palegis.us | ok (law corpus review, `pipeline/law/sources.json`) | Yes |
| Municipal population and housing by type (ACS county-subdivision tables B01003, B25024; HB 2185 tiers) | U.S. Census Bureau | https://www2.census.gov/programs-surveys/acs/summary_file/ | ok, public domain | **Download needed.** Approved for revision 1 (D-286 amendment); reuse here approved (decision 4, D-297) |
| Zoning coverage: own open layers and same-state siblings (D-045), or revision 1 rule (b) order of evidence (D-286) | Counties (York, Philadelphia, Montgomery, Adams, Bucks, Centre, Snyder, Union and others) | `validation/zoning_siblings.json`, `validation/zoning_validation.json` | ok per layer (catalog rows) | Yes (derived files) |
| Municipal boundaries (TIGER county subdivisions) | U.S. Census Bureau | https://www2.census.gov/geo/tiger/ | ok, public domain | County level yes; county subdivisions download needed |

- **Label:** measured for class and tier (statute plus Census counts); zoning share measured where the county has its own layer, estimated from proxy (siblings) elsewhere.
- **Count:** q_1 = 1 − Σ_m (share of the county's detached lots in municipality m × reached_m × zoned share_m). reached_m comes from the reach map and the bill's tiers. zoned share_m comes from the D-045 or rule (b) coverage.
- **Test:** the reach map has golden fixtures (`packages/law/fixtures/reach`); the zoning share already has its leave-one-out record (D-045: typical error 0.04, worst 0.21). New tests: (a) unit test that the municipal shares sum to 1 per county; (b) hand-check of 20 municipalities' class and tier against the official list (A1).

### Step 2. Private restrictions (HOA, condominium and deed restrictions)

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| American Housing Survey public use files 2015-2023: HOA or condominium fee, year built, units in structure, metro and division | U.S. Census Bureau / HUD | https://www.census.gov/programs-surveys/ahs/data.html | ok (catalog: AHS usable) | **Download needed** (also on the R1 list, item 8) |
| ACS B25127 (tenure by year built by units in structure), county, 2020-2024 | U.S. Census Bureau | ACS summary file, as above | ok | **Download needed** |
| TIGER/Line all-roads edges (subdivision form: dead-end and loop share) | U.S. Census Bureau | https://www2.census.gov/geo/tiger/ | ok, public domain | **Download needed** |
| Assessor condominium and planned-community codes; association-owned common-area parcels | Counties (Part C usable list) | Part C audit | per county | Count queries only, after the audit |
| User-supplied HOA lists (dashboard local data) | User | n/a | user-supplied | n/a |

Not used: county recorder-of-deeds indexes (logins or fees in the counties seen); any commercial parcel or covenant aggregator.

- **Label:** estimated from proxy (AHS shares); judgment (share of governed lots whose documents bar the housing type); measured where an assessor flag exists.
- **Count and formula:** §3.1. The bill check (§4) decides whether this step applies at all.
- **Test:** A3 against measured flags where any exist (§5). With fewer than 5 test counties holding a measured flag, the step reports INSUFFICIENT EVIDENCE and stays labelled "proxy, not validated".

### Step 3. Physical fit

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| County parcels and assessment: lot area, frontage, living area, stories, use | Counties via PASDA, WPRDC, OpenDataPhilly and county portals | Part C audit | per county (Part C) | PA rows for 35 counties (24 with single-family counts) in `validation/eligible_lots_truth.json`; fields per Part C |
| Room model (logistic on density and pre-1940 share) | Glassbox (D-043) | `model/src/eligibility.ts`; `validation/eligible_lots_validation.json` | n/a | Yes |
| Footprints: county open layers (Allegheny, Philadelphia in the catalog) | Counties | `data-catalog/catalog.md` | ok (catalog usable) | Not downloaded |
| Footprints: Microsoft US Building Footprints; Overture buildings | Microsoft; Overture Maps Foundation | https://github.com/microsoft/USBuildingFootprints; https://docs.overturemaps.org/attribution/ | **ODbL, restricted by project decision** (§3.3) | No |
| Setbacks and coverage | The bill's own caps (law package lever settings); otherwise a labelled judgment default | `packages/law` | ok | Yes (bill text) |

- **Label:** measured in parcel counties (lot area, frontage); estimated from proxy for the footprint (living area ÷ stories) and in counties without parcels (room model plus the fit ratio below); judgment for default setbacks.
- **Count:** a lot fits housing type t if all three hold:
  - lot area ≥ A_t;
  - width ≥ W_t;
  - open area ≥ F_t + separation, where open area = lot area − footprint − the setback yards.
- **Thresholds A_t, W_t, F_t:** from the bill (for example the ADU floor area in SB 1346 and HB 2186). Where the bill is silent, the room rule (about 5,000 sq ft, D-043) and judgment yards (front and rear 25 ft, sides 10 ft; plausible range ±40%, that is 15 to 35 ft and 6 to 14 ft; §5a).
- **Counties without parcels:** q_3 = 1 − room share × ρ_fit,class. ρ_fit is the ratio of full-fit share to room share, measured by density class in development parcel counties, carried with its spread.
- **Test:** A1/A2 hand-check for the parcel version; A3 for ρ_fit in test counties; A4 end to end.

### Step 4. Hazards

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| National Flood Hazard Layer (SFHA zones A, AE, AH, AO, AR, A99, V, VE) | FEMA | https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer | ok, public domain (`sources.yaml:fema_nfhl_county`) | County area statistics only; **flood polygons for PA need download** |
| 3DEP elevation (1 m and 1/3 arc-second DEMs; slope) | USGS | https://www.usgs.gov/3d-elevation-program | ok, public domain (dashboard spec §12 already names it) | Shaded relief only (`hero_usgs_shaded_relief`); **DEM tiles need download** |
| U.S. Landslide Inventory | USGS | https://www.usgs.gov/programs/landslide-hazards | to check (federal work, expected public domain) | **Download needed** |
| Abandoned Mine Land Inventory (e-AMLIS) | U.S. Office of Surface Mining Reclamation and Enforcement | https://amlis.osmre.gov/ | to check (federal work) | **Download needed** |
| PA mine maps and DEP mining layers; PA Geological Survey landslide layers on PASDA | PA DEP; PA DCNR | https://www.pasda.psu.edu/ | **pending**: DEP layers carry the same "not for commercial use or resale" question as the sewer areas until read | No |
| 2020 Census blocks with housing counts (proxy overlay) | U.S. Census Bureau | `sources.yaml:census_pl_blocks` | ok | Yes |

- **Label:** measured in parcel counties (overlay), estimated from proxy elsewhere (2020 block housing counts overlaid on the hazard polygons; a block counts by its internal point).
- **Count:** a lot is removed if 50% or more of its area is in the SFHA, or 50% or more of it has slope over 25%, or it intersects a mapped landslide polygon. Those figures are judgment, each with a plausible range and a sensitivity test (§5a).
- **Undermined areas** (e-AMLIS, mine maps) are flagged, not removed, because in western PA they cover large built areas where homes are built with mine subsidence insurance. They feed the cost side (Part C) instead.
- **Test:** A1/A2 (does the overlay implement the rule), A4. Since the hazard layers are themselves the truth, the hand-check verifies geometry and rule, not the maps.

### Step 5. Special review (counted, not removed)

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| National Register of Historic Places spatial data (districts and properties) | National Park Service | https://www.nps.gov/subjects/nationalregister/data-downloads.htm | to check (federal work) | **Download needed** |
| Local historic districts (Philadelphia, Pittsburgh and others found in Part C) | Cities and counties | OpenDataPhilly; WPRDC; county portals | per layer (Philadelphia and WPRDC ok) | No |
| PA-SHARE (state historic resources) | PA Historical and Museum Commission | n/a | **not usable**: account login | No |

- **Label:** measured where layers exist; elsewhere "not available" (no proxy). An unknown district never becomes zero.
- **Count:** lots in an NRHP district or a local historic district. ω5 = 1 (no reduction) until an evidence-based odds value is registered.
- **Test:** A1 precision on 100 counted lots.

### Step 6. Existing use

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| Assessment use codes (single-family detached, multi-unit, mixed, nonresidential, farm with dwelling) | Counties (Part C) | Part C audit | per county | Use-code maps for the 35 PA rows in `validation/eligible_lots_truth.json` |
| ACS B25024 detached homes (the universe) | U.S. Census Bureau | ACS | ok | Yes |

- **Label:** measured in parcel counties. In other counties the step is embedded in the universe (ACS detached homes), so it removes 0 beyond it, labelled "in the universe".
- **Count:** parcels in the detached universe whose use code is not a candidate (multi-unit, mixed, nonresidential, institutional, common area). Farm parcels with a dwelling stay unless step 8 removes them.
- **Test:** the D-042 universe validation stands; A1/A2 for the code map.

### Step 7. Infrastructure

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| PA DEP sewer service areas | PA DEP | via PASDA | **not usable** ("not for commercial use or resale", spec ground rule 4) | No |
| DEP Act 537 plan status and on-lot sewage areas | PA DEP | catalog `PA-other-dep-act537` | **pending** (same DEP question) | No |
| County or authority sewer service areas (Adams County on its server; others from Part C) | Counties, authorities | Part C audit | per layer (Adams: disclaimer only per `pa-counties.md`) | No |
| Assessor utility fields (York's file has a UTILITY field) | Counties | Part C audit | per county | No |
| Community Water System service area boundaries | U.S. EPA | https://www.epa.gov/ground-water-and-drinking-water | to check (federal work) | **Download needed** |
| Clean Watersheds Needs Survey 2022 (population receiving collection, by facility and county) | U.S. EPA | https://www.epa.gov/cwns | to check (federal work) | **Download needed** |
| 1990 Census sewage disposal and source of water, block groups | U.S. Census Bureau | https://www2.census.gov/ (1990 summary tape files) | ok, public domain | **Download needed** |
| AHS sewage disposal and water source by year built and metro status | U.S. Census Bureau / HUD | AHS, as step 2 | ok | **Download needed** (same files as step 2) |

- **Label:** measured where an open service-area layer or assessor utility field exists; estimated from proxy elsewhere (§3.2).
- **Count:** for 2-6 unit options, lots without public sewer are removed. For ADUs they are counted and kept with an odds factor ω7 = 1 until evidence is registered (decision 5). Capacity limits are not modeled: no open source found, and DEP's Chapter 94 material is under the same DEP terms question. This is disclosed as an overstatement.
- **Test:** A3 against measured service areas or utility fields in test counties; A4.

### Step 8. Protected land

| Source | Publisher | URL | Terms | In repository? |
|---|---|---|---|---|
| PAD-US 4.x (fee, easement, designation) | USGS Gap Analysis Project | https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-overview | to check (federal work; expected public domain) | **Download needed** |
| National Conservation Easement Database | NCED partners | https://www.conservationeasement.us/ | **to check** (not federal; licence not yet read) | No |
| PA agricultural conservation easements | PA Department of Agriculture | via PASDA | **to check** (PASDA metadata, read per dataset) | No |

- **Label:** measured (overlay) in parcel counties; estimated from proxy elsewhere (block housing counts in easement polygons).
- **Count:** lots intersecting an easement polygon, or fee-owned protected land, by more than 50% of their area (judgment, range in §5a).
- **Test:** A1/A2; A4.

## 3. Proxy methods

### 3.1 HOA and private-restriction proxy (step 2)

**Base share from the AHS.** For AHS geography g and year-built band y (before 1960, 1960-1979, 1980-1999, 2000 on), s_g,y is the weighted share of owner-occupied single-family detached homes reporting a homeowners' or condominium association fee above zero, pooled over the 2015-2023 public use files. The variable names are to be confirmed from the codebook after download. Owner-occupied homes are used because renters often do not know the fee. The share is applied to all detached lots, a labelled assumption.

**Geography.**
- g is the AHS metro area holding county c (Philadelphia or Pittsburgh areas) where the pooled metro sample has at least 100 such homes in band y.
- Otherwise g is the Middle Atlantic division by metro status.
- Shrinkage: ŝ_g,y = (n s_g,y + n0 s_div,y) ÷ (n + n0), with n0 = 200, a **judgment** with plausible range [100, 400] (the same as R1 §2.3; §5a).

**County share and count:**

  p_HOA,c = Σ_y w_c,y × ŝ_g(c),y

  R_2,c = L_1,c × p_HOA,c × r_t × (1 − o_b)

where:
- w_c,y is the county's share of detached homes in band y (ACS B25127);
- r_t is the share of association-governed lots whose recorded documents bar housing type t, a **judgment**: ADU triangular (0.5, 0.8, 1.0); 2-6 units triangular (0.8, 0.95, 1.0). Each triangle's ends are its plausible range (§5a);
- o_b = 1 if the bill overrides private restrictions and 0 if not (§4). With o_b = 1 the step removes nothing, and the funnel says the bill overrides them.

**Subdivision form.**
- A tract-level form index z (the share of TIGER road length in dead ends and loops, standardised within PA) enters as logit p = logit(Σ_y w ŝ) + β z.
- It enters only if a measured HOA indicator exists in at least 5 development counties to fit β. Otherwise β = 0 and z is reported as a diagnostic.
- A measured indicator is an assessor condominium or planned-community code, or a count of association-owned common-area parcels. The latter needs an owner-name filter inside a count query, with no names retrieved (decision 6).

**Uncertainty (P10 to P90 over 400 draws):**
1. AHS sampling: ŝ drawn from a Beta with the AHS replicate-weight standard error;
2. r_t drawn from its triangle;
3. once A3 is scored, a validation error term on the log-odds drawn from development-county residuals (as `eligibility.ts` does for lots);
4. n0 at 100 and 400 as the registered sensitivity (§5a), not drawn.

Until step 3 exists, the range is labelled "sampling and judgment only, not validated".

**Known gap.** Deed restrictions outside associations (older plats with single-family covenants and no fee) are not in the AHS item and have no open source. They are not estimated, so the stack overstates eligible lots there. This is disclosed on the step and is a user-supplied input on the dashboard.

### 3.2 Infrastructure proxy (step 7)

**Measured first.** Use open service-area polygons (county or authority layers, EPA water system boundaries for water) and assessor utility fields wherever the Part C audit finds them. Each source carries its own terms row. PA DEP service areas are never used (spec ground rule 4).

**Proxy elsewhere (labelled "estimated from proxy: density and age"):**
1. **Fit on 1990 block groups** in development counties, the last census to ask the question: logit(sewered share_bg) = a + b1 ln(housing density_bg) + b2 (share built before 1940)_bg + b3 (in a 1990 urbanized area)_bg.
2. **Apply to 2020 block groups**, with homes added since 1990 entering through the current density. Lots per block group come from ACS B25024 detached homes (download).
3. **Calibrate each county's total** to EPA CWNS 2022 population receiving collection ÷ ACS population with one log-odds shift per county, so the county level is measured and the proxy only distributes it.
4. **Water:** the same form with the 1990 source-of-water table, overridden by EPA service-area polygons where they exist.

**Count:** R_7,c = L_6,c × (1 − p_sewer,c), with p_sewer,c = Σ_bg lots_bg × p_sewer,bg ÷ Σ_bg lots_bg. This applies to 2-6 unit options. For ADUs the lots are counted with ω7 (decision 5).

**Uncertainty:** draws from the fit's coefficient covariance, the hide-one-county residual spread from the 1990 fit, and the CWNS calibration error (the facility-to-county allocation, ±10% judgment until measured; §5a). Counties with no CWNS record are labelled "uncalibrated" with the wider range.

### 3.3 Building footprints: licence check

| Source | Licence | Our rules | Proposed use |
|---|---|---|---|
| Microsoft US Building Footprints (v2) | ODbL 1.0 | Catalog `US-building_footprints-msft`: restricted_not_used; not-usable list: "ODbL ... share-alike; runtime-only use with aggregate outputs and attribution if adopted later"; CLAUDE.md §16 | Not used unless Paul adopts runtime-only use (decision 7) |
| Overture buildings theme | The whole theme carries ODbL (OSM and Microsoft components) plus CC BY 4.0 parts | Same: catalog restricted_not_used | Same |
| OpenStreetMap | ODbL 1.0 | Same | Same |
| County footprint layers (Allegheny, Philadelphia; others from Part C) | Disclaimer or city licence | Catalog usable | Use where present |
| Assessor living area ÷ stories (+ a garage allowance) | County terms (Part C) | Part C rules | **Default footprint proxy** in parcel counties |

**Approved (decision 7, D-297):** keep ODbL footprints out. Use the assessor-based footprint and the county layers. Revisit only if A1/A2 fails for physical fit because of the footprint.

Runtime-only ODbL use would be compatible with private, local work (D-258), with aggregate outputs and an attribution notice. But any later publication of a derived database would have to stay ODbL, so it would be a project decision, not a quiet default.

## 4. Bill check for HOA and deed overrides

**How it works now.**
- The loophole finder scans each bill for category `str_deed` (`packages/law/data/loopholes.json`), with a note pattern "may not supersede any deed restriction".
- Golden findings (`packages/law/fixtures/loopholes/pa_loopholes_golden.json`) mark HB 2186 and SB 1346 **open**, and note that the bill keeps private deed restrictions and covenants in force.

**What the PA bills say.** This was read from the law snapshot of 2026-10-23, a local file, with no download:

| Bill | Text on private restrictions | o_b | Funnel wording |
|---|---|---|---|
| HB 2186 (ADU) | "may not supersede any deed restriction, covenant or agreement"; also master deeds and planned-community documents (68 Pa.C.S. § 5103 defined) | 0 | "This bill does not override HOA bans, which exclude an estimated [N] lots" |
| SB 1346 (ADU and middle) | Same carve-out in both permissions | 0 | Same |
| HB 2185, HB 2155, HB 2109 | No covenant, supersede or planned-community language | 0 (silence keeps private restrictions in force: a reading for counsel, labelled judgment) | Same, with "the bill is silent" |

**Gap to fix before use (code change after approval).**
- `str_deed`'s `closed_if` pattern closes the category when a bill bars towns from requiring a covenant. That is the Montana pattern, and it leaves private covenants untouched.
- For Part A that would wrongly read as an override.
- Proposed: a separate category `private_restrictions_override`, closed only by language that voids or overrides private covenants or association documents for the permitted use. It is scanned in every bill version, with golden fixtures for the five PA bills, and o_b is read from it.

## 5. Test design

**Protocol v2 has no metric for count accuracy.** The registration carries these components in an `eligible_lot_test` block. The protocol-native part is report-only: the gate is `report_only` and the protocol check passes. Decision 8 (approved, D-297) adds them to protocol v2: version 2.2's `eligible_lot_test` fixes the components, gating flags and thresholds below, the protocol check refuses a registration whose block differs, and `pipeline/protocol_v2.py` `eligible_lot_result` scores them. E-185 is registered under 2.2.

**Split (fixed now, computed after the Part C audit).**
- Part C usable counties are split by a salted hash: test if sha256("glassbox-partA-2026-10-25|" + geoid) ÷ 16^12 < 0.5, development otherwise.
- Proxy parameters (β, the infrastructure logit, ρ_fit, the HOA error term) are fitted on development counties only.
- A reader refuses test-county measured values until the scoring commit, as R1 §6 risk 6 does.

| Id | Component | What is compared | Proposed threshold | Gating |
|---|---|---|---|---|
| A1 | Hand-check precision, per measured step (1 zoning, 3, 4, 6, 7 measured, 8; step 5 counted lots) | 100 lots the step removed (or counted), drawn by seed 20261025, stratified by density class, in test counties; a reviewer blind to the stack's verdict checks each lot against the primary layer, the parcel record and public-domain aerial imagery | Point ≥ 0.85 and Wilson 95% lower bound ≥ 0.75; fewer than 30 removed lots: INSUFFICIENT EVIDENCE | yes |
| A2 | Hand-check miss rate, per step | 400 lots the stack kept, same draw | ≤ 0.05, upper bound ≤ 0.10 | yes |
| A3 | Proxy calibration (HOA, infrastructure, ρ_fit) | In test counties with a measured value: the county's measured share against the proxy's P10-P90 and median | 80% range covers the measured share in [0.65, 0.95] of counties; mean absolute error ≤ 0.08 share points (≤ 0.10 for HOA); fewer than 10 counties: INSUFFICIENT EVIDENCE (protocol minimum clusters) | yes |
| A4 | End to end | Each test county run in proxy mode (as if it had no parcels) against measured mode | Median abs log ratio of L8 ≤ 0.15; 80% coverage in [0.65, 0.95]; ≥ 10 counties | yes |
| A5 | Observed construction (location steps only: reach, HOA, hazards, infrastructure, protected land) | Parcels in test counties whose current use shows a 2-4 unit building or second dwelling with year built 2015 or later: the share the location steps would exclude | Report only. Expected: below the stack's overall exclusion rate | no |
| S1 | Judgment sensitivity (§5a) | L8 and each step's count with each judgment value at its low, central and high setting, one value at a time, the others at central | Report only, beside the result | no |

**Combine rule (protocol v2's).** FAIL if any gating component fails; otherwise INSUFFICIENT EVIDENCE if any lacks evidence; otherwise PASS. A step that fails or lacks evidence stays visible in the funnel, labelled "not validated", and is left out of the headline eligible-lot count (decision 9). The result is reported whichever way it falls, scored once.

**Why these thresholds.**
- **A1:** 0.85 is the precision at which at most about 1 in 7 removed lots is a false removal. With n = 100, the 95% half-width is about 0.07, so the lower-bound clause binds.
- **A2:** most steps remove a few percent of lots, so a 5% miss rate is about the size of the step itself.
- **A3 and A4:** the band is wider than protocol v2's 75-85% because 10 to 20 counties give a coverage estimate with about 10 points of sampling error. The 0.15 log bound matches the D-042 lot-count error scale (typical 0.08 in leave-one-out), allowing for the added steps.
- Paul approved these thresholds (decision 3, D-297).

**Observed permits.** Census BPS permits are not located on lots and, under current law, no bill's permission exists. So observed permits cannot validate an eligible-lot count directly. A5 uses the location-based steps on lots where small multi-unit building did happen, the one check of this kind the open data allow.

## 5a. Judgment values: plausible ranges, sensitivity and dashboard settings (D-297, clarification 3)

Every judgment value in this registration has a stated plausible range and a registered sensitivity test (S1 in §5): the stack is run with the value at its low, central and high setting, one value at a time with the others at central, and L8 and the step's own count are reported beside the result. The central setting is the value the stack uses. Where a range already existed it is kept and stated as the plausible range. Where none existed, the range below is new and labelled judgment; for a lot-geometry or share threshold it uses the same ±40% spread already approved for the yards, so that one rule covers them all.

| Value | Step | Low | Central | High | Range basis |
|---|---|---|---|---|---|
| r_t, ADU (share of association lots whose documents bar an ADU) | 2 | 0.5 | 0.8 | 1.0 | Existing triangle; its ends are the range |
| r_t, 2-6 units | 2 | 0.8 | 0.95 | 1.0 | Existing triangle; its ends are the range |
| n0 (shrinkage weight toward the division share) | 2 | 100 | 200 | 400 | Existing range (R1 §2.3) |
| Front and rear yards, where the bill is silent | 3 | 15 ft | 25 ft | 35 ft | Existing ±40%. Convention (±40%, D-299), no published range found |
| Side yards, where the bill is silent | 3 | 6 ft | 10 ft | 14 ft | Existing ±40%. Convention (±40%, D-299), no published range found |
| Smallest lot with room, where the bill is silent (room rule, D-043) | 3 | 0.069 acre (about 3,000 sq ft) | 0.115 acre (about 5,000 sq ft) | 0.161 acre (about 7,000 sq ft) | New: ±40%. Convention (±40%, D-299), no published range found. The freeze-3 value is unchanged |
| Share of the lot in the SFHA that removes it | 4 | 30% | 50% | 70% | New: ±40%. Convention (±40%, D-299), no published range found |
| Share of the lot over the slope limit that removes it | 4 | 30% | 50% | 70% | New: ±40%. Convention (±40%, D-299), no published range found |
| Slope limit | 4 | 15% | 25% | 25% | Published range (amendment 1, D-299): residential steep-slope tiers of 15% (moderately steep, the recommended minimum starting point) and 25% (very steep, the strictest tier) in WeConservePA's Steep Slope Ordinance guide; one-sided above 25% because the guide's 40% thresholds are for non-residential uses. Registered as ±40% (15% to 35%) |
| Landslide rule | 4 | 50% or more of the lot in a mapped polygon | any intersection | any intersection | New, one-sided: the central rule already removes the most lots that the mapped polygons support; no buffer distance is assumed |
| Share of the lot in protected land or an easement that removes it | 8 | 30% | 50% | 70% | New: ±40%. Convention (±40%, D-299), no published range found |
| ω5, odds factor for special review | 5 | 0 | 1 | 1 | New, one-sided: 1 is no reduction, the most a special-review area can allow; the test also runs 0.5 |
| ω7, odds factor for ADUs without public sewer | 7 | 0 | 1 | 1 | New, one-sided: 0 is the alternative in decision 5 (remove them like 2-6 units); the test also runs 0.5 |
| CWNS facility-to-county allocation error | 7 | -10% | 0 | +10% | Existing ±10% |

**Amendment 1 (2026-10-25, before scoring; D-299 item 4).** Paul confirmed the ±40% convention for judgment values without a better source and asked for a published range where research gives one. Each value whose range came from the convention was searched (peer-reviewed papers, government reports, standard planning references, pages cleared by the source guard only). One has a published range: the slope limit, now 15% to 25% from WeConservePA's Steep Slope Ordinance guide (library.weconservepa.org/guides/59, read 2026-10-25; summarised in our own words, no DOI). The yards, the room rule, and the SFHA, steep-slope and protected-land shares keep ±40%, labelled as above. The amendment is `validation/accuracy/e185_amendment_1.json` (its SHA-256 is in E-185's `amendment_before_score` entry in `validation/experiments.json`); the registration file is unchanged. It touches only the report-only S1 ranges and the dashboard settings: no gating component, threshold or central value changes.

Not numeric values, and so not in the table: the independence rule for combining proxy shares (each step's stand-alone count in §1 already bounds it) and the "silence keeps private restrictions in force" reading (o_b, §4), which is a reading for counsel. The garage allowance (§3.3) and the separation term (step 3) take no value in the E-185 registration; giving either a value is a dated amendment before scoring, with a range by the rule above. The §5 pass thresholds are test rules, not model inputs, and have no setting.

**Dashboard.** Each value in the table becomes an analyst setting labelled "judgment" (dashboard spec §10), with the official-versus-yours guardrails: the central value is official, any change is "your assumptions" and is marked everywhere it appears, one click returns to official, every change goes into the assumption ledger, and a warning shows outside the plausible range. This is on the dashboard spec's backlog for Phase H; no UI is built now.

## 6. Leakage notes

| # | Risk | Mitigation |
|---|---|---|
| 1 | The room model and lot counts were fitted on PA counties (`eligible_lots_truth.json`, 35 PA rows, 24 with counts; D-042, D-043) | Those counties are development for the room component; A4 reports them separately and they never set a new proxy parameter |
| 2 | D-057 locked units in PA (eligible lots 42015, 42025, 42041, 42087; lot room 42017, 42063, 42071, 42085, 42087, 42093, 42121, 42133; sibling zoning 42001, 42025, 42045) were scored once at freeze-3 (D-282) | They may sit in the test half (never tuned on) and never move into development |
| 3 | D-045 zoning layers and revision 1 readings (D-286) were seen | Step 1 reuses them as inputs, not as test truth; A1 hand-checks only lots drawn fresh |
| 4 | Reviewer anchoring | The hand-check sheet shows the lot and sources, not the stack's verdict; the sample is drawn before the stack runs |
| 5 | Proxy fit reading test truth | Development and test split by hash before any measured value is read; the refusing reader (§5) is tested |
| 6 | Vintage: parcel files are current (after recent building), proxies are older (1990, AHS 2015-2023) | Each step records its vintage; A5 uses location steps only, which do not change when a building is added |
| 7 | P1 read 35 PA counties' 2-4 permit counts (D-289 risk 1) | Counts, not locations; A5 is report-only |
| 8 | Choosing after seeing | Thresholds, split, seed and sample sizes are fixed in the registration; one score |
| 9 | Terms change between audit and use (for example York, Part C memo §6) | A county whose terms ruling is pending is excluded from both halves until ruled. York's PASDA parcels are not allowed (D-297), so York is excluded from both halves |

## 7. Downloads this would need (approved, D-297; none made yet)

1. AHS PUF 2015-2023 (also R1 item 8);
2. ACS county and county-subdivision tables B25127, B25024, B01003 (and block groups for B25024);
3. TIGER/Line county subdivisions and all-roads edges for PA;
4. 1990 Census sewage and water tables, PA block groups;
5. EPA CWNS 2022 and EPA water system service areas;
6. FEMA NFHL flood polygons for PA;
7. USGS 3DEP DEM tiles for PA;
8. USGS landslide inventory and OSMRE e-AMLIS;
9. NPS National Register spatial data;
10. PAD-US 4.x for PA (and NCED, PA agricultural easements after their terms are read).

Each goes through `pipeline/source_access.py`, with a terms row in `pipeline/sources.yaml` and an archive SHA-256.

## 8. Decisions for Paul (D-290): all approved (Paul, 2026-10-25, D-297)

1. **Approved.** The eight-step method, sources and labels as drafted.
2. **Approved, with clarification 2.** Part A uses count and statistics queries only. Part C may use record-level parcel data for a county only where its open data and terms allow, as the coverage audit decides; those records stay local and are never committed, use non-personal fields only, and never include owner names (§1).
3. **Approved, with clarification 3.** The §5 thresholds and the judgment values. Every judgment value carries a plausible range and a registered sensitivity test (low, central and high, reported beside the result), and appears in the dashboard as an adjustable analyst setting labelled "judgment" (§5a).
4. **Approved.** Reuse the approved Census county-subdivision download (D-286) for step 1.
5. **Approved.** Infrastructure for ADUs: lots without public sewer are counted, with ω7 = 1.
6. **Approved.** An owner-name filter for association-owned parcels inside count queries; no names retrieved.
7. **Approved.** ODbL footprints kept out.
8. **Approved.** The Part A test components go into protocol v2 as machine-checked components, through protocol v2.2 on top of D-294's version 2.1. Done: E-185 is registered under 2.2, nothing scored.
9. **Approved.** A failed or unproven step is shown as "not validated" and left out of the headline.
10. **Approved.** The download list in §7.
