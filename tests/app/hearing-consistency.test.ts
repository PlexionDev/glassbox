import assert from "node:assert/strict";
import { test } from "node:test";
import { hearingBrief } from "../../app/lib/handOn.ts";
import { pdfBytes, pdfText } from "../../app/lib/onePage.ts";
import { segsText } from "../../app/lib/outputs/doc.ts";
import { briefingMemo, makeCtx } from "../../app/lib/outputs/generate.ts";
import { bundles } from "../../app/scripts/build-outputs.ts";

const geo = { kind: "state", id: null } as const;

test("The memo distinguishes legal capacity, all homes permitted and homes added", () => {
  const b = bundles(geo);
  for (const policy of ["hb2186", "sb1346", "hb2185", "current"] as const) {
    const memo = briefingMemo(makeCtx(b, { geo, policy, economy: "typical", user: {} }));
    const questions = memo.blocks.flatMap(block => block.b === "list" ? block.items.map(segsText) : []);
    assert.ok(questions.some(q => q.startsWith("Is this the number of homes the law allows? No.")));
    const answer = questions.find(q => q.startsWith("Does it count homes that would have been built anyway?"));
    assert.ok(answer);
    assert.match(answer, policy === "current" ? /Yes.*current law/ : /total does.*Added homes exclude.*current law/);
    if (policy === "hb2186" || policy === "sb1346") {
      assert.ok(questions.some(q => q.includes("no wins, one loss and three ties")));
    }
  }
});

test("Hearing PDF and memo explain the same ADU total and the printed title has safe separators", () => {
  const b = bundles(geo);
  const made = new Date("2026-12-20T12:00:00Z");
  for (const policy of ["hb2186", "sb1346"] as const) {
    const memo = briefingMemo(makeCtx(b, { geo, policy, economy: "typical", user: {} }));
    const table = memo.blocks.find(block => block.b === "table" && block.name === "key-figures");
    assert.ok(table?.b === "table");
    if (policy === "hb2186") {
      assert.deepEqual(table.rows.map(row => segsText(row[3]!)), ["138,000", "146,000", "7,500"]);
    }
    const choice = b.ans.choices.find(c => c.id === policy)!;
    const doc = hearingBrief({ answers: b.ans, choice, economy: "typical", adu: null, link: null, made });
    assert.ok(doc);
    const pdf = pdfBytes(doc, made);
    const body = pdfText(pdf).join(" ");
    const raw = new TextDecoder().decode(pdf);
    assert.match(raw, /Hearing brief \| Glassbox Housing \| Pennsylvania/);
    assert.match(raw, /\/Title \(Hearing brief: (HB 2186|SB 1346)/);
    assert.doesNotMatch(body, /\uFFFD|Do not add it to the current-law total/);
    for (const text of [body, segsText(table.caption)]) {
      assert.match(text, /conversions and junior ADUs outside the Census baseline/);
      assert.match(text, /Adding the two middle estimates can give a different total/);
    }
  }
});
