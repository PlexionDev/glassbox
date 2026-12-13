// "How much do the choices matter?" (D-542): the plain sentences of the Methods and evidence page's spread section.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { ADU_RECORD_SENTENCE, STATE_SPREAD_WHY, stateSpreadParts, stateSpreadSentence, SPREAD_LEAD, SPREAD_STATUS, SPREAD_TITLE, parseSpread, spreadSentence, type SpreadHeadline } from "../../app/lib/spread.ts";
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

test("the ADU record sentence is pinned word for word and is plain", () => {
  assert.equal(ADU_RECORD_SENTENCE, "The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed.");
  plain("adu sentence", ADU_RECORD_SENTENCE);
  const src = readFileSync(join(ROOT, "app/src/components/SpreadSection.tsx"), "utf8");
  assert.ok(src.includes("ADU_RECORD_SENTENCE"), "the section shows the sentence");
});

const BUNDLE = join(ROOT, "app/public/bundles/spread.json");
test("state pages: one sentence from the state's own runs; WV at the top, AK above most; MT and PA never", { skip: !existsSync(BUNDLE) }, () => {
  const f = parseSpread(JSON.parse(readFileSync(BUNDLE, "utf8")));
  const L = f.state_lines!;
  assert.equal(stateSpreadSentence(L.WV!), "Other reasonable modelling choices all give a lower figure than this one, between 18,572 and 22,096; read it as the high end.");
  assert.equal(stateSpreadSentence(L.AK!), "Other reasonable modelling choices give between 4,801 and 5,561; this figure is above most of them.");
  assert.ok(!("MT" in L) && !("PA" in L), "Montana is held back and Pennsylvania has its own lines");
  assert.equal(Object.keys(L).length, 49);
  // every top-of-spread state is one of the record's high edges, and the wording follows the runs
  for (const [abbr, x] of Object.entries(L)) {
    const t = stateSpreadSentence(x);
    plain(abbr, t);
    assert.equal(t.includes("read it as the high end"), x.below_published === x.runs, abbr);
  }
  // the two shown numbers resolve through the page's pointers to the bundle, which copies the committed record
  const [, xs, , ys] = stateSpreadParts(L.WV!);
  assert.equal(xs, (18572).toLocaleString("en-US")); assert.equal(ys, (22096).toLocaleString("en-US"));
  plain("why", STATE_SPREAD_WHY);
});

test("the state page renders the line with anchored figures, a Methods link, and never for MT or PA", () => {
  const src = readFileSync(join(ROOT, "app/src/components/StatePanels.tsx"), "utf8");
  assert.match(src, /data-src="spread" data-path=\{`\/state_lines\/\$\{abbr\}\/min`\}/);
  assert.match(src, /data-src="spread" data-path=\{`\/state_lines\/\$\{abbr\}\/max`\}/);
  assert.ok(src.includes("methods/#choices"), "links to the Methods spread section");
  assert.ok(src.includes(`p.abbr !== "PA" && p.abbr !== "MT"`));
});
