# Error attribution — California ADU uptake, hide-one-county (34 tuning counties × 2022–2023), D-051/D-057

Estimate = uptake level (per county type) × share that pencils (σ) × single-family detached homes, summed over years. Miss = log((actual + 0.5) / (estimated + 0.5)); negative = the model is too high.

## Stage response (within county type)

Share that pencils: slope 0.256 (SE 0.341, n 34); the model assumes 1. observed ADUs per home rise less steeply with the share that pencils than the model assumes — the pencil stage spreads counties too far apart (σ too small for cross-county differences).

## What lines up with the misses (rank correlation)

| Trait | ρ with log miss |
|---|---|
| share that pencils (log) | -0.43 |
| single-family homes (log, county size) | -0.019 |
| median rent (log) | -0.041 |
| construction cost scaler (log) | 0.287 |

## Bias by county type

| Type | n | Median log miss | Factor | Reading |
|---|---|---|---|---|
| not urban | 17 | -0.192 | 0.83× | model too high |
| urban | 17 | -0.268 | 0.76× | model too high |

## Worst 10

| County | Type | Actual | Estimated | Log miss | Single-family homes | Share that pencils | Uptake level |
|---|---|---|---|---|---|---|---|
| Tuolumne | not urban | 5 | 42 | -2.035 | 25,359 | 0.338 | 0.00243 |
| Del Norte | not urban | 27 | 5 | 1.685 | 6,759 | 0.2154 | 0.00158 |
| Plumas | not urban | 6 | 27 | -1.427 | 12,473 | 0.5871 | 0.00182 |
| Contra Costa | urban | 1039 | 3339 | -1.167 | 289,697 | 0.6663 | 0.00865 |
| Alameda | urban | 1858 | 5715 | -1.123 | 324,941 | 0.6264 | 0.01404 |
| Santa Barbara | urban | 1561 | 572 | 1.003 | 90,067 | 0.4551 | 0.00698 |
| Kings | urban | 14 | 37 | -0.937 | 33,460 | 0.262 | 0.00208 |
| Tehama | not urban | 12 | 31 | -0.937 | 18,911 | 0.5003 | 0.00166 |
| Mono | not urban | 8 | 21 | -0.909 | 6,436 | 0.3766 | 0.00425 |
| Placer | urban | 330 | 811 | -0.899 | 140,465 | 0.479 | 0.00603 |
