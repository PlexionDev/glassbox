/** Eligible lots v2: parcel counts, class-specific validated errors, special cases, lot room, zoning. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { densityClass, eligibleLots, range, roomShareCentral, zoningShare, type EligibilitySettings } from "../../model/index.ts";

const s: EligibilitySettings = {
  kByClass: { rural: 0.935, suburban: 0.935, urban: 0.935 },
  suburbanFrom: 75,
  urbanFrom: 750,
  lotErrorsByClass: { rural: [-0.1, -0.03, 0, 0.02, 0.09], suburban: [-0.05, 0, 0.03], urban: [-0.4, -0.35, 0.03, 0.05] },
  attachedDominantThreshold: 0.5,
  denseCoreSfdShare: 0.1,
  specialCaseFactor: { min: 0.02, max: 1 },
  roomCoefficients: [5.75, -0.366, -5.06],
  roomErrorsByClass: { rural: [-0.02, 0.01], suburban: [-0.03, 0.02], urban: [-0.7, 0.02] },
};
const county = (over = {}) => ({ acsDetached: 100000, housingUnits: 150000, attachedShare: 0.1, density: 300, pre1940: 0.2, ...over });

test("density classes follow the configured boundaries", () => {
  assert.equal(densityClass(20, s), "rural");
  assert.equal(densityClass(75, s), "suburban");
  assert.equal(densityClass(5000, s), "urban");
});

test("parcel counts are used directly on the ACS basis (high, or medium in urban/special places)", () => {
  const e = eligibleLots(county({ parcelCount: 93500 }), s, 100, 1);
  assert.equal(e.confidence, "high");
  assert.ok(e.draws.every((x) => Math.abs(x - 100000) < 1e-6));
  assert.equal(eligibleLots(county({ parcelCount: 93500, density: 2000 }), s, 10, 1).confidence, "medium");
});

test("national estimate draws only from its own class's validated errors", () => {
  const e = eligibleLots(county({ density: 30 }), s, 5000, 2);
  assert.equal(e.confidence, "medium");
  assert.equal(e.densityClass, "rural");
  const allowed = new Set(s.lotErrorsByClass.rural.map((x) => Math.round(100000 * Math.exp(x))));
  assert.ok([...e.draws].every((x) => allowed.has(Math.round(x))));
});

test("urban counties are low confidence and keep the big misses in their range", () => {
  const e = eligibleLots(county({ density: 2000 }), s, 5000, 3);
  assert.equal(e.confidence, "low");
  assert.ok(range(e.draws).p10 < 0.75 * 100000);
});

test("rowhouse-dominant and dense-core counties get the wide range", () => {
  const row = eligibleLots(county({ attachedShare: 0.87, density: 5000 }), s, 5000, 4);
  const core = eligibleLots(county({ acsDetached: 9000, housingUnits: 900000, density: 40000 }), s, 5000, 5);
  for (const e of [row, core]) {
    assert.equal(e.confidence, "low");
    assert.ok(Math.min(...e.draws) >= 0.02 * e.draws[0]! / 1e9); // sanity: non-negative
  }
  assert.ok(Math.max(...core.draws) <= 9000 + 1e-6 && Math.min(...core.draws) >= 0.02 * 9000 - 1e-6);
});

test("lot room falls with density and older housing, stays within 0–1", () => {
  const b = s.roomCoefficients;
  assert.ok(roomShareCentral(30, 0.1, b) > roomShareCentral(3000, 0.1, b));
  assert.ok(roomShareCentral(300, 0.05, b) > roomShareCentral(300, 0.5, b));
  const e = eligibleLots(county({ density: 2000 }), s, 2000, 6);
  assert.ok(e.roomShare.every((x) => x >= 0 && x <= 1));
});

test("same seed gives identical draws", () => {
  const a = eligibleLots(county(), s, 50, 9);
  const b2 = eligibleLots(county(), s, 50, 9);
  assert.deepEqual(a.draws, b2.draws);
  assert.deepEqual(a.roomShare, b2.roomShare);
});

test("zoning share: own layer stays within its bounds; borrowed draws span the siblings", () => {
  const sib = [
    { geoid: "42133", share: 0.527, low: 0.526, high: 0.529 },
    { geoid: "42017", share: 0.838, low: 0.724, high: 0.86 },
    { geoid: "42101", share: 0.713, low: 0.713, high: 0.713 },
  ];
  const own = zoningShare("42133", sib, 1000, 1);
  assert.equal(own.basis, "own zoning layer");
  assert.ok(own.draws.every((x) => x >= 0.526 && x <= 0.529));
  const borrowed = zoningShare("42999", sib, 3000, 2);
  assert.ok(Math.min(...borrowed.draws) <= 0.53 && Math.max(...borrowed.draws) >= 0.8);
  assert.throws(() => zoningShare("42999", [], 10, 3), /sibling/);
});

test("borrowed zoning (D-057): sibling median plus observed errors, low confidence; own layer stays high", () => {
  const sib = [{ geoid: "A", share: 0.6, low: 0.6, high: 0.6 }, { geoid: "B", share: 0.8, low: 0.8, high: 0.8 }];
  const own = zoningShare("A", sib, 200, 1, [0.3, -0.3]);
  assert.equal(own.confidence, "high");
  assert.ok(own.draws.every((x) => x === 0.6));
  const borrowed = zoningShare("Z", sib, 2000, 1, [0.3, -0.3]);
  assert.equal(borrowed.confidence, "low");
  const vals = new Set(Array.from(borrowed.draws, (x) => Math.round(x * 100) / 100));
  assert.deepEqual([...vals].sort(), [0.4, 1]); // median 0.7 ± 0.3, clipped to [0, 1]
});

test("E-119 state pooling: zero shift and variance draws only the within-state errors", () => {
  const within = { rural: [-0.05, 0, 0.04], suburban: [0], urban: [0] };
  const e = eligibleLots(county({ density: 30 }), { ...s, statePooling: { shift: 0, variance: 0, withinErrorsByClass: within } }, 2000, 6);
  const allowed = new Set(within.rural.map((x) => Math.round(100000 * Math.exp(x))));
  assert.ok([...e.draws].every((x) => allowed.has(Math.round(x))));
});

test("E-119 state pooling: the shift moves the median and the between-state variance widens the range", () => {
  const within = { rural: [0], suburban: [0], urban: [0] };
  const base = { ...s, statePooling: { shift: 0.1, variance: 0, withinErrorsByClass: within } };
  assert.ok([...eligibleLots(county({ density: 30 }), base, 100, 7).draws].every((x) => Math.abs(x - 100000 * Math.exp(0.1)) < 1e-6));
  const wide = eligibleLots(county({ density: 30 }), { ...s, statePooling: { shift: 0, variance: 0.01, withinErrorsByClass: within } }, 20000, 8);
  const r = range(wide.draws);
  // log(p90 / p10) of a normal with sd 0.1 is 2 x 1.2816 x 0.1
  assert.ok(Math.abs(Math.log(r.p90 / r.p10) - 0.2563) < 0.02, String(Math.log(r.p90 / r.p10)));
  assert.ok(Math.abs(Math.log(r.p50 / 100000)) < 0.01);
});

test("E-119 amendment: a shared state draw moves every county together", () => {
  const within = { rural: [0], suburban: [0], urban: [0] };
  const z = new Float64Array([1, -1, 0.5]);
  const sp = { shift: 0, variance: 0.04, withinErrorsByClass: within, z };
  const a = eligibleLots(county({ density: 30 }), { ...s, statePooling: sp }, 3, 9);
  const b = eligibleLots(county({ density: 30, acsDetached: 50000 }), { ...s, statePooling: sp }, 3, 10);
  for (let d = 0; d < 3; d++) {
    assert.ok(Math.abs(a.draws[d]! - 100000 * Math.exp(0.2 * z[d]!)) < 1e-6);
    assert.ok(Math.abs(b.draws[d]! / a.draws[d]! - 0.5) < 1e-9);
  }
});
