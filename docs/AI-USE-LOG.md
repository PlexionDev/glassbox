# AI-Use Log

Every change in which an AI tool generated code or text. Feeds [DISCLOSURES.md](DISCLOSURES.md).
Commits with the trailer `AI-Assisted: yes` must add a line here (Rules Gate R11).

| Date | Tool / model | What it generated | How it was verified |
| ---- | ------------ | ----------------- | ------------------- |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Read the kickoff package and starter template; cloned the repo; enabled Dependabot alerts (with Paul's OK). No code. | Paul reviewed the read-back and reconciliation list |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Rules Gate (`tools/rules_check.py`, config, git hooks), CI workflow (test / reproduce / rules / sbom), CodeQL upload switch, Dependabot ecosystems, Makefile + script wrappers, README, NOTICE, Disclosures stub, decisions log | Rules Gate run locally (expected failures only, then green); unit tests for the license evaluator; CI on push |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Pipeline v0: source registry (`pipeline/sources.yaml`), downloader, runner with provenance, PII guard, five national adapters (Census BPS, ACS Summary File, FHFA HPI, Fed H.15, NTD), fixture cutter, PA fixtures, adapter + pipeline tests, Data Provenance doc | Live run of all five sources; parsed values checked against the published files (e.g. Allegheny 2024 = 2,999 units; PA ACS housing units 5,806,452; 2024 10-yr Treasury 4.21%); 17 pytest tests offline; Rules Gate green |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Model v0 in TypeScript (seeded RNG, statistics, assumption validator, baseline forecast with napkin check), baseline CLI for `make app`, `assumptions/baseline.yaml` + `benchmarks.yaml`, model tests (invariants), network-block tests | 18 TypeScript + 18 Python tests offline; diagnosed and fixed an upward drift artifact (D-011) by comparing no-trend / 10 / 15 / 20-year variants on live PA data; PA result checked against the recent permit pace (napkin ratio 1.07) |
