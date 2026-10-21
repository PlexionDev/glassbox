# P4-VINTAGE-AUDIT.md: what each back-test origin could have known

**Status (2026-10-21, D-245): an audit and relabelling only.** The spec's rule (docs/MODEL-V2-SPEC.md §P4) is that a current file containing a 2008 row is not what was published in 2008. This audit dates every input that production or a scored test reads. It records each input's publication evidence. Each back-test origin and retrocast case is marked as either eligible for strict historical validation or carrying the label **"revised-history diagnostic"**. No registered verdict, score, output or golden changes. validation/eval_contract.json and the humming scorecard are not edited here (stageV/p0b is changing them); the changes they need are listed in §5.

**Files.**
- Register: `validation/vintage_register.json`, built by `uv run --frozen python tools/vintage_register.py`.
- Test: `tests/python/test_vintage_register.py` (in `make test`). It fails if the register is out of date, or if an input used at an origin lacks publication evidence while that origin is labelled strict. It also fails if a strict origin uses an input published after its information date, or if any parameter in assumptions/ or turbo/assumptions/ or any source in pipeline/sources.yaml is missing from the register.

**What was read.**
- pipeline/sources.yaml (version strings and access dates), every assumptions YAML and the retrocast overlays.
- The retrocast pre-registrations: each records which as-of tables are not real-time and which fits were used as is.
- The layer vintage file (P1 fix 6) and the T3 registration (origins).
- No data file values, no masked-state row, no sealed county-year, no locked set, and nothing from Raleigh or Grand Rapids. Nothing was downloaded.

## 1. Rules

- **Information date.** For back-test origin o it is (o + 1)-06-30, since o's annual county permits are released about May of o + 1. For a retrocast case it is the as-of date.
- **Input classes.** Each input falls into one of these classes:

| Class | Meaning | Strict at an origin when |
|---|---|---|
| real time | values as first published and never revised (Census BPS annual files, Treasury daily yields, SLOOS) | always (each year is used only after its release) |
| as-of vintage | the release public at each origin is used (as-of ACS, population estimates, CBSA delineations, data/t3_acs) | always |
| truncated current | today's file cut at the origin (QCEW, LAUS, PPI, FHFA HPI, HCD APR, city permit portals) | never: later revisions are inside |
| single release | one release (ACS 2020-2024, Gazetteer 2024, FHFA land v4.0, NRI v1.20 and others) | its release date (or the latest possible date) is on or before the information date |
| fitted | a fit or table built in this repository | its data window ended before the information date (data-window rule); legal maps: built by then |
| parameter | a value in an assumptions YAML or overlay | sourced, derived or rule with a URL: the latest year it cites; judgment, no dated source or no URL: the date the value was set here (`last_reviewed`) |
| setting | seed, draws, horizon | always (no information content) |

## 2. Counts

- **Registered:** 519 inputs: 60 time series (59 sources plus data/t3_acs), 434 parameters (including retrocast overlay versions), 16 fitted files and legal maps (5 of them the layer inputs), and 9 settings.
- **Used by the scored tests:** 396 inputs.
  - **Dated: 396.** By how they are dated:
    - 50 by an external publication date with a URL (a version string or a cited year);
    - 324 by the date the value was set in this repository (judgment values, values whose citation has no year, and cited values with no URL to check against);
    - 5 by the real-time rule and 3 by the as-of rule;
    - 5 truncated-current series;
    - 9 settings.
  - **Undated: 0.** Every value has at least the date it was set here.
  - **Original vintage unavailable: the 5 truncated-current series** (QCEW, LAUS, PPI, FHFA HPI, HCD APR). Their first-published values are not in the repository, so any origin that uses them can never be strict.
- **Origins and cases: 60, all relabelled; 0 strict.**

| Test (P0 contract id) | Origins or cases | Label | Non-parameter inputs that block strictness |
|---|---|---|---|
| backtest_loo (E-058 tables, D-143 cells, E-138 builder table) | 2010-2014, 2016, 2018, 2019 (8) | revised-history diagnostic | ACS 2020-2024 homes (density class and county type); Gazetteer 2024 land area; 2010 Gazetteer (released 2012) for 2010-2011; leave-one-origin-out calibration rows (later outcome windows) |
| backtest_rolling (G0 gating rows, humming criterion 1) | 2016, 2018, 2019 (3) | revised-history diagnostic | ACS 2020-2024; Gazetteer 2024. The calibration rows themselves are data-window safe |
| cycle_bias (E-108b, criterion 4) | 2005-2020 (16) | revised-history diagnostic | as backtest_loo |
| humming | inherits | revised-history diagnostic | criteria 1-4 read the three back-tests and the retrocasts |
| retrocasts (six tuning cases, calibration card) | CA ADU 2017, Minneapolis, New Hampshire, Portland, Houston, Austin (6) | revised-history diagnostic | QCEW, LAUS, PPI, HCD APR (truncated current); hazard, insurance and climate tables, rail stops, Gazetteer 2024 (static or stand-in); eligible-lot and zoning fits on today's parcels and layers; pooled fees (E-101). All already disclosed in each prereg.json (`as_of_not_real_time`, `fits_used_as_is`) |
| t3_e174 | 2012, 2014-2021, plus 4 retrocast arms (13) | revised-history diagnostic | owner rate, FHFA land v4.0, T1 premiums, pooled fees, builder split (P1 fix 6); FHFA HPI (truncated current); lot-room fit; zoning status |
| t3b_e178 | as t3_e174 (13) | revised-history diagnostic | as t3_e174 |
| e177 (district split, adopted) | the 2020-2024 window (1) | revised-history diagnostic | 2026 district plans (TIGER/BEF), 2020 blocks (released August 2021), ACS 2020-2024 density, Gazetteer 2024. The fit itself (windows 2010-2019) is data-window safe |

**Parameters** block every origin as well. The baseline settings (`trend_damping`, `shock_cap_log`, `range_independence`, `fit_window_years`, the anchor weights and others) were chosen in October 2026 on back-tests whose outcome windows run to 2024. Across the six retrocasts, 1,129 parameter-case pairs are dated by the repository and 10 by cited sources dated after the as-of date. Both counts include overlay values set in 2026. This is the "tuned through Stage B, partly on data after the cutoff" that each retrocast pre-registration already discloses.

## 3. Which past results carry the label "revised-history diagnostic"

The label changes no verdict:
- **Baseline back-test tables:** E-058 benchmark comparisons (validation/baseline_benchmarks.json), the builder-rule table (E-138), and the rolling-origin gating rows (G0, D-206).
- **Calibration and cycle bias:** the D-143 humming cells, and the cycle-bias figures (E-108b, validation/baseline_cycle_bias.json).
- **The humming scorecard:** criteria 1-4.
- **The six tuning retrocasts:** their scores and the calibration card's retrocast rows. All were already labelled "tuning" and "in-sample".
- **E-174 (T3) and E-178 (T3b):** both rejected; labelled by P1 fix 6 (validation/turbo/layer_vintage_labels.json).
- **E-177:** the adopted district split. Its held-out coverage was computed with today's district plans and the 2020-2024 ACS.

**Not labelled:**
- Production headline runs. These are forecasts from today, not back-tests, so they use current data by design.
- Experiments outside the P0 contract (for example E-137 and G1, which have their own as-of sources). They are not audited here; see §6.

## 4. What would make origins strict (for P4 follow-up experiments; none done here)

1. **Back-tests.**
   - Take density class and county type from the as-of ACS release (census_acs5_asof already exists for retrocasts), and land area from the 2010 Gazetteer.
   - Then the remaining blockers are the baseline settings. These can be made strict only by fixing them on windows that end before each origin (rolling settings), or by stating that they are tuned. That is a registered experiment under protocol v2.
2. **Retrocasts.** Real-time vintages of QCEW, LAUS, PPI and HCD APR, and historical hazard and insurance tables, are not in the repository and would need downloads, which were not made here.
3. **E-177.** District plans and blocks as of 2020 are not in the repository.
4. **Layer (P6).** Origin-dated owner rate, land and premiums are required before any P6 scoring under strict validation.

## 5. Changes needed in validation/eval_contract.json and the humming scorecard (to apply after stageV/p0b merges)

1. In `tests.<id>` of validation/eval_contract.json, for each of the 8 tests: add `"vintage": {"register": "validation/vintage_register.json", "label": "revised-history diagnostic"}`. The register keys are the contract's own test ids.
2. In `data_vintage` of backtest_loo, backtest_rolling and cycle_bias, add the ACS 2020-2024 and Gazetteer 2024 tables to the hashed inputs. They are read, but not listed there today.
3. Humming scorecard (validation/humming.json and docs/HUMMING.md): add to criteria 1-4 and their rows the line "revised-history diagnostic (P4, D-245): inputs published after the back-test origins". This is a label only; no number changes.
4. Calibration card (validation/calibration_card.json): add the same label to the retrocast rows.

## 6. Limits of this audit

- **Coarse publication dates.** Where a version string gives only a data period, the release is bounded between the day after the period ends and the access date. Every such bound lies after every origin here, so the labels do not depend on the exact date.
- **Coarse parameter dates.** A parameter's cited year is taken from its source and citation text (the latest year), which is coarse, and is used only when the citation gives a URL. A judgment value, or a cited value with no URL, is dated to the day it was set in this repository, even if it repeats an older figure. Both choices err toward relabelling.
- **Fits dated by their data window.** The builder rule (data through 2004) and the E-176 district fit (2010-2019) count as strict after their data windows, although their model forms were chosen in 2026 after the outcomes were seen.
- **Overstated parameter usage.** Parameter use per retrocast is the set run.ts loads (all top-level assumptions YAMLs, plus the lot-size lever for Houston). Some loaded parameters do not feed the scored quantity, so the parameter counts overstate use. No label depends on this, because the data tables already block every origin.
- **Not covered:** experiments outside the P0 contract (E-137 state-level tests, G1, the market-signals tests, the release back-test). They should be added to the register before any of them is cited as strict.
