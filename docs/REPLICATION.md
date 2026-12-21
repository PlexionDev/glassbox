# Replicating Glassbox results

## Quick checks

From the repository root with Python 3.11 or later, run `python3 -B -m tools.verify_published --state PA`. Omit `--state PA` to check all published jurisdictions. A pass confirms that the displayed figures agree with the saved results. See [what the verifier checks](VERIFY_PUBLISHED.md).

Run `make check-current` to compare the release with the dated record offline. It checks the tracked source files, including the command line tools. If it reports `CLI differs`, use a clean checkout of the release and check for extra or modified TypeScript files in `cli/`. Keep the recorded checksum intact.

To rerun the original simulations, [download the input archive and SHA-256 checksum](https://glassbox-replication.pages.dev/) and follow [the verification and replay instructions](REPLAY_NATIONAL.md#download-and-verify-the-inputs). For a refresh, `make data-live` requests publisher data subject to [three documented download limits](../README.md#three-sources-marked-limited). A refresh can give different figures.

**After the contest**, test historical inputs as they were available at the time and independently evaluate the current model against reform outcomes. Neither question is answered by matching saved figures.

## National estimates and current model checks

**To send a compact, checkable copy to another reviewer**, run `make review-kit` with Python 3.11 or later. No model setup or external packages are required. This creates `outputs/Glassbox_Verification.zip` with published tables, selected source records, historical comparison data, the run comparison and a verifier. The builder extracts the package in a fresh folder and checks it before saving. Set `REVIEW_ZIP` to choose another destination. It refuses to replace a different file.

On another machine, extract the ZIP, open its folder and run `python3 -BS verify.py`. Compare the ZIP checksum with the packager's printed value if supplied separately. Checksums inside the packet detect accidental edits. They cannot authenticate the sender. The verifier rebuilds the tables and recalculates historical error rates using only the standard library. The separate original-input simulation requires the full checkout.

| Question | Command | Scope |
| --- | --- | --- |
| What did the app publish? | `make national-tables` | [49 states and DC](REBUILD_PUBLICATION.md), including the 3 extra Pennsylvania proposals. A second invocation checks the existing export byte for byte. |
| Does each current-law range match the dated record? | `make check-current` | Rebuild national results and verify the [app evidence](../app/public/bundles/current_checks.json) with standard Python. |
| Can I test today's trend on earlier data? | `make setup && make validate-current` | New sample inputs, three offline runs, 18 [historical trend checks](../tools/baseline_replay/README.md), two current trend comparisons and three independent fee-response calculations. Allow several minutes. |
| Can I verify the comparison without the archive? | `python3 -B -m tools.replay_publication` | Rebuild expected figures and check the stored comparison. Does not run the model or authenticate the measured files. |
| Can I check the original simulations? | `make verify-release NATIONAL_ARCHIVE="$HOME/Downloads/glassbox-replication-v1.0.0.tar.gz"` after setup | Requires the [original inputs](REPLAY_NATIONAL.md). Replays 50 state commands, three proposal commands, all table values and the historical trend. |
| Can I check the historical calculations? | `make check-history` after setup | Arithmetic, weighting, geography and sample agreement using published records. Set GLASSBOX_ARCHIVE to an extracted archive directory to include the input-dependent test. |

**What matches.** All 50 original state commands and website commands have matching sets of five-year figures in their stored summaries. The commands and run identifiers can differ. The comparison checks all figures before joining the state baseline P10, P50 and P90 to a single entry in the December 12 and 13 forecast record. The release pins the first 364 lines of that append-only file, so a subsequent score cannot silently replace this snapshot. The five-year results for 2027 to 2031 are due for review in June 2032. This record is distinct from a registered policy test.

**Original input replay, December 19, 2026.** The owner provided the original archive after the initial sample check. We ran the 50 publication commands and three Pennsylvania proposals in separate batches using the frozen model. Every one of the 204,661 five-year values agreed. Some repeat across commands. We separately traced 181,995 percentile cells in 59,049 exported rows into the new full model files. See the [comparison and file hashes](../tools/evidence/national_replay.json). We tested this workflow in stages with a prepared checkout. The original source downloads and the public clean-checkout path remain separate checks.

The first Pennsylvania comparison found 179 mismatches in district transit figures. The local checkout lacked a block-to-municipality crosswalk. The run ID did not change when the model fell back to tract allocation. Restoring the exact tracked file made all 6,859 values match. The national preflight now checks the crosswalk with the other district inputs. Some parallel jobs exited with signal 9. They ran again with lower concurrency. Finished outputs were checked again against the original figures, files and profiles. No failed result was counted as a match.

**What the historical comparison found.** The [nationwide study](../tools/baseline_replay/NATIONAL.md) uses the version 6 trend and all 2,691 retained counties across 46 states and DC. The median fell short of permits in 235 of 282 comparisons. The raw central range contained 181 totals. The volume-weighted absolute error was 21.82% for the trend against 19.72% for repeating the most recent year. The same ordering holds for two periods with no years in common, for complete panels and outside the three earlier sample states. With only two disjoint periods and shared shocks, the 282 comparisons are descriptive. The input series contain later revisions. The study omits the range calibration that used those same years and excludes later law adjustments.

Pennsylvania and New Hampshire together had a smaller error than the last year's pace across their 12 overlapping periods. That advantage reversed on their four disjoint observations. The trend median ran low in all 12 periods. The three-state sample view still flags reporting issues in Rhode Island. Individual area comparisons appear in National results. The downloaded JSON retains unrounded forecasts. The table rounds permits only for display.

**What remains unknown.** Exact agreement with published estimates is a reproducibility check. Actual construction, the effect of an individual policy and coverage of today's calibrated intervals remain separate questions. Protocol 2.4 identifies zero unused qualifying reform episodes. No model fitting, registered verdicts or sealed outcomes enter the trend study.

**Fee response.** The Python check reconstructs responses per 1% cost reduction from the sample valuations and the recorded assumptions. It compares them to the three new sample runs and, where available, to published response rates. The medians fall below all four long-run price response estimates from three papers in [the research record](../validation/evidence/k01_output_response.json). A price change differs from a cost cut. These studies informed the assumptions and cannot independently identify an effect. The check does not recalculate additional units. Inspect `outputs/current-*/policy.json` for the response rates, input fingerprints, imputation shares and sample differences, including Rhode Island. See `history.json` for every observation and `rehearsal/summary.json` for comparisons with published output.

**Updating the website.** Run `python3 -m tools.current_checks --write` only when rebuilding the derived app files. This does not edit the forecast log or the trend record. The browser CSV includes three percentiles and a state abbreviation. The offline CSV includes all 19, numeric geography identifiers and pointers. The offline tables cover 53 website commands with 181,995 published percentiles. The 50 state commands cover 180,977 five-year percentiles. The three additional Pennsylvania commands contain 23,684 across all included scenarios. Some outputs recur across commands. Their three bill columns contribute 2,937 percentiles to the public tables.

## Offline evidence and model checks

Record `git rev-parse HEAD` before you begin. Keep the reference files unchanged. The model identifier for the published estimates is `f8f9e6babeabb1b4`. The app, data inputs and report code have separate identities.

| Question | Command from the project root | What a pass establishes |
| --- | --- | --- |
| Do the displays agree with their sources? | `make verify-evidence` | Stored national quantiles and the new economic exhibit agree with their records. Python 3.11+ and Make suffice. [Coverage and omissions](VERIFY_PUBLISHED.md). |
| Can I rerun the model? | `make setup && make replay` | Runs the pipeline on the committed samples in a fresh folder. Compares five-year figures with recorded offline results and reports differences from publication. Rhode Island has a separate, partial check. |
| Can I rerun the Senate bill? | `make replay-senate` after setup | Compares both SB 1346 commands at state and county level only. Districts require the missing block assignment. |
| Can I run the whole set? | `make replay-all` after setup | Checks the display, all ten runs with measured offline figures, the partial Rhode Island comparison and both limited Senate runs. Allow time for serial simulations. |

**Read the first receipt.** Run `python3 -m tools.verify_published --json` for the national file fingerprints. Open `app/public/bundles/economic_evidence.json` to follow the economic calculations back to their sources. To score a range, start with its width and add ten points for each home by which the observed count falls outside it. Lower scores are better. The check recalculates all eight reform scores. In the six cases with published ranges on both sides it also recalculates the no-effect scores. Each range covered five of those six observations.

- The six registered comparisons use only the frozen arm of [the original score file](../tools/evidence/register_episodes.json), preserved byte for byte. Its Git blob is recorded in [the frozen record](../validation/revision1/frozen_episode_scores.json). Check it with `git hash-object tools/evidence/register_episodes.json`. The source is revision `263808c6c96f65e6f022a25238b7627297c70c37`, path `validation/revision1/register_episodes.json`. The bounded Bloomington case and the revised model are excluded.
- For Raleigh and Grand Rapids, the [published calibration card](../validation/calibration_card.json) gives no-effect scores of 1,187 and 182 respectively. The check compares the values in `fresh_cases` and `accuracy_record` with the app's evidence. The card gives no endpoints for those two no-effect ranges, so their coverage and the combined no-effect coverage are unknown. The earlier report of seven hits in eight cases cannot be checked from the card.

**Interpret the evidence.** The reform ranges covered six observations in eight cases. The app treats differences below 1% of the no-effect score as ties. By that rule the reform estimates had no wins, four losses and four ties. The download retains the exact scores and their original ordering of two wins, five losses and one tie. Six tests cover all permitted homes and two blind tests cover homes in buildings with two to four units. The combined summary is descriptive. It does not change the registered verdict, establish a causal effect or validate the latest model. The Pennsylvania city comparison uses the paired differences in `app/public/bundles/pa/amend_pairs/adu_all_types_00.json`. The approval clock is off on both sides. Both commands use only detached host lots and omit the house-size cap. An attached ADU on a detached home is still included. The House rowhouse scenario and the size limits are separate tests. No result is available for applying that clock to both cities.

**Read the live run receipts.** Look in the new `outputs/rehearsal-*/summary.json` for the comparison with each published run. The offline check requires exact agreement with the measured *sample* figures for the ten recorded runs. It compares neither run IDs nor entire report files. Below are counts from the default runs on Linux, using 5,000 draws per run.

| Sample run | Equal quantiles | Different quantiles | Absent figures | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Pennsylvania | 5,459 | 1,400 | 0 | All 321 current-law figures agree |
| New Hampshire | 3,602 | 205 | 0 | All 199 current-law figures agree |
| Rhode Island | 132 | 78 | 678 figures (2,034 quantiles) | All 19 statewide current-law figures agree. No district comparison or prior sample reference |
| SB 1346, each version | 1,735 | 345 | Districts omitted | All current-law figures in scope agree |

**Coverage across commands.** The ten individual model runs matched the ten recorded offline figure hashes after one retry. Of 70,642 five-year quantiles compared with publication, 57,223 matched and 13,419 differed. None were missing. These counts include repeated results across commands. They measure reproducibility, not independent observations. A fresh run can have different input fingerprints and a different run ID even when its figure hash matches.

**Senate scope.** In the smaller sample, the full district commands stop without the Census block assignment. The separate original archive includes this input. The separate check copies the sample tables into temporary storage and removes only the district rows of the household table. It checks the retained values and the original CLI fingerprint, keeps both city exclusions, and omits long-range reporting. Inspect the subset fingerprints and individual differences in `outputs/state-and-counties-only/`. The five-year ADU median is 7,235 in the sample versus 7,269 published. This comparison cannot substitute for an allocation to districts.

**Open replication limits.** Exact national reruns need the [processed inputs](https://glassbox-replication.pages.dev/) in addition to the repository. Refreshing sources changes vintages and some downloads are restricted. In a Linux checkout of the relevant inputs, `make golden-ci` matched all three core hashes but differed on the separate report digests. A Kansas approval-clock reference test also differed on the same host with the original code. The cause is unresolved. Keep the reference values fixed and report failures separately from the five-year check.

## Replicating the historical baseline benchmark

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

The historical baseline check above uses public downloads. To reproduce the original simulations for 49 states and the District of Columbia, [get the archived inputs and checksum](https://glassbox-replication.pages.dev/). Montana is outside coverage. Pennsylvania and New Hampshire also have sample checks that use the committed extracts alone. The [full replay](REPLAY_NATIONAL.md) reads the compressed file directly.

### Rebuild one state

For a single state, [verify the download](REPLAY_NATIONAL.md#download-and-verify-the-inputs) first. After `make setup`, run the following from the repository root with the file in Downloads. Use a new directory for the extracted files. Replace `oh` with the state abbreviation you need.

```sh
mkdir -p outputs
mkdir outputs/state-inputs
tar -xzf "$HOME/Downloads/glassbox-replication-v1.0.0.tar.gz" -C outputs/state-inputs
make rebuild-state STATE=oh ARCHIVE=outputs/state-inputs/glassbox-replication-v1.0.0
```

- **What the archive holds.** The exact input tables every published state run reads (29 files including the district block assignment among 28 Parquet tables, plus a provenance record), byte for byte, found by tracing every working state's published run; the committed quantiles of every published state run; the citable table `glassbox_state_scenarios.csv` (every state by current law and every benchmark, P10, P50 and P90, and each scenario's plain label; also `make state-scenarios-csv`; its SHA-256 is pinned in the committed record) with its data dictionary ([`replication/DATA_DICTIONARY.md`](../replication/DATA_DICTIONARY.md)) and citation file; each table's sources and the terms that allow it to be redistributed (`LICENSES.md`); `MANIFEST.json` and `SHA256SUMS`. The register of tables, sources and terms is [`replication/tables.json`](../replication/tables.json); the committed record of every table's SHA-256 is [`replication/archive_manifest.json`](../replication/archive_manifest.json). Every table is public-domain U.S. Government data or carries terms that allow redistribution with credit; a table whose terms did not would be left out and listed with its fetch command, and this version leaves none out.
- **What the rebuild does.** It checks every archive file against its checksums and the committed record, runs `node cli/run.ts` with the state's published command and `--data-dir` set to the archive's tables (no network), and compares every published figure, every quantile, state, county and district, with `validation/repro/quantiles/<state>.json`. **Stated tolerance: none.** Every quantile must be identical. A small state takes under a minute; Pennsylvania and New Hampshire also recompute their sensitivity panels and take longer. `make test` rebuilds Wyoming and Delaware this way whenever the machine holds the published tables.
- **Creating an archive.** Maintainers with the original processed tables can run `make archive` to build a copy under `outputs/replication/`. Reviewers can use the download above. A fresh data collection can produce a different file.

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
