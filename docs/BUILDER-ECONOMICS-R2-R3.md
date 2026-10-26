# BUILDER-ECONOMICS-R2-R3.md: bug fixes (R2) and builder types (R3), next version

**Status (2026-10-26): fail path taken (D-312).** G0 failed: 15 of 35 against 18 (D-311); the earlier 29 of 35 (D-309) is withdrawn. The builder view stays hidden, shared lots keep the neutral allocation, and E-184 and E-186 are held unscored. Disclosed as Model and Assumptions limit 69. R2 and R3 are built as a separate, labelled next-version module, and G0 was rerun on development data. Paul's ruling (2026-10-26), verbatim: "Wait to score E-186 until R2 and R3 pass; don't spend its single score on freeze-3's known-defective economics. ... Make R2 and R3 the priority path." Decisions: D-308 (R2), D-309 (R3).

**Safety.**
- Freeze-3, production, goldens and published runs do not read the new code. It lives in `turbo/src/rebuild/` (next version), with its terms in `turbo/assumptions/rebuild_r2r3.yaml`. A test scans `model/`, `cli/`, `app/lib/` and `turbo/src/` and fails if anything outside `rebuild/` imports it.
- `turbo/src/options.ts` (T1) is unchanged.
- Leakage: the only reader of BPS place rows is `pipeline/e184_place_reader.py`. Before E-184 records a scoring commit, it refuses permit values for outcome years 2010 on. It refuses before any file opens, and it is tested. R2 and R3 read no BPS place row at all. County permits are read only for PA (the P1 split into the 35 counties with 2-4 permits in 2023-2025 and the rest) and in the Minneapolis and Austin as-of folders, all development data already seen in P1. No parameter is set from any permit outcome.

## Correction D-311 (2026-10-26): G0 after R3 now FAILS, 15 of 35
An independent review found that the D-309 pass counted rent growth twice. The patient holder's IRR added 4.28% a year of growth on top of a yield-basis premium that already has growth subtracted. That 4.28% is the U.S. city-average CPI rent series, not a PA figure. Paul ruled (D-311, recorded and pushed before any code change):
- every type is on the yield basis, with rb_rent_growth fixed at 0;
- the new-unit premium ages along the state's own B25111 gradient down to the product's all-stock rent, with no repair reserve;
- the patient-holder share uses (ii), the RHFS holding-period share labelled judgment with a range, because no source records who builds 2-4 unit buildings with 100 or more records.

**G0 rerun once** (`validation/builder_econ/g0_after_r3_d311.json`):

| | Result | Threshold |
|---|---|---|
| PA counties with 2-4 permits clearing, central draw | **15 of 35** | 18 |
| … by type | self-performing 15, existing landowner 7, developer 7, owner-occupant 1, patient holder 1, nonprofit 0 | |
| … in half of 400 draws / in any draw | 9 / 22 | |
| Minneapolis 2018 | clears (1.26, self-performing condominium) | must clear |
| Austin 2022 | clears (1.03, existing landowner condominium) | must clear |
| Clearing share, without vs with 2-4 permits | 0.00 vs 0.43 | lower without |
| **G0** | **FAIL** | |

The for-sale condominium path carries what clears: sales alone clear 15 counties, rentals alone 1. The median rent multiple still needed on rentals is 1.63. With aging off, 16 counties clear. Sections 2 and 3 below keep the D-309 figures as superseded history. `validation/builder_econ/g0_after_r3.json` is the superseded D-309 run, and `g0_after_r2.json` was run before D-311.

## Bottom line (D-309, superseded by D-311 above)
- **R2 is built, with a test for each of the six fixes, and E-184's G0 gate fails after R2:** 8 of the 35 PA counties with 2-4 permits clear (18 needed). Minneapolis 2018 and Austin 2022 clear, and no PA county without 2-4 permits clears (0 of 19).
- **R3 is built: six builder types with sourced or labelled parameters and a share by place. After R3, G0 passes:** 29 of 35 counties clear, both origins clear, and the clearing share where nothing was built is lower (0.47 against 0.83).
- **The R3 pass is fragile.** It rests on the patient long-term holder (all 29 counties clear through it), whose IRR counts nominal rent growth (BLS CPI rent, 4.3% a year over 2015-2025 at the PA origin). With growth at 0, 16 of 35 clear, which would fail. E-184 is not scored; E-186 waits for Paul.

## Decisions for Paul
1. **Patient-holder growth:** accept or question.
2. **Download items 1-4, 9, 13 and 14:** fetch now or at R4.
3. **E-184 score:** proceed or wait.

## Decided for you
- The 2-4 product adjustment is applied at state level. New 2-4 rentals are too few in any PUMA for PUMA ratios: 21 two-unit and 17 three-to-four-unit records in PA's 2020-2024 PUMS.
- Condominium units are priced at the county's new single-family value-to-valuation ratio. The PUMS values of new 2-4 properties rest on 6 and 7 records.
- LIHTC is read from the E-116 archive, SHA-256 checked. The live host now refuses (robots.txt HTTP 403).
- HMDA is a cross-check only, so the gate uses the sourced FHA rule at every origin.

---

## 1. R2: the six fixes (code `turbo/src/rebuild/`, tests `tests/model/rebuild-r2.test.ts`)

| # | Fix | Where | Test that proves it |
|---|---|---|---|
| 1 | One basis: unlevered IRR on monthly flows against H = T0 + k(T − T0) + p. No interest lines; the Treasury enters once, inside H. Financing terms are gates only. Rentals hold, with a reversion capitalised at H | basis.ts, layer.ts | 1a: known-answer IRR to 1e-6. 1b: loan rate, spreads, loan-to-value and coverage never move R or H, and no interest line is charged. 1c: P1 Allegheny new home gives R = 9.0%/yr and m = +0.02 (was 3.0% and −1.07). 1d: every option of every type is on one basis |
| 2 | One county-market factor per draw (a Gaussian copula: each approved marginal kept). Loadings ρ from a one-factor fit on cross-county correlations of log rent, value, valuation per home (2005-2009 only) and land: rent 0.75, value 0.88, hard cost 0.41, land 0.74 (2,251 counties). Land has no approved spread, so it loads nothing | market.ts; pipeline/builder_econ_inputs.py | 2a: 20,000 draws, normal-score correlation within 0.02 of √(ρ_x ρ_y). 2b: KS p > 0.01 against ρ = 0 draws. 2c: ρ = 0 bit for bit. 2d: fourplex corr(log NOI, log cost) rises by more than 0.3 |
| 3 | New-unit revenue: the county B25111 premium (age-zero extrapolation of the newest bands; empirical-Bayes shrinkage to the state, from margins of error; state value where a county has none). 2-4 units: times the state PUMS product adjustment, shrunk toward 1 by records. New single-family value: B25107, the same way. Townhouse: × the PUMS new-attached ratio. Condominium units: new single-family value × (product valuation per home ÷ 1-unit valuation), labelled judgment. Dollar-year guard: rent and cost carry year labels, and the run stops on a mismatch (here both are 2024, 2017 and 2021) | revenue.ts, layer.ts | 3a: hand-calculated age-zero, never below the newest band. 3b: a mismatched year stops the build; CPI move. 3c: state fallback, never missing. 3d: 2-4 rent moves off the all-stock median (Allegheny: $1,153 × 1.43 = $1,646 a month for a 3-4 unit home) |
| 4 | Land by case. Vacant: FHFA single-family land + σ_L × the developer's residual-land surplus of the best 1-4 use over single-family. Occupied: improved value (× 0.8 before 1950) + excess lot area. Existing owner: opportunity cost = value × (1 − selling cost), no purchase line | layer.ts | 4a: u = 4 lot ≥ u = 1 lot, equal at σ_L = 0. 4b: no purchase line; opportunity cost exact. 4c: price rises with lot size. 4d: teardown matches T1 |
| 5 | Paths: owner-occupant 2-4 (FHA 3.5% minimum cash, county limit by units, 3-4 unit self-sufficiency, owner's unit at the new-unit rent, qualifying share from the ACS income distribution); condominium for sale; triplex derived from the duplex with the IBC step and 13R sprinklers; townhouse under the residential code (counted as 1-unit in BPS, so never in G0) | layer.ts | 5a: 3-4 unit owner case infeasible when PITI exceeds net self-sufficiency rent. 5b: loan above the limit infeasible. 5c: owner's unit in NOI. 5d: 5+ never owner-occupant or residential. 5e: triplex code step = 5% of duplex valuation + $6,000 a unit; the fourplex valuation is not stepped twice |
| 6 | Builder mix by place and size (§2 below), summing to 1. It replaces the owner rate and its two extra gates with a smooth owner channel | mix.ts | 6a: sums to 1. 6b: owner-occupant 0 at 5+. 6c: nonprofit 0 with no LIHTC record. 6d: raw and gated owner counts agree |

An isolation test fails if any file in `model/`, `cli/`, `app/lib/` or `turbo/src/` outside `rebuild/` imports the module.

## 2. R3: builder types (terms `turbo/assumptions/rebuild_r2r3.yaml`; shares `pipeline/builder_econ_inputs.py` → `validation/builder_econ/r2_inputs.json`)

| Type | Land, cost and horizon | Hurdle | Financing gate | Share by place (county, places take their county's) |
|---|---|---|---|---|
| Owner-occupant 2-4 | Market land; BPS valuation (contractor margin included); 10-year hold | T + p_oo, judgment 1.0-2.0-3.5 | FHA: 3.5% minimum cash (register), county FHA limit (FHFA conforming where FHA is not in the register: Minneapolis 2018, Austin 2022, labelled); 3-4 self-sufficiency; rental credit judgment 0.5-0.75-0.75 | ACS B25127 owner-occupied share of 2-4 homes in the newest bands, shrunk to the state (n0 = 200) × qualifying share at the duplex cost. PA median 0.02 |
| Existing landowner | Opportunity cost, selling cost judgment 5-6-8% | Product premium (T1) | none sourced for 1-4 investors | SOC region contractor-built share of single-family starts, mean of origin −2 to origin × transfer judgment 0.5-0.75-1.0. NE 2023-2025: 0.241 → 0.181 |
| Small self-performing | Hard cost × (1 − GC share × factor); GC share = Economic Census gross operating surplus ÷ receipts, NAICS 236115+236116 (2017: 8.6%; 2022: 11.7%); factor judgment 0.5-1.0-1.5 | Product premium | none sourced | SOC region owner-built share × county Nonemployer NAICS 2361 establishments per home ÷ state. NE: 0.103 × county ratio |
| Patient holder | Market land; hold judgment 20-30 years; D-311: no rent growth (the 10-year mean of CPI rent, U.S. city average: 4.28% to 2025, 2.76% to 2018, 3.58% to 2022, is reported only) | T + judgment 2.0-3.0-4.0 | none | RHFS national share of 2-4 rental properties owned by individuals and acquired over 10 years before the survey: 2015 0.427 (193 properties), 2021 0.395 (318) |
| Professional developer | Market land with σ_L; full valuation; soft cost incl. fee | T1 premiums by product | 5+: 80% loan-to-value (12 CFR 34 App. A), 1.25 coverage (12 CFR 43.17) | Residual |
| Nonprofit | LIHTC equity = 0.70 (26 U.S.C. 42(b)) × basis × price (judgment 0.75-0.85-0.95); rent at the all-stock median (judgment proxy) | T + judgment 0-0.5-1.5 | coverage judgment 1.10-1.15-1.25 | County LIHTC homes in 2-4 unit projects placed in service in the prior decade ÷ B25127 2-4 homes in the newest bands. **0 in all three development states** (no 2-4 unit LIHTC project in the windows; the records end in 2019-2021) |

**The two lines (PA 35 counties with 2-4 permits, central draw, median).**
- Financing line: capital per home at 4 units $207,568. Owner-occupant FHA equity is $7,265 a home. At 5+ units, 20% equity is $36,536 a home, but the 5+ commercial coverage gate passes in 0% of draws (median county). The premium steps from 4.75 to 5.25 points. The owner-occupant fourplex passes its gates in 0% of draws (median county): FHA self-sufficiency binds.
- Code line: the ratio of 3-4 unit to 2-unit valuation per home is median 0.90 (range 0.57-1.25 over 54 counties). The triplex carries the IBC and 13R steps.

**HMDA cross-check (PA owner-occupied 2-4 unit purchase loans).** Median combined loan-to-value is 96.5% (2018-2021) and 95.0% (2022-2024). The FHA share is 34-53%. This is consistent with the 3.5% FHA gate.

## 3. G0 reality check (`tools/rebuild_reality_check.ts`; `validation/builder_econ/g0_after_r2.json`, `g0_after_r3.json`)

Development data only: PA current release, 54 counties outside the locked demand set (35 with 2-4 permits in 2023-2025, 19 without); Minneapolis (Hennepin, as of 2019-11-07) and Austin (Travis, as of 2023-12-06). Central draw and 400 draws, seed 20261020. A realistic type has a mix share of 0.05 or more.

| | After R2 | After R3 | Threshold (D-295) |
|---|---|---|---|
| PA counties with 2-4 permits clearing, central | **8 of 35** | **29 of 35** | 18 |
| … by type | developer 8, landowner 8, owner-occupant 1 | patient 29, self-performing 15, developer 8, landowner 8, owner-occupant 1, nonprofit 0 | |
| … in half of 400 draws / in any draw | 6 / 16 | 26 / 33 | |
| Minneapolis 2018 (best margin) | clears (0.71, landowner condominium) | clears (1.26) | must clear |
| Austin 2022 | clears (1.03) | clears (1.03) | must clear |
| Clearing share, without vs with 2-4 permits | 0.00 vs 0.23 | 0.47 vs 0.83 | lower without |
| Median best margin, PA with permits | −1.74 | +0.27 | |
| Median rent multiple still needed (rentals only) | 1.82 | 0.82 (headroom) | |
| **G0** | **FAIL** | **PASS** | |

One input moved at a time, PA counties with permits clearing after R3 (without permits in brackets):
- 2-4 premium at 3.0%: 29 (9).
- σ_L = 0: 29 (9).
- Hard cost × 0.85: 32 (17).
- Rentals only: 29 (9).
- Sales only: 15 (0).
- **Patient rent growth 0: 16 (1).**
- Patient premium at 4.0: 20 (4).

After R2, the sales paths (condominium) carry what clears. The rentals alone clear in 1 county.

## 4. Downloads (pipeline/builder_econ_fetch.py, through the guard, archived with SHA-256)

Fetched:
- ACS B25111 and B25127 (2024), B25111, B25107 and B25127 with the table shells (2021), and Minnesota 2017 sequences 0109 and 0112.
- PUMS MN 2017 and TX 2021, and the 2010 tract-to-PUMA file.
- Economic Census 2017 and 2022 sector 23 basic statistics.
- Nonemployer county files 2016, 2020 and 2022.
- RHFS 2015 and 2021 public use files with their codebooks.
- HMDA PA 2018-2024 owner-occupied 2-4 purchase loans: ffiec.cfpb.gov, new row; robots allow all; the API documentation states no terms or restriction.

**Refused:** HUD LIHTC (item 11). services.arcgis.com/robots.txt answered HTTP 403 on 2026-10-26, so the guard refuses it. Stopped on that source. The E-116 extract (SHA-256 100f2314…, validation/experiments/e116/check.json) was used read-only.

**Not yet fetched (R4 inputs, approved):**
- ACS place and MCD tables for all releases (item 1);
- 2000 SF3 (2);
- earlier PUMS for the other states (3);
- place population estimates (4, 14);
- Gazetteer and TIGER places (9);
- 1990 STF3 (13).

The SOC public use file (5) and the AHS file (8, AHS part) were not needed: the SOC regional series in the repository and B25127 served.

## 5. Vintage and leakage notes
- Inputs are dated to each origin where a release exists (pipeline/builder_econ_inputs.py CASES).
- Revised-history inputs, as R1 §6 risk 8 expects: FHFA land v4.0; SOC (Census's current revised file); the 2017 Economic Census at Minneapolis 2018 (released after the as-of date); ρ from 2020-2024 ACS and land (valuation 2005-2009 only).
- No BPS place row was read. No permit outcome sets any parameter. County 2-4 permits were read only for the PA split and the Minneapolis and Austin as-of folders, all seen in P1.

## 6. What remains
- R4 data build for E-184 (downloads above, places linked across 1990-2025, origin-dated inputs 1994-2024) and the separation-metric amendment to protocol v2.
- The §2.3 judgment ranges, still pending Paul.
- Sensitivity runs at R4.
- P1 fix 11 (logit option-copy) before Part 4.
