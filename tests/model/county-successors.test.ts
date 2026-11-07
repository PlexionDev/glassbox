/** County successor mapping shared by cli/run.ts and cli/baseline-backtest.ts (D-239, D-324). Offline. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyCountySuccessors } from "../../cli/county-successors.ts";

test("old-code rows split by share into current counties; a current county's own row wins", () => {
  const rows = [
    { geoid: "02105", name: "A", year: 2008, units: 10 },
    { geoid: "02232", name: "Old", year: 2007, units: 100 },
    { geoid: "02232", name: "Old", year: 2008, units: 50 },
  ];
  const m = applyCountySuccessors(rows, { "02232": { "02105": 0.75, "02230": 0.25 } });
  assert.deepEqual(m.records, [
    { geoid: "02105", name: "A", year: 2008, units: 10 },
    { geoid: "02105", name: "A", year: 2007, units: 75 },
    { geoid: "02230", name: "02230", year: 2007, units: 25 },
    { geoid: "02230", name: "02230", year: 2008, units: 12.5 },
  ]);
  assert.deepEqual(m.overlapSkipped, [{ old: "02232", new: "02105", year: 2008 }]);
  assert.equal(m.successorRows.length, 3);
});

test("no successors: rows unchanged", () => {
  const rows = [{ geoid: "42001", name: "Adams", year: 2020, units: 5 }];
  assert.deepEqual(applyCountySuccessors(rows, {}).records, rows);
});

test("the back-test's mapping and production's (cli/run.ts, D-239) apply the same rule", async () => {
  const { readFileSync } = await import("node:fs");
  const run = readFileSync("cli/run.ts", "utf8"), mine = readFileSync("cli/county-successors.ts", "utf8");
  for (const line of [
    "if (has.has(k)) { overlapSkipped.push({ old: r.geoid, new: g, year: y }); continue; } // the current county's own row wins",
    "units: u == null ? (prev?.units ?? null) : (prev?.units ?? 0) + u * w",
    "successorRows.push({ old: r.geoid, new: g, year: y, share: w });",
    "for (const [g, w] of Object.entries(successors[r.geoid]!)) {",
  ]) {
    assert.ok(run.includes(line), `cli/run.ts lacks: ${line}`);
    assert.ok(mine.includes(line), `cli/county-successors.ts lacks: ${line}`);
  }
});
