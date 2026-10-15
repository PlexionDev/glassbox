/** Value gap, binding constraint and rehab lens (D-061): invariants. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { affordablePrice, bindingConstraint, drawParameters, validateAssumptions, valueGap, type AssumptionFile, type ValueGapCounty } from "../../model/index.ts";

const files = ["scenarios", "value_gap"].map((f) => parse(readFileSync(`assumptions/${f}.yaml`, "utf8")) as AssumptionFile);
const D = 500;
const p = drawParameters(files, files.flatMap((f) => f.parameters.map((x) => x.id)), D, 5);
const county = (over: Partial<ValueGapCounty> = {}): ValueGapCounty => ({
  hardCostPerHome: 250000, feesPerHome: new Float64Array(D).fill(8000), medianValue: 250000, newHomeValue: 0, medianHouseholdIncome: 80000, incomeP60: 0, incomeP80: 0,
  propertyTaxRate: 0.015, homeownersInsurance: new Float64Array(D).fill(1500), vacantOther: 1000, vacantOtherEarlier: 1300, yearsBetweenVintages: 3, pre1940: 0.2, ...over,
});

test("value_gap.yaml is valid", () => assert.deepEqual(validateAssumptions(files[1], "value_gap.yaml"), []));

test("affordable price: higher income or lower rates raise it; more tax lowers it", () => {
  const base = affordablePrice(80000, 0.065, 0.28, 0.1, 0.015, 1500, 0.006);
  assert.ok(base > 150000 && base < 400000, `${base}`);
  assert.ok(affordablePrice(100000, 0.065, 0.28, 0.1, 0.015, 1500, 0.006) > base);
  assert.ok(affordablePrice(80000, 0.05, 0.28, 0.1, 0.015, 1500, 0.006) > base);
  assert.ok(affordablePrice(80000, 0.065, 0.28, 0.1, 0.025, 1500, 0.006) < base);
});

test("gap rises with construction cost and falls with local values; ceiling is the lower of market and affordability", () => {
  const med = (a: Float64Array) => Float64Array.from(a).sort()[Math.floor(a.length / 2)]!;
  const a = valueGap(county(), p, 0.043, D), b = valueGap(county({ hardCostPerHome: 400000 }), p, 0.043, D), c = valueGap(county({ medianValue: 500000 }), p, 0.043, D);
  assert.ok(med(b.gap) > med(a.gap) && med(c.gap) <= med(a.gap));
  // Without local new-home values the ceiling is the lower of market and buyer affordability; with them, the market value.
  for (let d = 0; d < D; d++) assert.ok(Math.abs(a.valueCeiling[d]! - Math.min(a.marketValue[d]!, a.affordablePrice[d]!)) < 1e-6);
  const observed = valueGap(county({ newHomeValue: 450000 }), p, 0.043, D);
  assert.ok(observed.valueCeiling.every((x) => x === 450000));
});

test("rehab lens: a shrinking long-term vacant stock returns homes (less losses); a growing one removes them", () => {
  const loss = p.get("vg_loss_share_of_vacant_exits")!;
  const shrink = valueGap(county({ vacantOther: 1000, vacantOtherEarlier: 1300 }), p, 0.043, D);
  assert.equal(shrink.vacantChangePerYear, -100);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(shrink.netVacantReturnsPerYear[d]! - 100 * (1 - loss[d]!)) < 1e-9);
  const grow = valueGap(county({ vacantOther: 1300, vacantOtherEarlier: 1000 }), p, 0.043, D);
  assert.ok(grow.netVacantReturnsPerYear.every((x) => x === -100));
  assert.ok(shrink.rehabPaysShare.every((x) => x >= 0 && x <= 1));
});

test("binding constraint: value gap first, then demand, then zoning", () => {
  const weak = new Float64Array(D).fill(0.5), strong = new Float64Array(D).fill(1), tight = new Float64Array(D).fill(0.9), loose = new Float64Array(D).fill(0.2);
  const gapCounty = county({ hardCostPerHome: 600000, medianValue: 120000, newHomeValue: 200000, medianHouseholdIncome: 40000 });
  assert.equal(bindingConstraint(valueGap(gapCounty, p, 0.043, D), gapCounty, p), "value gap");
  const rich = (over: Partial<ValueGapCounty>) => county({ hardCostPerHome: 150000, medianValue: 600000, newHomeValue: 700000, medianHouseholdIncome: 200000, incomeP60: 220000, incomeP80: 300000, ...over });
  const run = (c: ValueGapCounty) => bindingConstraint(valueGap(c, p, 0.043, D), c, p);
  assert.equal(run(rich({ absorption: weak, sfOnlyShare: tight })), "demand");
  assert.equal(run(rich({ absorption: strong, sfOnlyShare: tight })), "zoning");
  assert.equal(run(rich({ absorption: strong, sfOnlyShare: loose })), "none dominant");
});

test("seasonal / second-home market label comes before the value gap", () => {
  const resort = county({ hardCostPerHome: 600000, medianValue: 120000, newHomeValue: 200000, medianHouseholdIncome: 40000, seasonalShare: 0.3 });
  assert.equal(bindingConstraint(valueGap(resort, p, 0.043, D), resort, p), "seasonal / second-home market");
  const local = { ...resort, seasonalShare: 0.05 };
  assert.equal(bindingConstraint(valueGap(local, p, 0.043, D), local, p), "value gap");
});
