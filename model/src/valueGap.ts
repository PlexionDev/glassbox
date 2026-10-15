/**
 * Value gap, binding constraint and rehab lens (D-061).
 *
 * What:   Per county and draw, for a new single-family home:
 *           cost floor   = hard cost (county permit valuation × local hazard multiplier)
 *                          + soft costs + fees + financing during construction
 *                          + carrying cost of land and predevelopment during approval
 *                          + land, grossed up from its share of total cost
 *                          + developer margin;
 *           value ceiling = the lower of (a) what a new home sells for locally — median home
 *                          value × the new-construction premium — and (b) what a household at
 *                          the county's median income can pay at current mortgage rates
 *                          (front-end debt-to-income, down payment, local property tax and
 *                          homeowners insurance);
 *           gap          = cost floor − value ceiling, per home (positive = building does not pay).
 *         Rehab lens (places with a gap): long-term vacant homes ("other vacant") returned to use
 *         when acquisition + rehab costs less than the value of a rehabbed home.
 *         Binding constraint: value gap if the median gap is positive; else demand if local
 *         absorption is weak; else zoning if most single-family lots allow one home only; else
 *         none dominant. Infrastructure is not assessed yet (no national sewer/water capacity data).
 * Why:    Reforms that loosen zoning do little where homes cost more to build than they sell for;
 *         those places need different tools (rehab, gap financing), and the bill builder targets
 *         provisions by this label.
 * Method: every parameter is in assumptions/value_gap.yaml with a source and a range; values are
 *         drawn per Monte Carlo draw like every other parameter.
 */

import { normalCdf } from "./normal.ts";
import type { Draws } from "./params.ts";
import { get } from "./params.ts";

export interface ValueGapCounty {
  /** Hard construction cost per new single-family home: county 1-unit permit valuation (Census BPS), USD. */
  hardCostPerHome: number;
  /** Local hazard construction multiplier for the county's own valuations (hazards.ts), per draw. */
  hazardMultiplier?: Float64Array;
  /** Fees per new home, USD, per draw (documented local fees where available). */
  feesPerHome: Float64Array;
  medianValue: number;
  medianHouseholdIncome: number;
  /** Owner effective property tax rate (ACS median real estate taxes ÷ median value). */
  propertyTaxRate: number;
  /** Homeowners insurance per year for a typical home, USD, per draw. */
  homeownersInsurance: Float64Array;
  /** Long-term vacant homes ("other vacant", ACS B25004). */
  vacantOther: number;
  /** Share of homes built before 1940. */
  pre1940: number;
  /** Share of added supply the local market absorbs (demand layer), per draw. */
  absorption?: Float64Array;
  /** Share of single-family lots zoned for one home only, per draw. */
  sfOnlyShare?: Float64Array;
}

export interface ValueGapResult {
  costFloor: Float64Array;
  marketValue: Float64Array;
  affordablePrice: Float64Array;
  valueCeiling: Float64Array;
  gap: Float64Array;
  /** Long-term vacant homes returned to use per year through rehab, per draw. */
  rehabReturnsPerYear: Float64Array;
  rehabGap: Float64Array;
}

export type BindingConstraint = "value gap" | "demand" | "zoning" | "none dominant";

/** Price a household can pay: monthly budget (front-end DTI × income / 12) covers principal and interest, tax, insurance and mortgage insurance. */
export function affordablePrice(income: number, mortgageRate: number, dti: number, downShare: number, taxRate: number, insurance: number, pmiRate: number, years = 30): number {
  const budget = (dti * income) / 12 - insurance / 12;
  const r = mortgageRate / 12, n = years * 12;
  const pAndIPerDollarLoan = r > 0 ? (r * (1 + r) ** n) / ((1 + r) ** n - 1) : 1 / n;
  // Monthly cost per dollar of price: loan share × (P&I + PMI) + property tax.
  const perDollar = (1 - downShare) * (pAndIPerDollarLoan + (downShare < 0.2 ? pmiRate / 12 : 0)) + taxRate / 12;
  return Math.max(0, budget / perDollar);
}

export function valueGap(c: ValueGapCounty, p: Draws, treasury10y: number, draws: number): ValueGapResult {
  const v = (id: string) => get(p, id);
  const soft = v("soft_cost_share"), land = v("land_share_of_cost"), margin = v("vg_developer_margin_sf");
  const cSpread = v("construction_rate_spread"), months = v("vg_construction_months_sf"), approval = v("vg_approval_months_sf");
  const mSpread = v("vg_mortgage_spread_over_10y"), dti = v("vg_front_end_dti"), down = v("vg_down_payment_share"), pmi = v("vg_pmi_rate");
  const premium = v("vg_new_home_premium");
  const rehab = v("vg_rehab_cost_per_home"), acq = v("vg_vacant_acquisition_share_of_value"), rehabValue = v("vg_rehabbed_value_share");
  const returnRate = v("vg_vacant_return_rate_if_pencils"), rehabSigma = v("yield_dispersion");
  const predev = v("vg_predevelopment_share_of_direct");
  const out: ValueGapResult = {
    costFloor: new Float64Array(draws), marketValue: new Float64Array(draws), affordablePrice: new Float64Array(draws),
    valueCeiling: new Float64Array(draws), gap: new Float64Array(draws), rehabReturnsPerYear: new Float64Array(draws), rehabGap: new Float64Array(draws),
  };
  for (let d = 0; d < draws; d++) {
    const hard = c.hardCostPerHome * (c.hazardMultiplier?.[d] ?? 1);
    const rate = treasury10y + cSpread[d]!;
    const direct = hard * (1 + soft[d]!) + c.feesPerHome[d]!;
    const construction = 0.5 * direct * rate * (months[d]! / 12);
    // Land from its share of total cost; land and predevelopment carry interest through approval.
    const landCost = (direct * land[d]!) / (1 - land[d]!);
    const approvalCarry = (landCost + predev[d]! * direct) * rate * (approval[d]! / 12);
    const floor = (direct + construction + approvalCarry + landCost) * (1 + margin[d]!);
    const market = c.medianValue * premium[d]!;
    const afford = affordablePrice(c.medianHouseholdIncome, treasury10y + mSpread[d]!, dti[d]!, down[d]!, c.propertyTaxRate, c.homeownersInsurance[d]!, pmi[d]!);
    const ceiling = Math.min(market, afford);
    out.costFloor[d] = floor; out.marketValue[d] = market; out.affordablePrice[d] = afford; out.valueCeiling[d] = ceiling; out.gap[d] = floor - ceiling;
    // Rehab lens: buy a long-term vacant home and rehab it; it pays if a rehabbed home is worth more than that.
    const rehabCost = c.medianValue * acq[d]! + rehab[d]!;
    const rehabWorth = Math.min(c.medianValue * rehabValue[d]!, afford);
    out.rehabGap[d] = rehabCost - rehabWorth;
    // Share of vacant homes where rehab pays: log-normal spread of project values around the county typical.
    const z = rehabWorth > 0 && rehabCost > 0 ? Math.log(rehabWorth / rehabCost) / rehabSigma[d]! : -Infinity;
    out.rehabReturnsPerYear[d] = c.vacantOther * returnRate[d]! * (Number.isFinite(z) ? normalCdf(z) : 0);
  }
  return out;
}

export function bindingConstraint(r: ValueGapResult, c: ValueGapCounty, p: Draws): BindingConstraint {
  const med = (a: Float64Array) => { const s = Float64Array.from(a).sort(); return s[Math.floor(s.length / 2)]!; };
  if (med(r.gap) > 0) return "value gap";
  const weak = get(p, "vg_weak_demand_absorption")[0]!;
  if (c.absorption && med(c.absorption) < weak) return "demand";
  const restrictive = get(p, "vg_restrictive_zoning_share")[0]!;
  if (c.sfOnlyShare && med(c.sfOnlyShare) >= restrictive) return "zoning";
  return "none dominant";
}
