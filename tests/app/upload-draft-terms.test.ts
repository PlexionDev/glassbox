import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { mapBill, readCountLine } from "../../app/lib/billMapper.ts";
import { matchStoredBill, type BillTextsFile } from "../../app/lib/billText.ts";
import { draftFigureGate, reviewDraft, uploadFigureGate } from "../../app/lib/draftReview.ts";

const read = (file: string) => readFileSync(new URL("../../" + file, import.meta.url), "utf8");
const texts: BillTextsFile = JSON.parse(read("app/public/bundles/pa/bill_texts.json"));
const hb2186 = read("bills/sources/HB2186_PN3373.txt");
const parking = "One additional off-street parking space shall be required";

test("Changing HB 2186 clause (13) cannot inherit the reviewed figure or a matching-settings label", async () => {
  assert.equal((await matchStoredBill(hb2186, texts))?.policy, "hb2186");
  for (const text of [
    hb2186.replace("Additional off-street parking shall not be required", parking),
    hb2186.replace(/\(13\) Additional off-street parking[^]*?replaced\./, "(13) " + parking + "."),
  ]) {
    assert.notEqual(text, hb2186);
    assert.equal(await matchStoredBill(text, texts), null);
    const draft = reviewDraft(text);
    assert.ok(draft.notModelled.some(n => /space shall be required/i.test(n.quote) && n.conflicts));
    const lever = draft.proposals.find(p => p.lever === "adu_per_lot")!;
    for (const edits of [{}, { [lever.id]: "2" }, { [lever.id]: false as const }]) {
      assert.equal(draftFigureGate(draft, edits).show, false);
      const gate = uploadFigureGate(draft, edits);
      assert.equal(gate.show, false);
      assert.deepEqual(gate.sameAs, []);
    }
  }
});

test("An unread sentence or an unsupported parking term inside a recognized sentence blocks the entire upload", () => {
  const fees = "Municipalities shall reduce impact fees by 40 percent";
  assert.equal(uploadFigureGate(reviewDraft(fees + "."), {}).show, true);
  for (const clause of [". A local board shall certify readiness.", ", subject to a parking review."]) {
    const draft = reviewDraft(fees + clause);
    assert.ok(draft.unread?.some(n => /certify readiness|parking review/.test(n.text)));
    assert.equal(uploadFigureGate(draft, {}).show, false);
  }
});

test("Matching a reviewed bill by inheriting default settings is insufficient", () => {
  const text = "A municipality shall permit one accessory dwelling unit by right on any lot containing a single-family dwelling.";
  const gate = uploadFigureGate(reviewDraft(text), {});
  assert.equal(gate.show, false);
  assert.equal(gate.needsPrinting, true);
  assert.deepEqual(gate.sameAs, []);
});

test("HB 2185 remains an exact reviewed printing. Fourteen generic misses do not count as sentences read", async () => {
  const text = read("bills/sources/HB2185_PN2841.txt");
  assert.equal((await matchStoredBill(text, texts))?.policy, "hb2185");
  const old = mapBill(text);
  assert.equal(readCountLine(old), "Read 20 of 47 sentences.");
  const missed = old.notModelled.filter(n => n.group === "unread");
  assert.equal(missed.length, 14);
  const draft = reviewDraft(text);
  assert.equal(readCountLine(draft), "Read 6 of 47 sentences.");
  const unread = new Set(draft.unread?.map(n => n.clause));
  assert.equal(unread.size, 41);
  assert.ok(missed.every(n => unread.has(n.clause)));
});
