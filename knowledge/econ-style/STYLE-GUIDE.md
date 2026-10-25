# Economics style guide for the Glassbox economic study

This guide sets out how strong housing and urban economics papers frame questions, review literature, state identification, present uncertainty, structure robustness checks and write limitations, for the economic-study generator (GENERATORS-SPEC Part 4). It records structure and approach in Glassbox's own words; it reproduces no wording from any source and contains no quotations (Paul's ruling D-291).

Every item traces to two or more sources from the verified list at the end, each read in full or by abstract through the source guard. Paywalled sources were read only by their published abstract; free preprints were read where available and the published version is cited (D-291). The guide takes method and presentation only; it takes no data from any source, and no restricted data source is an input.

Wording rules apply to the guide and to everything generated from it: no em or en dashes, the Rules Gate R19 word list (estimate, never a word for foretelling), the 80% range wording, constant dollars from the BLS CPI with the base year labelled and nominal values in the appendix (D-291), and neutral language with no recommendation of a vote.

The machine-readable version is checklist.json in this folder; sources.json holds the citations, access, read basis and verification records; REVIEW.md holds the review note and Paul's spot-check sheet. This file is rendered from the two JSON files by pipeline/kb_econ_style.py.

## How to read an item

Each item gives a rule, the reason for it, the Part 4 sections it applies to, and how it is checked: template (the generator's fixed section template enforces it), auto (a Part 5 check tests every output) or manual (a reviewer confirms it on the output's review sheet). The traces say what each source does that supports the item, with a section locator in the version that was read.

## Section codes

| Code | Part 4 section |
| --- | --- |
| P4-1 | Abstract |
| P4-2 | Introduction |
| P4-3 | Related literature |
| P4-4 | Policy and institutional background |
| P4-5 | Data |
| P4-6 | Model and identification |
| P4-7 | Results |
| P4-8 | Robustness and sensitivity |
| P4-9 | Validation |
| P4-10 | Threats to validity |
| P4-11 | Limitations |
| P4-12 | Conclusion |
| P4-13 | References |
| P4-14 | Replication appendix |
| critique | Critique mode |

## A. Framing the question

How the question, the outcome and the main finding are introduced.

### ES-A01. Pose the question as a question

**Rule.** Open the introduction with the research question written as a question. When the study answers several, number them and answer them in that order in the results.

**Why.** A reader checks every later section against the question; a numbered list makes it easy to see that each one is answered.

**Applies to:** P4-2, P4-1. **Check:** template; the introduction slot begins with a question sentence; results headings follow its numbering

**Traced to:**
- L13 (Liao 2023; full text, Section 1): Lists three numbered questions on supply and prices, out-migration and in-migration, and the results section follows the same order.
- L07 (Glaeser and Gyourko 2018; abstract, abstract): Frames the essay around one test: whether market prices roughly equal the cost of producing a home.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): States at the outset that the aim is to learn how supply constraints affect rents, housing consumption and location.

### ES-A02. Define the outcome before using it

**Rule.** Define the outcome in plain words before the first number: what is counted, in what unit, over what period. Say what it is not (for example, permitted homes are not completed homes and not the net change in the stock).

**Why.** Housing studies use permits, completions, units and stock interchangeably; a reader who assumes the wrong one misreads every result.

**Applies to:** P4-2, P4-5. **Check:** auto; the number check confirms every headline figure carries the unit defined in the outcome slot

**Traced to:**
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): Defines affordability as the rent paid for housing of a given quality, and gives its reason before any result.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1, notes 2 and 4): Says that permits means permitted dwellings, and that its count of extra dwellings is not the change in the stock because demolitions are not recorded.
- L02 (Greenaway-McGrevy 2023; full text, Section 1, note 2): Repeats that its added-dwellings figure is not a stock change, for the same reason.
- L03 (Freemark 2020; abstract, abstract): Names its two outcomes up front: transaction prices and the number of newly permitted dwellings.

### ES-A03. Name the competing mechanisms

**Rule.** When theory allows effects of opposite sign, name each mechanism and its direction before showing results, so the result can be read as evidence on which one dominates.

**Why.** Stating the open question honestly is what makes the answer informative rather than assumed.

**Applies to:** P4-2, P4-6. **Check:** manual; reviewer confirms the introduction names each mechanism and its sign

**Traced to:**
- L13 (Liao 2023; full text, Section 1): Sets out a supply effect that lowers prices against option-value and amenity effects that raise them, and calls the net effect an open empirical question.
- L16 (Li 2022; abstract, abstract): Opens with the debate between a supply effect and an amenity effect of new high-rises on nearby rents.
- L04 (Asquith, Mast and Reed 2023; abstract, abstract): Tests whether amenity gains from new buildings are large enough to raise nearby rents, alongside the supply effect.

### ES-A04. Lead with the main finding and its range

**Rule.** State the main finding in the introduction and the abstract with its 80% range and its baseline in the same sentence (relative to current law). Never give the median alone.

**Why.** Economists judge a result by its uncertainty and its comparison point; a bare number invites false precision.

**Applies to:** P4-1, P4-2. **Check:** auto; the number check confirms each headline sentence carries P10 and P90 from the run and the phrase relative to current law

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Reports its headline as a confidence set that stays robust to spillovers, and gives a point figure only under a stated counterfactual.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Gives its main results under each alternative method, as thresholds and as figures under the extrapolated trend.
- L12 (Anagol, Ferreira and Rexer 2021; abstract, abstract): States long-run effects on stock and prices together with the heterogeneity across neighbourhoods.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): States its main calibrated finding in the introduction, as the size of rent effects relative to price effects, with its empirical counterpart.

### ES-A05. State the contribution against the evidence, including contrary evidence

**Rule.** Say what the study adds relative to existing estimates, and name the studies whose findings point the other way.

**Why.** A contribution claim that ignores contrary evidence reads as advocacy to an economist reader.

**Applies to:** P4-2, P4-3. **Check:** manual; reviewer confirms at least one contrary or null study from the verified bibliography is named in the introduction

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Places itself against null results from Chicago and Brisbane and against the sceptical school before stating its own finding.
- L13 (Liao 2023; full text, Section 1): Names the gap it fills: few studies document how zoning changes migration into and out of neighbourhoods.
- L15 (Anenberg and Kung 2018; full text, Section 1): Says it knows of no direct estimate of the rent response to new supply, which motivates its simulation approach.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): Says much less work has asked how supply limits translate into affordability, the gap it sets out to fill.

### ES-A06. Bound the scope

**Rule.** State the place, years, housing types and size of the policy change the estimate applies to, in the introduction and again in the limitations.

**Why.** Scope statements stop readers from carrying a result to settings it does not cover.

**Applies to:** P4-2, P4-11. **Check:** template; the scope slot is filled from the run settings (geography, horizon, lever values)

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Limits its findings to large neighbourhood upzonings of 20 percent or more in a strong market.
- L03 (Freemark 2020; abstract, abstract): Frames its findings as short-term and local.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, abstract, Section 1): States the city, the 2016 reform and the share of residential land it covered.

### ES-A07. Give a roadmap

**Rule.** Close the introduction with one short paragraph that lists the sections in order.

**Why.** Long technical papers are read out of order; a roadmap lets a reader go straight to identification or robustness.

**Applies to:** P4-2. **Check:** template; fixed roadmap sentence generated from the section list

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, end of Section 1): Ends the introduction with a paragraph describing each following section.
- L02 (Greenaway-McGrevy 2023; full text, end of Section 1): Does the same in a shorter form.
- L13 (Liao 2023; full text, end of Section 1): Closes the introduction by listing what each later section covers.


## B. Reviewing the literature

How existing evidence is organised and reported, including evidence that points the other way.

### ES-B01. Organise the review by question and method

**Rule.** Group the related literature by the question each study answers and the method it uses (reduced-form designs, structural models, descriptive reports), not author by author.

**Why.** Grouping by question and method shows where the new estimate fits and which comparisons are like for like.

**Applies to:** P4-3. **Check:** template; the related-literature slot has fixed subheadings by question and method type, filled from the bibliography's tags

**Traced to:**
- L19 (Gyourko and Molloy 2015; full text, Sections 19.2 to 19.5): Reviews the field in blocks: how regulation is measured, why it arises, what it does, and welfare.
- L26 (Roth et al. 2023; full text, Sections 1 to 5): Organises recent methods by which part of the canonical setup each one relaxes, one section per assumption.

### ES-B02. Place the estimate among comparable estimates

**Rule.** Show where the estimate sits among published estimates of the same quantity, and say when a comparison differs in unit, place, window or design.

**Why.** Readers want to know whether the result is typical or unusual, and a mismatch of units can make agreement or disagreement look larger than it is.

**Applies to:** P4-3, P4-9. **Check:** manual; reviewer confirms each comparison names the unit and design difference

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Contrasts its large-scale reform with earlier small-scale, transit-oriented rezonings that found little effect.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Explains why its panel estimates are much smaller than the cross-sectional association, and what each one measures.

### ES-B03. Include null and sceptical findings

**Rule.** Include null results and the strongest sceptical argument, stated in the terms its authors use, alongside supportive findings.

**Why.** A balanced review is required for neutrality and makes the study credible to readers from every school.

**Applies to:** P4-3, critique. **Check:** manual; reviewer confirms the review cites at least one null result and one sceptical source from the verified bibliography

**Traced to:**
- L23 (Rodriguez-Pose and Storper 2020; abstract, abstract): Argues that the dominant view overstates what zoning reform can do for affordability and inequality, and offers employment geography as the main driver instead.
- L03 (Freemark 2020; abstract, abstract): Finds higher property values but no additional new homes in the first five years after Chicago upzonings.
- L11 (Stacy et al. 2023; abstract, abstract): Finds a small rise in supply, mostly among costlier rental units.

### ES-B04. Keep each study's own strength of claim

**Rule.** Report a study's finding with the strength its authors used: associated with for correlational designs, suggests where the authors hedge, and the stated range where one exists.

**Why.** Strengthening a cited result in the retelling is a common and avoidable error.

**Applies to:** P4-3. **Check:** manual; reviewer compares each characterisation with the source's own abstract

**Traced to:**
- L11 (Stacy et al. 2023; abstract, abstract): Reports reforms as associated with supply changes and says it cannot rule out equal effects across income segments.
- L07 (Glaeser and Gyourko 2018; abstract, abstract): Says the evidence suggests, but does not settle, that the implicit tax from regulation exceeds plausible externalities.
- L13 (Liao 2023; full text, Section 7): Labels its price evidence as suggestive.

### ES-B05. Cite the latest version and note revisions

**Rule.** Cite the published version when one exists, and check whether its figures differ from the working paper you read. When they differ, use the published figure and say so.

**Why.** Working papers are revised; a figure from an early draft can be superseded by a corrected published one.

**Applies to:** P4-3, P4-13. **Check:** auto; the citation check confirms each reference resolves to its latest registered version; reviewer notes any figure that changed

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, title page note): Thanks the referees and the editor in the working-paper copy, marking it as the revised version that matches the journal article.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Extends an earlier paper with more data and a changed treatment date, and reports how the results moved.

### ES-B06. Separate findings from arguments built on them

**Rule.** Distinguish what a study found from what other authors have argued it implies, and attribute each to its source.

**Why.** Blurring the two turns a narrow finding into a broad claim nobody made.

**Applies to:** P4-3. **Check:** manual; reviewer checks each implication is attributed to the author who drew it

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Reports a null construction result and then, separately, a later argument that used it to question supply-side reform, each with its own citation.
- L27 (Manski 2011; abstract, abstract): Lists conflating science and advocacy among the practices that make policy analysis less credible.


## C. Policy background

How the policy change and its timing are described.

### ES-C01. Describe what the policy changes, rule by rule

**Rule.** Describe what the law changes and what it leaves in place, rule by rule (height, lot size, units per lot, parking, setbacks), using the law package. A table of rules before and after is preferred.

**Why.** The size of the change in each binding rule, not the name of the law, is what the estimate depends on.

**Applies to:** P4-4. **Check:** template; the background slot is filled from the law package and the lever settings, one row per changed rule

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 2, Table 1): Tabulates site coverage, height and setback rules for each residential zone before describing the design.
- L13 (Liao 2023; full text, Section 2.1, Table 1): Describes the city's rezoning programme and lists each upzoned district with its year.
- L03 (Freemark 2020; abstract, abstract): Notes that the reforms raised allowed density and cut parking requirements at the same time.
- L11 (Stacy et al. 2023; abstract, abstract): Codes each reform by whether it raises or lowers allowed density before estimating anything.

### ES-C02. Give the timeline from announcement to effect

**Rule.** Give the dates of announcement, draft, adoption and effective date, and say whether builders could act early.

**Why.** Builders respond to announced rules, so the treatment date and any early response shape the estimate.

**Applies to:** P4-4, P4-10. **Check:** template; timeline slot filled from the law package dates; anticipation note required

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 2): Notes that the draft plan was public three years before it took effect, so developers could plan ahead.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Moves the treatment date earlier to capture building under an interim programme that applied the new rules before full adoption.
- L13 (Liao 2023; full text, Section 2.1, Table 1, note 4): Dates each rezoning by year and chooses a sample period long enough to show the years before it.

### ES-C03. Name concurrent policies

**Rule.** Name other policies in force over the same period and say how the estimate handles them.

**Why.** Concurrent policies are a leading source of misattributed effects.

**Applies to:** P4-4, P4-10. **Check:** manual; reviewer confirms concurrent policies from the law package are listed

**Traced to:**
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Brings an interim affordable-housing programme into the analysis instead of leaving it out.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Argues that no concurrent policy could plausibly explain the size of the measured response.
- L13 (Liao 2023; full text, Section 7): Notes that some rezonings came with public infrastructure spending and conversion of industrial land, which may shape the result.


## D. Data

How inputs, measures and constructed data are documented, including constant dollars.

### ES-D01. One data table with sources, coverage and vintages

**Rule.** Give one table listing each input: what it measures, its source, its geographic coverage, its period and its vintage.

**Why.** A single table is the fastest way for a reader to judge whether the data can support the question.

**Applies to:** P4-5, P4-14. **Check:** template; the data table is generated from the run's provenance record

**Traced to:**
- L14 (Paciorek 2013; full text, Table 1): Lists each variable with its source, the number of metro areas covered and its period.
- L20 (Gyourko, Hartley and Krimmel 2021; full text, abstract and Section 1): States how many communities its survey covers and compares it with an earlier survey.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 3 and Table 1): Lists its data sources by period, including the census years and survey waves it draws on.
- L15 (Anenberg and Kung 2018; full text, Section 4.1): Describes its estimation data: the survey year, the metro areas covered and the neighbourhood units it uses.

### ES-D02. Say what each measure counts and misses

**Rule.** State what each measure counts and what it misses (permits against completions, gross against net of demolitions, units against buildings).

**Why.** The gap between what is measured and what is meant is itself a source of error and must be visible.

**Applies to:** P4-5, P4-11. **Check:** manual; reviewer confirms each outcome measure has a counts and misses sentence

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1, note 4): Explains that demolitions are not recorded, so added permits overstate the change in stock.
- L03 (Freemark 2020; abstract, abstract): Measures new homes by construction permits and property values by transaction prices.
- L13 (Liao 2023; full text, Section 5): Says it does not estimate rents because of data limits, and explains why price effects may differ from rent effects.

### ES-D03. Describe how constructed data were built and checked

**Rule.** When the study builds a dataset (a coded list of reforms, a survey, a match of permits to zones), describe each step and how its accuracy was checked.

**Why.** Constructed data carry choices that readers cannot see unless they are described.

**Applies to:** P4-5. **Check:** manual; reviewer confirms build steps and accuracy checks are described

**Traced to:**
- L11 (Stacy et al. 2023; abstract, abstract): Finds reforms by searching newspapers by machine and then codes them by hand to improve accuracy.
- L20 (Gyourko, Hartley and Krimmel 2021; full text, abstract and Section 4): Builds its regulation measure from a new survey and tracks the same communities against the earlier survey.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Matches geocoded permits to planning maps that show where and how much land was upzoned.
- L13 (Liao 2023; full text, Section 3): Checks its definition of upzoning against lot-level capacity before and after, and compares its migration data with census counts.

### ES-D04. Show the data choice the results depend on most

**Rule.** Name the data choice the results are most sensitive to and show the result under the main alternative.

**Why.** Results can hinge on one series; readers need to see how far.

**Applies to:** P4-5, P4-8. **Check:** manual; reviewer confirms the most sensitive data choice is named and its alternative shown

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 3.1, Section 4 notes, appendix tables): Shows that its fit to price volatility depends on which local income series is used, and states what follows under the other.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 5, Table 9): Checks its findings with an alternative measure of supply constraints.

### ES-D05. Convert dollars to constant dollars with the CPI

**Rule.** Convert every dollar figure to constant dollars with the BLS Consumer Price Index, state the base year in the data section, and keep the nominal values in the replication appendix (Paul's ruling D-291).

**Why.** Prices and costs from different years are not comparable until deflated, and a stated base year lets readers convert to their own.

**Applies to:** P4-5, P4-7, P4-14. **Check:** auto; the number check confirms each dollar figure is tagged constant with the base year, and the appendix holds its nominal value

**Traced to:**
- L14 (Paciorek 2013; full text, Table 1 and table notes): Deflates prices and wages with the CPI and states that mean prices are in 2000 dollars.
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 1): Works with real, constant-quality house prices.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 4.1): Reports effects on real house prices and real rents.


## E. Stating identification

How the counterfactual, the key assumptions and the model are stated.

### ES-E01. State the counterfactual in one sentence

**Rule.** Before any equation, state in one sentence what the outcome would have been without the policy (for Glassbox, the current-law path) and how it is estimated.

**Why.** Every estimate is a difference from a counterfactual; a reader cannot judge it without knowing which one.

**Applies to:** P4-6, P4-2. **Check:** template; the identification slot opens with the baseline sentence filled from the run's baseline settings

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Defines the counterfactual as no upzoning and estimates it by extending the trend in the comparison areas from before the reform.
- L26 (Roth et al. 2023; full text, Section 2.2): Defines potential outcomes and the target parameter before discussing estimation.
- L28 (Angrist and Pischke 2010; abstract, abstract): Holds that credible work argues openly why its design supports a causal reading.

### ES-E02. Name the key assumption and what would break it

**Rule.** State in plain words the assumption the result rests on, then what would have to be true for it to fail.

**Why.** Readers weigh a result by its weakest assumption; naming it invites the right scrutiny.

**Applies to:** P4-6, P4-10. **Check:** manual; reviewer confirms each key assumption has a failure sentence

**Traced to:**
- L13 (Liao 2023; full text, Section 1 and Section 4): States that upzoned and adjacent areas must have moved alike before rezoning.
- L26 (Roth et al. 2023; full text, Section 2): Sets out parallel trends and no anticipation as the canonical assumptions.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Explains that moving construction from control to treated areas breaks the no-interference assumption and overstates effects.

### ES-E03. Name the selection problem and the response to it

**Rule.** Name how places that change policy may differ from those that do not, and say what the design or model does about it.

**Why.** Places that reform are often already growing; ignoring this credits the policy with the trend.

**Applies to:** P4-6, P4-10. **Check:** manual; reviewer confirms the selection threat and the response are stated

**Traced to:**
- L16 (Li 2022; abstract, abstract): Names that developers build where prices are rising fast, and uses the timing of completion among approved projects to address it.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): Notes that regulation is not assigned at random and is likely tied to market conditions.
- L03 (Freemark 2020; abstract, abstract): Argues that the upzonings studied were set apart from development plans and neighbourhood traits.

### ES-E04. Say who the comparison group is

**Rule.** State exactly what the treated units are compared with (never treated, not yet treated, adjacent areas, sites developed later, or a model baseline).

**Why.** An unnamed comparison group hides the most important design choice.

**Applies to:** P4-6. **Check:** template; comparison-group slot required; for Glassbox it names the current-law run

**Traced to:**
- L26 (Roth et al. 2023; full text, Section 3.5): Recommends estimators whose comparison groups and weights are explicit.
- L04 (Asquith, Mast and Reed 2023; abstract, abstract): Uses two comparison groups: units a little more distant from a new building, and units by sites built on afterwards.
- L13 (Liao 2023; full text, Section 1): Compares upzoned areas with a ring within 1,000 feet outside the boundary.

### ES-E05. List each parameter with its source and say which ones drive results

**Rule.** For model-based estimates, list every parameter with its value or range, its source and its evidence label (sourced, derived, judgment), and name the few that drive the result.

**Why.** Readers cannot assess a model whose results rest on parameters they cannot see.

**Applies to:** P4-6, P4-14. **Check:** auto; the parameters table is generated from the assumption ledger; the decisive-assumption panel names the drivers

**Traced to:**
- L15 (Anenberg and Kung 2018; full text, Section 1 and Section 6): Names low preference heterogeneity as the main reason its simulated rent response is small.
- L14 (Paciorek 2013; full text, Sections 3 to 5): Builds a structural supply model and explains how each key parameter is identified from the data.
- L30 (Favilukis, Mabille and Van Nieuwerburgh 2023; abstract, abstract): Calibrates a structural model to one metropolitan area before evaluating policies.

### ES-E06. Keep evidence and simulation apart

**Rule.** Keep estimates from observed data separate from simulations of a model, and label each simulation as conditional on the model.

**Why.** Mixing the two lets a modelling assumption pass as a finding.

**Applies to:** P4-6, P4-7. **Check:** template; results slots carry a fixed label: observed estimate or model calculation

**Traced to:**
- L12 (Anagol, Ferreira and Rexer 2021; abstract, abstract): First estimates developer responses with a regression discontinuity, then uses an equilibrium model for long-run and welfare effects.
- L15 (Anenberg and Kung 2018; full text, Section 1): Calls its results simulation-based evidence and explains that it turns to a model because exogenous supply variation is scarce.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): Derives effects from a model first, then tests them against variation across metro areas.

### ES-E07. Say when the method works and when it does not

**Rule.** For each method used, say the conditions under which it can be trusted and the cases where it breaks down, and show the evidence that those conditions hold here.

**Why.** A method's credibility depends on the setting; stating its limits pre-empts the obvious objection.

**Applies to:** P4-6, P4-9. **Check:** manual; reviewer confirms each method has a conditions and failure note

**Traced to:**
- L25 (Abadie 2021; abstract, abstract): Sets out when synthetic control comparisons can be trusted and when they break down.
- L26 (Roth et al. 2023; full text, Section 4.4): Explains why a passed pre-trend test does not by itself show that parallel trends hold.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Explains why methods that assume spillovers fade with distance do not fit its setting and adapts another.


## F. Presenting uncertainty

How ranges, baselines, wording strength and dollar figures are presented.

### ES-F01. Ranges before medians

**Rule.** Give every estimate as an 80% range first and the median second, in text, tables and figures. Use the words 80% range; do not use other names for the interval in generated text.

**Why.** A range makes clear how much is known; leading with the median invites readers to drop the range.

**Applies to:** P4-1, P4-7, P4-12. **Check:** auto; the style check confirms range-first ordering and the 80% range wording; R19 runs on every output

**Traced to:**
- L27 (Manski 2011; abstract, abstract): Argues that expressing certitude about policy outcomes is often not credible because conclusions rest on fragile assumptions.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Reports a confidence set for the effect rather than a single figure.
- L26 (Roth et al. 2023; full text, Section 4.5): Describes confidence sets that remain valid under stated limits on trend violations.

### ES-F02. Say what the range covers

**Rule.** Say which sources of uncertainty the range includes (parameter draws, economy scenarios, data error) and which it leaves out.

**Why.** A range is only as honest as its stated coverage; omitted sources make it look tighter than it is.

**Applies to:** P4-7, P4-11. **Check:** template; fixed coverage sentence generated from the run's draw settings

**Traced to:**
- L27 (Manski 2011; abstract, abstract): Names practices such as wishful extrapolation that make stated certainty exceed what the assumptions support.
- L26 (Roth et al. 2023; full text, Section 4.5): Builds its robust intervals so they also carry the uncertainty in how far trends differed before treatment, which is estimated, not observed.

### ES-F03. Give point figures only under a named assumption

**Rule.** When a single figure is given, attach the assumption that produces it (if the comparison trend continued, then about N homes).

**Why.** Point figures travel without their assumptions unless the two are welded together in the sentence.

**Applies to:** P4-7, P4-12. **Check:** manual; reviewer confirms each point figure has its conditioning clause

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Gives a single count of added dwellings only after fixing the counterfactual at the extended comparison trend.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): States its dwellings figure as conditional on using the extended pre-reform trend as the counterfactual.

### ES-F04. Match the wording to the evidence

**Rule.** Use words no stronger than the design supports: suggests or is consistent with for weak or indirect evidence, and estimate, not fact, for model results.

**Why.** Overstated wording is the most common complaint economists make about policy studies.

**Applies to:** P4-7, P4-12. **Check:** auto; the style check flags banned certainty words from the brief style guide and R19

**Traced to:**
- L07 (Glaeser and Gyourko 2018; abstract, abstract): Frames its central claim as supported by the evidence yet not settled by it.
- L13 (Liao 2023; full text, Section 7): Calls its price evidence suggestive and adds caveats in the conclusion.
- L27 (Manski 2011; abstract, abstract): Contrasts credible policy analysis with practices that overstate certainty.

### ES-F05. Baseline in the same sentence

**Rule.** Every effect sentence names its baseline in the same sentence (relative to current law; relative to the no-reform path).

**Why.** An effect without its baseline cannot be interpreted.

**Applies to:** P4-1, P4-7, P4-12. **Check:** auto; the style check confirms the baseline phrase in each effect sentence

**Traced to:**
- L15 (Anenberg and Kung 2018; full text, Section 1): Expresses its rent result as a change relative to rents without the added supply.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, abstract): Expresses its robustness threshold as a multiple of the pre-reform trend in the comparison areas under no upzoning.

### ES-F06. Label constant dollars on every dollar figure

**Rule.** Every dollar figure in text, tables and charts says constant dollars and the base year (for example, 2024 dollars, BLS CPI); nominal values appear only in the replication appendix (D-291).

**Why.** An unlabelled dollar figure is ambiguous across years and misleads comparisons over time.

**Applies to:** P4-7, P4-14, P4-1. **Check:** auto; the number check rejects any dollar figure without a constant-dollar tag and base year

**Traced to:**
- L14 (Paciorek 2013; full text, table notes): States the base year of its real prices in the notes to the table that uses them.
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 1): Describes price changes in real, constant-quality terms throughout.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 4.1): Labels its price and rent outcomes as real.

### ES-F07. Show pre-period behaviour and its limits

**Rule.** For designs that compare trends, show the pre-period estimates in a figure with simultaneous bands, and say that a clean pre-period does not prove the assumption.

**Why.** Pre-period plots are informative but low-powered; readers should see both the plot and its limits.

**Applies to:** P4-7, P4-8. **Check:** manual; reviewer confirms the pre-period figure and the limit sentence

**Traced to:**
- L26 (Roth et al. 2023; full text, Sections 4.4 and 4.6): Recommends event-study plots with simultaneous bands and warns that pre-trend tests may lack power.
- L02 (Greenaway-McGrevy 2023; full text, Section 2): Uses the pre-treatment coefficients to assess parallel trends.

### ES-F08. Label scenario results as conditional on settings

**Rule.** Label every scenario result as conditional on its settings, and mark user-changed settings apart from official ones.

**Why.** A scenario is a calculation under assumptions, not a finding; readers must see which assumptions are whose.

**Applies to:** P4-7, P4-8. **Check:** template; the results slot prints the settings label and the official or user tag from the run

**Traced to:**
- L30 (Favilukis, Mabille and Van Nieuwerburgh 2023; abstract, abstract): Evaluates policies inside a model calibrated to one metropolitan area.
- L15 (Anenberg and Kung 2018; full text, Section 6): Acknowledges that its simulated elasticity rests on restrictive modelling assumptions.


## G. Robustness and sensitivity

How alternative choices are chosen, shown and interpreted.

### ES-G01. One table across specifications

**Rule.** Show the headline estimate across the main alternative specifications side by side in one table, with the official one marked.

**Why.** Sensitivity analysis shows how far results depend on choices; one table makes the comparison immediate.

**Applies to:** P4-8. **Check:** template; robustness table generated from the run's sensitivity set

**Traced to:**
- L28 (Angrist and Pischke 2010; abstract, abstract): Describes sensitivity analysis as showing how results change with specification or functional form.
- L14 (Paciorek 2013; full text, Table 3 and Section 7.1): Reports estimates across several specifications in adjacent columns and adds robustness checks.
- L02 (Greenaway-McGrevy 2023; full text, Sections 1 and 3): Reports results under each alternative method beside the original approach.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 5): Reports its main estimates again under alternative weights and controls.

### ES-G02. Ask how large a violation would overturn the result

**Rule.** Express robustness as a breakdown value: how large a departure from the key assumption would be needed before the result disappears.

**Why.** A breakdown value lets the reader judge plausibility directly.

**Applies to:** P4-8, P4-10. **Check:** manual; reviewer confirms a breakdown statement for the key assumption

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, abstract and Section 1): Reports how large displacement would need to be, as a multiple of the comparison trend, before the effect stops being significant.
- L26 (Roth et al. 2023; full text, Section 4.5): Describes bounds that allow post-treatment trend violations up to a multiple of pre-treatment violations.

### ES-G03. Start robustness from the named threats

**Rule.** Choose robustness checks from the threats named in the identification section, so each check answers a stated worry.

**Why.** Checks chosen for convenience reassure no one; checks tied to threats do.

**Applies to:** P4-8, P4-10. **Check:** manual; reviewer maps each robustness check to a named threat

**Traced to:**
- L13 (Liao 2023; full text, Section 6): Runs checks for spatial spillovers and an alternative upzoning threshold, the two threats its design raises.
- L26 (Roth et al. 2023; full text, Section 4.6): Recommends robustness checks that address the specific ways parallel trends may fail.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 5.2): Shows its results hold when it controls for observed demand growth, the confounder its identification section raised.

### ES-G04. Test for spillovers

**Rule.** Test whether the policy moved activity from untreated to treated areas, and show the result with a buffer or a bound.

**Why.** Displacement inflates estimates that compare treated and untreated areas.

**Applies to:** P4-8, P4-10. **Check:** manual; reviewer confirms the spillover test or bound is reported

**Traced to:**
- L13 (Liao 2023; full text, Section 6.1): Reports a test for spatial spillovers to adjacent areas.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1 and Section 5): Builds its whole design around bounding how much building shifted into upzoned areas from the rest of the city.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Widens the control group so displacement from business and rural zones is allowed.

### ES-G05. Say which way each alternative moves the estimate

**Rule.** For each alternative, say whether it makes the estimate a lower or an upper bound, and why.

**Why.** Direction of bias is often more useful to readers than the size of a robustness change.

**Applies to:** P4-8, P4-11. **Check:** manual; reviewer confirms a direction statement for each alternative

**Traced to:**
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Explains that its expanded control group overstates displacement and so understates the effect, giving a lower bound.
- L13 (Liao 2023; full text, Section 7): Notes that strategic drawing of boundaries would make its effect somewhat overstated.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Notes that constraints already binding at the start of the period would make its estimates too small.

### ES-G06. Show changed settings beside the official ones

**Rule.** When a user changes settings, show the changed result beside the official result and the difference, never in place of it.

**Why.** Readers must be able to see which result is the official one and how far a change moves it.

**Applies to:** P4-8. **Check:** template; the comparison table prints official, changed and difference columns from the two runs

**Traced to:**
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Presents its extensions as variations on the original paper, whose results stay the point of reference.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Compares the cross-sectional and panel relationships in its discussion and explains why they differ.

### ES-G07. State the economic conditions each scenario assumes

**Rule.** For each economy scenario, state the conditions it assumes and whether the study period includes unusual episodes.

**Why.** Results depend on the economy assumed; unstated conditions read as forecasts.

**Applies to:** P4-8, P4-11. **Check:** template; scenario descriptions generated from the economy settings

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 1): States that it targets long-run patterns, not the unusual cycle just before it was written.
- L14 (Paciorek 2013; full text, Section 9): States the simplifying conditions of its simulations, such as no migration between metros and identical demand shocks.
- L15 (Anenberg and Kung 2018; full text, Section 5): States the condition its counterfactuals hold fixed, rents at the edge of each city, and the evidence for it.


## H. Validation

How fit, misses and tuning cases are reported.

### ES-H01. Separate calibration targets from checks

**Rule.** Report fit to the targets a model was calibrated on separately from checks against data it was not fitted to.

**Why.** Fit to targets is by construction; only untargeted checks test the model.

**Applies to:** P4-9. **Check:** template; validation slot has two fixed parts, targets and untargeted checks, filled from the calibration card

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Sections 3 and 4): Estimates the model, then asks how well it matches volatility and serial correlation it was not built to match.
- L14 (Paciorek 2013; full text, Sections 7 and 8): Estimates structural parameters, then uses simulations to see how much of the cross-city volatility gap they explain.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 2.4 and Appendix): Calibrates its model to one reported estimate and then compares the other outcomes it implies with the data.

### ES-H02. Report misses as plainly as passes

**Rule.** Report where the model misses, runs high or runs low as prominently as where it fits, using plain words.

**Why.** Hiding misses is the fastest way to lose an economist reader; plain reporting builds trust.

**Applies to:** P4-9, P4-11. **Check:** auto; the validation slot lists every blind test with its direction, including those that ran high

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 1 and Section 5): Lists its successes and its failures in matching the data, and calls one failure stark.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Reports that its causal estimates are much smaller than the raw association and sets out why.

### ES-H03. Offer reasons for a miss as hypotheses

**Rule.** Offer explanations for a miss as hypotheses with the test that would settle each, not as excuses.

**Why.** An explanation without a test cannot be checked and reads as special pleading.

**Applies to:** P4-9, P4-12. **Check:** manual; reviewer confirms each explanation of a miss has a proposed test

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 5): Says data error may explain part of a miss but not all of it, and names it as a topic for further work.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Lists three possible reasons its effects are small and weighs the evidence on each.

### ES-H04. Label tuning cases and known answers

**Rule.** Mark every validation case that informed tuning, and every benchmark whose answer was known before the run.

**Why.** A test the model was tuned on is not a test; readers need the label to weigh it.

**Applies to:** P4-9. **Check:** auto; the calibration card's labels are printed beside each case

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Sections 3 and 4): Keeps its estimation step distinct from the step that checks fit to other moments.
- L27 (Manski 2011; abstract, abstract): Warns against conventional certitudes that present untested claims as established.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Appendix table notes): States which empirical estimate its simulation was calibrated to match.


## I. Threats to validity

How each applicable trap is addressed, one by one.

### ES-I01. One paragraph per threat

**Rule.** Address each threat to validity in its own paragraph: the threat, the check, the result and what risk remains.

**Why.** A fixed paragraph shape makes it easy to see that every threat is handled and none is waved away.

**Applies to:** P4-10. **Check:** template; threat paragraphs generated from the trap catalog, one per applicable trap

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Gives its caveats one by one, each with its likely effect on the finding.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Takes each candidate explanation in turn and states what the evidence says about it.

### ES-I02. Substitution and displacement

**Rule.** State whether homes credited to the policy would have been built anyway elsewhere or in another form, and how much of the estimate that could explain.

**Why.** Counting moved construction as new construction overstates the effect.

**Applies to:** P4-10. **Check:** auto; trap check: the substitution trap is addressed

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Treats construction moved from control to treated areas as the main risk to its estimate.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Allows residential building to displace building in business and rural zones.

### ES-I03. Selection of reforming places

**Rule.** Say whether places that reformed were already on a different path, and what the design does about it.

**Why.** Reforming places are often growing places; the trend can be mistaken for the effect.

**Applies to:** P4-10. **Check:** auto; trap check: the selection trap is addressed

**Traced to:**
- L16 (Li 2022; abstract, abstract): Names fast-appreciating locations as a selection problem for new buildings.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 1): Notes that regulation is correlated with local characteristics that also affect outcomes.
- L13 (Liao 2023; full text, Section 7): Notes that boundaries may have been drawn where development was expected.

### ES-I04. Local effects against city-wide effects

**Rule.** Say whether the estimate is local (near the change) or for the whole market, and what may happen elsewhere.

**Why.** A local effect can differ in sign and size from the market-wide effect.

**Applies to:** P4-10, P4-11. **Check:** manual; reviewer confirms the geographic level of the estimate is stated

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Says its design captures hyper-local effects, not the effect on the wider city market.
- L04 (Asquith, Mast and Reed 2023; abstract, abstract): Compares rents close to a new building with rents a short distance further out.

### ES-I05. Lags and the length of the window

**Rule.** Say how long after the policy the estimate looks, and whether effects could arrive later than the window allows.

**Why.** Building takes years; a short window can show no effect where one is coming.

**Applies to:** P4-10. **Check:** auto; trap check: the lag trap is addressed

**Traced to:**
- L03 (Freemark 2020; abstract, abstract): Reports a null effect on new homes over five years and calls its results short-term.
- L12 (Anagol, Ferreira and Rexer 2021; abstract, abstract): Separates the quick response in permit filings from the long-term effects it estimates with a model.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, abstract): Describes its estimates as short-run impacts.

### ES-I06. Announced against implemented policy

**Rule.** Say whether the estimate treats the policy as announced or as implemented, and whether early responses are included.

**Why.** Responses start when rules are announced, and some announced rules are never applied in practice.

**Applies to:** P4-10, P4-4. **Check:** auto; trap check: the announced versus implemented trap is addressed

**Traced to:**
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 2): Notes that developers could see the proposed rules years before they took effect.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Treats building under the proposed rules before adoption as policy leakage and moves the treatment date.

### ES-I07. Use the trap catalog

**Rule.** Run the full trap catalog (Agent C) and address every applicable trap; list traps judged not applicable with a reason.

**Why.** A checklist prevents silent omissions; reasons for exclusions keep it honest.

**Applies to:** P4-10, critique. **Check:** auto; the trap check (Part 5) fails if any applicable trap lacks a paragraph

**Traced to:**
- L26 (Roth et al. 2023; full text, Sections 3 to 5): Organises known problems by which assumption fails and gives a recommendation for each.
- L27 (Manski 2011; abstract, abstract): Sets out a typology of practices that make policy analysis less credible.


## J. Writing limitations

How limitations are made specific and complete.

### ES-J01. Make each limitation specific

**Rule.** Tie each limitation to the result it affects and, where known, the direction of the bias it creates.

**Why.** Generic limitations tell the reader nothing; specific ones tell them how to adjust.

**Applies to:** P4-11. **Check:** manual; reviewer confirms each limitation names a result and a direction where known

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Each caveat names its likely effect, for example that strategic boundaries would overstate the effect.
- L02 (Greenaway-McGrevy 2023; full text, Section 1): Says its assumption overstates displacement and therefore understates the effect.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Says constraints binding before the period would make its estimates too small.

### ES-J02. State where the results do not carry over

**Rule.** Say which places, market conditions and policy sizes the results should not be carried to.

**Why.** External validity is where policy studies are most often misused.

**Applies to:** P4-11. **Check:** template; external-validity sentence generated from the run's scope and the calibration card's coverage

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Warns that its results could hold only in strong markets with large upzonings.
- L30 (Favilukis, Mabille and Van Nieuwerburgh 2023; abstract, abstract): Fits its model to a single large metro, New York.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, abstract): Calls for work on what made the reform effective in Auckland before the lesson is applied elsewhere.

### ES-J03. Say what the study does not measure

**Rule.** List what the study does not measure (for example, demolitions, the benefits of regulation, welfare or distribution) and why.

**Why.** Readers otherwise assume the estimate covers more than it does.

**Applies to:** P4-11. **Check:** manual; reviewer confirms an unmeasured-outcomes list

**Traced to:**
- L14 (Paciorek 2013; full text, Section 9): States that it does not study the benefits of regulation and that welfare cannot be judged without them.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1, note 4): States that demolitions are not measured.
- L02 (Greenaway-McGrevy 2023; full text, Section 1, note 2): Repeats that its count of added dwellings is not a change in the stock.

### ES-J04. Use the approved limitations framing

**Rule.** Write the limitations section with the approved limitations framing and Paul's required wordings, then add study-specific limits after them.

**Why.** Fixed wording keeps required caveats present and consistent across outputs.

**Applies to:** P4-11. **Check:** auto; the style check confirms required caveats are present (Part 5)

**Traced to:**
- L13 (Liao 2023; full text, Section 7): Collects its caveats in one place in the conclusion.
- L14 (Paciorek 2013; full text, Section 9): States its main caveat explicitly in the conclusion.

### ES-J05. Required disclosure: supply alone is not an affordability policy

**Rule.** Where the study discusses affordability, carry the required disclosure from the Model and Assumptions Overview: state that added supply alone is not an affordability policy and that the estimate is about homes, not about who can afford them.

**Why.** This is a required Glassbox disclosure, not a finding of this guide. The evidence on how far added supply lowers rents is mixed, so the study must not overstate it in either direction.

**Applies to:** P4-11, P4-12. **Check:** auto; the style check confirms the required wording appears when affordability is discussed

**Traced to:**
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Concludes that tight supply by itself does not account for high rents, and cautions readers not to read this as saying rents are not a concern.
- L15 (Anenberg and Kung 2018; full text, Section 6): Concludes that small easing of supply constraints alone is unlikely to cut rent burdens much.
- L23 (Rodriguez-Pose and Storper 2020; abstract, abstract): Argues that sweeping zoning changes would do little for the housing costs poorer households face.
- L16 (Li 2022; abstract, abstract): Finds that new high-rises bring nearby rents and sale prices down, so supply can matter for local rents.
- L04 (Asquith, Mast and Reed 2023; abstract, abstract): Finds lower rents in units near new market-rate buildings in low-income areas.


## K. Conclusion and neutrality

How the study ends without overstating or recommending.

### ES-K01. Separate what the evidence supports from what it does not

**Rule.** End by stating what the evidence supports, what it does not, and what it cannot yet say.

**Why.** A conclusion that marks its own limits is the one readers trust.

**Applies to:** P4-12. **Check:** template; conclusion slot has three fixed parts

**Traced to:**
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): States what readers should not conclude from its results.
- L07 (Glaeser and Gyourko 2018; abstract, abstract): Separates what the evidence suggests from what it does not settle.
- L13 (Liao 2023; full text, Section 7): Sets its main findings apart from the caveats that limit them.

### ES-K02. Keep policy discussion apart and neutral

**Rule.** Keep any policy discussion separate from the findings, never recommend a vote, and describe options as options shown to increase likely homes.

**Why.** Neutrality is a Glassbox rule; separating findings from policy keeps it.

**Applies to:** P4-12, critique. **Check:** auto; the style check flags recommendation wording and confirms the options phrase

**Traced to:**
- L07 (Glaeser and Gyourko 2018; abstract, abstract): Turns to policy implications only at the end, after the evidence.
- L27 (Manski 2011; abstract, abstract): Lists conflating science and advocacy among practices that reduce credibility.

### ES-K03. Name the open questions

**Rule.** Close with the open questions the evidence cannot yet answer and the data that would answer them.

**Why.** Naming open questions shows the limits of the estimate and points to the next test.

**Applies to:** P4-12. **Check:** manual; reviewer confirms at least one open question with the data it would need

**Traced to:**
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 5): Names the persistence of short-run price changes as the main unexplained puzzle.
- L15 (Anenberg and Kung 2018; full text, Section 6): Names direct estimation of the rent response without restrictive assumptions as future work.
- L14 (Paciorek 2013; full text, Section 9): Names measuring the benefits of regulation as future work.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Section 6): Names the sources of rising housing demand as the open question its results point to.


## L. Replication

What the appendix holds so the study can be rerun.

### ES-L01. Enough detail to rerun

**Rule.** Give the run ID, model version, data versions with checksums, the exact command and the assumption ledger, so an outside economist can rerun the study.

**Why.** Reproducibility is the Glassbox promise; the appendix is where it is kept.

**Applies to:** P4-14. **Check:** auto; the reproducibility check regenerates the document from the run ID and settings

**Traced to:**
- L14 (Paciorek 2013; full text, Table 1 and Section 5): Documents every data series and the estimation strategy in enough detail to repeat.
- L08 (Glaeser, Gyourko, Morales and Nathanson 2014; full text, Section 3): Sets out the data and estimation method in its own section.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Appendix): Gives its calibrated parameter values in an appendix table.

### ES-L02. Put derivations and nominal values in the appendix

**Rule.** Put derivations, full tables and the nominal dollar values behind every constant-dollar figure in the appendix, and keep the main text readable.

**Why.** Readers who need the detail can find it; others are not slowed down.

**Applies to:** P4-14. **Check:** template; appendix slots for derivations, full tables and nominal values

**Traced to:**
- L02 (Greenaway-McGrevy 2023; full text, Section 6): Moves the full set identification derivation to an appendix.
- L13 (Liao 2023; full text, Sections 8 and 9): Places full tables and figures after the conclusion.
- L21 (Molloy, Nathanson and Paciorek 2022; full text, Appendix A.1): Puts the general form of its model specification in an appendix.


## M. Critique mode

How a claim entered by an economist is assessed.

### ES-M01. List the assumptions a claim needs

**Rule.** In critique mode, start by listing the assumptions a claim must make to be true, before judging it.

**Why.** A claim is only as strong as the assumptions it needs; listing them makes the critique fair and checkable.

**Applies to:** critique. **Check:** template; critique slot one: assumptions list generated from the claim's parsed elements

**Traced to:**
- L27 (Manski 2011; abstract, abstract): Shows that policy conclusions often rest on critical unsupported assumptions.
- L23 (Rodriguez-Pose and Storper 2020; abstract, abstract): Sets out the claims of the view it contests before arguing against them.

### ES-M02. Set each assumption against the evidence

**Rule.** For each assumption, say which trap it risks and show Glassbox's 80% range beside the claim, relative to current law.

**Why.** Placing the claim next to the range lets readers judge it themselves.

**Applies to:** critique. **Check:** auto; the critique output prints the claim, the matched traps and the run's range

**Traced to:**
- L27 (Manski 2011; abstract, abstract): Names wishful extrapolation and dueling certitudes as practices to test claims against.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Shows how large a departure from the counterfactual would be needed to overturn a result.

### ES-M03. Address the claim, not the claimant

**Rule.** Address the claim as published and the reasoning behind it, never the motives of the person who made it.

**Why.** A critique of reasoning can be checked; a critique of motives cannot, and breaks neutrality.

**Applies to:** critique. **Check:** manual; reviewer confirms no statement about the claimant

**Traced to:**
- L23 (Rodriguez-Pose and Storper 2020; abstract, abstract): Engages the opposing school through its arguments and evidence.
- L01 (Greenaway-McGrevy and Phillips 2023; full text, Section 1): Presents the sceptical position and then the evidence, without comment on the people involved.

## Sources

Read basis: full text (an open copy read in full), abstract (the published or working-paper abstract only), metadata only (verified to exist, not read, so it carries no trace).

| Id | Citation | Access | Read basis | Role |
| --- | --- | --- | --- | --- |
| L01 | Greenaway-McGrevy, R.; Phillips, P.C.B. (2023). The impact of upzoning on housing construction in Auckland. Journal of Urban Economics 136:103555. Univ. of Auckland EPC WP 006. DOI 10.1016/j.jue.2023.103555. | open wp | full text | traced |
| L02 | Greenaway-McGrevy, R. (2023). The impact of upzoning on housing construction in Auckland: extensions. Economic Policy Centre Working Paper 015, University of Auckland. | open | full text | traced |
| L03 | Freemark, Y. (2020). Upzoning Chicago: impacts of a zoning reform on property values and housing construction. Urban Affairs Review 56(3):758-789. DOI 10.1177/1078087418824672. | paywalled | abstract | traced |
| L04 | Asquith, B.J.; Mast, E.; Reed, D. (2023). Local effects of large new apartment buildings in low-income areas. Review of Economics and Statistics 105(2):359-375. DOI 10.1162/rest_a_01055. | open wp | abstract | traced |
| L05 | Mast, E. (2023). JUE Insight: The effect of new market-rate housing construction on the low-income housing market. Journal of Urban Economics 133:103383. DOI 10.1016/j.jue.2021.103383. | open wp | metadata only | reserve |
| L06 | Saiz, A. (2010). The geographic determinants of housing supply. Quarterly Journal of Economics 125(3):1253-1296. DOI 10.1162/qjec.2010.125.3.1253. | paywalled | metadata only | reserve |
| L07 | Glaeser, E.; Gyourko, J. (2018). The economic implications of housing supply. Journal of Economic Perspectives 32(1):3-30. NBER WP 23833. DOI 10.1257/jep.32.1.3. | open wp | abstract | traced |
| L08 | Glaeser, E.L.; Gyourko, J.; Morales, E.; Nathanson, C.G. (2014). Housing dynamics: an urban approach. Journal of Urban Economics 81:45-56. DOI 10.1016/j.jue.2014.02.003. | open wp | full text | traced |
| L09 | Baum-Snow, N.; Han, L. (2024). The microgeography of housing supply. Journal of Political Economy 132(6):1897-1946. DOI 10.1086/728110. | paywalled | metadata only | reserve |
| L10 | Büchler, S.; Lutz, E. (2024). Making housing affordable? The local effects of relaxing land-use regulation. Journal of Urban Economics 143:103689. DOI 10.1016/j.jue.2024.103689. | paywalled | metadata only | reserve |
| L11 | Stacy, C.; Davis, C.; Freemark, Y.S.; Lo, L.; MacDonald, G.; Zheng, V.; Pendall, R. (2023). Land-use reforms and housing costs: does allowing for increased density lead to greater affordability?. Urban Studies 60(14):2919-2940. DOI 10.1177/00420980231159500. | paywalled | abstract | traced |
| L12 | Anagol, S.; Ferreira, F.; Rexer, J. (2021). Estimating the economic value of zoning reform. NBER Working Paper 29440 (revised March 2023). DOI 10.3386/w29440. | open | abstract | traced |
| L13 | Liao, H.-L. (2023). The effect of rezoning on local housing supply and demand: evidence from New York City. Job market paper; SSRN 4886140. | open | full text | traced |
| L14 | Paciorek, A. (2013). Supply constraints and housing market dynamics. Journal of Urban Economics 77:11-26. FEDS 2012-01. DOI 10.1016/j.jue.2013.04.001. | open wp | full text | traced |
| L15 | Anenberg, E.; Kung, E. (2018). Can more housing supply solve the affordability crisis? Evidence from a neighborhood choice model. Finance and Economics Discussion Series 2018-035, Federal Reserve Board. | open | full text | traced |
| L16 | Li, X. (2022). Do new housing units in your backyard raise your rents?. Journal of Economic Geography 22(6):1309-1352. DOI 10.1093/jeg/lbab034. | paywalled | abstract | traced |
| L17 | Hess, D.B.; Rehler, J. (2021). Minus minimums: development response to the removal of minimum parking requirements in Buffalo (NY). Journal of the American Planning Association 87(3):396-408. DOI 10.1080/01944363.2020.1864225. | paywalled | metadata only | reserve |
| L18 | Marantz, N.J.; Elmendorf, C.S.; Kim, Y.B. (2023). Evaluating California's accessory dwelling unit reforms: preliminary evidence and lessons for state governments. NYU Furman Center, Learning from Land Use Reforms series. | open | metadata only | reserve |
| L19 | Gyourko, J.; Molloy, R. (2015). Regulation and housing supply. Handbook of Regional and Urban Economics, vol. 5, ch. 19, pp. 1289-1337. NBER WP 20536. DOI 10.1016/B978-0-444-59531-7.00019-3. | open wp | full text | traced |
| L20 | Gyourko, J.; Hartley, J.S.; Krimmel, J. (2021). The local residential land use regulatory environment across U.S. housing markets: evidence from a new Wharton index. Journal of Urban Economics 124:103337. NBER WP 26573. DOI 10.1016/j.jue.2021.103337. | open wp | full text | traced |
| L21 | Molloy, R.; Nathanson, C.G.; Paciorek, A. (2022). Housing supply and affordability: evidence from rents, housing consumption and household location. Journal of Urban Economics 129:103427. FEDS 2020-044. DOI 10.1016/j.jue.2022.103427. | open wp | full text | traced |
| L22 | Been, V.; Ellen, I.G.; O'Regan, K. (2019). Supply skepticism: housing supply and affordability. Housing Policy Debate 29(1):25-40. DOI 10.1080/10511482.2018.1476899. | paywalled | metadata only | reserve |
| L23 | Rodríguez-Pose, A.; Storper, M. (2020). Housing, urban growth and inequalities: the limits to deregulation and upzoning in reducing economic and spatial inequality. Urban Studies 57(2):223-248. DOI 10.1177/0042098019859458. | paywalled | abstract | traced |
| L24 | Hsieh, C.-T.; Moretti, E. (2019). Housing constraints and spatial misallocation. American Economic Journal: Macroeconomics 11(2):1-39. NBER WP 21154. DOI 10.1257/mac.20170388. | open wp | abstract | reserve |
| L25 | Abadie, A. (2021). Using synthetic controls: feasibility, data requirements, and methodological aspects. Journal of Economic Literature 59(2):391-425. DOI 10.1257/jel.20191450. | paywalled | abstract | traced |
| L26 | Roth, J.; Sant'Anna, P.H.C.; Bilinski, A.; Poe, J. (2023). What's trending in difference-in-differences? A synthesis of the recent econometrics literature. Journal of Econometrics 235(2):2218-2244. arXiv 2201.01194. DOI 10.1016/j.jeconom.2023.03.008. | open wp | full text | traced |
| L27 | Manski, C.F. (2011). Policy analysis with incredible certitude. Economic Journal 121(554):F261-F289. CeMMAP WP CWP04/11; NBER WP 16207. DOI 10.1111/j.1468-0297.2011.02457.x. | open wp | abstract | traced |
| L28 | Angrist, J.D.; Pischke, J.-S. (2010). The credibility revolution in empirical economics: how better research design is taking the con out of econometrics. Journal of Economic Perspectives 24(2):3-30. NBER WP 15794. DOI 10.1257/jep.24.2.3. | open wp | abstract | traced |
| L30 | Favilukis, J.; Mabille, P.; Van Nieuwerburgh, S. (2023). Affordable housing and city welfare. Review of Economic Studies 90(1):293-330. NBER WP 25906. DOI 10.1093/restud/rdac024. | open wp | abstract | traced |

Dropped: Leamer, E.E. (1983). Let's take the con out of econometrics. American Economic Review 73(1):31-43 (no DOI registration record at Crossref and the JSTOR landing page is closed to AI agents by its robots rules, so it could not be verified through the guard)
