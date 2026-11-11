# VALIDATION-PROTOCOL-V2.md: how experiments registered from now on are judged

**Status (2026-10-21, D-260): in force. Version 2.4 (2026-11-10, D-389)** adds a one-period cross-section design with states as the independent clusters (section 6a), recorded before any outcome value of the tests that use it (E-193) was read. **Version 2.3 (2026-10-26, D-303)** applies the D-294 back-test rule to the seven remaining held-out candidates, labels all seven `seen` and sets the eligible held-out count to 0 (§11). **Version 2.2 (2026-10-25, D-297)** adds the eligible-lot count-accuracy components (§11). **Version 2.1 (2026-10-25, D-294)** empties the masked-state list, seals the Raleigh and Grand Rapids case counties for development and testing, adds the `seen` episode status, and checks each registration against the version it cites (§11). This is P7 of docs/MODEL-V2-SPEC.md, written in full before any P5 or P6 score (D-259). Paul approved its thresholds in D-243. It applies to every experiment registered after D-243, from E-179 on.

**What stays the same.**
- Nothing here reinterprets a past experiment.
- T3, T3b, E-074, E-177 and every earlier verdict stand under D-211 or D-191.
- No production number, golden or verdict changes.
- The one change to a past record is a label (§2.2).

**Files.**
- `validation/protocol_v2.json`: the machine-readable rules. Every registration references it by path, version and SHA-256.
- `pipeline/protocol_v2.py`: the shared helpers, in four groups:
  - scoring;
  - dependence-aware uncertainty;
  - verdicts;
  - the evidence-adequacy check and the registration check.
- `tests/python/test_protocol_v2.py` (in `make test`): known-answer tests, plus a scan of the repository. The scan fails if any registration made from now on does not pass the check.
- `pipeline/experiments.py prereg` refuses to open an experiment without `--registration <file>` that passes the check. The same applies to `add` with role validation or test.

Commands:
```
uv run --frozen python -m pipeline.protocol_v2 adequacy <draft.json> --write   # before registering: is a PASS possible?
uv run --frozen python -m pipeline.protocol_v2 check <registration.json>
uv run --frozen python -m pipeline.protocol_v2 scan                            # every registration in the repository
```

## 1. Results and the two standards

- **Results.** Each test ends PASS, FAIL or INSUFFICIENT EVIDENCE. A test with several required parts combines them:
  - FAIL if any part fails;
  - otherwise INSUFFICIENT EVIDENCE if any part lacks evidence;
  - otherwise PASS.
- **Both standards on the scorecard (D-243).** Every v2 result carries the D-211 reading beside it (`scorecard_entry`):
  - D-211: the fixed practical margin plus the 2-SE guard on the candidate's own paired change, state-clustered; band 70-90% for coverage;
  - protocol v2: the confidence-bound rule and the 75-85% target.
- Each standard is labelled. Only the v2 result decides an experiment registered under v2.

## 2. Labels

### 2.1 The three labels

Every registration declares one label:

| Label | Meaning | May claim |
|---|---|---|
| **historical forecast** | Only information available at the issue date (origin or as-of date) | Forecast accuracy |
| **conditional hindcast** | One or more realized paths after the issue date are supplied (for example actual Treasury yields); each is listed in `supplied_paths` | What the forecast would have been given those paths; never accuracy at forecasting them |
| **pure sensitivity test** | A what-if with no scored comparison to outcomes | Numbers only: no scoreboard result, no adoption verdict (gate `report_only`) |

Rules that go with the labels:
- **Vintage label.** Each result also carries the P4 vintage label (docs/P4-VINTAGE-AUDIT.md):
  - **strict** only if every input at every origin was published by its information date;
  - otherwise **revised-history diagnostic**.
  - Today no origin in the repository is strict, so every v2 result will carry the revised-history label until P4's follow-ups land.
- **Pairing.** A candidate and its benchmark are scored under the same label and the same supplied paths.

### 2.2 The earlier 2021→2023 rate test is relabelled a conditional hindcast

- **The test.** T3 (E-174) and T3b (E-178) each ran a "rate check": the state change in 1-4 unit permits from 2021 to 2023.
- **Why it is a conditional hindcast.** From a 2019 origin, the layer was given the realized Treasury yields through 2023.
- **What changed.** Both records in validation/experiments.json gain a `test_labels` field (`rate_check: conditional_hindcast`, D-260).
- **What did not change.** This is a label only:
  - both verdicts stay "reject";
  - no number, result file or registration changed;
  - docs/EXPERIMENTS.md renders the same.

## 3. Scoreboard A: observed permitting

**Outcome.** Census BPS units authorized, by building type (1, 2, 3-4, 5+ units) and in total, for counties and states. Each is scored as a five-year total over origin+1..origin+5 and as each horizon year. The scale is log(units + 1).

**Subsets (pre-specified):**
- all years;
- building type: the all-years rows by building type (the building-mix no-harm test);
- reform: the rows of held-out reform episodes (§5); this is the primary response comparison;
- rate shock: origins with a rate-shock year in their first two outcome years;
- cost shock: the same, for cost-shock years.

**Shock years, fixed now from the input series (not from permits):**
- **Rate shock:** 1994, 2022 and 2023. Rule: the annual mean 10-year Treasury yield rose 1.0 point or more on the year before.
- **Cost shock:** 2021 and 2022. Rule: the BLS PPI for residential construction inputs rose 10% or more.
  - The repository's PPI starts in 2015, so cost shocks before 2016 cannot be identified. The cost-shock subset is 2016 on.

**Groups.**
- Every building type.
- Every county class: rural, suburban, urban, using the production thresholds of 75 and 750 homes per square mile.

**Metrics.**
- **Weighted interval score** (Bracher et al. 2021) over the median and the 50% and 80% ranges, with its decomposition, which adds up to the score:
  - width;
  - under-penalty (actual above the range: forecast too low);
  - over-penalty (actual below: forecast too high).
- Median log error (+ means the forecast is too low).
- Share below P10 and share above P90.
- 80% coverage.
- Zeros: the count and share of actual zeros, coverage among them, and the share of rows whose median is 0.
- The contract's 80% interval score is reported beside, for the D-211 reading.

**What the repository can supply today.**

| Need | Available | Where |
|---|---|---|
| Outcomes by building type | yes, 1990-2025 | data/processed/permits_county_annual.parquet (2000-2025) and the as-of early file (1990-1999): origins 1990-2020 have five observed outcome years |
| Saved forecasts | yes, for past tests | data/eval: back-tests (origins 2005-2020 in cycle_bias; 2010-2014, 2016, 2018, 2019 in backtest_loo; all types in total), T3/T3b by building type (origins 2012, 2014-2021) |
| County class | yes | ACS homes and Gazetteer land area (as-of homes for strict tests) |
| Rate-shock subset | yes | Treasury 1990-2025 |
| Cost-shock subset | 2016 on only | PPI 2015-2026 |
| Reform subset | **not yet** | No frozen episode register. The repository's catalog (protocol_v2.json `reform_episode_catalog`, from the E-107 reform list and the fresh-case file) yields 5 clean held-out candidates (Hawaii 2015, Buffalo 2017, Vermont 2020, Utah 2021, Bloomington 2021) and 2 qualified ones (Oregon 2018 without Multnomah; Connecticut 2021, which needs a planning-region bridge) |

## 4. Scoreboard B: additional permits caused by reforms

**Compare.** For each held-out reform episode, the model's effect (scenario minus current law, paired draws) is set against an independent estimate of the same effect: same units, same building types, same post years. Two kinds of estimate count:
- group-time difference-in-differences (Callaway and Sant'Anna 2021) with never-treated or not-yet-treated donors;
  (note added under D-362, not an amendment: the repository's existing effect checks, for the tuning and fresh cases, compute a single-unit mean-change difference-in-differences against equal-weighted donors, not this estimator; a Scoreboard B episode with several treated places needs the group-time form built first);
- synthetic control.

**Measurement model.**
- Each estimate is modelled as true effect + identification bias + sampling error:
  - **sampling error** ~ Normal(0, se²);
  - **identification bias** ~ Uniform(−M·δ, +M·δ), where δ is the largest absolute pre-reform placebo effect and M is the trend-violation multiple (relative magnitudes, Rambachan and Roth 2023).
- The model is scored on the estimate through the distribution model draw + bias draw + error draw (`score_b_episode`).
- Metrics: interval score with its decomposition, error, and whether the estimate falls inside the 80% range.
- Episodes have equal weights.

**Sensitivity to counterfactual-trend violations.**
- Scored at M = 0, 0.5, 1 and 2.
- The result at M = 1 is scoreboard B's result.
- If M = 0.5 or M = 2 gives a different result, scoreboard B is INSUFFICIENT EVIDENCE.
- M = 0 (exact parallel trends) is reported only.

**Which estimates are eligible:**
- held-out episodes only, never a tuning case;
- at least 3 pre-reform years, or 5 for synthetic control;
- at least 9 placebo or donor units;
- synthetic control converged, with pre-period RMSPE of 0.10 or less;
- a synthetic control and a DiD on the same donors count as one estimate;
- the D-084 label is shown beside each estimate; it does not drop the estimate.

**What the repository can supply today: none.**
- The only independent effect estimates are E-107 and the Stage C estimates (synthetic control and one-cohort DiD), for the six tuning retrocasts. All six:
  - are tuning cases;
  - are labelled "inconclusive — no attribution";
  - share donors between the two estimators.
- No group-time DiD over held-out episodes exists.
- Raleigh and Grand Rapids are sealed.
- **So scoreboard B is INSUFFICIENT EVIDENCE until held-out estimates are built.** The estimator code exists (pipeline/effect_estimation.py), but only for one cohort.

## 5. Holdout rules

- **Whole reform episodes.** Every affected place or county, every building type and every post year of an episode is held out together. None of its post-reform rows is used in development.
- **States and markets.**
  - A statewide reform holds out its whole state.
  - A city or county reform holds out its county, or its CBSA where the registration says the market is metropolitan.
  - Donors and fits for an episode never read held-out rows.
- **Development episodes stay development data.** An episode used to fit, tune or choose anything can never be held out. The six tuning retrocasts are in this group, and so are Austin's 2015 ADU changes, which lie in that case's development data.
- **Post years.**
  - At least 3 observed post years, starting the year after the effective year.
  - A repealed law's episode is cut at the repeal year.
- **Equal episode weights** in the primary response comparison.

## 6. Dependence-aware uncertainty and the minimum counts

**Block resampling by origin.**
- Moving blocks of at least 5 consecutive origins, circular, carrying every row at those origins so cross-section dependence is kept.
- Reform episodes are resampled in two stages: 5-year calendar blocks of reform year, then episodes within each drawn block.
- 2,000 draws, with the seed declared in the registration.

**Paired loss differences.** Candidate and benchmark are compared row by row on the same rows.

**Leave-one-macro-episode-out.**
- For each macro episode the outcome windows touch, drop every row whose window overlaps it, then recompute.
- The macro calendar is fixed now from NBER business-cycle dates and the Treasury path, not fitted to permits:
  - 1990-1991, 1992-2000, 2001, 2002-2005;
  - 2006-2011, 2012-2019, 2020-2021, 2022 on.

**Confidence.** One-sided 95%: an upper bound on deterioration, a lower bound on gain.

**Independent periods.** The number of origins that can be chosen with every pair at least max(5, horizon) years apart.

**Minimum counts (below these the result is INSUFFICIENT EVIDENCE):**

| Evidence | Minimum |
|---|---|
| Time series (no-harm tests, all-years and shock subsets) | **4 independent periods**, 3 macro episodes covered, 10 states, 200 rows; every touched macro episode must leave some rows when left out |
| Reform-episode comparison (primary response) | **8 held-out episodes**, 5 states, 2 five-year origin blocks, 2 macro episodes covered |
| Calibration group ("adequately supported") | **100 scored rows, 10 clusters** (states, or episodes), 3 independent periods |
| Scoreboard B | **6 episodes** with eligible estimates, 4 states |

Why these numbers. They were fixed from sampling arguments before any v2 score, never from outcomes:
- At 80% coverage, the binomial standard error is about 4 points at 100 independent rows. So a 75-85% band cannot be judged from fewer rows, and the rows must be spread over at least 10 clusters.
- Cluster bootstraps and cluster standard errors are unreliable below about 8-10 clusters.
- A block bootstrap needs at least 4 non-overlapping periods to say anything about dependence over time.

## 6a. One-period cross-section with state clusters (version 2.4, D-389)

Some tests have only one outcome period: one origin, horizon 1, with places or counties as rows. They cannot meet the 4 independent periods of section 6, so under version 2.3 they could only report INSUFFICIENT EVIDENCE. Version 2.4 gives them their own rule, written before any value of such a test is read (the coordinator's ruling as lead developer, D-389).

- **Design.** The registration sets `test_set.design` to `cross_section_state_clusters` and the gate to `cross_section`. It has one origin and horizon 1.
- **Independence.** Rows in one state form one cluster, and states are taken as independent. Uncertainty comes from a state-cluster bootstrap: states are drawn with replacement and carry every row they hold, 2,000 draws, one-sided 95% bounds.
- **Minimum counts.** Each tranche needs at least 10 states and 200 rows. Each gating group needs at least 100 rows in at least 10 states. A group below that reports INSUFFICIENT EVIDENCE, and if it gates, the test cannot PASS.
- **One period.** The registration names the period's macro episode and cycle phase (guard G-A). Leave-one-macro-episode-out does not apply, and the result is stated as holding for that period only.
- **Tranches.** The eligible states may be split by a seeded hash of state FIPS, fixed before any value is read: u = int(sha256("<seed>|<state fips>")[:12], 16) / 16^12. Each tranche is listed with its states, rows and groups and is checked on its own. A later tranche is opened only under the registration's fail rule and is never pooled with an earlier one.
- **Components.** `cross_section_test.components` lists each component with its id, metric, whether it gates, and its rule. The combine rule of section 1 applies to the gating components.
- **Adequacy.** The check counts states and rows per tranche, and rows and clusters per gating group. It reads counts and state codes only. A PASS is possible only if every listed tranche meets every minimum.

## 7. Non-inferiority

**Rule.**
- **PASS** if the one-sided 95% upper bound on deterioration (block bootstrap of paired losses) is below the pre-declared margin.
- **FAIL** otherwise.
- **INSUFFICIENT EVIDENCE** below the minimum counts.

**How deterioration is measured** (each test names its `metric` and `level`):
- wis: relative, mean candidate ÷ mean benchmark − 1;
- bias: absolute, the candidate's |median log error| minus the benchmark's (log points);
- coverage: absolute, the candidate's distance of 80% coverage from 80% minus the benchmark's (percentage points).
- D-211's 2-SE guard is state-clustered: for wis, the clustered SE of per-row differences; for bias and coverage, the standard deviation of a state-cluster bootstrap of the statistic.
- A non-inferiority result is also INSUFFICIENT EVIDENCE whenever its rows span fewer than 4 independent periods.

**Margins.**
- Each non-inferiority test names a margin in the registration's `margins`, with its value and scale (relative for wis, absolute for bias and coverage).
- The cap follows from the test's metric and level; the registration cannot choose it. The D-211 practical margins are the caps:
  - interval scores 1% (county), 3% (state) and 5% (retrocasts);
  - bias 0.02;
  - coverage 2 points (county) and 3 points (state).
- A larger margin needs `justification` and `approved_by`.
- The D-211 reading (margin plus 2-SE guard) is computed beside.

## 8. Calibration target

- **Target.** 80% ranges cover 75-85% in every pre-specified group that is adequately supported (§6).
- **Groups below the minimum** report INSUFFICIENT EVIDENCE and do not count toward the gate.
- **Gate:**
  - **PASS** if the pooled test set and every supported group are inside the band;
  - **FAIL** if any supported group is outside it;
  - **INSUFFICIENT EVIDENCE** if the pooled set itself is not supported.
- There is no 50% target.

## 9. The response-layer adoption gate (P6 against P5, and any later response layer)

All six components must PASS:

1. **Primary gain.** The primary response score improves on P5 by 5% or more: 1 − candidate ÷ P5 ≥ 0.05. The primary response score is scoreboard A's weighted interval score on the held-out reform episodes, with equal episode weights.
2. **Gain above zero.** The one-sided 95% lower bound on the gain is above 0 (two-stage episode bootstrap), and the gain stays above 0 when each macro episode is left out.
3. **No harm to ordinary totals.** Non-inferiority on scoreboard A all-years totals. The check requires four tests: county WIS, state WIS, county bias and county coverage.
4. **No harm to building mix.** Non-inferiority on scoreboard A building-type rows (county WIS).
5. **Calibration** across the pre-specified groups: building type, county class and the reform subset.
6. **No place-specific exceptions.** `place_specific_exceptions` is an empty list (D-136).

Scoreboard B gates only when the registration lists it in `gating`. Otherwise it is reported.

## 10. Evidence-adequacy check (before registration)

**What it reads.** `adequacy` uses only counts, origins, the horizon, the last observed outcome year and the episode structure:
- ids, states, reform years, post years and status;
- row and cluster counts per group.

It never reads an outcome, a forecast or a score. A test (`test_adequacy_reads_structure_only`) confirms that adding outcome fields to a draft does not change the result.

**What it reports.**
- For each component the registration's gate requires, whether its minimum counts can be met. Each shock subset with a non-inferiority test is counted on its own origins, rows and states (`test_set.subsets`). Leave-one-macro-episode-out must be feasible, for origins and for episodes' post windows.
- `pass_possible` (true / false; null for report-only tests).

**How it is enforced.**
- The registration stores this result.
- The check recomputes it and fails the registration:
  - if the stored result differs from the recomputation;
  - if a PASS is impossible, because such a test could only end INSUFFICIENT EVIDENCE.
- This is the lesson of P2 item 7 (D-251): three in-sample city retrocasts with overlapping windows, which can never pass. A test reproduces that shape.

**What it says about today's test sets (counts only):**

| Test set | Independent periods (min 4) | Episodes (min 8) | A PASS possible? |
|---|---|---|---|
| cycle_bias origins 2005-2020, five-year | 4 | — | time-series part: yes |
| backtest_loo origins 2010-2014, 2016, 2018, 2019 | 2 | — | no |
| backtest_rolling origins 2016, 2018, 2019 | 1 | — | no |
| T3/T3b origins 2012, 2014-2021, three-year | 2 | — | no |
| The six tuning retrocasts | — | 0 eligible (all tuning) | no |
| P2 item 7 (three in-sample city retrocasts) | — | 0 eligible | no |
| By-type origins 1995-2020, five-year (data exist) | 6 | — | time-series part: yes |
| **A P5/P6 response comparison on today's catalog** | (origins 1995-2020: 6) | **0** under version 2.3 (D-303: all seven former candidates are `seen`; 7 in 7 states under 2.2) | **no: 0 of 8** |

**Consequence for P5 and P6.** Before either can be registered with a reachable PASS, the P5/P6 work needs a frozen episode register with at least 8 eligible held-out episodes. The register is built from legal dates and statute scope only, before any outcome is read. In practice it needs more than 8, since qualified episodes may drop out. The repository's catalog is not complete: it is the E-107 donor-exclusion list.

## 11. Sealing

- **Never used for development or for calibrating this protocol:**
  - sealed and locked data (validation/locked_test_set.json, validation/sealed_county_years.json);
  - Raleigh and Grand Rapids;
  - the Montana reserve cases and Spokane's sealed places;
  - the Raleigh case counties (Wake 37183, Durham 37063) and the Grand Rapids case county (Kent 26081), sealed for development and testing (version 2.1, D-294).
- **Masked states (version 2.1).** Version 2.0 also masked WA, NC, MI and MT (D-157). D-284 lifted that rule, and version 2.1 empties the list (D-294). The masked-state rule below still applies to any state listed there.
- **Episode audit (D-294).** The Seattle ADU 2019, WA HB 1110 2023 and Charlotte UDO 2023 episodes were masked, not sealed. Each was audited for development reads; all three are `seen` (outcomes read in development), so none can be held out.
- **The back-test rule applied to every candidate (version 2.3, D-303).** The D-294 rule: an episode is `seen` when its area has county rows in a fitted baseline back-test window (validation/baseline_backtest.json, five-year windows from origins 2010 to 2014, 2016, 2018 and 2019) that contain any of its post-reform years. The D-300 search found that the rule reaches the seven remaining candidates too, and Paul approved applying it (D-303). Checked from back-test origins and geography codes only, no value read:
  - hi_adu_2015: Hawaii's four counties at origins 2011 to 2014, 2016, 2018 and 2019; windows 2012-2016 to 2020-2024 contain post years 2016 to 2024.
  - buffalo_green_code_2017: Erie County 36029 at origins 2013, 2014, 2016, 2018 and 2019; windows 2014-2018 to 2020-2024 contain post years 2018 to 2024.
  - vt_act179_2020: Vermont's 14 counties at origins 2016, 2018 and 2019; post years 2021 to 2024 inside.
  - ut_hb82_2021: Utah's 29 counties at origins 2018 and 2019; post years 2022 to 2024 inside.
  - bloomington_plexes_2021: Monroe County 18105 at origins 2018 and 2019; post years 2022 to 2024 inside.
  - or_sb1051_2018: Oregon's counties other than Multnomah at origins 2014, 2016, 2018 and 2019; post years 2019 to 2024 inside.
  - ct_pa21_29_2021: Connecticut's nine planning-region codes at origins 2018 and 2019; post years 2022 to 2024 inside.
  All seven are `seen`. With the three of D-294, no catalog episode is eligible: `reform_episode_catalog.eligible_held_out.count` is 0, and the adequacy check reports the reform-episode minimum unmet (0 of 8). The D-300 search found no eighth episode (21 screened, none qualifies). So protocol v2 cannot reach a verdict on reform estimates from the historical record; the reform evidence is the two blind tests (E-182, E-183, D-281) and the freeze-3 disclosures.
- **The check enforces it.**
  - A development set naming a masked state, a sealed case, a sealed county or a catalog episode in a masked state fails.
  - A test set whose `state_fips` includes a masked state fails, unless it is a P9 blind test. A test set that scores the state of a sealed county must list that county in `test_set.excluded_counties`, unless it is a P9 blind test.
  - A held-out episode with status `seen` fails.
  - A holdout naming one fails unless the registration is a P9 blind test of the model freeze (`blind_test: "P9"`).
- **Versions.** Earlier versions are archived byte for byte in validation/protocol_archive/ (2.0: protocol_v2_2.0_b63de86a.json; 2.1: protocol_v2_2.1_3c854d15.json; 2.2: protocol_v2_2.2_a894f5ed.json). A registration is checked against the protocol version and SHA-256 it cites, so registrations made under 2.0, 2.1 or 2.2 (E-181, E-184, E-185) still verify unchanged.
- **Eligible-lot count accuracy (version 2.2, D-297).** `eligible_lot_test` in protocol_v2.json fixes the Part A components (docs/ACCURACY-PARTA-REGISTRATION.md §5): A1 blind hand-check precision (point at least 0.85, Wilson 95% lower bound at least 0.75, at least 30 lots), A2 miss rate (at most 0.05, upper bound at most 0.10), A3 proxy calibration (80% coverage in [0.65, 0.95], mean absolute error at most 0.08 share points, 0.10 for HOA, at least 10 counties) and A4 proxy against measured L8 (median absolute log ratio at most 0.15, the same coverage band, at least 10 counties), all gating; A5 observed construction and S1 judgment sensitivity are report-only. A registration that carries `eligible_lot_test` must list exactly these components with the protocol's gating flags and thresholds, and a `judgment_values` block with low, central and high for every judgment value; `eligible_lot_result` scores them with the combine rule in §1.
- **How the thresholds were set.** Every threshold here was set from sampling arguments and episode structure. None of those cases' values was read: no output, outcome or forecast of any masked state or sealed case was opened for this protocol.
- **The fresh-case pre-registrations are covered too.** `make prereg-fresh` writes validation/retrocasts/<case>/prereg.json, which is a new registration file. The scan checks it, so at freeze time those registrations must carry the v2 fields. They carry them in a `registration_v2` object, because the file's top-level `label` is D-083's "fresh"; the scan checks that object, and a file without it is checked whole (D-270). The fields come from validation/retrocasts/fresh_v2_fields.json, and `make prereg-fresh` refuses before any model run unless they pass.

## 12. Registration fields

The fields are listed in protocol_v2.json `registration_schema`. A short example (a response-layer registration; values illustrative):

```json
{
 "protocol": "validation/protocol_v2.json", "protocol_version": "2.1", "protocol_sha256": "<sha256 of protocol_v2.json>",
 "experiment": "E-1xx", "registered": "2026-11-01",
 "label": "conditional_hindcast", "supplied_paths": ["10-year Treasury annual means after each origin"],
 "vintage_label": "revised-history diagnostic",
 "gate": "response_layer", "scoreboards": ["A", "B"], "gating": ["A"], "candidate": "P6 narrow", "benchmark": "P5",
 "test_set": {"outcome": "BPS units by building type", "origins": [1995, 1996, "...", 2020], "horizon_years": 5,
              "last_outcome_year": 2025, "rows": 0, "state_fips": ["01", "04", "..."],
              "groups": {"1": {"rows": 0, "clusters": 0}, "rural": {"rows": 0, "clusters": 0}}},
 "holdout": {"unit": "reform_episode", "states": ["15", "50"],
             "episodes": [{"id": "hi_adu_2015", "states": ["15"], "reform_year": 2015, "post_years": [2016, 2017, 2018, 2019, 2020], "status": "candidate", "market": "state"}]},
 "margins": {"wis_county": {"value": 0.01, "scale": "relative"}, "wis_state": {"value": 0.03, "scale": "relative"},
             "bias": {"value": 0.02, "scale": "absolute"}, "cov_county": {"value": 2, "scale": "absolute"}},
 "noninferiority": [{"id": "totals_c", "metric": "wis", "subset": "all_years", "level": "county", "margin": "wis_county"},
                    {"id": "totals_s", "metric": "wis", "subset": "all_years", "level": "state", "margin": "wis_state"},
                    {"id": "bias", "metric": "bias", "subset": "all_years", "level": "county", "margin": "bias"},
                    {"id": "cov", "metric": "coverage", "subset": "all_years", "level": "county", "margin": "cov_county"},
                    {"id": "mix", "metric": "wis", "subset": "building_type", "level": "county", "margin": "wis_county"}],
 "seed": 0, "development": {"episodes": ["ca_adu_2017"], "states": []}, "place_specific_exceptions": [],
 "adequacy": "<written by `pipeline.protocol_v2 adequacy --write`>"
}
```

**What makes the check fail:**
- no reference to protocol_v2.json, or a wrong version or SHA-256;
- no label or vintage label;
- a conditional hindcast without supplied paths;
- a sensitivity test with a gate;
- no holdout, or a response-layer holdout that is not whole episodes;
- a tuning case held out;
- a sealed or masked case or state, or a sealed county, in development; a masked state in the test set; a sealed county's state scored without listing it in `excluded_counties`; a `seen` episode held out;
- a held-out episode whose reform year or status differs from the catalog, or whose post years are not after the reform year;
- a non-inferiority test without a declared margin, with the wrong scale, or with a margin above the cap its metric and level set, without approval;
- a response layer without the five no-harm tests, or with a place-specific exception;
- a stale adequacy result, or an adequacy result that says a PASS is impossible.

## 13. Limits

- **The episode catalog is not a register.** P5 and P6 must freeze their own episode lists before outcomes are read.
- **Calendar boundaries are judgment.** The macro calendar and the shock rules were fixed from general history and the input series. Other reasonable boundaries exist; they are fixed here so they cannot be chosen after a result is seen.
- **Earlier experiments are not rescored.** The "point estimate" v2 readings shown beside them (docs/HUMMING.md, make eval-recompute) remain readings, not v2 verdicts.
