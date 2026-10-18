/** E-071: the minimum-lot-size scenario (off by default) — a thin wrapper over the missing-middle mechanism. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  adoptionIncrement,
  drawParameters,
  ramp,
  runMinLotSizeScenario,
  runMissingMiddleBenchmark,
  type AssumptionFile,
  type CountyContext,
  type Draws,
} from "../../model/index.ts";

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 400;
const years = [2014, 2015, 2016, 2017, 2018];
const base = drawParameters([scen], scen.parameters.map((p) => p.id), D, 23);
const fill = (x: number) => new Float64Array(D).fill(x);
/** Lot-size parameters (test values; the Houston case sets its own in the refit overlay). */
const lsParams = (over: Record<string, number | Float64Array> = {}): Draws => {
  const p: Draws = new Map(base);
  const vals: Record<string, number | Float64Array> = {
    ls_reference_rate_per_1000: Float64Array.from({ length: D }, (_, d) => 1 + (d % 10)),
    ls_share_penciling_reference: Float64Array.from({ length: D }, (_, d) => 0.02 + 0.001 * (d % 50)),
    ls_homes_per_split_lot: Float64Array.from({ length: D }, (_, d) => 2 + (d % 3)),
    ls_ramp_years: Float64Array.from({ length: D }, (_, d) => 2 + (d % 4)),
    ls_substitution_share: fill(0.2),
    ls_hard_cost_per_home_reference: fill(180000),
    ls_rent_to_median_ratio: fill(1.6),
    ls_land_to_median_value: fill(0.7),
    ls_construction_months: fill(9),
    ls_parking_spaces_per_home: fill(0),
    ls_fees_per_home: fill(5000),
    ls_fees_per_home_reference: fill(5000),
    ls_max_homes_per_split_lot: fill(4),
    ls_delay_years: fill(0),
    ...over,
  };
  for (const [k, v] of Object.entries(vals)) p.set(k, typeof v === "number" ? fill(v) : v);
  return p;
};
const county = (over: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "48201", name: "Harris", sfDetached: 800000, medianGrossRent: 850, costScaler: 0.8, valuationPerUnit: 180000,
  medianValue: 130000, valuationMultiPerUnit: 90000, shareMultiUnit: 0.3, ...over,
});
const sameRef = { name: "Harris (reference)", medianGrossRent: 850, medianValue: 130000, costScaler: 0.8 };
const run = (p: Draws, c: CountyContext[] = [county()], share = 0.4, ref: typeof sameRef = sameRef) =>
  runMinLotSizeScenario({ counties: c, reference: ref, treasury10y: 0.02, years, draws: D, params: p, eligibleShare: fill(share) });

test("lot size: with the reference equal to the county, the increment reduces to the rate passing through", () => {
  const p = lsParams();
  const r = run(p);
  for (let d = 0; d < D; d++) {
    const u = Math.min(4, Math.max(2, Math.round(p.get("ls_homes_per_split_lot")![d]!)));
    const rate = p.get("ls_reference_rate_per_1000")![d]!, anchor = p.get("ls_share_penciling_reference")![d]!;
    const inc = adoptionIncrement({ eligibleLots: 800000 * 0.4, pPencil: anchor, matureAnnualUptake: rate / 1000 / u / anchor, rampYears: p.get("ls_ramp_years")![d]!,
      demandAbsorption: 1, capacityLimiter: 1, substitutionShare: 0.2, netNewUnits: u - 1 }, 5);
    const want = inc.reduce((a, b) => a + b, 0);
    const got = r.stateTotalDraws[d]!;
    assert.ok(Math.abs(got / want - 1) < 1e-9, `draw ${d}: ${got} vs ${want}`);
    // Closed form for year 1: lots × share × rate/1000/u × ramp(1) × (1 − s) × (u − 1).
    const y1 = 800000 * 0.4 * (rate / 1000 / u) * ramp(1, p.get("ls_ramp_years")![d]!) * 0.8 * (u - 1);
    assert.ok(Math.abs(r.stateYearDraws![0]![d]! / y1 - 1) < 1e-9);
  }
});

test("lot size: no eligible share or no lots means no homes", () => {
  assert.equal(run(lsParams(), [county()], 0).state.total.p90, 0);
  assert.equal(run(lsParams(), [county({ sfDetached: 0 })]).state.total.p90, 0);
});

test("lot size: the delay gives no homes in the delayed years and the ramp starts after them", () => {
  const p0 = lsParams(), p1 = lsParams({ ls_delay_years: 1 });
  const r0 = run(p0), r1 = run(p1);
  for (let d = 0; d < D; d++) {
    assert.equal(r1.stateYearDraws![0]![d], 0);
    for (let h = 1; h < 5; h++) assert.ok(Math.abs(r1.stateYearDraws![h]![d]! - r0.stateYearDraws![h - 1]![d]!) < 1e-9 * Math.max(1, r0.stateYearDraws![h - 1]![d]!));
  }
  assert.equal(r1.counties[0]!.byYear[0]!.p90, 0);
  assert.ok(r1.notes.some((n) => n.includes("first 1 reported year")));
  assert.throws(() => run(lsParams({ ls_delay_years: 5 })), /ls_delay_years/);
});

test("lot size: a county whose projects yield less than the reference's builds less", () => {
  const p = lsParams();
  const same = run(p).state.total.p50;
  const dearer = run(p, [county({ costScaler: 1.2 })]).state.total.p50; // higher cost here than at the reference
  const cheaperRent = run(p, [county({ medianGrossRent: 600 })]).state.total.p50;
  assert.ok(dearer < same && cheaperRent < same, `${dearer} ${cheaperRent} vs ${same}`);
});

test("lot size: the wrapper leaves the missing-middle benchmark and the caller's draws unchanged", () => {
  const p = lsParams();
  const before = new Map([...p].map(([k, v]) => [k, v.slice()]));
  const mm = () => runMissingMiddleBenchmark({ counties: [county()], reference: sameRef, treasury10y: 0.02, years, draws: D, params: p, minUnits: 2, maxUnits: 6, feesPerHome: [p.get("fees_per_unit_pa_now") ?? p.get("ls_fees_per_home")!] });
  const a = mm().stateTotalDraws.slice();
  run(p);
  const b = mm().stateTotalDraws;
  for (let d = 0; d < D; d++) assert.equal(a[d], b[d]);
  for (const [k, v] of before) assert.deepEqual(p.get(k), v, `${k} was modified`);
  assert.ok(!p.has("never_set") && p.get("mm_portland_rate_per_1000") === base.get("mm_portland_rate_per_1000"));
});

test("lot size: a per-county eligible share replaces the general one for that county only", () => {
  const p = lsParams();
  const c2 = county({ geoid: "48157", name: "Fort Bend" });
  const r = runMinLotSizeScenario({ counties: [county(), c2], reference: sameRef, treasury10y: 0.02, years, draws: D, params: p, eligibleShare: fill(0.4),
    eligibleShareByCounty: new Map([["48201", fill(0.2)]]) });
  const one = run(p, [county()], 0.2), two = run(p, [c2], 0.4);
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(r.countyTotalDraws![0]![d]! - one.countyTotalDraws![0]![d]!) < 1e-9);
    assert.ok(Math.abs(r.countyTotalDraws![1]![d]! - two.countyTotalDraws![0]![d]!) < 1e-9);
  }
});

test("lot size: with no reference room share, a county's lot-room draws do not rescale eligible lots", () => {
  const p = lsParams();
  const plain = run(p);
  const roomy = run(p, [county({ roomShareDraws: Float64Array.from({ length: D }, (_, d) => 0.3 + 0.6 * ((d % 7) / 7)) })]);
  for (let d = 0; d < D; d++) assert.equal(roomy.stateTotalDraws[d], plain.stateTotalDraws[d]);
});

test("lot size: the delay and the cap must be fixed values", () => {
  assert.throws(() => run(lsParams({ ls_delay_years: Float64Array.from({ length: D }, (_, d) => d % 2) })), /ls_delay_years must be fixed/);
  assert.throws(() => run(lsParams({ ls_max_homes_per_split_lot: Float64Array.from({ length: D }, (_, d) => 3 + (d % 2)) })), /ls_max_homes_per_split_lot must be fixed/);
});
