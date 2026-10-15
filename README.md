# PERMIT — Policy Evaluation and Residential Market Impact Tool

**A glass-box model of housing legislation.** PERMIT estimates how many homes a reform is likely to add over five years — as a range with odds, never a single number — shows the calculation behind every number, lets you see and change every assumption, and is being tested against reforms that already happened. Independent and open source; every result is traceable to its sources and reproducible with one command. Pennsylvania is the showcase state; the method runs for any state on national data.

> **Status: Phase 2 (Core model) of 8.** The data pipeline (five federal sources), a Pennsylvania baseline forecast with ranges, four benchmark scenarios (ADUs, missing middle, parking, development fees) with a sensitivity panel are in place for Pennsylvania and New Hampshire; the baseline includes mean reversion and interest-rate and cost conditions. The remaining scenarios, the validation harness and the interactive app follow — see the phased plan in [CLAUDE.md](CLAUDE.md) §8.

## What this tool does

- **Outcome measure:** housing units authorized by building permits (Census Building Permits Survey), by county, summed to the state, annually for five years.
- **Baseline:** what is likely to be permitted under current law, with an 80% range (P10–P90).
- **Benchmark scenarios (in progress):** all five — ADUs, missing middle, transit-oriented density, parking-requirement reduction, and development-fee reduction — plus Pennsylvania bills as state-specific scenarios.

## Command contract

Every command works from a clean checkout. No API keys or accounts are needed.

| Step  | Command | Notes |
| ----- | ------- | ----- |
| Setup | `make setup` | Installs pinned Python (via `uv`) and Node (`npm ci`) dependencies; installs the git hooks |
| Data  | `make data` | Runs the pipeline on the small offline extracts in `data/sample/` (default; minutes, no network). `make data-live` downloads every dataset from its authoritative source into `data/` (not committed); flood insurance covers the demo states unless you run the optional `make data-flood-national` (~70 min) |
| Run   | `make app` | Runs the tool. For now: prints the Pennsylvania baseline plus the ADU and fee benchmarks and writes `outputs/run_42.json` (`node cli/run.ts --state 33` for New Hampshire, or any state's FIPS code). The web app arrives in the Experience phase |
| Test  | `make test` | Python and TypeScript suites, with network access disabled |
| All   | `make all` | `setup` + `data` + `test` + `app`, fully offline by default (`make all FIXTURES=0` for live data) |
| Rules | `make rules-check` | The Rules Gate: secrets, licenses, data, PII, provenance (see [RULES-GATE.md](RULES-GATE.md)) |

**Environment assumptions:** macOS or Linux with `make`, [`uv`](https://docs.astral.sh/uv/) ≥ 0.9 (installs Python 3.14 itself), Node.js ≥ 24, and `git`. `make rules-check` also needs [`gitleaks`](https://github.com/gitleaks/gitleaks). `scripts/setup.sh`, `scripts/run.sh` and `scripts/test.sh` are thin wrappers around the same make targets.

## Data

No data is committed except tiny test extracts in `data/sample/`. `make data-live` fetches each source listed in [`pipeline/sources.yaml`](pipeline/sources.yaml), records a checksum and access time for every file in `data/processed/provenance.json`, and writes clean tables as Parquet. Full provenance: [docs/DATA_PROVENANCE.md](docs/DATA_PROVENANCE.md).

## Repository layout

| Folder | What lives there |
| ------ | ---------------- |
| `assumptions/` | Every model parameter as YAML: value, distribution, units, source, rationale |
| `adapters/` | One module per data provider: `fetch()` raw files, `clean()` into canonical tables |
| `pipeline/` | `make data` runner, source registry, provenance |
| `model/` | Pure TypeScript model functions (no I/O), shared by the CLI and the app |
| `cli/` | Command-line entry points that read data and call the model |
| `districts/`, `bills/`, `app/` | Legislative districts, bill encodings, web app (later phases) |
| `tests/` | Python and TypeScript tests; fixtures in `data/sample/` |
| `tools/` | The Rules Gate |
| `docs/` | Required deliverables, decisions log, AI-use log |

## Documentation

- [Model & Assumptions Overview](docs/MODEL_AND_ASSUMPTIONS.md) — how the tool works and what it assumes
- [Policy Scenario Comparison](docs/POLICY_SCENARIO_COMPARISON.md) — scenario ranking and drivers
- [Data Provenance](docs/DATA_PROVENANCE.md) — sources, licenses, and cleaning steps
- [Disclosures](docs/DISCLOSURES.md) — AI tools, pretrained models, and external services
- [Decisions](docs/DECISIONS.md) and [AI-use log](docs/AI-USE-LOG.md)
- [Presentation Guide](docs/PRESENTATION_GUIDE.md) — slide deck and demo video guidance

## License

This project is licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)), the challenge's recommended default: its express patent grant is the safest choice for a tool that agencies or others may later adopt or build on. Every dependency must also be permissively licensed; `make rules-check` enforces this.

## Team

Plexion — Paul Martinez (Team Leader). All contributors agree to the license and the challenge's [Official Rules](https://housingchallenge.turnout.rocks/rules.html).
