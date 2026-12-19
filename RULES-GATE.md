# RULES-GATE.md — Glassbox
**Start here. Read with `CLAUDE.md` at the beginning of every session.** Public-safe (technical only). Supersedes the setup steps in KICKOFF.md.
**Prime directive: nothing gets committed, merged, run against outside services, or published unless it passes the Rules Gate below. Any doubt = stop and ask Paul.**

---

## 1. Current state (as of Oct 14, 2026)
- Repo **PlexionDev/glassbox** exists and is **PRIVATE** (verified: anonymous access returns 404).
- Created with GitHub's **importer** from the official starter `theturnout/housing-challenge-starter-template` (Apache-2.0). It is **not a fork** (forks of public repos can't be private). Organizers' commit history is preserved — keep it; it shows where our original work begins.
- Contents from the starter: `.github/` workflows, `data/`, `docs/` templates (Model & Assumptions Overview, Policy Scenario Comparison, Data Provenance, Disclosures), `examples/command-contract`, `.env.example`, `.gitignore`, `LICENSE`, `NOTICE`, `README.md`, `SECURITY.md`, `SUBMISSION_CHECKLIST.md`.
- **Read the starter's own `README.md`, `SUBMISSION_CHECKLIST.md`, `docs/*`, `data/*` and `examples/command-contract` before writing code. Where they conflict with anything we wrote, the organizers' files and the Official Rules win.**

## 2. Locations
| What | Where |
|---|---|
| Repository | `<projects folder>/permit` (clone of PlexionDev/glassbox) |
| Private notes + reference docs (never in the repo) | `<projects folder>/permit-private/` |
| Kickoff zip | `~/Downloads/permit-kickoff/` → move `private/*` to `<projects folder>/permit-private/`; copy `repo/CLAUDE.md` and this file into the repo root |

## 3. Session-start routine (every session)
1. `git status` clean; on a feature branch, never commit straight to `main` for non-trivial work.
2. Re-read §5 (disqualifiers) — 30 seconds.
3. Confirm repo is still private: `gh repo view PlexionDev/glassbox --json visibility` → `PRIVATE`.
4. Pull the starter upstream for rule/template updates: `git fetch https://github.com/theturnout/housing-challenge-starter-template main` and review changes to docs/checklists (organizers update them).

---

## 4. THE RULES GATE
Every change must pass **all applicable checks** before commit/merge. Implement as `make rules-check` (runs locally, in a pre-commit hook, and in CI). R19 was added on 2026-10-15 (copy guide); R20 on 2026-11-07 (test guards, D-338). Failures block the commit. Items marked **(manual)** are confirmed by Claude Code in the PR description and by Paul before submission.

### 4a. Automated checks (`make rules-check`)
| ID | Check | Rule it protects | Implementation |
|---|---|---|---|
| R1 | **No secrets** (working tree + full history) | Gate: no committed secrets | `gitleaks detect` (and `gitleaks protect --staged` pre-commit) |
| R2 | **Dependency licenses** all permissive and compatible with closed-source downstream use; **fail** on GPL/AGPL/LGPL/MPL/EUPL/CC0/Unlicense/SSPL/BUSL/unknown/non-commercial | Licensing rules; SBOM is source of truth | `license-checker --onlyAllow` (npm) + `pip-licenses --fail-on` (Python); allowlist: MIT, Apache-2.0, BSD-2/3-Clause, ISC, 0BSD, Python-2.0, Zlib (anything else → ask) |
| R3 | **Our license** is Apache-2.0; `LICENSE` + `NOTICE` present; README states the choice | Approved license | file presence + string check |
| R4 | **No large data in repo**: no file > 5 MB; no data extensions (`.parquet .csv .geojson .shp .gpkg .tif .zip`) outside `data/sample/` (fixtures ≤ 1 MB each, synthetic or tiny public extracts; location per the starter template, docs/DECISIONS.md D-002), except frozen inputs in `data/frozen/` listed with a matching SHA-256 in `data/frozen/manifest.json` (each ≤ 5 MB; D-218) | No large datasets; automated acquisition | size/extension scan |
| R5 | **No PII**: fixtures and committed text scanned for owner-name/address/email/phone patterns; known PII fields (e.g., CT `Owner`, `Co-Owner`, mailing address) dropped in pipeline code | No sensitive/PII data | regex scan + pipeline unit test asserting dropped columns |
| R6 | **Data provenance complete**: every source in `pipeline/sources.yaml` has URL, publisher, license, terms link, version/vintage, access date, cleaning notes, limitations; license status ∈ {ok, conditional-documented}; restricted sources absent | Data documentation + licensing | schema validation |
| R7 | **Automated acquisition only**: every dataset fetched by `make data` from an authoritative URL; no manual-download steps; no logins/request forms | Reproducibility gate | lint `sources.yaml` (access_method ≠ manual/request_form/login) |
| R8 | **Tests pass on clean checkout** with the documented command | Gate: automated tests | CI job: fresh clone → `make setup && make test` |
| R9 | **Reproducible setup**: README commands run end to end in CI with fixtures, no undocumented steps | Gate: reproducible setup | CI job: fresh clone → `make all` (fixture mode) |
| R10 | **Memory-safe languages only** (TypeScript/JavaScript, Python); no C/C++ authored by us | Language rule | file-type scan |
| R11 | **AI-use log updated** when AI generated code in the change | AI disclosure | PR/commit trailer `AI-Assisted: yes` requires a new `docs/AI-USE-LOG.md` entry |
| R12 | **No restricted sources/libraries** used: National Zoning Atlas/Mercatus atlas files, S&P 500 (FRED SP500), Moody's/ICE spreads, NAHB HMI, Tennessee parcels as core, Mapbox GL ≥v2, Google Maps/tiles, PolicyEngine. Never in `pipeline/sources.yaml`, `adapters/`, `model/`, `app/` (any file type); in `data-catalog/*.json` only on rows with `status: restricted_not_used` (schema-enforced field); not in other code/config | Licensing/data rules | denylist per path + catalog row status |
| R13 | **No strategy content** (competitors, outreach, funding, pricing, business plans) | Privacy (repo becomes public) | keyword grep on staged files; matches → move to `<projects folder>/permit-private/` |
| R14 | **Number validator**: every number in generated briefs/docs matches the cited model run ID | Methodological soundness / transparency | `tools/brief_check.py` over `docs/generated/`: each number is an anchor (source file, JSON Pointer, rounding rule) checked against the committed run file it cites; any digit outside an anchor or a listed literal fails; PDFs must be prints of the current HTML (D-170) |
| R15 | **Economic invariants + napkin checks** pass | Methodological soundness | `make test` suites |
| R16 | **Document limits**: Model & Assumptions Overview ≤ 25 single-spaced pages; Policy Scenario Comparison ≤ 4 pages; slide deck ≤ 30 slides (PDF) | Deliverable limits | page/slide count on exported PDFs; generated brief PDFs: one page for a Brief, ten for a Full brief (`generated_pdf_page_limits`, D-170); dashboard output sample PDFs in docs/generated/outputs: two pages for a briefing memo, page count reported for the kinds with no stated length (`generated_outputs_pdf_page_limits`, D-371) |
| R17 | **No network calls** from `/model` or tests | Reproducibility | test runner with network disabled |
| R18 | **No secrets needed**: app and pipeline run without any API key (keys optional, from env, never required) | Secrets gate | CI runs with empty env |
| R19 | **Copy guide**: no banned words ("AI-powered", "algorithm", "engine", "black box", "proprietary", "predicts", "guarantees", "magic", "smart") in user-facing copy — docs, assumptions, data catalog, CLI output, model headers, app; and not the former product name (its acronym and long form, case-sensitive patterns in tools/rules/config.yaml; D-058) | Transparency & positioning (CLAUDE.md §18) | word-form regex over copy files; verbatim third-party names allow-listed |
| R20 | **Test guards G-A to G-G** in every registration from E-189 on (D-338): per-phase readings, no bundling, pre-declared fallback, no hand-fixed strengths, audit of passing components, a recorded dry-run commit that exists in git, and a review-record requirement; earlier registrations grandfathered | Methodological soundness (docs/TEST-GUARDS.md) | `tools/prereg_lint.py` over `validation/registrations/*.json`, `validation/*registration*.json`, `validation/*prereg*.json`; scoring refused by `pipeline/scoring_unlock.py` unless the reviewed commit, dry run, branch tracking and clean tree all hold |
| R21 | **No developer paths** in tracked files (D-460 (repro lane)): no absolute home-directory path (`/Users/<name>/`, `/home/<name>/`, a Windows `\Users\` path) and no macOS temporary-folder path; sealed paths are skipped by exclusion pathspecs; ten SHA-256-pinned scored records keep the path they were read from, listed with their reason in `tools/rules/config.yaml` (`local_path_pinned`) | Reproducibility (a path on one person's machine cannot be followed by anyone else) | `git grep` over tracked files (or staged files in the commit hook) with the patterns in `tools/rules/config.yaml` (`local_path_patterns`, `local_path_exclude_pathspecs`) |

### 4b. Manual checks (state them in every PR description)
| ID | Check | Rule |
|---|---|---|
| M1 | Work is **original**, created during the Registration/Coding Periods; any pre-existing open-source used is listed in Disclosures; **no EaseScore/Plexion code** | Originality |
| M2 | Only **Paul** builds (with AI tools); no code written by mentors or others | Team rules |
| M3 | Paul can **explain** what the change does (two-sentence summary in the PR) | AI-assisted code must be explainable |
| M4 | New dataset: **terms read** and recorded; allows downstream incl. commercial use; free access path | Data licensing |
| M5 | New dependency: license confirmed, actively maintained, no known critical/high vulnerabilities | Dependency rules |
| M6 | Scope: baseline + benchmark scenario definitions unchanged from the Official Rules (ADU ≥600 sq ft, no added parking; middle 2–6 units ≤3 stories; TOD stops+distance defined and justified; parking assumption stated; fees 50% of $50,000/unit); state level; five-year horizon | Scope rules |
| M7 | Outputs show **ranges/uncertainty**, drivers, sensitivity, and limits — no point-only forecasts | Judging guidance |
| M8 | No media statements about or on behalf of Arnold Ventures / The Turnout; no use of their names/logos beyond factual reference | Conduct rule |
| M9 | Repo still **private**; nothing deployed publicly | Privacy (until Paul says) |

### 4c. GitHub security gates (enable now, verify when public)
- **Dependabot alerts + security updates:** enable now (work on private repos).
- **Secret scanning + push protection / CodeQL:** may require a public repo or paid plan; keep the template workflows in place. Until public, **R1 (gitleaks)** and local CodeQL-equivalent linting cover us. **After going public (Dec 8–10): confirm secret scanning is on with zero alerts and CodeQL has run with no unaddressed critical/high findings.**
- **SBOM:** export from GitHub (Insights → Dependency graph → Export SBOM) once public; CI also produces a CycloneDX SBOM now (`/docs/sbom/`).

---

## 5. DISQUALIFIERS — never do these
1. Commit a secret (even briefly — history counts).
2. Add a copyleft or unknown-license dependency.
3. Commit large datasets or require manual data downloads.
4. Include PII or restricted data.
5. Ship a broken setup or failing tests on a clean checkout.
6. Leave Dependabot/CodeQL/secret scanning off, or unaddressed critical/high findings, at submission.
7. Miss the deadline (**Dec 16, 11:59 PM ET; we submit Dec 15**) or exceed deliverable limits.
8. Submit non-original or undisclosed third-party work; include EaseScore/Plexion code.
9. Use AI-generated code Paul can't explain; fail to disclose AI tools/models/APIs.
10. Use a non-approved license for our code (must be Apache-2.0/MIT/BSD-3/BSD-2; we use Apache-2.0).
11. Speak for Arnold Ventures / The Turnout or use their marks without permission.

---

## 6. Phase 1 — Foundation (scope unchanged, now gated; phases in CLAUDE.md §8)
1. Read the starter's files; reconcile with CLAUDE.md; note conflicts in `docs/DECISIONS.md`.
2. Implement `make rules-check` (R1–R18 where applicable now) + pre-commit hook + CI job **first**, before any feature code.
3. Folder skeleton (CLAUDE.md §3), `make setup / data / test / app / all`, fixture mode.
4. `pipeline/sources.yaml` + pipeline v0: Census BPS, ACS, FHFA HPI, NTD, Fed H.15 (and other Fed/federal series only).
5. PA baseline v0 with ranges; `assumptions/*.yaml` v0.
6. `docs/DECISIONS.md`, `docs/AI-USE-LOG.md` (log today's setup), Disclosures stub listing the starter template (Apache-2.0) as pre-existing material.
7. All checks green; small commits; report to Paul in plain English.
8. Separately: run `<projects folder>/permit-private/reference/DATA-RECON-MISSION.md` **metadata-only** → `data-catalog/` (R4/R5/R13 apply to its outputs).

## 7. Pre-submission audit (Dec 8–15)
- Run `make rules-check` on a fresh clone; all green.
- Full-history scans: gitleaks, strategy keywords, data files, PII.
- Go public only on Paul's instruction → confirm secret scanning (zero alerts), CodeQL (no unaddressed critical/high), Dependabot on → export SBOM.
- Walk the organizers' `SUBMISSION_CHECKLIST.md` line by line; record each item as ✅ with evidence.
- Deliverables: tool link, deck PDF ≤30, video ≤5 min no-login link, Overview ≤25 pp, Policy Comparison ≤4 pp, SBOM, Data Provenance, Disclosures.
- Submit via the HackHQ link sent to the Team Leader by **Dec 15**; save confirmation.
