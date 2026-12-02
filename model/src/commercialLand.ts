/**
 * Housing allowed by right on commercial land (P1 lever 1; E-078, D-111). Off by default.
 *
 * What:   Homes added when a state lets multifamily or mixed-use housing be built on commercially zoned parcels,
 *         per county and reported year, net of substitution.
 * Why:    The lever acts on four existing mechanisms (levers/commercial_land_by_right.yaml):
 *         M1  a new eligible base: commercial parcels in the county (homes × commercial parcels per 1,000 homes);
 *         M5  a mature yearly rate of new homes per commercial parcel, borrowed from Florida's Live Local Act
 *             (units started in its first years ÷ the ramp those years had ÷ Florida's commercial parcels);
 *         M3  the variant's affordability set-aside, as a rent haircut on the set-aside share of homes;
 *         M4  approval months (administrative approval when by right; discretionary review otherwise, never shorter
 *             than administrative approval), as interest
 *             on land and predevelopment spending carried while the project waits.
 * Method: as the TOD benchmark (D-053), the borrowed rate holds fully only where a mid-rise project pays as well as
 *         in the anchor (Florida under Live Local terms). The county keeps the share of anchor projects that would
 *         still pencil at its yield relative to the anchor's, capped at 1:
 *           yield ratio = [net rent here × set-aside factor here ÷ (net rent anchor × set-aside factor anchor)]
 *                         ÷ [cost scaler × hazard multiplier × (1 + approval carry) here ÷ the same for the anchor]
 *           factor = min(1, P(anchor share, yield ratio) ÷ anchor share)          (pencilAfterCostRatio, σ)
 *         Homes in year t = parcels × rate × factor × ramp(t) × absorption × (1 − substitution) × reach.
 *         With the county equal to the anchor and the anchor's own terms, factor = 1 and this is the closed form.
 * Invariants (tested): no parcels ⇒ no homes; outputs ≥ 0; a set-aside or longer approval never raises output;
 *         a higher county rent never lowers it.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { pencilAfterCostRatio, shiftForConditions, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { taxCapitalisationFactor } from "./localCosts.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

/** The statute variants (validation/statute_register.json). */
export type CommercialVariant = "tx" | "fl" | "sb6" | "nh_rsa674_80";

export interface CommercialVariantTerms {
  label: string;
  /** Share of homes held affordable (≤ 120% AMI); its rent is market rent × cbr_setaside_rent_ratio. */
  setAsideShare: number;
  /** True: administrative approval (cbr_months_by_right); false: discretionary review (vg_approval_months_sf). */
  byRight: boolean;
  register: string[];
}

export const COMMERCIAL_VARIANTS: Record<CommercialVariant, CommercialVariantTerms> = {
  tx: { label: "Texas SB 840-style: by right, administrative approval, no set-aside", setAsideShare: 0, byRight: true, register: ["TX-SB840-2025"] },
  fl: { label: "Florida Live Local-style: by right, administrative approval, 40% of homes affordable (≤ 120% AMI) for 30 years", setAsideShare: 0.4, byRight: true, register: ["FL-SB102-2023", "FL-SB328-2024", "FL-SB1730-2025"] },
  sb6: { label: "California SB 6-style: housing an allowed use, but not by right (discretionary review remains)", setAsideShare: 0, byRight: false, register: ["CA-SB6-2022"] },
  // D-439: New Hampshire's law, run only by its ledger (bills/ledger/nh.json): the by-right, no-set-aside terms.
  nh_rsa674_80: { label: "New Hampshire RSA 674:79 to 80 (2025 ch. 201, as amended 2026 chs. 319 and 329): multi-family homes allowed on commercially zoned land, by right from September 13, 2026; no set-aside", setAsideShare: 0, byRight: true, register: ["NH-HB631-2025"] },
};

/** Florida's own terms: the anchor the borrowed rate was observed under (by right, 40% set-aside). */
export const FLORIDA_ANCHOR_TERMS = COMMERCIAL_VARIANTS.fl;

/** Sum of the linear ramp over the first `years` years (fractional last year counted pro rata). */
export function cumulativeRamp(years: number, rampYears: number): number {
  let s = 0;
  for (let t = 1; t <= Math.ceil(years); t++) s += ramp(t, rampYears) * Math.min(1, years - (t - 1));
  return s;
}

/** Interest on land and predevelopment spending carried for `months` (share of total cost). */
export function approvalCarry(months: number, landShare: number, predevShare: number, rate: number): number {
  return (landShare + predevShare * (1 - landShare)) * rate * (months / 12);
}

export interface CommercialAnchor {
  name: string;
  medianGrossRent: number;
  /** Cost scaler on the same basis as CountyContext.costScaler. */
  costScaler: number;
  /** Mid-rise hazard cost multiplier on the same basis as the counties' (per draw); default 1. */
  hazardCostMultiplier?: Float64Array;
  /** Extra insurance per home per year (per draw); default 0. */
  insurancePerHome?: Float64Array;
  /** Property-tax rate above the operating share's (E-136), owner-weighted over the anchor's counties; default 0. */
  propertyTaxExcess?: number;
}

export function runCommercialByRight(args: {
  counties: CountyContext[];
  /** Commercial parcels per county per draw (same order as counties). */
  parcels: Float64Array[];
  variant: CommercialVariant;
  anchor: CommercialAnchor;
  years: number[];
  draws: number;
  params: Draws;
  /**
   * Today's 10-year Treasury (decimal), as the TOD benchmark; E-045 shifts below default to today. The approval carry
   * (M4) uses today's Treasury + the construction spread: a rate shift moves the anchor's share that pencils but not
   * the carry, a second-order term (carry is about 1-3% of cost).
   */
  treasury10y: number;
  rateShift?: number;
  costFactor?: number;
  premiumShift?: number;
}): ScenarioResult & { marketFactor: Range[]; ratePerParcel: Range; parcelsTotal: Range; factorNoM4: Range[] } {
  const { counties, parcels, years, draws: D, params, anchor } = args;
  const terms = COMMERCIAL_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown commercial-land variant '${args.variant}'`);
  if (parcels.length !== counties.length) throw new Error("parcels: one entry per county");
  const started = get(params, "cbr_fl_units_started");
  const observed = get(params, "cbr_fl_years_observed");
  const flParcels = get(params, "cbr_fl_commercial_parcels");
  const rampY = get(params, "cbr_ramp_years");
  const pAnchor = get(params, "cbr_anchor_pencil_share");
  const subst = get(params, "cbr_substitution_share");
  const rentRatio = get(params, "cbr_setaside_rent_ratio");
  const monthsByRight = get(params, "cbr_months_by_right");
  const monthsDiscretionary = get(params, "vg_approval_months_sf");
  const landShare = get(params, "land_share_of_cost");
  const predev = get(params, "vg_predevelopment_share_of_direct");
  const cSpread = get(params, "construction_rate_spread");
  const opex = get(params, "opex_vacancy_share");
  const sigma = get(params, "yield_dispersion");
  const premium = get(params, "risk_premium_small_builder");

  if (anchor.hazardCostMultiplier?.some((m) => !(m > 0))) throw new Error("commercial-land anchor: hazard cost multiplier must be > 0");
  if (!(anchor.medianGrossRent > 0) || !(anchor.costScaler > 0)) throw new Error("commercial-land anchor: rent and cost scaler must be > 0");
  const rate = new Float64Array(D);
  for (let d = 0; d < D; d++) {
    const cum = cumulativeRamp(observed[d]!, rampY[d]!);
    if (!(cum > 0) || !(flParcels[d]! > 0)) throw new Error("Florida calibration: observed years and parcels must be > 0");
    rate[d] = started[d]! / cum / flParcels[d]!; // homes per commercial parcel per year, once mature
  }
  const setAside = (s: number, d: number) => 1 - s * (1 - Math.min(1, rentRatio[d]!));
  const factors = counties.map(() => new Float64Array(D));
  const factorsNoM4 = counties.map(() => new Float64Array(D));
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      const r = args.treasury10y + cSpread[d]!;
      // Discretionary review never takes less time than administrative approval (the two ranges overlap).
      const carry = (byRight: boolean) => approvalCarry(byRight ? monthsByRight[d]! : Math.max(monthsByRight[d]!, monthsDiscretionary[d]!), landShare[d]!, predev[d]!, r);
      // Net rent after extra insurance (D-055) and local property tax on the capitalised value (E-136).
      const k = args.treasury10y + (args.rateShift ?? 0) + premium[d]!; // the run's required return (premium shift nets out, as in shiftForConditions)
      const net = (rent: number, ins: number, tax: number) => Math.max(1e-9, (rent * 12 * (1 - opex[d]!) - ins) * taxCapitalisationFactor(tax, k));
      const ps = args.premiumShift ?? 0;
      const paNow = shiftForConditions(pAnchor[d]!, args.treasury10y, (args.rateShift ?? 0) + ps, premium[d]! - ps, args.costFactor ?? 1, sigma[d]!);
      const factorFor = (byRight: boolean) => {
        if (!(c.medianGrossRent > 0)) return 0;
        const revenue = (net(c.medianGrossRent, c.hazard?.insurancePerHome.midrise[d] ?? 0, c.propertyTaxExcess ?? 0) * setAside(terms.setAsideShare, d))
          / (net(anchor.medianGrossRent, anchor.insurancePerHome?.[d] ?? 0, anchor.propertyTaxExcess ?? 0) * setAside(FLORIDA_ANCHOR_TERMS.setAsideShare, d));
        const cost = (c.costScaler * (c.hazard?.costMultiplier.midrise[d] ?? 1) * (1 + carry(byRight)))
          / (anchor.costScaler * (anchor.hazardCostMultiplier?.[d] ?? 1) * (1 + carry(FLORIDA_ANCHOR_TERMS.byRight)));
        return Math.min(1, pencilAfterCostRatio(paNow, revenue / cost, sigma[d]!) / pAnchor[d]!);
      };
      factors[i]![d] = factorFor(terms.byRight);
      factorsNoM4[i]![d] = factorFor(false);
      // D-239: a county with no parcels (no ACS count) adds exactly 0, even if its other inputs are missing (no 0 x NaN).
      const perYear = !(parcels[i]![d]! > 0) ? 0 : parcels[i]![d]! * rate[d]! * factors[i]![d]! * (c.absorptionDraws?.[d] ?? 1) * (1 - subst[d]!) * (c.reformReach?.lots ?? 1);
      for (let h = 0; h < years.length; h++) yd[h]![d] = perYear * ramp(h + 1, rampY[d]!);
    }
    return yd;
  });
  const parcelsTotal = Float64Array.from({ length: D }, (_, d) => parcels.reduce((t, p) => t + p[d]!, 0));
  const notes = [`${terms.label}; register ${terms.register.join(", ")}`];
  return { ...summarize(`commercial_by_right_${args.variant}`, years, counties, countyYear, D, notes), marketFactor: factors.map(range), factorNoM4: factorsNoM4.map(range), ratePerParcel: range(rate), parcelsTotal: range(parcelsTotal) };
}
