/**
 * Parking per home (F4 lever parking_per_home; D-373, D-383): the register's three checks, at function level over
 * varied inputs and through the real parking and missing-middle benchmarks.
 *   1. cap 0 equals the official parking figures (saved share is s and spaces built is R (1 − s), bit for bit);
 *   2. a cap at or above the requirement saves nothing;
 *   3. saving (and homes) never rise as the cap rises.
 * Also: saved lies in [0, R s]; saved + built = R; the formula matches the register's clamp form; the settings in
 * assumptions/levers/parking_cap.yaml match the code and the register.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters, runMissingMiddleBenchmark, runParkingBenchmark, validateAssumptions, type AssumptionFile, type CountyContext, type Draws } from "../../model/index.ts";
import { PARKING_CAP_OFFICIAL, PARKING_CAP_SETTINGS, parkingSavedShare, parkingSpacesBuilt, parkingSpacesSaved } from "../../model/src/parkingCap.ts";

// Seeded uniform stream (mulberry32) so the varied inputs are reproducible.
function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
// Inputs: R from 0 to 3 spaces, s from 0 to 1 (edges included), caps at the settings, at the market point, at R and random.
function cases(n: number, seed: number): { R: number; s: number; caps: number[] }[] {
  const u = rng(seed);
  const out: { R: number; s: number; caps: number[] }[] = [];
  for (let i = 0; i < n; i++) {
    const R = i % 17 === 0 ? 0 : 3 * u();
    const s = i % 13 === 0 ? 0 : i % 11 === 0 ? 1 : u();
    const caps = [...PARKING_CAP_SETTINGS, R * (1 - s), R, R + 0.25, 3 * u(), 3 * u(), 3 * u(), Infinity];
    out.push({ R, s, caps });
  }
  return out;
}
const CASES = cases(4000, 20261110);
// The register's form (levers/f4/levers_f4.yaml), written independently of the code under test.
const clampForm = (R: number, s: number, c: number) => Math.min(R * s, Math.max(0, R - Math.max(c, R * (1 - s))));
const tol = (x: number) => 1e-12 * Math.max(1, Math.abs(x));

test("check 1: cap 0 gives s and R (1 − s) exactly, the expressions of today's parking and market-parking runs", () => {
  assert.equal(PARKING_CAP_OFFICIAL, 0);
  for (const { R, s } of CASES) {
    assert.ok(Object.is(parkingSavedShare(R, s, 0), s), `R ${R} s ${s}`);
    assert.ok(Object.is(parkingSpacesBuilt(R, s, 0), R * (1 - s)), `R ${R} s ${s}`);
    assert.ok(Object.is(parkingSpacesSaved(R, s, 0), R * s), `R ${R} s ${s}`);
  }
});

test("check 2: a cap at or above the requirement saves nothing and builds the requirement", () => {
  for (const { R, s } of CASES) {
    for (const c of [R, R + 1e-9, R + 0.5, 2 * R + 1, Infinity]) {
      // With R = 0 the share is s (cap 0 keeps the official expression) but no space is saved.
      if (R > 0) assert.equal(parkingSavedShare(R, s, c), 0, `R ${R} s ${s} c ${c}`);
      assert.equal(parkingSpacesSaved(R, s, c), 0);
      assert.ok(Math.abs(parkingSpacesBuilt(R, s, c) - R) <= tol(R), `R ${R} s ${s} c ${c}`);
    }
  }
});

test("check 3: saving non-increasing and spaces built non-decreasing in the cap", () => {
  for (const { R, s, caps } of CASES) {
    const sorted = [...caps].sort((a, b) => a - b);
    for (let i = 1; i < sorted.length; i++) {
      assert.ok(parkingSavedShare(R, s, sorted[i]!) <= parkingSavedShare(R, s, sorted[i - 1]!), `R ${R} s ${s} caps ${sorted[i - 1]} ${sorted[i]}`);
      assert.ok(parkingSpacesBuilt(R, s, sorted[i]!) >= parkingSpacesBuilt(R, s, sorted[i - 1]!), `R ${R} s ${s} caps ${sorted[i - 1]} ${sorted[i]}`);
    }
  }
});

test("saved lies in [0, R s], matches the register's clamp form, and saved + built = R", () => {
  for (const { R, s, caps } of CASES) {
    for (const c of caps) {
      const saved = parkingSpacesSaved(R, s, c), built = parkingSpacesBuilt(R, s, c);
      assert.ok(saved >= 0 && saved <= R * s + tol(R), `R ${R} s ${s} c ${c}`);
      assert.ok(Math.abs(saved - clampForm(R, s, c)) <= tol(R), `R ${R} s ${s} c ${c}: ${saved} vs ${clampForm(R, s, c)}`);
      assert.ok(Math.abs(saved + built - R) <= tol(R), `R ${R} s ${s} c ${c}`);
      // The cap binds between builders' choice and the requirement: builders then build exactly the cap.
      if (c > R * (1 - s) && c < R) assert.ok(Math.abs(built - c) <= tol(c));
    }
  }
});

test("bad inputs are refused, not clamped", () => {
  assert.throws(() => parkingSavedShare(-1, 0.3, 0), /spaces required/);
  assert.throws(() => parkingSavedShare(Number.NaN, 0.3, 0), /spaces required/);
  assert.throws(() => parkingSavedShare(1.5, 1.2, 0), /share dropped/);
  assert.throws(() => parkingSpacesBuilt(1.5, 0.3, -0.5), /cap/);
  assert.throws(() => parkingSpacesBuilt(1.5, 0.3, Number.NaN), /cap/);
});

test("lever file validates; its settings and official value match the code and the register", () => {
  const file = parse(readFileSync("assumptions/levers/parking_cap.yaml", "utf8")) as AssumptionFile & { settings: { official: number; values: number[] } };
  assert.deepEqual(validateAssumptions(file, "parking_cap.yaml"), []);
  assert.deepEqual(file.settings.values, [...PARKING_CAP_SETTINGS]);
  assert.equal(file.settings.official, PARKING_CAP_OFFICIAL);
  assert.equal(file.parameters.find((p) => p.id === "pc_cap_spaces_per_home")!.value, PARKING_CAP_OFFICIAL);
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; settings: { official: number; values: number[] } }[] };
  const lever = reg.levers.find((l) => l.id === "parking_per_home")!;
  assert.deepEqual(lever.settings.values, [...PARKING_CAP_SETTINGS]);
  assert.equal(lever.settings.official, PARKING_CAP_OFFICIAL);
});

// Through the real benchmarks: the parking benchmark's saving is (capped parking cost) × parking_share_dropped ×
// (1 + soft), so a run with parking_share_dropped replaced by the cap's saved share is the capped run; the
// missing-middle market-parking run builds R × (1 − that share) spaces per home, the cap's spaces built.
const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 300;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 11);
const county: CountyContext = {
  geoid: "42003", name: "C", sfDetached: 100000, medianGrossRent: 1500, costScaler: 1, valuationPerUnit: 300000,
  medianValue: 400000, valuationMultiPerUnit: 200000, shareMultiUnit: 0.3, densityClass: "suburban",
};
const baseline = [years.map(() => new Float64Array(D).fill(1000))];
const fees = [params.get("fees_per_unit_pa_now")!];
const capped = (c: number): Draws => {
  const R = params.get("parking_spaces_required_per_unit")!, s = params.get("parking_share_dropped")!;
  const q = new Map(params);
  q.set("parking_share_dropped", Float64Array.from(s, (x, d) => parkingSavedShare(R[d]!, x, c)));
  return q;
};
const parking = (p: Draws) => runParkingBenchmark({ counties: [county], baselineCountyYear: baseline, years, draws: D, params: p, feesPerHome: fees }).stateTotalDraws;
const middle = (p: Draws) => runMissingMiddleBenchmark({ counties: [county], reference: { name: "Ref", medianGrossRent: 1500, medianValue: 400000, costScaler: 1 }, treasury10y: 0.043, years, draws: D, params: p, minUnits: 2, maxUnits: 4, feesPerHome: fees, marketParking: true }).stateTotalDraws;
const same = (a: Float64Array, b: Float64Array) => a.length === b.length && a.every((x, i) => Object.is(x, b[i]));

test("benchmarks: cap 0 is identical draw by draw to the official parking and market-parking runs", () => {
  assert.ok(same(parking(capped(0)), parking(params)));
  assert.ok(same(middle(capped(0)), middle(params)));
});

test("benchmarks: a cap at or above every draw's requirement gives zero parking homes and the minimums-kept middle run", () => {
  const cMax = Math.max(...params.get("parking_spaces_required_per_unit")!);
  for (const c of [2, cMax, 5]) {
    assert.ok(parking(capped(c)).every((x) => x === 0), `cap ${c}`);
  }
  const kept = runMissingMiddleBenchmark({ counties: [county], reference: { name: "Ref", medianGrossRent: 1500, medianValue: 400000, costScaler: 1 }, treasury10y: 0.043, years, draws: D, params, minUnits: 2, maxUnits: 4, feesPerHome: fees });
  assert.ok(same(middle(capped(cMax)), kept.stateTotalDraws));
});

test("benchmarks: homes non-increasing in the cap, draw by draw, across the settings and between them", () => {
  const caps = [...PARKING_CAP_SETTINGS, 0.25, 0.75, 1.05, 1.25, 1.5].sort((a, b) => a - b);
  const pk = caps.map((c) => parking(capped(c))), mm = caps.map((c) => middle(capped(c)));
  for (let i = 1; i < caps.length; i++) {
    for (let d = 0; d < D; d++) {
      assert.ok(pk[i]![d]! <= pk[i - 1]![d]! + 1e-9, `parking cap ${caps[i]} draw ${d}`);
      assert.ok(mm[i]![d]! <= mm[i - 1]![d]! + 1e-9, `middle cap ${caps[i]} draw ${d}`);
    }
  }
  // The partial caps bind on some draws: cap 1 saves less than no minimum somewhere, and more than cap 2 somewhere.
  const i1 = caps.indexOf(1), i0 = caps.indexOf(0), i2 = caps.indexOf(2);
  assert.ok(pk[i1]!.some((x, d) => x < pk[i0]![d]! - 1e-9));
  assert.ok(pk[i1]!.some((x, d) => x > pk[i2]![d]! + 1e-9));
});
