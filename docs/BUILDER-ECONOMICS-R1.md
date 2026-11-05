# BUILDER-ECONOMICS-R1.md: plan and registration for the builder economics rebuild (R1)

**Status (2026-10-25): registered as E-184 under protocol v2.1, nothing scored (D-295).** D-289 wrote the plan; D-293 applied Paul's R1 rulings; D-294 made protocol v2.1 (WA, NC, MI and MT no longer masked); D-295 approved the thresholds and downloads 13 and 14 and registered the test. The registration is `validation/registrations/e184_registration.json`. No model code, model number, golden, assumption or production output changed. Nothing was scored and nothing was downloaded. The score runs once, after R2 and R3, on the frozen layer. Later the same day, D-296 allowed one frozen BLS CPI and PPI snapshot for download item 12, fetched once and archived with SHA-256 (validation/release_archive/bls_cpi_ppi_snapshot.json).

**R2 and R3 (2026-10-26, D-308, D-309):** built as a next-version module; G0 fails after R2 (8 of 35); after R3 it first passed (29 of 35, D-309) but that counted rent growth twice; under D-311 it fails (15 of 35). **Fail path taken (D-312):** the builder view stays hidden, shared lots keep the neutral rule, and E-184 and E-186 are held unscored (Model and Assumptions limit 69). Record: docs/BUILDER-ECONOMICS-R2-R3.md.

**Paul's R1 rulings (2026-10-25, D-293), verbatim:** "include WA, NC, MI and MT except Raleigh, Grand Rapids and the Spokane and Montana reserve seals; fit on 1995 to 2009; approve the incremental benchmark, the separation metrics and the 12 downloads; list the section 5 thresholds in plain terms before I approve them."
- **Approved:** the universe with WA, NC, MI and MT (§4.1); the fit on outcome years 1995-2009 (§4.3); S3 in its incremental form (§5); the separation metrics added to protocol v2 (§4.4); the 12 downloads (§3.3).
- **Approved later (D-295):** the thresholds G0, S1, S2, S3, C1, C2 and NI as written (§5; plain terms in §5.1); download items 13 and 14 (§3.3).
- **Still pending:** the judgment ranges (§2.3), reported as sensitivities.
- **Ruled later (D-296):** the route for download item 12: one named exception to D-217, a single frozen BLS CPI and PPI snapshot (CUUR0000SEHA; WPUSI012011 rebased to WPUIP231100 at December 2014), archived with SHA-256 (§3.3).
- **Registration check:** under protocol v2.1 (D-294) WA, NC, MI and MT are no longer masked, so the registration needs no override; the Raleigh and Grand Rapids case counties are sealed by the protocol and listed in `test_set.excluded_counties` (§4.6).

**What this covers.** Phase R1 of docs/BUILDER-ECONOMICS-REBUILD.md:
- the fix list for the six P1 bugs (Part 1);
- the builder types (Part 2);
- the data sources;
- the test design (Part 3);
- the proposed pass thresholds;
- the leakage risks.

The spec supersedes Section 9 of docs/GLASSBOX-DASHBOARD-SPEC.md: the builder view returns only if this rebuild passes its registered test.

**Integrity for this memo.**
- No permit outcome was read. The counts in §4.6 come from the place, state, county, population and place-name fields of the BPS place files only, read by a throwaway script outside the repository. The script skipped sealed county-years through pipeline/sealed.py before keeping any field.
- No sealed county-year, locked-set row or Spokane or Montana sealed row was read.
- D-288 was not found in the repository on any branch, so nothing here relies on it.

**Rules carried over.** D-244 (P1 defects are rebuild inputs; the item-10 reality check is a gate), D-249/D-250 (Freddie Mac never fetched), D-256 (mortgage spread from FHFA's National Mortgage Database), D-258 (private), D-259 (narrow first version), D-260 (protocol v2), D-136 (no place-specific exceptions), D-284 (the no-inspection rule is lifted for WA, NC, MI and MT; the Spokane and Montana reserve seals are kept). Protocol v2.1 (D-294) no longer lists the four states as masked; the Raleigh and Grand Rapids case counties are sealed for development and testing (§4.1).

---

## 1. Fix list (Part 1)

Each fix is a model change in the rebuilt layer only. Freeze-3 production stays untouched (spec ground rule 1). File references are where the defect lives today (docs/P1-TRACE-AUDIT.md). The P1 fix numbers are shown in brackets.

| # | Bug (P1 item) | Planned fix and method | Source | Unit test that proves it |
|---|---|---|---|---|
| 1 | **Return and hurdle on different bases; financing charged twice** (item 2; P1 fixes 1, 2a, 2b) | **One basis for every path: unlevered IRR on monthly cash flows against the unlevered hurdle H = T0 + k(T − T0) + p.** Land at month 0, approval and construction costs on their schedule, sale or stabilised NOI plus a reversion. No interest lines anywhere: the Treasury enters once, inside H. Rentals keep yield on cost only as a reported cross-check. The reversion is capitalised at the rental hurdle yield, a documented judgment. Financing terms enter as feasibility gates (§2.2) and through the product premium p, never as a cost line. Correct the options.ts:252 comment. Rank for-sale, rental and owner margins together only once they share this basis | T0 §0 and §4; TURBO-T1-RANGES P4 (premiums exclude financing); Glaeser and Gyourko on the for-sale basis | (a) Known-answer IRR: a fixture with hand-computed flows returns its analytic IRR to 1e-6. (b) Financing charged once: changing the loan rate or loan-to-value leaves R unchanged; only gates move. (c) Regression on the P1 trace: Allegheny new single-family home at the central draw gives R = 9.0%/yr, m = +0.02 (audit §2) instead of 3.0% and −1.07. (d) No option ranks against another on a different basis (a check on the nest table) |
| 2 | **Revenue and cost drawn independently** (item 4; P1 fix 5) | **One county-market factor per draw**, z ~ N(0, 1). log rent ratio, log value ratio, log hard cost and log land each load on z with weight √ρ_x and keep their own stream with weight √(1 − ρ_x), so the marginal spreads stay as approved. The ρ_x come from the cross-county correlation of the inputs themselves on fit-window releases: ACS rent and value, BPS valuation per home, FHFA land. These are input data, not permit outcomes. Sensitivity at ρ = 0, 0.25, 0.5 and 0.75 | Open inputs already in the repository (ACS, BPS valuation, FHFA land); model/src/params.ts:31-43 is the current independent draw | (a) 20,000 draws: the sample correlation is within ±0.02 of the target. (b) Each marginal is unchanged (two-sample KS p > 0.01 against the ρ = 0 draws). (c) ρ = 0 reproduces today's draws bit for bit at the same seed. (d) Allegheny fourplex: corr(log NOI, log cost) rises from 0.11 (audit item 4) toward the target |
| 3 | **Existing-stock rents, not new-unit rents and prices** (item 8; P1 fix 9) | **New-unit rent** = the place's all-stock median gross rent × the county's new-construction premium. The premium is the ratio of the median gross rent in the newest year-built band to the all-stock median (ACS B25111), extrapolated to age zero with the within-county rent gradient across year-built bands. It is shrunk toward the state (weight by margins of error) and computed at county level so that a place without new units still gets a value (§6, risk 4). **New-unit price** for sale: ACS B25107 value of the newest band, the same way. For 2-4 buildings and condominiums: PUMS rents and values of 2-4 unit buildings built in the last decade, by PUMA, as a ratio to the PUMA's all-stock figure. All revenue is moved to the cost dollar year with the BLS CPI rent of primary residence (rents) and FHFA HPI (values) | ACS 5-year B25111, B25107, B25064, B25077; ACS PUMS; Census 2000 SF3 and, for origins before 2002, Census 1990 STF3 (§3.3 item 13, pending) for origins before the first ACS 5-year release; BLS CPI; FHFA HPI | (a) Fixture of synthetic year-built bands: the age-zero rent is at least the newest band's and matches a hand calculation. (b) Dollar years: rent and cost carry the same year label, or the build stops. (c) A place with no newest-band estimate gets the county premium, never a missing value. (d) Allegheny fourplex rent moves off the $1,153 all-stock median, and the change is reported |
| 4 | **Land priced the same for every case** (item 6; P1 fix 13) | **Land by case.** (i) Vacant lot zoned for u units: single-family land (FHFA tract value × lot size) plus a share σ_L of the residual surplus of the best legal use over single-family use, computed for the professional developer at zero margin. σ_L is a judgment in [0, 1], centre 0.5; at 0 the lot is priced as single-family land, at 1 the land market capitalises all of the surplus. (ii) Occupied lot: the improved value (ACS value by year built, × 0.8 before 1950 as today) plus excess lot area at the tract's land value per square foot, so the price rises with lot size. (iii) Existing owner: no purchase. The opportunity cost is the market value from (i) or (ii) less selling costs (judgment 5-6-8%), with no acquisition carry or closing costs. Keeping the house and adding units uses the excess land only | FHFA land values (county and tract), ACS value by year built; assessor data only where terms allow (none cleared today) | (a) Same lot at u = 4 costs at least as much as at u = 1, equal when σ_L = 0. (b) The existing-owner case has no purchase line and an opportunity cost equal to market value × (1 − selling cost). (c) Occupied-lot price rises with lot size. (d) Teardown, owner-ADU and assembly cases match today's accounting (audit item 6 ruled them correct) |
| 5 | **No owner-occupant or for-sale small-building path** (item 10 drivers; P1 fix 10) | **Add the paths in Part 2**: owner-occupant 2-4 (lives in one unit, residential mortgage), for-sale small building or condominium, a separate triplex, and a townhouse path under the residential code. The owner's unit counts as imputed rent at the new-unit market rent | Rules register: 12 U.S.C. 1709 (FHA 1-4 units, 3.5% minimum), 12 U.S.C. 1717 (limits by unit count), Handbook 4000.1 (occupancy, 3-4 unit self-sufficiency, reserves), FHFA and FHA county limits; HMDA public data for observed loan-to-value | (a) A 3-4 unit owner-occupant case is infeasible when PITI exceeds net rental income (FHA self-sufficiency). (b) A loan above the county limit for its unit count is infeasible. (c) The imputed rent of the owner's unit enters R. (d) 5+ unit options never get the owner-occupant type or a residential mortgage. (e) The triplex is its own option with the 3-unit code steps |
| 6 | **Wrong builder-type mix** (item 3 scope; item 9 double filtering; P1 fix 3) | **A builder mix by place and building size**, mix_b,p,s, from open data published before the origin, shrunk toward the state, summing to 1 (§2.3). It replaces the single owner rate and its two extra gates (the binary value-beats-cost gate and the vacant-lot cap) with a smooth share. The pencil share S is mix-weighted (§4.2) | §2 sources | (a) Mix sums to 1 per place and size. (b) Owner-occupant share is 0 for 5+. (c) Nonprofit share is 0 where no LIHTC record exists (never imputed). (d) No double gate: the owner channel's starts-per-household rate is applied under the same gates it was calibrated with (fixture: raw and gated owner counts agree) |

**Carried with these fixes, not new scope:**
- P1 fix 11 (logit option-copy inflation) does not affect the Part 3 test, which scores pencil shares rather than choice shares. It must be fixed before Part 4.1 uses choice probabilities. It is listed for R5.
- P1 fixes 4, 7, 8, 12 and 14 stay where D-244 and D-266 placed them.

**Reality-check rerun (done when for R2).** Rerun `tools/trace_draw.ts --case reality-pa` and the Minneapolis 2018 and Austin 2022 origins on the rebuilt layer. Report, at the central draw and in 400 draws:
- how many of the 35 PA counties have at least one realistic builder type clearing on at least one lot cell, by type;
- the best margin per county;
- the rent multiple still needed.

Gate G0 (§5) must pass before R4. This uses development data that P1 already read.

---

## 2. Builder types (Part 2)

### 2.1 The six types

"Judgment" means no source gives the figure. Its range is shown and each one is a sensitivity at R4 reporting. T1 premiums are the approved TURBO-T1-RANGES values, in points over the 10-year Treasury.

| Type | Costs | Financing (gate) | Hurdle (unlevered) | Evidence | Proposed open source (licence) | Share by place |
|---|---|---|---|---|---|---|
| **Owner-occupant, 2-4** (lives in one unit) | BPS valuation per home (hires a contractor, so the contractor margin is included); land by case §1.4; soft cost as T1 | 1-4 residential: FHA 3.5% minimum, or conventional at the observed loan-to-value for owner-occupied 2-4 purchase loans; county limit by unit count; 3-4 units must be self-sufficient; reserves of 1 month (2 units) or 3 months (3-4); household income must qualify (debt-to-income ratio from Handbook 4000.1, to be added to the register); rental income counts in part (the share from Handbook 4000.1, to be sourced; until then judgment 0.75 in [0.5, 0.75]) | T + p_oo, **judgment 1.0-2.0-3.5**. This is below the 2-4 investor premium of 4.75, because the owner's management effort is partly consumption and the building can be sold to other owner-occupants | Rules register (sourced FHA rules); ACS share of 2-4 units that are owner-occupied, by year built; AHS (owner lives in the building); HMDA owner-occupied 2-4 loans | ACS B25127 tenure by year built by units (public domain); AHS public use file (public domain); HMDA public data 2018 on, which carries total units, occupancy and loan-to-value (CFPB/FFIEC, U.S. government work) | County share of 2-4 units built in the prior decade that are owner-occupied (B25127), shrunk to the state, × the share of the county's households that can qualify at the place's cost (ACS income distribution B19080 / B19001). Not a place-level count of 2-4 construction (§6, risk 5) |
| **Existing landowner** | No land purchase; opportunity cost §1.4(iii); contractor-built hard cost | 1-4 residential if owner-occupied, otherwise an investor loan; 5+ commercial | Product premium (T1: 2-4 3.0-4.75-7.0; 5-19 3.0-5.25-7.5) | Survey of Construction: contractor-built homes (owner's land, contractor builds) as a share of starts | SOC regional starts by type of construction (in repository, data/frozen/census_soc); SOC public use file for multifamily purpose (public domain, download) | Region's contractor-built share of single-family starts × a 2-4 transfer ratio, **judgment 0.5-0.75-1.0** (no 2-4 split is published) |
| **Small self-performing builder** | Hard cost less the general-contractor overhead and profit share, derived from Economic Census ratios for NAICS 236115/236116/236118; **judgment range around the derived value** until computed | 1-4 residential construction loan (terms not sourced: construction_vs_permanent_loan_terms); 5+ commercial | Product premium (T1) | SOC owner-built share; Census nonemployer counts of residential builders | Economic Census 2017 and 2022 construction (public domain, download); Nonemployer Statistics and County Business Patterns NAICS 2361 (public domain; CBP in repository) | County nonemployer and small-establishment residential builders per 1,000 homes, as a ratio to the state, × the region's owner-built share (SOC) |
| **Patient long-term holder** | As existing landowner or developer (land by case) | As landowner | Product premium at its lower end, **judgment 2.0-3.0-4.0** for 2-4; hold 20-30 years (judgment) with rent growth from the BLS CPI rent index (10-year trailing mean at the origin). The IRR counts growth, which the yield basis does not (T1 note) | Rental Housing Finance Survey: owner type and holding period of small rental properties | RHFS public use files 2015, 2018, 2021 (public domain, download); AHS | National (or regional, if RHFS supports it) share of 2-4 rental properties owned by individuals and held over 10 years. Not varied by place: **judgment** that patient holding does not vary within a region |
| **Professional developer** | Market land §1.4(i); full BPS valuation; soft cost including the developer fee (T1 21.5%) | 1-4 investor loan for 2-4; 5+ commercial: loan-to-value 80% (12 CFR 34 App. A), debt coverage 1.25 (12 CFR 43.17) | T1 premiums by product (2-4, 5-19, 20+) | SOC built-for-sale and built-for-rent; HMDA multifamily loans | SOC; HMDA (5+ unit loans carry total units and rate spread) | Residual: 1 minus the other types' shares |
| **Nonprofit or subsidised** (only where public data exist) | Same hard cost; LIHTC equity or grants reduce the capital that must earn a return | Subsidised; break-even gate (NOI covers debt service at 1.15 coverage, **judgment** 1.10-1.15-1.25) | Mission hurdle: T + **judgment 0-0.5-1.5** | HUD LIHTC database (placed-in-service year, units, address) | HUD LIHTC database (HUD disclaimer only, catalog US-other-hud-lihtc: usable; the current access host must pass the guard, §3) | County share of 2-4 unit buildings placed in service through LIHTC in the prior decade, from LIHTC records published before the origin; 0 where none |

### 2.2 The two cliffs

**Financing line: 1-4 units residential, 5+ commercial.**
- **Rule.** Single-family housing is 1-4 units and multifamily is 5+ (12 U.S.C. 4502, sourced).
- **1-4 units** can use residential mortgages:
  - FHA insures 1-4 family homes with 3.5% minimum cash (12 U.S.C. 1709(b)(2)(A), (b)(9));
  - conforming limits are set by 1, 2, 3 and 4 units (12 U.S.C. 1717(b)(2); FHFA county limits 2015-2026, FHA 2024-2026);
  - owner occupancy and 3-4 unit self-sufficiency apply (Handbook 4000.1).
- **5+ units** need multifamily or commercial loans: 80% loan-to-value for construction (12 CFR 34 App. A) and 1.25 debt coverage (12 CFR 43.17).
- **Cost effect, documented in R3.** For a 4-unit and a 5-unit building in each test county, report:
  - the equity required per home;
  - the share of draws that pass each gate;
  - the change in the premium (T1: 4.75 to 5.25).
- **Where the financing line enters the margin.** On the unlevered basis (§1.1), financing changes the margin only through these gates and the premium. A levered equity view for the owner-occupant is shown beside it as a cross-check, never ranked.
- **Gap.** FHFA limits before 2015 are .xls files no permitted parser reads (P3-RULES-REGISTER). For origins 1994-2014, R2 either finds an allowed reader or falls back to the statutory base and high-cost cap in force at each origin, labelled.

**Code line: 3+ units under the commercial code where it applies.**
- **PA.** The residential code covers one- and two-family dwellings and townhouses of up to 3 stories (Act 45 §103, sourced). That 3+ unit apartments fall under the building code is inferred from this definition.
- **Steps (TURBO-T1-RANGES, approved as judgment):**
  - IRC to IBC step: 2-5-10% of hard cost;
  - NFPA 13R sprinklers: $3,000-6,000-12,000 per unit;
  - accessibility at 4+ units: 0.25-0.5-1.5% (centre sourced, 24 CFR 100.201).
- **No double count.** BPS valuation for 3-4 unit buildings already reflects the code those buildings were built under (P1 item 7a). So a step is applied only where a cost is not taken from same-size valuation: the triplex derived from the duplex, and the townhouse path. The cost effect is reported as the ratio of 3-4 to 2-unit valuation per home by county.
- **Outside PA.** The model-code scope text is not sourced (ICC text is copyrighted). States without a sourced adopting statute use the scope "IRC = one- and two-family and townhouses", labelled judgment. Adding each state's statute is R3 work.
- **In the test.** The 2-unit and 3-4 unit outcomes are scored separately as report-only subsets.

### 2.3 Share by place: method and judgment calls

**Method.**
1. For each place, size class (2, 3-4, 5+) and origin, compute raw type weights from the county-level sources in §2.1, published before the origin.
2. Shrink each weight toward the state value, with a weight from the source's sampling error. For ACS, the shrinkage weight is n / (n + n0), with n0 a **judgment, 200 homes in [100, 400]**.
3. Set the developer's share as the residual and normalise the shares to sum to 1.

**Not used:** a count or presence of 2-4 construction at the place, which would make the layer a disguised past-share benchmark (§6, risk 5).

| Judgment | Range (min-centre-max) | Why judgment |
|---|---|---|
| Owner-occupant premium p_oo | 1.0-2.0-3.5 points | No study of owner-occupant required returns |
| Rental income credited for qualifying | 0.5-0.75-0.75 | Handbook 4000.1 share to be verified into the register; until then judgment |
| Existing-landowner 2-4 transfer ratio | 0.5-0.75-1.0 | SOC publishes contractor-built shares for 1-unit homes only |
| Self-performing cost saving | derived from Economic Census; ±50% until derived | Not yet computed |
| Patient holder premium; hold | 2.0-3.0-4.0 points; 20-30 years | No public required-return series for small rentals (T1) |
| Nonprofit hurdle; coverage | 0-0.5-1.5 points; 1.10-1.15-1.25 | Mission returns are not published |
| Land surplus share σ_L | 0-0.5-1.0 | No open data on multi-unit land prices |
| Selling cost for opportunity cost | 5-6-8% | Typical commission and transfer costs; no allowed source read yet |
| Reversion cap at rental hurdle yield | as H_rent | Brokerage cap-rate research is context only (K9) |
| Shrinkage n0 | 100-200-400 homes | Standard empirical-Bayes choice, not estimated |
| Correlation ρ_x | estimated from inputs; sensitivity 0-0.75 | Estimated, but the loading form is a choice |

---

## 3. Data sources

**The source guard and rules.**
- Every new fetch goes through pipeline/source_access.py (terms basis plus robots, the AI-agent rule and crawl-delay; H24).
- Each fetch is archived with its date and SHA-256 in the release archive.
- No email address goes in any request header; the project ID only.
- Checked against R12 (tools/rules/config.yaml), data-catalog/not-usable.md, the guard's denylist (freddiemac.com, D-250) and D-249/D-250.

### 3.1 Allowed

| Source | Use | In repository? | Terms status |
|---|---|---|---|
| Census BPS place annual files 1990-2025 | Outcome; past-share benchmark | **Yes**, data/raw/census_bps_place_national, archived 2026-10-22 (E-181) | Public domain, ok |
| Census BPS county annual files | Valuation per home by size (lagged, shrunk) | Yes (2000-2025; 1990s as-of) | Public domain, ok |
| ACS 5-year: B25064, B25077, B25107, B25032, B25024, B25001, B19080 | Rents, values, value by year built, tenure by units, income | County 2020-2024 only (data/raw/census_acs5_county); some 2014-2019 as-of sequence releases | Public domain, ok |
| ACS 5-year: B25111 (rent by year built), B25127 (tenure by year built by units), B19001; places and county subdivisions, releases 2005-2009 to 2020-2024 | New-unit rent premium; owner-occupant share; income | **Download needed** (summary files, the repository's sequence-file and table-file readers) | Public domain, ok. The Census API is not used: keyless requests are rejected (catalog US-other-census-api) |
| Census 2000 SF3 (rent and value by year built, tenure by units, places and MCDs) | Inputs for origins 2002-2009, before the first ACS 5-year release (December 2010) | **Download needed** | Public domain, ok |
| Census 1990 STF3 (the nearest tables to those used from 2000 SF3, places and MCDs; listed in R2 from the Census table index before any fetch) | Inputs for origins 1994-2001, before 2000 SF3 was published (2002) | **Download needed** (§3.3 item 13, approved D-295) | Public domain, ok |
| ACS PUMS 5-year (rent and value of 2-4 unit buildings by year built) | 2-4 product premium | 2020-2024 housing records in repository; **earlier releases need download** | Public domain, ok |
| Census population estimates, places and MCDs (2000-2009 intercensal, 2010-2019, 2020-2024 vintages) | Population-growth benchmark | **Download needed** (county estimates only in repository) | Public domain, ok |
| Census population estimates, places and MCDs, 1990s vintages | Population-growth benchmark at origins 1994-2001 | **Download needed** (§3.3 item 14, approved D-295) | Public domain, ok |
| Census Survey of Construction (regional starts by type of construction; public use file) | Builder types | Regional quarterly starts in data/frozen/census_soc; **public use file needs download** | Public domain, ok |
| Census Economic Census construction 2017, 2022 | Contractor margin | **Download needed** | Public domain, ok |
| Census Nonemployer Statistics, County Business Patterns (NAICS 2361) | Small-builder share | CBP in repository; **NES needs download** | Public domain, ok |
| Census/HUD Rental Housing Finance Survey PUF 2015, 2018, 2021; AHS PUF | Patient holder; owner-occupant evidence | **Download needed** | Public domain, ok (AHS: catalog usable) |
| Census Gazetteer and TIGER place, county-subdivision relationship files | Place matching; land area | Counties in repository; **places need download** | Public domain, ok |
| HMDA public data 2018-2024 (CFPB / FFIEC) | Owner-occupied and investor 2-4 loan-to-value; multifamily rate spread | **Download needed**; new host | U.S. government work. **Terms and robots not yet checked through the guard**: R2 records them before any fetch |
| FHA / HUD: Handbook 4000.1, FHA county limits | Financing gates | Yes (rules register) | Public domain, ok |
| HUD LIHTC database | Nonprofit type | **Download needed** | Catalog: usable (HUD disclaimer). The guard refused docs.huduser.gov robots once (T1). **The host must pass the guard**; if it fails, the nonprofit type is reported as "no public data" |
| FHFA: HPI, land values (county, tract), conforming limits 2015-2026, National Mortgage Database | Values, land, limits, mortgage spread | Yes | Public domain / no posted terms (catalog usable), ok |
| U.S. Treasury yields | Hurdle | Yes (1990-2025) | Public domain, ok |
| BLS: PPI residential inputs, QCEW, LAUS | Cost dollar year, wages | Yes (PPI from 2015) | Public domain, ok |
| BLS: CPI rent of primary residence; PPI before 2015 | Rent dollar year and growth; cost index for 1994-2014 | **Download needed** (the repository's BLS method) | Public domain, ok. The source guard refused the BLS flat-file host (D-291: only the QCEW open-data files pass on bls.gov, D-217) until D-296 named one exception: a single frozen CPI and PPI snapshot, fetched once and archived with SHA-256 |
| NLCD | Developable land, if a greenfield step is added (not in R2 scope) | Yes (hero_nlcd) | Public domain, ok |
| County assessor data | Land checks | Not used | Only where terms allow aggregate use. None is cleared today: Cook, Cobb and others are pending_terms and Maricopa is restricted. Allegheny is only via WPRDC with its licence read first |

### 3.2 Not allowed (not fetched, not used)

- **Fannie Mae**: terms bar AI use.
- **Freddie Mac**, including the Primary Mortgage Market Survey: guard denylist, D-249/D-250. The conventional 2-4 down payment stays not sourced; observed loan-to-value from HMDA is used instead.
- **FRED**, any series: catalog restricted_not_used.
- **Paid or restricted private data**: CoStar, CoreLogic, ATTOM, Regrid, LightBox, Zillow research data (terms not cleared), Redfin and Realtor.com data, Apartment List, RealPage and Yardi.
- **Construction cost services and industry surveys**: RSMeans, the R12-listed builder survey and index, and Moody's or ICE series.
- **Brokerage cap-rate research**: context only (K9).
- **Zoning atlas files**: R12.

### 3.3 Download list

**Items 1-12 approved by Paul (D-293).** Apart from item 12 (fetched once as the D-296 snapshot), nothing had been downloaded when this was written (D-295). Each item goes through the guard and the release archive:
1. ACS 5-year place and MCD tables, 2009 to 2024 releases;
2. Census 2000 SF3;
3. earlier ACS PUMS releases;
4. population estimates for places and MCDs;
5. the SOC public use file;
6. the Economic Census construction files;
7. Nonemployer Statistics;
8. the RHFS and AHS public use files;
9. Gazetteer and TIGER files for places and MCDs;
10. HMDA public data 2018-2024 (new host);
11. the HUD LIHTC database (guard check first);
12. BLS CPI rent and the earlier PPI. **Guard note:** the guard refused the BLS flat-file host under D-217 when D-291 asked for CPI; Paul then ruled a route (D-296): a single frozen snapshot of CUUR0000SEHA and WPUSI012011 (rebased to WPUIP231100 at December 2014), so the dollar-year step (fix 3) has an index before 2015.

**Items 13-14: needed by the 1995-2009 fit, added after the 12 (D-293), approved by Paul (D-295).** Origins 1994-2001 come before Census 2000 SF3 was published, and the population-growth benchmark at those origins needs 1990s estimates:

13. **Census 1990 STF3** for places and MCDs (rent, value, year built and tenure by units tables nearest to the 2000 SF3 ones; the exact table list goes into R2 before any fetch). Without it, origins 1994-2001 have no place-level rent or value input published by the origin.
14. **Census population estimates for places and MCDs, 1990s vintages.** Item 4 as written in §3.1 names the 2000-2009 and later vintages only, so the 1990s vintages are listed here rather than folded into it.

---

## 4. Test design (Part 3)

### 4.1 Outcome and unit

- **Unit:** a place-year. A place is a BPS permit-issuing place: an incorporated place or minor civil division.
- **Outcome:** built = 1 if the place authorized at least one building with 2 units or with 3-4 units in the year (BPS imputed block).
- **Secondary:** 2-4 buildings per 1,000 eligible lots, for tracking (C2), and the 2-unit and 3-4 unit outcomes separately.
- **Universe:**
  - places in the 2007 BPS place files with population of 5,000 or more, present in every annual file 1990-2025 apart from sealed county-years (1990 is the first year the past-share benchmark needs, for the 1994 origin), linked across years by the method below;
  - **included: WA, NC, MI and MT** (Paul, D-293; the no-inspection rule was lifted by D-284). Protocol v2.1 (D-294) emptied the masked list, so they enter like any other state;
  - **excluded whole, at county level** (the no-harm test runs on counties): PA (seen in P1); the Hennepin, Travis, Multnomah and Harris counties (tuning retrocasts whose 2-4 outcomes were read); the Raleigh case counties, Wake (37183) and Durham (37063); and the Grand Rapids case county, Kent (26081). Durham is excluded, consistent with the seal guard, which lists it under the Raleigh case ("part of Raleigh"), not only Wake;
  - **sealed county-years are dropped unread** through the seal guard (pipeline/sealed.py, validation/sealed_county_years.json): Spokane County WA (53063) from 2022 and every Montana county from 2024 (reserve cases SB 323 and SB 528). Their earlier years stay in. No sealed or locked file and no git history of one was opened; the guard's own list defines what is dropped.
- **Linking places across years (BPS place IDs before 2007).** FIPS place and MCD codes appear in the BPS place files only from 2007. Before that the files carry the BPS 6-digit ID, state and county codes and the place name. The structure-only count found:
  - **1992-2025:** the same 6-digit IDs are used throughout (the 1992 and 2007 files use the same numbering). A place is linked by state and 6-digit ID. County code and place name are compared as a check, never as a filter: in 1992-2006, 4,808 to 4,908 of the 4,909 universe places are found by ID each year, the county code agrees for all but at most 20 a year, and the normalised name for all but 4 to 137 a year;
  - **1990-1991:** the files use an older numbering. A place is linked through the 1992 file: its 1992 state, county code and normalised name must match exactly one record in the 1990 or 1991 file and exactly one universe place. Ambiguous or missing matches are not linked (4,552 places are linked in 1990 and 4,593 in 1991);
  - a place that cannot be linked in every unsealed year is outside the universe. The rule is the same for every place (D-136); no place is matched by hand.
- **Zoning.** It is treated exactly as in T2 (unknown status as by right), the same everywhere, with no place-specific setting (D-136). This is a known weakness: past share carries local zoning and the layer does not (§5, decision 1).

### 4.2 Scores

- **Pencil share S** (candidate). This is the mean over 400 draws of the lot-weighted share of the place's deciding eligible lots on which the mix-weighted 2-4 margin is positive: Σ_cells w_c Σ_b mix_b 1(m_b,c > 0).
- **"Pencils for at least one realistic builder type"** is reported beside it. A realistic type has a mix share of 0.05 or more in the place. This is the form the reality check uses.
- **Inputs.** Only inputs published by the origin are used: outcome year o + 1 from origin o, horizon 1. Label: historical forecast, revised-history diagnostic.
- **Benchmarks.**
  - **Population growth:** the log change in place population over the five years to the origin, from the vintage published by then.
  - **Past share:** the share of the five years to the origin in which the place built at least one 2-4 building.
- **Probability map.** logit P = a + b·x, with x = logit(S) or the benchmark feature. It is fitted on the fit window only and has the same form for every score.

### 4.3 Time split

- **Fit (approved, D-293):** outcome years 1995-2009, origins 1994-2008. Only the probability maps, the national uptake per lot and the spread for the no-harm test are fitted on outcomes. The economics parameters are sourced or judgment, fixed in R2 and R3 without reading any test-window outcome.
- **Test:** outcome years 2010-2025, origins 2009-2024. These are never used in fitting.
- **Inputs by origin** (only what was published by the origin):
  - origins 1994-2001: Census 1990 STF3 (§3.3 item 13) and 1990s place population estimates (item 14), both approved (D-295);
  - origins 2002-2009: Census 2000 SF3 (published 2002) and the 2000-2009 estimates;
  - origins 2010-2024: ACS 5-year (first release 2005-2009, published December 2010);
  - the annual series (BPS county valuation, Treasury, FHFA, BLS) at the vintage available at each origin. Test years 2011 on (ACS inputs only) are reported as a subset.
- **Why these years.** Protocol v2 needs 4 independent periods. With horizon 1 and 5-year blocks, that takes at least 16 consecutive test origins: 2009-2024 is exactly 16. The fit window 1995-2009 ends the year before the first test outcome, so no outcome year is in both.

### 4.4 Metrics and uncertainty (protocol v2 §6)

- **Separation (approved for protocol v2, D-293):** Brier skill score, pooled, and mean within-year AUC. They are added to protocol v2 as an amendment in R2, machine-checked, before any score. Within-year AUC is used so that national cycles in the base rate earn no credit.
- **Calibration:**
  - C1: observed ÷ mean estimated probability, pooled and by group;
  - C2: the slope of log(2-4 buildings per 1,000 eligible lots) on log S (Poisson, offset log lots, free intercept). A slope of 1 means the pencil share is proportional to the observed rate.
- **No-harm, protocol-native:** county 2-unit and 3-4 unit counts implied by the layer against each county's previous five-year mean (WIS, scoreboard A building-type rows, county level).
- **Uncertainty:**
  - paired losses, candidate minus benchmark, on the same rows;
  - moving blocks of 5 consecutive origins, circular, carrying every row at those origins; 2,000 draws; seed 20261025;
  - one-sided 95% bounds;
  - leave-one-macro-episode-out over the macro episodes the test outcome years 2010-2025 touch: M2006 (only through 2010-2011; its years 2006-2009 are in the fit window), M2012, M2020 and M2022. Leaving out M2006 drops two test years; the others drop eight, two and four.
- **Groups:** county class (rural, suburban, urban) and size (2, 3-4). Census regions are reported only (the Northeast has 8 states).

### 4.5 Cases shown as outcomes already seen

Raleigh and Grand Rapids (scored at freeze-3, D-281), PA, Hennepin, Travis, Multnomah and Harris appear only in a separate table labelled **"outcomes already seen"**, never as evidence and never in the pass counts. Their states are now in the test set (D-293), but the Raleigh case counties (Wake and Durham) and the Grand Rapids case county (Kent) are excluded whole (§4.1), so neither case enters the test set or the pass counts.

### 4.6 P7 adequacy check (counts only)

Rerun for the D-293 design (fit 1995-2009, test 2010-2025, WA, NC, MI and MT in, the Raleigh and Grand Rapids case counties out, sealed county-years dropped unread). The counts come from the place, state, county, population and name fields only; no permit column was read.

**Command:**
```
uv run --frozen python -m pipeline.protocol_v2 adequacy validation/registrations/e184_registration.json --write
uv run --frozen python -m pipeline.protocol_v2 check validation/registrations/e184_registration.json
```

| Component | Have | Need | Met | Slack |
|---|---|---|---|---|
| Independent periods (origins 2009-2024, horizon 1) | 4 | 4 | yes | **none** |
| Macro episodes covered | 4 (M2006, M2012, M2020, M2022) | 3 | yes | 1 |
| States | 48 | 10 | yes | 38 |
| Rows | 71,082 place-years (4,445 places × 16, less 38 sealed place-years) | 200 | yes | large |
| Calibration pooled: rows, clusters, periods | 71,082; 48; 4 | 100; 10; 3 | yes | periods: 1 |
| Groups supported | rural (21,554 rows, 44 states), suburban (34,280, 43), urban (13,264, 21), 2 and 3-4 (71,082, 48) | 100 rows, 10 clusters | all yes | urban: 11 clusters |

**pass_possible: true.** 4 independent periods are still reached, with no slack, exactly as before.
- **Fragile.** Dropping either end origin (2009 or 2024) leaves 3 periods and makes a PASS impossible. The origin range is fixed now and cannot shrink after the data are built.
- **Other counts.** The fit window has 66,675 place-years (4,445 × 15). The county no-harm test has 23,444 county-years (1,467 counties × 16, less 28 sealed county-years). WA, NC, MI and MT add 1,368, 736, 4,064 and 210 test place-years.
- **Places lost to the longer window.** Of the 4,909 universe places in the 2007 files, 4,445 are linked in every unsealed year 1990-2025. DC drops out (its place is not linked in 1990-1991). Requiring presence only from 1992 would keep 4,705 places, but the past-share benchmark at the 1994 and 1995 origins would then rest on fewer than five years, so the 1990 rule is proposed.
- **Rows will fall slightly** once places are matched to ACS geographies. 124 places in Connecticut counties without a current class code count in the pooled rows only.
- **Registration check: ok under protocol v2.1** (D-294). Version 2.1 lists no masked state, so the D-293 registration-level override was removed. The protocol seals Wake, Durham and Kent for development and testing, and the registration lists them, with the four tuning-retrocast counties, in `test_set.excluded_counties`. This is not a P9 blind test, so `blind_test` is not set.

---

## 5. Pass thresholds (approved, D-295)

**Status:** the S3 form (incremental) was approved in D-293, and every threshold below was approved as written in D-295. The 1995-2009 fit and 2010-2025 test did not require any threshold to change: none of them depends on the years, the row count or the states.

All required components must pass. The combine rule is protocol v2's: FAIL if any fails, otherwise INSUFFICIENT EVIDENCE if any lacks evidence, otherwise PASS.

| Id | Component | Threshold | Reasoning |
|---|---|---|---|
| G0 | Reality check (before R4, development data) | At the central draw, at least one realistic type clears on at least one lot cell in **18 or more of the 35** PA counties with 2-4 permits in 2023-2025, and at the Minneapolis 2018 and Austin 2022 origins. The clearing share in PA counties with no 2-4 permits in 2023-2025 is **below** that of the 35 | A majority is the least that makes "2-4 pencils where it is built" true. The second condition stops a fix that makes everything pencil. D-244 keeps the item-10 check as a gate |
| S1 | Brier skill vs population growth | **≥ 0.05**, one-sided 95% lower bound > 0, and > 0 leaving out each macro episode | Mirrors the 5% primary gain in D-243. A proper score, so separation and calibration both count |
| S2 | Within-year AUC gain vs population growth | **≥ 0.02**, lower bound > 0, and > 0 leaving out each macro episode | Makes sure the skill is ranking, not only level. 0.02 is the smallest gain usually treated as material for ranking scores; with about 71,000 rows the sampling error is far smaller, so the bootstrap bound carries the dependence |
| S3 | vs past share | **Incremental (form approved, D-293):** adding log S to the past-share map gives Brier skill **≥ 0.02**, lower bound > 0, and an AUC gain with lower bound > 0. The strict form (the layer alone beating past share) was not chosen | Past share carries local zoning and the local builder base, which the layer does not model at place level (§4.1). The question that matters for the builder view is whether the economics add information. Past share is very likely the stronger single score, so a head-to-head test could fail for reasons unrelated to the economics. A smaller bar is used because the comparison is nested |
| C1 | Probability calibration | Observed ÷ estimated in **[0.90, 1.11]** pooled and **[0.80, 1.25]** in every supported group | Symmetric on the log scale. The group band is wider for the smaller samples; groups below the minimum counts report INSUFFICIENT EVIDENCE |
| C2 | Share tracking | Slope **in [0.67, 1.5]**, lower bound > 0 | "Tracks the observed rate" means proportional, within a factor of 1.5 either way. The locked ADU band (0.5-2.0, D-282) was for a level; this is a slope, so it is tighter |
| NI | County 2-4 no harm | WIS deterioration upper bound **< 1%** (the D-211 cap, county) | Part 4.2 would feed missing-middle forecasts from this layer, so it must not harm county 2-4 counts. This test also lets the protocol's own check count the design |
| (no id) | No place-specific exceptions | Empty list | D-136 |

### 5.1 The thresholds in plain terms

These are the same thresholds as the table above, without the statistics. Paul approved them as written (D-295).

- **G0, the reality check.** Before anything is tested, the rebuilt layer must say that small 2-4 unit buildings make money somewhere they were actually built. Using the central set of assumptions, in at least 18 of the 35 Pennsylvania counties that issued 2-4 unit permits in 2023-2025, and in Minneapolis in 2018 and Austin in 2022, at least one kind of builder that is common there (at least 5% of the local builder mix) must be able to earn its required return on at least one kind of lot. It must also say this less often in the Pennsylvania counties that built none, so that a version where everything makes money does not pass.
- **S1, accuracy against population growth.** For every town and year, the layer gives a chance that at least one 2-4 unit building is permitted that year. We measure how far those chances are from what happened (the Brier score: the average squared gap between the chance and the 0 or 1 outcome; lower is better). The layer's gap must be at least 5% smaller than that of a simple rule that looks only at how fast the town's population grew. The improvement must also stay above zero at the cautious end of its uncertainty range (a one-sided 95% bound, which allows for luck), and when any one economic period (such as the housing bust or the pandemic) is left out. This is the same 5% bar used for earlier model gains (D-243).
- **S2, ranking against population growth.** Within each year, we ask how often the layer ranks a town that built above a town that did not (the AUC: 0.5 is a coin flip, 1.0 is always right). The layer must do at least 0.02 better than the population-growth rule, stay better at the cautious end of its uncertainty range, and stay better with any one economic period left out. This checks that the layer tells places apart, not just that it gets the national level right.
- **S3, adding to the town's own track record.** The strongest simple rule is a town's own recent history: in how many of the last five years it built a 2-4 unit building. We add the layer's number to that rule and check whether the combination is at least 2% more accurate (Brier score) and also ranks towns better, with both gains above zero at the cautious end of their uncertainty ranges. This asks whether the economics add anything beyond what the town's past already shows, which matters because past building already reflects local zoning that the layer does not model.
- **C1, honest chances.** When the layer says "30% chance", building should happen about 30% of the time. Across all towns, the number of towns that actually built, divided by the number the layer expected, must be between 0.90 and 1.11, so within about 10% either way. In each group with enough data (rural, suburban and urban counties; 2-unit and 3-4 unit buildings) it must be between 0.80 and 1.25. A group with too little data is reported as "not enough evidence", not as a pass.
- **C2, more profit means more building.** Where the layer says a larger share of lots make money, more 2-4 unit buildings should be built per 1,000 lots, roughly in proportion. We measure how much building rises when the layer's share rises (the slope, where 1 means exactly in proportion). It must be between 0.67 and 1.5, so within a factor of 1.5 either way, and it must stay above zero at the cautious end of its uncertainty range.
- **NI, no harm to county forecasts.** The layer will later feed forecasts of 2-4 unit buildings by county, so it must not make them worse. We compare its county counts with a simple rule, each county's average over the previous five years, using the protocol's standard error measure for ranges (WIS, the weighted interval score). The layer may be worse by no more than 1%, judged at the cautious end of its uncertainty range. This is the same 1% county cap used before (D-211).
- **No exceptions.** No town, county or state gets its own rule or adjustment to help it pass. The list of special cases is empty and stays empty (D-136).

---

## 6. Leakage risks and how the design avoids them

| # | Risk | Mitigation |
|---|---|---|
| 1 | **PA was diagnosed in P1** (35 counties' 2023-2025 2-4 permits, Allegheny, Dauphin). The fixes are shaped by them | PA is outside the test set; it is used only in G0 (development) and shown as an outcome already seen |
| 2 | **Tuning retrocasts were seen** (Minneapolis, Austin, Portland and Houston outcomes; P1 read Hennepin and Travis 2-4 counts) | Their counties are outside the test set. G0 uses the Minneapolis and Austin origins as development |
| 3 | **Raleigh and Grand Rapids are seen** (D-281) | Shown only as cases, labelled. Their states are in the test set (D-293), but their case counties (Wake and Durham; Kent) are excluded whole, and the guard's sealed county-years are dropped unread |
| 4 | **Inputs that exist only where building happened.** BPS valuation by size exists only where permits were issued, and the ACS newest-band rent only where new units exist | Valuation enters at county and state level, lagged, shrunk to the state, with one input path for every place. The rent premium is computed at county level. A missing value never becomes a signal |
| 5 | **A disguised past-share benchmark.** A place-level count of recent 2-4 construction (for example B25127 at place level) inside the builder mix would leak persistence into the candidate | Mix inputs are county or state and published before the origin. No candidate input is a count or presence of 2-4 construction at the place; a unit test scans the input list |
| 6 | **Development reading test-window outcomes** | R2 and R3 read only fit-window outcomes (1995-2009) and the seen cases. R2 adds a reader that refuses BPS place rows from 2010 on until the scoring commit, and drops sealed county-years through pipeline/sealed.py, and is tested |
| 7 | **Earlier work saw national county 2-4 counts in the test window** (T3/T3b by building type 2012-2021, E-181 place files 2010-2024, D-286) | No parameter is set from permit outcomes. The result is labelled "tested on observed construction, not blind-tested", as spec Part 4.4 already requires |
| 8 | **Vintage**: some inputs post-date early origins | Origin-dated releases are used where they exist; the label is revised-history diagnostic, listed per input |
| 9 | **Choosing after seeing** | Thresholds, origins, universe, benchmarks and groups are fixed in the registration (E-184, D-295). The past-share form (incremental) was chosen before any score (D-293), not picked as best on the test. One score, reported whichever way it falls |
| 10 | **National cycles** | Within-year AUC; leave-one-macro-episode-out |
| 11 | **Locked demand counties** (held out of all tuning, D-057) | Out of the fit window; in the test set, which is not tuning; the test is also reported without them |
| 12 | **WA, NC, MI and MT were masked until D-284** | They enter the test only; the test is also reported without them. Sealed Spokane and Montana county-years are dropped unread through the seal guard |

---

## 7. What happens next

| Phase | Done when |
|---|---|
| R1 (this memo) | Done: D-293 settled the universe, the time split, the S3 form, the separation metrics and the 12 downloads; D-295 approved the thresholds and downloads 13 and 14 and registered E-184 |
| R2 | The six fixes with their tests; reality-check rerun reported; G0 passes |
| R3 | Builder types with sourced parameters and shares by place; judgment calls labelled |
| R4 | E-184 (registered at R1, protocol v2 check and adequacy pass) scored once on the frozen layer, reported |
| R5 | Part 4 if passed, or the "if it fails" path |

**Decided by Paul (D-293):** the S3 form (incremental); the separation metrics as a protocol v2 amendment in R2; the 12 downloads; the universe (WA, NC, MI and MT in, except the Raleigh and Grand Rapids cases and the Spokane and Montana reserve seals); the fit on 1995-2009.

**Decided by Paul (D-295):** the §5 thresholds as written; download items 13 and 14. E-184 is registered; nothing is scored.

**Still for Paul:**
1. The judgment ranges in §2.3 (reported as sensitivities).
2. A route for item 12 (BLS CPI and earlier PPI), which the source guard refuses under D-217 (with a separate helper).
