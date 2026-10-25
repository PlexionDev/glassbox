<!-- glassbox-sources: {"card": "validation/calibration_card.json", "hum": "validation/humming.json", "sobol": "validation/sensitivity_sobol.json", "cycle": "validation/baseline_cycle_bias.json", "power": "validation/experiments/e108c/power.json", "hb2185": "docs/generated/runs/pa_hb2185.json", "hb2186": "docs/generated/runs/pa_hb2186.json", "levers": "docs/generated/runs/pa_levers.json", "rev1": "validation/revision1/sensitivity.json", "nh": "docs/generated/runs/nh.json", "run": "docs/generated/runs/pa.json", "sb1346": "docs/generated/runs/pa_sb1346.json", "e166": "validation/experiments/e166/headlines.json", "med": "validation/input_medians.json"} -->
<!-- Numbers in <span class="n"> anchors are checked against the run file they cite by the Rules Gate (R14, tools/brief_check.py); regenerate them, never type them. -->

# Glassbox: Model & Assumptions Overview

*An open, glass-box model of housing legislation. Every number traceable.*

**Status:** draft for the Model & Assumptions Overview deliverable (D-171), updated 2026-10-19. It follows the sections of the official template (docs/MODEL_AND_ASSUMPTIONS.md), with two added sections: Validation and Reproducibility. The long working document, docs/MODEL_AND_ASSUMPTIONS.md, holds the full detail. Each statement here names the record it rests on: a decision (D-), an experiment (E-), an assumption (file:id) or a committed file. Figures marked **[updates at freeze]** will be replaced by figures from the frozen model at the Model Freeze, which is set by criteria, not by a date (D-172). Model figures in the headline tables, the bill table, the manufactured-homes line, the single-stair lever and the baseline bias are anchors to the committed run files (docs/generated/runs/*.json) and to validation/baseline_cycle_bias.json, checked by the Rules Gate (R14), so they cannot drift from the runs.

**Who this is for:** legislators, legislative staff, state housing agencies and analysts. Plain-language summaries come first in each section; technical detail follows.

**How to read a number:** every result is an **80% range** (P10 to P90) with a middle estimate (P50). About 1 in 5 real outcomes should fall outside an 80% range if the model's structure is right; the ranges are parametric only, so more may fall outside (limit 53). Every result is **relative to current law**, over **five years, 2027–2031**, and counts **homes authorized by building permits**.

---

## At a glance

**What Glassbox does.** It estimates how many homes a state housing reform is likely to add over five years, compared with current law. It reports a range, never a lone number. It shows the calculation behind every result, lets the user see and change each assumption, and has been tested on past reforms. Pennsylvania is the showcase state (real pending bills) and New Hampshire the second demo state; the same method runs for any state on national data.

**What it does not do.** It does not estimate rents or prices as a measured effect, displacement, who lives in the new homes, or local budgets. More permits is not the same as more affordable homes. **Supply alone is not an affordability policy.**

**Headline results, five years 2027–2031, relative to current law** [updates at freeze]. Source: the committed run files behind the generated briefs (docs/generated/runs/pa.json and nh.json; run IDs below the table; `make briefs-runs` remakes them).

| Result | Pennsylvania: 80% range (middle) | New Hampshire: 80% range (middle) | Limits next to the number |
| --- | --- | --- | --- |
| No-reform baseline: homes permitted under current law | <span class="n" data-src="run" data-path="/baseline/five_year_total/p10" data-rule="int">120,694</span>–<span class="n" data-src="run" data-path="/baseline/five_year_total/p90" data-rule="int">169,533</span> (<span class="n" data-src="run" data-path="/baseline/five_year_total/p50" data-rule="int">138,620</span>) | <span class="n" data-src="nh" data-path="/baseline/five_year_total/p10" data-rule="int">21,278</span>–<span class="n" data-src="nh" data-path="/baseline/five_year_total/p90" data-rule="int">37,232</span> (<span class="n" data-src="nh" data-path="/baseline/five_year_total/p50" data-rule="int">26,678</span>) | Likely too low in an expansion: it ran about <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="pct_under_log">17%</span> under the actual for the median county in expansion-year back-tests, and neither under nor over the actual: about <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="pct_under_log">0%</span> over the full cycle (start years in the note below; limit 23) |
| ADU benchmark: added homes | <span class="n" data-src="run" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p10" data-rule="int">1,812</span>–<span class="n" data-src="run" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p90" data-rule="int">5,701</span> (<span class="n" data-src="run" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p50" data-rule="int">3,325</span>) | <span class="n" data-src="nh" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p10" data-rule="int">12</span>–<span class="n" data-src="nh" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p90" data-rule="int">41</span> (<span class="n" data-src="nh" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p50" data-rule="int">22</span>) | NH figure is the increment over its existing ADU law (RSA 674:71–73); ADU uptake is the least certain input |
| Missing-middle benchmark: added homes | <span class="n" data-src="run" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p10" data-rule="int">2,959</span>–<span class="n" data-src="run" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p90" data-rule="int">9,720</span> (<span class="n" data-src="run" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p50" data-rule="int">5,745</span>) | <span class="n" data-src="nh" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p10" data-rule="int">319</span>–<span class="n" data-src="nh" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p90" data-rule="int">1,360</span> (<span class="n" data-src="nh" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p50" data-rule="int">719</span>) | Ran high in city retrocasts (likely over); Census-basis sensitivity below the table (D-287) |
| Transit-oriented density benchmark: added homes | <span class="n" data-src="run" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p10" data-rule="int">4,126</span>–<span class="n" data-src="run" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p90" data-rule="int">20,532</span> (<span class="n" data-src="run" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p50" data-rule="int">11,427</span>) | <span class="n" data-src="nh" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p10" data-rule="int">19</span>–<span class="n" data-src="nh" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p90" data-rule="int">115</span> (<span class="n" data-src="nh" data-path="/scenarios/3/increment_vs_baseline/five_year_total/p50" data-rule="int">60</span>) | No back-test of its own; one literature benchmark only (low confidence) |
| Parking benchmark: added homes | <span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p10" data-rule="int">802</span>–<span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p90" data-rule="int">5,999</span> (<span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p50" data-rule="int">2,272</span>) | <span class="n" data-src="nh" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p10" data-rule="int">110</span>–<span class="n" data-src="nh" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p90" data-rule="int">859</span> (<span class="n" data-src="nh" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p50" data-rule="int">301</span>) | Likely understated, see note |
| Fee benchmark ($50,000 to $25,000 per home): added homes | <span class="n" data-src="run" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p10" data-rule="int">4,004</span>–<span class="n" data-src="run" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p90" data-rule="int">14,666</span> (<span class="n" data-src="run" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p50" data-rule="int">7,392</span>) | <span class="n" data-src="nh" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p10" data-rule="int">611</span>–<span class="n" data-src="nh" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p90" data-rule="int">2,421</span> (<span class="n" data-src="nh" data-path="/scenarios/4/increment_vs_baseline/five_year_total/p50" data-rule="int">1,167</span>) | Likely understated, see note |
| Fee companion (50% cut of documented or pooled local fees) | <span class="n" data-src="run" data-path="/scenarios/5/increment_vs_baseline/five_year_total/p10" data-rule="int">738</span>–<span class="n" data-src="run" data-path="/scenarios/5/increment_vs_baseline/five_year_total/p90" data-rule="int">3,579</span> (<span class="n" data-src="run" data-path="/scenarios/5/increment_vs_baseline/five_year_total/p50" data-rule="int">1,583</span>) | — | Fee levels rest on a small evidence base (limit 30) |

<!-- gen:overview_mm_sensitivity start -->
**Missing middle and <span class="k" data-lit="ref">HB 2185</span>.** Sensitivity (<span class="k" data-lit="ref">D-287</span>): blind tests show these estimates likely run high; a Census-basis uptake rate would put PA missing middle near <span class="n" data-src="rev1" data-path="/near/pa_missing_middle" data-rule="int">2,100</span> and <span class="k" data-lit="ref">HB 2185</span> near <span class="n" data-src="rev1" data-path="/near/pa_hb2185" data-rule="int">1,300</span> (New Hampshire missing middle near <span class="n" data-src="rev1" data-path="/near/nh_missing_middle" data-rule="int">270</span>), but that correction is untested on unseen cases and overcorrected on the cases checked (four of five now run low); the true effect likely lies between.
<!-- gen:overview_mm_sensitivity end -->

Run IDs: Pennsylvania <!-- gen:overview_run_id_pa start -->
<code><span class="n" data-src="run" data-path="/run_id" data-rule="str">4462fad1eea4</span></code>
<!-- gen:overview_run_id_pa end -->, New Hampshire <!-- gen:overview_run_id_nh start -->
<code><span class="n" data-src="nh" data-path="/run_id" data-rule="str">f4673bac3234</span></code>
<!-- gen:overview_run_id_nh end -->; the bill runs below add HB 2186 <!-- gen:overview_run_id_hb2186 start -->
<code><span class="n" data-src="hb2186" data-path="/run_id" data-rule="str">6407800d04a5</span></code>
<!-- gen:overview_run_id_hb2186 end -->, SB 1346 <!-- gen:overview_run_id_sb1346 start -->
<code><span class="n" data-src="sb1346" data-path="/run_id" data-rule="str">acb1185a4579</span></code>
<!-- gen:overview_run_id_sb1346 end --> and HB 2185 <!-- gen:overview_run_id_hb2185 start -->
<code><span class="n" data-src="hb2185" data-path="/run_id" data-rule="str">4013dd8ecc51</span></code>
<!-- gen:overview_run_id_hb2185 end -->. Since the first draft, E-136 (county property-tax rates and homeowners insurance brought forward to 2024 in the pencil test; D-176) lowered the ADU, missing-middle and transit-oriented results in both states; baselines, parking, fees and net homes did not move (D-176 records the before and after).

**Note on the parking and fee results.** These two increments are computed as a change applied to the no-reform baseline's homes, so they inherit its low bias: in back-tests over expansion years (start years <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/0" data-rule="exact">2010</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/4" data-rule="exact">2014</span>, <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/5" data-rule="exact">2016</span> and <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/6" data-rule="exact">2018</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/7" data-rule="exact">2019</span>, the <span class="k" data-lit="ref">E-058</span> back-test's) the median county's five-year total ran about <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="pct_under_log">17%</span> under the actual after the centring correction (<span class="k" data-lit="ref">E-117</span>); over the full housing cycle (start years <span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/15" data-rule="exact">2020</span>), which includes the <span class="n" data-src="cycle" data-path="/windows/bust/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/bust/start_years/4" data-rule="exact">2009</span> bust when it ran high, it ran neither under nor over the actual: about <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="pct_under_log">0%</span> (validation/baseline_cycle_bias.json, <span class="k" data-lit="ref">E-108b</span>). In an expansion like the 2010s they are likely understated by a similar share; the headline figures use the typical economy, today's baseline, so they are likely understated if the coming years resemble the expansion years (limit 23, D-150). The ADU, missing-middle and transit-oriented increments come from eligible lots and uptake, not from the baseline level, so the gap does not carry into them directly.

**Manufactured homes** are not counted in building permits. Every run reports them on a **separate line in net homes, "manufactured homes placed (not in permit counts)"**, and never mixes them into permit counts or "new permitted" homes: Pennsylvania about <span class="n" data-src="run" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p50" data-rule="int">7,496</span> placed over five years (80% range <span class="n" data-src="run" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p10" data-rule="int">6,417</span>–<span class="n" data-src="run" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p90" data-rule="int">8,882</span>), New Hampshire about <span class="n" data-src="nh" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p50" data-rule="int">1,324</span> (<span class="n" data-src="nh" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p10" data-rule="int">896</span>–<span class="n" data-src="nh" data-path="/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year/p90" data-rule="int">1,959</span>) (limit 28; E-088, D-124, E-090, D-125) [updates at freeze].

**The economy.** Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from historical periods); it does not forecast the housing cycle (E-134, D-169). Its baseline did not anticipate past turns in the cycle (see Validation), so the economy is a setting the user chooses: **typical** (the default, today's baseline), **expansion** or **downturn**, plus the 10-year Treasury shift and the drift of costs against values. Every result is labelled "under a … economy". Under downturn, the ADU, missing-middle and transit-oriented results include the recession stress path (E-043): **downturn is a stress assumption (E-043), not a fitted relationship** (E-135, D-173); expansion has no stress path (limit 37).

---

# 1. Purpose and Scope

**In plain terms.** Glassbox answers one question: *roughly how many more homes are likely to be permitted over five years if a reform passes, compared with current law, statewide and by county, and how sure can we be?* It also shows which assumptions drive each answer and what each bill leaves out.

**Users.** Legislative staff, state housing agencies and analysts who compare housing reforms before a vote or a rule change (docs/MODEL_AND_ASSUMPTIONS.md, "Intended Users").

**Geography.** County estimates summed to the state. District figures share county estimates out within each county by where homes were built in recent years, with a range from how far that rule missed before (E-181, D-269; districts D-081); the rule was tested on all permits given the actual county totals, not on the homes a reform adds, so district ranges for added homes are likely too narrow (limit 57); the district shortage balance still shares by population. The model runs for all 50 states and DC on national data (validation/scorecard.md, all-states health: every scenario runs in 51 of 51 with no impossible values). Pennsylvania and New Hampshire are the demo states (CLAUDE.md §2, D-047).

**Horizon and outcome.** Five years, 2027–2031 (D-019): the latest full permit year is 2025, and no pending Pennsylvania bill can take effect before 2027. The outcome is **net new housing units authorized by building permits** (Census Building Permits Survey), chosen because it is consistent nationally, published monthly with a long history, and the closest observable signal to a policy change (CLAUDE.md §4.1; D-061 for net homes). Permits are not completions: some permitted homes are built late or never.

**Scenarios covered.** The required baseline and **all five** benchmark scenarios of the challenge:

| Benchmark (challenge definition) | How Glassbox runs it |
| --- | --- |
| 1. ADUs: one per single-family parcel, detached or semi-detached, at least 600 sq ft, no added parking | One detached 600 sq ft ADU per single-family detached lot with room, no parking cost (assumptions/benchmarks.yaml) |
| 2. Missing middle: 2–6 homes on single-family parcels, up to 3 stories | Teardown and new 2–6 home building (central 4) on lots in single-family-only zones (assumptions/scenarios.yaml:mm_units_per_project) |
| 3. Transit-oriented density | Higher density within 0.5 mile of a major transit stop (0.25 and 0.75 shown), California's definition of a major stop (D-050, D-053) |
| 4. Parking requirement reduction | Minimums removed for buildings of 2+ homes; builders still provide 60–79% of the spaces once required (D-026) |
| 5. Development fee reduction | Fees cut 50%, from $50,000 to $25,000 per home, plus a companion on documented local fee levels (D-021, E-101) |

**State-specific scenarios.** Four Pennsylvania bills are encoded clause by clause from their printed text (bills/definitions/*.json; D-092, D-093): HB 2186 and SB 1346 (ADUs), HB 2185 (duplexes to quadplexes) and HB 2155 (parking minimums). SB 1346 is presented as **leaving out Philadelphia and Pittsburgh**, the reading the tool uses (D-204): the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel; the SB 1346 run removes both cities (`--exclude-places`, D-093). HB 2186 **covers Philadelphia and Pittsburgh (Title 53 reading)**: its definition of a municipality names every city and every home rule municipality (D-175).

**Out of scope.** Rents and prices as a measured effect; displacement; who lives in the added homes (income, tenure); neighborhood effects; local fiscal effects (fees forgone, tax revenue, infrastructure costs); moves between places; completions (docs/MODEL_AND_ASSUMPTIONS.md, "What this tool does not estimate").

---

# 2. Core Assumptions and Their Rationale

**In plain terms.** Every number the model uses is a named parameter in a YAML file under `assumptions/`, with a value, a range, units, a source and an **evidence label**. The labels are:

- **sourced**: taken directly from a published study or dataset;
- **derived**: estimated by Glassbox from public data, with the method recorded;
- **judgment**: a modelling choice where no usable published estimate was found, given a wide range and placed on the sensitivity panel;
- **rule**: set by the challenge or a statute;
- **setting**: a choice the user makes, such as economic conditions.

Policy levers carry an **evidence grade** (strong, moderate or limited) in the lever library (levers/*.yaml, D-103). For the key parameters, docs/EVIDENCE-BASE.md lists every credible published estimate found, how they combine, and where the Glassbox range sits (W1, D-106).

**Behavioural assumption.** Builders and owners build when a project pays: when its yield on cost meets a required return of the 10-year Treasury plus a risk premium. A reform changes what a project costs, what it is worth or where it is allowed, and so changes the share of projects that pay (D-021, D-025). Places differ only through their inputs; one mechanism runs everywhere (D-136).

**Key assumptions** (assumptions/*.yaml; ranges as min–max with the stated central value and, after it, the median of the draws, which is what every headline reflects (D-230; validation/input_medians.json); literature verdict from docs/EVIDENCE-BASE.md, "Summary").

| Assumption | Range (stated central; draw median) | Label | Rationale | Literature check |
| --- | --- | --- | --- | --- |
| Baseline holds each county's recent permit level (last 3 years) flat; no trend carry-over (baseline.yaml:trend_damping = 0) | fixed | derived (back-test) | Beat a 10-year trend and the last-5-year average in the back-test (D-068, E-034) | K11: persistence deviates, justified (D-106) |
| How much project returns vary within a county (scenarios.yaml:yield_dispersion) | 0.29–2.0 (0.57; draw median <span class="n" data-src="med" data-path="/parameters/197/draw_median" data-rule="sig2">0.89</span>) | derived | Fitted to California county ADU permits (validation/sigma_calibration.json) | K1: short-run elasticity consistent; long-run deviates, justified (D-106, D-113) |
| Share of projects that pay today (share_penciling_now) | 0.30–0.60 (0.45; draw median <span class="n" data-src="med" data-path="/parameters/206/draw_median" data-rule="sig2">0.45</span>) | judgment | No published estimate; on the sensitivity panel (D-021) | K1 |
| Small-builder risk premium over the 10-year Treasury (risk_premium_small_builder) | 3.0–4.0 points (3.5; draw median <span class="n" data-src="med" data-path="/parameters/193/draw_median" data-rule="pct" data-dp="1">3.5%</span>) | judgment | Informed by market reports, context only | K9: deviates (n 2), justified |
| California ADU rate, scaled to each place by how well ADUs pay there | 3.0–3.8 per 1,000 single-family detached homes a year (3.2) | derived | Largest observed statewide ADU reform (California HCD reports; D-020); California's own tuning counties now follow their 2022–23 permits (E-100, D-137) | — |
| ADU uptake outside California (adu_transfer_factor_outside_ca; pooled by state and county type, E-100) | 0.25–1.2 (0.65; draw median <span class="n" data-src="med" data-path="/parameters/187/draw_median" data-rule="sig2">0.69</span>) | derived | Oregon and New Hampshire evidence (D-137) | K4: deviates, justified (D-106) |
| ADU uptake vs home values (adu_uptake_home_value_elasticity) | 0.8–2.5 (1.2; draw median <span class="n" data-src="med" data-path="/parameters/186/draw_median" data-rule="sig2">1.4</span>) | derived | California county fit (E-011) | K5: deviates (n 1, different quantity), justified |
| ADU county-to-county variation (adu_place_noise_sd) | 0.61 | derived | E-065: **exploratory, not confirmatory** (form chosen after seeing results) | — |
| Middle-housing rate after Portland's 2021 reform (mm_portland_rate_per_1000) | 1–4 homes per 1,000 eligible lots a year (2; draw median <span class="n" data-src="med" data-path="/parameters/208/draw_median" data-rule="sig2">2.3</span>) | sourced | City of Portland (D-025) | K6: consistent |
| Homes per middle-housing project (mm_units_per_project) | 2–6 (4; draw median <span class="n" data-src="med" data-path="/parameters/210/draw_median" data-rule="sig2">4</span>) | judgment | Challenge definition and Portland | — |
| TOD added homes, share of station-area stock over five years (tod_five_year_share_of_stock) | 0–5% (3.3%; draw median <span class="n" data-src="med" data-path="/parameters/229/draw_median" data-rule="pct" data-dp="1">2.9%</span>) | derived | Auckland and later upzonings (D-050) | K10: consistent |
| TOD market factor: share of mid-rise projects that pay at the anchor (tod_anchor_pencil_share) | 0.35–0.65 (0.5; draw median <span class="n" data-src="med" data-path="/parameters/230/draw_median" data-rule="sig2">0.50</span>) | judgment | Montgomery Planning (2023); the decisive TOD assumption (D-053) | — |
| Parking spaces required today per home (parking_spaces_required_per_unit) | 1.0–2.0 (1.5; draw median <span class="n" data-src="med" data-path="/parameters/218/draw_median" data-rule="sig2">1.5</span>) | judgment | No statewide compilation of Pennsylvania minimums | K3: consistent |
| Share of required spaces builders stop building (parking_share_dropped) | 0.21–0.40 (0.30; draw median <span class="n" data-src="med" data-path="/parameters/220/draw_median" data-rule="exact">0.305</span>) | sourced | Buffalo and Seattle studies (D-026) | K3: consistent |
| Cost per parking space (parking_cost_per_space) | $5,000–52,000 ($10,000; draw median <span class="n" data-src="med" data-path="/parameters/219/draw_median" data-rule="sig2">21,000</span>) | derived | Portland and Seattle studies; maximum raised by E-073 | K2: deviates, central value justified |
| Fee benchmark level and cut (benchmarks.yaml) | $50,000 cut by 50% | rule | Challenge specification | — |
| Local fee levels for the companion (assumptions/fees_pooled.json) | pooled by county density class | derived | 34 fee rows from Pennsylvania and Texas (E-101, D-138) | — |
| County effective property-tax rate in the pencil test (rental and buyer sides) | ACS median taxes ÷ median value, pooled toward state × county density class (median weight on the county's own rate 0.93) | derived | Taxes differ several-fold between counties; a flat national rate misstated returns (E-136, D-176) | — |
| Homeowners insurance | Treasury FIO 2022 county premium × the state's 2022→2024 growth in owners' insurance (ACS 1-year PUMS; national ×1.30, PA and NH ×1.23) | derived | Replaces a judgment multiplier of 1.35 (E-136, D-176) | — |
| Homes released by older owners: county spread by age group (demographics-v2) | 65–74 spread 0.66; 75–84 and 85+ the 75+ cohort's own | derived | Each age group its own county spread, checked on fresh held-out states (E-145, D-187) | — |
| Demand floor: added homes in weak markets cut by at most about half (demand_absorption_floor) | 0.4–0.6 (0.5; draw median <span class="n" data-src="med" data-path="/parameters/228/draw_median" data-rule="sig2">0.50</span>) | judgment | No published estimate for this use (D-048) | K8: related quantity deviates, justified |
| Homes built anyway, ADUs (adu_substitution_share) | 4–5% | derived | California and Terner Center evidence | — |
| Homes built anyway, missing middle (mm_substitution_share) | 0–10% (5%; draw median <span class="n" data-src="med" data-path="/parameters/212/draw_median" data-rule="sig2">0.050</span>) | judgment | — | — |
| Economic conditions: 10-year Treasury shift; cost-versus-value drift (baseline.yaml) | 0 by default | setting | User choice; current Treasury from Federal Reserve H.15 | — |
| Simulated futures and seed (baseline.yaml:draws, seed) | 5,000 draws, seed 20261014 | setting | Same seed gives identical results | — |

Each parameter in assumptions/*.yaml that has a literature table carries an `evidence_table` pointer to it. Where a Glassbox range deviates from the literature, the deviation was either changed by a registered experiment (E-072 to E-075) or justified in D-106.

---

# 3. Data Sources and Cleaning Steps

**In plain terms.** Every input is public and needs no key, account or fee. Data are downloaded from the publisher when the model is built; only small extracts for offline tests are committed. Each download is recorded with its URL, size, SHA-256 checksum and fetch time (data/processed/provenance.json; Rules Gate R6/R7). Full provenance and licences: docs/DATA_PROVENANCE.md and pipeline/sources.yaml (57 registered sources for the model and its validation, plus the sentiment family's and the law corpus's own registries, below).

**Main sources** (docs/DATA_PROVENANCE.md, "Dataset Inventory"):

| What it supplies | Source | Licence or terms |
| --- | --- | --- |
| Homes permitted by county, 2000–2025 (the outcome and the baseline); 1990s county files for the back-test | U.S. Census Bureau, Building Permits Survey | Public domain |
| Homes, values, rents, tenure, vacancy, income | Census American Community Survey 2020–2024 5-year | Public domain |
| Home prices; residential land prices | Federal Housing Finance Agency (HPI; land prices v4.0) | Public domain; land file has no posted terms, treated as a federal publication |
| Interest rates; lending conditions | Federal Reserve H.15; Senior Loan Officer Survey (pipeline/sources.yaml) | Public domain |
| Construction input prices | BLS Producer Price Index | Public domain |
| Jobs and labour force | BLS QCEW and LAUS (pipeline/sources.yaml) | Public domain |
| Population by age, life tables, projections | Census Population Estimates and projections; NCHS life tables (D-062) | Public domain |
| Rail stops for transit-oriented density | U.S. DOT/BTS National Transit Map | CC-BY 3.0 US (attribution in NOTICE) |
| California ADU permits by county | California HCD Annual Progress Reports (data.ca.gov) | No restrictions on public use (data.ca.gov); written confirmation requested |
| Local fee levels | Pennsylvania municipal fee schedules (16 municipalities); Texas A&M Real Estate Research Center survey (14 municipalities) | Public records; figures cited as facts |
| Hazard cost add-ons | FEMA National Risk Index and flood maps, OpenFEMA NFIP, USGS seismic values, USDA Forest Service wildfire data, Treasury FIO insurance metrics | Public domain or attribution; FEMA terms followed (county aggregates only) |
| Manufactured homes shipped and placed | Census Manufactured Housing Survey | Public domain |
| Legislative districts | Census TIGER state legislative districts | Public domain |
| Validation truth: parcel counts, city permits | State and county parcel services (count queries only); city open-data permit files | Terms recorded per row; no personal fields |
| Insurance growth 2022 to 2024 (E-136) | Census ACS 1-year PUMS, housing records | Public domain |
| Market context only, never in an estimate (D-193) | New York Fed Survey of Consumer Expectations; Wikimedia page views; Indeed Hiring Lab job postings; Census Household Pulse | Per source: SCE attribution; CC0; CC BY 4.0; public domain (pipeline/sentiment/sources.json) |
| Law corpus for the separate legal package (D-186) | Official legislature and code sites (statutes, bill texts) | Terms and robots recorded per source before any download (pipeline/law/sources.json) |

**Cleaning.** Each source has one adapter module (`adapters/national/`) with tests that check parsed values against the published files. Permit counts use the Census imputed totals (best estimate for places that did not report) and sum 1-, 2-, 3–4- and 5+-unit buildings. ACS negative annotation codes become missing values. Daily yields become annual means, with partial years flagged. Owner names and addresses are dropped from every table (`pipeline/pii.py`, tested). A county without a permit record for every fit-window year is excluded and listed, never zero-filled (D-015).

**What data each state has.** The State Data Availability Ledger (data-catalog/ledger.md) shows, for every state, what data exists and what the tool uses. Eligible lots come from county parcel counts where usable; elsewhere from ACS single-family homes times a ratio by county density class, with a range measured from nine states with parcel data (D-042, E-119, D-153). Thin-data states run on the national stack and borrow from similar places (D-136).

**Restricted sources are never used**: the National Zoning Atlas, Mercatus data files, S&P, Moody's, ICE, NAHB, Google Maps, Mapbox GL v2 or later, and an AGPL-licensed tax-benefit simulation package (full list in CLAUDE.md §1d, §16; enforced by the Rules Gate, R12).

---

# 4. Methodological Approach

**In plain terms.** Glassbox does two things for each county. First, it estimates what is likely to be permitted under current law (the **baseline**). Second, for each reform, it estimates the **added homes**: how many lots become eligible, what share of projects on them would pay, how fast owners and builders take up the option, and how many of those homes would have been built anyway. Both are run 5,000 times with every uncertain input drawn from its range, and the results are summed to the state.

## 4.1 Seven mechanisms

Every reform, modelled or not, is described as changes to seven mechanisms (D-103; levers/*.yaml):

| Mechanism | What it covers | Examples of reforms that act on it |
| --- | --- | --- |
| M1 Where you can build | Eligible lots and allowed homes per lot | ADUs, missing middle, transit-oriented density, lot-size caps |
| M2 Cost | Hard and soft costs, fees, parking, financing, land | Fee cut, parking repeal, single-stair |
| M3 Value and subsidy | What finished homes are worth or receive | Gap funding, tax credits |
| M4 Approval time and risk | Months to approval, certainty | Permit shot clocks, third-party review |
| M5 Uptake and capacity | How fast owners and builders act | Ramps observed after past reforms |
| M6 Existing stock | Vacant homes returned, homes released by older owners | Rehab, conversions |
| M7 Demand | Jobs, households, vacancy | Demand absorption |

## 4.2 The baseline (current law)

Each county's five-year permits start from its average over the last three years and hold that level flat (baseline.yaml:start_level_years, trend_damping; D-068). Year-to-year swings are resampled from the county's own history, capped at about a 2.2× rise or fall in one year (baseline.yaml:shock_cap_log), with persistence estimated from the state's county history. Job growth and bank lending conditions enter only when a user sets a stress test or what-if (assumptions/scenarios.yaml:baseline_job_growth_elasticity, baseline_lending_tightening_elasticity; E-044, D-071): that channel was estimated on 2,013 counties for 2006–2019 but did worse than no channel out of sample in 2020–2024, so it never touches default results. Since E-117 each county's median, not only its mean, matches its recent level (D-150). Ranges are set from the model's own errors on past years (E-036, E-058).

## 4.3 The added homes from a reform

For each county *c*, reform *s* and year *t*, summed over building types *k* (CLAUDE.md §4.3):

```
Added homes(c,s,t) = Σ_k  Eligible lots(c,k,s) × Share that pays(c,k,s,t) × Uptake(k,s,t)
                          × Homes per project(k) × Demand absorption(c,t) − Homes built anyway(c,s,t)
```

- **Eligible lots**: single-family lots with room, from parcel counts or ACS (D-042; eligibility.yaml:lot_room_min_acres).
- **Share that pays**: the probability that a project's yield on cost meets the required return, given local values (FHFA, ACS), costs (permit valuation, BLS PPI, hazard add-ons, fees, parking, financing, land), each county's effective property-tax rate and homeowners insurance brought forward to 2024 (E-136, D-176), and the spread of returns within a county (yield_dispersion).
- **Uptake**: the pace observed after a real reform (California ADUs, Portland's middle-housing reform, Auckland's upzoning), scaled to each place by how well the project pays there relative to the reference place, with a ramp over several years (2–6 for ADUs, 2–5 for missing middle; adu_ramp_years, mm_ramp_years).
- **Demand absorption**: where homes already stand empty or jobs are shrinking, added homes are absorbed more slowly; the cut never goes below about one half (D-048).
- **Homes built anyway** are subtracted (substitution shares).

## 4.4 Each benchmark scenario

- **ADUs.** Rate scaled from California by how well a detached 600 sq ft ADU pays locally (D-020); outside California uptake is a factor pooled by state and county type, shifted toward a state's own permit counts in proportion to their strength (E-100, D-137).
- **Missing middle.** Anchored on Portland: Portland's observed rate sets the level, and each county moves from it by its own building's return relative to Portland's (D-025). Middle housing is modelled as a teardown and a new 2–6 home building.
- **Transit-oriented density.** A major transit stop follows California's definition (Public Resources Code 21064.3): a rail or bus rapid transit station, a ferry terminal served by bus or rail, or two or more bus routes with service every 15 minutes or better at peak. Rail and light-rail stations are counted today; frequent-bus intersections wait for schedule data with clear terms, an understatement in Philadelphia and Pittsburgh bus corridors (D-053). Added homes = station-area stock within 0.5 mile × a five-year rate × a market factor relative to the reference market × demand absorption. Tracts already averaging 16,000 or more homes per square mile are left out (judgment).
- **Parking.** Removing minimums lowers the cost of multi-home buildings by the spaces builders no longer provide. Builders keep 60–79% of the spaces once required; single-family builders are assumed unaffected. Land saved by smaller lots is not counted, so the estimate is conservative (D-026).
- **Fees.** Cutting fees from $50,000 to $25,000 raises the share of new homes that pay, applied to baseline homes (D-021). The companion cuts each county's documented or pooled local fees by half (E-101, D-138).

## 4.5 Pennsylvania bills

Each operative clause of HB 2186, SB 1346, HB 2185 and HB 2155 is classified as modelled, modelled in part, not modelled, or left to municipalities, with the direction the estimate would move if it were modelled and a page-and-line citation (docs/MODEL_AND_ASSUMPTIONS.md, "Bill provisions and what the model runs"). Results [updates at freeze] (the bills' own run files, docs/generated/runs/):

| Bill | What the run is | Pennsylvania: 80% range (middle) |
| --- | --- | --- |
| HB 2186: ADU by right in every municipality with zoning; covers Philadelphia and Pittsburgh (Title 53 reading; D-175) | Its own bill run, all ADU types it allows (detached <span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p10" data-rule="int">1,810</span>–<span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p90" data-rule="int">5,689</span> (<span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p50" data-rule="int">3,320</span>), on the shared lot inventory, shown as its own line; D-175, D-288) | <span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p10" data-rule="int">4,146</span>–<span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p90" data-rule="int">11,640</span> (<span class="n" data-src="hb2186" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p50" data-rule="int">7,084</span>) |
| SB 1346: ADU by right; leaves out Philadelphia and Pittsburgh (the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel) | All ADU types on the lots it reaches (detached <span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p10" data-rule="int">1,784</span>–<span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p90" data-rule="int">5,584</span> (<span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total/p50" data-rule="int">3,259</span>)); its deemed-approval clause a separate line (<span class="n" data-src="sb1346" data-path="/approval_clock_scenario/increment_vs_baseline/five_year_total/p10" data-rule="int">20</span>–<span class="n" data-src="sb1346" data-path="/approval_clock_scenario/increment_vs_baseline/five_year_total/p90" data-rule="int">215</span> (<span class="n" data-src="sb1346" data-path="/approval_clock_scenario/increment_vs_baseline/five_year_total/p50" data-rule="int">82</span>)) | <span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p10" data-rule="int">4,050</span>–<span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p90" data-rule="int">11,389</span> (<span class="n" data-src="sb1346" data-path="/adu_all_types_scenario/increment_vs_baseline/five_year_total/p50" data-rule="int">6,924</span>) |
| HB 2185: duplexes to quadplexes by right, no parking minimums for them | Missing middle capped at four homes, with market parking (`--middle-parking market`); Census-basis sensitivity below the headline table (D-287) | <span class="n" data-src="hb2185" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p10" data-rule="int">3,432</span>–<span class="n" data-src="hb2185" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p90" data-rule="int">10,192</span> (<span class="n" data-src="hb2185" data-path="/scenarios/1/increment_vs_baseline/five_year_total/p50" data-rule="int">6,197</span>) |
| HB 2155: no municipal parking minimums | Parking benchmark unchanged; it counts buildings of two or more homes only, while the bill also covers houses and other uses, so the run likely understates it | <span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p10" data-rule="int">802</span>–<span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p90" data-rule="int">5,999</span> (<span class="n" data-src="run" data-path="/scenarios/2/increment_vs_baseline/five_year_total/p50" data-rule="int">2,272</span>) |

No published projection of any of these bills' effect on homes was found; the only fiscal note (HB 2186) covers state funds only (docs/EXTERNAL-BENCHMARKS.md).

## 4.6 Uncertainty

Each run draws 5,000 futures with a fixed seed (baseline.yaml:draws, seed). Every uncertain parameter is drawn from its stated distribution. The baseline and each scenario share the same draws (paired), so a reform's effect is not mixed up with luck in the baseline. Results are the 10th, 50th and 90th percentiles of the draws. Economic invariants are tested on every build: a fee cut never reduces output, a higher Treasury yield never raises the share that pays, counties sum to the state in every draw, and the same seed gives identical results (CLAUDE.md §4.6; tests/). The check that districts sum to the state is not yet measured (validation/scorecard.md).

## 4.7 What each run reports besides permits

- **Net homes**: new homes permitted plus long-term vacant homes returned to use (a census trend, not a reform effect; limit 21; D-061).
- **Manufactured homes placed (not in permit counts)**: a separate line, never mixed into permits (E-088, D-124).
- **Value gap and binding constraint** for every county: whether the value gap (cost above what a new home sells for), demand or zoning is the binding limit (D-061). The value gap is **uncalibrated**: a descriptive indicator, not fitted to observed building, and only weakly associated with it on the locked counties (validation/final_value_gap_validation.json).
- **Indirect rent and price effects**: a literature-based range, graded **limited**, for counties and the state only. Five years of added homes are 0.01–0.4% of existing homes in PA and NH, so median rent effects are about −0.002% to −0.03%, under $1 a month (E-081, D-117; limit 27).
- **Long-range context to 2040**, outside the five-year horizon and labelled as such (E-094, D-130).

## 4.8 Optional lever scenarios (off by default)

Further reforms run only with a flag, each with its own evidence grade and likely bias: housing on commercial land, minimum-lot-size caps, permit shot clocks and third-party review, single-stair buildings, manufactured and modular housing, and office-to-residential conversion (docs/MODEL_AND_ASSUMPTIONS.md, "Optional lever scenarios"; D-111 to D-128). They are not covered by the calibration card.

**Single-stair buildings**: the result shown is the **cost channel only**: Pennsylvania, under the `mt_sb213` statute variant (a rule from another state applied to Pennsylvania), about <span class="n" data-src="levers" data-path="/single_stair_scenario/increment_vs_baseline/five_year_total/p50" data-rule="int">176</span> added homes over five years (80% range <span class="n" data-src="levers" data-path="/single_stair_scenario/increment_vs_baseline/five_year_total/p10" data-rule="int">78</span>–<span class="n" data-src="levers" data-path="/single_stair_scenario/increment_vs_baseline/five_year_total/p90" data-rule="int">427</span>; run <!-- gen:overview_run_id_levers start -->
<code><span class="n" data-src="levers" data-path="/run_id" data-rule="str">74467d0045cb</span></code>
<!-- gen:overview_run_id_levers end -->) [updates at freeze]. The site-feasibility (small-lot) channel is shown separately as a **"possible additional effect, evidence limited"** (about <span class="n" data-src="levers" data-path="/single_stair_scenario/possible_additional_effect/five_year/p50" data-rule="int">551</span>, <span class="n" data-src="levers" data-path="/single_stair_scenario/possible_additional_effect/five_year/p10" data-rule="int">232</span>–<span class="n" data-src="levers" data-path="/single_stair_scenario/possible_additional_effect/five_year/p90" data-rule="int">1,126</span>); it may overlap the missing-middle and lot-size levers on the same lots and is never added to the headline (D-122, D-126).

## 4.9 Context and a companion package (not part of any estimate)

- **Market context (sentiment family, D-193).** Four public sentiment and intentions sources (New York Fed consumer expectations, Wikipedia page views, Indeed job postings, Census Household Pulse) were each tested alone as a signal under pre-registration (E-146 to E-150) and none was adopted; production is unchanged. Their readings appear in a "Market context" tab of the state and district views, labelled "Context only — not used in the forecast", with data dates and attribution. They are **context only**. The Household Pulse reading is one survey cycle (ended September 2024), shown without its standard error and leaving out adults who did not answer; Wikipedia views fell in every state shown over the last year, a platform-wide decline rather than a local signal (docs/DATA_PROVENANCE.md, "Market context readings").
- **Legal system, a separate package (D-186).** `packages/law/` (code) and `pipeline/law/` (acquisition) collect official statute and bill texts, assemble starter bill text from a clause library, scan bills for limiting practices (local practices that can blunt a permission) and check reach and conflicts. The package exchanges two JSON documents with the model (a lever-settings document that becomes an ordinary `cli/run.ts` command, and a run-bundle reference) and never changes a model input, a model number or a golden output. Its reach and limiting-practice findings describe text, not legal advice.

---

# 5. Limitations and Known Edge Cases

**In plain terms.** The model is simpler than the real world. The list below gives the limits that matter most for reading a result, each with the way it likely leans: **over** (too high), **under** (too low) or **unknown**. The full register of 62 numbered limits, the lever limits table and the clause-by-clause bill tables are in docs/MODEL_AND_ASSUMPTIONS.md, "Limitations and Known Edge Cases".

**What the tool does not measure.** Rents and prices are only an indirect, literature-based range; displacement, tenure, neighborhood and fiscal effects are not estimated. More permits is not the same as more affordable homes: a reform that adds homes may or may not lower rents or prices for a given household. **Supply alone is not an affordability policy**: the tool counts homes only, and questions about who can afford them need other tools and other data.

**Limits that most affect the headline results:**

| Limit | Likely lean | Record |
| --- | --- | --- |
| **The no-reform baseline runs low in expansions.** It holds a county's recent level flat: in back-tests over expansion years (start years <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/0" data-rule="exact">2010</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/4" data-rule="exact">2014</span>, <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/5" data-rule="exact">2016</span> and <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/6" data-rule="exact">2018</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/7" data-rule="exact">2019</span>, the <span class="k" data-lit="ref">E-058</span> back-test's) the median county's five-year total ran about <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="pct_under_log">17%</span> under the actual after the centring correction (<span class="k" data-lit="ref">E-117</span>); over the full housing cycle (start years <span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/15" data-rule="exact">2020</span>), which includes the <span class="n" data-src="cycle" data-path="/windows/bust/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/bust/start_years/4" data-rule="exact">2009</span> bust when it ran high, it ran neither under nor over the actual: about <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="pct_under_log">0%</span> (validation/baseline_cycle_bias.json, <span class="k" data-lit="ref">E-108b</span>). By county type in the expansion years: rural <span class="n" data-src="cycle" data-path="/windows/e058_existing/rural/median_signed_log_error" data-rule="pct_under_log">14%</span>, suburban <span class="n" data-src="cycle" data-path="/windows/e058_existing/suburban/median_signed_log_error" data-rule="pct_under_log">23%</span>, urban <span class="n" data-src="cycle" data-path="/windows/e058_existing/urban/median_signed_log_error" data-rule="pct_under_log">27%</span> under. Parking and fee increments inherit the low lean | under (in an expansion) | limit 23; E-058, E-108b, E-117, D-150 |
| **The baseline omits mortgage-rate lock-in**, which likely matters most for 2027–31 with lock-in near record highs. A stress scenario (not a forecast) moves Pennsylvania net homes by +0.8% to +4.1% | unknown | limit 36; D-162, D-165 |
| **Reform effects cannot yet be told apart from placebos.** No scored retrocast's reform effect separates from its fake-date placebos (0 of 6 cases, 0 of 3 pools); in most cases the expected effect is below what the permit series can detect | unknown | limit 32; E-107, D-147 |
| **Missing middle runs high in city retrocasts**: Minneapolis about 1.4×, Portland about 8× (below its range), Austin about 2.3× over the outcome. Part of the gap is measurement (the scored count covers only 2–4 unit buildings) | over | limits 13, 33; E-074, D-113 |
| **Missing-middle construction cost is scaled from single-family permit values**, not from values per home in buildings of 2–4 homes. Correcting the cost alone would raise missing-middle results, so other defects dominate the overstatement: no shared lot inventory, uptake borrowed from single-family evidence, and revenue from existing-home rents. The fix waits for P6, paired with matching revenue | under (cost step alone) | limit 46; D-251 |
| **The California ADU rate is measured per detached home but applied to lots with room for an ADU.** About 3% fewer lots with room than detached homes in California's calibration counties, so state totals are likely about 3% low; applying the rate to detached homes would change state totals by −1% to +12% (Pennsylvania about +10%), counties within about ±3%. The code fix waits for a registered P2 experiment | under (state totals) | limit 47; D-252 |
| **A bill's reach is its direct exposure only**: places a bill excludes are scaled out, and building that moves into or out of the reached places is not estimated or shown | unknown | limits 6, 48; D-266 |
| **Builder capacity does not limit ADU or missing-middle results**: the capacity limiter is fixed at 1 for both | over | limit 49; D-266 |
| **Combined results**: since D-288 the ADU types share one lot inventory (each lot counted once; HB 2186 median 7,098 to 7,084); the city retrocasts still add missing middle and parking, with the shared-lot package rule shown only as a diagnostic | over (combined results outside the ADU headline) | limit 50; D-266, D-288 |
| **Current-law figures do not separately model enacted laws still rolling out at the forecast date.** Current law is each county's recent level; a recently enacted law's remaining ramp-up is not added (New Hampshire's ADU law nets the ADU increment only). This matters mainly in states like New Hampshire, not Pennsylvania. The bridge that would add it could not be registered (7 of 8 held-out reform episodes) | unknown | limit 51; D-268 |
| **County and place ADU ranges sit too high and are too narrow at the low end.** With the county variation term, out-of-state coverage rose from 18% to 35%, but 48% of outcomes still fall below the range. These E-065 scores are **exploratory, not confirmatory** | over | limit 24; E-060, E-065, D-089 |
| **Outside California, ADU uptake rests on two states' evidence** (Oregon, New Hampshire) | unknown | limit 31; E-100, D-137 |
| **Transit-oriented density has no back-test of its own**; its rate comes from one city's upzoning and a judgment market factor | unknown | limit 14; D-050, D-053 |
| **Undevelopable land is not removed** (steep, wet or flood-prone lots) | over | limit 1 |
| **Land prices are held fixed after upzoning** | over | limit 2 |
| **Cost-change levers use one statewide share of projects that pay today.** Fees, parking, approval clocks, single-stair, manufactured homes and lot-size caps start from one statewide judgment share and σ, not each county's values against its costs | unknown | limit 7; D-216 |
| **Cost savings are not taken up by land prices** (every dollar saved goes to project returns) | over (cost-change levers) | limit 44 |
| **Baseline ranges cover too few outcomes in small and urban counties**: <span class="n" data-src="hum" data-path="/criteria/0/eval_breakdowns/rows/5/coverage_80" data-rule="pct" data-dp="1">39.7%</span> in counties under 20 homes, <span class="n" data-src="hum" data-path="/criteria/0/eval_breakdowns/rows/11/coverage_80" data-rule="pct" data-dp="1">61.4%</span> in urban counties, against 80% (band 70–90%) | ranges too narrow | limit 45; D-207 |
| **No cost step for 3–6 home buildings** (one Portland cost range covers townhomes to large apartment buildings) | unknown | limit 3 |
| **Homes per project do not depend on lot size** (over on small lots, under on large ones) | unknown | limit 4 |
| **No conversion or lot-split path for middle housing** (teardown only) | under | limit 5 |
| **Portland (Multnomah): negative measured change, inconclusive under the placebo-based test.** Measured change <span class="n" data-src="power" data-path="/rows/3/effect_share" data-rule="dp2">−0.62</span> of the pre-period level of 2–4 unit permits; expected effect over the minimum detectable effect <span class="n" data-src="power" data-path="/rows/3/expected_over_mde_placebo" data-rule="dp2">0.54</span> on the placebo-distribution measure (governs) and <span class="n" data-src="power" data-path="/rows/3/expected_over_mde" data-rule="dp2">2.95</span> on the diagnostic measure; linked to the E-074 hold | over | limit 33; E-107, E-108c |
| **No reallocation**: homes are counted where built; building moved from places outside a reform is not subtracted | over (reforming area) | limit 6 |
| **Review procedure is not a setting**: a bill that keeps hearings and one that removes them run the same | unknown | limit 12 |
| **Fee levels rest on 34 rows from two states**; only 5 Pennsylvania rows are complete | unknown | limit 30; E-101 |
| **City ranges are too narrow for low-volume cities** (about 63% inside the 80% range) | ranges too narrow | limit 22; E-056 |
| **Older-owner release ranges: in band on eight held-out states pooled (D-188); the 75+ 50% range a little wide in FL, OH, MN, AZ only** (since E-145, in four fresh states, Vermont, Nebraska, Oklahoma and New Mexico: 65–74 80% range covers 76% of counties, 75+ 50% range 49%; in Florida, Ohio, Minnesota and Arizona, scored leave-one-state-out: 79% and 62%, the 75+ 50% range a little wide against 40–60%; pooled over all eight, which sets the humming status (D-188): 77% and 56%) | unknown | limit 18; E-128, E-132, E-144, E-145 (D-187) |
| **The 2025 federal housing-credit expansion is not in the baseline** | under (subsidized homes from 2026) | limit 34; E-116, D-149 |
| **No past reform has been scored on production's own settings**: the six retrocasts ran with override settings; rerunning the city cases on production settings is deferred | unknown | limit 52; D-252, D-273 |
| **Ranges are parametric only**: structural alternatives (the held missing-middle re-tune, carrying the baseline's full past bias forward) can fall outside them | ranges too narrow | limit 53; D-273 |
| **σ decides the cost-change results and fails its literature check**: the model's central response to cost, and the middle 90% of its draws, lie below every long-run estimate; disclosed, not re-centred | under against the literature, over where fees fall on land; net uncertain | limit 54; K1, D-273 |
| **The parking result rests on cost-per-space draws whose median is about twice the stated central cost**; disclosed, not re-centred | over where spaces dropped are surface parking | limit 55; D-230, D-273 |
| **No 2–4 unit building clears the return hurdle in any Pennsylvania county in the developer-choice layer**, so that layer (T4) stays internal and production's missing middle rests on Portland's rate | unknown (production) | limit 56; P1 item 10 |
| **District shares were tested on all permits, not on the homes a reform adds** (E-181) | district ranges too narrow | limit 57; D-269 |
| **The baseline's range mapping is inconsistent** (errors measured on log(homes + 1), applied without the + 1); its test is deferred | ranges too narrow in very small counties | limit 58; D-273 |
| **The transit-oriented rate leans on Auckland's strong-market upzoning**, with null results setting only the lower end and no entitlement delay | over | limit 59 |
| **Two Pennsylvania zoning layers (Snyder, Union) are used with terms not yet read** | unknown | limit 60 |
| **The Site lens reads lot size only**: no slope, wetland or other terrain test | over (hilly, wet places) | limit 61 |
| **The fresh-case difference-in-differences gate tends toward "inconclusive"**: kept as registered | toward "inconclusive" | limit 62; D-083, D-084, D-273 |

**Manufactured homes** are implied from shipments, not counted by state, because Census has published placements by state only through 2013. On 2009–2013 the method matched published state placements within a median 6.5% (limit 28; E-090).

**Policy levers not modelled.** Twelve levers are disclosed rather than run, each with the mechanism it would change and its likely bias, for example environmental review reform (under where review is streamlined) and housing targets with a builder's remedy (under where enforced) (docs/MODEL_AND_ASSUMPTIONS.md, "Policy levers not modeled"; D-104).

**Bill provisions not modelled.** For the four Pennsylvania bills, provisions such as setback and height limits, review-fee caps and connection-fee bans are recorded as not modelled, most of which would raise the estimate if modelled; effective dates and municipal infrastructure conditions would lower it (docs/MODEL_AND_ASSUMPTIONS.md, bill tables). None of the four bills has a municipal opt-out, exemption or sunset clause.

---

# 6. Sensitivity Notes

**In plain terms.** A few inputs move the results far more than the rest. Glassbox names them for each scenario so a reader can judge how much weight to put on a number.

<!-- gen:overview_sobol start -->
**Parking and fees (global sensitivity, Sobol indices; validation/sensitivity_sobol.json, <span class="k" data-lit="ref">E-061</span>, <span class="k" data-lit="ref">D-086</span>).** The total-order index is the share of a result's variance an input is involved in. The table shows configuration A for Pennsylvania: production structural choices and the baseline future fixed at its median draw.

| Scenario | Top inputs (total-order share of variance, configuration A, Pennsylvania) |
| --- | --- |
| Parking | cost per parking space <span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/A/indices/0/ST" data-rule="dp2">0.47</span>; spread of project returns <span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/A/indices/1/ST" data-rule="dp2">0.41</span>; share of spaces dropped <span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/A/indices/2/ST" data-rule="dp2">0.10</span>; share of projects that pay today <span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/A/indices/3/ST" data-rule="dp2">0.08</span> |
| Fees | spread of project returns <span class="n" data-src="sobol" data-path="/states/42/scenarios/fees/configurations/A/indices/0/ST" data-rule="dp2">0.82</span>; share of projects that pay today <span class="n" data-src="sobol" data-path="/states/42/scenarios/fees/configurations/A/indices/1/ST" data-rule="dp2">0.16</span>; land share of cost <span class="n" data-src="sobol" data-path="/states/42/scenarios/fees/configurations/A/indices/2/ST" data-rule="dp2">0.03</span> |

Configuration C adds the baseline future, drawn across all simulated futures. A total-order index above one cannot hold for a converged estimate, so these panels are not converged and are shown for the size of the baseline future's role only: Pennsylvania parking configuration C (top index <span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/C/indices/0/ST" data-rule="dp2">1.14</span>).

Several top inputs are judgment values (share of projects that pay today; land share of cost; for parking, spaces required today ranks fifth (<span class="n" data-src="sobol" data-path="/states/42/scenarios/parking/configurations/A/indices/4/ST" data-rule="dp2">0.07</span>), just below the inputs shown), so the parking and fee results lean on judgment.
<!-- gen:overview_sobol end -->

**Other scenarios** (one-at-a-time panel, D-027; records named):

- **ADUs**: ADU uptake is the least certain input. Hiding one California county and estimating it from the others misses its ADU permits by a factor of about 1.67 in a typical county (about 3.21 at the 90th percentile; validation/sigma_calibration.json, README).
- **Missing middle**: the top driver is the sourced Portland rate (D-025). Interest rates matter: in the model a one-point rise in the 10-year Treasury cuts five-year missing-middle output by about 28% and ADU output by about 15%; no published estimate was found to check this (limit 25; E-048, D-095).
- **Transit-oriented density**: the market factor is the decisive assumption; the stop radius (0.25, 0.5, 0.75 mile) and the dense-tract cutoff are shown as alternatives (D-053).
- **σ shape (every scenario with a pencil test)** — sensitivity: alternative σ shape (E-166, not adopted). Where σ's draws sit, not only its stated centre, moves the medians: with σ drawn from the E-166 lognormal (median <span class="n" data-src="med" data-path="/parameters/197/stated_central" data-rule="sig2">0.57</span>, the triangle's mode; the triangle's draws have a median of <span class="n" data-src="med" data-path="/parameters/197/draw_median" data-rule="sig2">0.89</span>) instead of the production triangle, Pennsylvania's medians move by fees +<span class="n" data-src="e166" data-path="/rows/2/p50_change_pct" data-rule="dp1">54.8</span>%, documented fees +<span class="n" data-src="e166" data-path="/rows/3/p50_change_pct" data-rule="dp1">52.9</span>%, parking +<span class="n" data-src="e166" data-path="/rows/5/p50_change_pct" data-rule="dp1">50.5</span>%, single stair +<span class="n" data-src="e166" data-path="/rows/20/p50_change_pct" data-rule="dp1">53.4</span>%, lot-size cap +<span class="n" data-src="e166" data-path="/rows/18/p50_change_pct" data-rule="dp1">53.3</span>%, manufactured housing +<span class="n" data-src="e166" data-path="/rows/19/p50_change_pct" data-rule="dp1">41.7</span>%, approval clock +<span class="n" data-src="e166" data-path="/rows/21/p50_change_pct" data-rule="dp1">48.6</span>% (SB 1346's clause +<span class="n" data-src="e166" data-path="/rows/15/p50_change_pct" data-rule="dp1">23.2</span>%), ADU <span class="n" data-src="e166" data-path="/rows/0/p50_change_pct" data-rule="dp1">−22.3</span>%, all ADU types <span class="n" data-src="e166" data-path="/rows/13/p50_change_pct" data-rule="dp1">−15.5</span>% (HB 2186) and <span class="n" data-src="e166" data-path="/rows/14/p50_change_pct" data-rule="dp1">−15.2</span>% (SB 1346), missing middle <span class="n" data-src="e166" data-path="/rows/4/p50_change_pct" data-rule="dp1">−24.6</span>% (HB 2185 <span class="n" data-src="e166" data-path="/rows/16/p50_change_pct" data-rule="dp1">−20.7</span>%), transit-oriented density <span class="n" data-src="e166" data-path="/rows/6/p50_change_pct" data-rule="dp1">−39.2</span>%, commercial land <span class="n" data-src="e166" data-path="/rows/17/p50_change_pct" data-rule="dp1">−16.0</span>%; New Hampshire's by fees +<span class="n" data-src="e166" data-path="/rows/9/p50_change_pct" data-rule="dp1">54.9</span>%, parking +<span class="n" data-src="e166" data-path="/rows/11/p50_change_pct" data-rule="dp1">54.5</span>%, single stair +<span class="n" data-src="e166" data-path="/rows/22/p50_change_pct" data-rule="dp1">60.0</span>%, missing middle <span class="n" data-src="e166" data-path="/rows/10/p50_change_pct" data-rule="dp1">−31.3</span>%, transit-oriented density <span class="n" data-src="e166" data-path="/rows/12/p50_change_pct" data-rule="dp1">−44.8</span>%, ADU <span class="n" data-src="e166" data-path="/rows/7/p50_change_pct" data-rule="dp1">−4.5</span>%. A sensitivity result, not a forecast (Model and Assumptions limit 43; D-226).
- **Stated central values and draw medians (every scenario; D-230)**: every headline is the median of the simulation draws, so it reflects each input's whole range, not its stated central value. Where a range is skewed the two differ: σ (spread of project returns) <span class="n" data-src="med" data-path="/parameters/197/stated_central" data-rule="sig2">0.57</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/197/draw_median" data-rule="sig2">0.89</span>; parking cost per space (USD) <span class="n" data-src="med" data-path="/parameters/219/stated_central" data-rule="sig2">10,000</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/219/draw_median" data-rule="sig2">21,000</span>; ADU transfer factor <span class="n" data-src="med" data-path="/parameters/187/stated_central" data-rule="sig2">0.65</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/187/draw_median" data-rule="sig2">0.69</span>; missing-middle Portland rate per 1,000 lots <span class="n" data-src="med" data-path="/parameters/208/stated_central" data-rule="sig2">2</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/208/draw_median" data-rule="sig2">2.3</span>; missing-middle ramp (years) <span class="n" data-src="med" data-path="/parameters/211/stated_central" data-rule="sig2">3</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/211/draw_median" data-rule="sig2">3.5</span>; TOD five-year share of stock <span class="n" data-src="med" data-path="/parameters/229/stated_central" data-rule="sig2">0.033</span> stated, median of its draws <span class="n" data-src="med" data-path="/parameters/229/draw_median" data-rule="pct" data-dp="1">2.9%</span>. The full list is in Model and Assumptions ("Stated central values and the medians of their draws") and validation/input_medians.json; re-centring the ranges is a post-freeze item.
- **Baseline**: the decisive structural choice is how far a county's past trend carries forward. In the Sobol panel's fixed future, Pennsylvania's baseline is about 136,000 with no trend carry-over (production) and about 186,500 with full carry-over, both on a 15-year fit window (validation/sensitivity_sobol.json, structural totals). Production uses no carry-over because it beat the trend out of sample (D-068).

**Economic conditions.** The user chooses the economy (typical, expansion or downturn; E-134, D-169) and can shift the 10-year Treasury yield and the drift of costs against values (baseline.yaml settings). Downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship (E-135, D-173). Stress tests check that outputs move the right way and stay plausible (14 of 14 pass; validation/stress_tests.md).

---

# 7. Validation: How Well Has It Done?

**In plain terms.** Glassbox has been tested in four ways: on past years with no reform (back-tests), on past reforms back-tested on revised historical data (retrocasts), against landmark published studies (literature benchmarks), and against eight "humming" criteria. All back-tests use revised historical data: some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (P4 vintage audit, D-245). The baseline is well tested; reform effects much less so. Every reform case scored so far was used during tuning, so **none is yet an independent test**. Two fresh cases, Raleigh and Grand Rapids, have been chosen with their outcomes kept sealed and will be pre-registered from the frozen model and scored once [updates at freeze] (D-078; TUNING-PROGRAM freeze criterion 10).

## 7.1 Baseline back-test [updates at freeze]

Eight start years (2010–2014, 2016, 2018, 2019), 23,732 county forecasts in 50 states, each scored on the five years after its start, with errors clustered by state (E-058, D-085; not a clean out-of-sample test: the rows are revised-history diagnostics in the P4 audit, and they were looked at again in later tuning, E-117; validation/baseline_benchmarks.json; docs/REPLICATION.md):

- **Accuracy**: the model beats the last-5-year average, last year × 5, a drift and a 10-year trend, and ties the last-3-year average × 5 (mean absolute log error 0.533 against 0.534).
<!-- gen:overview_range start -->
- **Range honesty**: on the origin-safe start years (<span class="n" data-src="hum" data-path="/criteria/0/leak_free_origins/origins/0" data-rule="str">2016</span>, <span class="n" data-src="hum" data-path="/criteria/0/leak_free_origins/origins/1" data-rule="str">2018</span> and <span class="n" data-src="hum" data-path="/criteria/0/leak_free_origins/origins/2" data-rule="str">2019</span>), <span class="n" data-src="hum" data-path="/criteria/0/rows/0/coverage_80" data-rule="pct" data-dp="1">78.0%</span> of county outcomes and <span class="n" data-src="hum" data-path="/criteria/0/rows/12/coverage_80" data-rule="pct" data-dp="1">94.0%</span> of statewide outcomes fell inside the <span class="k" data-lit="interval">80%</span> range (docs/HUMMING.md). These are back-tested on revised historical data: some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (vintage audit, <span class="k" data-lit="ref">D-245</span>). The state figure rests on three start years whose errors move together, so it is a small sample (<span class="k" data-lit="ref">D-220</span>). Some groups fall short (back-test rows by group, <span class="k" data-lit="ref">D-207</span>): counties with fewer than twenty homes permitted in the five years before the start <span class="n" data-src="hum" data-path="/criteria/0/eval_breakdowns/rows/5/coverage_80" data-rule="pct" data-dp="1">39.7%</span>, urban counties <span class="n" data-src="hum" data-path="/criteria/0/eval_breakdowns/rows/11/coverage_80" data-rule="pct" data-dp="1">61.4%</span>.
<!-- gen:overview_range end -->
- **Bias**: in back-tests over expansion years (start years <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/0" data-rule="exact">2010</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/4" data-rule="exact">2014</span>, <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/5" data-rule="exact">2016</span> and <span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/6" data-rule="exact">2018</span>–<span class="n" data-src="cycle" data-path="/windows/e058_existing/start_years/7" data-rule="exact">2019</span>, the <span class="k" data-lit="ref">E-058</span> back-test's) the median county's five-year total ran about <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="pct_under_log">17%</span> under the actual after the centring correction (<span class="k" data-lit="ref">E-117</span>); over the full housing cycle (start years <span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/full_cycle/start_years/15" data-rule="exact">2020</span>), which includes the <span class="n" data-src="cycle" data-path="/windows/bust/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/bust/start_years/4" data-rule="exact">2009</span> bust when it ran high, it ran neither under nor over the actual: about <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="pct_under_log">0%</span> (validation/baseline_cycle_bias.json, <span class="k" data-lit="ref">E-108b</span>). On the log scale (+ means the model was too low): expansion years <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="dp2">+0.18</span> (rural <span class="n" data-src="cycle" data-path="/windows/e058_existing/rural/median_signed_log_error" data-rule="dp2">+0.15</span>, suburban <span class="n" data-src="cycle" data-path="/windows/e058_existing/suburban/median_signed_log_error" data-rule="dp2">+0.26</span>, urban <span class="n" data-src="cycle" data-path="/windows/e058_existing/urban/median_signed_log_error" data-rule="dp2">+0.32</span>), the figure that sets humming criterion 4; full cycle <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="dp2">+0.00</span>; bust (start years <span class="n" data-src="cycle" data-path="/windows/bust/start_years/0" data-rule="exact">2005</span>–<span class="n" data-src="cycle" data-path="/windows/bust/start_years/4" data-rule="exact">2009</span>) <span class="n" data-src="cycle" data-path="/windows/bust/overall/median_signed_log_error" data-rule="dp2">−0.58</span>, too high; all expansion start years (<span class="n" data-src="cycle" data-path="/windows/expansion/start_years/0" data-rule="exact">2010</span>–<span class="n" data-src="cycle" data-path="/windows/expansion/start_years/9" data-rule="exact">2019</span>) <span class="n" data-src="cycle" data-path="/windows/expansion/overall/median_signed_log_error" data-rule="dp2">+0.19</span> (E-108b, D-146). Five tests of cycle signals failed the same way (each fixed the expansion bias but left most of the bust bias), four related tests failed or could not be run, and the series was stopped (D-168). This is why the economy is a user-chosen setting.

An outside economist can replicate this table from public data in about 4 minutes (`make replicate`; docs/REPLICATION.md).

## 7.2 Component checks (validation/scorecard.md) [updates at freeze]

| Component | Result |
| --- | --- |
| Eligible lots, hide-one-county | typical error 4.9%; 79.3% of held-out counties inside the 80% range |
| ADU uptake, hide-one-county (California) | typical miss factor 1.67; bias by county type misses its ±10% target (0.268) |
| Zoning share borrowed from similar places | typical hide-one-state error 0.24 on a 0–1 share (labelled low confidence) |
| Fees, pooled prior | typical hide-one-county error about $3,956 per home |

## 7.3 Retrocasts of past reforms [updates at freeze]

Each case was back-tested on revised historical data at the reform date, using data from before the reform only; some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (P4 vintage audit, D-245). Each was pre-registered and pushed before scoring (D-083; validation/calibration_card.json). New Hampshire, Portland, Houston and Austin also carry OpenTimestamps proofs made before scoring; they were still pending at scoring and were upgraded to Bitcoin attestations on 2026-10-22. California ADUs and Minneapolis were registered before the timestamp step existed and have no timestamp proof: their only proof is the pushed commit. All six are **tuning cases**: the designers saw their outcomes, so they are in-sample.

| Case | Quantity | Forecast 80% range (middle) | Actual | Reading |
| --- | --- | --- | --- | --- |
| California ADU laws, 2017 | ADU permits statewide, 2018–19 | 6,848–22,442 (12,618) | 21,618 | Inside, near the top; middle 1.7× low |
| Minneapolis three-unit and parking rules | homes in 2–4 unit buildings, 2020–24 | 118–1,304 (378) | 266 | Inside; middle about 1.4× high |
| New Hampshire ADU law, 2017 | ADU permits, two towns, 2018–19 (directional only) | 4–39 (14) | 31 | Inside, near the top; middle about 2.1× low |
| Portland Residential Infill Project, 2020 | homes in 2–4 unit buildings, 2021–25 | 992–13,533 (2,508) | 315 | **Below the range**; middle about 8× high |
| Houston minimum lot size, 2013 | homes in 1-unit buildings, city, 2014–18 | 7,891–33,908 (15,653) | 25,422 | Inside; middle about 1.6× low |
| Austin HOME, 2023 | homes in 2–4 unit buildings, 2024–25 (2 of 5 years, directional) | 502–5,319 (1,174) | 507 | Inside at its very bottom; middle about 2.3× high |

**Override settings, not production (D-252).** All six scored cases ran with retrocast override settings rather than production's: Minneapolis, Portland and Austin replaced the missing-middle rate and anchor (mm_portland_rate_per_1000, mm_share_penciling_portland), its ramp, hard cost, soft cost, fees and σ (Minneapolis and Portland also parking cost and the share of spaces dropped; Portland also homes per project) and added a city single-family-only share; California and New Hampshire replaced ADU cost, ramp, home-value elasticity and σ (New Hampshire also the transfer factor) and added pre-2017 ADU rates; Houston added every lot-size setting and replaced σ. Their verdicts stand, labelled; from D-252 every new retrocast runs on production settings only (validation/retrocasts/override_settings_labels.json).

Five of six outcomes fell inside the 80% range. The actual change against the no-reform reference agrees with the model's direction in 5 of 6 cases (Portland against), but this is unattributed: no case's measured effect separates from its placebos, so none is a conclusive estimate (docs/HUMMING.md, criterion 5; limit 32).

## 7.4 Literature benchmarks

These compare Glassbox with landmark studies. Every result is labelled **"literature benchmark; designers knew the published conclusion"**: they are not sealed tests (docs/LITERATURE-BENCHMARKS.md, Part 4; validation/litbench/).

| Test | Result |
| --- | --- |
| T2 Chicago transit-oriented upzoning (Freemark 2020), **the transit-upzoning scenario's first test** | Consistent with the paper's finding of no detectable effect; a weak test, since the paper's interval is about 130 times Glassbox's middle estimate |
| T3 Austin ADUs (Pew 2026), tuning case | Consistent: Glassbox 1,102–9,541 (3,438) against 2,850 permits, 1.2× |
| T5 Houston lot size, tuning case (informed E-093) | Scored as a miss, about 16× too high; after it informed later changes (E-093, E-095, E-099) it no longer tests the mechanism |
| T9 Supply elasticities by metro (Saiz 2010), **uninformative by construction** | Rank correlation 0.12 (90% interval −0.05 to 0.28), a flag under the rule; metro responses barely differ in the current model |

## 7.5 Humming criteria [updates at freeze]

<!-- gen:overview_humming start -->
The project's eight "humming" criteria, generated by <span class="k" data-lit="ref">make humming</span> from committed outputs (docs/HUMMING.md; validation/humming.json): <span class="n" data-src="hum" data-path="/summary/met" data-rule="int">2</span> met, <span class="n" data-src="hum" data-path="/summary/not met" data-rule="int">5</span> not met, <span class="n" data-src="hum" data-path="/summary/not yet measurable" data-rule="int">1</span> not yet measurable.

| Criterion | Status | Figure |
| --- | --- | --- |
| <span class="n" data-src="hum" data-path="/criteria/0/name" data-rule="str">Calibration</span> | <span class="n" data-src="hum" data-path="/criteria/0/status" data-rule="str">not met</span> | county <span class="n" data-src="hum" data-path="/criteria/0/rows/0/coverage_80" data-rule="pct" data-dp="1">78.0%</span>, state <span class="n" data-src="hum" data-path="/criteria/0/rows/12/coverage_80" data-rule="pct" data-dp="1">94.0%</span> inside the <span class="k" data-lit="interval">80%</span> range (origin-safe start years, revised historical data) |
| <span class="n" data-src="hum" data-path="/criteria/1/name" data-rule="str">Sharpness</span> | <span class="n" data-src="hum" data-path="/criteria/1/status" data-rule="str">not met</span> | see docs/HUMMING.md |
| <span class="n" data-src="hum" data-path="/criteria/2/name" data-rule="str">Skill</span> | <span class="n" data-src="hum" data-path="/criteria/2/status" data-rule="str">met</span> | see docs/HUMMING.md |
| <span class="n" data-src="hum" data-path="/criteria/3/name" data-rule="str">Bias</span> | <span class="n" data-src="hum" data-path="/criteria/3/status" data-rule="str">not met</span> | overall median signed log error <span class="n" data-src="hum" data-path="/criteria/3/parts/0/median_signed_log_error" data-rule="dp2">0.18</span> (+ means the model ran low) |
| <span class="n" data-src="hum" data-path="/criteria/4/name" data-rule="str">Reform effects</span> | <span class="n" data-src="hum" data-path="/criteria/4/status" data-rule="str">not yet measurable</span> | see docs/HUMMING.md |
| <span class="n" data-src="hum" data-path="/criteria/5/name" data-rule="str">Blind tests</span> | <span class="n" data-src="hum" data-path="/criteria/5/status" data-rule="str">not met</span> | see docs/HUMMING.md |
| <span class="n" data-src="hum" data-path="/criteria/6/name" data-rule="str">Robustness</span> | <span class="n" data-src="hum" data-path="/criteria/6/status" data-rule="str">not met</span> | see docs/HUMMING.md |
| <span class="n" data-src="hum" data-path="/criteria/7/name" data-rule="str">Levers</span> | <span class="n" data-src="hum" data-path="/criteria/7/status" data-rule="str">met</span> | see docs/HUMMING.md |
<!-- gen:overview_humming end -->

Two scoring rules were added on 2026-10-18. The older-owner release rows of criterion 1 are scored on eight held-out states pooled (Florida, Ohio, Minnesota and Arizona plus the fresh Vermont, Nebraska, Oklahoma and New Mexico), each set of four shown beside the pooled figure (D-188). Every experiment registered from then on judged "no worse" against one state-clustered standard error of the candidate's own paired before-and-after change (D-191); experiments registered after D-211 use fixed margins plus a two-standard-error guard.

## 7.6 Calibration card [updates at freeze]

The calibration card (validation/calibration_card.json) collects the retrocast table with tuning and fresh cases marked, the baseline cycle statement ("The baseline does not anticipate turns in the housing cycle") with its plain bias disclosure (the expansion-period and full-cycle figures, each with its start years, generated from validation/baseline_cycle_bias.json), the lock-in omission, the exploratory checks (E-065 labelled exploratory, not confirmatory) and the literature benchmarks. The published card is rendered from it at the freeze, after the locked county test set is scored once (`make final-accuracy`) and the fresh cases are scored.

---

# 8. Intended Users and Appropriate Use Cases

**Built to answer:**

1. Roughly how many more homes might be permitted over five years if a reform passed, compared with current law, statewide and by county, with a range.
2. Which reforms, or which provisions within a bill, move the estimate most, and which assumptions those differences depend on.
3. What a bill changes and what the model run leaves out, clause by clause, with the bill text each reading rests on.

**Not to be used for** (docs/MODEL_AND_ASSUMPTIONS.md, "Uses the tool must not be put to"):

1. **Counting votes or scoring legislators.** District figures are county estimates shared out within counties (E-181, D-269; districts D-081); they say nothing about a member's position or record.
2. **Single-number fiscal or budget scoring.** The tool does not estimate revenue, fees forgone or infrastructure costs, and its results are ranges.
3. **Places, reform types or conditions outside the tested range**: transit-oriented density, very small places, or economic conditions unlike recent years have less support than their ranges suggest.
4. **Reading missing-middle results at face value**: they ran high in the city retrocasts (likely over).
5. **Reading the long-range block or the lock-in stress scenario as a forecast.** Both are context, not estimates.
6. **Reading the result as a forecast of the economy.** Glassbox compares policies under a chosen economy; it does not forecast the cycle.

**How to read the ranges.** Ranges are 80% ranges. <!-- gen:overview_read start -->
Baseline ranges come from the tool's own errors on past years (<span class="n" data-src="hum" data-path="/criteria/0/rows/0/coverage_80" data-rule="pct" data-dp="1">78.0%</span> of county outcomes inside on the origin-safe start years, back-tested on revised historical data).
<!-- gen:overview_read end --> The track record for reforms is small and in-sample; treat reform ranges as less tested than baseline ranges.

---

# 9. Reproducibility

**In plain terms.** Anyone can rebuild every number from public data with a few commands, and every result carries the information needed to rerun it exactly.

- **Commands** (README, "Instructions to replicators"): `make setup` (pinned dependencies: uv.lock, package-lock.json) → `make data` (offline extracts; `make data-live` for full public downloads, no keys) → `make test` (network disabled) → `make app` (Pennsylvania and New Hampshire) or `node cli/run.ts --state <FIPS>` for any state.
- **Every result ships with** Show the math (equation, each input's value, source and vintage), editable assumptions (each with its range and evidence label), and a Reproduce block: run ID, model code hash, assumption versions, data versions with SHA-256 checksums, and the exact command (CLAUDE.md §18).
- **Fixed randomness**: every run uses a recorded seed; the same seed gives identical results, checked by golden tests in two modes (`make golden`, `make golden-ci`).
- **Tests**: unit, golden, economic-invariant, sensitivity and retrocast regression tests run in `make test`; the Rules Gate (`make rules-check`) checks secrets, licences, data terms, personal data, provenance and copy.
- **Records**: every modelling choice is in docs/DECISIONS.md and every tuning change is a pre-registered experiment in validation/experiments.json (hypothesis, expected result and pass/fail rule before the run). AI assistance is disclosed in docs/DISCLOSURES.md and logged per change in docs/AI-USE-LOG.md.
- **Licence**: code under Apache-2.0; every dependency permissive (checked by the Rules Gate, R2); data keep their own terms (NOTICE).
- **Outside replication**: the baseline benchmark table replicates from public Census data with `make replicate` (docs/REPLICATION.md).
- **Freeze**: at the Model Freeze the model code, parameters and fitted values are tagged and the frozen run IDs are listed in the README; afterwards model changes are bug fixes only, each logged with before and after (CLAUDE.md §8, phase 3F) [updates at freeze].
