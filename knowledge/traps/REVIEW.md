# Trap catalog: review note

**What this is.** Knowledge base C of GENERATORS-SPEC Part 1: documented mistakes in housing policy estimates, each with a detection check and how to address it. Compiled 2026-10-25 by AI agents (Claude Code, Knowledge-Base Agent C) under Paul's rulings of 2026-10-25 (D-291). Private (D-258). Nothing here changes a model, forecast, golden or published number.

**Files.**
| File | Holds |
| --- | --- |
| knowledge/traps/catalog.json | 21 traps: definition, how it shows up, study and claim checks, how to address it, Glassbox's own exposure, sources, internal evidence |
| knowledge/traps/sources.json | 28 sources with own-words summaries, access labels and the basis of each summary; 13 candidates dropped, with reasons |
| knowledge/traps/citation_checks.json | the record of the citation check (pipeline/trap_citations.py), 28 of 28 matched |
| knowledge/traps/fixtures.json | 125 synthetic fixtures: one positive and one negative per check (42 checks), plus a missing-input and an empty-input case per study check |
| pipeline/traps.py | the checks; no AI service, no network |
| pipeline/trap_citations.py | the citation check through the source guard (network; `make trap-citations`) |
| tests/python/test_traps.py | schema, fixtures, wording rules, the citation record, and the citation check offline |
| knowledge/traps/SPOT-CHECK.md | Paul's spot-check sheet |

## Rulings applied (D-291)
1. All 21 traps kept: the 11 on the spec's starting list (T01 to T11) and 10 added from Glassbox's own record (T12 to T21).
2. T18 (allocation by proxy) is labelled internal-only; it is the only trap with no external source, and a test holds that.
3. Paywalled papers are summarised from their abstracts only. Free working papers are listed for readers and not used; no working paper's terms were cleared, so none was read.
4. Critique mode reports a trap as "applies" only on two independent signals; one signal gives "may apply". A test holds the rule.

## Sources
**How each was confirmed** (pipeline/trap_citations.py, every request through pipeline/citation_access.py's Gate and the download guard):
- 18 journal articles, working papers and reference entries: the DOI registration record at Crossref matches title, authors' family names, volume, issue and pages, and the licence where the entry claims one. Where a summary rests on an abstract, the check confirms the abstract is in the Crossref or OpenAlex record. Crossref's terms excerpt (bibliographic metadata is CC0; abstracts keep their publishers' licences) is checked by hash.
- 5 Terner Center reports and 2 Census Bureau pages: the publisher's landing page contains the title, authors and date (Census: the definitions cited).
- 3 federal and state rules: the dated rules register holds them as sourced with every anchor verified (fha_accessibility_covered, fha_self_sufficiency_3_4, pa_residential_code_scope).

**Access.** 14 open or public record, 14 abstract-only. Two journals whose articles are free to read (Journal of Economic Perspectives, PNAS) are labelled abstract-only because their sites refuse AI agents, so free access could not be confirmed by script.

**The eight citations the plan marked "verify":**
| Plan item | Result |
| --- | --- |
| Greenaway-McGrevy and Phillips (2023), licence | Licence confirmed (Elsevier open access user licence), but no abstract is in either record and the publisher's site refuses the guard, so it could not be summarised from text read. **Dropped**; replaced by Greenaway-McGrevy (2026), Economic Modelling 160, CC BY |
| Freemark (2023), access | Confirmed; paywalled, abstract-only |
| Stacy et al. (2023), access and pages | Confirmed 60(14): 2919 to 2940 and all seven authors; access corrected from open to abstract-only |
| Chapple et al. (2020), authors | Confirmed: Chapple, Garcia, Valchuis, Tucker; 28 August 2020 |
| HUD Handbook 4000.1, section | Confirmed through the rules register: II.A.1, Three to Four Unit |
| Making It Pencil (2023), authors | Corrected: Garcia, Carlton, Patterson, Strawn; 19 December 2023 |
| Monkkonen, Lens and Manville (2020) | Confirmed: authors and 10 February 2020 |
| Gelman and Loken (2014), page and access | Metadata confirmed (102(6): 460), but no abstract readable and the publisher's page was unavailable. **Dropped**; replaced by Simmons, Nelson and Simonsohn (2011) |

**Other changes from the plan.** Dropped because no abstract was readable through the guard: Roth et al. (2023), Mayer and Somerville (2000), Clarke and Freedman (2019), Croushore and Stark (2001, replaced by their 2000 working paper), Mast (2023). Dropped on access grounds: Pew's Austin and single-stair articles (Pew's terms bar unauthorized automated compilation; two of its pages and its terms page were read through the guard before the terms were found, and nothing further was fetched), OMB Circular A-4 (the 2023 version was rescinded; the 2003 text could not be read), the ICC code (not fetched by rule; replaced by Pennsylvania's statutory definition), California AB 670 (robots rules unreadable) and the HUD inventory-change reports (empty responses). Added: Greenaway-McGrevy (2026), Cheung, Monkkonen and Yiu (2023), Ellickson (1982), Cheung (2026), Croushore and Stark (2000), Simmons, Nelson and Simonsohn (2011) and Pennsylvania's Act 45 definition. Of the plan's 33 candidates, 21 are kept (the Characteristics of New Housing definitions are covered by the Census permit definitions page, which states the townhouse rule) and 12 dropped; with the 7 additions that gives 28. The 13th entry on the dropped list, Pew's single-stair article, was found during compiling and was never on the plan.

**Summaries.** Written in Glassbox's own words, at most 80 words, with no quotation marks; each entry records its basis (abstract, landing page text, or rules register record). Chapple et al. (2020) rests on its landing page and title only, and is on the spot-check sheet.

## Checks
- **Study mode** (21 checks): each reads named run fields and the generator's context record (keys listed in the catalog's `study_context`). Missing, empty or malformed input gives "cannot assess", which counts as "applies" in the Part 5 trap check. The context record is a contract for G3: the generator already holds these facts and must pass them.
- **Claim mode** (21 checks): signal patterns in the catalog, a topical gate where needed, and clearing patterns that recognise a claim already addressing the trap. Three traps about validation practice (T14 to T16) also carry a fixed question for critique mode.
- **Tests:** 125 fixtures pass. On the 42 claim fixtures, a second trap reaches "applies" twice, both times T07 (a single number) on a claim that also states one; neither is a false flag.
- **Known limits.** Pattern checks miss paraphrase, so claim mode reports "not detected", never "clear". Fixtures are synthetic; the trial on a real generated study (plan C5) waits for G3. Study checks are only as good as the context the generator supplies.

## Review status
- Wording: no em or en dashes and no R19 word in any catalog, source or fixture string (tested).
- Independent review: a separate reviewer pass on this branch; its findings and answers are recorded below.
- Paul's spot check: pending (SPOT-CHECK.md). The catalog's `review.paul_spot_check` stays false until he signs off.

### Independent review findings
A separate code-reviewer agent read the branch (offline, read-only) on 2026-10-25: verdict "comment", no high findings; counts in this note agreed with the files. Fixed before commit:
1. Empty inputs passed silently in study mode: an empty list or record now gives "cannot assess", required sub-keys are checked (T10, T18, T21), and T12 fails closed on a missing match flag; an empty-input fixture was added for every study check.
2. T05's two claim signals could come from one phrase ("within a year"): the yearly signal no longer matches inside it.
3. Some clearing patterns were one broad word (T04 demand, T06 context, T09 financing, T17 equity): narrowed to phrases that actually address the trap.
4. Malformed inputs crashed the study checks: they now give "cannot assess".
5. T04 now needs a policy to be mentioned; T20's claim check matches "fell" and "falls"; T11 needs two different policies, not one named twice.
6. Tests added: clearing patterns exercised for T12 and T18; refusals for an AI-agent robots rule, an AI signal in a response, an uncleared host and a malformed DOI; the OpenAlex abstract path; R19 read from the Rules Gate config, including its case-sensitive rule; the citation record and host notes scanned.
7. DOIs are encoded before they go into a URL; landing patterns are documented as regular expressions.
8. The 33 to 28 source accounting is now stated in full (above).
