# GLASSBOX-DASHBOARD-SPEC.md
Functional spec for the Glassbox dashboard. It defines what the dashboard does and shows. Visual design (layout styling, colors, type) comes later from ChatGPT through a replaceable theme layer; build function first with a plain placeholder theme.

**The vision in one paragraph:** one live workspace, open from the first second, that a staffer, advocate, analyst or economist can steer. It opens on a state's real housing data: a zoomable timeline of history and the current path if nothing changes. Users move policy levers and watch a "your policy" line split from the current path, with the data behind it visible. Clicking the map or choosing a district, county or city scopes everything to that place. Users can generate a district report, a briefing memo, a research-grade paper, or draft legislation from what they built. Simple when you want it, deep when you need it: no doors to walk through, no separate tools per user.

---

## 0. Ground rules
1. **Private and local only (D-258).** Nothing published or deployed. Feature branches; production model, freeze-3 outputs and registered scores untouched except where this spec says otherwise.
2. **No invented numbers, ever.** Every figure comes from model runs or committed outputs through the app reader, covered by the number check. Missing values show as "not available," never as placeholders that look real.
3. **Counties, districts and places only.** No parcel-level or building-level estimates on screen. Parcel data may be used inside the model and aggregated up.
4. **Official versus yours.** Glassbox's tested defaults are "official." Anything a user changes is "your assumptions," clearly marked everywhere it appears, with one click back to official.
5. **Honest labels.** Each lever, setting and result shows how well tested it is: tested, limited evidence, or untested. Required caveats appear beside the numbers they affect (including the D-287 missing-middle sensitivity note).
6. **Neutral outputs.** Reports inform; they never recommend a vote. Policy additions are framed as "options shown to increase likely homes," not recommendations.
7. **Data sources through the source guard,** licences recorded (see Section 12 for mapping).
8. **No em dashes or en dashes in any on-screen or generated text.**
9. **Reports to Paul:** Bottom line / Decisions for Paul / Decided for you. Phases with "done when," no calendar plans.

## 1. Prerequisite: no double counting (Phase 0)
Combined levers must never count the same lot twice. Implement as a disclosed post-freeze accounting fix:
- Every lot (or lot class) is counted once.
- When a policy makes several options legal on the same lot (for example an ADU, a duplex, a fourplex), the outcome is the single option a builder would choose, using the model's existing feasibility and payoff ranking; only that option counts.
- Combined policies are computed from that single choice per lot, not by adding separate lever results.
- **Checks:** single-lever results must be byte-identical to freeze-3; blind-test results untouched; a before/after list of every changed result (multi-provision bills and combinations) with the reason; recorded as a disclosed post-freeze fix in the decision log and limits.
- **Done when:** all checks pass and the before/after list is reported to Paul for approval before anything depends on it.

## 2. The workspace (always on screen)
Four live areas, all linked: changing any one updates the others.
1. **Question bar:** State; Geography (state, county, House district, Senate district, city or place where available); Policy (current law, a bill from the library, or "my policy"); Economy (typical, expansion, downturn).
2. **Timeline:** the central chart (Section 3).
3. **Map and place list:** Section 4.
4. **Policy panel:** levers and bill provisions (Sections 5 to 7).
Below or beside these, the **results area** (Section 8) and an **outputs** menu (Section 11).

Every view is captured in a shareable URL (state, geography, policy and lever settings, economy, assumptions, depth), so a staffer can send exactly what they see.

## 3. The timeline
- **History:** Census building permits by year, from 1990 to the latest year, for the selected geography, split by building type (single-family, 2 to 4 units, 5+ units) with ADUs where measured. Zoomable from decades to recent years.
- **Current path:** the current-law forecast for the next five years with its range (P10, P50, P90 band), labelled "if nothing changes."
- **Your policy line:** when a bill or lever setting is active, a second forecast with its range splits off from the current path; the gap is shaded and labelled as added homes.
- **Economy toggle** shows how the paths shift under expansion and downturn.
- Hover any year for the exact numbers and their source.
- **Done when:** history, current path and policy line render from real data for PA counties and districts, with ranges and sources.

## 4. Map and place list
- 3D map (MapLibre GL with deck.gl): national view, states, counties, House and Senate districts; places or cities where model outputs exist (flag clearly where they don't; municipal splits are limited by data terms).
- Areas shaded or extruded by the selected measure (added homes, current-path homes, share change), with a legend stating the scale.
- **Click an area or pick it from a searchable list** to scope the whole workspace to it: timeline, results, levers' effects and outputs.
- A ranked list beside the map: areas sorted by the selected measure, with ranges.
- **Done when:** clicking any PA county or district scopes every panel and output to it.

## 5. Bill library
- Each bill: number, title, sponsor, status, link to the official text, date read.
- **Provisions mapped to levers,** each with the exact quoted bill text it came from and where it applies (reach: which places, zones, population tiers).
- Load a bill into the policy panel; then adjust it ("this bill, but without the owner-occupancy rule"), which becomes "my policy, based on [bill]."
- Uses the existing law package (PA corpus: HB 2186, SB 1346, HB 2185, HB 2155, HB 2109; reach map; loophole finder; durability check).
- **Done when:** every PA bill in the corpus loads with quoted provision-to-lever mapping.

## 6. Bring your own bill
- Paste text or upload a bill.
- Glassbox proposes lever settings it found, **each tied to the exact sentence it came from.**
- The user confirms or corrects every proposed setting; **nothing runs until every mapping is confirmed.**
- Provisions Glassbox can't model are listed plainly as "not modeled."
- Disclose the AI extraction method per the contest rules.
- **Done when:** a pasted PA bill produces a confirmed lever set with sentence citations and runs.

## 7. Policy levers
Grouped, each showing: what it does in plain words, its setting, the default and source, evidence strength, and whether the model models it today.

**What's allowed:** ADUs per lot (0, 1, 2; attached, detached), ADU size limits, owner-occupancy requirement, homes allowed per lot (1 to 6), maximum stories, minimum lot size, setbacks and coverage, single-stair buildings.
**Costs and requirements:** parking per home (0, 0.5, 1, 2; optionally only near transit), fees per home (amount or percent cut), approval deadline.
**Where it applies:** statewide, municipalities above a population, chosen counties, zones covered, near transit (distance and frequency), local opt-out and the floor clause.
**Process:** by right or relief path (with evidence-based odds), objective design standards.
**Options shown to increase likely homes:** homeowner ADU grants or low-interest loans, tax abatements, treating 3 and 4 unit buildings under the residential code, pre-approved plans. Each needs a response estimate from published evidence and real program costs, with its evidence label, and shows its cost.

**Rules:**
- Levers the model doesn't model yet show as "coming later," never faked.
- The contest's five scenarios are presets (ADU, missing middle, transit-oriented, parking, fees) with their official definitions.
- **Done when:** modeled levers move the results live; unmodeled ones are visibly marked; each "option" has an evidence label and cost or is marked not yet available.

## 8. Results
For the selected geography and policy, always paired with ranges:
1. **The answer sentence:** "[Policy] would likely add about [P50] homes over five years, between [P10] and [P90]," plus confidence in plain words and any required caveat beside it.
2. **The funnel: unlocked to likely built.** Unlocked (homes the policy legally allows, from eligible lots), fits (lots where they physically fit), pencils (where they make financial sense), likely built (the forecast). Each stage shows its number and opens its explanation. This is the core visual.
3. **The three-part story** in words: "Legalizing [X] unlocks about [N] homes on [L] eligible lots. Factoring in adoption, costs and past reforms, about [P50] are likely to be built ([P10] to [P90]). Options shown to increase this: [option] could raise it to about [N2] at a cost of about [$]."
4. **Charts:** fan chart over years; policy versus current path; homes by building type; sensitivity (what moves the result most); economy scenarios; areas ranked; compare two bills or policies side by side.
5. **Why this number:** the trace as a visual chain (eligible lots, fits, pencils, uptake, timing, minus current law), each step with its number, assumptions and sources.
6. **Five Lenses** (Rules, Site, Market, Money, Builder) with the bottleneck called out.
7. **Accuracy:** how well tested this kind of result is, from the calibration card, charted honestly.

## 9. Builder view
Shows, for each kind of lot, the probability a builder chooses each option (nothing, ADU, duplex, triplex, fourplex, larger), and why (payoff, financing line at 5+ units, code line at 3+ units, local market). This depends on the developer-choice layer, which is currently shelved as unvalidated. **Until it passes validation, show it labelled "illustrative, not validated,"** or hide it; Paul decides which, and whether rebuilding it is part of this work. **Status (2026-10-26, D-312): hidden.** The builder-economics rebuild failed its pre-registered reality check (E-184 gate G0: 15 of 35 against 18; an earlier 29 of 35 withdrawn, D-311). The builder view stays hidden, and shared lots keep the neutral allocation (Model and Assumptions limit 69).

## 10. Analyst settings and local data
**Settings for known gaps,** each with plain explanation, official default and source, evidence strength, realistic range, and live effect: share of owners who build (uptake), share of lots the reform covers, construction costs, new-home rents and prices, approval odds for relief cases, actual fees, financing terms, lot ownership mix.
**Bring your own data:** upload local permits, parcels, fees or zoning to replace defaults for that place, with source recorded.
**Local reality check:** enter recent actual permits; Glassbox shows how its forecast compared.
**Local learning (demonstration):** uploaded local evidence updates that place's estimate by Bayesian updating, clearly labelled as a local adjustment; it does not change the shared model. Document the plan for versioned learning releases (new evidence batched, tested out of sample, released as numbered model versions) as future work.
**Guardrails:** "your assumptions" marked everywhere; an **assumption ledger** (every change, from, to, why) attached to every output; warnings when a setting falls outside the evidence range; everything reproducible from the shared link.
**Backlog for Phase H (added under D-297; not built yet):** every judgment value in the eligible-lot stack (`docs/ACCURACY-PARTA-REGISTRATION.md` §5a: the HOA ban shares r_t, n0, default yards, the room rule where a bill is silent, the hazard and protected-land rules, ω5, ω7 and the CWNS allocation error) becomes an adjustable analyst setting labelled "judgment", showing its plausible range and its registered low, central and high sensitivity result, under the official-versus-yours guardrails above. The plausible ranges are those of E-185 amendment 1 (D-299; `validation/accuracy/e185_amendment_1.json`): the slope limit runs 15% to 25% from a published planning guide, and values with no published range keep ±40%, labelled "convention (±40%, D-299), no published range found".
**Backlog note (added under D-305; not built yet):** the Part C hybrid parcel-level approach is **"not validated"**. E-186 is registered report only (`validation/registrations/e186_registration.json`), so the hybrid is not adopted whatever its result. Any screen that shows a Part C parcel-level figure (aggregated to county, per rule 3 above) labels it "not validated" and "tested on outcomes already seen in part; report only", and the lot-class estimate stays the shown estimate.

## 11. Outputs
All built from the same run, numbers inserted directly from results (never written by AI), citations only from the existing literature file.
1. **District report** (informational, neutral; for representatives): the district today (housing data, permits over time by type, comparison with the state), the do-nothing path with range, the selected bill's or policy's effect with range and funnel, main local drivers, limits, how the numbers were made. Generated on demand, and available as a standing page for every district with current data and each tracked bill's effect.
2. **Briefing memo** (staffers): one to two pages.
3. **Plain-language summary and shareable charts** (advocates, journalists).
4. **Research paper** (economists, analysts): abstract, introduction, data, method (equations and parameters with sources), results with figures and tables, robustness and sensitivity, validation (including blind-test results and the missing-middle sensitivity), limitations (using the approved limitations framing), references, and a reproducibility appendix (run ID, model version, exact command, data versions, assumption ledger).
5. **Draft legislation:** a statewide bill when the scope is the state; a local ordinance when the scope is a city or county; generated from the lever settings with the law package's starter-bill generator, including the floor clause and the counsel caveat.
6. **Data downloads** for every chart and table.
**Done when:** each output generates for a PA district and for the state, with every number traceable to its run.

## 12. Model integration and speed
- **Frozen model, new inputs.** Custom policies and settings run the freeze-3 model (plus the Phase 0 accounting fix) on new inputs; label them "untested combination" where applicable.
- **Live response:** a fast emulator trained on many model runs gives instant feedback while dragging levers; a **"Run full model"** action produces the exact, citable result. Report the emulator's error against full runs and label emulator results as approximate.
- Decide and report the best way to run the Python model on demand (local service, worker, or precomputed grids), with timings.
- **Mapping stack within the rules:** MapLibre GL JS, deck.gl, self-hosted PMTiles; Census TIGER and cartographic boundaries; NAIP natural-color aerial imagery; USGS 3DEP elevation via bulk downloads; NLCD land cover; no Google, Mapbox, Esri, Bing or other restricted services.

## 13. Depth on demand
One screen that goes as deep as the user wants, not separate seats:
- Everything above is reachable from the workspace; a simple **depth control** (for example Answer, Policy, Mechanism, Machinery) shows or hides detail without leaving the screen.
- Deeper detail includes equations, every parameter with source and date, run ID and reproduce command, validation results and raw data.
- One tap back to the simple answer from any depth.

## 14. Phone, accessibility, performance
- Works on a phone for someone walking into a hearing (timeline, answer, district report at minimum).
- WCAG 2.1 AA: contrast, keyboard access, screen-reader labels for charts (with data tables).
- Smooth map and charts on Paul's Mac in Chrome; reduced-motion respected.

## 15. Phases and "done when"
| Phase | Done when |
| --- | --- |
| A. Inventory | Every existing app screen and feature listed against this spec: works, partial, missing; report to Paul before building |
| B. Phase 0 accounting fix | Section 1 checks pass; before/after list approved by Paul |
| C. Workspace and timeline | Sections 2 and 3 done for PA |
| D. Map and scoping | Section 4 done for PA counties and districts |
| E. Bill library and upload | Sections 5 and 6 done |
| F. Levers and results | Sections 7 and 8 done for modeled levers; unmodeled marked |
| G. Model speed | Section 12 emulator and full runs working, error reported |
| H. Analyst settings and local data | Section 10 done |
| I. Outputs | Section 11 done for a PA district and the state |
| J. Depth, phone, accessibility | Sections 13 and 14 done |
| K. Builder view | Per Paul's decision in Section 9 |

## 16. First instruction
Start with Phase A (inventory) only, and include a short plan and estimate of affected results for Phase B. Report to Paul before building anything.
