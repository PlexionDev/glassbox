/**
 * Turbocharger T1 (D-240): option economics per option, lot type and county. Computes economics only; adopts nothing and
 * is not read by production (docs/TURBO-T0-DESIGN.md, signed off 2026-10-20; docs/TURBO-BUILD.md §3).
 *
 * What:   For one county, one lot cell and one draw of the inputs, each option's components (revenue, hard cost, code step,
 *         land or acquisition, demolition, fees, parking, soft cost, construction financing, approval carrying cost),
 *         its annualised return on total cost R, its hurdle H and its margin m = ln(R / H) (memo §0). Rentals use the
 *         model's own pro forma (model/src/proforma.ts), so their yield on cost is the current pencil test's; for-sale
 *         options earn (value − cost) ÷ cost per year over approval, construction and sale months.
 * Rules:  memo §4: H = T0 + k (T − T0) + p_j; approval and financing are costs, exit difficulty is inside p_j.
 *         memo §0: an option whose R is zero or below has no margin (m = null): no builder pursues it.
 *         memo §5: zoning categories and relief odds are T2's; T1 prices every physically feasible option (memo §3).
 */

import { normalCdf, proForma, type Prototype } from "../../model/index.ts";

export const OPTIONS = ["do_nothing", "rehab", "new_sf", "new_sf_owner", "new_sf_rent", "adu", "lot_split", "duplex", "fourplex", "units_5_19", "units_20p"] as const;
export type OptionId = (typeof OPTIONS)[number];

/** Paul (2026-10-20): three builder types. For-sale builders face a profit hurdle; owner-commissioned homes face no
 *  investor hurdle (household demand and ability to pay decide); rental investors face a return hurdle. The split of
 *  single-family starts among them comes from Census's Survey of Construction (validation/turbo/builder_split.json). */
export type Builder = "for_sale_builder" | "owner_commissioned" | "rental_investor" | "none";
export const BUILDER_OF: Record<OptionId, Builder> = {
  do_nothing: "none", rehab: "for_sale_builder", new_sf: "for_sale_builder", lot_split: "for_sale_builder", new_sf_owner: "owner_commissioned",
  new_sf_rent: "rental_investor", adu: "rental_investor", duplex: "rental_investor", fourplex: "rental_investor", units_5_19: "rental_investor", units_20p: "rental_investor",
};
export type LotBand = "small" | "room";            // under 5,000 sq ft, or 5,000+ with room (lot-room model, D-046)
export type Existing = "vacant" | "occupied_pre1950" | "occupied_later";
export interface Cell { lot: LotBand; existing: Existing }
export const CELLS: Cell[] = (["small", "room"] as const).flatMap((lot) =>
  (["vacant", "occupied_pre1950", "occupied_later"] as const).map((existing) => ({ lot, existing })));

/** County inputs, all traceable to a table or a parameter (cli/turbo-t1.ts records the source of each). */
export interface CountyInputs {
  geoid: string;
  medianValue: number;          // ACS median home value
  newHomeValue: number | null;  // ACS median value, built 2020 or later (null where not published)
  medianRent: number;           // ACS median gross rent, monthly
  ptaxRate: number;             // ACS median real estate taxes ÷ median value
  hardPerUnit: { u1: number; u2: number; u34: number; u5p: number };  // BPS valuation per unit by structure type
  hardPerSqft1: number;         // BPS 1-unit valuation per unit ÷ typical interior square feet (FHFA)
  landPerSqft: number;          // FHFA land value per acre ÷ 43,560
  roomLotSqft: number;          // FHFA typical lot size (at least 5,000)
  feePerUnit: number;           // pooled county fee level (E-101) at this draw
  incomeMedian: number;         // ACS median household income
  incomeP80: number;            // ACS household income, 80th percentile
}

/** One draw of every parameter the options read (production parameters and the T1 judgment ranges). */
export interface DrawInputs {
  treasury: number; treasury0: number; k: number;
  constructionSpread: number; softCostShare: number; opexShare: number; ptaxReference: number;
  parkingPerUnit: number; parkingCostPerSpace: number;
  aduRentRatio: number; aduSqft: number; aduMonths: number; approvalMonths: number;
  premium: Record<"sf_sale" | "sf_rent" | "adu" | "u2_4" | "u5_19" | "u20p" | "rehab", number>;
  months: Record<"sf" | "u2_4" | "u5_19" | "u20p" | "rehab" | "sale", number>;
  rentRatio2_4: number; rentRatio5p: number; newSfValueRatio: number; splitValueRatio: number;
  demolition: number; oldHomePriceRatio: number; lots5_19: number; lots20p: number; assemblyPremium: number;
  elevatorPerUnit: number; rehabCost: number; rehabUplift: number; smallLotSqft: number;
  /** Hard cost ÷ BPS permit valuation (Census: valuations may differ from true cost; direction unverified; pending P2). */
  hardVsValuation: number;
  /** Owner-commissioned homes: mortgage rate over the Treasury, down payment share, payment-to-income limit. */
  ownerMortgageSpread: number; ownerDownShare: number; ownerPaymentToIncome: number;
  /** Single-family built for rent: rent relative to the county median gross rent. */
  rentRatioSf: number;
  /** Contractor overhead and profit on an owner-commissioned home, share of hard plus soft cost (Paul, 2026-10-20). */
  contractorOpShare: number;
}

export interface OptionResult {
  option: OptionId;
  builder: Builder;
  feasible: boolean;
  why?: string;
  units: number;
  components: Record<string, number>;
  R: number | null;
  H: number;
  m: number | null;
}

const PREMIUM_OF: Record<OptionId, keyof DrawInputs["premium"]> = {
  do_nothing: "sf_sale", rehab: "rehab", new_sf: "sf_sale", new_sf_owner: "sf_sale", new_sf_rent: "sf_rent", adu: "adu", lot_split: "sf_sale", duplex: "u2_4", fourplex: "u2_4",
  units_5_19: "u5_19", units_20p: "u20p",
};

/** memo §4: H_j = T0 + k (T − T0) + p_j. Owner-commissioned homes have no investor hurdle (0). */
export function hurdle(o: OptionId, d: DrawInputs): number {
  if (BUILDER_OF[o] === "owner_commissioned") return 0;
  return d.treasury0 + d.k * (d.treasury - d.treasury0) + d.premium[PREMIUM_OF[o]];
}

/** Share of the county's households who can carry an owner-commissioned home of this cost: income ≥ annual payment
 *  (30-year mortgage at T + spread on cost × (1 − down), plus property tax on value) ÷ the payment-to-income limit; income
 *  log-normal through the ACS median and 80th percentile. */
export function ownerAffordShare(totalCost: number, value: number, c: CountyInputs, d: DrawInputs): { share: number; requiredIncome: number; annualPayment: number } {
  const rate = (d.treasury + d.ownerMortgageSpread) / 12, n = 360, loan = totalCost * (1 - d.ownerDownShare);
  const monthly = rate > 0 ? (loan * rate) / (1 - Math.pow(1 + rate, -n)) : loan / n;
  const annualPayment = monthly * 12 + c.ptaxRate * value;
  const requiredIncome = annualPayment / d.ownerPaymentToIncome;
  if (!(c.incomeMedian > 0 && c.incomeP80 > c.incomeMedian)) throw new Error(`${c.geoid}: owner affordability needs ACS median income and an 80th percentile above it`);
  const mu = Math.log(c.incomeMedian), sd = (Math.log(c.incomeP80) - mu) / 0.8416;
  const share = 1 - normalCdf((Math.log(requiredIncome) - mu) / sd);
  return { share, requiredIncome, annualPayment };
}

/** memo §0: m = ln(R / H) for R > 0; null otherwise (the option's share is zero). */
export function margin(R: number | null, H: number): number | null {
  return R !== null && R > 0 && H > 0 ? Math.log(R / H) : null;
}

/** memo §3, physical feasibility only (zoning is T2's). */
export function feasible(o: OptionId, cell: Cell): { ok: boolean; why?: string } {
  if (o === "rehab" && cell.existing === "vacant") return { ok: false, why: "nothing to rehab on a vacant lot" };
  if ((o === "adu" || o === "lot_split") && cell.lot === "small") return { ok: false, why: "no room on a lot under 5,000 sq ft (lot-room model)" };
  if (o === "adu" && cell.existing === "vacant") return { ok: false, why: "an ADU accompanies an existing home" };
  if (o === "lot_split" && cell.existing === "vacant") return { ok: false, why: "a split keeps the existing home on one half" };
  if (o === "units_5_19" && cell.lot === "small") return { ok: false, why: "memo §3: no 5-19 unit building on a lot under 5,000 sq ft (20+ only by assembly)" };
  return { ok: true };
}

/** Land or acquisition for one lot in this cell: vacant land at the FHFA price, or the existing home's price. An occupied
 *  lot's price does not depend on its size band (the county median value, discounted for pre-1950 homes). */
function lotPrice(c: CountyInputs, cell: Cell, d: DrawInputs): number {
  if (cell.existing === "vacant") return c.landPerSqft * (cell.lot === "small" ? d.smallLotSqft : c.roomLotSqft);
  return c.medianValue * (cell.existing === "occupied_pre1950" ? d.oldHomePriceRatio : 1);
}

function carry(amount: number, d: DrawInputs, months: number): number {
  return amount * (d.treasury + d.constructionSpread) * (months / 12);
}

const PROTO = (id: string, units: number, net: number, parking: number, needsLand: boolean): Prototype =>
  ({ id, unitsPerProject: units, netNewUnits: net, sqftPerUnit: 0, parkingSpaces: parking, needsLand, investor: "small_local" });

/** A rental option through the model's pro forma, with approval carrying cost and demolition in the land line. */
function rental(o: OptionId, units: number, hardPerUnit: number, rent: number, land: number, demolition: number, parkingSpaces: number, months: number,
                c: CountyInputs, d: DrawInputs, extra: Record<string, number> = {}): Omit<OptionResult, "option" | "builder" | "feasible" | "H" | "m"> {
  const approvalCarry = carry(land, d, d.approvalMonths); // carried during approval: the land only (demolition is spent after approval)
  // The pro forma capitalises any property-tax excess at its required return, so it is given this option's hurdle
  // (riskPremium = H − T): R is then the yield on cost the choice layer compares with H. yieldDispersion only feeds the
  // pro forma's pPencil, which T1 does not use.
  const pf = proForma(PROTO(o, units, units, parkingSpaces, true),
    { rentPerUnitMonthly: rent, hardCostPerSqft: 0, hardCostPerUnit: hardPerUnit, landCostPerProject: land + demolition + approvalCarry },
    { softCostShare: d.softCostShare, feesPerUnit: c.feePerUnit, costPerParkingSpace: d.parkingCostPerSpace, opexAndVacancyShare: d.opexShare,
      propertyTaxExcess: Math.max(0, c.ptaxRate - d.ptaxReference) },
    { treasury10y: d.treasury, riskPremium: hurdle(o, d) - d.treasury, constructionRate: d.treasury + d.constructionSpread, constructionMonths: months, yieldDispersion: 1 });
  return { units, R: pf.yieldOnCost,
    components: { revenue_noi_per_year: pf.noi, hard_cost: pf.hardCost, parking: pf.parkingCost, soft_cost: pf.softCost, fees: pf.fees,
      land_or_acquisition: land, demolition, approval_carrying: approvalCarry, construction_financing: pf.financing, total_cost: pf.totalCost, ...extra } };
}

/** A for-sale option: return on cost per year over approval, construction and sale. */
/** Convention (memo §0; confirmed by Paul 2026-10-20): R = profit after every cost, interest included, annualised from
 *  land purchase to sale. Land is bought at the start of approval, so the period is approval + construction + sale. */
function forSale(units: number, hardPerUnit: number, valuePerUnit: number, land: number, demolition: number, months: number, c: CountyInputs, d: DrawInputs,
                 extra: Record<string, number> = {}, fees = true): Omit<OptionResult, "option" | "builder" | "feasible" | "H" | "m"> {
  const hard = hardPerUnit * units;
  const soft = d.softCostShare * hard;
  const fee = fees ? c.feePerUnit * units : 0;
  const financing = 0.5 * (hard + soft + fee) * (d.treasury + d.constructionSpread) * (months / 12);
  const approvalCarry = carry(land, d, d.approvalMonths);
  const total = hard + soft + fee + land + demolition + approvalCarry + financing;
  const revenue = valuePerUnit * units;
  const years = (d.approvalMonths + months + d.months.sale) / 12;
  return { units, R: total > 0 ? (revenue - total) / total / years : null,
    components: { revenue_sale: revenue, hard_cost: hard, soft_cost: soft, fees: fee, land_or_acquisition: land, demolition, approval_carrying: approvalCarry,
      construction_financing: financing, total_cost: total, years_to_sale: years, ...extra } };
}

/** memo §6: each factor enters once. Cost lines (in R) and the premium's stated contents (in H) must not overlap. */
export const COST_FACTORS = ["hard_cost", "parking", "soft_cost", "fees", "land_or_acquisition", "demolition", "approval_carrying", "construction_financing", "contractor_overhead_profit"] as const;
export const PREMIUM_CONTENTS = ["market_risk", "construction_risk", "exit_liquidity", "builder_effort"] as const;

export function evaluate(o: OptionId, cell: Cell, c: CountyInputs, d: DrawInputs): OptionResult {
  const H = hurdle(o, d);
  const f = feasible(o, cell);
  if (!f.ok) return { option: o, builder: BUILDER_OF[o], feasible: false, why: f.why, units: 0, components: {}, R: null, H, m: null };
  const lot = lotPrice(c, cell, d);
  const occupied = cell.existing !== "vacant";
  const demo = occupied ? d.demolition : 0;
  const newValue = c.newHomeValue ?? c.medianValue * d.newSfValueRatio;
  const hv = d.hardVsValuation; // shown as its own component below
  const hc = { u1: c.hardPerUnit.u1 * hv, u2: c.hardPerUnit.u2 * hv, u34: c.hardPerUnit.u34 * hv, u5p: c.hardPerUnit.u5p * hv, sqft1: c.hardPerSqft1 * hv };
  let r: Omit<OptionResult, "option" | "builder" | "feasible" | "H" | "m">;
  switch (o) {
    case "do_nothing": // the outside option: margin 0 by definition (memo §0)
      return { option: o, builder: "none", feasible: true, units: 0, components: {}, R: H, H, m: 0 };
    case "rehab": {
      const cost = lot + d.rehabCost * (1 + d.softCostShare);
      const fin = 0.5 * d.rehabCost * (d.treasury + d.constructionSpread) * (d.months.rehab / 12);
      const years = (d.months.rehab + d.months.sale) / 12;
      const total = cost + fin;
      r = { units: 1, R: (lot * d.rehabUplift - total) / total / years,
        components: { revenue_sale: lot * d.rehabUplift, land_or_acquisition: lot, rehab_cost: d.rehabCost, soft_cost: d.rehabCost * d.softCostShare,
          construction_financing: fin, total_cost: total, years_to_sale: years } };
      break;
    }
    case "new_sf":
      r = forSale(1, hc.u1, newValue, lot, demo, d.months.sf, c, d);
      break;
    case "new_sf_owner": { // a household builds for itself: no investor hurdle; value over cost, and who can pay for it.
      // Its cost lines use the same construction terms as a builder (construction loan, soft cost); owner-occupant terms
      // enter the ability to pay (mortgage rate, down payment, payment limit). Insurance is not in the payment (T1 limit).
      const r0 = forSale(1, hc.u1, newValue, lot, demo, d.months.sf, c, d);
      // Paul (2026-10-20): the owner pays a contractor's overhead and profit, on the hard cost (soft costs such as design
      // are paid directly); the construction loan carries it too.
      const op = d.contractorOpShare * r0.components.hard_cost!;
      const opFinancing = 0.5 * op * (d.treasury + d.constructionSpread) * (d.months.sf / 12);
      const k = { ...r0.components, contractor_overhead_profit: op, construction_financing: r0.components.construction_financing! + opFinancing,
        total_cost: r0.components.total_cost! + op + opFinancing }, total = k.total_cost;
      const a = ownerAffordShare(total, newValue, c, d);
      const comps = { ...k, owner_annual_payment: a.annualPayment, owner_required_income: a.requiredIncome, owner_afford_share: a.share };
      delete (comps as Record<string, number>).years_to_sale;
      // R for an owner is value over cost minus 1 (not a return per year); m = ln(value / cost) against no hurdle.
      return { option: o, builder: "owner_commissioned", feasible: true, units: 1, components: { ...comps, hard_cost_vs_permit_valuation: hv }, R: newValue / total - 1, H: 0,
        m: newValue > 0 && total > 0 ? Math.log(newValue / total) : null };
    }
    case "new_sf_rent":
      r = rental(o, 1, hc.u1, c.medianRent * d.rentRatioSf, lot, demo, 0, d.months.sf, c, d);
      break;
    case "lot_split": // the existing home stays on one half; the new half is sold: land is the price of half the lot's land
      r = forSale(1, hc.u1, newValue * d.splitValueRatio, 0.5 * c.landPerSqft * c.roomLotSqft, 0, d.months.sf, c, d);
      break;
    case "adu": // the owner's lot, no land; rents at the ADU ratio (the existing model's ADU terms)
      r = rental(o, 1, hc.sqft1 * d.aduSqft, c.medianRent * d.aduRentRatio, 0, 0, 0, d.aduMonths, c, d);
      break;
    case "duplex":
      r = rental(o, 2, hc.u2, c.medianRent * d.rentRatio2_4, lot, demo, 2 * d.parkingPerUnit, d.months.u2_4, c, d);
      break;
    case "fourplex":
      r = rental(o, 4, hc.u34, c.medianRent * d.rentRatio2_4, lot, demo, 4 * d.parkingPerUnit, d.months.u2_4, c, d);
      break;
    case "units_5_19": {
      const lots = Math.round(d.lots5_19); // whole lots
      r = rental(o, 12, hc.u5p, c.medianRent * d.rentRatio5p, lot * lots * d.assemblyPremium, demo * lots, 12 * d.parkingPerUnit, d.months.u5_19, c, d,
        { lots_assembled: lots });
      break;
    }
    case "units_20p": {
      const lots = Math.round(d.lots20p);
      r = rental(o, 30, hc.u5p + d.elevatorPerUnit, c.medianRent * d.rentRatio5p, lot * lots * d.assemblyPremium, demo * lots, 30 * d.parkingPerUnit, d.months.u20p, c, d,
        { lots_assembled: lots, code_step_elevator_per_unit: d.elevatorPerUnit });
      break;
    }
  }
  if (o !== "rehab") r.components.hard_cost_vs_permit_valuation = hv;
  return { option: o, builder: BUILDER_OF[o], feasible: true, ...r, H, m: margin(r.R, H) };
}

/** Option pools by builder type (memo §0). T1's best-option tallies (cli/turbo-t1.ts) rank margins within a pool only.
 *  As built, T2's nested choice (choice.ts NESTS: for-sale, rental and ADU options share the 1-4 nest) and T4's winner
 *  (gap.ts winner over NOT_FORBIDDEN) rank margins across builder types, although for-sale R (profit on cost per year)
 *  and rental R (yield on cost) are different measures (docs/P1-TRACE-AUDIT.md item 2). P1 fix 2a (D-245) corrects this
 *  comment only; changing the nests is P1 fix 2b, a model change for P6. */
export const POOLS: Record<"for_sale_builder" | "rental_investor", readonly OptionId[]> = {
  for_sale_builder: ["do_nothing", "rehab", "new_sf", "lot_split"],
  rental_investor: ["do_nothing", "new_sf_rent", "adu", "duplex", "fourplex", "units_5_19", "units_20p"],
};

/** Paul (2026-10-20): the owner-commissioned channel is capped by households able, and plausibly wanting, to build.
 *  Per draw: homes a year = households × share able to pay for the new home (ownerAffordShare on the home's value, the
 *  basis the wanting rate was calibrated on; tools/turbo_owner_rate.py) × the wanting rate, and only in a draw where an
 *  owner-commissioned home's value beats its cost on some vacant lot of the county. */
export function ownerChannelDraws(households: number, valueBeatsCost: boolean[], value: number | ArrayLike<number>, c: CountyInputs, draws: DrawInputs[], want: ArrayLike<number>): Float64Array {
  const v = (i: number) => (typeof value === "number" ? value : value[i]!);
  return Float64Array.from(draws, (d, i) => (valueBeatsCost[i] ? households * ownerAffordShare(v(i), v(i), c, d).share * want[i]! : 0));
}
