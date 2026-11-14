/**
 * Benchmark scenarios — ADU (scenario 1) and development-fee cut (scenario 5).
 *
 * What:   Homes each benchmark adds relative to current law, per county and
 *         reported year, summed to the state draw by draw (paired with the
 *         baseline: draw d uses baseline future d and parameter set d).
 * Why:    CLAUDE.md §1c / §4.4. Definitions come from assumptions/benchmarks.yaml.
 *
 * ADU method (sibling scaling, CLAUDE.md §4.3 "Uptake from sibling evidence"):
 *   California legalized ADUs statewide in 2017; once mature it permitted
 *   r_CA ADUs per single-family detached home per year. A county's mature
 *   rate is r_CA × P_county / P_CA, where P is the share of would-be ADUs
 *   that pencil (proforma.ts) at that place's rents and costs. The California
 *   level is measured per single-family detached home (ACS B25024) in the
 *   calibration, but applied per eligible lot with room (lotsWithRoom: eligible
 *   lots × room share ÷ California's room share; ADU types that need no yard
 *   room use eligible lots), so the two bases differ (D-252; Model and
 *   Assumptions limit 47). Uptake ramps up over `adu_ramp_years`; a share of
 *   these ADUs would have been built anyway (`adu_substitution_share`).
 *   Benchmark rules: one detached ADU of ≥ 600 sq ft, no parking required.
 *
 * Missing-middle method: sibling scaling from Portland's Residential
 *   Infill Project (2–6 homes allowed on single-dwelling lots since 2021),
 *   ANCHORED rather than absolute: Portland is assumed to sit at a share
 *   `mm_share_penciling_portland` of lots where middle housing pays, and a
 *   county's share is shifted from that anchor by how its prototype yield
 *   compares with Portland's: P_c = 1 − Φ(Φ⁻¹(1 − P_anchor) − ln(YoC_c / YoC_Portland) / σ).
 *   Rent and cost levels that are wrong in both places cancel; only the
 *   comparison matters. (An absolute version put Portland so deep in the tail
 *   that its observed building implied >100% uptake — see D-025.) The
 *   prototype buys an existing house (ACS median value), replaces it with
 *   `units` homes (net units − 1), and — under the benchmark — still provides
 *   the parking current Pennsylvania rules require (Portland's needed none).
 *
 * Parking method: a cost change on baseline homes in 2+ unit buildings.
 *   Repealing minimums saves the spaces developers would no longer build
 *   (`parking_share_dropped`, from Buffalo and Seattle); the spaces they
 *   build anyway — required × (1 − share dropped) — are reported.
 *   With a cap c on spaces per home (lever parking_per_home, D-383;
 *   model/src/parkingCap.ts) the saving is the spaces between the requirement
 *   and the larger of the cap and builders' own choice; at c = 0 it is the
 *   repeal above, bit for bit.
 *
 * Fee method: baseline production scales with the share of projects that
 *   pencil. Cutting fees lowers total development cost by a known ratio, which
 *   shifts every project's yield up by the same factor; with log-normal yield
 *   dispersion σ this moves P from P_before to
 *   P_after = 1 − Φ(Φ⁻¹(1 − P_before) − ln(cost_before / cost_after) / σ).
 *   Increment = baseline × (P_after / P_before − 1), phased in.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { normalCdf, normalInv } from "./normal.ts";
import { proForma, type Prototype } from "./proforma.ts";
import { taxCapitalisationFactor } from "./localCosts.ts";
import { adoptionIncrement, ramp, type AdoptionInputs } from "./scenario.ts";
import { makeRng, sample } from "./rng.ts";
import { range, type Range } from "./stats.ts";
import { parkingSavedShare, parkingSpacesBuilt } from "./parkingCap.ts";
import { chooseStoryForm, homesPerProject } from "./lotFit.ts";
import { aduPerLotIncrement, type AduPerLot } from "./aduRules.ts";
import { approvalProcessAdoption, approvalProcessAduBill, type ApprovalProcessEffect, type ProcessDelay } from "./approvalClock.ts";
import type { CostTerms } from "./proforma.ts";

const STD_NORMAL = { type: "normal" as const, mean: 0, sd: 1 };
/** FNV-1a 32-bit string hash (as model/src/params.ts), for per-county random streams. */
function fnv1a(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

export interface CountyContext {
  geoid: string;
  name: string;
  /** Single-family detached homes (ACS B25024_002). */
  sfDetached: number;
  /** Eligible single-family lots per draw (eligibility.ts); falls back to sfDetached. */
  eligibleLotsDraws?: Float64Array;
  /** Share of those lots zoned single-family-only, per draw (eligibility.ts zoningShare); default 1. */
  sfOnlyShareDraws?: Float64Array;
  /** Share of those lots of at least ~5,000 sq ft, per draw (eligibility.ts); used relative to the reference place. */
  roomShareDraws?: Float64Array;
  /** Share of added supply the local market absorbs within five years, per draw (demand.ts); default 1. */
  absorptionDraws?: Float64Array;
  /** Median gross rent, USD/month (ACS B25064). */
  medianGrossRent: number;
  /** County 1-unit permit valuation per home ÷ the reference (California) value (Census BPS). */
  costScaler: number;
  /** Permit valuation per home, all structure types (Census BPS), USD. */
  valuationPerUnit: number;
  /** Median home value (ACS B25077), USD. */
  medianValue: number;
  /** Permit valuation per home in 2+ unit buildings (Census BPS), USD. */
  valuationMultiPerUnit: number;
  /** Share of recent permitted homes in 2+ unit buildings (Census BPS). */
  shareMultiUnit: number;
  /** Renter-occupied share of occupied single-family detached homes (ACS B25032); used by state ADU laws that allow owner-occupancy rules. */
  renterShareDetached?: number;
  /** Rural / suburban / urban by homes per square mile (eligibility.ts); selects the ADU uptake level (D-057). */
  densityClass?: "rural" | "suburban" | "urban";
  /** County type for ADU uptake: "urban" / "not urban" by where the median home sits (E-019, E-021); falls back to densityClass. */
  uptakeClass?: string;
  /** Local hazard costs per draw (hazards.ts, D-055): hard-cost multipliers relative to each prototype's cost source, and extra insurance per home per year. */
  hazard?: {
    costMultiplier: { adu: Float64Array; middle: Float64Array; midrise: Float64Array; own: Float64Array };
    insurancePerHome: { adu: Float64Array; middle: Float64Array; midrise: Float64Array };
  };
  /** County effective property-tax rate (pooled, localCosts.ts) minus the reference rate the operating share covers
   *  (ptax_reference_rate); every rental pro forma charges it on the capitalised value (E-136). Default 0. */
  propertyTaxExcess?: number;
  /**
   * Share of the county a reform reaches when it excludes named municipalities (exclusions.ts, D-082): `lots` scales
   * the lot-based scenarios (ADU, missing middle), `units` the cost-change scenarios (parking, fees). Omitted = the
   * whole county. The TOD scenario ignores it (its base is station-area homes, which a county share does not split).
   */
  reformReach?: { lots: number; units: number };
}

/** Phase B (D-288): one ADU run's adoptionIncrement inputs per draw for one county, and its current-law share. */
export interface AduLedgerInputs {
  /** base = core × lotShare: core is lots with room (or all eligible lots) × reform reach; lotShare the type's share of lots where it is possible (1 for detached). */
  base: Float64Array; core: Float64Array; lotShare: Float64Array; perLot: Float64Array; uptake: Float64Array; rampYears: Float64Array;
  substitution: Float64Array; netNewUnits: Float64Array; lawShare: Float64Array;
  /** True for the detached benchmark and types that need yard room (base = lots with room); false = all eligible lots. */
  needsYardRoom: boolean;
}

/**
 * A state's ADU law already in force (D-052). Where a state already allows a
 * detached ADU by right, the benchmark adds only what that law still lets
 * towns require; the scenario reports that increment, and what the current
 * law produces on its own as context. Per-draw values.
 */
export interface AduCurrentLaw {
  label: string;
  /** Share of lots in towns that require the owner to live on site. */
  ownerOccupancyShare: Float64Array;
  /** Share of renter-occupied lots, in those towns, where the rule stops an ADU being built. */
  ownerRuleBlocks: Float64Array;
  /** Share of lots in towns that require one parking space for the ADU. */
  parkingShare: Float64Array;
  /** Cost of one surface parking space for an ADU, USD. */
  parkingSpaceCost: Float64Array;
}

/**
 * One municipality's ADU rules today, from the local implementation tracker (W4, D-109). Pennsylvania has no state
 * ADU law, so the tracker records each town's own zoning; the benchmark then adds only what that town's rules do not
 * already allow (the D-052 logic, town by town).
 */
export interface LocalAduTown {
  /** The municipality's share of its county's single-family detached homes (ACS B25024_002, same release). */
  weight: number;
  /** adopted = a rentable ADU by right in the main single-family districts; partial = allowed with a hearing, only
   *  attached/internal, only family occupancy or only in some districts; not_adopted = the ordinance allows none. */
  status: "adopted" | "partial" | "not_adopted";
  /** The town requires the owner to live on site. */
  ownerRequired: boolean;
  /** Off-street spaces the town requires for the ADU (0 = none). */
  parkingSpaces: number;
  /** Renter-occupied share of the town's occupied single-family detached homes (ACS B25032). */
  renterShareDetached: number;
}

/**
 * Local ADU rules already in force, town by town (W4, D-109). Per county: the tracked towns with a known status;
 * every other lot in the county (untracked towns, and tracked towns whose status is unknown) takes `unknownInForce`.
 * Per-draw values.
 */
export interface LocalAduLaw {
  label: string;
  /** County GEOID → its tracked towns with a known status (weights sum to at most 1). */
  towns: ReadonlyMap<string, readonly LocalAduTown[]>;
  /** Share of the benchmark's output a 'partial' town's rules already produce (before its own modifiers). */
  partialCredit: Float64Array;
  /** Share of the benchmark's output already produced on lots whose town's rules are unknown. */
  unknownInForce: Float64Array;
  /** Share of renter-occupied lots, in towns with an owner-occupancy rule, where the rule stops an ADU. */
  ownerRuleBlocks: Float64Array;
  /** Cost of one surface parking space for an ADU, USD. */
  parkingSpaceCost: Float64Array;
}

/**
 * Share of a county's benchmark ADU output that its towns' current rules already produce, for draw d (D-109):
 * Σ_towns weight × credit × parking factor × owner factor + (1 − Σ weight) × unknownInForce, where credit is 1
 * (adopted), partialCredit (partial) or 0 (not adopted); the parking factor is P_pencil with the required spaces ÷
 * P_pencil without (`parkingFactor`, from the county's pro forma); the owner factor is 1 − the town's renter share ×
 * ownerRuleBlocks. The same terms as a state law (D-052), applied to each town with its own rules.
 */
export function localLawShare(towns: readonly LocalAduTown[] | undefined, law: LocalAduLaw, d: number, parkingFactor: (spaces: number) => number): number {
  let covered = 0, s = 0;
  for (const t of towns ?? []) {
    if (!(t.weight >= 0)) throw new Error("local ADU law: a town weight must be non-negative");
    covered += t.weight;
    if (t.status === "not_adopted") continue;
    const credit = t.status === "adopted" ? 1 : law.partialCredit[d]!;
    const owner = t.ownerRequired ? 1 - t.renterShareDetached * law.ownerRuleBlocks[d]! : 1;
    s += t.weight * credit * (t.parkingSpaces > 0 ? parkingFactor(t.parkingSpaces) : 1) * owner;
  }
  if (covered > 1 + 1e-9) throw new Error(`local ADU law: town weights in one county sum to ${covered.toFixed(4)} (> 1)`);
  return s + Math.max(0, 1 - covered) * law.unknownInForce[d]!;
}

export interface ReferenceContext {
  name: string;
  medianGrossRent: number;
  /** Cost scaler on the same basis as CountyContext.costScaler (default 1). */
  costScaler?: number;
  /** Median home value, USD (needed when the prototype buys land). */
  medianValue?: number;
  /**
   * Share of the reference place's single-family lots with room (~5,000 sq ft+),
   * from the same validated model. A county's eligible lots scale by its room
   * share relative to this, so the borrowed rate stays like-for-like.
   */
  roomShare?: number;
  /** The reference place's extra insurance per home per year, per draw (D-055). */
  insurancePerHome?: Float64Array;
  /** The reference place's property-tax rate above the operating share's (E-136); default 0. */
  propertyTaxExcess?: number;
}

/** Eligible lots for draw d: lots × (room share ÷ reference room share), when both are known. */
export function lotsWithRoom(c: CountyContext, ref: ReferenceContext, d: number): number {
  const lots = c.eligibleLotsDraws?.[d] ?? c.sfDetached;
  const room = c.roomShareDraws?.[d];
  return room !== undefined && ref.roomShare ? lots * (room / ref.roomShare) : lots;
}

export interface ScenarioResult {
  scenario: string;
  years: number[];
  counties: { geoid: string; name: string; byYear: Range[]; total: Range }[];
  state: { byYear: Range[]; total: Range };
  stateTotalDraws: Float64Array;
  /** Five-year total per county, per draw (same order as `counties`): city-level retrocasts scale a county's draws. */
  countyTotalDraws?: Float64Array[];
  /** State total per reported year, per draw: retrocasts sum the scored years draw by draw (D-072). */
  stateYearDraws?: Float64Array[];
  /** Per county, per reported year, per draw (same order as `counties`): city retrocasts scored on a sub-window (D-102). */
  countyYearDraws?: Float64Array[][];
  /** Diagnostics: e.g. how often a bound was hit. */
  notes: string[];
}

export function summarize(
  scenario: string,
  years: number[],
  counties: { geoid: string; name: string }[],
  countyYear: Float64Array[][],
  draws: number,
  notes: string[] = [],
): ScenarioResult {
  const H = years.length;
  const stateYear = Array.from({ length: H }, () => new Float64Array(draws));
  const countyTotalDraws: Float64Array[] = [];
  const out = counties.map((c, i) => {
    const total = new Float64Array(draws);
    for (let h = 0; h < H; h++) {
      const yd = countyYear[i]![h]!;
      for (let d = 0; d < draws; d++) {
        total[d]! += yd[d]!;
        stateYear[h]![d]! += yd[d]!;
      }
    }
    countyTotalDraws.push(total);
    return { geoid: c.geoid, name: c.name, byYear: countyYear[i]!.map(range), total: range(total) };
  });
  const stateTotalDraws = new Float64Array(draws);
  for (let h = 0; h < H; h++) for (let d = 0; d < draws; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  return { scenario, years, counties: out, state: { byYear: stateYear.map(range), total: range(stateTotalDraws) }, stateTotalDraws, countyTotalDraws, stateYearDraws: stateYear, countyYearDraws: countyYear, notes };
}

/** ADU prototype per the benchmark: one detached unit, no parking, owner's lot. */
/** One California county-year of ADU permits used to fit uptake levels (D-051, D-057). */
export interface AduCalibration {
  densityClass: "rural" | "suburban" | "urban";
  /** Uptake type of this calibration county (E-021: "urban" / "not urban"); falls back to densityClass. */
  uptakeType?: string;
  permits: number;
  sfDetached: number;
  medianGrossRent: number;
  /** County median home value (ACS); uptake scales with it (E-011, D-064). */
  medianValue: number;
  costScaler: number;
  treasury10y: number;
  /** County GEOID (E-100): a run county with its own tuning rows shrinks toward them (n ÷ (n + 1/s²), n = its permits). */
  geoid?: string;
  /** E-136: the calibration county's own local costs, priced as every county's are: property-tax rate above the reference
   *  and extra insurance per home per year (per draw). Default 0. */
  propertyTaxExcess?: number;
  insurancePerHome?: Float64Array;
}

export function aduPrototype(minSqft: number): Prototype {
  return { id: "adu_detached", unitsPerProject: 1, netNewUnits: 1, sqftPerUnit: minSqft, parkingSpaces: 0, needsLand: false, investor: "small_local" };
}

export function runAduBenchmark(args: {
  counties: CountyContext[];
  reference: ReferenceContext;
  treasury10y: number;
  years: number[];
  draws: number;
  params: Draws;
  minSqft: number;
  currentLaw?: AduCurrentLaw;
  /** Local ADU rules town by town (W4, D-109), for a state with no state ADU law; not combined with `currentLaw`. */
  localLaw?: LocalAduLaw;
  /**
   * California county ADU permits (tuning counties and years only, D-051/D-057). Annual uptake among
   * lots where an ADU pencils is fitted per county type, draw by draw with that draw's σ and costs:
   * A_type = Σ permits / Σ (P_pencil × single-family homes × (value ÷ reference)^β) over that type's California counties.
   */
  calibration: AduCalibration[];
  /** True outside California: uptake × the cross-state transfer factor (D-051): the flat factor, or `transferByType`. */
  outsideCalibrationState?: boolean;
  /** E-100 (D-137): the state's transfer factor per uptake type, per draw (aduPool.ts: partial pooling of the
   *  out-of-state evidence); replaces the flat adu_transfer_factor_outside_ca when given (outside California only). */
  transferByType?: Record<string, Float64Array>;
  /** E-047: risk premium and construction spread for the California calibration rows when a stress changes today's
   *  conditions (the historical permits were built under the unstressed values); default = the run's own draws. */
  calibrationCredit?: { riskPremium: Float64Array; constructionSpread: Float64Array };
  /**
   * Retrocast refit before any post-reform permits exist (D-072): a prior mature ADU rate per single-family home per
   * year, by uptake type, per draw. The calibration rows then supply only the reference counties' stock, rents,
   * values and costs (their `permits` are ignored): A_type = rate × Σ homes / Σ (P_pencil × homes × value factor).
   */
  priorRate?: Record<string, Float64Array>;
  /**
   * ADU other-types variant (D-076, E-053): the same mechanics for one other ADU type (garage conversion, interior
   * conversion or junior ADU, attached addition), per draw: its size, its cost per sq ft and rent relative to the
   * detached benchmark, the share of single-family lots where it is possible, and its share of the calibration
   * places' ADU permits (the level is fitted on that share of the permits). Types that need yard room use the lot-room
   * adjustment; conversions do not.
   */
  /** E-054 (D-076): the share of the calibration places' ADU permits that are the benchmark's own type (detached), per
   *  draw; the benchmark's level is fitted on that share. Omitted = all permits (as-of retrocasts, where the share is
   *  post-cutoff evidence). Ignored when `variant` is set (it has its own share). */
  calibrationShare?: Float64Array;
  variant?: { name: string; sqft: Float64Array; costRatio: Float64Array; rentRatio: Float64Array; lotShare: Float64Array; permitShare: Float64Array; needsYardRoom: boolean };
  /** E-065 (D-089): seed for the county noise streams (the run's seed); the streams also depend on each county's FIPS. */
  seed?: number;
  /** Retrocasts scored on towns (D-101): county FIPS → weight (the towns' share of the county's single-family homes);
   *  the gross is also summed per year and draw with these weights. Omitted = not computed (production). */
  countyWeights?: ReadonlyMap<string, number>;
  /** P1 lever 3 (E-080, D-116; approvalClock.ts): a permit clock on the county rows only (California's calibration rows
   *  keep their own conditions), per draw: the survey all-in cost per sq ft × costFactor (≤ 1; not the parking cost) and the
   *  risk premium − premiumCut. Omitted = none. The current-law share (lawShare) is computed with the clock too, so the
   *  increment over current law leaves out the clock's effect on ADUs the current law already allows (E-080); the
   *  covered draws below include them (E-083). */
  countyApproval?: { costFactor: Float64Array; premiumCut: Float64Array };
  /** E-083 (D-119): also return `coveredCountyYearDraws`, the ADUs on every reached lot [county][year][draw] before the
   *  current-law split (the increment plus what the current law alone produces). Omitted = not computed. */
  reportCovered?: boolean;
  /** Phase B (D-288): also return `ledgerInputs`, each county's adoptionIncrement inputs per draw and its current-law
   *  share, so a package of ADU types can share one lot ledger (model/src/siteInventory.ts). Omitted = not computed;
   *  the results are the same either way. */
  captureLedgerInputs?: boolean;
  /** D-384 lever adu_per_lot (omitted = 1, official): setting 0 adds none; 2 adds a second unit on lots that can repeat
   *  (detached and attached), at secondUnitFactor per draw (aduRules.ts secondUnitFactorDraws). */
  aduPerLot?: AduPerLot;
  secondUnitFactor?: Float64Array;
  /** D-384 lever owner_occupancy: [county][draw] factor on the bill's increment (aduRules.ts ownerRuleFactors); omitted = 1. */
  ownerFactor?: Float64Array[];
  /** D-385 levers by_right and design_standards (approvalClock.ts approvalProcessEffect): county rows only; current-law
   *  ADUs stay at their by-right figure and the lever's whole loss is charged to the bill (approvalProcessAduBill). */
  approvalProcess?: ApprovalProcessEffect;
}): ScenarioResult & { ledgerInputs?: AduLedgerInputs[]; currentLawAlone?: Range; uptakeLevels: Record<string, Range>; grossStateYearDraws: Float64Array[]; grossBeforeAbsorptionStateYearDraws: Float64Array[]; grossWeightedYearDraws?: Float64Array[]; coveredCountyYearDraws?: Float64Array[][] } {
  const { counties, reference, treasury10y, years, draws: D, params, currentLaw: law, localLaw: local } = args;
  if (law && local) throw new Error("runAduBenchmark: a state ADU law and local ADU rules are not combined");
  const proto = aduPrototype(args.minSqft);
  const rampY = get(params, "adu_ramp_years");
  const subst = get(params, "adu_substitution_share");
  const costRef = get(params, "adu_all_in_cost_per_sqft_ca");
  const rentRatio = get(params, "adu_rent_to_median_ratio");
  const opex = get(params, "opex_vacancy_share");
  const premium = get(params, "risk_premium_small_builder");
  const cSpread = get(params, "construction_rate_spread");
  const months = get(params, "adu_construction_months");
  const sigma = get(params, "yield_dispersion");

  const calPremium = args.calibrationCredit?.riskPremium ?? premium, calSpread = args.calibrationCredit?.constructionSpread ?? cSpread;
  const v = args.variant;
  const protoFor = (d: number) => (v ? aduPrototype(v.sqft[d]!) : proto);
  const pencil = (d: number, rent: number, scaler: number, parkingCost = 0, insurance = 0, rate10y = treasury10y, prem = premium, spread = cSpread, taxExcess = 0) =>
    proForma(
      parkingCost > 0 ? { ...protoFor(d), parkingSpaces: 1 } : protoFor(d),
      { rentPerUnitMonthly: rent * rentRatio[d]! * (v ? v.rentRatio[d]! : 1), hardCostPerSqft: costRef[d]! * scaler * (v ? v.costRatio[d]! : 1), landCostPerProject: 0 },
      // Survey costs are all-in (design, permits, construction), so no separate soft costs or fees.
      { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: parkingCost, opexAndVacancyShare: opex[d]!, extraInsurancePerUnit: insurance, propertyTaxExcess: taxExcess },
      { treasury10y: rate10y, riskPremium: prem[d]!, constructionRate: rate10y + spread[d]!, constructionMonths: months[d]!, yieldDispersion: sigma[d]! },
    ).pPencil;

  // County rows only: with a permit clock (E-080), costs scaled and the premium cut; without one, `pencil` unchanged.
  const ca = args.countyApproval;
  const apA = args.approvalProcess && !args.approvalProcess.official ? args.approvalProcess : undefined;
  if (apA && (args.aduPerLot !== undefined && args.aduPerLot !== 1 || args.ownerFactor)) throw new Error("runAduBenchmark: the approval-process levers and the ADU-rules levers are not combined (untested)");
  const countyPremium = ca ? premium.map((x, d) => x - ca.premiumCut[d]!) : premium;
  // D-385: raised premiums once per run (the clock's cut, if any, is applied first, as on the county rows).
  const premPlainA = apA ? countyPremium.map((x, k) => x + apA.plain.premiumAdd[k]!) : undefined;
  const premRevA = apA ? countyPremium.map((x, k) => x + apA.reviewed.premiumAdd[k]!) : undefined;
  const pencilC = (d: number, rent: number, scaler: number, parkingCost = 0, insurance = 0, taxExcess = 0) =>
    ca ? pencil(d, rent, scaler * ca.costFactor[d]!, parkingCost, insurance, treasury10y, countyPremium, cSpread, taxExcess) : pencil(d, rent, scaler, parkingCost, insurance, treasury10y, premium, cSpread, taxExcess);

  if (args.transferByType && !args.outsideCalibrationState) throw new Error("runAduBenchmark: transferByType applies outside the calibration state only");
  const transfer = args.outsideCalibrationState && !args.transferByType ? get(params, "adu_transfer_factor_outside_ca") : undefined;
  const transferFor = (t: string | undefined, d: number) => {
    if (!args.transferByType) return transfer ? transfer[d]! : 1;
    const f = t ? args.transferByType[t] : undefined;
    if (!f) throw new Error(`runAduBenchmark: no pooled transfer factor for uptake type '${t ?? "(none)"}' (E-100)`);
    return f[d]!;
  };
  // Uptake also scales with home value (E-011, D-064): (value ÷ California reference)^β, the reference being the
  // exposure-weighted geometric mean of the calibration counties' values, so levels stay California-scaled.
  const beta = get(params, "adu_uptake_home_value_elasticity");
  // Value is measured against the average of the same county type (E-018): in California, type and value move
  // together, so one reference would push the rural level up and the urban level down. Outside California the
  // reference is the state's own average for that type (E-017: the cross-state level is the transfer factor's job).
  const meanLog = <T>(rows: T[], w: (r: T) => number, v: (r: T) => number) => {
    let sw = 0, s = 0;
    for (const r of rows) if (v(r) > 0 && w(r) > 0) { sw += w(r); s += w(r) * Math.log(v(r)); }
    return sw > 0 ? s / sw : undefined;
  };
  // Uptake types are whatever the calibration rows use (E-021: "urban" / "not urban").
  const typeOfCal = (o: AduCalibration) => o.uptakeType ?? o.densityClass;
  const typeOf = (c: CountyContext) => c.uptakeClass ?? c.densityClass;
  const TYPES = [...new Set(args.calibration.map(typeOfCal))].sort();
  const missingPrior = args.priorRate ? TYPES.filter((t) => !args.priorRate![t]) : [];
  if (missingPrior.length) throw new Error(`ADU prior rate missing for uptake type(s): ${missingPrior.join(", ")}`);
  const calAll = meanLog(args.calibration, (o) => o.sfDetached, (o) => o.medianValue) ?? 0;
  const calRef: Record<string, number> = Object.fromEntries(TYPES.map((k) =>
    [k, meanLog(args.calibration.filter((o) => typeOfCal(o) === k), (o) => o.sfDetached, (o) => o.medianValue) ?? calAll]));
  const stateAll = meanLog(counties, (c) => c.sfDetached, (c) => c.medianValue) ?? calAll;
  const stateRef: Record<string, number> = Object.fromEntries(TYPES.map((k) =>
    [k, meanLog(counties.filter((c) => typeOf(c) === k), (c) => c.sfDetached, (c) => c.medianValue) ?? stateAll]));
  const refFor = (cls: string | undefined, outside: boolean) => (cls && cls in calRef ? (outside ? stateRef : calRef)[cls]! : outside ? stateAll : calAll);
  const valueFactor = (value: number, d: number, ref: number) => (value > 0 ? Math.exp(beta[d]! * (Math.log(value) - ref)) : 1);
  // Uptake level per county type, per draw (D-057): California's observed permits over its penciling lots.
  const levels: Record<string, Float64Array> = Object.fromEntries(TYPES.map((t) => [t, new Float64Array(D)]));
  const pooled = new Float64Array(D);
  // E-100 (D-137): a run county with its own tuning rows (California tuning counties; never a D-082 hold-out, whose rows
  // never reach the calibration) shrinks from its type's pooled level toward its own rows: ln deviation
  // r = ln((P + 0.5) ÷ (Ê + 0.5)), P its permits and Ê what the pooled level gives on its rows, with weight
  // w = (P + 0.5) ÷ (P + 0.5 + 1/s²) (count noise 1/(P + 0.5) against the county variance s², E-065); its noise then
  // keeps only the remaining variance s²(1 − w). No year-to-year term: a review-stage term was withdrawn (Paul,
  // 2026-10-17; E-106), so shrunk county ranges are too narrow (disclosed). Not with prior rates (as-of refits). Ê uses the type level including the county's
  // own rows (not leave-one-out), which pulls large counties' r slightly toward 0 (conservative).
  const shrinkRows = args.priorRate ? new Map<string, AduCalibration[]>() : Map.groupBy(args.calibration.filter((o) => o.geoid && counties.some((c) => c.geoid === o.geoid)), (o) => o.geoid!);
  const ownDev = new Map<string, Float64Array>(), ownWeight = new Map<string, Float64Array>();
  const noiseSdAll = params.get("adu_place_noise_sd");
  for (const [g, rows] of shrinkRows) {
    const t = typeOfCal(rows[0]!);
    if (rows.some((o) => typeOfCal(o) !== t)) throw new Error(`ADU calibration rows of county ${g} have more than one uptake type`);
    ownDev.set(g, new Float64Array(D));
    const P = rows.reduce((a, o) => a + o.permits, 0);
    ownWeight.set(g, Float64Array.from({ length: D }, (_, d) => { const s = noiseSdAll?.[d] ?? 0; return s > 0 ? (P + 0.5) / (P + 0.5 + 1 / s ** 2) : 0; }));
  }
  for (let d = 0; d < D; d++) {
    const num: Record<string, number> = {}, den: Record<string, number> = {};
    const ownDen = new Map<string, number>();
    for (const o of args.calibration) {
      const k = typeOfCal(o);
      num[k] = (num[k] ?? 0) + (args.priorRate ? args.priorRate[k]![d]! * o.sfDetached : o.permits) * (v ? v.permitShare[d]! : args.calibrationShare ? args.calibrationShare[d]! : 1);
      const dd = pencil(d, o.medianGrossRent, o.costScaler, 0, o.insurancePerHome?.[d] ?? 0, o.treasury10y, calPremium, calSpread, o.propertyTaxExcess ?? 0) * o.sfDetached * valueFactor(o.medianValue, d, calRef[k]!) * (v ? v.lotShare[d]! : 1); // a type's level is per lot where it is possible
      den[k] = (den[k] ?? 0) + dd;
      if (o.geoid && shrinkRows.has(o.geoid)) ownDen.set(o.geoid, (ownDen.get(o.geoid) ?? 0) + dd);
    }
    const allNum = Object.values(num).reduce((a, b) => a + b, 0), allDen = Object.values(den).reduce((a, b) => a + b, 0);
    pooled[d] = allDen > 0 ? allNum / allDen : 0;
    for (const t of TYPES) levels[t]![d] = den[t] ? num[t]! / den[t]! : pooled[d]!;
    const share = v ? v.permitShare[d]! : args.calibrationShare ? args.calibrationShare[d]! : 1;
    for (const [g, rows] of shrinkRows) {
      const P = rows.reduce((a, o) => a + o.permits, 0), est = share > 0 ? (levels[typeOfCal(rows[0]!)]![d]! * (ownDen.get(g) ?? 0)) / share : 0;
      ownDev.get(g)![d] = ownWeight.get(g)![d]! * Math.log((P + 0.5) / (est + 0.5));
    }
  }
  // County scaler × hazard multiplier (relative to California), plus local extra insurance.
  const scalerOf = (c: CountyContext, d: number) => c.costScaler * (c.hazard?.costMultiplier.adu[d] ?? 1);
  const insOf = (c: CountyContext, d: number) => c.hazard?.insurancePerHome.adu[d] ?? 0;

  // County-level noise on uptake (E-065, D-089): exp(s × z), z standard normal per county per draw (median 1), the same
  // in every year of the run and for every ADU type (one stream per county, from the run's seed and the county FIPS).
  // s (adu_place_noise_sd) is fitted on California's hide-one-county residuals beyond parameter spread and count noise.
  // Counties draw independently, so state totals widen far less than county ranges. Absent parameter = no noise.
  // adu_place_noise_mean_one = 1 centres the term on mean 1 instead (exp(s × z − s²/2)): the uptake level is a ratio of
  // sums over California counties, i.e. a mean, so a mean-1 term keeps totals where the fit puts them (E-065 secondary).
  const noiseSd = params.get("adu_place_noise_sd");
  const meanOne = params.get("adu_place_noise_mean_one");
  const countyNoise = (geoid: string): Float64Array | undefined => {
    if (!noiseSd || noiseSd.every((x) => x === 0)) return undefined;
    const rng = makeRng(((args.seed ?? 0) ^ fnv1a(`adu_place_noise|${geoid}`)) >>> 0);
    // E-100: a county shrunk toward its own rows keeps only the remaining variance s²(1 − w) (w = 0 elsewhere).
    const w = ownWeight.get(geoid);
    return Float64Array.from({ length: D }, (_, d) => { const sd = noiseSd[d]! * Math.sqrt(1 - (w?.[d] ?? 0)); return Math.exp(sd * sample(STD_NORMAL, 0, rng) - (meanOne?.[d] ? sd ** 2 / 2 : 0)); });
  };

  let capped = 0;
  const lawAlone = new Float64Array(D);
  // Gross ADUs permitted (before substitution), state total per year and draw: what permit counts record (D-072).
  const grossStateYear = years.map(() => new Float64Array(D));
  // The same before demand absorption (gross ÷ the county's absorption): a report-only companion, since observed
  // permit rates already reflect local demand (D-075).
  const grossNoAbsStateYear = years.map(() => new Float64Array(D));
  // D-101: the same gross weighted by county (towns scored as shares of their counties); only when weights are given.
  const grossWeighted = args.countyWeights ? years.map(() => new Float64Array(D)) : undefined;
  const covered = args.reportCovered ? counties.map(() => years.map(() => new Float64Array(D))) : undefined;
  const ledger: AduLedgerInputs[] | undefined = args.captureLedgerInputs ? counties.map(() => ({
    base: new Float64Array(D), core: new Float64Array(D), lotShare: new Float64Array(D), perLot: new Float64Array(D), uptake: new Float64Array(D), rampYears: new Float64Array(D),
    substitution: new Float64Array(D), netNewUnits: new Float64Array(D), lawShare: new Float64Array(D), needsYardRoom: !v || v.needsYardRoom })) : undefined;
  const countyYear = counties.map((c, ci) => {
    const yd = years.map(() => new Float64Array(D));
    const noise = countyNoise(c.geoid);
    const w = args.countyWeights?.get(c.geoid) ?? 0;
    for (let d = 0; d < D; d++) {
      // Share of benchmark output the current law already produces: owner-occupancy
      // rules block some renter-occupied lots; a parking space raises the cost.
      let lawShare = 0;
      if (law) {
        const p0 = pencilC(d, c.medianGrossRent, scalerOf(c, d), 0, insOf(c, d), c.propertyTaxExcess ?? 0);
        const pPark = pencilC(d, c.medianGrossRent, scalerOf(c, d), law.parkingSpaceCost[d]!, insOf(c, d), c.propertyTaxExcess ?? 0);
        const parking = p0 > 0 ? 1 - law.parkingShare[d]! * (1 - pPark / p0) : 1;
        const owner = 1 - law.ownerOccupancyShare[d]! * (c.renterShareDetached ?? 0) * law.ownerRuleBlocks[d]!;
        lawShare = parking * owner;
      } else if (local) {
        const p0 = pencilC(d, c.medianGrossRent, scalerOf(c, d), 0, insOf(c, d), c.propertyTaxExcess ?? 0);
        const parkingFactor = (spaces: number) => (p0 > 0 ? pencilC(d, c.medianGrossRent, scalerOf(c, d), local.parkingSpaceCost[d]! * spaces, insOf(c, d), c.propertyTaxExcess ?? 0) / p0 : 1);
        lawShare = localLawShare(local.towns.get(c.geoid), local, d, parkingFactor);
      }
      // Uptake among penciling lots: California's level for this county type (D-057), scaled by home value relative
      // to the same county type (E-018), within its own state outside California (E-017).
      const ut = typeOf(c);
      const own = ownDev.get(c.geoid);
      let uptake = (ut && levels[ut] ? levels[ut] : pooled)[d]! * valueFactor(c.medianValue, d, refFor(ut, !!args.outsideCalibrationState)) * transferFor(ut, d) * (own ? Math.exp(own[d]!) : 1) * (noise ? noise[d]! : 1);
      if (uptake > 1) {
        uptake = 1;
        capped++;
      }
      const ai: AdoptionInputs = {
        eligibleLots: (v && !v.needsYardRoom ? c.eligibleLotsDraws?.[d] ?? c.sfDetached : lotsWithRoom(c, reference, d)) * (v ? v.lotShare[d]! : 1) * (c.reformReach?.lots ?? 1),
        pPencil: pencilC(d, c.medianGrossRent, scalerOf(c, d), 0, insOf(c, d), c.propertyTaxExcess ?? 0),
        matureAnnualUptake: uptake,
        rampYears: rampY[d]!,
        demandAbsorption: c.absorptionDraws?.[d] ?? 1,
        capacityLimiter: 1,
        substitutionShare: subst[d]!,
        netNewUnits: protoFor(d).netNewUnits,
      };
      // D-384 adu_per_lot: a conversion (variant with needsYardRoom false) cannot repeat on one lot, so at setting 2 it
      // keeps setting 1's increment.
      const repeats = !v || v.needsYardRoom;
      const sf = args.secondUnitFactor?.[d];
      if (args.aduPerLot === 2 && repeats && sf === undefined) throw new Error("runAduBenchmark: two ADUs per lot needs secondUnitFactor (no silent zero)");
      const inc = args.aduPerLot === undefined || args.aduPerLot === 1 || (args.aduPerLot === 2 && !repeats)
        ? adoptionIncrement(ai, years.length)
        : aduPerLotIncrement(ai, years.length, args.aduPerLot, sf);
      const of = args.ownerFactor?.[ci]?.[d];
      // Current law alone is what the current law allows, so at setting 0 (the bill allows none) it keeps setting 1's increment.
      const incLaw = args.aduPerLot === 0 ? adoptionIncrement(ai, years.length) : inc;
      // D-385: the bill's increment under a hearing or local review; current law held at its by-right figure.
      let billInc: number[] | undefined;
      if (apA) {
        const ca2 = args.countyApproval;
        const scal = scalerOf(c, d) * (ca2 ? ca2.costFactor[d]! : 1);
        const pPlain = apA.byRight === "hearing" ? pencil(d, c.medianGrossRent, scal * apA.plain.aduCostRatio[d]!, 0, insOf(c, d), treasury10y, premPlainA!, cSpread, c.propertyTaxExcess ?? 0) : ai.pPencil;
        const pRev = apA.reviewShare ? pencil(d, c.medianGrossRent, scal * apA.reviewed.aduCostRatio[d]! * (1 + apA.designCostPremium!), 0, insOf(c, d), treasury10y, premRevA!, cSpread, c.propertyTaxExcess ?? 0) : pPlain;
        const incLever = adoptionIncrement(approvalProcessAdoption(ai, apA, d, { plain: pPlain, reviewed: pRev }), years.length);
        billInc = approvalProcessAduBill(inc, incLever, lawShare).bill;
      }
      if (ledger) {
        const L = ledger[ci]!;
        L.base[d] = ai.eligibleLots; L.core[d] = (v && !v.needsYardRoom ? c.eligibleLotsDraws?.[d] ?? c.sfDetached : lotsWithRoom(c, reference, d)) * (c.reformReach?.lots ?? 1); L.lotShare[d] = v ? v.lotShare[d]! : 1; L.perLot[d] = ai.pPencil * ai.demandAbsorption * ai.capacityLimiter; L.uptake[d] = ai.matureAnnualUptake;
        L.rampYears[d] = ai.rampYears; L.substitution[d] = ai.substitutionShare; L.netNewUnits[d] = ai.netNewUnits; L.lawShare[d] = lawShare;
      }
      for (let h = 0; h < years.length; h++) {
        lawAlone[d]! += incLaw[h]! * lawShare;
        yd[h]![d] = billInc ? billInc[h]! : of === undefined ? inc[h]! * (1 - lawShare) : inc[h]! * (1 - lawShare) * of;
        if (covered) covered[ci]![h]![d] = inc[h]!;
        const g = subst[d]! < 1 ? yd[h]![d]! / (1 - subst[d]!) : 0, a = c.absorptionDraws?.[d] ?? 1;
        grossStateYear[h]![d]! += g;
        grossNoAbsStateYear[h]![d]! += a > 0 ? g / a : 0;
        if (grossWeighted && w) grossWeighted[h]![d]! += w * g;
      }
    }
    return yd;
  });
  const notes = capped ? [`uptake capped at 100% in ${capped} county-draws`] : [];
  if (shrinkRows.size) {
    const ws = [...ownWeight.values()].map((w) => w[0]!).sort((a, b) => a - b);
    notes.push(`E-100: ${shrinkRows.size} counties with their own tuning rows shrink toward them (weight ${ws[0]!.toFixed(2)}–${ws[ws.length - 1]!.toFixed(2)}); ${counties.length - shrinkRows.size} other counties use their type's pooled level`);
  }
  const uptakeLevels = Object.fromEntries(TYPES.map((t) => [t, range(levels[t]!)]));
  if (args.countyWeights) {
    const missing = [...args.countyWeights.keys()].filter((g) => !counties.some((c) => c.geoid === g));
    if (missing.length) throw new Error(`county weights for counties not in the run: ${missing.join(", ")}`);
  }
  const extras = { ...(grossWeighted ? { grossWeightedYearDraws: grossWeighted } : {}), ...(covered ? { coveredCountyYearDraws: covered } : {}), ...(ledger ? { ledgerInputs: ledger } : {}) };
  const lawLabel = law?.label ?? local?.label;
  if (!lawLabel) return { ...summarize(v?.name ?? "adu_benchmark", years, counties, countyYear, D, notes), uptakeLevels, grossStateYearDraws: grossStateYear, grossBeforeAbsorptionStateYearDraws: grossNoAbsStateYear, ...extras };
  const alone = range(lawAlone);
  notes.push(`${lawLabel}: increment over current law only; current law alone ≈ ${Math.round(alone.p50).toLocaleString("en-US")} ADUs over five years (not added to the baseline)`);
  return { ...summarize(v?.name ?? "adu_benchmark", years, counties, countyYear, D, notes), currentLawAlone: alone, uptakeLevels, grossStateYearDraws: grossStateYear, grossBeforeAbsorptionStateYearDraws: grossNoAbsStateYear, ...extras };
}

/**
 * E-045: a reference place's share that pencils after the required return (10-year Treasury + risk premium) moves by
 * `rateShift` and costs move by `costFactor` relative to values: equivalent to its yields scaled by
 * (required before ÷ required after) ÷ costFactor. Returns `p` unchanged at rateShift 0 and costFactor 1.
 */
export function shiftForConditions(p: number, treasuryBase: number, rateShift: number, premium: number, costFactor: number, sigma: number): number {
  if (rateShift === 0 && costFactor === 1) return p;
  const before = treasuryBase + premium, after = before + rateShift;
  return pencilAfterCostRatio(p, before / after / costFactor, sigma);
}

/**
 * Shift a share-that-pencils by a proportional change in yield: a cost ratio
 * before/after, or a yield ratio place/reference (the same thing for yields),
 * keeping the log-normal spread of project yields (see header).
 */
export function pencilAfterCostRatio(pBefore: number, costBeforeOverAfter: number, sigma: number): number {
  if (pBefore <= 0) return 0;
  if (pBefore >= 1) return 1;
  // Exact when nothing changes (avoids round-trip error of the Φ / Φ⁻¹ approximations).
  if (costBeforeOverAfter === 1) return pBefore;
  return 1 - normalCdf(normalInv(1 - pBefore) - Math.log(costBeforeOverAfter) / sigma);
}

export function runFeeBenchmark(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order. */
  baselineCountyYear: Float64Array[][];
  years: number[];
  draws: number;
  params: Draws;
  /** Fees per home before the cut: one figure (the benchmark's $50,000), or per county per draw (documented local fees, D-054). */
  feeBeforePerUnit: number | Float64Array[];
  cutShare: number;
  scenario?: string;
}): ScenarioResult {
  const { counties, baselineCountyYear, years, draws: D, params } = args;
  const soft = get(params, "soft_cost_share");
  const land = get(params, "land_share_of_cost");
  const pBefore = get(params, "share_penciling_now");
  const rampY = get(params, "fee_response_ramp_years");
  const sigma = get(params, "yield_dispersion");

  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      // Total development cost per home: structure × (1 + soft) + fees, grossed up for land.
      const fee = typeof args.feeBeforePerUnit === "number" ? args.feeBeforePerUnit : args.feeBeforePerUnit[i]![d]!;
      const before = (c.valuationPerUnit * (c.hazard?.costMultiplier.own[d] ?? 1) * (1 + soft[d]!) + fee) / (1 - land[d]!);
      const after = before - fee * args.cutShare;
      const pAfter = pencilAfterCostRatio(pBefore[d]!, before / after, sigma[d]!);
      const uplift = pAfter / pBefore[d]! - 1;
      for (let h = 0; h < years.length; h++) {
        yd[h]![d] = baselineCountyYear[i]![h]![d]! * uplift * ramp(h + 1, rampY[d]!) * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
      }
    }
    return yd;
  });
  return summarize(args.scenario ?? "fee_benchmark", years, counties, countyYear, D);
}

export function runMissingMiddleBenchmark(args: {
  counties: CountyContext[];
  reference: ReferenceContext;
  treasury10y: number;
  years: number[];
  draws: number;
  params: Draws;
  minUnits: number;
  maxUnits: number;
  /** Fees per new home in each county, per draw (E-101: the pooled-then-local fee level, model/src/fees.ts; same order as counties). */
  feesPerHome: Float64Array[];
  /** E-045: change in the 10-year Treasury from today (decimal) and the cost-over-value factor at mid-forecast; default 0 and 1 = today. */
  rateShift?: number;
  costFactor?: number;
  /** E-047: change in the small-builder risk premium from today entered by a stress (decimal); default 0. */
  premiumShift?: number;
  /**
   * Parking minimums removed for these buildings (a bill clause, e.g. HB 2185 § 603(a)(7); D-082): builders then
   * provide the parking scenario's market parking, required × (1 − parking_share_dropped), instead of the
   * requirement. Default false = today's minimums.
   */
  marketParking?: boolean;
  /** D-383 lever parking_per_home: with marketParking, builders provide max(min(c, R), R(1 − s)) spaces; omitted = 0. */
  parkingCap?: number;
  /** D-382 lever max_stories: the story limit (omitted = 3, official), f(setting) / f(official) per county and draw
   *  (lotFit.ts storiesFactorDraws) and the taller form's hard-cost factor per draw (lotFit.ts storyCostFactor). */
  stories?: number;
  storiesFactor?: Float64Array[];
  storyCostFactor?: Float64Array;
  /** D-385 levers by_right and design_standards (approvalClock.ts approvalProcessEffect); omitted or official = none. */
  approvalProcess?: ApprovalProcessEffect;
  /** D-381 lever reach_population at the HB 2185 setting: per county, the tiers of section 602(d) as (homes allowed,
   *  share of the county's lots in that tier); replaces the single maxUnits run and c.reformReach for this scenario. */
  reachTiers?: { maxUnits: number; lots: number }[][];
}): ScenarioResult & { grossCountyTotalDraws: Float64Array[]; grossNetOfSubstitutionCountyTotalDraws: Float64Array[]; countyYearDraws: Float64Array[][]; storyHeightUsedShare?: number; tierFirstYearDraws?: Float64Array[][] } {
  const { counties, reference, treasury10y, years, draws: D, params } = args;
  const rate = get(params, "mm_portland_rate_per_1000");
  const units = get(params, "mm_units_per_project");
  const rampY = get(params, "mm_ramp_years");
  const subst = get(params, "mm_substitution_share");
  const hard = get(params, "mm_hard_cost_per_unit_portland");
  const rentRatio = get(params, "mm_rent_to_median_ratio");
  const landFactor = get(params, "mm_land_to_median_value");
  const reqSpaces = get(params, "parking_spaces_required_per_unit");
  const spaceCost = get(params, "parking_cost_per_space");
  if (args.feesPerHome.length !== counties.length) throw new Error("missing middle: feesPerHome needs one draw array per county");
  const feesRef = get(params, "fees_per_unit_portland");
  const months = get(params, "mm_construction_months");
  const soft = get(params, "soft_cost_share");
  const opex = get(params, "opex_vacancy_share");
  const premium = get(params, "risk_premium_small_builder");
  const cSpread = get(params, "construction_rate_spread");
  const sigma = get(params, "yield_dispersion");
  const refScaler = reference.costScaler ?? 1;
  if (!(reference.medianValue! > 0)) throw new Error("missing-middle reference needs a median home value");

  const anchor = get(params, "mm_share_penciling_portland");
  // Spaces per home in the county pro forma: the requirement, or what builders provide without one (parking scenario).
  const dropped = args.marketParking ? get(params, "parking_share_dropped") : undefined;
  const spacesPerHome = (d: number) => (dropped ? parkingSpacesBuilt(reqSpaces[d]!, dropped[d]!, args.parkingCap ?? 0) : reqSpaces[d]!);
  const ap = args.approvalProcess && !args.approvalProcess.official ? args.approvalProcess : undefined;
  if (ap && (args.storiesFactor || args.storyCostFactor)) throw new Error("missing middle: the story limit and the approval-process levers are not combined (untested)");
  const yieldOf = (d: number, rent: number, scaler: number, value: number, parkingPerUnit: number, fees: number, insurance = 0, taxExcess = 0, maxUnits = args.maxUnits, extra: Partial<CostTerms> = {}) => {
    const u = Math.min(maxUnits, Math.max(args.minUnits, Math.round(units[d]!)));
    return proForma(
      { id: "middle", unitsPerProject: u, netNewUnits: u - 1, sqftPerUnit: 0, parkingSpaces: Math.round(parkingPerUnit * u), needsLand: true, investor: "small_local" },
      { rentPerUnitMonthly: rent * rentRatio[d]!, hardCostPerSqft: 0, hardCostPerUnit: hard[d]! * scaler, landCostPerProject: value * landFactor[d]! },
      { softCostShare: soft[d]!, feesPerUnit: fees, costPerParkingSpace: spaceCost[d]!, opexAndVacancyShare: opex[d]!, extraInsurancePerUnit: insurance, propertyTaxExcess: taxExcess, ...extra },
      { treasury10y, riskPremium: premium[d]!, constructionRate: treasury10y + cSpread[d]!, constructionMonths: months[d]!, yieldDispersion: sigma[d]! },
    ).yieldOnCost;
  };

  const yRef = new Float64Array(D);
  for (let d = 0; d < D; d++) yRef[d] = yieldOf(d, reference.medianGrossRent, 1, reference.medianValue!, 0, feesRef[d]!, reference.insurancePerHome?.[d] ?? 0, reference.propertyTaxExcess ?? 0);

  // Gross units in the new buildings (what permit counts record), per county and draw: the increment is net of the
  // home each project replaces and of substitution, so gross = increment × u ÷ ((u − 1)(1 − substitution)) (D-072).
  const grossCountyTotal = counties.map(() => new Float64Array(D));
  // The same without the projects that would have been built anyway (substitution): those are already in a baseline
  // fitted on actual permits, so a with-reform total adds projects × u × (1 − substitution) = increment × u ÷ (u − 1).
  const grossNetSubCountyTotal = counties.map(() => new Float64Array(D));
  let heightUsed = 0, heightCells = 0;
  // freeze-5: with the 602(d) tiers, each tier's first-year increment per county and draw (read by the combined-bills lot
  // ledger, cli/bill-package.ts, to give each tier its own rate per lot); changes no figure.
  const tierFirstYear: Float64Array[][] | undefined = args.reachTiers ? counties.map(() => []) : undefined;
  const countyYear = counties.map((c, ci) => {
    const yd = years.map(() => new Float64Array(D));
    // D-381: HB 2185 section 602(d) tiers (homes allowed, share of lots); otherwise one tier, the run's own.
    const tiers = args.reachTiers?.[ci] ?? [{ maxUnits: args.maxUnits, lots: c.reformReach?.lots ?? 1 }];
    if (args.reachTiers && args.reachTiers.length !== counties.length) throw new Error("missing middle: reachTiers needs one list per county");
    for (let d = 0; d < D; d++) {
      let gross = 0, grossNetSub = 0;
      for (let ti = 0; ti < tiers.length; ti++) {
        const { maxUnits, lots: reachLots } = tiers[ti]!;
        const u = Math.min(maxUnits, Math.max(args.minUnits, Math.round(units[d]!)));
        // Portland's rate counts homes; projects per lot = homes per lot ÷ homes per project.
        const uptake = Math.min(1, rate[d]! / 1000 / u / anchor[d]!);
        const scalerC = (c.costScaler / refScaler) * (c.hazard?.costMultiplier.middle[d] ?? 1);
        const yAt = (scaler: number, extra: Partial<CostTerms> = {}) => c.medianValue > 0
          ? yieldOf(d, c.medianGrossRent, scaler, c.medianValue, spacesPerHome(d), args.feesPerHome[ci]![d]!, c.hazard?.insurancePerHome.middle[d] ?? 0, c.propertyTaxExcess ?? 0, maxUnits, extra)
          : 0;
        const yC = yAt(scalerC);
        // E-045: the reference's own share that pencils moves with the required return and costs (absolute levels), so a
        // rate or cost change no longer cancels in the place-to-reference ratio; identical at today's rate and costs.
        const ps = args.premiumShift ?? 0;
        const anchorNow = shiftForConditions(anchor[d]!, treasury10y - (args.rateShift ?? 0), (args.rateShift ?? 0) + ps, premium[d]! - ps, args.costFactor ?? 1, sigma[d]!);
        const pOf = (y: number) => (y > 0 && yRef[d]! > 0 ? pencilAfterCostRatio(anchorNow, y / yRef[d]!, sigma[d]!) : 0);
        const pCounty = pOf(yC);
        // D-382 max_stories: the better of the 3-story form and the setting's form (a height permission never lowers homes).
        let pPencil = pCounty, uEff = u;
        if (args.storiesFactor || args.storyCostFactor) {
          const sc = args.storyCostFactor?.[d] ?? 1;
          const pSet = sc === 1 ? pCounty : pOf(yAt(scalerC * sc));
          const form = chooseStoryForm(args.stories ?? 3, { pencil: pCounty, homesPerProject: u }, { pencil: pSet, homesPerProject: homesPerProject(u, args.storiesFactor?.[ci]?.[d] ?? 1, maxUnits) });
          pPencil = form.pencil; uEff = form.homesPerProject;
          heightCells++; if (form.usesHeight) heightUsed++;
        }
        let ai: AdoptionInputs = {
          // Missing middle targets lots now restricted to one home: Portland's rate
          // is per single-dwelling-zoned lot, so the base is lots in single-family-only zones.
          eligibleLots: lotsWithRoom(c, reference, d) * (c.sfOnlyShareDraws?.[d] ?? 1) * reachLots, pPencil, matureAnnualUptake: uptake, rampYears: rampY[d]!,
          demandAbsorption: c.absorptionDraws?.[d] ?? 1, capacityLimiter: 1, substitutionShare: subst[d]!, netNewUnits: uEff === u ? u - 1 : Math.max(0, uEff - 1),
        };
        // D-385 by_right and design_standards: plain and reviewed lots on the county pro forma (never Portland's reference).
        if (ap) {
          const ret = (x: ProcessDelay) => (treasury10y + premium[d]!) / (treasury10y + premium[d]! + x.premiumAdd[d]!);
          const pAfter = (y: number, x: ProcessDelay) => (y > 0 && yRef[d]! > 0 ? pencilAfterCostRatio(anchorNow, (y / yRef[d]!) * ret(x), sigma[d]!) : 0);
          const pPlain = ap.byRight === "hearing" ? pAfter(yAt(scalerC, { approvalCostFactor: ap.plain.costRatio[d]! }), ap.plain) : pCounty;
          const pRev = ap.reviewShare ? pAfter(yAt(scalerC, { approvalCostFactor: ap.reviewed.costRatio[d]!, designCostPremium: ap.designCostPremium! }), ap.reviewed) : pPlain;
          ai = approvalProcessAdoption(ai, ap, d, { plain: pPlain, reviewed: pRev });
        }
        const inc = adoptionIncrement(ai, years.length);
        for (let h = 0; h < years.length; h++) yd[h]![d] = ti === 0 ? inc[h]! : yd[h]![d]! + inc[h]!;
        if (tierFirstYear) (tierFirstYear[ci]![ti] ??= new Float64Array(D))[d] = inc[0]!;
        const net = inc.reduce((a, b) => a + b, 0);
        gross += uEff > 1 && subst[d]! < 1 ? (net * uEff) / ((uEff - 1) * (1 - subst[d]!)) : 0;
        grossNetSub += uEff > 1 ? (net * uEff) / (uEff - 1) : 0;
      }
      grossCountyTotal[ci]![d] = gross;
      grossNetSubCountyTotal[ci]![d] = grossNetSub;
    }
    return yd;
  });
  return { ...summarize("missing_middle_benchmark", years, counties, countyYear, D), grossCountyTotalDraws: grossCountyTotal, grossNetOfSubstitutionCountyTotalDraws: grossNetSubCountyTotal, countyYearDraws: countyYear, ...(heightCells ? { storyHeightUsedShare: heightUsed / heightCells } : {}), ...(tierFirstYear ? { tierFirstYearDraws: tierFirstYear } : {}) };
}

export function runParkingBenchmark(args: {
  counties: CountyContext[];
  baselineCountyYear: Float64Array[][];
  years: number[];
  draws: number;
  params: Draws;
  /** Fees per new home in each county, per draw (E-101: the pooled-then-local fee level, model/src/fees.ts). */
  feesPerHome: Float64Array[];
  /** D-383 lever parking_per_home: a cap on spaces a town may require per home; omitted = 0 = no minimum (official). */
  parkingCap?: number;
}): ScenarioResult & { spacesBuiltAnywayPerUnit: Range; spacesRequiredPerUnit: Range } {
  const { counties, baselineCountyYear, years, draws: D, params } = args;
  const soft = get(params, "soft_cost_share");
  const land = get(params, "land_share_of_cost");
  const pBefore = get(params, "share_penciling_now");
  const rampY = get(params, "parking_response_ramp_years");
  const sigma = get(params, "yield_dispersion");
  const req = get(params, "parking_spaces_required_per_unit");
  const spaceCost = get(params, "parking_cost_per_space");
  const dropped = get(params, "parking_share_dropped");
  if (args.feesPerHome.length !== counties.length) throw new Error("parking: feesPerHome needs one draw array per county");

  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      // Permit valuation already includes the parking built with the structure;
      // the parking part is capped at half the valuation as a sanity bound.
      const parkingCost = Math.min(req[d]! * spaceCost[d]!, 0.5 * c.valuationMultiPerUnit);
      const before = (c.valuationMultiPerUnit * (c.hazard?.costMultiplier.own[d] ?? 1) * (1 + soft[d]!) + args.feesPerHome[i]![d]!) / (1 - land[d]!);
      const saving = parkingCost * parkingSavedShare(req[d]!, dropped[d]!, args.parkingCap ?? 0) * (1 + soft[d]!);
      const pAfter = pencilAfterCostRatio(pBefore[d]!, before / (before - saving), sigma[d]!);
      const uplift = pAfter / pBefore[d]! - 1;
      for (let h = 0; h < years.length; h++) {
        yd[h]![d] = baselineCountyYear[i]![h]![d]! * c.shareMultiUnit * uplift * ramp(h + 1, rampY[d]!) * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
      }
    }
    return yd;
  });
  const built = new Float64Array(D).map((_, d) => parkingSpacesBuilt(req[d]!, dropped[d]!, args.parkingCap ?? 0));
  return {
    ...summarize("parking_benchmark", years, counties, countyYear, D),
    spacesBuiltAnywayPerUnit: range(built),
    spacesRequiredPerUnit: range(req),
  };
}

/**
 * TOD benchmark (scenario 3): higher allowed height/density within a radius of
 * major transit stops (rail, D-050). The best causal evidence is Auckland's
 * 2016 upzoning (+5.1% of the dwelling stock over six years, ~3.3% in five,
 * near zero in year 1), while Los Angeles's TOC incentives raised proposed
 * but not permitted units — so the five-year rate runs from 0 to 5% of the
 * station-area stock, phased in on Auckland's ramp, times local demand
 * absorption, times a market-strength factor (D-053): the evidence comes from
 * strong markets, so a county keeps the full rate only where mid-rise yields
 * match a strong-market anchor; weaker markets get the share of anchor
 * projects that would still pencil there (yield ratio = rent ratio ÷ cost
 * ratio, shifted through the spread of project returns σ), capped at 1.
 */
export function runTodBenchmark(args: {
  counties: CountyContext[];
  /** Housing units within the radius of a rail stop, per county (same order as counties). */
  stationAreaHomes: number[];
  years: number[];
  draws: number;
  params: Draws;
  /** Strong-market anchor for the market-strength factor; omitted = no adjustment. */
  anchor?: { medianGrossRent: number; costScaler: number; insurancePerHome?: Float64Array; propertyTaxExcess?: number };
  /** E-045: today's 10-year Treasury, its change (decimal) and the cost-over-value factor; defaults = today. */
  treasury10y?: number;
  rateShift?: number;
  costFactor?: number;
  /** E-047: change in the small-builder risk premium from today (decimal); default 0. */
  premiumShift?: number;
}): ScenarioResult & { marketFactor: Range[] } {
  const { counties, stationAreaHomes, years, draws: D, params, anchor } = args;
  const rate = get(params, "tod_five_year_share_of_stock");
  const pAnchor = anchor ? get(params, "tod_anchor_pencil_share") : undefined;
  const opex = get(params, "opex_vacancy_share");
  const sigma = get(params, "yield_dispersion");
  // Auckland's yearly effects (per local area): −25, 49, 132, 174, 215 in years 1–5;
  // the negative first year is read as zero, and the shares are normalized.
  const raw = [0, 49, 132, 174, 215];
  const ramp = raw.map((x) => x / raw.reduce((a, b) => a + b, 0));
  const factors = counties.map(() => new Float64Array(D).fill(1));
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      if (anchor && pAnchor && c.medianGrossRent > 0) {
        // Net rent after local extra insurance (D-055) and local property tax on the capitalised value (E-136), over cost
        // incl. hazard construction costs.
        // k = the run's required return (today's Treasury + shifts, as shiftForConditions applies them).
        const k = (args.treasury10y ?? 0.04) + (args.rateShift ?? 0) + get(params, "risk_premium_small_builder")[d]!; // the premium shift nets out, as in shiftForConditions
        const net = (rent: number, ins: number, tax: number) => Math.max(1e-9, (rent * 12 * (1 - opex[d]!) - ins) * taxCapitalisationFactor(tax, k));
        const yieldRatio = (net(c.medianGrossRent, c.hazard?.insurancePerHome.midrise[d] ?? 0, c.propertyTaxExcess ?? 0) / net(anchor.medianGrossRent, anchor.insurancePerHome?.[d] ?? 0, anchor.propertyTaxExcess ?? 0))
          / ((c.costScaler * (c.hazard?.costMultiplier.midrise[d] ?? 1)) / anchor.costScaler);
        const pa = pAnchor[d]!;
        // E-045: the anchor's share that pencils at the run's rate and costs (identical at today's).
        const ps = args.premiumShift ?? 0;
        const paNow = shiftForConditions(pa, args.treasury10y ?? 0.04, (args.rateShift ?? 0) + ps, get(params, "risk_premium_small_builder")[d]! - ps, args.costFactor ?? 1, sigma[d]!);
        factors[i]![d] = Math.min(1, pencilAfterCostRatio(paNow, yieldRatio, sigma[d]!) / pa);
      }
      const total = stationAreaHomes[i]! * rate[d]! * (c.absorptionDraws?.[d] ?? 1) * factors[i]![d]!;
      for (let h = 0; h < years.length; h++) yd[h]![d] = total * (ramp[h] ?? ramp[ramp.length - 1]!);
    }
    return yd;
  });
  return { ...summarize("tod_benchmark", years, counties, countyYear, D), marketFactor: factors.map(range) };
}

/** ADU type-share ids (E-054, D-076): the detached benchmark's share and the three other types' shares of permits. */
export const ADU_SHARE_IDS = ["adu_detached_share_ca", "adu_types_share_garage", "adu_types_share_interior", "adu_types_share_attached"] as const;

/**
 * Whether a run applies the ADU type shares: always in production; as of a past date only when the case overlay sets
 * all four (pre-cutoff evidence). Some but not all would fit the benchmark on all-type permits while adding the other
 * types — a double count — so that is refused.
 */
export function aduSharesApply(asOf: boolean, overlayIds: readonly string[]): boolean {
  if (!asOf) return true;
  const set = ADU_SHARE_IDS.filter((id) => overlayIds.includes(id)).length;
  if (set > 0 && set < ADU_SHARE_IDS.length) throw new Error(`as-of overlay sets ${set} of the ${ADU_SHARE_IDS.length} ADU type shares (${ADU_SHARE_IDS.join(", ")}): set all of them or none`);
  return set === ADU_SHARE_IDS.length;
}

/** The four shares for one set of draws, divided by their sum draw by draw, so they are fractions of one whole. */
export function normalizedAduShares(p: Draws): Record<(typeof ADU_SHARE_IDS)[number], Float64Array> {
  const raw = ADU_SHARE_IDS.map((id) => get(p, id));
  const D = raw[0]!.length;
  const out = raw.map(() => new Float64Array(D));
  for (let d = 0; d < D; d++) {
    const t = raw.reduce((a, r) => a + r[d]!, 0);
    raw.forEach((r, i) => { out[i]![d] = t > 0 ? r[d]! / t : 0; });
  }
  return Object.fromEntries(ADU_SHARE_IDS.map((id, i) => [id, out[i]!])) as Record<(typeof ADU_SHARE_IDS)[number], Float64Array>;
}

/**
 * Minimum-lot-size scenario (E-071, off by default; Houston 2013 retrocast, D-098; to be reused for Pittsburgh).
 *
 * A reform that lowers the minimum single-family lot size lets an owner or builder buy an existing house, split its
 * lot and build several small-lot homes (fee-simple townhouses or small detached homes; Census BPS counts each as a
 * 1-unit building). That is the missing-middle prototype and adoption mechanism with other inputs, so this wrapper
 * runs runMissingMiddleBenchmark unchanged with:
 *   - its own parameters (ls_*), aliased onto the missing-middle ids (LOT_SIZE_ALIASES): the reference place's rate of
 *     small-lot homes per 1,000 eligible lots a year and its share of lots where a split pencils (anchor), homes per
 *     split lot, ramp, substitution, cost per home, rent and land factors, fees, parking per home;
 *   - its own eligible share (`eligibleShare`, per draw) in place of the single-family-only zoning share: the share of
 *     single-family lots where the reform newly allows the smaller lots (e.g. outside an area that already allowed
 *     them, and not barred by private deed restrictions);
 *   - counties whose hazard costs and insurance are already expressed relative to the lot-size reference (the caller
 *     builds them; see cli/run.ts --lot-size);
 *   - an optional delay: the first `delayYears` reported years get no homes (a phase-in that keeps the old rules in
 *     force), and the adoption ramp starts after them.
 * With the reference equal to the county itself (and no rate shift or cost drift: rateShift 0, costFactor 1) the anchor
 * and the pro forma cancel and the increment reduces to eligible lots × share × rate / 1,000 / u × ramp × absorption ×
 * (1 − substitution) × (u − 1); elsewhere the county's yield relative to the reference shifts the borrowed rate, as in
 * missing middle. The caller leaves `reference.roomShare` unset so eligible lots are not rescaled by lot room (the
 * rate is per eligible lot).
 */
export const LOT_SIZE_ALIASES: Record<string, string> = {
  mm_portland_rate_per_1000: "ls_reference_rate_per_1000",
  mm_share_penciling_portland: "ls_share_penciling_reference",
  mm_units_per_project: "ls_homes_per_split_lot",
  mm_ramp_years: "ls_ramp_years",
  mm_substitution_share: "ls_substitution_share",
  mm_hard_cost_per_unit_portland: "ls_hard_cost_per_home_reference",
  mm_rent_to_median_ratio: "ls_rent_to_median_ratio",
  mm_land_to_median_value: "ls_land_to_median_value",
  mm_construction_months: "ls_construction_months",
  parking_spaces_required_per_unit: "ls_parking_spaces_per_home",
  fees_per_unit_portland: "ls_fees_per_home_reference",
};
/** Lot-size parameters read directly (not through an alias). */
export const LOT_SIZE_OWN_IDS = ["ls_max_homes_per_split_lot", "ls_delay_years"] as const;

export function runMinLotSizeScenario(args: {
  counties: CountyContext[];
  reference: ReferenceContext;
  treasury10y: number;
  years: number[];
  draws: number;
  params: Draws;
  /** Share of each county's single-family lots where the reform newly allows smaller lots, per draw (one for all counties). */
  eligibleShare: Float64Array;
  /** Per county (geoid), a share replacing `eligibleShare` (e.g. the city of a retrocast). */
  eligibleShareByCounty?: Map<string, Float64Array>;
  rateShift?: number;
  costFactor?: number;
  premiumShift?: number;
  /** Fees per new home in each county, per draw; default the case's own ls_fees_per_home (a case input, every county). */
  feesPerHome?: Float64Array[];
}): ScenarioResult & { grossCountyTotalDraws: Float64Array[]; grossNetOfSubstitutionCountyTotalDraws: Float64Array[] } {
  const { counties, years, draws: D } = args;
  const p: Draws = new Map(args.params);
  for (const [mm, ls] of Object.entries(LOT_SIZE_ALIASES)) p.set(mm, get(args.params, ls));
  for (const id of LOT_SIZE_OWN_IDS) if (get(args.params, id).some((x) => x !== get(args.params, id)[0])) throw new Error(`${id} must be fixed (one value in every draw)`);
  const maxHomes = get(args.params, "ls_max_homes_per_split_lot")[0]!;
  const delay = Math.round(get(args.params, "ls_delay_years")[0]!);
  if (!(delay >= 0 && delay < years.length)) throw new Error(`ls_delay_years ${delay}: must leave at least one reported year`);
  const cs = counties.map((c) => ({ ...c, sfOnlyShareDraws: args.eligibleShareByCounty?.get(c.geoid) ?? args.eligibleShare }));
  const active = years.slice(delay);
  const r = runMissingMiddleBenchmark({ counties: cs, reference: args.reference, treasury10y: args.treasury10y, years: active, draws: D, params: p,
    minUnits: 2, maxUnits: maxHomes, feesPerHome: args.feesPerHome ?? counties.map(() => get(args.params, "ls_fees_per_home")), rateShift: args.rateShift, costFactor: args.costFactor, premiumShift: args.premiumShift });
  if (delay === 0) return { ...summarize("min_lot_size", years, counties, r.countyYearDraws, D), grossCountyTotalDraws: r.grossCountyTotalDraws, grossNetOfSubstitutionCountyTotalDraws: r.grossNetOfSubstitutionCountyTotalDraws };
  // Re-summarise on the full reported years, with zeros in the delayed ones (totals are unchanged by the zeros).
  const zero = new Float64Array(D);
  const countyYear = r.countyYearDraws.map((cy) => [...years.slice(0, delay).map(() => zero), ...cy]);
  const out = summarize("min_lot_size", years, counties, countyYear, D, [`no homes in the first ${delay} reported year(s): the reform's phase-in keeps the old rules in force`]);
  return { ...out, grossCountyTotalDraws: r.grossCountyTotalDraws, grossNetOfSubstitutionCountyTotalDraws: r.grossNetOfSubstitutionCountyTotalDraws };
}
