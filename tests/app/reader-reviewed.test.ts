// Reader lane 2 (judging panel, round 5): pasting a reviewed bill's own printed text into the bill reader gives that
// bill's own reviewed result, read correctly. All five judges pasted bills/sources/HB2186_PN3373.txt and saw "Glassbox
// has not reviewed this bill", the core grant under "Not counted", raw "<--" markup in a quote, and a range of 3,900 to
// 13,600 against 3,900 to 13,500 on the card. Each is checked here against the files a judge would paste.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { COUNTED_HEAD, EVERY_RUN_HEAD, NO_SETTING_HEAD, SETBACK_WHY, UNREAD_HEAD, figureGate, mapBill, namedBillDiff, namedDiffLine, partsOf, sameStored } from "../../app/lib/billMapper.ts";
import { matchStoredBill, namedBillLine, namedStoredBill, sameBillLine, type BillTextsFile } from "../../app/lib/billText.ts";
import { ownResult, publishedResult } from "../../app/lib/ownScenario.ts";
import { forecastFor, type Geo, type PolicyId, type WorkspaceFile } from "../../app/lib/workspace.ts";
import { formatCount } from "../../app/lib/stats.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const head = J(join(PA, "levers.json"));
const F: LeversFile = joinLevers(head, head.block_files.map((p: string) => J(join(PA, p))));
const W = J(join(PA, "workspace.json")) as WorkspaceFile;
const A = J(join(PA, "answers.json")) as { choices: { id: string; conditions: { typical: { five_year: { p10: number; p50: number; p90: number } } } }[] };
const TEXTS = J(join(PA, "bill_texts.json")) as BillTextsFile;
const STATE: Geo = { kind: "state", id: null };
const SOURCE = (f: string) => readFileSync(join(ROOT, f), "utf8");
const UPLOAD = readFileSync(join(ROOT, "app", "src", "components", "BillUpload.tsx"), "utf8");
const card = (id: string) => { const f = A.choices.find((c) => c.id === id)!.conditions.typical.five_year; return [f.p10, f.p50, f.p90]; };
/** Printing markup a quote must never carry: margin arrows, empty brackets, page and line tags, the PDF's page footer. */
const MARKUP = /<-|->|\[\s*\]|\bp\d+ l\d+:|\d{5}[HS]B\d+PN\d+/;

test("every reviewed bill's own source file is recognised as that bill as reviewed, with the card's own figure", async () => {
  assert.deepEqual(TEXTS.bills.map((b) => b.policy), ["hb2186", "sb1346", "hb2185", "hb2155"]);
  for (const b of TEXTS.bills) {
    const text = SOURCE(b.source);
    // the file as a judge pastes it (no bill number in it), and the same text with its page and line tags removed
    for (const t of [text, text.replace(/\bp\d+ l\d+: ?/g, ""), `${b.number}, Printer's No. ${b.pn}\n${text}`]) {
      const hit = await matchStoredBill(t, TEXTS);
      assert.equal(hit?.policy, b.policy, `${b.number}: recognised`);
    }
    assert.equal(b.session, "2025 to 2026");
    const line = sameBillLine(b);
    assert.match(line, new RegExp(`^This text matches ${b.number} as reviewed by Glassbox \\(Printer's No\\. ${b.pn}, 2025 to 2026 session\\), word for word\\.`));
    assert.doesNotMatch(line, /not reviewed|untested/);
    // the figure shown is the bill's own published figure: the extract the card reads, equal to the card's P10, P50 and P90
    const own = forecastFor(W, STATE, b.policy as PolicyId, "typical")!.addedFive!;
    assert.deepEqual(own.q, card(b.policy), `${b.number}: the card's figure`);
    assert.deepEqual(publishedResult(W, b.policy as PolicyId, b.number, STATE, "Pennsylvania")!.figure!.q, card(b.policy));
  }
  // the text with only another bill's number on it is never that bill
  assert.equal(await matchStoredBill(`House Bill 2155\n${SOURCE("bills/sources/HB2186_PN3373.txt")}`, TEXTS), null);
  // the upload renders the line on a match, the reviewed figure from the workspace extract, the ADU label first, and never "not reviewed"
  assert.match(UPLOAD, /data-matches-reviewed=\{same\.policy\}>\{sameBillLine\(same\)\}/);
  assert.match(UPLOAD, /REVIEWED_BASE: Record<string, string> = \{ hb2186: "adu", sb1346: "adu", hb2185: "middle", hb2155: "parking" \}/);
  assert.match(UPLOAD, /data-result-label=\{REVIEWED_BASE\[same\.policy\]\}>\{partLabel\(REVIEWED_BASE\[same\.policy\]!, adu\)\}/);
  assert.match(UPLOAD, /reviewNote=\{`This is \$\{same\.number\} as reviewed; below is how the written rules read the same text, for reference\.`\}/);
});

test("HB 2186's text: one figure and one range, the card's 3,900 to 13,500, never the setback what-if's 13,600", () => {
  const m = mapBill(SOURCE("bills/sources/HB2186_PN3373.txt"));
  const part = partsOf(m, {}).find((p) => p.base === "adu")!;
  assert.equal(sameStored(part), "HB 2186", "the reading's settings are HB 2186's as encoded");
  const q = publishedResult(W, "hb2186", "HB 2186", STATE, "Pennsylvania")!.figure!.q;
  assert.deepEqual([formatCount(q[0]), formatCount(q[2])], ["3,900", "13,500"]);
  // the setback what-if run is a different reading and is not picked for the bill's own text
  assert.notEqual(ownResult(F, part, STATE, "Pennsylvania").run, "f5_setbacks_bill_4ft_hb2186");
  assert.equal(figureGate(m, {}, F).show, true);
});

test("HB 2186's core grant is counted, with the lever it maps to; nothing core is under 'Not counted'", () => {
  const m = mapBill(SOURCE("bills/sources/HB2186_PN3373.txt"));
  const lv = (k: string) => m.proposals.find((p) => p.lever === k);
  // "ONE ACCESSORY DWELLING UNIT PER LOT OR PARCEL shall be a permitted use by right"
  assert.equal(lv("adu_per_lot")?.value, "1");
  assert.match(lv("adu_per_lot")!.quote, /ONE ACCESSORY DWELLING UNIT PER LOT OR PARCEL shall be/);
  assert.equal(lv("by_right")?.value, "by_right");
  assert.match(lv("by_right")!.quote, /permitted use by right/);
  assert.equal(lv("adu_types")?.value, "all");
  assert.equal(lv("owner_occupancy")?.value, "barred");
  // the section titles are headings, not clauses; the grant is never listed as not counted
  assert.equal(m.notModelled.some((n) => /Permitted use by right|ONE ACCESSORY DWELLING UNIT PER/.test(n.quote)), false);
  // every clause left out is in the bill with no setting in the model for it: none is left unread
  assert.deepEqual(m.notModelled.filter((n) => n.group !== "no_setting").map((n) => n.quote), []);
  const whys = m.notModelled.map((n) => n.why);
  for (const re of [/^lots bound by deed restrictions/, /^how applications and inspections/, /^a height limit/, /^lot coverage/, /^stormwater/, /^design rules/, /^a passageway/, /^nonconforming/]) assert.ok(whys.some((w) => re.test(w)), String(re));
  // the setback clause: read as the encoding reads it, one plain reason for both of its sentences
  assert.equal(m.notModelled.filter((n) => n.why === SETBACK_WHY).length, 2);
  // already in every run: size limits the priced units meet, familial rules, rentals, parking, density
  const every = m.proposals.filter((p) => !p.lever && p.note && p.rule !== "effective_date").map((p) => p.rule);
  for (const r of ["adu_min_area", "adu_max_area", "adu_familial", "adu_tenure", "adu_parking", "adu_parking_replace", "adu_density"]) assert.ok(every.includes(r), r);
  // the short-term rental clause (behind a margin arrow in the print) is read as a tenure rule
  assert.ok(m.proposals.some((p) => p.rule === "adu_tenure"));
  assert.equal(m.notModelled.some((n) => /RENTED FOR/.test(n.quote)), false);
  // the four groups and their heads in the view
  assert.deepEqual([COUNTED_HEAD, EVERY_RUN_HEAD, NO_SETTING_HEAD, UNREAD_HEAD], ["Counted in this figure", "Already in every run", "In the bill, but no setting in the model for it", "The reader's rules did not read it"]);
  for (const g of ["data-every-run=\"1\"", "data-not-counted-group=\"no_setting\"", "data-not-counted-group=\"unread\"", "data-counted=\"1\""]) assert.ok(UPLOAD.includes(g), g);
});

test("no quote carries printing markup, in any reviewed bill's reading", () => {
  for (const b of TEXTS.bills) {
    const m = mapBill(SOURCE(b.source));
    for (const x of [...m.proposals, ...m.notModelled]) assert.doesNotMatch(x.quote, MARKUP, `${b.number}: ${x.quote}`);
  }
  // the bill's own words stay: the capitals of an inserted line are kept, only the arrows go
  const m = mapBill("An accessory dwelling unit ONE ACCESSORY DWELLING UNIT PER <--<--\nLOT OR PARCEL shall be a permitted use by right in every municipality.");
  assert.equal(m.proposals.find((p) => p.lever === "adu_per_lot")!.quote.includes("ONE ACCESSORY DWELLING UNIT PER LOT OR PARCEL"), true);
});

test("a lightly edited HB 2186 still names HB 2186, says where its settings differ, and shows its own figure", async () => {
  const printed = SOURCE("bills/sources/HB2186_PN3373.txt");
  const edited = `HOUSE BILL No. 2186 Printer's No. 3373\n${printed.replace("ONE ACCESSORY DWELLING UNIT PER", "TWO ACCESSORY DWELLING UNITS PER")}`;
  assert.equal(await matchStoredBill(edited, TEXTS), null, "not the reviewed printing word for word");
  const named = namedStoredBill(edited, TEXTS)!;
  assert.equal(named.bill.policy, "hb2186");
  assert.equal(named.printing, true);
  assert.equal(namedBillLine(named.bill, named.printing), "This text names HB 2186, Printer's No. 3373, which Glassbox reviewed, but it is not that printing word for word, so what follows is the written rules' reading of this text. Where its settings differ from HB 2186 as reviewed, the line above its figure says where.");
  const part = partsOf(mapBill(edited), {}).find((p) => p.base === "adu")!;
  const d = namedBillDiff(edited, part)!;
  assert.equal(d.rows.length, 1);
  assert.match(d.rows[0]!.text, /\b2\b|two/i);
  assert.match(d.rows[0]!.reviewed, /\b1\b|one/i);
  assert.match(namedDiffLine(d), /^This text names HB 2186\. Its settings differ from HB 2186 as reviewed by Glassbox in one place: ADUs per lot/);
  assert.equal(sameStored(part), null, "never HB 2186's figure for this text");
  const r = ownResult(F, part, STATE, "Pennsylvania");
  assert.equal(r.run, "f5_adu_per_lot_2_hb2186");
  assert.ok(r.figure);
  // a printing number of another session, or another printing, is not called the reviewed printing
  assert.equal(namedStoredBill(`House Bill 2186, Printer's No. 9999\n${printed}`, TEXTS)!.printing, false);
  assert.equal(namedStoredBill(`House Bill 2186, Session of 2023, Printer's No. 3373\n${printed}`, TEXTS)!.printing, false);
  // the upload says so in place of "not reviewed"
  assert.match(UPLOAD, /data-names-reviewed=\{named\.bill\.policy\}>\{namedBillLine\(named\.bill, named\.printing\)\}/);
  assert.match(UPLOAD, /const named = value && !same \? namedStoredBill\(value\.text \?\? "", texts\) : null;/);
});

test("safeguards kept: no stored figure for a different bill, figures for Pennsylvania only, flags always shown", async () => {
  // another reviewed bill's text under HB 2186's number: no match, and the reading's own settings are SB 1346's or its own, never HB 2186's figure
  assert.equal(await matchStoredBill(`House Bill 2186\n${SOURCE("bills/sources/SB1346_PN1747.txt")}`, TEXTS), null);
  // the clause-only reading elsewhere never renders a figure
  assert.match(UPLOAD, /<MappedBillView f=\{null\} mapping=\{m\} edits=\{\{\}\} onEdits=\{\(\) => undefined\} geo=\{noGeo\} areaName=\{stateName\} reviewNote=\{note\} idPrefix="cr" stateName=\{stateName\} clausesOnly \/>/);
  // the out-of-range and contradiction flags still render
  for (const g of ['data-out-of-range={p.lever}', 'data-contradiction={c.lever}', 'data-no-figure-why="out-of-range"']) assert.ok(UPLOAD.includes(g), g);
});
