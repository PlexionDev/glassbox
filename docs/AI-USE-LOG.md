# AI-Use Log

Every change in which an AI tool generated code or text. Feeds [DISCLOSURES.md](DISCLOSURES.md).
Commits with the trailer `AI-Assisted: yes` must add a line here (Rules Gate R11).

| Date | Tool / model | What it generated | How it was verified |
| ---- | ------------ | ----------------- | ------------------- |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Read the kickoff package and starter template; cloned the repo; enabled Dependabot alerts (with Paul's OK). No code. | Paul reviewed the read-back and reconciliation list |
| 2026-10-14 | Claude Code / Claude Opus 5.5 | Rules Gate (`tools/rules_check.py`, config, git hooks), CI workflow (test / reproduce / rules / sbom), CodeQL upload switch, Dependabot ecosystems, Makefile + script wrappers, README, NOTICE, Disclosures stub, decisions log | Rules Gate run locally (expected failures only, then green); unit tests for the license evaluator; CI on push |
