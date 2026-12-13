// "How much do the choices matter?" (D-542): the plain sentences of the Methods and evidence page's spread section.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { SPREAD_LEAD, SPREAD_STATUS, SPREAD_TITLE, parseSpread, spreadSentence, type SpreadHeadline } from "../../app/lib/spread.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");
const plain = (where: string, s: string) => {
  assert.doesNotMatch(s, /[–—]/, `${where}: a dash`);
  assert.doesNotMatch(s, /\b[DER]-\d{2,4}\b/, `${where}: a record code`);
  assert.doesNotMatch(s, BANNED, `${where}: a banned word`);
};
const h = (o: Partial<SpreadHeadline>): SpreadHeadline => ({ id: "hb2186", name: "HB 2186", label: "likely high", published_p50: 7501, min: 7000, max: 9000,
  percentile: 0.5, edge: null, representative: 30, done: 40, planned: 40, failed: 0, ...o });

test("fixed text is plain and carries the dead-bill wording", () => {
  for (const s of [SPREAD_TITLE, SPREAD_LEAD, SPREAD_STATUS]) plain("text", s);
  assert.ok(SPREAD_STATUS.includes("died at the end of the 2025 to 2026 session; analyzed as a proposal."));
});

test("a sentence says plainly where the figure sits, edges included", () => {
  assert.match(spreadSentence(h({})), /HB 2186 \(likely high\): published median 7,501\. .*from 7,000 to 9,000; .*inside the spread, not at an edge\.$/);
  assert.match(spreadSentence(h({ edge: "low", percentile: 0.05 })), /at the low edge: most reasonable ways of running it give more/);
  assert.match(spreadSentence(h({ edge: "high", percentile: 0.95 })), /at the high edge/);
  assert.match(spreadSentence(h({ percentile: 0.11 })), /just inside the low edge: most reasonable ways of running it give more/);
  assert.match(spreadSentence(h({ done: 10, failed: 2 })), /\(10 of 40 planned runs finished, 2 could not run\)/);
  plain("sentence", spreadSentence(h({ edge: "low", percentile: 0.05, done: 10, failed: 2 })));
});

test("the shipped bundle, when built, reads as plain words", { skip: !existsSync(join(ROOT, "app/public/bundles/spread.json")) }, () => {
  const f = parseSpread(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/spread.json"), "utf8")));
  for (const x of f.headlines) plain(x.id, spreadSentence(x));
  for (const d of f.disclosures) plain("disclosure", d);
  assert.ok(f.headlines.some((x) => x.id === "hb2186" && x.label === "likely high"));
});
