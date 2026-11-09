# GLASSBOX-WIN-PLAN.md: build to win first place
Glassbox is now the only product: no separate commercial version unless Arnold Ventures asks for one. Every strong idea goes in, built to the contest rules and ranked by the points it can win. This plan replaces the Glassbox section of the earlier build order and sits on top of GLASSBOX-DASHBOARD-SPEC.md, GLASSBOX-ACCURACY-SPEC.md, BUILDER-ECONOMICS-REBUILD.md and GENERATORS-SPEC.md.

The only fixed date is the submission deadline (December 16, 2026, 11:59 PM ET; target December 15). Everything else is phases with "done when."

---

## 0. Rules that bind everything (fail any = disqualified or penalized)
1. **Open, freely licensed data only.** Each dataset's terms must allow downstream use, including commercial; no paywalled or closed dependencies; no large datasets in the repo (automated acquisition from the authoritative source); no personal data. Record source, version, access date, license, cleaning and limits for every dataset.
2. **Original work, built during the contest period, in the contest repo.** Do not copy code from any other Plexion product. Ideas may be reused; rebuild them fresh here.
3. **License:** Apache 2.0 for Glassbox; every dependency permissive and compatible with closed-source downstream use.
4. **Gates:** reproducible setup with no undocumented steps; automated tests passing on a clean checkout with a documented command; no committed secrets, secret scanning on with zero alerts; Dependabot and CodeQL on with no unaddressed critical or high findings; public GitHub repo at submission; SBOM exported; memory-safe language.
5. **Disclosures:** all AI coding tools, models, external services and third-party code and data, with licenses.
6. **Scope required by the brief:** a functional interactive tool; baseline plus at least 3 of the 5 benchmark scenarios; aggregated to state level; five-year horizon; a chosen and justified outcome measure. For each scenario: change versus baseline, drivers, sensitivity, and what the model cannot tell policymakers.
7. **Avoid:** parcel-level precision as the point; opaque models; point estimates without uncertainty; unverified AI code.
8. **Privacy until Paul says otherwise:** the repo stays private until Paul decides to make it public for early review or submission (D-258 stands until then). No em dashes or en dashes in any on-screen or document text.

## 1. Where the points are
| Criterion | Weight | How Glassbox wins it |
| --- | --- | --- |
| Transparency and explainability | 30% (tie-break) | Every number traceable to data and method on screen; published blind tests and calibration; honest limits; a clear account of data available versus used per state; well-annotated code; AI-assisted code explained |
| Replicability and scalability | 25% | One-command setup; any state; a documented thin-data mode that still works; deterministic runs |
| Usability | 20% | A legislative staffer gets a clear, sourced answer in minutes; layered depth for analysts |
| Methodological soundness | 15% | Validation discipline (blind tests, held-out reforms, coverage-checked ranges), sound economics |
| Policy insight and interpretation | 10% | Current-law baseline, interacting bills, drivers, what the model can't say; strong results in thin-data states |

## 2. New features (added to the existing specs)

### N1. Current-law baseline
- **What:** the "do nothing" line includes every housing law already enacted in the state (including laws passed but not yet in effect), dated to its effective date, instead of a frozen picture of today.
- **How:** a per-state law ledger (bill, citation, effective date, which levers it changes, source) built from official state legislative records; each entry applied to the baseline through the same levers the scenarios use.
- **Shown:** a "What's already in the baseline" panel listing each law with its effect on the five-year total.
- **Rule:** a new bill's effect is always the future with the bill minus the future without it, with the same baseline laws in both.

### N2. Stackable pending bills
- **What:** users add one or more pending bills to a scenario and see the combined effect and how they interact.
- **How:** a per-state pending-bill list from official legislative records (status, chamber, last action, levers changed), plus user-uploaded bills mapped to levers.
- **Shown:** effects alone and combined, with the interaction (overlap or reinforcement) explained; no double counting (each lot built only one way, as already required).
- **Rule:** pending bills never enter the baseline.

### N3. Jobs and major projects demand layer
- **Status: cut (D-368).** Not built; stated as a limit in the Model and Assumptions Overview (limit 83).
- **What:** large announced economic projects (plants, data centers, energy facilities, major employers) that change local housing demand.
- **How:** sourced only from open public records available in every state (state economic development announcements and press releases, federal and state job and wage data, public grant and incentive records). Each project carries location, expected jobs, timing and status.
- **Ranges, not press releases:** expected jobs weighted by status (announced, permitted, under construction, operating) using rates measured from past projects where possible, otherwise labeled assumptions.
- **Shown:** an optional layer with a breakdown ("existing laws," "announced projects," "this bill"); off by default in the headline result unless the evidence standard is met.
- **Stop rule:** if open sources can't support it consistently across states, ship it for Pennsylvania as a documented showcase and say so.

### N4. Thin-data mode
- **What:** a documented path for states with sparse data, since the judges favor methods that work there.
- **How:** clear fallbacks for each input, with wider ranges and labels showing which inputs are measured, borrowed from similar states, or assumed.
- **Shown:** a per-state data panel: available, used, missing, and how each gap was filled.
- **Proof:** run and report at least two thin-data states alongside Pennsylvania.

### N5. Lessons from local work, rebuilt fresh for state scale
- **New-construction premium:** area rents and values reflect mostly older homes; builder economics must use a measured premium for new construction, from open data, with a range.
- **Census building permit estimates:** flag places and years where permit counts are Census estimates rather than reported counts (partial or non-reporting jurisdictions); test whether excluding them changes results; never present estimates as counts.
- **Within-county variation:** use the spread of rents and values across tracts, not just county averages, in feasibility.
- **Ranges that hold:** check that stated ranges actually contain about the stated share of real outcomes, and widen them where they don't.
- **No race or crime data** as model inputs.

### N6. Internal expert reviews
- Run independent reviewer agents (a housing economist, a public finance economist, a state legislative staffer, a replication reviewer) against the tool and documents at each phase; record findings and fixes in the repo as part of the transparency story.

### N7. Fiscal impact (secondary outcome)
- **What:** alongside the homes headline, each scenario shows what the reform means for public budgets, with ranges, in the format legislators already read in fiscal notes.
- **Revenue:** property tax on new homes (using published millage and assessment ratios); realty transfer taxes on sales; permit and impact fees; sales tax on construction materials where it applies; income tax from construction employment, kept conservative.
- **Costs, for balance:** added demand on schools, roads and services, from published per-household service costs and per-pupil spending.
- **By government:** state, county, municipality and school district shown separately.
- **Rules:** homes stay the headline outcome; fiscal is supporting insight. Open data only (published tax rates, assessment ratios, Census of Governments and state finance data); no paid models such as IMPLAN or RIMS II. Every formula and assumption shown on screen; no inflated multiplier effects.
- **Feeds:** the economic study generator (W9) and the Policy Scenario Comparison.

## 3. Build order, ranked by points
| # | Item | Done when |
| --- | --- | --- |
| W1 | **Gates first** | Clean-checkout setup and tests pass from one documented command; secret scanning, Dependabot and CodeQL on with zero unaddressed alerts; license and SBOM in place; a private dry run of the full gate checklist passes |
| W2 | **Score E-185** (eligible-lot stack) | Scored once as registered; result reported either way and reflected in the model if it passes |
| W3 | **Builder economics rebuild** with the new-construction premium (N5) | Passes its registered reality check, or fails it with the fail disclosed and the builder view kept as a labeled diagnostic |
| W4 | **Current-law baseline (N1)** | Pennsylvania ledger complete and applied; at least two other states loaded; baseline panel live |
| W5 | **Dashboard core** (map, levers, funnel, timeline, scoping) per the dashboard spec | A staffer can pick a state, a scenario and a place, and see the five-year change versus baseline with ranges and drivers in minutes |
| W6 | **Fast emulator** for live levers | Live response with its error versus the full model reported; "Run full model" gives exact results |
| W7 | **Stackable pending bills (N2)** | Pending lists loaded for Pennsylvania and the two other states; combined effects and interactions shown without double counting |
| W8 | **Thin-data mode (N4)** | Two thin-data states run end to end with the data panel and wider, labeled ranges |
| W8a | **Fiscal impact panel (N7)** | Pennsylvania scenarios show revenue and costs by government level, with ranges and every formula visible; the same calculation runs for the two other states |
| W9 | **Generators:** place study, then economic study, then draft legislation | Each generates for every Pennsylvania district and county, all checks passing, every figure traced to the model |
| W10 | **Jobs and projects layer (N3)** | Cut (D-368): not built; stated as a limit (limit 83) |
| W11 | **Validation package** | Blind tests, calibration card, coverage checks, held-out reform results and limits current in the app and documents |
| W12 | **Internal expert reviews (N6)** | Each reviewer's findings recorded and addressed or disclosed |
| W13 | **Submission documents** | Model and Assumptions Overview (25 pages max), Policy Scenario Comparison (4 pages max, non-technical), disclosures, data provenance |
| W14 | **Deck and demo video** | Deck (30 slides max, PDF) and demo video (5 minutes max, viewable without an account), rehearsed |
| W15 | **Release and submission** | Paul decides when the repo goes public; final gate check on the public repo; SBOM exported; submitted through HackHQ with a margin before the deadline |

Work W1 continuously alongside everything else: a gate that fails late is the one risk that can erase everything.

## 4. Standing practices
- **Commit the pass bar before every test,** so no result can be tuned to the outcome.
- **Every on-screen number** shows its source and whether it's measured, estimated or assumed.
- **Weekly mentor office hours:** bring the hardest methodological question each time.
- **Report format:** Bottom line / Decisions for Paul / Decided for you.

## First instruction
Start W1 and W2 now, in parallel. Report gate status and the E-185 result before moving on.
