# P4-VINTAGE-AUDIT.md: what each back-test origin could have known

**Status (2026-10-21, D-245): an audit and relabelling only.** The spec's rule (docs/MODEL-V2-SPEC.md §P4) is that a current file containing a 2008 row is not what was published in 2008. This audit dates every input that production or a scored test reads. It records each input's publication evidence. Each back-test origin and retrocast case is marked as either eligible for strict historical validation or carrying the label **"revised-history diagnostic"**. No registered verdict, score, output or golden changes. After stageV/p0b merged, the labels were also added to validation/eval_contract.json, the humming scorecard and the calibration card (§5); no status, verdict or number changed, and make eval-recompute still matches every number.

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
- **Used by the scored tests:** 395 inputs.
  - **Dated: 395.** By how they are dated:
    - 49 by an external publication date with a URL (a version string or a cited year);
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

## 5. Changes made to validation/eval_contract.json, the humming scorecard and the calibration card (applied after stageV/p0b merged)

1. In `tests.<id>` of validation/eval_contract.json, each of the 8 audited tests has `"vintage": {"register": "validation/vintage_register.json", "label": "revised-history diagnostic", ...}`; the register keys are the contract's own test ids. The ninth test p0b added, e107_placebos, is labelled "not applicable": it is an ex-post effect analysis, not a forecast from an origin.
2. backtest_loo's `data_vintage` (which backtest_rolling and cycle_bias refer to) now names the ACS 2020-2024, Gazetteer 2024 and county-homes tables the back-test reads; their hashes at the stored runs were not recorded, so none is given.
3. Humming scorecard: pipeline/humming.py writes a `vintage` line on criteria 1-4 (validation/humming.json and docs/HUMMING.md, regenerated with make humming); only those lines changed.
4. Calibration card: validation/calibration_card.json has a `vintage_label_retrocasts` line for its retrocast rows.

## 6. Limits of this audit

- **Coarse publication dates.** Where a version string gives only a data period, the release is bounded between the day after the period ends and the access date. Every such bound lies after every origin here, so the labels do not depend on the exact date.
- **Coarse parameter dates.** A parameter's cited year is taken from its source and citation text (the latest year), which is coarse, and is used only when the citation gives a URL. A judgment value, or a cited value with no URL, is dated to the day it was set in this repository, even if it repeats an older figure. Both choices err toward relabelling.
- **Fits dated by their data window.** The builder rule (data through 2004) and the E-176 district fit (2010-2019) count as strict after their data windows, although their model forms were chosen in 2026 after the outcomes were seen.
- **Overstated parameter usage.** Parameter use per retrocast is the set run.ts loads (all top-level assumptions YAMLs, plus the lot-size lever for Houston). Some loaded parameters do not feed the scored quantity, so the parameter counts overstate use. No label depends on this, because the data tables already block every origin.
- **Not covered:** experiments outside the P0 contract (E-137 state-level tests, G1, the market-signals tests, the release back-test). They should be added to the register before any of them is cited as strict.

- **Live golden on this machine (found during this audit).** The live golden runs differed from the committed goldens on the TOD scenario only. The cause is local data, not code: the optional table data/processed/frequent_bus_stops.parquet (GTFS frequent bus stops, D-239/D-241) was missing from this machine's data folder, and cli/run.ts then silently uses rail stations only. With the table the goldens were made with (SHA-256 0632a202394f7b91…, built 2026-10-21) all seven live goldens match. The run files' Reproduce block does not list this table among its data versions, so a missing table could not be seen from a run file. Fixed as a disclosed bug fix (D-247): run files now record the table, and a run without it stops. Published TOD numbers match their run files (R14: 0 problems).

## 7. Raleigh and Grand Rapids: vintage status of the as-of builds

Paul (2026-10-21) asked for this because the blind tests are now the strongest validation evidence. It is built from metadata only:
- each case's committed as-of archive record (validation/retrocasts/<case>/asof_archive.json: table, build status, source, SHA-256);
- the case file's state code;
- the case's overlay ids, dated with the register's rules (`fresh_cases` in validation/vintage_register.json).

No as-of build was run. No output or outcome was opened. No fresh-case value, sealed county-year or locked-set row was read. Both states are under D-157.

Statuses:
- **as-published:** the release used was public on the as-of date (real-time series, the as-of ACS release, or the 2010 Gazetteer);
- **revised-history:** a later release, or today's file;
- **unknown:** no date.

Both builds pass their own as-of checks: the ACS vintage was public on the as-of date, and county permits run through the last released year.

### Raleigh (missing middle, NC), as of 2020-12-31

Of the 22 tables, 8 are as-published and 14 are revised-history; none is unknown. The county-homes table rests on two sources (the as-of ACS and the 2010 Gazetteer), both as-published, so the table below has 9 + 14 rows. One revised-history table, the California ADU table, has no effect on this case. ACS vintage: 2019.

| Table (build status) | Source | Status | Reason | Fix |
|---|---|---|---|---|
| acs5_housing (real_time) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| acs5_housing_2021 (stand_in) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| ca_adu_county_year (truncated_current) | hcd_apr_adu_county | revised-history | today's file cut at the as-of date: later revisions inside | California only: the table is in the build but no North Carolina or Michigan figure reads it (no effect on these cases) |
| climate_zone_county (static) | pnnl_climate_zones_county | revised-history | released 2022-09-30 (after the as-of date 2020-12-31) | IECC 2021 zones published 2022; use the IECC 2015 zone map for a strict build |
| county_housing_units (real_time) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| county_housing_units (real_time) | census_counties_2010 | as-published | released 2012-12-31, before the as-of date | - |
| county_land_area (static) | census_gazetteer_counties | revised-history | released 2024-01-01 (after the as-of date 2020-12-31) | use the 2010 Gazetteer (census_counties_2010, released 2012), already in the repository |
| credit_tightening_annual (real_time) | fed_sloos_credit | as-published | survey responses, never revised; quarters through the as-of date | - |
| flood_insurance_county (stand_in) | openfema_nfip_policies | revised-history | released 2026-09-09 (after the as-of date 2020-12-31) | stand-in of today's premiums; no as-of premium table in the repository |
| hazard_flood_county (static) | fema_nfhl_county | revised-history | released 2026-10-15 (after the as-of date 2020-12-31) | no archived as-of flood layer in the repository; hazard add-ons do not enter the scored 2-4 unit quantity's baseline |
| hazard_seismic_county (static) | usgs_seismic_county | revised-history | released 2026-10-15 (after the as-of date 2020-12-31) | design values change rarely; an as-of ASCE 7-10 query would be needed |
| homeowners_insurance_county (stand_in) | treasury_fio_homeowners_zip | revised-history | released 2025-01-16 (after the as-of date 2020-12-31) | stand-in (2022 premiums, released 2025); no as-of table exists |
| hud_zones_county (static) | hud_mh_zones_county | revised-history | released 2026-09-28 (after the as-of date 2020-12-31) | the rule text (24 CFR 3280.305) was the same on the as-of date; an eCFR point-in-time copy would date it |
| laus_county_annual (truncated_current) | bls_laus_county | revised-history | today's file cut at the as-of date: later revisions inside | LAUS re-benchmarks every year; first-published annual averages would need archived releases (download needed) |
| nri_county (static) | fema_nri_county | revised-history | released 2025-12-18 (after the as-of date 2020-12-31) | NRI v1.20 (2025); the earliest NRI release (2020) postdates any as-of date before 2020; none is in the repository |
| permits_county_annual (real_time) | census_bps_county | as-published | annual county files, final when released; years through the last release before the as-of date | - |
| permits_place_annual (real_time) | census_bps_place | as-published | annual place files, final when released; years through the last release before the as-of date | - |
| ppi_residential_inputs_annual (truncated_current) | bls_ppi_residential_inputs | revised-history | today's file cut at the as-of date: later revisions inside | PPI is revised for four months after release, then fixed: years at least a year before the as-of date are already as first published after revision; a strict build would take the then-current release (download needed) |
| qcew_county_annual (truncated_current) | bls_qcew_county | revised-history | today's file cut at the as-of date: later revisions inside | QCEW keeps annual archives by release; build the as-of table from the files public on the as-of date (download needed) |
| rail_stops (static) | bts_ntm_rail_stops | revised-history | released 2026-03-09 (after the as-of date 2020-12-31) | drop stations opened after the as-of date (opening dates needed; TOD is not scored in either case) |
| tract_housing (real_time) | census_tracts_2010 | as-published | released 2012-12-31, before the as-of date | - |
| treasury_yields_annual (real_time) | treasury_daily_yields | as-published | daily yields, never revised; years through the as-of date | - |
| wildfire_county (static) | usfs_wildfire_county | revised-history | released 2024-01-01 (after the as-of date 2020-12-31) | published 2024; an earlier wildfire risk release (2020) would date it only for as-of dates after its release (download needed) |

**Parameters.** Of the 13 overlay values, 4 cite only sources (with a URL) published before the as-of date. The other 9 were set in this repository in 2026 (judgment, or no dated source with a URL). All 172 production values the overlay does not replace are revised-history (set or tuned in 2026).

**Fits used as is (revised-history):** the eligible-lot and lot-room fits and the zoning layers, built on today's parcels and zoning; and the pooled fees, from schedules dated 2022-2026.

### Grand Rapids (Housing Now, MI), as of 2018-12-17

Of the 22 tables, 8 are as-published and 14 are revised-history; none is unknown. The county-homes table rests on two sources (the as-of ACS and the 2010 Gazetteer), both as-published, so the table below has 9 + 14 rows. One revised-history table, the California ADU table, has no effect on this case. ACS vintage: 2016.

| Table (build status) | Source | Status | Reason | Fix |
|---|---|---|---|---|
| acs5_housing (real_time) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| acs5_housing_2021 (stand_in) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| ca_adu_county_year (truncated_current) | hcd_apr_adu_county | revised-history | today's file cut at the as-of date: later revisions inside | California only: the table is in the build but no North Carolina or Michigan figure reads it (no effect on these cases) |
| climate_zone_county (static) | pnnl_climate_zones_county | revised-history | released 2022-09-30 (after the as-of date 2018-12-17) | IECC 2021 zones published 2022; use the IECC 2015 zone map for a strict build |
| county_housing_units (real_time) | census_acs5_asof | as-published | the ACS 5-year release public on the as-of date (archived build) | - |
| county_housing_units (real_time) | census_counties_2010 | as-published | released 2012-12-31, before the as-of date | - |
| county_land_area (static) | census_gazetteer_counties | revised-history | released 2024-01-01 (after the as-of date 2018-12-17) | use the 2010 Gazetteer (census_counties_2010, released 2012), already in the repository |
| credit_tightening_annual (real_time) | fed_sloos_credit | as-published | survey responses, never revised; quarters through the as-of date | - |
| flood_insurance_county (stand_in) | openfema_nfip_policies | revised-history | released 2026-09-09 (after the as-of date 2018-12-17) | stand-in of today's premiums; no as-of premium table in the repository |
| hazard_flood_county (static) | fema_nfhl_county | revised-history | released 2026-10-15 (after the as-of date 2018-12-17) | no archived as-of flood layer in the repository; hazard add-ons do not enter the scored 2-4 unit quantity's baseline |
| hazard_seismic_county (static) | usgs_seismic_county | revised-history | released 2026-10-15 (after the as-of date 2018-12-17) | design values change rarely; an as-of ASCE 7-10 query would be needed |
| homeowners_insurance_county (stand_in) | treasury_fio_homeowners_zip | revised-history | released 2025-01-16 (after the as-of date 2018-12-17) | stand-in (2022 premiums, released 2025); no as-of table exists |
| hud_zones_county (static) | hud_mh_zones_county | revised-history | released 2026-09-28 (after the as-of date 2018-12-17) | the rule text (24 CFR 3280.305) was the same on the as-of date; an eCFR point-in-time copy would date it |
| laus_county_annual (truncated_current) | bls_laus_county | revised-history | today's file cut at the as-of date: later revisions inside | LAUS re-benchmarks every year; first-published annual averages would need archived releases (download needed) |
| nri_county (static) | fema_nri_county | revised-history | released 2025-12-18 (after the as-of date 2018-12-17) | NRI v1.20 (2025); the earliest NRI release (2020) postdates any as-of date before 2020; none is in the repository |
| permits_county_annual (real_time) | census_bps_county | as-published | annual county files, final when released; years through the last release before the as-of date | - |
| permits_place_annual (real_time) | census_bps_place | as-published | annual place files, final when released; years through the last release before the as-of date | - |
| ppi_residential_inputs_annual (truncated_current) | bls_ppi_residential_inputs | revised-history | today's file cut at the as-of date: later revisions inside | PPI is revised for four months after release, then fixed: years at least a year before the as-of date are already as first published after revision; a strict build would take the then-current release (download needed) |
| qcew_county_annual (truncated_current) | bls_qcew_county | revised-history | today's file cut at the as-of date: later revisions inside | QCEW keeps annual archives by release; build the as-of table from the files public on the as-of date (download needed) |
| rail_stops (static) | bts_ntm_rail_stops | revised-history | released 2026-03-09 (after the as-of date 2018-12-17) | drop stations opened after the as-of date (opening dates needed; TOD is not scored in either case) |
| tract_housing (real_time) | census_tracts_2010 | as-published | released 2012-12-31, before the as-of date | - |
| treasury_yields_annual (real_time) | treasury_daily_yields | as-published | daily yields, never revised; years through the as-of date | - |
| wildfire_county (static) | usfs_wildfire_county | revised-history | released 2024-01-01 (after the as-of date 2018-12-17) | published 2024; an earlier wildfire risk release (2020) would date it only for as-of dates after its release (download needed) |

**Parameters.** Of the 13 overlay values, 2 cite only sources (with a URL) published before the as-of date. The other 11 were set in this repository in 2026 (judgment, or no dated source with a URL). All 172 production values the overlay does not replace are revised-history (set or tuned in 2026).

**Fits used as is (revised-history):** the eligible-lot and lot-room fits and the zoning layers, built on today's parcels and zoning; and the pooled fees, from schedules dated 2022-2026.

**Reading.**
- **As-published:** the inputs behind the scored 2-4 unit permit quantity: county and place permits, Treasury rates, credit conditions and the as-of ACS.
- **Revised-history:** most other tables (employment and price series, static hazard, insurance, climate and transit tables, 2024 land areas), today's lot and zoning fits, and every parameter set in 2026.
- **What that means:** the blind scores, when made, are also "back-tested on revised historical data". They remain the cleanest cases: outcomes sealed, and the scored series as published.
- **Fixes:**
  - Without a download: land area from the 2010 Gazetteer, which is already in the repository.
  - With downloads (not made here): archived releases of the other tables.

## 8. Validation wording changed (D-245)

Every sentence in the Overview, the briefs and the calibration card that said or implied strict as-of validation now says "back-tested on revised historical data", with the reason: some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project.

- **Briefs:** changed in the templates (pipeline/briefs.py) and the generated document blocks (pipeline/doc_blocks.py), then regenerated with `make briefs` and `python -m pipeline.doc_blocks`. brief_check (R14) reports 0 problems.
- **Calibration card:** the `what` line of the baseline back-test row, plus a label line for the retrocast rows.
- **Left unchanged:** the card's "(as-of data)" descriptions of benchmark windows. They describe as-published permit series, so they are accurate.

The changed sentences are listed in the D-245 report.
