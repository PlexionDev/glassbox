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
 *   that pencil (proforma.ts) at that place's rents and costs. Eligible lots
 *   are single-family detached homes (ACS B25024), the same base California's
 *   rate is measured on. Uptake ramps up over `adu_ramp_years`; a share of
 *   these ADUs would have been built anyway (`adu_substitution_share`).
 *   Benchmark rules: one detached ADU of ≥ 600 sq ft, no parking required.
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
import { adoptionIncrement, ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export interface CountyContext {
  geoid: string;
  name: string;
  /** Single-family detached homes (ACS B25024_002). */
  sfDetached: number;
  /** Median gross rent, USD/month (ACS B25064). */
  medianGrossRent: number;
  /** County 1-unit permit valuation per home ÷ the reference (California) value (Census BPS). */
  costScaler: number;
  /** Permit valuation per home, all structure types (Census BPS), USD. */
  valuationPerUnit: number;
}

export interface ReferenceContext {
  name: string;
  medianGrossRent: number;
}

export interface ScenarioResult {
  scenario: string;
  years: number[];
  counties: { geoid: string; name: string; byYear: Range[]; total: Range }[];
  state: { byYear: Range[]; total: Range };
  stateTotalDraws: Float64Array;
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
  const out = counties.map((c, i) => {
    const total = new Float64Array(draws);
    for (let h = 0; h < H; h++) {
      const yd = countyYear[i]![h]!;
      for (let d = 0; d < draws; d++) {
        total[d]! += yd[d]!;
        stateYear[h]![d]! += yd[d]!;
      }
    }
    return { geoid: c.geoid, name: c.name, byYear: countyYear[i]!.map(range), total: range(total) };
  });
  const stateTotalDraws = new Float64Array(draws);
  for (let h = 0; h < H; h++) for (let d = 0; d < draws; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  return { scenario, years, counties: out, state: { byYear: stateYear.map(range), total: range(stateTotalDraws) }, stateTotalDraws, notes };
}

/** ADU prototype per the benchmark: one detached unit, no parking, owner's lot. */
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
}): ScenarioResult {
  const { counties, reference, treasury10y, years, draws: D, params } = args;
  const proto = aduPrototype(args.minSqft);
  const rate = get(params, "adu_ca_mature_rate_per_1000");
  const rampY = get(params, "adu_ramp_years");
  const subst = get(params, "adu_substitution_share");
  const costRef = get(params, "adu_all_in_cost_per_sqft_ca");
  const rentRatio = get(params, "adu_rent_to_median_ratio");
  const opex = get(params, "opex_vacancy_share");
  const premium = get(params, "risk_premium_small_builder");
  const cSpread = get(params, "construction_rate_spread");
  const months = get(params, "adu_construction_months");
  const sigma = get(params, "yield_dispersion");

  const pencil = (d: number, rent: number, scaler: number) =>
    proForma(
      proto,
      { rentPerUnitMonthly: rent * rentRatio[d]!, hardCostPerSqft: costRef[d]! * scaler, landCostPerProject: 0 },
      // Survey costs are all-in (design, permits, construction), so no separate soft costs or fees.
      { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: 0, opexAndVacancyShare: opex[d]! },
      { treasury10y, riskPremium: premium[d]!, constructionRate: treasury10y + cSpread[d]!, constructionMonths: months[d]!, yieldDispersion: sigma[d]! },
    ).pPencil;

  const pRef = new Float64Array(D);
  for (let d = 0; d < D; d++) pRef[d] = pencil(d, reference.medianGrossRent, 1);

  let capped = 0;
  const countyYear = counties.map((c) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      const r = rate[d]! / 1000;
      // Uptake among penciling lots implied by California's observed rate.
      let uptake = pRef[d]! > 0 ? r / pRef[d]! : 0;
      if (uptake > 1) {
        uptake = 1;
        capped++;
      }
      const inc = adoptionIncrement(
        {
          eligibleLots: c.sfDetached,
          pPencil: pencil(d, c.medianGrossRent, c.costScaler),
          matureAnnualUptake: uptake,
          rampYears: rampY[d]!,
          demandAbsorption: 1,
          capacityLimiter: 1,
          substitutionShare: subst[d]!,
          netNewUnits: proto.netNewUnits,
        },
        years.length,
      );
      for (let h = 0; h < years.length; h++) yd[h]![d] = inc[h]!;
    }
    return yd;
  });
  const notes = capped ? [`uptake capped at 100% in ${capped} county-draws`] : [];
  return summarize("adu_benchmark", years, counties, countyYear, D, notes);
}

/** P after a proportional cost cut, keeping the log-normal spread of yields (see header). */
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
  feeBeforePerUnit: number;
  cutShare: number;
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
      const before = (c.valuationPerUnit * (1 + soft[d]!) + args.feeBeforePerUnit) / (1 - land[d]!);
      const after = before - args.feeBeforePerUnit * args.cutShare;
      const pAfter = pencilAfterCostRatio(pBefore[d]!, before / after, sigma[d]!);
      const uplift = pAfter / pBefore[d]! - 1;
      for (let h = 0; h < years.length; h++) {
        yd[h]![d] = baselineCountyYear[i]![h]![d]! * uplift * ramp(h + 1, rampY[d]!);
      }
    }
    return yd;
  });
  return summarize("fee_benchmark", years, counties, countyYear, D);
}
