import { test } from "node:test";
import assert from "node:assert/strict";
import { makeRng } from "../../model/index.ts";
import { band, BAND_EDGES, gridAt, residualSplit } from "../../cli/district-split-e181.ts";
import { benchmarkDraw, candidateDraw, quantiles, type Task } from "../../cli/district-allocation-e181.ts";

const flat = (v: number) => Array.from({ length: 101 }, () => v);
const spread = Array.from({ length: 101 }, (_, i) => -2 + (4 * i) / 100);

test("E-181 split: parts add to the county total in every draw, and none is negative", () => {
  const rng = makeRng(7);
  const m = [0.5, 0.3, 0.15, 0.05, 0];
  for (let d = 0; d < 500; d++) {
    const T = 1 + rng() * 300;
    const y = residualSplit(T, m, [spread, spread, spread, spread, spread], m.map(() => rng()));
    assert.ok(Math.abs(y.reduce((a, x) => a + x, 0) - T) < 1e-9 * T);
    assert.ok(y.every((x) => x >= 0));
  }
});

test("E-181 split: zero errors give the mean shares; T <= 0 and single parts are shared by m", () => {
  const m = [2, 1, 1];
  const y = residualSplit(40, m, [flat(0), flat(0), flat(0), flat(0), flat(0)], [0.3, 0.6, 0.9]);
  assert.deepEqual(y.map((x) => Math.round(x * 1e9) / 1e9), [20, 10, 10]);
  assert.deepEqual(residualSplit(-4, m, [], []), [-2, -1, -1]);
  assert.deepEqual(residualSplit(7, [3], [], []), [7]);
});

test("E-181 split: a part with few expected homes can get none", () => {
  const rng = makeRng(3);
  let zeros = 0;
  for (let d = 0; d < 1000; d++) zeros += residualSplit(100, [0.99, 0.01], [spread, spread, spread, spread, spread], [rng(), rng()])[1] === 0 ? 1 : 0;
  assert.ok(zeros > 100);
});

test("E-181 grids and bands: grid read by position, bands match the Python scorer", async () => {
  assert.equal(gridAt(spread, 0), -2);
  assert.ok(Math.abs(gridAt(spread, 0.5) - 0) < 1e-12);
  assert.deepEqual([0, 0.99, 1, 4.9, 5, 25, 124, 125, 1e6].map(band), [0, 0, 1, 1, 2, 3, 3, 4, 4]);
  const { readFileSync } = await import("node:fs");
  const py = readFileSync("pipeline/district_allocation_e181.py", "utf8");
  assert.ok(py.includes(`BAND_EDGES = (${BAND_EDGES.join(", ")})`));
});

test("E-181 scorer: both methods keep the county total and the D-229 component masses in every draw", () => {
  const grids: Record<string, number[]> = Object.fromEntries([0, 1, 2, 3, 4].map((b) => [`g|${b}`, spread]));
  const t: Task = { key: "k", N: 120, m: [0.4, 0.3, 0.2, 0.1], grid: "g", p: [0.25, 0.25, 0.25, 0.25], zl: [0.6, -0.9], kp: 5,
    comps: [[0, 1, 2], [3]], test: [0, 3] };
  const rng = makeRng(11);
  for (let d = 0; d < 300; d++) {
    const c = candidateDraw(t, t.N, grids, rng), b = benchmarkDraw(t, t.N, rng);
    assert.ok(Math.abs(c.reduce((a, x) => a + x, 0) - 120) < 1e-9);
    assert.ok(Math.abs(b.reduce((a, x) => a + x, 0) - 120) < 1e-9);
    assert.ok(Math.abs(c[3]! - 12) < 1e-9); // inside component: mass 0.1 of the candidate's shares
    assert.ok(Math.abs(b[3]! - 30) < 1e-9); // and 0.25 of the benchmark's
  }
  assert.deepEqual(quantiles(Float64Array.from([5, 1, 3, 2, 4])), [1.4, 2, 3, 4, 4.6]);
});
