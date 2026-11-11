# Changelog — glassbox-lenses (packages/lenses)

The lenses package has its own version, independent of the forecasting model and the law package (LENSES-MOTOR-BUILD.md §4).

## 0.6.0 (2026-11-11): the freeze-5 lens bundle (F5-FUNNEL-PLAN.md section 3; lane L)

No threshold, line, parameter or band of the register changed (lenses-thresholds-v1).

- **Checks, written before any result (tests/f5.test.ts):**
  - L1: the bundle recomputes identically from the same stored runs (`f5-bundle --check`, and the test when outputs/levers holds the runs).
  - L2: no lens green with a red check; Money never green with a used debt coverage below 1; Builder never green with a used margin below 0; on the fallback basis neither figure is used.
  - L3: every area of the funnel index has a file; every state, county and district file holds every policy and setting of the index, every municipal file each bill at its official setting; five lenses per result, each colored or "limited" with its named basis; no shipped lens file holds "interim", "uncolored" or "not assessed" (nor another screen-banned phrase, a dash, a banned word or a decision code).
  - L4: every figure is anchored: its source names the file and JSON Pointers it was read from, every pointer resolves, and the anchor gives the figure.
- **Fallback for Money and Builder (plan 3.4, coordinator ruling: the Pencils test did not pass):** `reviewLenses(..., { moneyBuilder: "fallback" })` colors the two lenses only from `money.buyer_affordability`, `money.subsidy_layers` (context, no color in the register), `builder.value_gap` and `builder.capacity`, basis "limited: does not test whether the building pays"; the layer checks are listed as not used, with the reason. The default stays the interim basis, so the published state documents are unchanged.
- **`market.five_year_balance`:** shown as not used with its named basis and reason; the Market lens reads "limited". A stock-plus-flow rebuild (plan 3.3 item 5) needs a sanity rule registered on counties none of whose outcomes was read: the 92 counties held out of the diagnosis are the counties the registered rule was run on (their outcomes were read), and the diagnosis read every other development county by rental vacancy decile, so no such county remains; the rebuild was not made.
- **Coordinator rulings (2026-11-11), in the bundle only:** on the fallback basis Money and Builder read "limited" and never take a color (their checks keep theirs); every rolled-up check at state and district level states in its band the share of homes behind each color and the color rule. The package's own review is unchanged.
- **Independent review (2026-11-11), in the bundle only:** no-bottleneck sentences name every limited Rules, Money or Builder lens and their checks that read as a barrier; the area reach check has its own words, band and funnel source and says why it differs from the statewide reading; municipalities the bill does not reach show "does not apply" for Site, Market, Money and Builder; exact anchors everywhere and L4 recomputes every figure, share and mixed marker; whole percents by largest remainder; plain words for flags and values below zero; law outputs committed in validation/lenses/law/; `tools/lever-runs.ts` (make lenses-runs, make lenses-release-check) rebuilds the 29 stored runs and checks their SHA-256. The five-year balance rebuild was not registered (see D-397).
- **`src/f5.ts`, `f5-bundle`:** lenses/index.json and one file per area for every policy and stored setting (see the module header).

## 0.5.0 addendum — 2026-10-21 (D-256)

- Citation wording only; no threshold or value changed: `lender_spread` (2.0, judgment) now cites, for scale, the model's mortgage spread re-derived from FHFA's National Mortgage Database (2.0 points; D-256). The D-250 note below that no allowed second source was found for it is superseded.

## 0.5.0 addendum — 2026-10-21 (D-250)

- Citation wording only; no threshold, value or color changed:
  - Freddie Mac figures are stated in our own words, not quoted, and are no longer fetched by script (the script check on its multifamily page was removed).
  - Debt coverage green 1.25 now cites 12 CFR 43.17 (same value); loan-to-value red 80% and `max_ltv` cite 12 CFR Part 34, Subpart D, Appendix A (same value), with the 85% improved-property limit and the 65% retention-rule limit recorded as differences.
  - `lender_spread`: no allowed second source found.

## 0.5.0 — 2026-10-21 (D-246)

- The five-year market balance is assessed again with option D, following Paul's ruling:
  - The flow balance less the headship gap. The gap is the households a county would have at national householder rates by age, floored at zero.
  - The range runs from the flow's P10 less the gap at Census 2000 national rates, to its P90 less the gap at current ACS 2020–2024 national rates. It is colored by P10 and P90 against zero.
- A, the vacancy gap, is a new uncolored cross-check (`market.vacancy_gap`).
- The stock measures are published in `validation/lenses/market_stock.json` (`tools/market-stock.ts`, `schemas/market-stock.schema.json`).
- D's known biases are disclosed in the register and in the full brief: suppressed national rates; multigenerational and immigrant households; students; military areas.
- The sanity rule was registered and pushed before computing (`validation/lenses/market_sanity_rule.json`). California no longer counts as independent evidence.
- The rule was run once and failed: 26 of 92 counties (28%) showed shortage, against a bar of 50%. The rule is spent.
- Under Paul's standing rule for failed checks, the five-year balance is "not assessed": uncolored, in no tally, never a bottleneck. Its coloring sign-off is removed.
- The D range and the vacancy gap stay in the full brief as an uncolored diagnostic (`market_diagnostic`), with the bias disclosure.

## 0.4.0 — 2026-10-21 (D-244)

- Paul approved the three lens rules (D-244). They are recorded in the register under `lens_rules` and printed in docs/LENSES-THRESHOLDS.md.
  - Lever mapping: `changes.json` is "approved (D-244)", and the briefs call it the project mapping.
  - Most severe red lens: the one covering the largest share of homes.
  - Fragility: a lens color is fragile when it changes anywhere within the approved ranges.
- The debt-coverage lines' range is 1.15–1.25, as approved.
- `fragility()` moves each line and parameter to the ends of its range. Each fragile lens gets "(fragile)" in the strips (package, briefs, app). The full brief and the published `fragile_on` list the lines that change it. The validation report counts fragile lenses.
- Fix: the full brief's lists of unassessed checks and fragile lines rendered empty (`join_groups`). A Python test checks them.
- docs/LENSES-MARKET-BALANCE-OPTIONS.md proposes stock-based replacements for the five-year balance. Nothing is wired in; the check stays not assessed.

## 0.3.0 — 2026-10-21 (V4 onward)

- V4: bottleneck and "what would change it" (`src/bottleneck.ts`, `changes.json`).
  - Every result names its bottleneck: the earliest red lens, or the most severe when several are red (the largest share of homes behind a red check; ties to the earlier lens). When no lens is red, the result says so.
  - The options are the lever-library entries whose mechanisms address the bottleneck lens. They are listed by name and never ranked. Each carries its effect from a paired run already published (state, county or district homes, with the pointer read), or "no paired run".
  - The lens-to-mechanism mapping is proposed and awaits Paul.
- V5: public impact summary (`src/impact.ts`) on every state-level result.
  - It covers homes added against current law, districts reached and where the most homes go, public cost per added home where the run publishes public money, and the run's own limits.
  - "Who benefits" is left empty until Paul rules on its wording.
  - Every number carries its run and pointer and is re-read by the number validator in `compute`.
- V6: briefs and app integration.
  - `compute --publish` / `make lenses-publish` writes `docs/generated/runs/<abbr>_lenses.json`, and the freeze regeneration remakes it.
  - Briefs: a strip line in every one-page brief (HB 2185: bottleneck lens only, for its one-page limit), and a "Five Lenses: feasibility review" section in every full brief. The brief number check gains one quote field, `band` (the register's band text, quoted verbatim).
  - App: the strip and bottleneck line under each choice's confidence line.
  - R14 and R16 pass on the 33 printed PDFs.
- V7: validation (`src/validate.ts`, `validate` command, `make lenses-validate`, `docs/LENSES-VALIDATION.md`).
  - Consistency: flags recompute identically, and no lens is green with a red check. The report counts green Money or Builder lenses whose interim figure says the project does not cover its loan or hurdle, which ruling 1 allows.
  - Sanity cases (tuning cases, not blind): Portland missing middle agrees; California ADUs differs (2 of 5 lenses green); value-gap counties agree by construction.
  - Threshold sensitivity across every documented range. No fragility cut-off is set; that awaits Paul.
  - Usability material is ready for Paul's check.
- V8 (machinery): `all-states` and `make lenses-all-states` give the five benchmark reforms for every state and DC, at state level, with coverage per lens. No-inspection states are withheld before their path is formed. V8 is complete only after masking is lifted.
- Review fixes (code-reviewer pass):
  - The strips in the briefs and the app keep "(interim)" or "(limited)" beside a lens that is not on full basis.
  - The full brief says the lens-to-lever mapping is proposed and awaits review (`options_review`).
  - The band text is published as `lens_band`, so the brief check's quote exemption cannot cover another source's field.
  - A lever choice in the app finds its lever result.
  - The circular value-gap sanity case is reported as "by construction", not as agreement.
  - Briefs for a state with no lens document render without the lens results.
  - Effects not found publish no pointer.
- Fixes (coordinator, after review):
  - The parking check reads each scenario's own parking rule (`parking_rule` in results.json): the ADU and parking benchmarks require no parking. Other blocks read current law.
  - Interim inputs are shown uncolored, under the approved rule. While Money and Builder are on interim basis, none of their checks is colored and none counts in a red, green or mixed tally, so neither lens is ever green or red.
  - The Portland sanity case therefore cannot show Money or Builder red; it now differs.
  - "Who benefits", and public cost where no public money is published (a fee cut included), read "not estimated in this version".
- Paul's ruling (2026-10-21): `market.five_year_balance` is not assessed. The model's flow balance ignores the existing shortage, so a tight market with slow household growth reads as a surplus (California). It is uncolored, in no tally and never a bottleneck, until Paul chooses a stock-based measure.
  - Sanity cases now report pass, fail or not assessed per lens. California passes (Rules, Site and Market green; Money and Builder not assessed). Portland and the value-gap counties are not assessed (Money and Builder on interim basis).
- V9: not built. The developer-choice layer is shelved (T3 and T3b failed), so Money and Builder stay on interim basis.

## 0.2.0 — 2026-10-20 (D-237 amendment)

- Paul's threshold ruling (2026-10-20) applied:
  1. interim debt coverage, loan to value and builder margin are shown as "interim, likely understated", with their value and no color;
  2. equity share 25% (10–30%);
  3. the roll-up adds a "mixed" marker when red counties hold 10% or more of the homes;
  4. debt coverage, loan to value and maximum loan cite Freddie Mac's Optigo Conventional Forwards snapshot and HUD Mortgagee Letter 2025-03, both checked on the publisher's page through the source guard (pipeline/citation_check.py, validation/citation_checks.json). Fannie Mae's pages are not used, because its terms bar programmatic and AI use;
  5. thin comps and the single-family comparison are required from the turbocharger before the next freeze.
  Approved values carry "signed off" (a reviewer's approval of judgment values, not expert confirmation).
- Re-review notes:
  - `published_in` now claims only both state extracts;
  - a masked state code anywhere in a run file marks it masked before parsing;
  - whole law-package output files (from the law CLI on its fixtures) are validated.
- V3: `src/lenses.ts` and `node packages/lenses/src/cli.ts compute` give all five lenses for every block in `results.json`:
  - PA: 6 benchmark scenarios, 3 bills and 6 levers;
  - NH: 5 benchmark scenarios;
  - each for the state, every county and every district, from the published full runs and law outputs.
  Money and Builder are on interim basis. Tests freeze the documents read and check that the run files are unchanged.
- Review fixes:
  - District roll-ups are weighted by the homes the block adds in each county part, and unreached districts have no input.
  - The "mixed" marker is set whenever red counties hold 10% or more of the homes, and a tie goes to the worse color.
  - Partly open loopholes count toward homes at stake, and office conversion uses its p50.
  - When the long-range block does not cover a result, the result says so and its Market basis is limited.
  - Masked states get pass/fail only through compute.
  - Fannie Mae's pages are no longer fetched, and the Freddie Mac patterns are value-only.
- Paul's DSCR ruling (2026-10-20):
  - red below 1.15 (HUD ML 2025-03, the most lenient published minimum found);
  - yellow 1.15–1.25;
  - green at 1.25 or above (Freddie Mac);
  - graded sourced.
- Masked states: compute reads nothing and computes no lens. They show "withheld until the no-inspection rule lifts (D-157)" until the fresh cases are scored and Paul lifts the masking.

## 0.1.0 — 2026-10-20 (D-237)

- V1 skeleton and contracts. The package reads only published outputs, through its own schemas in `schemas/`:
  - the model's run files (`run-file.schema.json`);
  - the law package's reach, loophole and durability outputs (`law-reach`, `law-loopholes`, `law-durability`).
  `src/inputs.ts` validates and hashes each one and writes an input record (`lens-inputs.schema.json`) with each lens's basis:
  - Rules is "limited" when the state has no law-package output;
  - Money and Builder are on "interim basis" until the developer-choice layer (turbocharger) is adopted;
  - masked states (D-157) carry no values, and every lens shows pass/fail only.
- Contract tests:
  - the package has no imports outside itself;
  - the model, app and law package never import or name it;
  - the published run extracts, fixture runs and durability comparison all match the schemas;
  - the masked-state list matches `validation/no_inspection.json`;
  - the model's fixture goldens are byte-identical with the package present or absent (`tests/golden.test.ts`).
- V2 threshold register (`thresholds.yaml`). It covers 29 checks across the five lenses, plus the parameters and the roll-up rule. Each check has:
  - a formula over named published fields, checked against the schemas;
  - green / yellow / red thresholds;
  - a source and its verification;
  - an evidence grade;
  - a plausible range.
  Builder and lender thresholds set by judgment are marked "proposed, awaiting Paul". `docs/LENSES-THRESHOLDS.md` is generated from the register. No lens is computed yet (V3).
- The package's own rules (`tools/rules.ts`): banned words, emails, neutrality, and a check that the register is complete and its readable copy is current.
- Review fixes:
  - the reach schema accepts uncertain rows, and the law package's committed goldens are validated in a test that is never skipped;
  - a law output must be for the run's state;
  - the YAML reader refuses YAML 1.1-ambiguous scalars;
  - each check records `published_in`, verified against a fresh fixture run and the committed extracts;
  - re-pointed checks: five-year balance, reach and parking (split in two);
  - approval time and the single-family comparison are not assessed until the turbocharger;
  - ties to the model's assumptions and to `max_ltv` are tested;
  - the masked record shape is enforced in the schema;
  - the readable register has a "What it means" column and shows shares as percentages.
