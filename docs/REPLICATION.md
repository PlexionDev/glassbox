# Replicating one Glassbox result

One page for an outside economist (weakness "no outside expert has checked our work" in [WEAKNESSES.md](WEAKNESSES.md)). Target: **does the no-reform baseline beat simple benchmarks out of sample, and are its ranges honest?** That is the baseline benchmark table of experiment record "baseline back-test, corrected", `validation/baseline_benchmarks.json`. It uses public Census data only, needs no API key, and runs in about 4 minutes on a laptop (mostly download, so it depends on your connection; about 0.47 GB downloaded).

## What to replicate

Five-year county permit totals, forecast from 8 origins (2010 to 2014, 2016, 2018, 2019), 23,732 county forecasts in 50 states. Errors are log((actual + 1) ÷ (estimate + 1)). Paired differences are benchmark − model, with SEs clustered by state and a state-block bootstrap. Definitions and the verdict rule: experiment record "baseline back-test, corrected" in [EXPERIMENTS.md](EXPERIMENTS.md).

| Headline (key `all` in the file) | Published |
| --- | --- |
| Mean absolute log error: model / last-5-yr avg / last-3-yr avg / last year / drift / 10-yr trend | 0.533 / 0.552 / 0.534 / 0.588 / 1.023 / 1.693 |
| Model vs last-5-yr average (MAE; benchmark − model ± SE) | +0.0188 ± 0.0054, **beats** |
| Model vs last-3-yr average (MAE) | +0.0014 ± 0.0008, **ties** |
| Model vs last year, drift, 10-yr trend (MAE) | **beats** all three |
| Interval score of the range: model 2.903; vs each benchmark | ties avg5; beats the rest |
| Coverage of the range, leave-one-origin-out pools, all eight origins 2010 to 2019: county / statewide (widths for origins 2010 to 2014 use later origins' errors, so these are not fully out of sample; the origin-safe figures, origins 2016, 2018 and 2019 only, are in docs/HUMMING.md: county 0.780, statewide 0.940, the figures the tool shows first, with this statewide 0.749 beside it) | 0.727 / 0.749 |

## Prerequisites

macOS or Linux (tested: macOS 26.2, Apple silicon; Windows only through WSL, untested). `git`, [uv](https://docs.astral.sh/uv/) ≥ 0.11 (it installs the pinned Python 3.14), Node 24 with npm (`.nvmrc`). About 1.2 GB of free disk space (repository, dependencies and the 0.47 GB download). Peak memory under 0.5 GB. Internet access to `www2.census.gov`. Repository access: it is private until publication, so ask the project lead for read access. Clone the full history (`git clone`, not `--depth 1`): some tests read recorded commits, and a shallow clone lacks them.

The model's own published figures (the Pennsylvania and New Hampshire runs) have a separate, fully offline route: `make setup && make data && make app && make repro-check`, described with its measured result and the tolerance for each benchmark (current law identical in both states; parking and fees identical statewide; each other reform's statewide median within 0.5% to 3.5%, stated per benchmark and state) in the [README](../README.md), What reproduces from the repository.

## Setup and tests from a clean clone (eligibility gates 1 and 2)

The same prerequisites. One command sets up, one command tests; nothing else is needed (no API key, no data download, no manual step):

```sh
git clone https://github.com/PlexionDev/glassbox.git glassbox && cd glassbox
make setup        # or: bash scripts/setup.sh (the organizers' CI test job calls this)
make test         # or: bash scripts/test.sh; Python and TypeScript suites, the law and lens packages, network disabled
make all FIXTURES=1   # optional: CI's reproduce job (setup, offline data build, tests, the PA and NH runs)
```

`make test` exits 0 when every suite passes. Measured on 2026-12-10 (replication review fixes): about 2,570 Python tests passed, 29 skipped and 1 expected failure; 982 model and app TypeScript tests passed with 11 skipped; the law package 136 passed with 13 skipped; the lens package 75 passed with 4 skipped. Time: about 30 to 45 min on an idle 10-core laptop, longer on a busy one: on 2026-12-10 it used 45 min of CPU time and took 63 min of wall time at load averages of 47 to 333 (the replication review measured 49 min at 70 to 137; CI's quiet Mac about 30 min). A skipped test is one whose input is not committed (full data runs, the acquired law corpus, the saved back-test forecasts); each prints its reason. The commit hooks that `make setup` installs need `gitleaks` (README, Software requirements); setting up and testing do not.

## Commands (from a clean clone)

```sh
git clone https://github.com/PlexionDev/glassbox.git glassbox && cd glassbox
git checkout <commit named in your invitation>   # stageD/w7 or later
make setup        # Python + Node dependencies, pinned by uv.lock and package-lock.json          ~20 s
                  # (it also installs the app's packages, which replication does not need)
make replicate    # downloads, both back-test steps, comparison                                  ~3.2 min on the measured run (3.5 min with setup)
```

`make replicate` runs these steps (each can be run by hand; the exact lines are in the `Makefile`):

1. `pipeline.run --only census_bps_county census_acs5_county census_gazetteer_counties`: BPS county permits 2000 to 2025, ACS 2020 to 2024 5-year housing, 2024 Gazetteer → `data/processed/` (about 2 to 3 min, mostly download).
2. `pipeline.replicate early`: BPS county files 1990 to 1999 → `outputs/replication/early_permits_1990s.parquet`, so 2010 to 2013 origins have 15-year fit windows (about 10 s).
3. `cli/baseline-backtest.ts … --rows yes`: the calibration input, `validation/replication_run/baseline_backtest.json` (git-ignored; the back-test requires its calibration input under `validation/`; about 25 s).
4. `cli/baseline-backtest.ts … --calibrate-from validation/replication_run/baseline_backtest.json --loo`: your benchmark table, `outputs/replication/baseline_benchmarks.json` (about 35 s).
5. `pipeline.replicate compare`: every headline number of your table against the committed file (`git show HEAD:`, which must be the pinned published file: its SHA-256 is stored in `pipeline/replicate.py` and the check fails if HEAD's copy differs), plus input checksums → `outputs/replication/e058_compare.json`. Exits non-zero if a number is outside tolerance.

**Measured (2026-10-17, clean clone, empty uv and npm caches, 10-core laptop):** setup 21 s, `make replicate` 190 s, total **3.5 min** on that machine; expect about 4 minutes on a typical laptop, most of it download. All 31 headline rows matched exactly, and all four input tables were byte-identical to the reference run. **Measured again (2026-12-10, outside replication review, heavily loaded machine):** `make replicate` 4 min 29 s; all 31 headline rows matched, every printed value identical, but `compare` reported `inputs identical to the reference run: False`: the four input tables, rebuilt from the Census Bureau's current files, no longer match the reference checksums byte for byte (the publisher's files and the table writer's bytes can change without any row the back-test reads changing). Identical headline numbers on differing bytes are a pass; the tolerances below apply when a number does move.

`make replicate` writes only git-ignored files (`outputs/replication/`, `validation/replication_run/`, `data/`); it leaves every committed file, the published table and the release archive records included, unchanged, so `git status` stays clean. Step 4 warns that its calibration input is not a committed file; that is expected.

## Tolerances and where results may legitimately differ

- **Same inputs → same numbers.** Model draws (1,000) and the state bootstrap (2,000 resamples) use fixed seeds, so if `compare` reports `inputs identical to the reference run: True`, every row should match exactly.
- **Data vintages.** Vintages are pinned in `pipeline/sources.yaml`. Your run's manifest, `data/processed/provenance.json`, records the URL, size and SHA-256 of every downloaded file. If the Census Bureau revises or moves a file, checksums differ. Then expect drift within these tolerances: mean absolute log error ±0.005, coverage ±0.01, interval score ±0.03, paired differences in mean absolute log error ±0.003, paired differences in interval score ±0.03 (the same as for the level), and the same verdicts. Anything beyond that is worth reporting. The ±SEs shown above are not tolerance-checked. The county and state counts are checked exactly: they must match on identical inputs, and under revised vintages a count difference is expected, so report it rather than treating it as a failed replication.
- **1990s permits.** The published run read these rows from a local as-of folder (`data/asof/ca_adu_2017`, not in the repository). Step 2 downloads the same ten files and keeps the same counties (30,071 county-years, checked identical).
- **Held-out county-years.** 114 county-years in places whose outcomes are reserved for later tests are dropped by design (`validation/sealed_county_years.json`). They are part of the published definition; do not re-add them. They are dropped from back-tests and fits only: the state forecasts (`node cli/run.ts`) still read them when fitting each county's current-law path, as every published run has, because sealing them there would be a model change, which is stopped for this version (decision records "seal guard extended" and "no-inspection rule").
- **Three sources the guard now refuses (checked 2026-11-07, decision record "terms-hunt rulings").** FEMA NRI, OpenFEMA NFIP and California HCD's APR query path clear on terms, but their hosts now refuse the project's scripted agent (robots rules). `make data-live` marks each "limited" (decision record "BLS documented data products only") and keeps the stored table; you get the committed tables for these three, not fresh copies. The refusal is not worked around. Rail stops, once a fourth (the BTS National Transit Map: HTTP 403), now come from the NTD Facility Inventory (decision record "rail stations from the transit database facility inventory"). None of them enters the back-test replicated here.
- **Environment.** A different Node or Python version could move the last printed digit. None was observed.

## Beyond this table: the per-area figures

The freeze-5 build leaves this back-test unchanged (the baseline is not touched by the levers, the funnel, the lenses or the public budgets), so the table above is still the one to replicate. The per-area figures are rebuilt from committed run files with their own commands, each of which checks itself:

- **Funnel (homes allowed, homes that fit):** `uv run --frozen python -m pipeline.funnel_geo` writes `app/public/bundles/pa/funnel_geo/`; its tests (`tests/python/test_funnel_geo.py`) check the county parts sum to their counties in every draw.
- **Observed Pencils:** `uv run --frozen python -m pipeline.pencils_observed` (add `--state 33` for New Hampshire) writes `app/public/bundles/<state>/pencils/` and asserts every county equals the Building Permits Survey county table for 2021 to 2025.
- **Five Lenses:** `make lenses-f5` writes `app/public/bundles/pa/lenses/`; `node packages/lenses/src/cli.ts f5-bundle --check` recomputes every file and reports any that differ.
- **Levers and public budgets:** `make lever-grid` and `make fiscal-bundles` (inside `make dashboard-data`); the lever grid is long (one full run per stored setting).

Every figure in those files cites its run file and JSON Pointer, and the Rules Gate's number check checks the ones the documents quote. The model's own run figures (state, county and district, every reform) are compared with a rerun by `tools/repro_quantiles.py` against the committed quantiles in `validation/repro/quantiles/` (README, What reproduces from the repository).

## Every state's published figures: the replication archive

The table above replicates the baseline back-test from public downloads. The model's own published figures (current law and the five benchmarks, for 49 states and the District of Columbia; Montana is held back for a later test) rebuild offline from one archive. From a public clone, Pennsylvania and New Hampshire rebuild without it, from the committed extracts (the README's quick replication). Every other state needs the archive, which `make archive` builds from the processed input tables (`data/processed/`, which a clone does not have); the archive is not published.

```sh
make archive                  # outputs/replication/glassbox-replication-v<version>/ and its .tar.gz
make rebuild-state STATE=oh   # any working state; prints PASS or FAIL
```

- **What the archive holds.** The exact input tables every published state run reads (30 files: the Parquet tables, the district block assignment and the provenance record of every downloaded source file), byte for byte, found by tracing every working state's published run; the committed quantiles of every published state run; the citable table `glassbox_state_scenarios.csv` (every state by current law and every benchmark, P10, P50 and P90, and each scenario's plain label; also `make state-scenarios-csv`; its SHA-256 is pinned in the committed record) with its data dictionary ([`replication/DATA_DICTIONARY.md`](../replication/DATA_DICTIONARY.md)) and citation file; each table's sources and the terms that allow it to be redistributed (`LICENSES.md`); `MANIFEST.json` and `SHA256SUMS`. The register of tables, sources and terms is [`replication/tables.json`](../replication/tables.json); the committed record of every table's SHA-256 is [`replication/archive_manifest.json`](../replication/archive_manifest.json). Every table is public-domain U.S. Government data or carries terms that allow redistribution with credit; a table whose terms did not would be left out and listed with its fetch command, and this version leaves none out.
- **What the rebuild does.** It checks every archive file against its checksums and the committed record, runs `node cli/run.ts` with the state's published command and `--data-dir` set to the archive's tables (no network), and compares every published figure, every quantile, state, county and district, with `validation/repro/quantiles/<state>.json`. **Stated tolerance: none.** Every quantile must be identical. A small state takes under a minute; Pennsylvania and New Hampshire also recompute their sensitivity panels and take longer. `make test` rebuilds Wyoming and Delaware this way whenever the machine holds the published tables.
- **The archive is not published.** It is built locally under `outputs/` (git-ignored), from tables a public clone does not have, so a stranger with a clone alone cannot rebuild the states other than Pennsylvania and New Hampshire.

### The ADU hold-out list: published with the repository

One input of a published run is not in the archive: **the ADU uptake hold-out list**. It names the California counties, and the county-years, kept out of every fit of the ADU uptake rate, so that the held-back ADU test was a test. That test has been scored once, and its result is recorded. The list is part of the locked test set. It was sealed while the model was built and tested: the team never opened it, and the project's hooks blocked any command that named it. It is published with the repository at submission, so that the list is no obstacle to rebuilding any published run (Paul's decision, 2026-12-17): with it, a public clone rebuilds Pennsylvania and New Hampshire, and anyone who also holds the archive rebuilds every other state. Publishing it after the single scored test and after the model freeze cannot change any figure or any test result. The cost is that these counties cannot serve as a blind test again.

A run reads the list through one named input, the environment variable `GLASSBOX_ADU_HOLDOUT_FILE` (default: its place in the repository; `cli/adu-lock.ts`). In a clone of the public repository the list is present, so `make rebuild-state` runs as written once the archive is in place. If it is missing, a run stops with a message naming this input; nothing is guessed or filled in. Everything else every published state figure needs is in the archive or committed in the repository, and rebuilds offline.

The 114 held-out county-years are dropped from the back-tests and the fits only. The state forecasts still read them when fitting each county's current-law path, as every published run has. Sealing them there too would be a change to the model, and model changes are stopped for this version.

## How to report back

Copy `validation/replications/TEMPLATE.json` to `validation/replications/<date>_<label>.json`. Fill it in, attach `outputs/replication/e058_compare.json`, and send it to the project lead (contact in your invitation) or open a pull request. The short form:

- **What you ran:** commit, commands, any deviation, runtime.
- **What matched:** rows marked `ok`, or "all".
- **What didn't:** row, published vs replicated, likely reason.
- **Environment:** OS, CPU/RAM, Python, Node, uv, and whether inputs were identical.
- **Optional method review:** are the benchmarks, the clustering, the out-of-sample coverage and the verdict rule appropriate?

Every attempt is recorded, whether it matched or not ([validation/replications/README.md](../validation/replications/README.md)).
