// D-563: a pasted bill text shows no reading until it has been matched against the reviewed texts, so a reviewed
// bill's own text never flashes the "paste the complete reviewed text" caveat before its figure; if the reviewed texts
// cannot load, the page says so instead of asking for the text again. Source-level check (no DOM in these tests).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../../app/src/components/BillUpload.tsx", import.meta.url), "utf8");

test("the upload view waits for the reviewed-text match before showing a reading", () => {
  assert.match(src, /const pending = !!value && textsState !== "failed" && checked !== \(value\.text \?\? ""\);/);
  assert.match(src, /data-checking-reviewed="1">Checking this text against the reviewed bills\./);
  assert.match(src, /\{value && !pending && same && \(/);
  assert.match(src, /\{value && !pending && \(same/);
});

test("a failed load of the reviewed texts is stated, not shown as a missing printing", () => {
  assert.match(src, /setTextsState\("failed"\)/);
  assert.match(src, /data-reviewed-texts-failed="1">The reviewed bill texts could not load/);
});

test("the clause-only bill page names a reviewed bill's own text as reviewed", () => {
  const cr = src.slice(src.indexOf("export function ClauseReading"));
  assert.match(cr, /matchStoredBill\(t, texts\)/);
  assert.match(cr, /`This is \$\{same\.number\} as reviewed\./);
  assert.match(cr, /reviewNote=\{note\}/);
  assert.match(cr, /\(!texts && !failed\)\) return;/);
});
