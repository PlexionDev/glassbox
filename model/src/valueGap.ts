/**
 * Value gap, binding constraint and rehab lens (D-061).
 *
 * What:   Per county and draw, for a new single-family home:
 *           cost floor   = hard cost (county permit valuation × local hazard multiplier)
 *                          + soft costs + fees + financing during construction
 *                          + carrying cost of land and predevelopment during approval
 *                          + land, grossed up from its share of total cost
 *                          + developer margin;
 *           value ceiling = what a new home sells for locally — the ACS median value of homes
 *                          built 2020 or later, which already reflects what buyers pay with income
 *                          and equity; where no recent homes exist, the county median × the national
 *                          new-home premium, capped by what a typical new-home buyer (60th–80th
 *                          household-income percentile) can pay at current mortgage rates.
 *           affordability lenses (reported, not in the gap): prices affordable at the new-home
 *                          buyer's income and at the median income — front-end debt-to-income,
 *                          down payment, local property tax and homeowners insurance;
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
  /** Median value of homes built 2020 or later (ACS B25107) — the local value of new homes; 0 if unavailable. */
  newHomeValue: number;
  medianHouseholdIncome: number;
  /** Household income at the 60th and 80th percentiles (ACS B19080 quintile limits): where new-home buyers sit. */
  incomeP60: number;
  incomeP80: number;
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
  /** Price affordable to a typical new-home buyer (between the 60th and 80th income percentiles). */
  affordablePrice: Float64Array;
  /** Price affordable at the county's median household income — the affordability lens, reported separately. */
  affordableAtMedian: Float64Array;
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
  const premium = v("vg_new_home_premium"), buyerPos = v("vg_buyer_income_position");
  const rehab = v("vg_rehab_cost_per_home"), acq = v("vg_vacant_acquisition_share_of_value"), rehabValue = v("vg_rehabbed_value_share");
  const returnRate = v("vg_vacant_return_rate_if_pencils"), rehabSigma = v("yield_dispersion");
  const predev = v("vg_predevelopment_share_of_direct"), unrecoverable = v("vg_vacant_unrecoverable_share");
  // Calibrated to observed building (D-061): scales land and builder profit, the least-measured parts of cost.
  const landProfit = v("vg_land_profit_multiplier");
  const out: ValueGapResult = {
    costFloor: new Float64Array(draws), marketValue: new Float64Array(draws), affordablePrice: new Float64Array(draws), affordableAtMedian: new Float64Array(draws),
    valueCeiling: new Float64Array(draws), gap: new Float64Array(draws), rehabReturnsPerYear: new Float64Array(draws), rehabGap: new Float64Array(draws),
  };
  for (let d = 0; d < draws; d++) {
    const hard = c.hardCostPerHome * (c.hazardMultiplier?.[d] ?? 1);
    const rate = treasury10y + cSpread[d]!;
    const direct = hard * (1 + soft[d]!) + c.feesPerHome[d]!;
    const construction = 0.5 * direct * rate * (months[d]! / 12);
    // Land from its share of total cost; land and predevelopment carry interest through approval.
    const landCost = ((direct * land[d]!) / (1 - land[d]!)) * landProfit[d]!;
    const approvalCarry = (landCost + predev[d]! * direct) * rate * (approval[d]! / 12);
    const floor = (direct + construction + approvalCarry + landCost) * (1 + margin[d]! * landProfit[d]!);
    // What new homes sell for here (ACS: homes built 2020+), else the county median × the national new-home premium.
    const market = c.newHomeValue > 0 ? c.newHomeValue : c.medianValue * premium[d]!;
    const mortgage = treasury10y + mSpread[d]! / 100; // spread is in percentage points
    const buyerIncome = c.incomeP60 > 0 && c.incomeP80 > 0 ? c.incomeP60 + buyerPos[d]! * (c.incomeP80 - c.incomeP60) : c.medianHouseholdIncome;
    const afford = affordablePrice(buyerIncome, mortgage, dti[d]!, down[d]!, c.propertyTaxRate, c.homeownersInsurance[d]!, pmi[d]!);
    // Where new homes sell, their observed value already reflects what buyers (with income and equity) pay;
    // where none sold recently, the national premium is capped by what a typical new-home buyer can afford.
    const ceiling = c.newHomeValue > 0 ? market : Math.min(market, afford);
    out.costFloor[d] = floor; out.marketValue[d] = market; out.affordablePrice[d] = afford; out.valueCeiling[d] = ceiling; out.gap[d] = floor - ceiling;
    out.affordableAtMedian[d] = affordablePrice(c.medianHouseholdIncome, mortgage, dti[d]!, down[d]!, c.propertyTaxRate, c.homeownersInsurance[d]!, pmi[d]!);
    // Rehab lens: buy a long-term vacant home and rehab it; it pays if a rehabbed home is worth more than that.
    const rehabCost = c.medianValue * acq[d]! + rehab[d]!;
    const rehabWorth = Math.min(c.medianValue * rehabValue[d]!, out.affordableAtMedian[d]!);
    out.rehabGap[d] = rehabCost - rehabWorth;
    // Share of vacant homes where rehab pays: log-normal spread of project values around the county typical.
    const z = rehabWorth > 0 && rehabCost > 0 ? Math.log(rehabWorth / rehabCost) / rehabSigma[d]! : -Infinity;
    out.rehabReturnsPerYear[d] = c.vacantOther * (1 - unrecoverable[d]!) * returnRate[d]! * (Number.isFinite(z) ? normalCdf(z) : 0);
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
