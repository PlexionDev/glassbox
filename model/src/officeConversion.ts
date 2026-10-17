/**
 * Office-to-residential conversion with public gap funding (P1 lever 7; E-091, D-127; inputs and subsidy layers E-092,
 * D-128). Off by default.
 *
 * What:   Homes made from existing office buildings in Pennsylvania's two large downtowns (Pittsburgh, Philadelphia),
 *         by four programme variants:
 *           market       no programme grant;
 *           cap_pdcp     a gap grant per home capped at the Pittsburgh Downtown Conversion Program's average award
 *                        (URA, statute register PGH-URA-PDCP-2023);
 *           budget_pdcp  a fixed five-year budget the size of the PDCP's committed awards, smallest gap per home first,
 *                        both markets competing for it;
 *           full_gap     upper bound: the programme closes every remaining gap (since E-097 up to its capacity);
 *         and four subsidy layers real conversions stack, each optional (E-092): the federal 20% rehabilitation credit
 *         (26 U.S.C. 47), Pennsylvania's historic preservation tax credit (72 P.S. Art. XVII-H), the 4% low-income
 *         housing tax credit on a 40% set-aside at 60% of area median income (26 U.S.C. 42), and Pittsburgh's Downtown
 *         LERTA abatement (URA, 2024; 10% of homes at 50% AMI). Reported with the programme grant per added home and
 *         all public money per home.
 * Why:    Mechanisms M6 (homes from buildings that exist) and M3 (value and subsidy; levers/adaptive_reuse.yaml).
 *         Feasibility follows the method of Gupta, Martinez and Van Nieuwerburgh (The Hamilton Project, 2023): a
 *         building converts when acquisition + conversion cost is covered by what the finished apartments are worth at
 *         the required return. None of that paper's figures is used (D-128).
 * Method: Per market m and draw d (assumptions/levers/office_conversion.yaml), per home:
 *           value V = monthly rent × 12 × (1 − opex_vacancy_share) ÷ r, r = 10-year Treasury + risk_premium_small_builder
 *                     + oc_conversion_premium;
 *           cost of building j K_j = (acquisition per gross sq ft + c_j) × (1 + carry) × G, G = gross sq ft per home;
 *           gap before layers G0_j = K_j − V.
 *         Conversion cost c_j varies across buildings (a mixture of a triangular body and a deep-floor tail on a fixed
 *         quantile grid); a share of the stock is certified historic (oc_historic_share_<market>), which only the two
 *         historic credits need, so every grid point is split into a historic and a non-historic part.
 *         Layers lower the gap by what the developer receives (credit × its price; abatement in present value) net of
 *         the rent lost on set-aside homes; LIHTC and LERTA are taken only where they help (net > 0). Public cost is the
 *         present value at the 10-year Treasury of the credits as claimed and of the taxes LERTA forgoes.
 *         Homes per year = stock homes × share of stock taken × the year's share of the pace (cumulative ≤ 1) × county
 *         demand absorption. "Market" homes pencil with no public money; "layered" homes pencil with the layers alone;
 *         the programme adds homes whose remaining gap it pays.
 *         Homes are counted when conversion starts. They are NOT new-construction permits.
 *         E-097 (D-133), two design follow-ups:
 *           pace and funding: the pace limits only the unfunded market. Programme-funded buildings are drawn from the
 *             whole convertible stock (× absorption), smallest remaining gap first, up to the programme's capacity
 *             (oc_programme_homes_per_year × years, per downtown; URA's PDCP approval record), spread evenly over the
 *             years. fundedPace "pace" restores the E-092 rule (funded buildings take the same pace slice);
 *           unit-mix rent limits: the LIHTC (60%) and LERTA (50%) limits are weighted over studio, 1-, 2- and
 *             3-bedroom homes (oc_mix_*; judgment) at the imputed occupancy of 26 U.S.C. 42(g)(2)(C) (1 person with no
 *             bedroom, 1.5 per bedroom) and HUD's household-size adjustments, from the lever's FY2026 3-person limits.
 *             rentLimits "two_bedroom" restores E-092's two-bedroom limits.
 * Invariants (tested): outputs ≥ 0; no stock ⇒ no homes; programme ≤ full gap; budget spend ≤ the budget; each layer
 *         never raises a building's gap; a higher conversion cost never adds market homes.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { summarize, type ScenarioResult } from "./benchmarks.ts";
import { range, type Range } from "./stats.ts";

export type OfficeConversionVariant = "market" | "cap_pdcp" | "budget_pdcp" | "full_gap";
export type OfficeProgramme = "none" | "cap" | "budget" | "full";
export type OfficeLayer = "fed_htc" | "pa_htc" | "lihtc" | "lerta";
export const OFFICE_LAYERS: OfficeLayer[] = ["fed_htc", "pa_htc", "lihtc", "lerta"];

export interface OfficeConversionTerms {
  label: string;
  programme: OfficeProgramme;
  /** Statute register ids the variant's programme figures rest on (verified or corrected entries only). */
  register: string[];
}

export const OFFICE_CONVERSION_VARIANTS: Record<OfficeConversionVariant, OfficeConversionTerms> = {
  market: { label: "no programme grant: conversions that pencil on their own (or with the chosen tax-credit and abatement layers)", programme: "none", register: [] },
  cap_pdcp: {
    label: "gap grant per home capped at the Pittsburgh Downtown Conversion Program's average award (URA 2024-2025, about 50,700 USD a home)",
    programme: "cap", register: ["PGH-URA-PDCP-2023"],
  },
  budget_pdcp: {
    label: "a five-year public budget the size of the Pittsburgh Downtown Conversion Program's committed awards (16.475 million USD), smallest gap per home first, statewide",
    programme: "budget", register: ["PGH-URA-PDCP-2023"],
  },
  full_gap: { label: "upper bound: the programme closes every convertible building's remaining gap, as fast as its capacity allows (E-097)", programme: "full", register: [] },
};

/** Statutory terms of the layers (register entries in OFFICE_LAYER_REGISTER). */
export const LAYER_TERMS = {
  fedHtcRate: 0.2, // 26 U.S.C. 47(a)(2): 20% of qualified rehabilitation expenditures (certified historic structure)
  paHtcRate: 0.25, // 72 P.S. 1703-H(b)(4)(i): 25% of qualified expenditures (30% for workforce housing: not used)
  paHtcPerTaxpayerPerYear: 500_000, // 1703-H(b)(5)(ii)
  paHtcStatewidePerYear: 20_000_000, // 1703-H(b)(5)(i), as amended 2024
  lihtcRate: 0.04, // 26 U.S.C. 42(b)(3): not less than 4% (buildings outside 42(b)(2))
  lihtcYears: 10, // ten-year credit period
  lihtcSetAside: 0.4, // 26 U.S.C. 42(g)(1)(B): 40% of units at 60% AMI
  lihtcMaxBoost: 1.3, // 26 U.S.C. 42(d)(5)(B): 130% in a QCT or DDA
  lertaCapPerBody: 250_000, // URA 2024-02-21: up to 250,000 USD a year per taxing body
  lertaBodies: 3, // City, Pittsburgh Public Schools, Allegheny County
  lertaYears: 10,
  lertaSetAside: 0.1, // at least 10% of homes at or below 50% AMI (the lighter of the two housing options)
} as const;

export const OFFICE_LAYER_REGISTER: Record<OfficeLayer, string> = {
  fed_htc: "US-IRC47-2024", pa_htc: "PA-HPTC-1971-XVIIH", lihtc: "US-IRC42-2024", lerta: "PGH-DTLERTA-2024",
};

/** How programme-funded buildings meet the pace (E-097): "bypass" (default) or "pace" (E-092's rule). */
export type OfficeFundedPace = "bypass" | "pace";
/** Which LIHTC and LERTA rent limits apply (E-097): "unit_mix" (default) or "two_bedroom" (E-092's). */
export type OfficeRentLimits = "unit_mix" | "two_bedroom";

/**
 * HUD's household-size adjustments to the four-person income limit (1 to 5 persons: 70%, 80%, 90%, 100%, 108%), used
 * for the MTSP limits; fractional sizes (1.5 persons per bedroom, 26 U.S.C. 42(g)(2)(C)) take the average of the two
 * neighbouring sizes. HUD's rounding to 50 USD steps is ignored (under 2 USD a month).
 */
export const HUD_SIZE_FACTOR: Record<number, number> = { 1: 0.7, 2: 0.8, 3: 0.9, 4: 1.0, 5: 1.08 };
/** Rent limit of a home with `bedrooms` bedrooms (0 to 3) ÷ the three-person (two-bedroom) limit. */
export function bedroomLimitRatio(bedrooms: number): number {
  const persons = bedrooms === 0 ? 1 : 1.5 * bedrooms;
  const lo = Math.floor(persons), hi = Math.ceil(persons);
  return (HUD_SIZE_FACTOR[lo]! + HUD_SIZE_FACTOR[hi]!) / 2 / HUD_SIZE_FACTOR[3]!;
}
/** Unit-mix weight of the rent limits ÷ the two-bedroom limit: studio, 2- and 3-bedroom shares (1-bedroom = the rest). */
export function unitMixLimitRatio(studio: number, twoBed: number, threeBed: number): number {
  const s = Math.max(0, studio), t = Math.max(0, twoBed), h = Math.max(0, threeBed), one = Math.max(0, 1 - s - t - h), n = s + one + t + h;
  return (s * bedroomLimitRatio(0) + one * bedroomLimitRatio(1) + t * bedroomLimitRatio(2) + h * bedroomLimitRatio(3)) / n;
}

/** A downtown office market: its county and the ids of its market-level parameters. */
export interface OfficeMarket {
  key: string;
  label: string;
  geoid: string;
  countyName: string;
  acquisitionParam: string;
  rentParam: string;
  /** Stock = base floor area × convertible share (both parameters). */
  stockBaseParam: string;
  stockShareParam: string;
  historicParam: string;
  limit60Param: string;
  limit50Param: string;
  /** Whether Pittsburgh's Downtown LERTA applies. */
  lerta: boolean;
  /** Demand absorption of the county, per draw (demand.ts); default 1. */
  absorption?: Float64Array;
}

export const PA_OFFICE_MARKETS: Omit<OfficeMarket, "absorption">[] = [
  { key: "pittsburgh", label: "Downtown Pittsburgh", geoid: "42003", countyName: "Allegheny County", acquisitionParam: "oc_acq_psf_pittsburgh", rentParam: "oc_rent_month_pittsburgh",
    stockBaseParam: "oc_stock_base_gsf_pittsburgh", stockShareParam: "oc_stock_share_pittsburgh", historicParam: "oc_historic_share_pittsburgh",
    limit60Param: "oc_rent_limit60_pittsburgh", limit50Param: "oc_rent_limit50_pittsburgh", lerta: true },
  { key: "philadelphia", label: "Center City Philadelphia", geoid: "42101", countyName: "Philadelphia County", acquisitionParam: "oc_acq_psf_philadelphia", rentParam: "oc_rent_month_philadelphia",
    stockBaseParam: "oc_stock_base_gsf_philadelphia", stockShareParam: "oc_stock_share_philadelphia", historicParam: "oc_historic_share_philadelphia",
    limit60Param: "oc_rent_limit60_philadelphia", limit50Param: "oc_rent_limit50_philadelphia", lerta: false },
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

/** Weighted quantiles of values pooled over draws (draws weigh equally when each draw's weights sum to 1). */
export function pooledRange(values: Float64Array[], weights: Float64Array[]): Range {
  const n = values.reduce((t, v) => t + v.length, 0);
  const vals = new Float64Array(n), wts = new Float64Array(n);
  let i = 0, total = 0;
  values.forEach((v, d) => { for (let k = 0; k < v.length; k++) { vals[i] = v[k]!; wts[i] = weights[d]![k]!; total += wts[i]!; i++; } });
  if (!(total > 0)) return { p10: 0, p50: 0, p90: 0 };
  const order = Array.from({ length: n }, (_, j) => j).sort((a, b) => vals[a]! - vals[b]!);
  const q = (p: number) => { let c = 0; for (const j of order) { c += wts[j]!; if (c >= p * total) return vals[j]!; } return vals[order[n - 1]!]!; };
  return { p10: q(0.1), p50: q(0.5), p90: q(0.9) };
}

/** Present value of 1 a year for n years at rate r. */
export const annuity = (r: number, n: number) => (r > 0 ? (1 - (1 + r) ** -n) / r : n);

/** Per home, for one building: what each layer is worth to the developer (net of rent lost) and costs the public. */
export interface LayerValues { net: Record<OfficeLayer, number>; publicCost: Record<OfficeLayer, number> }

/**
 * Layer values for one building (per home, USD). `historic`: certified historic structure. Rents and limits are monthly
 * per home. LIHTC and LERTA are taken only when their net value is positive (LERTA's set-aside overlaps LIHTC's).
 */
export function layerValues(a: {
  layers: OfficeLayer[]; historic: boolean; convCostPerHome: number; acqPerHome: number; valuePerHome: number;
  rent: number; limit60: number; limit50: number; opex: number; r: number; lertaApplies: boolean;
  qreShare: number; fedPrice: number; paPrice: number; homesPerProject: number; lihtcPrice: number; lihtcBoost: number;
  mills: number; assessRatio: number;
  /** Rate the public cost is discounted at (the 10-year Treasury); default r. */
  publicRate?: number;
}): LayerValues {
  const net = { fed_htc: 0, pa_htc: 0, lihtc: 0, lerta: 0 }, publicCost = { fed_htc: 0, pa_htc: 0, lihtc: 0, lerta: 0 };
  const on = (l: OfficeLayer) => a.layers.includes(l);
  const qre = Math.max(0, a.qreShare) * Math.max(0, a.convCostPerHome);
  const capitalise = (monthly: number) => (monthly * 12 * (1 - a.opex)) / a.r;
  // Public cost: present value at the public rate of the credits as claimed (federal historic: five equal years;
  // LIHTC: ten; Pennsylvania's credit is not spread, 1708-H) and of the taxes LERTA forgoes (review of E-092).
  const pr = a.publicRate ?? a.r, spread = (face: number, n: number) => (face / n) * annuity(pr, n);
  if (a.historic && on("fed_htc")) { const face = LAYER_TERMS.fedHtcRate * qre; net.fed_htc = face * a.fedPrice; publicCost.fed_htc = spread(face, 5); }
  if (a.historic && on("pa_htc")) {
    const face = Math.min(LAYER_TERMS.paHtcRate * qre, LAYER_TERMS.paHtcPerTaxpayerPerYear / Math.max(1, a.homesPerProject));
    net.pa_htc = face * a.paPrice; publicCost.pa_htc = face;
  }
  let lihtcTaken = false;
  if (on("lihtc")) {
    const face = LAYER_TERMS.lihtcRate * LAYER_TERMS.lihtcYears * Math.max(0, a.convCostPerHome) * LAYER_TERMS.lihtcSetAside * Math.min(LAYER_TERMS.lihtcMaxBoost, Math.max(1, a.lihtcBoost));
    const loss = capitalise(LAYER_TERMS.lihtcSetAside * Math.max(0, a.rent - a.limit60));
    if (face * a.lihtcPrice - loss > 0) { net.lihtc = face * a.lihtcPrice - loss; publicCost.lihtc = spread(face, LAYER_TERMS.lihtcYears); lihtcTaken = true; }
  }
  if (on("lerta") && a.lertaApplies) {
    const improvement = Math.max(0, a.valuePerHome - a.acqPerHome) * Math.max(0, a.assessRatio);
    const annual = Math.min((a.mills / 1000) * improvement, (LAYER_TERMS.lertaCapPerBody * LAYER_TERMS.lertaBodies) / Math.max(1, a.homesPerProject));
    const pv = annual * annuity(a.r, LAYER_TERMS.lertaYears);
    const affordable = lihtcTaken ? Math.min(a.rent, a.limit60) : a.rent; // what the set-aside homes would rent for otherwise
    const loss = capitalise(LAYER_TERMS.lertaSetAside * Math.max(0, affordable - a.limit50));
    if (pv - loss > 0) { net.lerta = pv - loss; publicCost.lerta = annual * annuity(pr, LAYER_TERMS.lertaYears); }
  }
  return { net, publicCost };
}

export interface OfficeMarketResult {
  key: string; label: string; geoid: string;
  /** Per draw: shares of the stock that pencil with no public money and with the layers alone (of the pace slice), and that
   *  the programme adds (of the whole stock with the bypass, of the pace slice without it). */
  marketShare: Float64Array; layeredShare: Float64Array; addedShare: Float64Array;
  /** Per draw: value per home (V), USD. */
  valuePerHome: Float64Array;
  /** Per draw, per grid point: gap per home before layers and after the chosen layers (USD), and the point's weight. */
  gapBefore: Float64Array[]; gapAfter: Float64Array[]; weights: Float64Array[];
  /** Per draw, per grid point: conversion cost per home (c_j × G), for the per-unit cross-check. */
  costPerHome: Float64Array[];
  /** Per draw: five-year homes (market, layered, programme-added), programme spend and layers' public cost (USD). */
  marketHomes: Float64Array; layeredHomes: Float64Array; addedHomes: Float64Array; spend: Float64Array; layerCost: Float64Array;
  /** Per draw: layers' public cost by layer over the five years (USD). */
  layerCostBy: Record<OfficeLayer, Float64Array>;
  /** Per draw: homes the stock could make in total (no pace or absorption). */
  stockHomes: Float64Array;
  /** Per draw: the programme's capacity over the run's years, homes (Infinity under fundedPace "pace" or no programme). */
  capacityHomes: Float64Array;
  /** Per draw: unit-mix rent-limit ratio applied to the two-bedroom limits (1 under "two_bedroom" or with no layers). */
  limitRatio: Float64Array;
}

export function runOfficeConversion(args: {
  markets: OfficeMarket[];
  variant: OfficeConversionVariant;
  terms?: OfficeConversionTerms;
  /** Subsidy layers taken (E-092); default none. */
  layers?: OfficeLayer[];
  /** E-097: funded buildings bypass the pace up to the programme capacity (default) or take the pace slice (E-092). */
  fundedPace?: OfficeFundedPace;
  /** E-097: unit-mix rent limits (default) or two-bedroom limits (E-092). */
  rentLimits?: OfficeRentLimits;
  /** 10-year Treasury (with the run's rate shift), decimal. */
  treasury10y: number;
  years: number[];
  draws: number;
  /** Production draws plus the lever's parameters (assumptions/levers/office_conversion.yaml). */
  params: Draws;
}): {
  terms: OfficeConversionTerms;
  layers: OfficeLayer[];
  /** Homes from conversion with no public money, by market county. */
  market: ScenarioResult;
  /** Homes that pencil with the layers alone (no programme grant). */
  layered: ScenarioResult;
  /** Homes the programme grant adds (0 for the market variant). */
  added: ScenarioResult;
  /** Per draw: five-year programme spend, USD (statewide). */
  spendDraws: Float64Array;
  /** Per draw: five-year public cost of the layers on every converted home, USD (statewide). */
  layerCostDraws: Float64Array;
  /** Per draw: spend ÷ programme-added homes (NaN where it adds none). */
  subsidyPerAddedHomeDraws: Float64Array;
  /** Per draw: (spend + layers' public cost) ÷ homes that needed public money (layered + added; NaN where none). */
  publicCostPerHomeDraws: Float64Array;
  markets: OfficeMarketResult[];
} {
  const { markets, years, draws: D, params } = args;
  const layers = args.layers ?? [];
  const fundedPace = args.fundedPace ?? "bypass", rentLimits = args.rentLimits ?? "unit_mix";
  if (fundedPace !== "bypass" && fundedPace !== "pace") throw new Error(`unknown fundedPace '${fundedPace}'`);
  if (rentLimits !== "unit_mix" && rentLimits !== "two_bedroom") throw new Error(`unknown rentLimits '${rentLimits}'`);
  const terms = args.terms ?? OFFICE_CONVERSION_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown office-conversion variant '${args.variant}'`);
  for (const l of layers) if (!OFFICE_LAYERS.includes(l)) throw new Error(`unknown office-conversion layer '${l}'`);
  const g = (id: string) => get(params, id);
  const H = years.length;
  const opex = g("opex_vacancy_share"), premium = g("risk_premium_small_builder"), extra = g("oc_conversion_premium"), carry = g("oc_carry_share");
  const gsf = g("oc_gsf_per_home"), pace = g("oc_pace_per_year"), deepShare = g("oc_deep_floor_share");
  const bMin = g("oc_cost_body_min"), bMode = g("oc_cost_body_mode"), bMax = g("oc_cost_body_max");
  const dMin = g("oc_cost_deep_min"), dMode = g("oc_cost_deep_mode"), dMax = g("oc_cost_deep_max");
  const lp = layers.length ? {
    qre: g("oc_qre_share"), fed: g("oc_fed_htc_price"), pa: g("oc_pa_htc_price"), hpp: g("oc_homes_per_project"),
    lihtc: g("oc_lihtc_price"), boost: g("oc_lihtc_basis_boost"), mills: g("oc_lerta_mills"), assess: g("oc_lerta_assessment_ratio"),
  } : undefined;
  const mix = lp && rentLimits === "unit_mix" ? { s: g("oc_mix_studio"), t: g("oc_mix_2br"), h: g("oc_mix_3br") } : undefined;
  const progYear = terms.programme !== "none" && fundedPace === "bypass" ? g("oc_programme_homes_per_year") : undefined;
  const cap = terms.programme === "cap" ? g("oc_grant_cap_usd") : undefined;
  const budget = terms.programme === "budget" ? g("oc_budget_usd") : undefined;
  const yearShare = (d: number) => years.map((_, h) => Math.min(1, Math.max(0, pace[d]!) * (h + 1)) - Math.min(1, Math.max(0, pace[d]!) * h));
  const P = 4 * COST_GRID; // grid points × {non-historic, historic}
  const zeroLayers = () => ({ fed_htc: new Float64Array(D), pa_htc: new Float64Array(D), lihtc: new Float64Array(D), lerta: new Float64Array(D) });

  const res: OfficeMarketResult[] = markets.map((m) => ({
    key: m.key, label: m.label, geoid: m.geoid,
    marketShare: new Float64Array(D), layeredShare: new Float64Array(D), addedShare: new Float64Array(D), valuePerHome: new Float64Array(D),
    gapBefore: [], gapAfter: [], weights: [], costPerHome: [],
    marketHomes: new Float64Array(D), layeredHomes: new Float64Array(D), addedHomes: new Float64Array(D), spend: new Float64Array(D), layerCost: new Float64Array(D),
    layerCostBy: zeroLayers(), stockHomes: new Float64Array(D), capacityHomes: new Float64Array(D).fill(Infinity), limitRatio: new Float64Array(D).fill(1),
  }));
  const marketYear = markets.map(() => years.map(() => new Float64Array(D)));
  const layeredYear = markets.map(() => years.map(() => new Float64Array(D)));
  const addedYear = markets.map(() => years.map(() => new Float64Array(D)));
  const spendDraws = new Float64Array(D), layerCostDraws = new Float64Array(D), perHome = new Float64Array(D), publicPerHome = new Float64Array(D);

  for (let d = 0; d < D; d++) {
    const grid = buildingCostGrid([bMin[d]!, bMode[d]!, bMax[d]!], [dMin[d]!, dMode[d]!, dMax[d]!], deepShare[d]!);
    const G = Math.max(1, gsf[d]!);
    const r = Math.max(1e-4, args.treasury10y + premium[d]! + extra[d]!);
    const ys = yearShare(d), p5 = ys.reduce((t, x) => t + x, 0);
    const funded = markets.map(() => new Float64Array(P));
    const ratio = mix ? unitMixLimitRatio(mix.s[d]!, mix.t[d]!, mix.h[d]!) : 1;
    const per = markets.map((m, i) => {
      res[i]!.limitRatio[d] = ratio;
      const rent = Math.max(0, g(m.rentParam)[d]!);
      const V = (rent * 12 * (1 - opex[d]!)) / r;
      res[i]!.valuePerHome[d] = V;
      const acq = Math.max(0, g(m.acquisitionParam)[d]!), c = 1 + Math.max(0, carry[d]!);
      const h = Math.min(1, Math.max(0, g(m.historicParam)[d]!));
      const before = new Float64Array(P), after = new Float64Array(P), w = new Float64Array(P), cost = new Float64Array(P);
      const pub = new Float64Array(P), pubBy = OFFICE_LAYERS.map(() => new Float64Array(P));
      for (let j = 0; j < 2 * COST_GRID; j++) for (const hist of [false, true]) {
        const k = hist ? 2 * COST_GRID + j : j;
        const cj = grid.cost[j]!;
        w[k] = grid.weight[j]! * (hist ? h : 1 - h);
        cost[k] = cj * G;
        before[k] = (acq + cj) * c * G - V;
        if (lp) {
          const lv = layerValues({ layers, historic: hist, convCostPerHome: cj * G, acqPerHome: acq * G, valuePerHome: V, rent, limit60: g(m.limit60Param)[d]! * ratio, limit50: g(m.limit50Param)[d]! * ratio,
            opex: opex[d]!, r, lertaApplies: m.lerta, qreShare: lp.qre[d]!, fedPrice: lp.fed[d]!, paPrice: lp.pa[d]!, homesPerProject: lp.hpp[d]!,
            lihtcPrice: lp.lihtc[d]!, lihtcBoost: lp.boost[d]!, mills: lp.mills[d]!, assessRatio: lp.assess[d]!, publicRate: Math.max(1e-4, args.treasury10y) });
          after[k] = before[k]! - OFFICE_LAYERS.reduce((t, l) => t + lv.net[l], 0);
          OFFICE_LAYERS.forEach((l, li) => { pubBy[li]![k] = lv.publicCost[l]; pub[k]! += lv.publicCost[l]; });
        } else after[k] = before[k]!;
      }
      res[i]!.gapBefore.push(before); res[i]!.gapAfter.push(after); res[i]!.weights.push(w); res[i]!.costPerHome.push(cost);
      return { after, before, w, pub, pubBy };
    });
    // Homes per unit of grid weight open to the programme: the pace slice (E-092) or, with the bypass (E-097), the whole
    // convertible stock; both × county absorption.
    const homesPerWeight = markets.map((m) => (Math.max(0, g(m.stockBaseParam)[d]!) * Math.max(0, g(m.stockShareParam)[d]!)) / G * (progYear ? 1 : p5) * (m.absorption?.[d] ?? 1));
    const capLeft = markets.map(() => (progYear ? Math.max(0, progYear[d]!) * H : Infinity));
    capLeft.forEach((c, i) => { res[i]!.capacityHomes[d] = c; });
    if (terms.programme !== "none") {
      // Smallest remaining gap per home first (both markets in one queue), each market up to its capacity; the budget
      // variant also stops when the budget is spent, the cap variant takes only gaps within the cap.
      const cands: { i: number; k: number; G: number; homes: number }[] = [];
      markets.forEach((_, i) => per[i]!.after.forEach((x, k) => {
        if (x > 0 && (terms.programme !== "cap" || x <= cap![d]!)) cands.push({ i, k, G: x, homes: per[i]!.w[k]! * homesPerWeight[i]! });
      }));
      cands.sort((a, b) => a.G - b.G);
      let left = terms.programme === "budget" ? Math.max(0, budget![d]!) : Infinity;
      for (const k of cands) {
        if (left <= 0) break;
        if (!(k.homes > 0) || !(capLeft[k.i]! > 0)) continue;
        const f = Math.min(1, capLeft[k.i]! / k.homes, left / (k.G * k.homes));
        funded[k.i]![k.k] = f; left -= f * k.G * k.homes;
        if (Number.isFinite(capLeft[k.i]!)) capLeft[k.i]! -= f * k.homes;
      }
    }
    markets.forEach((m, i) => {
      const { after, before, w, pub, pubBy } = per[i]!;
      // Layers' public cost is kept apart for homes that pencil (scaled by the pace slice, as their homes) and funded
      // homes (scaled by the programme's pool); the two scales differ under the bypass (review of E-097).
      let mS = 0, lS = 0, aS = 0, spendW = 0, pubW = 0, pubF = 0;
      const pubByW = OFFICE_LAYERS.map(() => 0), pubByF = OFFICE_LAYERS.map(() => 0);
      for (let k = 0; k < P; k++) {
        const wk = w[k]!;
        // Share of point k converting: 1 if it pencils with the layers, else the funded share.
        const conv = after[k]! <= 0 ? 1 : funded[i]![k]!;
        if (before[k]! <= 0 && after[k]! <= 0) mS += wk;
        else if (after[k]! <= 0) lS += wk;
        else { aS += wk * conv; spendW += wk * conv * after[k]!; }
        // Layers' public cost on every converted home (homes that pencil anyway take the credits too).
        if (after[k]! <= 0) {
          pubW += wk * pub[k]!;
          OFFICE_LAYERS.forEach((_, li) => { pubByW[li]! += wk * pubBy[li]![k]!; });
        } else {
          pubF += wk * conv * pub[k]!;
          OFFICE_LAYERS.forEach((_, li) => { pubByF[li]! += wk * conv * pubBy[li]![k]!; });
        }
      }
      const r0 = res[i]!;
      r0.marketShare[d] = mS; r0.layeredShare[d] = lS; r0.addedShare[d] = aS;
      r0.stockHomes[d] = (Math.max(0, g(m.stockBaseParam)[d]!) * Math.max(0, g(m.stockShareParam)[d]!)) / G;
      const absorb = m.absorption?.[d] ?? 1;
      // Funded homes: with the bypass, the funded share of the whole stock, spread evenly over the years (capacity is
      // per year); otherwise the pace slice, as the unfunded market.
      const kA = homesPerWeight[i]!;
      for (let h = 0; h < H; h++) {
        const base = r0.stockHomes[d]! * ys[h]! * absorb;
        marketYear[i]![h]![d] = Math.max(0, base * mS);
        layeredYear[i]![h]![d] = Math.max(0, base * lS);
        addedYear[i]![h]![d] = Math.max(0, progYear ? (kA * aS) / H : base * aS);
      }
      const k5 = r0.stockHomes[d]! * p5 * absorb;
      r0.marketHomes[d] = k5 * mS; r0.layeredHomes[d] = k5 * lS; r0.addedHomes[d] = kA * aS;
      r0.spend[d] = Math.max(0, homesPerWeight[i]! * spendW);
      r0.layerCost[d] = Math.max(0, k5 * pubW + homesPerWeight[i]! * pubF);
      OFFICE_LAYERS.forEach((l, li) => { r0.layerCostBy[l][d] = Math.max(0, k5 * pubByW[li]! + homesPerWeight[i]! * pubByF[li]!); });
      spendDraws[d]! += r0.spend[d]!; layerCostDraws[d]! += r0.layerCost[d]!;
    });
    const added = res.reduce((t, x) => t + x.addedHomes[d]!, 0), needed = res.reduce((t, x) => t + x.addedHomes[d]! + x.layeredHomes[d]!, 0);
    perHome[d] = added > 0 ? spendDraws[d]! / added : NaN;
    publicPerHome[d] = needed > 0 ? (spendDraws[d]! + layerCostDraws[d]!) / needed : NaN;
  }
  const counties = markets.map((m) => ({ geoid: m.geoid, name: m.countyName }));
  const note = [`${terms.label}; layers: ${layers.length ? layers.join(", ") : "none"}; homes from office conversion (not new-construction permits)`];
  return {
    terms, layers,
    market: summarize("office_conversion_market", years, counties, marketYear, D, note),
    layered: summarize("office_conversion_layered", years, counties, layeredYear, D, note),
    added: summarize(`office_conversion_${args.variant}`, years, counties, addedYear, D, note),
    spendDraws, layerCostDraws, subsidyPerAddedHomeDraws: perHome, publicCostPerHomeDraws: publicPerHome, markets: res,
  };
}

/** Range of the finite values of a draw array (null when none is finite, e.g. a programme that adds no homes). */
export function finiteRange(a: Float64Array): (Range & { draws: number }) | null {
  const f = Float64Array.from(Array.from(a).filter((x) => Number.isFinite(x)));
  return f.length ? { ...range(f), draws: f.length } : null;
}

/** Parse a --office-conversion-layers value: "none", "all" or a comma list of OFFICE_LAYERS. */
export function parseOfficeLayers(s: string | undefined): OfficeLayer[] {
  if (!s || s === "none") return [];
  if (s === "all") return [...OFFICE_LAYERS];
  const out = s.split(",").map((x) => x.trim()).filter(Boolean);
  for (const l of out) if (!OFFICE_LAYERS.includes(l as OfficeLayer)) throw new Error(`--office-conversion-layers ${s}: none, all or a list of ${OFFICE_LAYERS.join(", ")}`);
  return OFFICE_LAYERS.filter((l) => out.includes(l));
}
