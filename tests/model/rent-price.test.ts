/** W6 rent-and-price block (E-081): closed form, sign, literature bounds, "not estimated" rules, parameter file. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { RENT_PRICE_LABEL, runRentPrice, spansZeroWidely, validateAssumptions, type AssumptionFile, type Distribution, type ScenarioEvidence } from "../../model/index.ts";

const RENT: Distribution = { type: "triangular", min: -0.43, mode: -0.1, max: 0 };
const PRICE: Distribution = { type: "triangular", min: -0.43, mode: -0.26, max: 0 };
const ev: Record<string, ScenarioEvidence> = {
  fee_benchmark: { status: "estimated", grade: "limited", coverage: "all new homes" },
  adu_benchmark: { status: "not_estimated", reason: "too thin" },
};
const areas = new Map([
  ["00001", { geoid: "00001", name: "A", housingUnits: 100000, medianGrossRent: 1200, medianValue: 300000 }],
  ["00002", { geoid: "00002", name: "B", housingUnits: 50000, medianGrossRent: 900, medianValue: 200000 }],
]);
const state = { geoid: "00", name: "state", housingUnits: 150000, medianGrossRent: 1100, medianValue: 260000 };
const scen = (name: string, a: number[], b: number[]) => ({
  scenario: name, counties: [{ geoid: "00001", name: "A" }, { geoid: "00002", name: "B" }],
  countyTotalDraws: [Float64Array.from(a), Float64Array.from(b)], stateTotalDraws: Float64Array.from(a.map((x, i) => x + b[i]!)),
});
const run = (scenarios = [scen("fee_benchmark", [1000, 1000, 1000], [500, 500, 500])], rent = [-0.1, -0.1, -0.1], price = [-0.26, -0.26, -0.26], rd = RENT) =>
  runRentPrice({ scenarios, counties: areas, state, rent: { id: "r", distribution: rd, draws: Float64Array.from(rent) },
    price: { id: "p", distribution: PRICE, draws: Float64Array.from(price) }, rentValue: -0.1, priceValue: -0.26, zeroSpanLimit: 0.25, evidence: ev });

test("closed form: elasticity × 100 × added ÷ stock, applied to the ACS medians", () => {
  const [r] = run() as any[];
  assert.equal(r.status, "estimated");
  assert.equal(r.label, RENT_PRICE_LABEL);
  assert.deepEqual(r.evidence_grade, { rent: "limited", value: "limited" });
  // County A: 1,000 ÷ 100,000 = 1% of stock; rent −0.1%, value −0.26%.
  const a = r.counties[0];
  assert.equal(a.added_homes_share_of_stock_pct.p50, 1);
  assert.equal(a.rent_change_pct.p50, -0.1);
  assert.equal(a.rent_change_usd_per_month.p50, -1.2); // −0.1% of $1,200 (to the cent)
  assert.equal(a.value_change_pct.p50, -0.26);
  assert.equal(a.value_change_usd.p50, -780); // −0.26% of $300,000
  // State: 1,500 ÷ 150,000 = 1%.
  assert.equal(r.state.rent_change_pct.p50, -0.1);
  assert.equal(r.checks.sign_non_positive, true);
  assert.equal(r.checks.within_literature_range, true);
});

test("sign is non-positive for added homes across the whole elasticity range; zero homes give zero", () => {
  const [r] = run([scen("fee_benchmark", [0, 2000, 5000], [0, 10, 3000])], [-0.43, -0.1, 0], [-0.43, -0.26, 0]) as any[];
  assert.equal(r.checks.sign_non_positive, true);
  assert.equal(r.checks.within_literature_range, true);
  for (const c of r.counties) for (const k of ["rent_change_pct", "value_change_pct"]) for (const q of ["p10", "p50", "p90"]) assert.ok(c[k][q] <= 0);
  // Larger magnitude at P10 than at P90.
  assert.ok(r.state.rent_change_pct.p10 <= r.state.rent_change_pct.p90);
});

test("an elasticity draw outside the stated range is flagged", () => {
  const [r] = run(undefined, [-0.5, -0.1, -0.1]) as any[];
  assert.equal(r.checks.within_literature_range, false);
});

test("not estimated: scenario marked thin (ADU), scenario with no mapping, or a range spanning zero widely", () => {
  const out = run([scen("adu_benchmark", [10, 10, 10], [1, 1, 1]), scen("some_new_lever", [10, 10, 10], [1, 1, 1])]) as any[];
  assert.equal(out[0].status, "not estimated");
  assert.equal(out[0].reason, "too thin");
  assert.equal(out[1].status, "not estimated");
  assert.match(out[1].reason, /No evidence mapping/);
  assert.equal(spansZeroWidely(RENT, -0.1, 0.25), false);
  assert.equal(spansZeroWidely({ type: "triangular", min: -0.2, mode: -0.05, max: 0.1 }, -0.05, 0.25), true);
  assert.equal(spansZeroWidely({ type: "uniform", min: 0, max: 0.2 }, 0.1, 0.25), true);
  const [wide] = run(undefined, undefined, undefined, { type: "triangular", min: -0.2, mode: -0.05, max: 0.1 }) as any[];
  assert.equal(wide.status, "not estimated");
});

test("a county without ACS stock, rent or value is not estimated; the others are", () => {
  const s = scen("fee_benchmark", [1, 1, 1], [1, 1, 1]);
  s.counties[1] = { geoid: "99999", name: "missing" };
  const [r] = run([s]) as any[];
  assert.equal(r.counties[1].status, "not estimated");
  assert.equal(r.counties[0].rent_change_pct.p50 <= 0, true);
});

test("parameter file: valid, ranges never above zero, ADU not estimated, every benchmark mapped", () => {
  const f = parse(readFileSync("assumptions/reporting/rent_price.yaml", "utf8")) as AssumptionFile & { scenario_evidence: Record<string, ScenarioEvidence> };
  assert.deepEqual(validateAssumptions(f, "rent_price.yaml"), []);
  for (const id of ["rp_rent_elasticity_per_stock", "rp_price_elasticity_per_stock"]) {
    const d = f.parameters.find((p) => p.id === id)!.distribution as { min: number; max: number };
    assert.ok(d.max <= 0 && d.min >= -0.43, `${id}: inside the K12 range [-0.43, 0]`);
  }
  assert.equal(f.scenario_evidence.adu_benchmark!.status, "not_estimated");
  for (const s of ["missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark", "fee_companion_documented_fees"]) {
    assert.equal(f.scenario_evidence[s]!.status, "estimated");
    assert.ok(["strong", "moderate", "limited"].includes(f.scenario_evidence[s]!.grade!));
  }
  // Not loaded with the core assumptions: no id collides with assumptions/*.yaml.
  for (const core of ["baseline", "benchmarks", "scenarios", "eligibility", "hazards", "value_gap", "demographics"]) {
    const g = parse(readFileSync(`assumptions/${core}.yaml`, "utf8")) as AssumptionFile;
    for (const p of f.parameters) assert.ok(!g.parameters.some((q) => q.id === p.id), `${p.id} also in ${core}.yaml`);
  }
});
