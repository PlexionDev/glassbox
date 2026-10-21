# LENSES-MOTOR-BUILD.md — Five Lenses review ("electric motor #2")
Build spec for Claude Code. Functional only; no visual design.

*Paul's spec (2026-10-20, D-237), added as written except for wording the copy guide bans (R19): "paired model runs" for paired runs of the model, "forecasts" for votes and politics, "civil and site review" for the Site lens's reviewer, and the vehicle metaphor in one line. The package is `packages/lenses/`.*

**What it is:** a separate module that takes every Glassbox result (a state, county, district, bill, benchmark scenario or lever) and reviews it through the five tests every real housing project must pass, in the order a project meets them. It answers, in plain language: **is it allowed, can the site handle it, does the market want it, can it be funded, and will anyone choose to build it?** It then names the **bottleneck** and **what would change it**.

**Vehicle metaphor (Paul's):** the forecasting model, with its developer-choice turbocharger, is the main power unit; the legal system is motor #1; **this module is motor #2**. One repo, separate packages.

It mirrors the industry's standard development feasibility study (legal/regulatory, physical/site, market, financial), with "financial" split into the lender's question and the builder's question, because projects often fail one but not the other.

---

## 1. The five lenses
| # | Lens | Question | Checks (examples) |
|---|---|---|---|
| 1 | **Rules** (planner) | *Is it allowed, and how hard is approval?* | By-right vs hearings/variances; approval time; reach and home-rule gaps (from motor #1); open loopholes and their homes at stake; parking and design requirements in force |
| 2 | **Site** (civil and site review) | *Can the land physically support it?* | Lot size/shape vs the product's needs; teardown required; water/sewer/infrastructure constraint flags; hazards (flood, wildfire, seismic, wind, snow) and their cost add-ons |
| 3 | **Market** (economist) | *Is there demand, at what price or rent?* | Household growth and demand absorption; vacancy; the selected economy; rent/value effects; silver-tsunami timing and long-range surplus flags; substitution (homes that would be built anyway) |
| 4 | **Money** (financier / lender) | *Can it be funded?* | Loan type (residential 1–4 vs commercial 5+); debt-service coverage at current rates (does income cover the payment?); loan-to-value; appraisal risk from thin comps; subsidy layers available (LIHTC, abatements, grants) |
| 5 | **Builder** (developer) | *Is this the best option for the lot, and is it worth the effort?* | Risk-adjusted return vs single-family, larger buildings and doing nothing; margin vs the hurdle rate (Treasury yield + premium); ease, time and complexity; code cost jumps; builder/labor capacity |

**Public impact summary (on top, for the legislator):** homes added (range, vs current law), where (districts), public cost per added home where public money is involved, who benefits (renters, older owners, first-time buyers), and the honest limits.

## 2. How each lens works: computed, never AI opinion
- Every lens is a **set of calculated checks with documented thresholds**, using numbers the model, turbocharger and motor #1 already produce. No new forecasting.
- Each check returns **green / yellow / red** plus a one-line reason and a link to Show-the-math.
- **Thresholds** are documented with their source (published standard, lending convention, literature, or labeled judgment including Paul's builder inputs). Examples of the kind of thresholds expected: a debt-service coverage minimum typical of lenders; a hurdle-rate margin; an approval-time band; a demand-absorption ratio. Each must cite its basis.
- **Lens status** = the worst check that matters for that lens, with the checks listed.
- **Plain-language summaries are generated from the flags by rules/templates.** An optional AI wording assist may rephrase them (off by default, disclosed), but it never sets a flag, number or threshold.

## 3. Bottleneck and "what would change it"
- **Bottleneck:** the earliest lens in the sequence (Rules → Site → Market → Money → Builder) that is red, or the most severe if several are red.
- **What would change it:** for the bottleneck lens, list the levers that address it (from the lever library) and, where the model can compute it, how much each would move the result (using paired model runs already available, e.g., fee cut, parking removal, permit deadline, financing program, code change). Never recommends; shows options and effects.
- Example output: "Rules: allowed by right (green). Site: fits most lots (green). Market: moderate demand (yellow). Money: rental income doesn't cover the loan at current rates (red). Builder: a single-family house earns more on these lots (red). **Bottleneck: Money.** Options that change it: financing program (+X homes), per-unit fee waiver (+Y)."

## 4. Separation rules (non-negotiable)
1. **Own package** (`packages/lenses/`), own tests, rules checks, version and changelog.
2. **Reads only published outputs** (run bundles from the model and turbocharger, motor #1 outputs) through documented schemas. It never imports model internals and **never changes a model number**. A contract test enforces both.
3. **Works with partial inputs:** if the turbocharger isn't adopted yet, the Builder and Money lenses use the current pencil-test outputs and say so ("interim basis"). If motor #1 has no data for a state, the Rules lens shows "limited".
4. **Golden outputs of the model stay byte-identical** whether this package is present or not.

## 5. Integrity and neutrality
- **Neutral:** describes feasibility and tradeoffs; never forecasts votes, politics or neighborhood opposition, and never recommends a policy. Community opposition appears only as documented loophole/approval risk from motor #1.
- **No sealed or locked data;** masked-state rule respected (WA, NC, MI, MT show pass/fail only until lifted).
- **Every flag traceable** to its inputs, threshold and source; number validator covers all lens outputs.
- Open data only; no new data sources unless terms and robots are checked as usual.

## 6. Where it appears (functional)
- **Plain-English layer:** a compact five-lens strip beside every answer (state, district, bill, scenario, lever), plus the bottleneck in one sentence.
- **Full brief:** a "Five Lenses" section with every check, threshold, source and Show-the-math link, and the "what would change it" table.
- **District report and bill briefs:** the five-lens strip and bottleneck line, within page limits.
- **Missing middle and HB 2185:** the lens view should make the gap visible (e.g., Builder red because single-family wins, Money red because of thin comps or financing), consistent with the turbocharger's gap waterfall.
- **Generate / goal finder (when built):** packages show their five-lens results side by side.

## 7. Validation
- **Consistency tests:** a lens can't show green where its own inputs say the project doesn't work; flags recompute identically from the same run.
- **Sanity against known cases (tuning cases, not blind):** Portland missing middle should show Builder and/or Money red; strong-market ADU cases (California) should show mostly green; value-gap counties should show Money/Builder red. Report agreement; adjust thresholds only through logged decisions with sources, never to make a case look better.
- **Threshold sensitivity:** report how many results change color if each threshold moves within its documented range; flag thresholds that are fragile.
- **Usability check (Paul's area):** a first-time, non-technical reader can say what the bottleneck is and why after reading the strip and one sentence.

## 8. Build order and "done when"
| Step | Done when |
|---|---|
| **V1 Skeleton + contracts** | Package created; reads run bundles and motor #1 outputs via schemas; contract test proves no cross-imports and no model changes; golden outputs unchanged |
| **V2 Threshold register** | Every check defined with formula, threshold, source and evidence grade; Paul reviews builder/lender thresholds |
| **V3 Five lenses (PA + NH)** | All five lenses computed for every benchmark scenario, bill, lever, county and district; interim basis labeled where the turbocharger isn't adopted |
| **V4 Bottleneck + what-would-change-it** | Bottleneck identified for every result; lever effects shown from existing paired runs |
| **V5 Public impact summary** | Homes, districts, public cost per home, beneficiaries and limits, all validated numbers |
| **V6 App and brief integration** | Strip, Full brief section, district report and bill briefs; page limits and number validator pass |
| **V7 Validation** | Consistency, sanity cases, threshold sensitivity and usability check reported |
| **V8 All states** | Runs for all 50 states + DC after masking is lifted, with coverage noted per lens |
| **V9 Turbo hookup** | When the turbocharger is adopted, Builder and Money lenses switch from interim to turbo outputs; changes reported |

## 9. Out of scope
Political or vote forecasts, neighborhood-opposition forecasts, project-level underwriting for real deals, AI-generated judgments, and any change to model numbers.
