# Disclosures

AI-assisted development is welcome. This document exists so reviewers can
confirm that the tool's code, models, services, and dependencies are compatible
with the challenge's open-source and downstream-use requirements.

> **Status:** Foundation-phase stub — kept current as the build proceeds; finalized before submission.

# AI-Assisted Code Generation

| Tool | Model | How it was used | Verification |
| ---- | ----- | --------------- | ------------ |
| Claude Code (Anthropic) | Claude Opus 5.5 (`claude-opus-5-5`) | Drafts code, tests and documentation under Paul Martinez's direction; every change is logged in [AI-USE-LOG.md](AI-USE-LOG.md) | Automated tests, the Rules Gate (`make rules-check`), and Paul's review; Paul can explain every module |

Anthropic's commercial terms assign rights in generated output to the user, which permits releasing it under Apache-2.0. *(To confirm against the current terms before submission.)*

Commits containing AI-generated code carry the trailer `AI-Assisted: yes`; the Rules Gate (R11) rejects such a commit unless it also updates the AI-use log.

# Pretrained Models, Weights, and Embeddings

None. The tool does not use any pretrained model. (An optional, off-by-default assistant for reading bill text may be added later; if so it will use a permissively licensed model and be listed here.)

| Model / asset | Source | License / terms | Restrictions |
| ------------- | ------ | --------------- | ------------ |
| none | — | — | — |

# External APIs and Hosted Services

The tool needs no API key and no hosted service to run. `make data` downloads public files from the publishers listed in [DATA_PROVENANCE.md](DATA_PROVENANCE.md) (U.S. Census Bureau, FHFA, Federal Reserve Board, U.S. DOT). The model and the app run entirely on the user's machine.

# External Timestamping Tool (pre-registration only)

Forecast pre-registrations (D-083) are tagged in git and also timestamped with **OpenTimestamps**. Only the SHA-256 hash of each `prereg.json` is sent to the public OpenTimestamps calendar servers; the forecast itself is never sent. That hash is later anchored in the Bitcoin blockchain, so anyone can verify that the file existed before its outcome was released.

- **Tool:** `opentimestamps-client` (PyPI, LGPL-3.0). It is run as an external command through `uvx`, the same way git and gpg are run. It is **not** a dependency of Glassbox: it is not in `pyproject.toml`, `uv.lock` or the SBOM, it is not shipped, and it is not needed to set up, build, test or run the model or the app.
- **Who uses it:** only the project maintainer, at the moment of pre-registration (`python -m pipeline.retrocast timestamp <case>`). Scoring records whether the proof verifies. The test suite mocks the tool and makes no network calls.
- **Verifying a proof:** see D-083 for the third-party steps (`ots verify prereg.json.ots`).

# Sealed Retrocast Cases: Literature Sightings

While reading D'Amico, Soltas & Wang (working paper, September 2026) for the permit shot clock lever (E-080), the assistant had the paper's city table on screen; it has rows for three sealed retrocast cases (Raleigh, Grand Rapids, Spokane). Each row pools permit counts, permits per 10,000 people and unadjusted permit durations over the city's coverage window to 2025, across all new housing types, from city permit records. A light sealing review (D-118) found that no scored measure (units in 2–4 unit buildings in the post-reform years, Census Building Permits Survey) can be recovered from these rows, and that no value from them was recorded or used in any fit. Details are in each case's exposure table in `validation/retrocasts/fresh_cases.json`. Paul accepted that verdict for all three cases on 2026-10-17; none was relabelled.

**E-105 seal slip (2026-10-17, D-142).** The baseline-bias diagnosis as first committed (a39ed92) read the national county permit table without the seal helpers and built, for each state and back-test origin, sums of county 3-year and 15-year mean permits. For origins 2018, 2019 and 2020, Michigan's sums included Kent County's (26081, Grand Rapids) 2018–2020 permits; they were used in memory only, to form county shares for one pooled national correlation. No Kent-only value and no Michigan figure was printed, displayed or read. It was fixed before E-105 was pre-registered (4cfe0c9); the only effect was 0.001 on one pooled figure. State sums in that script now refuse any sealed county-year (pipeline/sealed.py `assert_unsealed_years`, tests in tests/python/test_sealed.py). In the same task the assistant printed national annual permit totals for 2000–2025 over all counties without the seal filter; each total includes the sealed counties' post-seal years (Kent, Wake, Durham, Spokane County, Montana), and no county or state figure was printed. Both are recorded in the Grand Rapids exposure table (the national totals also in Raleigh's) in `validation/retrocasts/fresh_cases.json`; Paul, 2026-10-17: Grand Rapids stays a fresh case with full disclosure (after a check that no Kent-specific value reached any fit and that the only numeric effect was 0.001).

Paul, 2026-10-17: Grand Rapids and Raleigh stay fresh cases, with the national-totals exposure disclosed: the national annual totals printed in the E-105 task (which include Wake, Durham, Kent, Spokane County and Montana post-seal years) are disclosed here and in both cases' exposure tables. Since D-151, sealed county-years are excluded from national, regional and state aggregates by default; opting out needs an explicit flag with a reason and is logged.

# FEMA Data Terms (OpenFEMA and National Risk Index)

This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA (NFIP policies, https://www.fema.gov/api/open/v3/NfipPolicies, v3). This product uses the Federal Emergency Management Agency's National Risk Index dataset API or downloadable datasets but is not endorsed by FEMA (NRI v1.20, county table, bulk download). FEMA's NRI terms say users "agree not to reverse engineer, decompile, or attempt to access or derive the underlying datasets, structures, or information from these datasets" and "will cease using the data and destroy any copy you may have if requested by FEMA"; OpenFEMA's terms ask users not to re-identify individuals or publish facts that could identify them (https://www.fema.gov/about/openfema/terms-conditions). How Glassbox complies (D-055):

- **Fetched at run time, never committed:** raw FEMA files and API pages live only in `data/raw/` (git-ignored). Committed test fixtures hold only county-level aggregates or published county values.
- **County aggregates only:** NFIP results are published by county × occupancy × flood-zone group, with cells under 10 policies suppressed. Only published NRI county values are used; nothing is backed out.
- **One-command purge:** `make purge-fema` deletes every cached FEMA file and every table built from one, so a deletion request can be honored at once.

# Dependency Licenses

All dependencies are checked automatically by `make rules-check` (R2) against an allowlist of permissive licenses (MIT, Apache-2.0, BSD-2/3-Clause, ISC, 0BSD, Python-2.0, Zlib). The SBOM is the source of truth; CI produces CycloneDX SBOMs on every push.

| Dependency | License | Runtime or dev-only | Notes |
| ---------- | ------- | ------------------- | ----- |
| polars | MIT | runtime (pipeline) | dataframes, Parquet |
| PyYAML | MIT | runtime (pipeline) | YAML |
| openpyxl, et_xmlfile | MIT | runtime (pipeline) | reads FHFA's and Treasury's Excel files |
| pypdf | BSD-3-Clause | runtime (pipeline, Rules Gate) | reads PNNL's county climate-zone table; R5 reads PDF fixtures |
| hyparquet | MIT | runtime (model CLI/app) | reads Parquet in JavaScript |
| yaml | ISC | runtime (model CLI/app) | reads assumption files |
| pytest, pluggy, iniconfig, pytest-socket | MIT | dev | tests |
| packaging | Apache-2.0 OR BSD-2-Clause | dev | via pytest |
| Pygments | BSD-2-Clause | dev | via pytest |
| pip-licenses, wcwidth | MIT | dev | license check |
| prettytable | BSD-3-Clause | dev | via pip-licenses |
| typescript (+ platform binaries) | Apache-2.0 | dev | type checking |
| @types/node, undici-types | MIT | dev | type definitions |

Considered and **not** used because a transitive dependency failed the allowlist: vitest (pulls in `lightningcss`, MPL-2.0) and license-checker (pulls in CC0-1.0 and BlueOak-1.0.0 packages). See [DECISIONS.md](DECISIONS.md) D-006.

# Generated or Copied Code

- **Challenge starter template** (`theturnout/housing-challenge-starter-template`, Apache-2.0): this repository was created from it. Retained: `.github/` workflows and templates, `docs/` deliverable templates, `examples/command-contract/`, `.env.example`, `.gitignore`, `LICENSE`, `SECURITY.md`, `SUBMISSION_CHECKLIST.md`, `data/README.md`, `data/DATA_SOURCES.md`. Our modifications are visible in git history after the organizers' commits.
- No other code has been copied or adapted.
