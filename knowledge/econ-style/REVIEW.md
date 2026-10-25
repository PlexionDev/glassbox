# Review note: economics style guide (Agent B)
Compiled 2026-10-25 on branch stageK/kb-b under Paul's rulings D-291 (repo location; a private, uncommitted cache of open texts; free preprints read while citing the published version; strict wording with the 80% range; zero quotes; constant dollars from the BLS CPI with the base year labelled and nominal values in the appendix). Compiled by AI agents (Claude Code); see docs/AI-USE-LOG.md.

## What is here
| File | Contents |
| --- | --- |
| checklist.json | 67 items in 13 categories (A to M), each with rule, reason, Part 4 sections, check type, two or more traces with locators, and paraphrase scores |
| sources.json | 29 sources (18 already in the repo's verified records, 11 new), access, read basis, licence and terms basis, verification record; one dropped source |
| STYLE-GUIDE.md | rendered from the two JSON files by `pipeline/kb_econ_style.py render`; a test fails if it drifts |
| REVIEW.md | this note and Paul's spot-check sheet |

Checks: `uv run --frozen python -m pipeline.kb_econ_style check` (structure, wording, rendering, paraphrase scores present and unflagged) and `tests/python/test_kb_econ_style.py` (run by `make test`). Rules Gate R19 now scans `knowledge/**` as strict copy (no technical exemption).

## Sources and access
- **Verified to exist:** 25 sources with a DOI were matched against their DOI registration record at Crossref, read through the citation gate (robots rules, the AI-agent rule, the reviewed Crossref terms excerpt) and the download guard; all 25 matched title, author and venue patterns, including all 11 new sources. Record: `validation/kb_econ_style_citations.json`. The 4 sources without a DOI (L02, L13, L15, L18) keep the verification in the repo's earlier records. doi.org itself was not used: its robots rules redirect to another host, so the guard treats them as unreadable.
- **Dropped:** Leamer (1983), American Economic Review. No Crossref record, and the JSTOR page is closed to AI agents by its robots rules, so it could not be verified through the guard.
- **Read basis:** full text 8 (L01, L02, L08, L13, L14, L15, L21, L26), abstract 14, metadata only 7 (L05, L06, L09, L10, L17, L18, L22). Metadata-only sources are verified but carry no trace; they are reserves for a later pass. Of the 11 new sources, 2 were read in full (L21, L26), 8 by abstract and 1 (L22) not at all.
- **Access types:** open 5, open through a working paper or author copy 14, paywalled 10. Paywalled sources were read by their published abstract only.
- **Terms basis for reading copies (private cache, never committed):** Federal Reserve Board pages are public domain unless marked otherwise (disclaimer read through the guard); arXiv's API terms allow metadata reuse and bar serving e-prints from our servers, which a private reading copy does not do; the University of Auckland allows non-commercial private research and study; the Wharton and author-site copies (L08, L13) are author-posted with no terms page found.
- **Disclosures:** (1) NBER landing pages for 8 working papers were read once for their abstracts. Robots rules allow them and name no AI-agent block, but NBER's terms page is on www2.nber.org, whose robots rules return 403, so the terms could not be read through the guard. Nothing from them is committed or quoted. (2) Two Upjohn Institute landing pages were read in memory while checking access; their host runs on Elsevier's site terms, so no working paper was fetched there and L04 and L05 fall back to the Crossref abstract or metadata. (3) Hosts refused by the guard and not read: SAGE journals, the Furman Center, LSE Research Online, www2.nber.org (robots unreadable), and the AEA and JSTOR article pages (AI-agent rule).

## Trace check
Every item has at least two distinct traced sources (39 items have 2, 27 have 3, 1 has 5; 164 traces in all), each with a section locator in the version read, and each traced source was read in full or by abstract. A trace may only claim the read basis recorded for its source. Trace counts by source: L01 26, L13 19, L21 17, L02 16, L14 11, L26 11, L08 10, L27 9, L15 7, L03 5, L07 5, L04 4, L16 4, L23 4, L11 3, L12 3, L30 3, L20 2, L28 2, L19 1, L24 1, L25 1.

**Balance by school (traces per category).** The plan's target was that no category draws more than half its traces from one school. It is met in B, E, F, I and M and missed in A (12 of 20 from the supply-constraint school), C (5 of 6), D (8 of 12), G (9 of 17), H (5 of 8), K (4 of 7) and L (3 of 4); J leans the other way (8 of 14 from sceptical or mixed sources, after the required-disclosure item J05 was given two balancing traces). The cause is reading access: the two Auckland papers (L01, L02, one author pair) are among the few full texts and carry 42 of 164 traces, cited for presentation (tables, timelines, bounds), not for their conclusion. The guide teaches presentation, not which result to reach, and the sceptical and mixed sources are required in B, I, J and M. Rebalancing is the first task for the next pass.

## Paraphrase distance
Each item's own text (rule, reason and trace notes) was compared with the read text of every source it cites: longest shared run of words, share of the item's 5-word shingles found in the source, and the highest cosine similarity of content words to any source window. Flags: a shared run of 8 or more words, a shingle share above 0.02, or a window cosine above 0.6. The cosine limit was set on 10 deliberately close paraphrases of source passages (kept privately): every one was flagged by the shingle share, 7 by the run and 8 by the cosine.
- First pass: 16 flags on 11 items (A02, B03, E01, E04, E07, F04, G04, G07, I04, J02, J05; mostly shared 5-word phrases, two runs of 8 and 9 words). Each was rewritten from its structural note, not edited word by word.
- Second pass, after the reviewer's finding that PDF text was not normalised (ligatures and words broken across lines were splitting tokens): the scorer now applies NFKC normalisation and rejoins broken words, and scores the title and check description as well. One new flag (F02 against L26, a 5-word shingle share of 0.038 on a technical phrase) was rewritten.
- Final pass: 0 flags. Highest scores: shared run 6 words, shingle share 0.0174, window cosine 0.477. Per-item scores are in checklist.json, each with a hash of the text it scored, so an edit without rescoring fails the check.
- Quotes: none in any file; the check rejects quotation marks.

## Wording checks
R19 (banned words, case-insensitive and inside words, so the leading word boundary in the Rules Gate patterns is dropped here), the former product name, dash characters and ASCII stand-ins between words, and quotation marks of any kind (single marks allowed only as apostrophes between letters) are checked on all four files by `pipeline/kb_econ_style.py check`, and R19 also runs on `knowledge/**` in the Rules Gate. Pass.

## Separate reviewer pass
A separate code-reviewer agent (not the compiling agent) reviewed the staged files read-only on 2026-10-25: 10 items drawn at random (seed 7: G06, D04, I04, A07, A05, I06, F07, L02, E03, G02), 23 traces checked against the cached source texts at their locators, a paraphrase rerun, a code review of the checker and its tests, a check of this note's claims, and a neutrality read. Verdict: no blockers; 18 of 23 traces accurate, 5 wrong or partly right; all 10 items in independent wording.

| Finding | Action |
| --- | --- |
| D04: L21 locator wrong (the alternative supply measure is in Section 5, Table 9); L08 locator partly right | Locators corrected |
| G06: notes for L02 and L21 overstated a side-by-side presentation | Notes softened to what the papers do |
| I04: L15 is a metro-wide simulation, weak support for a local against city-wide rule | Trace removed (item keeps L13 and L04) |
| J05 states an affordability conclusion traced only to sceptical sources | Relabelled as Glassbox's required disclosure; two balancing traces added (L16, L04) |
| Scorer did not normalise PDF text, undercounting matches | NFKC and broken-word rejoin added; rescored; F02 rewritten |
| Stored scores could go stale after an edit | Each item stores a hash of its scored text; the check fails on a mismatch |
| Title and check description were not scored | Now scored |
| Single quotation marks were not caught | Caught unless used as an apostrophe between letters; plural possessives reworded |
| R19 patterns with a leading word boundary missed matches inside words | Boundary dropped in this check |
| A source read in full or by abstract could name no reading copy | Now an error |
| Further dash forms, a future last-checked date | Both now caught |
| This note: trace counts, category A balance, inside-words claim | Corrected above |

Tests were added for single quotes, inside-word bans, a missing reading copy and stale scores.

## Spot-check sheet for Paul
Eight items: one each from A, E, F, G and J, and three drawn at random from the rest (seed 291). For each, read the rule and the trace notes in STYLE-GUIDE.md, open the sources at the locators if you wish, and mark pass, revise or drop.

| # | Item | Category | Sources (read basis, locator) | Max run / shingle / cosine | Pass, revise or drop |
| --- | --- | --- | --- | --- | --- |
| 1 | ES-A04 Lead with the main finding and its range | A | L01 (full text, Section 1); L02 (full text, Section 1); L12 (abstract, abstract) | 4 / 0.0 / 0.236 | |
| 2 | ES-E01 State the counterfactual in one sentence | E | L01 (full text, Section 1); L26 (full text, Section 2.2); L28 (abstract, abstract) | 4 / 0.0 / 0.227 | |
| 3 | ES-F06 Label constant dollars on every dollar figure | F | L14 (full text, table notes); L08 (full text, Section 1); L21 (full text, Section 4.1) | 4 / 0.0 / 0.253 | |
| 4 | ES-G02 Ask how large a violation would overturn the result | G | L01 (full text, abstract and Section 1); L26 (full text, Section 4.5) | 3 / 0.0 / 0.265 | |
| 5 | ES-J05 Required disclosure: supply alone is not an affordability policy | J | L21 (full text, Section 6); L15 (full text, Section 6); L23 (abstract, abstract); L16 (abstract, abstract); L04 (abstract, abstract) | 4 / 0.0 / 0.393 | |
| 6 | ES-F05 Baseline in the same sentence | F | L15 (full text, Section 1); L01 (full text, abstract) | 3 / 0.0 / 0.248 | |
| 7 | ES-H04 Label tuning cases and known answers | H | L08 (full text, Sections 3 and 4); L27 (abstract, abstract) | 3 / 0.0 / 0.113 | |
| 8 | ES-I04 Local effects against city-wide effects | I | L13 (full text, Section 7); L04 (abstract, abstract) | 4 / 0.0 / 0.451 | |

Spot-check result: RESULT_PENDING (Paul).
