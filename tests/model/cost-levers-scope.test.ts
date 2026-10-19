/**
 * D-216 (Paul, 2026-10-19): the fee and parking levers act on already-legal development, not only on newly allowed
 * parcels. Both (model/src/benchmarks.ts runFeeBenchmark, runParkingBenchmark, via scenario.ts's cost-change
 * mechanism; called from cli/run.ts) scale the baseline permit flow — homes built under current law — by the change in
 * the share of projects that pencil. They read no eligible-lot, lot-room or zoning input, so newly allowed capacity
 * cannot drive them. This test pins that behaviour.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters, runFeeBenchmark, runParkingBenchmark, type AssumptionFile, type CountyContext } from "../../model/index.ts";

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 300;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 11);
const county = (over: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "42003", name: "C", sfDetached: 100000, medianGrossRent: 1500, costScaler: 1, valuationPerUnit: 300000,
  medianValue: 400000, valuationMultiPerUnit: 200000, shareMultiUnit: 0.3, densityClass: "suburban", ...over,
});
const flow = (k: number) => [years.map(() => new Float64Array(D).fill(k))];
const fees = (c: CountyContext, base: Float64Array[][]) =>
  runFeeBenchmark({ counties: [c], baselineCountyYear: base, years, draws: D, params, feeBeforePerUnit: 50000, cutShare: 0.5 }).stateTotalDraws;
const parking = (c: CountyContext, base: Float64Array[][]) =>
  runParkingBenchmark({ counties: [c], baselineCountyYear: base, years, draws: D, params, feesPerHome: [params.get("fees_per_unit_pa_now")!] }).stateTotalDraws;
const same = (a: Float64Array, b: Float64Array) => a.every((x, i) => Object.is(x, b[i]));
const near = (a: Float64Array, b: Float64Array, k: number) => a.every((x, i) => Math.abs(x - k * b[i]!) <= 1e-9 * Math.max(1, Math.abs(x)));

test("fee and parking increments scale with the already-legal (baseline) flow: double it, they double; none, none", () => {
  for (const run of [fees, parking]) {
    const one = run(county(), flow(1000)), two = run(county(), flow(2000)), zero = run(county(), flow(0));
    assert.ok(one.every((x) => x > 0), "a cost cut on existing projects adds homes");
    assert.ok(near(two, one, 2));
    assert.ok(zero.every((x) => x === 0));
  }
});

test("newly allowed capacity does not enter: lot, zoning and single-family-only inputs leave both levers unchanged", () => {
  const plain = county();
  const newlyAllowed = county({ sfDetached: 5_000_000, eligibleLotsDraws: new Float64Array(D).fill(1e6), roomShareDraws: new Float64Array(D).fill(0.9), sfOnlyShareDraws: new Float64Array(D).fill(1) });
  const lotReach = county({ reformReach: { lots: 0.2, units: 1 } }); // reach on lots must not matter; on homes it does (exclusions.test.ts)
  for (const run of [fees, parking]) assert.ok(same(run(plain, flow(1000)), run(lotReach, flow(1000))));
  for (const run of [fees, parking]) assert.ok(same(run(plain, flow(1000)), run(newlyAllowed, flow(1000))));
});

test("scope inside the flow: fees act on every baseline home; parking on the multi-unit share of it", () => {
  assert.ok(fees(county({ shareMultiUnit: 0 }), flow(1000)).every((x) => x > 0));
  assert.ok(parking(county({ shareMultiUnit: 0 }), flow(1000)).every((x) => x === 0));
  assert.ok(near(parking(county({ shareMultiUnit: 0.6 }), flow(1000)), parking(county({ shareMultiUnit: 0.3 }), flow(1000)), 2));
});
