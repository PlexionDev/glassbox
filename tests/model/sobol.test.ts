/** Sobol indices (E-061): Saltelli design and Jansen estimators against functions with known indices. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { discreteChoice, inverseCdf, makeRng, normalCdf, sample, saltelliDesign, sobolIndices } from "../../model/index.ts";

/** Evaluate f on every row of a Saltelli design whose inputs are the uniforms mapped by `to`. */
function evaluate(k: number, N: number, seed: number, f: (x: number[]) => number, to: (u: number) => number) {
  const des = saltelliDesign(k, N, seed);
  const cols = Array.from({ length: k }, (_, i) => des.column(i));
  const out = new Float64Array(des.rows);
  for (let r = 0; r < des.rows; r++) out[r] = f(cols.map((c) => to(c[r]!)));
  return out;
}

test("Ishigami function: S1 and ST near their analytic values", () => {
  // f = sin x1 + 7 sin² x2 + 0.1 x3⁴ sin x1, x ~ U(−π, π): S1 = (0.314, 0.442, 0), ST = (0.558, 0.442, 0.244).
  const f = (x: number[]) => Math.sin(x[0]!) + 7 * Math.sin(x[1]!) ** 2 + 0.1 * x[2]! ** 4 * Math.sin(x[0]!);
  const N = 8192;
  const res = sobolIndices(evaluate(3, N, 7, f, (u) => -Math.PI + 2 * Math.PI * u), N, 3, { bootstrap: 200, seed: 3 });
  const S1 = [0.3139, 0.4424, 0], ST = [0.5576, 0.4424, 0.2437];
  res.indices.forEach((ix, i) => {
    assert.ok(Math.abs(ix.S1 - S1[i]!) < 0.05, `S1[${i}] ${ix.S1}`);
    assert.ok(Math.abs(ix.ST - ST[i]!) < 0.05, `ST[${i}] ${ix.ST}`);
    assert.ok(ix.ST_ci95[0] <= ix.ST && ix.ST <= ix.ST_ci95[1]);
  });
});

test("additive function: S1 = ST = squared coefficient shares; sum S1 ≈ 1", () => {
  const f = (x: number[]) => 1 * x[0]! + 2 * x[1]! + 3 * x[2]!;
  const N = 4096;
  const res = sobolIndices(evaluate(3, N, 11, f, (u) => u), N, 3, { bootstrap: 100 });
  const share = [1, 4, 9].map((c) => c / 14);
  res.indices.forEach((ix, i) => {
    assert.ok(Math.abs(ix.S1 - share[i]!) < 0.04, `S1[${i}]`);
    assert.ok(Math.abs(ix.ST - share[i]!) < 0.04, `ST[${i}]`);
  });
  assert.ok(Math.abs(res.indices.reduce((s, x) => s + x.S1, 0) - 1) < 0.05);
});

test("an input the output ignores gets S1 = ST = 0 exactly", () => {
  const f = (x: number[]) => x[0]! * x[1]!;
  const N = 512;
  const res = sobolIndices(evaluate(3, N, 5, f, (u) => u), N, 3, { bootstrap: 50 });
  assert.equal(res.indices[2]!.ST, 0);
  assert.ok(Math.abs(res.indices[2]!.S1) < 0.1);
});

test("same seed ⇒ identical indices", () => {
  const f = (x: number[]) => x[0]! + x[0]! * x[1]!;
  const a = sobolIndices(evaluate(2, 256, 9, f, (u) => u), 256, 2, { bootstrap: 50, seed: 2 });
  const b = sobolIndices(evaluate(2, 256, 9, f, (u) => u), 256, 2, { bootstrap: 50, seed: 2 });
  assert.deepEqual(a, b);
});

test("inverse CDF matches the sampler and discrete choices are equally likely", () => {
  const tri = { type: "triangular" as const, min: 0.25, mode: 0.65, max: 1.2 };
  const r1 = makeRng(4), r2 = makeRng(4);
  for (let i = 0; i < 100; i++) assert.equal(inverseCdf(tri, 0.65, r1()), sample(tri, 0.65, r2));
  assert.equal(inverseCdf({ type: "uniform", min: 2, max: 6 }, 4, 0.5), 4);
  assert.equal(inverseCdf({ type: "fixed" }, 3, 0.9), 3);
  const counts = [0, 0, 0];
  for (let i = 0; i < 3000; i++) counts[discreteChoice((i + 0.5) / 3000, 3)]!++;
  assert.deepEqual(counts, [1000, 1000, 1000]);
});

test("normal inputs map through the normal quantile (fee pool and insurance-trend draws, E-101/E-136)", () => {
  const n = { type: "normal" as const, mean: 1, sd: 2 };
  assert.equal(inverseCdf(n, 0, 0.5), 1);
  let last = -Infinity;
  for (const u of [0, 1e-9, 0.01, 0.2, 0.5, 0.8, 0.99, 1 - 1e-12]) {
    const x = inverseCdf(n, 0, u);
    assert.ok(Number.isFinite(x) && x > last);
    last = x;
    if (u > 0.001 && u < 0.999) assert.ok(Math.abs(normalCdf((x - 1) / 2) - u) < 1e-6);
  }
  assert.ok(inverseCdf(n, 0, 0) < inverseCdf(n, 0, 2 ** -32) && inverseCdf(n, 0, 0) > inverseCdf(n, 0, 2 ** -32) - 2 * 0.5);
  assert.throws(() => inverseCdf(n, 0, 1));
  assert.throws(() => inverseCdf({ type: "normal", mean: 0, sd: 0 }, 0, 0.5));
});
