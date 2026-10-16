# Error attribution — California ADU uptake, hide-one-county (34 tuning counties × 2022–2023), D-051/D-057

Estimate = uptake level (per county type) × share that pencils (σ) × single-family detached homes, summed over years. Miss = log((actual + 0.5) / (estimated + 0.5)); negative = the model is too high.

## Stage response (within county type)

Share that pencils: slope 0.279 (SE 0.339, n 34); the model assumes 1. observed ADUs per home rise less steeply with the share that pencils than the model assumes — the pencil stage spreads counties too far apart (σ too small for cross-county differences).

## What lines up with the misses (rank correlation)

| Trait | ρ with log miss |
|---|---|
| share that pencils (log) | -0.097 |
| single-family homes (log, county size) | 0.508 |
| median rent (log) | 0.658 |
| construction cost scaler (log) | 0.553 |

## Bias by county type

| Type | n | Median log miss | Factor | Reading |
|---|---|---|---|---|
| rural | 22 | -1.026 | 0.36× | model too high |
| suburban | 9 | -0.464 | 0.63× | model too high |
| urban | 3 | 0.573 | 1.77× | model too low |

## Worst 10

| County | Type | Actual | Estimated | Log miss | Single-family homes | Share that pencils | Uptake level |
|---|---|---|---|---|---|---|---|
| Tuolumne | rural | 5 | 95 | -2.85 | 25,359 | 0.338 | 0.00552 |
| Plumas | rural | 6 | 81 | -2.528 | 12,473 | 0.5871 | 0.00553 |
| Tehama | rural | 12 | 105 | -2.135 | 18,911 | 0.5003 | 0.00556 |
| San Mateo | suburban | 1402 | 195 | 1.971 | 158,871 | 0.1593 | 0.00385 |
| Santa Barbara | rural | 1561 | 231 | 1.908 | 90,067 | 0.4551 | 0.00282 |
| Kings | rural | 14 | 96 | -1.895 | 33,460 | 0.262 | 0.00547 |
| Amador | rural | 17 | 70 | -1.389 | 15,920 | 0.3992 | 0.00548 |
| Mariposa | rural | 13 | 52 | -1.36 | 7,393 | 0.6458 | 0.00545 |
| Tulare | rural | 135 | 474 | -1.253 | 116,311 | 0.345 | 0.0059 |
| Calaveras | rural | 22 | 71 | -1.155 | 23,999 | 0.2715 | 0.00544 |
