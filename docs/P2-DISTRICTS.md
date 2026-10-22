# P2-DISTRICTS.md: district allocation by construction location (P2 item 7, E-181, D-269)

**Status (2026-10-22): scored once, test (i) PASS; adopted (Paul, 2026-10-22). E-181 replaces E-177 in district results.** Results are in validation/district_allocation_e181.json and the E-181 record, including the hard-condition checker fix and its diagnostic. Registration: validation/registrations/e181_registration.json (protocol v2).

## 1. What P2.7 asks

docs/MODEL-V2-SPEC.md, P2 item 7:
- allocate baseline permits using historical construction locations by type;
- allocate policy increments using affected municipalities and eligible opportunities;
- take uncertainty from measured allocation errors;
- two tests: (i) actual county totals supplied, testing the allocation alone; (ii) the full county-plus-district forecast;
- validate against independently observed locations, never against a truth built from the same crosswalk.

**Paul's ruling (2026-10-22):**
- 2020–2024 is excluded from the held-out data;
- P2.7 is judged on test (i), and that is disclosed;
- place rows are judged at the county margins: interval score within 1%, coverage within 2 points.

## 2. Data and the split between development and held-out years

**Data.**
- Census BPS annual place files 1990–2025, fetched through pipeline.http and recorded in the release archive (validation/p2/district_location_counts.json).
- Every permit-issuing place is observed with its county, by building type (1, 2, 3–4, 5+ units).

**Fixed before any fit:**
- **Held out:** origins 1999–2014, with outcome years 2000–2019. Inputs start in 1990.
- **Development:** outcome years 2020–2024 (origin 2019). This window was scored in E-172, E-175, E-176 and E-177, and E-177's method was chosen after seeing it.

**Files before 2007.** They carry no FIPS place code and no population; 2007 is the first file with both.
- Places are linked by the BPS 6-digit ID to the 2007–2024 files (identifiers only).
- A start-year row with no 2007+ row cannot be placed. It is left out of its county's split, of the county total and of the test, for both methods. The counts are in the registration: 499 rows in the 2000 file, falling to 16 in 2006 and none after.

**Tested places.** Places whose 2020 census blocks with people lie wholly inside one state House district. Their permits are observed directly as that district's permits, with no crosswalk. Each must also have a 12-month report in every outcome year.
- Counties need 2 or more places of the split.
- The window total must be 20 or more permits.
- Counts from structure only: 82,811 tested place-windows (all building types) over 16 origins, in 43 states.

## 3. The candidate (E-181)

**Mean shares by construction location.** For each place j and building type, over the five years up to the origin, with a ten-year prior:
- m_j = (H5_j + 5 P_j) / (H5 + 5);
- P_j = (H10_j + 1/n) / (H10 + 1), where n is the number of places.

**Measured allocation errors.**
- **Where they come from:** the same rule, one window earlier, with errors r = ln(y + 1) − ln(x + 1). Here x = m × N is a place's expected homes.
- **Grids:** percentile grids by building type, county density class and band of x. The bands start at 0, 1, 5, 25 and 125 homes.
- **Small bins:** a bin with fewer than 50 errors pools across classes, then across bands.
- **Widening:** errors are widened 10% about their median.

**The split** (cli/district-split-e181.ts `residualSplit`):
- Each part's expected homes are moved by a drawn error.
- The parts are then rescaled so they add to the county total in every draw.
- A part can get none of the county's homes.

**Choices made on development data only** (validation/p2/e181_development.json). All-types rows, n = 4,853. The benchmark scored WIS 0.999 and coverage 77.2%.

| Variant | WIS | 80% coverage |
|---|---|---|
| Dirichlet-multinomial, concentration from the earlier window's errors | 0.960 | 67.0% |
| Measured log errors, spread 1.0 | 0.510 | 77.1% |
| Measured log errors, spread 1.15 | 0.508 | 81.4% |
| Measured log errors, spread 1.3 | 0.511 | 84.6% |
| **Measured log errors, spread 1.1 (registered)** | **0.508** | **80.0%** |

The development run reads 2005–2019 place permits as inputs (history, and the window where errors are measured), as the rule does at any origin. No held-out window was scored.

## 4. The test and the gate

**Benchmark.** E-177 as adopted, with its parameters unchanged, on start-year population shares.

**Gate:** three protocol v2 non-inferiority tests, each with the one-sided 95% upper bound from a moving-block bootstrap over origins:

| Test | Rows | Margin |
|---|---|---|
| WIS | all building types | 1% |
| WIS | by building type | 1% |
| 80% coverage, distance from 80% | all building types | 2 points |

Adequacy check: pass_possible is true (4 independent periods, 5 macro episodes, 43 states).

**Hard conditions:**
- D-229: in the Pennsylvania bill runs, SB 1346 never exceeds HB 2186 in any district, at p10, p50 and p90;
- districts add to their county and to the state in every draw;
- county and state golden fields are byte-identical.

**Reported only:**
- bias;
- calibration by building type and by county density class;
- test (ii). It uses the saved production back-test (all building types, origins 2005–2014), which gives only 2 independent periods.

## 5. Production, only on adoption (pre-score amendment, 2026-10-22)

The production path was written before the score, so the scored function is the one production calls: `componentSplit` in cli/district-split-e181.ts. A fixture test asserts that the scorer and the district results give identical allocations draw by draw. The registration is unchanged; the amendment is recorded in validation/experiments.json (E-181 `amendment_before_score`).

- **Inputs.** validation/district_allocation_e181/<state>.json, built by `pipeline.district_allocation_e181 production` with the scorer's own `mean_shares` and `residual_grids`:
  - mean shares at origin 2025: 2021–2025, with a 2016–2025 prior;
  - errors measured at origin 2020, outcome years 2021–2025, all building types, by density class.
- **The split.** Each county's homes are split over its district parts by `componentSplit`, as registered.
  - Each part's mean share comes from its places: each place's mean share is spread over the district parts of its 2020 blocks by population.
  - Townships and county permit offices are spread by the population outside the placed places.
- **Affected municipalities.** In D-229 basis counties the outside and inside places are split separately, with the run's reach share as their masses. A run that excludes the places splits only the outside ones.
- **Common random numbers** per chamber, county, component, district and draw, shared by every scenario and bill.
- **No place rows.** A county without them splits its district parts' population shares with the same function. That covers every county of a masked state and of Connecticut, whose BPS county codes do not match the planning regions.
- **District-map mismatch.** A part the block file names but the run's shares lack is left out of the split, and its homes go to the other parts.
- **New district field.** `baseline_homes_permitted_five_year`, from the county baseline draws, split the same way.
- **Finalize.** `pipeline.district_allocation_e181 finalize RUNS_DIR GOLDEN_DIFF` runs the registered hard conditions.

## 6. Limits (disclosed)

- **Written after the score.** The finalize step and the production code are written after the score, held to the registered `change` text.
- **Short prior in early grids.** The error grids of origins 1999–2003 use a ten-year prior that starts in 1990, so it covers only 5–9 years.

- **Townships.** They have no FIPS place code, so they are never tested; in production their share follows population.
- **Eligible lots.** Within a component, construction history stands in for eligible lots, which the repository does not hold below the county.
- **Building types in production.** Production county draws are not by building type, so the district baseline uses the all-types rule.
- **The benchmark's advantages.** Its parameters were fitted on 2010–2019, inside the held-out years, and before 2007 its population shares come from later files.

## 7. Pennsylvania before/after (adoption, 2026-10-22)

**What the figures are.** ADU homes only: the HB 2186 run's `adu_all_types` scenario (accessory dwelling units of every kind: detached, attached and internal), five-year homes added over current law. They are not all housing types. Each figure is a median with its 80% range (p10–p90). E-177 is the population-based split; E-181 is by construction location. Both runs use the same command.

| District | E-177 | E-181 |
|---|---|---|
| House 026 (largest move) | 61 (5–294) | 107 (19–400) |
| House 087 | 40 (7–129) | 37 (5–138) |
| House 156 | 64 (6–314) | 51 (8–213) |
| House 019 | 14 (0–51) | 6 (0–44) |
| Senate 019 (largest Senate move) | 336 (110–990) | 269 (65–850) |

**House:** 156 of 203 medians moved; the median 80% width went from 74 to 65 homes. **Senate:** 45 of 50 medians moved; the median width went from 216 to 215.
