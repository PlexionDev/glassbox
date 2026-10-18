# Replicating one Glassbox result

One page for an outside economist (W7, D-110). Target: **does the no-reform baseline beat simple benchmarks out of sample, and are its 80% ranges honest?** That is the E-058 baseline benchmark table, `validation/baseline_benchmarks.json`. It uses public Census data only, needs no API key, and runs in about 4 minutes on a laptop (mostly download, so it depends on your connection; about 0.47 GB downloaded).

## What to replicate

Five-year county permit totals, forecast from 8 origins (2010–2014, 2016, 2018, 2019), 23,732 county forecasts in 50 states. Errors are log((actual + 1) ÷ (estimate + 1)). Paired differences are benchmark − model, with SEs clustered by state and a state-block bootstrap. Definitions and the verdict rule: E-058 in [EXPERIMENTS.md](EXPERIMENTS.md).

| Headline (key `all` in the file) | Published |
| --- | --- |
| Mean absolute log error: model / last-5-yr avg / last-3-yr avg / last year / drift / 10-yr trend | 0.533 / 0.552 / 0.534 / 0.588 / 1.023 / 1.693 |
| Model vs last-5-yr average (MAE; benchmark − model ± SE) | +0.0188 ± 0.0054, **beats** |
| Model vs last-3-yr average (MAE) | +0.0014 ± 0.0008, **ties** |
| Model vs last year, drift, 10-yr trend (MAE) | **beats** all three |
| 80% interval score: model 2.903; vs each benchmark | ties avg5; beats the rest |
| Out-of-sample (leave-one-origin-out) coverage of the 80% range: county / statewide | 0.727 / 0.749 |

## Prerequisites

macOS or Linux (tested: macOS 26.2, Apple silicon; Windows only through WSL, untested). `git`, [uv](https://docs.astral.sh/uv/) ≥ 0.11 (it installs the pinned Python 3.14), Node 24 with npm (`.nvmrc`). About 1.2 GB of free disk space (repository, dependencies and the 0.47 GB download). Peak memory under 0.5 GB. Internet access to `www2.census.gov`. Repository access: it is private until publication, so ask the project lead for read access.

## Commands (from a clean clone)

```sh
git clone https://github.com/PlexionDev/permit.git glassbox && cd glassbox
git checkout <commit named in your invitation>   # stageD/w7 or later
make setup        # Python + Node dependencies, pinned by uv.lock and package-lock.json          ~20 s
                  # (it also installs the app's packages, which replication does not need)
make replicate    # downloads, both back-test steps, comparison                                  ~3.2 min on the measured run (3.5 min with setup)
```

`make replicate` runs these steps (each can be run by hand; the exact lines are in the `Makefile`):

1. `pipeline.run --only census_bps_county census_acs5_county census_gazetteer_counties`: BPS county permits 2000–2025, ACS 2020–2024 5-year housing, 2024 Gazetteer → `data/processed/` (about 2–3 min, mostly download).
2. `pipeline.replicate early`: BPS county files 1990–1999 → `outputs/replication/early_permits_1990s.parquet`, so 2010–2013 origins have 15-year fit windows (about 10 s).
3. `cli/baseline-backtest.ts … --rows yes`: the calibration input, `validation/baseline_backtest.json` (about 25 s).
4. `cli/baseline-backtest.ts … --calibrate-from validation/baseline_backtest.json --loo --builder-rule validation/builder_rule.json`: the benchmark table, `validation/baseline_benchmarks.json` (about 35 s). The builder-rule benchmark (E-138, D-178) reads its frozen threshold and cut from the committed `validation/builder_rule.json`; no extra download.
5. `pipeline.replicate compare`: every headline number against the committed file (`git show HEAD:`, which must be the pinned published file: its SHA-256 is stored in `pipeline/replicate.py` and the check fails if HEAD's copy differs), plus input checksums → `outputs/replication/e058_compare.json`. Exits non-zero if a number is outside tolerance.

**Measured (2026-10-17, clean clone, empty uv and npm caches, 10-core laptop):** setup 21 s, `make replicate` 190 s, total **3.5 min** on that machine; expect about 4 minutes on a typical laptop, most of it download. All 31 headline rows matched exactly, and all four input tables were byte-identical to the reference run. Since E-138 (D-178) the table also carries the builder-rule benchmark, so `compare` checks 36 rows.

Steps 3–4 overwrite the two committed files, so run `make replicate` on a clean checkout and compare with `git diff validation/`:

- `baseline_benchmarks.json` changes only in metadata (the early-permits file path and checksum, and `committed_unchanged: false`).
- `baseline_backtest.json` changes in 42 lines, none of them a headline number: some sealed-rule labels are reworded, `file` and geography keys are added, and a `by_type_horizon_year_annual` diagnostics block is added. The committed file was written by an older version of the command, and it is not regenerated because its SHA-256 is recorded as the E-058 calibration input.

Step 4 warns that `baseline_backtest.json` is not committed unchanged; that is expected. `git checkout validation/` restores both files. Do not commit the regenerated ones before `compare` has run: it checks the pinned published copy at HEAD.

## Tolerances and where results may legitimately differ

- **Same inputs → same numbers.** Model draws (1,000) and the state bootstrap (2,000 resamples) use fixed seeds, so if `compare` reports `inputs identical to the reference run: True`, every row should match exactly.
- **Data vintages.** Vintages are pinned in `pipeline/sources.yaml`. Your run's manifest, `data/processed/provenance.json`, records the URL, size and SHA-256 of every downloaded file. If the Census Bureau revises or moves a file, checksums differ. Then expect drift within these tolerances: mean absolute log error ±0.005, coverage ±0.01, interval score ±0.03, paired differences in mean absolute log error ±0.003, paired differences in interval score ±0.03 (the same as for the level), and the same verdicts. Anything beyond that is worth reporting. The ±SEs shown above are not tolerance-checked. The county and state counts are checked exactly: they must match on identical inputs, and under revised vintages a count difference is expected, so report it rather than treating it as a failed replication.
- **1990s permits.** The published run read these rows from a local as-of folder (`data/asof/ca_adu_2017`, not in the repository). Step 2 downloads the same ten files and keeps the same counties (30,071 county-years, checked identical).
- **Held-out county-years.** 114 county-years in places whose outcomes are reserved for later tests are dropped by design (`validation/sealed_county_years.json`). They are part of the published definition; do not re-add them.
- **Environment.** A different Node or Python version could move the last printed digit. None was observed.

## How to report back

Copy `validation/replications/TEMPLATE.json` to `validation/replications/<date>_<label>.json`. Fill it in, attach `outputs/replication/e058_compare.json`, and send it to the project lead (contact in your invitation) or open a pull request. The short form:

- **What you ran:** commit, commands, any deviation, runtime.
- **What matched:** rows marked `ok`, or "all".
- **What didn't:** row, published vs replicated, likely reason.
- **Environment:** OS, CPU/RAM, Python, Node, uv, and whether inputs were identical.
- **Optional method review:** are the benchmarks, the clustering, the out-of-sample coverage and the verdict rule appropriate?

Every attempt is recorded, whether it matched or not ([validation/replications/README.md](../validation/replications/README.md)).
