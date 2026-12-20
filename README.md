# Glassbox Housing

**An open, glass-box model of housing legislation. Every number traceable.** [glassbox.org](https://glassbox.org)

Glassbox estimates how many homes a housing reform is likely to add over five years (as a range with odds, never a single number), shows the calculation behind every number, lets you see and change every assumption, and is tested against places where the answer is known. Pennsylvania is the showcase state; the method runs for any state on national data.

> **Status:** Production is model version 6 (`freeze-6`), the version the web app names on every page; the model tag identifies the frozen forecasts. Use the submitted Commit SHA to reproduce the full application. Every published run carries model code hash `f8f9e6babeabb1b4` ([validation/regeneration_record.json](validation/regeneration_record.json)). The previous build, freeze-5 (tagged `freeze-5.1`) is kept in git history. The legislative layer (Pennsylvania bills, district results), the briefs, the generated documents and the web app (`app/`) publish the model version 6 figures. No reform case scored once has passed: the two blind tests (Raleigh, Grand Rapids) failed, and so did the Spokane tuning case, scored once against freeze-5 ([docs/WEAKNESSES.md](docs/WEAKNESSES.md), W20). Phased plan: [CLAUDE.md](CLAUDE.md) §8. Known limits and disclosures are in [docs/MODEL_AND_ASSUMPTIONS.md](docs/MODEL_AND_ASSUMPTIONS.md) and [docs/DISCLOSURES.md](docs/DISCLOSURES.md).

This README follows the structure of the [Social Science Data Editors' template README](https://social-science-data-editors.github.io/template_README/) for replication packages (decision record "conventions economists trust"). Decisions and experiments are cited by the name of their record: decision records are rows of [docs/DECISIONS.md](docs/DECISIONS.md), experiment records rows of [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md), and Rules Gate checks rows of [RULES-GATE.md](RULES-GATE.md).

## Check the release

Run `make review-kit` to build and test a portable ZIP with the published tables, historical comparison data and a standalone verifier. Run `make national-tables check-current` with Python 3.11 or later to [rebuild the published tables](docs/REBUILD_PUBLICATION.md) for 49 states and DC. It checks the saved distributions, the dated forecasts and the recorded comparison. After setup, `make validate-current` creates fresh sample runs and checks the fee response. The [original simulation check](docs/REPLAY_NATIONAL.md) uses `make verify-release` and requires a separate original input archive. The prepared original-input rerun matched all [204,661 five-year values](tools/evidence/national_replay.json) across 53 commands. A fresh checkout does not contain that archive.

**How did the trend perform?** Across [282 historical comparisons](tools/baseline_replay/NATIONAL.md), repeating the last year's pace gave 19.72% error against 21.82% for the trend before calibration and law adjustments. Both figures weight by permit volume. The periods overlap, the history includes revisions and 23 jurisdictions have only partial coverage. These totals cannot tell us what a bill caused. In Evidence Lab, choose Methods and sources to reach Current model or National results. See [reproduction limits and commands](docs/REPLICATION.md).

**[Evidence Lab](docs/EVIDENCE_LAB.md)** opens at `/methods/#lab`. Choose a Pennsylvania proposal and compare three economic scenarios. Change one assumption, inspect the underlying studies, then check historical performance against simple alternatives. The separate worksheets estimate the rent a project would need to cover expenses and debt, or compare permit changes across two areas. They leave the published forecasts unchanged.

## Overview

The code in this repository builds every input table from public sources (`pipeline/`, `adapters/`), runs the model (`model/`, called by `cli/`) for a state, and writes one result file per run (`outputs/run_<state FIPS>.json`) with ranges, the math behind them, a sensitivity panel and a Reproduce block (run ID, model version, data checksums, command). A fully offline run on the committed extracts takes minutes; a full live rebuild takes hours (mostly federal hazard services).

- **Outcome measure:** housing units authorized by building permits (Census Building Permits Survey), by county, summed to the state, annually for five years (2027 to 2031).
- **Baseline:** what is likely to be permitted under current law, with a range (P10 to P90).
- **Scenarios:** the five challenge benchmarks (ADUs, missing middle, transit-oriented density, parking-requirement reduction, development-fee reduction), plus a fee companion on documented local fees (Pennsylvania and Texas today, experiment record "fees per new home"), four Pennsylvania bills run from their printed text (HB 2186, SB 1346, HB 2185, HB 2155; each died at the end of the 2025 to 2026 session; analyzed as a proposal), and optional policy levers.
- **How results are presented** The ADU bills lead, labelled "likely high". Actual permits in the locked ADU test came in at about 0.69 times the estimate, inside the band registered before scoring (0.5 to 2, `validation/final_accuracy.json`). This check was scored once on an earlier model version. The current figures were not rescored.
- **Other reforms** Glassbox shows these four scenarios in full, keeps them out of the headline and does not rank them. Each result carries a warning before its number.
  - **Missing middle** "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower."
  - **Development fees** "Shown as a scenario only: the model's response to a fee cut fails its check against published studies."
  - **Parking** "Shown as a scenario only: no past reform to test against."
  - **Transit-oriented density** "Shown as a scenario only: no past reform to test against; the one direct US study found no effect."

The Saint Paul parking and Florida fee tests measured total permits under an earlier model. Neither test isolated the effect of the reform itself.

## Data availability and provenance statements

### Statement about rights

- [x] The authors have legitimate access to and permission to use the data used in this package.
- [x] The authors have documented permission to redistribute the data contained in this package. Only small extracts are committed (`data/sample/`, each file ≤ 1 MB); everything else is downloaded from its publisher at run time.

### Summary of availability

- [x] All data **are** publicly available (no keys, accounts or fees).
- [x] Some data **cannot be fetched again by script**: three sources whose terms clear are now refused by the source guard (FEMA NRI, OpenFEMA NFIP, California HCD APR; decision record "terms-hunt rulings"; the BTS rail stops they once included were replaced by the NTD Facility Inventory on 2026-12-01), so a replicator gets their committed tables, not fresh copies; and the published runs record data mode "mixed" (their input tables were built over more than one pipeline pass, in more than one mode), so each table's checksum in a run's Reproduce block, not one mode, says what was used. Details in [data/README.md](data/README.md).
- [ ] Some data **cannot be made** publicly available.
- [ ] **No data can be made** publicly available.

### Details on each data source

Every source (publisher, URL, version, access date, license or terms, and cleaning steps) is listed in [docs/DATA_PROVENANCE.md](docs/DATA_PROVENANCE.md) and machine-readably in [`pipeline/sources.yaml`](pipeline/sources.yaml); each run records a checksum and access time for every file in `data/processed/provenance.json`. Most sources are U.S. Government works (public domain). Sources with conditions:

| Source | Terms | How Glassbox complies |
| ------ | ----- | --------------------- |
| FTA National Transit Database Facility Inventory (rail stations) | Public Domain U.S. Government | Attribution in [NOTICE](NOTICE); stations with map coordinates only |
| FEMA OpenFEMA (NFIP policies), FEMA National Risk Index | U.S. Government works with FEMA terms: "not endorsed by FEMA" notice, no re-identification, no reconstructing the underlying data, deletion on request | County aggregates only; raw records never committed; `make purge-fema` ([docs/DISCLOSURES.md](docs/DISCLOSURES.md)) |
| USDA Forest Service Research Data Archive (wildfire) | CC-BY | Citation in NOTICE |
| California HCD Annual Progress Reports (data.ca.gov) | "No restrictions on public use"; written confirmation requested | County × year sums only |
| State parcel services (validation counts) | Disclaimer-only or attribution requested | Count queries only; no records, geometry, owner or address fields |

Restricted sources are never used (list in [CLAUDE.md](CLAUDE.md) §1, enforced by `make rules-check`, the Rules Gate's restricted-sources check).

## Computational requirements

### Software requirements

- macOS or Linux with `make` and `git`
- [`uv`](https://docs.astral.sh/uv/) ≥ 0.11 (CI and the clean-checkout dry run use 0.11.6): installs the Python in `.python-version` (3.14) and the pinned packages in `uv.lock` (polars, PyYAML, openpyxl, pypdf, pyshp; pytest for tests)
- Node.js 24 (`.nvmrc`) with npm: packages pinned in `package-lock.json` (hyparquet, yaml; TypeScript for type checks) and in `app/package-lock.json` (the web app: React, MapLibre GL JS, Vite)
- `gitleaks` for `make rules-check` and for the pre-commit hook that `make setup` installs (so only to commit, not to set up, test or run)
- Optional, for the wildfire raster step only: `rasterio` (installed on demand with `uv run --with rasterio`)

All dependencies are permissively licensed (checked by `make rules-check`, the Rules Gate's dependency licence check). No API keys are needed.

### Controlled randomness

- [x] Random seeds are set in code: every Monte Carlo run uses a fixed seed (recorded in each run's Reproduce block); the cross-validation lock uses a fixed salt (`pipeline/crossval.py`).

### Memory, runtime and storage requirements

| Step | Approximate time (laptop, 2026) | Storage |
| ---- | ------------------------------- | ------- |
| `make setup` | 1 to 2 min | < 1 GB |
| `make data` (offline extracts, default) | 1 to 2 min | < 100 MB |
| `make test` | about 30 to 45 min on an idle 10-core laptop, longer on a busy one: on 2026-12-10 it used 45 min of CPU time and took 63 min of wall time at load averages of 47 to 333 (the replication review measured 49 min at 70 to 137; CI's quiet Mac about 30 min) | none |
| `make lever-grid` (the stored lever runs, 291 at freeze-5.1, live path, 5,000 draws; needs `make data-live` and an empty sensitivity cache, step 10) | about 5 h (about 1 min a run) | < 1 GB in `outputs/levers/` |
| `make bill-combos` (8 bill runs, live path, 5,000 draws, with and without the ledger dump; needs `make data-live`) | about 6 min (about 3 min combining) | about 1.5 GB in `outputs/combos/` |
| `make hero-baselines` (every state's published current-law run; prerequisite of `make fiscal-data` for Indiana and Kansas) | about 1 h | < 1 GB |
| `make fiscal-bundles` (fiscal calculation from committed inputs, seeded, then the three Public budgets bundles) | about 7 min (about 2 min a state) | none |
| `make state-bundles` (Indiana, Kansas, Oklahoma runs, the Kansas law run (SB 418 and HB 2088) and their bundles and panels) | about 1 min per missing run | < 200 MB |
| `make app` (Pennsylvania and New Hampshire, 5,000 draws, full sensitivity panel) | about 4 min | < 50 MB |
| `make offline-record` (12 Pennsylvania and New Hampshire entries, 10 with full offline comparisons) | about 4 min a run | < 300 MB in `outputs/offline/` |
| `make data-live` (all national sources; FEMA flood zones and USGS seismic values dominate) | 2 to 3 h | ~3 GB |
| `make data-flood-national` (optional) | ~70 min | ~1 GB |
| Wildfire county figures from Forest Service rasters (optional, national) | 3 to 4 h | ~4 GB peak |
| `make districts` (House and Senate districts, 50 states + DC, one state at a time; measured by `make districts-profile`, `validation/compute/districts_profile.json`) | ~75 s once raw files are present (~1.5 GB first download, time depends on the connection); peak memory 2.0 GB; `make districts-check` ~1.3 s, 0.3 GB | ~2.1 GB raw, ~0.4 GB outputs |

Peak memory is under 4 GB except the optional wildfire raster step (~4 GB).

## Description of programs and code

| Folder | What lives there |
| ------ | ---------------- |
| `pipeline/` | `make data` runner, source registry (`sources.yaml`), provenance, fixtures, cross-validation (`crossval.py` and the validations) |
| `adapters/` | One module per data provider: `files()` lists raw files, `clean()` turns them into canonical tables |
| `assumptions/` | Every model parameter as YAML: value, distribution, units, source, rationale, evidence label |
| `model/` | Pure TypeScript model functions (no I/O), shared by the CLI and the app |
| `cli/` | Command-line entry points: `run.ts` (a state's run), `calibrate-sigma.ts` (σ and ADU uptake calibration) |
| `validation/` | Truth sets, validation results, locked test set, iteration log, maps of misses |
| `tests/` | Python and TypeScript tests; fixtures in `data/sample/` |
| `tools/` | The Rules Gate |
| `docs/` | Model & assumptions, provenance, disclosures, decisions log, AI-use log |
| `districts/`, `bills/`, `app/` | Legislative districts, bill encodings, web app (static Vite + React build; see [app/README.md](app/README.md)) |
| `packages/law/`, `packages/lenses/` | Legal package (bill text, reach, durability scan) and the Five Lenses review; neither changes a model number |

### License for code

Apache License 2.0 ([LICENSE](LICENSE)); third-party data attributions in [NOTICE](NOTICE). Every dependency must also be permissively licensed; `make rules-check` enforces this.

## Instructions to replicators

Clone the full history (`git clone`, not `--depth 1`): some tests read recorded commits (dry-run records, earlier bundles) and a shallow clone lacks them. Use `git checkout --detach <commit-sha>` with the revision under review. The tag `freeze-6` identifies the frozen release. Later app and audit changes require their own commit.

### Start with a check you can inspect

1. Run `make verify-evidence` with Python 3.11+ and Make. It checks saved results in 50 jurisdictions and reproduces the economic exhibit. No packages or downloads are needed. See [what this checks](docs/VERIFY_PUBLISHED.md).
2. Run `make setup && make replay` for fresh Pennsylvania and New Hampshire model runs and a limited Rhode Island comparison. Use `make replay-all` after setup for all ten recorded comparisons, Rhode Island and both state and county Senate checks. [Read the differences and limits](docs/REPLICATION.md#offline-evidence-and-model-checks).
3. On the site's Methods and evidence page, choose **Past reforms** to inspect one range score, **City coverage** to compare matched simulations, or **Assumptions** to see how the two Pennsylvania ADU estimates change.

### Quick replication (offline, about an hour, no network after setup)

Every step reads only committed files; `make data` refuses every network request before it is made and writes no tracked file.

1. `make setup`: install pinned dependencies and git hooks (about 20 s plus download).
2. `make data`: build every input table from the committed extracts in `data/sample/` (offline; 1 to 2 min).
3. `make test`: Python and TypeScript suites, network disabled (about 30 to 45 min on an idle laptop; see Memory, runtime and storage requirements).
4. `make app`: the Pennsylvania and New Hampshire current-law and benchmark runs from the committed extracts (`outputs/run_42.json`, `outputs/run_33.json`; about 4 min). Any state: `node cli/run.ts --state <FIPS>` (states other than these two need the live tables, step 9).
5. `make repro-check`: compares the two runs with the committed quantiles of the published runs (below, What reproduces from the repository). Expected: every figure equal to the measured offline result. In both states every current-law figure is identical to the published run, at every quantile, for the state, every county and every district; the parking and fee benchmarks are identical statewide and by county; the other reform figures differ by at most 2.40% statewide in Pennsylvania and 2.59% in New Hampshire (15 homes of 580), for the reasons stated there.
6. The accuracy figures: `node cli/calibrate-sigma.ts` (the ADU miss factor below; about 30 s, output byte-identical to the committed file), `make validate` (hide-one-county and hide-one-state errors, maps of misses), and `make replicate` (the baseline back-test table of [docs/REPLICATION.md](docs/REPLICATION.md); it downloads about 0.47 GB from www2.census.gov, about 4 min, and writes only git-ignored files).
7. `make golden-ci`: the golden-run check on the committed extracts (writes its status to `outputs/golden/`, never to a tracked file); `make rules-check`: the Rules Gate (secrets, licences, data, personal data, provenance, local paths, copy guide; [RULES-GATE.md](RULES-GATE.md)).
   `make sbom` writes the CycloneDX SBOMs (Python, root npm, app npm) to `outputs/sbom/` and checks that every installed package is in them with a license.
   The committed SBOM, [`docs/sbom/glassbox.cdx.json`](docs/sbom/glassbox.cdx.json) (CycloneDX 1.6), lists every package pinned in `uv.lock`, `package-lock.json` and `app/package-lock.json` with its license, archive hash and dependency graph. `make sbom-lock` remakes it offline from the lock files, and `make test` fails when it no longer matches them.
8. `make briefs`: the one-page and full briefs and the Policy Scenario Comparison from the committed run files, every number checked against its run (the Rules Gate's number check).

`make all` runs steps 1 to 4. Production is model version 6 (`freeze-6`); every published run carries model code hash `f8f9e6babeabb1b4` (validation/regeneration_record.json). `scripts/setup.sh`, `scripts/run.sh` and `scripts/test.sh` are thin wrappers around the same targets.

### What reproduces from the repository

The published runs were made on the live tables (`make data-live`). Their full run files are over the Rules Gate's 5 MB file limit and are not committed; instead [`validation/repro/quantiles/`](validation/repro/quantiles/) holds every five-year figure of every published run (64 runs, about 2.7 MB): the statewide figures at P5 to P95 in steps of 5, and every county and House and Senate district figure at P10, P50 and P90, the three quantiles a full run keeps for an area, each file naming its run ID, command and the full run's size and SHA-256 (`make test` checks each against the committed extracts). A district range such as House District 12's under HB 2186 (17, 2 to 64) is checked there. `uv run --frozen python -m tools.repro_quantiles check <your run file>` compares any rerun with them.

**What a public clone rebuilds, and what needs the archive.** From a public clone, Pennsylvania and New Hampshire rebuild offline from the committed extracts (the steps above). The other states need the replication archive: `make archive` builds it from the processed input tables (`data/processed/`, which a clone does not have) and packs the exact input tables of every published state run (49 states and the District of Columbia) with checksums, and `make rebuild-state STATE=<state>` remakes that state's published run from the archive alone and compares every quantile with no tolerance (PASS or FAIL). The archive is not published. One input is not in the archive but is in the repository: the ADU uptake hold-out list, sealed while the model was built and tested and published with the repository; [docs/REPLICATION.md](docs/REPLICATION.md) says what it is and why. The citable table of every state by every scenario, `glassbox_state_scenarios.csv` (data dictionary: [`replication/DATA_DICTIONARY.md`](replication/DATA_DICTIONARY.md)), is in the archive, or alone with `make state-scenarios-csv`; its SHA-256 is pinned in [`replication/archive_manifest.json`](replication/archive_manifest.json).

[`validation/repro/offline_record.json`](validation/repro/offline_record.json) states, for every published Pennsylvania and New Hampshire run, the offline command and what it gives, measured (`make offline-record` remakes it):

| Published run | Offline command (after `make setup && make data`) | Current law | Largest statewide reform difference (median, five-year total) |
| --- | --- | --- | --- |
| HB 2186 funnel (site, `app-funnel-hb2186`) | `GLASSBOX_GRID_KEY=official_hb2186 node cli/run.ts --state 42 --economy typical --draws 5000 --adu-headline all_types --live` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| New Hampshire, current law and benchmarks (site, `app-nh-current`) | `node cli/run.ts --state 33 --economy typical` | identical: state, every county, every district, every quantile | 2.59% (580 published, 565 offline) |
| Pennsylvania, current law and benchmarks (site, `app-pa-current`) | `node cli/run.ts --state 42 --economy typical` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| HB 2185 (site, `app-pa-hb2185`) | `node cli/run.ts --state 42 --economy typical --set middle_max_units=4 --middle-parking market --reach-population hb2185` | identical: state, every county, every district, every quantile | 2.26% (4,381 published, 4,282 offline) |
| HB 2186 (site, `app-pa-hb2186`; headline 7,501 published, 7,461 offline) | `node cli/run.ts --state 42 --economy typical --adu-headline all_types` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| New Hampshire, current law and benchmarks (documents, `nh`) | `node cli/run.ts --state 33` | identical: state, every county, every district, every quantile | 2.59% (580 published, 565 offline) |
| Pennsylvania, current law and benchmarks (documents, `pa`) | `node cli/run.ts --state 42` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| HB 2185 (documents, `pa_hb2185`) | `node cli/run.ts --state 42 --set middle_max_units=4 --middle-parking market --reach-population hb2185` | identical: state, every county, every district, every quantile | 2.26% (4,381 published, 4,282 offline) |
| HB 2186 (documents, `pa_hb2186`; headline 7,501 published, 7,461 offline) | `node cli/run.ts --state 42 --adu-headline all_types` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| SB 1346 (site, `app-pa-sb1346`) | `make replay-senate` for state and county only | district allocation needs the 2020 block-to-district assignment (data/processed/districts/, 48 MB, over the file limit): SB 1346 leaves out Philadelphia and Pittsburgh, which is applied block by block | n/a |
| Policy levers (documents, `pa_levers`) | `node cli/run.ts --state 42 --commercial-by-right fl --lot-size-cap ks_sb418 --approval-clock wy_hb2 --single-stair mt_sb213 --manufactured road301 --office-conversion cap_pdcp` | identical: state, every county, every district, every quantile | 2.40% (5,165 published, 5,041 offline) |
| SB 1346 (documents, `pa_sb1346`) | `make replay-senate` for state and county only | district allocation needs the 2020 block-to-district assignment (data/processed/districts/, 48 MB, over the file limit): SB 1346 leaves out Philadelphia and Pittsburgh, which is applied block by block | n/a |

**Tolerance for each reproduced benchmark** (statewide median, five-year total; `tolerances` in the record). The stated tolerance is the measured offline difference rounded up to the next half percent. Current law has none in either state: it must be identical at every quantile. Beyond the tolerance, `make repro-check` also requires every figure of your offline run to equal the measured offline result exactly, so any difference it reports is real, not noise:

| Benchmark | State | Published | Offline (measured) | Difference | Tolerance |
| --- | --- | --- | --- | --- | --- |
| Current law (baseline) | Pennsylvania | 138,064 | 138,064 | +0.00% | identical |
| Current law (baseline) | New Hampshire | 27,889 | 27,889 | +0.00% | identical |
| Accessory dwelling units (benchmark) | Pennsylvania | 3,298 | 3,276 | -0.67% | 1.0% |
| Accessory dwelling units (benchmark) | New Hampshire | 20 | 20 | +0.00% | identical |
| Missing middle (benchmark; HB 2185 settings in its runs) | Pennsylvania | 5,165 | 5,041 | -2.40% | 2.5% |
| Missing middle (benchmark; HB 2185 settings in its runs) | New Hampshire | 580 | 565 | -2.59% | 3.0% |
| Parking requirements | Pennsylvania | 1,923 | 1,923 | +0.00% | identical |
| Parking requirements | New Hampshire | 270 | 270 | +0.00% | identical |
| Transit-oriented density | Pennsylvania | 7,740 | 7,731 | -0.12% | 0.5% |
| Transit-oriented density | New Hampshire | 39 | 38 | -2.56% | 3.0% |
| Development fees | Pennsylvania | 10,193 | 10,193 | +0.00% | identical |
| Development fees | New Hampshire | 1,678 | 1,678 | +0.00% | identical |
| Fee companion (documented fees) | Pennsylvania | 2,031 | 2,031 | +0.00% | identical |
| HB 2186, all ADU types (headline) | Pennsylvania | 7,501 | 7,461 | -0.53% | 1.0% |

The House and Senate district reform figures have no percentage tolerance: without the block-to-district assignment they are split by population within each county, so a small district can move from 0 to a few hundred homes; offline, they must equal the measured offline result, and the published ones are checked against the committed quantiles. These tolerances hold at the published runs' model code (next item); a differing `model/src` adds the model change's own differences, which is what a check at a newer commit shows.

- **Why reform figures differ offline.** Current law reads only rows the committed extracts hold, including those New Hampshire's two state laws in its current law need (single-stair buildings and housing on commercial land: Florida's rows for the commercial-land anchor, every county of the National Risk Index, kept in the publisher's zip form, and every ZIP code of the homeowners insurance table, so the national risk percentiles and the national average premium are the published ones). Two things the extracts still lack, both measured by swapping tables between the live and the extract folders. (1) A few rows from outside the two states: hazard costs are measured against reference places (California's counties for accessory dwelling units, Multnomah County, Oregon for missing middle, Montgomery County, Maryland for transit), and the seismic, flood, flood-insurance and housing-count extracts lack some of them; with those four tables taken from the live data, every statewide and county figure of the offline Pennsylvania run equals the published one at every quantile (the seismic table alone moves missing middle by about 1.3%). (2) The 2020 block-to-district assignment (48 MB): without it, reform homes go to districts within a county by population rather than by station areas and by the places a bill reaches, so district reform figures differ more than statewide ones. New Hampshire's transit median is small (39 homes) and moves by 1 because the extract holds one frequent bus stop. The full account is the record's `reason`.
- **Model code.** The quantile files and the record describe the published runs, made with model code `f8f9e6babeabb1b4` (model version 6; the record and every quantile file name it). A checkout whose `model/src` differs (`node cli/run.ts` prints the hash in each run's Reproduce block) gives other figures, and `make repro-check` says so; check out the commit that last wrote the published runs (`git log -1 -- docs/generated/runs`) to repeat the measurement. Whenever the published runs are remade, `make repro-quantiles` and `make offline-record` are run with them, and `make test` fails until they are.
- **Other states.** The committed extracts cover Pennsylvania and New Hampshire only (each extract file is kept under 1 MB), so a public clone has no offline route to the other states' published runs: they need the replication archive (above), which is built from the processed tables and is not published.
- **The live command.** Each run's Reproduce block names `make setup && make data-live && node cli/run.ts ...`. That command refreshes the data rather than remaking the published figures: three sources now refuse scripted access (FEMA's National Risk Index and flood-insurance files, California's housing progress reports), the rail stops moved from the retired BTS file to the transit database facility inventory on 2026-12-01, and publishers revise their files, so the rebuilt tables do not match the published runs' table checksums. Run on the published tables with the published model code, the Pennsylvania command gives every published figure exactly (all 6,859 quantiles, measured).
- **Run IDs.** A run ID hashes the input tables and every flag, so the same figures can carry different IDs. Every surface (the site, the documents, the briefs and the tables) names one ID per figure: for the Pennsylvania current-law figures that is `d424139f12b9`, the app's run (`node cli/run.ts --state 42 --economy typical`). The committed extract in `docs/generated/runs/pa.json` holds the same figures made without `--economy typical`, so its file carries another ID; [`validation/run_ids.json`](validation/run_ids.json) lists each such committed copy beside the run every surface names, with the figures compared, and no surface shows a copy's ID. A rerun on other tables (the offline route) gets another ID. The replication test is the figures (`repro-check`), not the run ID.
- **Run files and model version 6.** Every published run file was remade at model version 6 (model code `f8f9e6babeabb1b4`): [`validation/version_change/v6_comparison.json`](validation/version_change/v6_comparison.json) lists each headline figure before and after (30 of 225 moved) and [`validation/version_change/v6_reasons.json`](validation/version_change/v6_reasons.json) gives the reason for each move. `validation/regeneration_record.json` ties the 60 published run files to that model code. The `freeze-6` tag identifies the frozen model. Use the submitted Commit SHA for subsequent application and replication changes. The quantile files and the offline record were remade from the version 6 runs. The correction that followed, the spread of project returns drawn around its fitted value rather than above it, moved 224 of the 225 headline figures: [`validation/version_change/sigma_comparison.json`](validation/version_change/sigma_comparison.json) lists each before and after with its reason, and the quantile files and the offline record were remade from those runs.

### Records that cannot be recomputed from the repository

- **The scorecard's back-test numbers.** `make scorecard` rebuilds `validation/scorecard.md` from the committed validation records and the `make app` runs. `make eval-recompute` recomputes every evaluation number from the saved back-test forecasts in `data/eval/`, which is not committed: about 75 MB in 11 files (several over the 5 MB limit), and it holds forecasts for four states whose outcomes are masked from model development, one of them still held out for a later test. `validation/eval_forecasts_manifest.json` lists each file's SHA-256, so a copy can be checked; the tests that need it are skipped with their reason.
- **The fourth freeze's scored accuracy rows** (test record "fourth model freeze, scored once"): the per-county rows were written outside the repository when the test was scored once; the committed result and development files keep their SHA-256 and the path they were read from, and `make e188-score` writes new rows to `outputs/e188/confirmation/`.
- **The literature benchmark's held-out answers** (`validation/litbench/`): kept in the project lead's private folder by design, so the model cannot be tuned to them; each spec names the file and its SHA-256.

### Optional full rebuild (live tables, many hours)

9. `make data-live`: download every dataset from its publisher (2 to 3 h, about 3 GB; optionally `make data-flood-national`). Known limit (checked 2026-11-07, decision record "terms-hunt rulings"): three sources whose terms clear can no longer be fetched afresh by script, because the source guard now refuses them (FEMA NRI and OpenFEMA NFIP: fema.gov robots disallow an AI agent on those paths; California HCD APR: data.ca.gov robots disallow its query path). Rail stops, once a fourth (BTS: robots answer HTTP 403), now come from the NTD Facility Inventory on data.transportation.gov. `make data-live` marks each "limited (decision record "BLS documented data products only")" in `data/processed/provenance.json` and keeps its stored table; it does not work around the refusal. Details: [docs/DATA_PROVENANCE.md](docs/DATA_PROVENANCE.md), Known Limitations.
10. `make dashboard-data`: every extract the web app and its generated outputs read, each remade from stored runs and committed records (none changes a model number). It needs the live tables of step 9 and about 6 h (mostly the lever grid). Run it from an `outputs/` folder with no `outputs/cache/sensitivity_*` files and before `make sensitivity` or `make briefs-runs`: the lever-grid, combined-bills and funnel runs are live-path runs that read the sensitivity panel from that cache only, and they were made without it, so a panel left there by a later step changes their files (their `sensitivity` block only; no figure moves; validation/freeze5/repro_diagnosis.md). The scripts set `GLASSBOX_GRID_KEY` for each run themselves.
   - `make lever-grid`: the stored lever runs (`app/scripts/lever-grid.ts`, needs the live tables of `make data-live`), then `app/public/bundles/pa/levers.json` (`app/scripts/build-levers.ts`; official settings must reproduce the published figures);
   - `make bill-combos`: combined bills (decision record "combined pending bills"): the four Pennsylvania bill runs on the lever grid's path, each with and without the ledger dump (`app/scripts/combo-runs.ts`), then every combination of two or more bills on one lot ledger (`cli/bill-package.ts`) into `app/public/bundles/pa/combos.json` and the check record `validation/combos/checks.json` (`app/scripts/build-combos.ts`; it refuses unless each run is byte-identical with and without the dump, the runs are paired, each lever alone reproduces its run and each bill alone equals its published figures);
   - `make fiscal-bundles`: the fiscal calculation from the committed inputs (`make fiscal`), then `app/public/bundles/<pa|in|ks>/fiscal.json` (`app/scripts/build-fiscal.ts`). To refetch the fiscal inputs first: `make hero-baselines` (Indiana's and Kansas's full runs), then `make fiscal-data` (network);
   - `make state-bundles`: the Indiana, Kansas and Oklahoma runs, the Kansas law run (SB 418 and HB 2088), their answer and district bundles and their baseline and data panels (`app/scripts/build-bundles.ts --run --only IN,KS,OK`, `app/scripts/build-state-panels.ts`);
   - `make accuracy-bundle`: `app/public/bundles/accuracy.json` from the calibration card;
   - `make outputs-samples`: the samples checked by the Rules Gate's number check in `docs/generated/outputs` (`app/scripts/build-outputs.ts --sample`), then a check that they are current;
   - `make regeneration-record`: `validation/regeneration_record.json`, which ties every published run file's SHA-256 to the model code hash and the `freeze-6` tag (checked by `make test`).
   - `make repro-quantiles`: `validation/repro/quantiles/` from the published full runs under `outputs/` (found by SHA-256).
11. `make bill-watch OFFLINE=1` rebuilds the bill pickers' file from the saved watch files (`bills/watch/*.json`), with no network and no key; each state shows the date of its saved check. `make bill-watch` checks the states' official legislative records again (network, no key needed). **Optional key (judges):** Ohio, Arizona, Indiana and Oklahoma refuse the project's access rules on their own sites, so with a free Open States API key the watch reads those four states (and Florida, when its own list cannot be read) from Open States, a third party, and labels them so on screen. To get a key, sign up at open.pluralpolicy.com and request an API key on your account page. Store it once in the macOS Keychain with `security add-generic-password -s glassbox-openstates -a "$USER" -w` (it asks for the key, so the key never lands in your shell history); the environment variable `OPENSTATES_API_KEY` also works. Glassbox reads it at run time, sends it only as a request header, and never prints, logs or saves it. A LegiScan key is optional too: stored the same way as `glassbox-legiscan` (or `LEGISCAN_API_KEY`), it is used only as a backup where Open States has a gap and to cross-check the states read from Open States, with any disagreement shown as a note and credited to LegiScan (CC BY 4.0); LegiScan takes its key only in the web address, so Glassbox never logs or stores a full request address and stops at 9,000 queries a month. Everything, `make test` and the app included, works without a key, from the saved data.

## Bandwidth protection

Glassbox limits bandwidth in both directions (decision record "bandwidth protection").

**Our downloads.** Every fetch the pipeline makes goes through `pipeline/http.py`, including the adapters, the retrocast as-of files and the law corpus, so each one inherits these limits with no code of its own. The settings are in one file, [`pipeline/bandwidth.yaml`](pipeline/bandwidth.yaml):

| Protection | Default |
| ---------- | ------- |
| Per-download size cap | 1 GiB (the largest file today is about 0.61 GB) |
| Per-run cap | 10 GiB (a full live acquisition is about 7.8 GB) |
| Throughput cap | none |
| Concurrent downloads | at most 2 responses open at once |
| Politeness gap | at least 1 s between request starts to one host; 0.25 s for the Forest Service archive and its Box download host, whose wildfire rasters are read as about 7,000 to 8,000 range requests (the 1 s gap would add about an hour) |
| Unchanged files | skipped by conditional GET, using the stored ETag or Last-Modified (a 304 keeps the file). Without either, a new file with the same SHA-256 as the old one is left untouched |
| Resumable downloads | an interrupted file resumes from its `.part` with Range + If-Range; the size and any known SHA-256 are checked when it finishes |
| Schedule window | off. When set, a request outside the window is deferred with a message |
| Monthly data budget | 50 GiB, kept in `data/bandwidth/ledger.json`. When it is reached, acquisition pauses with a message |

`python -m pipeline.run --bandwidth-override <reason>`, or `GLASSBOX_BANDWIDTH_OVERRIDE=<reason>`, lifts the window and the budget for one run, and the run report records it. Each run that touches the network writes a report to `data/bandwidth/runs/` (bytes fetched, skipped and resumed, per source and per host) and prints a summary. `make bandwidth` shows the settings, this month's use and the latest report. The model's inputs do not change: a skipped file is the same bytes already on disk, and provenance records the same SHA-256.

**The public site** (for when it is deployed; nothing is public now):

- [`app/public/robots.txt`](app/public/robots.txt) keeps crawlers, and named AI crawlers in particular, off the data bundles, downloads and generated documents. The landing and explanatory pages stay crawlable.
- [`deploy/`](deploy/README.md) holds provider-neutral templates, none of them applied: CDN cache headers (immutable hashed assets, short-lived HTML), per-client rate limits for downloads and the future generate/export endpoints, and hosting-layer bot filtering.
- `make bulk-archives` builds checksummed `.tar.gz` / `.tar.zst` archives for bulk downloads.
- The deploy checklist adds bandwidth alerts and a spending cap on the hosting account.

## List of results and programs

| Result | Program | Output |
| ------ | ------- | ------ |
| Baseline and scenario ranges, sensitivity panel, hazard math, Reproduce block | `cli/run.ts` | `outputs/run_<FIPS>.json` |
| σ and ADU uptake calibration, hide-one-county test | `cli/calibrate-sigma.ts` | `validation/sigma_calibration.json` |
| Eligible lots, lot room, single-unit lots validation | `pipeline/eligible_lots.py` | `validation/eligible_lots_validation.json` |
| Sibling zoning validation | `pipeline/zoning_siblings.py` | `validation/zoning_validation.json` |
| Fee validation | `pipeline/fee_validation.py` | `validation/fee_validation.json` |
| Maps of misses | `pipeline/miss_maps.py` | `validation/maps/*.svg` |
| Locked test set accuracy (run once) | `pipeline/final_accuracy.py` | `validation/final_accuracy.json` |
| Briefs and the Policy Scenario Comparison | `pipeline/briefs.py` | `docs/generated/`, `docs/POLICY_SCENARIO_COMPARISON.md` |
| Humming criteria and calibration card | `pipeline/humming.py` | `validation/humming.json`, `docs/HUMMING.md`, `validation/calibration_card.json` |
| Forecast ledger (append-only: run ID, date, hash of each published forecast) | `pipeline/forecast_ledger.py` | `validation/forecast_ledger.jsonl` |
| Scoring terms for the ledger rows that can be scored (target, resolution date, outcome source, scoring rule; append-only) | `pipeline/forecast_ledger.py terms` | `validation/forecast_ledger_scoring.jsonl` |
| Regeneration record (published run hashes, model code hash, `freeze-6` tag) | `pipeline/regeneration_record.py` | `validation/regeneration_record.json` |
| Stored lever runs and the live-lever extract | `app/scripts/lever-grid.ts`, `app/scripts/build-levers.ts` | `outputs/levers/`, `app/public/bundles/pa/levers.json` |
| Combined bills (each alone, combined on one lot ledger, interaction) | `app/scripts/combo-runs.ts`, `cli/bill-package.ts`, `app/scripts/build-combos.ts` | `outputs/combos/`, `app/public/bundles/pa/combos.json`, `validation/combos/checks.json`, `validation/combos/state_draws.json` |
| Fiscal amounts by level of government and the Public budgets bundles | `pipeline/fiscal.py`, `app/scripts/build-fiscal.ts` | `validation/fiscal/fiscal_<fips>.json`, `app/public/bundles/<abbr>/fiscal.json` |
| Indiana, Kansas and Oklahoma bundles and panels | `app/scripts/build-bundles.ts`, `app/scripts/build-state-panels.ts` | `app/public/bundles/<in|ks|ok>/` |
| Accuracy extract (every check with its role, scored years and stored benchmark) | `app/scripts/build-accuracy.ts` | `app/public/bundles/accuracy.json` |
| Generated output samples (district report, memo, summary, paper, draft legislation, data) | `app/scripts/build-outputs.ts --sample` | `docs/generated/outputs/` |

## How certain are the results?

Each estimate carries its tested error (decision record "cross-validation for every imputed estimate"). **ADU uptake is the least certain estimate in the model:** hiding one California county and estimating it from the others misses its ADU permits by a factor of about 1.67 in a typical county (about 3.21 at the 90th percentile; validation/sigma_calibration.json, `hide_one_county`, 34 tuning counties, 2022 to 2023, all ADU types; remade offline in about 30 s by `node cli/calibrate-sigma.ts`), with separate uptake levels for urban and other counties and a home-value term; in both types the model runs too high more often than too low. County ADU results therefore carry wide ranges; statewide totals are steadier because county misses partly cancel. Ranges are parametric only: they come from assumption ranges inside one model structure, so outcomes can fall outside them more often than one in five (limit 53). No past reform has yet been scored on production's own settings (limit 52). Other tested errors (validation/scorecard.md, rebuilt by `make scorecard`): eligible lots about 4.9% typical; borrowed zoning shares about ±0.24 (on a 0 to 1 share), so borrowed places are labeled low confidence (both remade by `make validate`).

## Documentation

[Model & Assumptions Overview](docs/MODEL_ASSUMPTIONS_OVERVIEW.md) (technical companion: [docs/MODEL_AND_ASSUMPTIONS.md](docs/MODEL_AND_ASSUMPTIONS.md)) · [Policy Scenario Comparison](docs/POLICY_SCENARIO_COMPARISON.md) · [Data Provenance](docs/DATA_PROVENANCE.md) · [Disclosures](docs/DISCLOSURES.md) · [Decisions](docs/DECISIONS.md) · [AI-use log](docs/AI-USE-LOG.md) · [Presentation Guide](docs/PRESENTATION_GUIDE.md)

## Team

Glassbox is developed by Plexion: Paul Martinez (Team Leader). All contributors agree to the license and the challenge's [Official Rules](https://housingchallenge.turnout.rocks/rules.html). Official site: [glassbox.org](https://glassbox.org).
