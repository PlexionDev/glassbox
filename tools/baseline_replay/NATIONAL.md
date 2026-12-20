# How closely did the trend track permits across states?

**Revised history diagnostic.** The test replays the version 6 trend before range calibration or adjustments for law changes. It compares five years of simulated permits with later reported authorizations in the same counties. The results describe a period of history that was already available during model development. They do not measure what a bill caused.

## What the replay found

Repeating the last observed year produced less absolute error in **29 of 47 jurisdictions**. The trend calculation did better in 18. The lower error from repeating the last year also appears when each jurisdiction receives equal weight, when only complete statewide panels count and when only the two disjoint windows count.

| Comparison | Trend WAPE | Repeat last year | Trend with equal state weights | Repeat with equal state weights | Inside raw range |
|---|---:|---:|---:|---:|---:|
| All 46 states and DC | 21.82% | 19.72% | 20.01% | 18.11% | 181/282 |
| 46 states without DC | 21.81% | 19.72% | 19.92% | 18.06% | 177/276 |
| Intact panels, 23 states and DC | 23.20% | 21.48% | 23.33% | 20.38% | 95/144 |
| Partial panels, 23 states | 20.26% | 17.73% | 16.55% | 15.75% | 86/138 |
| First and last windows only | 21.00% | 18.00% | 20.67% | 19.40% | 52/94 |
| Earlier PA, NH and RI sample | 18.30% | 19.10% | 18.17% | 16.04% | 11/18 |
| Outside that sample | 21.92% | 19.74% | 20.14% | 18.25% | 170/264 |

Across all 282 windows, repeating the prior three or five year averages gave 23.88% and 29.50% absolute error respectively. The original input archive reproduces all 18 earlier sample windows to the six decimals recorded. The apparent edge over the last year in the small sample disappears when other jurisdictions are included.

### Why the median usually fell short

The median ran low in 235 of 282 windows. In 239 windows the observed total exceeded five times the last annual count. The trend fell short in 225 of those 239. The opposite pattern appeared when the pace slowed. The model ran high in 33 of those 43 windows. Across all windows, 96 observations exceeded the raw upper bound and five fell below the lower bound. The raw range covered 64.2% of observations.

The signed shortfall for the trend was 19.24% of observed permits. Repeating the last year already fell short by 17.42%. The trend adjustment lowered the aggregate estimate by a further 1.82% of observed permits. With trend growth switched off and county estimates anchored near recent levels, sustained increases can leave the model behind. This describes how the errors add up. It does not identify what caused permitting to change.

| Permit years | Trend WAPE | Repeat last year | Median below observed | Inside raw range |
|---|---:|---:|---:|---:|
| 2016 to 2020 | 30.21% | 23.11% | 44/47 | 16/47 |
| 2017 to 2021 | 23.73% | 23.66% | 40/47 | 30/47 |
| 2018 to 2022 | 20.93% | 21.87% | 37/47 | 35/47 |
| 2019 to 2023 | 22.12% | 19.78% | 40/47 | 30/47 |
| 2020 to 2024 | 22.18% | 17.15% | 42/47 | 34/47 |
| 2021 to 2025 | 13.16% | 13.66% | 32/47 | 36/47 |

## Scope and interpretation

The original archive contains 49 published states and DC. Montana is absent from that roster. Michigan, North Carolina and Washington are excluded from this analysis along with Montana. An allowlist filter applies inside the public data scan before any permit outcomes enter the calculation. Only the archive manifest, annual BPS permit table, Treasury yield table and Gazetteer identifiers are inputs. No city data or sealed or locked files are requested. This is a historical reuse of public data, with no claim of independence from previous tests.

A panel is intact only when its Census BPS county identifiers match the 2024 Gazetteer and every identifier has one record each year from 2000 through 2025. Coverage is based on county identifiers, not on shares of permits or residents. We cannot detect every boundary change within a code. Connecticut uses the regions harmonized by the original Census adapter. Rhode Island's Census series has documented undercounting. Census totals include imputed units for nonrespondents. A permit does not establish completion.

The archive has 2,866 current county identifiers in the study area. The replay includes 2,691 and excludes 72 absent identifiers and 103 incomplete histories. It also removes four residual identifiers ending in 000 and seven noncurrent identifiers. All versions compare the same counties across forecasts, benchmarks and outcomes. Jurisdictions with omitted counties describe their retained counties only. No partial result has been expanded into a statewide estimate. See the coverage object in [national-windows.json](national-windows.json) for each state's count and reason.

## Reading the results

[National summary](national-summary.json) separates the 46 states and DC, the intact subset, the incomplete subset, the earlier sample of Pennsylvania, New Hampshire and Rhode Island, and jurisdictions outside that sample. A row is one jurisdiction at one annual cutoff. The window file records the cutoff, simulated range, simple comparisons and observed authorization count. The lower and upper limits are the 10th and 90th percentiles.

- WAPE divides the sum of absolute misses by the sum of observed permits. This gives high volume markets more weight. The equal state column averages each jurisdiction's own WAPE. A low miss means the simulated median is below the observed count. Above and below in the range totals describe where the observation fell relative to the simulated limits.
- Signed error is the estimate minus observed, divided by observed after summing across rows. The model's signed error equals the error from repeating the last observed year plus the difference between the model and that simple projection, each expressed as a share of observed permits. This accounting separates the change in construction pace from the adjustment the model made. Grouping by subsequent growth is descriptive and uses no outcome as a forecast input.
- The default trend setting carries no annual growth rate forward. The county calculation anchors its median near the trailing three year pace, then adjusts for the difference between the latest complete Treasury yield and the average over those three years. The statewide median comes from adding counties draw by draw. It need not equal the sum of county medians.
- Each cutoff from 2014 through 2019 uses its own 15 years of permits and no later rates. A simulated bridge year precedes the next five reported years. The first and last windows cover 2016 through 2020 and 2021 through 2025. Adjacent windows share four of five years. There are only two nonoverlapping periods, below the four required by the project's time series protocol. Multiple states experience shared shocks.
- These inputs were revised later. Model settings also reflect later history. The original E-036 width pool uses evaluation years and was withheld. Restoring it can move the statewide median and the width. Coverage here is for raw ranges alone. No new policy episodes, fit changes or test verdicts follow.

## Reproduction

Use a prepared Glassbox checkout with Node 24, the pinned npm dependencies, Python and the project's pinned Polars package. The standard setup provides these. Set ARCHIVE to the extracted replication directory containing MANIFEST.json. The adapter accepts the exact original manifest or a regenerated one matching the pinned release record in full after verifying its source commit format and rebuild instructions. The three table files must match their original checksums in both cases. From the repository root, with the project Python environment active, run the following. Set GLASSBOX_PYTHON if the environment's Python executable is named differently.

```sh
REPLAY=tools/baseline_replay
export GLASSBOX_PYTHON="$(command -v python3)"
export GLASSBOX_ARCHIVE="$ARCHIVE"
node --max-old-space-size=160 --v8-pool-size=1 --import ./tests/model/no-network.ts "$REPLAY/national.mjs" --archive "$GLASSBOX_ARCHIVE" > windows.json
node --import ./tests/model/no-network.ts "$REPLAY/national_report.mjs" windows.json > summary.json
# Compare only when using the original manifest. A regenerated manifest changes its own checksum.
cmp windows.json "$REPLAY/national-windows.json"
cmp summary.json "$REPLAY/national-summary.json"
"$GLASSBOX_PYTHON" -B "$REPLAY/national_inputs_test.py"
node --import ./tests/model/no-network.ts --test "$REPLAY/national.test.mjs"
```

The single worker runs six forecasts for each jurisdiction with 5,000 draws and seed 20261014. The adapter checks the archive hashes before use and passes only stable county histories to the calculation in memory. Tests verify the geography restrictions, weighting, signs, coverage, the three earlier sample states and the arithmetic of every comparison. The archive test additionally recomputes New Hampshire and changes later DC observations to check that historical forecasts remain fixed. Without GLASSBOX_ARCHIVE, only the archive dependent test is skipped.

The checks use the project's existing dependencies. OpenAI Codex assisted with the implementation and tests. Code is provided under Apache 2.0 consistent with the Glassbox repository. See [the design](national-design.md) for the choices recorded before this extension ran.
