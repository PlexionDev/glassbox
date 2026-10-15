/**
 * Prototype pro forma and the probability a project "pencils" (P_pencil).
 *
 * What:   For one building prototype (e.g. a 600 sq ft detached ADU, a
 *         fourplex) in one county: total development cost, stabilized net
 *         operating income, yield on cost, and the share of would-be projects
 *         whose yield clears the investor's required return.
 * Why:    Reforms change what is allowed and what it costs; whether anything
 *         gets built depends on whether it pays (CLAUDE.md §4.3, investor logic).
 * Inputs: prototype geometry, county market and cost inputs, finance terms;
 *         all values come from assumptions/*.yaml and pipeline tables.
 * Method: yield on cost = NOI / total cost.
 *         required return = 10-year Treasury + risk premium (by investor type).
 *         Projects within a county differ (lot, design, owner); their yields
 *         are treated as log-normal around the prototype's yield with spread σ,
 *         so P_pencil = 1 − Φ((ln required − ln yield) / σ).
 *         Monotone by construction: higher cost, fees, parking or Treasury
 *         yields never raise P_pencil; higher rents never lower it.
 */

import { normalCdf } from "./normal.ts";

export interface Prototype {
  id: string;
  /** Homes per project (an ADU adds 1; a fourplex replacing one house adds net 3). */
  unitsPerProject: number;
  /** Net new homes per project (units built minus homes demolished). */
  netNewUnits: number;
  sqftPerUnit: number;
  /** Parking spaces the project must provide under the rules being modeled. */
  parkingSpaces: number;
  /** Whether the project needs land bought (redevelopment) or uses an owner's lot (ADU). */
  needsLand: boolean;
  investor: "small_local" | "institutional";
}

export interface CountyMarket {
  /** Monthly rent per unit the prototype would command (USD). */
  rentPerUnitMonthly: number;
  /** Hard construction cost per square foot (USD). */
  hardCostPerSqft: number;
  /** Hard construction cost per home (USD); when given, used instead of cost per sq ft (studies that report per unit). */
  hardCostPerUnit?: number;
  /** Land cost per project when land must be bought (USD). */
  landCostPerProject: number;
}

export interface CostTerms {
  /** Soft costs (design, permits, insurance, developer overhead) as a share of hard cost. */
  softCostShare: number;
  /** Development and impact fees per unit (USD). */
  feesPerUnit: number;
  /** Cost of one parking space of the type the prototype would build (USD). */
  costPerParkingSpace: number;
  /** Vacancy and operating expenses as a share of gross rent. */
  opexAndVacancyShare: number;
  /** Insurance per home per year beyond what the operating share covers (local hazards, flood; D-055). */
  extraInsurancePerUnit?: number;
}

export interface FinanceTerms {
  /** 10-year Treasury yield, as a decimal (0.045 = 4.5%). */
  treasury10y: number;
  /** Required spread over Treasuries for this investor type, decimal. */
  riskPremium: number;
  /** Construction-loan interest rate, decimal per year. */
  constructionRate: number;
  /** Construction period, months. */
  constructionMonths: number;
  /** Spread of project-level log yields within a county (σ, > 0). */
  yieldDispersion: number;
}

export interface ProForma {
  hardCost: number;
  parkingCost: number;
  softCost: number;
  fees: number;
  land: number;
  financing: number;
  totalCost: number;
  noi: number;
  yieldOnCost: number;
  requiredReturn: number;
  pPencil: number;
}

export function proForma(p: Prototype, m: CountyMarket, c: CostTerms, f: FinanceTerms): ProForma {
  if (!(f.yieldDispersion > 0)) throw new Error("yieldDispersion must be > 0");
  const hardCost = (m.hardCostPerUnit ?? m.hardCostPerSqft * p.sqftPerUnit) * p.unitsPerProject;
  const parkingCost = c.costPerParkingSpace * p.parkingSpaces;
  const softCost = c.softCostShare * (hardCost + parkingCost);
  const fees = c.feesPerUnit * p.unitsPerProject;
  const land = p.needsLand ? m.landCostPerProject : 0;
  // Interest on a loan drawn evenly over construction: average balance ≈ half the cost.
  const financing = 0.5 * (hardCost + parkingCost + softCost + fees) * f.constructionRate * (f.constructionMonths / 12);
  const totalCost = hardCost + parkingCost + softCost + fees + land + financing;
  const noi = (m.rentPerUnitMonthly * 12 * (1 - c.opexAndVacancyShare) - (c.extraInsurancePerUnit ?? 0)) * p.unitsPerProject;
  const yieldOnCost = totalCost > 0 ? noi / totalCost : 0;
  const requiredReturn = f.treasury10y + f.riskPremium;
  const pPencil = pencilProbability(yieldOnCost, requiredReturn, f.yieldDispersion);
  return { hardCost, parkingCost, softCost, fees, land, financing, totalCost, noi, yieldOnCost, requiredReturn, pPencil };
}

/** Share of projects whose (log-normally spread) yield clears the required return. */
export function pencilProbability(yieldOnCost: number, requiredReturn: number, dispersion: number): number {
  if (yieldOnCost <= 0) return 0;
  if (requiredReturn <= 0) return 1;
  return 1 - normalCdf((Math.log(requiredReturn) - Math.log(yieldOnCost)) / dispersion);
}
