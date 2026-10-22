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

test("E-181: the district results (production path) allocate exactly as the scorer does, draw by draw", async () => {
  const { districtIncrements, e181Uniform } = await import("../../cli/district-increments.ts");
  const { range } = await import("../../model/index.ts");
  const draws = 300, seed = 42, county = "99001";
  // a different grid in every band, so a wrong band or class would show
  const bands = [0, 1, 2, 3, 4].map((b) => Array.from({ length: 101 }, (_, i) => (b - 2) * 0.3 + (-1.5 + (3 * i) / 100) * (1 + b / 4)));
  const parts = { "1": { all: 0.55 }, "2": { all: 0.3 }, "3": { all: 0.15 } };
  const cu = { class: "suburban", parts: { lower: parts, upper: {} } };
  const rng = makeRng(5);
  const yearDraws = Array.from({ length: 5 }, () => Float64Array.from({ length: draws }, () => 4 + 60 * rng()));
  const total = Float64Array.from({ length: draws }, (_, d) => yearDraws.reduce((t, y) => t + y[d]!, 0));
  const out = districtIncrements({
    shares: { lower: ["1", "2", "3"].map((district) => ({ district, parts: [{ county, share: 1 / 3, pop: 1 }] })), upper: [] },
    outside: { upper: new Map(), lower: new Map() }, exclude: [], draws,
    scenarios: [{ id: "adu_all_types", counties: [{ geoid: county }], countyYearDraws: [yearDraws], exclusionApplies: false }],
    allocation: { seed, kappa: () => 0, experiment: "E-181", e181: { counties: new Map([[county, cu as any]]), grids: (c: string) => (c === "suburban" ? bands : []) } },
  }) as any;
  // the scorer: candidateDraw over the same parts and mean shares, the production run's uniforms injected in order
  const task: Task = { key: "x", N: 0, m: [0.55, 0.3, 0.15], grid: "g", p: [1 / 3, 1 / 3, 1 / 3], zl: [0, 0], kp: 1, comps: null, test: [0, 1, 2] };
  const grids = Object.fromEntries(bands.map((g, b) => [`g|${b}`, g]));
  const dd = [0, 1, 2].map(() => new Float64Array(draws));
  for (let d = 0; d < draws; d++) {
    const us = ["1", "2", "3"].map((x) => e181Uniform(seed, "lower", county, "all", x, d));
    let i = 0;
    candidateDraw(task, total[d]!, grids, () => us[i++]!).forEach((y, j) => { dd[j]![d] = y; });
  }
  const r = (x: Float64Array) => { const q = range(x); return { p10: Math.round(q.p10), p50: Math.round(q.p50), p90: Math.round(q.p90) }; };
  for (let j = 0; j < 3; j++) assert.deepEqual(out.lower[j].homes_added_five_year.adu_all_types.homes_added_five_year, r(dd[j]!));
  assert.equal(out.allocation_uncertainty.experiment, "E-181");
  assert.ok(Object.values(out.allocation_uncertainty.districts_sum_to_county_per_draw).every(Boolean));
  assert.ok(Object.values(out.checks.districts_sum_to_state_per_draw).every(Boolean));
});

test("E-181: D-229 components in production are the scorer's componentSplit with the run's reach-share masses", async () => {
  const { e181Components } = await import("../../cli/district-increments.ts");
  const { componentSplit } = await import("../../cli/district-split-e181.ts");
  const table = { a: { out: 0.4 }, b: { out: 0.2, in: 0.1 }, c: { in: 0.3 } };
  assert.deepEqual(e181Components(table, "excluded", 0.7), [{ comp: "out", districts: ["a", "b"], m: [0.4, 0.2], mass: 1 }]);
  const cs = e181Components(table, "split", 0.7);
  assert.deepEqual(cs.map((c) => [c.comp, c.districts, c.mass]), [["out", ["a", "b"], 0.7], ["in", ["b", "c"], 1 - 0.7]]);
  assert.deepEqual(e181Components(table, "all", 0.7)[0]!.m.map((x) => Math.round(x * 1e9) / 1e9), [0.4, 0.3, 0.3]);
  const g = [spread, spread, spread, spread, spread];
  const y = componentSplit(100, [0.4, 0.2, 0.1, 0.3], [{ idx: [0, 1], mass: 0.7 }, { idx: [2, 3], mass: 0.3 }], g, [0.1, 0.9, 0.5, 0.2]);
  assert.ok(Math.abs(y[0]! + y[1]! - 70) < 1e-9 && Math.abs(y[2]! + y[3]! - 30) < 1e-9);
});

test("E-181: the production inputs carry the scorer's constants, and Pennsylvania's basis places are its components", async () => {
  const { readFileSync } = await import("node:fs");
  const pa = JSON.parse(readFileSync("validation/district_allocation_e181/42.json", "utf8"));
  const res = JSON.parse(readFileSync("validation/district_allocation_e181.json", "utf8"));
  assert.equal(pa.spread, res.constants.spread);
  assert.deepEqual(pa.band_edges, res.constants.band_edges);
  assert.deepEqual(pa.band_edges, BAND_EDGES);
  for (const c of ["rural", "suburban", "urban", "all"]) assert.equal(pa.grids[c].length, 5);
  for (const ch of ["lower", "upper"]) {
    const alg = Object.values(pa.counties["42003"].parts[ch]) as any[];
    assert.ok(alg.some((x) => x.in > 0) && alg.some((x) => x.out > 0) && alg.every((x) => x.all === undefined));
    assert.ok(Math.abs(alg.reduce((t, x) => t + (x.in ?? 0) + (x.out ?? 0), 0) - 1) < 1e-6);
  }
});
