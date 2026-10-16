# Stress tests (E-032)

8/14 pass.

| State | Stress | Baseline change | Pass | Failed checks |
|---|---|---|---|---|
| 42 | rates_2pct | +17.2% | no | tod_benchmark |
| 42 | rates_10pct | -29.3% | no | tod_benchmark |
| 42 | lumber_spike | -19.5% | yes | — |
| 42 | recession | +0.5% | no | baseline |
| 42 | recession_no_credit | +2.0% | yes | — |
| 42 | zero_fees | +0.0% | yes | — |
| 42 | job_boom | +0.0% | yes | — |
| 33 | rates_2pct | +17.7% | no | missing_middle_benchmark, tod_benchmark |
| 33 | rates_10pct | -30.8% | no | tod_benchmark |
| 33 | lumber_spike | -20.4% | yes | — |
| 33 | recession | +0.2% | no | baseline, adu_benchmark |
| 33 | recession_no_credit | +1.5% | yes | — |
| 33 | zero_fees | +0.0% | yes | — |
| 33 | job_boom | +0.0% | yes | — |
