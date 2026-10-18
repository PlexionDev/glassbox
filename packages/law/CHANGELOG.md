# Changelog — glassbox-law (packages/law)

The law package has its own version, independent of the forecasting model (LAW-MOTOR-BUILD.md §1.4).

## 0.4.0 — 2026-10-18

- L4 Pennsylvania starter bills (D-189): `src/starter.ts` assembles an ADU and a missing-middle starter bill amending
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
