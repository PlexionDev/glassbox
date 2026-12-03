// D-441 (coordinator ruling 1): the state ranges' measured back-test coverage by window and pace, worded in
// app/lib/plain.ts and anchored to validation/e200/calibration.json; shown only once the display bundle carries it.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { stateCoverage, type DisplayFiguresFile } from "../../app/lib/displayFigures.ts";
import { hasCode } from "../../app/lib/plain.ts";

const cal = JSON.parse(readFileSync("validation/e200/calibration.json", "utf8"));
const pct = (v: number) => `${(100 * v).toFixed(1)}%`;
const ptr: Record<string, [string, string]> = {
  state_fast_y1_5: ["h1_5", "above"], state_fast_y2_6: ["h2_6", "above"], state_other_y1_5: ["h1_5", "all"], state_other_y2_6: ["h2_6", "all"],
};
const file = (): DisplayFiguresFile => ({
  schema_version: "0.1", decision: "D-441", about: "", sources: { e200: { path: "validation/e200/calibration.json", sha256: "" } },
  figures: Object.fromEntries(Object.entries(ptr).map(([id, [w, c]]) => {
    const p = `/windows/${w}/state/by_cell/${c}/coverage_80_before`;
    return [id, { src: "e200", ptr: p, rule: "pct" as const, dp: 1, text: pct(cal.windows[w].state.by_cell[c].coverage_80_before) }];
  })),
});

test("state coverage line: the four figures from the calibration file, plain words, no code or dash", () => {
  const line = stateCoverage(file())!;
  for (const [w, c] of Object.values(ptr)) assert.ok(line.text.includes(pct(cal.windows[w].state.by_cell[c].coverage_80_before)));
  assert.ok(!hasCode(line.text) && !/[–—]/.test(line.text));
  assert.match(line.text, /about half the time|less than half the time|about two times in three|where the state had been/);
  assert.equal(line.cites.length, 4);
});

test("state coverage line is left out until the display bundle carries its figures", () => {
  assert.equal(stateCoverage(null), null);
  assert.equal(stateCoverage({ ...file(), figures: {} }), null);
});
