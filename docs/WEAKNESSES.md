# Weaknesses — known gaps in Glassbox's accuracy (fix list)
Each item: what is wrong today, the likely objection, severity, the fix, and when it counts as fixed. These are product defects, not nice-to-haves.

---

## W1. Our assumptions rest on a handful of hand-picked studies, not the whole evidence base — CRITICAL
**Today:** key parameters (ADU and missing-middle uptake, supply elasticities, parking response, fee pass-through, demand absorption, required returns) cite one or a few sources found along the way.
**Likely objection:** "Why this study and not the ten others? Your range ignores most of the literature." Selective citation undermines confidence in every range.
**Fix:** a structured evidence base. For every key parameter, systematically collect every credible published estimate (estimate, uncertainty, sample, place, year, method), combine them in a documented meta-analysis, and set the range from it. Show where Glassbox deviates from the literature and why.
**Fixed when:** every key parameter's range is traceable to a meta-analysis table; a "literature vs Glassbox" view exists in the documentation; deviations are justified in DECISIONS.

## W2. Our ground truth is coarse and blind to whole categories of homes — CRITICAL
**Today:** outcomes are scored mainly on Census permit counts, which miss conversions, junior ADUs and units created inside existing buildings, and don't separate ADUs. Los Angeles showed how badly this can distort a result.
**Likely objection:** "You can't validate an ADU or conversion policy with data that can't see ADUs or conversions."
**Fix:** add openly licensed city building-permit portals as a second, detailed truth source (permit type, ADU, conversion, units), used for calibration and retrocasts wherever available.
**Fixed when:** at least the retrocast cities and the largest cities in each demo state have permit-level truth data; every ADU/conversion score uses it where it exists.
**Status (2026-10-17, D-107, E-076): partly fixed.** Permit-level truth with an open licence is wired for Minneapolis, Austin, San Francisco (inside the California ADU case) and Pittsburgh, plus Houston's city summary (data-catalog/city-permits.md). Every new ADU or conversion-sensitive city case must be scored on it where it exists (the pre-registration refuses otherwise). Still open: Los Angeles and Portland publish no licence (pending terms), Philadelphia's licence reserves the City's rights (pending terms), and neither Manchester nor Nashua publishes a usable source.

## W3. We never compare ourselves with anyone else's forecast — HIGH
**Today:** Glassbox is benchmarked only against simple statistical rules, not against published projections.
**Likely objection:** "Your state's housing needs assessment says X; Terner says Y; you say Z. Why should I believe you?"
**Fix:** an external benchmark panel placing Glassbox beside published projections (state housing needs assessments, Terner simulator outputs, Up for Growth, PA's Housing Action Plan figures) wherever citing them is permitted, with differences explained.
**Fixed when:** every demo-state headline has a benchmark comparison and a one-line explanation of any gap.

## W4. We assume towns implement state laws; we don't check — HIGH
**Today:** uptake is a statewide parameter. Whether a town adopted, slow-walked, or undercut a reform (fees, design rules, permit delays) isn't recorded.
**Likely objection:** "Half these towns never implemented the law. Your forecast treats them as if they did."
**Fix:** a local implementation tracker: for each relevant reform, record whether and when each municipality adopted it and the local fees, rules and permit timelines that apply (from sources whose terms allow use). Feed it into uptake town by town. Start with Pennsylvania.
**Fixed when:** Pennsylvania municipalities carry an implementation status used by the model; the retrocast cities' local adoption dates are verified.
**Status (2026-10-17, D-109, E-077):** first version in place — 73 Pennsylvania municipalities (23.7% of single-family detached homes) carry an ADU status used by the model (known for 37, 14.2% of homes; the rest keeps the county default with a wider range — that range, a judgment, gives most of the 13% reduction in the PA ADU result); retrocast adoption dates verified (validation/local_implementation/retrocast_adoption_dates.json). Open: 36 tracked towns unknown (codes only on commercial hosts), duplex status not yet used.

## W5. Our builder and lender assumptions are mostly judgment — HIGH
**Today:** required returns, risk premiums, construction timelines and several cost splits rest on one expert's input and secondary sources.
**Likely objection:** "Where does your 'required return' actually come from?"
**Fix:** a structured expert-elicitation survey of builders and lenders (required returns, costs, timelines, financing terms), with methodology and anonymized aggregate results published; combined with the evidence base (W1).
**Fixed when:** at least 15–20 responses are in, aggregated, and used to set or check the relevant ranges.

## W6. We say nothing about whether homes get cheaper — HIGH
**Today:** Glassbox estimates homes permitted, not effects on rents or prices.
**Likely objection:** "Legislators care about affordability. Does this bill lower rents or not?"
**Fix:** a cautious price-and-rent module using public data (HUD rents, ACS rents, FHFA prices) and literature-based supply-to-rent effects (from W1), clearly labeled as indirect and with wide ranges.
**Fixed when:** every scenario shows a labeled, ranged rent/price effect with its evidence grade, or an explicit "not estimated" where evidence is too thin.
**Status (2026-10-17, D-117, E-081): first version in place.** Every run has a `rent_price_effects` block. For each scenario, county and the state it gives P10/P50/P90 rent and value changes, labelled "indirect, literature-based; not a measured effect" and graded limited, from K12 elasticity ranges. The ADU benchmark is "not estimated". The block is reporting only: every existing golden output is byte-identical. Open: the elasticities are not Pennsylvania- or New Hampshire-specific; no local (district or neighbourhood) effects; optional lever scenarios are not covered.

## W7. No outside expert has checked our work — HIGH
**Today:** all review is internal (our own reviewers and red-team agents).
**Likely objection:** "Has anyone independent replicated this?"
**Fix:** method review in mentor office hours, plus one outside economist attempting to replicate a published result from the repo before submission.
**Fixed when:** a mentor review is documented and at least one independent replication attempt is recorded (successful or not, with what was learned).

## W8. We can't independently verify that permitted homes were actually built — MEDIUM (stretch)
**Today:** permits are treated as homes; there's no check on completions or unpermitted units.
**Likely objection:** "Permits aren't homes. How many were built?"
**Fix:** compare building footprints across years using public-domain aerial imagery for a few test areas, plus completion data where available, to estimate permit-to-completion rates.
**Fixed when:** a documented check exists for at least one test area per demo state, with the permit-to-completion rate used in reporting.

---

## W9. The lot-split mechanism runs far high against the Houston literature benchmark — PARTLY FIXED (found 2026-10-17; E-093, D-129)
**Today:** In the blind literature benchmark T5 (docs/LITERATURE-BENCHMARKS.md Part 4; D-115), Glassbox's lot-size scenario gives 2,905 homes on split lots in Houston for 2014–2020 (80% range 1,087–6,620). The published count is 182 townhouse units beyond the Inner Loop for 2007–2020, so Glassbox is about 16 times higher, and every p10 is above that count. The same run fitted Houston's total single-family permits (D-098), so the miss is in the split-lot mechanism, not the total. Differences in method (completions against permits; small-lot homes on vacant land left out of the paper's count) may explain part of the gap, but not a factor of 16.
**Judge's attack:** "Your lot-size lever overstates what Houston's own reform produced by an order of magnitude."
**Fix:** after every literature benchmark is scored (no re-tuning before then), a registered experiment on the lot-split share and its ramp, with Houston becoming a tuning case for that mechanism. Until then the lot-size results (lever 2, E-079) carry this miss in their limits.
**Fixed when:** the split-lot mechanism falls within a documented band of the Houston benchmark, or the remaining gap is explained by a measured difference in method.
**Status (2026-10-17, E-093 / D-129):** diagnosed first (validation/experiments/e093/diagnosis.json): the miss was the split rate (×30), not the eligible lots (×0.96) or the counting differences (which widen the gap, ×1.57). The general split rate and homes per split now come from the paper's citywide split counts (1.35 homes per 1,000 unprotected single-family parcels a year; 3.85 homes per split); E-071's old rate had counted all small-lot building as splits. T5 (now a tuning case, informed E-093) falls from 15.9× to 3.6× (net of demolitions and substitution 378, 80% range 147–808, contains the paper's 182). Out-of-sample, the mechanism passes a pre-registered check against California SB 9's first-year lot splits (observed 0.074 per 1,000 lots a year inside 0.016–0.095; the old range was 3.4× high). Lever 2 falls about fivefold (PA ks_sb418 8,353 → 1,723). **Remaining:** a measured 3.6× on the gross count, because the rate is a citywide average and Houston's periphery split at about a seventh of it (land value relative to the house); a land-value / market-strength factor would close it and is deferred (D-098 amendment). Disclosed in lever 2's limits. The new rate's denominator (all unprotected parcels over 14 years) is broader than the model's eligible lots, so on a consistent basis it would be about 1.8–3.3 and T5 about 5–8× (review; a follow-up experiment would be needed).
**Follow-up (2026-10-17, E-095 / D-131):** the rate is restated on the model's own eligible-lot denominator (deed-restricted parcels removed, years of eligibility only): mean 3.11, range 1.75–3.85 from citywide years, with no input from T5. The SB 9 check still passes (observed 0.074 inside 0.054–0.194). T5 moves away from the benchmark, as expected and not offset: 1,647 (912–2,727) gross, about 9× (like-for-like 14×). Lever 2 roughly doubles from E-093 (PA ks_sb418 3,374). **Remaining:** the land-value gradient (Houston's periphery split at about a fifteenth to a twentieth of the citywide mean per eligible lot-year); the deferred market-strength factor would carry it, and moving it before the freeze is Paul's decision.
**Value-based splits (2026-10-17, E-096 / D-132; Paul's ruling):** splits now go through the pencil test (value of the new homes vs buying, demolishing, re-platting and building) against Houston's citywide market. Out of sample, California SB 9 activity is consistent with it across counties (Spearman 0.60 with the mechanism, 90% 0.41–0.76; pre-registered check passed), but weakly: the pass rests mostly on which counties tag SB 9 at all, and with E-096's factors the E-093 first-year level check in California is now about 3.7 times high (non-gating; D-132 review disclosures). T5 (in-sample): 1,647 → 1,203, about 6.6× (the beyond-Loop factor is 0.77, from values 0.87 of the city's). PA ks_sb418 3,374 → 2,964, shifted toward the Philadelphia suburbs; NH 373 → 485. **Remaining:** most of Houston's within-city gradient follows distance to downtown, not values; W9 stays partly fixed with the 6.6× miss disclosed.
**E-098 / D-134 (2026-10-17):** a cap at Houston's inner-Loop ratio (2.0–3.7), a split-home build cost and the Northeast BPS share remove E-096's defects, but the gating SB 9 first-year check FAILS (California about 3.2× the observed applications). E-098 is not adopted; whether to keep E-096+E-098 (to Paul) or revert to E-095 behaviour is pending. PA ks_sb418 would be 2,282, NH 381; T5 unchanged at 6.6×.

Also from the same scoring: T9 (Saiz elasticities) is uninformative by construction. The rank correlation is 0.12 (90% interval −0.05 to 0.28), a FLAG under its rule, because the model's metro responses barely differ; a non-circular check is listed for later.

## Order of attack
1. W1 evidence base (it feeds W5 and W6)
2. W2 detailed truth data
3. W3 external benchmarks
4. W4 local implementation tracker (Pennsylvania first)
5. W5 expert elicitation (survey drafted for Paul to send)
6. W6 price and rent module
7. W7 outside review and replication
8. W8 completion check (stretch)

All fixes go through the normal experiment and review process, respect data licenses and sealing, and are added to the freeze criteria where they change the model.
