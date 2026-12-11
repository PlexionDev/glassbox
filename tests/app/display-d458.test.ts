// D-458 (Paul, 2026-12-10, option c): the bust-year widening is left out of model version 6. No display figure comes from
// validation/e200/, and one plain line, the same on screen and in every brief, says the step was left out and why.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { SOURCES } from "../../app/scripts/build-display-figures.ts";
import { stateCoverage, type DisplayFiguresFile } from "../../app/lib/displayFigures.ts";
import { DOWNTURN_NOTE, hasCode } from "../../app/lib/plain.ts";

const file = (): DisplayFiguresFile => ({ schema_version: "0.1", decision: "D-360", about: "", sources: {}, figures: {} });

test("no display figure source is a bust-year widening file", () => {
  for (const p of Object.values(SOURCES)) assert.ok(!p.startsWith("validation/e200/"), p);
  const bundle = JSON.parse(readFileSync("app/public/bundles/display_figures.json", "utf8")) as DisplayFiguresFile;
  for (const s of Object.values(bundle.sources)) assert.ok(!s.path.startsWith("validation/e200/"), s.path);
});

test("the downturn line is plain words with no figure, code or dash, and the briefs carry the same words", () => {
  const line = stateCoverage(file())!;
  assert.equal(line.text, DOWNTURN_NOTE);
  assert.equal(line.cites.length, 0);
  assert.ok(!hasCode(line.text) && !/[–—\d]/.test(line.text));
  assert.ok(readFileSync("pipeline/briefs.py", "utf8").includes(`DOWNTURN_NOTE = "${DOWNTURN_NOTE}"`));
});

test("the downturn line is left out when the display bundle fails to load", () => {
  assert.equal(stateCoverage(null), null);
});
