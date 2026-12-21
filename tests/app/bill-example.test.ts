import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { billExample, billReaderLabel } from "../../app/lib/billExample.ts";
import { matchStoredBill, type BillTextsFile } from "../../app/lib/billText.ts";
import { reviewDraft, uploadFigureGate } from "../../app/lib/draftReview.ts";

const read = (path: string) => readFileSync(new URL("../../" + path, import.meta.url), "utf8");
const texts: BillTextsFile = JSON.parse(read("app/public/bundles/pa/bill_texts.json"));
const source = read("bills/sources/HB2186_PN3373.txt");

test("The example file preserves the reviewed HB 2186 printing and reads through the normal checks", async () => {
  const { text } = billExample(source);
  const bill = await matchStoredBill(text, texts);
  assert.equal(bill?.policy, "hb2186");
  assert.equal(bill?.pn, "3373");
  assert.match(text, /^HB 2186, Printer's No. 3373/);
  assert.equal(reviewDraft(text).sentenceCount, reviewDraft(source).sentenceCount);
  assert.ok(reviewDraft(text).proposals.some(p => p.lever === "adu_per_lot" && p.value === "1"));
  assert.equal(billExample(source.replace(/\r?\n/g, "\r\n")).text, text);
});

test("Changing parking in the example removes the reviewed match and withholds any estimate", async () => {
  const { text, revised } = billExample(source);
  assert.equal(revised.replace("One additional off-street parking space shall be required", "Additional off-street parking shall not be required"), text);
  assert.equal(await matchStoredBill(revised, texts), null);
  const draft = reviewDraft(revised);
  assert.ok(draft.notModelled.some(n => n.conflicts === "adu_parking" && n.quote.includes("(13)")));
  assert.equal(uploadFigureGate(draft, {}).show, false);
  assert.equal(await matchStoredBill(text + "\nThis section applies to detached units only.", texts), null);
});

test("The toolbar labels the open reader without treating similar wording as a reviewed bill", () => {
  const sample = billExample(source);
  assert.equal(billReaderLabel(undefined, sample), "Test bill text");
  assert.equal(billReaderLabel(sample.text, sample), "HB 2186 example");
  assert.equal(billReaderLabel(sample.revised, sample), "HB 2186 (edited)");
  assert.equal(billReaderLabel(sample.text + " More terms.", sample), "Your draft");
  assert.equal(billReaderLabel("Private draft", sample), "Your draft");
});
