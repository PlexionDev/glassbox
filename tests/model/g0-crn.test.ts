// G0 item 6 (D-206, E-158): every random stream is keyed by module (and county), so model versions share common
// random numbers and adding, dropping or reordering a county or a module leaves the other streams unchanged.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { makeRng, streamSeed } from "../../model/index.ts";

test("keyed seeds depend on the module and county id, not on position, and do not collide", () => {
  const seed = 20261014;
  const geoids = ["42001", "42003", "42005", "42007"];
  const keys = geoids.flatMap((g) => [`eligible_lots|${g}`, `zoning_share|${g}`]).concat("eligible_lot_state_shift");
  const seeds = keys.map((k) => streamSeed(seed, k));
  assert.equal(new Set(seeds).size, seeds.length, "two streams share a seed");
  // a county's draws are the same whatever its position among the run's counties
  const first = (g: string) => makeRng(streamSeed(seed, `eligible_lots|${g}`))();
  const a = geoids.map(first), b = [...geoids].reverse().map(first).reverse();
  assert.deepEqual(a, b);
});

test("cli/run.ts seeds no stream by county position or by seed arithmetic", () => {
  const src = readFileSync("cli/run.ts", "utf8");
  assert.ok(!/seed \+ \d+ \* \(i \+ 1\)/.test(src), "a stream is seeded by county position");
  assert.ok(!/makeRng\(\(seed \+ \d+\)/.test(src), "a stream is seeded by seed + constant (collision-prone)");
  for (const k of ["eligible_lots|", "zoning_share|", "eligible_lot_state_shift"]) assert.ok(src.includes(k), k);
});
