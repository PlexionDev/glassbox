# Exact replay of the published state model

## Which check do I need?

Start with `make national-tables check-current`. It requires no original data archive. It checks saved summaries and the published tables. The comparison in [national_replay.json](../tools/evidence/national_replay.json) carries the exact hashes of the full output files and run profiles measured in the original-input check. A public reference-only check validates the comparison against the published numbers. It can check the inventory and format of those hashes, but cannot confirm their contents in the absence of the original output files.

## Download and verify the inputs

[Download the original input archive and its SHA-256 checksum](https://glassbox-replication.pages.dev/). Save the files in Downloads or adjust the paths below. The v1.0.0 archive is separate from the repository. Its SHA-256 is `f1dcf93b2cfa1854cba05a5f06e48583f07ef3e54ce25ea11f47519d78a4e975`.

Run the following with Python 3.11 or later. Stop if the checksum differs.

```sh
python3 - <<'PYTHON'
from hashlib import file_digest
from pathlib import Path

archive = Path.home() / "Downloads" / "glassbox-replication-v1.0.0.tar.gz"
with archive.open("rb") as source:
    digest = file_digest(source, "sha256").hexdigest()
if digest != "f1dcf93b2cfa1854cba05a5f06e48583f07ef3e54ce25ea11f47519d78a4e975":
    raise SystemExit("Archive checksum differs")
print("Archive checksum matches")
PYTHON
```

## Rerun all 53 simulations

From the repository root, run `make setup` first. The command below reads the compressed archive directly. The default output directory must be new. Set `VERIFY_OUT` to change it. One worker is the default. Large states need substantial memory. Multiple workers can exceed 10 GB. Keep the archive and run folders out of version control. A fresh source acquisition with `make data-live` can encounter source restrictions or different vintages and may not recover the exact inputs.

```sh
make verify-release NATIONAL_ARCHIVE="$HOME/Downloads/glassbox-replication-v1.0.0.tar.gz"
```

Inspect `outputs/verification/verification.json` for the final status and completed steps. The state and proposal subdirectories contain individual receipts. Only a passed check includes all of the following.

1. Verify the original archive, the 29 processed inputs and the additional district files. Recompute the 50 commands and their 180,977 five-year percentiles.
2. Run the separate Pennsylvania HB 2185, HB 2186 and SB 1346 commands as the website did. Preserve the city exclusions and the Senate deadline. Check all 23,684 percentiles, including the 2,937 values selected for the three bills.
3. Reopen every profile and full output. Verify the file hashes against that run's receipts. Check geography, model, inputs, 5,000 draws and all five-year distributions. Follow each public table pointer in the fresh model output. Compare 5,757 state, 54,105 county and 122,133 legislative district values. The total differs from the full runs because tables select scenarios and percentiles. The same baseline can recur in several runs.
4. Compare the resulting `publication.json` with the saved comparison. The timing profile and full report file hashes describe this execution and may differ across computers. The exact integer estimates, reference identities, figure hashes and table hashes must agree.
5. Rerun [the 282 historical windows](../tools/baseline_replay/NATIONAL.md). Match all inputs, reported counts and cutoffs. Allow less than one millionth of a unit for simulated percentiles and three-year or five-year averages. Check the six-decimal summary. No outcome is used for refitting.

If interrupted, use a new destination and pass the prior state directory to `uv run --frozen python -m tools.verify_release --archive "$ARCHIVE" --retry-from outputs/verification/states --out outputs/second-check`. Earlier state outputs must pass all checks below. Proposals and historical comparisons rerun. To recheck a completed pair of output directories directly, run `uv run --frozen python -B -m tools.replay_publication --states outputs/verification/states --proposals outputs/verification/proposals --out outputs/rechecked.json`.

## Checks beyond numerical agreement

`tools.replay_publication` also checks restrictions on these scenarios. All 59,049 published rows have nonnegative ordered percentiles. At each of 176,238 local percentiles, the local estimate fits within the matching statewide value. This follows from nonnegative contributions in each simulated future. It does not require medians to add up.

Each Pennsylvania proposal leaves current law unchanged. The check compares 2,937 baseline values across all three proposals with the default run. HB 2185 should only alter the missing middle benchmark. HB 2186 adds the broader ADU scenario while retaining the default benchmarks. The check compares 10,769 unrelated benchmark values across those two runs. The Senate run uses different city exclusions that also affect other scenarios, so it has no such restriction.

For the two published all-type ADU columns, the reported county values differ only for Allegheny and Philadelphia. The Senate column reports zero for Philadelphia County. The separate approval clock is excluded from these two columns. The paired estimate of the city change uses differences within draws, which cannot be recovered by subtracting these medians. These are implementation checks. Agreement does not establish whether the chosen economic responses or legal interpretation are right.

## State commands only

Use a prepared Glassbox checkout with Node 24 and the project Python environment. Run from the checkout root. Supply either the original archive folder, its original `.tar.gz`, or the original processed directory. Each run needs a new output directory. Never regenerate the reference manifest or refresh source data for this check.

```sh
.venv/bin/python -m tools.replay_national \
  --archive outputs/replication/glassbox-replication-v1.0.0 \
  --preflight-only --out outputs/national-inputs

.venv/bin/python -m tools.replay_national \
  --archive outputs/replication/glassbox-replication-v1.0.0 \
  --out outputs/national-replay
```

For the processed directory, replace the archive option with `--processed data/processed`. A full replay includes the preflight. It runs serially by default. Use `--jobs 2` if memory permits. For a separate copy of these scripts, substitute the path to `replay_national.py` for `-m tools.replay_national`. Pass `--repo PATH` when launching outside the checkout.

The reference is `replication/archive_manifest.json` for v1.0.0. Its 29 files total 85,620,658 bytes, including district block assignments and provenance. A private workspace isolates the verified inputs and model caches. The runner uses only the 50 named publication records and commands. It skips Montana. Only the original model reads its required ADU exclusions through the normal project guard. The runner never inspects or packages the locked list. Colorado and Ohio retain gaps for the transit scenario.

After verifying the 29 tables, the runner checks 52 additional files in the checkout. These include the allocation record `validation/district_allocation_e181.json`, one allocation file per published jurisdiction under `validation/district_allocation_e181/`, and the Pennsylvania municipal crosswalk `data/frozen/census_cousub_reach/block_cousub_pa.parquet`. Without that crosswalk, the original CLI silently allocates transit homes by census tract and can return the same run ID with different district figures. The runner requires crosswalk SHA-256 `41987b3e07ba74d886d1e640accbc6a76fbaf9115ff4ba42cbb6cec4749e2977`. It also pins an aggregate of all 52 paths and contents. It rechecks the tables, source code and district inputs before issuing the final verdict.

The original archive at source commit `349526e09146eec437a442db769473eb27bd4cb3` predates a wording update. Only `sealed_input.why_sealed` and `sealed_input.effect` use the earlier explanation of the ADU exclusions. The runner accepts those exact strings only for that commit and the pinned SHA-256 values below. It checks the entire 86-file inventory, including 85 checksums and the checksum file itself. Every input, command, published quantile, exclusion rule and other manifest field must still match. The receipt names both text differences. The original model still applies its usual exclusions.

| File | Original SHA-256 |
| --- | --- |
| `MANIFEST.json` | `c0a3114c080f7701ae3f516e1a41db722aa81512163c2e7569a6f88570955a8d` |
| `SHA256SUMS` | `7b7e129b14d23612dab9cd645a97cb0f96d2eefe0da216480d6dcb9f38ac0ce5` |

## Retry an interrupted or failed replay

```sh
.venv/bin/python -m tools.replay_national \
  --archive outputs/replication/glassbox-replication-v1.0.0 \
  --retry-from outputs/national-replay \
  --out outputs/national-retry
```

Keep prior results intact and use a separate new output directory. Repeat `--retry-from` to check multiple sources in order. Each invocation performs a full input preflight. Each earlier summary must match the release and all 29 verified tables. A recorded district fingerprint must match the current one. The separate Pennsylvania confirmation also needs the original archive metadata hashes, original source commit and pinned crosswalk hash.

For each jurisdiction the runner checks each prior successful receipt against its full run file, profile, published command, identifiers and every quantile. It accepts the first agreement, copies the files and records both prior receipt and summary hashes. It runs the model again for any jurisdiction without an eligible result. An interrupted job can leave a complete state receipt before its summary lists that state. Such a receipt still needs all the same file and comparison checks. An unusable source can cause a full rerun.

Earlier receipts recorded a full run SHA-256 but lacked a profile hash. For those, the runner checks profile completeness, state, run ID and draw counts and records a new profile hash. Current receipts require both file hashes. The final summary distinguishes `reused_states` from `new_state_attempts`.

## Read the verdict

Read `summary.json` in the output directory. Each state also has a log, full model output, profile and `receipt.json` with individual differences. Exit 2 indicates a blocked check. Exit 1 indicates a failed comparison or run. Exit 0 with `inputs_verified` verifies the snapshot only. A full pass requires `passed`, 49 states and DC, the original model, command, input versions, run IDs and 5,000 draws, and exact agreement on all 180,977 five-year quantiles. Report file hashes are recorded separately. This check covers the state commands in the archive manifest. App commands with other settings and forecast accuracy are outside its scope.

Run the regression suite with `.venv/bin/python -m pytest -q tests/python/test_replay_national.py` or, for the separate scripts, `.venv/bin/python path/to/test_replay_national.py -v`. The tests use published references and synthetic archives. They do not perform a national rerun.
