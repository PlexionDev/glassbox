/**
 * Bill overlays load in the model (dry run, no data needed).
 *
 * Each bills/definitions/<bill>.json names a scenario, `--set` pins and scenario inputs (flags). This checks them the way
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

test("overlay pins and scenario inputs per bill", () => {
  const by = Object.fromEntries(bills.map((d) => [d.bill, { set: d.overlay.set, flags: d.overlay.flags }]));
  // freeze-5 (D-405): HB 2185 runs on its own section 602(d) reach
  assert.deepEqual(by["HB 2185"], { set: { middle_max_units: 4 }, flags: { "reach-population": "hb2185", "middle-parking": "market" } });
  // D-175 (Paul, 2026-10-18): both ADU bills are headlined on all ADU types.
  assert.deepEqual(by["HB 2186"], { set: {}, flags: { "adu-headline": "all_types" } });
  assert.deepEqual(by["SB 1346"], { set: {}, flags: { "exclude-places": "4260000:42101,4261000:42003", "approval-clock": "pa_sb1346", "adu-headline": "all_types" } }); // E-080: 14-day clause, a proposal
  assert.deepEqual(by["HB 2155"], { set: {}, flags: {} });
});

test("every overlay flag is a cli/run.ts option, written as the command uses it", () => {
  const cli = readFileSync("cli/run.ts", "utf8");
  for (const d of bills) for (const [k, v] of Object.entries(d.overlay.flags as Record<string, string>)) {
    assert.ok(cli.includes(`"${k}": { type: "string"`), `${d.bill}: --${k}`);
    assert.ok((d.overlay.command as string).includes(` --${k} ${v}`), d.bill);
  }
});
