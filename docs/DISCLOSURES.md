# Disclosures

AI-assisted development is welcome. This document exists so reviewers can
confirm that the tool's code, models, services, and dependencies are compatible
with the challenge's open-source and downstream-use requirements.

> **Status:** final draft for submission, 2026-10-19; re-checked in the release audit before the repository goes public (dependency table against the SBOM, AI terms, services list).

# AI-Assisted Code Generation

| Tool | Model | How it was used | Verification |
| ---- | ----- | --------------- | ------------ |
| Claude Code (Anthropic) | Claude Opus 5.5 (`claude-opus-5-5`); Claude Sonnet 5.5 for some research sub-agents and a few documentation and test fixes (logged rows of 2026-10-15 and 2026-10-17) | Drafts code, tests and documentation under Paul Martinez's direction; every change is logged, with the model that made it, in [AI-USE-LOG.md](AI-USE-LOG.md) | Automated tests, the Rules Gate (`make rules-check`), and Paul's review; Paul can explain every module |

**Plan and output terms (D-334).** The AI-assisted coding work ran under Paul Martinez's individual Claude Max plan (Paul, 2026-11-07). A Max plan is an individual consumer subscription, so Anthropic's Consumer Terms of Service apply, and under them the user owns the outputs: Anthropic assigns to the user any right it has in them. That permits releasing the code and text under Apache-2.0. The Consumer Terms were not re-read for this entry (no network request was made); the reading is as recorded in D-334. (The Commercial Terms, read through the source guard on 2026-11-07 for D-331, assign outputs to the customer in the same way; they cover API, Team and Enterprise use, which this work did not use.)

Commits containing AI-generated code or text carry the trailer `AI-Assisted: yes` or an AI `Co-Authored-By` line; the Rules Gate (R11) rejects such a commit unless it also updates the AI-use log. Development used Claude Code agents for drafting, testing and independent review passes (a separate reviewer agent reads each change before it is merged); no AI output computes a number in a result (CLAUDE.md §2, "AI never computes").

# Pretrained Models, Weights, and Embeddings

None. The tool does not use any pretrained model. (An optional, off-by-default assistant for reading bill text may be added later; if so it will use a permissively licensed model and be listed here.)

| Model / asset | Source | License / terms | Restrictions |
| ------------- | ------ | --------------- | ------------ |
| none | — | — | — |

# External APIs and Hosted Services

The tool needs no API key, account or hosted service to run. The model and the app run entirely on the user's machine. Data acquisition downloads public files, keylessly, from the publishers listed in [DATA_PROVENANCE.md](DATA_PROVENANCE.md), each with its terms recorded:

- **Model and validation data** (`make data`, `pipeline/sources.yaml`): U.S. Census Bureau, FHFA, Federal Reserve Board, U.S. Treasury, IRS Statistics of Income, BLS, U.S. DOT (FTA, BTS), FEMA, USGS, USDA Forest Service, HUD, NCHS, PNNL, California HCD (data.ca.gov), and city and state open-data and parcel services (count or aggregate queries only).
- **Market context only** (D-193): New York Fed Survey of Consumer Expectations, the Wikimedia Analytics API, Indeed Hiring Lab's public GitHub repository and Census Household Pulse tables. Shown as context; never in an estimate.
- **Law corpus of the separate legal package** (D-186): official legislature and code websites. Because the corpus is gathered by an AI-directed pipeline, a site whose robots rules bar any named AI agent or crawler, or signal `ai-train=no` or `ai-input=no`, is not downloaded (the AI-agent rule; DATA_PROVENANCE.md, "Law corpus").

Every download goes through one opener with bandwidth limits (D-190) and a project User-Agent with no email address.

Development services, not needed to run the tool: **GitHub** hosts the repository, runs CI on the project's self-hosted runner and runs Dependabot; `make setup` downloads the pinned packages from **PyPI** and the **npm registry** (and uv downloads the pinned Python build). CodeQL and secret scanning are GitHub services that the repository switches on at the public release (docs/GATE-DRY-RUN.md, D-331).

# External Timestamping Tool (pre-registration only)

Forecast pre-registrations (D-083) are tagged in git and also timestamped with **OpenTimestamps**. Only the SHA-256 hash of each `prereg.json` is sent to the public OpenTimestamps calendar servers; the forecast itself is never sent. That hash is later anchored in the Bitcoin blockchain, so anyone can verify that the file existed before its outcome was released.

- **Tool:** `opentimestamps-client` (PyPI, LGPL-3.0). It is run as an external command through `uvx`, the same way git and gpg are run. It is **not** a dependency of Glassbox: it is not in `pyproject.toml`, `uv.lock` or the SBOM, it is not shipped, and it is not needed to set up, build, test or run the model or the app.
- **Who uses it:** only the project maintainer, at the moment of pre-registration (`python -m pipeline.retrocast timestamp <case>`). Scoring records whether the proof verifies. The test suite mocks the tool and makes no network calls.
- **Verifying a proof:** see D-083 for the third-party steps (`ots verify prereg.json.ots`).
- **Proof status (2026-10-22, D-273):**
  - Retrocasts with proofs: New Hampshire ADU, Portland RIP, Houston lot size and Austin HOME. Each proof was made before scoring and was still pending at scoring. Each was upgraded to a Bitcoin attestation on 2026-10-22 (not yet checked against a Bitcoin node).
  - Retrocasts with no proof: California ADU and Minneapolis. Both were pre-registered before the timestamp step existed, and the pushed commit is their only proof.
  - Literature-benchmark forecasts with Bitcoin-attested proofs: T2, T3 (forecast and ratio), T5, T9 and S8.
  - Literature benchmark T10 has a specification only; there is no forecast yet, so a proof is pending.
  - Registrations proved by pushed commits only, with no timestamp proof: E-155 (G1), T3 and T3b (shelved layer) and E-181.
  - Fresh cases (Raleigh, Grand Rapids): drafts only on this date. Both were then pre-registered from model-freeze-3; both proofs were upgraded to Bitcoin attestations and pushed (7ae88bd2) before each case was scored once (D-281).

# Sealed Retrocast Cases: Literature Sightings

While reading D'Amico, Soltas & Wang (working paper, September 2026) for the permit shot clock lever (E-080), the assistant had the paper's city table on screen; it has rows for three sealed retrocast cases (Raleigh, Grand Rapids, Spokane). Each row pools permit counts, permits per 10,000 people and unadjusted permit durations over the city's coverage window to 2025, across all new housing types, from city permit records. A light sealing review (D-118) found that no scored measure (units in 2–4 unit buildings in the post-reform years, Census Building Permits Survey) can be recovered from these rows, and that no value from them was recorded or used in any fit. Details are in each case's exposure table in `validation/retrocasts/fresh_cases.json`. Paul accepted that verdict for all three cases on 2026-10-17; none was relabelled.

**E-105 seal slip (2026-10-17, D-142).** The baseline-bias diagnosis as first committed (a39ed92) read the national county permit table without the seal helpers and built, for each state and back-test origin, sums of county 3-year and 15-year mean permits. For origins 2018, 2019 and 2020, Michigan's sums included Kent County's (26081, Grand Rapids) 2018–2020 permits; they were used in memory only, to form county shares for one pooled national correlation. No Kent-only value and no Michigan figure was printed, displayed or read. It was fixed before E-105 was pre-registered (4cfe0c9); the only effect was 0.001 on one pooled figure. State sums in that script now refuse any sealed county-year (pipeline/sealed.py `assert_unsealed_years`, tests in tests/python/test_sealed.py). In the same task the helper printed national annual permit totals for 2000–2025 over all counties without the seal filter; each total includes the sealed counties' post-seal years (Kent, Wake, Durham, Spokane County, Montana), and no county or state figure was printed. Both are recorded in the Grand Rapids exposure table (the national totals also in Raleigh's) in `validation/retrocasts/fresh_cases.json`; Paul, 2026-10-17: Grand Rapids stays a fresh case with full disclosure (after a check that no Kent-specific value reached any fit and that the only numeric effect was 0.001).

Paul, 2026-10-17: Grand Rapids and Raleigh stay fresh cases, with the national-totals exposure disclosed: the national annual totals printed in the E-105 task (which include Wake, Durham, Kent, Spokane County and Montana post-seal years) are disclosed here and in both cases' exposure tables. Since D-151, sealed county-years are excluded from national, regional and state aggregates by default; opting out needs an explicit flag with a reason and is logged.

# No-Inspection Rule: Washington, North Carolina, Michigan, Montana (D-157)

**Production sealing is deferred.** The production state forecast (cli/run.ts) still sums every county-year, so its outputs for Washington, North Carolina, Michigan and Montana include the sealed fresh cases' post-reform county-years (Spokane; Raleigh with Wake and Durham; Grand Rapids with Kent; Montana). Back-tests and fits drop those county-years (D-087, D-151); the production forecast does not yet (D-151 trial, held).

**The no-inspection rule (Paul, 2026-10-18; lifted for these four states on 2026-10-24, D-284).** Until the fresh cases are scored, nobody reads, prints, summarises or screenshots production outputs (county outputs and state totals) for these four states; tools show only hashes or pass/fail for them; app, document and screenshot work uses other states; red-team and review agents do not read those states' outputs. The list is validation/no_inspection.json. Golden tests store and print salted hashes for them, the all-states health check and scorecard keep pass/fail only, cli/run.ts suppresses its terminal summary for them (the JSON file is still written for the golden tests; a logged override exists for authorised scoring only), and the app build fails if a bundle holds one. Committed records that held such values (experiment records and golden comparisons, D-151's trial figures in DECISIONS.md) were redacted to hashes with the note "withheld under D-157 (no-inspection rule); value hashed" (73 values; hash map without values in validation/no_inspection_redactions.json), and a guard test stops new records from adding them. Frozen pre-registered records (the T9 literature-benchmark forecast) and git history before the rule still hold them and are covered by the rule. The hashes are salted only with the state and location, so a small value could be recovered by trying candidates; doing so is inspection under the rule. **The rule was lifted for Washington, North Carolina, Michigan and Montana after the fresh cases were scored (D-284); the Spokane and Montana reserve seals are kept.**

**Exposure before the rule.** Before the rule existed (2026-10-18), the coordinator relayed to Paul in chat the five-year baseline P50 state totals for Washington, North Carolina and Michigan, with and without the production seal, as the impact of sealing run.ts; Montana showed only "fails". They were production totals over all forecast years, not post-reform outcomes, and nothing fed a fit. While implementing the rule, the assistant also displayed D-151's row in DECISIONS.md, which records those trial totals; nothing was recorded or used.

# FEMA Data Terms (OpenFEMA and National Risk Index)

This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA (NFIP policies, https://www.fema.gov/api/open/v3/NfipPolicies, v3). This product uses the Federal Emergency Management Agency's National Risk Index dataset API or downloadable datasets but is not endorsed by FEMA (NRI v1.20, county table, bulk download). FEMA's NRI terms say users "agree not to reverse engineer, decompile, or attempt to access or derive the underlying datasets, structures, or information from these datasets" and "will cease using the data and destroy any copy you may have if requested by FEMA"; OpenFEMA's terms ask users not to re-identify individuals or publish facts that could identify them (https://www.fema.gov/about/openfema/terms-conditions). How Glassbox complies (D-055):

- **Fetched at run time, never committed:** raw FEMA files and API pages live only in `data/raw/` (git-ignored). Committed test fixtures hold only county-level aggregates or published county values.
- **County aggregates only:** NFIP results are published by county × occupancy × flood-zone group, with cells under 10 policies suppressed. Only published NRI county values are used; nothing is backed out.
- **One-command purge:** `make purge-fema` deletes every cached FEMA file and every table built from one, so a deletion request can be honored at once.

# Freddie Mac PMMS: One Terms-Check Fetch, Not Used (E-129, D-162)

While checking the terms of Freddie Mac's Primary Mortgage Market Survey as a possible market-rate source for E-129 (2026-10-17), the pipeline's downloader (`pipeline.http`, project User-Agent) fetched the PMMS web page, the Freddie Mac terms page and the PMMS historical weekly workbook once each. Freddie Mac's Terms and Conditions (updated 2026-09-11) bar automated access to its site content without express permission and bar redistributing, publishing or commercially exploiting its Data without a written license. The workbook was deleted unopened, no PMMS value entered any file, fit or result, and PMMS is not a source of this project. E-129 uses FHFA's National Mortgage Database aggregate statistics (federal, public domain) instead.

# Freddie Mac Multifamily Page: One Script Read, Removed (D-237 amendment, D-250)

On 2026-10-20 the lending-guide citation check (`pipeline/citation_check.py`) read Freddie Mac's multifamily product snapshot, its robots file and its terms page once each through the project's downloader, to confirm the 1.25 debt coverage and 80% loan-to-value figures by pattern. Freddie Mac's terms bar automated access (read by hand 2026-10-21, D-249), and Paul's ruling of 2026-10-21 (D-250) is that Freddie Mac is stated in our own words, not quoted, and never fetched by script. The check and its record were removed; nothing from the page is stored, the figures were only stated; and the source guard now refuses every Freddie Mac host. **Stored copies deleted (2026-10-21).** The check read the page in memory and kept no file: a search of the integration checkout's `data/` (raw files, cache, release archive bytes and bandwidth records) and of the archive manifest and per-source records found no stored bytes and no entry for any mf.freddiemac.com or www.freddiemac.com URL, so no file needed deleting. The only stored traces were the check's result records in `validation/citation_checks.json`, now removed from the current files: the product snapshot's SHA-256 `74658276c750bee27b33faa52931aeaeb9d8f96c290b5b17d1eb565173c814ec` and the SHA-256 of the reviewed terms-page excerpt `1319c518be4d3fff9fabfc331aabf4aa0dee2eab092a97ce53be68b01bb5e6bb`. Earlier commits still hold those two hashes (history is not rewritten); they identify bytes that no longer exist anywhere in the project. The separate E-129 terms-check fetch of 2026-10-17 is described above and is not part of this deletion.

Each figure has an allowed second source (12 CFR 43.17 and 12 CFR Part 34, Subpart D, Appendix A) except the mortgage-spread statistic, for which none was found; that statistic was then re-derived from FHFA data (D-256, below).

# Mortgage Spread Re-derived from FHFA Data (D-256)

**What was wrong.** The mortgage spread the value gap adds to the 10-year Treasury yield (assumptions/value_gap.yaml, `vg_mortgage_spread_over_10y`) was derived from Freddie Mac's weekly mortgage survey as distributed through the St. Louis Fed's FRED service. Both are restricted sources for this project (Freddie Mac's terms bar automated access; FRED's terms restrict caching and reuse), so the figure should not have rested on them. The T1 owner-occupant spread (turbo/assumptions/t1_judgment.yaml, `t1_owner_mortgage_spread`) was a labelled judgment pending Paul, with the same central value; its citation already said a public-domain FHFA source should replace it. Paul approved taking it from the same derivation (2026-10-21).

**Fix (2026-10-21, Paul's ruling).** Both parameters are now derived from the Federal Housing Finance Agency's National Mortgage Database (new residential mortgage statistics, national, quarterly; U.S. Government work, public domain): the average contract rate on all new home-purchase loans minus the mean 10-year Treasury par yield of the same quarter, 2000Q1 to 2025Q4 (104 quarters). The range is the 5th percentile, the median and the 95th percentile, each rounded to 0.1 point (pipeline/mortgage_spread.py; validation/mortgage_spread.json). The NMDB file was fetched through the project's downloader and source guard on 2026-10-21 and kept in the release archive with its date and SHA-256 (6f1a55e488fea88d3388c5272be78b2cfe1a0b347077d62d44912733af8f52bc, the same bytes as the copy fetched for E-129 on 2026-10-18). NMDB covers every year the model adds the spread to: production and T1 use the 2025 Treasury average, the retrocast cases 2012 to 2022, the T3 origins 2012 to 2021. The current year's partial Treasury average is not used, and nothing is carried forward.

| Parameter | Old (min / central / max) | New (min / central / max) |
|---|---|---|
| Value gap mortgage spread (percentage points) | 1.5 / 1.8 / 2.6 | 1.6 / 2.0 / 2.6 |
| T1 owner-occupant spread (decimal) | 0.012 / 0.018 / 0.028 | 0.016 / 0.020 / 0.026 |

**Limits.** NMDB publishes no rate by loan term. The average includes 15-year fixed-rate and adjustable-rate loans as well as 30-year loans, which pulls it below a 30-year fixed rate, most in 2004 to 2006 when adjustable loans were common. NMDB rounds the rate to 0.1 point: the median spread (2.04) is 0.01 below the cut that would make the central value 2.1. The spread is one constant pooled over 2000 to 2025, so the retrocast cases and T3 origins use quarters published after their start dates, as the old value did.

**What moved.** A higher spread lowers the price a household can afford, so the value gap's affordable prices, value ceilings, gaps and rehab figures changed, and with them the lens check "Can a local buyer finance it" (shown in the full briefs, each by 0.01), the T1 owner channel (validation/turbo/t1_slice_42.json, t1_slice_33.json; Pennsylvania median 2,709 to 2,640 owner-commissioned homes a year) and, through it, the T2 zoning slices (t2_slice_42.json, t2_slice_33.json; totals move by about 1% at most). Production permit forecasts, scenario increments and binding constraints did not change. The goldens were re-accepted under D-256 (a disclosed source fix, not an experiment); the field diff is validation/d256/golden_diff.json.

# Sensitivity Panels Republished: Cache Key Fix (D-254)

**What was wrong.** The model keeps each sensitivity panel (tornado bars and variance shares) in a build-time cache keyed to the code, assumptions, tables, draws, pins and shocks, but not to the other run flags. Runs with different flags therefore shared one key, and whichever ran first built the panel the others published:
- **Current-law run, E-177 regeneration (e273f9dc, 2026-10-21).** The SB 1346 bill run (`--exclude-places` Philadelphia and Pittsburgh) built the Pennsylvania panel first, and the current-law run, its full briefs, the Policy Scenario Comparison and the app's current-law, fee and missing-middle choices published it. With the two cities outside reform reach the scenario results were lower: parking at the low cost setting 710 instead of 1,152 homes, development fees 10,105 instead of 13,067, missing middle 3,955 instead of 4,081, ADU 2,363 instead of 2,399. Baseline rows and transit bars were unaffected.
- **HB 2186 run, every regeneration from 8e8e4c3a (2026-10-18) to e273f9dc.** It published a panel built by another run (the SB 1346 run's, or the current-law run's).
- **The app's choice runs.** They read whatever panel the shared key held.

The SB 1346 run's own panel did not change. Headline forecasts and scenario increments were never affected: they are computed in each run, not cached.

**Why the number check did not catch it.** R14 checks that every number in a brief matches the committed run file it cites. The briefs and the run files agreed; the run files carried the borrowed panel, and nothing checked which run built it.

**Fix (2026-10-21).** Every run flag now enters the cache key except those the key already covers (state, draws, pins, shocks, economy) and those that only say where files go or how the cache is used (cli/run.ts). Each panel records the flags of the run that built it and each run records its own; R14 (tools/brief_check.py) fails any published run whose panel was built by another run, and the app bundle build refuses one (tests/python/test_brief_check_panels.py, tests/model/sensitivity-key.test.ts). The published runs, briefs, comparison and app bundles were regenerated at the base commit with a fresh cache; goldens are unchanged. The current-law panel now equals the one published before E-177 (c12cd97b). The same regeneration refreshes the dated-rules metadata of the T1 and T2 slices (D-248) and records the frequent-bus-stop table in each run's provenance (D-247). Every published sensitivity number that moved by more than 10% or more than 100 homes is listed, old and new, in validation/d254/large_shifts.json with its cause: 264 from the E-177 regeneration, 24 from the HB 2186 run's borrowed panels since 2026-10-18, 75 from the app's choice runs.

**Known limit.** For flags that name a file (`--baseline-anchor`, `--baseline-cycle-drift`, `--baseline-metro`, `--baseline-split`, the lock-in stress parameters) the key holds the path, not the file's contents, and the place table that `--exclude-places` reads is not in the key; editing such a file without a new path can still reuse a panel. Deleting outputs/cache before a regeneration avoids it.

# Model v2 Bug Fixes and Vintage Labels (D-245)

- **P1 fix 2a (2026-10-21):** a code comment in turbo/src/options.ts claimed that option margins are never ranked across builder types. The shelved choice layer's nests and the T4 diagnostic do rank them. The comment was corrected; no output changed (golden diff none: validation/d245/golden_diff_fix2a.json).
- **P1 fix 6 (2026-10-21):** the shelved developer-choice layer's T3 and T3b back-tests used five inputs published after their origins (owner rate, FHFA land version 4.0, return premiums, pooled fees, builder split). Their results are labelled "revised-history diagnostic" (validation/turbo/layer_vintage_labels.json); their verdicts (not adopted) are unchanged. No output changed (golden diff none: validation/d245/golden_diff_fix6.json).
- **P4 vintage audit (2026-10-21):** every back-test origin and tuning retrocast behind the baseline back-test tables, the cycle-bias figures, humming criteria 1-4, the calibration card's retrocast rows, T3, T3b and the district split (E-177) used at least one input published after its information date (for example the 2020-2024 ACS, the 2024 Gazetteer, baseline settings tuned in October 2026, revised employment and price series). Those results are labelled "revised-history diagnostic": they show how the method does on revised history, not what it would have reported at the time (docs/P4-VINTAGE-AUDIT.md; validation/vintage_register.json). Their verdicts are unchanged.
- **Validation wording (2026-10-21):** the Overview, the briefs and the calibration card now say the method was "back-tested on revised historical data": some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project. The blind cases (Raleigh, Grand Rapids) use as-published permits, rates, credit and Census survey releases, but revised employment, price, hazard and insurance tables and parameters set in 2026 (docs/P4-VINTAGE-AUDIT.md §7).

- **TOD provenance fix (D-247, 2026-10-21):** the transit scenario counts frequent bus stops from the GTFS table as well as rail stations. A missing table used to give rail-only results silently, with nothing in the run file to show it. Every run now records the table's checksum or its absence, a run without it stops, and a run deliberately made without it is labelled and never published. No published number changed (golden diff none: validation/d247/golden_diff.json).

# Dated Rules Register (D-248)

The building-code, accessibility and lending rules the model relies on are listed with their effective dates and official citations in validation/rules_register.json (docs/P3-RULES-REGISTER.md). Sources are U.S. Government, Pennsylvania and New Hampshire official texts, fetched through the source guard and kept in the release archive. Fannie Mae materials are excluded (their terms bar AI use); Freddie Mac's terms bar automated access (reviewed again 2026-10-21; its terms page was read once and not archived), so no Freddie Mac material is used; model-code (ICC) text was not fetched. Four rules have no allowed source and are listed as not sourced.

# Known Limit: Missing-Middle Cost Scaling (D-251)

Missing-middle construction cost is scaled from single-family permit values: Portland's cost range per home is scaled by each county's Census permit value per single-family home relative to Portland's, not by the value per home in buildings of 2–4 homes (docs/P1-TRACE-AUDIT.md item 7). Correcting the cost alone would raise missing-middle results, because in most counties buildings of 2–4 homes are permitted at lower values per home, relative to single-family homes, than in Portland. Since missing middle already runs high, other defects dominate the overstatement: no lot inventory shared across reforms, uptake borrowed from single-family evidence, and revenue from rents of existing homes. Production is unchanged. The correction is part of the rebuilt developer-choice layer (P6), where the 2–4 unit cost basis is paired with matching product revenue (smaller homes, new-unit rents) and never applied alone (Model and Assumptions limit 46).

# Known Limit: ADU Rate Base (D-252)

California's ADU rate is measured per detached home but applied to lots with room for an ADU. The calibration divides California's ADU permits by single-family detached homes; every county applies the resulting level to its eligible lots with room for a detached unit. In California's calibration counties there are about 3% fewer lots with room than detached homes, so today's ADU state totals are likely low: about 3% (likely more, since the calibration leans toward dense coastal counties with less room), or, if the level were applied to detached homes instead, −1% to +12% by state (Pennsylvania about +10%); individual counties would move within about ±3% either way (validation/p2_adu_base/diagnosis.json, development data, homes-only weights). The code comment now describes the code; the code fix is a P2 model change to be registered as an experiment when scheduled (Model and Assumptions limit 47).

# Phase B: Shared Lots for Combined ADU Results (D-288)

A disclosed post-freeze accounting fix, not a validated model change. Results that combine ADU types (the all-types headline of HB 2186 and SB 1346, and the same setting elsewhere) now put every type on one lot inventory per county and draw, so a lot is counted once and takes at most one ADU; each type keeps its own tested rate, and no payoff ranking decides between them. Single-lever results, the blind tests, the registered retrocast records and every registered score are unchanged; a retrocast's shared-lot figure is shown only as a labelled diagnostic. The before/after list (validation/phaseB/before_after.json) awaits Paul's approval before published briefs and bundles are regenerated.

# Known Limits Closed as Disclosures; P2 Items Deferred (D-266)

Three accounting simplifications are disclosed rather than changed (Model and Assumptions limits 48-50): a bill's reach is its direct legal exposure only, with no spillover line; the builder capacity limiter is fixed at 1 for ADUs and missing middle; and results that combine reforms add standalone effects instead of drawing on one shared lot inventory. Eleven P2 repairs (the shared site inventory, the ADU rate base, parking by building type, the three ledgers, and seven uptake and reconciliation items), with P5 and P6, are recorded as future work: each can only be adopted on reform-episode evidence, and the frozen episode register (D-264) holds 7 eligible held-out episodes, one short of the 8 protocol v2 requires. No production number changed.

# Known Limit: Enacted Laws Still Rolling Out (D-268)

Production's current-law forecasts do not separately model enacted laws still rolling out at the forecast date. Current law is each county's recent permit level carried forward, so a recently enacted law counts only as far as its early years already show in 2023–2025 permits; New Hampshire's ADU law is the one encoded law, and it nets the ADU increment only. This matters mainly in states with recently enacted laws, such as New Hampshire, not in Pennsylvania. The current-law bridge that would add each law's remaining ramp-up (docs/P2-BRIDGE.md) is disclosed future work: its validation test could not reach a pass under protocol v2 (7 held-out reform episodes of the 8 required), so it was not registered, scored or adopted (E-180). Model and Assumptions limit 51.

# Fresh Cases: No ADU Component; Grand Rapids Parking (D-257)

The two fresh cases (Raleigh, Grand Rapids) were forecast without the ADU component and scored once (D-281). Production computes the ADU rate from California HCD Annual Progress Report permits, of which only today's revised file is held: nothing was published before Grand Rapids' cutoff (2018-12-17), and one attempt to obtain the as-published 2018-2019 files for Raleigh from the Internet Archive stopped at the terms step, because the Archive's terms page could not be read by script (no data query was sent; validation/fresh_adu/wayback_attempt.json). Paul's ruling asks for the disclosure that omitting the ADU response would likely bias the forecasts low; as built, the scored with-reform 2-4 unit total has never included an ADU term, so the omission changes no scored number, and any low bias is limited to ADUs that Census records as new 2-4 unit buildings (likely small). Paul then ruled (D-261) to skip the Internet Archive: the coordinator's browser reading of its terms (access 'granted for scholarship and research purposes only') was the basis for not proceeding, and no Wayback query was ever sent. From the ordinance text (D-261): Grand Rapids' reform changed ADU rules in part (the text presented for adoption on 2018-12-18, taken from the case record as Ordinance 2018-69; Chapter 61 Sec. 5.9.03.A, B, D.2, E, G, K: the district's minimum lot size in place of 5,000 sq ft, a detached-ADU height rule, a doubled floor area for a second-floor unit, a 40% size limit in place of 25%, a short-term rental bar; one ADU per lot, owner occupancy and special land use approval kept). Raleigh's changed ADU rules in part too (D-265): TC-5-20 (Ordinance (2021) 263 TC 451), Section 2 (UDO 1.5.2.F.2: one ADU per lot regardless of minimum lot size, lot area and site area designations) and Section 3 (the duplicate sentence struck from 1.5.2.B); ADUs themselves were legalised earlier (TC-3-17, TC-16-19). The ordinance file was downloaded by hand with Paul's written approval after the source guard refused its host; that one request to the City of Raleigh's file host sent a User-Agent containing an email address, against the project's rule of a project identifier only in request headers (D-265). Grand Rapids' parking uses production's default requirement (1.5 per home, uniform 1.0-2.0), because production cannot apply the ordinance's two values by building type (2.0 two-family, 1.5 multiple-family, Chapter 61 Table 5.10.04.C); both are recorded as unused facts; since the default is below the two-family value, the missing-middle estimate is likely a little high on that account; a per-building-type requirement is its own registered experiment. Pre-registration drafts: validation/fresh_adu/; nothing is pre-registered before model-freeze-3.

**How the ADU component is left out (D-275).** The as-of run takes the named option `--fresh-without-adu` (cli/fresh-no-adu.ts), added for this purpose with Paul's approval. It is accepted only for a fresh case whose as-of California ADU table is truncated_current (both cases), which D-255 bars from setting a pre-cutoff ADU rate; every other run refuses it. It does not read the California ADU table and sets the ADU uptake level to zero, so the run's ADU outputs are zero and are not estimates. The run records this in its provenance (`as_of.adu_component`), and the option is part of its reproduce command and run ID. A test runs the Minneapolis retrocast, whose outcomes are already open, with and without the option: the scored 2–4 unit with-reform total and every non-ADU result are byte-identical.

**Comparison cities for the fresh-case effect estimate (D-277).** Places under their own middle-housing, ADU or lot-size reform are left out of the comparison pool (validation/retrocasts/fresh_donor_exclusions.json). Two of them are left out although their reform could not be checked against its official text: Chicago (the 2021 additional dwelling units pilot; the city's website refuses scripts, so the source guard did not read it) and Gainesville, Florida (the 2022 change to its single-family zones, repealed in 2023; no official text was found). Paul ruled to exclude both conservatively. Texas SB 15 (2025) leaves out the 19 Texas cities it covers, identified from the Census Bureau's 2020 estimates base as a proxy for the census count. Arlington, Virginia, and Bloomington, Indiana, are left out through their county-level permit records (Arlington County; Monroe County, Indiana, which may cover more than Bloomington). A comparison city without a permit record in every scored year is dropped before the list is fixed, judged from which places appear in the scored years' files, not from any permit count.

# GTFS Provider Terms: Disclosed Bug Fix (D-272, D-278)

**What was wrong.** The terms check for the GTFS feeds behind the frequent-bus-stop table (D-241) read only the Mobility Database catalogue. It never opened a provider's own terms, so the 723 of 1,155 feeds the catalogue said nothing about passed on silence (517 of them kept), Denver RTD among them, although our own register flags Denver's terms as click-through. Paul's ruling was to skip any feed that needs a login, API key or click-through licence, and to record the basis per feed.

**Fix (2026-10-22).** Each provider's own terms are now looked up and read before its feed is fetched (adapters/national/gtfs_provider_terms.py): the agency's site from FTA's NTD reporter record, same-site GTFS, developer, open-data and terms pages, the site's sitemap and a few fixed paths, one hop only, every page through the project's source guard. Under Paul's rule (D-278) a feed is skipped when its provider's terms require a login, API key, click-through or developer/licence agreement, or bar redistribution or derived use; otherwise it is kept, on the provider's open statement or on FTA's public-domain basis, and only when the provider is on FTA's list of NTD reporters. Each feed's basis (terms URL, SHA-256 of the text read, date, finding) is in validation/gtfs_feed_basis.json. The same change applies the AI-agent robots rule and robots Crawl-delay to every download the pipeline makes (H24), not only the law corpus.

| | Before (D-241) | After (D-278) |
|---|---|---|
| Feeds kept | 790 | 709 |
| Feeds with frequent stops | 121 | 89 |
| Frequent stops | 26,717 | 10,113 |
| Pennsylvania TOD, five-year median | 11,427 | 11,427 |
| New Hampshire TOD, five-year median | 72 | 60 |

**What moved.** Only the TOD benchmark. 19 of the 47 states open to inspection moved, all down; the largest change is Texas (16,598 to 7,977). The four no-inspection states pass the all-states health check (values withheld, D-157). Goldens were re-accepted under D-272 (validation/d272/golden_diff.json).

**Limits.** The terms are read by pattern matching on page text, not by a lawyer, so a page can be misread either way; it leans towards skipping when a bar's words sit near the data. Pages that render only in a browser read as empty, so their terms count as not found and the feed is kept on FTA's basis. The feeds were downloaded again on 2026-10-22 and 23, so feed versions differ from those behind the D-241 table; a feed whose host fails with a transient error (5xx, timeout, dropped connection) uses its newest archived copy, recorded with its date and SHA-256 (12 feeds); 20 such feeds had no archived copy and are skipped until a later rebuild. Pennsylvania's TOD is unchanged because Pennsylvania had no frequent bus stop before or after (its TOD comes from rail stations). Copies of the terms pages read on 2026-10-22 by the first lookups are in the git-ignored release archive and were reused; some of their manifest rows were not kept (two more, for a page whose address names a restricted source, were removed), and the per-feed hashes in validation/gtfs_feed_basis.json are the record.

# Pennsylvania Transit: Frequent-Bus Stops Not Included (D-279)

Frequent-bus stops are not included for Pennsylvania (SEPTA and Pittsburgh Regional Transit feeds unavailable under an open licence); transit-oriented results count rail and other stops only. Both agencies' own feed terms carry a licence agreement, and no official channel publishes either feed under an open licence free of an agreement: the Western Pennsylvania Regional Data Center's copy of PRT's feed is labelled Creative Commons Attribution but sits behind the data center's click-through Data Use Agreement; OpenDataPhilly lists SEPTA's feed with no licence; DVRPC holds SEPTA routes and stops only. Each search is recorded on the feed in validation/gtfs_feed_basis.json. Pennsylvania's transit-oriented benchmark (11,427 homes over five years, range 4,126–20,532) is unchanged; no other Pennsylvania feed has a route at 15 minutes in both peaks.

# Retrocasts: Override Settings, Not Production (D-252)

The six scored retrocasts (California ADUs, Minneapolis, New Hampshire, Portland, Houston, Austin) ran with retrocast override settings, not production settings. Minneapolis, Portland and Austin replaced the missing-middle rate (a projection-based mode of 4, or a year-one-based mode of 5, against production's 2), its anchor share, ramp, hard cost, soft cost, fees and σ, and added a city single-family-only share; California and New Hampshire replaced ADU cost, ramp, home-value elasticity and σ and added pre-2017 ADU rates; Houston added every lot-size setting. The full list per case is in validation/retrocasts/override_settings_labels.json and each calibration-card entry. Earlier verdicts stand, with labels only. From D-252 a retrocast runs on production settings only: an overlay that changes a setting, or a --set pin on a setting other than the challenge's scenario definitions and the start year, stops the run unless the explicit `--override-settings "<reason>"` flag is given, which stamps the run "override settings, not production"; such a run is refused for pre-registration, scoring, the briefs and any validation record. Rerunning the city retrocasts on production settings is deferred (Paul, 2026-10-22; D-273). So no past reform has yet been scored on the settings the published results use (Model and Assumptions limit 52), and every "How tested" line in the briefs now says so.

# Pre-Freeze Disclosures and Deferred Checks (D-273)

These are disclosures only. No model number changed.

- **Fresh-case rule.** Raleigh and Grand Rapids were scored once under the original fresh-case rule (D-083), with validation protocol v2 shown beside it (D-243): both fail, running high (D-281).
  - The difference-in-differences gate (D-084) is kept as registered, and its design tends toward "inconclusive". Its pre-trend test compares the largest pre-reform swing over a long window, often spanning the 2005–2009 bust, with half the smallest post-reform effect. Few cases pass that test (limit 62).
- **Retrocasts on production settings.** Rerunning the city retrocasts on production settings is deferred (limit 52; see the retrocast section above).
- **σ.** σ, the spread of project returns, decides the fee, parking and other cost-lever results, and it fails its literature check. The model's central response to cost, and the middle 90% of its draws, lie below the lowest of four long-run US estimates; only single low-σ draws reach them. σ is fitted across California counties and is not estimated as a cause. It is disclosed, not re-centred (limit 54).
- **Parking cost.** The parking result reflects cost-per-space draws whose median, about $20,600, is about twice the stated central of $10,000. The cost is disclosed, not re-centred (limit 55).
- **Ranges.** Ranges are parametric only: they come from assumption ranges inside one model structure. Structural alternatives can fall outside them, such as the held missing-middle re-tune (E-074) and carrying the baseline's full past bias forward (limit 53).
- **Missing middle.** In the P1 trace audit, no 2–4 unit building cleared the return hurdle in any Pennsylvania county, even where such buildings are permitted. This is why the developer-choice layer (T4) stays internal and is not used in any published result (limit 56).
- **District allocation.** E-181 was validated on all permits, given the actual county totals, not on reform increments. District ranges for the homes a reform adds are likely too narrow (limit 57).
- **Baseline range mapping.** Errors are measured on log(homes + 1) but applied to the median without the + 1. Testing the consistent mapping is deferred (limit 58).
- **Zoning layers with terms pending.** Two Pennsylvania layers, Snyder and Union counties, were used as zoning siblings although their terms were still marked pending (limit 60). Removed under D-334 (2026-11-07); see "Inputs Whose Terms Never Cleared: Removed" below.
- **Site lens.** The Site lens reads lot size only. Terrain is not assessed (limit 61).
- **Transit-oriented prior.** The transit-oriented rate's range rests mainly on Auckland. Null results set only its lower end, and its ramp has no entitlement delay, so it likely leans high (limit 59).
- **Survey readings.** Market-context readings from surveys are shown without standard errors (docs/DATA_PROVENANCE.md, "Market context readings").
- **Fiscal effects.** Local fiscal effects (tax revenue, school and service costs) are not estimated. Every brief now says so.
- **Forecast ledger.** `validation/forecast_ledger.jsonl` is an append-only record of each published forecast's run ID, date, file SHA-256 and model code hash (`python -m pipeline.forecast_ledger`, checked by `make test`).
- **Wording.** The law package's durability scan is described in the briefs as a scan for "limiting practices", local practices that can blunt a permission. Labels quoted verbatim from the law package's and lens register's records keep their recorded wording.

# Inputs Whose Terms Never Cleared: Removed (D-334)

Paul's standing rule is that a source whose access rules or terms are not clearly open stays out until it clears. Under D-334 (Paul, 2026-11-07) every such input is dropped from the model, and every output that used one is remade.

**Removed.**
- **15 Pennsylvania rows of the D-042 parcel-count truth set** (validation/eligible_lots_truth.json, field `removed_d334`): restricted (Cambria, Franklin, Lancaster, Mercer, York), needs ruling (Allegheny, Centre, Crawford, Dauphin, Snyder, Union, Washington) and not reachable (Blair, Erie, Mifflin). They were kept at model-freeze-3 and disclosed as one known terms limitation (D-302, limit 67). Carbon, read for D-302, cleared and stays; its row holds no counts.
- **Everything read through WPRDC.** Its site data-use agreement is a click-through with an indemnity (D-299). Allegheny's truth row above, the downtown Pittsburgh and Allegheny County office parcel counts in validation/office_stock.json (a scale check for the off-by-default office-conversion lever; no lever value came from them) and the WPRDC query code in pipeline/office_stock.py are removed, and pipeline/access_extra.yaml no longer lists the WPRDC host (limit 68).
- **The Snyder and Union County zoning layers** (terms never read, limit 60), used as zoning siblings for other Pennsylvania counties, and the stored figures of the restricted York County layer, which was already not used (validation/zoning_siblings.json, field `removed_d334`).

**What changed (model-freeze-3, then now).** Eligible-lot validation: lot-count tuning counties 193 to 190; hide-one-county typical error 4.91% to 4.95% (suburban 3.24% to 3.03%, urban 11.12% to 10.94%); hiding a whole state 5.84% to 5.84% (urban 11.12% to 10.33%); eligible_k_suburban 0.9594 to 0.9619; eligible_k_urban 0.9007 to 0.8906 (rural unchanged at 0.9034); between-state variance 0.006472 to 0.006571; lot-room counties with acreage 242 to 239. The urban lot-count class now sits at the minimum pool of 5 when Massachusetts is held out. Lot-size cap bins (lever 2): urban counties 9 to 8, suburban 77 to 76. Pennsylvania zoning siblings for the borrowing check 6 to 4 (typical error 0.045 to 0.049). Published Pennsylvania estimates (five-year homes, 80% range, relative to current law): ADU benchmark 1,812 to 5,701 (median 3,325) becomes 1,814 to 5,729 (median 3,329); missing middle 2,959 to 9,720 (median 5,745) becomes 3,009 to 9,762 (median 5,823); HB 2186, all ADU types, median 7,084 to 7,153; SB 1346 median 6,924 to 6,987; HB 2185 median 6,197 to 6,288. New Hampshire missing middle median 719 to 712. Current-law baselines do not change. Every published run, brief and app bundle is remade; R14 checks every figure against its run.

**What is not rescored.** The scores made once at model-freeze-3 (the locked test set, where York was one of the scored lot-room units, the blind tests, the retrocasts and the calibration card) were computed with these rows. Rescoring would reopen the locked and sealed sets, so they stay as records.

**Listed for a ruling, not removed.** Inputs whose terms carry an indemnity or no stated licence but were classed open or usable by an earlier review: PASDA's distribution liability (the user indemnifies the distributors) on every PASDA dataset; the City of Philadelphia licence (as-is, hold-harmless, the City reserves its rights) on OpenDataPhilly data; New Hampshire town zoning layers with no stated licence (Keene, Peterborough). The ADU transfer cells (Oregon city reports and New Hampshire town reports, limit 65) were never cleared; removing them needs a new prior, which is a model change, so they are disclosed and listed for a ruling.

# E-185 Deferred, Not Scored (D-334)

E-185, the test of the Part A eligible-lot stack, stays unscored. Its registration needs one independent human reviewer for about 1,020 lot hand-checks, and none is available: an agent cannot be shown the lots blind, and under the counts-only rule it cannot fetch parcel records. A3 and A4 are INSUFFICIENT EVIDENCE by construction (8 test counties against a minimum of 10), so E-185 could not pass in any case. Nothing is unlocked or drawn; the scoring plan (docs/E185-SCORING-PLAN.md) stays at phase 1. Every Part A figure in the repository and the app is labelled "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)" (limit 70). The published estimates do not use the stack.

# Dependency Licenses

All dependencies are checked automatically by `make rules-check` (R2) against an allowlist of permissive licenses (MIT, Apache-2.0, BSD-2/3-Clause, ISC, 0BSD, Python-2.0, Zlib). The SBOM is the source of truth; CI produces CycloneDX SBOMs on every push. The table below lists the main direct dependencies only; the SBOM lists every package with its license.

| Dependency | License | Runtime or dev-only | Notes |
| ---------- | ------- | ------------------- | ----- |
| polars | MIT | runtime (pipeline) | dataframes, Parquet |
| PyYAML | MIT | runtime (pipeline) | YAML |
| openpyxl, et_xmlfile | MIT | runtime (pipeline) | reads FHFA's and Treasury's Excel files |
| pypdf | BSD-3-Clause | runtime (pipeline, Rules Gate) | reads PNNL's county climate-zone table; R5 reads PDF fixtures |
| hyparquet | MIT | runtime (model CLI/app) | reads Parquet in JavaScript |
| yaml | ISC | runtime (model CLI/app) | reads assumption files |
| pytest, pluggy, iniconfig, pytest-socket | MIT | dev | tests |
| packaging | Apache-2.0 OR BSD-2-Clause | dev | via pytest |
| Pygments | BSD-2-Clause | dev | via pytest |
| pip-licenses, wcwidth | MIT | dev | license check |
| prettytable | BSD-3-Clause | dev | via pip-licenses |
| typescript (+ platform binaries) | Apache-2.0 | dev | type checking |
| @types/node, undici-types | MIT | dev | type definitions |
| react, react-dom, scheduler | MIT | runtime (web app) | user interface (`app/package-lock.json`) |
| maplibre-gl | BSD-3-Clause | runtime (web app) | maps; no basemap or tile server. Its small helper packages are BSD-2-Clause, BSD-3-Clause, ISC or MIT (some carry a `@mapbox/` name: geometry and protocol helpers under those licenses, not Mapbox GL JS, which R12 bars) |
| vite, rollup, esbuild, postcss (+ platform binaries) | MIT | dev (web app build) | static build of the app |
| @types/react, @types/react-dom, @types/geojson, csstype | MIT | dev (web app) | type definitions |

The full list, every package in `package-lock.json`, `app/package-lock.json` and `uv.lock` with its license, is in [GATE-DRY-RUN.md](GATE-DRY-RUN.md) (160 packages, all on the allowlist, 2026-11-07). `packages/law` and `packages/lenses` declare no dependencies.

# Tools Outside the Lockfiles (not shipped)

These run beside Glassbox; none is imported by its code, shipped with it, or needed to set up, test or run the model or the app.

| Tool | License | Used for | Who runs it |
| ---- | ------- | -------- | ----------- |
| uv | MIT OR Apache-2.0 | installs Python and the pinned packages | everyone (`make setup`) |
| Node.js, npm | MIT, Artistic-2.0 | runs the model, the app build and the tests | everyone |
| CPython 3.14 | PSF-2.0 | runs the pipeline and the tests | everyone |
| gitleaks 8.30.1 | MIT | R1 secret scan; the pre-commit hook | contributors, CI |
| cyclonedx-bom 7.5.0 (`uvx`), @cyclonedx/cyclonedx-npm 6.0.1 (`npx`) | Apache-2.0 | `make sbom` | CI, release |
| pip-audit 2.9.0 (`uvx`) | Apache-2.0 | known-vulnerability check of `uv.lock` in the gate dry run (D-331) | maintainer |
| Chromium (a Playwright build or a system `chromium`; never Google Chrome) | BSD-3-Clause | prints the briefs to PDF (`make briefs-pdf`) | maintainer, release |
| GitHub Actions (checkout, setup-uv, setup-node, upload-artifact, codeql-action) | MIT | CI | GitHub |
| CodeQL CLI (inside codeql-action) | GitHub CodeQL Terms and Conditions (free for codebases released under an OSI license; not for private code) | code scanning, once the repository is public | GitHub |
| opentimestamps-client | LGPL-3.0 | pre-registration timestamps (section above) | maintainer |
| rasterio and numpy (`uv run --with rasterio`) | BSD-3-Clause for both packages; their binary wheels bundle native libraries under other licenses (GDAL and PROJ under MIT; GEOS, if bundled, under LGPL-2.1; numpy's gfortran runtime under GPL-3.0 with the GCC runtime library exception) | the optional wildfire zonal-statistics step only (`adapters/national/usfs_wildfire.py`); its county output, not the tool, feeds the pipeline | maintainer, optional; to be checked before release (docs/GATE-DRY-RUN.md) |

Considered and **not** used because a transitive dependency failed the allowlist: vitest (pulls in `lightningcss`, MPL-2.0) and license-checker (pulls in CC0-1.0 and BlueOak-1.0.0 packages). See [DECISIONS.md](DECISIONS.md) D-006.

# Generated or Copied Code

- **Challenge starter template** (`theturnout/housing-challenge-starter-template`, Apache-2.0): this repository was created from it. Retained: `.github/` workflows and templates, `docs/` deliverable templates, `examples/command-contract/`, `.env.example`, `.gitignore`, `LICENSE`, `SECURITY.md`, `SUBMISSION_CHECKLIST.md`, `data/README.md`, `data/DATA_SOURCES.md`. Our modifications are visible in git history after the organizers' commits.
- No other code has been copied or adapted.
