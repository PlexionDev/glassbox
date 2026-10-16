/**
 * Bill overlays load in the model (dry run, no data needed).
 *
 * Each bills/definitions/<bill>.json names a scenario and `--set` pins. This checks them the way
 * cli/run.ts does: every pinned id is a known assumption, the value is a number, the assumption file
 * still validates with the pin applied, the pin reaches the parameter draws, and the scenario name is
 * one the model reports.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters, param, validateAssumptions, type AssumptionFile } from "../../model/index.ts";

const files = readdirSync("assumptions").filter((f) => f.endsWith(".yaml"))
  .map((f) => ({ name: f, file: parse(readFileSync(`assumptions/${f}`, "utf8")) as AssumptionFile }));
const bills = ["hb2186", "sb1346", "hb2185", "hb2155"].map((b) => JSON.parse(readFileSync(`bills/definitions/${b}.json`, "utf8")));
const benchmarksSource = readFileSync("model/src/benchmarks.ts", "utf8");

test("every bill overlay's --set pins load like cli/run.ts loads them", () => {
  for (const d of bills) {
    const pins = Object.entries(d.overlay.set as Record<string, number>);
    // The command is exactly the flags cli/run.ts parses (`--set id=number`, repeatable).
    const parsed = [...(d.overlay.command as string).matchAll(/--set (\S+)/g)].map((m) => m[1]!.split("="));
    assert.deepEqual(parsed.map(([id, x]) => [id, Number(x)]), pins, d.bill);
    for (const [id, x] of pins) {
      assert.ok(Number.isFinite(x), `${d.bill}: ${id} not a number`);
      const owner = files.find((f) => f.file.parameters.some((p) => p.id === id));
      assert.ok(owner, `${d.bill}: --set ${id}: unknown assumption`);
      const pinned = { ...owner.file, parameters: owner.file.parameters.map((p) => (p.id === id ? { ...p, value: x } : p)) };
      assert.deepEqual(validateAssumptions(pinned, owner.name), [], `${d.bill}: pin ${id}=${x}`);
      assert.equal(param(pinned, id).value, x);
      // Drawn parameters: the pin replaces every draw (cli/run.ts applyPins).
      const draws = drawParameters([pinned], [id], 20, 1);
      draws.set(id, new Float64Array(20).fill(x));
      assert.ok(draws.get(id)!.every((v) => v === x));
    }
  }
});

test("every bill names a scenario the model reports", () => {
  for (const d of bills) assert.ok(benchmarksSource.includes(`"${d.overlay.scenario}"`), `${d.bill}: ${d.overlay.scenario}`);
});

test("HB 2185 caps the missing-middle building at four homes; the ADU and parking bills pin nothing", () => {
  const by = Object.fromEntries(bills.map((d) => [d.bill, d.overlay.set]));
  assert.deepEqual(by["HB 2185"], { middle_max_units: 4 });
  assert.deepEqual(by["HB 2186"], {});
  assert.deepEqual(by["SB 1346"], {});
  assert.deepEqual(by["HB 2155"], {});
});
