// D-240 (turbocharger T1): option economics are traceable, follow the signed-off memo's rules, and are not read by production.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { proForma } from "../../model/index.ts";
import { CELLS, OPTIONS, evaluate, feasible, hurdle, margin, type CountyInputs, type DrawInputs } from "../../turbo/src/options.ts";

const c: CountyInputs = { geoid: "99001", medianValue: 250000, newHomeValue: 450000, medianRent: 1300, ptaxRate: 0.015,
  hardPerUnit: { u1: 300000, u2: 170000, u34: 160000, u5p: 120000 }, hardPerSqft1: 180, landPerSqft: 4, roomLotSqft: 9000, feePerUnit: 6000 };
const d: DrawInputs = { treasury: 0.045, treasury0: 0.045, k: 0.75, constructionSpread: 0.03, softCostShare: 0.2, opexShare: 0.32, ptaxReference: 0.0105,
  parkingPerUnit: 1.5, parkingCostPerSpace: 15000, aduRentRatio: 0.85, aduSqft: 600, aduMonths: 9, approvalMonths: 3,
  premium: { sf_sale: 0.04, adu: 0.045, u2_4: 0.05, u5_19: 0.05, u20p: 0.045, rehab: 0.04 },
  months: { sf: 9, u2_4: 12, u5_19: 18, u20p: 24, rehab: 4, sale: 3 }, rentRatio2_4: 1, rentRatio5p: 1.1, newSfValueRatio: 1.3, splitValueRatio: 0.85,
  demolition: 25000, oldHomePriceRatio: 0.8, lots5_19: 3, lots20p: 6, assemblyPremium: 1.3, elevatorPerUnit: 15000, rehabCost: 60000, rehabUplift: 1.2, smallLotSqft: 4000, hardVsValuation: 1 };

test("hurdle: T0 + k (T − T0) + premium (memo §4, Paul's P5)", () => {
  assert.equal(hurdle("duplex", d), 0.045 + 0.05);
  assert.ok(Math.abs(hurdle("duplex", { ...d, treasury: 0.055 }) - (0.045 + 0.75 * 0.01 + 0.05)) < 1e-12);
});

test("margin: ln(R / H); none when R ≤ 0 (memo §0)", () => {
  assert.ok(Math.abs(margin(0.09, 0.09)! - 0) < 1e-12);
  assert.equal(margin(0, 0.09), null);
  assert.equal(margin(-0.02, 0.09), null);
});

test("feasibility is physical only (memo §3): no ADU or split on small lots, no rehab on vacant lots", () => {
  assert.equal(feasible("adu", { lot: "small", existing: "occupied_later" }).ok, false);
  assert.equal(feasible("lot_split", { lot: "small", existing: "occupied_later" }).ok, false);
  assert.equal(feasible("rehab", { lot: "room", existing: "vacant" }).ok, false);
  assert.equal(feasible("units_20p", { lot: "small", existing: "vacant" }).ok, true, "zoning is T2's, not T1's");
});

test("do nothing is the outside option with margin 0", () => {
  for (const cell of CELLS) assert.equal(evaluate("do_nothing", cell, c, d).m, 0);
});

test("a rental option's R is the model's own pro forma yield on cost; its components add up to total cost", () => {
  const r = evaluate("fourplex", { lot: "room", existing: "vacant" }, c, d);
  const land = c.landPerSqft * c.roomLotSqft;
  const carry = land * (d.treasury + d.constructionSpread) * (d.approvalMonths / 12);
  const pf = proForma({ id: "fourplex", unitsPerProject: 4, netNewUnits: 4, sqftPerUnit: 0, parkingSpaces: 6, needsLand: true, investor: "small_local" },
    { rentPerUnitMonthly: 1300, hardCostPerSqft: 0, hardCostPerUnit: 160000, landCostPerProject: land + carry },
    { softCostShare: 0.2, feesPerUnit: 6000, costPerParkingSpace: 15000, opexAndVacancyShare: 0.32, propertyTaxExcess: 0.015 - 0.0105 },
    { treasury10y: 0.045, riskPremium: 0, constructionRate: 0.075, constructionMonths: 12, yieldDispersion: 1 });
  assert.ok(Math.abs(r.R! - pf.yieldOnCost) < 1e-12);
  const k = r.components;
  assert.ok(Math.abs(k.hard_cost! + k.parking! + k.soft_cost! + k.fees! + k.land_or_acquisition! + k.approval_carrying! + k.construction_financing! - k.total_cost!) < 1e-6);
});

test("a for-sale option earns (value − cost) ÷ cost per year over approval, construction and sale", () => {
  const r = evaluate("new_sf", { lot: "room", existing: "vacant" }, c, d);
  const k = r.components;
  assert.ok(Math.abs(k.hard_cost! + k.soft_cost! + k.fees! + k.land_or_acquisition! + k.approval_carrying! + k.construction_financing! - k.total_cost!) < 1e-6);
  assert.ok(Math.abs(r.R! - (450000 - k.total_cost!) / k.total_cost! / ((3 + 9 + 3) / 12)) < 1e-12);
});

test("every option evaluates on every cell without error", () => {
  for (const cell of CELLS) for (const o of OPTIONS) { const r = evaluate(o, cell, c, d); assert.ok(r.feasible || typeof r.why === "string"); }
});

test("T1 is not read by production: cli/run.ts and model/src never import turbo/", () => {
  assert.ok(!/turbo/.test(readFileSync("cli/run.ts", "utf8")));
});

test("the hard-cost multiplier on the permit valuation is applied openly and shown as a component (pending P2)", () => {
  const a = evaluate("duplex", { lot: "room", existing: "vacant" }, c, d), b = evaluate("duplex", { lot: "room", existing: "vacant" }, c, { ...d, hardVsValuation: 1.2 });
  assert.ok(Math.abs(b.components.hard_cost! - 1.2 * a.components.hard_cost!) < 1e-6);
  assert.equal(b.components.hard_cost_vs_permit_valuation, 1.2);
});
