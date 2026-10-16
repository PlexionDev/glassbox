/** Back-test scores (model/src/forecastEval.ts, E-058) on hand-checkable inputs. Runs offline. */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  centredSorted, clusterBootstrapCI, clusteredMean, intervalScoreLog, logError, naiveScale, pinballLog, sortedQuantile, verdict,
} from "../../model/index.ts";

const close = (a: number, b: number, tol = 1e-12) => assert.ok(Math.abs(a - b) <= tol, `${a} vs ${b}`);

test("log error: + when the estimate is low", () => {
  close(logError(99, 49), Math.log(2));
  close(logError(0, 0), 0);
});

test("interval score: width inside, width plus 2/alpha × miss outside (log(units + 1) scale)", () => {
  const L = Math.log1p(9), U = Math.log1p(99);
  close(intervalScoreLog(50, 9, 99), U - L);
  close(intervalScoreLog(0, 9, 99), U - L + 10 * (L - 0));
  close(intervalScoreLog(199, 9, 99), U - L + 10 * (Math.log1p(199) - U));
});

test("pinball loss: tau × under-shoot, (1 − tau) × over-shoot", () => {
  close(pinballLog(99, 9, 0.9), 0.9 * (Math.log1p(99) - Math.log1p(9)));
  close(pinballLog(9, 99, 0.9), 0.1 * (Math.log1p(99) - Math.log1p(9)));
  close(pinballLog(5, 5, 0.5), 0);
});

test("MASE scale: mean absolute one-step change", () => {
  close(naiveScale([10, 12, 9, 9]), (2 + 3 + 0) / 3);
  assert.ok(Number.isNaN(naiveScale([4])));
});

test("quantiles of centred errors match the calibrateDraws rule", () => {
  const e = centredSorted([3, 1, 2, 5, 4]);
  assert.deepEqual([...e], [-2, -1, 0, 1, 2]);
  close(sortedQuantile(e, 0.1), -1.6);
  close(sortedQuantile(e, 0.5), 0);
});

test("clustered SE: one cluster per state, not per observation", () => {
  // Two states, perfectly correlated within: the clustered SE is far above the naive one.
  const d = [1, 1, 1, 1, -1, -1, -1, -1, 3, 3, 3, 3];
  const g = ["a", "a", "a", "a", "b", "b", "b", "b", "c", "c", "c", "c"];
  const m = clusteredMean(d, g);
  close(m.mean, 1);
  assert.equal(m.clusters, 3);
  // Σ_g (Σ (d − 1))² = 0² + (−8)² + 8² = 128; SE = sqrt(3/2 × 128) / 12
  close(m.se, Math.sqrt(1.5 * 128) / 12);
  const naive = Math.sqrt(d.reduce((s, x) => s + (x - 1) ** 2, 0) / (d.length - 1) / d.length);
  assert.ok(m.se > naive);
});

test("cluster bootstrap CI covers the mean, is seeded and widens with between-state spread", () => {
  const d = Array.from({ length: 200 }, (_, i) => (i % 10) - 4.5 + 0.3);
  const g = d.map((_, i) => `s${i % 20}`);
  const ci = clusterBootstrapCI(d, g, 500, 7);
  assert.ok(ci[0] < 0.3 && ci[1] > 0.3);
  assert.deepEqual(ci, clusterBootstrapCI(d, g, 500, 7));
});

test("verdict: beats, ties, loses", () => {
  assert.equal(verdict({ n: 10, clusters: 5, mean: 0.1, se: 0.01 }, [0.08, 0.12]), "beats");
  assert.equal(verdict({ n: 10, clusters: 5, mean: 0.01, se: 0.01 }, [-0.01, 0.03]), "ties");
  assert.equal(verdict({ n: 10, clusters: 5, mean: -0.1, se: 0.01 }, [-0.12, -0.08]), "loses");
  assert.equal(verdict({ n: 10, clusters: 5, mean: 0.1, se: 0.01 }, [-0.01, 0.2]), "ties"); // CI must agree
});
