/** Eligible lots: parcel counts, national estimate with validated errors, rowhouse-dominant ranges. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { eligibleLots, range } from "../../model/index.ts";

const s = { k: 0.93, looLogErrors: [-0.09, -0.03, 0, 0.02, 0.05], attachedDominantThreshold: 0.5, attachedDominantFactor: { min: 0.46, max: 1 } };

test("parcel counts are used directly (high confidence), on the ACS basis", () => {
  const e = eligibleLots({ acsDetached: 100000, attachedShare: 0.1, parcelCount: 93000 }, s, 100, 1);
  assert.equal(e.confidence, "high");
  assert.ok(e.draws.every((x) => Math.abs(x - 100000) < 1e-6));
});

test("national estimate draws only from the validated errors (medium)", () => {
  const e = eligibleLots({ acsDetached: 100000, attachedShare: 0.2 }, s, 5000, 2);
  assert.equal(e.confidence, "medium");
  const allowed = new Set(s.looLogErrors.map((x) => Math.round(100000 * Math.exp(x))));
  assert.ok([...e.draws].every((x) => allowed.has(Math.round(x))));
  const r = range(e.draws);
  assert.ok(r.p10 < 100000 && r.p90 > 100000);
});

test("rowhouse-dominant counties get the wide range and a low label", () => {
  const e = eligibleLots({ acsDetached: 60000, attachedShare: 0.87 }, s, 5000, 3);
  assert.equal(e.confidence, "low");
  assert.ok(Math.min(...e.draws) >= 0.46 * 60000 - 1e-6 && Math.max(...e.draws) <= 60000 + 1e-6);
});

test("same seed gives identical draws", () => {
  const a = eligibleLots({ acsDetached: 5000, attachedShare: 0.1 }, s, 50, 9).draws;
  const b = eligibleLots({ acsDetached: 5000, attachedShare: 0.1 }, s, 50, 9).draws;
  assert.deepEqual(a, b);
});

import { zoningShare } from "../../model/index.ts";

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
  assert.equal(borrowed.basis, "borrowed from sibling counties");
  assert.ok(Math.min(...borrowed.draws) <= 0.53 && Math.max(...borrowed.draws) >= 0.8);
  assert.throws(() => zoningShare("42999", [], 10, 3), /sibling/);
});
