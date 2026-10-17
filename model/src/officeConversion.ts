/**
 * Office-to-residential conversion with public gap funding (P1 lever 7; E-091, D-127). Off by default.
 *
 * What:   Homes made from existing office buildings in Pennsylvania's two large downtowns (Pittsburgh, Philadelphia),
 *         by four variants:
 *           market       no public money: buildings that pencil on their own;
 *           cap_pdcp     a gap grant per home capped at the Pittsburgh Downtown Conversion Program's average award
 *                        (URA, statute register PGH-URA-PDCP-2023);
 *           budget_pdcp  a fixed five-year budget the size of the PDCP's committed awards, smallest gap per home first,
 *                        both markets competing for it;
 *           full_gap     upper bound: the public closes every building's gap.
 *         Reported with the public subsidy per added home (programme spend ÷ homes it adds).
 * Why:    Mechanisms M6 (homes from buildings that exist) and M3 (value and subsidy; levers/adaptive_reuse.yaml).
 *         Feasibility follows the Hamilton Project framework (Gupta, Martinez and Van Nieuwerburgh, 2023): a building
 *         converts when acquisition + conversion cost is covered by what the finished apartments are worth at the
 *         required return.
 * Method: Per market m and draw d (assumptions/levers/office_conversion.yaml):
 *           net operating income per gross sq ft  N = rent per net sq ft × efficiency × (1 − opex_vacancy_share);
 *           required yield                          r = 10-year Treasury + risk_premium_small_builder + oc_conversion_premium;
 *           value per gross sq ft                   V = N ÷ r;
 *           building j's all-in cost per gross sq ft K_j = (acquisition + c_j) × (1 + carry), c_j its conversion cost;
 *           gap per home                           G_j = (K_j − V) × net unit size ÷ efficiency.
 *         Conversion cost c_j varies across buildings: a mixture of a triangular body (150 / mode ≈ 200 / 300 USD) with
 *         weight 1 − w and a deep-floor tail (250 / 300 / 400 USD) with weight w (oc_deep_floor_share), evaluated on a
 *         fixed grid of COST_GRID quantiles per component (no random numbers), so within a draw some buildings pencil
 *         and others do not. A building pencils without public money when G_j ≤ 0; a programme adds it when it pays
 *         G_j (cap: G_j ≤ cap; budget: funded in order of G_j until the budget is spent; full: every G_j > 0).
 *         Programmes pay exactly the gap and only to buildings that need it (no windfall to buildings that pencil).
 *         Homes per year = stock (gross sq ft) × share of stock taken × (efficiency ÷ net unit size) × the year's
 *         share of the pace (oc_pace_per_year, cumulative capped at 1) × the county's demand absorption.
 *         Homes are counted when conversion starts (as permits count authorizations). They are NOT new-construction
 *         permits: Census building-permit counts cover new buildings only, so conversions are reported on their own line.
 * Invariants (tested): outputs ≥ 0; no stock ⇒ no homes; market ≤ programme ≤ full gap draw by draw; budget spend ≤
 *         the budget; a higher conversion cost never adds market homes, and where no building pencils on its own it
 *         never lowers the full-gap subsidy per home (otherwise newly non-penciling buildings with small gaps can).
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { summarize, type ScenarioResult } from "./benchmarks.ts";
import { range, type Range } from "./stats.ts";

export type OfficeConversionVariant = "market" | "cap_pdcp" | "budget_pdcp" | "full_gap";
export type OfficeProgramme = "none" | "cap" | "budget" | "full";

export interface OfficeConversionTerms {
  label: string;
  programme: OfficeProgramme;
  /** Statute register ids the variant's programme figures rest on (verified or corrected entries only). */
  register: string[];
}

export const OFFICE_CONVERSION_VARIANTS: Record<OfficeConversionVariant, OfficeConversionTerms> = {
  market: { label: "no public money: conversions that pencil on their own", programme: "none", register: [] },
  cap_pdcp: {
    label: "gap grant per home capped at the Pittsburgh Downtown Conversion Program's average award (URA 2024-2025, about 50,700 USD a home)",
    programme: "cap", register: ["PGH-URA-PDCP-2023"],
  },
  budget_pdcp: {
    label: "a five-year public budget the size of the Pittsburgh Downtown Conversion Program's committed awards (16.475 million USD), smallest gap per home first, statewide",
    programme: "budget", register: ["PGH-URA-PDCP-2023"],
  },
  full_gap: { label: "upper bound: the public closes every convertible building's gap", programme: "full", register: [] },
};

/** A downtown office market: its county and the ids of its market-level parameters. */
export interface OfficeMarket {
  key: string;
  label: string;
  geoid: string;
  countyName: string;
  acquisitionParam: string;
  rentParam: string;
  stockParam: string;
  /** Demand absorption of the county, per draw (demand.ts); default 1. */
  absorption?: Float64Array;
}

export const PA_OFFICE_MARKETS: Omit<OfficeMarket, "absorption">[] = [
  { key: "pittsburgh", label: "Downtown Pittsburgh", geoid: "42003", countyName: "Allegheny County", acquisitionParam: "oc_acq_psf_pittsburgh", rentParam: "oc_rent_psf_year_pittsburgh", stockParam: "oc_stock_gsf_pittsburgh" },
  { key: "philadelphia", label: "Center City Philadelphia", geoid: "42101", countyName: "Philadelphia County", acquisitionParam: "oc_acq_psf_philadelphia", rentParam: "oc_rent_psf_year_philadelphia", stockParam: "oc_stock_gsf_philadelphia" },
];

/** Quantile points per mixture component. */
export const COST_GRID = 100;

/** Inverse CDF of a triangular distribution. */
export function triangularQuantile(u: number, min: number, mode: number, max: number): number {
  if (!(max > min)) return min;
  const f = (mode - min) / (max - min);
  return u < f ? min + Math.sqrt(u * (max - min) * (mode - min)) : max - Math.sqrt((1 - u) * (max - min) * (max - mode));
}

/** Building-level conversion cost per gross sq ft: 2 × COST_GRID points with weights summing to 1. */
export function buildingCostGrid(body: [number, number, number], deep: [number, number, number], deepShare: number): { cost: Float64Array; weight: Float64Array } {
  const w = Math.min(1, Math.max(0, deepShare));
  const cost = new Float64Array(2 * COST_GRID), weight = new Float64Array(2 * COST_GRID);
  for (let k = 0; k < COST_GRID; k++) {
    const u = (k + 0.5) / COST_GRID;
    cost[k] = triangularQuantile(u, ...body); weight[k] = (1 - w) / COST_GRID;
    cost[COST_GRID + k] = triangularQuantile(u, ...deep); weight[COST_GRID + k] = w / COST_GRID;
  }
  return { cost, weight };
}

/** Weighted quantiles of values pooled over draws (each draw's weights sum to 1; draws weigh equally). */
export function pooledRange(values: Float64Array[], weights: Float64Array[]): Range {
  const n = values.reduce((t, v) => t + v.length, 0);
  const idx = new Uint32Array(n), vals = new Float64Array(n), wts = new Float64Array(n);
  let i = 0, total = 0;
  values.forEach((v, d) => { for (let k = 0; k < v.length; k++) { vals[i] = v[k]!; wts[i] = weights[d]![k]!; total += wts[i]!; idx[i] = i; i++; } });
  if (!(total > 0)) return { p10: 0, p50: 0, p90: 0 };
  const order = Array.from(idx).sort((a, b) => vals[a]! - vals[b]!);
  const q = (p: number) => { let c = 0; for (const j of order) { c += wts[j]!; if (c >= p * total) return vals[j]!; } return vals[order[order.length - 1]!]!; };
  return { p10: q(0.1), p50: q(0.5), p90: q(0.9) };
}

export interface OfficeMarketResult {
  key: string; label: string; geoid: string;
  /** Per draw: share of the stock that pencils without public money, and the share the programme adds. */
  marketShare: Float64Array; addedShare: Float64Array;
  /** Per draw: value per gross sq ft (V = N ÷ r), USD. */
  valuePerGsf: Float64Array;
  /** Per draw, per grid point: gap per home (USD) and the point's weight, for pooled ranges. */
  gapPerHome: Float64Array[]; weights: Float64Array[];
  /** Per draw, per grid point: conversion cost per home (c_j × gross sq ft per home), for the per-unit cross-check. */
  costPerHome: Float64Array[];
  /** Per draw: five-year homes without public money, added by the programme, and programme spend (USD). */
  marketHomes: Float64Array; addedHomes: Float64Array; spend: Float64Array;
  /** Per draw: homes the stock could make in total (no pace or absorption). */
  stockHomes: Float64Array;
}

export function runOfficeConversion(args: {
  markets: OfficeMarket[];
  variant: OfficeConversionVariant;
  terms?: OfficeConversionTerms;
  /** 10-year Treasury (with the run's rate shift), decimal. */
  treasury10y: number;
  years: number[];
  draws: number;
  /** Production draws plus the lever's parameters (assumptions/levers/office_conversion.yaml). */
  params: Draws;
}): {
  terms: OfficeConversionTerms;
  /** Homes from conversion without public money (market-rate), by market county. */
  market: ScenarioResult;
  /** Homes the programme adds (0 for the market variant), by market county. */
  added: ScenarioResult;
  /** Per draw: five-year programme spend, USD (statewide). */
  spendDraws: Float64Array;
  /** Per draw: spend ÷ added homes (NaN where the programme adds none). */
  subsidyPerAddedHomeDraws: Float64Array;
  markets: OfficeMarketResult[];
} {
  const { markets, years, draws: D, params } = args;
  const terms = args.terms ?? OFFICE_CONVERSION_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown office-conversion variant '${args.variant}'`);
  const g = (id: string) => get(params, id);
  const H = years.length;
  const opex = g("opex_vacancy_share"), premium = g("risk_premium_small_builder"), extra = g("oc_conversion_premium"), carry = g("oc_carry_share");
  const eff = g("oc_efficiency"), unit = g("oc_unit_net_sqft"), pace = g("oc_pace_per_year"), deepShare = g("oc_deep_floor_share");
  const bMin = g("oc_cost_body_min"), bMode = g("oc_cost_body_mode"), bMax = g("oc_cost_body_max");
  const dMin = g("oc_cost_deep_min"), dMode = g("oc_cost_deep_mode"), dMax = g("oc_cost_deep_max");
  const cap = terms.programme === "cap" ? g("oc_grant_cap_usd") : undefined;
  const budget = terms.programme === "budget" ? g("oc_budget_usd") : undefined;
  // Year shares of the pace: cumulative share started by the end of year h is min(1, pace × h).
  const yearShare = (d: number) => years.map((_, h) => Math.min(1, Math.max(0, pace[d]!) * (h + 1)) - Math.min(1, Math.max(0, pace[d]!) * h));

  const res: OfficeMarketResult[] = markets.map((m) => ({
    key: m.key, label: m.label, geoid: m.geoid,
    marketShare: new Float64Array(D), addedShare: new Float64Array(D), valuePerGsf: new Float64Array(D),
    gapPerHome: [], weights: [], costPerHome: [],
    marketHomes: new Float64Array(D), addedHomes: new Float64Array(D), spend: new Float64Array(D), stockHomes: new Float64Array(D),
  }));
  // Per market, per draw, per grid point: share of the point funded by the programme (0..1).
  const funded = markets.map(() => Array.from({ length: D }, () => new Float64Array(2 * COST_GRID)));
  const marketYear = markets.map(() => years.map(() => new Float64Array(D)));
  const addedYear = markets.map(() => years.map(() => new Float64Array(D)));
  const spendDraws = new Float64Array(D), perHome = new Float64Array(D);

  for (let d = 0; d < D; d++) {
    const grid = buildingCostGrid([bMin[d]!, bMode[d]!, bMax[d]!], [dMin[d]!, dMode[d]!, dMax[d]!], deepShare[d]!);
    const e = Math.min(1, Math.max(1e-6, eff[d]!)), gsfPerHome = Math.max(1, unit[d]!) / e;
    const r = Math.max(1e-4, args.treasury10y + premium[d]! + extra[d]!);
    const ys = yearShare(d), p5 = ys.reduce((t, x) => t + x, 0);
    // Pass 1: gaps per home by market and grid point.
    const gaps = markets.map((m, i) => {
      const N = Math.max(0, g(m.rentParam)[d]!) * e * (1 - opex[d]!);
      const V = N / r;
      res[i]!.valuePerGsf[d] = V;
      const acq = Math.max(0, g(m.acquisitionParam)[d]!), c = 1 + Math.max(0, carry[d]!);
      const gap = Float64Array.from(grid.cost, (cj) => ((acq + cj) * c - V) * gsfPerHome);
      res[i]!.gapPerHome.push(gap); res[i]!.weights.push(grid.weight);
      res[i]!.costPerHome.push(Float64Array.from(grid.cost, (cj) => cj * gsfPerHome));
      return gap;
    });
    // Homes over the five years per unit weight of a market's stock (pace and absorption applied).
    const homesPerWeight = markets.map((m) => Math.max(0, g(m.stockParam)[d]!) / gsfPerHome * p5 * (m.absorption?.[d] ?? 1));
    // Pass 2: which non-penciling points the programme funds.
    if (terms.programme === "cap") {
      markets.forEach((_, i) => gaps[i]!.forEach((G, j) => { if (G > 0 && G <= cap![d]!) funded[i]![d]![j] = 1; }));
    } else if (terms.programme === "full") {
      markets.forEach((_, i) => gaps[i]!.forEach((G, j) => { if (G > 0) funded[i]![d]![j] = 1; }));
    } else if (terms.programme === "budget") {
      const cands: { i: number; j: number; G: number; cost: number }[] = [];
      markets.forEach((_, i) => gaps[i]!.forEach((G, j) => { if (G > 0) cands.push({ i, j, G, cost: G * grid.weight[j]! * homesPerWeight[i]! }); }));
      cands.sort((a, b) => a.G - b.G);
      let left = Math.max(0, budget![d]!);
      for (const k of cands) {
        if (left <= 0) break;
        if (!(k.cost > 0)) continue;
        const f = Math.min(1, left / k.cost);
        funded[k.i]![d]![k.j] = f; left -= f * k.cost;
      }
    }
    // Pass 3: homes and spend.
    markets.forEach((m, i) => {
      let mShare = 0, aShare = 0, aSpendPerWeight = 0;
      gaps[i]!.forEach((G, j) => {
        const w = grid.weight[j]!;
        if (G <= 0) mShare += w;
        else { const f = funded[i]![d]![j]!; aShare += w * f; aSpendPerWeight += w * f * G; }
      });
      const r0 = res[i]!;
      r0.marketShare[d] = mShare; r0.addedShare[d] = aShare;
      r0.stockHomes[d] = Math.max(0, g(m.stockParam)[d]!) / gsfPerHome;
      const absorb = m.absorption?.[d] ?? 1;
      for (let h = 0; h < H; h++) {
        const base = r0.stockHomes[d]! * ys[h]! * absorb;
        marketYear[i]![h]![d] = Math.max(0, base * mShare);
        addedYear[i]![h]![d] = Math.max(0, base * aShare);
      }
      r0.marketHomes[d] = r0.stockHomes[d]! * p5 * absorb * mShare;
      r0.addedHomes[d] = r0.stockHomes[d]! * p5 * absorb * aShare;
      r0.spend[d] = Math.max(0, homesPerWeight[i]! * aSpendPerWeight);
      spendDraws[d]! += r0.spend[d]!;
    });
    const added = res.reduce((t, x) => t + x.addedHomes[d]!, 0);
    perHome[d] = added > 0 ? spendDraws[d]! / added : NaN;
  }
  const counties = markets.map((m) => ({ geoid: m.geoid, name: m.countyName }));
  const note = [`${terms.label}; homes from office conversion (not new-construction permits)`];
  return {
    terms,
    market: summarize("office_conversion_market", years, counties, marketYear, D, note),
    added: summarize(`office_conversion_${args.variant}`, years, counties, addedYear, D, note),
    spendDraws, subsidyPerAddedHomeDraws: perHome, markets: res,
  };
}

/** Range of the finite values of a draw array (null when none is finite, e.g. a programme that adds no homes). */
export function finiteRange(a: Float64Array): (Range & { draws: number }) | null {
  const f = Float64Array.from(Array.from(a).filter((x) => Number.isFinite(x)));
  return f.length ? { ...range(f), draws: f.length } : null;
}
