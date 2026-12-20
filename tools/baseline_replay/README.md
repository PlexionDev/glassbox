# Glassbox historical permit replay

The frozen trend calculation ran low in all 12 Pennsylvania and New Hampshire windows. Five observed totals were above its raw P90. One Pennsylvania miss was just 33 units out of 143,048, so the inclusion count alone overstates the importance of that boundary. The comparison with simple baselines changes across states and windows.

**Scope.** This is a retrospective diagnostic of the trend component before calibration. It cannot establish the accuracy of published ranges, the counterfactual under unchanged law or the effect of a policy. The windows reuse public history the project has seen. No parameters were changed and no new evaluation was registered. See [design.md](design.md) and the full window results and file hashes in [evidence.json](evidence.json).

## Five-year statewide permit totals

Errors are weighted absolute percentage errors. For each column, add up the absolute errors in housing units, divide by total observed units across the same windows and multiply by 100. “Last year” repeats the last annual count for five years. “3-year” and “5-year” repeat the respective trailing mean. Inclusion counts use the unrounded trend P10 and P90 limits, inclusive.

| Sample | Trend median | Last year | 3-year | 5-year | Inside raw P10–P90 |
|---|---:|---:|---:|---:|---:|
| Pennsylvania | 18.49% | 20.23% | 20.24% | 23.26% | 2/6 |
| New Hampshire | 16.80% | 13.34% | 20.70% | 26.42% | 5/6 |
| Both states | 18.26% | 19.28% | 20.31% | 23.70% | 7/12 |
| Both, nonoverlapping endpoints | 14.72% | 14.41% | 17.46% | 20.86% | 2/4 |
| Rhode Island, reported separately | 19.21% | 14.54% | 20.66% | 26.16% | 4/6 |

Adjacent windows share four years. The endpoints use 2016–2020 and 2021–2025. Pooling gives larger states more weight, and common shocks can affect several states at once. Pennsylvania's 2021 permit surge appears in five of six windows. The apparent pooled edge over last-year persistence reverses on the endpoints. These comparisons are descriptive. Rhode Island is separate because the project documented substantial uneven undercounting in Census permits there (D-037).

## What was available at each cutoff

- For each cutoff from 2014 through 2019, the model received only the preceding 15 complete annual permit counts including the cutoff and the last three complete annual Treasury yields. A simulated bridge year separated the cutoff from the five report years. No realized future yield entered the calculation.
- The offline sample comes from the U.S. Census Bureau Building Permits Survey county files for 2000–2025 and U.S. Treasury daily par yield curves aggregated to annual 10-year averages. The permit count sums the imputed units across all four structure groups. It includes estimates for nonrespondents. Permits authorize construction and do not measure completions. The repository source registry (pipeline/sources.yaml) records access on October 14 and 15, 2026 respectively and identifies both as U.S. government public-domain sources. These later extracts can include revisions. They do not recreate contemporaneous releases.
- The fixture check examines state identifiers before opening the permit count column. It rejects unknown geography, including all four states subject to named seals. Only Pennsylvania, New Hampshire and Rhode Island enter calculations. No locked, sealed or fresh-case file is read. Overlap with prior model development is possible. No independence claim relies on the contents of a closed list.
- The code verifies model hash `f8f9e6babeabb1b4`. It calls Glassbox's own alignment, persistence, forecast, parameter draw and Treasury adjustment functions. The typical economy uses no extra jobs or credit shock. The version 6 settings were developed later, including the fixed trend choice, shock cap and return dispersion. This limits what the historical comparison can establish even with time-ordered input rows.
- The production E-036 error pool uses 2014, 2016, 2018 and 2019 origins. Historical runs exclude it entirely. Calibration remaps county draws, so the **state median as well as the range** can change. Today's law additions are also excluded. Actual permits can reflect later reforms and economic shocks.

## Independent wiring check

Only after all historical estimates and scores are computed does the script read contemporary ACS 2020–2024 housing counts, 2024 Census Gazetteer land area and the production E-036 error pool. At the 2025 cutoff, all 19 rounded statewide trend quantiles from P5 through P95 matched each available offline CLI run. Pennsylvania matched run `63b4f5ecaa6e`. New Hampshire matched the trend before two 2025 law additions in run `227e5dc06505`. These 38 comparisons verify the calculation against current CLI outputs. There is no observed 2027–2031 outcome in this check.

## Reproduce offline

Use Node 24 from a Glassbox checkout with the pinned packages installed. The repository's standard `make setup` installs these packages if needed. From the checkout root, run the following. Set `REPLAY` to the directory containing this file. Skip the first three build commands if the offline tables and standard CLI outputs already exist. Use a scratch checkout if existing outputs must be preserved.

```sh
REPLAY=tools/baseline_replay
make data FIXTURES=1
node cli/run.ts --state 42
node cli/run.ts --state 33
node --import ./tests/model/no-network.ts --test "$REPLAY/walk.test.mjs"
node --import ./tests/model/no-network.ts "$REPLAY/walk.mjs" > replay.json
```

Six tests check geography, reconcile all 2,132 county-year counts to raw sample fields, perturb future permits and yields, reject missing or duplicate data and historical calibration, verify metric arithmetic, and repeat the full calculation. The result records mean absolute error (mae), mean signed error (bias, estimate minus observed), mean interval width in units and observed values. Calculations use unrounded draws. JSON values are rounded to six decimal places. Run identifiers and binary Parquet hashes can vary with the build.

The scripts use the project's existing packages. OpenAI Codex assisted with writing and running this diagnostic. The code is provided under Apache-2.0 consistent with the Glassbox repository.
