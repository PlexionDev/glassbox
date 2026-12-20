# Exact replay of the published state model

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

Read `summary.json` in the output directory. Each state also has a log, full model output, profile and `receipt.json` with individual differences. Exit 2 indicates a blocked check. Exit 1 indicates a failed comparison or run. Exit 0 with `inputs_verified` verifies the snapshot only. A full pass requires `passed`, 49 states and DC, the original model, command, input versions, run IDs and 5,000 draws, and exact agreement on all 180,977 five-year quantiles. Report file hashes are recorded separately. This check covers the state commands in the archive manifest. App commands with other settings and forecast accuracy are outside its scope.

Run the regression suite with `.venv/bin/python -m pytest -q tests/python/test_replay_national.py` or, for the separate scripts, `.venv/bin/python path/to/test_replay_national.py -v`. The tests use published references and synthetic archives. They do not perform a national rerun.
