// r6fix (D-557; senator and house member, judging panel round 6). The bill reader lists every sentence its written rules
// did not read, quoted, under "Read N of M sentences", on a word-for-word match and on edited text; and a text that
// differs from the reviewed bill chosen on the page says where, with both figures, above both.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { differsLine, mapBill, partsOf, readCountLine, reviewedDiff, sameStored } from "../../app/lib/billMapper.ts";
import { matchStoredBill, type BillTextsFile } from "../../app/lib/billText.ts";
import { ownResult, publishedResult } from "../../app/lib/ownScenario.ts";
import { formatCount } from "../../app/lib/stats.ts";
import type { Geo, WorkspaceFile } from "../../app/lib/workspace.ts";
import { mappingOf, type StoredMapping } from "../../app/lib/billWatch.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const head = J(join(PA, "levers.json"));
const F: LeversFile = joinLevers(head, head.block_files.map((p: string) => J(join(PA, p))));
const W = J(join(PA, "workspace.json")) as WorkspaceFile;
const TEXTS = J(join(PA, "bill_texts.json")) as BillTextsFile;
const STATE: Geo = { kind: "state", id: null };
const HB2186 = readFileSync(join(ROOT, "bills", "sources", "HB2186_PN3373.txt"), "utf8");
const SRC = (f: string) => readFileSync(join(ROOT, f), "utf8");
const UPLOAD = SRC("app/src/components/BillUpload.tsx");
const NEW = "A municipality may require that the owner occupy the principal dwelling or the accessory dwelling unit.";

test("HB 2186 plus one new sentence: the sentence is listed, word for word, among the sentences the rules did not read", async () => {
  const pasted = `${HB2186}\n${NEW}\n`;
  assert.equal(await matchStoredBill(pasted, TEXTS), null, "edited text is not the reviewed printing");
  const m = mapBill(pasted);
  const base = mapBill(HB2186);
  assert.ok(m.unread!.some((u) => u.text === NEW), "the added sentence is in the not-read list");
  assert.equal(m.unreadTotal, base.unreadTotal! + 1);
  assert.equal(m.sentenceCount, base.sentenceCount! + 1);
  assert.equal(readCountLine(m), `Read ${m.sentenceCount! - m.unreadTotal!} of ${m.sentenceCount} sentences.`);
  // nothing quoted elsewhere on the page is also listed as not read
  for (const u of m.unread!) {
    assert.equal(m.proposals.some((p) => p.clause === u.clause && (p.lever || p.note)), false, u.text);
    assert.equal(m.notModelled.some((n) => n.clause === u.clause), false, u.text);
  }
});

test("the reviewed bill's own text: the count line and the not-read list show beside the reviewed figure", async () => {
  assert.equal((await matchStoredBill(HB2186, TEXTS))?.policy, "hb2186");
  const m = mapBill(HB2186);
  assert.ok(m.sentenceCount! > 0 && m.unreadTotal! > 0);
  assert.ok(m.unreadTotal! < m.sentenceCount!);
  // the definitions and the enacting words are read by no rule, and the list says so
  assert.ok(m.unread!.some((u) => /^The following words and phrases/.test(u.text)));
  // the grant, the by-right clause and the effective date are read
  assert.equal(m.unread!.some((u) => /permitted use by right|take effect/i.test(u.text)), false);
  // the word-for-word block renders the count and the list (not only inside the collapsed reading)
  assert.match(UPLOAD, /data-same-read-count="1"/);
  assert.match(UPLOAD, /<UnreadSentences mapping=\{value\.mapping\} \/>\n\s*<\/div>/);
  assert.match(UPLOAD, /data-unread-list="1"/);
  assert.match(UPLOAD, /data-read-count="1"/);
});

test("edited HB 2186 (owner occupancy flipped): one line names the setting and both figures, and the panels below say which text they describe", () => {
  const flipped = HB2186.replace(/may not require owner-\s*occupancy/i, "may require owner-occupancy");
  assert.notEqual(flipped, HB2186, "the clause was found and flipped");
  const part = partsOf(mapBill(flipped), {}).find((p) => p.base === "adu")!;
  assert.equal(sameStored(part), null);
  // the text names no bill number: the reviewed bill chosen on the page is the one it is weighed against
  const d = reviewedDiff(flipped, part, "hb2186")!;
  assert.equal(d.name, "HB 2186");
  assert.equal(d.rows.length, 1);
  assert.match(d.rows[0]!.label, /owner/i);
  assert.equal(reviewedDiff(flipped, part, null), null, "no chosen bill, no number named: no line");
  const mine = ownResult(F, part, STATE, "Pennsylvania").figure!.q;
  const rev = publishedResult(W, "hb2186", "HB 2186", STATE, "Pennsylvania")!.figure!.q;
  assert.notEqual(mine[1], rev[1]);
  const s = (q: readonly number[]) => `${formatCount(q[1]!)} (${formatCount(q[0]!)} to ${formatCount(q[2]!)})`;
  const line = differsLine(d, s(mine), s(rev));
  assert.match(line, /^Differs from HB 2186 as reviewed on: owner/);
  assert.ok(line.includes(`This text: ${s(mine)}; the bill as reviewed: ${s(rev)}.`));
  assert.match(line, /The card and the budget panel further down describe HB 2186 as reviewed, not this text\.$/);
  assert.doesNotMatch(line, /[\u2013\u2014]/);
  // rendered above the figure, and the card and the budget panel carry their own line
  assert.match(UPLOAD, /data-differs-from=\{d\.policy\}/);
  const WS = SRC("app/src/components/workspace/Workspace.tsx");
  assert.match(WS, /data-card-describes="reviewed"/);
  assert.match(WS, /textNote=\{pastedFiscalNote\}/);
  assert.match(WS, /chosen=\{choice \? view\.policy : null\}/);
  assert.match(SRC("app/src/components/FiscalPanel.tsx"), /data-fiscal-text="reviewed"/);
});

test("a stored watch mapping carries its not-read sentences; an older one without them still reads", () => {
  const base: StoredMapping = { printers_number: null, clause_count: 3, not_modelled_total: 0, proposals: [], not_modelled: [] };
  assert.equal(mappingOf(base).unread, undefined);
  const m = mappingOf({ ...base, sentence_count: 3, unread_total: 1, unread: [{ clause: 2, text: null }] });
  assert.equal(readCountLine(m), "Read 2 of 3 sentences.");
  assert.equal(m.unread![0]!.text, "sentence on the official page");
});
