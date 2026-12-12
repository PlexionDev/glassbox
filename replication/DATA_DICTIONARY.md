# Data dictionary: glassbox_state_scenarios.csv

One row per state and scenario: 49 states and the District of Columbia (Montana's results are kept back for a later test of the model and are not included), each with current law and the five benchmark reforms. Pennsylvania has one more row, the fee cut applied to documented local fees. The file opens in any spreadsheet; it is plain UTF-8 with a header row, comma separated.

Every figure comes from the state's published model run and equals that run's committed quantile file (named in `figure_source`). The run can be rebuilt offline from the replication archive with the command in `rebuild_command`, and every quantile must come out identical.

## How to read a range

`p10` and `p90` are the low and high ends of the range: the result falls between them in four of every five of the model's simulated futures. `p50` is the middle of the simulated futures. These are counts of homes, not shares. The ranges come from the model's own simulations; how often such ranges held the real count in past back-tests is reported in the tool's track record, and it differs by level (county or state) and by the state of the economy.

## Columns

| Column | Type | Meaning |
|---|---|---|
| `state_fips` | text, 2 digits | Census state code (keep as text: leading zero) |
| `state_abbr` | text | Two-letter postal code |
| `state_name` | text | State name |
| `scenario_id` | text | `current_law`, `adu_benchmark`, `missing_middle_benchmark`, `parking_benchmark`, `tod_benchmark`, `fee_benchmark`, or (Pennsylvania only) `fee_companion_documented_fees` |
| `scenario_name` | text | The scenario in plain words |
| `measure` | text | For `current_law`: homes permitted over the five years under current law. For a reform: homes the reform adds over the five years, against current law on the same simulated futures |
| `p10` | whole number | Low end of the range (10th percentile of the simulated futures) |
| `p50` | whole number | Middle (50th percentile) |
| `p90` | whole number | High end of the range (90th percentile) |
| `status` | text | `figure`, or why the run gives no figure (empty `p10`, `p50`, `p90`): a state whose rail stations the transit data lists by street address only, without map coordinates, gets no transit figure (a gap in the data, not a finding of no effect) |
| `scenario_only` | yes or no | `yes` for missing middle, parking, transit and fees: shown as scenarios only, never as a headline result or in any ranking of effects |
| `label` | text | The plain label the tool shows before the number, word for word. ADU results are labelled likely high from the held-back ADU test; the four scenario-only results carry their own labels |
| `forecast_years` | text | The five calendar years the figures cover (permits authorized in those years) |
| `run_id` | text | The published run's ID; the tool names it beside every figure |
| `model_code_sha256` | text | First 16 hex digits of the SHA-256 of the model code that made the run |
| `rebuild_command` | text | The one command that rebuilds this state's figures offline from the archive and compares every quantile |
| `figure_source` | text | The committed file holding every quantile of the run (P5 to P95 statewide; P10, P50 and P90 for counties and legislative districts) |

## What the figures count

The outcome is housing units authorized by building permits for new construction (Census Building Permits Survey). Building permits are not completions; ADUs are not counted as their own type in that survey. Each reform's figure is a scenario of what the reform could add if every place adopted it as written, not a statement of what will happen. The model's assumptions, data, methods and limits are in the Model and Assumptions Overview; the scenario labels say how far each kind of result has been tested.

## Units and missing values

Counts are homes (housing units), rounded to whole numbers. An empty cell means the run gives no figure for that scenario; the `status` column says why. No value is imputed.
