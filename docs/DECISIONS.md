# Decisions

Each choice, why, and what else was considered. Feeds the Model & Assumptions Overview.
Where the organizers' files or the Official Rules conflict with our own planning notes, the organizers win (RULES-GATE.md §1).

| ID | Date | Decision | Rationale | Alternatives considered |
| -- | ---- | -------- | --------- | ----------------------- |
| D-001 | 2026-10-14 | **Command contract = `make` targets; `scripts/*.sh` are thin wrappers** | The organizers' CI runs `scripts/setup.sh` / `scripts/test.sh`; keeping that job untouched while `make` holds the real commands satisfies both | Replace the organizers' CI job (rejected: their job is the reference reviewers know) |
| D-002 | 2026-10-14 | **Test fixtures live in `data/sample/`**, ≤ 1 MB each, not `tests/fixtures/` | The starter's `.gitignore` and `data/README.md` designate `data/sample/` for small shareable samples; RULES-GATE R4 updated to match | `tests/fixtures/` (our original plan) |
| D-003 | 2026-10-14 | **We implement all five benchmark scenarios** | Organizers require at least three; all five is within scope and scores on Policy Insight | Three or four |
| D-004 | 2026-10-14 | **CodeQL runs on every push but skips the results upload while the repo is private** | Code-scanning upload is unavailable for private repos on the free plan and would turn CI red; the switch flips automatically once public, when we confirm results (RULES-GATE §4c) | Disable CodeQL until public (rejected: we want the analysis running now) |
| D-005 | 2026-10-14 | **R13 strategy-keyword scan exempts `CLAUDE.md` and `RULES-GATE.md`** | Both state the privacy rule itself and therefore name the forbidden topics; every other file is scanned. Both files are reviewed in the pre-publication checklist | Rewording the rules to avoid the words (rejected: less clear) |
| D-006 | 2026-10-14 | **Node's built-in test runner (`node --test`) instead of Vitest; npm licenses read from `package-lock.json`** | Vitest 5 depends on `lightningcss` (MPL-2.0) and license-checker on CC0/BlueOak packages — all outside our allowlist. Node 24 runs TypeScript test files directly, so no test framework is needed | Vitest + an exception (rejected: MPL is explicitly banned); Jest (larger tree) |
| D-007 | 2026-10-14 | **ACS data from the Census table-based Summary File, not the Census API** | The Census API now rejects keyless requests; the Summary File is the same published ACS estimate, downloadable without a key (RULES-GATE R18) | Census API with an optional key (rejected: keyless runs would fail) |
| D-008 | 2026-10-14 | **Treasury yields from the Federal Reserve Board (H.15 Data Download Program), not FRED** | Primary publisher, public domain, no key; avoids FRED's per-series third-party terms | FRED `DGS10` |
| D-009 | 2026-10-14 | **`make app` runs the baseline CLI until the web app exists (Week 5)** | The command contract must work from Week 1; the CLI uses the same model code the app will | A placeholder web page (rejected: shows nothing real) |
| D-010 | 2026-10-14 | **Building footprints deferred from pipeline v0** | Week 1 sources are federal and public-domain only; Microsoft footprints are ODbL (share-alike) and need runtime-only handling, added with the eligibility tiers in Week 2 | Include now |
