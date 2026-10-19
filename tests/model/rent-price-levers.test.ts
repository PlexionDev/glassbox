/**
 * D-222 (W6): every optional lever scenario reports rent and price as "not estimated" with a reason
 * (assumptions/reporting/rent_price.yaml lever_evidence; cli/rent-price-levers.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { LEVER_BLOCKS, leverRentPrice, leversInRun } from "../../cli/rent-price-levers.ts";

const table = (parse(readFileSync("assumptions/reporting/rent_price.yaml", "utf8")) as { lever_evidence: Record<string, { status: string; reason: string }> }).lever_evidence;

test("every lever block has a reviewed 'not estimated' entry with a reason", () => {
  const out = leverRentPrice([...LEVER_BLOCKS], table);
  assert.equal(out.length, LEVER_BLOCKS.length);
  for (const e of out) {
    assert.equal(e.status, "not estimated");
    assert.ok(e.reason.length > 40, e.scenario);
  }
  assert.deepEqual(Object.keys(table).sort(), [...LEVER_BLOCKS].sort());
});

test("only the levers in the run are listed; a lever without an entry stops the run", () => {
  assert.deepEqual(leverRentPrice(["single_stair_scenario"], table).map((e) => e.scenario), ["single_stair_scenario"]);
  assert.deepEqual(leverRentPrice([], table), []);
  assert.throws(() => leverRentPrice(["new_lever_scenario"], table), /no reviewed/);
});

test("flags map to lever blocks: each flag set lists its block, none set lists none", () => {
  const none = Object.fromEntries(LEVER_BLOCKS.map((b) => [b, undefined])) as Record<(typeof LEVER_BLOCKS)[number], unknown>;
  assert.deepEqual(leversInRun(none), []);
  for (const b of LEVER_BLOCKS) assert.deepEqual(leversInRun({ ...none, [b]: "variant" }), [b]);
  assert.deepEqual(leversInRun({ ...none, office_conversion_scenario: "x", single_stair_scenario: "y" }), ["single_stair_scenario", "office_conversion_scenario"]);
});

test("cli/run.ts builds the list from every lever flag through leversInRun", () => {
  const run = readFileSync("cli/run.ts", "utf8");
  const call = run.slice(run.indexOf("const leversInRun = leversInRunOf({"), run.indexOf("});", run.indexOf("const leversInRun = leversInRunOf({")));
  for (const b of LEVER_BLOCKS) assert.ok(call.includes(`${b}:`), b);
  assert.ok(run.includes("optional_scenarios: leverRentPrice(leversInRun, rpFile.lever_evidence)"));
});
