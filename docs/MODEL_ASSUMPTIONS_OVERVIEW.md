# Glassbox: Model & Assumptions Overview

*An open, glass-box model of housing legislation. Every number traceable.*

**Status:** draft for the Model & Assumptions Overview deliverable (D-171), 2026-10-18. It follows the sections of the official template (docs/MODEL_AND_ASSUMPTIONS.md), with two added sections: Validation and Reproducibility. The long working document, docs/MODEL_AND_ASSUMPTIONS.md, holds the full detail. Each statement here names the record it rests on: a decision (D-), an experiment (E-), an assumption (file:id) or a committed file. Figures marked **[updates at freeze]** will be replaced by figures from the frozen model (Model Freeze target 2026-11-08, D-168).

**Who this is for:** legislators, legislative staff, state housing agencies and analysts. Plain-language summaries come first in each section; technical detail follows.

**How to read a number:** every result is an **80% range** (P10 to P90) with a middle estimate (P50). About 1 in 5 real outcomes should fall outside an 80% range. Every result is **relative to current law**, over **five years, 2027–2031**, and counts **homes authorized by building permits**.

---

## At a glance

**What Glassbox does.** It estimates how many homes a state housing reform is likely to add over five years, compared with current law. It reports a range, never a lone number. It shows the calculation behind every result, lets the user see and change each assumption, and has been tested on past reforms. Pennsylvania is the showcase state (real pending bills) and New Hampshire the second demo state; the same method runs for any state on national data.

**What it does not do.** It does not estimate rents or prices as a measured effect, displacement, who lives in the new homes, or local budgets. More permits is not the same as more affordable homes. **Supply alone is not an affordability policy.**

**Headline results, five years 2027–2031, relative to current law** [updates at freeze]. Source: validation/external_benchmarks.json (production runs; run IDs below the table), rendered in docs/EXTERNAL-BENCHMARKS.md.

| Result | Pennsylvania: 80% range (middle) | New Hampshire: 80% range (middle) | Limits next to the number |
| --- | --- | --- | --- |
| No-reform baseline: homes permitted under current law | 120,694–169,533 (138,620) | 21,278–37,232 (26,678) | Likely too low; it ran about 17% low for the median county in the 2010s back-test (limit 23) |
| ADU benchmark: added homes | 2,077–6,192 (3,655) | 14–47 (25) | NH figure is the increment over its existing ADU law (RSA 674:71–73); ADU uptake is the least certain input |
| Missing-middle benchmark: added homes | 3,636–10,673 (6,536) | 450–1,606 (914) | Ran high in city retrocasts (likely over) |
| Transit-oriented density benchmark: added homes | 4,504–21,203 (12,118) | 26–123 (70) | No back-test of its own; one literature benchmark only (low confidence) |
| Parking benchmark: added homes | 802–5,999 (2,272) | 110–859 (301) | Likely understated, see note |
| Fee benchmark ($50,000 to $25,000 per home): added homes | 4,004–14,666 (7,392) | 611–2,421 (1,167) | Likely understated, see note |
| Fee companion (50% cut of documented or pooled local fees) | 738–3,579 (1,583) | — | Fee levels rest on a small evidence base (limit 30) |

Run IDs: Pennsylvania `ed574c8a9332`, New Hampshire `1f2445a617ed`; the bill runs below add SB 1346 `7756d33297a3` and HB 2185 `402eb15078b4`.

**Note on the parking and fee results.** These two increments are computed as a change applied to the no-reform baseline's homes, so they inherit the baseline's low bias (about 17% for the median county since E-117; limit 23, D-150) and are likely understated by a similar share. The ADU, missing-middle and transit-oriented increments come from eligible lots and uptake, not from the baseline level, so the gap does not carry into them directly.

**Manufactured homes** are not counted in building permits. Every run reports them on a **separate line, "manufactured homes placed (not in permit counts)"**, and never adds them to permit counts or to "new permitted" homes: Pennsylvania about 7,496 placed over five years (80% range 6,417–8,882), New Hampshire about 1,324 (896–1,959) (limit 28; E-088, D-124, E-090, D-125) [updates at freeze].

**The economy.** Glassbox compares policies under a chosen economy; it does not forecast the cycle (D-168). Its baseline did not anticipate past turns in the housing cycle (see Validation), so economic conditions are a setting the user chooses: today the 10-year Treasury shift and the drift of costs against values; a cycle-phase setting is planned (E-134, D-168) [updates at freeze].

---

# 1. Purpose and Scope

**In plain terms.** Glassbox answers one question: *roughly how many more homes are likely to be permitted over five years if a reform passes, compared with current law, statewide and by county, and how sure can we be?* It also shows which assumptions drive each answer and what each bill leaves out.

**Users.** Legislative staff, state housing agencies and analysts who compare housing reforms before a vote or a rule change (docs/MODEL_AND_ASSUMPTIONS.md, "Intended Users").

**Geography.** County estimates summed to the state. District figures share county and place estimates out by population (D-081). The model runs for all 50 states and DC on national data (validation/scorecard.md, all-states health: every scenario runs in 51 of 51 with no impossible values). Pennsylvania and New Hampshire are the demo states (CLAUDE.md §2, D-047).

**Horizon and outcome.** Five years, 2027–2031 (D-019): the latest full permit year is 2025, and no pending Pennsylvania bill can take effect before 2027. The outcome is **net new housing units authorized by building permits** (Census Building Permits Survey), chosen because it is consistent nationally, published monthly with a long history, and the closest observable signal to a policy change (CLAUDE.md §4.1; D-061 for net homes). Permits are not completions: some permitted homes are built late or never.

**Scenarios covered.** The required baseline and **all five** benchmark scenarios of the challenge:

| Benchmark (challenge definition) | How Glassbox runs it |
| --- | --- |
| 1. ADUs: one per single-family parcel, detached or semi-detached, at least 600 sq ft, no added parking | One detached 600 sq ft ADU per single-family detached lot with room, no parking cost (assumptions/benchmarks.yaml) |
| 2. Missing middle: 2–6 homes on single-family parcels, up to 3 stories | Teardown and new 2–6 home building (central 4) on lots in single-family-only zones (assumptions/scenarios.yaml:mm_units_per_project) |
| 3. Transit-oriented density | Higher density within 0.5 mile of a major transit stop (0.25 and 0.75 shown), California's definition of a major stop (D-050, D-053) |
| 4. Parking requirement reduction | Minimums removed for buildings of 2+ homes; builders still provide 60–79% of the spaces once required (D-026) |
| 5. Development fee reduction | Fees cut 50%, from $50,000 to $25,000 per home, plus a companion on documented local fee levels (D-021, E-101) |

**State-specific scenarios.** Four Pennsylvania bills are encoded clause by clause from their printed text (bills/definitions/*.json; D-092, D-093): HB 2186 and SB 1346 (ADUs), HB 2185 (duplexes to quadplexes) and HB 2155 (parking minimums). SB 1346 is presented as **excluding Philadelphia and Pittsburgh**, following the standard reading that the Pennsylvania Municipalities Planning Code does not govern cities of the first and second class; this reading is being confirmed (bills/definitions/sb1346.json). The SB 1346 run removes both cities (`--exclude-places`, D-093).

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

**Key assumptions** (assumptions/*.yaml; ranges as min–max with the central value; literature verdict from docs/EVIDENCE-BASE.md, "Summary").

| Assumption | Range (central) | Label | Rationale | Literature check |
| --- | --- | --- | --- | --- |
| Baseline holds each county's recent permit level (last 3 years) flat; no trend carry-over (baseline.yaml:trend_damping = 0) | fixed | derived (back-test) | Beat a 10-year trend and the last-5-year average in the back-test (D-068, E-034) | K11: persistence deviates, justified (D-106) |
| How much project returns vary within a county (scenarios.yaml:yield_dispersion) | 0.29–2.0 (0.57) | derived | Fitted to California county ADU permits (validation/sigma_calibration.json) | K1: short-run elasticity consistent; long-run deviates, justified (D-106, D-113) |
| Share of projects that pay today (share_penciling_now) | 0.30–0.60 (0.45) | judgment | No published estimate; on the sensitivity panel (D-021) | K1 |
| Small-builder risk premium over the 10-year Treasury (risk_premium_small_builder) | 3.0–4.0 points (3.5) | judgment | Informed by market reports, context only | K9: deviates (n 2), justified |
| California ADU rate, scaled to each place by how well ADUs pay there | 3.0–3.8 per 1,000 single-family detached homes a year (3.2) | derived | Largest observed statewide ADU reform (California HCD reports; D-020); California's own tuning counties now follow their 2022–23 permits (E-100, D-137) | — |
| ADU uptake outside California (adu_transfer_factor_outside_ca; pooled by state and county type, E-100) | 0.25–1.2 (0.65) | derived | Oregon and New Hampshire evidence (D-137) | K4: deviates, justified (D-106) |
| ADU uptake vs home values (adu_uptake_home_value_elasticity) | 0.8–2.5 (1.2) | derived | California county fit (E-011) | K5: deviates (n 1, different quantity), justified |
| ADU county-to-county variation (adu_place_noise_sd) | 0.61 | derived | E-065: **exploratory, not confirmatory** (form chosen after seeing results) | — |
| Middle-housing rate after Portland's 2021 reform (mm_portland_rate_per_1000) | 1–4 homes per 1,000 eligible lots a year (2) | sourced | City of Portland (D-025) | K6: consistent |
| Homes per middle-housing project (mm_units_per_project) | 2–6 (4) | judgment | Challenge definition and Portland | — |
| TOD added homes, share of station-area stock over five years (tod_five_year_share_of_stock) | 0–5% (3.3%) | derived | Auckland and later upzonings (D-050) | K10: consistent |
| TOD market factor: share of mid-rise projects that pay at the anchor (tod_anchor_pencil_share) | 0.35–0.65 (0.5) | judgment | Montgomery Planning (2023); the decisive TOD assumption (D-053) | — |
| Parking spaces required today per home (parking_spaces_required_per_unit) | 1.0–2.0 (1.5) | judgment | No statewide compilation of Pennsylvania minimums | K3: consistent |
| Share of required spaces builders stop building (parking_share_dropped) | 0.21–0.40 (0.30) | sourced | Buffalo and Seattle studies (D-026) | K3: consistent |
| Cost per parking space (parking_cost_per_space) | $5,000–52,000 ($10,000) | derived | Portland and Seattle studies; maximum raised by E-073 | K2: deviates, central value justified |
| Fee benchmark level and cut (benchmarks.yaml) | $50,000 cut by 50% | rule | Challenge specification | — |
| Local fee levels for the companion (assumptions/fees_pooled.json) | pooled by county density class | derived | 34 fee rows from Pennsylvania and Texas (E-101, D-138) | — |
| Demand floor: added homes in weak markets cut by at most about half (demand_absorption_floor) | 0.4–0.6 (0.5) | judgment | No published estimate for this use (D-048) | K8: related quantity deviates, justified |
| Homes built anyway, ADUs (adu_substitution_share) | 4–5% | derived | California and Terner Center evidence | — |
| Homes built anyway, missing middle (mm_substitution_share) | 0–10% (5%) | judgment | — | — |
| Economic conditions: 10-year Treasury shift; cost-versus-value drift (baseline.yaml) | 0 by default | setting | User choice; current Treasury from Federal Reserve H.15 | — |
| Simulated futures and seed (baseline.yaml:draws, seed) | 5,000 draws, seed 20261014 | setting | Same seed gives identical results | — |

Each parameter in assumptions/*.yaml that has a literature table carries an `evidence_table` pointer to it. Where a Glassbox range deviates from the literature, the deviation was either changed by a registered experiment (E-072 to E-075) or justified in D-106.

---

# 3. Data Sources and Cleaning Steps

**In plain terms.** Every input is public and needs no key, account or fee. Data are downloaded from the publisher when the model is built; only small extracts for offline tests are committed. Each download is recorded with its URL, size, SHA-256 checksum and fetch time (data/processed/provenance.json; Rules Gate R6/R7). Full provenance and licences: docs/DATA_PROVENANCE.md and pipeline/sources.yaml (53 registered sources).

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
- **Share that pays**: the probability that a project's yield on cost meets the required return, given local values (FHFA, ACS), costs (permit valuation, BLS PPI, hazard add-ons, fees, parking, financing, land) and the spread of returns within a county (yield_dispersion).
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

Each operative clause of HB 2186, SB 1346, HB 2185 and HB 2155 is classified as modelled, modelled in part, not modelled, or left to municipalities, with the direction the estimate would move if it were modelled and a page-and-line citation (docs/MODEL_AND_ASSUMPTIONS.md, "Bill provisions and what the model runs"). Results [updates at freeze] (validation/external_benchmarks.json):

| Bill | What the run is | Pennsylvania: 80% range (middle) |
| --- | --- | --- |
| HB 2186: ADU by right in every municipality with zoning, Philadelphia and Pittsburgh included (Title 53 reading; Paul, 2026-10-18) | Its own bill run, all ADU types it allows (detached 2,077–6,192, middle 3,655, shown as its own line); bills/results/pa_adu_runs.json (D-175) | 4,546–12,484 (7,722) |
| SB 1346: ADU by right, Philadelphia and Pittsburgh excluded | All ADU types on the lots it reaches (detached 2,034–6,087, middle 3,594); its 14-day clause a separate line | 4,443–12,204 (7,543) |
| HB 2185: duplexes to quadplexes by right, no parking minimums for them | Missing middle capped at four homes, with market parking (`--middle-parking market`) | 4,158–11,196 (7,080) |
| HB 2155: no municipal parking minimums | Parking benchmark unchanged | 802–5,999 (2,272) |

No published projection of any of these bills' effect on homes was found; the only fiscal note (HB 2186) covers state funds only (docs/EXTERNAL-BENCHMARKS.md).

## 4.6 Uncertainty

Each run draws 5,000 futures with a fixed seed (baseline.yaml:draws, seed). Every uncertain parameter is drawn from its stated distribution. The baseline and each scenario share the same draws (paired), so a reform's effect is not mixed up with luck in the baseline. Results are the 10th, 50th and 90th percentiles of the draws. Economic invariants are tested on every build: a fee cut never reduces output, a higher Treasury yield never raises the share that pays, counties sum to the state in every draw, and the same seed gives identical results (CLAUDE.md §4.6; tests/). The check that districts sum to the state is not yet measured (validation/scorecard.md).

## 4.7 What each run reports besides permits

- **Net homes**: new homes permitted plus long-term vacant homes returned to use (a census trend, not a reform effect; limit 21; D-061).
- **Manufactured homes placed (not in permit counts)**: a separate line, never mixed into permits (E-088, D-124).
- **Value gap and binding constraint** for every county: whether the value gap (cost above what a new home sells for), demand or zoning is the binding limit (D-061).
- **Indirect rent and price effects**: a literature-based range, graded **limited**, for counties and the state only. Five years of added homes are 0.01–0.4% of existing homes in PA and NH, so median rent effects are about −0.002% to −0.03%, under $1 a month (E-081, D-117; limit 27).
- **Long-range context to 2040**, outside the five-year horizon and labelled as such (E-094, D-130).

## 4.8 Optional lever scenarios (off by default)

Further reforms run only with a flag, each with its own evidence grade and likely bias: housing on commercial land, minimum-lot-size caps, permit shot clocks and third-party review, single-stair buildings, manufactured and modular housing, and office-to-residential conversion (docs/MODEL_AND_ASSUMPTIONS.md, "Optional lever scenarios"; D-111 to D-128). They are not covered by the calibration card.

**Single-stair buildings** show the cost channel only as the headline: Pennsylvania, under the `mt_sb213` statute variant (a rule from another state applied to Pennsylvania), about 170 added homes over five years (80% range 76–416) [updates at freeze]. The small-lot channel is shown apart as a **possible additional effect, evidence limited** (about 540, 227–1,104); it may overlap the missing-middle and lot-size levers on the same lots and is never added to the headline (D-122, D-126).

---

# 5. Limitations and Known Edge Cases

**In plain terms.** The model is simpler than the real world. The list below gives the limits that matter most for reading a result, each with the way it likely leans: **over** (too high), **under** (too low) or **unknown**. The full register of 36 numbered limits, the lever limits table and the clause-by-clause bill tables are in docs/MODEL_AND_ASSUMPTIONS.md, "Limitations and Known Edge Cases".

**What the tool does not measure.** Rents and prices are only an indirect, literature-based range; displacement, tenure, neighborhood and fiscal effects are not estimated. More permits is not the same as more affordable homes: a reform that adds homes may or may not lower rents or prices for a given household. **Supply alone is not an affordability policy**: the tool counts homes only, and questions about who can afford them need other tools and other data.

**Limits that most affect the headline results:**

| Limit | Likely lean | Record |
| --- | --- | --- |
| **The no-reform baseline runs low in expansions.** It holds a county's recent level flat; across 2011–2024 that ran about 17% low for the median county (rural about 14%, suburban 23%, urban 27%), and in the 2005–2009 bust it ran high. Parking and fee increments inherit the low lean | under (in an expansion) | limit 23; E-058, E-117, D-150 |
| **The baseline omits mortgage-rate lock-in**, which likely matters most for 2027–31 with lock-in near record highs. A stress scenario (not a forecast) moves Pennsylvania net homes by +0.8% to +4.1% | unknown | limit 36; D-162, D-165 |
| **Reform effects cannot yet be told apart from placebos.** No scored retrocast's reform effect separates from its fake-date placebos (0 of 6 cases, 0 of 3 pools); in most cases the expected effect is below what the permit series can detect | unknown | limit 32; E-107, D-147 |
| **Missing middle runs high in city retrocasts**: Minneapolis about 1.4×, Portland about 8× (below its range), Austin about 2.3× over the outcome. Part of the gap is measurement (the scored count covers only 2–4 unit buildings) | over | limits 13, 33; E-074, D-113 |
| **County and place ADU ranges sit too high and are too narrow at the low end.** With the county variation term, out-of-state coverage rose from 18% to 35%, but 48% of outcomes still fall below the range. These E-065 scores are **exploratory, not confirmatory** | over | limit 24; E-060, E-065, D-089 |
| **Outside California, ADU uptake rests on two states' evidence** (Oregon, New Hampshire) | unknown | limit 31; E-100, D-137 |
| **Transit-oriented density has no back-test of its own**; its rate comes from one city's upzoning and a judgment market factor | unknown | limit 14; D-050, D-053 |
| **Undevelopable land is not removed** (steep, wet or flood-prone lots) | over | limit 1 |
| **Land prices are held fixed after upzoning** | over | limit 2 |
| **No conversion or lot-split path for middle housing** (teardown only) | under | limit 5 |
| **No reallocation**: homes are counted where built; building moved from places outside a reform is not subtracted | over (reforming area) | limit 6 |
| **Review procedure is not a setting**: a bill that keeps hearings and one that removes them run the same | unknown | limit 12 |
| **Fee levels rest on 34 rows from two states**; only 5 Pennsylvania rows are complete | unknown | limit 30; E-101 |
| **City ranges are too narrow for low-volume cities** (about 63% inside the 80% range) | ranges too narrow | limit 22; E-056 |
| **Older-owner release ranges: in band on eight held-out states pooled (D-188); the 75+ 50% range a little wide in FL, OH, MN, AZ only** (since E-145, in four fresh states, Vermont, Nebraska, Oklahoma and New Mexico: 65–74 80% range covers 76% of counties, 75+ 50% range 49%; in Florida, Ohio, Minnesota and Arizona, scored leave-one-state-out: 79% and 62%, the 75+ 50% range a little wide against 40–60%; pooled over all eight, which sets the humming status (D-188): 77% and 56%) | unknown | limit 18; E-128, E-132, E-144, E-145 (D-187) |
| **The 2025 federal housing-credit expansion is not in the baseline** | under (subsidized homes from 2026) | limit 34; E-116, D-149 |

**Manufactured homes** are implied from shipments, not counted by state, because Census has published placements by state only through 2013. On 2009–2013 the method matched published state placements within a median 6.5% (limit 28; E-090).

**Policy levers not modelled.** Twelve levers are disclosed rather than run, each with the mechanism it would change and its likely bias, for example environmental review reform (under where review is streamlined) and housing targets with a builder's remedy (under where enforced) (docs/MODEL_AND_ASSUMPTIONS.md, "Policy levers not modeled"; D-104).

**Bill provisions not modelled.** For the four Pennsylvania bills, provisions such as setback and height limits, review-fee caps and connection-fee bans are recorded as not modelled, most of which would raise the estimate if modelled; effective dates and municipal infrastructure conditions would lower it (docs/MODEL_AND_ASSUMPTIONS.md, bill tables). None of the four bills has a municipal opt-out, exemption or sunset clause.

---

# 6. Sensitivity Notes

**In plain terms.** A few inputs move the results far more than the rest. Glassbox names them for each scenario so a reader can judge how much weight to put on a number.

**Parking and fees (global sensitivity, Sobol indices; validation/sensitivity_sobol.json, E-061, D-086).** The total-order index is the share of a result's variance an input is involved in.

| Scenario | Top inputs (total-order share of variance, Pennsylvania; New Hampshire the same to two decimals or within 0.01) |
| --- | --- |
| Parking | spread of project returns (yield_dispersion) 0.43; cost per parking space 0.40; spaces required today 0.12; share of spaces dropped 0.11 |
| Fees | spread of project returns 0.80; share of projects that pay today 0.18; land share of cost 0.03 |

The same top three inputs appeared at two seeds in all 12 state × scenario × configuration panels, in the same order in 10 (validation/sensitivity_sobol.json; docs/HUMMING.md, criterion 7). Several top inputs are judgment values (spaces required today; share of projects that pay today; land share of cost), so the parking and fee results lean on judgment.

**Other scenarios** (one-at-a-time panel, D-027; records named):

- **ADUs**: ADU uptake is the least certain input. Hiding one California county and estimating it from the others misses its ADU permits by a factor of about 1.67 in a typical county (about 3.21 at the 90th percentile; validation/sigma_calibration.json, README).
- **Missing middle**: the top driver is the sourced Portland rate (D-025). Interest rates matter: in the model a one-point rise in the 10-year Treasury cuts five-year missing-middle output by about 28% and ADU output by about 15%; no published estimate was found to check this (limit 25; E-048, D-095).
- **Transit-oriented density**: the market factor is the decisive assumption; the stop radius (0.25, 0.5, 0.75 mile) and the dense-tract cutoff are shown as alternatives (D-053).
- **Baseline**: the decisive structural choice is how far a county's past trend carries forward. In the Sobol panel's fixed future, Pennsylvania's baseline is about 136,000 with no trend carry-over (production) and about 186,500 with full carry-over, both on a 15-year fit window (validation/sensitivity_sobol.json, structural totals). Production uses no carry-over because it beat the trend out of sample (D-068).

**Economic conditions.** The user can shift the 10-year Treasury yield and the drift of costs against values (baseline.yaml settings). Stress tests check that outputs move the right way and stay plausible (14 of 14 pass; validation/stress_tests.md).

---

# 7. Validation: How Well Has It Done?

**In plain terms.** Glassbox has been tested in four ways: on past years with no reform (back-tests), on past reforms run as of their date (retrocasts), against landmark published studies (literature benchmarks), and against eight "humming" criteria. The baseline is well tested; reform effects much less so. Every reform case scored so far was used during tuning, so **none is yet an independent test**. Two fresh cases, Raleigh and Grand Rapids, have been chosen with their outcomes kept sealed and will be pre-registered from the frozen model and scored once [updates at freeze] (D-078; TUNING-PROGRAM freeze criterion 10).

## 7.1 Baseline back-test [updates at freeze]

Eight start years (2010–2014, 2016, 2018, 2019), 23,732 county forecasts in 50 states, scored out of sample with errors clustered by state (E-058, D-085; validation/baseline_benchmarks.json; docs/REPLICATION.md):

- **Accuracy**: the model beats the last-5-year average, last year × 5, a drift and a 10-year trend, and ties the last-3-year average × 5 (mean absolute log error 0.533 against 0.534).
- **Range honesty**: 72.7% of county outcomes and 74.9% of statewide outcomes fell inside the 80% range (target 70–90%). Suburban (65.8%) and urban (61.3%) counties fall short (docs/HUMMING.md, criterion 1 table).
- **Bias**: the median county ran low by +0.184 on the log scale (rural +0.154, suburban +0.256, urban +0.315; + means the model was too low). Over the full housing cycle, start years 2005–2020, the bias is +0.000; it was −0.581 in the 2005–2009 bust (too high) and +0.188 in the 2010s expansion (too low) (validation/baseline_cycle_bias.json, E-108b, D-146). Five tests of cycle signals failed the same way (each fixed the expansion bias but left most of the bust bias), four related tests failed or could not be run, and the series was stopped (D-168). This is why the economy is a user-chosen setting.

An outside economist can replicate this table from public data in about 4 minutes (`make replicate`; docs/REPLICATION.md).

## 7.2 Component checks (validation/scorecard.md) [updates at freeze]

| Component | Result |
| --- | --- |
| Eligible lots, hide-one-county | typical error 4.9%; 79.3% of held-out counties inside the 80% range |
| ADU uptake, hide-one-county (California) | typical miss factor 1.67; bias by county type misses its ±10% target (0.268) |
| Zoning share borrowed from similar places | typical hide-one-state error 0.24 on a 0–1 share (labelled low confidence) |
| Fees, pooled prior | typical hide-one-county error about $3,956 per home |

## 7.3 Retrocasts of past reforms [updates at freeze]

Each case was run as of the reform date with pre-reform data only, pre-registered, pushed and timestamped before scoring (D-083; validation/calibration_card.json). All six are **tuning cases**: the designers saw their outcomes, so they are in-sample.

| Case | Quantity | Forecast 80% range (middle) | Actual | Reading |
| --- | --- | --- | --- | --- |
| California ADU laws, 2017 | ADU permits statewide, 2018–19 | 6,848–22,442 (12,618) | 21,618 | Inside, near the top; middle 1.7× low |
| Minneapolis three-unit and parking rules | homes in 2–4 unit buildings, 2020–24 | 118–1,304 (378) | 266 | Inside; middle about 1.4× high |
| New Hampshire ADU law, 2017 | ADU permits, two towns, 2018–19 (directional only) | 4–39 (14) | 31 | Inside, near the top; middle about 2.1× low |
| Portland Residential Infill Project, 2020 | homes in 2–4 unit buildings, 2021–25 | 992–13,533 (2,508) | 315 | **Below the range**; middle about 8× high |
| Houston minimum lot size, 2013 | homes in 1-unit buildings, city, 2014–18 | 7,891–33,908 (15,653) | 25,422 | Inside; middle about 1.6× low |
| Austin HOME, 2023 | homes in 2–4 unit buildings, 2024–25 (2 of 5 years, directional) | 502–5,319 (1,174) | 507 | Inside at its very bottom; middle about 2.3× high |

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

The project's eight "humming" criteria, generated by `make humming` from committed outputs (docs/HUMMING.md; validation/humming.json): **2 met, 3 not met, 3 not yet measurable.**

| # | Criterion | Status |
| --- | --- | --- |
| 1 | Calibration (80% ranges cover 70–90% on held-out data) | not yet measurable (every gating row inside its band, including the release rows on eight held-out states pooled, D-188; the fresh retrocast and locked-test rows wait for scoring) |
| 2 | Sharpness (beats simple benchmarks on interval score) | not met (retrocasts beat their simple benchmark in 3 of 6) |
| 3 | Skill (beats or ties the best simple benchmark) | met |
| 4 | Bias (within ±10% by county type) | not met (+0.184 overall) |
| 5 | Reform effects | not yet measurable (0 conclusive estimates) |
| 6 | Blind tests | not yet measurable (Raleigh and Grand Rapids not pre-registered or scored) |
| 7 | Robustness | not met (placebos centred in 5 of 9; no case powered to separate from its placebos) |
| 8 | Levers | met (9 of 9 modelled levers pass) |

## 7.6 Calibration card [updates at freeze]

The calibration card (validation/calibration_card.json) collects the retrocast table with tuning and fresh cases marked, the baseline cycle statement ("The baseline does not anticipate turns in the housing cycle"), the lock-in omission, the exploratory checks (E-065 labelled exploratory, not confirmatory) and the literature benchmarks. The published card is rendered from it at the freeze, after the locked county test set is scored once (`make final-accuracy`) and the fresh cases are scored.

---

# 8. Intended Users and Appropriate Use Cases

**Built to answer:**

1. Roughly how many more homes might be permitted over five years if a reform passed, compared with current law, statewide and by county, with a range.
2. Which reforms, or which provisions within a bill, move the estimate most, and which assumptions those differences depend on.
3. What a bill changes and what the model run leaves out, clause by clause, with the bill text each reading rests on.

**Not to be used for** (docs/MODEL_AND_ASSUMPTIONS.md, "Uses the tool must not be put to"):

1. **Counting votes or scoring legislators.** District figures are county and place estimates shared out by population (D-081); they say nothing about a member's position or record.
2. **Single-number fiscal or budget scoring.** The tool does not estimate revenue, fees forgone or infrastructure costs, and its results are ranges.
3. **Places, reform types or conditions outside the tested range**: transit-oriented density, very small places, or economic conditions unlike recent years have less support than their ranges suggest.
4. **Reading missing-middle results at face value**: they ran high in the city retrocasts (likely over).
5. **Reading the long-range block or the lock-in stress scenario as a forecast.** Both are context, not estimates.
6. **Reading the result as a forecast of the economy.** Glassbox compares policies under a chosen economy; it does not forecast the cycle.

**How to read the ranges.** Ranges are 80% ranges. Baseline ranges come from the tool's own errors on past years (72.7% of county outcomes inside on held-out years). The track record for reforms is small and in-sample; treat reform ranges as less tested than baseline ranges.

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
