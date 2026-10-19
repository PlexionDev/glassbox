// D-224 (E-166): the lognormal assumption distribution.
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { inverseCdf } from "../../model/src/sobol.ts";
import { makeRng, sample, type Distribution } from "../../model/src/rng.ts";
import { drawParameters } from "../../model/index.ts";

const LN: Distribution = { type: "lognormal", median: 0.57, sdlog: 0.55 };

test("lognormal: median exactly 0.57 (inverse CDF at 0.5) and log-sd 0.55 from draws", () => {
  assert.equal(inverseCdf(LN, 0.57, 0.5), 0.57);
  const rng = makeRng(20261017);
  const xs = Array.from({ length: 200000 }, () => Math.log(sample(LN, 0.57, rng) / 0.57));
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  const sd = Math.sqrt(xs.reduce((a, b) => a + (b - mean) ** 2, 0) / (xs.length - 1));
  assert.ok(Math.abs(mean) < 0.005, `log-mean ${mean}`);
  assert.ok(Math.abs(sd - 0.55) < 0.005, `log-sd ${sd}`);
  assert.ok(xs.every((x) => Number.isFinite(x)));
});

test("lognormal draws keep common random numbers: other parameters' draws are unchanged", () => {
  const file = (dist: Distribution) => ({ name: "t", version: "t-v1", parameters: [
    { id: "yield_dispersion", label: "s", value: 0.57, distribution: dist, units: "", source: "", rationale: "" },
    { id: "share_penciling_now", label: "p", value: 0.45, distribution: { type: "uniform", min: 0.3, max: 0.6 } as Distribution, units: "", source: "", rationale: "" }] });
  const a = drawParameters([file({ type: "triangular", min: 0.29, mode: 0.57, max: 2.0 })] as never, ["yield_dispersion", "share_penciling_now"], 500, 7);
  const b = drawParameters([file(LN)] as never, ["yield_dispersion", "share_penciling_now"], 500, 7);
  assert.deepEqual(a.get("share_penciling_now"), b.get("share_penciling_now"));
  assert.notDeepEqual(a.get("yield_dispersion"), b.get("yield_dispersion"));
});
