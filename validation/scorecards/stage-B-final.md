> Snapshot from before E-054 (2026-10-16): any ADU benchmark figures below used a level fitted on all ADU types and are superseded (detached-only fit, about 0.53×).

# Model scorecard — stage-B-final

Generated 2026-10-16T11:30:20 by `make scorecard`. State runs: 42 2751e69ffcee, 33 ddf4f5cacd80. Targets are aims, not promises (docs/TUNING-PROGRAM.md §2); every metric is listed, measured or not.

| Area | Metric | Target | Value | Status | Source |
|---|---|---|---|---|---|
| Range honesty | Eligible lots: held-out counties inside their 80% range | 70–90% | 0.777 | meets | validation/eligible_lots_validation.json |
| Range honesty | Lot room: held-out counties inside their 80% range | 70–90% | 0.774 | meets | validation/eligible_lots_validation.json |
| Range honesty | Releases, owners 65–74 → 75–84: fresh-state counties inside the model range (FL, OH, MN, AZ) | 70–90% | 0.514 | misses | validation/release_validation_states.json |
| Range honesty | Releases, owners 75+ → 85+: fresh-state counties inside the model range (FL, OH, MN, AZ) | 70–90% | 0.996 | misses | validation/release_validation_states.json |
| Range honesty | Baseline: actual five-year county permits inside the 80% range (calibrated ranges, validation origins 2018–19) | 70–90% | 0.765 | meets | validation/baseline_backtest_calibrated.json |
| Range honesty | ADU uptake: held-out counties inside the 80% range | 70–90% | — | not yet measured | Stage A item 1 (uptake ranges per county) |
| Bias | Eligible lots: median signed log error by county type | within ±10% every type | 0.057 | meets | validation/eligible_lots_validation.json |
| Bias | ADU uptake (California, hide-one-county): median signed log error by county type | within ±10% every type | 0.268 | misses | validation/sigma_calibration.json |
| Bias | Baseline: median signed log error by county type (back-test; + = model too low) | within ±10% every type | 0.259 | misses | validation/baseline_backtest.json |
| Component accuracy | Baseline vs last-5-year average: mean absolute log error, five-year county totals (back-test) | model must beat it or say so | 0.549 vs 0.55 | reported | validation/baseline_backtest.json |
| Component accuracy | Eligible lots: typical (median absolute) hide-one-county error | ≤ 6% | 0.049 | meets | validation/eligible_lots_validation.json |
| Component accuracy | Lot room: typical hide-one-county error (share points) | report with worst cases | 0.023 | reported | validation/eligible_lots_validation.json |
| Component accuracy | Zoning share (borrowed from siblings): typical hide-one-state error (share points) | report with worst cases | 0.239 | reported | validation/zoning_validation.json |
| Component accuracy | PA fees: typical hide-one-municipality error (USD per home) | report with worst cases | 1377 | reported | validation/fee_validation.json |
| ADU uptake | Typical miss factor, hide-one-county (California tuning counties) | ≤ 1.8× (from ~2.4×) | 1.67 | meets | validation/sigma_calibration.json |
| Retrocasts | Forecast vs actual reform effect, end to end | inside 80% range in most; direction right in all | — | not yet measured | Stage C (harness in progress, D-063) |
| Placebos | Effect at fake dates / untreated places | near zero, inside noise | — | not yet measured | Stage C |
| Transfer | ADU out-of-state ratio (observed ÷ modeled, with the 0.65 transfer factor) within 0.5–2.0 | most cases, exceptions stated | 3/4 | meets | validation/adu_transfer.json |
| Napkin checks | Headlines within arithmetic bounds and past reform ranges | 100% pass | 2/2 states | meets | outputs/run_<fips>.json |
| Internal consistency | Golden runs reproduce exactly (same seed = same result) | 100% pass | 10/10 | meets | validation/golden/status_<mode>.json |
| Internal consistency | Invariants and Σ counties = state (draw level) | 100% pass | see `make test` | reported | tests/model (economic invariants, aggregation tests) |
| Internal consistency | Σ districts = state | 100% pass | — | not yet measured | Phase 4 (district crosswalks) |
| Speed | Full state build, command line (production draws, sensitivity panel computed) | PA build < 2 min (Paul, D-064 amendment) | 29.7 | meets | outputs/profile/profile_<fips>.json (`make profile`) |
| Speed | Live state run (1,000 draws, cached sensitivity panel) | ≤ 5 s | 3.9 | meets | outputs/live/profile_<fips>.json (`node cli/run.ts --live`) |
| Speed | Slider recompute: one scenario after moving one assumption (live draws, caches warm) | ≤ 300 ms (stretch ≤ 100 ms) | 51 | meets | outputs/live/profile_<fips>.json |
| Internal consistency | Stress tests: outputs move the right way and stay plausible (PA, NH) | 100% pass | 14/14 | meets | validation/stress_tests.md |
| All-states health | Every scenario × every state runs with no impossible values (live draws) | 51/51 | 51/51 | meets | validation/all_states_health.json (`make all-states`) |

Summary: 14 meets, 4 misses, 5 reported, 4 not yet measured.
