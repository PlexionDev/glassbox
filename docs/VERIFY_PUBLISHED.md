# Check the published five-year figures offline

Run these commands at the repository root with Python 3.11 or later. This check uses the standard library alone. It needs no keys, network access, processed tables or setup step.

```sh
python3 -m tools.verify_published --state WY
python3 -m tools.verify_published
python3 -m tools.verify_published --json
python3 -m unittest discover -s tests/python -p test_verify_published.py
```

A pass means the checked app figures agree exactly with the published quantiles for 2027 to 2031 under a typical economy. **This check reads saved estimates.** It cannot assess their accuracy, reconstruct the draws, or establish that the underlying data and model reproduce them. The [replication guide](REPLICATION.md) describes the separate work of rerunning estimates.

## What gets checked

The verifier reads the published jurisdictions in `app/bundles.config.json`, excluding held-back entries before opening state files. It checks the configuration, run records and 53 named quantile files against `tools/published_checksums.json`. These SHA-256 values identify the inputs from revision `7e667e39c99cac7481d0433f30426fb90fc98a1a`. A different publication requires a separate review of those inputs.

Each answer is matched to its run ID, recorded full-run hash, command, model and input versions. Statewide panels compare P10, P50 and P90 and all 19 stored quantiles from P05 through P95. Local results use P10, P50 and P90. The verifier joins by scenario and county identifier, or by chamber and district identifier. It builds the expected source pointer from the saved row index. District medians are never summed.

| Published figures | National check |
| --- | ---: |
| Jurisdictions with a current-law baseline | 50 |
| Available statewide choices | 251 |
| County baselines | 2,950 |
| Top-county results | 1,220 |
| Legislative districts across 49 states | 6,625 |
| District and scenario combinations | 32,134 |

The District of Columbia has no state legislature. Nebraska has one chamber. Transit estimates are unavailable for Colorado and Ohio. The check requires those two gaps to stay empty. The district count includes 4,705 rows marked outside a policy’s reach with explicit zeros in the source. It preserves 31 unavailable detached-ADU details. Pennsylvania’s workspace adds checks on 536 county and 2,024 district rows across eight choices, some also present in the district bundle.

## Reading the receipt

A failure exits with status 1 and identifies the first discrepancy. Use `--state` to isolate a jurisdiction. The JSON receipt lists run IDs, input file hashes and a combined hash of the sorted path-to-hash mapping. It records the original per-draw check’s status and source only. The full runs, alternate economies, annual series, paired bill differences, and independent verification of policy reach are outside this check.
