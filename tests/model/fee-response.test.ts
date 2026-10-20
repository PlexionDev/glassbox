// D-230: the fee scenario's implied response is published as the median over the draws; the central-input value is a
// diagnostic. Both come from one formula (cli/fee-response.ts).
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { impliedResponse } from "../../cli/fee-response.ts";

const base = { valuation: 250000, feeBefore: 50000, cut: 0.5, softCostShare: 0.2, landShare: 0.2, sharePencilingNow: 0.45, sigma: 0.57 };

test("draws pinned at the stated central values reproduce the central-input diagnostic exactly", () => {
  const central = impliedResponse(base);
  const draws = Array.from({ length: 50 }, () => impliedResponse({ ...base }));
  assert.ok(draws.every((x) => x === central));
});

test("a wider spread of returns lowers the response (the σ median above its mode lowers the published figure)", () => {
  assert.ok(impliedResponse({ ...base, sigma: 0.89 }) < impliedResponse(base));
});

test("run.ts computes the published draws and the diagnostic with the same function", () => {
  const src = readFileSync("cli/run.ts", "utf8");
  assert.match(src, /const impliedResponse = responseAt\(sv\("soft_cost_share"\), sv\("land_share_of_cost"\), sv\("share_penciling_now"\), sv\("yield_dispersion"\)\)/);
  assert.match(src, /range\(Float64Array\.from\(\{ length: draws \}, \(_, d\) => responseAt\(dSoft\[d\]!, dLand\[d\]!, dPn\[d\]!, dSig\[d\]!\)\)\)/);
});
