// The housing impact note (lib/fiscalNote.ts): laid out as a Pennsylvania fiscal note (the section order read from the
// House Appropriations Committee's published notes, validation/fiscal_note_layout.json), carrying only figures the model
// publishes, each with its label and range, and saying it was prepared by Glassbox, not by a committee.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { parseFiscal } from "../../app/lib/fiscal.ts";
import { NOTE_BYLINE, buildNote, noteHtml, noteInput, noteText, type NotesFile } from "../../app/lib/fiscalNote.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { RESULT_LABELS, lockedAdu } from "../../app/lib/resultLabels.ts";
import { roundHomes } from "../../app/lib/amend.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";
import { NOTE_BILLS } from "../../app/scripts/build-fiscal-notes.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const notes = J("app/public/bundles/pa/fiscal_notes.json") as NotesFile;
const answers = parseAnswers(J("app/public/bundles/pa/answers.json"));
const fiscal = parseFiscal(J("app/public/bundles/pa/fiscal.json"));
const adu = lockedAdu(J("app/public/bundles/accuracy.json"));
const layout = J("validation/fiscal_note_layout.json") as { notes: { url: string; sha256: string; heads: string[] }[] };
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");
const doc = (p: string) => buildNote(noteInput(notes, answers, fiscal, p, adu)!);

test("the layout comes from published Pennsylvania notes, read through the guard, each with its checksum", () => {
  assert.ok(layout.notes.length >= 2);
  for (const n of layout.notes) {
    assert.match(n.url, /^https:\/\/www\.palegis\.us\//);
    assert.match(n.sha256, /^[0-9a-f]{64}$/);
    assert.deepEqual(n.heads.slice(-7), ["BILL NO.", "PRINTER'S NO.", "PRIME SPONSOR:", "SUMMARY:", "ANALYSIS:", "FISCAL IMPACT:", "PREPARED BY:", "DATE:"].slice(-7));
  }
  assert.deepEqual(notes.layout_basis.map((x) => x.sha256), layout.notes.map((x) => x.sha256));
});

test("every library bill's note has the published sections in the published order", () => {
  const order = ["BILL NO.", "PRINTER'S NO.", "PRIME SPONSOR:", "SUMMARY:", "ANALYSIS:", "FISCAL IMPACT:", "PREPARED BY:", "DATE:"];
  for (const p of NOTE_BILLS) {
    const t = noteText(doc(p));
    let at = -1;
    for (const h of order) { const i = t.indexOf(h, at + 1); assert.ok(i > at, `${p}: ${h} after the one before`); at = i; }
    assert.ok(t.includes(NOTE_BYLINE), `${p}: says who prepared it`);
    assert.doesNotMatch(t, /COMMITTEE ON APPROPRIATIONS/, `${p}: never styled as the committee's note`);
  }
});

test("figures are the published ones, with labels first and the range words", () => {
  for (const p of NOTE_BILLS) {
    const c = answers.choices.find((x) => x.id === p)!;
    const q = c.conditions.typical!.five_year!;
    const t = noteText(doc(p));
    assert.ok(t.includes(`about ${roundHomes(q.p50).toLocaleString("en-US")} added homes statewide over five years (between ${roundHomes(q.p10).toLocaleString("en-US")} and ${roundHomes(q.p90).toLocaleString("en-US")} ${RANGE_CHANCE})`), `${p}: homes`);
    assert.ok(t.includes(answers.runs[c.run]!.run_id), `${p}: run ID`);
    assert.doesNotMatch(t, /80%/);
  }
  const t86 = noteText(doc("hb2186"));
  assert.ok(t86.indexOf("Likely high") < t86.indexOf("added homes statewide"), "ADU bills lead with the likely-high label");
  const t85 = noteText(doc("hb2185"));
  assert.ok(t85.indexOf(RESULT_LABELS.missing_middle) >= 0 && t85.indexOf(RESULT_LABELS.missing_middle) < t85.indexOf("added homes statewide"), "missing middle: its label first");
  const t55 = noteText(doc("hb2155"));
  assert.ok(t55.includes(RESULT_LABELS.parking), "parking: its label");
  for (const p of NOTE_BILLS) assert.ok(noteText(doc(p)).includes("died at the end of the 2025 to 2026 session; analyzed as a proposal"), `${p}: dead-bill words`);
});

test("public budget amounts are the stored statewide default reading; none invented where the model has none", () => {
  const d = doc("hb2186");
  const st = fiscal.scenarios.hb2186!.state as any;
  const want = st.annual_revenue_at_build_out.county.total.p50 as number;
  assert.ok(d.table && d.table.rows.some((r) => r[0] === "County government"));
  assert.match(noteText(d), new RegExp(`\\$${(want / 1e6).toFixed(2)} million`));
  assert.ok(noteText(d).includes("State costs are not counted"));
  // HB 2155 reads the parking benchmark's run, and says so (as the public budgets panel does)
  assert.match(noteText(doc("hb2155")), /uses the parking benchmark's run/);
  // a bill with no public budget figures says "not worked out" and has no table
  const none = buildNote({ ...noteInput(notes, answers, null, "hb2186", adu)! });
  assert.equal(none.table, null);
  assert.match(noteText(none), /Public revenue and costs: not worked out/);
});

test("plain words: no dashes, codes or banned words; the Word page is light and has no script", () => {
  for (const p of NOTE_BILLS) {
    const t = noteText(doc(p)), h = noteHtml(doc(p));
    assert.doesNotMatch(t, /[–—]/, `${p}: a dash`);
    assert.doesNotMatch(t, /\b[DER]-\d{2,4}\b/, `${p}: a record code`);
    assert.doesNotMatch(t, BANNED, `${p}: a banned word`);
    assert.doesNotMatch(h, /<script/i);
    assert.match(h, /background:#fff/);
  }
});
