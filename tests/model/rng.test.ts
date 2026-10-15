/** Seeded generator and distribution samplers. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { makeRng, sample } from "../../model/index.ts";
import { mean, oddsAtLeast, quantile, range } from "../../model/index.ts";

test("generator is reproducible and in [0, 1)", () => {
  const a = makeRng(42), b = makeRng(42);
  for (let i = 0; i < 1000; i++) {
    const x = a();
    assert.equal(x, b());
    assert.ok(x >= 0 && x < 1);
  }
});

test("samplers hit their target moments", () => {
  const rng = makeRng(1);
  const n = 50000;
  const u = Array.from({ length: n }, () => sample({ type: "uniform", min: 2, max: 4 }, 3, rng));
  assert.ok(Math.abs(mean(u) - 3) < 0.02 && Math.min(...u) >= 2 && Math.max(...u) <= 4);
  const t = Array.from({ length: n }, () => sample({ type: "triangular", min: 0, mode: 1, max: 5 }, 1, rng));
  assert.ok(Math.abs(mean(t) - 2) < 0.03); // (0 + 1 + 5) / 3
  const g = Array.from({ length: n }, () => sample({ type: "normal", mean: 10, sd: 2 }, 10, rng));
  assert.ok(Math.abs(mean(g) - 10) < 0.05);
  assert.equal(sample({ type: "fixed" }, 7, rng), 7);
});

test("quantiles, ranges and odds", () => {
  const xs = Float64Array.from({ length: 101 }, (_, i) => i);
  assert.equal(quantile(xs, 0.5), 50);
  assert.deepEqual(range([...xs].reverse()), { p10: 10, p50: 50, p90: 90 });
  assert.equal(oddsAtLeast(xs, 90), 11 / 101);
});
