# Error attribution — California ADU uptake, hide-one-county (34 tuning counties × 2022–2023), D-051/D-057

Estimate = uptake level (per county type) × share that pencils (σ) × single-family detached homes, summed over years. Miss = log((actual + 0.5) / (estimated + 0.5)); negative = the model is too high.

## Stage response (within county type)

Share that pencils: slope 0.494 (SE 0.322, n 34); the model assumes 1. consistent with the model's slope (within two standard errors).

## What lines up with the misses (rank correlation)

| Trait | ρ with log miss |
|---|---|
| share that pencils (log) | -0.36 |
| single-family homes (log, county size) | -0.345 |
| median rent (log) | -0.281 |
| construction cost scaler (log) | 0.049 |

## Bias by county type

| Type | n | Median log miss | Factor | Reading |
|---|---|---|---|---|
| rural | 10 | 0.317 | 1.37× | model too low |
| suburban | 7 | 0.027 | 1.03× | model too low |
| urban | 17 | -0.268 | 0.76× | model too high |

## Worst 10

| County | Type | Actual | Estimated | Log miss | Single-family homes | Share that pencils | Uptake level |
|---|---|---|---|---|---|---|---|
| Del Norte | suburban | 27 | 6 | 1.448 | 6,759 | 0.2154 | 0.00205 |
| Tuolumne | rural | 5 | 21 | -1.372 | 25,359 | 0.338 | 0.00124 |
| Contra Costa | urban | 1039 | 3339 | -1.167 | 289,697 | 0.6663 | 0.00865 |
| Alameda | urban | 1858 | 5715 | -1.123 | 324,941 | 0.6264 | 0.01404 |
| Lassen | rural | 3 | 1 | 1.023 | 9,115 | 0.159 | 0.00052 |
| Santa Barbara | urban | 1561 | 572 | 1.003 | 90,067 | 0.4551 | 0.00698 |
| Kings | urban | 14 | 37 | -0.937 | 33,460 | 0.262 | 0.00208 |
| Placer | urban | 330 | 811 | -0.899 | 140,465 | 0.479 | 0.00603 |
| Los Angeles | urban | 24182 | 10040 | 0.879 | 1,726,695 | 0.548 | 0.00531 |
| Trinity | rural | 7 | 3 | 0.832 | 6,358 | 0.6369 | 0.00068 |
