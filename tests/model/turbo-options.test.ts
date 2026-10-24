// D-240 (turbocharger T1): option economics are traceable, follow the signed-off memo's rules, and are not read by production.
import "../fixtures/no-inspection-fixture.ts"; // D-284: masking machinery tested on the fixture rule
import { strict as assert } from "node:assert";
import { readdirSync, readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { proForma } from "../../model/index.ts";
import { BUILDER_OF, CELLS, COST_FACTORS, OPTIONS, POOLS, PREMIUM_CONTENTS, evaluate, ownerAffordShare, ownerChannelDraws, feasible, hurdle, margin, type CountyInputs, type DrawInputs } from "../../turbo/src/options.ts";

const c: CountyInputs = { geoid: "99001", medianValue: 250000, newHomeValue: 450000, medianRent: 1300, ptaxRate: 0.015,
  hardPerUnit: { u1: 300000, u2: 170000, u34: 160000, u5p: 120000 }, hardPerSqft1: 180, landPerSqft: 4, roomLotSqft: 9000, feePerUnit: 6000, incomeMedian: 80000, incomeP80: 140000 };
const d: DrawInputs = { treasury: 0.045, treasury0: 0.045, k: 0.75, constructionSpread: 0.03, softCostShare: 0.2, opexShare: 0.32, ptaxReference: 0.0105,
  parkingPerUnit: 1.5, parkingCostPerSpace: 15000, aduRentRatio: 0.85, aduSqft: 600, aduMonths: 9, approvalMonths: 3,
  premium: { sf_sale: 0.04, sf_rent: 0.05, adu: 0.045, u2_4: 0.05, u5_19: 0.05, u20p: 0.045, rehab: 0.04 },
  months: { sf: 9, u2_4: 12, u5_19: 18, u20p: 24, rehab: 4, sale: 3 }, rentRatio2_4: 1, rentRatio5p: 1.1, newSfValueRatio: 1.3, splitValueRatio: 0.85,
  demolition: 25000, oldHomePriceRatio: 0.8, lots5_19: 3, lots20p: 6, assemblyPremium: 1.3, elevatorPerUnit: 15000, rehabCost: 60000, rehabUplift: 1.2, smallLotSqft: 4000, hardVsValuation: 1, ownerMortgageSpread: 0.018, ownerDownShare: 0.1, ownerPaymentToIncome: 0.28, rentRatioSf: 1.4, contractorOpShare: 0.15 };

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
  assert.equal(feasible("units_20p", { lot: "small", existing: "vacant" }).ok, true, "zoning is T2's, not T1's; 20+ only by assembly");
  assert.equal(feasible("units_5_19", { lot: "small", existing: "vacant" }).ok, false, "memo §3: a hard zero");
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
    { treasury10y: 0.045, riskPremium: hurdle("fourplex", d) - 0.045, constructionRate: 0.075, constructionMonths: 12, yieldDispersion: 0.5 });
  assert.ok(Math.abs(r.R! - pf.yieldOnCost) < 1e-12);
  const k = r.components;
  assert.ok(Math.abs(k.hard_cost! + k.parking! + k.soft_cost! + k.fees! + k.land_or_acquisition! + k.demolition! + k.approval_carrying! + k.construction_financing! - k.total_cost!) < 1e-6);
});

test("the property-tax excess is capitalised at the option's own hurdle (no zero-premium placeholder)", () => {
  const lo = evaluate("duplex", { lot: "room", existing: "vacant" }, c, d), hi = evaluate("duplex", { lot: "room", existing: "vacant" }, c, { ...d, premium: { ...d.premium, u2_4: 0.07 } });
  assert.ok(hi.R! > lo.R!, "a higher hurdle capitalises the tax excess at a higher rate, so less tax is charged and R rises: R depends on H, not on a placeholder");
});

test("occupied lots: demolition is its own cost line, charged once and not carried through approval or marked up by assembly", () => {
  const r = evaluate("units_20p", { lot: "room", existing: "occupied_later" }, c, d), k = r.components;
  assert.equal(k.demolition, d.demolition * 6);
  assert.equal(k.land_or_acquisition, c.medianValue * 6 * d.assemblyPremium);
  assert.ok(Math.abs(k.approval_carrying! - k.land_or_acquisition! * (d.treasury + d.constructionSpread) * (d.approvalMonths / 12)) < 1e-6);
});

test("a for-sale option earns (value − cost) ÷ cost per year over approval, construction and sale", () => {
  const r = evaluate("new_sf", { lot: "room", existing: "vacant" }, c, d);
  const k = r.components;
  assert.ok(Math.abs(k.hard_cost! + k.soft_cost! + k.fees! + k.land_or_acquisition! + k.demolition! + k.approval_carrying! + k.construction_financing! - k.total_cost!) < 1e-6);
  assert.ok(Math.abs(r.R! - (450000 - k.total_cost!) / k.total_cost! / ((3 + 9 + 3) / 12)) < 1e-12);
});

test("every option evaluates on every cell without error", () => {
  for (const cell of CELLS) for (const o of OPTIONS) { const r = evaluate(o, cell, c, d); assert.ok(r.feasible || typeof r.why === "string"); }
});

test("memo §6: no factor is both a cost line and part of the premium", () => {
  assert.deepEqual(COST_FACTORS.filter((f) => (PREMIUM_CONTENTS as readonly string[]).includes(f)), []);
  for (const cell of CELLS) for (const o of OPTIONS) for (const k of Object.keys(evaluate(o, cell, c, d).components))
    assert.ok(!(PREMIUM_CONTENTS as readonly string[]).includes(k), `${o}: ${k}`);
});

test("T1 is not read by production: no file under model/, cli/run.ts or app/lib names turbo/ or the FHFA vintage", () => {
  const walk = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(`${dir}/${e.name}`) : [`${dir}/${e.name}`]));
  for (const f of [...walk("model"), "cli/run.ts", ...walk("app/lib")].filter((f) => /\.(ts|tsx)$/.test(f))) {
    const t = readFileSync(f, "utf8");
    assert.ok(!/turbo\/|data\/frozen\/fhfa_land/.test(t), f);
  }
});

test("the T1 runner refuses a masked state and any land file other than the checksummed FHFA vintage, before reading data", () => {
  const masked = spawnSync("node", ["cli/turbo-t1.ts", "--state", "53"], { encoding: "utf8" });
  assert.notEqual(masked.status, 0);
  assert.match(masked.stderr, /no-inspection rule/);
  const other = spawnSync("node", ["cli/turbo-t1.ts", "--state", "33", "--draws", "2", "--land-file", "data/frozen/bls_laus/laus_county_annual.parquet"], { encoding: "utf8" });
  assert.notEqual(other.status, 0);
  assert.match(other.stderr + other.stdout, /not the fhfa_land_county vintage/);
});

test("the hard-cost multiplier on the permit valuation is applied openly and shown as a component (pending P2)", () => {
  const a = evaluate("duplex", { lot: "room", existing: "vacant" }, c, d), b = evaluate("duplex", { lot: "room", existing: "vacant" }, c, { ...d, hardVsValuation: 1.2 });
  assert.ok(Math.abs(b.components.hard_cost! - 1.2 * a.components.hard_cost!) < 1e-6);
  assert.equal(b.components.hard_cost_vs_permit_valuation, 1.2);
});

test("owner-commissioned homes have no investor hurdle: m = ln(value / cost); the afford share falls with cost", () => {
  const r = evaluate("new_sf_owner", { lot: "room", existing: "vacant" }, c, d);
  assert.equal(r.H, 0); assert.equal(r.builder, "owner_commissioned");
  assert.ok(Math.abs(r.m! - Math.log(450000 / r.components.total_cost!)) < 1e-12);
  const cheap = ownerAffordShare(200000, 250000, c, d).share, dear = ownerAffordShare(600000, 650000, c, d).share;
  assert.ok(cheap > dear && cheap <= 1 && dear >= 0);
});

test("every option names its builder type; for-sale and rental options face the investor hurdle", () => {
  for (const o of OPTIONS) assert.ok(BUILDER_OF[o]);
  assert.ok(hurdle("new_sf", d) > 0 && hurdle("new_sf_rent", d) > 0 && hurdle("new_sf_owner", d) === 0);
});

test("ability to pay: required income at the median gives 0.5, at the 80th percentile 0.2; missing income refuses", () => {
  const pay = (cost: number) => ownerAffordShare(cost, cost, c, d);
  // solve for the cost whose required income equals a target by bisection
  const costFor = (income: number) => { let lo = 1e4, hi = 5e6; for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (pay(m).requiredIncome < income) lo = m; else hi = m; } return lo; };
  assert.ok(Math.abs(pay(costFor(c.incomeMedian)).share - 0.5) < 1e-6);
  assert.ok(Math.abs(pay(costFor(c.incomeP80)).share - 0.2) < 1e-3);
  assert.throws(() => ownerAffordShare(300000, 300000, { ...c, incomeP80: NaN }, d), /80th percentile/);
});

test("pools never mix builder types; single-family built for rent goes through the rental pro forma at its own rent ratio", () => {
  for (const [type, pool] of Object.entries(POOLS)) for (const o of pool) assert.ok(o === "do_nothing" || BUILDER_OF[o] === type, `${type}: ${o}`);
  assert.ok(!Object.values(POOLS).some((p) => (p as readonly string[]).includes("new_sf_owner")));
  const a = evaluate("new_sf_rent", { lot: "room", existing: "vacant" }, c, d), b = evaluate("new_sf_rent", { lot: "room", existing: "vacant" }, c, { ...d, rentRatioSf: 1.6 });
  assert.ok(b.components.revenue_noi_per_year! > a.components.revenue_noi_per_year! && a.builder === "rental_investor");
});

test("owner-commissioned cost includes contractor overhead and profit on hard and soft cost (Paul, 2026-10-20)", () => {
  const r = evaluate("new_sf_owner", { lot: "room", existing: "vacant" }, c, d), k = r.components;
  assert.ok(Math.abs(k.contractor_overhead_profit! - 0.15 * k.hard_cost!) < 1e-6);
  const zero = evaluate("new_sf_owner", { lot: "room", existing: "vacant" }, c, { ...d, contractorOpShare: 0 });
  const opFin = 0.5 * k.contractor_overhead_profit! * (d.treasury + d.constructionSpread) * (d.months.sf / 12);
  assert.ok(Math.abs(k.total_cost! - zero.components.total_cost! - k.contractor_overhead_profit! - opFin) < 1e-6, "overhead is financed too");
});

test("owner channel: households × share able to pay × wanting rate, zero in draws where value does not beat cost; it binds", () => {
  const draws = [d, d, d];
  const h = ownerChannelDraws(100000, [true, false, true], 400000, c, draws, [0.005, 0.005, 0.0025]);
  const share = ownerAffordShare(400000, 400000, c, d).share;
  assert.ok(Math.abs(h[0]! - 100000 * share * 0.005) < 1e-9);
  assert.equal(h[1], 0);
  assert.ok(Math.abs(h[2]! - h[0]! / 2) < 1e-9, "halving the wanting rate halves the channel: the cap sets the quantity");
  assert.ok(h[0]! < 100000 * 0.005, "fewer homes than every wanting household: ability to pay binds");
});

test("for-sale returns are annualised from land purchase (start of approval) to sale", () => {
  for (const o of ["new_sf", "lot_split"] as const) {
    const r = evaluate(o, { lot: "room", existing: "occupied_later" }, c, d);
    assert.ok(Math.abs(r.components.years_to_sale! - (d.approvalMonths + d.months.sf + d.months.sale) / 12) < 1e-12, o);
  }
});
