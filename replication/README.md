# Glassbox replication archive

This archive holds the exact input tables behind every published state run of Glassbox Housing, so that any working state's published figures can be rebuilt offline and checked quantile by quantile. It covers 49 states and the District of Columbia. Montana's results are kept back for a later test of the model and are not included.

## What is here

| Path | What it is |
|---|---|
| `tables/` | The input tables every published state run reads, byte for byte as the runs read them (Parquet, plus the provenance record of every downloaded source file) |
| `published/quantiles/` | Every published figure of each state's run, with every quantile the run stores (statewide P5 to P95; counties and House and Senate districts P10, P50, P90) |
| `glassbox_state_scenarios.csv` | One citable table: every state by current law and every benchmark scenario, P10, P50 and P90, and the plain label of each scenario |
| `DATA_DICTIONARY.md` | Every column of the CSV, and how to read a range |
| `CITATION.cff` | How to cite this archive |
| `LICENSES.md` | Each table's sources, publishers and the terms that allow it to be redistributed |
| `MANIFEST.json` | Every table's size and SHA-256, every state's published run ID and model command, the source commit, and the one input kept in the repository (below) |
| `SHA256SUMS` | The SHA-256 of every file in the archive |

## Rebuild one state

You need the Glassbox source repository at the commit named in `MANIFEST.json` (`source_commit`), with its prerequisites (uv and Node 24; see the repository README). Then, from the repository folder:

```sh
make setup
make rebuild-state STATE=oh ARCHIVE=/path/to/this/folder
```

The command checks every file of the archive against its checksums, runs the model for that state with the published command and `--data-dir` set to this archive's `tables/` folder (no network is used), and compares every published figure, every quantile, with the committed quantile file. It prints PASS or FAIL. The stated tolerance is none: every quantile must be identical. A small state takes under a minute on a laptop; Pennsylvania and New Hampshire also recompute their sensitivity panels and take longer.

To check the archive alone: `uv run --frozen python -m tools.replication_archive verify /path/to/this/folder`.

## The one input kept in the repository: the ADU hold-out list

A published run reads one input that is not in this archive: the ADU uptake hold-out list. It names the California counties, and the county-years, that were kept out of every fit of the ADU uptake rate, so that the held-back ADU test was a real test. That test was scored once, and its result is recorded. The list is part of the project's locked test set, which was sealed while the model was built and tested and is published with the repository at submission, so that anyone holding this archive and a clone of the repository can rebuild every published run. The team never opened it while building the model, and the model is frozen.

A run reads the list through one named input, the environment variable `GLASSBOX_ADU_HOLDOUT_FILE` (by default its place in the repository). In a clone of the public repository the list is present, so the rebuild above runs as written. If the list is missing, the run stops with a message naming this input; nothing is guessed or filled in.

## Where the tables came from

Every table was built by the project's data pipeline from public sources, through a fetch layer that honours each site's robots rules and refusals. `tables/provenance.json` gives each downloaded file's address, date, size and SHA-256. Some sources can no longer be fetched by script (their sites now refuse automated clients); for those, this archive is the way to get the exact table. Rerunning the pipeline against today's sources gives a refreshed data set, not these exact tables, because publishers revise their files.

## Licences

The code is under the Apache License 2.0. Each table keeps its publisher's terms; every table here is public-domain U.S. Government data or carries terms that allow redistribution with credit to the publisher (LICENSES.md). If a table's terms ever did not allow redistribution, it would be left out and listed in `MANIFEST.json` under `withheld_tables` with the command that fetches it; this version leaves none out.
