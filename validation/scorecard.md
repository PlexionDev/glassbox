# Model scorecard

Generated 2026-10-18T12:54:37 by `make scorecard`. State runs: 42 19a32886c102, 33 97f48db70537. Targets are aims, not promises (docs/TUNING-PROGRAM.md §2); every metric is listed, measured or not.

| Area | Metric | Target | Value | Status | Source |
|---|---|---|---|---|---|
| Range honesty | Eligible lots: held-out counties inside their 80% range (production's state-pooled ranges, E-119) | 70–90% | 0.793 | meets | validation/eligible_lots_validation.json |
| Range honesty | Lot room: held-out counties inside their 80% range | 70–90% | 0.774 | meets | validation/eligible_lots_validation.json |
| Range honesty | Releases, owners 65–74 → 75–84: held-out counties inside the 80% range production draws (FL, OH, MN, AZ, leave-one-state-out; in the production fit since E-145; fresh-state test VT, NE, OK, NM in validation/experiments/e145) | 70–90% | 0.786 | meets | validation/release_validation_states.json |
| Range honesty | Releases, owners 75+ → 85+: held-out counties inside the 80% range production draws (FL, OH, MN, AZ, leave-one-state-out; in the production fit since E-145; fresh-state test VT, NE, OK, NM in validation/experiments/e145) | 70–90% | 0.883 | meets | validation/release_validation_states.json |
| Range honesty | Baseline: actual five-year county permits inside the 80% range (production ranges fitted without the scored origin or any overlapping one; origins 2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019) | 70–90% | 0.727 | meets | validation/baseline_benchmarks.json |
| Range honesty | ADU uptake: held-out counties inside the 80% range | 70–90% | — | not yet measured | Stage A item 1 (uptake ranges per county) |
| Bias | Eligible lots: median signed log error by county type | within ±10% every type | 0.057 | meets | validation/eligible_lots_validation.json |
| Bias | ADU uptake (California, hide-one-county): median signed log error by county type | within ±10% every type | 0.268 | misses | validation/sigma_calibration.json |
| Bias | Baseline: median signed log error by county type (back-test; + = model too low) | within ±10% every type | 0.315 | misses | validation/baseline_benchmarks.json |
| Component accuracy | Baseline vs simple benchmarks: mean absolute log error, five-year county totals (back-test, SE clustered by state) | beats or ties every benchmark (else say so) | beats avg5, ties last3, beats last1, beats drift, beats trend10 | meets | validation/baseline_benchmarks.json |
| Component accuracy | Baseline vs simple benchmarks: 80% interval score, five-year county totals (back-test, SE clustered by state) | beats or ties every benchmark (else say so) | ties avg5, beats last3, beats last1, beats drift, beats trend10 | meets | validation/baseline_benchmarks.json |
| Component accuracy | Eligible lots: typical (median absolute) hide-one-county error | ≤ 6% | 0.049 | meets | validation/eligible_lots_validation.json |
| Component accuracy | Lot room: typical hide-one-county error (share points) | report with worst cases | 0.023 | reported | validation/eligible_lots_validation.json |
| Component accuracy | Zoning share (borrowed from siblings): typical hide-one-state error (share points) | report with worst cases | 0.239 | reported | validation/zoning_validation.json |
| Component accuracy | Fees: typical hide-one-county error of the pooled fee prior, PA and TX tuning rows (USD per home; E-101) | report with worst cases | 3956 | reported | validation/fee_validation.json |
| ADU uptake | Typical miss factor, hide-one-county (California tuning counties) | ≤ 1.8× (from ~2.4×) | 1.67 | meets | validation/sigma_calibration.json |
| Retrocasts | Actual inside the 80% range (cases) | most cases; direction right in all | 5/6 | reported | validation/calibration_card.json |
| Placebos | Effect at fake dates / untreated places | near zero, inside noise | — | not yet measured | Stage C |
| Transfer | ADU out-of-state ratio (observed ÷ modeled, with each state's leave-one-state-out pooled factor (E-100)) within 0.5–2.0 | most cases, exceptions stated | 3/4 | meets | validation/adu_transfer.json; validation/experiments/e100/cv.json |
| Napkin checks | Headlines within arithmetic bounds and past reform ranges | 100% pass | 2/2 states | meets | outputs/run_<fips>.json |
| Internal consistency | Golden runs reproduce exactly (same seed = same result) | 100% pass | 10/10 | meets | validation/golden/status_<mode>.json |
| Internal consistency | Invariants and Σ counties = state (draw level) | 100% pass | see `make test` | reported | tests/model (economic invariants, aggregation tests) |
| Internal consistency | Σ districts = state | 100% pass | — | not yet measured | Phase 4 (district crosswalks) |
| Speed | Full state build, command line (production draws, sensitivity panel computed) | PA build < 2 min (Paul, D-064 amendment) | 50.2 | meets | outputs/profile/profile_<fips>.json (`make profile`) |
| Speed | Slider recompute | ≤ 300 ms (stretch ≤ 100 ms) | — | not yet measured | node cli/run.ts --live |
| Internal consistency | Stress tests: outputs move the right way and stay plausible (PA, NH) | 100% pass | 14/14 | meets | validation/stress_tests.md |
| All-states health | Every scenario × every state runs with no impossible values (live draws) | 51/51 | 51/51 | meets | validation/all_states_health.json (`make all-states`) |

Summary: 16 meets, 2 misses, 5 reported, 4 not yet measured.
