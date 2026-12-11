# Glassbox Housing

**An open, glass-box model of housing legislation. Every number traceable.** [glassbox.org](https://glassbox.org)

Glassbox estimates how many homes a housing reform is likely to add over five years (as a range with odds, never a single number), shows the calculation behind every number, lets you see and change every assumption, and is tested against places where the answer is known. Pennsylvania is the showcase state; the method runs for any state on national data.

> **Status (2026-12-11):** Production is model version 6, to be tagged `freeze-6` at the freeze (the tag is pending until then); every published run carries model code hash `f8f9e6babeabb1b4` ([validation/regeneration_record.json](validation/regeneration_record.json)). The previous build, freeze-5 (tagged `freeze-5.1`) is kept in git history. The legislative layer (Pennsylvania bills, district results), the briefs, the generated documents and the web app (`app/`) publish the model version 6 figures. No reform case scored once has passed: the two blind tests (Raleigh, Grand Rapids) failed, and so did the Spokane tuning case, scored once against freeze-5 ([docs/WEAKNESSES.md](docs/WEAKNESSES.md), W20). Phased plan: [CLAUDE.md](CLAUDE.md) §8. Known limits and disclosures are in [docs/MODEL_AND_ASSUMPTIONS.md](docs/MODEL_AND_ASSUMPTIONS.md) and [docs/DISCLOSURES.md](docs/DISCLOSURES.md).

This README follows the structure of the [Social Science Data Editors' template README](https://social-science-data-editors.github.io/template_README/) for replication packages (decision record "conventions economists trust"). Decisions and experiments are cited by the name of their record: decision records are rows of [docs/DECISIONS.md](docs/DECISIONS.md), experiment records rows of [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md), and Rules Gate checks rows of [RULES-GATE.md](RULES-GATE.md).

## Overview

The code in this repository builds every input table from public sources (`pipeline/`, `adapters/`), runs the model (`model/`, called by `cli/`) for a state, and writes one result file per run (`outputs/run_<state FIPS>.json`) with ranges, the math behind them, a sensitivity panel and a Reproduce block (run ID, model version, data checksums, command). A fully offline run on the committed extracts takes minutes; a full live rebuild takes hours (mostly federal hazard services).

- **Outcome measure:** housing units authorized by building permits (Census Building Permits Survey), by county, summed to the state, annually for five years (2027 to 2031).
- **Baseline:** what is likely to be permitted under current law, with an 80% range (P10 to P90).
- **Scenarios:** the five challenge benchmarks (ADUs, missing middle, transit-oriented density, parking-requirement reduction, development-fee reduction), plus a fee companion on documented local fees (Pennsylvania and Texas today, experiment record "fees per new home"), four Pennsylvania bills run from their printed text (HB 2186, SB 1346, HB 2185, HB 2155; each died at the end of the 2025 to 2026 session; analyzed as a proposal), and optional policy levers.
- **How results are presented:** the ADU bills lead, labelled "likely high" (on the locked ADU test set, actual permits came in at about 0.69 times the estimate, inside the band registered before scoring, 0.5 to 2; `validation/final_accuracy.json`). Missing middle, the development fee, parking and transit-oriented density are shown in full as scenarios, not in the headline and not ranked, each with a plain label before its number: missing middle "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower."; the fee result fails its check against published studies; parking and transit have no past reform to test against, and for transit the one direct US study found no effect.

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
| FEMA OpenFEMA (NFIP policies), FEMA National Risk Index | U.S. Government works with FEMA terms: "not endorsed by FEMA" notice, no re-identification, no reverse engineering of underlying data, deletion on request | County aggregates only; raw records never committed; `make purge-fema` ([docs/DISCLOSURES.md](docs/DISCLOSURES.md)) |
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
| `make test` | about 8 min (pytest about 7 min; measured on a clean checkout on 2026-11-10, decision record "release checks for generated documents") | none |
| `make lever-grid` (the stored lever runs, 291 at freeze-5.1, live path, 5,000 draws; needs `make data-live` and an empty sensitivity cache, step 4) | about 5 h (about 1 min a run) | < 1 GB in `outputs/levers/` |
| `make bill-combos` (8 bill runs, live path, 5,000 draws, with and without the ledger dump; needs `make data-live`) | about 6 min (about 3 min combining) | about 1.5 GB in `outputs/combos/` |
| `make hero-baselines` (every state's published current-law run; prerequisite of `make fiscal-data` for Indiana and Kansas) | about 1 h | < 1 GB |
| `make fiscal-bundles` (fiscal calculation from committed inputs, seeded, then the three Public budgets bundles) | about 7 min (about 2 min a state) | none |
| `make state-bundles` (Indiana, Kansas, Oklahoma runs, the Kansas law run (SB 418 and HB 2088) and their bundles and panels) | about 1 min per missing run | < 200 MB |
| `make app` (Pennsylvania and New Hampshire, 5,000 draws, full sensitivity panel) | 10 to 15 min | < 50 MB |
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

1. `make setup`: install pinned dependencies and git hooks.
2. `make data`: build every input table from the committed extracts (offline). For live data instead: `make data-live` (and optionally `make data-flood-national`).
   Known limit (checked 2026-11-07, decision record "terms-hunt rulings"): three sources whose terms clear can no longer be fetched afresh by script, because the source guard now refuses them (FEMA NRI and OpenFEMA NFIP: fema.gov robots disallow an AI agent on those paths; California HCD APR: data.ca.gov robots disallow its query path). Rail stops, once a fourth (BTS: robots answer HTTP 403), now come from the NTD Facility Inventory on data.transportation.gov. `make data-live` marks each "limited (decision record "BLS documented data products only")" in `data/processed/provenance.json` and keeps its stored table, so outputs are unchanged; it does not work around the refusal. Details: [docs/DATA_PROVENANCE.md](docs/DATA_PROVENANCE.md), Known Limitations.
3. `make test`: Python and TypeScript suites, network disabled.
4. `make dashboard-data`: every extract the web app and its generated outputs read, each remade from stored runs and committed records (none changes a model number). Run it before step 5 and before `make sensitivity` or `make briefs-runs`, from an `outputs/` folder with no `outputs/cache/sensitivity_*` files: the lever-grid, combined-bills and funnel runs are live-path runs that read the sensitivity panel from that cache only, and they were made without it, so a panel left there by a later step changes their files (their `sensitivity` block only; no figure moves; validation/freeze5/repro_diagnosis.md). The scripts set `GLASSBOX_GRID_KEY` for each run themselves.
   - `make lever-grid`: the stored lever runs (`app/scripts/lever-grid.ts`, needs the live tables of `make data-live`), then `app/public/bundles/pa/levers.json` (`app/scripts/build-levers.ts`; official settings must reproduce the published figures);
   - `make bill-combos`: combined bills (decision record "combined pending bills"): the four Pennsylvania bill runs on the lever grid's path, each with and without the ledger dump (`app/scripts/combo-runs.ts`), then every combination of two or more bills on one lot ledger (`cli/bill-package.ts`) into `app/public/bundles/pa/combos.json` and the check record `validation/combos/checks.json` (`app/scripts/build-combos.ts`; it refuses unless each run is byte-identical with and without the dump, the runs are paired, each lever alone reproduces its run and each bill alone equals its published figures);
   - `make fiscal-bundles`: the fiscal calculation from the committed inputs (`make fiscal`), then `app/public/bundles/<pa|in|ks>/fiscal.json` (`app/scripts/build-fiscal.ts`). To refetch the fiscal inputs first: `make hero-baselines` (Indiana's and Kansas's full runs), then `make fiscal-data` (network);
   - `make state-bundles`: the Indiana, Kansas and Oklahoma runs, the Kansas law run (SB 418 and HB 2088), their answer and district bundles and their baseline and data panels (`app/scripts/build-bundles.ts --run --only IN,KS,OK`, `app/scripts/build-state-panels.ts`);
   - `make accuracy-bundle`: `app/public/bundles/accuracy.json` from the calibration card;
   - `make outputs-samples`: the samples checked by the Rules Gate's number check in `docs/generated/outputs` (`app/scripts/build-outputs.ts --sample`), then a check that they are current;
   - `make regeneration-record`: `validation/regeneration_record.json`, which ties every published run file's SHA-256 to the model code hash and the `freeze-6` tag (pending until it is cut; checked by `make test`).
5. `make app`: run Pennsylvania and New Hampshire; results in `outputs/run_42.json` and `outputs/run_33.json`. Any state: `node cli/run.ts --state <FIPS>`.
6. `make validate`: cross-validation on the tuning sets: hide-one-county and hide-one-state errors, maps of misses.
7. `make rules-check`: the Rules Gate (secrets, licenses, data, personal data, provenance, copy guide; [RULES-GATE.md](RULES-GATE.md)).
   `make sbom` writes the CycloneDX SBOMs (Python, root npm, app npm) to `outputs/sbom/` and checks that every installed package is in them with a license.
   The committed SBOM, [`docs/sbom/glassbox.cdx.json`](docs/sbom/glassbox.cdx.json) (CycloneDX 1.6), lists every package pinned in `uv.lock`, `package-lock.json` and `app/package-lock.json` with its license, archive hash and dependency graph. `make sbom-lock` remakes it offline from the lock files, and `make test` fails when it no longer matches them.
8. `make briefs`: the one-page and full briefs and the Policy Scenario Comparison from the committed run files, every number checked against its run (the Rules Gate's number check).
9. `make golden-ci` and `make eval-recompute`: the golden-run check on fixtures, and every scorecard number recomputed from the saved forecasts (the latter needs `data/eval/`, which is not committed).
10. `make bill-watch OFFLINE=1` rebuilds the bill pickers' file from the saved watch files (`bills/watch/*.json`), with no network and no key; each state shows the date of its saved check. `make bill-watch` checks the states' official legislative records again (network, no key needed). **Optional key (judges):** Ohio, Arizona, Indiana and Oklahoma refuse the project's access rules on their own sites, so with a free Open States API key the watch reads those four states (and Florida, when its own list cannot be read) from Open States, a third party, and labels them so on screen. To get a key, sign up at open.pluralpolicy.com and request an API key on your account page. Store it once in the macOS Keychain with `security add-generic-password -s glassbox-openstates -a "$USER" -w` (it asks for the key, so the key never lands in your shell history); the environment variable `OPENSTATES_API_KEY` also works. Glassbox reads it at run time, sends it only as a request header, and never prints, logs or saves it. A LegiScan key is optional too: stored the same way as `glassbox-legiscan` (or `LEGISCAN_API_KEY`), it is used only as a backup where Open States has a gap and to cross-check the states read from Open States, with any disagreement shown as a note and credited to LegiScan (CC BY 4.0); LegiScan takes its key only in the web address, so Glassbox never logs or stores a full request address and stops at 9,000 queries a month. Everything, `make test` and the app included, works without a key, from the saved data.

`make all` runs steps 1 to 3 and step 5 offline. Production is model version 6 (tag `freeze-6`, pending); every published run carries model code hash `f8f9e6babeabb1b4` (validation/regeneration_record.json). `scripts/setup.sh`, `scripts/run.sh` and `scripts/test.sh` are thin wrappers around the same targets.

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

Each estimate carries its tested error (decision record "cross-validation for every imputed estimate"). **ADU uptake is the least certain estimate in the model:** hiding one California county and estimating it from the others misses its ADU permits by a factor of about 1.67 in a typical county (about 3.21 at the 90th percentile; validation/sigma_calibration.json, `hide_one_county`, 34 tuning counties, 2022 to 2023, all ADU types), with separate uptake levels for urban and other counties and a home-value term; in both types the model runs too high more often than too low. County ADU results therefore carry wide ranges; statewide totals are steadier because county misses partly cancel. Ranges are parametric only: they come from assumption ranges inside one model structure, so outcomes can fall outside them more often than one in five (limit 53). No past reform has yet been scored on production's own settings (limit 52). Other tested errors (validation/scorecard.md): eligible lots about 4.9% typical; borrowed zoning shares about ±0.24 (on a 0 to 1 share), so borrowed places are labeled low confidence.

## Documentation

[Model & Assumptions Overview](docs/MODEL_ASSUMPTIONS_OVERVIEW.md) (technical companion: [docs/MODEL_AND_ASSUMPTIONS.md](docs/MODEL_AND_ASSUMPTIONS.md)) · [Policy Scenario Comparison](docs/POLICY_SCENARIO_COMPARISON.md) · [Data Provenance](docs/DATA_PROVENANCE.md) · [Disclosures](docs/DISCLOSURES.md) · [Decisions](docs/DECISIONS.md) · [AI-use log](docs/AI-USE-LOG.md) · [Presentation Guide](docs/PRESENTATION_GUIDE.md)

## Team

Glassbox is developed by Plexion: Paul Martinez (Team Leader). All contributors agree to the license and the challenge's [Official Rules](https://housingchallenge.turnout.rocks/rules.html). Official site: [glassbox.org](https://glassbox.org).
