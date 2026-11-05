# GENERATORS-SPEC.md
Three generators, three readers, three formats: (1) draft legislation, (2) a place study for a district, county or city, (3) an economic study for economists and analysts. Built on knowledge bases compiled in parallel, generated in a controlled way so no output can contain an invented number, citation or legal provision.

## Ground rules
1. **Private and local only (D-258).**
2. **Numbers come only from model runs** through the app reader, covered by the number check. **Citations come only from a verified bibliography.** **Legal provisions come only from the law package and real statutes.**
3. **Core generation works without any AI service** (see "AI policy"). Every output is reproducible from its run ID and settings.
4. **Neutral:** place studies and economic studies inform; they never recommend a vote. Policy additions are "options shown to increase likely homes."
5. **No copying of copyrighted text.** Exemplar papers inform structure and approach, cited properly; never reproduce their wording.
6. **No em dashes or en dashes in any generated text.**
7. **Report format:** Bottom line / Decisions for Paul / Decided for you. Phases with "done when."

## AI policy (contest rules)
The rules require disclosure of AI code tools, pretrained models and external hosted services, and forbid paywalled dependencies unless end users get free continued access. A paid AI service at runtime would make the tool depend on one. So:
- **Tier 1, required: deterministic generation.** Outputs are assembled from structured templates, the model results, the verified bibliography and the law package. No AI service is needed to produce any of the three outputs. This is the official version.
- **Tier 2, optional: AI-assisted polish.** Off by default. A user may supply their own AI key (or a locally run open-weight model with a licence compatible with the contest rules) to smooth prose. It may only rephrase connecting text; it cannot add or change numbers, citations or legal text, and a check confirms the facts are unchanged. Disclosed in the AI disclosures.
- **Bill upload (dashboard Section 6):** same pattern. A rule-based extractor plus a human confirmation screen is the required path; AI-assisted extraction is optional and disclosed.
- **Building the knowledge bases with AI agents during development is allowed** and disclosed; the compiled knowledge bases are reviewed and committed as data.

## Part 1: knowledge bases (built in parallel by separate agents)
Run four agents at the same time, each producing a reviewed, committed knowledge base with sources and licences recorded:
| Agent | Builds | Sources |
| --- | --- | --- |
| **A. Drafting conventions** | Pennsylvania bill structure, numbering, definitions style, amendment format, standard clauses, effective-date and severability conventions; then the same template for every other state as coverage grows | The state's legislative drafting manual, real enacted and introduced bills, the state's consolidated and unconsolidated statutes (public records) |
| **B. Economics style guide** | How strong housing and urban economics papers frame questions, review literature, state identification, present uncertainty, structure robustness checks and write limitations | Well-regarded working papers and journal articles in housing supply and land use; summarized in Glassbox's own words with full citations |
| **C. Trap catalog** | Documented mistakes in housing policy estimates, each with a detection check and how to address it | Published critiques, retrospective evaluations, and reforms whose forecasts fell short |
| **D. Place data** | Demographics and trends for every district, county and city: population, households, age, incomes, tenure, housing costs, building history | Census ACS and decennial data, Census building permits, other open sources |

**Trap catalog starting list:** capacity mistaken for construction; ignoring substitution (homes that would have been built anyway in another form); selection bias (places that reform were already growing); crediting policy for what the economy did; ignoring lags between law and building; extrapolating beyond the evidence; single numbers without uncertainty; ignoring private restrictions (HOAs, deed restrictions); ignoring financing and code cliffs; announced versus implemented policy; double counting across policies.

**Done when:** all four knowledge bases are committed with sources, licences and a review note, and Agent B and C outputs are spot-checked by Paul.

## Part 2: generator 1, draft legislation
- **Follows the state's real conventions** from Agent A.
- **Amends the correct existing sections** of the state's code, using the law package.
- **Built from the lever settings** in the dashboard: each provision traces to a lever, and each lever to a provision.
- **Includes:** title, findings and purpose (neutral), definitions, operative sections, the floor clause (more permissive local rules allowed; more restrictive ones void to the extent of conflict), preemption of private restrictions where the user's settings call for it, effective date, severability.
- **Scope:** statewide bill when the scope is the state; local ordinance format when the scope is a city or county.
- **Always carries the counsel caveat:** a starting draft for legislative counsel, not final language.
- **Companion sheet:** a one-page plain-language summary of what each section does and its estimated effect (from the model).
**Done when:** a draft generates for every PA preset and for a custom lever setting, following PA drafting conventions, with every provision traced to a lever.

## Part 3: generator 2, place study (district, county, city)
Short, story-driven, feasibility-study style; designed to be handed to a representative or looked up.
1. **The place today:** population and household trends, age, incomes, renters and owners, housing costs, building history by type, with comparisons to the state.
2. **The do-nothing path** with its range.
3. **The policy path** with its range, and the difference.
4. **The four-part story:** unlocked (with the eligible-lot breakdown), likely built and how likely, hurdles and loopholes, options shown to increase it.
5. **What it means here,** in plain words.
6. **How these numbers were made** and their limits, briefly.
Format: a few pages with clear charts; also available as a standing page per district.
**Done when:** a study generates for every PA House and Senate district and every county, with every number traced to its run.

## Part 4: generator 3, the economic study
Reads like a strong working paper.
1. **Abstract.**
2. **Introduction:** the question, why it matters, the main findings with uncertainty.
3. **Related literature:** where the estimate sits among existing studies (verified bibliography only).
4. **Policy and institutional background:** what the policy changes, drawn from the law package.
5. **Data:** sources, coverage, vintages, what's missing, cleaning.
6. **Model and identification:** equations, parameters with sources, the assumptions results depend on, stated plainly.
7. **Results:** figures and tables with ranges; the four-part story in analytic form.
8. **Robustness and sensitivity:** alternative assumptions, the user's changed settings versus official, economy scenarios.
9. **Validation:** calibration results, blind tests (including where they ran high), and observed-construction tests for the builder layer.
10. **Threats to validity:** every applicable trap from the trap catalog, addressed one by one.
11. **Limitations:** using the approved limitations framing.
12. **Conclusion:** what the evidence supports and what it doesn't.
13. **References.**
14. **Replication appendix:** model version, run ID, exact commands, data versions, assumption ledger.

**Critique mode:** an economist enters someone else's claim (for example "this bill will create 50,000 homes"); the generator produces a structured critique: the assumptions the claim needs, which traps it falls into, and what Glassbox's evidence shows instead, with ranges.

**Done when:** a study generates for the PA state level and one district, passes the trap checklist automatically, and every number, citation and legal reference traces to its source.

### Proposed addition (D-314; specification only, not built): the 2-4 unit cost gap
This is disclosed analysis, not a validated forecast; it is illustrative. docs/COST-GAP-2-4.md gives, by Pennsylvania county, the cost per home of a new 2-4 unit building, its new-unit rent, the required yield and the gap, each with a range. The two generators would show it as follows:
- **Place study (Part 3):** an illustrative panel per county. It shows the cost stack, the rent, the yield and the gap, and the share of the gap that a fee change, a property-tax abatement or an up-front amount per home would close. It links to Model and Assumptions limit 69.
- **Economic study (Part 4):** the illustrative cost of closing the gap over a reform's reached lots. It is never shown as homes added, and never placed inside a forecast or a baseline.

The wording stays neutral, with no recommendation. Any estimate from the builder layer needs a re-specified test registered fresh first. No generator code exists for this yet.

## Part 5: quality checks on every output
- **Number check:** every figure matches its run.
- **Citation check:** every reference exists in the verified bibliography.
- **Legal check:** every cited section exists in the law package.
- **Trap check (economic study and place study):** every applicable trap is addressed.
- **Style check:** no em dashes or en dashes; neutral wording; required caveats present.
- **Reproducibility:** regenerating from the same run ID and settings gives the same document.

## Phases
| Phase | Done when |
| --- | --- |
| G1. Knowledge bases | Part 1 done, spot-checked by Paul |
| G2. Place study | Part 3 done |
| G3. Economic study | Part 4 done, including critique mode |
| G4. Legislation | Part 2 done |
| G5. Optional AI polish | Tier 2 available, off by default, facts-unchanged check passing, disclosed |

## First instruction
Start G1: launch the four knowledge-base agents in parallel, each writing its plan (sources with licences, structure of its output, review method) first. Report the four plans to Paul before compiling.
