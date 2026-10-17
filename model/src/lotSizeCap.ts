/**
 * Statewide minimum-lot-size caps / starter homes (P1 lever 2; E-079, D-114). Off by default.
 *
 * What:   Homes added when a state caps the minimum single-family lot size local rules may require, per county and
 *         reported year, for four statute variants (validation/statute_register.json, corrections applied).
 * Why:    The lever acts on existing mechanisms (levers/min_lot_size_caps.yaml):
 *         Channel 1, lot splits (existing single-family lots), the E-071 Houston mechanism run unchanged
 *           (runMinLotSizeScenario, i.e. missing middle's adoption mechanism and pro forma):
 *           M1 eligible lots × the share large enough to split (at least twice the cap; parcel lot-size bins by
 *              density class) × coverage (sewer, growth areas: density-class shares) × the share where the cap
 *              binds (local minimum above it, no covenant barring a split);
 *           M5 Houston's rate of homes on split house lots per 1,000 eligible lots a year (E-093: Wegmann, Baqai and
 *              Conrad 2023's citywide counts; T5 is its TUNING case), ramped;
 *           M2 (E-079 path; with a split reference it is the value-based homes-per-lot part of the E-096 pencil test)
 *              more homes per split lot spread the land cost: the county's own split pro forma at this cap's homes per
 *              lot vs at Houston's shifts the share of lots where a split pencils (pencilAfterCostRatio, σ).
 *              Homes per split lot is one parameter for every cap (the lot bins show about 3 homes per splittable
 *              lot at all three caps), so this factor carries homes-per-lot uncertainty, not a difference between
 *              caps; caps differ through M1 (the split threshold) only. Kansas's size condition (homes under
 *              2,500 sq ft) is not applied to splits: homes on 3,000 sq ft lots are taken as all under it.
 *           Each county is its own reference, so local rent, cost and hazards cancel (no out-of-state reference
 *           county and no 1-unit hazard prototype: both deferred, D-098 amendment). E-096: with a split reference (the
 *           CLI passes Harris County, Houston's citywide market) the rate is scaled by the value-based split pencil
 *           test (splitValueYield / splitPencilFactor below), so county values and build costs shift it.
 *         Channel 2, new subdivisions (tracts of several acres laid out on smaller lots):
 *           M2 land cost per home falls by land share × take × (1 − cap ÷ today's new lot), raising the share of
 *              new single-family homes that pencil, as the parking benchmark does for a cost cut;
 *           M5 the response ramps in over lsc_ramp_years, × demand absorption.
 *           Homes = baseline 1-unit permits × share built in new subdivisions × coverage × (pencil after ÷ before − 1).
 *           No binding share here: where a local minimum is already at or below the cap, lsc_lot_shrink_take and
 *           lsc_new_lot_sqft_now must carry it (a likely upward bias, disclosed).
 * Method: Channel 1 homes are the split scenario's increment (net of the house replaced and of substitution);
 *         channel 2 homes are added 1-unit homes. Their sum is the lever's increment; the split channel's gross homes
 *         net of substitution (what 1-unit permit counts record) are reported for comparisons with permit data.
 * Invariants (tested): outputs ≥ 0; no coverage ⇒ no homes; a smaller cap never lowers homes; M2 factor ≥ 1 when a
 *         split lot holds more homes than Houston's.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { pencilAfterCostRatio, runMinLotSizeScenario, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { proForma } from "./proforma.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export type LotSizeCapVariant = "tx_sb15" | "me_ld1829" | "ks_sb418" | "id_s1352";
/** Who a tier reaches: sewered lots (inside or outside a growth area), all sewered lots, listed cities, or Idaho's cities over 10,000. */
export type Coverage = "sewered_growth" | "sewered_outside_growth" | "sewered" | "covered_places" | "id_cities";
export interface CapTier { capSqft: number; coverage: Coverage }

export interface LotSizeCapTerms {
  label: string;
  register: string[];
  /** Tiers for existing-lot splits (channel 1); empty when the statute covers only new subdivisions. */
  split: CapTier[];
  /** Tiers for new subdivisions (channel 2). */
  subdivision: CapTier[];
  /** True: only new homes under 2,500 sq ft of livable floor area get the cap (KS SB 418 New Sec. 3). */
  smallHomesOnly: boolean;
}

export const LOT_SIZE_CAP_VARIANTS: Record<LotSizeCapVariant, LotSizeCapTerms> = {
  tx_sb15: {
    label: "Texas SB 15-style: lots up to 3,000 sq ft on new unplatted tracts of 5+ acres zoned single-family, in cities over 150,000 in counties over 300,000",
    register: ["TX-SB15-2025"], split: [], subdivision: [{ capSqft: 3000, coverage: "covered_places" }], smallHomesOnly: false,
  },
  me_ld1829: {
    label: "Maine LD 1829 as amended by P.L. 2026 c. 733: 5,000 sq ft on sewered lots in growth areas, 10,000 sq ft on sewered lots outside them",
    register: ["ME-LD1829-2025"],
    split: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }],
    subdivision: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }],
    smallHomesOnly: false,
  },
  ks_sb418: {
    label: "Kansas SB 418 (by-right housing development act) New Sec. 3: 3,000 sq ft lots for new single-family homes under 2,500 sq ft, all political subdivisions",
    register: ["KS-SB418-2026"], split: [{ capSqft: 3000, coverage: "sewered" }], subdivision: [{ capSqft: 3000, coverage: "sewered" }], smallHomesOnly: true,
  },
  id_s1352: {
    label: "Idaho S 1352: lots up to 1,500 sq ft in starter-home subdivisions of 4+ acres, in cities over 10,000",
    register: ["ID-S1352-2026"], split: [], subdivision: [{ capSqft: 1500, coverage: "id_cities" }], smallHomesOnly: false,
  },
};

/**
 * TX SB 15 coverage outside Texas (what-if runs): cities over 150,000 people in counties over 300,000 (2020 Census
 * counts), by state. A state not listed cannot run the tx_sb15 variant.
 */
export const TX_SB15_COVERED_PLACES: Record<string, { place: string; county: string; name: string }[]> = {
  "42": [{ place: "4260000", county: "42101", name: "Philadelphia" }, { place: "4261000", county: "42003", name: "Pittsburgh" }],
  "33": [], // New Hampshire: no city over 150,000 (Manchester about 115,000)
};

/** The split threshold's lot-size share parameter for a cap (a lot must hold two lots of the cap). */
export function splitShareId(capSqft: number, cls: "rural" | "suburban" | "urban"): string {
  const t = { 3000: 6000, 5000: 10000, 10000: 20000 }[capSqft];
  if (!t) throw new Error(`lot-size cap ${capSqft}: no lot-size share for a split threshold`);
  return `lsc_share_ge_${t}_${cls}`;
}

/** Homes on a split lot as the split scenario counts them: rounded, at least 2, at most `max` (4). */
export const roundHomes = (x: number, max = 4) => Math.min(max, Math.max(2, Math.round(x)));

/**
 * E-096: the value-based split pencil test. A split buys a house (county median value x land factor), demolishes it,
 * re-plats the lot, and builds u homes, each worth the county median value times a size factor (the factor cancels
 * between a county and its reference, so it is left out). Build cost per home = the county's mean 1-unit permit
 * valuation / the BPS share of the structure price (value-gap inputs: that price already holds soft costs,
 * financing and profit, so they are not stacked). Returns value of the new homes / total cost (a margin, not a yield;
 * only its ratio to the reference's enters the pencil test).
 */
export function splitValueYield(value: number, buildPerHome: number, u: number, landFactor: number, feesPerHome: number, demolition: number, subdivision: number): number {
  const cost = value * landFactor + demolition + subdivision + u * (buildPerHome + feesPerHome);
  return value > 0 && cost > 0 ? (u * value) / cost : 0;
}

/** Share of split projects that pencil here relative to the reference (anchor), from the yield ratio (pencilAfterCostRatio, σ). */
export function splitPencilFactor(yPlace: number, yRef: number, anchor: number, sigma: number): number {
  return yPlace > 0 && yRef > 0 && anchor > 0 ? pencilAfterCostRatio(anchor, yPlace / yRef, sigma) / anchor : 0;
}

/** The citywide Houston market the split rate was counted in (E-096): Harris County's ACS median value and 1-unit permit valuation per home. */
export interface SplitReference { name: string; medianValue: number; valuationPerHome: number; /** E-098: the reference's state FIPS (its Census region). */ stateFips?: string }

/** Census regions by state FIPS (E-098: SOC new-home sizes and the BPS share of price differ by region). */
export type CensusRegion = "northeast" | "midwest" | "south" | "west";
const REGION_STATES: Record<CensusRegion, string[]> = {
  northeast: ["09", "23", "25", "33", "34", "36", "42", "44", "50"],
  midwest: ["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"],
  south: ["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"],
  west: ["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"],
};
export function censusRegion(stateFips: string): CensusRegion {
  for (const [r, list] of Object.entries(REGION_STATES)) if (list.includes(stateFips)) return r as CensusRegion;
  throw new Error(`no Census region for state ${stateFips}`);
}

/**
 * E-098: build cost of the home a split actually builds. The county's mean 1-unit permit valuation is for its average
 * new single-family home, so it is turned into a cost per sq ft with the region's average new-home size (SOC
 * 2020-2024) and multiplied by the split home's size (Wegmann, Baqai and Conrad 2023: median 2,483 sq ft), then grossed
 * up to a builder's price with the region's BPS share of price (Northeast lower, value_gap.yaml evidence).
 */
export function splitBuildPerHome(valuationPerHome: number, region: CensusRegion, p: Draws, d: number): number {
  const size = get(p, `lsc_soc_avg_sqft_${region}`)[d]!;
  const share = region === "northeast" ? get(p, "lsc_bps_share_northeast")[d]! : get(p, "vg_bps_share_of_structure_price")[d]!;
  return (valuationPerHome / size) * get(p, "lsc_split_home_sqft")[d]! / share;
}

export function runLotSizeCap(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order (all structure types; 1-unit = × (1 − shareMultiUnit)). */
  baselineCountyYear: Float64Array[][];
  variant: LotSizeCapVariant;
  /** Override of the variant's terms (tests and the CLI's smaller-cap check); default LOT_SIZE_CAP_VARIANTS[variant]. */
  terms?: LotSizeCapTerms;
  years: number[];
  draws: number;
  /** Production draws plus the lever's own parameters (assumptions/levers/lot_size_caps.yaml). */
  params: Draws;
  treasury10y: number;
  /** Share of each county's single-family homes inside covered places (tx_sb15), by geoid; missing = 0. */
  placeShare?: Map<string, number>;
  /**
   * E-096: when given, splits are routed through the value-based pencil test against this reference (Houston's
   * citywide market, where the rate was counted): the rate is scaled by the share of split projects that pencil in the
   * county relative to the reference. `caValuationPerHome` turns costScaler back into a valuation per home. Without it
   * the E-079 behaviour is unchanged (each county its own reference; rent-based M2 only).
   */
  splitReference?: SplitReference;
  caValuationPerHome?: number;
  rateShift?: number;
  costFactor?: number;
  premiumShift?: number;
}): ScenarioResult & {
  split: ScenarioResult; subdivision: ScenarioResult;
  splitGrossNetOfSubstitutionCountyTotalDraws: Float64Array[];
  eligibleLotsTotal: Range; m2Factor: Range[]; m2FactorDraws: Float64Array[]; subdivisionUplift: Range[];
  marketFactor?: Range[]; splitPencilFactor?: Range[]; splitPencilFactorDraws?: Float64Array[];
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? LOT_SIZE_CAP_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown lot-size-cap variant '${args.variant}'`);
  if (args.baselineCountyYear.length !== counties.length) throw new Error("baselineCountyYear: one entry per county");
  const classOf = (c: CountyContext) => {
    if (!c.densityClass) throw new Error(`lot-size cap: no density class for ${c.name}`);
    return c.densityClass;
  };
  const g = (id: string) => get(params, id);
  const growth = g("lsc_me_growth_area_share");
  const coverage = (c: CountyContext, cov: Coverage, d: number): number => {
    const cls = classOf(c);
    switch (cov) {
      case "sewered": return g(`lsc_sewered_share_${cls}`)[d]!;
      case "sewered_growth": return g(`lsc_sewered_share_${cls}`)[d]! * growth[d]!;
      case "sewered_outside_growth": return g(`lsc_sewered_share_${cls}`)[d]! * (1 - growth[d]!);
      case "id_cities": return g(`lsc_id_city_share_${cls}`)[d]!;
      case "covered_places": return Math.min(1, Math.max(0, args.placeShare?.get(c.geoid) ?? 0));
    }
  };

  // ---------------------------------------------------------------- channel 1: lot splits (E-071 mechanism)
  const rateH = g("lsc_split_rate_per_1000_houston");
  const uHraw = g("lsc_houston_homes_per_split_lot");
  const uVraw = g("lsc_homes_per_split_lot");
  const anchor = g("lsc_share_penciling_split");
  const binding = g("lsc_binding_share");
  const hard = g("lsc_hard_cost_per_home"), rentRatio = g("lsc_rent_to_median_ratio"), landFactor = g("lsc_land_to_median_value"), fees = g("lsc_fees_per_home");
  const soft = g("soft_cost_share"), opex = g("opex_vacancy_share"), premium = g("risk_premium_small_builder"), cSpread = g("construction_rate_spread"), sigma = g("yield_dispersion"), spaceCost = g("parking_cost_per_space");
  const MAX_HOMES = 4, MONTHS = 9;
  const fixed = (x: number) => new Float64Array(D).fill(x);
  // A split's yield in this county at u homes per lot (the E-071 pro forma: buy a house, split, build u homes).
  const yieldAt = (c: CountyContext, u: number, d: number) => proForma(
    { id: "middle", unitsPerProject: u, netNewUnits: u - 1, sqftPerUnit: 0, parkingSpaces: 0, needsLand: true, investor: "small_local" },
    { rentPerUnitMonthly: c.medianGrossRent * rentRatio[d]!, hardCostPerSqft: 0, hardCostPerUnit: hard[d]!, landCostPerProject: c.medianValue * landFactor[d]! },
    { softCostShare: soft[d]!, feesPerUnit: fees[d]!, costPerParkingSpace: spaceCost[d]!, opexAndVacancyShare: opex[d]! },
    { treasury10y: args.treasury10y, riskPremium: premium[d]!, constructionRate: args.treasury10y + cSpread[d]!, constructionMonths: MONTHS, yieldDispersion: sigma[d]! },
  ).yieldOnCost;

  const m2 = counties.map(() => new Float64Array(D));
  // E-096 value-based pencil test (only with a split reference).
  const ref = args.splitReference;
  if (ref && !(args.caValuationPerHome! > 0 && ref.medianValue > 0 && ref.valuationPerHome > 0)) throw new Error("lot-size cap: split reference needs a median value, a valuation per home and caValuationPerHome");
  const cap = ref ? g("lsc_split_factor_cap") : undefined;
  const refRegion = ref ? censusRegion(ref.stateFips ?? "48") : undefined;
  const demo = ref ? g("lsc_demolition_per_split") : undefined, plat = ref ? g("lsc_subdivision_cost_per_split") : undefined;
  const mkt = counties.map(() => new Float64Array(D)), applied = counties.map(() => new Float64Array(D));
  const eligibleTotal = new Float64Array(D);
  const splitCountyYear: Float64Array[][] = [];
  const splitGross: Float64Array[] = [];
  counties.forEach((c, i) => {
    const share = new Float64Array(D), rate = new Float64Array(D);
    for (let d = 0; d < D; d++) {
      const cls = classOf(c);
      share[d] = Math.min(1, terms.split.reduce((t, tier) => t + coverage(c, tier.coverage, d) * g(splitShareId(tier.capSqft, cls))[d]!, 0) * binding[d]!);
      const uV = roundHomes(uVraw[d]!, MAX_HOMES), uH = roundHomes(uHraw[d]!, MAX_HOMES);
      if (ref) {
        // E-096: one pencil test against Houston's citywide market at Houston's homes per split (calibrated there:
        // the factor is 1 at the reference's own values, so the citywide rate is unchanged); M2 (homes per lot) and the
        // market part are reported separately and multiply to about the applied factor.
        // E-098: build cost sized to the split home, with the region's BPS share; the applied factor is capped.
        const build = splitBuildPerHome(c.costScaler * args.caValuationPerHome!, censusRegion(c.geoid.slice(0, 2)), params, d);
        const buildR = splitBuildPerHome(ref.valuationPerHome, refRegion!, params, d);
        const y = (v: number, b: number, u: number) => splitValueYield(v, b, u, landFactor[d]!, fees[d]!, demo![d]!, plat![d]!);
        const yCV = y(c.medianValue, build, uV), yCH = y(c.medianValue, build, uH), yRH = y(ref.medianValue, buildR, uH);
        m2[i]![d] = splitPencilFactor(yCV, yCH, anchor[d]!, sigma[d]!);
        mkt[i]![d] = splitPencilFactor(yCH, yRH, anchor[d]!, sigma[d]!);
        applied[i]![d] = Math.min(cap![d]!, splitPencilFactor(yCV, yRH, anchor[d]!, sigma[d]!));
        rate[d] = rateH[d]! * (uV / uH) * applied[i]![d]!;
      } else {
        const yV = c.medianValue > 0 && c.medianGrossRent > 0 ? yieldAt(c, uV, d) : 0;
        const yH = c.medianValue > 0 && c.medianGrossRent > 0 ? yieldAt(c, uH, d) : 0;
        m2[i]![d] = yV > 0 && yH > 0 ? pencilAfterCostRatio(anchor[d]!, yV / yH, sigma[d]!) / anchor[d]! : 0;
        // Houston's rate is homes per lot at Houston's yield: projects per lot = rateH ÷ uH; here each project builds uV.
        rate[d] = rateH[d]! * (uV / uH) * m2[i]![d]!;
      }
      if (c.medianValue > 0 && c.medianGrossRent > 0) eligibleTotal[d]! += (c.eligibleLotsDraws?.[d] ?? c.sfDetached) * share[d]! * (c.reformReach?.lots ?? 1);
    }
    if (!terms.split.length || !(c.medianValue > 0) || !(c.medianGrossRent > 0)) {
      splitCountyYear.push(years.map(() => new Float64Array(D)));
      splitGross.push(new Float64Array(D));
      return;
    }
    // The county is its own reference (no hazards on either side, same costs): the pro forma cancels and the rate
    // (with the M2 shift folded in) passes through, as in the Houston case.
    const p: Draws = new Map(params);
    const set = (id: string, v: Float64Array) => p.set(id, v);
    set("ls_reference_rate_per_1000", rate);
    set("ls_share_penciling_reference", anchor);
    set("ls_homes_per_split_lot", uVraw);
    set("ls_ramp_years", g("lsc_ramp_years"));
    set("ls_substitution_share", g("lsc_substitution_share"));
    set("ls_hard_cost_per_home_reference", hard);
    set("ls_rent_to_median_ratio", rentRatio);
    set("ls_land_to_median_value", landFactor);
    set("ls_construction_months", fixed(MONTHS));
    set("ls_parking_spaces_per_home", fixed(0));
    set("ls_fees_per_home", fees);
    set("ls_fees_per_home_reference", fees);
    set("ls_max_homes_per_split_lot", fixed(MAX_HOMES));
    set("ls_delay_years", fixed(0));
    const self: CountyContext = { ...c, hazard: undefined };
    const r = runMinLotSizeScenario({ counties: [self], reference: { name: `${c.name} (own reference)`, medianGrossRent: c.medianGrossRent, medianValue: c.medianValue, costScaler: c.costScaler },
      treasury10y: args.treasury10y, years, draws: D, params: p, eligibleShare: share, rateShift: args.rateShift, costFactor: args.costFactor, premiumShift: args.premiumShift });
    splitCountyYear.push(r.countyYearDraws![0]!);
    splitGross.push(r.grossNetOfSubstitutionCountyTotalDraws[0]!);
  });
  const splitCY = splitCountyYear; // [county][year][draw]

  // ---------------------------------------------------------------- channel 2: new subdivisions (cost channel)
  const gShare = g("lsc_greenfield_share_of_1unit"), lotNow = g("lsc_new_lot_sqft_now"), take = g("lsc_lot_shrink_take");
  const small = g("lsc_ks_share_under_2500"), land = g("land_share_of_cost"), p0 = g("share_penciling_now"), rampY = g("lsc_ramp_years");
  const uplift = counties.map(() => new Float64Array(D));
  const subCY = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      let u = 0;
      for (const tier of terms.subdivision) {
        const saving = land[d]! * take[d]! * Math.max(0, 1 - tier.capSqft / lotNow[d]!);
        const after = pencilAfterCostRatio(p0[d]!, 1 / (1 - saving), sigma[d]!);
        u += coverage(c, tier.coverage, d) * Math.max(0, after / p0[d]! - 1);
      }
      uplift[i]![d] = u * (terms.smallHomesOnly ? small[d]! : 1);
      for (let h = 0; h < years.length; h++) {
        yd[h]![d] = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * gShare[d]! * uplift[i]![d]! * ramp(h + 1, rampY[d]!)
          * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.lots ?? 1);
      }
    }
    return yd;
  });

  const total = counties.map((_, i) => years.map((_, h) => Float64Array.from({ length: D }, (_, d) => splitCY[i]![h]![d]! + subCY[i]![h]![d]!)));
  const notes = [`${terms.label}; register ${terms.register.join(", ")}`];
  return {
    ...summarize(`lot_size_cap_${args.variant}`, years, counties, total, D, notes),
    split: summarize("lot_size_cap_split", years, counties, splitCY, D),
    subdivision: summarize("lot_size_cap_subdivision", years, counties, subCY, D),
    splitGrossNetOfSubstitutionCountyTotalDraws: splitGross,
    eligibleLotsTotal: range(eligibleTotal),
    m2Factor: m2.map(range),
    m2FactorDraws: m2,
    ...(ref ? { marketFactor: mkt.map(range), splitPencilFactor: applied.map(range), splitPencilFactorDraws: applied } : {}),
    subdivisionUplift: uplift.map(range),
  };
}
