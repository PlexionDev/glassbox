# Every reasonable way to run it

A careful analyst could have made some choices differently: how many years of history to fit, how the starting level is set, how far the ADU rate borrows from other places, which lots a bill reaches. This page runs those choices with the model exactly as it ships and shows where each published figure sits among the results. It is a side analysis: no published figure is taken from it.

The list of choices, each with its source or reason, was written down and committed before any of these runs (validation/spread/choices.json, SHA-256 `f935060b63f1d3ff`). No choice was dropped after a result was seen. Every run is listed in validation/spread/result.json with its command and run ID.

![Where each published figure sits](spread/spread.svg)

## Where each published figure sits

**HB 2186 (House ADU bill).** Label: likely high. Died at the end of the 2025 to 2026 session; analyzed as a proposal.

HB 2186: the published median, 7,501, is above about 11% of the 32 representative ways of running it (medians from 7,194 to 10,756). That is just inside the registered low edge (10%), not at it, but most reasonable ways of running it give a higher figure; the published figure is near the bottom of the spread.

The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed.

Moved one at a time, the choices that shift it most: County-to-county ADU variation centred on mean 1 or median 1: median 1 (+20%, median 9,027); Rowhouse and twin lots counted for HB 2186: on (+10%, median 8,286); Eligible-lot counts pooled with a between-state term: off (+3%, median 7,737).

Simulation alone (the same command with other random seeds) moves the median between 7,500 and 7,501.

**SB 1346 (Senate ADU bill).** Label: likely high. Died at the end of the 2025 to 2026 session; analyzed as a proposal.

SB 1346: the published median, 7,269, is above about 16% of the 16 representative ways of running it (medians from 7,080 to 9,717). That is just inside the registered low edge (10%), not at it, but most reasonable ways of running it give a higher figure; the published figure is near the bottom of the spread. 17 of the 42 planned runs could not run (every one has sb1346 big cities = included: the shipped command line refuses that setting); they are listed with their error in the result file and are not in the spread.

The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed.

Moved one at a time, the choices that shift it most: County-to-county ADU variation centred on mean 1 or median 1: median 1 (+20%, median 8,748); Eligible-lot counts pooled with a between-state term: off (+4%, median 7,530); SB 1346's half-the-house size limit applied: sb1346 (-3%, median 7,080).

Simulation alone (the same command with other random seeds) moves the median between 7,269 and 7,275.

**HB 2185 (missing middle).** Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower. Died at the end of the 2025 to 2026 session; analyzed as a proposal.

HB 2185: the published median, 4,381, is above about 54% of the 12 representative ways of running it (medians from 1,096 to 5,141). That is inside the spread, not at an edge.

Simulation alone (the same command with other random seeds) moves the median between 4,378 and 4,389.

**HB 2155 (parking minimums).** Label: no past reform to test against. Died at the end of the 2025 to 2026 session; analyzed as a proposal.

HB 2155: the published median, 1,923, is above about 50% of the 37 representative ways of running it (medians from 1,766 to 2,449). That is inside the spread, not at an edge.

Moved one at a time, the choices that shift it most: Years averaged to set each county's starting level: 5 (+27%, median 2,449); Years averaged to set each county's starting level: 1 (+2%, median 1,971); How each county's simulated futures are centred: mean on recent level (-2%, median 1,878).

Simulation alone (the same command with other random seeds) moves the median between 1,911 and 1,948.

**Pennsylvania, current law (the baseline).**

Pennsylvania's current-law baseline: the published median, 138,064, is above about 39% of the 37 representative ways of running it (medians from 131,745 to 151,967). That is inside the spread, not at an edge.

Moved one at a time, the choices that shift it most: Years averaged to set each county's starting level: 5 (+10%, median 151,673); Years averaged to set each county's starting level: 1 (+3%, median 142,143); How each county's simulated futures are centred: mean on recent level (-2%, median 135,484).

Simulation alone (the same command with other random seeds) moves the median between 137,820 and 138,160.

## Two ADU choices worth knowing

- **How county-to-county ADU variation is centred.** The form written down before results were seen centred it on median 1; the mean 1 form was adopted after the results were seen. Run with the registered median 1 form, HB 2186 comes out at a median of 9,027 (+20%) and SB 1346 at 8,748 (+20%). The published figures keep the adopted mean 1 form: model changes are stopped for the freeze.
- **Rowhouse and twin lots under HB 2186.** The bill reaches any lot with a residential building, and the model can count rowhouse and twin lots, but the published run counts single-family detached lots only. Counting them gives a median of 8,286 (+10%). Not adopted; shown here only.

## Every other state's current-law baseline

Each of the 49 other published state baselines was run 8 ways: the published command and a random sample from its full grid of choices. The published command reproduced every published figure exactly. The published baseline sits at an edge of its spread in 16 states: AL (high), AZ (high), CA (high), FL (high), GA (high), HI (high), ID (high), KY (high), MN (high), NC (high), NM (high), NV (high), NY (high), TN (high), VA (high), WV (high). A high edge means most other reasonable ways of running it give less.

The direction is one-sided: in 16 of 49 states no other way of running it gave a higher median, and 78% of all 343 other runs give a lower median than the published one (typically 3% lower). The published state baselines therefore sit at the high end of what reasonable choices give. The choices that pull them down most: Years averaged to set each county's starting level: 5 (typically 6% lower); How independently counties' ranges move: together (typically 5% lower). Each state has only eight runs, so its own position is coarse; the pattern across states is the firmer finding.

## Choices the command line cannot reach

Two choices cannot be set without changing the shipped model, so they are not in the grid. The published Pennsylvania run's own panel moves them one at a time (1,000 draws), and those figures are quoted here as published:

- Pennsylvania baseline, trend persistence φ = 0: median 137,584.
- Pennsylvania baseline, trend persistence φ = 1: median 188,668.
- Pennsylvania baseline, as configured (the same panel's production figure): median 137,584.

## The choices

| Choice | Options (published first) | Source or reason |
| --- | --- | --- |
| Years of permit history used to fit each county | 15, 10, 20 | CLAUDE.md section 4.2 sets 10 to 20 years of permit history; assumptions/baseline.yaml fit_window_years says sensitivity at 10 and 20 years is planned; the Sobol panel's structural set is {10, 15, 20}. |
| Years averaged to set each county's starting level | 3, 1, 5 | assumptions/baseline.yaml start_level_years (judgment, no back-test): one year is the plain latest-year choice its rationale argues against; five years matches the last-five-year average the trend back-test found level with the baseline (trend_damping citation). |
| Largest one-year swing resampled from history | 0.8, 0.6, none | assumptions/baseline.yaml shock_cap_log says sensitivity at 0.6 and uncapped is planned; the run's own panel and the Sobol panel use {0.6, 0.8, none (50)}. |
| How each county's simulated futures are centred | median_on_recent_level, mean_on_recent_level | assumptions/baseline.yaml anchor_weight: 1 since the centring back-test; 0, mean-centred, was production before it. |
| How independently counties' ranges move | independent, together | assumptions/baseline.yaml range_independence: both settings were tried on the back-test; tied together gave statewide ranges that were too wide. An uncertainty setting at the other end of its documented range. |
| Uncertainty around how long a shock lasts | 0.2, 0, 0.4 | assumptions/baseline.yaml mean_reversion_halfwidth (judgment, no stated range): 0 is the code's own no-uncertainty branch (the estimate taken as exact); 0.4 is twice the judgment. |
| Laws already passed counted inside current law | ledger, trend_only | cli/run.ts --baseline-laws (model version 6, ): 'none' is the trend alone, production before version 6. |
| Rowhouse and twin lots counted for HB 2186 | off, on | bills/definitions/hb2186.json coverage gap and docs/MODEL_AND_ASSUMPTIONS.md item 38: the bill reaches any lot with a residential building; model version 6 added rowhouse and twin lots, and the version 6 mapping of the bill takes them, but the published run counts single-family detached lots only. |
| HB 2186's half-the-house size limit applied | none, hb2186 | bills/README.md and : the bill lets a municipality tie the ADU's size to the house (half the house or 850 sq ft); the version 6 mapping applies it, the published run does not. |
| SB 1346's half-the-house size limit applied | none, sb1346 | bills/README.md and : half the house or 1,250 sq ft; the version 6 mapping applies it, the published run does not. |
| Philadelphia and Pittsburgh under SB 1346 | excluded, included | CLAUDE.md section 5 and bills/definitions/sb1346.json: the Municipalities Planning Code's section 107 does not name first- or second-class cities, so they are treated as excluded; whether 'home rule municipality' brings them in is a question for counsel. Both readings are reasonable until counsel answers. |
| County-to-county ADU variation centred on mean 1 or median 1 | mean_1, median_1 | assumptions/scenarios.yaml adu_place_noise_mean_one: median 1 was the registered form; mean 1 was adopted after results were seen, so the registered form is a reasonable alternative. |
| Size of county-to-county ADU variation | 0.61, 0.41, 0.74 | assumptions/scenarios.yaml adu_place_noise_sd: fitted 0.61 with a 90% county bootstrap of 0.41 to 0.74. An uncertainty setting within its documented range. |
| How much of the ADU transfer factor's spread a county type shares across states | 0.5, 0.25, 0.75 | assumptions/scenarios.yaml adu_transfer_type_share: 0.5 is the neutral split fixed in the pre-registration, which also reports 0.25 and 0.75. This is the comparison set the ADU rate pools over (shared by county type across states, or own to the state). |
| Eligible-lot counts pooled with a between-state term | on, off | assumptions/eligibility.yaml eligible_lot_state_pooling: adopted as a logged deviation; off is the pooled hide-one-county errors used before. Which comparison set the lot counts borrow from. |
| Missing-middle building rate borrowed from Portland | portland_2, retuned_0.5 | and pipeline/e074_rerun.py: the held re-tuned rate (triangular 0.25, 0.5, 1) already shown on screen as the alternative estimate, run with the same option that pipeline uses. |
| Zoning districts denser than their municipality under HB 2185 | 0, 0.25, 0.5 | bills/definitions/hb2185.json: the run reads the reach by whole municipality, so a denser zoning district is not seen and the run reads low there; the bill's own note shows a sensitivity of up to half of the excluded lots (the option allows 0 to 0.5). |

Not run, with the reason, before any run:

- Trend persistence (phi 0.5 or 1): The shipped command line cannot set it: trend_damping is read from the file, not through the --set pin, and changing the model or its files is out of bounds here. The published Pennsylvania run's own sensitivity panel computes phi = 1 one at a time (1,000 draws); the result file quotes that figure beside the spread, marked as not part of the grid. The back-test chose phi = 0 (assumptions/baseline.yaml).
- Shape of sigma's draws (triangle or the lognormal alternative): Not settable from the command line. The published panel shows it one at a time for the detached ADU, parking and fee scenarios; quoted beside the spread where the published extract carries it.
- The widened bust-year range layer: Paul's ruling of 2026-12-10: the script that fitted its scales opened the sealed county-year list, so it is not used anywhere.
- The alternative county range layer kept as a diagnostic: It changes county range widths only, never a median or a statewide figure (assumptions/baseline.yaml range_model_d336).
- Median centring flag: An earlier route to the same correction as the centring choice above, which superseded it; running both would count one choice twice.
- Economy (expansion or downturn): A user setting shown on screen beside every result, not an analyst's choice for the published typical-economy figure.
- Parking cost draw shape before the fix of 2026-12-10: A distribution shape, not settable from the command line, and Paul ruled the earlier shape a mismatch to fix, so it is not a reasonable alternative.
- Census-basis count for missing middle: Computed on an earlier model version and not runnable from the current command line; it stays shown on screen as it is.

## How to check it

- `uv run --frozen python -m tools.spread plan` lists every run from the registered file; `run` makes them (resumable), `collect` writes the result file and `page` this page.
- In each headline, the run with every choice at its published setting must reproduce the published P10, P50 and P90 exactly; the result file records whether it does.
- The position rule (percentile among the published command and the random sample; an edge below 10% or above 90%) is in the registered file.
