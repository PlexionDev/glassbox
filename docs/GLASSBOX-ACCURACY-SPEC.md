# GLASSBOX-ACCURACY-SPEC.md
Make Glassbox as accurate as the data allows: count only lots that can really be built on, tell every result as a four-part story, and add a parcel-level pro forma where open parcel data exists. Works together with `BUILDER-ECONOMICS-REBUILD.md` and `GLASSBOX-DASHBOARD-SPEC.md`.

## Ground rules
1. **Freeze-3 stays the official, blind-tested record.** Everything here builds the clearly labelled next version, shown beside freeze-3.
2. **Private and local only (D-258).**
3. **Register before testing:** each new rule, data source, test and pass threshold is written down and approved by Paul before scoring. Results are reported whichever way they fall.
4. **Open data only,** through the source guard, licences recorded. Where a source's terms are restrictive (for example PA DEP sewer service areas are "not for commercial use or resale"), find an open alternative or mark the layer as unavailable; never use it quietly.
5. **Paul's separate parcel product stays separate.** Do not copy or import its code or data; build parcel tools fresh inside Glassbox from open sources.
6. **Every estimate carries an evidence label:** measured, estimated from proxy, judgment, or user-supplied.
7. **Results stay at county, district and place level on screen;** parcel detail is used inside the model and aggregated up.
8. **No invented numbers, no em dashes or en dashes in generated text.**
9. **Report format:** Bottom line / Decisions for Paul / Decided for you. Phases with "done when."

## Part A: the eligible-lot stack
Replace "every detached lot is eligible" with an explicit, visible chain of exclusions. Each step reports how many lots it removes, with its source and evidence label.

| Step | What it removes | Open data (to confirm through the source guard) |
| --- | --- | --- |
| 1. Policy reach | Lots in places, zones or population tiers the bill doesn't cover | Law package reach mapping; local zoning layers where open |
| 2. Private restrictions | Lots in HOAs or under deed restrictions that ban the new homes, unless the bill overrides them | American Housing Survey HOA-fee shares by metro and housing type; subdivision age and form as a proxy; county records flagging planned communities and condominiums where open; user-supplied data |
| 3. Physical fit | Lots too small, too narrow, or with too little open area for the housing type | County parcel and assessment data where open; building footprints (Overture or Microsoft, licence checked); setback and coverage rules |
| 4. Hazards | Floodplains, steep slopes, landslide-prone and undermined areas | FEMA flood maps; USGS 3DEP slope; state or local hazard layers where open |
| 5. Special review | Historic districts and similar extra-review areas (reduced odds, not excluded) | Local and state historic layers where open |
| 6. Existing use | Lots already multi-unit, nonresidential, or otherwise not candidates | Assessment use codes where open |
| 7. Infrastructure | Lots without sewer or water service, or with known capacity limits | Open service-area data where it exists; otherwise a proxy (for example density and age), labelled |
| 8. Protected land | Conservation easements and protected open space | Open easement and protected-area datasets, licence checked |

**Bill check for private restrictions:** the law package reads whether a bill overrides HOA and deed restrictions. If not, the result says so plainly as a loophole finding ("This bill does not override HOA bans, which exclude an estimated [N] lots").

**Done when:** the stack runs for every PA county with each step's count, source and label, and the dashboard funnel shows it as the breakdown from all lots to eligible lots.

## Part B: the four-part story (every result)
1. **Unlocked:** "[Policy] makes about [N] homes legally possible on [L] eligible lots," with the eligible-lot breakdown.
2. **Likely built, and how likely:** "Given costs, financing, who owns the lots and what past reforms produced, about [P50] are likely within five years ([P10] to [P90])," with probabilities by kind of lot from the builder layer once it passes its test.
3. **Hurdles and loopholes:** what blocks it in practice, drawn from the loophole finder (local ways to water it down, private restrictions not overridden) and the mapped hurdle list (financing line, code line, fees, utilities, approvals), each with its estimated effect where measurable.
4. **Options shown to increase likely homes:** each with estimated effect, cost and evidence strength; neutral wording, never "recommendations."
Numbers are inserted from runs; prose only connects verified results.
**Done when:** the story generates for every PA bill at state, county and district level, appears in the dashboard and in every output (district report, memo, research paper).

## Part C: hybrid parcel-level pro forma
**Approach:** parcel by parcel where open parcel and assessment data exist; lot-class estimates elsewhere, calibrated against the parcel results. Results always aggregate to county, district and state.
1. **Coverage audit first:** for each PA county, record whether open parcel and assessment data exist, under what terms, and what fields they include (lot size, land value, building value, use, year built). Report the counties usable for parcel-level work.
2. **Parcel pro forma** for usable counties: for each parcel and each legal option, physical fit (from Part A), cost, revenue (new-unit rents and prices), land basis by builder type, financing (residential at 1 to 4 units, commercial at 5+), code line effects, and teardown value (existing building value versus land value). Builder types and economics come from `BUILDER-ECONOMICS-REBUILD.md`.
3. **Choice per parcel:** each parcel counted once; the option chosen follows the builder layer's probabilities once validated, otherwise the neutral shared-lot rule.
4. **Calibrate the statewide model:** use parcel-level counties to estimate how lot classes behave, then apply those relationships to counties without open parcel data, with wider ranges and a label.
5. **Test:** register a test against observed permits by building size in parcel-level counties, using later years held out from fitting, and compare the parcel-level and lot-class approaches on the same held-out data. Adopt the hybrid only if it does better.

**Done when:** the coverage audit is reported, parcel-level runs work for at least the usable counties, and the registered comparison is scored once and reported.

## Part D: priority and polish
Accuracy work must not break what's already working. Order:
1. Part A (eligible-lot stack) and Part B (story), since they improve every result and the dashboard needs them.
2. `BUILDER-ECONOMICS-REBUILD.md` R1 to R5.
3. Part C (parcel pro forma), starting with the coverage audit.
Any phase that can't pass its registered test in time stays disclosed future work; freeze-3 remains the official record.

## First instruction
Write the registration for Part A (data sources per step with licences, the proxy methods for HOA and infrastructure, and how each step will be tested) and the Part C coverage audit plan. Report to Paul before changing any code.
