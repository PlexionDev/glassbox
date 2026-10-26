# BUILDER-ECONOMICS-REBUILD.md
**Status (2026-10-26): fail path taken (D-312).** R1 to R3 are done. The pre-registered reality check (E-184 gate G0) failed: 15 of 35 PA counties against 18 (D-311). An earlier 29 of 35 was withdrawn because the patient holder counted rent growth twice. So, per "If it fails" below, the builder view stays hidden and shared lots keep the neutral allocation. E-184 and E-186 are held unscored. The failure is disclosed as Model and Assumptions limit 69; record: docs/BUILDER-ECONOMICS-R2-R3.md.

Rebuild Glassbox's builder economics (the pro forma and developer-choice layer) so it reflects who actually builds and why, then test it against where housing is really built. If it passes, it becomes the choice rule for shared lots and the builder view returns. Paul considers this the winning feature.

## Ground rules
1. **Freeze-3 stays the official, blind-tested record.** This work produces a clearly labelled next version, shown beside freeze-3, never silently replacing it.
2. **Private and local only (D-258).**
3. **Write the rules down before testing:** every fix, every new builder type, the test design and its pass thresholds are recorded and approved by Paul before any score is computed.
4. **Open data only,** through the source guard, licences recorded. No restricted commercial rent, cost or property datasets.
5. **No invented numbers;** every parameter has a source and date, or is marked as a judgment with its range.
6. **Report format:** Bottom line / Decisions for Paul / Decided for you. Phases with "done when."

## Why
The current layer says 2 to 4 unit buildings never pass their return hurdle in any Pennsylvania county, yet they are built every year. That contradiction shows the economics are wrong, not the builders. The P1 audit found the causes.

## Part 1: fix the six known bugs (P1 audit)
1. **Return versus hurdle defined consistently,** with financing charged once.
2. **Correlated costs and revenues:** draws reflect that high-cost places also have high rents and prices.
3. **New-unit rents and prices,** not existing-stock rents (for example ACS rents by year built, adjusted to new construction with a documented method).
4. **Land priced by case:** multi-unit lots priced as multi-unit land; existing-owner cases at opportunity cost, not purchase price.
5. **Owner-occupant and for-sale paths** added (Part 2).
6. **Correct builder-type mix** by place and building size.
**Done when:** each fix is implemented with a test proving the corrected behavior, and the audit's reality check is rerun and reported.

## Part 2: model who actually builds
Each builder type has its own costs, financing, hurdle and evidence:
| Builder type | What makes them different |
| --- | --- |
| **Owner-occupant** (lives in one unit of a 2 to 4 unit building) | Residential mortgage for up to 4 units with low down payment; the home they live in counts as part of the return; rental income partially counts toward qualifying |
| **Existing landowner** | No land purchase; opportunity cost instead |
| **Small self-performing builder** | Lower general-contractor margin |
| **Patient long-term holder** | Lower required return, longer horizon |
| **Professional developer** | Market land, full margins, commercial financing at 5+ units |
| **Nonprofit or subsidized** (where public data exists) | Mission-driven hurdle, grants and tax credits |

Also model the two known cliffs explicitly: **the financing line** (1 to 4 units residential mortgage, 5+ commercial) and **the building code line** (3+ units under the commercial code where it applies), each with its cost effect documented.
**Done when:** each builder type has sourced parameters and a share by place estimated from open data, with judgment calls labelled.

## Part 3: test against where housing is really built
Use observed permits (Census building permits by place, building size and year), which provides abundant evidence without the scarce reform episodes.
- **Main test:** after the fixes, do 2 to 4 unit buildings pencil (for at least one realistic builder type) in the places and years where they are actually built, and not where they aren't? Measure how well "pencils" separates places that built them from places that didn't, and whether the estimated share of lots that pencil tracks the observed rate.
- **Hold out time:** fit on earlier years, test on later years never used in fitting.
- **Beat simple benchmarks:** the rebuilt layer must do better than simple benchmarks such as population growth or each place's past share of 2 to 4 unit building.
- **Raleigh and Grand Rapids** may be shown as cases, labelled "outcomes already seen," never as evidence.
- **Pass thresholds are proposed by the builder and approved by Paul before scoring.** Report the result whichever way it falls.
**Done when:** the registered test is scored once and reported.

## Part 4: if it passes
1. **Shared lots use the builder's choice:** when several options are legal on a lot, the option chosen follows the rebuilt layer's probabilities (replacing the neutral shared-lot allocation), still counting each lot once.
2. **Missing-middle forecasts come from the builder layer,** anchored to the current-law baseline, instead of the borrowed Portland uptake rate.
3. **The builder view returns** in the dashboard: for each kind of lot, the probability a builder chooses each option (nothing, ADU, duplex, triplex, fourplex, larger) and why (payoff by builder type, financing line, code line, local market).
4. **Results shown beside freeze-3** with the difference explained, labelled as the next version, tested on observed construction but not blind-tested on reforms.
5. **The builder layer's parameters become analyst settings** in the dashboard (costs, rents, financing, hurdles, builder mix), with the "official versus yours" guardrails.

## If it fails
Report what failed and why; the builder view stays hidden; the neutral shared-lot allocation stays; the findings are disclosed as future work.

## Phases
| Phase | Done when |
| --- | --- |
| R1. Plan and registration | Fix list, builder types, data sources, test design and proposed thresholds written and approved by Paul |
| R2. Bug fixes | Part 1 done with tests |
| R3. Builder types | Part 2 done |
| R4. Test | Part 3 scored once and reported |
| R5. Integration | Part 4 done if passed, or the "if it fails" path completed |

## First instruction
Start with R1 only: write the plan and registration (fixes, builder types with proposed data sources, the test design and proposed pass thresholds) and report to Paul before changing any code.
