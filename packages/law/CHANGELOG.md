# Changelog — glassbox-law (packages/law)

The law package has its own version, independent of the forecasting model (LAW-MOTOR-BUILD.md §1.4).

## Pending

- Rerun the pending loophole estimates (HB 2186 decision deadline; SB 1346 coverage gap; the New Hampshire ADU
  starter bill's decision deadline, which uses the same clock) once the all-ADU-types approval clock and the
  rowhouse/attached-lot eligibility inputs land (docs/TUNING-PROGRAM.md queue; `data/pending_inputs.json`). Until
  then each is marked "pending rerun" with its two-sided bias list (D-201).
- Held for Paul (D-201): the SB 1346 one-page brief's exclusion sentence and two SB 1346 full-brief sentences from
  the bill layer (unhedged reach statements; listed in the reach wording test).

## Unreleased

- Model version 6 rerun (D-452): the held E-074 alternative estimate, rerun at the version 6 model code, is about one thousand five hundred homes for Pennsylvania (was one thousand four hundred) and one hundred and eighty for New Hampshire (was one hundred and seventy) (`model-limits.json` `alternative_estimate`).
- The held E-074 alternative estimate (D-431) is the rerun at the current model code: about one thousand four hundred homes for Pennsylvania and one hundred and seventy for New Hampshire (`model-limits.json` `alternative_estimate`), stated as on the current model version. Model code and `cli/run.ts` unchanged.
- Starter-bill variants for the dashboard (D-352): `cli.ts starter-variants [--out <file>] [--check <file>]` writes every
  Pennsylvania starter bill the dashboard's levers can express (the ADU bill at its defaults; the missing-middle bill at
  2, 3 and 4 homes per building, with and without the no-parking-minimums provision) as one data document, from the
  committed snapshot extract, with the bill text, provenance, lever rows, model command and check statuses
  (`src/starter_variants.ts`). The dashboard reads the copy at `app/public/bundles/pa/bills.json`; a test fails if it
  differs from a rebuild. No template, golden or model command changed.
- Red-team fixes (D-228): the missing-middle appendix headline shows the held E-074 median beside it as an alternative
  estimate, not adopted (Paul's ruling C1; `model-limits.json` `alternative_estimate`). The building-code-threshold
  row takes its bias from `model-limits.json` (limit 3: unknown, was over), so the lever map and Model and Assumptions
  share one source; a test ties them. The reach-wording guard covers HB 2185. Golden missing-middle starter bills
  re-accepted for that row only. Model code and `cli/run.ts` unchanged.
- Headline caution (D-223): the missing-middle starter bill's appendix headline carries the "likely high" caution with
  the Portland retrocast in words, from `model-limits.json` (`headline_caution`).
- Model limits in the impact appendix (D-222, freeze audit item 7): the missing-middle starter bill's appendix states
  the model's missing-middle limits (likely runs high; Portland retrocast; limits 3, 4, 5, 13 and 33), read from
  `model-limits.json`, which is pinned with the model version beside `model-pin.json`. `cli/run.ts` re-pinned (D-222:
  report-only rent-and-price entries for the lever scenarios).
- Per-district increments in the impact appendix (D-205, Paul 2026-10-19): the run-bundle reference gains optional
  `results.districts` (each scenario's per-district homes added and balance, with the run-file pointer of each row);
  the appendix's interim "district effects not computed" line is replaced by a table per chamber (top ten by central
  increment; districts the bill does not reach show no range). `cli/run.ts` re-pinned.

## Unreleased (L11, D-204)

- SB 1346's reach is stated everywhere with the reading composed from the reach rows and the counsel caveat
  (`mpcReading`; exported in pa_durability.json `reach_readings`); the reach wording guard requires that caveat.

## 0.10.0 — 2026-10-19

- L10 specialist-review findings (D-201):
  - omitted source parts of HB 2185 logged with their effect and setting; § 603(g) carried by default; a build fails
    on a limiting or construction part left out with no setting;
  - cross-act transplants: provenance tier, definition diff, references re-pointed, merged-section scope flagged;
  - project readings, never "ruling"; no personal names in generated text; uncertain city reach rows with a modeled
    reading; the reach wording guard requires a hedge on them; every caveat listed;
  - a lever row with a bias for every template provision (toggles left out, items split), biases tied to loophole
    categories; §4e fails on any gap; the appendix lists each bias and limit;
  - two-sided bias on estimates (pending flag, bias list, "direction uncertain");
  - slow review split into review type and decision deadline; conditional clocks and unaddressed land-development,
    site-plan and subdivision conflicts partly open;
  - reach coverage: every class not reached, conditional and optional rows; the cities' conflicts "not checked";
  - "district effects not computed" in the appendix (interim);
  - model pin covers model/src, cli/run.ts and the assumption versions;
  - access and replication: unreadable terms limit a source, home-page policy links re-checked, robots and terms
    archived, DATA_PROVENANCE law rows generated, text-hash manifests and `make law-replicate`, `law_inputs` on every
    output, dated snapshots never overwritten, AI signals beyond robots, Retry-After, `--label`;
  - "practices other states' legislatures have since prohibited", with the evidence grade;
  - §4e checks for added subsections, used-but-undefined terms, reverse cross-references, RSA 674:73 and conflict
    treatment (with an optional adoption default from enacted text);
  - loophole categories for reclassification, non-adoption and reasonable regulation; parity patterns; PA prevalence.

## 0.9.0 — 2026-10-18

- L9 keeping current (D-199):
  - `pipeline/law/repull.py` with schedule config `repull.json`; `make law-repull` runs one pass, with no daemon.
  - Every re-pull first re-checks robots (against the reviewed hashes), terms and the AI-agent rule. A change
    demotes the jurisdiction to limited with the reason, recorded as `coverage.demoted`; `make law-health` lists it.
  - Diff reports between snapshots (`make law-diff`) and `history.json` per jurisdiction.
  - A test that every generated document states its snapshot date.
- Guard:
  - an "(Temporary provisions ...)" line ends a section;
  - trailing all-caps subheadings are removed (ORS, NRS);
  - a line-start note (ORS 'Note:') fails above 20,000 characters removed;
  - NRS subheadings after a section's history note are removed;
  - Iowa editorial references after a section's Acts credits ('... see §414.25', 'Subsection 2 amended') are removed (`history_end`); a remainder over 400 characters or holding a sentence end stops the build.

## 0.8.0 — 2026-10-18

- L8 all 51 jurisdictions (D-198).
  - One adapter framework, `pipeline/law/jurisdictions.py`, configured per jurisdiction in
    `pipeline/law/jurisdictions.json`. The code knows formats (page, PDF, contents page, running text), not states.
  - Adapters: 2 full (PA, NH), 29 generic and 20 limited, each limited one with its reason.
  - AI-agent rule: robots lines that disallow AI agents or crawlers by name, or AI content signals, make a
    jurisdiction limited (Idaho). `ai-check` records the result; `make law-health` requires a pass.
  - Site text (sign-in forms, footers, not-found pages) and case annotations are never stored as statute text.
  - `review` reads robots files (including AI-agent lines) and terms pages before access is recorded.
  - `acquire` writes robots and terms quotes into provenance.
  - `make law-health` is offline: `cli.ts health` reports, per jurisdiction, adapter, last snapshot, record counts,
    tier and limit reason.
- `access.Gate` follows one same-host https redirect of robots.txt and keeps the rules it read, so they can be
  quoted.
- The package reads the jurisdictions config only when it needs it, so it still runs alone.

## 0.7.0 — 2026-10-18

- L7 New Hampshire (D-197):
  - corpus adapter `pipeline/law/nh.py`, with Full coverage;
  - starter bills in New Hampshire's form (`src/starter_nh.ts`, `data/nh_starter.json`);
  - scan and estimate of the starter bills (`scanStarter`, `starterEstimates`, `starterReportHtml`);
  - reach and conflict check (`data/nh_conflicts.json`, no class excluded);
  - `--state nh` on starter, loopholes, reach and snapshot;
  - Make targets `law-starter-nh` and `law-loopholes-nh`.
- The reach map counts as present when a cited row says the state excludes no class (`no_excluded_class`).
- Reach wording guard (`src/reach_wording.ts`, `data/reach_wording.json`, `tests/reach_wording.test.ts`): generated
  reach text must agree with the reach records.
- Scan:
  - an item of a "may not:" list closes a category (`closed_item_if`);
  - Maine's "even if the owner ... does not reside" closes owner occupancy;
  - an item after "; or" is located correctly.
- New Hampshire moves out of the reference states (its RSA sections are now collected with the whole title).

## 0.6.1 — 2026-10-18

- D-196: estimates carry `status` and `pending` from `data/pending_inputs.json`. The slow-review estimate cannot use
  the all-types runs yet: the model applies the deemed-approval clock to detached ADUs only, and only with the MPC
  exclusions.
- Durability comparison for the bill briefs: `loopholes --export-durability` writes
  `docs/generated/runs/pa_durability.json` (schema `schemas/durability-comparison.schema.json`), which the HB 2186
  and SB 1346 briefs read: a one-line summary in the brief, the side-by-side table, closing sections (bill, PN,
  section) and homes at stake in the full brief, every number checked by R14.

## 0.6.0 — 2026-10-18

- L6 reach and conflict check (D-195): `src/reach.ts` and `data/pa_conflicts.json`. Reach for HB 2186 (Title 53
  reading, D-175), SB 1346 and the starter bills (MPC reach, D-093), with excluded classes and home-rule questions
  for counsel; conflict scan from the snapshot only (MPC 107 land development, 508 plat deadline, 604 zoning
  purposes), each flag with a confidence and "addressed in the bill" when the bill says so; preemption language
  present or absent against observed practice (Title 53 sections 301, 304, 305; enacted MPC amendments).
  `make law-reach`; golden outputs for both bills.
- Loophole report: the slow-review sentence says plainly that HB 2186 has no deemed-approval clause and why its
  estimate is biased low.

## 0.5.0 — 2026-10-18

- L5 loophole finder (D-194): `data/loopholes.json`, the eight-category library; each case cites an official record in
  the snapshots (enacted prohibitions in WA, OR, MT, ME, NH; Pennsylvania's MPC § 107 for the coverage gap), found
  verbatim; closing clauses are official enacted text; honest grades (limited; each case marked ban, cap or parity
  rule); hookup charges: no documented case found. `src/loopholes.ts`: library check, scan of HB 2186 and
  SB 1346, estimates from the two bills' own model runs (the deemed-approval clause's own increment; the coverage
  gap as the difference of the two runs), "not modeled" with a bias direction otherwise. `src/loophole_report.ts`:
  the durability report and its R14-checked estimates page. `make law-loopholes`.
- Fixtures: HB 2186 PN 3373 full text; extracts of WA HB 1337 § 4, OR SB 1051 § 1, ME LD 1829 § 17, MCA 76-2-345,
  RSA 674:72; golden loophole library and findings.

## 0.4.0 — 2026-10-18

- L4 Pennsylvania starter bills (D-192): `src/starter.ts` assembles an ADU and a missing-middle starter bill amending
  the Municipalities Planning Code (sections 107 and 603 amended; new sections 603.2 and 603.3) from the clause
  library by the §4b preference order, with deterministic, logged adaptations and filled settings (template fill
  only; no AI); settings drive both the text and the lever-settings document; edits are tracked with the §4c
  disclaimer; §4e checks (citations, defined terms, effective date and severability convention, lever mapping, reach,
  banned words; numbers at export).
- `src/docx.ts` (dependency-free, byte-stable Word writer) and `src/render.ts` (HTML for the PDF, impact appendix
  with Rules Gate R14 anchors). The §4d header and footer are on every page of both.
- `make law-starter`: one model run per bill through the documented interface, appendix checked by
  tools/brief_check.py, PDF printed with the local permissive Chromium, `pipeline/law/pdfcheck.py` checks every page.
- Golden starter bills (`fixtures/starter/`), built from the fixture snapshot, byte-stable.

## 0.3.0 — 2026-10-18

- L3 clause library (D-186): clauses split from official texts and tagged by documented rules (pipeline/law/clauses.py:
  reform type, function, parameters, lever): Pennsylvania bill versions and enacted MPC-amending acts (2021-97,
  2024-44, 2026-58); enacted reforms of WA, OR, MT, ME, NH (pipeline/law/states.py); TX and CA limited.
- Pennsylvania drafting conventions observed in the enacted acts (title form, amendment marking, section structure,
  effective-date phrase, severability practice), each listing the acts it was found in; with 1 Pa.C.S. this makes
  drafting rules present and the Pennsylvania tier Full (Paul's ruling, 2026-10-18). 101 Pa. Code Subparts B, C, D
  stay limited (robots bars all agents, AI browsing agents included); a hook takes rules Paul enters from his own
  reading of 101 Pa. Code (no manual text stored).
- Long clauses whose subsections cannot be separated carry a `split_note`; running page headers are stripped.
- `corpus.ts`: clause provenance check (source record exists, text verbatim, checksum, enacted flag; no lever on
  D-157 states); drafting rules count as present only when they cover every core type.
- Fixtures: reference-state snapshots (ME, NH, TX) and an Act 2021-97 extract.

## 0.2.0 — 2026-10-18

- L2 Pennsylvania corpus (D-186): `schemas/law-snapshot.schema.json`, one schema for every jurisdiction (statute
  sections, bills with every version, clauses, drafting rules, reach, loopholes; provenance on every record; coverage
  tier). `src/corpus.ts`: citation validator (cited sections and quotes exist in the snapshot), provenance
  completeness, coverage tier (§3d). Acquisition in `pipeline/law/` (terms and robots checked first). CLI `snapshot`.
- Fixture snapshot `fixtures/pa/snapshot_fixture.json` from tiny extracts of the official texts.
- Rules: sources may be `automated`, `limited` or `not_used`; automated sources need the reviewed terms hash.

## 0.1.0 — 2026-10-18

- L1 skeleton and contracts (D-186): `schemas/lever-settings.schema.json` (law → model) and
  `schemas/run-bundle-ref.schema.json` (model → law); `src/contract.ts` maps a lever-settings document onto the
  model's existing `node cli/run.ts` options and reads a run file back into a run-bundle reference; impact sections
  read "impact not computed" without a run; masked states (D-157) carry a hash, never values.
- Contract tests: no cross-imports in either direction; both documents validated; bill fixtures give the same
  command as the bill layer's overlays; the package runs from a copy with no model present.
- Own rules check (`tools/rules.ts`): banned words, emails, neutrality of data, terms recorded per source.
- Pinned model: `model-pin.json` (model code 99eac08e40e383d7, commit 85ee157).
