# Drafting conventions knowledge base: review note

Pennsylvania, compiled 2026-10-25. GENERATORS-SPEC Part 1, Agent A. Plan: PLAN-A (approved 2026-10-25). Rulings
recorded as D-291. AI agents compiled this base during development (docs/AI-USE-LOG.md). Every rule is stated in
Glassbox's own words, and every quote is evidence only (under 15 words, verbatim, cited).

## What is here

| File | What it holds |
| ---- | ------------- |
| `pa.json` | Statewide bill profile, 33 rules: 15 conventions and 2 absences with counts, 9 variants with each form's share, 2 statutory rules, 2 limited, and 3 project templates (the D-276 floor clause, the counsel caveat, the D-291 heading rule) |
| `pa_local.json` | Local ordinance profile, 13 rules: enabling-statute rules (MPC §§ 609, 610; Borough Code §§ 3301.1, 3301.2), conventions and variants from 10 adopted Pittsburgh zoning ordinances, the solicitor caveat and the ordinance skeleton |
| `../../schemas/drafting-conventions.schema.json` | Schema for both profiles |
| `../../fixtures/drafting/` | The sample: verbatim segments of 30 bills and 10 ordinances, plus MPC §§ 609 and 610, with the SHA-256 of each source text |
| `SPOT-CHECK.md` | Ten items for the project lead's spot check |

Built by `pipeline/law/drafting_sample.py` (30 bills), `pipeline/law/drafting_local.py` (ordinances, statutes) and
`pipeline/law/drafting_kb.py` (rules and counts). Checked by `packages/law/tests/drafting.test.ts` (structure and style)
and `pipeline/law/tests/test_law_drafting.py` (the committed files equal their build).

## Sources and licences

| Source | Status | Basis |
| ------ | ------ | ----- |
| palegis.us (bills, acts, Consolidated Statutes, MPC) | automated | Public record. Terms excerpt hash re-verified unchanged on 2026-10-25; robots allow; AI-agent rule clear |
| Legistar Web API, Pittsburgh (`legistar_webapi`, new in `pipeline/law/sources.json`) | automated, 10 ordinances | Public record. No terms page is linked from the API or the cities' Legistar sites (reviewed 2026-10-25; the API home page excerpt is hashed); robots 404; AI-agent rule clear |
| Legistar Web API, Philadelphia | not used | The API answers HTTP 403 "Token is required"; keyless sources only |
| LRB manuals, 101 Pa. Code (pacodeandbulletin.gov) | limited | robots.txt bars every agent. Not read; observed practice only, no request to the Bureau (D-291) |
| palrb.gov | limited | robots.txt redirects to an HTML 404 page, so the guard refuses the host |
| Private publishers (Justia, eCode360, American Legal, Municode, Westlaw) | not used | Official sources only |

## Sample and holdout

The selection rule is written in `drafting_sample.py`'s docstring, and it was fixed before any bill was read.

* **Enacted:** the three MPC amending acts (2021-97, 2024-44, 2026-58), then the Acts of 2024 in act-number order,
  subject to chamber and target quotas. Act 2024-14 (SB 945, about 829,000 characters) was skipped as an omnibus act.
  Acts 2024-16 and 2024-18 were skipped because the Senate quota was full.
* **Introduced:** the five law-corpus bills, then HB 2184, and SB 1345 down to SB 1342.
* **Result:** 30 bills. 15 House and 15 Senate; 20 enacted and 10 introduced; 16 amend the Consolidated Statutes and
  14 amend unconsolidated acts.
* **Holdout:** ten bills drawn by hash within strata: Acts 2024-1, 2024-5, 2024-7, 2024-12, 2024-13 and 2024-20, and
  HB 2155, HB 2184, SB 1345 and SB 1344.

## Results

Every convention holds on all of the holdout bills it applies to. On the compile set every convention holds on all
bills except two, both at or above the 80% threshold: the title subject phrase (19 of 20) and the Pittsburgh
ordaining clause (8 of 10). The main conventions:

* **Title:** "Amending the act of ..." (11 of 11 compile, 3 of 3 holdout) or "Amending Title N (...) of the
  Pennsylvania Consolidated Statutes," (9 of 9 and 7 of 7). The caption AN ACT appears on every enacted act (14 of 14
  and 6 of 6).
* **Enacting clause:** word for word the same in both chambers (20 of 20 and 10 of 10).
* **Act mentions:** the first mention names the act in full; later mentions say "the act" or "Title N". This holds for
  every bill it applies to.
* **Amending instructions:** every one ends "to read:" or "is repealed" (20 of 20 and 10 of 10).
* **Effective date:** always the last section (20 of 20 and 10 of 10). 60 days is the usual period (12 of 20), then
  "immediately" (5 of 20); the longer periods are 120 days, 180 days and one year.
* **Severability and repealers:** none of the 30 bills has a severability clause or a general repealer. Generated
  bills follow 1 Pa.C.S. § 1925, and the companion sheet notes the default (D-291).
* **Consolidated Statutes headings:** "§ N. Heading." in sentence case (9 of 9 and 7 of 7). Subsection headings use
  the official form of a period and two hyphens (7 of 7 and 3 of 3). Under D-291 that form is allowed only in bill text.
* **Unconsolidated act headings:** each act keeps its own form. The older codes use Title Case run-in headings (8 of 11);
  newer acts use sentence case.

**House and Senate.** The two chambers share the caption, the enacting clause, the lead forms, the effective date form
and the absences. No convention falls below 80% in either chamber. They differ in mix, not in form: the House bills in
the sample mostly amend the Consolidated Statutes (6 of 10 compile), and the Senate bills mostly amend unconsolidated
acts (7 of 10). The chamber counts are small (2 to 10 bills per cell).

## What the holdout changed (disclosed)

1. **Definitions lead.** It was built as a convention (8 of 9 compile), but the holdout showed 2 of 5: a bill that adds
   one term to an existing definitions section prints only the new term. The rule is now a variant and its wording
   says so. The build refuses any convention under 80% on the holdout.
2. **Extractor gap.** In SB 1344 (a holdout bill) the repeal lead ends "is repealed:" and the repealed text follows in
   brackets. The segment extractor missed it, so the first-mention count read 2 of 3. The extractor and the
   closing-words pattern now accept a colon after "repealed". This is a parsing fix found through a holdout bill and
   recorded here; no rule wording changed.

## Findings for G4 (the generator), not fixed here

* **Title caption.** The starter title reads "An Act amending the act of ..." under a printed "AN ACT" caption, so the
  caption appears twice. The official form is the caption, then "Amending the act of ...". The structure check lists
  this as a known gap and fails once the generator is fixed, so the list stays current.
* The starters otherwise pass every applicable convention: the enacting clause, numbered sections, first and later act
  mentions, "to read:" leads, the effective date last, no severability clause or general repealer, the MPC § 107 comma
  form of definitions, and a floor clause byte equal to D-276.

## Limits

* Underlined insertions do not survive text extraction, so they cannot be observed (`pa_insertion_marking`).
* The LRB manuals are not read (D-291). This tier is observed practice plus 1 Pa.C.S.
* The local profile rests on one home rule city (Pittsburgh) and on the MPC and the Borough Code. Township, third class
  city, county and charter forms are not compiled; the generator leaves them as slots for the clerk and solicitor.
* The sample covers 2021 to 2026, mostly acts of 2024.

## Reproduce

* `uv run python -m pipeline.law.drafting_sample acquire`, or `rebuild` to work offline from the stored texts.
* `uv run python -m pipeline.law.drafting_local acquire`, then `statutes`.
* `uv run python -m pipeline.law.drafting_kb build`.
* `make test-law`.
