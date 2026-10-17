/** Manufactured homes placed (E-088): closed form, determinism, non-negativity, county split, inputs never changed. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { addDraws, placementDraws, range, splitByShare } from "../../model/index.ts";

const base = { shipmentsPerYear: 1800, ratio: { min: 0.55, mode: 0.65, max: 0.75 }, splitLogSd: 0.3 };

test("closed form with no spread: shipments × ratio × years", () => {
  const d = placementDraws({ shipmentsPerYear: 1800, ratio: { min: 0.6, mode: 0.6, max: 0.6 }, splitLogSd: 0 }, 5, 10, 42);
  for (const x of d) assert.ok(Math.abs(x - 1800 * 0.6 * 5) < 1e-9);
});

test("same seed gives the same draws; another seed differs; never negative; central near shipments × mode", () => {
  const a = placementDraws(base, 5, 4000, 7), b = placementDraws(base, 5, 4000, 7), c = placementDraws(base, 5, 4000, 8);
  assert.deepEqual(a, b);
  assert.notDeepEqual(a, c);
  assert.ok(a.every((x) => x >= 0));
  const p50 = range(a).p50;
  assert.ok(p50 > 1800 * 0.6 * 5 && p50 < 1800 * 0.7 * 5, `p50 ${p50}`);
});

test("no shipments, no placements; bad ratios refused", () => {
  assert.ok(placementDraws({ ...base, shipmentsPerYear: 0 }, 5, 50, 1).every((x) => x === 0));
  assert.throws(() => placementDraws({ ...base, ratio: { min: 0.7, mode: 0.6, max: 0.8 } }, 5, 5, 1));
  assert.throws(() => placementDraws({ ...base, splitLogSd: -1 }, 5, 5, 1));
});

test("county split sums to the state draw by draw", () => {
  const s = placementDraws(base, 5, 200, 3);
  const parts = splitByShare(s, [0.2, 0.5, 0.3, 0]);
  for (let d = 0; d < s.length; d++) assert.ok(Math.abs(parts.reduce((t, p) => t + p[d]!, 0) - s[d]!) < 1e-9);
  assert.ok(parts[3]!.every((x) => x === 0));
  assert.ok(splitByShare(s, [0, 0]).every((p) => p.every((x) => x === 0)));
});

test("the separate total reads the permit draws and leaves them unchanged", () => {
  const permits = Float64Array.from([100, 200, 300]);
  const copy = Float64Array.from(permits);
  const placed = Float64Array.from([5, 6, 7]);
  assert.deepEqual(Array.from(addDraws(permits, placed)), [105, 206, 307]);
  assert.deepEqual(permits, copy);
  assert.throws(() => addDraws(permits, Float64Array.from([1])));
});

test("a wider spread (small states, E-090) widens the range around the same centre; a ratio up to 1.0 lifts the top", () => {
  const narrow = range(placementDraws({ ...base, splitLogSd: 0.1 }, 5, 4000, 11)), wide = range(placementDraws({ ...base, splitLogSd: 0.29 }, 5, 4000, 11));
  assert.ok(wide.p90 / wide.p10 > narrow.p90 / narrow.p10);
  assert.ok(Math.abs(Math.log(wide.p50 / narrow.p50)) < 0.05);
  const up = range(placementDraws({ ...base, ratio: { ...base.ratio, max: 1 } }, 5, 4000, 11)), now = range(placementDraws(base, 5, 4000, 11));
  assert.ok(up.p90 > now.p90 && up.p10 >= now.p10 - 1e-9);
});
