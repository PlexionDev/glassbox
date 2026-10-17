/**
 * Bill scenario inputs (D-093): municipal exclusions (reformReach) and market parking for missing-middle buildings.
 * With neither set, every scenario is identical draw by draw; with them, outputs move only in the expected direction.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  drawParameters,
  reformReach,
  runAduBenchmark,
  runFeeBenchmark,
  runMissingMiddleBenchmark,
  runParkingBenchmark,
  type AssumptionFile,
  type CountyContext,
} from "../../model/index.ts";

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 400;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 7);
const county = (over: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "42003", name: "C", sfDetached: 100000, medianGrossRent: 1500, costScaler: 1, valuationPerUnit: 300000,
  medianValue: 400000, valuationMultiPerUnit: 200000, shareMultiUnit: 0.3, densityClass: "suburban", ...over,
});
const calibration = (["rural", "suburban", "urban"] as const).map((t) => ({ densityClass: t, permits: 300, sfDetached: 100000, medianGrossRent: 2000, medianValue: 250000, costScaler: 1, treasury10y: 0.043 }));
const baseline = [years.map(() => new Float64Array(D).fill(1000))];
const portland = { name: "Ref", medianGrossRent: 1500, medianValue: 400000, costScaler: 1 };

const runs = (c: CountyContext, marketParking?: boolean) => ({
  adu: runAduBenchmark({ counties: [c], reference: { name: "R", medianGrossRent: 2000 }, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration }),
  middle: runMissingMiddleBenchmark({ counties: [c], reference: portland, treasury10y: 0.043, years, draws: D, params, minUnits: 2, maxUnits: 4, feesPerHome: [params.get("fees_per_unit_pa_now")!], ...(marketParking === undefined ? {} : { marketParking }) }),
  parking: runParkingBenchmark({ counties: [c], baselineCountyYear: baseline, years, draws: D, params, feesPerHome: [params.get("fees_per_unit_pa_now")!] }),
  fees: runFeeBenchmark({ counties: [c], baselineCountyYear: baseline, years, draws: D, params, feeBeforePerUnit: 50000, cutShare: 0.5 }),
});
const same = (a: Float64Array, b: Float64Array) => a.length === b.length && a.every((x, i) => Object.is(x, b[i]));

test("reach: a place that is its county drops it; a place inside one scales it; shares come from the counts", () => {
  const r = reformReach([
    { place: "4260000", county: "42101", placeSfDetached: 63292, countySfDetached: 63292, placeHousingUnits: 748270, countyHousingUnits: 748270 },
    { place: "4261000", county: "42003", placeSfDetached: 70572, countySfDetached: 373731, placeHousingUnits: 161908, countyHousingUnits: 606827 },
  ]);
  assert.deepEqual(r.get("42101"), { lots: 0, units: 0, places: ["4260000"] });
  assert.ok(Math.abs(r.get("42003")!.lots - (1 - 70572 / 373731)) < 1e-12);
  assert.ok(Math.abs(r.get("42003")!.units - (1 - 161908 / 606827)) < 1e-12);
  assert.throws(() => reformReach([{ place: "4261000", county: "36003", placeSfDetached: 1, countySfDetached: 2, placeHousingUnits: 1, countyHousingUnits: 2 }]));
  assert.throws(() => reformReach([{ place: "4261000", county: "42003", placeSfDetached: 1, countySfDetached: 0, placeHousingUnits: 1, countyHousingUnits: 2 }]));
  // A place larger than its county (wrong pairing) is refused, not clamped; a place listed under two counties too.
  assert.throws(() => reformReach([{ place: "4261000", county: "42005", placeSfDetached: 70572, countySfDetached: 30000, placeHousingUnits: 161908, countyHousingUnits: 300000 }]), /larger than its county/);
  const pgh = { place: "4261000", placeSfDetached: 1, countySfDetached: 10, placeHousingUnits: 1, countyHousingUnits: 10 };
  assert.throws(() => reformReach([{ ...pgh, county: "42003" }, { ...pgh, county: "42005" }]), /listed twice/);
});

test("no exclusion and no parking change: every scenario identical draw by draw (reach 1 = none; marketParking false = omitted)", () => {
  const a = runs(county()), b = runs(county({ reformReach: { lots: 1, units: 1 } }), false);
  for (const k of ["adu", "middle", "parking", "fees"] as const) assert.ok(same(a[k].stateTotalDraws, b[k].stateTotalDraws), k);
});

test("reach scales lot-based scenarios by lots and cost-change scenarios by homes; 0 removes the county", () => {
  const a = runs(county()), h = runs(county({ reformReach: { lots: 0.5, units: 0.25 } })), z = runs(county({ reformReach: { lots: 0, units: 0 } }));
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(h.adu.stateTotalDraws[d]! - 0.5 * a.adu.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(h.middle.stateTotalDraws[d]! - 0.5 * a.middle.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(h.parking.stateTotalDraws[d]! - 0.25 * a.parking.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(h.fees.stateTotalDraws[d]! - 0.25 * a.fees.stateTotalDraws[d]!) < 1e-6);
  }
  for (const k of ["adu", "middle", "parking", "fees"] as const) assert.equal(z[k].state.total.p90, 0, k);
});

test("market parking for missing middle never lowers output, and equals the requirement when builders drop none", () => {
  const req = runs(county()).middle, mkt = runs(county(), true).middle;
  for (let d = 0; d < D; d++) assert.ok(mkt.stateTotalDraws[d]! >= req.stateTotalDraws[d]! - 1e-9);
  assert.ok(mkt.state.total.p50 > req.state.total.p50);
  const none = new Map(params); none.set("parking_share_dropped", new Float64Array(D));
  const m0 = runMissingMiddleBenchmark({ counties: [county()], reference: portland, treasury10y: 0.043, years, draws: D, params: none, minUnits: 2, maxUnits: 4, feesPerHome: [params.get("fees_per_unit_pa_now")!], marketParking: true });
  const r0 = runMissingMiddleBenchmark({ counties: [county()], reference: portland, treasury10y: 0.043, years, draws: D, params: none, minUnits: 2, maxUnits: 4, feesPerHome: [params.get("fees_per_unit_pa_now")!] });
  assert.ok(same(m0.stateTotalDraws, r0.stateTotalDraws));
});
