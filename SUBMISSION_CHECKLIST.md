# Submission Checklist

This checklist is advisory and is not a guarantee that a submission will be deemed complete. Refer to the [Official Rules](https://housingchallenge.turnout.rocks/rules) for all submission requirements.

## Eligibility gates

- [x] Reproducible setup from documented commands: `make setup` (or `scripts/setup.sh`) from a clean checkout; rechecked from a fresh clone on 2026-11-10 (D-371; docs/GATE-DRY-RUN.md); re-run at the freeze-5 tag and at submission
- [x] Automated tests covering core logic, with a documented run command: `make test` (or `scripts/test.sh`); rechecked from a fresh clone on 2026-11-10 (D-371); re-run at the freeze-5 tag and at submission
- [ ] No committed secrets; secret scanning enabled, zero unresolved alerts. In the repository: gitleaks on every commit (pre-commit hook) and over the full history (`make rules-check`, CI), no leaks (SECURITY.md). At publication (W15), in GitHub settings: secret scanning and push protection on, then confirm zero alerts; private vulnerability reporting on. Evidence once public: `tools/release/gates_evidence.sh` (read-only) writes `docs/GATES-EVIDENCE.md` with the status, open alerts by severity and run links.
- [ ] Local absolute paths scrubbed before any public release (D-399): search committed records for "/Users/" and "/private/" with a pathspec that excludes the sealed and locked paths (for example `git grep -l -e /Users/ -e /private/ -- . ':!validation/retrocasts' ':!validation/locked_test_set.json' ':!validation/sealed_county_years.json' ':!validation/fresh_adu' ':!data/asof'`) and replace each path with a repository-relative one or a placeholder. Known files on 2026-11-11: docs/DECISIONS.md, validation/accuracy/e188* (e188_development.json, e188_result.json, e188_amendment_2/*.json), validation/accuracy/e189/dry_run.json, validation/litbench/*/spec.json. Sealed retrocast files (validation/retrocasts/grand_rapids_housing_now_2018/score.json, validation/retrocasts/raleigh_missing_middle_2021/score.json) also hold such paths: the issue is recorded here and handled only when they are unsealed, never by opening them now
- [ ] Dependabot alerts and CodeQL enabled; no unaddressed critical/high findings. In the repository: `.github/dependabot.yml` (Actions, uv, npm at `/` and `/app`), `.github/workflows/codeql.yml` (triggers off while private, D-120). At publication (W15), in GitHub settings: code scanning on (this workflow or default setup, not both), first run checked; the dependency graph's SPDX SBOM exported. Evidence once public: `tools/release/gates_evidence.sh` (read-only) writes `docs/GATES-EVIDENCE.md` with the status, open alerts by severity and run links. CodeQL's triggers are restored by `git apply tools/release/codeql-public.patch` after the switch to public.
- [x] Approved OSI-compliant license (Apache-2.0 default; MIT/BSD-2/BSD-3 allowed): `LICENSE` and `NOTICE`; every dependency permissive (R2); re-run at the freeze-5 tag and at submission

See docs/REPO_SETUP_GUIDE.md for turning on the repository security settings.

## Deliverables

- [ ] Interactive tool (functional)
- [ ] Slide deck (≤ 30 slides, PDF)
- [ ] Demo video (5 minutes, viewable without an account)
- [ ] Model & Assumptions Overview (≤ 25 pages)
- [ ] Source code (public GitHub repo)
- [ ] Software Bill of Materials (SBOM)
- [ ] Policy scenario comparison (≤ 4 pages)
- [ ] Page limits checked on printed PDFs: run `make outputs-samples`, then `make briefs-pdf` (prints every HTML page under docs/generated: the briefs, the Policy Scenario Comparison and the dashboard output samples in docs/generated/outputs; D-371), then the Rules Gate (`make rules-check`) with the PDFs present, so R14 checks each PDF against its page and R16 the page limits (both skip the PDFs when none exist; D-369). R16 limits the sample briefing memos to the two pages the outputs page states (D-371)

## Scope and disclosures

- [ ] Baseline + at least three benchmark scenarios modeled at the state level
- [ ] Data provenance documented
- [ ] AI tools, models, APIs, and dependencies disclosed
