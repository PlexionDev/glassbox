/**
 * `make app` (until the web app exists) — run the baseline and the benchmark
 * scenarios for one state and report them.
 *
 * What:   Reads the tables written by `make data`, runs the baseline forecast,
 *         then the ADU, missing-middle, parking and development-fee
 *         benchmarks on the same simulated futures (paired draws), plus the
 *         sensitivity panel; prints a plain-language summary and writes
 *         outputs/run_<state>.json.
 * Why:    The command contract must run the tool end to end; the web app
 *         (Experience phase) calls the same model functions.
 * Inputs: data/processed/{permits_county_annual, acs5_housing,
 *         treasury_yields_annual}.parquet; assumptions/*.yaml.
 * No-inspection states (D-157, validation/no_inspection.json): the JSON is written but the terminal shows a notice
 *         instead of the numbers; GLASSBOX_NO_INSPECT_OVERRIDE=<reason> lifts that for authorised scoring (logged).
 * Output: outputs/run_<fips>.json. The run ID hashes the model code, every
 *         assumption file and every input table, so each number traces to one run.
 * Usage:  node cli/run.ts [--state 42] [--draws N] [--sensitivity-draws N] [--out-dir outputs] [--data-dir data/processed] [--set id=value ...]
 *         Retrocasts (D-072): --as-of YYYY-MM-DD --data-dir data/asof/<case> --refit validation/retrocasts/<case>
 *         [--place <7-digit place> --place-county <5-digit county>] — built and driven by `python -m pipeline.retrocast`.
 */

import { factsFor, OVERRIDE_LABEL, overridingPins, settingsFor, type Settings } from "./override-settings.ts";
import { applyE191, e191Settings, parseE191Rate, type E191Settings } from "./e191-candidate.ts";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, relative, resolve } from "node:path";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetMetadataAsync, parquetReadObjects } from "hyparquet";
import { assertAduTuningRows, loadAduUptakeHoldout } from "./adu-lock.ts";
import { parse as parseYaml } from "yaml";
import { BASE_YEAR as DEMO_BASE_YEAR, DEMO_DRAWS, bedroomMismatch, countyDemographics, districtCountyShares, districtPyramids } from "./demographics-county.ts";
import { isWithdrawn, WITHDRAWN_VARIANTS } from "./withdrawn-variants.ts";
import { RAIL_NOT_AVAILABLE, railAddressOnly, railNoFigure, withdrawalsApplied, withdrawnFeeds, withdrawnTables, WITHDRAWALS_FILE } from "./withdrawn-inputs.ts";
import { basisPlaces, districtIncrements, optOutOutsideShares, placeSplitShares, STATION_AREA_SCENARIOS, stationAreaShares, type E181County } from "./district-increments.ts";
import { LedgerDump } from "./bill-package.ts";
import { loadavg } from "node:os";
import { InputHash, liveCached, liveCodeKey, type CacheStatus } from "./live-cache.ts";
import { HISTORY_NOTE, YearlyCheck, districtYearDraws, plusYears, stateYears, type Allocate, type R as YR } from "./yearly-outputs.ts";
import type { Grid } from "./district-split-e181.ts";
import { impliedResponse as feeResponse } from "./fee-response.ts";
import { noticeFor, suppressTerminal } from "./no-inspection.ts";
import { freshWithoutAdu, noAduStamp } from "./fresh-no-adu.ts";
import { ADU_SIZE_CAPS, attachedLotShares, capBindsShare, conversionHazardParams, sizeCapKeep, withLotShares, type AttachedLotShares, type HomeStock } from "./adu-lots.ts"; // D-440 (E-199)
import { HAZARD_TABLES, loadHazardProfiles, missingHazardTables, unknownProfile, type ProfileMap } from "./hazard-profiles.ts";
import {
  alignCounties,
  BASELINE_METHOD,
  countyFlags,
  drawParameters,
  streamSeed,
  napkinCheck,
  param,
  absorptionDraws,
  channelMultipliers,
  applyConditions,
  conditionMultipliers,
  eligibleLots,
  type EligibilitySettings,
  makeRng,
  sample,
  roomShareCentral,
  zoningShare,
  estimatePersistence,
  get,
  pencilAfterCostRatio,
  reformReach,
  range,
  quantiles,
  runAduBenchmark,
  runBaseline,
  d336Range,
  e188Point,
  normalGap,
  e188StateSeed,
  sizeBand,
  stateShockDraws,
  allocateToCounties,
  runSplitFirst,
  buildGroups,
  runFeeBenchmark,
  runMissingMiddleBenchmark,
  runMinLotSizeScenario,
  LOT_SIZE_ALIASES,
  LOT_SIZE_OWN_IDS,
  runParkingBenchmark,
  runTodBenchmark,
  runCommercialByRight,
  COMMERCIAL_VARIANTS,
  type CommercialVariant,
  runLotSizeCap,
  pooledSplitsPer1000,
  similarityPrior,
  type SplitEvidencePlace,
  type SplitSimilaritySettings,
  LOT_SIZE_CAP_VARIANTS,
  TX_SB15_COVERED_PLACES,
  roundHomes,
  type LotSizeCapVariant,
  runApprovalClock,
  missingOwnStateExclusions,
  clockEffect,
  summarize,
  APPROVAL_CLOCK_VARIANTS,
  type ApprovalClockVariant,
  runSingleStair,
  SINGLE_STAIR_VARIANTS,
  type SingleStairVariant,
  type SingleStairTerms,
  runManufactured,
  MANUFACTURED_VARIANTS,
  placementDraws,
  lihtcDraws,
  type LihtcState,
  splitByShare,
  addDraws,
  type PlacementBaseline,
  type ManufacturedVariant,
  runOfficeConversion,
  OFFICE_CONVERSION_VARIANTS,
  PA_OFFICE_MARKETS,
  pooledRange,
  finiteRange,
  parseOfficeLayers,
  OFFICE_LAYERS,
  OFFICE_LAYER_REGISTER,
  LAYER_TERMS,
  type OfficeLayer,
  type OfficeConversionVariant,
  type OfficeFundedPace,
  type OfficeRentLimits,
  stationAreas,
  tornado,
  varianceShares,
  saltelliDesign,
  sobolIndices,
  inverseCdf,
  discreteChoice,
  type BaselineInput,
  type BaselineSettings,
  type Draws,
  tracing,
  validateAssumptions,
  assertLedgerLaws,
  ledgerStamp,
  overLaw,
  remainingLine,
  withLawLines,
  type LedgerLaw,
  type AssumptionFile,
  type AduCurrentLaw,
  type LocalAduLaw,
  type LocalAduTown,
  type CountyContext,
  type HazardProfile,
  type HazardPrototype,
  type AduCalibration,
  type AduTransferCell,
  admissibleCells,
  logMoments,
  pooledAduTransfer,
  transferDraws,
  densityClass,
  aduSharesApply,
  normalizedAduShares,
  countyTypeLookup,
  medianHomeDensity,
  type ReferenceContext,
  type ValueGapCounty,
  valueGap,
  bindingConstraint,
  extraInsurancePerHome,
  poolTaxRates,
  stateTrend,
  statePremiums,
  trendDraws,
  type InsuranceTrend,
  type TaxRow,
  hazardAddOns,
  hazardCostMultiplier,
  type PermitRecord,
  type Range,
  type ScenarioResult,
  runRentPrice,
  BANDS,
  LONG_RANGE_LABEL,
  LR_FIRST_YEAR,
  LR_LAST_YEAR,
  LR_YEARS,
  SHORT_TERM_LAST_YEAR,
  SPEEDS,
  countyBalance,
  flagOf,
  ownerGap,
  panelNote,
  pSurplusPath,
  releasesPath,
  round0,
  speedMultipliersFrom,
  weightedSum,
  type Flag,
  type LongRangeCounty,
  type LongRangeSettings,
  type Speed,
  RENT_PRICE_LABEL,
  type ScenarioEvidence,
  countyFeeDraws,
  feeCoverage,
  hasDocumentedFees,
  type FeeClass,
  type FeePool,
  aduTypesOnOneLedger,
  checkAduLedgerOnRealInputs,
  type AduLedgerInputs,
  lotsWithRoom,
  homesPerProject,
  // F5 levers (D-387)
  type AduPerLot,
  type OwnerOccupancy,
  ADU_RULES_PARAMS,
  ADU_RULES_DISCLOSURE,
  ADU_RULES_LIMITS,
  OWNER_RULE_READINGS,
  ASSUMPTION_DRIVEN_LABEL,
  aduRulesEvidenceLabel,
  secondUnitFactorDraws,
  ownerRuleFactors,
  type SetbackSetting,
  SETBACK_SETTINGS,
  OFFICIAL_SETBACKS,
  OFFICIAL_STORIES,
  setbackRoomFactorDraws,
  storiesFactorDraws,
  storyCostFactor,
  storyCostShareDraws,
  roomShareWithSetbacks,
  PARKING_CAP_SETTINGS,
  approvalProcessEffect,
  type ApprovalProcessEffect,
  APPROVAL_PROCESS_PARAMS,
  APPROVAL_PROCESS_EVIDENCE_LABEL,
  RELIEF_APPROVAL_ODDS_SETTING,
  DESIGN_COST_PREMIUM_SETTING,
  SINGLE_STAIR_STATUTE_VARIANTS,
  SINGLE_STAIR_LEVER_DISCLOSURE,
  MIN_LOT_SIZE_LEVER,
  drawNestedLotShares,
  reachExclusions,
  HB2185_TIERS,
  type MunicipalPart,
  type CountyHomes,
  type ExcludedPlace,
  type ReachSetting,
  type OptOutSetting,
  optOutExclusions,
  restrictiveTowns,
  municipality,
} from "../model/index.ts";
import { leverRentPrice, leversInRun as leversInRunOf, type LeverEvidence } from "./rent-price-levers.ts";

const { values } = parseArgs({ options: {
  state: { type: "string", default: "42" },
  // Golden tests and profiling (docs/TUNING-PROGRAM.md §1): fewer draws, another output folder. Defaults = production.
  draws: { type: "string" },
  "sensitivity-draws": { type: "string" },
  "out-dir": { type: "string", default: "outputs" },
  // Sensitivity panel (E-028): auto = load the build-time cache, else compute and save it; compute; cache-only; skip.
  sensitivity: { type: "string", default: "auto" },
  // Live use (E-028): adaptive draw count (1,000) and the sensitivity panel from the build-time cache only.
  live: { type: "boolean", default: false },
  "data-dir": { type: "string", default: "data/processed" },
  // Pin assumptions for a what-if (`--set id=value`, repeatable); part of the run ID and the reproduce command.
  set: { type: "string", multiple: true },
  // Demand shock for stress tests (E-032): added to every county's annual job and labour-force growth, e.g. "jobs=-0.02,lf=-0.01".
  "demand-shock": { type: "string" },
  // Lending-tightening shock (E-046): net % of banks tightening per simulated year from the first year after the data, e.g. "60,60".
  "credit-shock": { type: "string" },
  // D-165 "high lock-in" stress scenario (not a forecast, not fitted): mild | central | strong; off by default.
  "stress-lockin": { type: "string" },
  // D-247 (disclosed bug fix): run TOD on rail stations only when data/processed/frequent_bus_stops.parquet is missing.
  // Without this flag a missing table stops the run; with it the run is labelled tod_rail_only and is never published.
  "allow-rail-only-tod": { type: "boolean", default: false },
  // E-134 (D-169) economic condition the user chooses: typical (default; today's production baseline) | expansion |
  // downturn, built from the held-out back-test's 2010-2019 and 2005-2009 start years. A chosen economy, not a forecast.
  economy: { type: "string" },
  // Retrocasts (D-072). As-of date: the data folder must be an as-of build for the same date (asof_manifest.json).
  "as-of": { type: "string" },
  // Per-case refit folder: overlay.yaml (assumption entries replacing or adding to assumptions/*.yaml) and
  // baseline_range_errors.json (range widths from back-tests that end before the cutoff).
  refit: { type: "string" },
  // D-252: a refit overlay that replaces or adds a setting runs only with this flag (a reason); the run is stamped
  // "override settings, not production" and can never be scored, published or recorded as a validation result.
  "override-settings": { type: "string" },
  // City-level run: a place's own permit history for its baseline; lot-based scenarios scaled by the place's share
  // of its county's single-family detached homes (ACS, same vintage).
  place: { type: "string" },
  "place-county": { type: "string" },
  // A city spanning counties (D-102): --place-county is its primary county, whose increment is scaled exactly as for a
  // single-county city; the other counties and the primary county's share of the city's homes are disclosed in the
  // output, not modelled. Without them the run is the single-county run.
  "place-other-counties": { type: "string" },
  "place-primary-share": { type: "string" },
  // City runs scored on 2–4 unit buildings (D-072, Minneapolis): the place baseline counts units in 2–4 unit buildings
  // (BPS units_2 + units_34); missing middle adds its gross new-building units, parking its uplift on that baseline.
  "place-structure": { type: "string" },
  // Which components a city's with-reform 2–4 total includes (default both): a reform without a parking change
  // (Grand Rapids) leaves parking out.
  "place-components": { type: "string", default: "missing_middle,parking" },
  // D-288 (Phase B): with --place-structure 2-4 and both components, also report the package on the shared-lot rules
  // (P2.1 J5: middle projects in a package with the parking repeal price market parking) as a labelled diagnostic block;
  // the with-reform total and every other figure are unchanged, so registered retrocast records reproduce as before.
  // No default, so a run without it records nothing new (panel flags and the sensitivity cache key stay as before).
  "shared-lots-diagnostic": { type: "boolean" },
  // D-367 (combined bills): write this run's per-county, per-draw lot inputs and increments under each economy to this
  // folder (cli/bill-package.ts), so bills from separate runs can be combined on one lot ledger. Reading only: it is not
  // in the run ID, the reproduce command or the sensitivity key, and no figure in the run file changes. Needs --economy.
  "ledger-dump": { type: "string" },
  // D-439 (model version 6, E-198): the state's law ledger (bills/ledger/<abbr>.json) inside the current-law path.
  // "ledger" (the default) adds each applied law's remaining ramp through its lever; "none" is the trend alone.
  // Never applied as of a past date or for one place (retrocasts and place runs keep the trend alone).
  "baseline-laws": { type: "string" },
  // D-275 (A3): a fresh case whose as-of California ADU table is truncated_current (D-255) runs without the ADU
  // component (cli/fresh-no-adu.ts); stamped in the run's provenance and part of the run ID.
  "fresh-without-adu": { type: "boolean", default: false },
  // Sobol panel (E-061, D-086): write first- and total-order indices for the parking and fee scenarios to this path and
  // exit (production settings only; precomputed by cli/sobol.ts, never computed live).
  sobol: { type: "string" },
  "sobol-n": { type: "string", default: "1024" },
  "sobol-n-max": { type: "string", default: "16384" },
  // Retrocast scoring years (D-072), e.g. "2018-2019": state totals over those years, summed draw by draw, for the
  // baseline and each scenario (net increments), plus gross ADUs permitted (before substitution).
  "score-years": { type: "string" },
  // Retrocasts scored on towns (D-101): "<county FIPS>=<weight>,…", each weight the towns' share of that county's
  // single-family detached homes; adds the weighted gross ADUs over the scoring years (needs --score-years).
  "score-weights": { type: "string" },
  // E-105 (D-142): recent-level anchor settings for a what-if or a candidate check, a JSON file
  // { "all": { weight, pooling_k, drift?: { rural, suburban, urban } } }; overrides assumptions/baseline.yaml's
  // anchor_* entries and enters the run ID. Absent (and no anchor_* entries) = no anchor.
  "baseline-anchor": { type: "string" },
  // E-121 (D-155): price-to-cost cycle drift for a candidate check, a JSON file { "all": { "<county FIPS>": g } }: an annual
  // log drift per county (a place takes its county's; unlisted: 0) on top of the baseline anchor (weight 0 if none);
  // enters the run ID. Absent = production.
  "baseline-cycle-drift": { type: "string" },
  // E-115 (D-148): centre of each county's simulated futures, mean (production) or median (shocks median-matched to the
  // recent level, model/src/baseline.ts centre "median"); overrides assumptions/baseline.yaml's centre_on_median entry
  // (1 = median) and enters the run ID. Absent (and no entry) = mean.
  "baseline-centre": { type: "string" },
  // E-120 (D-154): metro-first candidate for a what-if or a candidate check: the pools file written by
  // cli/baseline-backtest.ts --write-metro-pools (k, share errors, aggregate widths; its delineations file). The state's
  // county panel is forecast by aggregate (a metro area's counties in the state; the non-metro remainder) and allocated
  // to counties (model/src/metroFirst.ts); city series (--place) are unchanged. Enters the run ID. Absent = production.
  "baseline-metro": { type: "string" },
  // E-152 (D-200): 1-4 and 5+ units forecast separately (model/src/splitFirst.ts), the 5+ series pooled by state and
  // allocated by shares: the pools file written by cli/baseline-backtest.ts --write-split-pools (k, 5+ share errors).
  // County panels only (city series unchanged). Enters the run ID. Absent = production.
  "baseline-split": { type: "string" },
  // E-188 (D-326) freeze-4 champion, OFF by default (production stays at freeze-3 until the freeze-4 adoption, which
  // switches it on only if the E-188 gate passes): the production pools file written by pipeline/e188_pools.py production
  // (validation/baseline_range_errors_e188.json, built only after a PASS). County panels only; enters the run ID.
  "baseline-e188": { type: "string" },
  // E-189 (D-337): write the baseline's yearly quantiles (p05-p95) for every county and the state, reporting from the first
  // year after the data (2026 for data through 2025), and exit before scenarios. Reporting only: no model code, setting or
  // assumption changes; production runs never pass it. The frozen E-189 forecasts are built with it (pipeline/e189_forecasts.py).
  "e189-forecast": { type: "string" },
  // E-191 (D-346, not registered): the candidate arm of the missing-middle uptake refit, OFF by default: production's
  // mm_portland_rate_per_1000 at mode r (triangular r/2, r, 2r); stamped "E-191 candidate arm, not production" (never
  // published or scored outside E-191); enters the run ID (cli/e191-candidate.ts).
  "e191-mm-rate": { type: "string" },
  // D-336 (Paul, 2026-11-07, "Adopt register"): the range layer of the current-law baseline. Default: assumptions/baseline.yaml
  // range_model_d336 (0 = freeze-3 ranges, production since D-345, the E-189 fallback; 1 = D-336: freeze-3 medians with the
  // E-188 ranges from validation/baseline_range_errors_d336.json, a diagnostic arm only). "freeze3" or "d336" overrides it.
  // E-200 (D-441, model version 6): range_model_e200 1 (default) widens the ranges by the scales in
  // validation/e200/range_scales.json; "e200" asks for it, "freeze3" gives freeze-5's own ranges (the registered fallback).
  // County panels only; enters the run ID.
  "baseline-ranges": { type: "string" },
  // E-200 (D-441): with --e189-forecast only, the window whose scales are applied (h1_5 matches a 2026 window; h2_6 is the
  // published ranges' window, the arm the October check judges). Default: the run's own window.
  "e200-window": { type: "string" },
  // D-451: leave out the long-range reporting block, which is built for the 2027 to 2031 window only (a run whose window
  // starts in another year, such as the October 2026 note's law parts); enters the run ID with the flags.
  "no-long-range": { type: "boolean" },
  // E-119 (D-153): eligible-lot ranges with a between-state term and partial pooling (on) or the pooled
  // hide-one-county errors (off); overrides assumptions/eligibility.yaml's eligible_lot_state_pooling entry if present
  "lot-state-pooling": { type: "string" },
  // Overlay file name inside --refit (default overlay.yaml); retrocasts use a second one for a diagnostic run.
  overlay: { type: "string", default: "overlay.yaml" },
  // Bill overlays (bills/, D-093). Municipalities a reform excludes, as <7-digit place>:<5-digit county>, comma-separated
  // (e.g. SB 1346: 4260000:42101,4261000:42003): each county's lot-based and cost-change increments are scaled by the
  // share of its homes outside them (ACS, table acs5_place_housing). Omitted = every municipality.
  "exclude-places": { type: "string" },
  // Parking for missing-middle buildings (D-093): "required" (default, today's minimums) or "market" (minimums removed,
  // e.g. HB 2185: builders provide the parking scenario's spaces built anyway).
  "middle-parking": { type: "string", default: "required" },
  // Minimum-lot-size scenario (E-071, off unless given): the 5-digit FIPS of the reference county whose small-lot rate
  // the scenario borrows; every ls_* parameter must come from the refit overlay (none is in assumptions/*.yaml).
  "lot-size": { type: "string" },
  // Housing allowed by right on commercial land (P1 lever 1, E-078, D-111; off unless given): tx (SB 840-style), fl
  // (Live Local-style, 40% set-aside) or sb6 (allowed use, not by right). Its parameters are in
  // assumptions/levers/commercial_by_right.yaml, read only with this flag.
  "commercial-by-right": { type: "string" },
  // Statewide minimum-lot-size caps / starter homes (P1 lever 2, E-079, D-114; off unless given): tx_sb15, me_ld1829,
  // ks_sb418 or id_s1352 (statute register variants). Its parameters are in assumptions/levers/lot_size_caps.yaml,
  // read only with this flag. Generalises the case-only --lot-size scenario (E-071) with each county as its own reference.
  "lot-size-cap": { type: "string" },
  // Permit shot clocks / deemed approval and third-party review (P1 lever 3, E-080, D-116; off unless given): wy_hb2,
  // az_sb1353, ks_sb418, ks_hb2088, ks_sb418_hb2088 (Kansas's two clock laws as one line, D-375), ga_sb447 (statute
  // register variants, new 1-unit homes) or pa_sb1346 (PROPOSAL: the pending
  // bill's 14-day ADU clause, on the ADU benchmark). Its parameters are in assumptions/levers/approval_clocks.yaml,
  // read only with this flag. Adds an approval_clock_scenario block; no other output changes.
  "approval-clock": { type: "string" },
  // ADU bill headline (D-175 ruling, Paul 2026-10-18; off unless given): "all_types" adds adu_all_types_scenario, the ADU
  // benchmark plus the ADU-types variant summed draw by draw per county and year (the headline of a bill that allows every
  // ADU type, HB 2186 and SB 1346), and its increment under each economy. Reporting only: no other output changes.
  "adu-headline": { type: "string" },
  // ADU bills on attached one-family lots (D-440, E-199; off unless given; needs --adu-headline all_types): "on" adds
  // rowhouse and twin lots (ACS B25024 one-unit attached) as a second lot pool with the ADU types possible on them
  // (model/src/aduLots.ts); a bill that reaches only single-family detached lots (SB 1346) leaves it off. Pennsylvania only.
  "adu-attached-lots": { type: "string" },
  // The size limit an ADU bill lets a municipality tie to the house (D-440, E-199; off unless given; needs
  // --adu-headline all_types): hb2186 (half the house or 850 sq ft, basement and attic floors exempt) or sb1346 (half the
  // house or 1,250 sq ft). Parameters in assumptions/version6/adu_bill_lots.yaml, read only with this flag or the one above.
  "adu-size-cap": { type: "string" },
  // Single-stair buildings (P1 lever 4, E-086, D-122; off unless given): mt_sb213, nh_sb282, co_hb1273, tn_sb2834,
  // tx_sb2835 or id_h706 (statute register variants; small apartment buildings). Its parameters are in
  // assumptions/levers/single_stair.yaml, read only with this flag. Adds a single_stair_scenario block; no other output changes.
  "single-stair": { type: "string" },
  // Manufactured and modular housing (P1 lever 5, E-087, D-123; off unless given): road301 (federal chassis rule,
  // Pub. L. 119-101 Sec. 301), va_hb655 or id_h800 (zoning parity, what-ifs outside those states) or ut_sb168 (statewide
  // modular code). Its parameters are in assumptions/levers/manufactured_housing.yaml, read only with this flag. Adds a
  // manufactured_housing_scenario block; no other output changes.
  "manufactured": { type: "string" },
  // Manufactured homes placed (E-088, D-124): every run except --as-of reports them on their own line beside net homes,
  // never in permit counts. This flag drops the line; it exists for the test that permit fields are byte-identical with
  // and without it (tests/python/test_mh_placements.py).
  "without-placements-line": { type: "boolean", default: false },
  // Federal LIHTC expansion (E-116, D-149): NOT ADOPTED, off by default. With this flag (state runs, not --as-of) a
  // separate labelled line "federal LIHTC expansion (current law from 2026)" is added beside net homes, never in permit
  // counts or the baseline number; it needs validation/lihtc_expansion.json from pipeline/lihtc_expansion.py, which is
  // not committed: on the reachable HUD extract its credits-to-homes conversion is not valid (D-149).
  "lihtc-line": { type: "boolean", default: false },
  // Input file for --lihtc-line (default validation/lihtc_expansion.json); the guard test points it at the audit copy.
  "lihtc-line-file": { type: "string" },
  // Office-to-residential conversion with public gap funding (P1 lever 7, E-091, D-127; off unless given): market (no
  // public money), cap_pdcp (gap grant capped at the Pittsburgh programme's average award), budget_pdcp (a five-year
  // budget the size of its committed awards) or full_gap (every gap closed: upper bound). Pennsylvania only (downtown
  // Pittsburgh; Center City Philadelphia withdrawn by D-342, OC_WITHDRAWN); other states get a "not estimated" block. Its parameters are in
  // assumptions/levers/office_conversion.yaml, read only with this flag. Adds an office_conversion_scenario block and a
  // separate net-homes line, "homes from office conversion (not new-construction permits)"; no other output changes.
  "office-conversion": { type: "string" },
  // E-092 (D-128): subsidy layers for --office-conversion: none (default), all, or a comma list of fed_htc, pa_htc,
  // lihtc, lerta (federal and Pennsylvania historic credits, 4% LIHTC on a 40% set-aside, Pittsburgh's Downtown LERTA).
  "office-conversion-layers": { type: "string" },
  // F5 levers (D-387; docs/f5-wiring/*.md). None has a default: absent = the official setting, and an explicit official
  // setting is the same run (normalised away below), so no published run, panel key or run ID changes.
  // D-384: ADUs per lot (0, 1 official, 2) and owner occupancy (barred official, may-require); assumptions/levers/adu_rules.yaml.
  "adu-per-lot": { type: "string" },
  "owner-occupancy": { type: "string" },
  // D-382: ADU setbacks (local official, bill-4ft, none) and the missing-middle story limit (1, 2, 3 official, 4);
  // assumptions/levers/lot_fit.yaml.
  setbacks: { type: "string" },
  "max-stories": { type: "string" },
  // D-383: cap on parking spaces a town may require per home (0 official, 0.5, 1, 2); assumptions/levers/parking_cap.yaml.
  "parking-cap": { type: "string" },
  // D-385: by right (official) or a hearing, with the approval odds (0.5 to 0.95, default 0.8); objective design
  // standards (official) or local review, with the design cost premium (0 to 0.08, default 0.02);
  // assumptions/levers/approval_process.yaml.
  "by-right": { type: "string" },
  "relief-odds": { type: "string" },
  "design-standards": { type: "string" },
  "design-premium": { type: "string" },
  // D-381: where the reform applies: statewide (official), a municipal population (5000, 10000, 20000, or another whole
  // number), hb2185 (HB 2185 section 602(d), missing middle only) or counties:<5-digit>,...; Pennsylvania only.
  "reach-population": { type: "string" },
  "reach-district-share": { type: "string" },
  // D-378: frequent bus stops that count for TOD: rail (rail only), 10, 15 (official), 20 or 30 minutes peak headway.
  "tod-stops": { type: "string" },
  // D-388 opt_out (docs/f5-wiring/I.md): none (official), no-floor or floor; the share of reached single-family lots in
  // towns that opt out (0 to 0.7 in the app, default 0.25), the floor credit (0 to 0.5, default 0.2, with floor only),
  // the restrictive-town weight (1 to 4, default 2; sensitivity runs) and the selection seed (1, 2 or 3; always in the
  // run key with an opt-out); assumptions/levers/opt_out.yaml.
  "opt-out": { type: "string" },
  "opt-out-share": { type: "string" },
  "floor-credit": { type: "string" },
  "opt-out-weight": { type: "string" },
  "opt-out-seed": { type: "string" },
} });
const stateFips = values.state!.padStart(2, "0");
// D-439: the state's ledger laws (bills/ledger, built by bills/law_ledger.py from official records). A scenario flag that
// names the same lever setting as an applied law is refused: that setting is already current law in this state.
const LAW_MODE = values["baseline-laws"] ?? "ledger";
if (!["ledger", "none"].includes(LAW_MODE)) throw new Error(`--baseline-laws ${LAW_MODE}: ledger or none`);
const LEDGER_REGISTER = JSON.parse(readFileSync("bills/ledger/benchmark_register.json", "utf8")) as { states: Record<string, { fips: string; ledger: string | null }> };
const LEDGER_PATH = Object.values(LEDGER_REGISTER.states).find((s) => s.fips === stateFips)?.ledger ?? null;
// The committed offline samples hold the ledger levers' inputs for the states they cover (New Hampshire's two laws read the
// Florida commercial-land anchor rows, the national risk index and the national insurance row; pipeline/make_fixtures.py),
// so a fixture run carries the ledger exactly as a live run does.
const LAWS_ON = LAW_MODE === "ledger" && !values["as-of"] && !values.place && !values.sobol && LEDGER_PATH !== null;
const LEDGER_TEXT = LAWS_ON ? readFileSync(LEDGER_PATH!, "utf8") : "";
const LEDGER_DOC = LAWS_ON ? JSON.parse(LEDGER_TEXT) as { laws: (LedgerLaw & { reach: string; mandate: string })[]; rule: { text: string; start_years: number[] } } : undefined;
const LEDGER_LAWS: LedgerLaw[] = (LEDGER_DOC?.laws ?? []).filter((l) => l.treatment === "applied");
assertLedgerLaws(LEDGER_LAWS);
const lawVariant = (flag: string) => LEDGER_LAWS.find((l) => l.lever_flag.flag === flag)?.lever_flag.value;
for (const l of LEDGER_LAWS) if ((values as Record<string, unknown>)[l.lever_flag.flag] === l.lever_flag.value)
  throw new Error(`--${l.lever_flag.flag} ${l.lever_flag.value}: already current law in this state's baseline (${l.law}; bills/ledger). Run without the flag (its part is in baseline_laws), or with --baseline-laws none for the trend alone`);
if (values["single-stair"] !== undefined && lawVariant("single-stair")) throw new Error("--single-stair: this state's baseline already applies a single-stair law; a second variant on the same lever is not supported (use --baseline-laws none)");
// D-387: an explicit official F5 lever setting is the run without the flag (same figures, same run ID, same panel key).
// Numeric settings compare as numbers (0.0, 3.0, 0.80 are official); the hearing odds, review premium and district
// share at their defaults are the run without the flag too.
const F5_OFFICIAL: Record<string, string | number> = {
  "adu-per-lot": 1, "owner-occupancy": "barred", setbacks: "local", "max-stories": 3, "parking-cap": 0, "by-right": "by_right",
  "design-standards": "objective", "reach-population": "statewide", "tod-stops": 15, "relief-odds": 0.8, "design-premium": 0.02, "reach-district-share": 0,
  "opt-out": "none", "opt-out-share": 0.25, "floor-credit": 0.2, "opt-out-weight": 2,
};
// D-396 minor 2: the opt-out companions are refused without an opt-out at any value, the official value included, so
// the presence of each flag is read before official values are normalised away.
const OPT_GIVEN = Object.fromEntries(["opt-out-share", "floor-credit", "opt-out-weight", "opt-out-seed"].map((k) => [k, (values as Record<string, unknown>)[k] !== undefined])) as Record<string, boolean>;
for (const [k, off] of Object.entries(F5_OFFICIAL)) {
  const x = (values as Record<string, unknown>)[k];
  if (typeof x !== "string") continue;
  const same = typeof off === "number" ? x.trim() !== "" && Number.isFinite(Number(x)) && Number(x) === off : x.trim() === off;
  if (same) delete (values as Record<string, unknown>)[k];
  else if (typeof off === "number" && Number.isFinite(Number(x))) (values as Record<string, unknown>)[k] = String(Number(x)); // one spelling per setting
}
// D-388: with an opt-out the selection seed is always in the run key (seed 1 included), so the three seed runs differ.
if (values["opt-out"] !== undefined && values["opt-out-seed"] === undefined) (values as Record<string, unknown>)["opt-out-seed"] = "1";
if (values["opt-out-seed"] !== undefined) (values as Record<string, unknown>)["opt-out-seed"] = String(Number(values["opt-out-seed"]));
const REFERENCE_FIPS = "06"; // California: sibling evidence for the ADU scenario
const ADU_TRANSFER_CELLS = "validation/adu_transfer.json"; // E-100: out-of-state ADU evidence cells (aggregates)
const MM_REFERENCE_GEOID = "41051"; // Multnomah County, OR (Portland): sibling for missing middle
const CBR_PARAMS = "assumptions/levers/commercial_by_right.yaml"; // P1 lever 1 (E-078): read only with --commercial-by-right
const FLORIDA_FIPS = "12"; // Live Local: the commercial-land lever's anchor (E-078)
const LSC_PARAMS = "assumptions/levers/lot_size_caps.yaml"; // P1 lever 2 (E-079): read only with --lot-size-cap
const SPLIT_EVIDENCE = "validation/split_rate_evidence.json"; // E-102: places with split counts and the similarity settings (read only with --lot-size-cap)
const FEE_POOL = "assumptions/fees_pooled.json"; // E-101 (D-138): pooled fee prior by density class + local fee evidence
const INSURANCE_TREND = "assumptions/insurance_trend.json"; // E-136 (D-176): 2022→2024 homeowners-premium growth by state (pipeline/insurance_trend.py)
const RP_PARAMS = "assumptions/reporting/rent_price.yaml"; // W6 rent-and-price block (E-081): reporting only, own draws
const LR_PARAMS = "assumptions/reporting/long_range.yaml"; // long-range context block (E-094): reporting only, own draws
const SLK_PARAMS = "assumptions/reporting/stress_lockin.yaml"; // D-165 high lock-in stress scenario: read only with --stress-lockin
const FMR_CROSSCHECK = "validation/w6/hud_fmr_county.json"; // HUD FMR at county internal points (cross-check only)
const ACL_PARAMS = "assumptions/levers/approval_clocks.yaml"; // P1 lever 3 (E-080): read only with --approval-clock
const ADU_LOTS_PARAMS = "assumptions/version6/adu_bill_lots.yaml"; // D-440 (E-199): read only with --adu-attached-lots or --adu-size-cap
const ADU_LOT_STOCK = "assumptions/adu_lot_stock.json"; // D-440 (E-199): AHS floor area and attached-home shares (pipeline/adu_lot_stock.py)
const SST_PARAMS = "assumptions/levers/single_stair.yaml"; // P1 lever 4 (E-086): read only with --single-stair
const OPT_PARAMS = "assumptions/levers/opt_out.yaml"; // D-388 opt_out: read only with --opt-out
const LF_PARAMS = "assumptions/levers/lot_fit.yaml"; // D-382 setbacks and max_stories: read only away from official
const LF_BINS = "validation/lot_size_cap_bins.json"; // D-382: the lot bins lot_fit.yaml's shares come from (run ID)
const PC_PARAMS = "assumptions/levers/parking_cap.yaml"; // D-383 parking_per_home: settings only (no draws)
const REACH_PARTS = "data/frozen/census_cousub_reach/cousub_reach_pa.csv"; // D-381 reach_population
const REACH_COUNTIES = "data/frozen/census_cousub_reach/cousub_reach_county_pa.csv";
// D-378 tod_frequency texts (adapters/national/gtfs_frequent_stops.py RAIL_ONLY_LABEL and PENNSYLVANIA_NOTE; the register's disclosure).
const TOD_RAIL_ONLY_LABEL = "TOD counts rail stations only (lever tod_frequency, setting 'rail only'): no bus stop counts. A user setting, not the D-247 fallback for a missing bus table (--allow-rail-only-tod).";
const TOD_PENNSYLVANIA_NOTE = "SEPTA and Pittsburgh Regional Transit bus feeds are excluded under their terms; in Pennsylvania rail only, 10 and 15 minutes give the same result, and looser settings add stops in smaller systems only.";
// D-383 (coordinator ruling, 2026-11-10): every result read through parking_share_dropped carries this label and limits line.
const PARKING_EVIDENCE = {
  evidence_label: "disagrees with published evidence: see limits",
  evidence_limit: "Two checks give different answers on the share of required parking spaces builders drop when a minimum is removed. The earlier evidence check (docs/EVIDENCE-BASE.md) compared the full assumed range, 0.21 to 0.40, with the published range and called it consistent. The lever check (docs/F4-LEVER-DESIGN.md) compares the model's middle 80% of draws, 0.229 to 0.381, with the published centre, 0.400, and spread (Buffalo 0.205, Seattle 0.400, Champaign 0.540); that band leaves out the centre and is narrower than the published spread. So the model likely assumes builders drop fewer spaces than the evidence suggests, and the parking results likely run low. The assumption is not re-tuned; every result read through this share carries the label \"disagrees with published evidence\".",
};
// D-387 (coordinator ruling): the TOD comparison with K10 fails at every frequency setting, 15 minutes included, so every
// TOD result carries the label and this limits line, with no re-tune.
const TOD_EVIDENCE = {
  evidence_label: "disagrees with published evidence: see limits",
  evidence_limit: "Five studies of upzonings near transit and in high-income areas found added homes over about five years of 0 to 4.5% of the homes already there, with a median of 2.4%. In Pennsylvania's official run the model's middle 80% of outcomes is about 0.5% to 2.4% of station-area homes, which sits below that median and is narrower than the studies' spread. So the TOD results likely run low. The assumption is not re-tuned; every TOD result carries the label \"disagrees with published evidence\".",
};
const PARKING_CAP_DISCLOSURE = "A partial cap saves only the spaces between the cap and what builders would build anyway. One representative project per county and draw gives a kink where the cap meets builders' own choice.";
/** D-387: a lever's disclosure and bias from the register (levers/f4/levers_f4.yaml), read only when the lever is set. */
const registerDisclosure = (id: string): { limit: string; bias: string } => {
  const reg = parseYaml(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; disclosure: { limit: string; bias: string } }[] };
  const l = reg.levers.find((x) => x.id === id);
  if (!l) throw new Error(`lever register: no entry ${id}`);
  return { limit: l.disclosure.limit, bias: l.disclosure.bias };
};
const TOD_FREQUENCY_DISCLOSURE = "Looser frequency rules add bus stops whose areas take a rate measured mostly around rail and citywide upzonings; Los Angeles's bus-defined incentive areas showed no permitted-home effect.";
// D-381: the register's disclosure (levers/f4/levers_f4.yaml reach_population.disclosure.limit), bias under.
const REACH_DISCLOSURE = "HB 2185's thresholds are applied with 2020 census population and Census land area by municipality, as the bill reads; if a zoning district's own density were meant instead, more lots would qualify (shown as a sensitivity up to half of the excluded lots).";
const SINGLE_STAIR_STATE_FIPS: Record<string, string> = { MT: "30", NH: "33", CO: "08", TN: "47", TX: "48", ID: "16" }; // register id prefix → state
const MHL_PARAMS = "assumptions/levers/manufactured_housing.yaml"; // P1 lever 5 (E-087): read only with --manufactured
const MH_SHIPMENTS = "validation/manufactured_shipments.json"; // Census MHS shipments to states (pipeline/mh_shipments.py)
const MH_PLACEMENTS = "validation/manufactured_placements.json"; // Census MHS placements line (pipeline/mh_placements.py; E-088)
const LIHTC_LINE = "validation/lihtc_expansion.json"; // federal LIHTC expansion line (pipeline/lihtc_expansion.py; E-116)
const OC_PARAMS = "assumptions/levers/office_conversion.yaml"; // P1 lever 7 (E-091): read only with --office-conversion
const OC_STOCK = "validation/office_stock.json"; // removal record of the office aggregates (pipeline/office_stock.py; D-334, D-342)
// D-342 (2026-11-07): markets of model/src/officeConversion.ts PA_OFFICE_MARKETS that are not estimated, with the reason.
const OC_WITHDRAWN: Record<string, string> = {
  philadelphia: "D-342: Center City Philadelphia is not estimated. Its convertible floor area and acquisition price came from the City of Philadelphia's OPA property data, whose Terms of Use prohibit commercial use without the City's prior written permission, so the data and the market's parameters are removed (validation/office_stock.json).",
};
const OC_RENTS = "validation/downtown_rents.json"; // ACS B25111 downtown rents behind oc_rent_month_* (pipeline/downtown_rents.py; E-092)
const TOD_ANCHOR_GEOID = "24031"; // Montgomery County, MD: strong-market anchor for the TOD market factor (D-053)
const SENSITIVITY_DRAWS = values["sensitivity-draws"] ? Number(values["sensitivity-draws"]) : 1000; // tornado re-runs use fewer draws; same seed
const OUT_DIR = values["out-dir"]!;
/** D-226: the alternative sigma shape tested in E-166 (not adopted), used only as a sensitivity dimension. */
const SIGMA_SHAPE_ALT = { type: "lognormal" as const, median: 0.57, sdlog: 0.55 };
const creditShock = (values["credit-shock"] ?? "").split(",").filter(Boolean).map(Number);
if (creditShock.some((x) => !Number.isFinite(x))) throw new Error("--credit-shock: comma-separated numbers (net % tightening per year)");
const demandShock = Object.fromEntries([["jobs", 0], ["lf", 0], ...(values["demand-shock"] ?? "").split(",").filter(Boolean).map((kv) => { const [k, x] = kv.split("="); if ((k !== "jobs" && k !== "lf") || !Number.isFinite(Number(x))) throw new Error(`--demand-shock ${kv}: use jobs=<rate>,lf=<rate>`); return [k, Number(x)]; })]) as { jobs: number; lf: number };
// D-165: the high lock-in stress scenario at one fixed setting: mild = the end of each range nearest no effect, strong =
// the far end, central = the mode. Releases x release multiplier x share-to-market multiplier; baseline x (1 + uplift).
const SLK = ((): { level: string; release: number; market: number; uplift: number } | undefined => {
  const level = values["stress-lockin"];
  if (level === undefined) return undefined;
  if (values["as-of"]) throw new Error("--stress-lockin: a stress scenario for current runs only; not combined with --as-of");
  if (!["mild", "central", "strong"].includes(level)) throw new Error(`--stress-lockin ${level}: use mild, central or strong`);
  const f = parseYaml(readFileSync(SLK_PARAMS, "utf8")) as AssumptionFile;
  const errs = validateAssumptions(f, SLK_PARAMS);
  if (errs.length) throw new Error(errs.join("\n"));
  const at = (id: string, nearNoEffect: "min" | "max") => {
    const d = param(f, id).distribution as { type: string; min: number; mode: number; max: number };
    if (d.type !== "triangular") throw new Error(`${id}: the stress needs a triangular range`);
    const far = nearNoEffect === "min" ? "max" : "min";
    return level === "central" ? d.mode : level === "mild" ? d[nearNoEffect] : d[far];
  };
  const out = { level, release: at("sl_release_rate_multiplier", "max"), market: at("sl_share_to_market_multiplier", "max"), uplift: at("sl_new_construction_uplift", "min") };
  if (!(out.release > 0 && out.release <= 1 && out.market > 0 && out.market <= 1 && out.uplift >= 0 && out.uplift < 0.5)) throw new Error(`--stress-lockin: settings out of bounds ${JSON.stringify(out)}`);
  return out;
})();
// E-134 (D-169): economic conditions from validation/economy_conditions.json (pipeline/economy_conditions.py; read only
// with --economy). typical = production (no shift, production widths); expansion / downturn = each county's draws x
// exp(the phase's median back-test error for its county type), ranges from the phase's own errors of that type.
const ECON_FILE = "validation/economy_conditions.json";
const ECONOMIES = ["typical", "expansion", "downturn"] as const;
type Economy = (typeof ECONOMIES)[number];
const ECON_TYPES = ["rural", "suburban", "urban"] as const;
type EconCondition = { label: string; shift_by_type: Record<string, number>; start_years?: number[]; median_signed_log_error_before?: number;
  by_type?: Record<string, { n: number; shift: number; width_errors: number[] }> };
type EconFile = { framing: string; transformation: string; increments: string; experiment: string; decision: string;
  source_rows: { rows_file_sha256: string; file_checked_against: string }; conditions: Record<Economy, EconCondition> };
const ECON = ((): { chosen: Economy; f: EconFile; widths: Map<Economy, Map<string, Float64Array>> } | undefined => {
  const e = values.economy;
  if (e === undefined) return undefined;
  if (!(ECONOMIES as readonly string[]).includes(e)) throw new Error(`--economy ${e}: use typical, expansion or downturn`);
  if (values["as-of"] || values.refit || values.place || values["baseline-metro"] || values["baseline-cycle-drift"] || values["baseline-split"] || values.sobol) {
    throw new Error("--economy: current state runs only (not with --as-of, --refit, --place, --baseline-metro, --baseline-cycle-drift or --sobol)");
  }
  const f = JSON.parse(readFileSync(ECON_FILE, "utf8")) as EconFile;
  const widths = new Map<Economy, Map<string, Float64Array>>();
  for (const c of ECONOMIES) {
    const k = f.conditions?.[c];
    if (!k) throw new Error(`${ECON_FILE}: condition ${c} missing`);
    for (const t of ECON_TYPES) {
      const sh = k.shift_by_type?.[t];
      if (typeof sh !== "number" || !Number.isFinite(sh) || (c === "typical" && sh !== 0)) throw new Error(`${ECON_FILE}: ${c} shift for ${t} must be a finite number (0 for typical)`);
    }
    if (c === "typical") continue;
    const m = new Map<string, Float64Array>();
    for (const t of ECON_TYPES) {
      const w = k.by_type?.[t]?.width_errors;
      if (!w || w.length < 2 || w.some((x, i) => !Number.isFinite(x) || (i > 0 && x < w[i - 1]!))) throw new Error(`${ECON_FILE}: ${c} width errors for ${t} must be sorted finite numbers`);
      m.set(t, Float64Array.from(w));
    }
    widths.set(c, m);
  }
  return { chosen: e as Economy, f, widths };
})();
const ECONOMY: Economy = ECON?.chosen ?? "typical";
// E-135 (D-173): the downturn is paired with the E-043 recession stress path (pipeline/stress_tests.py
// STRESSES["recession"]; tests/test_economy_stress.py keeps the two equal) for the mechanisms that do not read the
// baseline: the ADU benchmark (and its other types), missing middle and TOD. The baseline already carries the historical
// downturn, so the stress does not touch it (nor the parking and fee increments, computed on baseline homes); the
// credit shock enters the baseline channel only, so it has no effect here. Expansion has no stress path.
const DOWNTURN_STRESS = { treasuryShiftPp: -1, riskPremiumUp: 0.02, constructionSpreadUp: 0.02, costToValueDriftPct: 1, jobs: -0.01, lf: -0.005, creditShock: [60, 60] } as const;
const DOWNTURN_STRESS_LABEL = "downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship";
/** D-444: the plain on-screen line when the national rail stop layer is missing (no codes, no dashes). */
const RAIL_MISSING_LIMIT = "Rail stations are missing: the national map of rail stops could not be read from an allowed source, so this estimate counts homes near frequent bus stops only. Homes near rail stations are left out, so the range reads low wherever rail service runs. A county with no frequent bus stops in the data shows no figure: Not available yet: rail stop data missing.";
/** D-444, Paul (2026-11-30): where the state has no frequent bus stops in the data either, so nothing can be counted: no figure. */
const RAIL_MISSING_NONE_LIMIT = `${RAIL_NOT_AVAILABLE}. The national map of rail stops could not be read from an allowed source, and this state has no frequent bus stops in the data, so no station areas can be counted and no figure is shown until rail stop data is back. That is a gap in the data, not a finding that homes near transit would not be added.`;
/** D-447 (Paul, 2026-12-01): rail stops come from the NTD Facility Inventory; a state whose rail stations the inventory lists
 *  by street address only (no map coordinates, never geocoded) has no rail stops, which reads like the withdrawn layer. */
/** Paul's ruling (2026-11-30, "Pennsylvania and any state in the same position"; D-448): a state with rail whose stops are
 *  all missing shows no transit figure at all, not a bus-only one, which would understate it. */
const RAIL_ADDRESS_ONLY_NONE_LIMIT = `${RAIL_NOT_AVAILABLE}. The National Transit Database lists this state's rail stations by street address only, without map coordinates, so no rail station area can be counted. A figure from frequent bus stops alone would understate the estimate, so no figure is shown until rail stop data is back. That is a gap in the data, not a finding that homes near transit would not be added.`;
/** D-447: where some of a state's rail stations are listed by address only, the plain line that says how many are left out. */
const railPartialLimit = (addressOnly: number, stations: number) => `${addressOnly.toLocaleString("en-US")} of this state's ${stations.toLocaleString("en-US")} rail stations in the National Transit Database are listed by street address only, without map coordinates, so they are left out and the range reads low near them.`;
const STRESS_APPLIES_TO = ["adu_benchmark", "adu_types_variant", "missing_middle_benchmark", "tod_benchmark (with its radius and definition variants)"] as const;
// E-135 amendment 1 (D-173): opt-in lever increments that do not read the baseline also take it under downturn.
const LEVER_STRESS_APPLIES_TO = ["commercial_by_right_scenario (every variant)", "manufactured_housing_scenario: chassis channel (road301; absorption)", "office_conversion_scenario (every variant and cross-check)"] as const;
const stressTag = (appliesTo: string) => ({ label: DOWNTURN_STRESS_LABEL, experiment: "E-135", decision: "D-173", applies_to: appliesTo });
const DOWNTURN_STRESS_IDS = ["treasury_10y_shift_pp", "risk_premium_small_builder", "construction_rate_spread", "cost_to_value_drift_pct"];
// Every --economy run computes the downturn entry, so none takes its own values for the stress settings.
if (ECON && ((values.set ?? []).some((x) => DOWNTURN_STRESS_IDS.includes(x.split("=")[0]!)) || values["demand-shock"] || values["credit-shock"])) {
  throw new Error(`--economy: the downturn sets the E-043 recession stress path itself (E-135); not with --set ${DOWNTURN_STRESS_IDS.join(", ")}, --demand-shock or --credit-shock`);
}
const underEconomy = (c: Economy) => `under ${c === "expansion" ? "an" : "a"} ${c} economy`;
const UNDER = underEconomy(ECONOMY); // every CLI result carries it (E-134)
const LIVE_DRAWS = 1000; // live recompute; published ranges use the production count (baseline.yaml draws)
// D-254: run flags already in the sensitivity cache key in their own form (state, draws, pins, shocks, economy), or that
// cannot change the panel (where files go, the cache mode, live serving). Every other flag is hashed into the key.
const SENS_KEY_ACCOUNTED = new Set(["state", "draws", "sensitivity-draws", "set", "demand-shock", "credit-shock", "economy", "out-dir", "data-dir", "sensitivity", "live", "ledger-dump"]);
// D-254: the run flags a sensitivity panel depends on, in one canonical form. A panel records the flags of the run that
// built it (computed_for); every run records its own (reproduce.panel_flags). R14 (tools/brief_check.py) requires the two
// to agree in every published run, so a panel built by another run can never be published again.
const PANEL_FLAGS = JSON.stringify(Object.entries(values).filter(([k, v]) => !["out-dir", "data-dir", "sensitivity", "live", "ledger-dump"].includes(k) && v !== undefined && !(k === "economy" && v === "typical"))
  .sort(([a], [b]) => (a < b ? -1 : 1)));
const SENS_MODE = values.live && values.sensitivity === "auto" ? "cache-only" : values.sensitivity!;
if (!["auto", "compute", "cache-only", "skip"].includes(SENS_MODE)) throw new Error(`--sensitivity ${SENS_MODE}: use auto, compute, cache-only or skip`);
const COST_YEARS = 5; // recent years of permit valuations used for cost scalers
const DATA = values["data-dir"]!;
// G0 (D-206, E-157): the metro and split pools are built from every back-test origin 2010-2019 (outcomes to 2024), so an
// as-of run would read outcomes after its cutoff.
if (values["baseline-e188"] && (values["as-of"] || values.refit || values.place || values["baseline-metro"] || values["baseline-split"] || values["baseline-cycle-drift"] || values["baseline-anchor"] || values["baseline-centre"] || values.economy)) {
  throw new Error("--baseline-e188: a current county-panel run only (not with --as-of, --refit, --place, --baseline-metro, --baseline-split, --baseline-cycle-drift, --baseline-anchor, --baseline-centre or --economy)");
}
if (values["as-of"] && (values["baseline-metro"] || values["baseline-split"])) throw new Error("--as-of: --baseline-metro and --baseline-split pools are fitted on outcomes to 2024 (after any as-of cutoff); not allowed (D-206)");
/** State ADU laws already in force, by state FIPS → their parameters in scenarios.yaml (D-052). */
const ADU_CURRENT_LAW: Record<string, { label: string; ownerOccupancyShare: string; parkingShare: string; inForceFrom: string }> = {
  "33": { label: "New Hampshire RSA 674:71–73 (2016 law as amended by HB 577, 2025)", ownerOccupancyShare: "nh_adu_owner_occupancy_share", parkingShare: "nh_adu_parking_required_share", inForceFrom: "2017-06-01" },
};
// As-of mode (D-072): the folder's manifest must match the date asked for, and an as-of folder is never read by accident.
const ASOF_MANIFEST = `${DATA}/asof_manifest.json`;
const asOf = values["as-of"]
  ? (JSON.parse(readFileSync(ASOF_MANIFEST, "utf8")) as { case_id: string; as_of_date: string; last_year: Record<string, number>; tables: Record<string, { status: string; note: string }> })
  : undefined;
if (asOf && asOf.as_of_date !== values["as-of"]) throw new Error(`--as-of ${values["as-of"]}: ${ASOF_MANIFEST} is built as of ${asOf.as_of_date}`);
if (!asOf && existsSync(ASOF_MANIFEST)) throw new Error(`${DATA} is an as-of build (${ASOF_MANIFEST}); pass --as-of`);
if (asOf && !values.refit) throw new Error("--as-of needs --refit <folder>: production fits (range errors, uptake levels) use data after the cutoff");
if (!!values.place !== !!values["place-county"]) throw new Error("--place and --place-county go together");
const PLACE_OTHER_COUNTIES = (values["place-other-counties"] ?? "").split(",").filter(Boolean);
const PLACE_PRIMARY_SHARE = values["place-primary-share"] === undefined ? undefined : Number(values["place-primary-share"]);
if ((PLACE_OTHER_COUNTIES.length > 0) !== (PLACE_PRIMARY_SHARE !== undefined)) throw new Error("--place-other-counties and --place-primary-share go together");
if (PLACE_OTHER_COUNTIES.length && !values.place) throw new Error("--place-other-counties needs --place");
if (PLACE_OTHER_COUNTIES.some((g, i) => !/^\d{5}$/.test(g) || g === values["place-county"] || PLACE_OTHER_COUNTIES.indexOf(g) !== i)) throw new Error(`--place-other-counties ${values["place-other-counties"]}: distinct 5-digit county FIPS other than --place-county`);
if (PLACE_PRIMARY_SHARE !== undefined && !(PLACE_PRIMARY_SHARE > 0 && PLACE_PRIMARY_SHARE < 1)) throw new Error(`--place-primary-share ${values["place-primary-share"]}: the primary county's share of the city's homes, in (0, 1)`);
// D-101: an as-of run dated before a state's ADU law took effect runs without it (the law is the reform being forecast).
/** Local implementation tracker (W4, D-109): today's municipal ADU rules for a state with no state ADU law. Read for
 *  state runs of today's data only: an as-of run (retrocast) uses no tracker, since it records today's rules. */
interface TrackerTown { geoid: string; name: string; county: string; place_geoid?: string | null; sf_detached: number; renter_share_detached: number;
  adu: { status: "adopted" | "partial" | "not_adopted" | "unknown"; occupancy: string; parking_spaces_required: number | null } }
interface TrackerFile { state: string; label: string; parking_unknown_spaces: number; county_sf_detached: Record<string, number>; municipalities: TrackerTown[] }
const TRACKER_PATH = `assumptions/local_implementation/${stateFips}.json`;
const TRACKER_TEXT = existsSync(TRACKER_PATH) && !values["as-of"] ? readFileSync(TRACKER_PATH, "utf8") : "";
const TRACKER = TRACKER_TEXT ? (JSON.parse(TRACKER_TEXT) as TrackerFile) : undefined;
if (TRACKER && TRACKER.state !== stateFips) throw new Error(`${TRACKER_PATH}: state ${TRACKER.state} is not ${stateFips}`);
const aduLawInForce = (st: string) => !!ADU_CURRENT_LAW[st] && !(asOf && asOf.as_of_date < ADU_CURRENT_LAW[st]!.inForceFrom);
const SCORE_WEIGHTS = values["score-weights"] ? new Map(values["score-weights"].split(",").map((kv, i, all) => {
  const parts = kv.split("="), [g, w] = parts;
  if (parts.length !== 2 || !/^\d{5}$/.test(g ?? "") || !(Number(w) > 0 && Number(w) <= 1)) throw new Error(`--score-weights ${kv}: use <5-digit county FIPS>=<weight in (0, 1]>`);
  if (all.findIndex((x) => x.split("=")[0] === g) !== i) throw new Error(`--score-weights: county ${g} listed twice`);
  return [g!, Number(w)] as [string, number];
})) : undefined;
if (SCORE_WEIGHTS && !values["score-years"]) throw new Error("--score-weights needs --score-years");
if (values["exclude-places"] && values.place) throw new Error("--exclude-places applies to state runs, not --place city runs");
if (values["exclude-places"] && values["as-of"]) throw new Error("--exclude-places is not supported with --as-of (its place counts are today's ACS release)");
if (!["required", "market"].includes(values["middle-parking"]!)) throw new Error(`--middle-parking ${values["middle-parking"]}: use required or market`);
const MARKET_PARKING = values["middle-parking"] === "market";
const EXCLUDE = (values["exclude-places"] ?? "").split(",").filter(Boolean).map((x) => {
  const [place, county] = x.split(":");
  if (!place || !county || !/^\d{7}$/.test(place) || !/^\d{5}$/.test(county)) throw new Error(`--exclude-places ${x}: use <7-digit place>:<5-digit county>`);
  return { place, county };
}).sort((a, b) => a.place.localeCompare(b.place)); // canonical order: the same set gives the same run ID
if (values["place-structure"] && (!["2-4", "1"].includes(values["place-structure"]) || !values.place)) throw new Error("--place-structure: 2-4 or 1, with --place");
// D-444: variants whose statute text came only from a page the access gate refuses are withdrawn (cli/withdrawn-variants.ts).
const WITHDRAWN = WITHDRAWN_VARIANTS;
const withdrawn = isWithdrawn;
for (const [flag, w] of Object.entries(WITHDRAWN)) {
  const v = values[flag as keyof typeof values];
  if (typeof v === "string" && w.variants.includes(v)) throw new Error(`--${flag} ${v}: withdrawn: the statute text (${w.why}) came from a page the access gate refuses, so the variant is not run`);
}
if (values["commercial-by-right"] !== undefined && !["fl", "sb6"].includes(values["commercial-by-right"])) throw new Error(`--commercial-by-right ${values["commercial-by-right"]}: fl or sb6`);
if (values["commercial-by-right"] !== undefined && (values["as-of"] || values.place)) throw new Error("--commercial-by-right: not with --as-of or --place (today's parcel counts and statutes; state runs only)");
if (values["lot-size-cap"] !== undefined && !Object.keys(LOT_SIZE_CAP_VARIANTS).includes(values["lot-size-cap"])) throw new Error(`--lot-size-cap ${values["lot-size-cap"]}: ${Object.keys(LOT_SIZE_CAP_VARIANTS).filter((x) => !withdrawn("lot-size-cap", x)).join(", ")}`);
if (values["lot-size-cap"] !== undefined && (values.place || values["lot-size"])) throw new Error("--lot-size-cap: county and state results only (not with --place or the case-only --lot-size)");
if (values["approval-clock"] !== undefined && !Object.keys(APPROVAL_CLOCK_VARIANTS).includes(values["approval-clock"])) throw new Error(`--approval-clock ${values["approval-clock"]}: ${Object.keys(APPROVAL_CLOCK_VARIANTS).join(", ")}`);
if (values["approval-clock"] !== undefined && (values.place || values["as-of"])) throw new Error("--approval-clock: county and state results only (not with --place or --as-of)");
// E-083: SB 1346's clause covers Planning Code municipalities only; a Pennsylvania run must carry its exclusions.
if (values["approval-clock"] !== undefined) {
  const t = APPROVAL_CLOCK_VARIANTS[values["approval-clock"] as ApprovalClockVariant];
  const miss = missingOwnStateExclusions(t, stateFips, EXCLUDE.map((e) => `${e.place}:${e.county}`));
  if (miss.length) throw new Error(`--approval-clock ${values["approval-clock"]} in state ${stateFips}: add --exclude-places ${t.ownStateExclusions!.places.join(",")} (${t.ownStateExclusions!.reason})`);
}
if (values["single-stair"] !== undefined && !Object.keys(SINGLE_STAIR_VARIANTS).includes(values["single-stair"])) throw new Error(`--single-stair ${values["single-stair"]}: ${Object.keys(SINGLE_STAIR_VARIANTS).filter((x) => !withdrawn("single-stair", x)).join(", ")}`);
if (values["single-stair"] !== undefined && (values.place || values["as-of"])) throw new Error("--single-stair: county and state results only (not with --place or --as-of)");
// D-387 F5 levers: settings and the combinations each wiring note refuses (docs/f5-wiring/*.md).
if (values["single-stair"]?.startsWith("pa_whatif_") && stateFips !== "42") throw new Error(`--single-stair ${values["single-stair"]}: a Pennsylvania what-if row (--state 42 only)`);
if (values["lot-size-cap"]?.startsWith("pa_cap_") && stateFips !== "42") throw new Error(`--lot-size-cap ${values["lot-size-cap"]}: a Pennsylvania what-if row (--state 42 only)`);
const F5_ADU_PER_LOT = values["adu-per-lot"] === undefined ? undefined : Number(values["adu-per-lot"]) as AduPerLot;
if (F5_ADU_PER_LOT !== undefined && ![0, 2].includes(F5_ADU_PER_LOT)) throw new Error(`--adu-per-lot ${values["adu-per-lot"]}: 0, 1 (official) or 2`);
const F5_OWNER: OwnerOccupancy | undefined = values["owner-occupancy"] === undefined ? undefined : values["owner-occupancy"] === "may-require" ? "towns may require" : (() => { throw new Error(`--owner-occupancy ${values["owner-occupancy"]}: barred (official) or may-require`); })();
const F5_SETBACKS: SetbackSetting | undefined = values.setbacks === undefined ? undefined
  : ({ "bill-4ft": SETBACK_SETTINGS[1], none: SETBACK_SETTINGS[2] } as Record<string, SetbackSetting>)[values.setbacks] ?? (() => { throw new Error(`--setbacks ${values.setbacks}: local (official), bill-4ft or none`); })();
const F5_STORIES = values["max-stories"] === undefined ? undefined : Number(values["max-stories"]);
if (F5_STORIES !== undefined && ![1, 2, 4].includes(F5_STORIES)) throw new Error(`--max-stories ${values["max-stories"]}: 1, 2, 3 (official) or 4`);
const F5_PARKING_CAP = values["parking-cap"] === undefined ? undefined : Number(values["parking-cap"]);
if (F5_PARKING_CAP !== undefined && !(PARKING_CAP_SETTINGS as readonly number[]).includes(F5_PARKING_CAP)) throw new Error(`--parking-cap ${values["parking-cap"]}: ${PARKING_CAP_SETTINGS.join(", ")} (0 official)`);
const F5_HEARING = values["by-right"] === undefined ? false : values["by-right"] === "hearing" ? true : (() => { throw new Error(`--by-right ${values["by-right"]}: by_right (official) or hearing`); })();
const F5_REVIEW = values["design-standards"] === undefined ? false : values["design-standards"] === "local_review" ? true : (() => { throw new Error(`--design-standards ${values["design-standards"]}: objective (official) or local_review`); })();
if (values["relief-odds"] !== undefined && !F5_HEARING) throw new Error("--relief-odds: only with --by-right hearing");
if (values["design-premium"] !== undefined && !F5_REVIEW) throw new Error("--design-premium: only with --design-standards local_review");
const F5_ODDS = values["relief-odds"] === undefined ? undefined : Number(values["relief-odds"]);
// Odds 1 is the neutral check run of docs/f5-wiring/E.md (check 2), outside the app's range; the run file says so.
if (F5_ODDS !== undefined && !((F5_ODDS >= RELIEF_APPROVAL_ODDS_SETTING.range[0] && F5_ODDS <= RELIEF_APPROVAL_ODDS_SETTING.range[1]) || F5_ODDS === 1)) throw new Error(`--relief-odds ${values["relief-odds"]}: ${RELIEF_APPROVAL_ODDS_SETTING.range.join(" to ")} (1 only for the neutral check run)`);
const F5_PREMIUM = values["design-premium"] === undefined ? undefined : Number(values["design-premium"]);
if (F5_PREMIUM !== undefined && !(F5_PREMIUM >= DESIGN_COST_PREMIUM_SETTING.range[0] && F5_PREMIUM <= DESIGN_COST_PREMIUM_SETTING.range[1])) throw new Error(`--design-premium ${values["design-premium"]}: ${DESIGN_COST_PREMIUM_SETTING.range.join(" to ")}`);
const F5_APPROVAL = F5_HEARING || F5_REVIEW;
// D-388 opt_out
const F5_OPT = values["opt-out"] === undefined ? undefined : ({ "no-floor": "no-floor", floor: "floor" } as Record<string, "no-floor" | "floor">)[values["opt-out"]] ?? (() => { throw new Error(`--opt-out ${values["opt-out"]}: none (official), no-floor or floor`); })();
for (const k of ["opt-out-share", "floor-credit", "opt-out-weight", "opt-out-seed"]) if (OPT_GIVEN[k] && !F5_OPT) throw new Error(`--${k}: only with --opt-out no-floor or floor (refused at any value, D-396)`);
if (OPT_GIVEN["floor-credit"] && F5_OPT !== "floor") throw new Error("--floor-credit: only with --opt-out floor (refused at any value, D-396)");
const F5_OPT_SHARE = values["opt-out-share"] === undefined ? undefined : Number(values["opt-out-share"]);
if (F5_OPT_SHARE !== undefined && !(F5_OPT_SHARE >= 0 && F5_OPT_SHARE <= 1)) throw new Error(`--opt-out-share ${values["opt-out-share"]}: 0 to 1 (the app offers 0 to 0.7)`);
const F5_FLOOR = values["floor-credit"] === undefined ? undefined : Number(values["floor-credit"]);
if (F5_FLOOR !== undefined && !(F5_FLOOR >= 0 && F5_FLOOR <= 0.5)) throw new Error(`--floor-credit ${values["floor-credit"]}: 0 to 0.5 (a floor of 1 keeps the whole reform, which is no opt-out)`);
const F5_OPT_WEIGHT = values["opt-out-weight"] === undefined ? undefined : Number(values["opt-out-weight"]);
if (F5_OPT_WEIGHT !== undefined && !(F5_OPT_WEIGHT >= 1 && F5_OPT_WEIGHT <= 4)) throw new Error(`--opt-out-weight ${values["opt-out-weight"]}: 1 to 4`);
const F5_OPT_SEED = values["opt-out-seed"] === undefined ? 1 : Number(values["opt-out-seed"]);
if (![1, 2, 3].includes(F5_OPT_SEED)) throw new Error(`--opt-out-seed ${values["opt-out-seed"]}: 1, 2 or 3`);
if (F5_OPT && (values.place || values["as-of"])) throw new Error("--opt-out: county and state results only (not with --place or --as-of; the town tracker is not read as of a date)");
if (F5_OPT && stateFips !== "42") throw new Error("--opt-out: Pennsylvania only (the county-subdivision table and the town tracker are frozen for Pennsylvania only)");
// freeze-5 (D-396 Minor 1): an opt-out on HB 2185's own 602(d) reading is nested in each tier; the district reading
// (--reach-district-share above 0) stays refused in model/src/exclusions.ts optOutExclusions (coordinator ruling 3, D-388).
if (F5_OPT && values["ledger-dump"]) throw new Error("--opt-out: not with --ledger-dump (combined bills stay at official settings)");
const F5_ADU_RULES = F5_ADU_PER_LOT !== undefined || F5_OWNER !== undefined;
const F5_LOT_FIT = F5_SETBACKS !== undefined || F5_STORIES !== undefined;
const F5_REACH = values["reach-population"];
const F5_TOD = values["tod-stops"];
if (F5_OWNER && ADU_CURRENT_LAW[stateFips]) throw new Error(`--owner-occupancy may-require: not in a state with a current-law ADU path (${ADU_CURRENT_LAW[stateFips]!.label}); the register keeps that path unchanged`);
if (F5_TOD !== undefined && !["rail", "10", "20", "30"].includes(F5_TOD)) throw new Error(`--tod-stops ${F5_TOD}: rail, 10, 15 (official), 20 or 30`);
if (F5_TOD !== undefined && values["as-of"]) throw new Error("--tod-stops: an as-of run reads no bus table (today's feeds postdate every cutoff); only the official 15 minutes");
if (values["reach-district-share"] !== undefined && F5_REACH !== "hb2185") throw new Error("--reach-district-share: only with --reach-population hb2185");
const F5_DISTRICT_SHARE = values["reach-district-share"] === undefined ? 0 : Number(values["reach-district-share"]);
if (!(F5_DISTRICT_SHARE >= 0 && F5_DISTRICT_SHARE <= 0.5)) throw new Error(`--reach-district-share ${values["reach-district-share"]}: 0 to 0.5`);
if (F5_REACH !== undefined && stateFips !== "42") throw new Error("--reach-population: Pennsylvania only (the county-subdivision table is frozen for Pennsylvania only)");
for (const [on, flag] of [[F5_ADU_RULES, "--adu-per-lot / --owner-occupancy"], [F5_LOT_FIT, "--setbacks / --max-stories"], [F5_PARKING_CAP !== undefined, "--parking-cap"], [F5_APPROVAL, "--by-right / --design-standards"], [F5_REACH !== undefined, "--reach-population"]] as const) {
  if (on && (values.place || values["as-of"])) throw new Error(`${flag}: county and state results only (not with --place or --as-of)`);
}
// Combined bills (cli/bill-package.ts) build official ADU actions only, so lever settings are not put on the ledger.
if ((F5_ADU_RULES || F5_APPROVAL || F5_SETBACKS) && values["ledger-dump"]) throw new Error("--adu-per-lot, --owner-occupancy, --setbacks, --by-right and --design-standards: not with --ledger-dump (combined bills stay at official settings)");
// D-385: the lot ledger (all ADU types on one ledger, D-288) carries no odds, deterrence or review split.
if (F5_APPROVAL && values["adu-headline"]) throw new Error("--by-right hearing and --design-standards local_review: not with --adu-headline all_types (the shared lot ledger carries no approval odds, deterrence or review split); use the detached ADU benchmark");
if (F5_APPROVAL && F5_ADU_RULES) throw new Error("--by-right / --design-standards with --adu-per-lot / --owner-occupancy: not combined (untested)");
if (F5_APPROVAL && F5_STORIES !== undefined) throw new Error("--by-right / --design-standards with --max-stories: not combined (untested)");
// freeze-5 (HB 2185's official run is its 602(d) reading): --max-stories with the tiers is allowed; model/src/benchmarks.ts
// chooses the story form inside each tier at that tier's homes allowed (a height permission never lowers homes), and
// the setting 3 equals the tiers alone (checked in tools/d387-checks.ts).
// freeze-5: HB 2185's own 602(d) reading is its official run, so its tiers go on the ledger (cli/bill-package.ts).
if ((F5_STORIES !== undefined || F5_PARKING_CAP !== undefined || (F5_REACH !== undefined && F5_REACH !== "hb2185") || F5_DISTRICT_SHARE > 0 || F5_TOD !== undefined) && values["ledger-dump"]) throw new Error("--max-stories, --parking-cap, --reach-population (other than hb2185 at district share 0) and --tod-stops: not with --ledger-dump (combined bills stay at official settings)");
if (values.manufactured !== undefined && !Object.keys(MANUFACTURED_VARIANTS).includes(values.manufactured)) throw new Error(`--manufactured ${values.manufactured}: ${Object.keys(MANUFACTURED_VARIANTS).filter((x) => !withdrawn("manufactured", x)).join(", ")}`);
if (values.manufactured !== undefined && (values.place || values["as-of"])) throw new Error("--manufactured: county and state results only (not with --place or --as-of)");
// In its own state a variant would add a law the baseline history already reflects (Utah's code since 2024-05-01; Idaho's
// siting rule predates H 800): refused rather than double-counted.
if ((values.manufactured === "ut_sb168" && stateFips === "49") || (values.manufactured === "id_h800" && stateFips === "16")) throw new Error(`--manufactured ${values.manufactured}: already in force in this state's baseline history; not run in its own state`);
if (values["office-conversion"] !== undefined && !Object.keys(OFFICE_CONVERSION_VARIANTS).includes(values["office-conversion"])) throw new Error(`--office-conversion ${values["office-conversion"]}: ${Object.keys(OFFICE_CONVERSION_VARIANTS).join(", ")}`);
if (values["office-conversion-layers"] !== undefined && values["office-conversion"] === undefined) throw new Error("--office-conversion-layers needs --office-conversion");
const OCL = parseOfficeLayers(values["office-conversion-layers"]);
if (values["office-conversion"] !== undefined && (values.place || values["as-of"])) throw new Error("--office-conversion: state runs only (not with --place or --as-of)");
if (values["lot-size"] !== undefined && !/^\d{5}$/.test(values["lot-size"])) throw new Error(`--lot-size ${values["lot-size"]}: the 5-digit FIPS of the reference county`);
if (values["place-structure"] === "1" && values["place-components"] !== "lot_size") throw new Error("--place-structure 1: only --place-components lot_size (with --lot-size)");
if (values["place-components"] === "lot_size" && (values["place-structure"] !== "1" || !values["lot-size"])) throw new Error("--place-components lot_size: with --place-structure 1 and --lot-size");
if (values["shared-lots-diagnostic"] && (values["place-structure"] !== "2-4" || !["missing_middle", "parking"].every((x) => values["place-components"]!.split(",").includes(x)))) throw new Error("--shared-lots-diagnostic: with --place-structure 2-4 and both missing_middle and parking (D-288)");
if (values.overlay !== "overlay.yaml" && (!values.refit || !/^[\w.-]+\.yaml$/.test(values.overlay!) || values.overlay!.includes(".."))) throw new Error(`--overlay ${values.overlay}: a plain .yaml file name inside --refit`);
const REFIT = values.refit;
let SETTINGS: Settings | E191Settings = { status: "production" }; // D-252: set once the assumptions and pins are read
const E191_RATE = parseE191Rate(values["e191-mm-rate"]);
let OVERLAY_IDS: { replaced: string[]; added: string[] } | undefined;
let OVERLAY_RULE_FIXED = new Set<string>();
const RANGE_ERRORS_PATH = REFIT ? `${REFIT}/baseline_range_errors.json` : "validation/baseline_range_errors.json";
if (REFIT && !existsSync(RANGE_ERRORS_PATH)) throw new Error(`--refit ${REFIT}: ${RANGE_ERRORS_PATH} missing (python -m pipeline.retrocast refit <case>)`);
// Tables that exist only in as-of builds (or only matter there) and shape the forecast: hashed into the run ID too.
const ASOF_TABLES = ["permits_place_annual", "ca_adu_county_year", "acs5_housing_2021", "county_housing_units", "homeowners_insurance_county"];
const TABLES = ["population_county_age_sex", "life_tables_state", "projection_inputs_national", "acs5_households_age", "permits_county_annual", "acs5_housing", "treasury_yields_annual", "county_land_area", "qcew_county_annual", "laus_county_annual", "tract_housing", "rail_stops",
  ...HAZARD_TABLES];
// Job growth window for the demand layer; as of a past date, the five years ending with the last QCEW year then public.
const JOBS_TO = asOf ? asOf.last_year.qcew_county_annual! : 2024, JOBS_FROM = JOBS_TO - 5;

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? null : Number(x)); // BigInt → number; null stays null
// E-172 (D-241): within-county allocation uncertainty for district results; current runs only (not --as-of).
// GLASSBOX_DISTRICT_ALLOCATION=off turns it off (the test that county and state rows are unchanged).
const ALLOC_FILE = "validation/district_allocation.json";
// Applied only once its pre-registered score passed (E-172 rule): a failed score leaves district results as before.
// GLASSBOX_DISTRICT_ALLOCATION=force applies it regardless (diagnostics and the unchanged-rows test only).
const ALLOC_RAW = !asOf && process.env.GLASSBOX_DISTRICT_ALLOCATION !== "off" && existsSync(ALLOC_FILE)
  ? (JSON.parse(readFileSync(ALLOC_FILE, "utf8")) as { kappa: Record<string, number>; score?: { pass?: boolean } }) : undefined;
const ALLOC_E172 = ALLOC_RAW && (ALLOC_RAW.score?.pass === true || process.env.GLASSBOX_DISTRICT_ALLOCATION === "force") ? ALLOC_RAW : undefined;
// E-176 (D-241): the hurdle split (validation/district_allocation_e176.json), applied only once its one score passed
// (experiment E-176, not void); GLASSBOX_DISTRICT_ALLOCATION=force-e176 applies it regardless (tests and diagnostics only).
const E176_FILE = "validation/district_allocation_e176.json";
const E176_RAW = !asOf && process.env.GLASSBOX_DISTRICT_ALLOCATION !== "off" && existsSync(E176_FILE)
  ? (JSON.parse(readFileSync(E176_FILE, "utf8")) as { experiment: string; kappa_positive: Record<string, number>; zero_logit: Record<string, [number, number]>; score?: { pass?: boolean }; score_void?: unknown }) : undefined;
// D-241 (Paul 2026-10-21): E-176 passed but is not adopted (superseded by E-177); a split applies only when its file
// records adopted: true, or when forced for tests and diagnostics.
const E176 = E176_RAW && E176_RAW.experiment === "E-176" && ((E176_RAW.score?.pass === true && !E176_RAW.score_void && (E176_RAW as { adopted?: boolean }).adopted === true) || process.env.GLASSBOX_DISTRICT_ALLOCATION === "force-e176") ? E176_RAW : undefined;
// E-177 (D-241): the changed split, third look; same gate (a pass and adopted: true), GLASSBOX_DISTRICT_ALLOCATION=force-e177 for tests.
const E177_FILE = "validation/district_allocation_e177.json";
const E177_RAW = !asOf && process.env.GLASSBOX_DISTRICT_ALLOCATION !== "off" && existsSync(E177_FILE)
  ? (JSON.parse(readFileSync(E177_FILE, "utf8")) as { experiment: string; kappa_positive: Record<string, number>; zero_logit: Record<string, [number, number]>; score?: { pass?: boolean }; adopted?: boolean; score_void?: unknown }) : undefined;
const E177 = E177_RAW && E177_RAW.experiment === "E-177" && ((E177_RAW.score?.pass === true && !E177_RAW.score_void && E177_RAW.adopted === true) || process.env.GLASSBOX_DISTRICT_ALLOCATION === "force-e177") ? E177_RAW : undefined;
// E-181 (D-269): the split by construction location; applied only when its file records a pass and adopted: true, or when
// forced for tests and diagnostics (GLASSBOX_DISTRICT_ALLOCATION=force-e181); its inputs are one file per state.
const E181_FILE = "validation/district_allocation_e181.json";
const E181_STATE_FILE = `validation/district_allocation_e181/${stateFips}.json`;
const E181_RAW = !asOf && process.env.GLASSBOX_DISTRICT_ALLOCATION !== "off" && existsSync(E181_FILE)
  ? (JSON.parse(readFileSync(E181_FILE, "utf8")) as { experiment: string; score?: { pass?: boolean }; adopted?: boolean; score_void?: unknown }) : undefined;
// a forced experiment (force, force-e176, force-e177; tests and diagnostics) takes precedence over the adopted E-181
const E181_FORCE = process.env.GLASSBOX_DISTRICT_ALLOCATION ?? "";
const E181_ON = !!E181_RAW && E181_RAW.experiment === "E-181" && ((E181_RAW.score?.pass === true && !E181_RAW.score_void && E181_RAW.adopted === true && (E181_FORCE === "" || E181_FORCE === "force-e181")) || E181_FORCE === "force-e181");
if (E181_ON && !existsSync(E181_STATE_FILE)) throw new Error(`E-181 is on but ${E181_STATE_FILE} is missing (pipeline.district_allocation_e181 production)`);
const E181_STATE = E181_ON
  ? (JSON.parse(readFileSync(E181_STATE_FILE, "utf8")) as { grids: Record<string, Grid[]>; counties: Record<string, E181County> }) : undefined;
// A forced experiment (tests, diagnostics) takes precedence; otherwise the adopted one.
const FORCE = process.env.GLASSBOX_DISTRICT_ALLOCATION ?? "";
const PICK = FORCE === "force-e176" ? "E-176" : FORCE === "force" ? "E-172" : E177 ? "E-177" : E176 ? "E-176" : "E-172";
const ALLOC: { kappa: Record<string, number>; zero_logit?: Record<string, [number, number]>; experiment?: string } | undefined =
  PICK === "E-177" && E177 ? { kappa: E177.kappa_positive, zero_logit: E177.zero_logit, experiment: "E-177" }
  : PICK === "E-176" && E176 ? { kappa: E176.kappa_positive, zero_logit: E176.zero_logit, experiment: "E-176" } : ALLOC_E172;
const ALLOC_SOURCE = PICK === "E-177" && E177 ? E177_FILE : PICK === "E-176" && E176 ? E176_FILE : ALLOC_FILE;

interface PermitRow {
  geoid: string; state_fips: string; county_name: string; year: number;
  units_total: unknown; units_1: unknown; value_1: unknown; value_total: unknown;
  units_2: unknown; units_34: unknown; units_5p: unknown; value_2: unknown; value_34: unknown; value_5p: unknown;
}
interface AcsRow {
  geoid: string; units_1_detached: number | null; units_1_attached: number | null; housing_units: number | null;
  built_1939_earlier: number | null; year_built_total: number | null; median_gross_rent_usd: number | null; median_value_usd: number | null;
  occupied: number | null; vacant_for_rent: number | null; vacant_for_sale: number | null;
  owner_1_detached: number | null; renter_1_detached: number | null;
  median_household_income_usd: number | null; median_real_estate_taxes_usd: number | null; vacant_other: number | null;
  median_value_built_2020_later_usd: number | null; household_income_p60_usd: number | null; household_income_p80_usd: number | null; vacant_seasonal: number | null;
}
interface JobsRow { geoid: string; year: number; employment: number | null }
interface LandRow { geoid: string; land_sqmi: number }
interface TruthRow {
  geoid: string; truth_definition: string; sf_parcels: number | null; confidence: string; terms: string;
  lot_bins_acres: { lt_0115: number; b0115_025: number; b025_1: number; b1_10: number; ge_10: number; missing: number | null } | null;
}
interface RateRow { year: number; ust_10y_pct: number | null; partial_year: boolean }

function loadAssumptions(): { files: AssumptionFile[]; texts: string } {
  const names = readdirSync("assumptions").filter((f) => f.endsWith(".yaml")).sort();
  let texts = "";
  const files = names.map((n) => {
    const text = readFileSync(`assumptions/${n}`, "utf8");
    texts += text;
    const file = parseYaml(text) as AssumptionFile;
    const errors = validateAssumptions(file, n);
    if (errors.length) throw new Error(errors.join("\n"));
    return file;
  });
  // Retrocast refit overlay (D-072): each entry replaces the assumption with the same id, or is added as a new one.
  const overlayPath = REFIT ? `${REFIT}/${values.overlay}` : undefined;
  if (overlayPath && existsSync(overlayPath)) {
    const text = readFileSync(overlayPath, "utf8");
    texts += text;
    const overlay = parseYaml(text) as AssumptionFile;
    if (!String(overlay.version).startsWith("retrocast-refit")) throw new Error(`${overlayPath}: version must start with 'retrocast-refit'`);
    const errors = validateAssumptions(overlay, overlayPath);
    if (errors.length) throw new Error(errors.join("\n"));
    const added: AssumptionFile = { ...overlay, parameters: [] };
    const replacedIds: string[] = [];
    for (const q of overlay.parameters) {
      const f = files.find((x) => x.parameters.some((y) => y.id === q.id));
      if (f) { f.parameters = f.parameters.map((y) => (y.id === q.id ? q : y)); replacedIds.push(q.id); }
      else added.parameters.push(q);
    }
    if (added.parameters.length) files.push(added);
    OVERLAY_IDS = { replaced: replacedIds, added: added.parameters.map((q) => q.id) };
    // D-253: a case fact must also read as one: a rule value, fixed (not a judged or ranged value under a fact's name).
    OVERLAY_RULE_FIXED = new Set(overlay.parameters.filter((q) => q.evidence === "rule" && q.distribution?.type === "fixed").map((q) => q.id));
  } else if (overlayPath && values.overlay !== "overlay.yaml") throw new Error(`--overlay ${values.overlay}: not found in --refit ${REFIT}`);
  if (E191_RATE !== undefined) { applyE191(files, E191_RATE); texts += `\ne191-mm-rate:${E191_RATE}\n`; } // E-191 candidate arm (opt-in)
  return { files, texts };
}

type Kind = "1" | "total" | "multi";
const unitsOf = (r: PermitRow, k: Kind) =>
  k === "1" ? num(r.units_1) ?? 0 : k === "total" ? num(r.units_total) ?? 0 : (num(r.units_2) ?? 0) + (num(r.units_34) ?? 0) + (num(r.units_5p) ?? 0);
const valueOf = (r: PermitRow, k: Kind) =>
  k === "1" ? num(r.value_1) ?? 0 : k === "total" ? num(r.value_total) ?? 0 : (num(r.value_2) ?? 0) + (num(r.value_34) ?? 0) + (num(r.value_5p) ?? 0);
const recent = (rows: PermitRow[], lastYear: number) => rows.filter((r) => Number(r.year) > lastYear - COST_YEARS);

/** Valuation per home over the last COST_YEARS years of permits. */
function valuation(rows: PermitRow[], lastYear: number, k: Kind): number {
  let u = 0, v = 0;
  for (const r of recent(rows, lastYear)) { u += unitsOf(r, k); v += valueOf(r, k); }
  return u > 0 ? v / u : NaN;
}

function shareMulti(rows: PermitRow[], lastYear: number): number {
  let m = 0, t = 0;
  for (const r of recent(rows, lastYear)) { m += unitsOf(r, "multi"); t += unitsOf(r, "total"); }
  return t > 0 ? m / t : NaN;
}

const fmt = (x: number) => Math.round(x).toLocaleString("en-US");
const fmtRange = (r: Range) => `${fmt(r.p50)} (80% range ${fmt(r.p10)}–${fmt(r.p90)})`;
const roundRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });
/** E-108 (D-146): a rounded range plus the draws' quantiles p05-p95 in 5-point steps (same rounding), nested under
 *  `quantiles` so the existing p10/p50/p90 fields are untouched. City (--place), scoring-year and state five-year
 *  outputs (the quantities retrocasts are registered on). */
const withQuantiles = <T extends object>(r: T, draws: ArrayLike<number>) => ({ ...r, quantiles: Object.fromEntries(Object.entries(quantiles(draws)).map(([k, v]) => [k, Math.round(v)])) });
const roundQ = (draws: ArrayLike<number>) => withQuantiles(roundRange(range(draws)), draws);
/** State five-year totals: quantiles only when the draws reproduce the published range (they do for every result whose
 *  total is range(stateTotalDraws)); otherwise the range alone, as before. */
const totalQ = (r: Range, draws: ArrayLike<number> | undefined) => {
  const out = roundRange(r);
  if (!draws || draws.length === 0) return out;
  const q = withQuantiles(out, draws).quantiles;
  return q.p10 === out.p10 && q.p50 === out.p50 && q.p90 === out.p90 ? { ...out, quantiles: q } : out;
};
// E-200 (D-441): the quantiles of a range layer's draws with the published (freeze-5) P50 in the middle
const altTotalQ = (r: Range, alt: ArrayLike<number>) => {
  const out = roundRange(r);
  const q: Record<string, number> = { ...withQuantiles(out, alt).quantiles, p50: out.p50 };
  return q.p10 === out.p10 && q.p90 === out.p90 ? { ...out, quantiles: q } : out;
};
const D336_SUM_NOTE = "County ranges no longer add up to the state range: they come from different range models (D-341). Medians are unchanged.";
// D-345: the D-336 county layer is a diagnostic arm only (E-189 found it too wide; production ranges are freeze-3's)
const D336_LABEL = "County ranges: the D-336 layer, a diagnostic arm only, not published (D-345: E-189 found it too wide). State ranges: freeze-3.";
// E-200 (D-441): the range label beside every widened range
const E200_LABEL = "Ranges widened by scales calibrated on past back-tests that ran into a bust (in-sample: those back-tests were already seen); medians unchanged.";
const E200_SUM_NOTE = "County ranges do not add up to the state range: the state's range and each county's are widened separately (D-441). Medians are unchanged.";
const roundTo3 = (r: Range) => ({ p10: Number(r.p10.toFixed(3)), p50: Number(r.p50.toFixed(3)), p90: Number(r.p90.toFixed(3)) });
const roundTo2 = (r: Range) => ({ p10: Number(r.p10.toFixed(2)), p50: Number(r.p50.toFixed(2)), p90: Number(r.p90.toFixed(2)) });
const scenarioJson = (s: ScenarioResult & { currentLawAlone?: Range }) => ({
  scenario: s.scenario,
  increment_vs_baseline: { by_year: s.state.byYear.map(roundRange), five_year_total: totalQ(s.state.total, s.stateTotalDraws) },
  ...(s.currentLawAlone ? { current_law_alone_five_year: roundRange(s.currentLawAlone) } : {}),
  counties: s.counties.map((c) => ({ geoid: c.geoid, name: c.name, five_year_total: roundRange(c.total) })),
  notes: s.notes,
});

async function main(): Promise<void> {
  // Profiler (docs/TUNING-PROGRAM.md §1): wall time and heap per phase, written to outputs/profile_<fips>.json.
  const prof: { phase: string; ms: number; heap_mb: number }[] = [];
  const tStart = performance.now();
  let tLast = tStart;
  const mark = (phase: string) => {
    const now = performance.now();
    prof.push({ phase, ms: Math.round(now - tLast), heap_mb: Math.round(process.memoryUsage().heapUsed / 1e6) });
    tLast = now;
  };
  const { files, texts } = loadAssumptions();
  const file = (version: string) => files.find((f) => f.version.startsWith(version))!;
  const base = file("baseline");
  const bench = file("benchmarks");
  // `--set` also reaches fixed baseline settings (E-032 stress tests): a pinned baseline id overrides its value.
  const pinsAll = new Map((values.set ?? []).map((s) => { const [id, x] = s.split("="); if (!id || x === undefined || !Number.isFinite(Number(x))) throw new Error(`--set ${s}: use id=number`); return [id, Number(x)] as const; }));
  const v = (f: AssumptionFile, id: string) => (pinsAll.has(id) && f.parameters.some((q) => q.id === id) ? pinsAll.get(id)! : param(f, id).value);
  // D-336: the range layer (assumptions/baseline.yaml range_model_d336, or --baseline-ranges); a current county panel only
  const RANGE_MODE = ((): "d336" | "freeze3" | "e200" => {
    const x = values["baseline-ranges"];
    if (x !== undefined) { if (x !== "d336" && x !== "freeze3" && x !== "e200") throw new Error("--baseline-ranges must be e200, d336 or freeze3"); return x; }
    if (base.parameters.some((q) => q.id === "range_model_e200") && v(base, "range_model_e200") === 1) return "e200";
    return base.parameters.some((q) => q.id === "range_model_d336") && v(base, "range_model_d336") === 1 ? "d336" : "freeze3";
  })();
  const D336_MODE = RANGE_MODE === "e200" ? "freeze3" : RANGE_MODE;
  const D336_PATH = "validation/baseline_range_errors_d336.json";
  const D336_ON = D336_MODE === "d336" && !asOf && !REFIT && !values.place && !values["baseline-e188"] && !values["baseline-metro"] && !values["baseline-split"];
  if (D336_ON && !existsSync(D336_PATH)) throw new Error(`D-336 ranges: ${D336_PATH} missing (uv run python -m pipeline.d336_ranges production), or run with --baseline-ranges freeze3`);
  const E200_PATH = "validation/e200/range_scales.json";
  const E200_ON = RANGE_MODE === "e200" && !asOf && !REFIT && !values.place && !values["baseline-e188"] && !values["baseline-metro"] && !values["baseline-split"];
  if (E200_ON && !existsSync(E200_PATH)) throw new Error(`E-200 ranges: ${E200_PATH} missing (uv run python -m pipeline.e200_ranges calibrate), or run with --baseline-ranges freeze3`);
  // D-252: a retrocast runs on production settings only; an overlay setting or a --set pin on an assumption (other than
  // the challenge's scenario definitions and the start year) is an override, allowed only with --override-settings.
  const pinnedOverrides = REFIT ? overridingPins([...pinsAll.keys()], new Set(bench.parameters.map((q) => q.id)), new Set(files.flatMap((f) => f.parameters.map((q) => q.id)))) : [];
  // D-253: overlay case facts are not overrides; a fresh case never takes --override-settings. The case is the --refit
  // folder's name (and must be the as-of build's case); no refit, no case.
  const caseId = REFIT ? basename(REFIT.replace(/\/+$/, "")) : undefined;
  if (caseId && asOf && asOf.case_id !== caseId) throw new Error(`--refit ${REFIT}: case ${caseId} is not the as-of build's case ${asOf.case_id} (D-253)`);
  const freshIds = REFIT ? (JSON.parse(readFileSync("validation/retrocasts/fresh_cases.json", "utf8")) as { cases: { id: string }[] }).cases.map((c) => c.id) : [];
  const NO_ADU = freshWithoutAdu({ flag: !!values["fresh-without-adu"], asOf: !!asOf, caseId, freshIds,
    aduTableStatus: asOf?.tables["ca_adu_county_year"]?.status, equivalenceTest: process.env.GLASSBOX_NO_ADU_EQUIVALENCE_TEST });
  const caseFacts = REFIT ? new Set([...factsFor(caseId)].filter((id) => OVERLAY_RULE_FIXED.has(id))) : new Set<string>();
  SETTINGS = settingsFor(OVERLAY_IDS || pinnedOverrides.length ? { replaced: OVERLAY_IDS?.replaced ?? [], added: OVERLAY_IDS?.added ?? [], pinned: pinnedOverrides } : undefined, values["override-settings"], REFIT ? `--refit ${REFIT}` : "this run",
    { facts: caseFacts, fresh: !!caseId && freshIds.includes(caseId) });
  if (E191_RATE !== undefined) SETTINGS = e191Settings(SETTINGS as Settings, E191_RATE); // E-191: production settings plus the one candidate change
  const damping = param(base, "trend_damping");
  const productionDraws = v(base, "draws");
  const draws = values.draws ? Number(values.draws) : values.live ? LIVE_DRAWS : productionDraws;
  const seed = v(base, "seed");

  // --- data
  const permits = await read<PermitRow>("permits_county_annual", ["geoid", "state_fips", "county_name", "year", "units_total", "units_1", "value_1", "value_total", "units_2", "units_34", "units_5p", "value_2", "value_34", "value_5p"]);
  const mine = permits.filter((r) => r.state_fips === stateFips);
  if (mine.length === 0) throw new Error(`no permit data for state FIPS ${stateFips} — run \`make data\``);
  // D-239: county codes that no longer exist (Alaska's 2007-2019 changes) are mapped to their current counties by the
  // Census tract relationship files' housing shares (validation/county_successors.json, pipeline/county_successors.py),
  // for years in which the current county has no row of its own; current runs only (as-of retrocasts unchanged).
  const successors: Record<string, Record<string, number>> = (!asOf && existsSync("validation/county_successors.json"))
    ? (JSON.parse(readFileSync("validation/county_successors.json", "utf8")).states?.[stateFips]?.successors ?? {}) : {};
  const successorRows: { old: string; new: string; year: number; share: number }[] = [];
  const overlapSkipped: { old: string; new: string; year: number }[] = [];
  const records: PermitRecord[] = (() => {
    const own = mine.filter((r) => !successors[r.geoid]);
    const has = new Set(own.map((r) => `${r.geoid}:${Number(r.year)}`));
    const names = new Map(own.map((r) => [r.geoid, r.county_name]));
    const mapped = new Map<string, PermitRecord>();
    for (const r of mine.filter((x) => successors[x.geoid])) {
      for (const [g, w] of Object.entries(successors[r.geoid]!)) {
        const y = Number(r.year), k = `${g}:${y}`;
        if (has.has(k)) { overlapSkipped.push({ old: r.geoid, new: g, year: y }); continue; } // the current county's own row wins
        const u = num(r.units_total);
        const prev = mapped.get(k);
        mapped.set(k, { geoid: g, name: names.get(g) ?? g, year: y, units: u == null ? (prev?.units ?? null) : (prev?.units ?? 0) + u * w });
        successorRows.push({ old: r.geoid, new: g, year: y, share: w });
      }
    }
    return [...own.map((r) => ({ geoid: r.geoid, name: r.county_name, year: Number(r.year), units: num(r.units_total) })), ...mapped.values()];
  })();
  const acs = new Map((await read<AcsRow>("acs5_housing", ["geoid", "units_1_detached", "units_1_attached", "housing_units", "built_1939_earlier", "year_built_total", "median_gross_rent_usd", "median_value_usd", "occupied", "vacant_for_rent", "vacant_for_sale", "owner_1_detached", "renter_1_detached", "median_household_income_usd", "median_real_estate_taxes_usd", "vacant_other", "median_value_built_2020_later_usd", "household_income_p60_usd", "household_income_p80_usd", "vacant_seasonal"])).map((r) => [r.geoid, r]));
  const rates = (await read<RateRow>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]))
    .filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((a, b) => Number(a.year) - Number(b.year));
  const rateRow = rates[rates.length - 1]!;
  const lastDataYear = Math.max(...mine.map((r) => Number(r.year)));
  // E-200 C3 (D-441): the Census-imputed share of each county's recent permits (pipeline/e200_ranges.py imputed); a flag only
  const IMPUTED_PATH = "validation/e200/imputed_permits.json";
  const IMPUTED = !asOf && !REFIT && existsSync(IMPUTED_PATH) && (JSON.parse(readFileSync(IMPUTED_PATH, "utf8")) as { anchor_years: number[] }).anchor_years.at(-1) === lastDataYear
    ? JSON.parse(readFileSync(IMPUTED_PATH, "utf8")) as { anchor_years: number[]; flag_rule: string; states: Record<string, unknown>; counties: Record<string, { imputed_share: number; flag: boolean }> } : undefined;
  // E-189 (D-337): with --e189-forecast the five-year window starts the year after the data (no bridge year); otherwise as
  // assumptions/baseline.yaml sets it (production: 2027, D-019).
  const E189_OUT = values["e189-forecast"];
  const FIRST_REPORT_YEAR = E189_OUT ? lastDataYear + 1 : v(base, "horizon_start_year");
  const treasury10y = rateRow.ust_10y_pct! / 100;

  mark("load data");
  // --- baseline
  const { input, excluded } = alignCounties(records, v(base, "fit_window_years"));
  if (input.counties.length === 0) {
    throw new Error(`no county has permits for every year ${input.years[0]}–${input.years[input.years.length - 1]}; geography changed (e.g. Connecticut's 2022 planning regions) — a county crosswalk is needed (planned)`);
  }
  // D-239: what the dropped counties carried, so the state totals' gap is disclosed beside excluded_counties.
  const excludedSummary = excluded.length ? (() => {
    const ex = new Set(excluded.map((e) => e.geoid));
    const yrs = [lastDataYear - 4, lastDataYear];
    const inYrs = mine.filter((r) => Number(r.year) >= yrs[0]! && Number(r.year) <= yrs[1]!);
    const all = inYrs.reduce((t, r) => t + (num(r.units_total) ?? 0), 0);
    const dropped = inYrs.filter((r) => ex.has(r.geoid)).reduce((t, r) => t + (num(r.units_total) ?? 0), 0);
    return { counties: excluded.length, years: yrs, units_permitted_in_dropped_counties: dropped, share_of_state_units: all > 0 ? Number((dropped / all).toFixed(4)) : null,
      reason: "dropped from the baseline and from every scenario: a county with a missing year in the fit window is not fitted, so its permits are not in the state totals (model/src/baseline.ts alignCounties). Retired county codes are first mapped to their current counties (county_successors_applied, D-239); what remains are years in which Census BPS has no row for the county (e.g. Alaska's 2013 transition year, counties without permit-issuing places in some years)" };
  })() : undefined;
  // Persistence of shocks, estimated from this state's counties (mean reversion).
  const fit0 = v(base, "fit_window_years");
  const persistence = estimatePersistence(input, fit0);
  const hw = v(base, "mean_reversion_halfwidth");
  const rhoDist = (rho: number) => hw > 0
    ? { value: rho, distribution: { type: "uniform" as const, min: Math.max(0, rho - hw), max: Math.min(1, rho + hw) } }
    : { value: rho, distribution: { type: "fixed" as const } };

  // Scenario/condition parameters are drawn once and shared (paired draws).
  const scen = file("scenarios");
  const hz = file("hazards");
  const vg = file("value-gap");
  const dg = file("demographics");
  const refitAdded = files.find((f) => f.version.startsWith("retrocast-refit"));
  const overlayIds = REFIT && existsSync(`${REFIT}/${values.overlay}`) ? (parseYaml(readFileSync(`${REFIT}/${values.overlay}`, "utf8")) as AssumptionFile).parameters.map((q) => q.id) : [];
  // The local-rules parameters (W4, D-109) are drawn only when a tracker applies, so states without one keep their
  // draws, variance shares and futures exactly as before.
  const ids = [...scen.parameters, ...hz.parameters, ...vg.parameters, ...dg.parameters, ...(refitAdded?.parameters ?? [])].map((p) => p.id)
    .filter((id) => TRACKER || !id.startsWith("local_adu_"));
  // Scenarios other than ADU never read them: their squared-correlation shares leave them out (D-109).
  const idsNotAdu = ids.filter((id) => !id.startsWith("local_adu_"));
  const pins = [...pinsAll];
  // P1 lever 1 (E-078): its own parameter file, loaded only with the flag, so no other run sees it.
  const CBR = values["commercial-by-right"] as CommercialVariant | undefined;
  const cbrFile = CBR || lawVariant("commercial-by-right") ? (() => {
    const f = parseYaml(readFileSync(CBR_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, CBR_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  // P1 lever 2 (E-079): the same pattern.
  const LSC = values["lot-size-cap"] as LotSizeCapVariant | undefined;
  const lscFile = LSC || lawVariant("lot-size-cap") ? (() => {
    const f = parseYaml(readFileSync(LSC_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, LSC_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  // P1 lever 3 (E-080): the same pattern.
  const ACL = values["approval-clock"] as ApprovalClockVariant | undefined;
  const ADU_ALL = values["adu-headline"] === "all_types";
  if (values["adu-headline"] && !ADU_ALL) throw new Error(`--adu-headline ${values["adu-headline"]}: the only value is all_types`);
  // D-440 (E-199): attached one-family lots and the house-size limit, on the all-ADU-types headline only.
  const ADU_ATTACHED = values["adu-attached-lots"] === "on";
  if (values["adu-attached-lots"] && !ADU_ATTACHED) throw new Error(`--adu-attached-lots ${values["adu-attached-lots"]}: the only value is on`);
  const ADU_CAP = values["adu-size-cap"] as keyof typeof ADU_SIZE_CAPS | undefined;
  if (ADU_CAP && !(ADU_CAP in ADU_SIZE_CAPS)) throw new Error(`--adu-size-cap ${ADU_CAP}: use ${Object.keys(ADU_SIZE_CAPS).join(" or ")}`);
  if ((ADU_ATTACHED || ADU_CAP) && !ADU_ALL) throw new Error("--adu-attached-lots and --adu-size-cap act on the all-ADU-types headline: add --adu-headline all_types");
  if ((ADU_ATTACHED || ADU_CAP) && stateFips !== "42") throw new Error("--adu-attached-lots and --adu-size-cap: the home shares (assumptions/adu_lot_stock.json) cover Pennsylvania's counties only");
  const aduLotsFile = ADU_ATTACHED || ADU_CAP ? (() => {
    const f = parseYaml(readFileSync(ADU_LOTS_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, ADU_LOTS_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  const aclFile = ACL || lawVariant("approval-clock") ? (() => {
    const f = parseYaml(readFileSync(ACL_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, ACL_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  // P1 lever 4 (E-086): the same pattern.
  const SST = values["single-stair"] as SingleStairVariant | undefined;
  const sstFile = SST || lawVariant("single-stair") ? (() => {
    const f = parseYaml(readFileSync(SST_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, SST_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  const known = (id: string) => [...files, ...(aduLotsFile ? [aduLotsFile] : []), ...(cbrFile ? [cbrFile] : []), ...(lscFile ? [lscFile] : []), ...(aclFile ? [aclFile] : []), ...(sstFile ? [sstFile] : []), ...(mhlFile ? [mhlFile] : []), ...(ocFile ? [ocFile] : [])].some((f) => f.parameters.some((q) => q.id === id));
  // P1 lever 5 (E-087): the same pattern.
  const MHL = values.manufactured as ManufacturedVariant | undefined;
  const mhlFile = MHL ? (() => {
    const f = parseYaml(readFileSync(MHL_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, MHL_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  // P1 lever 7 (E-091): the same pattern.
  const OCV = values["office-conversion"] as OfficeConversionVariant | undefined;
  const ocFile = OCV ? (() => {
    const f = parseYaml(readFileSync(OC_PARAMS, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, OC_PARAMS);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  })() : undefined;
  // D-387 F5 levers: each lever file is loaded, validated and drawn only away from its official setting, on per-id
  // streams (params.ts), so no other parameter's draws move; at official settings nothing here is read.
  const loadLever = (path: string): AssumptionFile => {
    const f = parseYaml(readFileSync(path, "utf8")) as AssumptionFile;
    const errors = validateAssumptions(f, path);
    if (errors.length) throw new Error(errors.join("\n"));
    return f;
  };
  const aduRulesFile = F5_ADU_RULES ? loadLever(ADU_RULES_PARAMS) : undefined;
  const lotFitFile = F5_LOT_FIT ? loadLever(LF_PARAMS) : undefined;
  const apFile = F5_APPROVAL ? loadLever(APPROVAL_PROCESS_PARAMS) : undefined;
  const apClockFile = F5_APPROVAL ? (aclFile ?? loadLever(ACL_PARAMS)) : undefined;
  const stairFile = F5_STORIES !== undefined && F5_STORIES > OFFICIAL_STORIES ? (sstFile ?? loadLever(SST_PARAMS)) : undefined;
  const pcFile = F5_PARKING_CAP !== undefined ? (() => {
    const f = loadLever(PC_PARAMS) as AssumptionFile & { settings: { official: number; values: number[] } };
    if (!f.settings.values.includes(F5_PARKING_CAP)) throw new Error(`--parking-cap ${F5_PARKING_CAP}: ${PC_PARAMS} allows ${f.settings.values.join(", ")}`);
    return f;
  })() : undefined;
  if (F5_REACH === "hb2185" && v(bench, "middle_max_units") !== 4) throw new Error("--reach-population hb2185: HB 2185's own missing-middle run only (--set middle_max_units=4 --middle-parking market); section 602(d) is that bill's clause");
  const f5Sources: [AssumptionFile, string[]][] = [
    ...(aduRulesFile ? [[aduRulesFile, aduRulesFile.parameters.map((q) => q.id)] as [AssumptionFile, string[]]] : []),
    ...(lotFitFile ? [[lotFitFile, lotFitFile.parameters.map((q) => q.id)] as [AssumptionFile, string[]]] : []),
    ...(apFile ? [[apFile, apFile.parameters.map((q) => q.id)] as [AssumptionFile, string[]], [apClockFile!, ["ac_permit_months_now", "ac_permit_risk_share"]] as [AssumptionFile, string[]]] : []),
    ...(stairFile ? [[stairFile, ["ss_cost_saving_share"]] as [AssumptionFile, string[]]] : []),
  ];
  const f5Cache = new Map<number, Draws>();
  // The lever files' own draws at D draws (the first D of each per-id stream), pins applied.
  const f5Draws = (D: number): Draws => {
    let x = f5Cache.get(D);
    if (!x) { x = new Map(f5Sources.flatMap(([f, ids]) => [...drawParameters([f], ids, D, seed)])); for (const [id, val] of pins) if (x.has(id)) x.set(id, new Float64Array(D).fill(val)); f5Cache.set(D, x); }
    return x;
  };
  /** A scenario's draws plus the F5 lever files' (keeps a traced map traced: the lever ids are added to a copy). */
  const withF5 = (q: Draws, D: number): Draws => {
    if (!f5Sources.length) return q;
    const out: Draws = new (q.constructor as new (x: Draws) => Draws)(q);
    for (const [id, x] of f5Draws(D)) if (!out.has(id)) out.set(id, x);
    return out;
  };
  for (const [id] of pins) if (!known(id) && !f5Sources.some(([f]) => f.parameters.some((q) => q.id === id))) throw new Error(`--set ${id}: unknown assumption`);
  const applyPins = (p: Draws) => { for (const [id, x] of pins) if (p.has(id)) p.set(id, new Float64Array(p.get(id)!.length).fill(x)); return p; };
  const params = applyPins(drawParameters(files, ids, draws, seed));

  // Economic conditions, relative to the years that set the starting level.
  const startYears = v(base, "start_level_years");
  const startRates = rates.filter((r) => Number(r.year) > lastDataYear - startYears && Number(r.year) <= lastDataYear);
  const treasuryStart = startRates.reduce((a, r) => a + r.ust_10y_pct!, 0) / startRates.length / 100;
  const conditionsFor = (shiftPp: number, driftPct: number) => ({
    treasuryStart,
    treasuryPath: Array.from({ length: v(base, "horizon_years") }, () => treasury10y + shiftPp / 100),
    costToValueDrift: driftPct / 100,
    yearsToFirstReport: FIRST_REPORT_YEAR - (lastDataYear - (startYears - 1) / 2),
  });
  const shift0 = v(base, "treasury_10y_shift_pp");
  // One rate everywhere (E-042): scenario pro formas and the value gap use the same shifted 10-year Treasury as the baseline.
  const treasuryForProjects = treasury10y + shift0 / 100;
  const drift0 = v(base, "cost_to_value_drift_pct");
  // E-045: costs vs values at mid-forecast, for the scenarios priced against a reference place (1 at the default drift).
  const costFactorMid = (1 + drift0 / 100) ** (conditionsFor(shift0, drift0).yearsToFirstReport + (v(base, "horizon_years") - 1) / 2);

  type Over = Partial<{ fit: number; cap: number; damping: number; shift: number; drift: number; rangeErrors: (g: string) => Float64Array | undefined; place: boolean; economy: Economy }>;
  // Baseline range width from back-test errors by county type (E-036; validation/baseline_range_errors.json).
  const landForRange = new Map((await read<LandRow>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const rangeFile = existsSync(RANGE_ERRORS_PATH)
    ? (JSON.parse(readFileSync(RANGE_ERRORS_PATH, "utf8")) as { by_type: Record<string, { errors: number[] }> }).by_type : undefined;
  const rangeByType = new Map(Object.entries(rangeFile ?? {}).map(([k, v]) => [k, Float64Array.from(v.errors)]));
  // County type for range widths (one rule, model/src/eligibility.ts countyTypeLookup). As of a past date: the as-of
  // build's county_housing_units (as-of ACS counties with the same homes and land a production run reads; 2010
  // Census counties elsewhere), the table the refit back-test used (D-072).
  const countyType = asOf
    ? countyTypeLookup((await read<{ geoid: string; housing_units: number; land_sqmi: number }>("county_housing_units", ["geoid", "housing_units", "land_sqmi"]))
      .map((r) => ({ geoid: r.geoid, housingUnits: r.housing_units, landSqmi: r.land_sqmi })), true)
    : countyTypeLookup([...new Set([...acs.keys(), ...landForRange.keys()])].map((g) => ({ geoid: g, housingUnits: acs.get(g)?.housing_units ?? 0, landSqmi: landForRange.get(g) ?? 0 })));
  const rangeErrors = rangeFile ? (g0: string) => rangeByType.get(countyType(g0 === values.place ? values["place-county"]! : g0)) : undefined; // a place takes its county's type
  // E-105 recent-level anchor (model/src/baseline.ts BaselineSettings.anchor): --baseline-anchor, else the anchor_*
  // entries of assumptions/baseline.yaml when present, else none. Drift by the county's type (a place takes its county's).
  // E-122 (D-156): drift_state {state FIPS: annual log drift} in the file adds a state drift (every county and city series of the state).
  type AnchorJ = { weight: number; pooling_k: number; drift?: Record<string, number>; drift_state?: Record<string, number> };
  const anchorParams = ((): AnchorJ | undefined => {
    if (values["baseline-anchor"]) return (JSON.parse(readFileSync(values["baseline-anchor"], "utf8")) as { all: AnchorJ }).all;
    const has = (id: string) => base.parameters.some((q) => q.id === id);
    if (!has("anchor_weight")) return undefined;
    const drift = ["rural", "suburban", "urban"].every((t) => has(`anchor_drift_${t}`))
      ? Object.fromEntries(["rural", "suburban", "urban"].map((t) => [t, v(base, `anchor_drift_${t}`)])) : undefined;
    return { weight: v(base, "anchor_weight"), pooling_k: v(base, "anchor_pooling_k"), ...(drift ? { drift } : {}) };
  })();
  const anchorSetting = anchorParams ? { weight: anchorParams.weight, poolingK: anchorParams.pooling_k,
    drift: anchorParams.drift || anchorParams.drift_state
      ? (g0: string) => (anchorParams.drift?.[countyType(g0 === values.place ? values["place-county"]! : g0)] ?? 0) + (anchorParams.drift_state?.[stateFips] ?? 0)
      : undefined } : undefined;
  // E-117 (D-150): city series (a --place run's own permit history) may carry their own anchor weight, set by the city
  // series' out-of-sample evidence: "place" in the --baseline-anchor file, else anchor_weight_place in
  // assumptions/baseline.yaml; absent = the county setting (as in E-105). Same mechanism; only the weight differs by family.
  // A --baseline-anchor file without a "place" entry falls back to the yaml entry. Without any place weight, city series
  // take the county weight with no share pull (pooling_k 0), as the back-test's --geography place does.
  const anchorPlaceP = ((): { weight: number; pooling_k?: number } | undefined => {
    const fromFile = values["baseline-anchor"] ? (JSON.parse(readFileSync(values["baseline-anchor"], "utf8")) as { place?: { weight: number; pooling_k?: number } }).place : undefined;
    if (fromFile) return fromFile;
    return base.parameters.some((q) => q.id === "anchor_weight_place") ? { weight: v(base, "anchor_weight_place") } : undefined;
  })();
  const anchorPlace = anchorSetting ? { ...anchorSetting, weight: anchorPlaceP?.weight ?? anchorSetting.weight, poolingK: anchorPlaceP?.pooling_k ?? 0 } : undefined;
  // E-121 (D-155): --baseline-cycle-drift layers a per-county drift onto the anchor (county and place settings alike).
  const cycleDoc = values["baseline-cycle-drift"] ? JSON.parse(readFileSync(values["baseline-cycle-drift"], "utf8")) as { all: Record<string, number>; shape?: { kind: string; max_years: number } } : undefined;
  const cycleDrift = cycleDoc?.all;
  // E-143 (D-183): optional "shape" { kind: "level", max_years: Y }: a flat level shift for the first Y years after the last data year, none after.
  if (cycleDoc?.shape && !(cycleDoc.shape.kind === "level" && Number.isInteger(cycleDoc.shape.max_years) && cycleDoc.shape.max_years >= 1)) {
    throw new Error('--baseline-cycle-drift: shape must be { "kind": "level", "max_years": <integer >= 1> }');
  }
  const cycleShape = cycleDoc?.shape ? { kind: "level" as const, maxYears: cycleDoc.shape.max_years } : undefined;
  if (values["baseline-cycle-drift"]) {
    if (!cycleDrift || typeof cycleDrift !== "object") throw new Error("--baseline-cycle-drift: the file needs an \"all\" object { \"<county FIPS>\": g }");
    for (const [g, x] of Object.entries(cycleDrift)) if (typeof x !== "number" || !Number.isFinite(x)) throw new Error(`--baseline-cycle-drift: drift for ${g} is not a finite number`);
  }
  if (cycleDrift && anchorSetting?.drift) throw new Error("--baseline-cycle-drift: the anchor already has a drift (E-105 C2); not combined");
  const withCycle = <T extends { weight: number; poolingK: number } | undefined>(a: T) => cycleDrift
    ? { ...(a ?? { weight: 0, poolingK: 0 }), drift: (g0: string) => cycleDrift[g0 === values.place ? values["place-county"]! : g0] ?? 0, ...(cycleShape ? { driftShape: cycleShape } : {}) }
    : a;
  const centreSetting = ((): "mean" | "median" => {
    const c = values["baseline-centre"];
    if (c !== undefined) { if (c !== "mean" && c !== "median") throw new Error("--baseline-centre must be mean or median"); return c; }
    return base.parameters.some((q) => q.id === "centre_on_median") && v(base, "centre_on_median") === 1 ? "median" : "mean";
  })();
  // E-120 metro-first (--baseline-metro): pools and the delineation in force at the last data year (real time).
  const metro = values["baseline-metro"] ? ((): { k: number; share: Map<number, Float64Array>; group: Map<number, Float64Array>; shareBands: number[]; groupBands: number[]; cbsa: Record<string, string>; vintage: string } => {
    const pf = JSON.parse(readFileSync(values["baseline-metro"]!, "utf8")) as { k: number; share_bands: number[]; group_bands: number[]; share_errors: Record<string, number[]>; group_errors: Record<string, number[]>; delineations: string; sealed_excluded?: { county_years_dropped: number } };
    if (!pf.sealed_excluded?.county_years_dropped) throw new Error(`--baseline-metro ${values["baseline-metro"]}: pools not built with sealed county-years dropped (D-087)`);
    const del = JSON.parse(readFileSync(pf.delineations, "utf8")) as { origin_vintage: Record<string, string>; vintages: Record<string, Record<string, string>> };
    const vintage = del.origin_vintage[String(lastDataYear)] ?? (lastDataYear > 2025 ? del.origin_vintage["2025"] : undefined); // a newer bulletin needs a new delineations file
    if (!vintage) throw new Error(`--baseline-metro: no delineation vintage for data ending ${lastDataYear}`);
    const m = (o: Record<string, number[]>) => new Map(Object.entries(o).map(([b, e]) => [Number(b), Float64Array.from(e)]));
    return { k: pf.k, share: m(pf.share_errors), group: m(pf.group_errors), shareBands: pf.share_bands, groupBands: pf.group_bands, cbsa: del.vintages[vintage]!, vintage };
  })() : undefined;
  const bandOf = (x: number, cuts: number[]) => { let b = 0; while (b < cuts.length && x >= cuts[b]!) b++; return b; };
  const split = values["baseline-split"] ? ((): { k: number; share: Map<number, Float64Array>; bands: number[] } => {
    const pf = JSON.parse(readFileSync(values["baseline-split"]!, "utf8")) as { k: number; share_bands: number[]; share_errors: Record<string, number[]>; sealed_excluded?: { county_years_dropped: number } };
    if (!pf.sealed_excluded?.county_years_dropped) throw new Error(`--baseline-split ${values["baseline-split"]}: pools not built with sealed county-years dropped (D-087)`);
    return { k: pf.k, bands: pf.share_bands, share: new Map(Object.entries(pf.share_errors).map(([b, e]) => [Number(b), Float64Array.from(e)])) };
  })() : undefined;
  if (split && (values["baseline-metro"] || values["baseline-cycle-drift"])) throw new Error("--baseline-split is a separate candidate (E-152); not combined");
  // E-188 (D-326): the champion's medians M (C3, C4, C5; model/src/e188.ts) and its two-level ranges (C2 with C1) from the
  // production pools file. The window is years 2 to 6 of the data (one bridge year, k = 2.5), as the pools were built.
  const e188 = values["baseline-e188"] ? ((): { median: Map<string, number>; residual: (g: string) => Float64Array; statePool: Float64Array } => {
    type PF = { experiment: string; window: string; k: number; beta: number; last_data_year: number; county_pools: { resolve: Record<string, string>; pools: Record<string, number[]> };
      state_pool: number[]; normal_u14: Record<string, number | null>;
      // D-327 (amendment 2), present only when adopted: the regime pools and each state's pick; the C5 gap form.
      state_pool_regime?: Record<string, number[]>; state_pick?: Record<string, string>; c5_gap?: string;
      // D-327 final: the C4 trough guard with every state's regime at the production origin, and the typed counties
      c4_trough_guard?: string; state_regime_at_origin?: Record<string, string | null>; typed_counties?: string[] };
    const pf = JSON.parse(readFileSync(values["baseline-e188"]!, "utf8")) as PF;
    if (pf.experiment !== "E-188" || pf.window !== "h2_6") throw new Error(`--baseline-e188 ${values["baseline-e188"]}: not the E-188 production pools (pipeline/e188_pools.py production)`);
    if (pf.last_data_year !== lastDataYear || v(base, "horizon_start_year") !== lastDataYear + 2) throw new Error(`--baseline-e188: pools built for data through ${pf.last_data_year} and years 2 to 6; this run has data through ${lastDataYear} and starts reporting in ${v(base, "horizon_start_year")}`);
    const yrs = Array.from({ length: 5 }, (_, k) => lastDataYear - 4 + k);
    // 1-4 and 5+ unit series by county-year, retired codes mapped by the same shares as units_total (D-239)
    const ser = new Map<string, [number, number]>();
    const add = (g: string, y: number, a: [number, number], w: number) => { const p = ser.get(`${g}|${y}`); ser.set(`${g}|${y}`, [(p?.[0] ?? 0) + a[0] * w, (p?.[1] ?? 0) + a[1] * w]); };
    const ownKeys = new Set(mine.filter((r) => !successors[r.geoid]).map((r) => `${r.geoid}|${Number(r.year)}`));
    for (const r of mine) {
      const a = [r.units_1, r.units_2, r.units_34, r.units_5p].map(num);
      if (a.some((x) => x == null || !Number.isFinite(x))) continue;
      const pair: [number, number] = [a[0]! + a[1]! + a[2]!, a[3]!];
      if (!successors[r.geoid]) add(r.geoid, Number(r.year), pair, 1);
      else for (const [g, w] of Object.entries(successors[r.geoid]!)) if (!ownKeys.has(`${g}|${Number(r.year)}`)) add(g, Number(r.year), pair, w);
    }
    const tot = (c: { units: number[] }) => c.units.slice(-5);
    let sl1 = 0, sl3 = 0;
    for (const c of input.counties) { const x = tot(c); sl1 += x[4]!; sl3 += (x[2]! + x[3]! + x[4]!) / 3; }
    const g = Math.log((sl1 + 1) / (sl3 + 1)); // C4 signal from the state's counties
    // D-327 trough guard: k = 0 when the state is at or below normal (as-of) and its momentum is negative
    if (pf.c4_trough_guard !== undefined && pf.c4_trough_guard !== "off" && pf.c4_trough_guard !== "below_normal_negative_g") throw new Error(`--baseline-e188: unknown c4_trough_guard ${pf.c4_trough_guard}`);
    const kProd = pf.c4_trough_guard === "below_normal_negative_g" && pf.state_regime_at_origin?.[stateFips] === "normal" && g < 0 ? 0 : pf.k;
    const median = new Map<string, number>();
    const residual = new Map<string, Float64Array>();
    // D-327 c5_gap "state_demeaned": the median C5 gap of this state's counties with a normal (sample median, as the pools build)
    let gapOffset = 0;
    if (pf.c5_gap === "state_demeaned") {
      const gs: number[] = [];
      const typed = pf.typed_counties ? new Set(pf.typed_counties) : undefined; // typed counties only, as the pools build
      for (const c of input.counties) {
        const n = pf.normal_u14[c.geoid], p = yrs.map((y) => ser.get(`${c.geoid}|${y}`));
        if (typed && !typed.has(c.geoid)) continue;
        if (n != null && p.every(Boolean)) gs.push(normalGap((p[2]![0] + p[3]![0] + p[4]![0]) / 3, n));
      }
      gs.sort((a, b) => a - b);
      gapOffset = gs.length ? (gs.length % 2 ? gs[(gs.length - 1) / 2]! : (gs[gs.length / 2 - 1]! + gs[gs.length / 2]!) / 2) : 0;
    } else if (pf.c5_gap !== undefined && pf.c5_gap !== "raw") throw new Error(`--baseline-e188: unknown c5_gap ${pf.c5_gap}`);
    for (const c of input.counties) {
      const p = yrs.map((y) => ser.get(`${c.geoid}|${y}`));
      if (p.some((x) => !x)) throw new Error(`--baseline-e188: ${c.geoid} has no 1-4 and 5+ unit split for every year ${yrs[0]}-${yrs[4]}`);
      const lv = (j: 0 | 1) => { const x = p.map((q) => q![j]); return { last1: x[4]!, last3: (x[2]! + x[3]! + x[4]!) / 3, avg5: x.reduce((a, b) => a + b, 0) / 5 }; };
      const n = pf.normal_u14[c.geoid];
      median.set(c.geoid, e188Point({ u14: lv(0), u5: lv(1), normal: n == null ? undefined : n, g, k: kProd, beta: pf.beta, gapOffset }).median);
      const key = pf.county_pools.resolve[`${countyType(c.geoid)}|${sizeBand(tot(c).reduce((a, b) => a + b, 0))}`];
      if (!key || !pf.county_pools.pools[key]) throw new Error(`--baseline-e188: no residual pool for ${c.geoid}`);
      residual.set(c.geoid, Float64Array.from(pf.county_pools.pools[key]!));
    }
    const pick = pf.state_pick?.[stateFips] ?? "all";
    const statePool = pick === "all" ? pf.state_pool : pf.state_pool_regime?.[pick];
    if (!statePool) throw new Error(`--baseline-e188: no state shock pool ${pick} for state ${stateFips}`);
    return { median, residual: (gid: string) => residual.get(gid)!, statePool: Float64Array.from(statePool) };
  })() : undefined;
  // D-336: the range pools (pipeline/d336_ranges.py production) for a current county-panel run, unless off.
  const d336 = D336_ON ? ((): { residualFor: (inp: BaselineInput) => (g: string) => Float64Array; statePool: Float64Array; pick: string } => {
    type PF = { decision: string; window: string; last_data_year: number; county_pools: { resolve: Record<string, string>; pools: Record<string, number[]> };
      state_pool: number[]; state_pool_regime: Record<string, number[]>; state_pick: Record<string, string> };
    const pf = JSON.parse(readFileSync(D336_PATH, "utf8")) as PF;
    if (pf.decision !== "D-336" || pf.window !== "h2_6") throw new Error(`${D336_PATH}: not the D-336 range pools (pipeline/d336_ranges.py production)`);
    if (pf.last_data_year !== lastDataYear || v(base, "horizon_start_year") !== lastDataYear + 2) throw new Error(`D-336 ranges: pools built for data through ${pf.last_data_year} and years 2 to 6; this run has data through ${lastDataYear} and starts reporting in ${v(base, "horizon_start_year")} (--baseline-ranges freeze3 runs without them)`);
    // each county's pool by type and as-of size band (five-year total to the last data year), for whichever panel runs
    const pools = new Map(Object.entries(pf.county_pools.pools).map(([k, x]) => [k, Float64Array.from(x)]));
    const residualFor = (inp: BaselineInput) => {
      const m = new Map<string, Float64Array>();
      for (const c of inp.counties) {
        const key = pf.county_pools.resolve[`${countyType(c.geoid)}|${sizeBand(c.units.slice(-5).reduce((a, b) => a + b, 0))}`];
        if (!key || !pools.get(key)) throw new Error(`D-336 ranges: no residual pool for ${c.geoid}`);
        m.set(c.geoid, pools.get(key)!);
      }
      return (gid: string) => m.get(gid)!;
    };
    const pick = pf.state_pick[stateFips] ?? "all";
    const statePool = pick === "all" ? pf.state_pool : pf.state_pool_regime[pick];
    if (!statePool) throw new Error(`D-336 ranges: no state shock pool ${pick} for state ${stateFips}`);
    return { residualFor, statePool: Float64Array.from(statePool), pick };
  })() : undefined;
  // E-200 (D-441): this state's range scales for the run's window (h1_5 when reporting starts the year after the data,
  // h2_6 two years after) and its regime at the origin (pooled scales where the state has none)
  const e200 = E200_ON ? (() => {
    type Cell = { lo: number; hi: number };
    type SF = { decision: string; regime_origin: number; production_window: { report_start_minus_last_data_year: Record<string, string> };
      scales: Record<string, Record<"state" | "county", Record<string, Cell>>>; state_regime_at_origin: Record<string, string | null> };
    const f = JSON.parse(readFileSync(E200_PATH, "utf8")) as SF;
    if (f.decision !== "D-441") throw new Error(`${E200_PATH}: not the E-200 range scales (pipeline/e200_ranges.py calibrate)`);
    const wArg = values["e200-window"];
    if (wArg !== undefined && (!E189_OUT || (wArg !== "h1_5" && wArg !== "h2_6"))) throw new Error("--e200-window h1_5|h2_6 goes with --e189-forecast only");
    const w = wArg ?? f.production_window.report_start_minus_last_data_year[String(FIRST_REPORT_YEAR - lastDataYear)];
    if (!w || !f.scales[w]) throw new Error(`E-200 ranges: no scales for reporting ${FIRST_REPORT_YEAR - lastDataYear} years after the data (--baseline-ranges freeze3 runs without them)`);
    if (f.regime_origin !== lastDataYear) throw new Error(`E-200 ranges: regimes recorded for data through ${f.regime_origin}; this run has data through ${lastDataYear}`);
    const regime = f.state_regime_at_origin[stateFips] ?? null;
    // the registered cell order: state = regime, then pooled; county = group|regime, group, then pooled (group: small if the
    // as-of five-year total is under 20 homes, urban by county type, else other)
    const pickCell = (c: Record<string, Cell>, keys: string[]): Cell => { const k = keys.find((x) => c[x]) ?? "all"; return { lo: c[k]!.lo, hi: c[k]!.hi }; };
    const sc = f.scales[w]!;
    const state = pickCell(sc.state, regime ? [regime] : []);
    const countyCell = (geoid: string, t5: number): Cell => {
      const g = sizeBand(t5) === 1 ? "small" : countyType(geoid) === "urban" ? "urban" : "other";
      return pickCell(sc.county, [...(regime ? [`${g}|${regime}`] : []), g]);
    };
    return { window: w, regime: regime ?? "none (pooled scales)", state, countyCell, county_cells: sc.county };
  })() : undefined;
  const large5 = new Map(split ? mine.map((r) => [`${r.geoid}|${r.year}`, num(r.units_5p) ?? 0]) : []);
  // --baseline-split applies to the county panel only: a --place run keeps production's city series (the run ID still
  // names the pools); no warning is printed here, because nothing may print before the no-inspection guard (D-157).
  if (values["baseline-metro"] && values["baseline-cycle-drift"]) throw new Error("--baseline-metro and --baseline-cycle-drift are separate candidates (E-120, E-121); not combined");
  const runBase = (inp: BaselineInput, D: number, p: Draws, over: Over = {}) => {
    const fit = over.fit ?? fit0;
    // E-134: the chosen economy (or the one asked for); typical leaves every setting as in production.
    const econ = over.economy ?? ECONOMY;
    const econOn = econ !== "typical";
    const econShift = econOn ? ECON!.f.conditions[econ].shift_by_type : undefined;
    const econWidths = econOn ? ECON!.widths.get(econ)! : undefined;
    const econType = (g0: string) => countyType(g0 === values.place ? values["place-county"]! : g0);
    if (econOn && over.rangeErrors) throw new Error("--economy: a run with its own range errors (city series) has no economy widths");
    const metroRun = metro && !over.rangeErrors && !over.place && inp.counties.every((c) => /^\d{5}$/.test(c.geoid) && c.geoid.startsWith(stateFips));
    const groups = metroRun ? buildGroups(inp, (g) => (metro!.cbsa[g] ? `M${metro!.cbsa[g]}|${stateFips}` : `R|${stateFips}`)) : undefined;
    const groupN3 = groups ? new Map(groups.input.counties.map((c) => [c.geoid, startYears * (c.units.slice(-startYears).reduce((a, b) => a + b, 0) / startYears)])) : undefined;
    const settings: BaselineSettings = {
      horizonYears: v(base, "horizon_years"),
      firstReportYear: FIRST_REPORT_YEAR,
      fitWindowYears: fit,
      startLevelYears: startYears,
      trendDamping: over.damping === undefined
        ? { value: damping.value, distribution: damping.distribution }
        : { value: over.damping, distribution: { type: "fixed" as const } },
      shockCapLog: over.cap ?? v(base, "shock_cap_log"),
      persistence: rhoDist(fit === fit0 ? persistence.rho : estimatePersistence(inp, fit).rho),
      draws: D,
      seed,
      rangeErrors: over.rangeErrors ?? rangeErrors, rangeIndependence: v(base, "range_independence"), anchor: withCycle(over.place ? anchorPlace : anchorSetting), centre: centreSetting,
      // A place would take its county's type, as production range widths do; every condition's widths cover all three
      // types, so with --economy each county is calibrated (production's widths file is always present too).
      ...(econOn ? { levelShift: (g: string) => econShift![econType(g)]!, rangeErrors: (g: string) => econWidths!.get(econType(g)) } : {}),
      // E-188 (opt-in): the champion's medians and two-level ranges for the county panel; city series unchanged
      ...(e188 && !over.rangeErrors && !over.place && inp.counties.every((c) => e188.median.has(c.geoid)) ? { rangeErrors: undefined, e188: {
        pointRule: "e188" as const, rangeModel: "two_level" as const, origin: lastDataYear, median: (g: string) => e188.median.get(g)!, residualQ: e188.residual,
        stateShock: stateShockDraws(e188.statePool, D, e188StateSeed(seed, stateFips, lastDataYear)) } } : {}),
      // D-336 (default): freeze-3 medians with the E-188 range layer, for the current county panel of the typical economy
      ...(d336 && !over.rangeErrors && !over.place && !econOn && !metroRun && inp.counties.every((c) => /^\d{5}$/.test(c.geoid)) ? { d336: {
        origin: lastDataYear, residualQ: d336.residualFor(inp), stateShock: stateShockDraws(d336.statePool, D, e188StateSeed(seed, stateFips, lastDataYear)) } } : {}),
      // E-200 (default, model version 6): the widened range draws, for the current county panel of the typical economy
      ...(e200 && !over.rangeErrors && !over.place && !econOn && !metroRun && inp.counties.every((c) => /^\d{5}$/.test(c.geoid)) ? { e200: { state: e200.state, county: ((m) => (g: string) => m.get(g)!)(new Map(inp.counties.map((c) => [c.geoid, e200.countyCell(c.geoid, c.units.slice(-5).reduce((a, b) => a + b, 0))]))) } } : {}),
    };
    const splitRun = split && !over.rangeErrors && !over.place && inp.counties.every((c) => /^\d{5}$/.test(c.geoid) && c.geoid.startsWith(stateFips));
    const raw = splitRun
      ? runSplitFirst(inp, (g, y) => large5.get(`${g}|${y}`) ?? 0, settings, { groupOf: () => `S|${stateFips}`, poolingK: split!.k, shareErrors: (_g, n) => split!.share.get(bandOf(n, split!.bands)) })
      : groups
      ? allocateToCounties(inp, groups, runBaseline(groups.input, {
        ...settings, persistence: rhoDist(estimatePersistence(groups.input, fit).rho),
        ...(settings.anchor ? { anchor: { ...settings.anchor, drift: undefined } } : {}), // aggregates are not counties (no drift in production)
        rangeErrors: (gid: string) => metro!.group.get(bandOf(groupN3!.get(gid)!, metro!.groupBands)),
      }, { keepCountyYearDraws: true }), settings, { poolingK: metro!.k, shareErrors: (_g, n) => metro!.share.get(bandOf(n, metro!.shareBands)) })
      : runBaseline(inp, settings, { keepCountyYearDraws: true });
    const mult = conditionMultipliers(conditionsFor(over.shift ?? shift0, over.drift ?? drift0), {
      shareNow: get(p, "share_penciling_now"), sigma: get(p, "yield_dispersion"), premium: get(p, "risk_premium_small_builder"),
      passThrough: get(p, "rate_passthrough"),
    });
    // Credit and demand channel (E-046): 1 unless a stress or what-if enters a job or lending shock.
    const ch = channelMultipliers(raw.years.length, raw.bridgeYears.length, demandShock.jobs, creditShock,
      get(p, "baseline_job_growth_elasticity"), get(p, "baseline_lending_tightening_elasticity"));
    // D-165 stress: a level uplift on every baseline draw (the partial shift of demand to new construction).
    const up = SLK ? 1 + SLK.uplift : undefined;
    return applyConditions(raw, mult.map((m, h) => m.map((x, d) => (up === undefined ? x * ch[h]![d]! : x * ch[h]![d]! * up))));
  };
  let baseline = runBase(input, draws, params); // D-439: reassigned once below to the trend plus the ledger laws
  if (E189_OUT) {
    // E-189 (D-337): the frozen forecast record: per county and for the state (per-draw sums over the state's counties),
    // the quantiles of each reported year's draws. Nothing else is computed; nothing is printed.
    if (values.place || asOf || REFIT) throw new Error("--e189-forecast: a county-panel production run only (no --place, --as-of or --refit)");
    const yd = baseline.countyYearDraws!;
    if (baseline.counties.some((c, i) => c.geoid !== input.counties[i]!.geoid)) throw new Error("--e189-forecast: county order differs from the input");
    const sy = stateYears(yd, baseline.years.length, draws);
    const rnd = (o: Record<string, number>) => Object.fromEntries(Object.entries(o).map(([k, x]) => [k, Math.round(x * 100) / 100]));
    // D-341: with the D-336 layer on, a county's quantiles are those of its D-336 range draws with freeze-3's P50 in the
    // middle (as published, d336Range); the state's stay freeze-3's (per-draw sums of the freeze-3 draws). Off: freeze-3's.
    // E-200 (D-441): county quantiles from the county's widened draws and the state's from its own widened draws, each P50
    // the freeze-5 draws'.
    const layer = baseline.d336 ?? baseline.e200;
    const alt = layer?.countyYearDraws;
    if (layer && !alt) throw new Error("--e189-forecast: range-layer county year draws missing");
    const stateQ = (h: number) => (baseline.e200 ? { ...quantiles(baseline.e200.stateYearDraws[h]!), p50: quantiles(sy[h]!).p50! } : quantiles(sy[h]!));
    const countyQ = (i: number, h: number) => {
      const f3 = quantiles(yd[i]![h]!);
      return alt ? { ...quantiles(alt[i]![h]!), p50: f3.p50! } : f3;
    };
    const doc = {
      experiment: "E-189", decision: "D-337", state_fips: stateFips, last_data_year: lastDataYear, years: baseline.years,
      draws, seed, method: baseline.method,
      model_code_sha256: (() => { const h = createHash("sha256"); for (const f of readdirSync("model/src").filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(`model/src/${f}`)); return h.digest("hex"); })(),
      settings: { first_report_year: FIRST_REPORT_YEAR, baseline_e188: values["baseline-e188"] ?? null, pins: pins.map(([id, x]) => `${id}=${x}`),
        ...(baseline.d336 ? { ranges: "d336_counties_freeze3_state" } : {}), ...(baseline.e200 ? { ranges: "e200", e200: { window: e200!.window, regime: e200!.regime, state: e200!.state, county_cells: e200!.county_cells } } : {}) },
      state: Object.fromEntries(baseline.years.map((y, h) => [String(y), rnd(stateQ(h))])),
      // county type (model/src/eligibility.ts rule) and the as-of five-year total (data years last-4..last; the size band input)
      counties: Object.fromEntries(baseline.counties.map((c, i) => [c.geoid, { type: countyType(c.geoid), t5: input.counties[i]!.units.slice(-5).reduce((a, b) => a + b, 0),
        ...Object.fromEntries(baseline.years.map((y, h) => [String(y), rnd(countyQ(i, h))])) }])),
    };
    mkdirSync(resolve(E189_OUT, ".."), { recursive: true });
    writeFileSync(E189_OUT, JSON.stringify(doc) + "\n");
    process.exit(0);
  }
  const napkin = napkinCheck(baseline);
  const flags = countyFlags(baseline);

  mark("baseline");
  // --- county contexts for scenarios (same county order as the baseline)
  const lastYear = input.years[input.years.length - 1]!;
  const ref = permits.filter((r) => r.state_fips === REFERENCE_FIPS);
  const refValuation1 = valuation(ref, lastYear, "1");
  const refAcs = acs.get(REFERENCE_FIPS);
  if (!refAcs?.median_gross_rent_usd || !Number.isFinite(refValuation1)) throw new Error("California reference data missing — run `make data`");
  const stateValuation1 = valuation(mine, lastYear, "1");
  const stateValuationAll = valuation(mine, lastYear, "total");
  const stateValuationMulti = valuation(mine, lastYear, "multi");
  const stateShareMulti = shareMulti(mine, lastYear);
  const todAnchorAcs = acs.get(TOD_ANCHOR_GEOID);
  const todAnchorValuation1 = valuation(permits.filter((r) => r.geoid === TOD_ANCHOR_GEOID), lastYear, "1");
  if (!todAnchorAcs?.median_gross_rent_usd || !Number.isFinite(todAnchorValuation1)) throw new Error("Montgomery County, MD (TOD anchor) data missing — run `make data`");
  const mmRefRows = permits.filter((r) => r.geoid === MM_REFERENCE_GEOID);
  const mmRefAcs = acs.get(MM_REFERENCE_GEOID);
  const mmRefValuation1 = valuation(mmRefRows, lastYear, "1");
  if (!mmRefAcs?.median_gross_rent_usd || !mmRefAcs.median_value_usd || !Number.isFinite(mmRefValuation1)) {
    throw new Error("Portland (Multnomah County) reference data missing — run `make data`");
  }
  const byCounty = Map.groupBy(mine, (r) => r.geoid);
  const missingAcs: string[] = [];
  const contexts: CountyContext[] = input.counties.map((c) => {
    const rows = byCounty.get(c.geoid) ?? [];
    const a = acs.get(c.geoid);
    if (!a?.units_1_detached || !a.median_gross_rent_usd) missingAcs.push(c.name);
    const v1 = valuation(rows, lastYear, "1");
    const vAll = valuation(rows, lastYear, "total");
    const vMulti = valuation(rows, lastYear, "multi");
    const sMulti = shareMulti(rows, lastYear);
    return {
      geoid: c.geoid,
      name: c.name,
      sfDetached: a?.units_1_detached ?? 0,
      medianGrossRent: a?.median_gross_rent_usd ?? 0,
      // Counties with no recent single-family permits use the state average.
      costScaler: (Number.isFinite(v1) ? v1 : stateValuation1) / refValuation1,
      valuationPerUnit: Number.isFinite(vAll) ? vAll : stateValuationAll,
      medianValue: a?.median_value_usd ?? 0,
      // Counties with no recent multi-home permits use state averages.
      valuationMultiPerUnit: Number.isFinite(vMulti) ? vMulti : stateValuationMulti,
      shareMultiUnit: Number.isFinite(sMulti) ? sMulti : stateShareMulti,
      renterShareDetached: a?.renter_1_detached != null && a.owner_1_detached != null && a.owner_1_detached + a.renter_1_detached > 0
        ? a.renter_1_detached / (a.owner_1_detached + a.renter_1_detached) : 0,
    };
  });

  // --- municipal exclusions (bill overlays, D-093): the share of each county the reform reaches. Every other increment
  // reads c.reformReach; these do not (the run's excluded_places.not_applied, and the district split's scope, D-205).
  const EXCLUSION_NOT_APPLIED: Record<string, string> = { tod_benchmark: "station-area homes are not split by place", value_gap: "describes counties, not a reform",
    office_conversion_scenario: "the downtown office market is estimated as it is; the exclusion does not change it" };
  let exclusionOut: Record<string, unknown> | undefined;
  // D-381 reach_population: the county-subdivision table (SHA-256 checked against data/frozen/manifest.json), read only
  // away from the official setting ("statewide"). Population and county settings act through c.reformReach (the same
  // scope as --exclude-places, D-205); hb2185 acts on missing middle only, as tiers (REACH_TIERS).
  let reachRows: ExcludedPlace[] = [];
  let REACH_TIERS: { maxUnits: number; lots: number }[][] | undefined;
  let reachOut: Record<string, unknown> | undefined;
  const reachParts: MunicipalPart[] = [];
  const reachCounty: CountyHomes = new Map();
  let optRows: ExcludedPlace[] = [];
  let excludedPlaceRows: ExcludedPlace[] = []; // the --exclude-places rows, nested in HB 2185's 602(d) tiers (freeze-5)
  let optOut: Record<string, unknown> | undefined;
  let optFloor = 0;
  const optWeight = new Map<string, number>(); // D-388: opted-out municipality -> floor share it keeps
  if (F5_REACH !== undefined || F5_OPT) {
    const manifest = JSON.parse(readFileSync("data/frozen/manifest.json", "utf8")) as { files: { file: string; sha256: string }[] };
    const csv = (path: string) => {
      const want = manifest.files.find((f) => f.file === path)?.sha256;
      const got = createHash("sha256").update(readFileSync(path)).digest("hex");
      if (!want || want !== got) throw new Error(`--reach-population: ${path} does not match its SHA-256 in data/frozen/manifest.json`);
      const [head, ...lines] = readFileSync(path, "utf8").trim().split("\n");
      const cols = head!.split(",");
      return lines.map((l) => { const x = l.split(","); return Object.fromEntries(cols.map((c, i) => [c, x[i]!])) as Record<string, string>; });
    };
    for (const r of csv(REACH_PARTS)) if (r.geoid!.startsWith(stateFips)) reachParts.push({ geoid: r.geoid!, pop2020: +r.pop_2020!, landSqM: +r.aland_m2!, sfDetached: +r.sf_detached!, housingUnits: +r.homes_all! });
    for (const r of csv(REACH_COUNTIES)) reachCounty.set(r.county!, { sfDetached: +r.sf_detached!, housingUnits: +r.homes_all! });
  }
  if (F5_REACH !== undefined) {
    const x = F5_REACH;
    const setting: ReachSetting = x === "hb2185" ? "statewide"
      : x.startsWith("counties:") ? { counties: x.slice("counties:".length).split(",").filter(Boolean) }
      : /^\d+$/.test(x) ? { minPopulation: Number(x) }
      : (() => { throw new Error(`--reach-population ${x}: statewide, a whole number, hb2185 or counties:<5-digit>,...`); })();
    if (typeof setting === "object" && "counties" in setting) for (const g of setting.counties) if (!contexts.some((c) => c.geoid === g)) throw new Error(`--reach-population: county ${g} is not a county of this run`);
    reachRows = reachExclusions(reachParts, reachCounty, setting, EXCLUDE.map((e) => e.place));
    reachOut = { setting: x, ...(x === "hb2185" ? { district_reading_share: F5_DISTRICT_SHARE } : {}), parts_excluded: reachRows.length,
      municipalities_excluded: new Set(reachRows.map((r) => municipality(r.place))).size,
      // lane U/F (docs/f5-wiring/UF.md): the exact county parts left out, so the funnel can set them to 0
      excluded_county_subdivisions: reachRows.map((r) => r.place),
      source: `${REACH_PARTS} and ${REACH_COUNTIES} (2020 census population and land area, ACS B25024 homes; D-381)`,
      disclosure: REACH_DISCLOSURE, bias: "under" };
  }
  // D-388 opt_out (docs/f5-wiring/I.md): one seeded selection of whole municipalities per run, after places and reach.
  if (F5_OPT) {
    const optFile = parseYaml(readFileSync(OPT_PARAMS, "utf8")) as AssumptionFile & { disclosure: string; bias: string; bias_reason: string; evidence_label: string; selection_seeds: string[] };
    const errs = validateAssumptions(optFile, OPT_PARAMS); if (errs.length) throw new Error(errs.join("\n"));
    if (!TRACKER) throw new Error("--opt-out: the town tracker (assumptions/local_implementation/42.json) is needed for the restrictive-town weight");
    optFloor = F5_OPT === "no-floor" ? 0 : (F5_FLOOR ?? param(optFile, "f4_floor_credit").value);
    const setting: OptOutSetting = { share: F5_OPT_SHARE ?? param(optFile, "f4_opt_out_share").value, floor: optFloor,
      restrictiveWeight: F5_OPT_WEIGHT ?? param(optFile, "f4_opt_out_restrictive_weight").value, restrictive: restrictiveTowns(TRACKER.municipalities as { geoid: string; adu: { status: string } }[]) };
    const stream = optFile.selection_seeds[F5_OPT_SEED - 1]!;
    const already = [...EXCLUDE.map((e) => e.place), ...new Set(reachRows.map((e) => municipality(e.place)))];
    const opt = optOutExclusions(reachParts, reachCounty, setting, makeRng(streamSeed(seed, stream)), already, F5_REACH === "hb2185" ? { hb2185Homes: 2, districtShare: F5_DISTRICT_SHARE } : "statewide");
    optRows = opt.rows;
    for (const m of opt.municipalities) optWeight.set(m, optFloor);
    optOut = { setting: F5_OPT === "no-floor" ? "opt-out, no floor" : "opt-out with a floor", share_setting: setting.share, floor_credit: optFloor, restrictive_weight: setting.restrictiveWeight,
      selection_seed: F5_OPT_SEED, selection_stream: stream, municipalities_opted_out: opt.municipalities.length,
      share_taken: opt.reachedSfDetached > 0 ? Number((opt.optedOutSfDetached / opt.reachedSfDetached).toFixed(4)) : 0,
      opted_out_municipalities: opt.municipalities, label: optFile.evidence_label, disclosure: optFile.disclosure, bias: optFile.bias, bias_reason: optFile.bias_reason,
      seeds_note: "one seeded choice of towns per run; the spread across the three selection seeds is shown beside the result (D-388 ruling 1)" };
    // freeze-5 (D-396 Minor 1, step 4): under HB 2185's 602(d) reading the choice stays the one statewide seeded choice
    // (the same definition as every other run), so part of the opted-out share can fall on towns missing middle does not
    // reach anyway; that part is measured and disclosed.
    if (F5_REACH === "hb2185") {
      const outside = new Set(reachExclusions(reachParts, reachCounty, { hb2185Homes: 2 }, []).map((r) => municipality(r.place)));
      const sfOf = new Map<string, number>(); for (const p of reachParts) sfOf.set(municipality(p.geoid), (sfOf.get(municipality(p.geoid)) ?? 0) + p.sfDetached);
      const inOutside = opt.municipalities.filter((m) => outside.has(m)).reduce((t, m) => t + sfOf.get(m)!, 0);
      optOut.hb2185_602d = { opted_out_share_in_towns_outside_every_tier: opt.optedOutSfDetached > 0 ? Number((inOutside / opt.optedOutSfDetached).toFixed(4)) : 0,
        disclosure: "The towns that opt out are one statewide seeded choice, the same choice as on every other run. Under HB 2185's section 602(d) reading missing middle does not reach the smallest towns at all, so the part of the opted-out share that falls on those towns removes no missing-middle homes; it still removes the other policies' homes there." };
    }
  }
  if (EXCLUDE.length || reachRows.length || optRows.length) {
    const rows = new Map((await read<{ geoid: string; units_1_detached: number | null; units_in_structure_total: number | null; vintage: number }>("acs5_place_housing", ["geoid", "units_1_detached", "units_in_structure_total", "vintage"])).map((r) => [r.geoid, r]));
    const need = (g: string) => {
      const r = rows.get(g);
      if (r?.units_1_detached == null || r.units_in_structure_total == null) throw new Error(`--exclude-places: ACS counts missing for ${g} in ${DATA}/acs5_place_housing.parquet`);
      return r;
    };
    excludedPlaceRows = EXCLUDE.map(({ place, county }) => {
      if (county.slice(0, 2) !== stateFips) throw new Error(`--exclude-places: county ${county} is not in state ${stateFips}`);
      if (!contexts.some((c) => c.geoid === county)) throw new Error(`--exclude-places: county ${county} is not a county of this run`);
      const p = need(place), c = need(county);
      return { place, county, placeSfDetached: p.units_1_detached!, countySfDetached: c.units_1_detached!, placeHousingUnits: p.units_in_structure_total!, countyHousingUnits: c.units_in_structure_total! };
    });
    const reach = reformReach([...excludedPlaceRows, ...reachRows, ...optRows]);
    for (const c of contexts) { const r = reach.get(c.geoid); if (r) c.reformReach = { lots: r.lots, units: r.units }; }
    // D-381: with a reach setting a county may list hundreds of county subdivisions, so their count is written instead.
    const placesOf = (ps: string[]) => (reachRows.length || optRows.length ? { places: ps.filter((x) => x.length === 7), county_subdivisions_excluded: ps.filter((x) => x.length === 10).length } : { places: ps });
    exclusionOut = {
      places: EXCLUDE.map((e) => `${e.place}:${e.county}`),
      ...(reachOut ? { reach_population: reachOut } : {}),
      ...(optOut ? { opt_out: optOut } : {}),
      counties: Object.fromEntries([...reach].map(([g, r]) => [g, { ...placesOf(r.places), lots_reached: Number(r.lots.toFixed(4)), homes_reached: Number(r.units.toFixed(4)) }])),
      applies_to: [] as string[], // filled once the scenarios are built: every scenario of the run not in not_applied (D-205)
      not_applied: EXCLUSION_NOT_APPLIED,
      method: (!EXCLUDE.length ? (optRows.length && !reachRows.length ? "D-388: each county's increment × the share of its single-family detached homes (lot-based scenarios) or of all its homes (parking, fees) outside the towns that opt out, those towns counted at the floor share; ACS 2020-2024 5-year B25024 county subdivisions (data/frozen/census_cousub_reach)." : "D-381: each county's increment × the share of its single-family detached homes (lot-based scenarios) or of all its homes (parking, fees) in the municipalities the setting reaches; ACS 2020-2024 5-year B25024 county subdivisions and counties of the same release (data/frozen/census_cousub_reach).")
        : `Each county's increment × the share of its single-family detached homes (lot-based scenarios) or of all its homes (parking, fees) outside the excluded places; ACS ${Number(rows.get(EXCLUDE[0]!.county)!.vintage) - 4}–${rows.get(EXCLUDE[0]!.county)!.vintage} 5-year B25024, places and counties of the same release. In a state with an ADU law in force, its 'current law alone' note covers the reformed area only.`) + (optRows.length && (EXCLUDE.length || reachRows.length) ? " D-388: towns that opt out are left out as well (one seeded choice of whole towns; an opted-out town counted at the floor share), after the places and the reach setting." : ""),
    };
  }

  // D-381 HB 2185 section 602(d) tiers for missing middle: r_k, the share of a county's lots in municipalities allowing
  // k homes or more (with any place exclusion nested); increment = MM(4) r4 + MM(3)(r3 - r4) + MM(2)(r2 - r3).
  if (F5_REACH === "hb2185") {
    // freeze-5: a place exclusion (the reach-uncertain run leaves out Philadelphia and Pittsburgh) is nested in every tier:
    // the places' own county parts are skipped by the tiers and the places counted once
    const placeRows: ExcludedPlace[] = excludedPlaceRows;
    // freeze-5 (D-396 Minor 1, step 1): the opt-out rows nested in each tier: rows of towns the tier already leaves out
    // are dropped, the rest kept at their floor weight (optOutExclusions), so 4 stays inside 3 inside 2.
    const tierRows = new Map<2 | 3 | 4, ExcludedPlace[]>();
    const r = (k: 2 | 3 | 4) => {
      const t = reachExclusions(reachParts, reachCounty, { hb2185Homes: k, districtShare: F5_DISTRICT_SHARE }, EXCLUDE.map((e) => e.place));
      tierRows.set(k, t);
      const out = new Set(t.map((e) => municipality(e.place)));
      return reformReach([...placeRows, ...t, ...optRows.filter((o) => !out.has(municipality(o.place)))]);
    };
    const [r2, r3, r4] = [r(2), r(3), r(4)];
    const at = (m: Map<string, { lots: number }>, g: string) => m.get(g)?.lots ?? 1;
    REACH_TIERS = contexts.map((c) => {
      const a4 = at(r4, c.geoid), a3 = at(r3, c.geoid), a2 = at(r2, c.geoid);
      if (!(a4 <= a3 + 1e-12 && a3 <= a2 + 1e-12)) throw new Error(`--reach-population hb2185: tiers not nested in ${c.geoid}`);
      return [{ maxUnits: 4, lots: a4 }, { maxUnits: 3, lots: a3 - a4 }, { maxUnits: 2, lots: a2 - a3 }];
    });
    reachOut = { ...reachOut, applies_to: ["missing_middle_benchmark"], tiers: HB2185_TIERS.map(([homes, pop, dens]) => ({ homes, population_at_least: pop, density_above_per_sq_mi: dens })),
      // freeze-5 (lane U/F): the exact county parts each tier leaves out (10-digit county subdivision codes), so the funnel
      // can set them to 0; at a district share above 0 they are only partly out (the share kept is in the county figures)
      excluded_county_subdivisions_by_tier: Object.fromEntries(([4, 3, 2] as const).map((k) => [String(k), tierRows.get(k)!.map((e) => e.place)])),
      counties: Object.fromEntries(contexts.map((c, i) => [c.geoid, { lots_reached_4: Number(REACH_TIERS![i]![0]!.lots.toFixed(4)), lots_reached_3_or_more: Number(at(r3, c.geoid).toFixed(4)), lots_reached_2_or_more: Number(at(r2, c.geoid).toFixed(4)) }])) };
    // an opt-out that takes no town (share 0) leaves no exclusion rows, so there is no earlier record to extend
    exclusionOut = optOut
      ? { ...(exclusionOut ?? { places: [], counties: {}, applies_to: [] as string[], not_applied: EXCLUSION_NOT_APPLIED }), reach_population: reachOut, opt_out: optOut, places: [],
        method: "D-381 and D-388 (freeze-5): HB 2185 section 602(d) tiers on missing middle, each tier with the opted-out towns nested in it (towns the tier already leaves out are not counted twice); the opt-out reaches every other scenario, as on any other run." + (exclusionOut ? " " + String(exclusionOut.method) : "") }
      : EXCLUDE.length
        // freeze-5: a place exclusion on the 602(d) reading reaches every scenario; the tiers nest it for missing middle
        ? { ...exclusionOut!, reach_population: reachOut, method: "D-381 (freeze-5): HB 2185 section 602(d) tiers on missing middle with the excluded places nested in every tier; the place exclusion reaches every other scenario. " + String(exclusionOut!.method) }
        : { reach_population: reachOut, places: [], counties: {}, applies_to: ["missing_middle_benchmark"], not_applied: {}, method: "D-381: HB 2185 section 602(d) tiers on missing middle only; every other scenario reaches statewide." };
  }

  // --- eligible lots and lot room (D-042, D-046): parcel counts where usable, else validated national estimates
  const elig = file("eligibility");
  type ErrRow = { class: "rural" | "suburban" | "urban"; error: number };
  const validation = JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as {
    lot_count: { coefficients: number[]; errors: ErrRow[]; chosen: string;
      state_pooling?: { between_state_variance: number; states: Record<string, { fips: string; shift: number; variance: number }>; within_errors: ErrRow[] } };
    lot_room: { coefficients: number[]; errors: ErrRow[] };
  };
  const byClass = (errs: ErrRow[]) => ({
    rural: errs.filter((e) => e.class === "rural").map((e) => e.error),
    suburban: errs.filter((e) => e.class === "suburban").map((e) => e.error),
    urban: errs.filter((e) => e.class === "urban").map((e) => e.error),
  });
  const truthRows = (JSON.parse(readFileSync("validation/eligible_lots_truth.json", "utf8")) as { rows: TruthRow[] }).rows;
  const usableTruth = new Map(truthRows
    .filter((t) => t.truth_definition === "single_family_detached" && t.sf_parcels != null && t.terms !== "restricted" && ["high", "medium"].includes(t.confidence))
    .map((t) => [t.geoid, t.sf_parcels!]));
  // Lot room from the county's own lot areas, where they cover most single-family parcels.
  const usableRoom = new Map(truthRows
    .filter((t) => usableTruth.has(t.geoid) && t.lot_bins_acres)
    .flatMap((t) => {
      const b = t.lot_bins_acres!;
      const known = b.lt_0115 + b.b0115_025 + b.b025_1 + b.b1_10 + b.ge_10;
      return known >= 0.8 * t.sf_parcels! ? [[t.geoid, 1 - b.lt_0115 / known] as [string, number]] : [];
    }));
  // E-119: state pooling on or off (flag, else the assumption entry if present; off when absent).
  const lotPooling = ((): boolean => {
    const f = values["lot-state-pooling"];
    if (f !== undefined) { if (f !== "on" && f !== "off") throw new Error("--lot-state-pooling must be on or off"); return f === "on"; }
    return elig.parameters.some((q) => q.id === "eligible_lot_state_pooling") && v(elig, "eligible_lot_state_pooling") === 1;
  })();
  const statePooling = ((): EligibilitySettings["statePooling"] => {
    if (!lotPooling) return undefined;
    const sp = validation.lot_count.state_pooling;
    if (!sp) throw new Error("validation/eligible_lots_validation.json has no lot_count.state_pooling — run `make validate`");
    const own = Object.values(sp.states).find((x) => x.fips === stateFips);
    // One state-shift draw per draw index, shared by all the state's counties (E-119 amendment, D-153).
    const zRng = makeRng(streamSeed(seed, "eligible_lot_state_shift")); // keyed stream (G0 item 6, D-206, E-158)
    const z = new Float64Array(draws);
    for (let d = 0; d < draws; d++) z[d] = sample({ type: "normal", mean: 0, sd: 1 }, 0, zRng);
    return { shift: own?.shift ?? 0, variance: own?.variance ?? sp.between_state_variance, withinErrorsByClass: byClass(sp.within_errors), z };
  })();
  const special = param(elig, "eligible_special_case_factor").distribution as { type: "uniform"; min: number; max: number };
  // Lot-room model: intercept, ln(density) and, when the chosen model has it, the pre-1940 share (else 0).
  const rc = [...validation.lot_room.coefficients, 0, 0].slice(0, 3);
  const eligSettings = {
    kByClass: { rural: v(elig, "eligible_k_rural"), suburban: v(elig, "eligible_k_suburban"), urban: v(elig, "eligible_k_urban") },
    suburbanFrom: v(elig, "density_suburban_from"),
    urbanFrom: v(elig, "density_urban_from"),
    lotErrorsByClass: byClass(validation.lot_count.errors),
    attachedDominantThreshold: v(elig, "eligible_attached_dominant_threshold"),
    denseCoreSfdShare: v(elig, "eligible_dense_core_sfd_share"),
    specialCaseFactor: { min: special.min, max: special.max },
    roomCoefficients: [rc[0]!, rc[1]!, rc[2]!] as [number, number, number],
    roomErrorsByClass: byClass(validation.lot_room.errors),
    ...(statePooling ? { statePooling } : {}),
  };
  // The validated lot-count model: one ratio ("constant") or one per density class ("density_class": b0, +suburban, +urban).
  const b = validation.lot_count.coefficients, perClass = validation.lot_count.chosen === "density_class";
  const kValidated = { rural: Math.exp(b[0]!), suburban: Math.exp(b[0]! + (perClass ? b[1]! : 0)), urban: Math.exp(b[0]! + (perClass ? b[2]! : 0)) };
  if ((["rural", "suburban", "urban"] as const).some((c) => Math.abs(eligSettings.kByClass[c] - kValidated[c]) > 5e-4)) {
    throw new Error("assumptions/eligibility.yaml eligible_k_* are out of step with the validation — run `make validate`");
  }
  const land = new Map((await read<LandRow>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const profile = (geoid: string, landSqmi: number) => {
    const a = acs.get(geoid);
    const det = a?.units_1_detached ?? 0, att = a?.units_1_attached ?? 0, hu = a?.housing_units ?? 0;
    return { acsDetached: det, housingUnits: hu, attachedShare: det + att > 0 ? att / (det + att) : 0,
             density: landSqmi > 0 ? hu / landSqmi : 0, pre1940: a?.year_built_total ? (a.built_1939_earlier ?? 0) / a.year_built_total : 0 };
  };
  const stateLand = (fips: string) => [...land].filter(([g]) => g.startsWith(fips)).reduce((t, [, x]) => t + x, 0);
  // Reference places get the same lot-room model, so borrowed rates stay like-for-like.
  const refRoom = (geoid: string, landSqmi: number) => { const pr = profile(geoid, landSqmi); return roomShareCentral(pr.density, pr.pre1940, eligSettings.roomCoefficients); };
  const aduRefRoom = refRoom(REFERENCE_FIPS, stateLand(REFERENCE_FIPS));
  const mmRefRoom = refRoom(MM_REFERENCE_GEOID, land.get(MM_REFERENCE_GEOID) ?? 0);
  const eligibility = contexts.map((c, i) => {
    const pr = profile(c.geoid, land.get(c.geoid) ?? 0);
    const e = eligibleLots({ ...pr, parcelCount: usableTruth.get(c.geoid), parcelRoomShare: usableRoom.get(c.geoid) }, eligSettings, draws, streamSeed(seed, `eligible_lots|${c.geoid}`));
    c.eligibleLotsDraws = e.draws;
    c.roomShareDraws = e.roomShare;
    c.densityClass = e.densityClass;
    const rr = range(e.roomShare);
    return { geoid: c.geoid, name: c.name, confidence: e.confidence, density_class: e.densityClass, basis: e.basis, acs_detached: pr.acsDetached,
             eligible_lots: roundRange(range(e.draws)), lot_room_basis: usableRoom.has(c.geoid) ? "county parcel lot areas" : "model (density, housing age)", lot_room_share: { p10: Number(rr.p10.toFixed(3)), p50: Number(rr.p50.toFixed(3)), p90: Number(rr.p90.toFixed(3)) } };
  });
  // E-136 (D-176): county effective property-tax rates (ACS median taxes ÷ median value), pooled toward state and density
  // class (model/src/localCosts.ts) over every county in the data; rental pro formas charge each county's rate above the
  // operating share's reference on the capitalised value, and the value gap's carrying cost uses the full rate. A past-date
  // run pools its own (real-time) ACS release.
  type TaxAcs = { geoid: string; housing_units: number | null; median_real_estate_taxes_usd: number | null; median_real_estate_taxes_usd_moe: number | null; median_value_usd: number | null; median_value_usd_moe: number | null };
  // As-of builds keep estimates only (no margins): every county then has no sampling variance, so it keeps its own rate
  // (weight 1) and the pooling only fills counties without taxes or value and bounds top-coded ones (disclosed, E-136).
  const acsCols = new Set((await parquetMetadataAsync(await asyncBufferFromFile(`${DATA}/acs5_housing.parquet`))).schema.map((c) => c.name));
  const taxCols = ["geoid", "housing_units", "median_real_estate_taxes_usd", "median_real_estate_taxes_usd_moe", "median_value_usd", "median_value_usd_moe"].filter((c) => acsCols.has(c));
  const taxRows: TaxRow[] = (await read<TaxAcs>("acs5_housing", taxCols))
    .filter((r) => r.geoid.length === 5 && r.geoid !== "00000" && !r.geoid.startsWith("72"))
    .map((r) => { const l = land.get(r.geoid) ?? 0; return { geoid: r.geoid, cls: densityClass(l > 0 ? (r.housing_units ?? 0) / l : 0, eligSettings),
      taxes: r.median_real_estate_taxes_usd, taxesMoe: r.median_real_estate_taxes_usd_moe ?? null, value: r.median_value_usd, valueMoe: r.median_value_usd_moe ?? null }; });
  const taxPool = poolTaxRates(taxRows, { k0: v(vg, "ptax_pool_k0"), tau2Floor: v(vg, "ptax_tau2_floor"), topCode: v(vg, "ptax_top_code") });
  const ptaxRef = v(vg, "ptax_reference_rate");
  const taxRateOf = (geoid: string) => taxPool.rates.get(geoid)?.rate ?? ptaxRef; // a county outside the ACS table: the reference
  const taxExcessOf = (geoid: string) => taxRateOf(geoid) - ptaxRef;
  for (const c of contexts) c.propertyTaxExcess = taxExcessOf(c.geoid);
  // E-136: homeowners insurance brought from 2022 to 2024 (state trend, pooled); a past-date run applies none.
  const insTrend: InsuranceTrend | undefined = asOf ? undefined : JSON.parse(readFileSync(INSURANCE_TREND, "utf8")) as InsuranceTrend;

  // Demand layer v1 (D-048): share of added supply absorbed within five years.
  const jobs = await read<JobsRow>("qcew_county_annual", ["geoid", "year", "employment"]);
  const emp = (g: string, y: number) => jobs.find((r) => r.geoid === g && Number(r.year) === y)?.employment ?? null;
  const demandDrawsP = {
    healthyVacancy: get(params, "demand_healthy_vacancy"), vacancyResponse: get(params, "demand_vacancy_response"),
    jobDeclineResponse: get(params, "demand_job_decline_response"), floor: get(params, "demand_absorption_floor"),
    laborForceDeclineResponse: get(params, "demand_labour_force_decline_response"),
  };
  // Labour-force growth 2019–2024 (BLS LAUS; E-038). Missing table or county: no labour-force term.
  const laus = existsSync(`${DATA}/laus_county_annual.parquet`) && !withdrawnTables().has("laus_county_annual") // D-444
    ? new Map((await read<{ geoid: string; year: number; labor_force: number | null }>("laus_county_annual", ["geoid", "year", "labor_force"]))
      .filter((r) => r.geoid.startsWith(stateFips) && (Number(r.year) === JOBS_FROM || Number(r.year) === JOBS_TO)).map((r) => [`${r.geoid}|${Number(r.year)}`, num(r.labor_force)]))
    : new Map<string, number | null>();
  // Exact demand inputs per county (the Sobol panel recomputes absorption for its own parameter rows).
  const demandInputs = new Map<string, { availableVacancy: number; jobGrowth: number; laborForceGrowth: number }>();
  const demand = contexts.map((c) => {
    const a = acs.get(c.geoid);
    const avail = (a?.vacant_for_rent ?? 0) + (a?.vacant_for_sale ?? 0);
    const vacancy = a?.occupied ? avail / (a.occupied + avail) : 0;
    const e0 = emp(c.geoid, JOBS_FROM), e1 = emp(c.geoid, JOBS_TO);
    const growth = e0 && e1 ? (e1 / e0) ** (1 / (JOBS_TO - JOBS_FROM)) - 1 : 0;
    const l0 = laus.get(`${c.geoid}|${JOBS_FROM}`), l1 = laus.get(`${c.geoid}|${JOBS_TO}`);
    const lfGrowth = l0 && l1 ? (l1 / l0) ** (1 / (JOBS_TO - JOBS_FROM)) - 1 : 0;
    const demandIn = { availableVacancy: vacancy, jobGrowth: growth + demandShock.jobs, laborForceGrowth: lfGrowth + demandShock.lf };
    demandInputs.set(c.geoid, demandIn);
    c.absorptionDraws = absorptionDraws(demandIn, demandDrawsP);
    const r = range(c.absorptionDraws);
    return { geoid: c.geoid, name: c.name, available_vacancy: Number(vacancy.toFixed(4)), job_growth_per_year: Number(growth.toFixed(4)), labour_force_growth_per_year: Number(lfGrowth.toFixed(4)),
             absorption: { p10: Number(r.p10.toFixed(3)), p50: Number(r.p50.toFixed(3)), p90: Number(r.p90.toFixed(3)) } };
  });

  // TOD (D-050): homes within the radius of rail stops, from census tracts.
  type TractRow = { tract: string; geoid: string; state_fips: string; lat: number; lon: number; land_sqmi: number; housing_units: number | null };
  const allTracts = await read<TractRow>("tract_housing", ["tract", "geoid", "state_fips", "lat", "lon", "land_sqmi", "housing_units"]);
  // ADU uptake type (E-019): density of the tract holding the county's median home (county-wide density as fallback).
  const tractsByCounty = Map.groupBy(allTracts, (t) => t.geoid);
  // Two uptake types (E-021, Paul's override of E-020): urban if the county's median home sits in a tract of
  // ≥ 750 homes per sq mi, else not urban; county-wide density class when a county has no tracts.
  const uptakeClassOf = (geoid: string, fallback: "rural" | "suburban" | "urban") => {
    const d = medianHomeDensity((tractsByCounty.get(geoid) ?? []).map((t) => ({ housingUnits: t.housing_units ?? 0, landSqmi: t.land_sqmi })));
    return (d === undefined ? fallback : densityClass(d, eligSettings)) === "urban" ? "urban" : "not urban";
  };
  for (const c of contexts) if (c.densityClass) c.uptakeClass = uptakeClassOf(c.geoid, c.densityClass);
  const tractRows = allTracts
    .filter((t) => t.state_fips === stateFips)
    .map((t) => ({ tract: t.tract, geoid: t.geoid, lat: t.lat, lon: t.lon, landSqmi: t.land_sqmi, housingUnits: t.housing_units ?? 0 }));
  // Major transit stops (D-053, California PRC 21064.3 style): rail and light-rail stations count;
  // street-running trolley stops count only under the frequent-bus test, which needs schedule
  // data not yet cleared — so they are left out of the central case and shown as a variant.
  // D-444 (Paul, 2026-11-30, "keep it. Say plainly on screen what's missing"): when the input withdrawals apply, the
  // national rail stop layer (its source refused by the access gate, no allowed replacement yet) is left out: the
  // transit benchmark counts frequent bus stops only and says so in its limits
  const RAIL_WITHDRAWN = withdrawnTables().has("rail_stops");
  const allRailStops = RAIL_WITHDRAWN ? [] : await read<{ lat: number; lon: number; street_running: boolean }>("rail_stops", ["lat", "lon", "street_running"]);
  // D-447 (Paul, 2026-12-01): the rail stops come from the NTD Facility Inventory, stations with map coordinates only. Its
  // coverage table says, per state, how many rail stations the inventory lists and how many have coordinates. A state
  // whose stations are all listed by street address only has none on the map: the transit figure is handled as while the
  // layer was withdrawn (Paul, 2026-11-30). A state the inventory lists no rail station for keeps the behaviour from before
  // the withdrawal (bus stops only, a zero is a zero).
  const railCoverage = !RAIL_WITHDRAWN && !asOf && existsSync(`${DATA}/rail_station_coverage.parquet`)
    ? (await read<{ state_fips: string | null; stations: number | bigint; with_coordinates: number | bigint }>("rail_station_coverage", ["state_fips", "stations", "with_coordinates"]))
      .filter((r) => r.state_fips === stateFips).map((r) => ({ stations: Number(r.stations), withCoordinates: Number(r.with_coordinates) }))[0]
    : undefined;
  // D-448 (Paul's ruling of 2026-11-30 applied to any state in Pennsylvania's position): a state with rail whose stations
  // all lack coordinates shows no transit figure anywhere (state, counties, districts, economies), bus stops or not.
  const RAIL_ADDRESS_ONLY = railAddressOnly(railCoverage);
  const RAIL_MISSING = RAIL_WITHDRAWN || RAIL_ADDRESS_ONLY;
  // D-239 (Paul 2026-10-20): major stops also include stops a bus route (BRT included) serves every 15 minutes or
  // better in both weekday peaks, from the GTFS feeds NTD reporters submit to FTA (D-241; table frequent_bus_stops, adapter
  // adapters/national/gtfs_frequent_stops.py; PRC 21155(b) service interval). Optional table: absent = rail only.
  // D-378 tod_frequency (--tod-stops): 10, 20 or 30 minutes read frequent_bus_stops_h<h>.parquet (built from the archived
  // feeds by adapters/national/gtfs_frequent_stops.py --headway <h>; never the official table as a fallback); "rail" reads
  // no bus table and carries its own label, separate from D-247's tod_rail_only.
  const TOD_RAIL = F5_TOD === "rail";
  const FREQ_TABLE_NAME = F5_TOD && !TOD_RAIL ? `frequent_bus_stops_h${F5_TOD}` : "frequent_bus_stops";
  const FREQ_TABLE = `${DATA}/${FREQ_TABLE_NAME}.parquet`;
  if (F5_TOD && !TOD_RAIL && !existsSync(FREQ_TABLE)) throw new Error(`--tod-stops ${F5_TOD}: ${FREQ_TABLE} is missing; build it with uv run --frozen python -m adapters.national.gtfs_frequent_stops --headway ${F5_TOD} (no fallback to the official table)`);
  // D-247 (disclosed bug fix): the table was optional and a missing table silently gave rail-only TOD, with nothing in the
  // run file to show it. Now its SHA-256 (or its absence) is recorded in reproduce.optional_tables, and a production run
  // without it stops unless --allow-rail-only-tod is given (the run is then labelled tod_rail_only and never published).
  // As-of runs never read it (today's GTFS feeds postdate every cutoff).
  const freqPresent = !TOD_RAIL && existsSync(FREQ_TABLE);
  const RAIL_ONLY_TOD = !asOf && !TOD_RAIL && !freqPresent;
  if (RAIL_ONLY_TOD && !values["allow-rail-only-tod"])
    throw new Error(`${FREQ_TABLE} is missing: TOD would count rail stations only (D-239 includes frequent bus stops). Build it (adapters/national/gtfs_frequent_stops.py, make data) or pass --allow-rail-only-tod for a labelled, unpublished run (D-247)`);
  const freqTableRecord = asOf ? { present: false, read: false, reason: "not read in as-of runs: today's GTFS feeds postdate the cutoff" }
    : TOD_RAIL ? { present: false, read: false, reason: "tod_frequency setting rail only (D-378): no bus table read" }
    : freqPresent ? { present: true, read: true, sha256: createHash("sha256").update(readFileSync(FREQ_TABLE)).digest("hex") }
    : { present: false, read: false, reason: "missing; run with --allow-rail-only-tod (rail stations only)" };
  const WD_FEEDS = withdrawnFeeds(); // D-444: feeds whose files the access gate refuses (registration)
  const freqBusStops = !asOf && freqPresent
    ? (await read<{ lat: number; lon: number; feed_id: number | bigint; provider: string }>(FREQ_TABLE_NAME, ["lat", "lon", "feed_id", "provider"])).filter((b) => !WD_FEEDS.has(String(b.feed_id))) : [];
  const majorStops = allRailStops.filter((s) => !s.street_running);
  const busStops = freqBusStops.map((b) => ({ lat: b.lat, lon: b.lon })); // union of circles, model/src/tod.ts (D-239)
  const todMaxDensity = param(scen, "tod_exclude_tract_density_from").value;
  const stationHomes = (radius: number, stops = majorStops, maxDensity = todMaxDensity) => {
    const m = stationAreas(tractRows, stops, radius, maxDensity, busStops);
    return contexts.map((c) => m.get(c.geoid)?.housingUnits ?? 0);
  };
  const todRadius = v(bench, "tod_radius_miles");
  const todHomes = stationHomes(todRadius);

  // Zoning restrictiveness for missing middle (D-045): own layer, else borrowed from same-state siblings.
  const siblingAll = (JSON.parse(readFileSync("validation/zoning_siblings.json", "utf8")) as {
    rows: { geoid: string; state: string; unit: string; town?: string; use_as_sibling: boolean; share_sf_only: number; share_sf_only_low: number | null; share_sf_only_high: number | null }[];
  }).rows.filter((r) => r.use_as_sibling)
    // Town-level siblings (New Hampshire) are borrowed but never treated as a county's own layer.
    .map((r) => ({ geoid: r.unit === "county" ? r.geoid : `${r.geoid}:${r.town ?? "town"}`, share: r.share_sf_only, low: r.share_sf_only_low ?? r.share_sf_only, high: r.share_sf_only_high ?? r.share_sf_only }));
  const siblingRows = siblingAll.filter((r) => r.geoid.startsWith(stateFips));
  // E-200 C2 (D-441): a state with no zoning sibling borrows from every state's measured siblings (their median plus the
  // observed borrowing errors), instead of treating every single-family lot as restricted (an assumed 1 with no range).
  // assumptions/scenarios.yaml zoning_assumed_national (1 = on; 0 = the earlier all-restricted assumption).
  const ZONING_NATIONAL = scen.parameters.some((q) => q.id === "zoning_assumed_national") && v(scen, "zoning_assumed_national") === 1;
  // Observed errors when a county's zoning is borrowed from same-state siblings (validation/zoning_validation.json,
  // tuning places only, county units; D-057) — they set the borrowed range.
  const zoningVal = JSON.parse(readFileSync("validation/zoning_validation.json", "utf8")) as { by_state: Record<string, { counties: { error: number }[] }> };
  const zoningBorrowErrors = Object.values(zoningVal.by_state).flatMap((st) => st.counties.map((e) => e.error)).filter((e) => Number.isFinite(e));
  const zoning = contexts.map((c, i) => {
    if (values["place-county"] === c.geoid && overlayIds.includes("place_sf_only_share")) {
      c.sfOnlyShareDraws = get(params, "place_sf_only_share");
      return { geoid: c.geoid, basis: "refit overlay: the place's single-family-only share (pre-cutoff evidence)", share: roundTo3(range(c.sfOnlyShareDraws)) };
    }
    if (siblingRows.length === 0 && !ZONING_NATIONAL) return { geoid: c.geoid, basis: "no sibling zoning data for this state — all single-family lots treated as restricted", share: null };
    const national = siblingRows.length === 0;
    const z0 = zoningShare(c.geoid, national ? siblingAll : siblingRows, draws, streamSeed(seed, `zoning_share|${c.geoid}`), zoningBorrowErrors);
    const z = national ? { ...z0, basis: "borrowed from other states' measured zoning (no sibling in this state)" as const } : z0;
    c.sfOnlyShareDraws = z.draws;
    // City retrocasts (D-072): a refit overlay may give the place's single-family-only share (pre-cutoff evidence),
    // used for the place's county, whose increment is scaled to the place.
    if (values["place-county"] === c.geoid && overlayIds.includes("place_sf_only_share")) c.sfOnlyShareDraws = get(params, "place_sf_only_share");
    const r = range(z.draws);
    return { geoid: c.geoid, basis: z.basis, confidence: z.confidence, share: { p10: Number(r.p10.toFixed(3)), p50: Number(r.p50.toFixed(3)), p90: Number(r.p90.toFixed(3)) } };
  });
  // ADU uptake levels by county type (D-051, D-057): California counties and years used for tuning only.
  // D-536: read only through the named hold-out input (cli/adu-lock.ts aduHoldoutFile, GLASSBOX_ADU_HOLDOUT_FILE).
  const lockedUptake = new Set(loadAduUptakeHoldout());
  const caByName = new Map([...Map.groupBy(ref.filter((r) => Number(r.year) >= lastYear - COST_YEARS + 1), (r) => r.geoid)].map(([g, rows]) => {
    const v1 = valuation(rows, lastYear, "1");
    return [rows[0]!.county_name.replace(/ County$/, ""), { geoid: g, scaler: Number.isFinite(v1) && v1 > 0 ? v1 / refValuation1 : 1 }];
  }));
  const rateFor = (y: number) => (rates.find((r) => Number(r.year) === y)?.ust_10y_pct ?? rateRow.ust_10y_pct!) / 100;
  const aduCalibration: AduCalibration[] = NO_ADU.on ? [] : assertAduTuningRows((await read<{ county_name: string; year: number; adu_permits: unknown }>("ca_adu_county_year", ["county_name", "year", "adu_permits"]))
    // As of a past date: whatever county-years the as-of build kept (it drops every year after the cutoff).
    .filter((r) => (asOf ? true : [2022, 2023].includes(Number(r.year))) && !lockedUptake.has(r.county_name)), "run.ts ADU calibration")
    .flatMap((r) => calRow(r.county_name, Number(r.adu_permits ?? 0), Number(r.year)));
  function calRow(county: string, permits: number, year: number): AduCalibration[] {
    const k = caByName.get(county), a = k ? acs.get(k.geoid) : undefined;
    if (!k || !a?.units_1_detached || !a.median_gross_rent_usd) return [];
    const pr = profile(k.geoid, land.get(k.geoid) ?? 0);
    const dc = densityClass(pr.density, eligSettings);
    return [{ densityClass: dc, uptakeType: uptakeClassOf(k.geoid, dc), permits, sfDetached: a.units_1_detached, medianGrossRent: a.median_gross_rent_usd, medianValue: a.median_value_usd ?? 0, costScaler: k.scaler, treasury10y: rateFor(year), geoid: k.geoid }];
  }
  // Retrocast refit before any post-reform permits (D-072): prior mature rates per uptake type from the overlay
  // (adu_prior_mature_rate_urban / _not_urban); the reference counties then supply stock, rents, values and costs only.
  const priorIds = { urban: "adu_prior_mature_rate_urban", "not urban": "adu_prior_mature_rate_not_urban" } as const;
  const usePrior = !!refitAdded && Object.values(priorIds).every((id) => refitAdded.parameters.some((q) => q.id === id));
  if (usePrior && aduCalibration.length) throw new Error("refit gives ADU prior rates but the as-of data still has California ADU permits; use one or the other");
  if (usePrior) for (const name of caByName.keys()) if (!lockedUptake.has(name)) aduCalibration.push(...calRow(name, 0, lastYear));
  // D-275 (A3): without the ADU component, zero-permit rows for the tuning counties give an uptake level of zero.
  if (NO_ADU.on && usePrior) throw new Error("--fresh-without-adu: the overlay gives ADU prior rates; use one or the other");
  if (NO_ADU.on) for (const name of caByName.keys()) if (!lockedUptake.has(name)) aduCalibration.push(...calRow(name, 0, lastYear));
  // E-054 (D-076): the benchmark's level is fitted on the detached share of California's ADU permits. The share is
  // post-2017 survey evidence, so an as-of run applies it only if the case's overlay sets it (pre-cutoff evidence);
  // the other-types variant likewise runs as of a past date only when the overlay sets its shares.
  // All four shares or none as of a past date (no double count); the four are normalised to sum to 1 in each draw.
  const typesAllowed = aduSharesApply(!!asOf, overlayIds);
  const detachedShareFor = (p: Draws) => (typesAllowed ? normalizedAduShares(p).adu_detached_share_ca : undefined);
  // D-255: a fresh case's pre-cutoff ADU rate must come from data as published before its cutoff; an as-of build whose
  // California ADU table is today's file cut at the date (truncated-current, later revisions inside) is refused.
  if (!NO_ADU.on && asOf && caseId && freshIds.includes(caseId) && aduCalibration.length && asOf.tables["ca_adu_county_year"]?.status !== "real_time")
    throw new Error(`${caseId}: the as-of California ADU table is '${asOf.tables["ca_adu_county_year"]?.status ?? "missing"}', not as published before the cutoff; the pre-cutoff ADU rate cannot be computed strictly (D-255)`);
  if (aduCalibration.length === 0) throw new Error(asOf ? "no California ADU permits before the cutoff: the refit overlay needs adu_prior_mature_rate_urban and _not_urban" : "no California ADU calibration rows — run `make data`");
  const byConfidence = (["high", "medium", "low"] as const).map((k) => `${eligibility.filter((e) => e.confidence === k).length} ${k}`).join(", ");

  mark("county contexts (lots, demand, zoning, uptake)");
  // --- scenarios (paired with baseline draws)
  const feeBefore = v(bench, "fee_baseline_per_unit_usd");
  const cut = v(bench, "fee_cut_share");
  const aduRef: ReferenceContext = { name: "California", medianGrossRent: refAcs.median_gross_rent_usd, roomShare: aduRefRoom };
  const mmRef: ReferenceContext = { name: "Portland (Multnomah County, OR)", medianGrossRent: mmRefAcs.median_gross_rent_usd, medianValue: mmRefAcs.median_value_usd, costScaler: mmRefValuation1 / refValuation1, roomShare: mmRefRoom,
    propertyTaxExcess: taxExcessOf(MM_REFERENCE_GEOID) };
  // E-136: California calibration rows price their own local tax (insurance is set with the hazards, per draw).
  for (const o of aduCalibration) if (o.geoid) o.propertyTaxExcess = taxExcessOf(o.geoid);
  // Hazard profiles for every county with data; California's reference is weighted by recent single-family permits.
  const hzv = (id: string) => param(hz, id).value;
  const hazardProfiles: ProfileMap = await loadHazardProfiles(DATA, { windUpgradePercentile: hzv("hz_nri_wind_upgrade_percentile"), snowBumpPercentile: hzv("hz_nri_snow_bump_percentile") }, insTrend);
  const caWeights = [...Map.groupBy(ref.filter((r) => Number(r.year) >= lastYear - COST_YEARS + 1), (r) => r.geoid)]
    .map(([g, rows]) => ({ h: hazardProfiles.get(g), w: rows.reduce((a, r) => a + Number(r.units_1 ?? 0), 0) }))
    .filter((x) => x.h && x.w > 0) as { h: HazardProfile; w: number }[];
  const caW = caWeights.reduce((a, x) => a + x.w, 0);
  const caWeighted = (f: (h: HazardProfile) => number) => (caW > 0 ? caWeights.reduce((a, x) => a + f(x.h) * x.w, 0) / caW : 0);
  const years = baseline.years;
  const todAnchor: { medianGrossRent: number; costScaler: number; insurancePerHome?: Float64Array; propertyTaxExcess?: number } = { medianGrossRent: todAnchorAcs.median_gross_rent_usd, costScaler: todAnchorValuation1 / refValuation1,
    propertyTaxExcess: taxExcessOf(TOD_ANCHOR_GEOID) };
  // State ADU laws already in force (D-052): the ADU scenario then reports only the benchmark's increment.
  const aduLaw = (p: Draws): AduCurrentLaw | undefined => {
    const law = aduLawInForce(stateFips) ? ADU_CURRENT_LAW[stateFips] : undefined;
    return law && { label: law.label, ownerOccupancyShare: get(p, law.ownerOccupancyShare), ownerRuleBlocks: get(p, "adu_owner_rule_blocks_share"), parkingShare: get(p, law.parkingShare), parkingSpaceCost: get(p, "adu_surface_parking_cost") };
  };
  // E-100 (D-137): the ADU transfer factor per uptake type by partial pooling (model/src/aduPool.ts), replacing one flat
  // factor for every non-California state. Evidence cells: validation/adu_transfer.json `cells` (Oregon and New Hampshire
  // aggregates; cli/adu-transfer.ts). As of a past date no cell is used (aduPool.ts admissibleCells: the cells' estimates
  // rest on today's calibration and ACS), so retrocasts keep their overlay's flat factor exactly. California is the
  // reference (factor 1); its tuning counties shrink toward their own rows instead (benchmarks.ts).
  const transferEntry = files.flatMap((f) => f.parameters).find((q) => q.id === "adu_transfer_factor_outside_ca");
  if (!transferEntry) throw new Error("assumption adu_transfer_factor_outside_ca not found");
  const transferPrior = logMoments(transferEntry.distribution, transferEntry.value);
  const transferCells: AduTransferCell[] = admissibleCells(((JSON.parse(readFileSync(ADU_TRANSFER_CELLS, "utf8")) as { cells?: { state_fips: string; type: string; places: number; observed: number; estimated: number; last_year: number; used: boolean }[] }).cells ?? [])
    .filter((c) => c.used), !!asOf)
    .map((c) => ({ state: c.state_fips, type: c.type, places: c.places, observed: c.observed, estimated: c.estimated, lastYear: c.last_year }));
  // The pooling settings are fixed values; a drawn one would make the posterior depend on an arbitrary draw.
  const fixedSetting = (p: Draws, id: string) => { const a = get(p, id); if (a.some((x) => x !== a[0])) throw new Error(`${id}: E-100 pooling needs a fixed value`); return a[0]!; };
  const transferPosterior = (p: Draws) => stateFips === REFERENCE_FIPS ? undefined
    : Object.fromEntries(["not urban", "urban"].map((t) => [t, pooledAduTransfer(stateFips, t, transferCells, transferPrior, fixedSetting(p, "adu_transfer_type_share"), fixedSetting(p, "adu_place_noise_sd"))]));
  const transferByTypeFor = (p: Draws) => {
    const post = transferPosterior(p);
    return post && Object.fromEntries(Object.entries(post).map(([t, q]) => [t, transferDraws(q, get(p, "adu_transfer_factor_outside_ca"), transferPrior)]));
  };
  // Local ADU rules town by town (W4, D-109): each tracked town's share of its county's single-family detached homes
  // (ACS B25024_002), status and modifiers; towns a run excludes (--exclude-places) leave the county's mix, and the
  // remaining weights are taken relative to the lots the reform still reaches.
  const localTowns: Map<string, LocalAduTown[]> | undefined = TRACKER && !aduLawInForce(stateFips) ? new Map() : undefined;
  if (localTowns && TRACKER) {
    const excluded = new Set(EXCLUDE.map((e) => e.place));
    // D-381: towns in municipalities a reach setting leaves out leave the mix too (10-digit county subdivision codes).
    const reachExcluded = new Set(reachRows.map((r) => r.place));
    for (const t of TRACKER.municipalities) {
      if (t.adu.status === "unknown" || (t.place_geoid && excluded.has(t.place_geoid)) || reachExcluded.has(t.geoid)) continue;
      // D-388: an opted-out tracked town stays in the mix at its weight times the floor (left out at floor 0)
      const ow = optWeight.get(municipality(t.geoid)) ?? 1;
      if (ow === 0) continue;
      const c = contexts.find((x) => x.geoid === t.county);
      if (!c) continue; // county not in this run (fixtures, or no full permit record)
      const countyLots = TRACKER.county_sf_detached[t.county];
      if (!(countyLots! > 0)) throw new Error(`${TRACKER_PATH}: county ${t.county} has no single-family detached count`);
      const reach = c.reformReach?.lots ?? 1;
      if (!(reach > 0)) continue;
      const list = localTowns.get(t.county) ?? [];
      list.push({ weight: (t.sf_detached * ow) / countyLots! / reach, status: t.adu.status, ownerRequired: t.adu.occupancy === "owner_required",
        parkingSpaces: t.adu.parking_spaces_required ?? TRACKER.parking_unknown_spaces, renterShareDetached: t.renter_share_detached });
      localTowns.set(t.county, list);
    }
  }
  const localAduLaw = (p: Draws): LocalAduLaw | undefined => localTowns && TRACKER && {
    label: TRACKER.label, towns: localTowns, partialCredit: get(p, "local_adu_partial_credit"), unknownInForce: get(p, "local_adu_unknown_in_force"),
    ownerRuleBlocks: get(p, "adu_owner_rule_blocks_share"), parkingSpaceCost: get(p, "adu_surface_parking_cost"),
  };
  // Hazard construction costs and insurance (D-055), recomputed for each set of draws so the sensitivity panel sees them.
  // Speed (E-025, exact): four parts (adu, middle, midrise, own), each computed only when a scenario needs it and
  // cached by the parameters it actually read, so pinning a midrise parameter never recomputes ADU hazards; reference
  // add-ons (California weighted, Portland, the TOD anchor) are computed once per draw, not once per county and draw.
  type HazardPart = "adu" | "middle" | "midrise" | "own";
  const aduConversionMult = new Map<string, Float64Array>(); // D-440: per county, set with the ADU part
  /** D-440: county contexts whose ADU hazard multiplier is the conversion one (garage and interior conversions). */
  const withConversionHazard = (cs: CountyContext[]): CountyContext[] => cs.map((c) => {
    if (!c.hazard) return c;
    const m = aduConversionMult.get(c.geoid);
    if (!m) throw new Error(`county ${c.geoid}: no conversion hazard multiplier (D-440)`);
    return { ...c, hazard: { ...c.hazard, costMultiplier: { ...c.hazard.costMultiplier, adu: m } } };
  });
  const partCache = new Map<HazardPart, { D: number; ids: string[]; key: Float64Array[] }>();
  const ensureHazards = (p: Draws, D: number, part: HazardPart) => {
    const c0 = partCache.get(part);
    if (c0 && c0.D === D && c0.ids.every((id, i) => p.get(id) === c0.key[i])) return;
    const { draws: tp, read } = tracing(p);
    const perDraw = (f: (d: number) => number) => Float64Array.from({ length: D }, (_, d) => f(d));
    for (const c of contexts) {
      c.hazard ??= { costMultiplier: { adu: new Float64Array(0), middle: new Float64Array(0), midrise: new Float64Array(0), own: new Float64Array(0) },
        insurancePerHome: { adu: new Float64Array(0), middle: new Float64Array(0), midrise: new Float64Array(0) } };
    }
    const profileOf = (geoid: string) => hazardProfiles.get(geoid) ?? unknownProfile(geoid);
    if (part === "adu") {
      const ref = perDraw((d) => caWeighted((h) => hazardAddOns(h, "adu", tp, d).total));
      // D-440 (E-199): garage and interior conversions build no new structure or roof: no wind, seismic or snow add-on,
      // here or at the California reference (cli/adu-lots.ts conversionHazardParams).
      const convP = conversionHazardParams(tp);
      const refConv = perDraw((d) => caWeighted((h) => hazardAddOns(h, "adu", convP, d).total));
      for (const c of contexts) {
        const h = profileOf(c.geoid);
        c.hazard!.costMultiplier.adu = perDraw((d) => hazardCostMultiplier(hazardAddOns(h, "adu", tp, d).total, ref[d]!, tp, d));
        aduConversionMult.set(c.geoid, perDraw((d) => hazardCostMultiplier(hazardAddOns(h, "adu", convP, d).total, refConv[d]!, tp, d)));
        c.hazard!.insurancePerHome.adu = perDraw((d) => extraInsurancePerHome(h, "adu", tp, d).total);
      }
      aduRef.insurancePerHome = perDraw((d) => caWeighted((h) => extraInsurancePerHome(h, "adu", tp, d).total));
      // E-136: the California calibration rows' own extra insurance, priced as every county's is.
      const calIns = new Map<string, Float64Array>();
      for (const o of aduCalibration) if (o.geoid) o.insurancePerHome = calIns.get(o.geoid) ?? calIns.set(o.geoid, perDraw((d) => extraInsurancePerHome(profileOf(o.geoid!), "adu", tp, d).total)).get(o.geoid)!;
    } else if (part === "middle") {
      const rh = hazardProfiles.get(MM_REFERENCE_GEOID);
      const ref = perDraw((d) => (rh ? hazardAddOns(rh, "middle", tp, d).total : 0));
      const units = get(tp, "mm_units_per_project");
      for (const c of contexts) {
        const h = profileOf(c.geoid);
        c.hazard!.costMultiplier.middle = perDraw((d) => hazardCostMultiplier(hazardAddOns(h, "middle", tp, d).total, ref[d]!, tp, d));
        c.hazard!.insurancePerHome.middle = perDraw((d) => extraInsurancePerHome(h, "middle", tp, d, Math.round(units[d]!)).total);
      }
      mmRef.insurancePerHome = perDraw((d) => (rh ? extraInsurancePerHome(rh, "middle", tp, d, 4).total : 0));
    } else if (part === "midrise") {
      const rh = hazardProfiles.get(TOD_ANCHOR_GEOID);
      const ref = perDraw((d) => (rh ? hazardAddOns(rh, "midrise", tp, d).total : 0));
      for (const c of contexts) {
        const h = profileOf(c.geoid);
        c.hazard!.costMultiplier.midrise = perDraw((d) => hazardCostMultiplier(hazardAddOns(h, "midrise", tp, d).total, ref[d]!, tp, d));
        c.hazard!.insurancePerHome.midrise = perDraw((d) => extraInsurancePerHome(h, "midrise", tp, d).total);
      }
      todAnchor.insurancePerHome = perDraw((d) => (rh ? extraInsurancePerHome(rh, "midrise", tp, d).total : 0));
    } else {
      for (const c of contexts) {
        const h = profileOf(c.geoid);
        c.hazard!.costMultiplier.own = perDraw((d) => hazardCostMultiplier(hazardAddOns(h, "middle", tp, d).total, 0, tp, d));
      }
    }
    const ids = [...read];
    partCache.set(part, { D, ids, key: ids.map((id) => p.get(id)!) });
  };
  const applyHazards = (p: Draws, D: number) => (["adu", "middle", "midrise", "own"] as const).forEach((part) => ensureHazards(p, D, part));
  // E-047: a stress's own pins on credit settings are changes from today: the California calibration keeps the
  // unstressed draws, and missing middle / TOD count the premium change. Sensitivity pins (uncertainty) are unaffected.
  const unpinned = drawParameters(files, ["risk_premium_small_builder", "construction_rate_spread"], draws, seed);
  const stressCredit = pinsAll.has("risk_premium_small_builder") || pinsAll.has("construction_rate_spread");
  const premiumShift = pinsAll.has("risk_premium_small_builder") ? pinsAll.get("risk_premium_small_builder")! - param(scen, "risk_premium_small_builder").value : 0;
  const calibrationCreditFor = (D: number) => stressCredit && D === draws
    ? { riskPremium: get(unpinned, "risk_premium_small_builder"), constructionSpread: get(unpinned, "construction_rate_spread") } : undefined;
  // E-101 (D-138): each county's fees per new home, one mechanism in every state: the pooled prior for its state and
  // density class, shifted toward its towns' recorded fees by the share of its single-family homes they cover.
  const feePool = JSON.parse(readFileSync(FEE_POOL, "utf8")) as FeePool;
  const feeClassOf = (c: CountyContext): FeeClass => { if (!c.densityClass) throw new Error(`${c.name}: no density class for the fee prior`); return c.densityClass; };
  const countyFees = (p: Draws): Float64Array[] => contexts.map((c) => countyFeeDraws(feePool, c.geoid, stateFips, feeClassOf(c), get(p, `fees_pool_z_${feeClassOf(c)}`)));
  const documentedFees = hasDocumentedFees(feePool, stateFips);
  // E-135 (D-173): the downturn's inputs for the mechanisms that do not read the baseline (DOWNTURN_STRESS): rates,
  // the two credit settings (each draw shifted by the stress's change from today; the California ADU calibration keeps
  // the unstressed draws, as E-047 does for a stress), costs vs values and demand absorption (the --demand-shock path).
  type ScenEnv = { treasuryForProjects: number; rateShift: number; costFactor: number; premiumShift: number; absorption: (Float64Array | undefined)[]; credit: (p: Draws) => Draws };
  const downturnEnv: ScenEnv | undefined = ECON ? (() => {
    const S = DOWNTURN_STRESS;
    const shiftS = shift0 + S.treasuryShiftPp;
    const up: [string, number][] = [["risk_premium_small_builder", S.riskPremiumUp], ["construction_rate_spread", S.constructionSpreadUp]];
    return {
      treasuryForProjects: treasury10y + shiftS / 100, rateShift: shiftS / 100, premiumShift: premiumShift + S.riskPremiumUp,
      costFactor: (1 + S.costToValueDriftPct / 100) ** (conditionsFor(shiftS, S.costToValueDriftPct).yearsToFirstReport + (v(base, "horizon_years") - 1) / 2),
      absorption: contexts.map((c) => { const d = demandInputs.get(c.geoid); return d ? absorptionDraws({ ...d, jobGrowth: d.jobGrowth + S.jobs, laborForceGrowth: d.laborForceGrowth + S.lf }, demandDrawsP) : c.absorptionDraws; }),
      credit: (p: Draws) => { const q: Draws = new (p.constructor as new (x: Draws) => Draws)(p); // keeps a traced map traced (E-026)
      for (const [id, x] of up) q.set(id, Float64Array.from(get(p, id), (y) => y + x)); return q; },
    };
  })() : undefined;
  // The stressed absorption is swapped onto the county contexts for one computation and restored after it.
  const withEnv = <R>(env: ScenEnv | undefined, f: () => R): R => {
    if (!env) return f();
    const keep = contexts.map((c) => c.absorptionDraws);
    contexts.forEach((c, i) => { c.absorptionDraws = env.absorption[i]; });
    try { return f(); } finally { contexts.forEach((c, i) => { c.absorptionDraws = keep[i]; }); }
  };
  let coveredForDump: Float64Array[][] | undefined;
  // --- D-387 F5 lever arguments for one scenario call (q: that call's draws, D: its draw count). At official settings
  // each helper returns {} (or the contexts themselves), so the published calls are unchanged.
  const approvalFor = (x: Draws, D: number, treasury: number): ApprovalProcessEffect => approvalProcessEffect({
    byRight: F5_HEARING ? "hearing" : "by_right", design: F5_REVIEW ? "local_review" : "objective", params: x, treasury10y: treasury, draws: D,
    ...(F5_ODDS !== undefined ? { approvalOdds: F5_ODDS } : {}), ...(F5_PREMIUM !== undefined ? { designCostPremium: F5_PREMIUM } : {}) });
  const f5Adu = (q: Draws, D: number, treasury: number) => {
    if (!F5_ADU_RULES && !F5_APPROVAL) return {};
    const x = withF5(q, D);
    return {
      ...(F5_ADU_PER_LOT !== undefined ? { aduPerLot: F5_ADU_PER_LOT, ...(F5_ADU_PER_LOT === 2 ? { secondUnitFactor: secondUnitFactorDraws(x) } : {}) } : {}),
      ...(F5_OWNER ? { ownerFactor: ownerRuleFactors(F5_OWNER, contexts, x, D) } : {}),
      ...(F5_APPROVAL ? { approvalProcess: approvalFor(x, D, treasury) } : {}),
    };
  };
  // D-382 setbacks: g per density class (the main draws), applied to every county's room share for ADU runs only
  // (never to California's reference room share, its calibration rows or any other scenario).
  let gByClass: Map<string, Float64Array> | undefined;
  const aduCounties = (): CountyContext[] => {
    if (!F5_SETBACKS) return contexts;
    gByClass ??= new Map((["rural", "suburban", "urban"] as const).map((k) => [k, setbackRoomFactorDraws(withF5(params, draws), k, F5_SETBACKS, draws)]));
    return contexts.map((c) => ({ ...c, roomShareDraws: c.roomShareDraws && roomShareWithSetbacks(c.roomShareDraws, gByClass!.get(c.densityClass!)!) }));
  };
  // D-382 max_stories: f(setting) / f(official) per density class and draw, and the taller form's cost factor.
  const SINGLE_STAIR_STORIES = values["single-stair"]?.startsWith("pa_whatif_") ? SINGLE_STAIR_VARIANTS[values["single-stair"] as SingleStairVariant].maxStories : null;
  const storiesCache = new WeakMap<Float64Array, { storiesFactor: Float64Array[]; storyCostFactor?: Float64Array; shareByClass: Map<string, Float64Array> }>();
  const storiesArgs = (q: Draws, D: number) => {
    const key = get(q, "mm_units_per_project");
    let a = storiesCache.get(key);
    if (!a) {
      const lf = withF5(q, D), st = F5_STORIES!;
      const units = get(lf, "mm_units_per_project"), maxU = v(bench, "middle_max_units"), minU = v(bench, "middle_min_units");
      const homesPerLot = Float64Array.from({ length: D }, (_, d) => Math.min(maxU, Math.max(minU, Math.round(units[d]!))));
      const byClass = new Map((["rural", "suburban", "urban"] as const).map((k) => [k, storiesFactorDraws(lf, k, st, homesPerLot, D)]));
      const premium = st > OFFICIAL_STORIES ? get(lf, "f4_cost_premium_above_3_stories") : undefined, stair = st > OFFICIAL_STORIES ? get(lf, "ss_cost_saving_share") : undefined;
      a = { storiesFactor: contexts.map((c) => byClass.get(c.densityClass!)!),
        ...(premium ? { storyCostFactor: Float64Array.from({ length: D }, (_, d) => storyCostFactor(st, SINGLE_STAIR_STORIES, premium[d]!, stair![d]!, 1)) } : {}),
        shareByClass: new Map((["rural", "suburban", "urban"] as const).map((k) => [k, storyCostShareDraws(lf, k, st, homesPerLot, D)])) };
      storiesCache.set(key, a);
    }
    return { stories: F5_STORIES!, storiesFactor: a.storiesFactor, ...(a.storyCostFactor ? { storyCostFactor: a.storyCostFactor } : {}) };
  };
  const f5Middle = (q: Draws, D: number, market: boolean, treasury: number) => ({
    ...(F5_PARKING_CAP !== undefined && market ? { parkingCap: F5_PARKING_CAP } : {}),
    ...(F5_STORIES !== undefined ? storiesArgs(q, D) : {}),
    ...(F5_APPROVAL ? { approvalProcess: approvalFor(withF5(q, D), D, treasury) } : {}),
    ...(REACH_TIERS ? { reachTiers: REACH_TIERS } : {}),
  });
  const aduCredit = (p: Draws, D: number, env?: ScenEnv) => env ? { riskPremium: get(p, "risk_premium_small_builder"), constructionSpread: get(p, "construction_rate_spread") } : calibrationCreditFor(D);
  // env (E-135): the downturn stress for ADU, missing middle and TOD; parking and fees never take it (baseline homes).
  const scenarios = (p0: Draws, D: number, baseCY: Float64Array[][], env?: ScenEnv) => { const p = p0; let q0: Draws | undefined; const qOf = () => (q0 ??= env ? env.credit(p0) : p0); return {
    adu: (extra: { countyApproval?: { costFactor: Float64Array; premiumCut: Float64Array }; reportCovered?: boolean } = {}) => withEnv(env, () => { const q = qOf(); return (ensureHazards(q, D, "adu"), runAduBenchmark({ counties: aduCounties(), reference: aduRef, treasury10y: env?.treasuryForProjects ?? treasuryForProjects, years, draws: D, params: q, ...f5Adu(q, D, env?.treasuryForProjects ?? treasuryForProjects), minSqft: v(bench, "adu_min_size_sqft"), currentLaw: aduLaw(q), localLaw: localAduLaw(q), calibration: aduCalibration, outsideCalibrationState: stateFips !== REFERENCE_FIPS, transferByType: transferByTypeFor(q), calibrationCredit: aduCredit(p0, D, env), priorRate: usePrior ? { urban: get(q, priorIds.urban), "not urban": get(q, priorIds["not urban"]) } : undefined, calibrationShare: detachedShareFor(q), seed, ...(SCORE_WEIGHTS ? { countyWeights: SCORE_WEIGHTS } : {}), ...(ADU_ALL ? { captureLedgerInputs: true } : {}), ...extra })); }),
    middle: (o: { marketParking?: boolean } = {}) => withEnv(env, () => { const q = qOf(); return (ensureHazards(q, D, "middle"), runMissingMiddleBenchmark({ counties: contexts, reference: mmRef, treasury10y: env?.treasuryForProjects ?? treasuryForProjects, years, draws: D, params: q, minUnits: v(bench, "middle_min_units"), maxUnits: v(bench, "middle_max_units"), feesPerHome: countyFees(q), rateShift: env?.rateShift ?? shift0 / 100, costFactor: env?.costFactor ?? costFactorMid, premiumShift: env?.premiumShift ?? premiumShift, ...(MARKET_PARKING || o.marketParking ? { marketParking: true } : {}), ...f5Middle(q, D, MARKET_PARKING || !!o.marketParking, env?.treasuryForProjects ?? treasuryForProjects) })); }),
    parking: () => (ensureHazards(p, D, "own"), runParkingBenchmark({ counties: contexts, baselineCountyYear: baseCY, years, draws: D, params: p, feesPerHome: countyFees(p), ...(F5_PARKING_CAP !== undefined ? { parkingCap: F5_PARKING_CAP } : {}) })),
    tod: (homes = todHomes, market = true) => withEnv(env, () => { const q = qOf(); return (ensureHazards(q, D, "midrise"), runTodBenchmark({ counties: contexts, stationAreaHomes: homes, years, draws: D, params: q, anchor: market ? todAnchor : undefined, treasury10y, rateShift: env?.rateShift ?? shift0 / 100, costFactor: env?.costFactor ?? costFactorMid, premiumShift: env?.premiumShift ?? premiumShift })); }),
    fees: () => (ensureHazards(p, D, "own"), runFeeBenchmark({ counties: contexts, baselineCountyYear: baseCY, years, draws: D, params: p, feeBeforePerUnit: feeBefore, cutShare: cut })),
    // Companion (D-054, E-101): the same cut applied to each county's pooled-then-local fee level; run wherever the
    // state has documented (recorded) town fees.
    feesLocal: () => (ensureHazards(p, D, "own"), runFeeBenchmark({ counties: contexts, baselineCountyYear: baseCY, years, draws: D, params: p, cutShare: cut, scenario: "fee_companion_documented_fees",
      feeBeforePerUnit: countyFees(p) })),
  }; };
  // --- Sobol panel (E-061, D-086): precomputed by cli/sobol.ts; this run writes it and exits.
  if (values.sobol) {
    if (pins.length || asOf || REFIT || values.place || values["demand-shock"] || values["credit-shock"] || values.draws || values.live || values["sensitivity-draws"]) throw new Error("--sobol: production settings only (no --set, --as-of, --refit, --place, shocks, --draws, --live or --sensitivity-draws)");
    const t0 = performance.now();
    const FUTURES = SENSITIVITY_DRAWS;
    const meta = new Map([...scen.parameters, ...hz.parameters, ...vg.parameters, ...dg.parameters].map((q) => [q.id, q]));
    const fParams = drawParameters(files, ids, FUTURES, seed);
    // Structural baseline choices (each equally likely in configuration B; production = φ 0, fit 15, cap 0.8).
    const PHI = [0, 0.5, 1], FIT = [10, 15, 20], CAP = [0.6, 0.8, 50];
    const prodCombo = { phi: v(base, "trend_damping"), fit: fit0, cap: v(base, "shock_cap_log") };
    const geoIndex = new Map(contexts.map((c, i) => [c.geoid, i]));
    // Each structural choice's baseline over the same 1,000 simulated futures. Range calibration maps draws by rank, so
    // a draw index is not the same future under another choice (review, E-061): each choice uses its OWN median draw.
    // Baselines are stored before the economic-conditions multiplier, which is re-applied per row from that row's
    // parameters (share penciling now, σ, risk premium, rate pass-through), so those parameters keep their baseline channel.
    const condNow = conditionsFor(shift0, drift0);
    const multAt = (pp: { shareNow: Float64Array; sigma: Float64Array; premium: Float64Array; passThrough: Float64Array }) => conditionMultipliers(condNow, pp);
    const multF = multAt({ shareNow: get(fParams, "share_penciling_now"), sigma: get(fParams, "yield_dispersion"), premium: get(fParams, "risk_premium_small_builder"), passThrough: get(fParams, "rate_passthrough") });
    const runs: { phi: number; fit: number; cap: number; r: ReturnType<typeof runBase> }[] = [];
    for (const phi of PHI) for (const fit of FIT) for (const cap of CAP) runs.push({ phi, fit, cap, r: runBase(fit === fit0 ? input : alignCounties(records, fit).input, FUTURES, fParams, { fit, cap, damping: phi }) });
    const prodRun = runs.find((x) => x.phi === prodCombo.phi && x.fit === prodCombo.fit && x.cap === prodCombo.cap);
    if (!prodRun) throw new Error("--sobol: production baseline settings are not among the structural choices");
    const prodByGeo = new Map(prodRun.r.counties.map((c, i) => [c.geoid, prodRun.r.countyYearDraws![i]!]));
    let droppedCountyCombos = 0;
    const nearestMedian = (xs: Float64Array) => { const m = range(xs).p50; let j = 0; for (let d = 1; d < xs.length; d++) if (Math.abs(xs[d]! - m) < Math.abs(xs[j]! - m)) j = d; return j; };
    // raw[i][h][d]: county-year baseline before conditions; jMed: the choice's own median draw.
    const combos = runs.map(({ phi, fit, cap, r }) => {
      const byGeo = new Map(r.counties.map((c, i) => [c.geoid, r.countyYearDraws![i]!]));
      // A county a longer fit window drops keeps the production choice's baseline (counted and reported).
      const raw = contexts.map((c) => { const cy = byGeo.get(c.geoid); if (!cy) droppedCountyCombos++; return (cy ?? prodByGeo.get(c.geoid)!).map((yd, h) => Float64Array.from(yd, (x, d) => x / multF[h]![d]!)); });
      return { phi, fit, cap, raw, state: r.stateTotalDraws, jMed: nearestMedian(r.stateTotalDraws) };
    });
    const comboIdx = (phi: number, fit: number, cap: number) => combos.findIndex((c) => c.phi === phi && c.fit === fit && c.cap === cap);
    const prodIdx = comboIdx(prodCombo.phi, prodCombo.fit, prodCombo.cap);
    const prodState = combos[prodIdx]!.state;
    const med = range(prodState).p50;
    const jStar = combos[prodIdx]!.jMed;
    const H = years.length;
    const DEMAND_IDS = ["demand_healthy_vacancy", "demand_vacancy_response", "demand_job_decline_response", "demand_labour_force_decline_response", "demand_absorption_floor"];
    // Parameters behind the baseline's economic-conditions multiplier (cli/run.ts runBase).
    const CONDITION_IDS = ["share_penciling_now", "yield_dispersion", "risk_premium_small_builder", "rate_passthrough"];
    const runScenario = (name: "parking" | "fees", inputs: { id: string; kind: "param" | "phi" | "fit" | "cap" | "future" | "shape" }[], N: number, dseed: number) => {
      const des = saltelliDesign(inputs.length, N, dseed);
      const cols = inputs.map((_, i) => des.column(i));
      const col = (kind: string) => { const i = inputs.findIndex((x) => x.kind === kind); return i < 0 ? undefined : cols[i]!; };
      const uPhi = col("phi"), uFit = col("fit"), uCap = col("cap"), uFut = col("future"), uShape = col("shape");
      const rowCombo = (r: number) => uPhi ? comboIdx(PHI[discreteChoice(uPhi[r]!, 3)]!, FIT[discreteChoice(uFit![r]!, 3)]!, CAP[discreteChoice(uCap![r]!, 3)]!) : prodIdx;
      const rowFuture = (r: number) => (uFut ? discreteChoice(uFut[r]!, FUTURES) : combos[rowCombo(r)]!.jMed);
      const rowVal = (id: string, s0: number, n: number) => { const q = meta.get(id)!, i = inputs.findIndex((x) => x.id === id);
        // D-226: on rows whose shape input picks the alternative, sigma's own uniform goes through the E-166 lognormal
        const distOf = (r: number) => (id === "yield_dispersion" && uShape && discreteChoice(uShape[s0 + r]!, 2) === 1 ? SIGMA_SHAPE_ALT : q.distribution);
        return i >= 0 ? Float64Array.from({ length: n }, (_, r) => inverseCdf(distOf(r), q.value, cols[i]![s0 + r]!)) : new Float64Array(n).fill(q.value); };
      const out = new Float64Array(des.rows);
      const CHUNK = 32768;
      for (let s0 = 0; s0 < des.rows; s0 += CHUNK) {
        const n = Math.min(CHUNK, des.rows - s0);
        const p: Draws = new Map();
        for (const id of readSets[name]) p.set(id, rowVal(id, s0, n));
        const dp = Object.fromEntries(DEMAND_IDS.map((id) => [id, rowVal(id, s0, n)]));
        const mult = multAt({ shareNow: rowVal("share_penciling_now", s0, n), sigma: rowVal("yield_dispersion", s0, n), premium: rowVal("risk_premium_small_builder", s0, n), passThrough: rowVal("rate_passthrough", s0, n) });
        for (const c of contexts) c.absorptionDraws = absorptionDraws(demandInputs.get(c.geoid)!, { healthyVacancy: dp.demand_healthy_vacancy!, vacancyResponse: dp.demand_vacancy_response!,
          jobDeclineResponse: dp.demand_job_decline_response!, laborForceDeclineResponse: dp.demand_labour_force_decline_response!, floor: dp.demand_absorption_floor! });
        const cy = contexts.map((_, i) => Array.from({ length: H }, (_, h) => Float64Array.from({ length: n }, (_, r) => combos[rowCombo(s0 + r)]!.raw[i]![h]![rowFuture(s0 + r)]! * mult[h]![r]!)));
        out.set(scenarios(p, n, cy)[name]().stateTotalDraws, s0);
      }
      return out;
    };
    // Parameters each scenario reads (traced, E-026), plus the demand parameters behind absorption; varying ones only.
    const readSets = Object.fromEntries((["parking", "fees"] as const).map((name) => {
      const { draws: traced, read } = tracing(fParams);
      scenarios(traced, FUTURES, baseline.countyYearDraws!.map((cy) => cy.map((y) => y.subarray(0, FUTURES))))[name]();
      return [name, [...read].filter((id) => meta.has(id))];
    })) as Record<"parking" | "fees", string[]>;
    const varying = (id: string) => meta.get(id)!.distribution.type !== "fixed";
    const STRUCT = [{ id: "trend_persistence_phi", kind: "phi" as const }, { id: "fit_window_years", kind: "fit" as const }, { id: "shock_cap_log", kind: "cap" as const },
      { id: "yield_dispersion_shape", kind: "shape" as const }]; // D-226: sigma's shape (the production two-piece uniform, D-488, or the E-166 lognormal)
    const labelOf = (id: string) => id === "trend_persistence_phi" ? { label: "Trend persistence φ ∈ {0, 0.5, 1} (structural; production 0)", evidence: "structural choice (fixed in production)" }
      : id === "fit_window_years" ? { label: "Fit window ∈ {10, 15, 20} years (structural; production 15)", evidence: "structural choice (fixed in production)" }
      : id === "shock_cap_log" ? { label: "Shock cap ∈ {0.6, 0.8, none} (structural; production 0.8)", evidence: "structural choice (fixed in production)" }
      : id === "yield_dispersion_shape" ? { label: "sensitivity: alternative σ shape (E-166, not adopted): σ shape ∈ {production two-piece uniform 0.29 / 0.57 / 2.0 (median 0.57), lognormal median 0.57 log-sd 0.55}", evidence: "sensitivity (D-226)" }
      : id === "baseline_future" ? { label: `Simulated baseline future (one of ${FUTURES.toLocaleString("en-US")} simulated futures at the sensitivity draw count)`, evidence: "simulated future" }
      : { label: meta.get(id)!.label, evidence: meta.get(id)!.evidence ?? "unlabeled" };
    const N0 = Number(values["sobol-n"]), NMAX = Number(values["sobol-n-max"]), TARGET = 0.03;
    const analyse = (name: "parking" | "fees", config: "A" | "B" | "C") => {
      const params0 = [...new Set([...readSets[name], ...DEMAND_IDS, ...CONDITION_IDS])].filter(varying).sort();
      const inputs = [...params0.map((id) => ({ id, kind: "param" as const })), ...(config === "B" ? STRUCT : []), ...(config === "C" ? [{ id: "baseline_future", kind: "future" as const }] : [])];
      const once = (N: number, dseed: number) => {
        const t = performance.now();
        const f = runScenario(name, inputs, N, dseed);
        const r = sobolIndices(f, N, inputs.length, { bootstrap: 1000, seed: dseed ^ 0x5b0b });
        const rows = inputs.map((x, i) => ({ id: x.id, ...labelOf(x.id), S1: r.indices[i]!.S1, ST: r.indices[i]!.ST, S1_ci95: r.indices[i]!.S1_ci95, ST_ci95: r.indices[i]!.ST_ci95 }))
          .sort((a, b) => b.ST - a.ST);
        return { N, seed: dseed, runs: f.length, seconds: Number(((performance.now() - t) / 1000).toFixed(1)), mean: r.mean, variance: r.variance, sum_S1: rows.reduce((s, x) => s + x.S1, 0), sum_ST: rows.reduce((s, x) => s + x.ST, 0), indices: rows };
      };
      let N = N0, res = once(N, seed);
      const halfWidth = (x: { ST_ci95: [number, number] }) => (x.ST_ci95[1] - x.ST_ci95[0]) / 2;
      while (res.indices.slice(0, 3).some((x) => halfWidth(x) > TARGET) && N < NMAX) { N *= 2; res = once(N, seed); }
      const second = once(N, seed + 1);
      const top3 = (r: typeof res) => r.indices.slice(0, 3).map((x) => x.id);
      return { config, inputs: inputs.length, N, top3_ci_half_width_ST: res.indices.slice(0, 3).map((x) => Number(halfWidth(x).toFixed(4))), seed_1: res, seed_2: { N: second.N, seed: second.seed, seconds: second.seconds, sum_S1: second.sum_S1, sum_ST: second.sum_ST, top: second.indices.slice(0, 5).map((x) => ({ id: x.id, S1: x.S1, ST: x.ST })) },
        top3_stable_across_seeds: [...top3(res)].sort().join() === [...top3(second)].sort().join(), top3_same_order: top3(res).join() === top3(second).join(),
        decomposition_accounts_for_variance: res.sum_S1 <= 1.05 && res.sum_ST >= 0.95 };
    };
    // Existing panel's view for comparison (D-027): squared correlation over the main draws, tornado at the sensitivity draws.
    const compare = (name: "parking" | "fees") => {
      const res = main0[name]();
      const shares = varianceShares(params, res.stateTotalDraws, idsNotAdu);
      const sp = drawParameters(files, ids, SENSITIVITY_DRAWS, seed);
      const sb = runBase(input, SENSITIVITY_DRAWS, sp);
      const bars = tornado((q) => scenarios(q, SENSITIVITY_DRAWS, sb.countyYearDraws!)[name]().state.total.p50, sp, readSets[name]).filter((b) => b.swing > 0);
      return { squared_correlation: { other: Number(shares.other.toFixed(3)), top: shares.shares.slice(0, 8).map((x) => ({ id: x.id, share: Number(x.share.toFixed(4)) })) },
        tornado_top: bars.slice(0, 8).map((b) => ({ id: b.id, swing: Math.round(b.swing) })) };
    };
    const main0 = scenarios(params, draws, baseline.countyYearDraws!);
    const comparisons = { parking: compare("parking"), fees: compare("fees") };
    const result = {
      state_fips: stateFips, seed, futures: FUTURES,
      fixed_future: { rule: "each structural choice's own draw nearest its median (production choice for A and C)", index_production: jStar, baseline_state_total: Math.round(prodState[jStar]!), baseline_median: Math.round(med) },
      structural_baseline_state_totals_at_fixed_future: combos.map((c) => ({ phi: c.phi, fit: c.fit, cap: c.cap > 10 ? "none" : c.cap, index: c.jMed, total: Math.round(c.state[c.jMed]!), p10: Math.round(range(c.state).p10), p90: Math.round(range(c.state).p90) })),
      counties_dropped_by_a_fit_window: droppedCountyCombos,
      scenarios: Object.fromEntries((["parking", "fees"] as const).map((name) => [name, { configurations: { A: analyse(name, "A"), B: analyse(name, "B"), C: analyse(name, "C") }, existing_panel: comparisons[name] }])),
      seconds_total: 0,
    };
    result.seconds_total = Number(((performance.now() - t0) / 1000).toFixed(1));
    writeFileSync(values.sobol, JSON.stringify(result, null, 1) + "\n");
    console.log(`Sobol panel for ${stateFips} written to ${values.sobol} (${result.seconds_total} s)`);
    return;
  }
  // Minimum-lot-size scenario (E-071): missing middle's mechanism with the ls_* parameters, priced against a reference
  // county (it must be a county of this run); hazard costs and insurance relative to that reference.
  const runLotSize = (refGeoid: string) => {
    const missing = [...Object.values(LOT_SIZE_ALIASES), ...LOT_SIZE_OWN_IDS, "ls_eligible_share", "ls_fees_per_home"].filter((id) => !params.has(id));
    if (missing.length) throw new Error(`--lot-size: parameters missing (set them in the refit overlay): ${missing.join(", ")}`);
    const rc = contexts.find((c) => c.geoid === refGeoid);
    const ra = acs.get(refGeoid);
    if (!rc || !ra?.median_gross_rent_usd || !ra.median_value_usd) throw new Error(`--lot-size ${refGeoid}: the reference county must be a county of this run with ACS rent and value`);
    const units = get(params, "ls_homes_per_split_lot"), maxH = get(params, "ls_max_homes_per_split_lot")[0]!;
    const u = (d: number) => Math.min(maxH, Math.max(2, Math.round(units[d]!)));
    const prof = (g: string) => hazardProfiles.get(g) ?? unknownProfile(g);
    const refAdd = Float64Array.from({ length: draws }, (_, d) => hazardAddOns(prof(refGeoid), "middle", params, d).total);
    const counties = contexts.map((c) => ({ ...c, hazard: {
      costMultiplier: { adu: new Float64Array(0), midrise: new Float64Array(0), own: new Float64Array(0),
        middle: Float64Array.from({ length: draws }, (_, d) => hazardCostMultiplier(hazardAddOns(prof(c.geoid), "middle", params, d).total, refAdd[d]!, params, d)) },
      insurancePerHome: { adu: new Float64Array(0), midrise: new Float64Array(0),
        middle: Float64Array.from({ length: draws }, (_, d) => extraInsurancePerHome(prof(c.geoid), "middle", params, d, u(d)).total) } } }));
    // No roomShare: the reference rate is per eligible single-family lot, not per lot with yard room, so eligible lots
    // are not rescaled by room (review of E-071). Hazards use the "middle" prototype for every split-lot project; this
    // cancels with the reference equal to the county, but a borrowed rate (Pittsburgh) needs a 1-unit hazard prototype first.
    const reference: ReferenceContext = { name: `${rc.name} (lot-size reference)`, medianGrossRent: ra.median_gross_rent_usd, medianValue: ra.median_value_usd, costScaler: rc.costScaler,
      propertyTaxExcess: rc.propertyTaxExcess ?? 0,
      insurancePerHome: Float64Array.from({ length: draws }, (_, d) => extraInsurancePerHome(prof(refGeoid), "middle", params, d, u(d)).total) };
    const byCounty = values["place-county"] && params.has("ls_place_eligible_share") ? new Map([[values["place-county"], get(params, "ls_place_eligible_share")]]) : undefined;
    // E-099: when the overlay gives the place's pooled split rate (lognormal mu, sigma per 1,000 eligible lot-years and
    // its z), the reference rate is that rate x the drawn homes per split (homes per 1,000 lots), the same transform the
    // lever uses (pooledSplitsPer1000).
    let lp: Draws = params;
    if (params.has("ls_split_rate_mu_place")) {
      const mu = get(params, "ls_split_rate_mu_place"), sg = get(params, "ls_split_rate_sigma_place"), z = get(params, "ls_split_rate_z");
      lp = new Map(params);
      lp.set("ls_reference_rate_per_1000", Float64Array.from({ length: draws }, (_, d) => pooledSplitsPer1000(mu[d]!, sg[d]!, z[d]!) * u(d)));
    }
    const r = runMinLotSizeScenario({ counties, reference, treasury10y: treasuryForProjects, years, draws, params: lp, eligibleShare: get(params, "ls_eligible_share"),
      eligibleShareByCounty: byCounty, rateShift: shift0 / 100, costFactor: costFactorMid, premiumShift });
    return { ...r, reference: { geoid: refGeoid, name: rc.name } };
  };
  // Housing by right on commercial land (E-078): commercial parcels = homes × parcels per 1,000 homes (measured for
  // Pennsylvania and Florida; a judgment range elsewhere); Florida (Live Local) is the anchor whose observed rate is
  // borrowed, priced with Florida hazard costs and insurance weighted by recent multi-unit permits and insurance for the mid-rise prototype.
  // E-135 amendment 1 (D-173): under downturn the lever takes the stress path (it does not read the baseline).
  // SC_ENV is declared further down (with the headline scenarios); this runner must only be called after it.
  const runCommercialLand = (variant: CommercialVariant) => withEnv(SC_ENV, () => runCommercialLand0(variant));
  const runCommercialLand0 = (variant: CommercialVariant) => {
    const cp0: Draws = applyPins(new Map([...params, ...drawParameters([cbrFile!], cbrFile!.parameters.map((q) => q.id), draws, seed)]));
    const cp = SC_ENV ? SC_ENV.credit(cp0) : cp0;
    ensureHazards(cp, draws, "midrise");
    const ratioId = stateFips === "42" ? "cbr_commercial_parcels_per_1000_homes_pa" : stateFips === FLORIDA_FIPS ? "cbr_commercial_parcels_per_1000_homes_fl" : "cbr_commercial_parcels_per_1000_homes_other";
    const ratio = get(cp, ratioId);
    // D-239: a county without an ACS housing count (e.g. a BPS pseudo-county, FIPS ending 000) has no commercial-parcel
    // estimate: it gets no parcels (an increment of 0) and is listed as not estimated, with the reason; the run continues.
    const notEstimated = contexts.filter((c) => !(acs.get(c.geoid)?.housing_units! > 0))
      .map((c) => ({ geoid: c.geoid, name: c.name, reason: "not estimated: no ACS housing-unit count for this county, so no commercial-parcel estimate (parcels = homes x parcels per 1,000 homes)" }));
    const parcels = contexts.map((c) => { const hu = acs.get(c.geoid)?.housing_units ?? 0; return Float64Array.from({ length: draws }, (_, d) => (hu > 0 ? (hu * ratio[d]!) / 1000 : 0)); });
    const flAcs = acs.get(FLORIDA_FIPS);
    const fl = permits.filter((r) => r.state_fips === FLORIDA_FIPS);
    const flValuation1 = valuation(fl, lastYear, "1");
    if (!flAcs?.median_gross_rent_usd || !Number.isFinite(flValuation1)) throw new Error("Florida (commercial-land anchor) data missing — run `make data`");
    const flW = [...Map.groupBy(fl.filter((r) => Number(r.year) >= lastYear - COST_YEARS + 1), (r) => r.geoid)]
      .map(([g, rows]) => ({ h: hazardProfiles.get(g), w: rows.reduce((a, r) => a + unitsOf(r, "multi"), 0) })).filter((x) => x.h && x.w > 0) as { h: HazardProfile; w: number }[];
    const flTotal = flW.reduce((a, x) => a + x.w, 0);
    if (!(flTotal > 0)) throw new Error("Florida (commercial-land anchor): no recent multi-unit permits with hazard profiles to weight hazard costs — run `make data`");
    const flWeighted = (f: (h: HazardProfile) => number) => (flTotal > 0 ? flW.reduce((a, x) => a + f(x.h) * x.w, 0) / flTotal : 0);
    const mdRef = hazardProfiles.get(TOD_ANCHOR_GEOID);
    const perDraw = (f: (d: number) => number) => Float64Array.from({ length: draws }, (_, d) => f(d));
    const anchor = { name: "Florida (Live Local)", medianGrossRent: flAcs.median_gross_rent_usd, costScaler: flValuation1 / refValuation1,
      hazardCostMultiplier: perDraw((d) => flWeighted((h) => hazardCostMultiplier(hazardAddOns(h, "midrise", cp, d).total, mdRef ? hazardAddOns(mdRef, "midrise", cp, d).total : 0, cp, d))),
      insurancePerHome: perDraw((d) => flWeighted((h) => extraInsurancePerHome(h, "midrise", cp, d).total)),
      propertyTaxExcess: flWeighted((h) => taxExcessOf(h.geoid)) };
    const run = (v: CommercialVariant) => runCommercialByRight({ counties: contexts, parcels, variant: v, anchor, years, draws, params: cp, treasury10y,
      rateShift: SC_ENV?.rateShift ?? shift0 / 100, costFactor: SC_ENV?.costFactor ?? costFactorMid, premiumShift: SC_ENV?.premiumShift ?? premiumShift });
    const all = { fl: run("fl"), sb6: run("sb6") }; // D-444: the Texas variant is withdrawn
    const r = variant in all ? all[variant as "fl" | "sb6"] : run(variant); // D-439: nh_rsa674_80 runs only from its ledger
    const others = (["fl", "sb6"] as const).filter((x) => x !== variant).map((x) => ({ variant: x, label: COMMERCIAL_VARIANTS[x].label, five_year_total: roundRange(all[x].state.total) }));
    // E-078 plausibility checks, draw by draw: never negative; a set-aside or discretionary approval never adds homes.
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    const checks = {
      non_negative: (["fl", "sb6"] as const).every((x) => all[x].countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0)))),
    };
    return { ...r, variant, ratioId, checks, notEstimated, anchor: { name: anchor.name, median_gross_rent_usd: anchor.medianGrossRent, cost_scaler: Number(anchor.costScaler.toFixed(3)), hazard_cost_multiplier: roundTo3(range(anchor.hazardCostMultiplier)), extra_insurance_per_home: roundRange(range(anchor.insurancePerHome)) }, others };
  };
  // Statewide minimum-lot-size caps (E-079): lot splits (the E-071 mechanism, each county its own reference) and new
  // subdivisions on smaller lots (a land-cost cut on new 1-unit homes); statute variants from the register.
  const placeRows = LSC && TX_SB15_COVERED_PLACES[stateFips] ? await read<{ geoid: string; units_1_detached: number | null }>("acs5_place_housing", ["geoid", "units_1_detached"]) : [];
  const runLotSizeCapLever = (variant: LotSizeCapVariant) => {
    // D-380 edit 0: the nine lot shares drawn nested within each density class (one shared uniform per class and draw).
    const lp: Draws = applyPins(new Map([...params, ...drawParameters([lscFile!], lscFile!.parameters.map((q) => q.id), draws, seed), ...drawNestedLotShares(lscFile!, draws, seed)]));
    const terms = LOT_SIZE_CAP_VARIANTS[variant];
    const lscFees = countyFees(lp); // E-101: the same pooled-then-local fees as every scenario
    const usesPlaces = (t: typeof terms) => [...t.split, ...t.subdivision].some((x) => x.coverage === "covered_places");
    const list = TX_SB15_COVERED_PLACES[stateFips];
    if (usesPlaces(terms) && !list) throw new Error(`--lot-size-cap ${variant}: covered cities are not listed for state ${stateFips} (model/src/lotSizeCap.ts TX_SB15_COVERED_PLACES)`);
    let placeShare: Map<string, number> | undefined;
    let covered: { place: string; county: string; name: string; share_of_county_sf_detached: number }[] = [];
    if (list) {
      const sf = new Map(placeRows.map((r) => [r.geoid, r.units_1_detached]));
      covered = list.map((p) => {
        const ps = sf.get(p.place), cs = sf.get(p.county);
        if (!(ps! >= 0) || !(cs! > 0)) throw new Error(`--lot-size-cap ${variant}: ACS counts missing for ${p.place} or ${p.county}`);
        if (!contexts.some((c) => c.geoid === p.county)) throw new Error(`--lot-size-cap ${variant}: county ${p.county} is not a county of this run`);
        return { ...p, share_of_county_sf_detached: Number(Math.min(1, ps! / cs!).toFixed(4)) };
      });
      placeShare = new Map<string, number>();
      for (const p of covered) placeShare.set(p.county, Math.min(1, (placeShare.get(p.county) ?? 0) + p.share_of_county_sf_detached));
    }
    // E-102: each county's split-rate prior, similarity-weighted over the places with split counts
    // (validation/split_rate_evidence.json): log home value / U.S. median and log density of the tract holding the
    // county's median home and (E-104) its FHFA land price (E-103/E-104: per-place shrunk rates, similarity weights only,
    // log scale, Cauchy kernel). A county without a value, tracts or land price takes the unweighted log-mean of all
    // places (weights 0; no PA or NH county uses it today).
    const ev = JSON.parse(readFileSync(SPLIT_EVIDENCE, "utf8")) as { settings: SplitSimilaritySettings; places: SplitEvidencePlace[]; county_log_land_price?: Record<string, { log_land_price: number; filled: boolean }> };
    if (get(lp, "lsc_sim_weight_land")[0]! > 0 && !ev.county_log_land_price) throw new Error(`${SPLIT_EVIDENCE}: no county land-price map (E-104: run pipeline/e104_evidence.py)`);
    if ((ev.settings as { kernel?: string }).kernel !== "cauchy") throw new Error(`${SPLIT_EVIDENCE}: kernel must be cauchy (E-103; similarityPrior implements only that kernel)`);
    const usMedian = get(lp, "lsc_us_median_value")[0]!;
    const splitPrior = new Map<string, { mu: Float64Array; sigma: Float64Array }>();
    const splitPriorMean = new Map<string, { mean: number; median: number; maxShare: number; maxPlace: string; houstonBeyondShare: number }>();
    for (const c of contexts) {
      const dens = medianHomeDensity((tractsByCounty.get(c.geoid) ?? []).map((t) => ({ housingUnits: t.housing_units ?? 0, landSqmi: t.land_sqmi })));
      // E-104: the county's FHFA land price (or, where FHFA has none, the mean of its 5 most similar FHFA counties; filled in the evidence file).
      const land = ev.county_log_land_price?.[c.geoid]?.log_land_price;
      const ok = c.medianValue > 0 && dens !== undefined && dens > 0 && land !== undefined;
      // Weights and bandwidth are lever parameters (assumptions/levers/lot_size_caps.yaml); feature scales and the places' shrunk rates come from the evidence file.
      for (const id of ["lsc_sim_weight_value", "lsc_sim_weight_density", "lsc_sim_weight_land", "lsc_sim_bandwidth"]) if (get(lp, id).some((x) => x !== get(lp, id)[0])) throw new Error(`${id} must be fixed (one value in every draw)`);
      const base = { ...ev.settings, weights: { log_value_ratio: get(lp, "lsc_sim_weight_value")[0]!, log_density: get(lp, "lsc_sim_weight_density")[0]!, log_land_price: get(lp, "lsc_sim_weight_land")[0]! }, bandwidth: get(lp, "lsc_sim_bandwidth")[0]! };
      const settings = ok ? base : { ...base, weights: { log_value_ratio: 0, log_density: 0, log_land_price: 0 } };
      const pr = similarityPrior(ev.places, ok ? { log_value_ratio: Math.log(c.medianValue / usMedian), log_density: Math.log(dens!), log_land_price: land } : {}, settings);
      splitPrior.set(c.geoid, { mu: new Float64Array(draws).fill(pr.mu), sigma: new Float64Array(draws).fill(pr.sigma) });
      const top = [...pr.shares].sort((a, b) => b[1] - a[1])[0]!;
      splitPriorMean.set(c.geoid, { mean: pr.meanPer1000, median: pr.medianPer1000, maxShare: top[1], maxPlace: top[0], houstonBeyondShare: pr.shares.get("Houston beyond the Inner Loop (T5)") ?? 0 });
    }
    const run = (v: LotSizeCapVariant, t = LOT_SIZE_CAP_VARIANTS[v]) => runLotSizeCap({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, variant: v, terms: t, years, draws, params: lp, treasury10y: treasuryForProjects,
      placeShare, splitPrior, feesPerHome: lscFees, rateShift: shift0 / 100, costFactor: costFactorMid, premiumShift });
    const r = run(variant);
    // E-079 plausibility checks, draw by draw: never negative; M2 factor ≥ 1 whenever a split lot holds more homes than
    // Houston's (≤ 1 when fewer); a smaller cap never lowers the subdivision uplift (checked on the same draws with every tier's cap halved).
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    const uV = get(lp, "lsc_homes_per_split_lot"), uH = get(lp, "lsc_houston_homes_per_split_lot");
    const rh = (x: number) => roundHomes(x);
    const smaller = run(variant, { ...terms, split: [], subdivision: terms.subdivision.map((t) => ({ ...t, capSqft: t.capSqft / 2 })) });
    const checks = {
      non_negative: r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0))),
      m2_direction: contexts.every((c, i) => !(c.medianValue > 0) || !(c.medianGrossRent > 0) || every((d) => { const f = r.m2FactorDraws[i]![d]!; return rh(uV[d]!) > rh(uH[d]!) ? f >= 1 - 1e-12 : rh(uV[d]!) < rh(uH[d]!) ? f <= 1 + 1e-12 : Math.abs(f - 1) < 1e-12; })),
      smaller_cap_not_lower: every((d) => smaller.subdivision.stateTotalDraws[d]! >= r.subdivision.stateTotalDraws[d]! - 1e-9),
      // D-380 (coordinator ruling): on a Pennsylvania cap, the three caps on the same draws; a smaller cap never gives
      // fewer homes in any county, year and draw, for each channel and the total.
      ...(variant.startsWith("pa_cap_") ? (() => {
        const rows = (["pa_cap_3000", "pa_cap_5000", "pa_cap_10000"] as LotSizeCapVariant[]).map((x) => (x === variant ? r : run(x)));
        const ge = (a: Float64Array[][], b: Float64Array[][]) => a.every((cy, ci) => cy.every((yd, h) => yd.every((u, d) => u >= b[ci]![h]![d]! - 1e-9)));
        const ordered = (f: (x: typeof r) => Float64Array[][]) => ge(f(rows[0]!), f(rows[1]!)) && ge(f(rows[1]!), f(rows[2]!));
        // C check 3: split-eligible lots at most the lots at least twice the cap, and five-year split homes at most those
        // lots times (homes per split lot minus 1)
        const capSq = Number(variant.slice("pa_cap_".length)), sid = (cls: string) => `lsc_share_ge_${2 * capSq}_${cls}`;
        const bound = Float64Array.from({ length: draws }, (_, d) => contexts.reduce((t, c) => t + (c.eligibleLotsDraws?.[d] ?? c.sfDetached) * get(lp, sid(c.densityClass!))[d]! * (c.reformReach?.lots ?? 1), 0));
        const el = r.eligibleLotsTotalDraws;
        const splitHomesOk = every((d) => r.split.stateTotalDraws[d]! <= el[d]! * (rh(uV[d]!) - 1) + 1e-6);
        return { pa_split_lots_at_most_lots_twice_the_cap: every((d) => el[d]! <= bound[d]! + 1e-6), pa_split_homes_at_most_lots_times_homes_less_one: splitHomesOk,
          pa_smaller_cap_not_fewer_total: ordered((x) => x.countyYearDraws!), pa_smaller_cap_not_fewer_splits: ordered((x) => x.split.countyYearDraws!),
          pa_smaller_cap_not_fewer_subdivisions: ordered((x) => x.subdivision.countyYearDraws!) };
      })() : {}),
    };
    // D-380: other variants are the statute rows only (the Pennsylvania what-if caps never join a statute run's list).
    const others = (Object.keys(LOT_SIZE_CAP_VARIANTS) as LotSizeCapVariant[]).filter((x) => LOT_SIZE_CAP_VARIANTS[x].register.length > 0 && x !== variant && !withdrawn("lot-size-cap", x) && (!usesPlaces(LOT_SIZE_CAP_VARIANTS[x]) || list))
      .map((x) => ({ variant: x, five_year_total: roundRange(run(x).state.total) }));
    return { ...r, variant, checks, covered, others, splitPriorMean };
  };
  // Permit shot clocks / third-party review (E-080, D-116): the WY, AZ, KS and GA variants act on new 1-unit homes
  // (baseline × 1-unit share × coverage × pencil uplift); the SB 1346 proposal acts on the ADU benchmark's county pro
  // formas (the increment is the ADU run with the clock minus the same run without it).
  const runApprovalClockLever = (variant: ApprovalClockVariant) => {
    const ap: Draws = applyPins(new Map([...params, ...drawParameters([aclFile!], aclFile!.parameters.map((q) => q.id), draws, seed)]));
    const terms = APPROVAL_CLOCK_VARIANTS[variant];
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    const run = (t: typeof terms, p: Draws = ap, name: ApprovalClockVariant = variant) => {
      if (t.coverage !== "adu") return { ...runApprovalClock({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, variant: name, terms: t, years, draws, params: p, treasury10y: treasuryForProjects }), target: "new 1-unit homes" };
      // E-135 amendment 1: the ADU-coverage clause (pa_sb1346) was registered to take the downturn stress path but rose
      // under it (A4 failed: a costlier wait makes the clock worth more), so it is not adopted and stays unstressed.
      const effect = clockEffect(t, p, treasuryForProjects, draws);
      const sc = scenarios(p, draws, baseline.countyYearDraws!);
      // E-083: the covered draws (every ADU on the reached lots, current-law ADUs included) are always computed; the
      // increment counts them when the clause covers every ADU permit (aduScope "covered"), else the newly allowed only.
      const without = sc.adu({ reportCovered: true });
      coveredForDump ??= without.coveredCountyYearDraws; // D-387: the E-083 covered draws, for the lever checks' dump
      const withClock = sc.adu({ countyApproval: { costFactor: effect.aduCostRatio.map((x) => 1 / x), premiumCut: effect.premiumCut }, reportCovered: true });
      const diff = (a: Float64Array[][], b: Float64Array[][]) => a.map((yd, i) => yd.map((x, h) => Float64Array.from(x, (u, d) => u - b[i]![h]![d]!)));
      const newly = diff(withClock.countyYearDraws!, without.countyYearDraws!);
      const all = diff(withClock.coveredCountyYearDraws!, without.coveredCountyYearDraws!);
      const cy = t.aduScope === "covered" ? all : newly;
      const r = summarize(`approval_clock_${name}`, years, contexts, cy, draws, [`${t.label}; register ${t.register.join(", ")}`]);
      const stateTotal = (cyd: Float64Array[][]) => Float64Array.from({ length: draws }, (_, d) => cyd.reduce((s, yd) => s + yd.reduce((u, x) => u + x[d]!, 0), 0));
      const newlyTotal = stateTotal(newly), allTotal = stateTotal(all);
      return { ...r, effect, target: t.aduScope === "covered" ? "ADU benchmark, every ADU the clause covers on the reached lots (detached ADUs, county pro formas; current-law ADUs included)" : "ADU benchmark (detached ADUs newly allowed, county pro formas)",
        aduWithout: without.state.total, aduWith: withClock.state.total,
        aduCoveredWithout: range(stateTotal(without.coveredCountyYearDraws!)), aduCoveredWith: range(stateTotal(withClock.coveredCountyYearDraws!)),
        aduSplit: { newly_allowed: range(newlyTotal), already_allowed: range(Float64Array.from(allTotal, (x, d) => x - newlyTotal[d]!)) },
        alreadyAllowedNonNegative: allTotal.every((x, d) => x - newlyTotal[d]! >= -1e-9) };
    };
    const r = run(terms);
    // E-080 plausibility checks, draw by draw: never negative; a later clock (twice the days) never raises homes; no time
    // cut and no certainty gives no homes; the effect stays inside its own ranges.
    const later = run({ ...terms, clockDays: terms.clockDays * 2, ...(terms.fallbacks ? { fallbacks: terms.fallbacks.map((f) => ({ ...f, clockDays: f.clockDays * 2 })) } : {}) });
    const zp: Draws = new Map(ap);
    for (const id of ["ac_time_cut_deemed", "ac_time_cut_third_party", "ac_time_cut_fee_refund", "ac_certainty_deemed", "ac_certainty_third_party", "ac_certainty_fee_refund"]) zp.set(id, new Float64Array(draws));
    const zero = run(terms, zp);
    const e = r.effect, prem = get(ap, "risk_premium_small_builder"), rs = get(ap, "ac_permit_risk_share");
    const inRange = (x: typeof e) => every((d) => x.saved[d]! <= x.excess[d]! + 1e-12 && x.excess[d]! <= x.monthsNow[d]! + 1e-12 && x.premiumCut[d]! <= prem[d]! * rs[d]! + 1e-15
      && x.costRatio[d]! >= 1 && x.aduCostRatio[d]! >= 1 && x.returnRatio[d]! >= 1);
    const fbr = "fallbacks" in r ? r.fallbacks : undefined;
    const checks = {
      non_negative: r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= -1e-9))),
      later_clock_not_higher: every((d) => later.stateTotalDraws[d]! <= r.stateTotalDraws[d]! + 1e-9),
      no_cut_no_homes: every((d) => Math.abs(zero.stateTotalDraws[d]!) < 1e-9),
      // E-084: a variant with a fallback clause checks both clauses' effects.
      within_ranges: inRange(e) && (!fbr || fbr.every((f) => inRange(f.effect))),
      // E-083 (ADU variant): the clock never lowers the ADUs a current law already allows, draw by draw.
      ...("alreadyAllowedNonNegative" in r ? { already_allowed_not_negative: r.alreadyAllowedNonNegative } : {}),
    };
    const excluded = EXCLUDE.map((x) => `${x.place}:${x.county}`);
    const others = (Object.keys(APPROVAL_CLOCK_VARIANTS) as ApprovalClockVariant[]).filter((x) => x !== variant)
      .map((x) => missingOwnStateExclusions(APPROVAL_CLOCK_VARIANTS[x], stateFips, excluded).length
        ? { variant: x, five_year_total: null, note: `not run: in this state the clause needs --exclude-places ${APPROVAL_CLOCK_VARIANTS[x].ownStateExclusions!.places.join(",")}` }
        : { variant: x, five_year_total: roundRange(run(APPROVAL_CLOCK_VARIANTS[x], ap, x).state.total) });
    return { ...r, variant, checks, others };
  };
  // Single-stair buildings (E-086, D-122): small apartment buildings (baseline × 2+ unit share × small-building share ×
  // coverage); channel A the stair-and-corridor saving shifts the share that pencils, channel B newly usable small lots.
  const runSingleStairLever = (variant: SingleStairVariant) => {
    const sp: Draws = applyPins(new Map([...params, ...drawParameters([sstFile!], sstFile!.parameters.map((q) => q.id), draws, seed)]));
    const terms = SINGLE_STAIR_VARIANTS[variant];
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    const run = (t: typeof terms, p: Draws = sp, name: SingleStairVariant = variant) =>
      runSingleStair({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, variant: name, terms: t, years, draws, params: p });
    const r = run(terms);
    // E-086 plausibility checks, draw by draw: never negative; a lower story limit never raises homes; no saving and no
    // small-lot gain gives no homes; the cost cut stays inside the saving share and the uplift is non-negative.
    const lower = run({ ...terms, maxStories: (terms.maxStories - 1) as SingleStairTerms["maxStories"] });
    const zp: Draws = new Map(sp);
    for (const id of ["ss_cost_saving_share", "ss_small_lot_gain"]) zp.set(id, new Float64Array(draws));
    const zero = run(terms, zp);
    const sv = get(sp, "ss_cost_saving_share");
    const checks = {
      non_negative: r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= -1e-9))),
      lower_story_limit_not_higher: every((d) => lower.stateTotalDraws[d]! <= r.stateTotalDraws[d]! + 1e-9),
      no_saving_no_homes: every((d) => Math.abs(zero.stateTotalDraws[d]!) < 1e-9),
      within_ranges: every((d) => r.effect.costCut[d]! >= 0 && r.effect.costCut[d]! <= sv[d]! + 1e-15 && r.effect.uplift[d]! >= 0),
    };
    // D-379: other variants and the ordering checks are the six statute rows only (the Pennsylvania what-if rows never
    // join a statute run's lists, so published runs keep their blocks).
    const others = (SINGLE_STAIR_STATUTE_VARIANTS as readonly SingleStairVariant[]).filter((x) => x !== variant && !withdrawn("single-stair", x))
      .map((x) => { const o = run(SINGLE_STAIR_VARIANTS[x], sp, x);
        // D-126: the headline is the cost channel; the small-lot channel is reported apart as a possible additional effect.
        return { variant: x, five_year_total: roundRange(o.costChannel.state.total), possible_additional_small_lots: roundRange(o.smallLotChannel.state.total) }; });
    // Ordering checks against the statewide 6-story variant (same draws): local options and lower limits never exceed it.
    const mt = variant === "mt_sb213" ? r : run(SINGLE_STAIR_VARIANTS.mt_sb213, sp, "mt_sb213");
    const ordering = Object.fromEntries((SINGLE_STAIR_STATUTE_VARIANTS as readonly SingleStairVariant[]).filter((x) => x !== "mt_sb213" && !withdrawn("single-stair", x))
      .map((x) => { const o = x === variant ? r : run(SINGLE_STAIR_VARIANTS[x], sp, x); return [`mt_sb213_not_below_${x}`, every((d) => o.stateTotalDraws[d]! <= mt.stateTotalDraws[d]! + 1e-9)]; }));
    // D-379 lever direction (register): on a Pennsylvania row, the three rows on the same draws, channel A at 4 <= 5 <= 6 in
    // every county, year and draw; pa_whatif_6 equals mt_sb213 and pa_whatif_4 equals nh_sb282 (same terms, statewide).
    const pa = variant.startsWith("pa_whatif_") ? (() => {
      const rows = (["pa_whatif_4", "pa_whatif_5", "pa_whatif_6"] as SingleStairVariant[]).map((x) => (x === variant ? r : run(SINGLE_STAIR_VARIANTS[x], sp, x)).costChannel.countyYearDraws!);
      const le = (a: Float64Array[][], b: Float64Array[][]) => a.every((cy, ci) => cy.every((yd, h) => yd.every((u, d) => u <= b[ci]![h]![d]! + 1e-9)));
      const eq = (a: Float64Array[][], b: Float64Array[][]) => a.every((cy, ci) => cy.every((yd, h) => yd.every((u, d) => Math.abs(u - b[ci]![h]![d]!) <= 1e-9)));
      return { channel_a_4_le_5_le_6: le(rows[0]!, rows[1]!) && le(rows[1]!, rows[2]!), pa_whatif_6_equals_mt_sb213: eq(rows[2]!, mt.costChannel.countyYearDraws!),
        pa_whatif_4_equals_nh_sb282: eq(rows[0]!, run(SINGLE_STAIR_VARIANTS.nh_sb282, sp, "nh_sb282").costChannel.countyYearDraws!) };
    })() : {};
    return { ...r, variant, checks: { ...checks, ...ordering, ...pa }, others };
  };
  // E-135: a downturn run's own ADU, missing-middle and TOD results carry the stress path (the block's entry equals them).
  const SC_ENV = ECONOMY === "downturn" ? downturnEnv : undefined;
  // D-439 (E-198): the ledger laws inside the current-law path. Each applied law's lever runs on the trend, as its
  // scenario flag would; the path adds only what the start years do not already show (model/src/lawLedger.ts).
  const trendBaseline = baseline;
  const startYearsList = Array.from({ length: v(base, "start_level_years") }, (_, i) => lastDataYear - v(base, "start_level_years") + 1 + i);
  const lawRuns = LEDGER_LAWS.map((l) => {
    const f = l.lever_flag.flag, x = l.lever_flag.value as never;
    const r = f === "lot-size-cap" ? runLotSizeCapLever(x) : f === "approval-clock" ? runApprovalClockLever(x) : f === "single-stair" ? runSingleStairLever(x).costChannel : runCommercialLand(x);
    const line = remainingLine(r.countyYearDraws!, years, startYearsList, l.effective_date);
    return { law: l, lever: r, line, summary: summarize(`law_${l.id}`, years, contexts, line, draws) };
  });
  const LAW_LINES = lawRuns.map((x) => x.line);
  baseline = withLawLines(trendBaseline, LAW_LINES);
  const lawLineOf = (flag: string) => lawRuns.find((x) => x.law.lever_flag.flag === flag)?.line;
  // The same-lever rule: a scenario on a lever an applied law already moved adds only what exceeds the law's part.
  const overLawResult = <R extends { scenario: string; countyYearDraws?: Float64Array[][] }>(r: R, flag: string): R => {
    const law = lawLineOf(flag);
    return law ? { ...r, ...summarize(r.scenario, years, contexts, overLaw(r.countyYearDraws!, law), draws), over_law: flag } : r;
  };
  const LEDGER_STAMP = ledgerStamp(stateFips, LAWS_ON ? createHash("sha256").update(LEDGER_TEXT).digest("hex") : null, LEDGER_LAWS);
  const main = scenarios(params, draws, baseline.countyYearDraws!, SC_ENV);
  // Per-scenario timing: a slider move recomputes one scenario at the live draw count with every input cached.
  const scenarioMs: Record<string, number> = {};
  const timed = <R>(name: string, f: () => R): R => { const t0 = performance.now(); const r = f(); scenarioMs[name] = Math.round(performance.now() - t0); return r; };
  const adu = timed("adu", main.adu);
  // ADU other-types variant (D-076, E-053): garage conversions, interior conversions or junior ADUs, attached additions,
  // each with its own size, cost, rent, eligible-lot share and share of California's permits. Never part of the benchmark.
  const TYPE_NAMES = { garage: "garage_conversion", interior: "interior_conversion_or_junior_adu", attached: "attached_addition" } as const;
  // D-440 (E-199): attached one-family lots (rowhouses and twins) as a second lot pool, and the house-size limit.
  // Home shares from the AHS (assumptions/adu_lot_stock.json), by the county's AHS geography; a geography whose sample has
  // fewer than LOT_STOCK_MIN_N homes of a kind (or none: the national files carry no Pittsburgh metro) takes the
  // division's other-metro shares.
  type LotStockFile = { floor_area_bands_sqft: [number, number][]; county_geography_pa: Record<string, string>;
    geographies: Record<string, Partial<Record<"detached" | "attached", { floor_area_band_shares: number[]; floor_area_n: number; basement: { share: number }; garage: { share: number }; lot_ge_eighth_acre: { share: number } }>>> };
  type AttachedPool = { counties: CountyContext[]; shares: { interior: Float64Array; garage: Float64Array; room: number }[]; uptakeFactor: Float64Array; homes: number[];
    /** The transfer factor per uptake type and draw times the attached-lot uptake ratio (the ratio enters as a factor on uptake). */
    transfer: (q: Draws) => Record<string, Float64Array> };
  const LOT_STOCK_MIN_N = 100;
  const lotStock = ADU_ATTACHED || ADU_CAP ? JSON.parse(readFileSync(ADU_LOT_STOCK, "utf8")) as LotStockFile : undefined;
  const aduLotsDraws = aduLotsFile ? applyPins(drawParameters([aduLotsFile], aduLotsFile.parameters.map((q) => q.id), draws, seed)) : undefined;
  const lotStockGeo = (geoid: string, kind: "detached" | "attached"): string => {
    const g = lotStock!.county_geography_pa[geoid];
    if (!g) throw new Error(`${ADU_LOT_STOCK}: no AHS geography for county ${geoid}`);
    const row = lotStock!.geographies[g]?.[kind];
    return row && row.floor_area_n >= LOT_STOCK_MIN_N ? g : "div_metro";
  };
  const stockOf = (geoid: string, kind: "detached" | "attached"): HomeStock => {
    const r = lotStock!.geographies[lotStockGeo(geoid, kind)]![kind]!;
    return { bandsSqft: lotStock!.floor_area_bands_sqft, bandShares: r.floor_area_band_shares, basement: r.basement.share, garage: r.garage.share, lotGeEighthAcre: r.lot_ge_eighth_acre.share };
  };
  let attachedPoolMemo: AttachedPool | undefined;
  /** Built after the detached ADU run (the county contexts then carry their hazard multipliers, shared by reference). */
  const attachedPool = (): AttachedPool => {
    if (attachedPoolMemo) return attachedPoolMemo;
    const elI = get(params, "adu_types_eligible_interior"), elG = get(params, "adu_types_eligible_garage");
    const base = aduCounties();
    const homes = base.map((c) => { const a = acs.get(c.geoid)?.units_1_attached; if (a == null) throw new Error(`--adu-attached-lots: no ACS one-unit attached count for ${c.geoid}`); return a; });
    const shares = base.map((c) => {
      const at = stockOf(c.geoid, "attached"), dt = stockOf(c.geoid, "detached");
      const per = Array.from({ length: draws }, (_, d): AttachedLotShares => attachedLotShares(at, dt, elI[d]!, elG[d]!));
      return { interior: Float64Array.from(per, (x) => x.interior), garage: Float64Array.from(per, (x) => x.garage), room: per[0]!.room };
    });
    const counties = base.map((c, i) => ({ ...c, eligibleLotsDraws: new Float64Array(draws).fill(homes[i]!), roomShareDraws: new Float64Array(draws).fill(shares[i]!.room) }));
    const ratio = get(aduLotsDraws!, "adu_attached_lot_uptake_ratio");
    const transfer = (q: Draws) => {
      const byType = transferByTypeFor(q), flat = byType ? undefined : get(q, "adu_transfer_factor_outside_ca");
      const types = [...new Set(aduCalibration.map((o) => o.uptakeType ?? o.densityClass))].filter((t): t is string => !!t);
      return Object.fromEntries(types.map((t) => [t, Float64Array.from({ length: draws }, (_, d) => (byType ? byType[t]![d]! : flat![d]!) * ratio[d]!)]));
    };
    if (stateFips === REFERENCE_FIPS) throw new Error("--adu-attached-lots: the uptake ratio enters through the out-of-state transfer factor, so not in the calibration state");
    return (attachedPoolMemo = { counties, shares, uptakeFactor: ratio, homes, transfer });
  };
  /** The detached ADU on attached lots of 1/8 acre or more: the benchmark's mechanics on the attached pool. */
  const runAttachedDetached = (env: ScenEnv | undefined, pool: AttachedPool) => {
    const q = env ? env.credit(params) : params, t10 = env?.treasuryForProjects ?? treasuryForProjects;
    return withEnv(env, () => runAduBenchmark({ counties: pool.counties, reference: aduRef, treasury10y: t10, years, draws, params: q, ...f5Adu(q, draws, t10), minSqft: v(bench, "adu_min_size_sqft"),
      currentLaw: aduLaw(q), localLaw: localAduLaw(q), calibration: aduCalibration, outsideCalibrationState: stateFips !== REFERENCE_FIPS,
      calibrationCredit: aduCredit(params, draws, env), priorRate: usePrior ? { urban: get(q, priorIds.urban), "not urban": get(q, priorIds["not urban"]) } : undefined,
      calibrationShare: detachedShareFor(q), seed, captureLedgerInputs: true, transferByType: pool.transfer(q) }));
  };
  const runAttached = (env: ScenEnv | undefined) => { const pool = attachedPool(); return { det: runAttachedDetached(env, pool), types: runTypes(env, pool) }; };
  // The size limit (model/src/aduLots.ts): each type's share of lots × (1 − share of towns tying the cap to the house ×
  // share of houses on which the cap may rule out the priced unit); on the shared ledgers only, never the benchmark.
  const TYPE_KEY: Record<string, keyof typeof TYPE_NAMES> = Object.fromEntries(Object.entries(TYPE_NAMES).map(([k, n]) => [n, k as keyof typeof TYPE_NAMES]));
  const unitSqft = (name: string, d: number) => (name === "detached" ? v(bench, "adu_min_size_sqft") : get(params, `adu_types_sqft_${TYPE_KEY[name]!}`)[d]!);
  const capParts = (parts: { name: string; r: { ledgerInputs?: AduLedgerInputs[] } }[], kind: "detached" | "attached", cap: typeof ADU_CAP | null = ADU_CAP) => parts.map((p) => {
    const inputs = p.r.ledgerInputs!;
    if (!cap) return { name: p.name, inputs };
    const rule = ADU_SIZE_CAPS[cap], town = get(aduLotsDraws!, "adu_house_cap_town_share");
    return { name: p.name, inputs: inputs.map((L, i) => {
      const st = stockOf(contexts[i]!.geoid, kind);
      return { ...L, lotShare: Float64Array.from(L.lotShare, (x, d) => x * sizeCapKeep(capBindsShare(st, unitSqft(p.name, d), rule, p.name), town[d]!)) };
    }) };
  });
  const runTypes = (env: ScenEnv | undefined, pool?: AttachedPool) => {
    const typesParams = env ? env.credit(params) : params; // E-135: the same mechanism as the benchmark, so the same stress
    return withEnv(env, () => (Object.keys(TYPE_NAMES) as (keyof typeof TYPE_NAMES)[]).map((k) => runAduBenchmark({
      counties: k === "attached" ? (pool ? pool.counties : aduCounties()) : withConversionHazard(pool ? pool.counties : aduCounties()), reference: aduRef, treasury10y: env?.treasuryForProjects ?? treasuryForProjects, years, draws, params: typesParams, ...f5Adu(typesParams, draws, env?.treasuryForProjects ?? treasuryForProjects), minSqft: v(bench, "adu_min_size_sqft"), currentLaw: aduLaw(typesParams), localLaw: localAduLaw(typesParams),
      calibration: aduCalibration, outsideCalibrationState: stateFips !== REFERENCE_FIPS, transferByType: transferByTypeFor(typesParams), calibrationCredit: aduCredit(params, draws, env), seed,
      priorRate: usePrior ? { urban: get(typesParams, priorIds.urban), "not urban": get(typesParams, priorIds["not urban"]) } : undefined,
      variant: { name: TYPE_NAMES[k], sqft: get(params, `adu_types_sqft_${k}`), costRatio: get(params, `adu_types_cost_ratio_${k}`), rentRatio: get(params, `adu_types_rent_ratio_${k}`),
        lotShare: k === "attached" ? new Float64Array(draws).fill(1) : get(params, `adu_types_eligible_${k}`), permitShare: normalizedAduShares(params)[`adu_types_share_${k}`], needsYardRoom: k === "attached" },
      ...(ADU_ALL ? { captureLedgerInputs: true } : {}),
      ...(pool ? { transferByType: pool.transfer(typesParams) } : {}),
    })).map((r, j) => {
      // D-440: on attached lots a conversion is possible on that pool's own share of homes (the ledger's lot share; the
      // level stays fitted on the detached share), and only the shared ledger reads these results.
      const k = (Object.keys(TYPE_NAMES) as (keyof typeof TYPE_NAMES)[])[j]!;
      return pool && k !== "attached" ? { ...r, ledgerInputs: withLotShares(r.ledgerInputs!, pool.shares.map((x) => x[k])) } : r;
    }));
  };
  const aduTypes = !typesAllowed ? [] : timed("adu other types", () => runTypes(SC_ENV, undefined));
  // D-175 (--adu-headline all_types): every ADU type in one package. Phase B (D-288): the types share one lot ledger per
  // county and draw (model/src/siteInventory.ts aduTypesOnOneLedger: one ADU per lot, each type at its own production
  // rate, no payoff ranking), so a lot is counted once; until D-288 the types were summed draw by draw.
  let phaseBChecked = false;
  const sumAllTypes = (det: ReturnType<typeof main.adu>, types: typeof aduTypes, att?: ReturnType<typeof runAttached>) => {
    const parts = [{ name: "detached", r: det }, ...types.map((r) => ({ name: r.scenario, r }))];
    if (parts.some((p) => !p.r.ledgerInputs)) throw new Error("--adu-headline all_types: ledger inputs missing (captureLedgerInputs)");
    // D-384: the ADU-rules settings on the shared ledger (undefined at official settings: the published path, unchanged).
    const rules = F5_ADU_RULES ? (() => { const x = withF5(params, draws); return { aduPerLot: F5_ADU_PER_LOT ?? 1, ...(F5_ADU_PER_LOT === 2 ? { secondUnitFactor: secondUnitFactorDraws(x) } : {}),
      ...(F5_OWNER ? { ownerFactor: ownerRuleFactors(F5_OWNER, contexts, x, draws) } : {}) }; })() : undefined;
    // D-440: the size limit on each type's lots (a no-op without --adu-size-cap), then the detached lots' ledger.
    const ledgerParts = capParts(parts, "detached");
    const shared = aduTypesOnOneLedger(ledgerParts, years.length, draws, rules);
    // D-288 check on the run's real inputs (off unless GLASSBOX_PHASEB_CHECK names an output file): P2.1 properties per county on the first 200 draws.
    const checkOut = process.env.GLASSBOX_PHASEB_CHECK;
    if (checkOut && !phaseBChecked) {
      phaseBChecked = true;
      const res = checkAduLedgerOnRealInputs(parts.map((p) => ({ name: p.name, inputs: p.r.ledgerInputs!, standaloneCountyYear: p.r.countyYearDraws! })), years.length, Array.from({ length: Math.min(200, draws) }, (_, d) => d));
      writeFileSync(checkOut, JSON.stringify({ state: stateFips, draws_checked: Math.min(200, draws), counties: contexts.length, ...res }, null, 1) + "\n");
    }
    // D-440: attached one-family lots, a second ledger (no lot is in both pools); the same types, at the same rules.
    const attParts = att ? [{ name: "detached", r: att.det }, ...att.types.map((r) => ({ name: r.scenario, r }))] : undefined;
    const sharedAtt = attParts ? aduTypesOnOneLedger(capParts(attParts, "attached"), years.length, draws, rules) : undefined;
    const homesOf = (name: string, i: number, h: number, d: number) => shared.get(name)![i]![h]![d]! + (sharedAtt ? sharedAtt.get(name)![i]![h]![d]! : 0);
    const cyOf = (f: (i: number, h: number, d: number) => number) => contexts.map((_, i) => years.map((_, h) => Float64Array.from({ length: draws }, (_, d) => f(i, h, d))));
    const res = summarize("adu_all_types", years, contexts, cyOf((i, h, d) => parts.reduce((t, p) => t + homesOf(p.name, i, h, d), 0)), draws,
      ["All ADU types: the detached ADU benchmark and the ADU-types variant's garage conversions, interior conversions or junior ADUs and attached additions (D-076, E-053) on one shared lot ledger per county and draw: one ADU per lot, each type at its own rate, no payoff ranking (D-288; until then summed draw by draw, D-175).",
        ...(att ? ["Attached one-family lots (D-440, E-199): rowhouse and twin lots as a second ledger, with the ADU types possible on them; each type's line includes its homes on both kinds of lot."] : []),
        ...(ADU_CAP ? [`House-size limit (D-440, E-199): ${ADU_SIZE_CAPS[ADU_CAP].citation}; lots where a municipality may cap the priced unit are taken out for that type in the share of towns that tie the cap to the house.`] : [])]);
    const partsOut = Object.fromEntries(parts.map((p) => [p.name, summarize(`adu_all_types_${p.name}`, years, contexts, cyOf((i, h, d) => homesOf(p.name, i, h, d)), draws)]));
    // E-199 checks (b) and (c), on every county and draw of this run.
    let attachedOverLots = 0, attachedYardOverRoom = 0, capRaise = 0;
    if (sharedAtt) {
      const pool = attachedPool();
      for (let i = 0; i < contexts.length; i++) for (let d = 0; d < draws; d++) {
        let all = 0, yard = 0;
        for (const p of attParts!) for (let h = 0; h < years.length; h++) { const x = sharedAtt.get(p.name)![i]![h]![d]!; all += x; if (p.r.ledgerInputs![i]!.needsYardRoom) yard += x; }
        attachedOverLots = Math.max(attachedOverLots, all - pool.homes[i]!);
        attachedYardOverRoom = Math.max(attachedYardOverRoom, yard - lotsWithRoom(pool.counties[i]!, aduRef, d));
      }
    }
    let uncapped: Float64Array | undefined;
    if (ADU_CAP) {
      const s0 = aduTypesOnOneLedger(capParts(parts, "detached", null), years.length, draws, rules);
      const a0 = attParts ? aduTypesOnOneLedger(capParts(attParts, "attached", null), years.length, draws, rules) : undefined;
      uncapped = new Float64Array(draws);
      for (let i = 0; i < contexts.length; i++) for (let d = 0; d < draws; d++) {
        let withCap = 0, without = 0;
        for (const p of parts) for (let h = 0; h < years.length; h++) { withCap += homesOf(p.name, i, h, d); without += s0.get(p.name)![i]![h]![d]! + (a0 ? a0.get(p.name)![i]![h]![d]! : 0); }
        uncapped[d]! += without;
        capRaise = Math.max(capRaise, (withCap - without) / Math.max(without, 1e-9));
      }
    }
    const attachedOut = sharedAtt ? {
      total: summarize("adu_all_types_on_attached_lots", years, contexts, cyOf((i, h, d) => attParts!.reduce((t, p) => t + sharedAtt.get(p.name)![i]![h]![d]!, 0)), draws),
      parts: Object.fromEntries(attParts!.map((p) => [p.name, summarize(`adu_all_types_on_attached_lots_${p.name}`, years, contexts, cyOf((i, h, d) => sharedAtt.get(p.name)![i]![h]![d]!), draws)])),
    } : undefined;
    return { ...res, parts: partsOut, ledgerParts: ledgerParts.map((lp, k) => ({ name: lp.name, r: { ...parts[k]!.r, ledgerInputs: lp.inputs } })), attachedLots: attachedOut,
      e199Checks: { ...(sharedAtt ? { attached_homes_minus_attached_lots_max: attachedOverLots, attached_yard_types_minus_lots_with_room_max: attachedYardOverRoom } : {}),
        ...(uncapped ? { size_limit_largest_relative_rise: capRaise, without_size_limit_five_year_total: range(uncapped) } : {}) } };
  };
  if (ADU_ALL && !aduTypes.length) throw new Error("--adu-headline all_types needs the ADU-types variant, which is not run as of a past date");
  const aduAttached = ADU_ATTACHED ? timed("adu attached lots", () => runAttached(SC_ENV)) : undefined;
  const aduAll = ADU_ALL ? sumAllTypes(adu, aduTypes, aduAttached) : undefined;
  const otherTypesDraws = Float64Array.from({ length: draws }, (_, d) => aduTypes.reduce((t, r) => t + r.stateTotalDraws[d]!, 0));
  const allTypesDraws = Float64Array.from(otherTypesDraws, (x, d) => x + adu.stateTotalDraws[d]!);
  const middle = timed("middle", main.middle);
  const parking = timed("parking", main.parking);
  const tod = timed("tod", () => main.tod());
  // Paul (2026-11-30): with the rail stop layer missing, a transit figure that is zero in every draw is not shown (railNoFigure).
  const todNa = (values: Parameters<typeof railNoFigure>[1]) => RAIL_ADDRESS_ONLY || railNoFigure(RAIL_MISSING, values);
  const todNoFigure = todNa(tod.state.total);
  /** Paul (2026-11-30): the transit scenario as published while the rail stop layer is missing: the state, and each county
   *  whose figure is zero in every draw, read RAIL_NOT_AVAILABLE with null figures (no number, no range, no 0). */
  /** The same rule in the yearly block (yearly_outputs): a geography with no transit figure keeps no yearly numbers either. */
  type YSc = { scenarios?: Record<string, { reached?: boolean | null } | null> };
  const todYearly = <Y,>(y: Y): Y => {
    if (!RAIL_MISSING || !y) return y;
    const put = <R extends YSc>(row: R, na: boolean): R => (row?.scenarios && "tod_benchmark" in row.scenarios && na
      ? { ...row, scenarios: { ...row.scenarios, tod_benchmark: { not_available: RAIL_NOT_AVAILABLE } } } : row);
    const o = y as unknown as { state: YSc; counties: (YSc & { geoid: string })[]; districts: unknown; economies: unknown };
    const cNa = new Set(tod.counties.filter((c) => RAIL_ADDRESS_ONLY || railNoFigure(true, c.total)).map((c) => c.geoid));
    const dists = o.districts && typeof o.districts === "object"
      ? Object.fromEntries(Object.entries(o.districts as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v)
        ? (v as YSc[]).map((r) => put(r, todNoFigure || r.scenarios?.tod_benchmark?.reached === false)) : v]))
      : o.districts;
    const ec = o.economies as { conditions?: Record<string, YSc> } | string;
    const econ = typeof ec === "object" && ec?.conditions
      ? { ...ec, conditions: Object.fromEntries(Object.entries(ec.conditions).map(([k, v]) => [k, put(v, todNoFigure)])) } : ec;
    return { ...o, state: put(o.state, todNoFigure), counties: o.counties.map((c) => put(c, cNa.has(c.geoid))), districts: dists, economies: econ } as unknown as Y;
  };
  const todPublish = <T extends Record<string, unknown>>(o: T): T => {
    if (!RAIL_MISSING) return o;
    const counties = (o.counties as { geoid: string; name: string }[]).map((c, i) =>
      RAIL_ADDRESS_ONLY || railNoFigure(true, tod.counties[i]!.total) ? { geoid: c.geoid, name: c.name, five_year_total: null, not_available: RAIL_NOT_AVAILABLE } : c);
    if (!todNoFigure) return { ...o, counties } as T;
    return { ...o, counties, not_available: RAIL_NOT_AVAILABLE, increment_vs_baseline: { by_year: null, five_year_total: null },
      station_area_homes: null, street_running_station_area_homes_excluded: null, market_factor_by_county: [],
      sensitivity: (o.sensitivity as { variant: string }[]).map((x) => ({ variant: x.variant, five_year_total_p50: null })) } as T;
  };
  const fees = timed("fees", main.fees);
  // Minimum-lot-size scenario (E-071): off unless --lot-size names the reference county.
  const lotSize = values["lot-size"] ? timed("lot size", () => runLotSize(values["lot-size"]!)) : undefined;
  // Housing by right on commercial land (E-078, D-111): off unless --commercial-by-right names a variant.
  const commercial = CBR ? timed("commercial land", () => overLawResult(runCommercialLand(CBR), "commercial-by-right")) : undefined;
  // Statewide minimum-lot-size caps (E-079, D-114): off unless --lot-size-cap names a variant.
  const lotCap = LSC ? timed("lot-size cap", () => overLawResult(runLotSizeCapLever(LSC), "lot-size-cap")) : undefined;
  // Permit shot clocks / third-party review (E-080, D-116): off unless --approval-clock names a variant.
  const clock = ACL ? timed("approval clock", () => overLawResult(runApprovalClockLever(ACL), "approval-clock")) : undefined;
  // Single-stair buildings (E-086, D-122): off unless --single-stair names a variant.
  const stair = SST ? timed("single stair", () => runSingleStairLever(SST)) : undefined;
  // A second ADU run with one assumption moved, as a slider would (hazard and context caches warm).
  const sliderParams: Draws = new Map(params);
  sliderParams.set("adu_ramp_years", new Float64Array(draws).fill(get(params, "adu_ramp_years")[0]! + 0.5));
  timed("slider: ADU after moving one assumption", () => scenarios(sliderParams, draws, baseline.countyYearDraws!, SC_ENV).adu());
  const feesLocal = documentedFees ? main.feesLocal() : undefined;
  // E-134 (D-169): with --economy, the three conditions side by side, each with its own baseline and every benchmark's
  // increment (the reform comparison). Parking and fee increments are computed on baseline homes, so they are rerun on
  // each condition's baseline draws. ADU, missing-middle and TOD increments take no baseline input (scenarios() passes
  // baseCY to parking and fees only): under typical and expansion they are the same draws; under downturn they carry the
  // E-043 recession stress path (E-135, D-173), so they are rerun unless the run's own (headline) results already do.
  // D-318: yearly outputs (cli/yearly-outputs.ts), read from the draws below; every unit's years are checked against its
  // five-year draws and published figure (ycheck). Reporting only: no figure elsewhere in the run changes.
  const ycheck = new YearlyCheck();
  const econYearly: Record<string, unknown> = {};
  // D-367: the ledger dump for combined bills (cli/bill-package.ts); reads the results below and changes none of them.
  if (values["ledger-dump"] && !ECON) throw new Error("--ledger-dump needs --economy (the dump holds every economy condition)");
  const LEDGER = values["ledger-dump"] ? new LedgerDump(values["ledger-dump"], { state: stateFips, draws, years, mmMinUnits: v(bench, "middle_min_units"), mmMaxUnits: v(bench, "middle_max_units"), params,
    aduRoomShare: aduRef.roomShare, mmRoomShare: mmRef.roomShare, counties: contexts, ...(REACH_TIERS ? { mmTiers: REACH_TIERS } : {}) }) : undefined;
  const economyOut = ECON ? timed("economy conditions", () => {
    const entry = (c: Economy) => {
      const b = c === ECONOMY ? baseline : withLawLines(runBase(input, draws, params, { economy: c }), LAW_LINES); // D-439: the same law parts under every economy
      const sc = c === ECONOMY ? undefined : scenarios(params, draws, b.countyYearDraws!);
      const stressed = c === "downturn";
      const st = stressed === (ECONOMY === "downturn") ? undefined : scenarios(params, draws, b.countyYearDraws!, stressed ? downturnEnv : undefined);
      const r = { adu: st ? st.adu() : adu, middle: st ? st.middle() : middle, tod: st ? st.tod() : tod, parking: sc ? sc.parking() : parking, fees: sc ? sc.fees() : fees, feesLocal: sc && documentedFees ? sc.feesLocal() : feesLocal };
      const typesC = aduAll && st ? runTypes(stressed ? downturnEnv : undefined, undefined) : aduTypes;
      const attC = aduAttached && st ? runAttached(stressed ? downturnEnv : undefined) : aduAttached;
      const all = aduAll ? (st ? sumAllTypes(r.adu, typesC, attC) : aduAll) : undefined;
      // D-367: the lot inputs and increments of this condition, for combined bills (reading only)
      LEDGER?.economy(c, { baseline: b, middle: r.middle, parking: r.parking, tod: r.tod, ...(all ? { adu: { parts: all.ledgerParts, all, ...(all.attachedLots ? { attached: all.attachedLots.total } : {}) } } : {}),
        ...(c === "typical" && clock ? { clock } : {}) });
      const list = [r.adu, r.middle, r.parking, r.tod, r.fees, ...(r.feesLocal ? [r.feesLocal] : []), ...(all ? [all] : [])];
      // D-318: the same figures by year (the current path, each increment, and the bill line from per-draw sums)
      const bY = stateYears(b.countyYearDraws!, years.length, draws);
      const bA = b.e200; // D-341: with D-336 statewide figures kept freeze-3's ranges; E-200 (D-441) widens the state's own draws
      const bU = ycheck.unit(`economy:${c}:current_law`, `${c} current law`, bY, { five: b.stateTotalDraws, published: roundRange(b.state.total), ...(bA ? { alt: bA.stateYearDraws, altFive: bA.stateTotalDraws } : {}) });
      const wrRange = (x: { stateTotalDraws: Float64Array }) => { const f3 = range(addDraws(b.stateTotalDraws, x.stateTotalDraws));
        return bA ? d336Range(f3, range(addDraws(bA.stateTotalDraws, x.stateTotalDraws))) : f3; };
      econYearly[c] = { current_law: bU, scenarios: Object.fromEntries(list.map((x) => {
        const xY = x.stateYearDraws ?? stateYears(x.countyYearDraws!, years.length, draws);
        const add = ycheck.unit(`economy:${c}:added`, `${c} ${x.scenario}`, xY, { five: x.stateTotalDraws, published: roundRange(x.state.total) });
        const wr = ycheck.unit(`economy:${c}:with_reform`, `${c} ${x.scenario} with reform`, plusYears(bY, xY), { five: addDraws(b.stateTotalDraws, x.stateTotalDraws), published: roundRange(wrRange(x)),
          ...(bA ? { alt: plusYears(bA.stateYearDraws, xY), altFive: addDraws(bA.stateTotalDraws, x.stateTotalDraws) } : {}) });
        return [x.scenario, { added_by_year: add.by_year, added_five_year_from_years: add.five_year_from_years, with_reform_by_year: wr.by_year, with_reform_five_year_from_years: wr.five_year_from_years }];
      })) };
      return {
        condition: c, chosen: c === ECONOMY, label: ECON!.f.conditions[c].label, under: underEconomy(c),
        level_shift_by_county_type: ECON!.f.conditions[c].shift_by_type,
        baseline_five_year: roundRange(b.state.total),
        // Paul (2026-11-30): a transit figure with no rail stop data and no station area is null, never 0, and no total counts it.
        increments_five_year: Object.fromEntries(list.map((x) => [x.scenario, x.scenario === "tod_benchmark" && todNa(x.state.total) ? null : roundRange(x.state.total)])),
        with_reform_five_year: Object.fromEntries(list.map((x) => [x.scenario, x.scenario === "tod_benchmark" && todNa(x.state.total) ? null : roundRange(wrRange(x))])),
        ...(stressed ? { stress_path: { label: DOWNTURN_STRESS_LABEL, experiment: "E-135", decision: "D-173", applies_to: [...STRESS_APPLIES_TO, ...(aduAll ? ["adu_all_types"] : [])] } } : {}),
      };
    };
    return {
      experiment: ECON.f.experiment, decision: ECON.f.decision, chosen: ECONOMY, framing: ECON.f.framing,
      cycle_bias_disclosure: "The baseline ran high in the 2005 to 2009 bust and low in the 2010s expansion.",
      transformation: ECON.f.transformation, increments: ECON.f.increments,
      increment_reads_baseline: { adu_benchmark: false, missing_middle_benchmark: false, parking_benchmark: true, tod_benchmark: false, fee_benchmark: true, ...(feesLocal ? { fee_companion_documented_fees: true } : {}), ...(aduAll ? { adu_all_types: false } : {}) },
      downturn_stress_path: {
        label: DOWNTURN_STRESS_LABEL, experiment: "E-135", decision: "D-173", source: "pipeline/stress_tests.py STRESSES[\"recession\"] (E-043)",
        applies_to: [...STRESS_APPLIES_TO, ...(aduAll ? ["adu_all_types"] : [])],
        settings: { treasury_10y_shift_pp: DOWNTURN_STRESS.treasuryShiftPp, risk_premium_small_builder_change: DOWNTURN_STRESS.riskPremiumUp, construction_rate_spread_change: DOWNTURN_STRESS.constructionSpreadUp,
          cost_to_value_drift_pct: DOWNTURN_STRESS.costToValueDriftPct, job_growth_change_per_year: DOWNTURN_STRESS.jobs, labour_force_growth_change_per_year: DOWNTURN_STRESS.lf },
        how: "The two credit settings: each draw shifted by the stress's change from today (the stress test pins them at central + 0.02; the shift keeps the run's draw uncertainty); the California ADU calibration keeps the unstressed draws (E-047). Rates: the scenario pro formas' 10-year Treasury moves by the shift. Demand: each county's absorption is recomputed with the job and labour-force changes added (the --demand-shock path); the run's demand block reports the unstressed absorption (used by parking and fees).",
        not_applied: "The baseline (it already carries the historical downturn; the stress's rate, channel and credit-shock multipliers would count the cycle twice, D-169), so the E-043 credit shock (net 60% of banks tightening in each of the first two years), which enters only the baseline channel, has no effect; parking and fee increments (computed on the downturn baseline's homes, with unstressed demand absorption); and the opt-in lever increments that read the baseline: the lot-size cap (its subdivision channel scales baseline homes), single stair, manufactured parity and modular variants, and the approval clocks on new 1-unit homes (wy_hb2, az_sb1353, ks_sb418, ga_sb447); the SB 1346 clock on ADU pro formas (pa_sb1346) was registered for the stress but not adopted, because its increment rose under it (E-135 amendment 1, check A4). Minimum lot size cannot run with --economy (it needs --refit).",
        levers_applies_to: [...LEVER_STRESS_APPLIES_TO],
        expansion: "Expansion has no stress path: E-043 is a recession path with no expansion counterpart (the job-boom stress, +5%/yr jobs, is an extreme test, not a paired expansion path), so expansion's ADU, missing-middle and TOD increments equal typical's.",
      },
      limits: "County ranges under expansion and downturn were checked leave-one-state-out on the back-test (validation/experiments/e134/check.json); statewide ranges were not, and are likely too narrow, because a phase's miss is shared by a state's counties in a start year while county range positions are drawn partly independently. Levers, sensitivity and long-range results elsewhere in this file are under the chosen condition only; under downturn the opt-in levers that do not read the baseline take the stress path (each such block carries stress_path), and those that read it do not.",
      source: { file: ECON_FILE, rows_file_sha256: ECON.f.source_rows.rows_file_sha256, checked_against: ECON.f.source_rows.file_checked_against },
      conditions: Object.fromEntries(ECONOMIES.map((c) => [c, entry(c)])),
    };
  }) : undefined;
  // W6 rent-and-price block (E-081, D-117): reads the scenario results above and feeds nothing back. A bad parameter
  // file or a scenario without county draws stops the run on purpose (fail loudly, never report a silent gap). Its elasticity
  // draws use their own seeded streams (drawParameters: seed XOR hash of each id), so no other draw changes.
  const rentPriceOut = asOf ? { status: "not run as of a past date (reporting block; rents, values and elasticities are today's)" } : await (async () => {
    const rpFile = parseYaml(readFileSync(RP_PARAMS, "utf8")) as AssumptionFile & { scenario_evidence: Record<string, ScenarioEvidence>; lever_evidence?: Record<string, LeverEvidence> };
    const leversInRun = leversInRunOf({ min_lot_size_scenario: values["lot-size"], commercial_by_right_scenario: CBR, lot_size_cap_scenario: LSC,
      approval_clock_scenario: ACL, single_stair_scenario: SST, manufactured_housing_scenario: MHL, office_conversion_scenario: OCV });
    const rpErrors = validateAssumptions(rpFile, RP_PARAMS);
    if (rpErrors.length) throw new Error(rpErrors.join("\n"));
    const rpIds = ["rp_rent_elasticity_per_stock", "rp_price_elasticity_per_stock"];
    const rpDraws = drawParameters([rpFile], rpIds, draws, seed);
    const pr = (id: string) => rpFile.parameters.find((q) => q.id === id)!;
    const area = (geoid: string, name: string) => {
      const a = acs.get(geoid);
      return { geoid, name, housingUnits: a?.housing_units ?? 0, medianGrossRent: a?.median_gross_rent_usd ?? 0, medianValue: a?.median_value_usd ?? 0 };
    };
    const results = [adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : [])];
    const scenariosRp = runRentPrice({
      scenarios: results.map((r) => {
        if (!r.countyTotalDraws) throw new Error(`${r.scenario}: no county draws for the rent-and-price block`);
        return { scenario: r.scenario, counties: r.counties, countyTotalDraws: r.countyTotalDraws, stateTotalDraws: r.stateTotalDraws };
      }),
      counties: new Map(contexts.map((c) => [c.geoid, area(c.geoid, c.name)])),
      state: area(stateFips, "state"),
      rent: { id: rpIds[0]!, distribution: pr(rpIds[0]!).distribution, draws: get(rpDraws, rpIds[0]!) },
      price: { id: rpIds[1]!, distribution: pr(rpIds[1]!).distribution, draws: get(rpDraws, rpIds[1]!) },
      rentValue: pr(rpIds[0]!).value, priceValue: pr(rpIds[1]!).value, zeroSpanLimit: pr("rp_zero_span_limit").value,
      evidence: rpFile.scenario_evidence ?? {},
    });
    // Context only (never enters an estimate): HUD FMR two-bedroom rents and the FHFA HPI five-year change.
    const fmr = existsSync(FMR_CROSSCHECK) ? JSON.parse(readFileSync(FMR_CROSSCHECK, "utf8")) as { fiscal_year: string; accessed: string; counties: Record<string, { fmr_area_name: string | null; fmr_2br_usd: number | null }> } : undefined;
    const hpiRows = existsSync(`${DATA}/hpi_county_annual.parquet`) ? await read<{ geoid: string; year: number; hpi: number | null }>("hpi_county_annual", ["geoid", "year", "hpi"]) : [];
    const hpi = new Map<string, Map<number, number>>();
    for (const r of hpiRows) if (r.hpi != null && r.geoid?.startsWith(stateFips)) (hpi.get(r.geoid) ?? hpi.set(r.geoid, new Map()).get(r.geoid)!).set(Number(r.year), Number(r.hpi));
    const hpiLast = Math.max(...[...hpi.values()].flatMap((m) => [...m.keys()]), -Infinity);
    const hpiChange = (geoid: string) => { const m = hpi.get(geoid); const a = m?.get(hpiLast - 5), b = m?.get(hpiLast); return a && b ? Number((100 * (b / a - 1)).toFixed(1)) : null; };
    const rpDist = (id: string) => { const d = pr(id).distribution as { min?: number; mode?: number; max?: number }; const r = range(get(rpDraws, id)); return { min: d.min, mode: d.mode, max: d.max, draws: { p10: Number(r.p10.toFixed(3)), p50: Number(r.p50.toFixed(3)), p90: Number(r.p90.toFixed(3)) }, source: pr(id).source.trim() }; };
    return {
      label: RENT_PRICE_LABEL,
      experiment: "E-081", decision: "D-117", parameters_file: RP_PARAMS, parameters_version: rpFile.version,
      method: "Per scenario and draw: change (%) = elasticity × 100 × five-year added homes (the scenario's increment over the baseline, net of substitution) ÷ existing homes (ACS 5-year total housing units); dollars apply that change to the ACS median gross rent (per month) and median value. County and state only: effects are diffuse, because chains of moves spread them beyond where homes are built, so no district or neighbourhood figure is given. Added homes are permits counted as if built and occupied: a long-run level change, not a path within 2027–2031. Elasticities are drawn independently of added homes and of each other (rent and value), from literature ranges (K12, docs/EVIDENCE-BASE.md); read the rent and value ranges separately, not draw by draw. The rent range's mode is −0.10 but its draws centre on about −0.16 (median). Existing homes include seasonal and vacant homes and are not grown to 2027–2031.",
      not_a_measured_effect: "Glassbox measures homes permitted, not rents or prices. These figures apply published elasticities to the model's added homes; no rent or price outcome was observed or fitted.",
      elasticities: { rent_per_1pct_stock: rpDist(rpIds[0]!), value_per_1pct_stock: rpDist(rpIds[1]!) },
      counter_evidence: "Molloy, Nathanson and Paciorek (2020) find supply constraints move prices much more than rents; Louie, Mondragon and Wieland (2025) find price growth after income growth does not differ with supply elasticity. Both are why each range reaches 0.",
      scenarios: scenariosRp,
      // D-222 (W6): each optional lever in this run, "not estimated" with its reason (assumptions/reporting/rent_price.yaml).
      ...(leversInRun.length ? { optional_scenarios: leverRentPrice(leversInRun, rpFile.lever_evidence) } : {}),
      context: {
        note: "Context only; neither series enters an estimate.",
        rent_cross_check: fmr ? {
          source: `HUD Fair Market Rents, ${fmr.fiscal_year}, two-bedroom, FMR area at each county's internal point (${FMR_CROSSCHECK}, accessed ${fmr.accessed})`,
          reading: "FMRs are the 40th percentile of gross rents paid by recent movers; ACS median gross rent covers all renters and unit sizes, so a ratio below 1 is expected; the ACS rents are also 2020–2024 dollars against FY2026 FMRs, so rent growth since then lowers the ratio too. The 0.6–1.4 flag band is a Glassbox rule.",
          counties: contexts.map((c) => {
            const f = fmr.counties[c.geoid]; const rent = acs.get(c.geoid)?.median_gross_rent_usd ?? null;
            const ratio = f?.fmr_2br_usd && rent ? Number((rent / f.fmr_2br_usd).toFixed(2)) : null;
            return { geoid: c.geoid, name: c.name, acs_median_gross_rent_usd: rent, hud_fmr_2br_usd: f?.fmr_2br_usd ?? null, fmr_area: f?.fmr_area_name ?? null, acs_to_fmr_ratio: ratio, flagged: ratio == null ? null : ratio < 0.6 || ratio > 1.4 };
          }),
        } : { status: `not available: ${FMR_CROSSCHECK} covers the demo states only (uv run python -m pipeline.hud_fmr_crosscheck --states <fips>)` },
        price_trend: hpi.size ? {
          source: `FHFA all-transactions house price index, county, ${hpiLast - 5}–${hpiLast} change (%)`,
          reading: "Recent price trend, for scale against the indirect effects above.",
          counties: contexts.map((c) => ({ geoid: c.geoid, name: c.name, five_year_change_pct: hpiChange(c.geoid) })),
        } : { status: "not available: FHFA HPI table missing" },
      },
    };
  })();
  // City-level run (D-072): the place's own permit history sets its baseline (same settings, the state's persistence,
  // its county's range type); lot-based scenarios take the county's draws × the place's share of the county's
  // single-family detached homes (ACS, same vintage). Paired draws, so baseline + increment is summed draw by draw.
  // Scoring years (D-072): totals over a sub-window of the forecast years, draw by draw (paired).
  let scoreYearsOut: Record<string, unknown> | undefined;
  if (values["score-years"]) {
    const [s0, s1] = values["score-years"].split("-").map(Number);
    const idx = years.map((y, h) => [y, h] as const).filter(([y]) => y >= s0! && y <= s1!).map(([, h]) => h);
    if (!(s0! <= s1!) || idx.length !== s1! - s0! + 1) throw new Error(`--score-years ${values["score-years"]}: must lie within the forecast years ${years[0]}–${years.at(-1)}`);
    const sum = (perYear: Float64Array[]) => { const t = new Float64Array(draws); for (const h of idx) for (let d = 0; d < draws; d++) t[d]! += perYear[h]![d]!; return t; };
    const baseYear = years.map((_, h) => { const t = new Float64Array(draws); for (const c of baseline.countyYearDraws!) for (let d = 0; d < draws; d++) t[d]! += c[h]![d]!; return t; });
    const inc = (r: ScenarioResult) => roundQ(sum(r.stateYearDraws!));
    scoreYearsOut = {
      years: [s0, s1],
      note: `State totals over the scoring years, summed draw by draw. Scenario figures are increments over the baseline, net of substitution. adu_permits_gross: every ADU the benchmark adds, before substitution and after demand absorption${aduLawInForce(stateFips) ? " (excluding ADUs the state's current law produces alone, so not comparable with total ADU permit counts)" : ", comparable with ADU permit counts"}; adu_permits_gross_before_absorption: the same before demand absorption (report only). The baseline's range is calibrated to five-year errors, not to totals over these years.`,
      baseline: roundQ(sum(baseYear)),
      scenarios: {
        adu_benchmark: { increment_net: inc(adu), adu_permits_gross: roundQ(sum(adu.grossStateYearDraws)), adu_permits_gross_before_absorption: roundQ(sum(adu.grossBeforeAbsorptionStateYearDraws)),
          // D-101: towns as weighted shares of their counties' gross, summed draw by draw (only with --score-weights).
          ...(adu.grossWeightedYearDraws ? { adu_permits_gross_weighted: { ...roundQ(sum(adu.grossWeightedYearDraws)), weights: Object.fromEntries(SCORE_WEIGHTS!) } } : {}) },
        // All-type comparator (D-076, E-054): the detached benchmark plus the other-types variant, gross, summed draw by
        // draw; only when the variant runs (as of a past date, only if the case's overlay sets the type shares).
        ...(aduTypes.length ? { adu_all_types: { increment_net: roundQ(sum(years.map((_, h) => Float64Array.from({ length: draws }, (_, d) => adu.stateYearDraws![h]![d]! + aduTypes.reduce((t, r) => t + r.stateYearDraws![h]![d]!, 0))))),
          adu_permits_gross: roundQ(sum(years.map((_, h) => Float64Array.from({ length: draws }, (_, d) => adu.grossStateYearDraws[h]![d]! + aduTypes.reduce((t, r) => t + r.grossStateYearDraws[h]![d]!, 0))))) } } : {}),
        missing_middle_benchmark: { increment_net: inc(middle) }, parking_benchmark: { increment_net: inc(parking) },
        tod_benchmark: { increment_net: inc(tod) }, fee_benchmark: { increment_net: inc(fees) },
      },
    };
  }
  let placeOut: Record<string, unknown> | undefined;
  if (values.place) {
    const pg = values.place, cg = values["place-county"]!;
    const ci = contexts.findIndex((c) => c.geoid === cg);
    if (ci < 0) throw new Error(`--place-county ${cg}: not a county of state ${stateFips} with a full permit record`);
    const prows = (await read<PermitRow & { place_name: string }>("permits_place_annual", ["geoid", "place_name", "year", "units_total", "units_1", "units_2", "units_34"])).filter((r) => r.geoid === pg);
    if (prows.length === 0) throw new Error(`--place ${pg}: no rows in ${DATA}/permits_place_annual.parquet`);
    const pin = alignCounties(prows.map((r) => ({ geoid: pg, name: r.place_name, year: Number(r.year), units: num(r.units_total) })), fit0);
    if (pin.input.counties.length === 0) throw new Error(`--place ${pg}: permit history has missing years ${pin.excluded[0]?.missingYears.join(", ")}`);
    if (pin.input.years[pin.input.years.length - 1] !== lastYear) throw new Error(`--place ${pg}: place history ends ${pin.input.years.at(-1)}, county data ${lastYear}`);
    const pb = runBase(pin.input, draws, params, { place: true });
    const pa = acs.get(pg), ca = acs.get(cg);
    if (!pa?.units_1_detached || !ca?.units_1_detached) throw new Error(`--place ${pg}: ACS single-family detached homes missing for the place or county`);
    const share = Math.min(1, pa.units_1_detached / ca.units_1_detached);
    const lotBased = (r: ScenarioResult) => {
      const inc = Float64Array.from(r.countyTotalDraws![ci]!, (x) => x * share);
      const withReform = Float64Array.from(inc, (x, d) => x + pb.stateTotalDraws[d]!);
      return { increment_vs_baseline_five_year: roundQ(inc), with_reform_five_year_total: roundQ(withReform) };
    };
    // 2–4 unit buildings (--place-structure 2-4): the place's own 2–4 unit series as baseline; missing middle's gross
    // new-building units × the share; parking's uplift ratio in the county applied to the place's 2–4 unit baseline.
    let structureOut: Record<string, unknown> | undefined;
    if (values["place-structure"] === "1") {
      // 1-unit buildings (--place-structure 1, E-071): the place's own 1-unit series as baseline (BPS units_1: detached
      // homes and townhouses on their own lots); the lot-size scenario's gross new homes (net of substitution) × the share.
      const sin = alignCounties(prows.map((r) => ({ geoid: pg, name: r.place_name, year: Number(r.year), units: num(r.units_1) })), fit0);
      if (sin.input.counties.length === 0) throw new Error(`--place ${pg}: 1-unit series has missing years`);
      const p1Path = REFIT ? `${REFIT}/place_1_range_errors.json` : undefined;
      const p1 = p1Path && existsSync(p1Path) ? Float64Array.from((JSON.parse(readFileSync(p1Path, "utf8")) as { by_type: { place_1: { errors: number[] } } }).by_type.place_1.errors) : undefined;
      if (asOf && !p1) throw new Error(`--place-structure 1 as of a past date needs ${p1Path} (python -m pipeline.retrocast refit <case>)`);
      const sb = runBase(sin.input, draws, params, p1 ? { rangeErrors: () => p1, place: true } : { place: true });
      const lsGross = Float64Array.from(lotSize!.grossNetOfSubstitutionCountyTotalDraws[ci]!, (x) => x * share);
      const lsGrossAll = Float64Array.from(lotSize!.grossCountyTotalDraws[ci]!, (x) => x * share);
      const withReform = Float64Array.from({ length: draws }, (_, d) => sb.stateTotalDraws[d]! + lsGross[d]!);
      structureOut = {
        structure: "units in 1-unit buildings (BPS units_1: detached homes and attached homes on their own lots)",
        baseline_range_basis: p1 ? "back-test errors of other cities' 1-unit series (refit)" : "county-type errors (no city back-test in this run)",
        note: "BPS counts new buildings only; a small-lot home (detached, or a townhouse separated by a ground-to-roof wall) is a 1-unit building. The house each split lot replaces is a demolition, not netted from permits.",
        baseline_five_year_total: withQuantiles(roundRange(sb.state.total), sb.stateTotalDraws),
        min_lot_size_gross_homes_added: { ...roundQ(lsGross), note: "homes in the new small-lot buildings, less those built anyway (already in the baseline); this enters the with-reform total" },
        min_lot_size_gross_homes_all: roundQ(lsGrossAll),
        components_in_with_reform: ["lot_size"],
        with_reform_five_year_total: roundQ(withReform),
      };
    } else if (values["place-structure"]) {
      const sin = alignCounties(prows.map((r) => ({ geoid: pg, name: r.place_name, year: Number(r.year), units: (num(r.units_2) ?? 0) + (num(r.units_34) ?? 0) })), fit0);
      // Range width from other cities' 2–4 unit back-tests when the refit has them (place_2_4_range_errors.json).
      const p24Path = REFIT ? `${REFIT}/place_2_4_range_errors.json` : undefined;
      const p24 = p24Path && existsSync(p24Path) ? Float64Array.from((JSON.parse(readFileSync(p24Path, "utf8")) as { by_type: { place_2_4: { errors: number[] } } }).by_type.place_2_4.errors) : undefined;
      if (asOf && !p24) throw new Error(`--place-structure as of a past date needs ${p24Path} (python -m pipeline.retrocast refit <case>)`);
      const sb = runBase(sin.input, draws, params, p24 ? { rangeErrors: () => p24, place: true } : { place: true });
      const countyBase = Float64Array.from({ length: draws }, (_, d) => baseline.countyYearDraws![ci]!.reduce((t, y) => t + y[d]!, 0));
      const share2 = contexts[ci]!.shareMultiUnit;
      // Units in the new buildings, less the projects that would have happened anyway (already in the fitted baseline).
      const mmGross = Float64Array.from(middle.grossNetOfSubstitutionCountyTotalDraws[ci]!, (x) => x * share);
      const mmGrossAll = Float64Array.from(middle.grossCountyTotalDraws[ci]!, (x) => x * share);
      const parkingPlace = Float64Array.from({ length: draws }, (_, d) => {
        const denom = countyBase[d]! * share2;
        return denom > 0 ? sb.stateTotalDraws[d]! * (parking.countyTotalDraws![ci]![d]! / denom) : 0;
      });
      const comps = new Set(values["place-components"]!.split(","));
      if ([...comps].some((x) => x !== "missing_middle" && x !== "parking")) throw new Error(`--place-components ${values["place-components"]}: missing_middle and/or parking`);
      const withReform = Float64Array.from({ length: draws }, (_, d) => sb.stateTotalDraws[d]! + (comps.has("missing_middle") ? mmGross[d]! : 0) + (comps.has("parking") ? parkingPlace[d]! : 0));
      // Scoring years for a city (D-102): the same three parts summed over a sub-window of the forecast, draw by draw.
      // Missing middle per year = the county's net increment that year × u ÷ (u − 1) (the draw's ratio of gross net of
      // substitution to net increment, constant over years) × the share; parking = the county's uplift ratio over the
      // sub-window applied to the place's 2–4 unit baseline over it. Labelled directional: the ranges are calibrated
      // to five-year totals.
      let placeScoreYears: Record<string, unknown> | undefined;
      if (values["score-years"]) {
        const [s0, s1] = values["score-years"].split("-").map(Number);
        const idx = years.map((y, h) => [y, h] as const).filter(([y]) => y >= s0! && y <= s1!).map(([, h]) => h);
        const placeYear = sb.countyYearDraws?.[0], mmYear = middle.countyYearDraws?.[ci], pkYear = parking.countyYearDraws?.[ci], cbYear = baseline.countyYearDraws![ci]!;
        if (!placeYear || !mmYear || !pkYear) throw new Error("--score-years with --place-structure: per-year draws missing");
        const over = (f: (h: number, d: number) => number) => Float64Array.from({ length: draws }, (_, d) => idx.reduce((t, h) => t + f(h, d), 0));
        const sbS = over((h, d) => placeYear[h]![d]!);
        const mmNet = middle.countyTotalDraws![ci]!, mmNetSub = middle.grossNetOfSubstitutionCountyTotalDraws[ci]!;
        // gross net of substitution = net × u ÷ (u − 1) per draw (0 when net is 0), and yearly net increments are
        // non-negative, so the yearly split is exact: over the whole horizon it is the five-year figure.
        const mmS = over((h, d) => (mmNet[d]! !== 0 ? mmYear[h]![d]! * (mmNetSub[d]! / mmNet[d]!) : 0) * share);
        const cbS = over((h, d) => cbYear[h]![d]!), pkS = over((h, d) => pkYear[h]![d]!);
        const pkPlace = Float64Array.from({ length: draws }, (_, d) => { const denom = cbS[d]! * share2; return denom > 0 ? sbS[d]! * (pkS[d]! / denom) : 0; });
        const wrS = Float64Array.from({ length: draws }, (_, d) => sbS[d]! + (comps.has("missing_middle") ? mmS[d]! : 0) + (comps.has("parking") ? pkPlace[d]! : 0));
        placeScoreYears = {
          years: [s0, s1], label: "directional",
          note: `City totals over ${s0}–${s1}, summed draw by draw: a sub-window of the five-year forecast. The ranges are calibrated to five-year totals (back-test errors), not to totals over these years, so a score on them shows direction and rough size only (D-102).`,
          baseline: roundQ(sbS), missing_middle_gross_units_added: roundQ(mmS), parking_uplift_units: roundQ(pkPlace),
          with_reform_total: roundQ(wrS),
        };
      }
      // D-288 (Phase B) diagnostic: the same package on the shared-lot rules. Parking acts on baseline homes and middle
      // housing on lots, so no lot is counted twice; the rule that changes is J5: middle projects in the package price
      // market parking. Reported beside the record's figures, never in place of them.
      let sharedDiag: Record<string, unknown> | undefined;
      if (values["shared-lots-diagnostic"] && comps.has("missing_middle") && comps.has("parking")) {
        const mk = MARKET_PARKING ? middle : main.middle({ marketParking: true });
        const mkGross = Float64Array.from(mk.grossNetOfSubstitutionCountyTotalDraws[ci]!, (x) => x * share);
        const wr = Float64Array.from({ length: draws }, (_, d) => sb.stateTotalDraws[d]! + mkGross[d]! + parkingPlace[d]!);
        sharedDiag = { label: "diagnostic (D-288, Phase B): not the registered record, not scored", rule: "P2.1 shared-lot rules, J5: middle housing in a package with the parking repeal prices market parking; lots counted once (parking acts on baseline homes, middle housing on lots)",
          missing_middle_gross_units_added: roundQ(mkGross), parking_uplift_units: roundQ(parkingPlace), with_reform_five_year_total: roundQ(wr) };
      }
      structureOut = {
        ...(sharedDiag ? { shared_lots_diagnostic: sharedDiag } : {}),
        ...(placeScoreYears ? { score_years: placeScoreYears } : {}),
        structure: "units in 2–4 unit buildings (BPS units_2 + units_34)",
        baseline_range_basis: p24 ? "back-test errors of other cities' 2–4 unit series (refit)" : "county-type errors (no city back-test in this run)",
        note: "BPS counts units in new buildings only: units created inside or added onto existing structures are excluded (Census BPS definitions), and the missing-middle benchmark models new buildings too.",
        baseline_five_year_total: withQuantiles(roundRange(sb.state.total), sb.stateTotalDraws),
        missing_middle_gross_units_added: { ...roundQ(mmGross), note: "units in the new buildings, less those built anyway (already in the baseline); this enters the with-reform total" },
        missing_middle_gross_units_all: roundQ(mmGrossAll),
        known_limits: "missing middle prices its projects with today's required parking (understates the bundle with the 2021 parking change); fees use the benchmark's Pennsylvania-based figures",
        parking_uplift_units: roundQ(parkingPlace),
        components_in_with_reform: [...comps],
        with_reform_five_year_total: roundQ(withReform),
      };
    }
    placeOut = {
      ...(structureOut ? { [values["place-structure"] === "1" ? "structure_1" : "structure_2_4"]: structureOut } : {}),
      geoid: pg, name: prows[0]!.place_name, county: cg,
      ...(PLACE_OTHER_COUNTIES.length ? { counties: { primary: cg, other: PLACE_OTHER_COUNTIES, primary_county_home_share: PLACE_PRIMARY_SHARE,
        note: "The city spans counties (case file: place.primary_county, D-102). Only the primary county's increment is scaled, by the whole city's share of that county's single-family detached homes, so the city's homes in the other counties take the primary county's per-home increment; the baseline is the whole city's own permit series." } } : {}),
      method: (PLACE_OTHER_COUNTIES.length ? `Assumes the place's homes follow its primary county ${cg} (${(PLACE_PRIMARY_SHARE! * 100).toFixed(1)}% of the city's homes; other counties ${PLACE_OTHER_COUNTIES.join(", ")}, case file: place.primary_county).` : "Assumes the place lies in one county (case file: place.single_county).") + " City baseline from the place's own BPS permit history (same fit window, start level, damping and shock cap as counties; the state's persistence; range width of its county's type). Lot-based scenarios (ADU, missing middle) = the county's increment × the place's share of the county's single-family detached homes (ACS). Transit, parking and fee scenarios are not split to places.",
      share_of_county_sf_detached: Number(share.toFixed(4)),
      history_years: [pin.input.years[0], lastYear],
      baseline: { recent_annual_mean: Math.round(pb.state.recentAnnualMean), by_year: pb.state.byYear.map(roundRange), five_year_total: withQuantiles(roundRange(pb.state.total), pb.stateTotalDraws) },
      scenarios: { adu_benchmark: lotBased(adu), missing_middle_benchmark: lotBased(middle), ...(lotSize ? { min_lot_size: lotBased(lotSize) } : {}) },
    };
  }
  mark("scenarios (main draws)");
  // σ is the decisive assumption for cost-change scenarios (D-051, D-057): rerun with it pinned.
  const pinned = (id: string, value: number): Draws => new Map([...params].map(([k, a]) => [k, k === id ? new Float64Array(a.length).fill(value) : a]));
  const sigmaPins = [0.29, 0.57, 1.2]; // E-072: the low pin follows the range's lower end
  const sigmaSensitivity = (name: "fees" | "parking") => ({
    assumption: "yield_dispersion (σ): how much project returns vary within a county",
    why_decisive: "fee and parking cuts work only through cost; σ sets how many more projects pencil per 1% of cost removed",
    five_year_total_p50_at: Object.fromEntries(sigmaPins.map((v) => [`sigma_${v}`, Math.round(scenarios(pinned("yield_dispersion", v), draws, baseline.countyYearDraws!, SC_ENV)[name]().state.total.p50)])),
  });
  const feeSigma = sigmaSensitivity("fees");
  // Outside California the ADU result hinges on the transfer factor (D-051): rerun with it pinned.
  const transferPins = [0.3, 0.65, 1.0];
  // E-100: pinning the flat factor (the pooled prior) at v sets each type's factor to exp(mean + (sd ÷ σ0)(ln v − μ0)).
  const transferPost = transferPosterior(params);
  const aduTransfer = stateFips === REFERENCE_FIPS ? undefined : {
    assumption: "adu_transfer_factor_outside_ca: the prior of ADU uptake here relative to California's per-type levels; since E-100 each state's factor by county type is partially pooled from it and the out-of-state evidence",
    why_decisive: "California's uptake reflects its strong ADU laws and market; tested elsewhere it ran 0.28–1.14 of California's by county type (Oregon, New Hampshire)",
    pins_note: "factor_v pins the prior's draw at v; each type's pooled factor then moves by (its sd ÷ the prior's sd) on the log scale (E-100)",
    transfer_by_type: Object.fromEntries(Object.entries(transferPost ?? {}).map(([t, q]) => [t, {
      factor_geometric_centre: Number(Math.exp(q.mean).toFixed(3)),
      factor_80pct_normal_approx: [Number(Math.exp(q.mean - 1.2816 * q.sd).toFixed(3)), Number(Math.exp(q.mean + 1.2816 * q.sd).toFixed(3))],
      weight_on_own_evidence: Number(q.weight.toFixed(3)), source: q.source }])),
    prior_geometric_centre: Number(Math.exp(transferPrior.mean).toFixed(3)),
    evidence_cells_used: transferCells.map((c) => `${c.state} ${c.type}: ${c.places} places, ${c.observed} observed / ${c.estimated} estimated`),
    five_year_total_p50_at: Object.fromEntries(transferPins.map((v) => [`factor_${v}`, Math.round(scenarios(pinned("adu_transfer_factor_outside_ca", v), draws, baseline.countyYearDraws!, SC_ENV).adu().state.total.p50)])),
  };
  const parkingSigma = sigmaSensitivity("parking");
  mark("decisive-assumption reruns (σ, transfer factor)");
  // Show the math for hazards (D-055): central-value lines per county, plus the ranges the main draws used.
  applyHazards(params, draws);
  const central: Draws = new Map(ids.map((id) => [id, Float64Array.of(param(files.find((f) => f.parameters.some((q) => q.id === id))!, id).value)]));
  const hazardMath = contexts.map((c) => {
    const h = hazardProfiles.get(c.geoid) ?? unknownProfile(c.geoid);
    const unknown = (["wind", "aShare", "seismic", "snow", "climateZone", "wildfire", "premiumIndex"] as const).filter((k) => h[k] == null);
    const proto = (k: HazardPrototype, units = 1) => {
      const a = hazardAddOns(h, k, central, 0, true);
      const ins = extraInsurancePerHome(h, k, central, 0, units);
      return {
        lines: a.lines.map((l) => `${l.hazard} (${l.tier}): +${(100 * l.addOn).toFixed(1)}% of hard cost`),
        add_on_central: Number(a.total.toFixed(4)),
        cost_multiplier: roundTo3(range(c.hazard!.costMultiplier[k])),
        extra_insurance_per_home_year: { central: Math.round(ins.total), base_premium_difference: Math.round(ins.base), flood: Math.round(ins.flood), range: roundRange(range(c.hazard!.insurancePerHome[k])) },
      };
    };
    return {
      geoid: c.geoid, name: c.name,
      hazards: { wind: h.wind, flood_a_share_of_mapped_land: h.aShare, flood_v_share: h.vShare, ...(h.floodMapCoverage !== undefined ? { flood_map_coverage_of_land: h.floodMapCoverage } : {}), seismic: h.seismic, snow: h.snow, iecc_climate_zone: h.climateZone, wildfire: h.wildfire, wildfire_exposed_share: h.wildfireExposedShare, homeowners_premium_index: h.premiumIndex == null ? null : Number(h.premiumIndex.toFixed(3)) },
      unknown,
      notes: h.notes,
      adu: proto("adu"), middle: proto("middle", 4), midrise: proto("midrise"),
    };
  });
  mark("hazard show-the-math");
  // Value gap, binding constraint and rehab lens (D-061), on the main draws (hazards applied above).
  const acs2021 = new Map((await read<{ geoid: string; vacant_other: number | null }>("acs5_housing_2021", ["geoid", "vacant_other"])).map((r) => [r.geoid, r.vacant_other ?? 0]));
  const hoRows = await read<{ geoid: string; premium_per_policy_2022: number | null; owner_homes_weight: number | null }>("homeowners_insurance_county", ["geoid", "premium_per_policy_2022", "owner_homes_weight"]);
  const homeowners = new Map(hoRows.map((r) => [r.geoid, r.premium_per_policy_2022]));
  // E-136: a county Treasury lacks takes its state's owner-weighted mean (D-136), then the national mean; the 2022
  // premiums are brought to 2024 with the state's sourced trend (none as of a past date).
  const statePremium = statePremiums(hoRows.map((r) => ({ geoid: r.geoid, premium: r.premium_per_policy_2022, weight: r.owner_homes_weight })));
  const nationalPremium = homeowners.get("00000");
  if (nationalPremium == null) throw new Error(`${DATA}/homeowners_insurance_county.parquet has no national row (00000) — run \`make data\``);
  const insGrowth = insTrend ? trendDraws(stateTrend(insTrend, stateFips), get(params, "ins_trend_z")) : new Float64Array(draws).fill(1);
  const feesNow = countyFees(params);
  const valueGaps = contexts.map((c, i) => {
    const a = acs.get(c.geoid);
    const v1 = valuation(byCounty.get(c.geoid) ?? [], lastYear, "1");
    const premium = homeowners.get(c.geoid) ?? statePremium.get(stateFips) ?? nationalPremium;
    const county: ValueGapCounty = {
      hardCostPerHome: Number.isFinite(v1) && v1 > 0 ? v1 : stateValuation1,
      hazardMultiplier: c.hazard?.costMultiplier.own,
      feesPerHome: feesNow[i]!,
      medianValue: a?.median_value_usd ?? 0,
      newHomeValue: a?.median_value_built_2020_later_usd ?? 0,
      medianHouseholdIncome: a?.median_household_income_usd ?? 0,
      incomeP60: a?.household_income_p60_usd ?? 0,
      incomeP80: a?.household_income_p80_usd ?? 0,
      propertyTaxRate: taxRateOf(c.geoid),
      homeownersInsurance: Float64Array.from(insGrowth, (g) => premium * g),
      vacantOther: a?.vacant_other ?? 0,
      vacantOtherEarlier: acs2021.get(c.geoid) ?? a?.vacant_other ?? 0,
      yearsBetweenVintages: 3, // 2017–2021 vs 2020–2024 ACS (midpoints 2019 → 2022)
      pre1940: a?.built_1939_earlier && a.year_built_total ? a.built_1939_earlier / a.year_built_total : 0,
      absorption: c.absorptionDraws,
      sfOnlyShare: c.sfOnlyShareDraws,
      seasonalShare: a?.vacant_seasonal && a.housing_units ? a.vacant_seasonal / a.housing_units : 0,
    };
    const r = valueGap(county, params, treasuryForProjects, draws);
    return { c, r, constraint: bindingConstraint(r, county, params), insurance: county.homeownersInsurance };
  });
  // Net homes (D-061): new homes permitted + long-term vacant homes returned to use − homes newly going long-term vacant.
  const rehabStateDraws = new Float64Array(draws);
  for (const { r } of valueGaps) for (let d = 0; d < draws; d++) rehabStateDraws[d]! += r.netVacantReturnsPerYear[d]! * years.length;
  const rehabByCounty = new Map(valueGaps.map(({ c, r }) => [c.geoid, Float64Array.from(r.netVacantReturnsPerYear, (x) => x * years.length)]));
  mark("value gap and net homes");
  // Manufactured and modular housing (E-087, D-123): off unless --manufactured names a variant. Runs after the value-gap
  // lens because the parity channel reads each county's cost floor, structure price and value ceiling from it (same draws).
  // Each county's share of the state's mobile homes (ACS B25024): the chassis channel's and the placements line's key.
  const PLACEMENTS_ON = !asOf && !values["without-placements-line"];
  const mobileShare = MHL || PLACEMENTS_ON ? await (async () => {
    const mobile = new Map((await read<{ geoid: string; units_mobile_home: number | null }>("acs5_housing", ["geoid", "units_mobile_home"])).map((r) => [r.geoid, r.units_mobile_home ?? 0]));
    const mobileTotal = contexts.reduce((t, c) => t + (mobile.get(c.geoid) ?? 0), 0);
    return contexts.map((c) => (mobileTotal > 0 ? (mobile.get(c.geoid) ?? 0) / mobileTotal : 0));
  })() : [];
  // Manufactured homes placed: the baseline the line and (E-090) the chassis channel share. Read whenever either runs;
  // its own random stream, so reading it never changes another draw.
  type PlacementsFile = { sources: Record<string, { url: string; sha256: string }>; retrieved: string; method: string; state_split_log_sd: number;
    state_split_log_sd_small?: number; ratio_upper?: number; ratio_upper_basis?: string; small_state_rule?: string;
    states: Record<string, { name: string; region: string; shipments_per_year_2021_2025: number; ratio: { min: number; mode: number; max: number }; placements_per_year_central: number;
      size_class?: "small" | "large"; split_log_sd?: number }> };
  const placeBase = PLACEMENTS_ON || MHL ? (() => {
    const pl = JSON.parse(readFileSync(MH_PLACEMENTS, "utf8")) as PlacementsFile;
    const row = pl.states[stateFips];
    if (!row && stateFips !== "11") throw new Error(`${MH_PLACEMENTS}: no placements row for state ${stateFips}`);
    // E-090: each state's split spread by size class (small states: the 2009-2013 spread of states below 500 a year).
    const b: PlacementBaseline = row ? { shipmentsPerYear: row.shipments_per_year_2021_2025, ratio: row.ratio, splitLogSd: row.split_log_sd ?? pl.state_split_log_sd } : { shipmentsPerYear: 0, ratio: { min: 0, mode: 0, max: 0 }, splitLogSd: 0 };
    return { pl, row, b };
  })() : undefined;
  const mfd = MHL ? await (async () => {
    const mp: Draws = applyPins(new Map([...params, ...drawParameters([mhlFile!], mhlFile!.parameters.map((q) => q.id), draws, seed)]));
    const ship = JSON.parse(readFileSync(MH_SHIPMENTS, "utf8")) as { years: number[]; url: string; retrieved: string; states: Record<string, { name: string; mean_2021_2025: number; shipments: Record<string, number> }> };
    if (!ship.states[stateFips] && stateFips !== "11") throw new Error(`${MH_SHIPMENTS}: no shipments row for state ${stateFips}`);
    const shipMean = ship.states[stateFips]?.mean_2021_2025 ?? 0; // DC is not in the table: it ships none
    const cost = valueGaps.map(({ r }) => ({ costFloor: r.costFloor, structure: r.structure, valueCeiling: r.valueCeiling }));
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    // E-090: the chassis channel's base is the placements line's per-year draws (same stream and draws), not shipments.
    const chassisBase = placementDraws(placeBase!.b, 1, draws, seed);
    // E-135 amendment 1: the chassis channel (placements base, no baseline input) takes the downturn's demand absorption.
    const run = (variant: ManufacturedVariant, p: Draws = mp, terms = MANUFACTURED_VARIANTS[variant]) => withEnv(terms.channel === "chassis" ? SC_ENV : undefined, () => runManufactured({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, cost, variant, terms, stateFips,
      stateShipmentsPerYear: shipMean, chassisBasePerYear: chassisBase, mobileHomeShare: mobileShare, years, draws, params: p }));
    const r = run(MHL);
    const withParam = (id: string, f: (x: number) => number) => { const q: Draws = new Map(mp); q.set(id, Float64Array.from(get(mp, id), f)); return q; };
    const zero = (ids: string[]) => { const q: Draws = new Map(mp); for (const id of ids) q.set(id, new Float64Array(draws)); return q; };
    const reachIds = { parity: ["mh_barred_share_rural", "mh_barred_share_suburban", "mh_barred_share_urban"], chassis: ["mh_chassis_saving_usd"], modular: ["mod_code_saving_share"] }[r.terms.channel];
    const none = run(MHL, zero(reachIds));
    // E-087 plausibility checks, draw by draw: never negative; no barred lots / no saving gives no homes; a larger value
    // discount never raises homes; Idaho's placement standards never raise homes above Virginia's terms.
    const disc = r.terms.channel === "parity" ? run(MHL, withParam("mh_value_discount", (x) => x + 0.1)) : undefined;
    const va = undefined as ReturnType<typeof run> | undefined, id = undefined as ReturnType<typeof run> | undefined; // D-444: Virginia HB 655 and Idaho H 800 withdrawn
    const checks = {
      non_negative: r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0))),
      no_reach_no_homes: every((d) => none.stateTotalDraws[d]! === 0),
      // E-089: no adoption gives no homes; full adoption and the full builders' response never give fewer homes.
      ...(r.terms.channel === "chassis" ? (() => {
        const noAdopt = run(MHL, zero(["mh_chassis_adoption_share"]));
        const q: Draws = new Map(mp); q.set("mh_chassis_adoption_share", new Float64Array(draws).fill(1)); q.set("mh_buyer_response_factor", new Float64Array(draws).fill(1));
        const full = run(MHL, q);
        return { no_adoption_no_homes: every((d) => noAdopt.stateTotalDraws[d]! === 0), full_adoption_and_response_not_lower: every((d) => full.stateTotalDraws[d]! >= r.stateTotalDraws[d]! - 1e-9) };
      })() : {}),
      // Can fail on data: county mobile-home shares must cover the state (a missing ACS column or county gives < 1).
      ...(r.terms.channel === "chassis" ? { mobile_shares_sum_to_one: Math.abs(mobileShare.reduce((t, x) => t + x, 0) - 1) < 1e-9 } : {}),
      ...(disc ? { larger_discount_not_higher: every((d) => disc.stateTotalDraws[d]! <= r.stateTotalDraws[d]! + 1e-9) } : {}),
      ...(va && id ? { idaho_standards_not_above_virginia: every((d) => id.stateTotalDraws[d]! <= va.stateTotalDraws[d]! + 1e-9) } : {}),
    };
    const others = (Object.keys(MANUFACTURED_VARIANTS) as ManufacturedVariant[]).filter((x) => x !== MHL && !withdrawn("manufactured", x))
      .map((x) => ({ variant: x, five_year_total: roundRange(run(x).state.total), measure: MANUFACTURED_VARIANTS[x].measure,
        ...(SC_ENV && MANUFACTURED_VARIANTS[x].channel === "chassis" ? { stress_path: stressTag("this chassis variant (demand absorption)") } : {}) }));
    // Value-gap lens (parity): the gap per home with a manufactured home, by county and binding-constraint label.
    const med = (a: Float64Array) => range(a).p50;
    const lens = r.terms.channel === "parity" ? (() => {
      const byLabel = new Map<string, Float64Array>();
      valueGaps.forEach(({ constraint }, i) => { const t = byLabel.get(constraint) ?? new Float64Array(draws); for (let d = 0; d < draws; d++) t[d]! += r.countyTotalDraws![i]![d]!; byLabel.set(constraint, t); });
      const vgCounties = valueGaps.map((x, i) => ({ ...x, i })).filter((x) => x.constraint === "value gap");
      return {
        method: "Per county and draw: cost floor with a manufactured home = site-built cost floor − structure price × (1 − (price-per-sq-ft ratio + site work [+ Idaho placement standards])); gap = that floor − value ceiling × (1 − value discount). A lens: the homes above are NOT conditioned on it (a wedge-conditional response is deferred).",
        value_gap_counties: vgCounties.length,
        value_gap_counties_closed_at_median: vgCounties.filter((x) => med(r.gapWithManufactured[x.i]!) <= 0).length,
        five_year_by_binding_constraint: Object.fromEntries([...byLabel].map(([k, t]) => [k, roundRange(range(t))])),
        counties: valueGaps.map(({ c, r: g, constraint }, i) => ({ geoid: c.geoid, name: c.name, binding_constraint: constraint, density_class: c.densityClass,
          gap_per_home_site_built: roundRange(range(g.gap)), gap_per_home_manufactured: roundRange(range(r.gapWithManufactured[i]!)),
          pencil_ratio: roundTo3(r.ratio[i]!), pencil_uplift: roundTo3(r.uplift[i]!), five_year: roundRange(r.counties[i]!.total) })),
      };
    })() : undefined;
    return { ...r, variant: MHL, checks, others, lens, shipMean, ship, mobileShare, chassisBase };
  })() : undefined;
  if (MHL) mark("manufactured housing");
  // Manufactured homes placed (E-088, D-124): a separate line beside net homes, outside permit counts. Its own random
  // stream; reads the permit draws only to report a separate total, never changes them.
  const placed = PLACEMENTS_ON ? (() => {
    const { pl, row, b } = placeBase!;
    const state = placementDraws(b, years.length, draws, seed);
    return { state, county: splitByShare(state, mobileShare), row, pl, b };
  })() : undefined;
  if (placed) mark("manufactured homes placed");
  // Federal LIHTC expansion (E-116, D-149; not adopted, --lihtc-line only): current law from 2026 (Pub. L. 119-21
  // sec. 70422), a separate labelled line beside net homes. Its own random stream; reads the permit draws only to report a separate total, never changes them.
  // Not adopted (D-149): only with --lihtc-line, and only with a locally built input file.
  const LIHTC_FILE = values["lihtc-line-file"] ?? LIHTC_LINE;
  if (values["lihtc-line-file"] && !values["lihtc-line"]) throw new Error("--lihtc-line-file needs --lihtc-line");
  if (values["lihtc-line"] && (asOf || !existsSync(LIHTC_FILE))) throw new Error(`--lihtc-line: needs a state run (not --as-of) and ${LIHTC_FILE} (uv run python -m pipeline.lihtc_expansion; E-116, not adopted)`);
  const LIHTC_ON = Boolean(values["lihtc-line"]);
  const lihtc = LIHTC_ON ? (() => {
    type LihtcFile = { label: string; method: string; retrieved: string; sources: Record<string, unknown>;
      states: Record<string, { added_credits_per_year: number; ln_credits_per_home_2025: number; credits_per_home_2025_central: number; ln_credits_per_home_sd: number;
        growth: number; growth_sd: number; lag9: number[]; lag4: number[]; bond_homes_per_year: number; bond_uptake: { min: number; mode: number; max: number; basis: string };
        allocated_homes_per_year_central_2026: number; county_share: Record<string, number> }> };
    const f = JSON.parse(readFileSync(LIHTC_FILE, "utf8")) as LihtcFile;
    const row = f.states[stateFips];
    if (!row) throw new Error(`${LIHTC_FILE}: no row for state ${stateFips}`);
    const st: LihtcState = { addedCreditsPerYear: row.added_credits_per_year, lnCreditsPerHome2025: row.ln_credits_per_home_2025, lnCreditsPerHomeSd: row.ln_credits_per_home_sd,
      growth: row.growth, growthSd: row.growth_sd, lag9: row.lag9, lag4: row.lag4, bondHomesPerYear: row.bond_homes_per_year,
      bondUptake: { min: row.bond_uptake.min, mode: row.bond_uptake.mode, max: row.bond_uptake.max } };
    const r = lihtcDraws(st, years, draws, seed);
    // Counties by their share of the state's LIHTC new-construction homes placed in service 2007-2019 (HUD, 2010 county codes); if no run
    // county matches (e.g. Connecticut's planning regions), by the counties' baseline medians.
    let shares = contexts.map((c) => row.county_share[c.geoid] ?? 0);
    const matched = shares.reduce((a, x) => a + x, 0);
    if (!(matched > 0)) shares = contexts.map((_, i) => (baseline.countyTotalDraws ? range(baseline.countyTotalDraws[i]!).p50 : 0));
    return { ...r, county: splitByShare(r.total, shares), row, f, matchedShare: matched };
  })() : undefined;
  if (lihtc) mark("federal LIHTC expansion line");
  // Office-to-residential conversion (E-091, D-127): off unless --office-conversion names a variant. Pennsylvania only;
  // other states get a "not estimated" block. Its own parameter draws (per-parameter streams), so no other draw changes.
  const officeConv = OCV ? (() => {
    if (stateFips !== "42") return { estimated: false as const, variant: OCV };
    // E-135 amendment 1: under downturn the lever (no baseline input) takes the stress path's rates, credit and absorption.
    const op0: Draws = applyPins(new Map([...params, ...drawParameters([ocFile!], ocFile!.parameters.map((q) => q.id), draws, seed)]));
    const op = SC_ENV ? SC_ENV.credit(op0) : op0;
    const ocTreasury = SC_ENV?.treasuryForProjects ?? treasuryForProjects;
    const markets = PA_OFFICE_MARKETS.filter((m) => !(m.key in OC_WITHDRAWN)).map((m) => {
      const i = contexts.findIndex((x) => x.geoid === m.geoid);
      if (i < 0) throw new Error(`--office-conversion: county ${m.geoid} (${m.countyName}) missing from the run`);
      return { ...m, absorption: SC_ENV ? SC_ENV.absorption[i] : contexts[i]!.absorptionDraws };
    });
    const run = (v: OfficeConversionVariant, p: Draws = op, layers: OfficeLayer[] = OCL) => runOfficeConversion({ markets, variant: v, layers, treasury10y: ocTreasury, years, draws, params: p });
    const r = run(OCV);
    const variants = Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[];
    const all = Object.fromEntries(variants.map((v) => [v, v === OCV ? r : run(v)])) as Record<OfficeConversionVariant, ReturnType<typeof run>>;
    const every = (f: (d: number) => boolean) => Array.from({ length: draws }, (_, d) => d).every(f);
    const total = (x: ReturnType<typeof run>, k: "market" | "layered" | "added") => x[k].stateTotalDraws;
    const zero = (ids: string[]) => { const q: Draws = new Map(op); for (const id of ids) q.set(id, new Float64Array(draws)); return q; };
    const plus = (ids: string[], dx: number) => { const q: Draws = new Map(op); for (const id of ids) q.set(id, Float64Array.from(get(op, id), (x) => x + dx)); return q; };
    const noStock = run("full_gap", zero(markets.map((m) => m.stockShareParam)));
    const costIds = ["oc_cost_body_min", "oc_cost_body_mode", "oc_cost_body_max", "oc_cost_deep_min", "oc_cost_deep_mode", "oc_cost_deep_max"];
    const dearer = { market: run("market", plus(costIds, 50)), full: run("full_gap", plus(costIds, 50)) };
    const budget = get(op, "oc_budget_usd");
    // E-092 layer table: gaps per home after each layer alone and cumulatively, pooled over buildings and every 5th draw.
    const sub = (a: Float64Array[]) => a.filter((_, d) => d % 5 === 0);
    const layerSets: [string, OfficeLayer[]][] = [["none", []], ...OFFICE_LAYERS.map((l) => [`${l}_alone`, [l]] as [string, OfficeLayer[]]),
      ["fed_htc", ["fed_htc"]], ["fed_htc+pa_htc", ["fed_htc", "pa_htc"]], ["fed_htc+pa_htc+lihtc", ["fed_htc", "pa_htc", "lihtc"]], ["all", [...OFFICE_LAYERS]]];
    const layerRuns = new Map<string, ReturnType<typeof run>>();
    const byKey = new Map<string, ReturnType<typeof run>>();
    for (const [name, ls] of layerSets) {
      const k = ls.join();
      if (!byKey.has(k)) byKey.set(k, k === OCL.join() && OCV === "full_gap" ? r : run("full_gap", op, ls));
      layerRuns.set(name, byKey.get(k)!);
    }
    const allLayers = layerRuns.get("all")!;
    // Cross-check only (Paul, 2026-10-17; information, not tuning): the PDCP-sized budget restricted to Pittsburgh, as the
    // real programme was, with no layers and with all four. Same allocation as budget_pdcp (smallest remaining gap per
    // home first); changes no other output.
    // E-097: the same cross-check under each of the two design follow-ups (funded buildings bypass the pace up to the
    // programme capacity; unit-mix rent limits) and E-092's rules, for the before/after decomposition.
    const pghOnly = (ls: OfficeLayer[], fundedPace: OfficeFundedPace = "bypass", rentLimits: OfficeRentLimits = "unit_mix") => {
      const x = runOfficeConversion({ markets: markets.filter((m) => m.key === "pittsburgh"), variant: "budget_pdcp", layers: ls, treasury10y: ocTreasury, years, draws, params: op, fundedPace, rentLimits });
      const m = x.markets[0]!, f = (a: Float64Array) => { const g = finiteRange(a); return g ? { p10: Math.round(g.p10), p50: Math.round(g.p50), p90: Math.round(g.p90), draws: g.draws } : null; };
      return { layers: ls, homes_funded_by_grant: roundRange(range(m.addedHomes)), homes_with_layers_only: roundRange(range(m.layeredHomes)),
        grant_per_funded_home: f(x.subsidyPerAddedHomeDraws), public_money_per_home_induced: f(x.publicCostPerHomeDraws),
        grant_spent_usd: roundRange(range(x.spendDraws)),
        programme_capacity_homes: fundedPace === "bypass" ? roundRange(range(m.capacityHomes)) : null,
        homes_with_gap_under_50000_after_layers_whole_stock: roundRange(range(Float64Array.from({ length: draws }, (_, d) => m.gapAfter[d]!.reduce((t, g, k) => t + (g > 0 && g <= 50000 ? m.weights[d]![k]! : 0), 0) * m.stockHomes[d]! * (markets[0]!.absorption?.[d] ?? 1)))),
        homes_with_gap_under_50000_after_layers: roundRange(range(Float64Array.from({ length: draws }, (_, d) => m.gapAfter[d]!.reduce((t, g, k) => t + (g > 0 && g <= 50000 ? m.weights[d]![k]! : 0), 0) * m.stockHomes[d]! * Math.min(1, get(op, "oc_pace_per_year")[d]! * years.length) * (markets[0]!.absorption?.[d] ?? 1)))) };
    };
    const pittsburghOnlyBudget = { note: "PDCP-sized budget (16.475 million USD over five years) restricted to Pittsburgh; smallest remaining gap per home first; funded buildings from the whole convertible stock up to the programme capacity, unit-mix rent limits (E-097); information only, not tuned (the PDCP's 325 homes are a comparison, never a target)", none: pghOnly([]), all_layers: pghOnly([...OFFICE_LAYERS]),
      design_decomposition_all_layers: { note: "E-097 before/after: E-092's rules (funded buildings take the pace slice; two-bedroom limits), each follow-up alone, and both (the run's rule)",
        e092_rules: pghOnly([...OFFICE_LAYERS], "pace", "two_bedroom"), pace_bypass_only: pghOnly([...OFFICE_LAYERS], "bypass", "two_bedroom"),
        unit_mix_only: pghOnly([...OFFICE_LAYERS], "pace", "unit_mix"), both: pghOnly([...OFFICE_LAYERS], "bypass", "unit_mix") } };
    const checks = {
      non_negative: Object.values(all).every((x) => [x.market, x.layered, x.added].every((s0) => s0.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0)))) && x.spendDraws.every((u) => u >= 0) && x.layerCostDraws.every((u) => u >= 0)),
      no_stock_no_homes: every((d) => noStock.market.stateTotalDraws[d]! === 0 && noStock.layered.stateTotalDraws[d]! === 0 && noStock.added.stateTotalDraws[d]! === 0),
      same_market_and_layered_homes_every_variant: every((d) => Object.values(all).every((x) => Math.abs(total(x, "market")[d]! - total(all.market, "market")[d]!) < 1e-9 && Math.abs(total(x, "layered")[d]! - total(all.market, "layered")[d]!) < 1e-9)),
      market_variant_adds_none: every((d) => total(all.market, "added")[d]! === 0 && all.market.spendDraws[d]! === 0),
      cap_not_above_full_gap: every((d) => total(all.cap_pdcp, "added")[d]! <= total(all.full_gap, "added")[d]! + 1e-9),
      budget_not_above_full_gap: every((d) => total(all.budget_pdcp, "added")[d]! <= total(all.full_gap, "added")[d]! + 1e-9),
      budget_spend_within_budget: every((d) => all.budget_pdcp.spendDraws[d]! <= budget[d]! * (1 + 1e-9) + 1e-6),
      cap_subsidy_per_home_within_cap: every((d) => !Number.isFinite(all.cap_pdcp.subsidyPerAddedHomeDraws[d]!) || all.cap_pdcp.subsidyPerAddedHomeDraws[d]! <= get(op, "oc_grant_cap_usd")[d]! + 1e-6),
      higher_cost_not_more_market_homes: every((d) => dearer.market.market.stateTotalDraws[d]! <= total(all.market, "market")[d]! + 1e-9),
      // Only where nothing pencils without the grant (same funded set): otherwise buildings pushed past the line enter
      // with small gaps and can lower the average legitimately (review of E-091).
      higher_cost_not_lower_full_gap_subsidy_per_home_where_none_pencils: every((d) => all.full_gap.markets.some((m) => m.marketShare[d]! + m.layeredShare[d]! > 0) || !Number.isFinite(dearer.full.subsidyPerAddedHomeDraws[d]!) || !Number.isFinite(all.full_gap.subsidyPerAddedHomeDraws[d]!) || dearer.full.subsidyPerAddedHomeDraws[d]! >= all.full_gap.subsidyPerAddedHomeDraws[d]! - 1e-6),
      layers_never_raise_a_gap: allLayers.markets.every((m) => m.gapAfter.every((a, d) => a.every((x, k) => x <= m.gapBefore[d]![k]! + 1e-6))),
      // E-097: programme homes never exceed the programme capacity (per downtown) or the convertible stock.
      programme_homes_within_capacity_and_stock: Object.values(all).every((x) => x.markets.every((m) => every((d) => m.addedHomes[d]! <= m.capacityHomes[d]! * (1 + 1e-9) + 1e-6 && m.addedHomes[d]! + m.marketHomes[d]! + m.layeredHomes[d]! <= m.stockHomes[d]! * (markets.find((y) => y.key === m.key)!.absorption?.[d] ?? 1) * (1 + 1e-9) + 1e-6))),
      unit_mix_limits_not_above_two_bedroom_with_current_mix_ranges: allLayers.markets.every((m) => every((d) => m.limitRatio[d]! <= 1 + 1e-12 && m.limitRatio[d]! > 0)),
    };
    const layerTable = markets.map((m) => ({ key: m.key, label: m.label,
      gap_per_home_after: Object.fromEntries(layerSets.map(([name]) => { const x = layerRuns.get(name)!.markets.find((y) => y.key === m.key)!; return [name, roundRange(pooledRange(sub(x.gapAfter), sub(x.weights)))]; })),
      share_of_stock_penciling_without_grant: Object.fromEntries(layerSets.map(([name]) => { const x = layerRuns.get(name)!.markets.find((y) => y.key === m.key)!; return [name, roundTo3(range(Float64Array.from(x.marketShare, (s, d) => s + x.layeredShare[d]!)))]; })),
    }));
    const grids = r.markets[0]!;
    const costPsf = pooledRange(sub(grids.costPerHome.map((a, d) => Float64Array.from(a, (x) => x / get(op, "oc_gsf_per_home")[d]!))), sub(grids.weights));
    const stock = JSON.parse(readFileSync(OC_STOCK, "utf8")) as Record<string, unknown>;
    return { estimated: true as const, variant: OCV, r, all, checks, costPsf, op, stock, layerTable, layerRuns, sub, pittsburghOnlyBudget };
  })() : undefined;
  const oc = officeConv?.estimated ? officeConv : undefined;
  const ocHomes = oc ? addDraws(addDraws(oc.r.market.stateTotalDraws, oc.r.layered.stateTotalDraws), oc.r.added.stateTotalDraws) : undefined;
  if (OCV) mark("office conversion");
  // Demographics (D-062): households formed, homes released by older owners, county balance 2027–2031.
  // Not run as of a past date (D-072): the projection inputs (Vintage 2025 estimates, ACS 2020–24) postdate any cutoff,
  // and retrocasts score permits, not households.
  // D-317: on the live path the costly report blocks (demographics, long-range context, district increments) are loaded
  // from cli/live-cache.ts when every input they read hashes the same as a previous live run; any change computes them.
  const LIVE_CACHE = !!values.live && process.env.GLASSBOX_LIVE_CACHE !== "off" && !asOf && !REFIT && !process.env.GLASSBOX_DISTRICT_DRAWS;
  const liveStatus: Record<string, CacheStatus> = {};
  const liveBase = () => new InputHash().add("code", liveCodeKey()).add("state", stateFips).add("seed", seed).add("draws", draws)
    .add("flags", Object.fromEntries(Object.entries(values).filter(([k]) => k !== "out-dir")))
    .add("env", Object.fromEntries(Object.entries(process.env).filter(([k]) => k.startsWith("GLASSBOX_")).sort(([a], [b]) => (a < b ? -1 : 1))))
    .dir("assumptions").dir("bills/definitions").file(ALLOC_FILE).file(E176_FILE).file(E177_FILE).file(E181_FILE).file(E181_STATE_FILE).file("validation/county_successors.json")
    .add("d336", D336_ON && existsSync(D336_PATH) ? readFileSync(D336_PATH, "utf8") : "off") // D-336 range pools
    .add("e200", E200_ON && existsSync(E200_PATH) ? readFileSync(E200_PATH, "utf8") : "off"); // E-200 range scales
  const demoCached = asOf ? undefined : await liveCached({ on: LIVE_CACHE, block: "demographics", stateFips, key: () => {
    const h = liveBase().add("geoids", contexts.map((c) => c.geoid)).add("params", params);
    for (const t of ["population_county_age_sex", "life_tables_state", "projection_inputs_national", "acs5_households_age"]) h.file(`${DATA}/${t}.parquet`);
    return h.digest();
  } }, () => countyDemographics(DATA, stateFips, contexts.map((c) => c.geoid), params, seed));
  if (demoCached) liveStatus.demographics = demoCached.status;
  const demo: Awaited<ReturnType<typeof countyDemographics>> = demoCached ? demoCached.value : { counties: [], missing: [] };
  mark("demographics: county projections");
  const yIdx = years.map((y) => y - DEMO_BASE_YEAR);
  const releaseStateDraws = new Float64Array(draws);
  const demoCounties = demo.counties.map((dc) => {
    const i = contexts.findIndex((c) => c.geoid === dc.geoid);
    const rel = new Float64Array(draws), formed = new Float64Array(draws), built = new Float64Array(draws), balance = new Float64Array(draws);
    for (let d = 0; d < draws; d++) {
      const k = d % DEMO_DRAWS;
      for (const y of yIdx) rel[d]! += dc.releases[y]![k]!;
      if (SLK) rel[d]! *= SLK.release * SLK.market; // D-165 stress: releases are linear in every band's rate and the share to market
      formed[d] = dc.households[yIdx[yIdx.length - 1]!]![k]! - dc.households[yIdx[0]! - 1]![k]!;
      for (let h = 0; h < years.length; h++) built[d]! += baseline.countyYearDraws![i]![h]![d]!;
      // Net accounting: releases are turnover — most come from households that end (death, move to care), which net
      // household growth already subtracts — so the balance is new homes + net vacant returns − net household growth.
      balance[d] = built[d]! + (rehabByCounty.get(dc.geoid)?.[d] ?? 0) - formed[d]!;
      releaseStateDraws[d]! += rel[d]!;
    }
    const med = (a: Float64Array) => range(a).p50;
    return {
      geoid: dc.geoid, name: contexts[i]!.name,
      population: { 2025: Math.round(range(dc.population[0]!).p50), 2030: Math.round(range(dc.population[5]!).p50), 2040: roundRange(range(dc.population[15]!)) },
      households_formed_2027_2031: roundRange(range(formed)), homes_released_by_older_owners_2027_2031: roundRange(range(rel)),
      new_homes_permitted_2027_2031: roundRange(range(built)),
      balance_2027_2031: { ...roundRange(range(balance)), reading: med(balance) >= 0 ? "surplus (new homes + net vacant returns ≥ net household growth)" : "shortage (net household growth > new homes + net vacant returns)",
        turnover_view: "equivalently: homes reaching the market for new households (new + released + net vacant returns) vs gross household formation (net growth + households ending, about equal to releases)" },
      pyramid: dc.pyramid,
    };
  });
  // Bedroom mismatch (D-062); PUMS is fetched for the demo states by default, so other states may have none.
  const mismatch = !asOf && existsSync(`${DATA}/pums_bedrooms_household_size.parquet`) ? await bedroomMismatch(DATA, stateFips) : [];
  const districts = asOf ? { upper: [], lower: [] } as unknown as Awaited<ReturnType<typeof districtPyramids>> : await districtPyramids(DATA, stateFips, demo.counties);
  mark("demographics: bedroom mismatch, district pyramids");
  // A state with no county demographics (no population tables for it) reports none instead of failing.
  const statePyramid = demo.counties.length === 0 ? {} : Object.fromEntries([2025, 2030, 2035, 2040].map((y) => [y, demo.counties[0]!.pyramid[y]!.map((b, j) => ({
    band: b.band, male: demo.counties.reduce((s, c) => s + c.pyramid[y]![j]!.male, 0), female: demo.counties.reduce((s, c) => s + c.pyramid[y]![j]!.female, 0) }))]));
  // Net homes = net additions to homes in use: new homes + net vacant returns. Releases are turnover of existing homes,
  // reported as homes reaching the market for new households (adding them to net homes would count dissolved households twice).
  const netHomesDraws = Float64Array.from(baseline.stateTotalDraws ?? new Float64Array(draws), (b, d) => b + rehabStateDraws[d]!);
  const toMarketDraws = Float64Array.from(netHomesDraws, (x, d) => x + releaseStateDraws[d]!);

  // Long-range context (E-094, D-130): household growth vs homes added 2027–2040, counties, districts and state. A
  // report-only block: it reads the demographic projection, the baseline and scenario permits and the net vacant returns
  // above, feeds nothing back, and draws its own parameters on their own seeded streams (seed XOR hash of each id).
  // Not run as of a past date (the demographic inputs postdate any cutoff, D-072).
  // D-205: the long-range block's current-law district balance draws for 2027–2031 (central speed), for the district increments.
  let districtBaselineBalance2031: Record<"upper" | "lower", Map<string, Float64Array>> | undefined;
  let lrKey: string | undefined; // D-317: the long-range block's live-cache key (the district block's key extends it)
  const longRangeOut = asOf ? { status: "not run as of a past date (reporting block; the demographic projection inputs postdate the cutoff)", label: LONG_RANGE_LABEL }
    : values["no-long-range"] ? { status: "not run: --no-long-range (a reporting run whose window is not 2027 to 2031, D-451)", label: LONG_RANGE_LABEL }
    : demo.counties.length === 0 ? { status: "not run: no county demographics for this state", label: LONG_RANGE_LABEL } : await (async () => {
    const lrInputs = [adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : [])].map((r) => ({ scenario: r.scenario, counties: r.counties.map((c) => c.geoid), draws: r.countyYearDraws ?? null }));
    const r = await liveCached({ on: LIVE_CACHE && !!demoCached?.key, block: "long_range", stateFips, key: () => liveBase().add("demographics", demoCached!.key).file(LR_PARAMS)
      .add("years", years).add("contexts", contexts.map((c) => [c.geoid, c.name])).add("baseline", baseline.countyYearDraws ?? null).add("scenarios", lrInputs)
      .add("vacant", valueGaps.map(({ c, r }) => [c.geoid, r.netVacantReturnsPerYear])).digest() }, async () => ({ out: await (async () => {
    const lrFile = parseYaml(readFileSync(LR_PARAMS, "utf8")) as AssumptionFile;
    const lrErrors = validateAssumptions(lrFile, LR_PARAMS);
    if (lrErrors.length) throw new Error(lrErrors.join("\n"));
    const lrIds = ["lr_construction_extension_factor", "lr_reform_extension_factor", "lr_dissolution_share"];
    const lrDraws = drawParameters([lrFile], lrIds, draws, seed);
    const threshold = param(lrFile, "lr_surplus_probability_threshold").value;
    const tri = (id: string) => { const d = param(dg, id).distribution as { type: string; min: number; mode: number; max: number }; if (d.type !== "triangular") throw new Error(`${id}: the release-speed test needs a triangular range`); return d; };
    const mult = speedMultipliersFrom({ "65_74": tri("dg_release_rate_65_74"), "75_84": tri("dg_release_rate_75_84"), "85_plus": tri("dg_release_rate_85_plus") });
    const settings: LongRangeSettings = { baseYear: DEMO_BASE_YEAR, runYears: years, draws, demoDraws: DEMO_DRAWS, threshold, speedMultipliers: mult,
      ...(SLK ? { stress: { release: SLK.release, market: SLK.market } } : {}),
      constructionExtension: get(lrDraws, lrIds[0]!), reformExtension: get(lrDraws, lrIds[1]!), dissolutionShare: get(lrDraws, lrIds[2]!) };
    if (years[0] !== LR_FIRST_YEAR || years[years.length - 1] !== SHORT_TERM_LAST_YEAR) throw new Error(`long-range block: run years ${years[0]}–${years[years.length - 1]}, expected ${LR_FIRST_YEAR}–${SHORT_TERM_LAST_YEAR}`);
    const vacantByCounty = new Map(valueGaps.map(({ c, r }) => [c.geoid, r.netVacantReturnsPerYear]));
    const lrCounties: LongRangeCounty[] = demo.counties.map((dc) => {
      const i = contexts.findIndex((c) => c.geoid === dc.geoid);
      return { geoid: dc.geoid, name: contexts[i]!.name, households: dc.households, owners: dc.owners, releaseRates: dc.releaseRates, shareToMarket: dc.shareToMarket,
        baselineYear: baseline.countyYearDraws![i]!, vacantPerYear: vacantByCounty.get(dc.geoid) ?? new Float64Array(draws) };
    });
    const results = [adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : [])];
    const variants: { id: string; reform?: (geoid: string) => Float64Array[] }[] = [{ id: "baseline" }, ...results.map((r) => {
      if (!r.countyYearDraws) throw new Error(`${r.scenario}: no county-year draws for the long-range block`);
      const idx = new Map(r.counties.map((c, j) => [c.geoid, j]));
      return { id: r.scenario, reform: (g: string) => { const j = idx.get(g); if (j === undefined) throw new Error(`${r.scenario}: county ${g} missing`); return r.countyYearDraws![j]!; } };
    })];
    const shares = await districtCountyShares(DATA, stateFips);
    const n = LR_YEARS.length, at = (y: number) => LR_YEARS.indexOf(y);
    const gaps = new Map(lrCounties.map((c) => [c.geoid, Object.fromEntries(SPEEDS.map((s) => [s, ownerGap(c, settings, s)])) as Record<Speed, Float64Array[]>]));
    const counties = lrCounties.map((c) => ({ geoid: c.geoid, name: c.name, variants: {} as Record<string, unknown>, release_speed: { slower: {} as Record<string, Flag>, faster: {} as Record<string, Flag> } }));
    const districtOut = { upper: shares.upper.map((x) => ({ district: x.district, counties: x.parts.map((p) => ({ geoid: p.county, share_of_county: Number(p.share.toFixed(4)) })), variants: {} as Record<string, unknown>, release_speed: { slower: {} as Record<string, Flag>, faster: {} as Record<string, Flag> }, panel_note: null as string | null })),
      lower: shares.lower.map((x) => ({ district: x.district, counties: x.parts.map((p) => ({ geoid: p.county, share_of_county: Number(p.share.toFixed(4)) })), variants: {} as Record<string, unknown>, release_speed: { slower: {} as Record<string, Flag>, faster: {} as Record<string, Flag> }, panel_note: null as string | null })) };
    const counts: Record<string, Record<Speed, Record<string, Record<string, number>>>> = {};
    const state: Record<string, unknown> = {};
    const keyYears = [SHORT_TERM_LAST_YEAR, 2036, LR_LAST_YEAR];
    const bal = (b: Float64Array[]) => Object.fromEntries(keyYears.map((y) => [`balance_2027_${y}`, round0(range(b[at(y)]!))]));
    let districtsSumOk = true;
    const missingParts = new Set<string>();
    for (const v of variants) {
      counts[v.id] = {} as Record<Speed, Record<string, Record<string, number>>>;
      for (const sp of SPEEDS) {
        const full = v.id === "baseline" && sp === "central";
        const comp = new Map(lrCounties.map((c) => { const x = countyBalance(c, settings, v.reform?.(c.geoid), sp, gaps.get(c.geoid)![sp]); return [c.geoid, full ? x : { balance: x.balance } as typeof x]; }));
        const tally = (fs: Flag[]) => ({ areas: fs.length, likely_tips_into_surplus_2030s: fs.filter((f) => f.likely_tips_into_surplus_2030s).length,
          short_term_shortage_long_term_surplus_risk: fs.filter((f) => f.short_term_shortage_long_term_surplus_risk).length,
          likely_surplus_before_2030: fs.filter((f) => f.status === "likely surplus before 2030").length, no_likely_surplus_by_2040: fs.filter((f) => f.status === "no likely surplus by 2040").length,
          short_term_shortage: fs.filter((f) => f.short_term_shortage).length });
        // Counties
        const cFlags = lrCounties.map((c, ci) => {
          const x = comp.get(c.geoid)!, f = flagOf(x.balance, threshold);
          if (sp === "central") {
            const entry: Record<string, unknown> = { ...f, ...bal(x.balance) };
            if (v.id === "baseline") {
              const rel = releasesPath(c, settings, "central");
              const cum = (a: Float64Array[], y: number) => { const o = new Float64Array(draws); for (let d = 0; d < draws; d++) { let s = 0; for (let i = 0; i <= at(y); i++) s += a[i]![d % DEMO_DRAWS]!; o[d] = s; } return o; };
              const ps = pSurplusPath(x.balance);
              entry.p_surplus_by_year = Object.fromEntries(LR_YEARS.map((y, i) => [y, ps[i]]));
              entry.balance_by_year = Object.fromEntries(LR_YEARS.map((y, i) => [y, round0(range(x.balance[i]!))]));
              entry.components = Object.fromEntries([2036, LR_LAST_YEAR].map((y) => {
                const cr = cum(rel, y);
                return [`2027_${y}`, {
                  net_household_growth: round0(range(x.netHouseholdGrowth[at(y)]!)), new_homes_permitted: round0(range(x.newHomes[at(y)]!)), net_vacant_returns: round0(range(x.vacant[at(y)]!)),
                  homes_released_by_older_owners_reaching_market: round0(range(cr)),
                  gross_household_formation_approx: round0(range(Float64Array.from(x.netHouseholdGrowth[at(y)]!, (g, d) => g + cr[d]!))),
                }];
              }));
            }
            counties[ci]!.variants[v.id] = entry;
          } else counties[ci]!.release_speed[sp][v.id] = f;
          return f;
        });
        // State
        const stateBal = weightedSum(lrCounties.map((c) => ({ x: comp.get(c.geoid)!.balance, w: 1 })), n, draws);
        const sFlag = flagOf(stateBal, threshold);
        const sps = pSurplusPath(stateBal);
        if (sp === "central") state[v.id] = { ...sFlag, ...bal(stateBal), p_surplus_by_year: Object.fromEntries(LR_YEARS.map((y, i) => [y, sps[i]])) };
        else (state[`${v.id}_${sp}`] = sFlag);
        // Districts
        const dCounts: Record<string, Record<string, number>> = {};
        for (const ch of ["upper", "lower"] as const) {
          if (!shares[ch].length) { dCounts[`${ch}_districts`] = tally([]); continue; } // D-239: no districts in this chamber (DC, Nebraska): nothing to allocate or check
          const sumDist = new Float64Array(draws);
          const fs = shares[ch].map((x, di) => {
            for (const p of x.parts) if (!comp.has(p.county) && p.share > 0) missingParts.add(`${ch} ${x.district}: ${p.county}`);
            const b = weightedSum(x.parts.filter((p) => comp.has(p.county)).map((p) => ({ x: comp.get(p.county)!.balance, w: p.share })), n, draws);
            const last = b[n - 1]!; for (let d = 0; d < draws; d++) sumDist[d]! += last[d]!;
            if (v.id === "baseline" && sp === "central") ((districtBaselineBalance2031 ??= { upper: new Map(), lower: new Map() })[ch]).set(x.district, b[at(SHORT_TERM_LAST_YEAR)]!);
            const f = flagOf(b, threshold), o = districtOut[ch][di]!;
            if (sp === "central") { o.variants[v.id] = { ...f, ...bal(b) }; if (v.id === "baseline") o.panel_note = panelNote(f, threshold); }
            else o.release_speed[sp][v.id] = f;
            return f;
          });
          const sLast = stateBal[n - 1]!;
          for (let d = 0; d < draws; d++) if (Math.abs(sumDist[d]! - sLast[d]!) > 1e-6 * Math.max(1, Math.abs(sLast[d]!))) districtsSumOk = false;
          dCounts[`${ch}_districts`] = tally(fs);
        }
        counts[v.id]![sp] = { counties: tally(cFlags), ...dCounts, state: { likely_tips_into_surplus_2030s: sFlag.likely_tips_into_surplus_2030s ? 1 : 0, short_term_shortage_long_term_surplus_risk: sFlag.short_term_shortage_long_term_surplus_risk ? 1 : 0 } };
      }
    }
    // District panel notes with reform: one per scenario where the rule fires under that scenario (central speed).
    for (const ch of ["upper", "lower"] as const) for (const o of districtOut[ch]) {
      const notes = Object.fromEntries(variants.filter((v) => v.id !== "baseline").map((v) => [v.id, panelNote(o.variants[v.id] as Flag, threshold)]).filter(([, t]) => t));
      (o as Record<string, unknown>).panel_note_with_reform = Object.keys(notes).length ? notes : null;
    }
    const rdist = (id: string) => { const d = param(lrFile, id).distribution as { min?: number; mode?: number; max?: number }; return { min: d.min, mode: d.mode, max: d.max, evidence: param(lrFile, id).evidence }; };
    return {
      label: LONG_RANGE_LABEL,
      experiment: "E-094", decision: "D-130", parameters_file: LR_PARAMS, parameters_version: lrFile.version,
      horizon: { years: `${LR_FIRST_YEAR}–${LR_LAST_YEAR}`, ten_year_view: `${LR_FIRST_YEAR}–2036`, fifteen_year_view: `${LR_FIRST_YEAR}–${LR_LAST_YEAR} (14 years: the D-062 demographic projection ends in ${LR_LAST_YEAR}; not extended)`,
        sources: "Households: the D-062 cohort-component projection (Census Vintage 2025 county population by single year of age and sex; NCHS state life tables 2022 with mortality improvement from the Census 2023 national projections; the Census 2023 national fertility schedule; 2020–2025 county migration residuals; ACS 2020–2024 headship). Homes: this run's baseline and scenario permits for 2027–2031, extended after 2031 by judgment factors (no sourced permit projection exists past the run's five years); net vacant returns at their recent pace." },
      method: "Per county and draw, cumulative from 2027 to each year: balance = new homes permitted (baseline) + reform increment (scenario, net of substitution) + net vacant homes returned to use − net household growth (households in that year − households in 2026). After 2031 each draw's 2031 baseline permits × lr_construction_extension_factor and its 2031 increment × lr_reform_extension_factor are repeated each year. Districts: each county's balance × the district's share of the county's ACS 2020–2024 population (B01001 county parts, the district-pyramid parts), summed; districts add to the state draw by draw. State: the sum of counties. Demographic draw k = d mod 500 (as D-062).",
      accounting: "Homes released by older owners are turnover of existing homes (D-062): most come from households that end, which net household growth already subtracts, so they are not added to supply (that would count each dissolved household twice). They are shown under components beside gross household formation (approximated, as in D-062, by net growth + releases reaching the market); comparing those two gives the same balance.",
      flag_rule: { registered: "E-094, before any run", likely: `P(balance ≥ 0) ≥ ${threshold} (lr_surplus_probability_threshold)`, first_likely_surplus_year: "the first year 2027–2040 meeting it",
        likely_tips_into_surplus_2030s: "the first likely-surplus year is in 2030–2039", short_term_shortage_long_term_surplus_risk: "the 2027–2031 balance has a negative median AND the 2030s rule fires (same reform variant and release speed)" },
      release_speed: { method: "Owner release rates × the low end ÷ mode of each D-062 range (slower aging-in-place releases) or × the high end ÷ mode (faster releases); extra or forgone exits follow D(t) = D(t−1)(1 − r̄) + Σ_b (m_b − 1) r_b O_b(t), and households change by lr_dissolution_share × D(t) (moves to a rental in the county keep a household).",
        multipliers: { slower: Object.fromEntries(BANDS.map((b) => [b, Number(mult.slower[b].toFixed(3))])), faster: Object.fromEntries(BANDS.map((b) => [b, Number(mult.faster[b].toFixed(3))])) },
        basis: "derived from the D-062 ranges (assumptions/demographics.yaml), which the 2010 → 2020 census back-test supports; read as behaviour alternatives, not as parameter uncertainty (the central run already samples each rate across its range)" },
      parameters: { lr_construction_extension_factor: rdist("lr_construction_extension_factor"), lr_reform_extension_factor: rdist("lr_reform_extension_factor"), lr_dissolution_share: rdist("lr_dissolution_share"), lr_surplus_probability_threshold: { value: threshold, evidence: param(lrFile, "lr_surplus_probability_threshold").evidence } },
      bill_overlays_in_run: { exclude_places: EXCLUDE.length ? EXCLUDE.map((e) => `${e.place}:${e.county}`) : null, middle_parking: MARKET_PARKING ? "market" : "required" },
      variants: variants.map((v) => v.id),
      counts,
      state,
      counties: counties.map((c) => ({ geoid: c.geoid, name: c.name, ...c.variants, release_speed: c.release_speed })),
      districts: districtOut,
      checks: { districts_sum_to_state_2040: districtsSumOk, district_county_parts_without_demographics: [...missingParts].sort(),
        ...((["upper", "lower"] as const).some((ch) => !shares[ch].length) ? { chambers_without_districts: (["upper", "lower"] as const).filter((ch) => !shares[ch].length) } : {}) },
      sustained_companion: { note: "Disclosed beside the registered rule (E-094 review), not part of it: likely_surplus_sustained_from is the first year from which P(surplus) stays at or above the threshold through 2040; dips_back_below_threshold marks areas whose probability falls back below it after the first likely-surplus year (a first crossing in 2027 rests on one year of additions).",
        counts_baseline_central: { counties_dip_back: counties.filter((c) => (c.variants.baseline as Flag).dips_back_below_threshold).length,
          counties_sustained_by_2030: counties.filter((c) => { const y = (c.variants.baseline as Flag).likely_surplus_sustained_from; return y !== null && y < 2030; }).length,
          counties_sustained_from_2030s: counties.filter((c) => { const y = (c.variants.baseline as Flag).likely_surplus_sustained_from; return y !== null && y >= 2030 && y <= 2039; }).length,
          counties_short_term_shortage_and_sustained_from_2030s: counties.filter((c) => { const f = c.variants.baseline as Flag; return f.short_term_shortage && f.likely_surplus_sustained_from !== null && f.likely_surplus_sustained_from >= 2030 && f.likely_surplus_sustained_from <= 2039; }).length } },
      limits: [
        "Long-range demographic projections are uncertain: migration (0.5–1.3 × the 2020–2025 pace) dominates county household growth, and headship by age is held constant (limit 19).",
        "Homes after 2031 are not projected by the model: each draw's 2031 level is held with a judgment factor, and the baseline runs low (limit 23).",
        "The balance starts at 0 in 2027: any shortage that exists today is not counted, so a flag means homes added since 2027 exceed households added since 2027, not that the stock is in surplus. Likely bias: toward flagging (over).",
        "Permits are counted as homes in use when permitted; demolitions beyond the net vacant trend are not modeled.",
        "District figures are county figures shared out by population; a district inside one county carries that county's flag.",
        "A surplus of additions does not by itself mean falling prices or vacant homes: it can be absorbed by lower crowding, more people living alone, second homes or in-migration not in the 2020–2025 pace.",
        "Net vacant homes returned to use keep their recent annual pace for 14 years with no cap at the county's long-term vacant stock; where returns are positive this probably leans toward flagging.",
        "The registered flag uses the first year the threshold is met; in some places the probability later falls back below it (see sustained_companion).",
        "Release-speed alternatives multiply rates already sampled across their D-062 ranges, so some draws fall outside those ranges: they are behaviour alternatives, not parameter uncertainty.",
      ],
    };
  })(), dbb: districtBaselineBalance2031 }));
    liveStatus.long_range = r.status;
    lrKey = r.key;
    districtBaselineBalance2031 = r.value.dbb;
    return r.value.out;
  })();
  mark("long-range context");

  // Fee saving per home by county type: the cut × the single-family-home-weighted mean of the counties' fee levels (E-101).
  const feeSaving = (cls: FeeClass) => {
    const idx = contexts.map((c, i) => [c, i] as const).filter(([c]) => c.densityClass === cls);
    const w = idx.reduce((t, [c]) => t + c.sfDetached, 0);
    if (!idx.length || !(w > 0)) return null;
    return roundRange(range(Float64Array.from({ length: draws }, (_, d) => (cut * idx.reduce((t, [c, i]) => t + c.sfDetached * feesNow[i]![d]!, 0)) / w)));
  };

  // Implied supply response to the fee cut at central values, statewide average costs (diagnostic).
  const sv = (id: string) => param(scen, id).value;
  const responseAt = (soft: number, land: number, pn: number, sigma: number) =>
    feeResponse({ valuation: stateValuationAll, feeBefore, cut, softCostShare: soft, landShare: land, sharePencilingNow: pn, sigma });
  const impliedResponse = responseAt(sv("soft_cost_share"), sv("land_share_of_cost"), sv("share_penciling_now"), sv("yield_dispersion"));
  // D-230: the same quantity over the simulation draws (its median is what is published; the central-input value above
  // is kept only as a labelled diagnostic).
  const [dSoft, dLand, dPn, dSig] = ["soft_cost_share", "land_share_of_cost", "share_penciling_now", "yield_dispersion"].map((id) => get(params, id)) as [Float64Array, Float64Array, Float64Array, Float64Array];
  const impliedRange = range(Float64Array.from({ length: draws }, (_, d) => responseAt(dSoft[d]!, dLand[d]!, dPn[d]!, dSig[d]!)));

  mark("demographics, bedroom mismatch, diagnostics");
  // --- sensitivity panel
  // Build-time cache (E-028): keyed to the model code, assumption files, input tables, state, seed, pins and both draw
  // counts (the variance shares come from the main draws), so any change to the assumptions version rebuilds it.
  const sensKeyFor = (mainDraws: number) => {
    const h = createHash("sha256").update(BASELINE_METHOD).update(stateFips).update(texts).update(TRACKER_TEXT).update(String(seed));
    for (const f of readdirSync("model/src").filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(`model/src/${f}`));
    for (const tb of [...TABLES, ...(asOf ? [] : ["frequent_bus_stops"])]) if (existsSync(`${DATA}/${tb}.parquet`)) h.update(readFileSync(`${DATA}/${tb}.parquet`));
    if (railCoverage) h.update("rail_station_coverage:").update(readFileSync(`${DATA}/rail_station_coverage.parquet`)); // D-447
    if (successorRows.length) h.update("county_successors:").update(readFileSync("validation/county_successors.json")); // D-239
    if (existsSync(RANGE_ERRORS_PATH)) h.update(readFileSync(RANGE_ERRORS_PATH));
    if (ECON && ECONOMY !== "typical") h.update(`economy=${ECONOMY}|${readFileSync(ECON_FILE, "utf8")}`); // E-135: an expansion or downturn panel never stands in for production's (typical = production key)
    h.update("sigma-shape-D-226-v2|"); // the panel's sigma-shape dimension (D-226)
    h.update(`${mainDraws}|${SENSITIVITY_DRAWS}|${pins.map(([id, x]) => `${id}=${x}`).join(",")}|${demandShock.jobs},${demandShock.lf}|${creditShock.join(",")}`);
    // D-254: every other run flag enters the key, so a run with --exclude-places, --approval-clock, --adu-headline or any
    // other scenario flag never writes or reads the production panel (an SB 1346 bill run had filled it for E-177's briefs).
    h.update(`flags|${JSON.stringify(Object.entries(values).filter(([k]) => !SENS_KEY_ACCOUNTED.has(k)).sort(([a], [b]) => (a < b ? -1 : 1)))}`);
    return h.digest("hex").slice(0, 16);
  };
  const sensPath = `outputs/cache/sensitivity_${stateFips}_${sensKeyFor(values.live && !values.draws ? productionDraws : draws)}.json`;
  const computeSensitivity = () => {
    const sParams = applyPins(drawParameters(files, ids, SENSITIVITY_DRAWS, seed));
    const sBase = runBase(input, SENSITIVITY_DRAWS, sParams);
    const meta = new Map([...scen.parameters, ...hz.parameters, ...vg.parameters, ...dg.parameters].map((p) => [p.id, p]));
    // Speed (E-026): a scenario can only swing on parameters it reads, so trace one run and pin only those (exact).
    const readBy = (name: keyof ReturnType<typeof scenarios>) => {
      const { draws: traced, read } = tracing(sParams);
      (scenarios(traced, SENSITIVITY_DRAWS, sBase.countyYearDraws!, SC_ENV)[name] as () => ScenarioResult)();
      return ids.filter((id) => read.has(id));
    };
    // D-226: sigma's distribution shape as its own sensitivity block (not a tornado bar): the statewide median with sigma's
    // draws from the production shape (two-piece uniform 0.29 / 0.57 / 2.0, D-488) vs the E-166 lognormal (median 0.57, log-sd
    // 0.55; tested, not adopted), paired by quantile: each draw's own uniform (the production shape uses one per draw on
    // sigma's keyed stream) goes through both shapes.
    const shapeDraws = ((r) => Float64Array.from({ length: SENSITIVITY_DRAWS }, () => inverseCdf(SIGMA_SHAPE_ALT, 0.57, r())))(makeRng(streamSeed(seed, "yield_dispersion")));
    const sigmaShape = (name: keyof ReturnType<typeof scenarios>) => {
      if (!readBy(name).includes("yield_dispersion") || pins.some(([id]) => id === "yield_dispersion")) return undefined;
      const at = (p: Draws) => (scenarios(p, SENSITIVITY_DRAWS, sBase.countyYearDraws!, SC_ENV)[name] as () => ScenarioResult)().state.total.p50;
      const lo = at(sParams), hi = at(new Map([...sParams, ["yield_dispersion", shapeDraws]]));
      return { label: "sensitivity: alternative σ shape (E-166, not adopted): production two-piece uniform 0.29 / 0.57 / 2.0 (median 0.57, D-488) vs lognormal, median 0.57, log-sd 0.55",
        p50_production: Math.round(lo), p50_e166_lognormal: Math.round(hi), change_pct: Number((100 * (hi / lo - 1)).toFixed(1)),
        method: "statewide five-year median at the sensitivity draws, all other parameters as drawn; sigma's draws paired by quantile across the two shapes" };
    };
    const bars = (name: keyof ReturnType<typeof scenarios>) =>
      tornado((p) => (scenarios(p, SENSITIVITY_DRAWS, sBase.countyYearDraws!, SC_ENV)[name] as () => ScenarioResult)().state.total.p50, sParams, readBy(name))
        .filter((b) => b.swing > 0)
        .map((b) => ({ ...b, label: meta.get(b.id)!.label, evidence: meta.get(b.id)!.evidence ?? "unlabeled" }));
      return {
      method: `Tornado: statewide five-year median with one parameter pinned at its 10th vs 90th percentile, others varying (${SENSITIVITY_DRAWS.toLocaleString()} draws). sigma_shape (D-226): the same median with sigma's draws from the production two-piece uniform vs the E-166 lognormal (sensitivity, not adopted). Shares: squared correlation with the statewide result across the main run's draws (approximate; the rest is simulated futures and interactions).`,
      baseline: [
        // A different fit window needs the county history re-aligned to that many years.
        ...[10, 20].map((fit) => ({ assumption: `fit window ${fit} years`, p50: Math.round(runBase(alignCounties(records, fit).input, SENSITIVITY_DRAWS, sParams, { fit }).state.total.p50) })),
        ...[0.6, 50].map((cap) => ({ assumption: cap > 10 ? "no shock cap" : `shock cap ${cap}`, p50: Math.round(runBase(input, SENSITIVITY_DRAWS, sParams, { cap }).state.total.p50) })),
        ...[0, 1].map((d) => ({ assumption: `trend persistence φ = ${d}`, p50: Math.round(runBase(input, SENSITIVITY_DRAWS, sParams, { damping: d }).state.total.p50) })),
        ...[-1, 1].map((x) => ({ assumption: `10-year Treasury ${x > 0 ? "+" : "−"}1 point`, p50: Math.round(runBase(input, SENSITIVITY_DRAWS, sParams, { shift: x }).state.total.p50) })),
        ...[-2, 2].map((x) => ({ assumption: `costs vs home values ${x > 0 ? "+" : "−"}2%/yr`, p50: Math.round(runBase(input, SENSITIVITY_DRAWS, sParams, { drift: x }).state.total.p50) })),
        { assumption: "as configured", p50: Math.round(sBase.state.total.p50) },
      ],
      scenarios: Object.fromEntries(
        (["adu", "middle", "parking", "tod", "fees"] as const).map((name) => {
          const res = { adu, middle, parking, tod, fees }[name];
          const shape = sigmaShape(name);
          return [name, { tornado: bars(name).map((b) => ({ id: b.id, label: b.label, evidence: b.evidence, low_value: b.lowValue, high_value: b.highValue, result_at_low: Math.round(b.resultAtLow), result_at_high: Math.round(b.resultAtHigh), swing: Math.round(b.swing) })), ...(shape ? { sigma_shape: shape } : {}), variance: varianceShares(params, res.stateTotalDraws, name === "adu" ? ids : idsNotAdu) }];
        }),
      ),
    };
  };
  type Sens = ReturnType<typeof computeSensitivity> | { method: string; status: string };
  let sensitivity: Sens;
  if (SENS_MODE !== "compute" && SENS_MODE !== "skip" && existsSync(sensPath)) {
    sensitivity = { ...JSON.parse(readFileSync(sensPath, "utf8")), cache: sensPath };
  } else if (SENS_MODE === "auto" || SENS_MODE === "compute") {
    sensitivity = computeSensitivity();
    mkdirSync("outputs/cache", { recursive: true });
    writeFileSync(sensPath, JSON.stringify({ ...sensitivity, computed_for: PANEL_FLAGS }) + "\n");
    // D-270 (reproducibility): in auto mode the run reads back what it just cached, so its JSON is the same whether the
    // panel was computed in this run or loaded from an earlier one (the run JSON's hash otherwise depended on cache state).
    if (SENS_MODE === "auto") sensitivity = { ...JSON.parse(readFileSync(sensPath, "utf8")), cache: sensPath };
  } else {
    sensitivity = { method: "sensitivity panel", status: SENS_MODE === "skip" ? "skipped (--sensitivity skip)" : `not built for this assumptions version: run \`make sensitivity\` (expected ${sensPath})` };
  }

  mark("sensitivity panel (tornado, fit window, variance shares)");
  // The run ID covers the model code too, so a code change always yields a new ID.
  const runId = createHash("sha256").update(BASELINE_METHOD).update(stateFips).update(texts);
  if (LEDGER_LAWS.length) { // D-439: the ledger and its levers' parameter files, only when a law is applied
    runId.update("baseline_laws:").update(LEDGER_TEXT);
    for (const [f, path] of [["commercial-by-right", CBR_PARAMS], ["lot-size-cap", LSC_PARAMS], ["approval-clock", ACL_PARAMS], ["single-stair", SST_PARAMS]] as const) if (lawVariant(f)) runId.update(readFileSync(path));
    if (lawVariant("lot-size-cap")) runId.update(readFileSync(SPLIT_EVIDENCE));
  }
  if (CBR) runId.update(readFileSync(CBR_PARAMS)); // E-078: the lever's own parameter file, only when its flag is on
  if (LSC) { runId.update(readFileSync(LSC_PARAMS)); runId.update(readFileSync(SPLIT_EVIDENCE)); } // E-079, E-102: likewise
  if (ACL) runId.update(readFileSync(ACL_PARAMS)); // E-080: likewise
  if (aduLotsFile) runId.update(readFileSync(ADU_LOTS_PARAMS)).update(readFileSync(ADU_LOT_STOCK)); // D-440: likewise
  if (SST) runId.update(readFileSync(SST_PARAMS)); // E-086: likewise
  if (MHL) { runId.update(readFileSync(MHL_PARAMS)); runId.update(readFileSync(MH_SHIPMENTS)); } // E-087: likewise, with its shipments file
  if (OCV) { runId.update(readFileSync(OC_PARAMS)); runId.update(readFileSync(OC_STOCK)); runId.update(readFileSync(OC_RENTS)); } // E-091/E-092: likewise, with its query and rent files
  if (insTrend) runId.update(readFileSync(INSURANCE_TREND)); // E-136: the insurance trend (not read as of a past date)
  if (successorRows.length) runId.update("county_successors:").update(readFileSync("validation/county_successors.json")); // D-239
  if (E181_ON) { // E-181: the result file, the state's inputs and the split function enter the run ID
    runId.update("district_allocation_e181:").update(readFileSync(E181_FILE)).update(readFileSync("cli/district-split-e181.ts"));
    if (existsSync(E181_STATE_FILE)) runId.update(readFileSync(E181_STATE_FILE));
  } else if (ALLOC) runId.update("district_allocation:").update(readFileSync(ALLOC_SOURCE)); // E-172, E-176, E-177
  // D-229: the district allocation's basis places come from bills/definitions; they enter the run id and reproduce.
  const DISTRICT_BASIS = basisPlaces(stateFips);
  if (DISTRICT_BASIS.length) runId.update(`district-basis|${JSON.stringify(DISTRICT_BASIS)}`);
  const codeHash = createHash("sha256");
  for (const f of readdirSync("model/src").filter((n) => n.endsWith(".ts")).sort()) {
    const src = readFileSync(`model/src/${f}`);
    runId.update(src);
    codeHash.update(src);
  }
  // D-241 (review): the district split and allocation live in cli/district-increments.ts; a change there changes outputs,
  // so the run ID hashes it too (model_code_sha256 stays the model/src hash the law pin and the freeze tag read).
  // D-402: the read-only sink blocks (READ-ONLY-SINK to END-READ-ONLY-SINK) are left out, so a dump that changes no
  // figure changes no run ID; the rest of the file is hashed byte for byte as before
  runId.update("cli/district-increments.ts:").update(readFileSync("cli/district-increments.ts", "utf8").replace(/\n[^\n]*\/\/ READ-ONLY-SINK[\s\S]*?\/\/ END-READ-ONLY-SINK[^\n]*/g, ""));
  // D-440 (E-199): the conversion hazard scope, attached lots and the house-size limit live in cli/adu-lots.ts (they act
  // on the unchanged model functions' inputs), so the run ID hashes it as well; model_code_sha256 stays the model/src hash.
  runId.update("cli/adu-lots.ts:").update(readFileSync("cli/adu-lots.ts", "utf8"));
  // D-444: when the input withdrawals apply (version 6 rerun, or a measurement run), the registration is part of the run ID
  const WITHDRAWALS = withdrawalsApplied() ? { file: WITHDRAWALS_FILE, sha256: createHash("sha256").update(readFileSync(WITHDRAWALS_FILE)).digest("hex") } : null;
  if (WITHDRAWALS) runId.update(`withdrawals|${WITHDRAWALS.sha256}`);
  // Reproduce: everything needed to rerun this exact result (CLAUDE.md §18).
  const provenance = JSON.parse(readFileSync(`${DATA}/provenance.json`, "utf8")) as {
    mode: string;
    sources: { id: string; version: string; fetched_at: string; output_sha256: string }[];
  };
  // Non-default draw counts change the numbers, so they are part of the command and the run ID.
  const drawFlags0 = (NO_ADU.on ? " --fresh-without-adu" : "") + (values["shared-lots-diagnostic"] ? " --shared-lots-diagnostic" : "") + (ECON ? ` --economy ${ECONOMY}` : "") + (SLK ? ` --stress-lockin ${SLK.level}` : "") + (values.draws ? ` --draws ${draws}` : "") + (values["sensitivity-draws"] ? ` --sensitivity-draws ${SENSITIVITY_DRAWS}` : "") + pins.map(([id, x]) => ` --set ${id}=${x}`).join("") + (values["demand-shock"] ? ` --demand-shock ${values["demand-shock"]}` : "") + (values["credit-shock"] ? ` --credit-shock ${values["credit-shock"]}` : "")
    + (asOf ? ` --as-of ${asOf.as_of_date} --data-dir ${relative(process.cwd(), resolve(DATA))} --refit ${relative(process.cwd(), resolve(REFIT!))}` : REFIT ? ` --refit ${relative(process.cwd(), resolve(REFIT))}` : "") + (values.place ? ` --place ${values.place} --place-county ${values["place-county"]}` : "") + (PLACE_OTHER_COUNTIES.length ? ` --place-other-counties ${PLACE_OTHER_COUNTIES.join(",")} --place-primary-share ${values["place-primary-share"]}` : "")
    + (values["place-structure"] ? ` --place-structure ${values["place-structure"]}` : "") + (values["place-components"] !== "missing_middle,parking" ? ` --place-components ${values["place-components"]}` : "") + (values["score-years"] ? ` --score-years ${values["score-years"]}` : "") + (values["score-weights"] ? ` --score-weights ${values["score-weights"]}` : "") + (values.overlay !== "overlay.yaml" ? ` --overlay ${values.overlay}` : "")
    + (values["lot-size"] ? ` --lot-size ${values["lot-size"]}` : "") + (EXCLUDE.length ? ` --exclude-places ${EXCLUDE.map((e) => `${e.place}:${e.county}`).join(",")}` : "") + (MARKET_PARKING ? " --middle-parking market" : "") + (CBR ? ` --commercial-by-right ${CBR}` : "") + (LSC ? ` --lot-size-cap ${LSC}` : "") + (ACL ? ` --approval-clock ${ACL}` : "") + (ADU_ATTACHED ? " --adu-attached-lots on" : "") + (ADU_ALL ? " --adu-headline all_types" : "") + (ADU_CAP ? ` --adu-size-cap ${ADU_CAP}` : "") + (SST ? ` --single-stair ${SST}` : "") + (MHL ? ` --manufactured ${MHL}` : "") + (values["without-placements-line"] ? " --without-placements-line" : "") + (LIHTC_ON ? ` --lihtc-line${values["lihtc-line-file"] ? ` --lihtc-line-file ${values["lihtc-line-file"]}` : ""}` : "") + (OCV ? ` --office-conversion ${OCV}` : "") + (OCV && OCL.length ? ` --office-conversion-layers ${OCL.join(",")}` : "") + (values["baseline-anchor"] ? ` --baseline-anchor ${values["baseline-anchor"]}` : "") + (values["baseline-centre"] ? ` --baseline-centre ${values["baseline-centre"]}` : "") + (values["lot-state-pooling"] ? ` --lot-state-pooling ${values["lot-state-pooling"]}` : "") + (values["baseline-cycle-drift"] ? ` --baseline-cycle-drift ${values["baseline-cycle-drift"]}` : "") + (values["baseline-metro"] ? ` --baseline-metro ${values["baseline-metro"]}` : "") + (values["baseline-split"] ? ` --baseline-split ${values["baseline-split"]}` : "") + (values["baseline-e188"] ? ` --baseline-e188 ${values["baseline-e188"]}` : "") + (values["baseline-ranges"] ? ` --baseline-ranges ${values["baseline-ranges"]}` : "") + (values["no-long-range"] ? " --no-long-range" : "") + (E191_RATE !== undefined ? ` --e191-mm-rate ${values["e191-mm-rate"]}` : "") + (LAW_MODE === "none" && LEDGER_PATH && !values["as-of"] && !values.place ? " --baseline-laws none" : "");
  // D-387: F5 lever flags (absent at official settings, so the published commands and run IDs are unchanged).
  const drawFlags = drawFlags0 + ["adu-per-lot", "owner-occupancy", "setbacks", "max-stories", "parking-cap", "by-right", "relief-odds", "design-standards", "design-premium", "reach-population", "reach-district-share", "tod-stops", "opt-out", "opt-out-share", "floor-credit", "opt-out-weight", "opt-out-seed"]
    .filter((k) => (values as Record<string, unknown>)[k] !== undefined).map((k) => ` --${k} ${(values as Record<string, unknown>)[k]}`).join("");
  if (aduRulesFile) runId.update(readFileSync(ADU_RULES_PARAMS));
  if (lotFitFile) runId.update(readFileSync(LF_PARAMS)).update(readFileSync(LF_BINS));
  if (apFile) runId.update(readFileSync(APPROVAL_PROCESS_PARAMS)).update(readFileSync(ACL_PARAMS));
  if (stairFile && !SST) runId.update(readFileSync(SST_PARAMS));
  if (pcFile) runId.update(readFileSync(PC_PARAMS));
  if (F5_REACH !== undefined || F5_OPT) runId.update(readFileSync(REACH_PARTS)).update(readFileSync(REACH_COUNTIES));
  if (F5_OPT) runId.update(readFileSync(OPT_PARAMS)).update(TRACKER_TEXT);
  runId.update(drawFlags);
  // D-424: the live path (1,000 draws unless --draws is given; the sensitivity panel from the cache only) is its own run:
  // it enters the run ID and the command, so a live run never carries a production run's ID or reproduce command.
  // Production runs (no --live) keep their run IDs.
  if (values.live) runId.update("live|");
  // D-424: what else a run file needs to be made again byte for byte, in its command only (no figure depends on them, so
  // the run ID is unchanged): --sensitivity skip (no panel; hero baselines, the lever pin panel) and the lever-grid key
  // (GLASSBOX_GRID_KEY, recorded in lever_settings.grid_key; grid, combined-bills and funnel runs).
  const modeFlags = (values.live ? " --live" : "") + (SENS_MODE === "skip" ? " --sensitivity skip" : "");
  const envPrefix = process.env.GLASSBOX_GRID_KEY ? `GLASSBOX_GRID_KEY=${process.env.GLASSBOX_GRID_KEY} ` : "";
  const ovFlag = SETTINGS.status === OVERRIDE_LABEL ? ` --override-settings ${JSON.stringify(SETTINGS.reason)}` : ""; // D-252
  const command = asOf
    ? `make setup && uv run python -m pipeline.retrocast build ${asOf.case_id} && ${envPrefix}node cli/run.ts --state ${stateFips}${drawFlags}${modeFlags}${ovFlag}`
    : provenance.mode === "fixtures"
    ? `make setup && make data FIXTURES=1 && ${envPrefix}node cli/run.ts --state ${stateFips}${drawFlags}${modeFlags}${ovFlag}`
    : `make setup && make data-live && ${envPrefix}node cli/run.ts --state ${stateFips}${drawFlags}${modeFlags}${ovFlag}`;  // live runs: data-live (D-218 frozen BLS inputs)
  // As of a past date the demographic tables are not built (asof_manifest.json says so).
  for (const t of TABLES) if (!missingHazardTables.includes(t) && (!asOf || existsSync(`${DATA}/${t}.parquet`))) runId.update(readFileSync(`${DATA}/${t}.parquet`));
  if (asOf) for (const t of ASOF_TABLES) if (existsSync(`${DATA}/${t}.parquet`)) runId.update(`${t}:`).update(readFileSync(`${DATA}/${t}.parquet`));
  if (!asOf && !TOD_RAIL && existsSync(FREQ_TABLE)) runId.update("frequent_bus_stops:").update(readFileSync(FREQ_TABLE)); // D-239; D-378: the table actually read
  if (railCoverage) runId.update("rail_station_coverage:").update(readFileSync(`${DATA}/rail_station_coverage.parquet`)); // D-447: decides the no-figure rule
  if (existsSync(RANGE_ERRORS_PATH)) runId.update(readFileSync(RANGE_ERRORS_PATH)); // shapes the baseline ranges (E-036)
  if (D336_ON) runId.update("d336:").update(readFileSync(D336_PATH)); // D-336 range layer (default for current county panels)
  if (E200_ON) runId.update("e200:").update(readFileSync(E200_PATH)); // E-200 range scales (default since model version 6)
  if (values["baseline-anchor"]) runId.update(readFileSync(values["baseline-anchor"])); // E-105 what-if anchor settings
  if (values["baseline-cycle-drift"]) runId.update(readFileSync(values["baseline-cycle-drift"])); // E-121 candidate cycle drift
  if (ECON) runId.update(readFileSync(ECON_FILE)); // E-134 economic conditions, only when its flag is on
  if (SLK) runId.update(readFileSync(SLK_PARAMS)); // D-165 stress scenario parameters, only when its flag is on
  if (values["baseline-centre"]) runId.update(`centre:${values["baseline-centre"]}`); // E-115 centre what-if
  if (values["baseline-metro"]) runId.update(readFileSync(values["baseline-metro"])).update(`metro-vintage:${metro?.vintage}`); // E-120 metro-first what-if
  if (values["baseline-split"]) runId.update("split5:").update(readFileSync(values["baseline-split"])); // E-152 split-5plus candidate
  if (values["baseline-e188"]) runId.update("e188:").update(readFileSync(values["baseline-e188"])); // E-188 freeze-4 champion (opt-in)
  if (values["lot-state-pooling"]) runId.update(`lot-state-pooling:${values["lot-state-pooling"]}`); // E-119 what-if
  if (PLACEMENTS_ON || MHL === "road301") runId.update(readFileSync(MH_PLACEMENTS)); // the placements line (E-088) and the chassis base (E-090)
  if (LIHTC_ON) runId.update(readFileSync(LIHTC_FILE)); // the federal LIHTC expansion line (E-116)
  if (REFIT && existsSync(`${REFIT}/place_2_4_range_errors.json`)) runId.update(readFileSync(`${REFIT}/place_2_4_range_errors.json`));
  if (REFIT && values["place-structure"] === "1" && existsSync(`${REFIT}/place_1_range_errors.json`)) runId.update(readFileSync(`${REFIT}/place_1_range_errors.json`));
  const id = runId.digest("hex").slice(0, 12);

  // The exclusion's scope, from the scenarios this run built (every one reads c.reformReach except EXCLUSION_NOT_APPLIED).
  if (exclusionOut && (F5_REACH !== "hb2185" || optOut || EXCLUDE.length)) exclusionOut.applies_to = [adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : [])].map((r) => r.scenario)
    .concat(...[[aduAll, "adu_all_types"], [lotSize, "min_lot_size_scenario"], [commercial, "commercial_by_right_scenario"], [lotCap, "lot_size_cap_scenario"],
      [clock, "approval_clock_scenario"], [stair, "single_stair_scenario"], [mfd, "manufactured_housing_scenario"], [officeConv, "office_conversion_scenario"]]
      .filter(([r]) => r).map(([, id]) => id as string))
    .filter((id) => !(id in EXCLUSION_NOT_APPLIED));
  // D-205: per-district increments for every scenario of this run (state House = lower, state Senate = upper).
  // D-271: GLASSBOX_DISTRICT_DRAWS=<scenario ids> writes those scenarios' district draws beside the run file
  // (district_draws_<fips>.json), so two runs on the same draws can be compared draw by draw; no figure changes.
  const DISTRICT_DRAWS = new Set((process.env.GLASSBOX_DISTRICT_DRAWS ?? "").split(",").filter(Boolean));
  // D-402 (read only): GLASSBOX_DISTRICT_PART_DRAWS=<dir> writes each district's five-year draws from each of its county
  // parts, every scenario (Float32), for the district public budgets; no figure, run ID or panel key changes.
  const PART_DIR = process.env.GLASSBOX_DISTRICT_PART_DRAWS;
  const partDraws: { ch: string; id: string; d: string; c: string; v: Float32Array }[] = [];
  const partSinkArg = PART_DIR ? { partSink: (ch: "lower" | "upper", id: string, d: string, c: string, v: Float64Array) => { partDraws.push({ ch, id, d, c, v: Float32Array.from(v) }); } } : {};
  const districtDraws: { ch: "lower" | "upper"; id: string; d: string; v: Float32Array }[] = [];
  const districtIncrementsBlock = asOf ? undefined : await (async () => {
    // D-317: the key extends the long-range key (the core scenario draws, the district baseline balance, the shares'
    // table) with every other scenario's draws, the baseline draws, the county classes and the block-assignment tables.
    const extra = ([["adu_all_types", aduAll], ["min_lot_size_scenario", lotSize], ["commercial_by_right_scenario", commercial], ["lot_size_cap_scenario", lotCap],
      ["approval_clock_scenario", clock], ["single_stair_scenario", stair?.costChannel], ["manufactured_housing_scenario", mfd], ["office_conversion_scenario", officeConv ? true : undefined]] as [string, unknown][])
      .map(([id, r]) => [id, !r ? null : typeof r !== "object" ? r : { counties: ((r as { counties?: { geoid: string }[] }).counties ?? []).map((c) => c.geoid), draws: (r as { countyYearDraws?: Float64Array[][] }).countyYearDraws ?? null }]);
    const r = await liveCached({ on: LIVE_CACHE && !!lrKey, block: "district_increments", stateFips, key: () => liveBase().add("long_range", lrKey!).add("extra", extra)
      .add("baseline", baseline.countyYearDraws ?? null).add("contexts", contexts.map((c) => [c.geoid, c.densityClass ?? null])).add("basis", DISTRICT_BASIS).add("reach_population", [F5_REACH ?? null, F5_DISTRICT_SHARE]).add("opt_out", optRows.map((r) => r.place).concat(String(optFloor)))
      .file(`${DATA}/districts/sld_block_assignment.parquet`).file(`${DATA}/acs5_place_housing.parquet`).file(`${DATA}/acs5_households_age.parquet`)
      .add("station_area_split", [todRadius, todMaxDensity, majorStops.length, busStops.length]).file(`${DATA}/tract_housing.parquet`).digest() }, async () => (await (async () => {
    const shares = await districtCountyShares(DATA, stateFips);
    if (!shares.upper.length && !shares.lower.length) return undefined;
    // D-229: one allocation basis for every run of the state: the places any bill run excludes (bills/definitions).
    const basis = DISTRICT_BASIS;
    // D-381: a basis place whose municipality a reach setting leaves out counts as excluded (its blocks are then inside
    // the exclusion through the county-subdivision rows below).
    const reachMunis = new Set(reachRows.map((r) => municipality(r.place)));
    const excludedKeys = new Set([...EXCLUDE.map((e) => `${e.place}:${e.county}`), ...basis.filter((b) => reachMunis.has(b.place)).map((b) => `${b.place}:${b.county}`)]);
    // Fixture data directories carry no 2020 block assignment; there the basis cannot be applied and the run says so.
    const haveBlocks = existsSync(`${DATA}/districts/sld_block_assignment.parquet`);
    for (const b of basis) if (EXCLUDE.some((e) => e.county === b.county) && !excludedKeys.has(`${b.place}:${b.county}`))
      throw new Error(`district allocation: county ${b.county} has a basis place this run excludes and one it reaches (${b.place}); not supported (D-229)`);
    const basisInRun = basis.filter((b) => contexts.some((c) => c.geoid === b.county) && !excludedKeys.has(`${b.place}:${b.county}`));
    // D-381: a county with reach exclusions is an excluded county in the split (its blocks in excluded municipalities get
    // no share), so its basis place is not split separately (the county's homes go to its reached parts by 2020 population).
    const reachCounties = new Set(reachRows.map((r) => r.county));
    const reached = !haveBlocks ? [] : basis.filter((b) => !excludedKeys.has(`${b.place}:${b.county}`) && !EXCLUDE.some((e) => e.county === b.county) && !reachCounties.has(b.county) && contexts.some((c) => c.geoid === b.county));
    const reachForDistricts = reachRows.map((e) => ({ place: e.place, county: e.county })); // D-381: 10-digit county subdivisions
    const DISTRICT_EXCLUDE = [...EXCLUDE, ...reachForDistricts];
    // D-388: the opt-out through districtIncrements's own argument, its shares from optOutOutsideShares (I.md)
    const optOutArg = optRows.length && haveBlocks ? {
      rows: optRows, floor: optFloor, basisPlaces: reached.map((b) => b.place),
      outside: await optOutOutsideShares(DATA, optRows.map((r) => ({ place: r.place, county: r.county })), optFloor, [...EXCLUDE, ...reachForDistricts, ...reached]),
    } : undefined;
    const { outside, inside } = await placeSplitShares(DATA, [...EXCLUDE, ...reachForDistricts, ...reached]);
    // D-444: transit-oriented homes go to districts by station-area homes (each tract's share within the radius, as
    // todHomes reads it), not by where homes were built
    const station = haveBlocks ? await (async () => {
      const byTract = stationAreas(tractRows.map((t) => ({ ...t, geoid: t.tract })), majorStops, todRadius, todMaxDensity, busStops);
      const share = new Map(tractRows.map((t) => [t.tract, t.housingUnits > 0 ? (byTract.get(t.tract)?.housingUnits ?? 0) / t.housingUnits : 0]));
      return { ids: STATION_AREA_SCENARIOS, shares: await stationAreaShares(DATA, stateFips, share) };
    })() : undefined;
    const split = reached.length ? await (async () => {
      const rows = new Map((await read<{ geoid: string; units_1_detached: number | null; units_in_structure_total: number | null }>("acs5_place_housing", ["geoid", "units_1_detached", "units_in_structure_total"])).map((r) => [r.geoid, r]));
      const need = (g: string) => { const r = rows.get(g); if (r?.units_1_detached == null || r.units_in_structure_total == null) throw new Error(`district basis: ACS counts missing for ${g}`); return r; };
      const reach = reformReach(reached.map(({ place, county }) => { const p = need(place), c = need(county);
        return { place, county, placeSfDetached: p.units_1_detached!, countySfDetached: c.units_1_detached!, placeHousingUnits: p.units_in_structure_total!, countyHousingUnits: c.units_in_structure_total! }; }));
      return { reach: new Map([...reach].map(([g, r]) => [g, { lots: r.lots, units: r.units }])), inside };
    })() : undefined;
    // Exclusion scope: the same list the run's excluded_places.not_applied reports (every other increment reads c.reformReach).
    const notReachedByExclusion = new Set(Object.keys(EXCLUSION_NOT_APPLIED));
    type Res = { scenario: string; counties: { geoid: string }[]; countyYearDraws?: Float64Array[][] };
    const named: [string, Res | undefined][] = [
      ...[adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : []), ...(aduAll ? [aduAll] : [])].map((r): [string, Res] => [r.scenario, r]),
      ["min_lot_size_scenario", lotSize], ["commercial_by_right_scenario", commercial], ["lot_size_cap_scenario", lotCap],
      ["approval_clock_scenario", clock], ["single_stair_scenario", stair?.costChannel], ["manufactured_housing_scenario", mfd as Res | undefined],
    ];
    const notSplit: Record<string, string> = {};
    if (officeConv) notSplit.office_conversion_scenario = "estimated for downtown Pittsburgh's office market, not county by county";
    const scen = named.filter(([, r]) => r).flatMap(([id, r]) => {
      if (!r!.countyYearDraws) { notSplit[id] = "the scenario keeps no county-year draws"; return []; }
      return [{ id, counties: r!.counties, countyYearDraws: r!.countyYearDraws, exclusionApplies: !notReachedByExclusion.has(id) }];
    });
    // E-172 (D-241): within-county allocation uncertainty, kappa by county density class (validation/district_allocation.json).
    const clsOf = (g: string) => contexts.find((c) => c.geoid === g)?.densityClass;
    // E-181 (D-269): once adopted, its split replaces E-177's, and the county baseline draws are split the same way
    // (district baseline homes permitted, all building types).
    const E181_BASELINE = "baseline_homes_permitted";
    // E-181: the state file's D-229 components must be the run's basis places (bills/definitions)
    if (E181_ON) for (const bp of basis) { const cu = E181_STATE!.counties[bp.county];
      if (cu && !Object.values(cu.parts.lower ?? {}).some((x) => (x.in ?? 0) > 0)) throw new Error(`E-181: county ${bp.county} has basis place ${bp.place} but no inside parts in ${E181_STATE_FILE}`); }
    if (E181_ON) for (const [g, cu] of Object.entries(E181_STATE!.counties)) if (Object.values(cu.parts.lower ?? {}).some((x) => x.in !== undefined) && !basis.some((bp) => bp.county === g))
      throw new Error(`E-181: county ${g} has inside parts in ${E181_STATE_FILE} but no basis place in bills/definitions`);
    if (E181_ON && baseline.countyYearDraws) scen.push({ id: E181_BASELINE, counties: contexts.map((c) => ({ geoid: c.geoid })), countyYearDraws: baseline.countyYearDraws, exclusionApplies: false });
    // D-336: the district split of the D-336 range draws, for the district current-law ranges (P50 stays freeze-3's)
    const E181_BASELINE_D336 = "baseline_homes_permitted_d336_ranges";
    // D-341 (Paul, "Yes counties only"): districts, like the state, keep freeze-3's ranges, so no D-336 split is pushed.
    // E-200 (D-441): districts take the split of the counties' widened draws (P50 freeze-5's).
    if (E181_ON && baseline.e200?.countyYearDraws) scen.push({ id: E181_BASELINE_D336, counties: contexts.map((c) => ({ geoid: c.geoid })), countyYearDraws: baseline.e200.countyYearDraws, exclusionApplies: false });
    const allocation = E181_ON ? { seed, kappa: () => 0, experiment: "E-181",
      e181: { counties: new Map(Object.entries(E181_STATE?.counties ?? {})), grids: (cls: string) => (E181_STATE?.grids[cls] ?? E181_STATE?.grids.all)! } }
      : ALLOC ? { seed, kappa: (g: string) => { const cls = clsOf(g); return (cls && ALLOC.kappa[cls]) ?? ALLOC.kappa.all ?? 0; },
      ...(ALLOC.zero_logit ? { experiment: ALLOC.experiment, zeroLogit: (g: string) => { const cls = clsOf(g); return ((cls && ALLOC.zero_logit![cls]) ?? ALLOC.zero_logit!.all)!; } } : {}) } : undefined;
    const fiveDraws = new Map<string, Float64Array>(); // D-318: each district's five-year draws, for the yearly check (read only)
    // D-381 HB 2185 section 602(d): missing middle is split with the municipalities outside every tier excluded (their
    // blocks get no share); counties holding a D-229 basis place keep the basis split for it (stated in the note).
    const MMID = "missing_middle_benchmark";
    const tierSetup = REACH_TIERS && haveBlocks ? await (async () => {
      const basisCounties = new Set(reached.map((b) => b.county));
      const all = reachExclusions(reachParts, reachCounty, { hb2185Homes: 2 }, EXCLUDE.map((e) => e.place));
      // freeze-5: any --exclude-places place is out of every tier too (its blocks get no share)
      const rows = [...EXCLUDE.map((e) => ({ place: e.place, county: e.county })), ...all.filter((r) => !basisCounties.has(r.county)).map((r) => ({ place: r.place, county: r.county }))];
      const sh = await placeSplitShares(DATA, [...rows, ...reached]);
      // freeze-5 (D-396 Minor 1, step 3): the opt-out against the tier exclusions plus the reached basis places; opt-out
      // rows inside towns outside every tier are dropped (those towns get no missing-middle share at all)
      const outM = new Set(rows.map((x) => municipality(x.place)));
      const optTierRows = optRows.filter((o) => !outM.has(municipality(o.place)));
      const optOut = optOutArg && optTierRows.length ? { rows: optTierRows, floor: optFloor, basisPlaces: reached.map((b) => b.place),
        outside: await optOutOutsideShares(DATA, optTierRows.map((x) => ({ place: x.place, county: x.county })), optFloor, [...rows, ...reached]) } : undefined;
      return { exclude: rows, outside: sh.outside, split: split ? { ...split, inside: sh.inside } : undefined, optOut,
        note: `D-381: missing middle under HB 2185 section 602(d) is split over the municipalities in a tier; blocks in the ${new Set(rows.map((r) => municipality(r.place))).size} municipalities outside every tier get no share${F5_DISTRICT_SHARE > 0 ? " (the district-reading share is a county-level sensitivity; districts keep the bill reading's split)" : ""}.${[...new Set(all.filter((r) => basisCounties.has(r.county)).map((r) => r.county))].length ? ` In ${[...new Set(all.filter((r) => basisCounties.has(r.county)).map((r) => r.county))].join(", ")} (a county with a D-229 basis place) the basis split is kept and the tier exclusion is not applied in the district split.` : ""}` };
    })() : undefined;
    const scenMain = tierSetup ? scen.filter((x) => x.id !== MMID) : scen;
    const out = districtIncrements({ shares, outside, exclude: DISTRICT_EXCLUDE, scenarios: scenMain, draws, baselineBalance2031: districtBaselineBalance2031, ...(split ? { split } : {}), ...(allocation ? { allocation } : {}), ...(optOutArg ? { optOut: optOutArg } : {}), ...(station ? { station } : {}),
      ...partSinkArg, drawsSink: (ch: "lower" | "upper", id: string, d: string, v: Float64Array) => { fiveDraws.set(`${ch}|${id}|${d}`, v); if (DISTRICT_DRAWS.has(id)) districtDraws.push({ ch, id, d, v: Float32Array.from(v) }); } });
    if (!haveBlocks && basisInRun.length) (out.allocation_basis as Record<string, unknown>).not_applied = "no 2020 block assignment in the data directory: whole-county ACS shares for the reached basis places (D-229)";
    // An accounting identity, not a test of the model: districts must add to the state draw by draw.
    if (tierSetup) {
      const mm = scen.filter((x) => x.id === MMID);
      const o2 = districtIncrements({ shares, outside: tierSetup.outside, exclude: tierSetup.exclude, scenarios: mm, draws, baselineBalance2031: districtBaselineBalance2031, ...(tierSetup.split ? { split: tierSetup.split } : {}), ...(allocation ? { allocation } : {}), ...(tierSetup.optOut ? { optOut: tierSetup.optOut } : {}),
        ...partSinkArg, drawsSink: (ch: "lower" | "upper", id: string, d: string, v: Float64Array) => { fiveDraws.set(`${ch}|${id}|${d}`, v); if (DISTRICT_DRAWS.has(id)) districtDraws.push({ ch, id, d, v: Float32Array.from(v) }); } });
      type DRow = { district: string; homes_added_five_year: Record<string, unknown>; balance_2027_2031?: Record<string, unknown> };
      for (const ch of ["lower", "upper"] as const) {
        const byD = new Map((o2[ch] as DRow[]).map((x) => [x.district, x]));
        for (const row of out[ch] as DRow[]) { const x = byD.get(row.district); if (!x) continue; row.homes_added_five_year[MMID] = x.homes_added_five_year[MMID]; if (x.balance_2027_2031 && row.balance_2027_2031) row.balance_2027_2031[MMID] = x.balance_2027_2031[MMID]; }
      }
      const c1 = out.checks as Record<string, Record<string, unknown>>, c2 = o2.checks as Record<string, Record<string, unknown>>;
      for (const k of Object.keys(c2)) if (c2[k] && typeof c2[k] === "object") c1[k] = { ...(c1[k] ?? {}), ...c2[k] };
      if (Array.isArray((out as { scenarios?: string[] }).scenarios)) (out as { scenarios: string[] }).scenarios.push(MMID);
      (out as Record<string, unknown>).hb2185_tiers_allocation_note = tierSetup.note;
      (out as Record<string, unknown>).hb2185_tiers_district_excluded_county_subdivisions = tierSetup.exclude.map((e) => e.place);
    }
    const failed = Object.entries((out.checks as { districts_sum_to_state_per_draw: Record<string, boolean> }).districts_sum_to_state_per_draw).filter(([, ok]) => !ok).map(([k]) => k)
      // E-176: a county whose district parts do not add to its draw in every draw fails that output too
      .concat(Object.entries(((out as { allocation_uncertainty?: { districts_sum_to_county_per_draw?: Record<string, boolean> } }).allocation_uncertainty?.districts_sum_to_county_per_draw) ?? {}).filter(([, ok]) => !ok).map(([k]) => k))
      .filter((k, i, all) => all.indexOf(k) === i);
    // D-239: a failed identity fails that output (scenario x chamber), with the reason; it never stops the state's run.
    const why = "districts do not add to the state total draw by draw, so this output's district figures are withheld (D-239)";
    for (const key of failed) {
      const [ch, id] = key.split(":") as ["lower" | "upper", string];
      for (const row of (out[ch] as { homes_added_five_year: Record<string, unknown>; balance_2027_2031?: Record<string, unknown> }[])) {
        row.homes_added_five_year[id] = { reached: null, homes_added_five_year: null, failed: why };
        if (row.balance_2027_2031 && id in row.balance_2027_2031) row.balance_2027_2031[id] = null; // the balance carries the same increment
      }
    }
    if (E181_ON) for (const ch of ["lower", "upper"] as const) for (const row of (out[ch] as { homes_added_five_year: Record<string, { homes_added_five_year: unknown } | undefined>; balance_2027_2031?: Record<string, unknown>; baseline_homes_permitted_five_year?: unknown }[])) {
      // E-181: the baseline is reported as its own district field, not as a scenario or a balance column
      row.baseline_homes_permitted_five_year = row.homes_added_five_year[E181_BASELINE]?.homes_added_five_year ?? null;
      // D-336: P10 and P90 from the split of the D-336 range draws, P50 freeze-3's
      const alt = row.homes_added_five_year[E181_BASELINE_D336]?.homes_added_five_year as YR | null | undefined;
      const f3 = row.baseline_homes_permitted_five_year as YR | null;
      if (alt && f3) row.baseline_homes_permitted_five_year = { ...f3, p10: alt.p10, p90: alt.p90 };
      else if (E181_BASELINE_D336 in row.homes_added_five_year && f3) row.baseline_homes_permitted_five_year = null; // no D-336 range: withheld
      delete row.homes_added_five_year[E181_BASELINE];
      delete row.homes_added_five_year[E181_BASELINE_D336];
      if (row.balance_2027_2031) { delete row.balance_2027_2031[E181_BASELINE]; delete row.balance_2027_2031[E181_BASELINE_D336]; }
    }
    if (E181_ON) (out as { scenarios: string[] }).scenarios = (out as { scenarios: string[] }).scenarios.filter((x) => x !== E181_BASELINE && x !== E181_BASELINE_D336);
    // D-318: each district's homes by year, with the split's own per-draw weights (cli/yearly-outputs.ts), checked against
    // the district's five-year draws and published figure; the bill line = district current path + increment, per draw.
    const yearly = timed("yearly district outputs", () => {
      const allocate: Allocate = (sh, sc, sink) => {
        districtIncrements({ shares: sh, outside, exclude: DISTRICT_EXCLUDE, scenarios: sc, draws, ...(split ? { split } : {}), ...(allocation ? { allocation } : {}), ...(optOutArg ? { optOut: optOutArg } : {}), ...(station ? { station } : {}), drawsSink: sink });
      };
      const allocateTier: Allocate = (sh, sc, sink) => {
        districtIncrements({ shares: sh, outside: tierSetup!.outside, exclude: tierSetup!.exclude, scenarios: sc, draws, ...(tierSetup!.split ? { split: tierSetup!.split } : {}), ...(allocation ? { allocation } : {}), ...(tierSetup!.optOut ? { optOut: tierSetup!.optOut } : {}), drawsSink: sink });
      };
      type Row = { district: string; homes_added_five_year: Record<string, { reached: boolean | null; homes_added_five_year: YR | null } | undefined>; baseline_homes_permitted_five_year?: YR | null };
      const rowsOf = (ch: "lower" | "upper") => new Map((out[ch] as Row[]).map((x) => [x.district, x]));
      const rows = { lower: rowsOf("lower"), upper: rowsOf("upper") };
      const failedSet = new Set(failed);
      const dcheck = new YearlyCheck(); // kept with the block, so a live run that loads it from the cache still reports it
      const res: Record<"lower" | "upper", Record<string, Record<string, unknown>>> = { lower: {}, upper: {} };
      for (const ch of ["lower", "upper"] as const) for (const x of shares[ch]) res[ch][x.district] = { scenarios: {} };
      const baseScen = scen.find((x) => x.id === E181_BASELINE);
      const baseY = baseScen ? districtYearDraws({ shares, outside, inside: split?.inside, scenario: baseScen, draws, allocate }) : undefined;
      const altScen = scen.find((x) => x.id === E181_BASELINE_D336); // D-336 range draws
      const altY = altScen ? districtYearDraws({ shares, outside, inside: split?.inside, scenario: altScen, draws, allocate }) : undefined;
      if (baseY) for (const ch of ["lower", "upper"] as const) for (const [dist, y] of baseY[ch]) {
        const pub = rows[ch].get(dist)?.baseline_homes_permitted_five_year;
        const ay = altY?.[ch].get(dist);
        res[ch][dist]!.current_law = failedSet.has(`${ch}:${E181_BASELINE}`) || (altY && (!ay || failedSet.has(`${ch}:${E181_BASELINE_D336}`))) ? null
          : dcheck.unit("districts:current_law", `${ch} ${dist} current law`, y, { five: fiveDraws.get(`${ch}|${E181_BASELINE}|${dist}`), published: pub ?? null,
            ...(ay ? { alt: ay, altFive: fiveDraws.get(`${ch}|${E181_BASELINE_D336}|${dist}`) } : {}) });
      }
      for (const sx of scen) {
        if (sx.id === E181_BASELINE || sx.id === E181_BASELINE_D336) continue;
        const tier = tierSetup && sx.id === MMID;
        const y = tier ? districtYearDraws({ shares, outside: tierSetup!.outside, inside: tierSetup!.split?.inside, scenario: sx, draws, allocate: allocateTier })
          : districtYearDraws({ shares, outside, inside: split?.inside, scenario: sx, draws, allocate });
        for (const ch of ["lower", "upper"] as const) for (const [dist, yd] of y[ch]) {
          const h = rows[ch].get(dist)?.homes_added_five_year[sx.id];
          const sc = res[ch][dist]!.scenarios as Record<string, unknown>;
          if (failedSet.has(`${ch}:${sx.id}`) || !h || h.reached === null) { sc[sx.id] = { withheld: why }; continue; }
          const add = dcheck.unit("districts:added", `${ch} ${dist} ${sx.id}`, yd, { five: fiveDraws.get(`${ch}|${sx.id}|${dist}`), published: h.homes_added_five_year });
          const b = baseY?.[ch].get(dist);
          const ab = altY?.[ch].get(dist);
          const wr = b && res[ch][dist]!.current_law ? dcheck.unit("districts:with_reform", `${ch} ${dist} ${sx.id} with reform`, plusYears(b, yd), ab ? { alt: plusYears(ab, yd) } : {}) : undefined;
          sc[sx.id] = { reached: h.reached, added_by_year: add.by_year, added_five_year_from_years: add.five_year_from_years,
            ...(wr ? { with_reform_by_year: wr.by_year, with_reform_five_year_from_years: wr.five_year_from_years } : {}) };
        }
      }
      const list = (ch: "lower" | "upper") => Object.entries(res[ch]).map(([district, v]) => ({ district, ...("current_law" in v ? { current_law: v.current_law } : {}), scenarios: v.scenarios }));
      return { lower: list("lower"), upper: list("upper"),
        ...(baseY ? {} : { current_law: "not available: the run splits no current-law homes by district (E-181 off)" }), checks: dcheck.result() };
    });
    return { di: { ...out, ...(failed.length ? { failed_outputs: failed.map((k) => ({ output: k, reason: why })) } : {}), ...(Object.keys(notSplit).length ? { not_split: notSplit } : {}) }, yearly };
  })()) ?? null);
    liveStatus.district_increments = r.status;
    return r.value ?? undefined;
  })();
  const districtYearly = districtIncrementsBlock?.yearly;
  // Paul (2026-11-30): while the rail stop layer is missing, a district the transit scenario does not reach (zero in every
  // draw, so no station area in the data) reads RAIL_NOT_AVAILABLE with no figure, not 0 homes.
  type DiRow = { homes_added_five_year: Record<string, { reached: boolean; homes_added_five_year: unknown; not_available?: string }> };
  const districtIncrementsOut = districtIncrementsBlock?.di && RAIL_MISSING
    ? (() => {
      const di = districtIncrementsBlock.di as Record<string, unknown> & { lower?: DiRow[]; upper?: DiRow[] };
      const fix = (rows?: DiRow[]) => rows?.map((d) => {
        const h = d.homes_added_five_year.tod_benchmark;
        return h && (!h.reached || todNoFigure) ? { ...d, homes_added_five_year: { ...d.homes_added_five_year, tod_benchmark: { reached: false, homes_added_five_year: null, not_available: RAIL_NOT_AVAILABLE } } } : d;
      });
      return { ...di, lower: fix(di.lower), upper: fix(di.upper) };
    })()
    : districtIncrementsBlock?.di;
  // D-318 (Paul 2026-11-05): yearly outputs for the state, counties, districts and economies, from the run's own draws.
  const yearlyOut = timed("yearly outputs", () => {
    const yList = [adu, middle, parking, tod, fees, ...(feesLocal ? [feesLocal] : []), ...(aduAll ? [aduAll] : [])].filter((x) => x.countyYearDraws);
    const bY = stateYears(baseline.countyYearDraws!, years.length, draws);
    const B3 = baseline.d336 ?? baseline.e200; // range-layer draws (absent: freeze-5 ranges)
    // D-341: with D-336 the state's ranges stayed freeze-3's; E-200 (D-441): the state's own widened draws
    const SA = baseline.e200;
    const cur = ycheck.unit("state:current_law", "state current law", bY, { five: baseline.stateTotalDraws, published: roundRange(baseline.state.total),
      ...(SA ? { alt: SA.stateYearDraws, altFive: SA.stateTotalDraws } : {}) });
    const pair = (fam: string, label: string, base: Float64Array[], inc: Float64Array[], five: { inc?: ArrayLike<number>; withReform?: ArrayLike<number>; altWithReform?: ArrayLike<number> }, published: YR, altBase?: Float64Array[]) => {
      const add = ycheck.unit(`${fam}:added`, label, inc, { five: five.inc, published });
      const wr = ycheck.unit(`${fam}:with_reform`, `${label} with reform`, plusYears(base, inc), { five: five.withReform,
        ...(altBase ? { alt: plusYears(altBase, inc), ...(five.altWithReform ? { altFive: five.altWithReform } : {}) } : {}) });
      return { added_by_year: add.by_year, added_five_year_from_years: add.five_year_from_years, with_reform_by_year: wr.by_year, with_reform_five_year_from_years: wr.five_year_from_years };
    };
    const state = { current_law: cur, scenarios: Object.fromEntries(yList.map((x) => [x.scenario,
      pair("state", `state ${x.scenario}`, bY, x.stateYearDraws ?? stateYears(x.countyYearDraws!, years.length, draws), { inc: x.stateTotalDraws, withReform: addDraws(baseline.stateTotalDraws, x.stateTotalDraws), ...(SA ? { altWithReform: addDraws(SA.stateTotalDraws, x.stateTotalDraws) } : {}) }, roundRange(x.state.total), SA?.stateYearDraws)])) };
    const counties = baseline.counties.map((c, i) => {
      const cy = baseline.countyYearDraws![i]!;
      return { geoid: c.geoid, name: c.name,
        current_law: ycheck.unit("counties:current_law", `county ${c.geoid} current law`, cy, { five: baseline.countyTotalDraws?.[i], published: roundRange(c.total),
          ...(B3?.countyYearDraws ? { alt: B3.countyYearDraws[i]! } : {}) }),
        scenarios: Object.fromEntries(yList.map((x) => {
          const j = x.counties.findIndex((k) => k.geoid === c.geoid);
          return [x.scenario, j < 0 ? null : pair("counties", `county ${c.geoid} ${x.scenario}`, cy, x.countyYearDraws![j]!, { inc: x.countyTotalDraws?.[j] }, roundRange(x.counties[j]!.total), B3?.countyYearDraws?.[i])];
        })) };
    });
    const { checks: districtChecks, ...districts } = districtYearly ?? { checks: undefined };
    const checks = { state_counties_economies: ycheck.result(), ...(districtChecks ? { districts: districtChecks } : {}) };
    return {
      decision: "D-318", years,
      method: "Per year of the five-year window, from the run's simulation draws (no model change): P10, P50 and P90 of each year's draws for the current path (current law), the homes each scenario adds, and the scenario's line (with_reform). The line's range comes from the draws: per draw, the scenario path is the current path plus the increment, whose draws are the per-draw difference between the scenario path and the current path (paired draws); its percentiles are taken over the draws, never by stacking medians. Counties: the baseline's and each scenario's county draws. Districts: the district split's own per-draw weights (cli/district-increments.ts, unchanged) applied to each year of each county's draws (cli/yearly-outputs.ts). Medians by year do not add to the five-year median; the draws do (checks)." + (baseline.d336 ? ` D-336: every P50 is from the freeze-3 draws (byte for byte), every P10 and P90 of the current path and the scenario line from the D-336 range draws (the same years, with the increments added draw by draw); the added homes keep the freeze-3 draws. ${D336_LABEL}` : ""),
      history: HISTORY_NOTE,
      scope: "State and counties: the scenarios in `scenarios` and adu_all_types_scenario when run. Districts: every scenario district_increments splits. Economies: statewide, for each condition of economy_conditions.",
      state, counties,
      districts: districtYearly ? districts : "not available: the run has no district split",
      economies: ECON ? { conditions: econYearly, counties_and_districts: "not available: the runs carry county and district figures for the chosen economy only, so there is no five-year total under the other conditions to check years against" }
        : "not run: economy conditions need --economy",
      checks: { pass: checks.state_counties_economies.pass && (!districtChecks || districtChecks.pass), ...checks },
    };
  });
  // --- D-387 F5 lever records: settings, labels, disclosures and limits, written only away from official settings.
  const rangeOf = (x: Float64Array) => roundTo3(range(x));
  const approvalJson = F5_APPROVAL ? (() => {
    const e = approvalFor(withF5(params, draws), draws, treasuryForProjects);
    return { by_right: e.byRight, design_standards: e.design, ...(e.approvalOdds !== undefined ? { approval_odds: e.approvalOdds, ...(e.approvalOdds === 1 ? { note: "odds 1: the neutral check run of docs/f5-wiring/E.md, outside the app's range 0.5 to 0.95" } : {}) } : {}),
      ...(e.designCostPremium !== undefined ? { design_cost_premium: e.designCostPremium } : {}),
      extra_months_plain_lots: rangeOf(e.plain.extraMonths), extra_months_reviewed_lots: rangeOf(e.reviewed.extraMonths),
      cost_ratio_plain_lots: rangeOf(e.plain.costRatio), premium_add_plain_lots: rangeOf(e.plain.premiumAdd),
      ...(e.deterrence ? { deterrence: rangeOf(e.deterrence) } : {}), ...(e.reviewShare ? { review_share: rangeOf(e.reviewShare) } : {}),
      label: APPROVAL_PROCESS_EVIDENCE_LABEL,
      disclosure: { ...(F5_HEARING ? { by_right: registerDisclosure("by_right") } : {}), ...(F5_REVIEW ? { design_standards: registerDisclosure("design_standards") } : {}) },
      limits: ["Risk channel likely runs low: the premium add is the register's bounded form; a strict reverse of the approval clock is larger. Bias: under on the loss.",
        "Months now are the single-family building-permit mean for every prototype: likely overstates the hearing effect for missing middle and understates it for ADUs.",
        "One statewide review share: likely understates the review loss, since case-by-case review is more common in denser, higher-value towns.",
        "Approval odds act on the yearly rate (denied owners apply again): leans over on hearing output, so under on the hearing's loss.",
        "ADUs: the whole loss is charged to the bill line; current-law ADUs stay at their by-right figure."],
      published_comparison: "none available" };
  })() : undefined;
  const f5AduJson = {
    ...(F5_ADU_RULES ? { adu_rules: { adu_per_lot: F5_ADU_PER_LOT ?? 1, owner_occupancy: F5_OWNER ?? "barred",
      labels: [aduRulesEvidenceLabel("adu_per_lot", F5_ADU_PER_LOT ?? 1), aduRulesEvidenceLabel("owner_occupancy", F5_OWNER ?? "barred")].filter((x): x is string => !!x),
      disclosure: { ...(F5_ADU_PER_LOT !== undefined ? { adu_per_lot: ADU_RULES_DISCLOSURE.adu_per_lot } : {}), ...(F5_OWNER ? { owner_occupancy: ADU_RULES_DISCLOSURE.owner_occupancy } : {}) },
      ...(F5_ADU_PER_LOT === 2 ? { limits: ADU_RULES_LIMITS.adu_per_lot } : {}),
      ...(F5_OWNER ? { owner_rule_readings: OWNER_RULE_READINGS, family_only_rules: "the 12 Pennsylvania towns that allow family occupancy only fall under HB 2186 section 6305(11), a separate clause this lever leaves alone" } : {}),
      ...(F5_ADU_PER_LOT === 2 && aduAll ? { checks: (() => {
        // H check 5: five-year ADUs on the shared ledger at most 2 x lots with room (detached and attached) and at most the
        // eligible lots (conversions), per county and draw
        const ac = aduCounties(), P = aduAll.parts as Record<string, { countyYearDraws?: Float64Array[][] }>;
        const sum = (names: string[], i: number, d: number) => names.reduce((t, n) => t + (P[n]?.countyYearDraws?.[i]?.reduce((u, x) => u + x[d]!, 0) ?? 0), 0);
        const yardN = Object.keys(P).filter((n) => n === "detached" || /attached/.test(n)), convN = Object.keys(P).filter((n) => /conversion/.test(n));
        let yardOk = true, convOk = true;
        for (let i = 0; i < contexts.length; i++) for (let d = 0; d < draws; d++) {
          if (sum(yardN, i, d) > 2 * lotsWithRoom(ac[i]!, aduRef, d) + 1e-6) yardOk = false;
          if (sum(convN, i, d) > (ac[i]!.eligibleLotsDraws?.[d] ?? ac[i]!.sfDetached) + 1e-6) convOk = false;
        }
        return { detached_and_attached_at_most_2_x_lots_with_room: yardOk, conversions_at_most_eligible_lots: convOk, parts: { yard: yardN, conversions: convN } };
      })() } : {}) } } : {}),
    ...(F5_SETBACKS ? { setbacks: { setting: F5_SETBACKS, room_factor_by_density_class: Object.fromEntries([...(gByClass ?? new Map<string, Float64Array>())].map(([k, g]) => [k, rangeOf(g)])),
      applies_to: "ADU runs only (lots with room for a detached or attached ADU); California's reference room share and every other scenario unchanged",
      checks: { room_share_times_g_at_most_1: aduCounties().every((c) => !c.roomShareDraws || c.roomShareDraws.every((x) => x <= 1 + 1e-12)), california_reference_room_share: aduRef.roomShare ?? null },
      label: ASSUMPTION_DRIVEN_LABEL, disclosure: registerDisclosure("setbacks") } } : {}),
    ...(approvalJson ? { approval_process: approvalJson } : {}),
  };
  const f5MiddleJson = {
    ...(F5_STORIES !== undefined ? (() => {
      const a = storiesCache.get(get(params, "mm_units_per_project"));
      return { max_stories: { stories: F5_STORIES, homes_per_project_factor_by_density_class: a ? Object.fromEntries(contexts.map((c, i) => [c.densityClass!, rangeOf(a.storiesFactor[i]!)])) : {},
        ...(a?.storyCostFactor ? { taller_form_cost_factor: rangeOf(a.storyCostFactor), share_of_projects_using_the_extra_height_by_density_class: Object.fromEntries([...a.shareByClass].map(([k, x]) => [k, rangeOf(x)])),
          share_of_county_draws_taking_the_taller_form: middle.storyHeightUsedShare !== undefined ? Number(middle.storyHeightUsedShare.toFixed(4)) : null, single_stair_stories: SINGLE_STAIR_STORIES } : {}),
        rule: "a height permission never lowers homes: above 3 stories each county and draw takes the better of the 3-story form and the taller form (D-382)",
        checks: (() => {
          // F checks 3: the taller form's cost factor is exactly 1 + premium + stair (single_stair off) or 1 + premium (single
          // stair at the height or above); homes per project u x k never above maxUnits and non-decreasing from 1 to 4 stories
          const lf = withF5(params, draws), maxU = v(bench, "middle_max_units"), minU = v(bench, "middle_min_units"), units = get(lf, "mm_units_per_project");
          const hp = Float64Array.from({ length: draws }, (_, d) => Math.min(maxU, Math.max(minU, Math.round(units[d]!))));
          const byStories = [1, 2, 3, 4].map((st) => new Map((["rural", "suburban", "urban"] as const).map((k) => [k, storiesFactorDraws(lf, k, st, hp, draws)])));
          let le = true, nd = true;
          for (const k of ["rural", "suburban", "urban"] as const) for (let d = 0; d < draws; d++) {
            const h = byStories.map((m) => homesPerProject(hp[d]!, m.get(k)![d]!, maxU));
            if (h.some((x) => x > maxU + 1e-12)) le = false;
            if (h.some((x, i) => i > 0 && x < h[i - 1]! - 1e-12)) nd = false;
          }
          const a = storiesCache.get(get(params, "mm_units_per_project"));
          const exact = !a?.storyCostFactor || Array.from(a.storyCostFactor).every((x, d) => {
            const prem = get(lf, "f4_cost_premium_above_3_stories")[d]!, stair = get(lf, "ss_cost_saving_share")[d]!;
            return Math.abs(x - (SINGLE_STAIR_STORIES !== null && SINGLE_STAIR_STORIES >= F5_STORIES! ? 1 + prem : 1 + prem + stair)) < 1e-12;
          });
          return { taller_form_cost_factor_exact: exact, homes_per_project_at_most_max_units: le, homes_per_project_non_decreasing_1_to_4: nd };
        })(),
        label: ASSUMPTION_DRIVEN_LABEL, disclosure: registerDisclosure("max_stories") } };
    })() : {}),
    ...(approvalJson ? { approval_process: approvalJson } : {}),
    ...(F5_REACH === "hb2185" ? { reach_population: reachOut } : {}),
  };
  // D-387 (lane U/F): every run records every lever setting and its lever-grid key (GLASSBOX_GRID_KEY, set by
  // app/scripts/lever-grid.ts), and California's reference room share (setbacks never move it).
  const leverSettings = {
    adu_per_lot: F5_ADU_PER_LOT ?? 1, owner_occupancy: F5_OWNER ?? "barred", setbacks: F5_SETBACKS ?? OFFICIAL_SETBACKS, max_stories: F5_STORIES ?? OFFICIAL_STORIES,
    parking_per_home: F5_PARKING_CAP ?? 0, fee_amount: v(bench, "fee_baseline_per_unit_usd"), reach_population: F5_REACH ?? "statewide", ...(F5_REACH === "hb2185" ? { reach_district_share: F5_DISTRICT_SHARE } : {}),
    tod_frequency: F5_TOD ?? "15", by_right: F5_HEARING ? "hearing" : "by_right", ...(F5_HEARING ? { relief_odds: F5_ODDS ?? RELIEF_APPROVAL_ODDS_SETTING.central } : {}),
    design_standards: F5_REVIEW ? "local_review" : "objective", ...(F5_REVIEW ? { design_premium: F5_PREMIUM ?? DESIGN_COST_PREMIUM_SETTING.central } : {}),
    min_lot_size: values["lot-size-cap"]?.startsWith("pa_cap_") ? Number(values["lot-size-cap"].slice(7)) : "none",
    single_stair: values["single-stair"]?.startsWith("pa_whatif_") ? Number(values["single-stair"].slice(10)) : "off",
    opt_out: F5_OPT ?? "none", ...(F5_OPT ? { opt_out_share: F5_OPT_SHARE ?? 0.25, floor_credit: optFloor, opt_out_seed: F5_OPT_SEED, ...(F5_OPT_WEIGHT !== undefined ? { opt_out_weight: F5_OPT_WEIGHT } : {}) } : {}),
    grid_key: process.env.GLASSBOX_GRID_KEY ?? null, california_reference_room_share: aduRef.roomShare ?? null,
  };
  const out = {
    run_id: id,
    lever_settings: leverSettings,
    reproduce: {
      settings: SETTINGS, // D-252: "production", or the override stamp
      command,
      panel_flags: PANEL_FLAGS,
      model_code_sha256: codeHash.digest("hex").slice(0, 16),
      ...(WITHDRAWALS ? { input_withdrawals: { ...WITHDRAWALS, tables: [...withdrawnTables()], feeds: [...withdrawnFeeds()] } } : {}),
      ...(DISTRICT_BASIS.length ? { district_basis_places: DISTRICT_BASIS.map((b) => `${b.place}:${b.county}`) } : {}),
      assumptions_versions: [...files.map((f) => f.version), ...(cbrFile ? [cbrFile.version] : []), ...(lscFile ? [lscFile.version] : [])],
      data_mode: provenance.mode,
      data_versions: provenance.sources.map((s) => ({ source: s.id, version: s.version, fetched_at: s.fetched_at, table_sha256: s.output_sha256 })),
      optional_tables: { frequent_bus_stops: freqTableRecord }, // D-247
      note: "Live downloads can change when publishers revise data; the table checksums show whether yours match.",
    },
    method: { baseline: baseline.method, scenarios: scen.version },
    ...(RAIL_ONLY_TOD ? { tod_rail_only: { label: "TOD counted rail stations only: the frequent-bus-stop table was missing (--allow-rail-only-tod); not a published run", decision: "D-247" } } : {}),
    assumptions_versions: files.map((f) => f.version),
    state_fips: stateFips,
    ...(asOf ? { as_of: { case_id: asOf.case_id, date: asOf.as_of_date, refit: REFIT, last_year: asOf.last_year,
      tables_not_real_time: Object.fromEntries(Object.entries(asOf.tables).filter(([, t]) => t.status !== "real_time").map(([k, t]) => [k, `${t.status}: ${t.note}${NO_ADU.on && k === "ca_adu_county_year" ? " (not read: --fresh-without-adu, D-275)" : ""}`])),
      not_run: "demographics (projection inputs postdate the cutoff)",
      ...(NO_ADU.on ? { adu_component: noAduStamp(NO_ADU) } : {}),
      refit_assumptions: Object.fromEntries(overlayIds.map((id) => [id, "replaced or added by the refit overlay"])),
      fits_used_as_is: [
        "assumptions/*.yaml apart from the overlay's ids: tuned through Stage B, partly on data after the cutoff",
        "validation/eligible_lots_validation.json and eligible_lots_truth.json: today's parcel counts",
        "validation/zoning_siblings.json and zoning_validation.json: today's zoning layers",
        "today's dollar costs (e.g. adu_all_in_cost_per_sqft_ca, builder cost floor) against the as-of release's rents and values; ratio calibrations cancel part of this",
        "Treasury FIO 2022 insurance premiums (no 2022→2024 trend applied as of a past date; E-136)",
        ...(aduLawInForce(stateFips) ? [`state ADU law in force today (${ADU_CURRENT_LAW[stateFips]!.label}), not the law on the as-of date`] : []),
        ...(ADU_CURRENT_LAW[stateFips] && !aduLawInForce(stateFips) ? [`state ADU law (${ADU_CURRENT_LAW[stateFips]!.label}) not applied: it took effect ${ADU_CURRENT_LAW[stateFips]!.inForceFrom}, after the as-of date (D-101)`] : []),
      ] } } : {}),
    ...(placeOut ? { place: placeOut } : {}),
    ...(scoreYearsOut ? { score_years: scoreYearsOut } : {}),
    ...(aduTypes.length ? { adu_types_variant: {
      method: "ADU types the benchmark leaves out (D-076): garage conversions, interior conversions or junior ADUs, and attached additions, each with its own size, cost per sq ft and rent relative to the detached benchmark, the share of single-family lots where it is possible (conversions need no yard room), and a level fitted on its share of California's all-type ADU permits (UC Berkeley CCI 2021 owner survey; EIA RECS 2020). Increments over the baseline, net of substitution. Not part of the contest benchmark. Hazard cost multipliers (D-440, E-199): garage and interior conversions build no new structure or roof, so they leave out the wind, seismic and snow add-ons (here and at the California reference) and keep flood, cold-climate and wildfire; attached additions keep every add-on, as new construction. Outside California the benchmark's transfer factor applies to every type in the same draw (kept under D-440: no openly licensed out-of-state evidence separates the types, and one shared draw keeps the all-type range at least as wide as independent draws would). The detached benchmark is fitted on the detached share of permits (E-054), so benchmark + other types covers all ADU types once.",
      components: Object.fromEntries(aduTypes.map((r) => [r.scenario, { five_year_total: roundRange(r.state.total) }])),
      other_types_five_year_total: roundRange(range(otherTypesDraws)),
      all_types_five_year_total: { ...roundRange(range(allTypesDraws)), note: "detached benchmark + other types, summed draw by draw" },
    } } : { adu_types_variant: { status: "not run as of a past date: the type shares are post-2017 evidence (set them in the case overlay to run it)" } }),
    ...(aduAll ? { adu_all_types_scenario: { ...scenarioJson(aduAll), label: "All ADU types (detached + garage conversions + interior conversions + attached additions)", decision: "D-175",
      parts: Object.fromEntries(Object.entries(aduAll.parts).map(([k, r]) => [k, roundRange(r.state.total)])),
      parts_on_shared_lots: Object.fromEntries(Object.entries(aduAll.parts).map(([k, r]) => [k, { five_year_total: totalQ(r.state.total, r.stateTotalDraws) }])), // D-292: with the draws' quantiles, like every published line
      parts_standalone: { detached: roundRange(adu.state.total), ...Object.fromEntries(aduTypes.map((r) => [r.scenario, roundRange(r.state.total)])), note: "each type run alone (its own lots), for comparison; the package does not add these" },
      method: "The ADU benchmark (detached, at least 600 sq ft) and the ADU-types variant (D-076, E-053) on one shared lot ledger per county and draw (D-288, Phase B; model/src/siteInventory.ts): every lot is counted once and takes at most one ADU; each type keeps its own production rate and competes for the untouched lots it can use (detached and attached additions on lots with room, conversions on the share of eligible lots where each is possible, independent of room and of each other), with no payoff ranking. The detached benchmark is fitted on the detached share of California's ADU permits (E-054), so each type is counted once. Until D-288 the types were summed draw by draw (D-175). Sensitivity panel and decisive assumption: the detached benchmark's.",
      limits: [
        aduAll.attachedLots ? "Attached one-family lots (rowhouses and twins, ACS B25024) are a second lot pool (D-440): interior conversions where the home has a basement, garage conversions where it has a garage, attached additions and detached ADUs only on lots of 1/8 acre or more (AHS 2015 to 2023, Middle Atlantic, by AHS geography; Pittsburgh-area counties take the division's other-metro shares); uptake there is the detached level times a judgment ratio (adu_attached_lot_uptake_ratio). Where the run excludes municipalities, the attached lots take the county's detached reach share. The attached-lot counts are the ACS counts as published, with no county draws and no setbacks setting (the detached lots draw their count error from parcel truth, which attached lots have none of, and their room comes from AHS lot sizes, which a setbacks setting does not move), so their ranges are too narrow on that count. The AHS garage share includes carports, which cannot be converted (overstates garage conversions)." : "Counts single-family detached lots only (the bill's reach, or the run's setting): attached one-family lots are not ADU lots in this run.",
        ADU_CAP ? `The house-size limit (${ADU_SIZE_CAPS[ADU_CAP].citation}) takes lots where a municipality may cap the priced unit out for that type, in the share of towns that tie a cap to the house (adu_house_cap_town_share); smaller units on those lots are not priced (understates slightly). House floor areas are AHS size bands, linear within a band.${ADU_SIZE_CAPS[ADU_CAP].basementOrAtticExemptTypes.length ? " Interior conversions are exempt only in the AHS basement share (the whole basement floor the bill allows); attic conversions cannot be separated and take the cap (understates slightly); main-floor conversions and junior ADUs take it." : " The bill has no basement or attic exemption, so interior conversions take the cap."}` : "No house-size limit is applied in this run.",
        "Garage and interior conversions leave out the wind, seismic and snow hazard add-ons; outside California every ADU type takes the same transfer-factor draw (D-440).",
      ].join(" "),
      ...(aduAll.attachedLots ? { attached_lots: { decision: "D-440", experiment: "E-199", lots: Math.round(attachedPool().homes.reduce((a, b) => a + b, 0)), source: "ACS 2020-2024 B25024 one-unit attached; AHS shares in assumptions/adu_lot_stock.json",
        five_year_total: totalQ(aduAll.attachedLots.total.state.total, aduAll.attachedLots.total.stateTotalDraws),
        parts: Object.fromEntries(Object.entries(aduAll.attachedLots.parts).map(([k, r]) => [k, { five_year_total: totalQ(r.state.total, r.stateTotalDraws) }])),
        counties: aduAll.attachedLots.total.counties.map((c) => ({ geoid: c.geoid, five_year_total: roundRange(c.total) })),
        ahs_geography: Object.fromEntries(contexts.map((c) => [c.geoid, lotStockGeo(c.geoid, "attached")])) } } : {}),
      ...(ADU_CAP ? { size_limit: { decision: "D-440", experiment: "E-199", rule: ADU_SIZE_CAPS[ADU_CAP], parameters_file: ADU_LOTS_PARAMS, town_share: roundTo3(range(get(aduLotsDraws!, "adu_house_cap_town_share"))) } } : {}),
      ...(Object.keys(aduAll.e199Checks).length ? { checks_e199: aduAll.e199Checks } : {}) } } : {}),
    ...(exclusionOut ? { excluded_places: exclusionOut } : {}),
    ...(localTowns && TRACKER ? { local_implementation: {
      tracker: TRACKER_PATH, label: TRACKER.label, decision: "D-109",
      municipalities_tracked: TRACKER.municipalities.length,
      status_counts: Object.fromEntries(["adopted", "partial", "not_adopted", "unknown"].map((k) => [k, TRACKER.municipalities.filter((t) => t.adu.status === k).length])),
      share_of_state_sf_detached_tracked: Number((TRACKER.municipalities.reduce((a, t) => a + t.sf_detached, 0) / Object.values(TRACKER.county_sf_detached).reduce((a, x) => a + x, 0)).toFixed(4)),
      share_of_state_sf_detached_known_status: Number((TRACKER.municipalities.filter((t) => t.adu.status !== "unknown").reduce((a, t) => a + t.sf_detached, 0) / Object.values(TRACKER.county_sf_detached).reduce((a, x) => a + x, 0)).toFixed(4)),
      applies_to: ["adu_benchmark (and ADU types): increment over each town's current rules"],
      not_applied: { missing_middle_benchmark: "duplex status recorded only; single-family-only zoning shares come from zoning layers (D-045)", fees: "recorded only; ADU costs are all-in survey costs", permit_timelines: "recorded only" },
      method: "Per county: share already in force = Σ tracked towns' weight × credit (adopted 1, partial local_adu_partial_credit, not adopted 0) × parking factor × owner factor + untracked or unknown lots × local_adu_unknown_in_force; the ADU increment is the benchmark × (1 − that share).",
    } } : {}),
    ...(lotSize ? { min_lot_size_scenario: { ...scenarioJson(lotSize), reference_county: lotSize.reference,
      method: "E-071 (off by default): missing middle's adoption mechanism and pro forma with the lot-size inputs (ls_* from the refit overlay): an owner or builder buys a house at the county median value × a land factor, splits the lot and builds u small-lot homes (net u − 1); the reference county's small-lot rate per 1,000 eligible lots, anchored to its share that pencils and shifted by this county's yield relative to the reference; eligible lots × ls_eligible_share (the place's county: ls_place_eligible_share when given); hazard costs and insurance relative to the reference; eligible lots not rescaled by lot room (the rate is per eligible lot); no homes in the first ls_delay_years reported years. With the reference equal to the county, today's rates and the default cost drift, the anchor and pro forma cancel and the rate passes through.",
      gross_homes_net_of_substitution_five_year: roundRange(range(Float64Array.from({ length: draws }, (_, d) => lotSize.grossNetOfSubstitutionCountyTotalDraws.reduce((t, c) => t + c[d]!, 0)))) } } : {}),
    ...(commercial ? { commercial_by_right_scenario: { ...scenarioJson(commercial), variant: commercial.variant, label: COMMERCIAL_VARIANTS[commercial.variant].label,
      register_ids: COMMERCIAL_VARIANTS[commercial.variant].register, parameters_file: CBR_PARAMS, parcel_ratio_parameter: commercial.ratioId,
      ...(commercial.notEstimated.length ? { counties_not_estimated: commercial.notEstimated } : {}),
      commercial_parcels_total: roundRange(commercial.parcelsTotal), florida_rate_homes_per_commercial_parcel_per_year: { p10: Number(commercial.ratePerParcel.p10.toFixed(5)), p50: Number(commercial.ratePerParcel.p50.toFixed(5)), p90: Number(commercial.ratePerParcel.p90.toFixed(5)) },
      anchor: commercial.anchor, other_variants: commercial.others, plausibility_checks_by_draw: commercial.checks,
      market_factor_by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, factor: roundTo2(commercial.marketFactor[i]!), factor_with_discretionary_approval: roundTo2(commercial.factorNoM4[i]!) })),
      ...(stateFips !== FLORIDA_FIPS ? { what_if: `a what-if run: the variant's terms are applied statewide and this state's own law, if any, is not encoded (New Hampshire's HB 631 is secondary only in the statute register)` } : {}),
      not_additive: "do not add to the TOD benchmark: commercial parcels near rail stops are in both",
      method: "E-078 (off by default; levers/commercial_land_by_right.yaml): M1 commercial parcels = ACS homes × commercial parcels per 1,000 homes (count queries; validation/commercial_parcels.json); M5 Florida's Live Local homes under construction in its first 2.75 years ÷ the ramp over those years ÷ Florida's commercial parcels = a mature yearly rate per parcel, ramped in over cbr_ramp_years; market factor as the TOD benchmark: the share of Florida's anchor projects that still pencil at this county's mid-rise yield (rent, opex, hazard costs and insurance) relative to Florida's, capped at 1; M3 the variant's set-aside lowers rent on the set-aside share (Florida's own 40% is in the anchor); M4 approval months (administrative when by right, vg_approval_months_sf otherwise) carry interest on land and predevelopment spending; × demand absorption × (1 − cbr_substitution_share).",
      limits: "Not modeled: which parcels owners redevelop; TX SB 840's coverage limits (cities > 150,000 in counties > 300,000) and exclusions (heavy industrial, airports); ME LD 997 (units within existing buildings, from 2027-07-01); parking terms; Florida's separate property-tax exemption (s. 196.1978, in the anchor's observed rate, not transferred); SB 6's labor standards and denial risk; office-to-residential conversion (a separate lever)." } } : {}),
    ...(lotCap ? { lot_size_cap_scenario: { ...scenarioJson(lotCap), variant: lotCap.variant, label: LOT_SIZE_CAP_VARIANTS[lotCap.variant].label,
      register_ids: LOT_SIZE_CAP_VARIANTS[lotCap.variant].register, parameters_file: LSC_PARAMS,
      channels: { lot_splits_five_year: roundRange(lotCap.split.state.total), new_subdivisions_five_year: roundRange(lotCap.subdivision.state.total),
        lot_splits_gross_homes_net_of_substitution_five_year: roundRange(range(Float64Array.from({ length: draws }, (_, d) => lotCap.splitGrossNetOfSubstitutionCountyTotalDraws.reduce((t, c) => t + c[d]!, 0)))) },
      eligible_lots_for_splits: roundRange(lotCap.eligibleLotsTotal),
      by_county_factors: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, density_class: c.densityClass, m2_split_factor: roundTo2(lotCap.m2Factor[i]!), split_prior_mean_per_1000_lot_years: Number(lotCap.splitPriorMean.get(c.geoid)!.mean.toFixed(4)), split_prior_median_per_1000_lot_years: Number(lotCap.splitPriorMean.get(c.geoid)!.median.toFixed(4)),
        split_prior_max_place_share: Number(lotCap.splitPriorMean.get(c.geoid)!.maxShare.toFixed(4)), split_prior_max_place: lotCap.splitPriorMean.get(c.geoid)!.maxPlace, split_prior_houston_beyond_share: Number(lotCap.splitPriorMean.get(c.geoid)!.houstonBeyondShare.toFixed(4)), subdivision_uplift: roundTo3(lotCap.subdivisionUplift[i]!),
        lot_splits_gross_homes_net_of_substitution_five_year: roundRange(range(lotCap.splitGrossNetOfSubstitutionCountyTotalDraws[i]!)), new_subdivisions_five_year: roundRange(lotCap.subdivision.counties[i]!.total) })),
      ...(lotCap.covered.length ? { covered_places: lotCap.covered } : {}),
      other_variants: lotCap.others, plausibility_checks_by_draw: lotCap.checks,
      checks_note: "consistency checks: true by construction of the formulas (regression guards), not evidence of plausibility; the E-079 magnitude band is the substantive check",
      ...(asOf ? { as_of_note: "the lever's split rates are pooled from Houston's 2007-2020 split counts and California SB 9 counts for 2022 (E-099), so an as-of run with this flag uses post-cutoff information (an in-sample check, not a retrocast)" } : {}),
      what_if: LOT_SIZE_CAP_VARIANTS[lotCap.variant].register.length === 0 ? MIN_LOT_SIZE_LEVER.disclosure // D-380: a Pennsylvania what-if cap, no statute
        : "a what-if run: the variant's terms are applied to this state; Texas, Maine, Kansas and Idaho law is not this state's law (UT HB 184 did not pass and is not encoded)",
      anchor: "E-099 (D-135): split rates partially pooled across places with published split counts (Houston's inner Loop and beyond the Inner Loop, Wegmann, Baqai and Conrad 2023, the latter T5's count, a TUNING input; 13 California cities' SB 9 first-year applications); since E-102/E-103 (D-139, D-140) a county's prior pools those places' shrunk rates on the log scale with similarity weights (home value, density and, since E-104, FHFA land price) and no exposure weight",
      method: "E-079 (off by default; levers/min_lot_size_caps.yaml): channel 1, lot splits — the E-071 scenario (missing middle's adoption mechanism and split pro forma) with each county as its own reference; M1 eligible lots × share of lots at least twice the cap (parcel lot-size bins by density class) × coverage (sewered; Maine growth areas) × share where the cap binds; M5 the partially pooled split rate (E-099: splits per 1,000 eligible lot-years, similarity-weighted by home value, density and land price with per-place shrunk rates (E-102 to E-104), x Houston's homes per split), ramped; M2 the county's split yield at this cap's homes per lot vs Houston's shifts the share that pencils (σ). Channel 2, new subdivisions — M2 land cost per home cut by land share × take × (1 − cap ÷ today's new lot), the share of new 1-unit homes that pencil rises (as the parking benchmark), on baseline 1-unit permits × share in new subdivisions × coverage (listed cities for TX; cities over 10,000 for ID; KS homes under 2,500 sq ft only); both ramped and × demand absorption.",
      limits: "Not modeled: within-county land-price gradients (county FHFA land values; 781 counties without one, incl. Puerto Rico and Connecticut's planning regions, borrow from similar counties); counties far from the evidence places' range borrow broadly (priors near the log-mean of all 15 places, E-103); local minimum lot sizes (a binding-share judgment; no zoning-district data); deed restrictions and HOA covenants (in the binding share); Maine's 4 homes per sewered or growth-area lot (the missing-middle lever) and its unsewered growth-area 20,000 sq ft cap; TX SB 15's small-lot setback, parking and open-space caps and its airport and base exclusions; Idaho's infrastructure carve-outs; KS SB 418's deemed-approval clock; Maine's shoreland, Lewiston-Auburn watershed and coastal/flood-zone exceptions and its municipal application dates (July 2026 / 2027); a binding share for new subdivisions; lot size and sewer service treated as independent; place-level (city) results." } } : {}),
    ...(clock ? { approval_clock_scenario: { ...scenarioJson(clock), variant: clock.variant, label: APPROVAL_CLOCK_VARIANTS[clock.variant].label,
      proposal: APPROVAL_CLOCK_VARIANTS[clock.variant].proposal, register_ids: APPROVAL_CLOCK_VARIANTS[clock.variant].register, parameters_file: ACL_PARAMS,
      remedy: APPROVAL_CLOCK_VARIANTS[clock.variant].remedy, stage: APPROVAL_CLOCK_VARIANTS[clock.variant].stage, target: clock.target,
      effect: { months_now_mean: roundTo2(range(clock.effect.monthsNow)), clock_months: roundTo2(range(clock.effect.clockMonths)), expected_months_beyond_clock: roundTo2(range(clock.effect.excess)),
        months_saved: roundTo2(range(clock.effect.saved)), cost_before_over_after_new_homes: roundTo3(range(clock.effect.costRatio)), cost_before_over_after_adu: roundTo3(range(clock.effect.aduCostRatio)),
        premium_cut_pp: roundTo3(range(clock.effect.premiumCut.map((x) => x * 100))), required_return_before_over_after: roundTo3(range(clock.effect.returnRatio)) },
      ...("fallbacks" in clock && clock.fallbacks ? { effect_note: `remedy, stage, effect and by_county (coverage, pencil_uplift) describe the first clause only (${APPROVAL_CLOCK_VARIANTS[clock.variant].clause}); the five-year totals combine ${clock.fallbacks.length === 1 ? "both clauses" : `all ${clock.fallbacks.length + 1} clauses`}; see clauses`, clauses: (() => {
        // E-084, D-375: one entry per clause in order; each fallback reaches its share of the homes the earlier clauses leave.
        const t = APPROVAL_CLOCK_VARIANTS[clock.variant], fs = clock.fallbacks!, eff = (x: typeof fs[number]["effect"]) => ({ clock_months: roundTo2(range(x.clockMonths)), months_saved: roundTo2(range(x.saved)), premium_cut_pp: roundTo3(range(x.premiumCut.map((y) => y * 100))) });
        return [
          { clause: t.clause, remedy: t.remedy, five_year_total: roundRange(range(clock.ownStateTotalDraws!)), effect: eff(clock.effect), coverage_by_county: contexts.map((c, i) => ({ geoid: c.geoid, coverage: roundTo2(clock.coverage[i]!) })) },
          ...fs.map((f, k) => ({ clause: t.fallbacks![k]!.clause, remedy: t.fallbacks![k]!.remedy, five_year_total: roundRange(range(f.stateTotalDraws)), effect: eff(f.effect), coverage_of_the_rest_by_county: contexts.map((c, i) => ({ geoid: c.geoid, coverage: roundTo2(f.coverage[i]!) })),
            note: t.combine === "larger_uplift" ? (t.fallbacks![k]!.priorLaw
                ? "the homes credited to this clause only: it leaves out the homes where a later clause (SB 418's 30-day clock) has the larger effect; this clause's effect alone is prior_law_alone (D-375); clause totals are p10/p50/p90 of each part, not additive"
                : "the homes credited to this clause: it reaches its own share independently, and a home several clauses reach is credited the largest uplift among them (D-375); clause totals are p10/p50/p90 of each part, not additive")
              : k === 0 ? "reaches its share of the homes the first clause does not reach (reach taken as independent); clause totals are p10/p50/p90 of each part, not additive"
              : "reaches its share of the homes no earlier clause reaches (reach taken as independent); clause totals are p10/p50/p90 of each part, not additive" })),
        ];
      })() } : {}),
      // D-375 (review): a law line measured against a prior law: that law alone, and the line's increment over it (draw by draw).
      ...("priorLawStateTotalDraws" in clock && clock.priorLawStateTotalDraws ? (() => {
        const t = APPROVAL_CLOCK_VARIANTS[clock.variant], k = t.fallbacks!.findIndex((f) => f.priorLaw), pl = clock.priorLawStateTotalDraws!;
        return {
          prior_law_alone: { clause: t.fallbacks![k]!.clause, five_year_total: roundRange(range(pl)), note: "the prior-law clause alone on the same draws (every home it reaches credited its uplift)" },
          increment_over_prior_law: { five_year_total: roundRange(range(Float64Array.from(clock.stateTotalDraws, (x, d) => x - pl[d]!))), note: "the line minus the prior law alone, draw by draw: what the later clauses add" },
        };
      })() : {}),
      ...("upliftDraws" in clock ? { by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, density_class: c.densityClass, coverage: roundTo2(clock.coverage[i]!), pencil_uplift: roundTo3(clock.uplift[i]!) })) } : {}),
      ...("aduWith" in clock ? { adu_benchmark_five_year: { without_clock: roundRange(clock.aduWithout), with_clock: roundRange(clock.aduWith) },
        adu_covered_five_year: { without_clock: roundRange(clock.aduCoveredWithout), with_clock: roundRange(clock.aduCoveredWith),
          note: "every ADU on the reached lots: the benchmark's increment plus what the current law alone produces (E-083)" },
        adu_increment_split: { newly_allowed: roundRange(clock.aduSplit.newly_allowed), already_allowed: roundRange(clock.aduSplit.already_allowed),
          counted: APPROVAL_CLOCK_VARIANTS[clock.variant].aduScope === "covered" ? "both (E-083)" : "newly_allowed only" } } : {}),
      other_variants: clock.others, plausibility_checks_by_draw: clock.checks,
      checks_note: "consistency checks: true by construction of the formulas (regression guards), not evidence of plausibility",
      what_if: APPROVAL_CLOCK_VARIANTS[clock.variant].proposal
        ? `a PROPOSAL: Pennsylvania SB 1346 died at the end of the 2025 to 2026 session and is analyzed as a proposal; its 14-day clause covers ADU permit applications only${stateFips !== "42" ? "; applied to this state as a what-if" : ""}`
        : "a what-if run: the variant's terms are applied to this state; Wyoming, Arizona, Kansas and Georgia law is not this state's law",
      method: "E-080 (off by default; levers/permit_shot_clocks.yaml, levers/third_party_review.yaml): M4 only. Permit durations log-normal (mean ac_permit_months_now or ac_site_permit_months_now, log spread ac_permit_months_log_sd, derived in E-082); the clock (statutory days, plus a third party's review time for AZ) can only shorten the tail: months saved = time cut (by remedy) × E[(T − clock)+]; carry = interest (10-year Treasury + construction spread) on land and predevelopment spending (land_share_of_cost, vg_predevelopment_share_of_direct; ADUs: predevelopment only) for those months; required return cut = risk_premium_small_builder × ac_permit_risk_share × certainty (by remedy) × E[(T − clock)+] ÷ mean. New 1-unit homes (WY, AZ, KS, GA): share_penciling_now shifted by cost ratio × required-return ratio (σ), uplift on baseline 1-unit permits × coverage, ramped over fee_response_ramp_years, × demand absorption. KS (E-084): New Sec. 1(c)(2)'s 30-day deemed approval reaches (1 − ac_ks_by_right_excluded_share) × ac_ks_deemed_permit_stage_share of new 1-unit homes (both wide judgment); New Sec. 2's opt-in third-party review (30 + 15 days) reaches ac_ks_opt_in_share of the rest; homes = baseline 1-unit × (c1 u1 + (1 − c1) c2 u2), ramped, × absorption. ADUs (SB 1346 proposal): the ADU benchmark's county pro formas with costs and premium changed (California calibration rows unchanged); increment = with clock − without, over every ADU the clause covers on the reached lots (the benchmark's increment plus what the current law alone produces; E-083).",
      limits: "Not modeled: entitlement (zoning, subdivision) time, which none of the encoded clocks covers (vg_approval_months_sf stays the value-gap lens); for KS SB 418 (E-084), the deemed approval's 60- and 90-day plat clocks (subdivision stage), its ADUs and duplexes, and any land-use time it cuts (the share of permit-stage review it reaches and the share of homes its by-right exclusions remove are wide judgment ranges; the narrower reading of the stormwater exclusion is taken); GA SB 447's 2-business-day private-provider inspection rule and its permit-status website; WY's 10% fee cut for later requirements; denials or added conditions used to beat a clock; applicant fees for third-party review; time spent before an application is ruled complete (no completeness deadline in KS SB 418; WY's 10 business days are added); missing middle, TOD and other ADU types (no clock applied); 2-unit homes (WY covers them); for SB 1346, ADU types other than detached, which its clause also covers (bias under). The SB 1346 increment counts every ADU on the reached lots, current-law ADUs included (E-083); outside Pennsylvania it is a what-if applied statewide. The permit-risk share of the premium, the time cuts and the certainty factors are judgment." } } : {}),
    ...(stair ? { single_stair_scenario: { ...scenarioJson(stair.costChannel), headline_basis: "cost channel only (D-126): the stair-and-corridor saving; the small-lot channel is reported apart under possible_additional_effect", variant: stair.variant, label: SINGLE_STAIR_VARIANTS[stair.variant].label,
      register_ids: SINGLE_STAIR_VARIANTS[stair.variant].register, parameters_file: SST_PARAMS, max_stories: SINGLE_STAIR_VARIANTS[stair.variant].maxStories,
      coverage_rule: SINGLE_STAIR_VARIANTS[stair.variant].coverage, target: "homes in small apartment buildings (10-29 homes) that pencil once the second stair is dropped",
      channels_five_year: { cost: roundRange(stair.costChannel.state.total), small_lots: roundRange(stair.smallLotChannel.state.total) },
      possible_additional_effect: { label: "possible additional effect, evidence limited", channel: "site feasibility: small lots that become usable for a 4-6 story building with one stair",
        five_year: totalQ(stair.smallLotChannel.state.total, stair.smallLotChannel.stateTotalDraws), cost_plus_site_feasibility_five_year: roundRange(stair.state.total), evidence_grade: "limited",
        basis: "judgment (ss_small_lot_gain, ss_midrise_share); not added to the headline (D-126)",
        overlap: "may overlap the missing-middle and lot-size levers on the same lots; do not add it to their results",
        by_county: contexts.map((c, i) => ({ geoid: c.geoid, five_year: roundRange(stair.smallLotChannel.counties[i]!.total) })) },
      effect: { cost_cut_share_of_total_cost: roundTo3(range(stair.effect.costCut)), pencil_uplift: roundTo3(range(stair.effect.uplift)) },
      by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, density_class: c.densityClass, share_multi_unit: Number(c.shareMultiUnit.toFixed(3)), coverage: roundTo2(stair.coverage[i]!),
        five_year: roundRange(stair.costChannel.counties[i]!.total) })),
      other_variants: stair.others, plausibility_checks_by_draw: stair.checks,
      checks_note: "consistency checks: true by construction of the formulas (regression guards), not evidence of plausibility",
      what_if: SINGLE_STAIR_VARIANTS[stair.variant].register.length === 0 ? SINGLE_STAIR_LEVER_DISCLOSURE // D-379: a Pennsylvania what-if row, no statute
        : SINGLE_STAIR_STATE_FIPS[SINGLE_STAIR_VARIANTS[stair.variant].register[0]!.slice(0, 2)] === stateFips
        ? `this state's own law (${SINGLE_STAIR_VARIANTS[stair.variant].register[0]}): an increment over a baseline fitted to permits through the last data year, in which the law could barely show; conditions left to rule-making (e.g. NH's review board) are not encoded, and whether they are adopted is not checked`
        : `a what-if run: the ${SINGLE_STAIR_VARIANTS[stair.variant].register[0]!.slice(0, 2)} statute's terms are applied to this state; this state's own single-stair law, if any, is not applied`,
      method: "E-086 (off by default; levers/single_stair.yaml): flow = baseline × share in 2+ unit buildings × ss_small_building_share (10-29 homes, Census SOC) × coverage (statewide 1; local option ss_local_option_adoption_share; CO ss_co_scope_share_<density class> × ss_noncombustible_share). Channel A (M2): cost cut = ss_cost_saving_share (Pew 2025: 6-13% of construction) × (1 − land_share_of_cost); share_penciling_now shifted by 1 ÷ (1 − cut) (σ), uplift × ss_midrise_share × the story limit's reach (ss_share_4_stories, ss_share_5_stories). Channel B (M1): ss_small_lot_gain × (stories − 3) ÷ 3. Both ramped over ss_ramp_years, × demand absorption.",
      limits: "Not modeled: zoning height and density limits on small lots (in ss_midrise_share and ss_small_lot_gain, judgment); the rent premium for family-sized, dual-aspect units; elevator rules (disclosed lever); NH's review-board conditions; CO's 4,000 sq ft floor cap, reporting and 2037 sunset; TN/TX/ID travel-distance, floor-area and stair-width conditions (taken as met by small-lot designs); which towns adopt a local option (one judgment share); the federal ROAD Act's HUD guidelines (non-binding); county differences in building-size mix (one national/regional range)." } } : {}),
    ...(officeConv ? { office_conversion_scenario: !oc
      ? { variant: officeConv.variant, estimated: false, not_estimated: "office-to-residential conversion is estimated for Pennsylvania only (downtown Pittsburgh; Center City Philadelphia withdrawn, D-342); this state has no sourced office value, rent or convertible stock in the lever's parameter file, so it is not estimated (E-091)", parameters_file: OC_PARAMS }
      : (() => {
        const r = oc.r, rr = (x: Float64Array) => roundRange(range(x)), fr = (x: Float64Array) => { const f = finiteRange(x); return f ? { p10: Math.round(f.p10), p50: Math.round(f.p50), p90: Math.round(f.p90), draws: f.draws, of_draws: draws } : null; };
        const perMarket = (m: (typeof r.markets)[number]) => fr(Float64Array.from(m.spend, (x, d) => (m.addedHomes[d]! > 0 ? x / m.addedHomes[d]! : NaN)));
        return {
          variant: oc.variant, estimated: true, label: r.terms.label, register_ids: r.terms.register, parameters_file: OC_PARAMS,
          layers: r.layers, layer_register_ids: r.layers.map((l) => OFFICE_LAYER_REGISTER[l]),
          markets_not_estimated: PA_OFFICE_MARKETS.filter((m) => m.key in OC_WITHDRAWN).map((m) => ({ key: m.key, label: m.label, geoid: m.geoid, why: OC_WITHDRAWN[m.key] })),
          measure: "homes from office conversion: homes in conversions started over the run's years; NOT new-construction permits (Census building-permit counts cover new buildings), so never added to permit totals",
          headline_basis: "homes the programme grant adds; conversions that pencil with no public money, or with the tax-credit and abatement layers alone, are reported apart",
          homes_added_by_programme: { ...scenarioJson(r.added), note: "homes from office conversion added by the programme grant; increment_vs_baseline here is relative to no conversions, NOT a building-permit increment" },
          homes_without_public_money: { ...scenarioJson(r.market), note: "pencil with no public money; the same in every variant" },
          homes_with_layers_only: { ...scenarioJson(r.layered), note: "pencil with the chosen layers and no programme grant; the same in every variant" },
          homes_from_office_conversion_total: rr(addDraws(addDraws(r.market.stateTotalDraws, r.layered.stateTotalDraws), r.added.stateTotalDraws)),
          programme_grant_per_added_home: fr(r.subsidyPerAddedHomeDraws),
          public_money_per_home_induced: { ...fr(r.publicCostPerHomeDraws), definition: "(programme grant + the layers' public cost on every converted home, including homes that would pencil without them: credits as claimed and LERTA's forgone taxes, in present value at the 10-year Treasury) ÷ homes that need some public money (layered + programme-added)" },
          programme_cost_five_year_usd: rr(r.spendDraws),
          layers_public_cost_five_year_usd: rr(r.layerCostDraws),
          pa_historic_credit_check: { statewide_limit_per_fiscal_year_usd: LAYER_TERMS.paHtcStatewidePerYear, modeled_per_year_p50_usd: (() => { const t = new Float64Array(draws); for (const m of r.markets) for (let d = 0; d < draws; d++) t[d]! += m.layerCostBy.pa_htc[d]! / years.length; return Math.round(range(t).p50); })(), note: "reported, not enforced: other projects statewide compete for the same limit" },
          design_e097: { funded_pace: "bypass: programme-funded buildings come from the whole convertible stock (× absorption), smallest remaining gap first, up to oc_programme_homes_per_year × years per downtown (URA PDCP approval record), spread evenly over the years; the pace (oc_pace_per_year) limits only homes that pencil without a grant",
            rent_limits: "unit_mix: LIHTC and LERTA limits weighted over studio, 1-, 2- and 3-bedroom homes (oc_mix_*, judgment) at 26 U.S.C. 42(g)(2)(C) imputed occupancy and HUD's household-size adjustments",
            capacity_homes_per_downtown: r.terms.programme === "none" ? null : rr(r.markets[0]!.capacityHomes),
            limit_ratio_to_two_bedroom: r.layers.length ? roundTo3(range(r.markets[0]!.limitRatio)) : null },
          programme_scenario: r.terms.programme === "budget" ? `budget ${Math.round(get(oc.op, "oc_budget_usd")[0]!).toLocaleString("en-US")} USD over the five years, statewide` : r.terms.programme === "cap" ? "grant per home up to oc_grant_cap_usd, every building whose remaining gap is within the cap" : r.terms.programme === "full" ? "every remaining gap closed" : "none",
          by_market: r.markets.map((m) => ({
            key: m.key, label: m.label, geoid: m.geoid,
            homes_without_public_money: rr(m.marketHomes), homes_with_layers_only: rr(m.layeredHomes), homes_added_by_programme: rr(m.addedHomes),
            programme_cost_usd: rr(m.spend), layers_public_cost_usd: rr(m.layerCost), programme_grant_per_added_home: perMarket(m),
            homes_the_stock_could_make: rr(m.stockHomes),
            value_per_home: rr(m.valuePerHome),
            gap_per_home_before_layers: roundRange(pooledRange(oc.sub(m.gapBefore), oc.sub(m.weights))),
            gap_per_home_after_layers: roundRange(pooledRange(oc.sub(m.gapAfter), oc.sub(m.weights))),
            conversion_cost_per_home: roundRange(pooledRange(oc.sub(m.costPerHome), oc.sub(m.weights))),
          })),
          layer_effects: { method: "E-092: gap per home (USD; positive = does not pencil) pooled over buildings and every 5th draw, under full_gap's inputs: no layers, each layer alone, and cumulatively (federal historic credit, + Pennsylvania historic credit, + 4% LIHTC on a 40% set-aside at 60% AMI, + Pittsburgh Downtown LERTA with 10% at 50% AMI). Historic credits reach only the certified-historic share; LIHTC and LERTA are taken only where they help.", markets: oc.layerTable },
          conversion_cost_distribution: {
            shape: "mixture across buildings: triangular body 150 / mode 185-215 (per draw) / 300 USD per gross sq ft with weight 1 − w, deep-floor tail triangular 250 / 300 / 400 with weight w = oc_deep_floor_share (0.10-0.35); evaluated on a fixed quantile grid (COST_GRID points per component), pooled over draws below",
            per_gross_sqft_pooled: roundRange(oc.costPsf),
          },
          other_variants: (Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).filter((v) => v !== oc.variant).map((v) => {
            const x = oc.all[v], s0 = finiteRange(x.subsidyPerAddedHomeDraws), s1 = finiteRange(x.publicCostPerHomeDraws);
            return { variant: v, homes_added_by_programme: roundRange(x.added.state.total), programme_cost_five_year_usd: rr(x.spendDraws), programme_grant_per_added_home_p50: s0 ? Math.round(s0.p50) : null, public_money_per_home_induced_p50: s1 ? Math.round(s1.p50) : null };
          }),
          cross_check: {
            pittsburgh_programme_homes_modeled: Object.fromEntries((Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).map((v) => [v, roundRange(range(oc.all[v].markets.find((x) => x.key === "pittsburgh")!.addedHomes))])),
            pittsburgh_homes_with_layers_only: roundRange(range(r.markets.find((x) => x.key === "pittsburgh")!.layeredHomes)),
            pittsburgh_only_budget: oc.pittsburghOnlyBudget,
            pittsburgh_programme: "URA Pittsburgh Downtown Conversion Program (statute register PGH-URA-PDCP-2023: the PDCP claim verified, the entry overall corrected): 16.475 million USD for 325 homes in five projects (2024: 45,139 a home; 2025: 53,456 a home), alongside tax credits and abatements. Information only: the model is not tuned to it (Paul, 2026-10-17).",
            pittsburgh_full_gap_grant_per_added_home: perMarket(oc.all.full_gap.markets.find((x) => x.key === "pittsburgh")!),
            per_unit_cost: "conversion cost per home (excluding acquisition and financing) vs Harvard JCHS slide 10 (2026-07-22, verified): 201,368 and 243,028 USD a home at 199 and 205 USD per gross sq ft, one conversion of two buildings",
            jchs_per_unit_usd: [201368, 243028], jchs_per_gross_sqft_usd: [199, 205],
            modeled_conversion_cost_per_home: roundRange(pooledRange(oc.r.markets.flatMap((m) => oc.sub(m.costPerHome)), oc.r.markets.flatMap((m) => oc.sub(m.weights).map((w) => Float64Array.from(w, (x) => x / oc.r.markets.length))))),
          },
          stock_and_market_queries: oc.stock,
          plausibility_checks_by_draw: oc.checks,
          checks_note: "consistency checks: regression guards on the formulas (the subsidy-per-home direction check is conditional on nothing penciling without the grant), not evidence of plausibility",
          method: "E-091, E-092 (off by default; levers/adaptive_reuse.yaml). Feasibility method of Gupta, Martinez and Van Nieuwerburgh (The Hamilton Project, 2023), none of its figures used: per market and draw, value per home V = monthly rent (ACS B25111 downtown new-vintage medians) × 12 × (1 − opex_vacancy_share) ÷ (10-year Treasury + risk_premium_small_builder + oc_conversion_premium); each building's cost per home = (distressed acquisition + its conversion cost) per sq ft × (1 + oc_carry_share) × gross sq ft per home (JCHS); gap = cost − V, less the chosen layers' net value (federal 20% credit and Pennsylvania 25% credit on QREs of certified historic buildings, × credit prices; 4% LIHTC on 40% of homes at 60% AMI, net of the rent lost; Pittsburgh's Downtown LERTA, 10 years of taxes on the improvement up to 250,000 USD a year per taxing body, net of 10% of homes at 50% AMI). The programme closes the remaining gaps (cap, budget or all), smallest first, from the whole convertible stock up to its capacity (E-097: oc_programme_homes_per_year × years per downtown, from URA's PDCP approvals). Unfunded homes = stock × share taken ÷ gross sq ft per home × the year's pace share (cumulative ≤ 1) × county demand absorption; LIHTC and LERTA rent limits weighted by unit mix (E-097).",
          limits: "Not modeled: Center City Philadelphia (withdrawn, D-342: no cleared source for its office stock and prices), other Pennsylvania downtowns and every other state (not estimated); the 30% Pennsylvania credit for workforce housing; the LIHTC bond-financing test and the historic credit's basis reduction of LIHTC basis (IRC 50(c); bias over on layers); the 4% acquisition credit; whether each downtown tract is a QCT or DDA (judgment boost); per-building historic listing (judgment share); the statewide Pennsylvania credit limit (reported, not enforced); LERTA's 60%-at-80%-AMI and jobs options; programme windfalls (programmes pay exactly the remaining gap: grant per added home is a lower bound); office- and apartment-market feedback beyond county absorption; time to complete (homes counted when conversion starts). Rents are 2020-2024 ACS medians of new-vintage downtown homes (few tracts; Pittsburgh three values); acquisition is per office sq ft read as per gross sq ft. Convertible stock and pace are judgment; programme capacity is URA's funding-limited approval record (a lower bound on capacity), so programme homes lean low. Review of E-092: the rent limits are now weighted by a judgment unit mix (E-097) against all-size ACS rent medians, so the set-aside rent loss rests on that mix; LERTA assesses the improvement at market value even when LIHTC restricts rents, and its 250,000 USD cap is pooled over the three taxing bodies (small bias toward the layers); set-aside rent losses are capitalised without end although LERTA's term is 10 years (small bias against).",
        };
      })() } : {}),
    ...(mfd ? { manufactured_housing_scenario: { ...scenarioJson(mfd), variant: mfd.variant, label: mfd.terms.label, register_ids: mfd.terms.register, parameters_file: MHL_PARAMS,
      channel: mfd.terms.channel, measure: mfd.terms.measure,
      not_in_permit_counts: mfd.terms.channel === "modular" ? undefined : "Census building permits (BPS) do not count manufactured homes; these added homes are manufactured-home placements, outside this run's outcome measure, and must not be added to permit totals or compared with permit data",
      what_if: mfd.terms.federalLaw ? "federal law in force in every state (Pub. L. 119-101 Sec. 301); chassis-free homes wait for HUD standards"
        : stateFips === "51" && mfd.variant === "va_hb655" ? "Virginia's own law (effective 2026-07-01, after the baseline history); its agricultural districts were already covered (15.2-2290(A), 1990) but the rural barred share is not adjusted for that"
        : "a what-if run: the variant's terms are applied to this state; Virginia, Idaho and Utah law is not this state's law",
      ...(mfd.terms.channel === "modular" ? {} : { state_shipments_per_year_2021_2025: mfd.shipMean, shipments_source: `${mfd.ship.url} (Census MHS; retrieved ${mfd.ship.retrieved})`,
        ...(mfd.terms.channel === "chassis" ? { chassis_base: "E-090: the placements line's per-year draws (shipments × the region's placements ÷ shipments × the state-split error; same draws as the line), not shipments; five_year_share_of_shipments keeps shipments as its denominator on purpose (comparable with E-087 to E-089)",
          chassis_base_placements_per_year: roundRange(range(mfd.chassisBase)) } : {}),
        ...(mfd.shipMean > 0 ? { five_year_share_of_shipments: roundTo3({ p10: mfd.state.total.p10 / (5 * mfd.shipMean), p50: mfd.state.total.p50 / (5 * mfd.shipMean), p90: mfd.state.total.p90 / (5 * mfd.shipMean) }) } : {}) }),
      by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, density_class: c.densityClass, ratio: roundTo3(mfd.ratio[i]!), pencil_uplift: roundTo3(mfd.uplift[i]!),
        ...(mfd.terms.channel === "chassis" ? { mobile_home_share: Number(mfd.mobileShare[i]!.toFixed(4)) } : {}) })),
      ...(mfd.lens ? { value_gap_lens: mfd.lens } : {}),
      other_variants: mfd.others, plausibility_checks_by_draw: mfd.checks,
      checks_note: "consistency checks: true by construction of the formulas (regression guards), not evidence of plausibility; the E-087 magnitude band is the substantive check",
      method: "E-087 (off by default; levers/manufactured_housing.yaml, levers/modular_building_code.yaml). Parity (va_hb655, id_h800): M2 — per county, a manufactured home of the same floor area costs the value-gap lens's structure price × (Census price-per-sq-ft ratio + site work [+ Idaho placement standards]); lot, fees and carry unchanged; value × (1 − discount); pencil ratio R = (1 − discount) × floor ÷ manufactured floor shifts share_penciling_now (σ), uplift = P(R) ÷ P − 1; M1 — on baseline 1-unit permits × share of single-family lots that bar manufactured homes today (density class) × (1 − historic districts) × take-up share (density class), ramped over mh_ramp_years, × demand absorption. Chassis (road301): cost ratio = home price ÷ (home price − saving) on the state's manufactured-home placements per year (the placements line's draws: 2021–2025 mean shipments × the region's placements ÷ shipments; E-090) split by each county's share of mobile homes (ACS), × the share of shipments that take the chassis-free option (mh_chassis_adoption_share) × the buyer-response factor (mh_buyer_response_factor; E-089), starting after HUD's standards (mh_chassis_delay_years), ramped, × absorption. Modular (ut_sb168): structure saving × structure ÷ floor on baseline 1-unit permits × the modular share of new single-family homes (Census CHARS, Northeast or other), ramped, × absorption.",
      limits: "Not modeled: current state manufactured-home law in the run's state (PA MPC 604(4) and NH RSA 674:32 are in the statute register but not encoded: neither bounds the share of single-family lots that bar manufactured homes, so the barred share carries them); restrictive covenants and HOA rules (both laws keep them); manufactured-home communities and land-lease placements (parity covers individual lots); Idaho's lower minimum sizes (400 / 800 sq ft) and multisection homes in multifamily zones; Virginia's 5-year-age and real-property conditions beyond the foundation in site work; chassis-free homes' effect on financing, titling or appraisal; Sec. 302 (Modular Housing Production Act, not reviewed); a switch from site-built to modular under Utah's code; substitution of manufactured homes for site-built homes that already pencil (they would lower permit counts); a response conditioned on the value gap (deferred); predevelopment carry that would fall with the cheaper structure (held fixed: a small bias under). The chassis channel borrows the builders' pencil distribution (share_penciling_now, σ) as a stand-in for how manufactured-home buyers respond to price, scaled by a judgment buyer-response factor (0.25–1), and applies the saving only to an adopting share of shipments (judgment 0.05–0.6, anchored on MHS foundation and titling shares; E-089); its base is the placements line's per-year draws (E-090; it was shipments, which run above current-survey placements), so it carries that line's ratio range and state-split error. The barred and take-up shares, site work, value discount, chassis saving and its timing, and the modular saving are judgment." } } : {}),
    ...(MARKET_PARKING ? { middle_parking: F5_PARKING_CAP === undefined ? "market: parking minimums removed for missing-middle buildings; builders provide required × (1 − parking_share_dropped) spaces"
      : `market with a cap (D-383): towns may require at most ${F5_PARKING_CAP} spaces per home; builders provide max(min(cap, required), required × (1 − parking_share_dropped)) spaces` } : {}),
    outcome: "housing units authorized by building permits for new construction (Census BPS); scenarios are relative to current law; the all-ADU-types figures also count garage and interior conversions and junior ADUs, which BPS does not",
    history_years: [input.years[0], lastYear],
    forecast_years: baseline.years,
    bridge_years_simulated_not_reported: baseline.bridgeYears,
    treasury_10y_used: { year: Number(rateRow.year), pct: Number(rateRow.ust_10y_pct!.toFixed(3)) },
    persistence: { rho_estimate: Number(persistence.rho.toFixed(3)), rho_before_bias_correction: Number(persistence.raw.toFixed(3)), counties_used: persistence.counties, drawn_within: [Math.max(0, persistence.rho - hw), Math.min(1, persistence.rho + hw)].map((x) => Number(x.toFixed(3))) },
    conditions: { treasury_10y_start_pct: Number((treasuryStart * 100).toFixed(3)), treasury_10y_path_pct: conditionsFor(shift0, drift0).treasuryPath.map((x) => Number((x * 100).toFixed(3))), cost_to_value_drift_pct: drift0 },
    napkin_check: {
      ok: napkin.ok,
      ratio_to_recent_pace: Number(napkin.ratio.toFixed(3)),
      counties_flagged_for_review: flags.map((f) => ({ ...f, ratio: Number(f.ratio.toFixed(2)) })),
    },
    excluded_counties: excluded,
    ...(successorRows.length ? { county_successors_applied: { decision: "D-239", file: "validation/county_successors.json",
      method: "permits of a county code that no longer exists, shared over its current counties by the Census tract relationship files' housing shares, for years in which the current county has no row of its own",
      mapped: Object.entries(successors).map(([old, to]) => ({ old, to, years: [...new Set(successorRows.filter((x) => x.old === old).map((x) => x.year))].sort((a, b) => a - b) })).filter((x) => x.years.length),
      ...(overlapSkipped.length ? { not_mapped_current_county_has_own_row: overlapSkipped } : {}) } } : {}),
    ...(excludedSummary ? { excluded_counties_summary: excludedSummary } : {}),
    ...(!feesLocal ? { not_estimated_outputs: [{ output: "fee_companion_documented_fees", status: "not estimated",
      reason: "not estimated: no documented local fee data for this state's towns (model/src/fees.ts hasDocumentedFees). The fee benchmark itself (the contest definition: a 50% cut of $50,000 per unit in total fees) needs no local fee data and is estimated in every state; this local-fee companion is added only where documented fees exist (D-239)" }] } : {}),
    demand_absorption: { method: `1 − λ·excess available vacancy − μ·job decline (BLS QCEW ${JOBS_FROM}–${JOBS_TO}), floored — D-048`, counties: demand },
    zoning_single_family_only_share: { method: "own open zoning layer where available, else drawn from same-state sibling counties (D-045); share by land area", counties: zoning },
    eligible_lots: {
      method: "parcel counts where usable (high); rural/suburban: ACS detached × validated ratio with that class's validation errors (medium); urban, rowhouse-dominant and dense-core counties: wide ranges (low). Lot room = share of lots ≥ ~5,000 sq ft from density and housing age, used relative to the reference place — D-042, D-046"
        + (statePooling ? `; state pooling (E-119): the state's pooled shift ${statePooling.shift.toFixed(4)} and between-state variance ${statePooling.variance.toFixed(5)} added to within-state errors` : ""),
      reference_lot_room: { adu_reference_california: Number(aduRefRoom.toFixed(3)), missing_middle_reference_portland: Number(mmRefRoom.toFixed(3)) },
      counties: eligibility,
    },
    counties_missing_acs: missingAcs,
    note: "County medians do not add up to the state median: each is the middle of its own range. State figures are summed draw by draw.",
    baseline: {
      recent_annual_mean: Math.round(baseline.state.recentAnnualMean),
      by_year: baseline.state.byYear.map(roundRange),
      five_year_total: baseline.e200 ? altTotalQ(baseline.state.total, baseline.e200.stateTotalDraws) : totalQ(baseline.state.total, baseline.stateTotalDraws), // E-200: widened ends
      counties: baseline.counties.map((c) => ({ geoid: c.geoid, name: c.name, recent_annual_mean: Math.round(c.recentAnnualMean), five_year_total: roundRange(c.total), by_year: c.byYear.map(roundRange),
        ...(IMPUTED?.counties[c.geoid] ? { census_imputed_share_recent: IMPUTED.counties[c.geoid]!.imputed_share, census_imputed_flag: IMPUTED.counties[c.geoid]!.flag } : {}) })),
      // E-200 C3 (D-441): how much of the recent permit counts the Census Bureau estimated rather than received (report only)
      ...(IMPUTED ? { census_imputed_permits: { anchor_years: IMPUTED.anchor_years, flag_rule: IMPUTED.flag_rule, state: IMPUTED.states[stateFips] ?? null,
        note: "Census permit counts include units the Census Bureau imputes for places that did not report; they are estimates, not counts. Flagged counties: more than 5% of their recent units imputed. The model uses the published estimates; validation/e200/imputed_permits.json gives each state's level on reported units only." } } : {}),
      ranges: baseline.d336 ? {
        decision: "D-341", label: D336_LABEL, sum_note: D336_SUM_NOTE,
        method: "D-341 (Paul, 2026-11-07, \"Yes counties only\"): county ranges come from the D-336 range layer; the state's ranges, and the districts', stay freeze-3's (the freeze-3 draws' per-draw sums), byte for byte. Medians: freeze-3's everywhere. County D-336 draws: max(0, (M + 1) exp(S + r) - 1), M the county's freeze-3 median, r from a residual pool by county type and as-of size band, S the state's shock for the draw (shared by its counties, from freeze-3's own state errors in the same as-of regime, ratio_1993 state series); a county's P10, P90 and other quantiles are those draws'. County ranges therefore no longer add up to the state range: they come from different range models. The homes a reform adds keep freeze-3's draws; a county with-reform range adds them to the county's D-336 draws. pipeline/d336_ranges.py; validation/baseline_range_errors_d336.json.",
        state_shock_pool: d336?.pick === "all" ? "full pool" : `${d336?.pick} regime`,
        freeze3_comparison: { label: "Freeze-3 county ranges (E-036), shown for comparison; not the published county ranges (the state's published ranges are freeze-3's)",
          counties: baseline.d336.freeze3.counties.map((c) => ({ geoid: c.geoid, five_year_total: roundRange(c.total) })) },
      } : baseline.e200 ? {
        decision: "D-441", experiment: "E-200", label: E200_LABEL, sum_note: E200_SUM_NOTE,
        method: "E-200 (D-441, model version 6): freeze-5's draws, then each county's five-year draws, and separately the state's, moved away from their median on log(x + 1) by side scales (below the median lo, above it hi), every year of a draw by its five-year factor; P50s are freeze-5's. Scales by level, window, the state's regime at the origin and (counties) size and type group, from the E-188 confirmation back-test rows (in-sample: rows already seen), with block-out and calm-period checks that set failing cells to 1 (validation/e200/calibration.json). The homes a reform adds keep freeze-5's draws, and their ranges are not calibrated against any outcome.",
        window: e200!.window, regime: e200!.regime, state_scales: e200!.state, county_scales: "per county by group (small: under 20 homes in the last five data years; urban; other) and the state's regime (validation/e200/range_scales.json)",
        freeze5_comparison: { label: "Freeze-5 ranges before the E-200 widening, shown for comparison; not the published ranges",
          state_five_year_total: roundRange(baseline.e200.freeze3.state.total),
          counties: baseline.e200.freeze3.counties.map((c) => ({ geoid: c.geoid, five_year_total: roundRange(c.total) })) },
      } : undefined, // D-345: freeze-3 ranges everywhere (one range model), so no ranges label or sum note
    },
    // D-439 (E-198): the current-law path above is the trend plus each ledger law's part; each part is listed so it can
    // be seen and removed (the trend alone: --baseline-laws none). Written only when the state's ledger applies a law.
    ...(lawRuns.length ? { baseline_laws: {
      decision: "D-439", experiment: "E-198", ledger: LEDGER_PATH, ledger_sha256: createHash("sha256").update(LEDGER_TEXT).digest("hex"), stamp: LEDGER_STAMP,
      rule: LEDGER_DOC!.rule.text, start_years: startYearsList,
      not_validated: "The law parts have not been checked against observed permits: no held-out reform episodes are yet available to test them (E-198 registers what would).",
      trend: { by_year: trendBaseline.state.byYear.map(roundRange), five_year_total: totalQ(trendBaseline.state.total, trendBaseline.stateTotalDraws) },
      laws: lawRuns.map((x) => ({ id: x.law.id, law: x.law.law, citation: x.law.citation, effective_date: x.law.effective_date,
        reach: (x.law as LedgerLaw & { reach?: string }).reach, mandate: (x.law as LedgerLaw & { mandate?: string }).mandate,
        lever: x.law.lever_flag, by_year: x.summary.state.byYear.map(roundRange), five_year_total: totalQ(x.summary.state.total, x.summary.stateTotalDraws),
        counties: x.summary.counties.map((c) => ({ geoid: c.geoid, five_year_total: roundRange(c.total) })),
        lever_as_a_scenario_five_year_total: roundRange(x.lever.state.total) })),
      sum_check: "baseline = trend + every law part, county by county, year by year and draw by draw",
    } } : {}),
    scenarios: [
      { ...scenarioJson(adu), ...(aduTransfer ? { decisive_assumption: aduTransfer } : {}), ...f5AduJson,
        // Shown side by side (D-076, E-054): the contest benchmark counts detached ADUs only; all types adds conversions,
        // attached ADUs and junior ADUs from the other-types variant (summed draw by draw).
        ...(aduTypes.length ? { side_by_side: {
          detached_benchmark_five_year_total: roundRange(adu.state.total),
          all_adu_types_five_year_total: roundRange(range(allTypesDraws)),
          explanation: "The benchmark counts new detached ADUs only; all ADU types adds garage and interior conversions, junior ADUs and attached additions, which most permit counts include.",
        } } : {}) },
      { ...scenarioJson(middle), ...(MARKET_PARKING ? PARKING_EVIDENCE : {}), ...f5MiddleJson },
      { ...scenarioJson(parking), decisive_assumption: parkingSigma, spaces_required_per_home: roundTo2(parking.spacesRequiredPerUnit), spaces_built_anyway_per_home: roundTo2(parking.spacesBuiltAnywayPerUnit), ...PARKING_EVIDENCE,
        ...(F5_PARKING_CAP !== undefined ? { parking_cap: { spaces_per_home: F5_PARKING_CAP, saving: "the spaces between the requirement and the larger of the cap and builders' own choice, max(cap, required × (1 − parking_share_dropped)) (D-383)",
          disclosure: PARKING_CAP_DISCLOSURE, bias: "under" } } : {}) },
      todPublish({
        ...scenarioJson(tod), ...TOD_EVIDENCE,
        ...(RAIL_WITHDRAWN ? { rail_stops: "missing", limits: [todNoFigure ? RAIL_MISSING_NONE_LIMIT : RAIL_MISSING_LIMIT] } : {}),
        ...(RAIL_ADDRESS_ONLY ? { rail_stops: "missing", limits: [RAIL_ADDRESS_ONLY_NONE_LIMIT] } : {}),
        ...(railCoverage ? { rail_station_coverage: { source: "National Transit Database Facility Inventory, report year 2024", stations: railCoverage.stations, with_coordinates: railCoverage.withCoordinates,
          address_only_left_out: railCoverage.stations - railCoverage.withCoordinates },
          ...(!RAIL_ADDRESS_ONLY && railCoverage.withCoordinates < railCoverage.stations ? { limits: [railPartialLimit(railCoverage.stations - railCoverage.withCoordinates, railCoverage.stations)] } : {}) } : {}),
        major_transit_stop: (freqBusStops.length || existsSync(FREQ_TABLE)) && !TOD_RAIL
          ? (F5_TOD && !TOD_RAIL ? "D-378 (tod_frequency): " : "") + "D-239: a rail (subway, commuter rail) or light-rail station (California PRC 21064.3; the station inventory has no route lines, so street-running trolley stops cannot be told apart and every listed station counts), or a stop served by a bus route (BRT included) with a headway of " + (F5_TOD && !TOD_RAIL ? F5_TOD : "15") + " minutes or less in both weekday peaks (07:00-09:00 and 16:00-18:00; California PRC 21155(b) service interval), from the GTFS feeds NTD reporters submit to FTA (public domain under FTA's NTD requirement; only the weblinks FTA publishes, D-241; skipped links are listed by the adapter). Stations: National Transit Database Facility Inventory, stations with map coordinates (FTA, public domain); bus: adapters/national/gtfs_frequent_stops.py"
          : "California PRC 21064.3 style: rail (subway, commuter rail) and light-rail stations (every station the inventory lists with map coordinates); street-running trolley stops and intersections of 15-minute bus routes qualify only by the frequency test, which awaits schedule data (excluded here). Stations: National Transit Database Facility Inventory, stations with map coordinates (FTA, public domain)",
        ...(existsSync(FREQ_TABLE) && !asOf && !TOD_RAIL ? { frequent_bus_stops: { in_table: freqBusStops.length,
          feeds: [...new Set(freqBusStops.map((b) => `${b.feed_id}`))].length, table: F5_TOD ? `${FREQ_TABLE_NAME} (D-378)` : "frequent_bus_stops (D-239)" } } : {}),
        // D-378: the lever setting, its label and disclosure, away from the official 15 minutes only.
        ...(F5_TOD ? { tod_stops: { setting: TOD_RAIL ? "rail only" : `${F5_TOD} minutes`, ...(TOD_RAIL ? { label: TOD_RAIL_ONLY_LABEL } : { headway_minutes: Number(F5_TOD), departures_per_two_hour_peak: Math.ceil(120 / Number(F5_TOD)) }),
          table: TOD_RAIL ? null : FREQ_TABLE_NAME, disclosure: TOD_FREQUENCY_DISCLOSURE, bias: "over", ...(stateFips === "42" ? { pennsylvania: TOD_PENNSYLVANIA_NOTE } : {}) } } : {}),
        street_running_station_area_homes_excluded: Math.round(stationHomes(todRadius, allRailStops).reduce((a, b) => a + b, 0) - todHomes.reduce((a, b) => a + b, 0)),
        radius_miles: todRadius,
        excluded_tracts_at_or_above_homes_per_sqmi: todMaxDensity,
        station_area_homes: Math.round(todHomes.reduce((a, b) => a + b, 0)),
        market_factor_anchor: "Montgomery County, MD (mid-rise share penciling there = tod_anchor_pencil_share)",
        market_factor_by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, factor: roundTo2(tod.marketFactor[i]!) })).filter((x, i) => todHomes[i]! > 0),
        sensitivity: [
          ...[0.25, 0.75].map((r) => ({ variant: `radius ${r} mi`, five_year_total_p50: Math.round(main.tod(stationHomes(r)).state.total.p50) })),
          { variant: "street-running trolley stops counted as major stops (v1 definition)", five_year_total_p50: Math.round(main.tod(stationHomes(todRadius, allRailStops)).state.total.p50) },
          ...[12000, 20000, Infinity].map((x) => ({ variant: Number.isFinite(x) ? `exclude tracts ≥ ${fmt(x)} homes/sq mi` : "no dense-tract exclusion", five_year_total_p50: Math.round(main.tod(stationHomes(todRadius, majorStops, x)).state.total.p50) })),
          { variant: "no market-strength factor", five_year_total_p50: Math.round(main.tod(todHomes, false).state.total.p50) },
        ],
      }),
      { ...scenarioJson(fees), decisive_assumption: feeSigma, implied_output_response_per_1pct_cost_cut: { p10: Number(impliedRange.p10.toFixed(2)), p50: Number(impliedRange.p50.toFixed(2)), p90: Number(impliedRange.p90.toFixed(2)),
        what: "% more homes per 1% cut in development cost, statewide average costs, over the simulation draws (D-230: the median is the published figure)" },
        central_input_diagnostics: { implied_output_response_per_1pct_cost_cut: Number(impliedResponse.toFixed(2)),
          label: "diagnostic only, not a headline (D-230): the same quantity with every input at its stated central value (σ's mode 0.57, not its draw median)" },
        saving_per_home: Math.round(feeBefore * cut) },
      ...(feesLocal ? [{
        ...scenarioJson(feesLocal),
        companion_to: "fee_benchmark",
        basis: "The same 50% cut applied to each county's fee level instead of the benchmark's $50,000 (E-101, D-138): the pooled fee prior for the state and county density class (assumptions/fees_pooled.json, from the documented municipal fee sample and published fee surveys), shifted toward the county's towns with recorded fees by the share of its single-family detached homes they cover",
        fee_level_by_county: contexts.map((c, i) => ({ geoid: c.geoid, name: c.name, density_class: c.densityClass, recorded_fee_coverage: Number(feeCoverage(feePool, c.geoid).toFixed(4)), fee_per_home: roundRange(range(feesNow[i]!)) })),
        saving_per_home_by_county_type: { urban: feeSaving("urban"), suburban: feeSaving("suburban"), rural: feeSaving("rural") },
        benchmark_saving_per_home: Math.round(feeBefore * cut),
      }] : []),
    ],
    rent_price_effects: rentPriceOut,
    long_range_context: longRangeOut,
    // D-461: the district shares of each county come from the 2020 block crosswalk where the data has it (every real
    // run); the committed fixture data has none and keeps the ACS county parts (the bundle builder labels the method)
    ...(districtIncrementsOut ? { district_increments: { ...(districtIncrementsOut as object), share_source: existsSync(`${DATA}/districts/sld_block_assignment.parquet`) ? "2020 census block crosswalk" : "ACS county parts (no block assignment in this data)" } } : {}),
    ...(economyOut ? { economy_conditions: economyOut } : {}),
    ...(SLK ? { stress_scenario: {
      id: "high_lockin", label: "stress scenario, not a forecast", fitted: false, setting: SLK.level, decision: "D-165",
      parameters: SLK_PARAMS, release_rate_multiplier: SLK.release, share_to_market_multiplier: SLK.market, new_construction_uplift: SLK.uplift,
      applies_to: "baseline draws x (1 + uplift), every year (net homes); homes released by older owners x release x share-to-market multipliers; long-range block: older-owner exits slowed by the release multiplier (households via the dissolution share, as the release-speed stress test), releases as above. Every baseline run in the process takes the uplift, so scenario increments built on the baseline (parking, fees and lever runs that scale baseline draws), sensitivity panels and place runs scale with it; ADU, missing middle and TOD increments do not. The five-year county balance gets the uplift only (no kept-household channel; the long-range view has it). The long-range release-speed alternatives (slower, faster) stay relative to the unstressed rates and share to market.",
      why: "The baseline omits mortgage-rate lock-in (E-129, D-162: no out-of-sample test possible; FHFA NMDB state rate data begin in 2013); this shows the sensitivity.",
    } } : {}),
    value_gap: {
      method: "Per county, new single-family home: cost floor = county 1-unit permit valuation per home × hazard multiplier ÷ the valuation's share of a builder's price excluding the lot (which already covers soft costs, construction financing, overhead and profit), + fees, + the lot from its share of the full price (× the land multiplier, fixed at 1), + interest on the lot and predevelopment during approval. Value ceiling = the ACS median value of homes built 2020 or later where the county has them; otherwise the county median value × the national new-home premium, capped by the price a typical new-home buyer (between the 60th and 80th household-income percentiles) can afford at the 10-year Treasury + mortgage spread, with local property tax and homeowners insurance. The prices affordable at that buyer's income and at the median income are reported as lenses, not used in the gap. Binding constraint: seasonal / second-home market where ≥ 15% of homes are held for seasonal use, else value gap if the median gap is positive, else demand if absorption is weak, else zoning if most single-family lots allow one home, else none dominant; infrastructure not yet assessed. Rehab lens: recoverable long-term vacant homes returned to use per year where buying and rehabbing costs less than a rehabbed home is worth (D-061).",
      constraint_counts: Object.fromEntries(["seasonal / second-home market", "value gap", "demand", "zoning", "none dominant"].map((k) => [k, valueGaps.filter((x) => x.constraint === k).length])),
      local_costs: {
        method: "E-136 (D-176): effective property-tax rate = ACS median real estate taxes paid ÷ median home value (owner-occupied, B25103 ÷ B25077), pooled on the log scale toward the county's state and density class with weight τ² ÷ (τ² + sampling variance from the ACS margins) (model/src/localCosts.ts); the full rate enters the buyer's monthly carrying cost here, and every rental pro forma charges the rate above the reference on the capitalised value. Homeowners insurance = Treasury FIO 2022 premium per policy (a county Treasury lacks: its state's owner-weighted mean) × the state's 2022→2024 growth in owners' insurance (ACS 1-year PUMS, pooled across states; assumptions/insurance_trend.json).",
        reference_rate: ptaxRef, between_county_variance_log: Number(taxPool.tau2.toFixed(5)), counties_pooled: taxPool.counties,
        insurance_trend: insTrend ? { from_year: insTrend.from_year, to_year: insTrend.to_year, state: stateTrend(insTrend, stateFips), national: insTrend.national, growth: roundTo3(range(insGrowth)) }
          : "not applied as of a past date (Treasury's 2022 premiums are a post-cutoff stand-in)",
      },
      net_homes_five_year: { definition: "net additions to homes in use: new homes permitted + long-term vacant homes returned to use, net of homes newly going vacant and of long-term vacant homes lost from the stock; other demolitions are not modeled (observed ACS change 2017–21 → 2020–24, continued at its recent pace)", total: roundRange(range(netHomesDraws)), new_permitted: roundRange(baseline.state.total), vacant_returned_net: roundRange(range(rehabStateDraws)),
        // E-088 (D-124): manufactured homes placed, a separate labelled line; "total" and "new_permitted" above never include them.
        ...(placed ? {
          manufactured_homes_placed_not_in_permit_counts: {
            definition: "new manufactured homes placed for residential use, not in building-permit counts (Census BPS leaves them out) and never added to new_permitted or total; Census Manufactured Housing Survey shipments to the state (2021–2025 mean) × the region's placements ÷ shipments, held flat",
            five_year: roundRange(range(placed.state)),
            per_year_central: placed.row ? Math.round(placed.row.placements_per_year_central) : 0,
            region: placed.row?.region ?? null, shipments_per_year_2021_2025: placed.row?.shipments_per_year_2021_2025 ?? 0, placements_to_shipments_ratio: placed.row?.ratio ?? null,
            state_split_log_sd: placed.b.splitLogSd,
            ...(placed.row?.size_class ? { size_class: placed.row.size_class, small_state_rule: placed.pl.small_state_rule, ratio_upper_basis: placed.pl.ratio_upper_basis } : {}),
            method: placed.pl.method, source_file: MH_PLACEMENTS, sources: placed.pl.sources, retrieved: placed.pl.retrieved,
            limits: "Held flat at the 2021–2025 level (no response to the run's demand or rates); independent of the permit draws (no correlation modeled); state placements are implied from shipments (MHS publishes placements by state only through 2013; validation/manufactured_placements_check.json); counties by ACS mobile-home stock; placements in communities and replacements of older homes count as placements (no netting of removals); the ratio's upper end is 1.0, every shipment placed (E-090: the 2009-2013 level; homes in dealer stock are placed later), so the range leans above the current survey's ratios; states placing fewer than 500 homes a year take the wider spread of small states' 2009-2013 errors (E-090), which includes the published figures' rounding to 100 homes.",
          },
          total_with_manufactured_homes_placed: roundRange(range(addDraws(netHomesDraws, placed.state))),
          ...(mfd ? { manufactured_lever_increment: mfd.terms.channel === "modular"
            ? { variant: mfd.variant, note: "modular homes are in building-permit counts (Census BPS); not added to this line" }
            : { variant: mfd.variant, not_in_permit_counts: true, five_year: roundRange(mfd.state.total), ...(SC_ENV && mfd.terms.channel === "chassis" ? { stress_path: stressTag("the chassis channel (demand absorption); see manufactured_housing_scenario") } : {}),
                total_with_manufactured_homes_placed_and_lever: roundRange(range(addDraws(addDraws(netHomesDraws, placed.state), mfd.stateTotalDraws))) } } : {}),
        } : {}),
        // E-116 (D-149): the federal LIHTC expansion, a separate labelled line; "total" and "new_permitted" never include it.
        ...(lihtc ? {
          federal_lihtc_expansion_current_law_from_2026: {
            label: lihtc.f.label,
            definition: "homes added by the 2025 federal tax law's housing-credit changes (Pub. L. 119-21 sec. 70422; current law from 2026), counted when placed in service; NOT in the permit baseline and never added to new_permitted or total. Gross: homes the added credits finance, not net of homes that would have been built anyway",
            five_year: roundRange(range(lihtc.total)),
            by_year: Object.fromEntries(years.map((y, i) => [String(y), roundRange(range(lihtc.byYear[i]!))])),
            nine_percent_credits: { basis: "statute (26 U.S.C. 42(h)(3)(C)(ii), (I); Rev. Proc. 2025-32) and HUD LIHTC database", five_year: roundRange(range(lihtc.ninePercent)),
              added_credits_per_year: Math.round(lihtc.row.added_credits_per_year), credits_per_home_2025_central: Math.round(lihtc.row.credits_per_home_2025_central),
              allocated_homes_per_year_central_2026: lihtc.row.allocated_homes_per_year_central_2026 },
            four_percent_bond_test: { basis: "judgment (no published estimate the repo may use): bond-financed new-construction LIHTC homes a year × uptake", five_year: roundRange(range(lihtc.bondTest)),
              bond_homes_per_year_2015_2019: lihtc.row.bond_homes_per_year, uptake: lihtc.row.bond_uptake },
            county_key_matched_share: Number(lihtc.matchedShare.toFixed(3)),
            method: lihtc.f.method, source_file: LIHTC_FILE, sources: lihtc.f.sources, retrieved: lihtc.f.retrieved,
            limits: "Gross of crowd-out (some credit-financed homes would be built anyway; leans over); counted when placed in service, about two years after allocation, so the first years are small and homes permitted in the window but finished after it are left out (leans under on a permit basis); added credits held at the 2026 amount (indexing after 2026 not encoded); only the per-capita / small-state part of the ceiling (no carryovers or returned credits); the 4% bond-test component is judgment; credits per home carried from 2016 by a materials price index plus a judgment term for labour and land; independent of the permit draws (no correlation modeled)",
          },
          total_with_federal_lihtc_expansion: roundRange(range(addDraws(netHomesDraws, lihtc.total))),
        } : {}) },
      ...(oc && ocHomes ? { homes_from_office_conversion_not_new_construction_permits: {
        definition: "homes in office-to-residential conversions started (E-091, E-092, --office-conversion); not new-construction permits and never added to new_permitted or total",
        variant: oc.variant, ...(SC_ENV ? { stress_path: stressTag("rates, credit and demand absorption; see office_conversion_scenario") } : {}), layers: oc.r.layers, five_year: roundRange(range(ocHomes)), without_public_money: roundRange(oc.r.market.state.total), with_layers_only: roundRange(oc.r.layered.state.total), added_by_programme: roundRange(oc.r.added.state.total),
        total_with_office_conversion: roundRange(range(addDraws(netHomesDraws, ocHomes))),
      } } : {}),
      homes_reaching_market_five_year: { definition: "net homes + homes released by older owners that reach the market (turnover of existing homes, D-062) — compare with gross household formation, not net", total: roundRange(range(toMarketDraws)), released_by_older_owners: roundRange(range(releaseStateDraws)) },
      counties: valueGaps.map(({ c, r, constraint }, i) => ({
        geoid: c.geoid, name: c.name, binding_constraint: constraint,
        cost_floor_per_home: roundRange(range(r.costFloor)), market_value_new_home: roundRange(range(r.marketValue)),
        affordable_price_new_home_buyer: roundRange(range(r.affordablePrice)), affordable_price_median_income: roundRange(range(r.affordableAtMedian)),
        value_ceiling: roundRange(range(r.valueCeiling)),
        gap_per_home: roundRange(range(r.gap)), rehab_gap_per_home: roundRange(range(r.rehabGap)),
        long_term_vacant_change_per_year: Math.round(r.vacantChangePerYear), vacant_returned_per_year_net: roundRange(range(r.netVacantReturnsPerYear)),
        share_where_rehab_pays: roundTo2(range(r.rehabPaysShare)),
        ...(() => { const t = taxPool.rates.get(c.geoid); return { property_tax_rate: { pooled: Number(taxRateOf(c.geoid).toFixed(5)), own: t?.own == null ? null : Number(t.own.toFixed(5)), weight_on_own: t ? Number(t.weight.toFixed(3)) : 0, top_coded: t?.topCoded ?? false } }; })(),
        homeowners_insurance_per_year: roundRange(range(valueGaps[i]!.insurance)),
        ...(placed ? { manufactured_homes_placed_five_year_not_in_permit_counts: roundRange(range(placed.county[i]!)) } : {}),
        ...(lihtc ? { federal_lihtc_expansion_five_year_not_in_permit_baseline: roundRange(range(lihtc.county[i]!)) } : {}),
      })),
    },
    demographics: {
      method: "Cohort-component projection by single year of age and sex from Census Vintage 2025 county estimates: survival from NCHS state life tables 2022 with annual mortality improvement, births from the Census 2023 national fertility schedule scaled to each county's children-per-woman ratio, net migration by age and sex from each county's 2020–2025 residual (scaled by a factor). Households = population × ACS 2020–24 headship by householder age (constant). Releases = owner households 65–74 / 75–84 / 85+ × annual release rates × share reaching the market. Balance = new homes permitted + releases − households formed, 2027–2031 (D-062).",
      projection_draws: DEMO_DRAWS, missing_counties: demo.missing,
      state_pyramid: statePyramid,
      district_pyramids: {
        method: "ACS 2020–2024 population by age band and sex for each state legislative district (B01001, summed over the district's county parts; summary levels 612 upper / 622 lower), carried forward by each county's projected change in that band (central path, 2025 → year)",
        upper: districts.upper, lower: districts.lower,
      },
      bedroom_mismatch: {
        method: "ACS PUMS 2020–2024 households by tenure × householder age × bedrooms × household size, allocated to counties by tract households; room to spare = bedrooms − people ≥ 2; crowded = people > bedrooms + 1 (studios count as one bedroom; 5+ top-coded, so both are lower bounds)",
        counties: mismatch.map((m) => ({ ...m, name: contexts.find((c) => c.geoid === m.geoid)?.name })),
      },
      counties: demoCounties,
    },
    hazards: {
      method: "Hazard construction add-ons (% of hard cost, assumptions/hazards.yaml) by tier: wind (HUD wind zones II–III; Florida HVHZ = Miami-Dade, Broward; Alaska special wind region, local determination), flood (FEMA NFHL A/V share of mapped land × new-building share; where the digital map covers under 90% of a county's land, Westmoreland in Pennsylvania at about 2%, the share of the county's land instead, flood land counted only where mapped, which reads low; freeze-5), seismic (USGS ASCE 7-16 S_DS, Site Class D → 2018/2021 IRC category), snow (HUD roof-load zones), cold (PNNL IECC climate zone). Structural = max(wind, seismic); others add. Multiplier = ((1 + add-on) / (1 + add-on at the cost source))^(1 − share already in permit valuations). Insurance: national median per home × (county homeowners premium ÷ national − 1) × growth since 2022 (Treasury FIO 2022; RHFS 2024), plus expected flood insurance in A/V zones (OpenFEMA v3). Wildfire and NRI-based tiers wait for a terms check (D-055).",
      attribution: "This product uses the Federal Emergency Management Agency's OpenFEMA API, but is not endorsed by FEMA.",
      missing_tables: missingHazardTables,
      counties: hazardMath,
    },
    sensitivity,
    yearly_outputs: todYearly(yearlyOut),
  };
  // E-135 amendment 1: each lever block that took the downturn stress path says so, with the same label.
  if (SC_ENV) {
    const blocks = out as unknown as Record<string, Record<string, unknown> | undefined>;
    const tag = (k: string, appliesTo: string) => { if (blocks[k]) blocks[k]!.stress_path = stressTag(appliesTo); };
    if (commercial) tag("commercial_by_right_scenario", "every variant in this block (rates, credit, costs vs values, demand absorption)");
    if (mfd) tag("manufactured_housing_scenario", mfd.terms.channel === "chassis" ? "the chassis channel (demand absorption; its value-gap cost inputs stay at today's rates, as the run's value-gap block does)"
      : "only the chassis entry in other_variants (marked stress_path); this variant reads the baseline and does not take the stress");
    if (oc) tag("office_conversion_scenario", "every variant and cross-check in this block (rates, credit, demand absorption)");
  }
  // D-275 (A3, review): without the ADU component every ADU block says so beside its zeros (not an estimate).
  if (NO_ADU.on) {
    const omitted = "omitted (--fresh-without-adu, D-275): zero by construction, not an estimate";
    const o = out as unknown as { scenarios?: { scenario?: string; omitted?: string }[]; place?: { scenarios?: Record<string, Record<string, unknown>> } };
    for (const sc of o.scenarios ?? []) if (sc.scenario?.startsWith("adu")) sc.omitted = omitted;
    for (const [k, v] of Object.entries(o.place?.scenarios ?? {})) if (k.startsWith("adu")) v.omitted = omitted;
  }
  mkdirSync(OUT_DIR, { recursive: true });
  const path = `${OUT_DIR}/run_${stateFips}.json`;
  writeFileSync(path, JSON.stringify(out, null, 2) + "\n");
  if (PART_DIR) {
    mkdirSync(PART_DIR, { recursive: true });
    const n = draws, buf = Buffer.alloc(partDraws.length * n * 4);
    partDraws.forEach((x, i) => Buffer.from(x.v.buffer, x.v.byteOffset, n * 4).copy(buf, i * n * 4));
    writeFileSync(`${PART_DIR}/district_parts_${stateFips}.f32`, buf);
    writeFileSync(`${PART_DIR}/district_parts_${stateFips}.json`, JSON.stringify({ what: "each district's five-year draws from each county part, every scenario (D-402; read only)", run_id: id, draws: n,
      layout: "Float32 little-endian, one block of draws per part, in the order of parts", data: `district_parts_${stateFips}.f32`,
      parts: partDraws.map((x) => ({ chamber: x.ch, scenario: x.id, district: x.d, county: x.c })) }) + "\n");
  }
  if (DISTRICT_DRAWS.size) {
    const series: Record<string, Record<string, Record<string, number[]>>> = {};
    for (const x of districtDraws) ((series[x.ch] ??= {})[x.id] ??= {})[x.d] = Array.from(x.v, (y) => Math.round(y * 1000) / 1000);
    writeFileSync(`${OUT_DIR}/district_draws_${stateFips}.json`, JSON.stringify({ run_id: id, draws, scenarios: [...DISTRICT_DRAWS], series }) + "\n");
  }
  // D-387: GLASSBOX_SCENARIO_DRAWS=1 writes each scenario's county, year and draw values (Float32, county-major) and the
  // TOD station-area homes by tract beside the run file (scenario_draws_<fips>/), so the lever checks can compare two
  // runs draw by draw. Reading only, like D-271's district draws: no figure, run ID or panel key changes.
  if (process.env.GLASSBOX_SCENARIO_DRAWS) {
    const dir = `${OUT_DIR}/scenario_draws_${stateFips}`;
    mkdirSync(dir, { recursive: true });
    const series: [string, Float64Array[][] | undefined][] = [["adu_benchmark", adu.countyYearDraws], ["missing_middle_benchmark", middle.countyYearDraws], ["parking_benchmark", parking.countyYearDraws],
      ["tod_benchmark", tod.countyYearDraws], ["fee_benchmark", fees.countyYearDraws], ["adu_all_types", aduAll?.countyYearDraws],
      ["lot_size_cap_total", lotCap?.countyYearDraws], ["lot_size_cap_splits", lotCap?.split.countyYearDraws], ["lot_size_cap_subdivisions", lotCap?.subdivision.countyYearDraws],
      ["single_stair_cost_channel", stair?.costChannel.countyYearDraws], ["adu_covered", coveredForDump]];
    const index: Record<string, unknown> = { run_id: id, draws, years: years.length, counties: contexts.map((c) => c.geoid), files: [] as string[] };
    for (const [name, cy] of series) {
      if (!cy) continue;
      const buf = new Float32Array(contexts.length * years.length * draws);
      cy.forEach((yd, ci) => yd.forEach((x, h) => buf.set(x.subarray(0, draws), (ci * years.length + h) * draws)));
      writeFileSync(`${dir}/${name}.f32`, Buffer.from(buf.buffer));
      (index.files as string[]).push(name);
    }
    const tracts = stationAreas(tractRows.map((t) => ({ ...t, geoid: t.tract })), majorStops, todRadius, todMaxDensity, busStops);
    index.tod_station_area_homes_by_tract = Object.fromEntries([...tracts].map(([k, a]) => [k, a.housingUnits]));
    index.tod_station_area_homes_by_county = Object.fromEntries(contexts.map((c, i) => [c.geoid, todHomes[i]]));
    index.county_homes_from_tracts = Object.fromEntries(contexts.map((c) => [c.geoid, tractRows.filter((t) => t.geoid === c.geoid).reduce((x, t) => x + t.housingUnits, 0)]));
    writeFileSync(`${dir}/index.json`, JSON.stringify(index) + "\n");
  }
  // D-387 (lane U/F, docs/f5-wiring/UF.md): GLASSBOX_ELIGIBILITY_DUMP=<path> writes the eligible-lot and lot-room draws at
  // the run's lever settings (room share after the setbacks factor), in parta/l0.ts's shape. Reading only.
  if (process.env.GLASSBOX_ELIGIBILITY_DUMP) {
    const ac = aduCounties();
    writeFileSync(process.env.GLASSBOX_ELIGIBILITY_DUMP, JSON.stringify({ what: "eligible lots (l0, unrounded) and lot-room share per county and draw at the run's lever settings (D-387; docs/f5-wiring/UF.md)", run_id: id, grid_key: process.env.GLASSBOX_GRID_KEY ?? null, draws, seed, lever_settings: leverSettings,
      counties: Object.fromEntries(contexts.map((c, i) => [c.geoid, { density_class: c.densityClass ?? null, basis: eligibility[i]?.basis ?? null,
        l0: Array.from(c.eligibleLotsDraws ?? new Float64Array(draws).fill(c.sfDetached)), room_share: ac[i]!.roomShareDraws ? Array.from(ac[i]!.roomShareDraws!, (x) => Number(x.toFixed(5))) : null }])) }) + "\n");
  }
  mark("assemble and write output");
  writeFileSync(`${OUT_DIR}/profile_${stateFips}.json`, JSON.stringify({
    state_fips: stateFips, run_id: id, draws, sensitivity_draws: SENSITIVITY_DRAWS,
    total_ms: Math.round(performance.now() - tStart), peak_rss_mb: Math.round(process.resourceUsage().maxRSS / 1024),
    phases: prof, scenario_ms: scenarioMs, ...(values.live ? { live_cache: { on: LIVE_CACHE, blocks: liveStatus }, load_avg_1m: Math.round(loadavg()[0]! * 100) / 100 } : {}),
  }, null, 2) + "\n");

  // D-157 no-inspection rule: for a masked state the JSON above is still written (golden tests need it), but no number
  // reaches the terminal unless GLASSBOX_NO_INSPECT_OVERRIDE gives a reason (authorised scoring only; logged).
  if (suppressTerminal(stateFips)) {
    console.log(`\nGlassbox run ${id} — state FIPS ${stateFips}`);
    console.log(noticeFor(stateFips));
    console.log(`Output file: ${path}\n`);
    if (!napkin.ok) process.exitCode = 2;
    return;
  }

  const [y0, y1] = [baseline.years[0], baseline.years[baseline.years.length - 1]];
  const pct = (r: Range) => `${((r.p50 / baseline.state.total.p50) * 100).toFixed(1)}%`;
  console.log(`\nGlassbox run ${id} — state FIPS ${stateFips}, ${y0}–${y1}`);
  console.log(`Baseline ${BASELINE_METHOD} fitted to permits ${baseline.fitYears[0]}–${baseline.fitYears[1]}; ${baseline.counties.length} counties; ${draws.toLocaleString()} paired simulated futures.`);
  console.log(`Shocks fade with persistence ρ ≈ ${persistence.rho.toFixed(2)} (estimated from ${persistence.counties} counties); rates held at ${(treasury10y * 100).toFixed(2)}% (start-period average ${(treasuryStart * 100).toFixed(2)}%), costs vs values ${drift0}%/yr.`);
  if (excluded.length) console.log(`Excluded ${excluded.length} geographies without a full permit record (listed in the JSON).`);
  console.log(`Eligible single-family lots by confidence: ${byConfidence} (high = county parcel counts; medium = rural/suburban national estimate, typical held-out error 3–4%; low = urban, rowhouse or dense core).`);
  console.log(`Economic conditions: ${ECONOMY}${ECON ? "" : " (default; --economy expansion or downturn to compare)"}. ${ECON?.f.framing ?? "Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from historical periods); it does not forecast the housing cycle."}`);
  console.log(`  The baseline ran high in the 2005 to 2009 bust and low in the 2010s expansion.`);
  if (ECONOMY === "downturn") console.log(`  Note: ${DOWNTURN_STRESS_LABEL} (ADU, missing-middle and TOD results, and lever blocks marked stress_path; D-173).`);
  console.log(`\nUnder current law, ${UNDER}, about ${fmtRange(baseline.state.total)} homes are likely to be permitted ${y0}–${y1},`);
  console.log(`compared with ${fmt(baseline.state.recentAnnualMean)} a year recently.`);
  console.log(baseline.d336 ? `${D336_LABEL}\n` : baseline.e200 ? `${E200_LABEL}\n` : "");
  console.log(`ADU benchmark (one ≥${v(bench, "adu_min_size_sqft")} sq ft detached ADU per single-family lot, no parking):`);
  console.log(`  about ${fmtRange(adu.state.total)} additional homes over ${y0}–${y1} ${UNDER} (${pct(adu.state.total)} of baseline).`);
  if (aduTypes.length) {
    console.log(`  all ADU types: about ${fmtRange(range(allTypesDraws))} ${UNDER} — the benchmark counts new detached ADUs only; all types adds conversions, junior ADUs and attached additions, which most permit counts include.`);
  }
  if (aduTransfer) console.log(`  decisive assumption — transfer from California (${UNDER}): ${transferPins.map((v) => `factor ${v} → ${fmt(aduTransfer.five_year_total_p50_at[`factor_${v}`]!)}`).join(", ")}`);
  console.log(`Missing-middle benchmark (${v(bench, "middle_min_units")}–${v(bench, "middle_max_units")} homes on single-family lots, ≤${v(bench, "middle_max_stories")} stories; current parking rules):`);
  console.log(`  about ${fmtRange(middle.state.total)} additional homes ${UNDER} (${pct(middle.state.total)} of baseline).`);
  console.log(F5_PARKING_CAP === undefined ? `Parking benchmark (minimums removed for 2+ home buildings):` : `Parking benchmark (minimums capped at ${F5_PARKING_CAP} spaces per home for 2+ home buildings; the saving is the spaces between the requirement and the larger of the cap and builders' own choice, D-383):`);
  console.log(`  about ${fmtRange(parking.state.total)} additional homes ${UNDER} (${pct(parking.state.total)} of baseline);`);
  console.log(`  decisive assumption σ (${UNDER}): ${sigmaPins.map((v) => `σ ${v} → ${fmt(parkingSigma.five_year_total_p50_at[`sigma_${v}`]!)}`).join(", ")}`);
  console.log(`  developers still build about ${parking.spacesBuiltAnywayPerUnit.p50.toFixed(1)} of ${parking.spacesRequiredPerUnit.p50.toFixed(1)} required spaces per home.`);
  console.log(`  ${PARKING_EVIDENCE.evidence_label}.`);
  console.log(`TOD benchmark (higher density within ${todRadius} mi of major transit stops; ${fmt(todHomes.reduce((a, b) => a + b, 0))} homes there today outside already-dense tracts):`);
  console.log(`  about ${fmtRange(tod.state.total)} additional homes ${UNDER} (${pct(tod.state.total)} of baseline).`);
  if (commercial) {
    console.log(`Housing by right on commercial land (${COMMERCIAL_VARIANTS[commercial.variant].label}; off by default, E-078):`);
    console.log(`  about ${fmtRange(commercial.state.total)} additional homes ${UNDER} (${pct(commercial.state.total)} of baseline); other variants: ${commercial.others.map((o) => `${o.variant} ${fmt(o.five_year_total.p50)}`).join(", ")}.`);
  }
  if (lotCap) {
    console.log(`Statewide minimum-lot-size cap (${LOT_SIZE_CAP_VARIANTS[lotCap.variant].label}; off by default, E-079):`);
    console.log(`  about ${fmtRange(lotCap.state.total)} additional homes ${UNDER} (${pct(lotCap.state.total)} of baseline): lot splits ${fmt(lotCap.split.state.total.p50)}, new subdivisions ${fmt(lotCap.subdivision.state.total.p50)}; other variants: ${lotCap.others.map((o) => `${o.variant} ${fmt(o.five_year_total.p50)}`).join(", ")}.`);
  }
  if (mfd) {
    console.log(`Manufactured and modular housing (${mfd.terms.label}; off by default, E-087):`);
    console.log(`  about ${fmtRange(mfd.state.total)} added ${mfd.terms.channel === "modular" ? "modular homes" : "manufactured homes (NOT in building-permit counts)"} over five years ${UNDER}; other variants: ${mfd.others.map((o) => `${o.variant} ${fmt(o.five_year_total.p50)}`).join(", ")}.`);
    if (mfd.lens) console.log(`  value-gap lens: ${mfd.lens.value_gap_counties_closed_at_median} of ${mfd.lens.value_gap_counties} value-gap counties close their median gap with a manufactured home.`);
  }
  if (officeConv) {
    if (!oc) console.log(`Office-to-residential conversion (--office-conversion ${officeConv.variant}; off by default, E-091): not estimated for this state (Pennsylvania only).`);
    else {
      const sub = finiteRange(oc.r.subsidyPerAddedHomeDraws), pub = finiteRange(oc.r.publicCostPerHomeDraws);
      console.log(`Office-to-residential conversion (${oc.r.terms.label}; layers: ${oc.r.layers.length ? oc.r.layers.join(", ") : "none"}; off by default, E-091/E-092; homes from office conversion, NOT new-construction permits):`);
      console.log(`  added by the programme about ${fmtRange(oc.r.added.state.total)} homes ${UNDER}; grant per added home ${sub ? `$${fmt(sub.p50)} ($${fmt(sub.p10)}–$${fmt(sub.p90)})` : "n/a (no homes added)"}; programme cost $${fmt(range(oc.r.spendDraws).p50)} over five years; public money per home it induces ${pub ? `$${fmt(pub.p50)}` : "n/a"}.`);
      console.log(`  without public money about ${fmtRange(oc.r.market.state.total)} homes; with the layers alone ${fmtRange(oc.r.layered.state.total)}; other variants: ${(Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).filter((v) => v !== oc.variant).map((v) => `${v} ${fmt(oc.all[v].added.state.total.p50)}`).join(", ")}.`);
      for (const m of oc.layerTable) console.log(`  ${m.label} gap per home (p50) by layer: ${Object.entries(m.gap_per_home_after).map(([k, v]) => `${k} $${fmt(v.p50)}`).join("; ")}.`);
    }
  }
  if (clock) {
    console.log(`Permit clock (${APPROVAL_CLOCK_VARIANTS[clock.variant].label}; off by default, E-080):`);
    console.log(`  about ${fmtRange(clock.state.total)} additional ${clock.target === "new 1-unit homes" ? "homes" : "ADUs"} ${UNDER} (${pct(clock.state.total)} of baseline); months saved ${clock.effect.saved.length ? range(clock.effect.saved).p50.toFixed(2) : "0"}; other variants: ${clock.others.map((o) => `${o.variant} ${o.five_year_total ? fmt(o.five_year_total.p50) : "not run (needs exclusions)"}`).join(", ")}.`);
  }
  if (stair) {
    console.log(`Single-stair buildings (${SINGLE_STAIR_VARIANTS[stair.variant].label}; off by default, E-086):`);
    console.log(`  about ${fmtRange(stair.costChannel.state.total)} additional homes ${UNDER} (${pct(stair.costChannel.state.total)} of baseline), from the stair-and-corridor saving; other variants: ${stair.others.map((o) => `${o.variant} ${fmt(o.five_year_total.p50)}`).join(", ")}.`);
    console.log(`  possible additional effect, evidence limited: about ${fmtRange(stair.smallLotChannel.state.total)} more on small lots a one-stair building makes usable (judgment; may overlap the missing-middle and lot-size levers on the same lots; not in the headline, D-126).`);
  }
  console.log(`Fee benchmark (fees cut from $${fmt(feeBefore)} to $${fmt(feeBefore * (1 - cut))} per home):`);
  console.log(`  about ${fmtRange(fees.state.total)} additional homes ${UNDER} (${pct(fees.state.total)} of baseline);`);
  console.log(`  median over the draws: ${impliedRange.p50.toFixed(1)}% more homes per 1% cut in development cost (at central inputs, a diagnostic: ${impliedResponse.toFixed(1)}%).`);
  console.log(`  decisive assumption σ (spread of project returns; ${UNDER}): ${sigmaPins.map((v) => `σ ${v} → ${fmt(feeSigma.five_year_total_p50_at[`sigma_${v}`]!)}`).join(", ")}`);
  if (feesLocal) {
    console.log(`Fee companion (same 50% cut, on each county's documented-or-pooled fee level, E-101):`);
    const fsv = (["urban", "suburban", "rural"] as const).map((k) => [k, feeSaving(k)] as const).filter(([, x]) => x).map(([k, x]) => `$${fmt(x!.p50)} (${k})`).join(", ");
    console.log(`  about ${fmtRange(feesLocal.state.total)} additional homes ${UNDER}; saves about ${fsv} per home vs $${fmt(feeBefore * cut)} in the benchmark.`);
  }
  for (const n of [...adu.notes, ...middle.notes, ...parking.notes, ...fees.notes]) console.log(`  note: ${n}`);
  console.log(`\nWhat matters most (largest swing in the statewide median, 10th→90th percentile of one assumption; ${UNDER}):`);
  if ("scenarios" in sensitivity) {
    for (const [name, res] of Object.entries(sensitivity.scenarios)) {
      const top = res.tornado.slice(0, 3).map((b) => `${b.label} [${b.evidence}] ${fmt(b.result_at_low)}→${fmt(b.result_at_high)}`);
      console.log(`  ${name}: ${top.join("; ")}`);
    }
    console.log(`  baseline: ${sensitivity.baseline.map((b) => `${b.assumption} ${fmt(b.p50)}`).join("; ")}`);
  } else console.log(`  ${sensitivity.status}`);
  const vgCounts = ["seasonal / second-home market", "value gap", "demand", "zoning", "none dominant"].map((k) => `${k} ${valueGaps.filter((x) => x.constraint === k).length}`).join(", ");
  console.log(`\nValue gap (new single-family home; D-061): binding constraint by county — ${vgCounts}.`);
  console.log(`  Net homes ${y0}–${y1} ${UNDER} = new permitted ${fmtRange(baseline.state.total)} + long-term vacant returned, net ${fmtRange(range(rehabStateDraws))} = ${fmtRange(range(netHomesDraws))}.`);
  if (placed) {
    console.log(`  Manufactured homes placed ${y0}–${y1} (${UNDER}; not in permit counts; Census MHS shipments × the region's placement ratio) ${fmtRange(range(placed.state))}; net homes with them = ${fmtRange(range(addDraws(netHomesDraws, placed.state)))}.`);
    if (mfd) console.log(mfd.terms.channel === "modular"
      ? `    ${mfd.variant} adds modular homes, which are in permit counts: not added to this line.`
      : `    + ${mfd.variant} increment (manufactured homes, not in permit counts) ${fmtRange(mfd.state.total)}; with it = ${fmtRange(range(addDraws(addDraws(netHomesDraws, placed.state), mfd.stateTotalDraws)))}.`);
  }
  if (lihtc) console.log(`  Federal LIHTC expansion (${UNDER}; current law from 2026; added credit-financed homes placed in service ${y0}–${y1}, not in the permit baseline) ${fmtRange(range(lihtc.total))}; net homes with it = ${fmtRange(range(addDraws(netHomesDraws, lihtc.total)))}.`);
  if (oc && ocHomes) console.log(`  Homes from office conversion ${y0}–${y1} (${UNDER}; not new-construction permits; ${oc.variant}) ${fmtRange(range(ocHomes))}; net homes with them = ${fmtRange(range(addDraws(netHomesDraws, ocHomes)))}.`);
  if (SLK) console.log(`  STRESS SCENARIO, NOT A FORECAST: high mortgage-rate lock-in (${SLK.level}; D-165).`);
  console.log(`  Homes reaching the market for new households ${UNDER} (adds ${fmtRange(range(releaseStateDraws))} released by older owners — turnover, not net additions) = ${fmtRange(range(toMarketDraws))}.`);
  const short = demoCounties.filter((c) => c.balance_2027_2031.reading.startsWith("shortage")).length;
  console.log(asOf ? "Demographics: not run as of a past date (projection inputs postdate the cutoff)." : `Demographics (D-062; ${UNDER}): ${short} of ${demoCounties.length} counties short of homes 2027–2031 (net household growth > new homes + net vacant returns).`);
  if ("counts" in longRangeOut) {
    const lc = (longRangeOut.counts as Record<string, Record<string, Record<string, { areas: number; likely_tips_into_surplus_2030s: number; short_term_shortage_long_term_surplus_risk: number }>>>);
    const line = (v: string) => { const c = lc[v]!.central!; return `${c.counties!.likely_tips_into_surplus_2030s} of ${c.counties!.areas} counties likely tip into surplus in the 2030s (${c.counties!.short_term_shortage_long_term_surplus_risk} short-term shortage, possible long-term surplus); districts ${c.upper_districts!.likely_tips_into_surplus_2030s}/${c.upper_districts!.areas} upper, ${c.lower_districts!.likely_tips_into_surplus_2030s}/${c.lower_districts!.areas} lower`; };
    console.log(`${LONG_RANGE_LABEL[0]!.toUpperCase()}${LONG_RANGE_LABEL.slice(1)} (E-094), 2027–${LR_LAST_YEAR}, ${UNDER}: baseline ${line("baseline")}. With reform: ${Object.keys(lc).filter((v) => v !== "baseline").map((v) => `${v} ${lc[v]!.central!.counties!.likely_tips_into_surplus_2030s}`).join(", ")} counties. Ranges are wide; homes after 2031 are held at the 2031 pace (judgment).`);
  } else console.log(`Long-range context: ${(longRangeOut as { status: string }).status}.`);
  if (economyOut) {
    console.log(`\nThe reform comparison under each economy (E-134; five-year totals ${y0}–${y1}, median and 80% range; reform increments over current law):`);
    for (const c of ECONOMIES) {
      const e = economyOut.conditions[c]!;
      const inc = Object.entries(e.increments_five_year).map(([k, r]) => `${k.replace(/_benchmark$/, "").replace(/_/g, " ")} ${r ? `+${fmt(r.p50)} (${fmt(r.p10)}–${fmt(r.p90)})` : RAIL_NOT_AVAILABLE}`).join("; ");
      console.log(`  ${e.under}${e.chosen ? " (chosen)" : ""}: current law ${fmtRange(e.baseline_five_year)}; ${inc}.`);
    }
    console.log("  Parking and fee increments are computed on baseline homes and move with it. ADU, missing-middle and TOD increments do not read the baseline:");
    console.log(`  under expansion they equal typical (there is no expansion stress path). For ADU, missing middle and TOD, ${DOWNTURN_STRESS_LABEL} (E-135, D-173).`);
  }
  console.log(`\nNapkin check (${UNDER}): baseline median pace is ${napkin.ratio.toFixed(2)}× the recent pace — ${napkin.ok ? "within" : "OUTSIDE"} the 0.5–1.5× review band.`);
  if (flags.length) console.log(`Counties flagged for review: ${flags.map((f) => `${f.name} ${f.ratio.toFixed(2)}×`).join(", ")}`);
  console.log(`Treasury 10-year used: ${rateRow.ust_10y_pct!.toFixed(2)}% (${rateRow.year} average). Full result, assumptions and calculation inputs: ${path}`);
  console.log(`Reproduce run ${id}: ${command}   (data: ${provenance.mode}; checksums in the JSON)\n`);
  if (!napkin.ok) process.exitCode = 2;
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? (process.env.GLASSBOX_STACK ? e.stack : e.message) : e);
  process.exit(1);
});
