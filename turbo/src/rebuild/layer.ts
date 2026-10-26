/**
 * Builder economics rebuild, NEXT VERSION (docs/BUILDER-ECONOMICS-REBUILD.md Parts 1 and 2; docs/BUILDER-ECONOMICS-R1.md
 * §1 fixes 1-6 and §2). A separate module: production, freeze-3 and turbo/src/options.ts do not read it.
 *
 * What:   For one county, one lot cell, one builder type and one draw, each 2-4 unit (and comparison) option's monthly
 *         cash flows, unlevered IRR, hurdle and margin (basis.ts), with:
 *           fix 1  one basis for sales, rentals and owner-occupants; no interest lines; financing only as gates;
 *           fix 2  correlated draws (market.ts, applied by the caller before evaluate());
 *           fix 3  new-unit rents and prices: medianRent x rentPremium, medianValue x valuePremium (revenue.ts);
 *           fix 4  land by case: vacant lots priced as single-family land plus sigma_L of the multi-unit residual
 *                  surplus; occupied lots at improved value plus excess land; existing owners at opportunity cost;
 *           fix 5  owner-occupant 2-4 path with residential (FHA) gates, for-sale small building or condominium, a
 *                  separate triplex with the 3-unit code steps, and a townhouse path under the residential code;
 *           fix 6  builder-type mix by place and size (mix.ts).
 *         R3: six builder types with their own land, cost, hurdle, horizon and financing (TYPES below).
 * Lines:  financing line: 1-4 units residential, 5+ commercial (12 U.S.C. 4502; register single_family_vs_multifamily_
 *         definition); code line: 3+ unit non-townhouse buildings under the building code (PA Act 45 §103 as recorded
 *         in pa_residential_code_scope; elsewhere the same scope, labelled judgment).
 */

import { normalCdf } from "../../../model/index.ts";
import { hurdle, irr, margin, holdFlows, saleFlows, residualLand, schedule, BASIS, type DevCost } from "./basis.ts";
import type { Cell } from "../options.ts";

export const BUILDER_TYPES = ["owner_occupant", "existing_landowner", "self_performing", "patient_holder", "professional_developer", "nonprofit"] as const;
export type BuilderType = (typeof BUILDER_TYPES)[number];

export const R_OPTIONS = ["sf_sale", "duplex_rent", "triplex_rent", "fourplex_rent", "duplex_sale", "triplex_sale", "fourplex_sale", "townhouse_sale", "u5_19_rent"] as const;
export type ROption = (typeof R_OPTIONS)[number];

/** Units and BPS size class of each option. Townhouses are 1-unit attached in BPS, so they never count as 2-4. */
export const UNITS: Record<ROption, number> = { sf_sale: 1, duplex_rent: 2, triplex_rent: 3, fourplex_rent: 4, duplex_sale: 2, triplex_sale: 3, fourplex_sale: 4, townhouse_sale: 3, u5_19_rent: 12 };
export const BPS_CLASS: Record<ROption, "1" | "2" | "3-4" | "5+"> = { sf_sale: "1", duplex_rent: "2", triplex_rent: "3-4", fourplex_rent: "3-4", duplex_sale: "2", triplex_sale: "3-4", fourplex_sale: "3-4", townhouse_sale: "1", u5_19_rent: "5+" };
export const IS_2_4 = (o: ROption) => BPS_CLASS[o] === "2" || BPS_CLASS[o] === "3-4";
const SALE = (o: ROption) => o.endsWith("_sale");

/** Which options each type pursues (R1 §2.1). Owner-occupants live in one unit of a 2-4 building: never 1 or 5+. */
export const TYPE_OPTIONS: Record<BuilderType, readonly ROption[]> = {
  owner_occupant: ["duplex_rent", "triplex_rent", "fourplex_rent"],
  existing_landowner: ["sf_sale", "duplex_rent", "triplex_rent", "fourplex_rent", "duplex_sale", "triplex_sale", "fourplex_sale", "townhouse_sale"],
  self_performing: ["sf_sale", "duplex_rent", "triplex_rent", "fourplex_rent", "duplex_sale", "triplex_sale", "fourplex_sale", "townhouse_sale"],
  patient_holder: ["duplex_rent", "triplex_rent", "fourplex_rent"],
  professional_developer: ["sf_sale", "duplex_rent", "triplex_rent", "fourplex_rent", "duplex_sale", "triplex_sale", "fourplex_sale", "townhouse_sale", "u5_19_rent"],
  nonprofit: ["duplex_rent", "triplex_rent", "fourplex_rent", "u5_19_rent"],
};

/** County inputs of the rebuilt layer (all in one dollar year: `dollarYear`). */
export interface RCounty {
  geoid: string; state: string; dollarYear: number;
  medianValue: number; medianRent: number; ptaxRate: number;
  hardPerUnit: { u1: number; u2: number; u34: number; u5p: number };
  landPerSqft: number; roomLotSqft: number; feePerUnit: number; incomeMedian: number; incomeP80: number;
  /** fix 3: new-unit rent multipliers on medianRent, by size: the county's B25111 new-construction premium, for 2 and
   *  3-4 units times the state PUMS product adjustment (revenue.ts). */
  rentPremium: { u2: number; u34: number; u5p: number };
  /** fix 3: value multipliers on medianValue: a new single-family home (B25107 age zero) and a new attached unit (the
   *  same, times the PUMS ratio of new attached to all new owner units), the per-unit price of a townhouse. Condominium
   *  units are priced in revenueOf(). */
  valuePremium: { sf: number; attached: number };
  /** Residential loan limits by units in this year (FHA where in the register, else the conforming limit, labelled). */
  loanLimit: { u2: number; u3: number; u4: number } | null;
  /** FHA minimum cash investment share in force at the origin (register: 3.5% from 2008-07-30, 3% before). */
  fhaDownShare: number;
  /** D-311 aging: slope b (per year of age, at most 0) of log median gross rent on band age across the three newest
   *  year-built bands of the state's own B25111 row; a held unit's rent at age a is max(rentFloor, rent0 x exp(b a)). */
  ageGradient: number;
  /** D-311 aging floor: the all-stock rent of the product as a multiple of medianRent (the PUMS product adjustment for
   *  2 and 3-4 units, 1 for 5+): the premium ages away, the product's all-stock level stays. */
  rentFloor: { u2: number; u34: number; u5p: number };
  /** Economic Census general-contractor overhead and profit share of value of residential building work. */
  gcShare: number;
  /** Code line: smallest non-townhouse building under the building code (3 in PA; 3 elsewhere, judgment). */
  buildingCodeFrom: number;
}

/** One draw of every term the layer reads. Shared T1 terms keep their T1 names. */
export interface RDraw {
  treasury: number; treasury0: number; k: number;
  softCostShare: number; opexShare: number; ptaxReference: number; parkingPerUnit: number; parkingCostPerSpace: number;
  approvalMonths: number; months: { sf: number; u2_4: number; u5_19: number; sale: number };
  premium: { sf_sale: number; u2_4: number; u5_19: number };
  demolition: number; oldHomePriceRatio: number; smallLotSqft: number; hardVsValuation: number;
  ownerMortgageSpread: number; ownerPaymentToIncome: number; constructionSpread: number;
  /** fix 2/3: multiplicative draws on the rent and value premiums (lognormal by their posterior spread, loaded on z). */
  rentDraw: number; valueDraw: number;
  sigmaL: number; sellingCost: number; holdYears: number; pOwnerOccupant: number; rentalCredit: number;
  /** D-311: nominal rent growth inside the IRR, rb_rent_growth, fixed at 0 for every type (yield-basis hurdles). */
  rentGrowth: number;
  selfPerformFactor: number; pPatient: number; patientHoldYears: number; pNonprofit: number; nonprofitDscr: number;
  lihtcPvShare: number; creditPrice: number; commercialLtv: number; commercialDscr: number;
  ibcStep: number; sprinklerPerUnit: number; accessibility4p: number;
}

export interface RResult {
  option: ROption; type: BuilderType; basis: typeof BASIS; feasible: boolean; why?: string;
  units: number; financingLine: "residential" | "commercial"; codeLine: "residential_code" | "building_code";
  lines: Record<string, number>; flows: number[]; R: number | null; H: number; m: number | null;
}

const payment = (loan: number, annualRate: number, years = 30) => {
  const r = annualRate / 12, n = years * 12;
  return r > 0 ? (loan * r) / (1 - Math.pow(1 + r, -n)) : loan / n;
};

/** Code line (R1 §2.2): non-townhouse buildings of `buildingCodeFrom` or more units are under the building code. */
export const codeLineOf = (o: ROption, c: Pick<RCounty, "buildingCodeFrom">) =>
  (o !== "townhouse_sale" && UNITS[o] >= c.buildingCodeFrom ? "building_code" : "residential_code") as RResult["codeLine"];
/** Financing line (R1 §2.2): 1-4 units residential, 5+ commercial. */
export const financingLineOf = (o: ROption) => (UNITS[o] <= 4 ? "residential" : "commercial") as RResult["financingLine"];

/** Hard cost per unit and the code steps (R1 §2.2): a step only where the cost is not taken from same-size valuation. */
export function hardCost(o: ROption, c: RCounty, d: RDraw): { perUnit: number; codeStep: number } {
  const hv = d.hardVsValuation, h = c.hardPerUnit;
  switch (o) {
    case "sf_sale": case "townhouse_sale": return { perUnit: h.u1 * hv, codeStep: 0 };
    case "duplex_rent": case "duplex_sale": return { perUnit: h.u2 * hv, codeStep: 0 };
    case "triplex_rent": case "triplex_sale": { // derived from the duplex valuation, so the 3-unit code steps are added
      const base = h.u2 * hv;
      const step = codeLineOf(o, c) === "building_code" ? base * d.ibcStep + d.sprinklerPerUnit : 0;
      return { perUnit: base + step, codeStep: step };
    }
    case "fourplex_rent": case "fourplex_sale": return { perUnit: h.u34 * hv, codeStep: 0 }; // BPS 3-4 valuation already reflects its code
    case "u5_19_rent": return { perUnit: h.u5p * hv, codeStep: 0 };
  }
}

/** fix 4: market price of the lot for this option. Vacant: single-family land + sigma_L x surplus. Occupied: the
 *  improved value (county median, x oldHomePriceRatio before 1950, as T1) plus the excess lot area at the land price. */
export function lotMarketPrice(cell: Cell, c: RCounty, d: RDraw, surplus: number): number {
  const sqft = cell.lot === "small" ? d.smallLotSqft : c.roomLotSqft;
  if (cell.existing === "vacant") return c.landPerSqft * sqft + d.sigmaL * Math.max(0, surplus);
  const improved = c.medianValue * (cell.existing === "occupied_pre1950" ? d.oldHomePriceRatio : 1);
  return improved + Math.max(0, sqft - d.smallLotSqft) * c.landPerSqft;
}

/** Hurdle premium of a type for an option (R1 §2.1). */
export function premiumOf(t: BuilderType, o: ROption, d: RDraw): number {
  if (t === "owner_occupant") return d.pOwnerOccupant;
  if (t === "nonprofit") return d.pNonprofit;
  if (t === "patient_holder" && IS_2_4(o)) return d.pPatient;
  if (o === "sf_sale" || o === "townhouse_sale") return d.premium.sf_sale;
  if (o === "u5_19_rent") return d.premium.u5_19;
  return d.premium.u2_4; // 2-4 rentals and 2-4 buildings for sale (thinner exit than a single-family home)
}

const months = (o: ROption, d: RDraw) => (o === "sf_sale" || o === "townhouse_sale" ? d.months.sf : o === "u5_19_rent" ? d.months.u5_19 : d.months.u2_4);

/** Revenue: rent per unit a month (rentals) or the sale price (sales), new-unit basis (fix 3). */
export function revenueOf(o: ROption, c: RCounty, d: RDraw): number {
  const u = UNITS[o];
  if (o === "sf_sale") return c.medianValue * c.valuePremium.sf * d.valueDraw;
  if (o === "townhouse_sale") return u * c.medianValue * c.valuePremium.attached * d.valueDraw;
  // Condominium units of a 2-4 unit building: the new single-family value scaled by the product's valuation per home
  // over the single-family one (judgment: new units sell at the county's value-to-construction-value ratio of new
  // single-family homes; this matches the price to the smaller product, P1 fix 9). The triplex uses the duplex valuation.
  if (SALE(o)) {
    const perUnit = u === 2 || u === 3 ? c.hardPerUnit.u2 : c.hardPerUnit.u34;
    return u * c.medianValue * c.valuePremium.sf * (perUnit / c.hardPerUnit.u1) * d.valueDraw;
  }
  if (o === "u5_19_rent") return c.medianRent * c.rentPremium.u5p * d.rentDraw;
  return c.medianRent * (u === 2 ? c.rentPremium.u2 : c.rentPremium.u34) * d.rentDraw;
}

export interface EvalContext { surplus: number }

/** The developer's residual-land surplus of the best legal 1-4 unit use over single-family use on a vacant cell. */
export function landSurplus(cell: Cell, c: RCounty, d: RDraw): number {
  if (cell.existing !== "vacant") return 0;
  const rlv = (o: ROption) => {
    const r = evaluate(o, cell, "professional_developer", c, d, { surplus: 0 }, { landOverride: 0 });
    return r.feasible ? residualLand(r.flows, r.H) : -Infinity;
  };
  const sf = rlv("sf_sale");
  const best = Math.max(...(["duplex_rent", "triplex_rent", "fourplex_rent", "duplex_sale", "triplex_sale", "fourplex_sale"] as ROption[]).map(rlv));
  return Number.isFinite(best) && Number.isFinite(sf) ? Math.max(0, best - sf) : 0;
}

/** Qualifying share of households for an owner-occupant purchase (lognormal income through the ACS median and 80th
 *  percentile, as T1's ownerAffordShare): income needed = PITI x 12 / payment-to-income − credited rent of the other units. */
export function qualifyingShare(pitiMonthly: number, otherRentsMonthly: number, c: Pick<RCounty, "incomeMedian" | "incomeP80">, d: Pick<RDraw, "ownerPaymentToIncome" | "rentalCredit">): number {
  const need = Math.max(1, (pitiMonthly * 12) / d.ownerPaymentToIncome - d.rentalCredit * otherRentsMonthly * 12);
  const mu = Math.log(c.incomeMedian), sd = (Math.log(c.incomeP80) - mu) / 0.8416;
  return 1 - normalCdf((Math.log(need) - mu) / sd);
}

export function evaluate(o: ROption, cell: Cell, t: BuilderType, c: RCounty, d: RDraw, ctx: EvalContext, opt: { landOverride?: number } = {}): RResult {
  const u = UNITS[o];
  const H = hurdle(premiumOf(t, o, d), d);
  const base = { option: o, type: t, basis: BASIS, units: u, financingLine: financingLineOf(o), codeLine: codeLineOf(o, c), H };
  const no = (why: string): RResult => ({ ...base, feasible: false, why, lines: {}, flows: [], R: null, m: null });
  if (!TYPE_OPTIONS[t].includes(o)) return no(`${t} does not pursue ${o} (R1 §2.1)`);
  if (o === "u5_19_rent" && cell.lot === "small") return no("no 5-19 unit building on a lot under 5,000 sq ft (T1 memo §3)");

  const hc = hardCost(o, c, d);
  const hard = hc.perUnit * u * (t === "self_performing" ? 1 - c.gcShare * d.selfPerformFactor : 1);
  const soft = d.softCostShare * hard, fees = c.feePerUnit * u;
  const parking = o === "sf_sale" || o === "townhouse_sale" ? 0 : u * d.parkingPerUnit * d.parkingCostPerSpace;
  const occupied = cell.existing !== "vacant";
  const market = lotMarketPrice(cell, c, d, ctx.surplus);
  // fix 4 (iii): an existing owner buys nothing; the cost is the market value given up, net of selling costs.
  const land = opt.landOverride ?? (t === "existing_landowner" ? market * (1 - d.sellingCost) : market);
  const demolition = occupied ? d.demolition : 0;
  let spend = hard + soft + fees + parking;
  const lines: Record<string, number> = { hard_cost: hard, code_step: hc.codeStep * u, soft_cost: soft, fees, parking, demolition,
    [t === "existing_landowner" ? "land_opportunity_cost" : "land_purchase"]: land };
  if (t === "nonprofit") { // tax-credit equity on the eligible basis (no land): it does not have to earn a return
    const equity = d.lihtcPvShare * (hard + soft + parking) * d.creditPrice;
    spend -= equity;
    lines.lihtc_equity = equity;
  }
  const s = schedule(d.approvalMonths, months(o, d), d.months.sale);
  const cost: DevCost = { land, demolition, spend };
  const total = land + demolition + spend;
  lines.total_capital = total;
  let flows: number[];
  if (SALE(o)) {
    const revenue = revenueOf(o, c, d);
    lines.revenue_sale = revenue;
    flows = saleFlows(cost, s, revenue);
  } else {
    // nonprofit rents: the all-stock median gross rent (judgment proxy for restricted rents; AMI limits not in the repository)
    const rent = t === "nonprofit" ? c.medianRent : revenueOf(o, c, d);
    const gross = u * rent * 12;
    const taxExcess = Math.max(0, c.ptaxRate - d.ptaxReference) * (hard + soft + fees + parking + land);
    const noi = gross * (1 - d.opexShare) - taxExcess;
    lines.rent_per_unit_month = rent; lines.noi_year = noi;
    // D-311 aging: the new-unit premium ages along the state's year-built gradient down to the product's all-stock
    // rent (the nonprofit's restricted-rent proxy is already all-stock, so it does not age)
    const floor = c.medianRent * (u === 2 ? c.rentFloor.u2 : u <= 4 ? c.rentFloor.u34 : c.rentFloor.u5p);
    const b = Math.min(0, c.ageGradient);
    const noiAt = (age: number) => (t === "nonprofit" ? noi : u * Math.max(floor, rent * Math.exp(b * age)) * 12 * (1 - d.opexShare) - taxExcess);
    lines.rent_per_unit_month_at_10_years = t === "nonprofit" ? rent : Math.max(floor, rent * Math.exp(b * 10));
    const patient = t === "patient_holder";
    flows = holdFlows(cost, s, noiAt, patient ? d.patientHoldYears : d.holdYears, d.rentGrowth, H);
    // ---- financing gates (they never change R; fix 1 test b)
    if (t === "owner_occupant") {
      if (u > 4) return no("owner-occupants use residential mortgages, 1-4 units only (12 U.S.C. 1709)");
      const loan = (1 - c.fhaDownShare) * (hard + soft + fees + parking + land);
      const piti = payment(loan, d.treasury + d.ownerMortgageSpread) + (c.ptaxRate * (hard + soft + fees + parking + land)) / 12;
      lines.loan = loan; lines.piti_month = piti;
      if (c.loanLimit) {
        const lim = u === 2 ? c.loanLimit.u2 : u === 3 ? c.loanLimit.u3 : c.loanLimit.u4;
        lines.loan_limit = lim;
        if (loan > lim) return { ...no(`loan ${Math.round(loan)} above the county limit ${lim} for ${u} units (12 U.S.C. 1717(b)(2); register loan_limits)`), lines };
      }
      if (u >= 3 && piti > d.rentalCredit * u * rent) return { ...no("FHA 3-4 unit self-sufficiency: PITI above net self-sufficiency rental income (Handbook 4000.1; register fha_self_sufficiency_3_4)"), lines };
      lines.qualifying_share = qualifyingShare(piti, rent * (u - 1), c, d);
    }
    if (financingLineOf(o) === "commercial" && t !== "nonprofit") {
      const debt = payment(d.commercialLtv * total, d.treasury + d.constructionSpread) * 12;
      lines.commercial_debt_service = debt;
      if (noi < d.commercialDscr * debt) return { ...no(`5+ commercial loan: NOI below ${d.commercialDscr} x debt service at ${d.commercialLtv} loan-to-value (12 CFR 43.17; 12 CFR 34 App. A)`), lines };
    }
    if (t === "nonprofit") {
      const debt = payment(Math.max(0, spend + land + demolition), d.treasury + d.constructionSpread) * 12;
      lines.nonprofit_debt_service = debt;
      if (noi < d.nonprofitDscr * debt) return { ...no(`nonprofit break-even: NOI below ${d.nonprofitDscr} x debt service`), lines };
    }
  }
  const R = irr(flows);
  return { ...base, feasible: true, lines, flows, R, m: margin(R, H) };
}

/** Best margin of a type on a cell over its 2-4 unit options (BPS 2 or 3-4 size class). */
export function best2to4(cell: Cell, t: BuilderType, c: RCounty, d: RDraw, ctx: EvalContext): RResult | null {
  let best: RResult | null = null;
  for (const o of TYPE_OPTIONS[t]) {
    if (!IS_2_4(o)) continue;
    const r = evaluate(o, cell, t, c, d, ctx);
    if (r.m !== null && (best === null || best.m === null || r.m > best.m)) best = r;
  }
  return best;
}
