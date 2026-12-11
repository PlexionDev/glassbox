# Economist review: what was fixed (documents lane)

The review is in docs/reviews/economist-review.md. Every fix below is wording or presentation only: no model value, input or run changed. Figures come from generated files (anchored and checked by the number check) unless the row says otherwise.

## Paul's rulings on the review (2026-12-10, relayed by the coordinator)

1. **Parking and fee lean.** Paul replaced the earlier "parking and fee effects are understated" statement everywhere with exactly: "Parking and fee effects could run high or low. Higher parking costs would make the effects larger; fee savings that partly go into land prices would make them smaller. Net direction uncertain." This supersedes the review's advice to keep the understated statement word for word (finding 2) and settles finding 7.
2. **Parking cost per space.** A document correction, not a model change: $10,000 is the peak (most likely value) of a skewed triangular range, and $20,583 is the median of the draws, which the result reflects. Paul's wording: "most likely value $10,000 (the peak of its range); because the range runs up toward structured-parking costs, the middle of its draws is $20,583, and that is what the parking result reflects." Not re-centred (Paul, 2026-10-22); limit 55's bias note kept.
3. **Fee benchmark.** The contest's $50,000 to $25,000 benchmark stays the lead result. Beside every fee benchmark result: a pointer to the documented-fee companion and the statement that Pennsylvania's documented fees run about $6,000 to $13,000 per home, with its source. This supersedes the review's finding 8 (do not demote the $50,000 result).
4. **No single confidence label.** Paul: "who in their right mind would trust anything that said low confidence? especially when thats all ours says" and "Yes, replace it". The "low / medium / high confidence" label is removed; each result shows three plain facts. Range: likely between X and Y, a 4 in 5 chance. Data: what it is built on, for example county parcel data or statewide averages. Track record: back-tested against permit history for the baseline; for reforms, whether this kind of reform has been tested against a past one. The specific "likely high" warnings stay.
5. Everything else in the review approved.

## Where ruling 1 was applied

| Place | Change |
| --- | --- |
| Policy Scenario Comparison, parking and fee rows | "Inherits the baseline's bias: likely understated" replaced by "net direction uncertain (note below)" |
| Policy Scenario Comparison, note on the parking and fee results | Opens with Paul's sentence; the baseline's errors are still disclosed with both bias figures (expansion and full cycle) |
| Every generated brief that carries the note (pipeline/briefs.py, understatement_note) | Opens with Paul's sentence |
| Overview, headline table (parking and fee rows) | "Likely understated, see note" replaced by "Net direction uncertain, see note" |
| Overview, note on the parking and fee results | Opens with Paul's sentence; "likely understated" removed |
| Overview, limits table row 1 (limit 23) | "Parking and fee increments inherit the low lean" replaced by Paul's sentence |
| Model and Assumptions, limit 23 | "likely understated by a similar share" replaced by Paul's sentence |
| Model and Assumptions, limit 88 | Parking's "under" now names the one input it covers; the net direction points to limit 23 |
| External benchmarks (pipeline/external_benchmarks.py, validation/external_benchmarks.json, docs/EXTERNAL-BENCHMARKS.md) | Six parking and fee rows: Paul's sentence replaces "likely understated by a similar share" |
| App: app/display_rules.json and the five state answer bundles (parking mechanism note) | "Parking and fee results inherit the baseline's lean" replaced by Paul's sentence |
| docs/TURBO-T0-DESIGN.md | Same replacement |

Not changed, and why: "interim, likely understated" in the lenses package is a lens label about interim money and builder inputs, not the parking and fee lean. levers/impact_fees.yaml and levers/parking_minimums.yaml carry "inherits the baseline's low bias" in their disclosure lists; levers/ is a model input folder, so the lane left them for the lead. No hit was inside app/src/components/hero/.

## Where ruling 4 was applied (this lane: the two submission documents)

| Place | Change |
| --- | --- |
| Policy Scenario Comparison, ranking table | The "Confidence" column and its "Low (...)" labels are replaced by "Data and track record": Data from a per-benchmark description; Track record from the committed past-reform checks (validation/humming.json criterion 5, read through app/display_rules.json's mechanism map). The range stays in its own columns, introduced as "likely between the two figures, a four in five chance" (the comparison's number check allows no typed digits, so it is in words) |
| Policy Scenario Comparison, after the table | "Confidence: the lowest of the range-width, data and past-reform grades" removed; "Not graded" removed |
| Policy Scenario Comparison, missing-middle row | The held alternative estimate moved to the full-width paragraph below the table, so the row fits its page |
| Overview, "How to read a number" | States the three facts and that no single confidence label is used |
| Overview, accuracy table (zoning share) | "labelled low confidence" replaced by "shown with its data source: borrowed from similar places" |

The app, the other generators (state and bill briefs still call the old label function in pipeline/briefs.py) and Model and Assumptions' label section belong to the labels lane.

## Findings and fixes

| # | Finding (short) | Fix |
| --- | --- | --- |
| 1 | Comparison's transit-oriented definition named frequent-bus stops the model does not use | Definition says rail stations only, and that bus corridors in Philadelphia and Pittsburgh read low |
| 2 | Parking and fee note garbled: reasons read as about the lot-based increments | Note rewritten: Paul's sentence first, then the baseline's errors, then the reasons naming the parking and fee results; the lot-based sentence last |
| 3 | Headline led with transit-oriented as largest without caveat; limit 59 and limit 88 leaned opposite ways | Comparison headline leads with the robust finding; transit-oriented carries "the least support: no back-test, a rate borrowed from Auckland, and the one direct US test found no effect"; limits 59 and 88 state one lean: net lean unknown. Overview headline row carries the same caveat |
| 4 | ADU row silent on the locked set result | "Likely high" with the locked set ratio (validation/final_accuracy.json, observed over estimated) in the comparison and the overview headline table |
| 5 | "One in five outside" read as calibrated for reform ranges | Comparison and overview: the four-in-five figure is for the baseline's back-tests; reform ranges are not checked against outcomes and are likely too narrow |
| 6 | Bias quoted for the median county only | Suburban and urban figures for expansions and the full cycle, and the statement that the near-zero full-cycle figure is two opposite errors cancelling, with the log figures beside the percentage (comparison, overview, limit 23) |
| 7 | One-sided parking and fee lean | Settled by Paul's ruling 1 |
| 8 | Fee benchmark far above documented Pennsylvania fees | Settled by Paul's ruling 3: $50,000 result first; beside it the documented-fee companion and the documented range, from validation/fee_levels.json (built by pipeline/fee_levels.py from assumptions/fees_pooled.json, level_prior for Pennsylvania). The generated range rounds to $5,800 to $13,000 at two significant figures, so the documents print $5,800, not $6,000 |
| 9 | ADU bill figures count conversions not in permit counts | Detached-only range beside HB 2186 and SB 1346 in the comparison and overview 4.5, with the note that conversions and junior ADUs are not in Census permit counts |
| 10 | "Homes likely built" for a permit count | "Likely permitted" in the overview, Model and Assumptions, Disclosures, Weaknesses, the app's workspace panels (app/src/components/workspace/), report generator (app/lib/outputs/generate.ts), funnel and provenance labels, and the output samples. None inside app/src/components/hero/ |
| 11 | Two limits numbered 100 | The model version 6 ledger limit is renumbered 105 (104 is the Montana lane's). The bust-year widening removal and its disclosure arrive with the version 6 merge; checked after the rebase |
| 12 | "Sensitivity: blind tests show these estimates" | Starts "Missing middle and HB 2185." and says "fresh and held-out tests" in the comparison and overview |
| 13 | Scorecard grouped Spokane with blind cases | Scorecard text adds "(Spokane a tuning case: its earlier figures informed a production setting before it was sealed)" |
| 14 | Overview figures printed to the unit | Overview headline table and 4.5 bill table round to two significant figures, as the comparison does; exact values stay in the run files |
| 15 | Definitions: by right, detached only, parking and lot size | Missing middle "by right"; ADU "semi-detached not counted, so it leans low"; missing middle's parking and smallest-lot clause pointing to limit 13 |
| 16 | Uptake anchors observed in particular market cycles | One sentence in overview 4.3, pointing to limit 32 |

## Judging panel follow-up (same lane, same day)

| Item | Fix | Where |
| ---- | --- | ----- |
| 1. Comparison not plain | Run identifiers moved to the Overview; plain-language pass with a check that fails if a replaced phrase is missing | pipeline/briefs.py (psc_plain, PSC_LABEL_PLAIN) |
| 2. Transit definition and table disagree | Both say rail stations only (no bus stops) | pipeline/briefs.py; Overview section 1 and 4.4 |
| 3. Levers called live | Overview says results come from precomputed runs; the browser does not rerun the model | Overview 4.8 |
| 4. Template prompts in the Model and Assumptions document | Removed; pointers to the Overview sections instead | docs/MODEL_AND_ASSUMPTIONS.md |
| 5. App text | Neutral judgment wording; no "widened by and"; publisher and licence for the two replaced sources; no developer file in the equation; commands and record paths behind closed toggles; no double negative in the bill watch line | app/scripts/build-provenance.ts, app/scripts/build-bundles.ts, bundles, ChamberView.tsx, ShowMath.tsx, app/lib/billWatch.ts, bills/watch.py |
| 6. Bill status | All four Pennsylvania bills did not pass; the 2025-2026 session ended on November 30, 2026 (official record read 2026-12-01) | bills/rules, bills/definitions, app/public/bundles/pa/bills.json, Comparison, Overview |
| 7. Plan after the contest | Short paragraph of what is in place, nothing promised beyond it | Overview section 9 |
| 8. Oklahoma card quotes PA and NH figures | Labelled on every state other than Pennsylvania and New Hampshire | app/scripts/build-bundles.ts; in, ks, ok answers.json |
| Fee-response figure printed three ways | Waiting for the labels lane's answer | not changed here |

## Paul's rulings after the judging panel (2026-12-10)

| Ruling | Applied | Where |
| ------ | ------- | ----- |
| 1. Four results leave the headline and every ranking, label first | Missing middle, fees, parking and transit in an unranked table, Paul's label before the number; the app bundles carry the label as `read_first` on each choice | Comparison, Overview headline section, README, app/public/bundles/*/answers.json, app/scripts/build-bundles.ts |
| 2. The ADU bills lead, "likely high", about 0.69 inside the registered band | Read from validation/final_accuracy.json /adu_uptake (committed, published); never from sealed files | Comparison opening, Overview headline table, README, bundles (`read_first`) |
| 3. Parking cost fixed at the source | Waiting for the version 6 lane's figure; wording unchanged until then | not changed here |
| 4. Transit never ranked largest | No ranking of effects remains in either document | Comparison, Overview |
| 5. Dead bills, exact words, status as data | "died at the end of the 2025 to 2026 session; analyzed as a proposal"; field `status.outcome` (bills/rules, bills/definitions) and `bill_status.<bill>.outcome` (app/public/bundles/pa/bills.json) | bills, Comparison, Overview, M&A, README, bill briefs, memos, bundle text |
