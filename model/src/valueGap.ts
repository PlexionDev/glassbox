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
 *         Rehab lens: the observed change in long-term vacant ("other vacant") homes between ACS
 *         vintages; where the stock shrank, the decline less the share lost to demolition (HUD CINCH)
 *         counts as homes returned to use; where it grew, homes left occupancy. The share where
 *         buying and rehabbing costs less than a rehabbed home is worth shows where rehab
 *         investment would pay.
 *         Binding constraint: seasonal / second-home market where at least vg_seasonal_market_share of
 *         homes are held for seasonal use; else value gap if the median gap is positive; else demand if local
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
  /** Long-term vacant homes in the earlier ACS vintage and the years between the two vintages' midpoints. */
  vacantOtherEarlier: number;
  yearsBetweenVintages: number;
  /** Share of homes built before 1940. */
  pre1940: number;
  /** Share of added supply the local market absorbs (demand layer), per draw. */
  absorption?: Float64Array;
  /** Share of single-family lots zoned for one home only, per draw. */
  sfOnlyShare?: Float64Array;
  /** Share of homes vacant for seasonal, recreational or occasional use (ACS B25004 ÷ B25001). */
  seasonalShare?: number;
}

export interface ValueGapResult {
  costFloor: Float64Array;
  /** The structure part of the cost floor (builder's price excluding the lot, hazards applied), per draw. Internal: read by
   * the manufactured-housing lever (E-087) and not written to any output. */
  structure: Float64Array;
  marketValue: Float64Array;
  /** Price affordable to a typical new-home buyer (between the 60th and 80th income percentiles). */
  affordablePrice: Float64Array;
  /** Price affordable at the county's median household income — the affordability lens, reported separately. */
  affordableAtMedian: Float64Array;
  valueCeiling: Float64Array;
  gap: Float64Array;
  /** Observed change in long-term vacant homes per year between ACS vintages (negative = the stock shrank). */
  vacantChangePerYear: number;
  /** Long-term vacant homes returned to use per year, net of homes newly going vacant and of losses, per draw (can be negative). */
  netVacantReturnsPerYear: Float64Array;
  /** Share of long-term vacant homes where buying and rehabbing costs less than a rehabbed home is worth, per draw. */
  rehabPaysShare: Float64Array;
  rehabGap: Float64Array;
}

export type BindingConstraint = "seasonal / second-home market" | "value gap" | "demand" | "zoning" | "none dominant";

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
  const bpsShare = v("vg_bps_share_of_structure_price"), lotShare = v("vg_lot_share_of_price");
  const cSpread = v("construction_rate_spread"), approval = v("vg_approval_months_sf");
  const mSpread = v("vg_mortgage_spread_over_10y"), dti = v("vg_front_end_dti"), down = v("vg_down_payment_share"), pmi = v("vg_pmi_rate");
  const premium = v("vg_new_home_premium"), buyerPos = v("vg_buyer_income_position");
  const rehab = v("vg_rehab_cost_per_home"), acq = v("vg_vacant_acquisition_share_of_value"), rehabValue = v("vg_rehabbed_value_share");
  const lossShare = v("vg_loss_share_of_vacant_exits"), rehabSigma = v("yield_dispersion");
  const change = c.yearsBetweenVintages > 0 ? (c.vacantOther - c.vacantOtherEarlier) / c.yearsBetweenVintages : 0;
  const predev = v("vg_predevelopment_share_of_direct");
  // Calibration multiplier on the lot (D-061): the least-measured part of the floor.
  const landProfit = v("vg_land_profit_multiplier");
  const out: ValueGapResult = {
    costFloor: new Float64Array(draws), structure: new Float64Array(draws), marketValue: new Float64Array(draws), affordablePrice: new Float64Array(draws), affordableAtMedian: new Float64Array(draws),
    valueCeiling: new Float64Array(draws), gap: new Float64Array(draws), rehabGap: new Float64Array(draws),
    vacantChangePerYear: 0, netVacantReturnsPerYear: new Float64Array(draws), rehabPaysShare: new Float64Array(draws),
  };
  for (let d = 0; d < draws; d++) {
    // Census permit valuation is about 88% of a builder's price excluding the lot, and that price already
    // covers soft costs, construction financing, overhead and profit (Census 2015 SOC; D-061) — so it is
    // grossed up, not stacked with separate soft-cost and profit lines.
    const structure = (c.hardCostPerHome * (c.hazardMultiplier?.[d] ?? 1)) / bpsShare[d]!;
    const rate = treasury10y + cSpread[d]!;
    const direct = structure + c.feesPerHome[d]!;
    // The lot, from its share of the full price; lot and predevelopment carry interest through approval.
    const landCost = ((direct * lotShare[d]!) / (1 - lotShare[d]!)) * landProfit[d]!;
    const approvalCarry = (landCost + predev[d]! * direct) * rate * (approval[d]! / 12);
    const floor = direct + approvalCarry + landCost;
    // What new homes sell for here (ACS: homes built 2020+), else the county median × the national new-home premium.
    const market = c.newHomeValue > 0 ? c.newHomeValue : c.medianValue * premium[d]!;
    const mortgage = treasury10y + mSpread[d]! / 100; // spread is in percentage points
    const buyerIncome = c.incomeP60 > 0 && c.incomeP80 > 0 ? c.incomeP60 + buyerPos[d]! * (c.incomeP80 - c.incomeP60) : c.medianHouseholdIncome;
    const afford = affordablePrice(buyerIncome, mortgage, dti[d]!, down[d]!, c.propertyTaxRate, c.homeownersInsurance[d]!, pmi[d]!);
    // Where new homes sell, their observed value already reflects what buyers (with income and equity) pay;
    // where none sold recently, the national premium is capped by what a typical new-home buyer can afford.
    const ceiling = c.newHomeValue > 0 ? market : Math.min(market, afford);
    out.costFloor[d] = floor; out.structure[d] = structure; out.marketValue[d] = market; out.affordablePrice[d] = afford; out.valueCeiling[d] = ceiling; out.gap[d] = floor - ceiling;
    out.affordableAtMedian[d] = affordablePrice(c.medianHouseholdIncome, mortgage, dti[d]!, down[d]!, c.propertyTaxRate, c.homeownersInsurance[d]!, pmi[d]!);
    // Rehab lens: buy a long-term vacant home and rehab it; it pays if a rehabbed home is worth more than that.
    const rehabCost = c.medianValue * acq[d]! + rehab[d]!;
    const rehabWorth = Math.min(c.medianValue * rehabValue[d]!, out.affordableAtMedian[d]!);
    out.rehabGap[d] = rehabCost - rehabWorth;
    // Share of vacant homes where rehab pays (log-normal spread of values around the county typical): descriptive,
    // it shows where rehab investment would pay. Flows use HUD CINCH observed rates.
    const z = rehabWorth > 0 && rehabCost > 0 ? Math.log(rehabWorth / rehabCost) / rehabSigma[d]! : -Infinity;
    out.rehabPaysShare[d] = Number.isFinite(z) ? normalCdf(z) : 0;
    // Observed: a shrinking long-term vacant stock returned homes to use (less the share lost); a growing one took them out.
    out.netVacantReturnsPerYear[d] = change < 0 ? -change * (1 - lossShare[d]!) : -change;
  }
  out.vacantChangePerYear = change;
  return out;
}

export function bindingConstraint(r: ValueGapResult, c: ValueGapCounty, p: Draws): BindingConstraint {
  const med = (a: Float64Array) => { const s = Float64Array.from(a).sort(); return s[Math.floor(s.length / 2)]!; };
  // Resort and second-home counties: building answers to outside buyers, not local incomes (D-061).
  if ((c.seasonalShare ?? 0) >= get(p, "vg_seasonal_market_share")[0]!) return "seasonal / second-home market";
  if (med(r.gap) > 0) return "value gap";
  const weak = get(p, "vg_weak_demand_absorption")[0]!;
  if (c.absorption && med(c.absorption) < weak) return "demand";
  const restrictive = get(p, "vg_restrictive_zoning_share")[0]!;
  if (c.sfOnlyShare && med(c.sfOnlyShare) >= restrictive) return "zoning";
  return "none dominant";
}
