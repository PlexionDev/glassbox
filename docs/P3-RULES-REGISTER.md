# P3-RULES-REGISTER.md: the dated rules register

**Status (2026-10-21, D-248).** This is the register of every building-code, accessibility and lending rule the model relies on (docs/MODEL-V2-SPEC.md §P3). Each entry gives:
- what the rule is and where it applies;
- its effective and end dates;
- an official citation: URL, section, retrieved date, SHA-256 and release-archive entry;
- the model step it controls.

A lookup answers "what was in force here on this date?". No production number changed, and the golden diff is none.

## Files

| File | What it is |
|---|---|
| validation/rules_register.json | The register: 32 rules (16 sourced, 6 partly sourced, 4 not sourced, 6 linked), the model-threshold comparison, county loan-limit tables (with each year's county codes, so an unknown code is refused) and the sources, each with a review cadence |
| pipeline/rules_register.py | Fetches the sources through pipeline.http. The guard checks terms basis and robots, and the release archive keeps each file (validation/release_archive/rules_register.json) |
| pipeline/rules_build.py | The curated rule list. The build checks that each rule's anchor phrase occurs in its cited official text, or it stops |
| turbo/src/rules.ts | The lookup: `rulesInForce(register, {jurisdiction, date, topic})`, `loanLimit(register, {program, geoid, year, units})` and `ruleIdsForUnits` |
| tests/model/rules-register.test.ts, tests/python/test_rules_register.py | Tests: dates by edition; federal rules apply in every state; rules with no start date are reported as unknown, never assumed in force; loan limits; the current year must be present in both loan-limit tables; every citation is in the release archive; no excluded source |

## Sources and exclusions

**Used.** All official, keyless and as published:
- GovInfo: CFR annual edition revised as of 2025-04-01 (24 CFR 100.201, 100.205, 203.18), and the 2023 U.S. Code (12 U.S.C. 1709, 1717, 4502);
- HUD: Mortgagee Letter 2025-23, Handbook 4000.1, and the CY2024-CY2026 FHA county limit files;
- FHFA: county conforming limits, 2015-2026;
- Pennsylvania Department of Labor & Industry: the UCC pages;
- the Pennsylvania General Assembly: Act 45 of 1999 as amended;
- the New Hampshire General Court: RSA 155-A:1 and 155-A:2.

New hosts and their terms bases are in pipeline/access_extra.yaml.

**Excluded:**
- Fannie Mae, whose terms bar AI use.
- Freddie Mac (the standing rule: stated, not quoted). Its terms were reviewed on 2026-10-21 (`terms_reviews.freddie_mac` in the register). They bar any automated means, including scripts and programmatic tools, to access or extract site content, as D-162 found in 2026-10. Its Seller/Servicer Guide host also disallows every path to other robots. So nothing is fetched or stated from Freddie Mac, and the conventional 2-4 unit minimum down payment stays not sourced.
- ICC code text, which is copyrighted model code. Code scope comes instead from the state statutes that adopt the codes.
- The Pennsylvania Code and Bulletin site, which the law corpus review holds limited.

**Statuses:**
- **sourced:** every anchor phrase was verified in the text.
- **partly sourced:** the date is sourced; the part named in the rule's value is not.
- **not sourced:** listed; nothing substituted.
- **linked:** kept in another register, not duplicated.

## The rules

| Rule | Where | In force | Status | Citation | Model step |
|---|---|---|---|---|---|
| PA UCC first in force (editions not stated) | PA | 2004-04-09 to 2018-09-30 | partly sourced | DLI, UCC Regulations & Statutes | T1 code steps (inside BPS valuation) |
| PA UCC, 2015 International Codes | PA | 2018-10-01 to 2022-02-13 | sourced | Act 45 §304(a)(1)(ii); DLI | code steps by option |
| PA UCC, 2018 International Codes (old code allowed for earlier contracts if applied by 2022-08-14) | PA | 2022-02-14 to 2025-12-31 (end inferred from the next update) | sourced | DLI UCC page | code steps by option |
| PA UCC triennial update (editions not stated) | PA | from 2026-01-01 | partly sourced | DLI UCC page | code steps by option |
| PA accessibility, IBC 2018 Chapter 11 and Appendix E | PA | from 2019-06-15 (2004-2019 not sourced) | sourced | DLI UCC page | accessibility step at 4+ |
| PA 2021 accessibility provisions, enjoined 2022-10-26 | PA | 2021-12-25 to 2022-10-25 | sourced | DLI UCC page | none |
| Residential building = 1-2 family and townhouses of 3 stories or fewer (residential code). That 3+ unit apartments fall under the building code is inferred from this definition, not stated | PA | from 2004-07-15 (earlier wording not entered) | sourced | Act 45 §103 | IRC to IBC step at 3+ units; townhouse path |
| IRC R313.2 sprinklers for 1-2 family dwellings excluded | PA | from 2011-04-25 | sourced | Act 45 §301(g) | sprinkler step zero for single-family and duplex |
| PA adoption of the 2009 codes and earlier editions | PA | - | not sourced | - | code steps, 2004-2018 |
| NH state building code: 2024 IBC/IRC/IEBC, 2018 IECC, 2023 NEC | NH | known in force 2026-10-21 (start date not determined) | partly sourced | RSA 155-A:1, IV | code steps (NH) |
| NH: the code at permit application governs; 6-month concurrency | NH | known in force 2026-10-21 | partly sourced | RSA 155-A:2, I | edition at an origin |
| NH: one stairway allowed in residential buildings of up to 4 floors | NH | from 2025-07-15 | linked (statute register NH-SB282-2025) | RSA 155-A:2, XII | single-stair lever |
| Model-code scope text (IRC R101.2; IBC sprinkler, elevator and exit thresholds) | - | - | not sourced | - | elevator, 13R sprinklers, single exit |
| Fair Housing Act covered dwellings: all units in 4+ unit buildings with an elevator; ground-floor units in other 4+ unit buildings | US | first occupancy after 1991-03-13 | sourced | 24 CFR 100.201; 100.205(a) | fourplex and 5+ accessibility |
| Fair Housing Act design requirements (accessible entrance, common areas, doors, unit features) | US | as above | sourced | 24 CFR 100.205 | size of the accessibility step |
| Single-family housing = 1-4 units; multifamily = 5+ | US | from 1992-10-28 | sourced | 12 U.S.C. 4502 | financing class by option |
| Conforming limits by 1-, 2-, 3- and 4-family residence; high-cost cap 150% | US | from 2009-01-01 (the code's note: "probably" 2008-12-31; earlier limits not sourced) | sourced | 12 U.S.C. 1717(b)(2) | owner-occupant financing |
| FHA single-family insurance covers 1-, 2-, 3- and 4-family residences | US | known in force 2026-10-21 (start not sourced) | partly sourced | 12 U.S.C. 1709(b)(2)(A) | owner-occupant financing |
| FHA minimum cash investment 3.5% of appraised value | US | from 2008-07-30 (enactment of the rewrite) | sourced | 12 U.S.C. 1709(b)(9); Handbook 4000.1 | owner down payment |
| FHA minimum before 2008: 3% of the Secretary's cost estimate | US | to 2008-07-29 (start not sourced) | partly sourced | 12 U.S.C. 1709, 2008 amendment note | origins before 2008 |
| FHA owner occupancy (within 60 days, at least 1 year) | US | from 2015-09-14 (Section II.A footer; earlier not sourced) | sourced | Handbook 4000.1 | owner-occupant 2-4 path |
| FHA 3-4 unit self-sufficiency (PITI not above net rental income) | US | from 2015-09-14 | sourced | Handbook 4000.1 | owner-occupant triplex and fourplex |
| FHA reserves: 1 month (1-2 units), 3 months (3-4 units) | US | from 2015-09-14 | sourced | Handbook 4000.1 | owner-occupant 2-4 path |
| Conventional 2-4 unit minimum down payment | US | - | not sourced | - | owner-occupant 2-4 path |
| Construction-loan vs permanent-loan terms | US | - | not sourced (market terms; kept as separate model parameters) | - | T1 financing |
| FHFA conforming limits by county (`loan_limits.fhfa`) | US | 2015-2026 | sourced | FHFA county lists | owner-occupant financing |
| FHA forward limits by county (`loan_limits.fha`) | US | 2024-2026 | sourced | HUD CHUMS files; ML 2025-23 | owner-occupant financing |
| Zoning statutes, lever statutes, fees, property tax, PA local ADU rules | - | - | linked | packages/law; validation/statute_register.json; assumptions/fees_pooled.json; model/src/localCosts.ts; assumptions/local_implementation/42.json | as before |

**Not sourced (4):**
- `pa_ucc_2009_edition`;
- `icc_irc_scope_text`;
- `gse_2_4_minimum_down_payment`;
- `construction_vs_permanent_loan_terms`.

Three things are partly sourced or missing for some years:
- the editions behind the 2004 and 2026 Pennsylvania entries;
- New Hampshire's earlier editions;
- the county loan-limit years outside 2015-2026 (FHFA) and 2024-2026 (FHA). The older FHFA files are .xls files that no permitted parser reads; HUD posts no earlier county files.

## Thresholds the model uses compared with the register

Wiring:
- **Shelved choice layer:** turbo/src/t1-inputs.ts records the rules in force at each origin: their ids, the unknown ones, and the rules bearing on 1, 2, 4, 12 and 30-unit options. They are written as `rules_at_origin`, as metadata only (no number reads them), by T1 (cli/turbo-t1.ts), T2 (cli/turbo-t2.ts, per run) and T3 and T3b (cli/turbo-t3.ts and turbo-t3b.ts, per origin and state in each draws file). A PA T1 or T2 rerun differs from the committed slice only by that key. The committed slices and T3 results were not regenerated.
- **Baseline back-test:** it reads no code, lending or accessibility rule, so there is nothing to wire.

| Where | Threshold | Agrees | Follow-up |
|---|---|---|---|
| T1 fourplex: no accessibility cost | Fair Housing Act at 4+ units | no | P6: accessibility at 4+; triplex and fourplex as separate options |
| TURBO-T1-RANGES P2.1: IBC at 3+ units, non-townhouse (stated, not applied) | PA residential-code scope | yes | P6: apply the step |
| T1: no townhouse option | townhouses of up to 3 stories under the residential code | no | P6.6: townhouse path |
| TURBO-T1-RANGES P2.2a: no sprinklers for single-family and duplex | PA R313.2 exclusion | yes | - |
| t1_owner_down_share 10% | FHA minimum 3.5% | no | P6.6: owner-occupant terms |
| T1: one construction spread for every product | 1-4 residential vs 5+ multifamily | no | P6.6: separate terms |
| T1: fourplex for rental investors only | FHA owner-occupied 1-4 units (3-4 must be self-sufficient) | no | P6.6: owner-occupant builder type |
| T1: elevator cost at 20+ units | model-code elevator rule | not sourced | P6: an allowed source, or keep as judgment |
| Single-stair lever: 4-story share reached in NH | RSA 155-A:2, XII | yes | - |
| Baseline back-test | none | - | - |

Production reads none of these thresholds, so no production number changed.

**Golden diff: none.** Golden runs in both modes match the committed goldens (fixtures 3 of 3, live 7 of 7). No model/, cli/run.ts, assumptions or production path changed.

## Change watching

Each source in the register carries a review cadence (`sources.<id>.review`): FHFA limits each late November, HUD limits each December, the CFR each April, Pennsylvania DLI pages quarterly, and New Hampshire after each session. A review means rerunning `python -m pipeline.rules_register fetch` and then `build`. The release archive keeps every version, so a change shows up as a new dated entry and a diff. The current-year test fails once a year's tables are missing.

## Done when

The spec's "done when" is met for the register and the lookup:
- every code, lending or accessibility threshold the model uses is listed against a dated, cited rule, or against a rule listed as not sourced;
- the rules in force at each origin are recorded with the choice layer's outputs;
- the annual items fail a test when the current year is missing.

Wiring the rules into the model's numbers waits for P6. The thresholds that differ are already P6 inputs under D-244: accessibility at 4 units, the townhouse path, the FHA 3.5% minimum, the financing classes and the owner-occupant 2-4 path. Today no production or back-test number reads a code, lending or accessibility threshold.
