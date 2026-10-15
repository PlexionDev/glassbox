/** ADU and fee benchmarks: invariants and hand-checkable cases. */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  adoptionIncrement,
  drawParameters,
  pencilAfterCostRatio,
  runAduBenchmark,
  runFeeBenchmark,
  type AssumptionFile,
  type CountyContext,
} from "../../model/index.ts";
import { readFileSync } from "node:fs";
import { parse } from "yaml";

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 1000;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 11);
const ref = { name: "Reference", medianGrossRent: 2000 };
const county = (over: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "1", name: "C", sfDetached: 100000, medianGrossRent: 1500, costScaler: 1, valuationPerUnit: 300000, ...over,
});
const adu = (counties: CountyContext[]) => runAduBenchmark({ counties, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600 });

test("ADU: a county identical to the reference builds at the reference rate (after ramp and substitution)", () => {
  const r = adu([county({ medianGrossRent: 2000 })]);
  const rate = params.get("adu_ca_mature_rate_per_1000")!;
  const ramp = params.get("adu_ramp_years")!;
  const sub = params.get("adu_substitution_share")!;
  // Same pencil odds as the reference ⇒ uptake × P = the reference rate r; run it
  // through adoptionIncrement so lot depletion is accounted for identically.
  const d = 0;
  const expected = adoptionIncrement({
    eligibleLots: 100000, pPencil: 1, matureAnnualUptake: rate[d]! / 1000, rampYears: ramp[d]!,
    demandAbsorption: 1, capacityLimiter: 1, substitutionShare: sub[d]!, netNewUnits: 1,
  }, 5)[4]!;
  const runD = runAduBenchmark({ counties: [county({ medianGrossRent: 2000 })], reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600 });
  assert.ok(runD.state.total.p50 > 0);
  // Check one draw precisely through a single-draw run.
  const one = new Map([...params].map(([k, v]) => [k, v.slice(0, 1)]));
  const single = runAduBenchmark({ counties: [county({ medianGrossRent: 2000 })], reference: ref, treasury10y: 0.043, years, draws: 1, params: one, minSqft: 600 });
  assert.ok(Math.abs(single.state.byYear[4]!.p50 / expected - 1) < 1e-6, `${single.state.byYear[4]!.p50} vs ${expected}`);
  assert.ok(r.state.total.p10 <= r.state.total.p50 && r.state.total.p50 <= r.state.total.p90);
});

test("ADU invariants: no single-family lots ⇒ none; lower rent never adds; higher cost never adds", () => {
  assert.equal(adu([county({ sfDetached: 0 })]).state.total.p90, 0);
  const base = adu([county()]).state.total.p50;
  assert.ok(adu([county({ medianGrossRent: 1000 })]).state.total.p50 <= base);
  assert.ok(adu([county({ costScaler: 1.5 })]).state.total.p50 <= base);
});

test("ADU: counties sum to the state draw by draw (via totals of two identical counties)", () => {
  const one = adu([county()]);
  const two = adu([county({ geoid: "1" }), county({ geoid: "2" })]);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(two.stateTotalDraws[d]! - 2 * one.stateTotalDraws[d]!) < 1e-6);
});

test("fee: P after a cost cut — no cut changes nothing; any cut raises P", () => {
  assert.ok(Math.abs(pencilAfterCostRatio(0.4, 1, 0.3) - 0.4) < 1e-6);
  assert.ok(pencilAfterCostRatio(0.4, 1.05, 0.3) > 0.4);
  assert.equal(pencilAfterCostRatio(0, 1.5, 0.3), 0);
});

test("fee invariants: zero cut adds nothing; bigger cut never adds less; output ≥ 0", () => {
  const baseline = [[years.map(() => Float64Array.from({ length: D }, () => 1000))].flat()];
  const run = (cutShare: number) => runFeeBenchmark({ counties: [county()], baselineCountyYear: baseline, years, draws: D, params, feeBeforePerUnit: 50000, cutShare });
  assert.equal(run(0).state.total.p90, 0);
  const half = run(0.5), full = run(1);
  assert.ok(half.state.total.p10 >= 0);
  for (let d = 0; d < D; d++) assert.ok(full.stateTotalDraws[d]! >= half.stateTotalDraws[d]! - 1e-9);
});

test("fee: no baseline homes ⇒ no increment", () => {
  const zero = [years.map(() => new Float64Array(D))];
  const r = runFeeBenchmark({ counties: [county()], baselineCountyYear: zero, years, draws: D, params, feeBeforePerUnit: 50000, cutShare: 0.5 });
  assert.equal(r.state.total.p90, 0);
});
