// r7fix (judging panel round 7: funder, urban economist, econometrician, senator and house member). A near copy of a
// reviewed bill pasted with no bill number and no bill chosen is still weighed against that bill; one track record per
// ADU card; an ADU law the figure does not take into account is folded into the "likely high" label; the coverage line
// gives its reason; Montana's front page says why it is silent; the data collector is attributed, not asserted; the
// replication and status lines say what a stranger can do; the phone close is checked on the button's bottom edge.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { differsLine, mapBill, partsOf, reviewedDiff, sameStored } from "../../app/lib/billMapper.ts";
import { NEAR_SHARE, matchStoredBill, nearBillLine, nearStoredBill, sentenceTexts, wordingDiffLine, type BillTextsFile } from "../../app/lib/billText.ts";
import { ownResult, publishedResult } from "../../app/lib/ownScenario.ts";
import { formatCount } from "../../app/lib/stats.ts";
import type { Geo, WorkspaceFile } from "../../app/lib/workspace.ts";
import { factLines, withoutTrack } from "../../app/lib/knownFacts.ts";
import { foldedLaw, resultLabel, splitLabel } from "../../app/lib/resultLabels.ts";
import { coverageLine } from "../../app/lib/hero.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const SRC = (p: string) => readFileSync(join(ROOT, p), "utf8");
const head = J("app/public/bundles/pa/levers.json");
const F: LeversFile = joinLevers(head, head.block_files.map((p: string) => JSON.parse(readFileSync(join(PA, p), "utf8"))));
const W = J("app/public/bundles/pa/workspace.json") as WorkspaceFile;
const TEXTS = J("app/public/bundles/pa/bill_texts.json") as BillTextsFile;
const STATE: Geo = { kind: "state", id: null };
const HB2186 = SRC("bills/sources/HB2186_PN3373.txt");
const s = (q: readonly number[]) => `${formatCount(q[1]!)} (${formatCount(q[0]!)} to ${formatCount(q[2]!)})`;
const REVIEWED = s(publishedResult(W, "hb2186", "HB 2186", STATE, "Pennsylvania")!.figure!.q);

test("bill_texts.json holds each reviewed printing's sentence keys, remade from bills/sources", () => {
  for (const b of TEXTS.bills) {
    const keys = [...new Set(sentenceTexts(SRC(b.source)).map((t) => createHash("sha256").update(t.toLowerCase()).digest("hex").slice(0, 16)))];
    assert.deepEqual(b.sentences, keys, b.number);
    assert.ok(keys.length >= 10, b.number);
  }
  assert.ok(NEAR_SHARE >= 0.8 && NEAR_SHARE <= 0.9);
});

test("owner occupancy flipped, no bill number, no bill chosen: the reader finds HB 2186 and says where the text differs, with both figures", async () => {
  const flipped = HB2186.replace(/may not require owner-\s*occupancy/i, "may require owner-occupancy");
  assert.notEqual(flipped, HB2186);
  assert.equal(await matchStoredBill(flipped, TEXTS), null, "not the printing word for word");
  const near = (await nearStoredBill(flipped, TEXTS))!;
  assert.equal(near.bill.number, "HB 2186");
  assert.equal(near.found, near.total - 1);
  assert.deepEqual(near.differing, ["(10) A municipality may require owner-occupancy requirements of either the residential building or the accessory dwelling unit."]);
  assert.match(nearBillLine(near), /^This text holds \d+ of the \d+ sentences of HB 2186 as reviewed by Glassbox \(Printer's No\. 3373\), but it is not that printing word for word/);
  const part = partsOf(mapBill(flipped), {}).find((p) => p.base === "adu")!;
  assert.equal(sameStored(part), null);
  assert.equal(reviewedDiff(flipped, part, null), null, "without the near copy there is nothing to weigh it against");
  const d = reviewedDiff(flipped, part, near.bill.policy)!;
  assert.equal(d.name, "HB 2186");
  assert.match(d.rows[0]!.label, /owner/i);
  const mine = s(ownResult(F, part, STATE, "Pennsylvania").figure!.q);
  assert.equal(REVIEWED, "7,500 (3,900 to 13,500)");
  const line = differsLine(d, mine, REVIEWED, false);
  assert.match(line, /^Differs from HB 2186 as reviewed on: owner must live on site \(this text: towns may require it; as reviewed: towns may not require it\)\./);
  assert.ok(line.endsWith(`This text: ${mine}; the bill as reviewed: ${REVIEWED}.`), "no card sentence: no bill is chosen, so the card below is not HB 2186");
  assert.ok(differsLine(d, mine, REVIEWED, true).endsWith("The card and the budget panel further down describe HB 2186 as reviewed, not this text."));
});

test("setback changed to ten feet, no bill chosen: the settings equal HB 2186's, and the line quotes the sentence that differs, with both figures", async () => {
  const edited = HB2186.replace("no more than four feet", "no more than ten feet");
  assert.notEqual(edited, HB2186);
  const near = (await nearStoredBill(edited, TEXTS))!;
  assert.equal(near.bill.number, "HB 2186");
  assert.equal(near.differing.length, 1);
  assert.match(near.differing[0]!, /^A setback of no more than ten feet from the side and rear lot lines/);
  const part = partsOf(mapBill(edited), {}).find((p) => p.base === "adu")!;
  assert.equal(sameStored(part), "HB 2186", "the setback is not a setting of the reviewed run, so the settings read are HB 2186's");
  const line = wordingDiffLine(near.bill.number, near.differing, REVIEWED, REVIEWED, false);
  assert.match(line, /^Differs from HB 2186 as reviewed on: the wording of one sentence \("A setback of no more than ten feet/);
  assert.ok(line.includes(`This text: ${REVIEWED}; the bill as reviewed: ${REVIEWED}.`));
  assert.doesNotMatch(line, /[–—]/);
});

test("a near copy is never claimed for another bill: an unrelated text, another bill's own text, or a text naming another number", async () => {
  assert.equal(await nearStoredBill(SRC("bills/sources/CO_2024_HB1152.txt"), TEXTS), null);
  assert.equal((await nearStoredBill(SRC("bills/sources/SB1346_PN1747.txt"), TEXTS))?.bill.number, "SB 1346");
  assert.equal(await nearStoredBill(`Senate Bill 1346\n${HB2186.replace("four feet", "ten feet")}`, TEXTS), null);
  assert.equal(await nearStoredBill(HB2186.split("\n").slice(0, 40).join("\n"), TEXTS), null, "a fragment is not a near copy");
});

test("the reader is wired: a near copy is weighed on every way in, and the front page carries the chosen bill", () => {
  const up = SRC("app/src/components/BillUpload.tsx");
  assert.match(up, /nearStoredBill\(t, texts\)/);
  assert.match(up, /reviewedDiff\(pastedText, p, near\?\.policy \?\? chosen\)/);
  assert.match(up, /data-near-reviewed=/);
  assert.match(up, /d\.policy === chosen\)/);
  assert.match(SRC("app/src/components/hero/FrontDoor.tsx"), /paUploadHref\(BASE, sel === "PA" \? choice\?\.id : null\)/);
});

test("one track record per ADU card: the card's lines leave out the tuning-case track line where the label carries the held-out line", () => {
  const f = factLines({ p10: 1, p90: 2 }, "data", "Checked against two past reforms (California ADU laws, 2017; New Hampshire ADU law, 2017); results not yet conclusive.");
  assert.deepEqual(withoutTrack(f).lines.map((l) => l.key), ["range", "data"]);
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/Compare.tsx", "app/src/components/hero/HeroPanel.tsx", "app/src/components/workspace/Workspace.tsx"]) {
    assert.match(SRC(f), /heldOut=\{[^}]*carriesHeldOut\(/, f);
  }
  assert.match(SRC("app/src/components/ResultLabel.tsx"), /export const carriesHeldOut = \(label: Label \| null \| undefined\): boolean => label\?\.kind === "likely_high" && label\.mechanism === "adu";/);
  // the held-out line names only cases kept out of tuning; nothing on the app calls the tuning cases held out
  assert.match(SRC("app/lib/evidence.ts"), /past reforms kept out of the model's tuning/);
  for (const f of ["app/lib/knownFacts.ts", "app/lib/evidence.ts", "app/src/components/workspace/RangeContext.tsx"]) {
    assert.doesNotMatch(SRC(f), /(California|New Hampshire)[^.\n]{0,60}held[- ]out|held[- ]out[^.\n]{0,60}(California ADU|New Hampshire ADU)/, f);
  }
});

test("an ADU law the figure does not take into account folds into the likely-high label; the label's words stay whole and visible", () => {
  const card = (st: string) => (J(`app/public/bundles/${st}/answers.json`).choices as { mechanism: string; already_law?: string | null; kind: string; id: string }[]).find((c) => c.mechanism === "adu")!;
  const ca = foldedLaw(card("ca").already_law)!;
  assert.equal(ca.overstates, "This figure does not take California's ADU laws into account, so it likely overstates the homes this reform would add in California.");
  assert.match(ca.law, /^California already has state ADU laws, in force since 2017 \(SB 1069 and AB 2299/);
  assert.match(foldedLaw(card("ut").already_law)!.overstates, /Utah's ADU law into account, so it may overstate/);
  assert.match(foldedLaw(card("dc").already_law)!.overstates, /District of Columbia's ADU law into account, so it likely overstates/);
  assert.equal(foldedLaw(card("nh").already_law), null, "New Hampshire's credited law keeps its own line first");
  assert.equal(foldedLaw(null), null);
  // every uncredited note folds, and nothing of it is lost: the two parts are the note's own sentences
  for (const st of ["ca", "ut", "dc", "wa", "or", "ma", "me", "vt", "ia", "co", "az", "wv", "nc"]) {
    const n = card(st).already_law!;
    const f = foldedLaw(n)!;
    assert.ok(f, st);
    assert.ok(n.startsWith(`Read this first: ${f.law}`), st);
  }
  // the label itself is unchanged and leads; its first sentence is always shown
  const l = resultLabel(card("ca") as Parameters<typeof resultLabel>[0], null)!;
  assert.equal(l.kind, "likely_high");
  assert.match(splitLabel(l.text)[0], /^Likely high: /);
  const rl = SRC("app/src/components/ResultLabel.tsx");
  assert.match(rl, /\{lead\}\n\s*\{fold && <>\{" "\}<span className="result-label-law" data-overstates="1">\{fold\.overstates\}<\/span><\/>\}/);
  assert.match(SRC("app/src/theme/known-facts.css"), /\.result-label\[data-fold="1"\] \.result-label-why \{ display: inline; \}/);
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/Compare.tsx", "app/src/components/hero/HeroPanel.tsx", "app/src/components/workspace/Workspace.tsx"]) {
    assert.match(SRC(f), /!lawFolds\(/, f);
    assert.match(SRC(f), /law=\{/, f);
  }
});

test("the coverage line gives its plain reason, with no date", () => {
  const line = coverageLine(J("app/public/bundles/scorecard.json"))!;
  assert.match(line, /^Measured so far: 91\.0% of 2,943 counties scored over the first 9 months of this year fell inside the published county ranges, but the test record calls this not enough evidence: part of one year is a single period, its rule needs at least three periods before it judges the ranges, and more years of permits scored against their ranges would settle it\.$/);
  assert.match(J("validation/accuracy/e189_result.json").readings.protocol_v2_why, /1 independent period, below the 4 a time-series result needs and the 3 a calibration group needs/);
  assert.doesNotMatch(line, /\b20\d\d\b|January|February|March|April|May|June|July|August|September|October|November|December/);
});

test("Montana on the front page says why it shows nothing, in the words the other pages use", () => {
  const mt = (J("app/public/bundles/index.json").not_covered as { abbr: string; reason: string }[]).find((x) => x.abbr === "MT")!;
  assert.match(mt.reason, /kept back for a later test of the model and are not shown yet/);
  const fd = SRC("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /stateIndex\?\.not_covered\?\.find\(\(x\) => x\.abbr === askedAbbr\)/);
  assert.match(fd, /data-held-back=\{heldBack\.abbr\}>\{heldBack\.reason\}/);
});

test("who could collect better data is attributed to the data plan, never stated as fact", () => {
  const dv = SRC("app/src/components/DataValue.tsx");
  assert.doesNotMatch(dv, /Collected by \{/);
  assert.match(dv, /Could be collected by \{b\.collector\} \(listed in our data plan as \{b\.collector_role\}\)/);
  assert.match(SRC("pipeline/data_value_inputs.yaml"), /no agency was asked/);
});

test("replication and status lines say what a stranger can do, before and after the repository is public", () => {
  const readme = SRC("README.md"), rep = SRC("docs/REPLICATION.md"), disc = SRC("docs/DISCLOSURES.md");
  for (const [n, t] of [["README", readme], ["REPLICATION", rep], ["DISCLOSURES", disc], ["replication/README", SRC("replication/README.md")]] as const) {
    assert.doesNotMatch(t, /public clone rebuilds every|anyone can rebuild every published run|private today|not in the repository yet/, n);
  }
  assert.match(readme, /From a public clone, Pennsylvania and New Hampshire rebuild offline from the committed extracts/);
  const replay = SRC("docs/REPLAY_NATIONAL.md");
  const ui = SRC("app/src/components/EconomicEvidence.tsx");
  const archive = "https://glassbox-replication.pages.dev/";
  for (const text of [readme, rep, disc, replay, ui]) {
    assert.ok(text.includes(archive));
    assert.doesNotMatch(text, /archive.{0,30}(not published|unpublished)|unpublished original input archive/i);
  }
  for (const text of [readme, rep, replay, ui]) {
    assert.ok(text.includes("make national-tables"));
    assert.ok(text.includes('make verify-release NATIONAL_ARCHIVE="$HOME/Downloads/glassbox-replication-v1.0.0.tar.gz"'));
  }
  assert.ok(ui.includes(`<a href="${archive}"`));
  assert.ok(replay.includes("f1dcf93b2cfa1854cba05a5f06e48583f07ef3e54ce25ea11f47519d78a4e975"));
  assert.doesNotMatch(readme.split("\n")[6]!, /\d{4}-\d{2}-\d{2}/);
  assert.doesNotMatch(disc.split("\n")[10]!, /\d{4}-\d{2}-\d{2}/);
});

test("a bill chosen on a phone brings the answer card to the top; the stuck workspace bar is opaque", () => {
  const fd = SRC("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /setChoiceId\(e\.target\.value \|\| null\); billPicked\.current = !!e\.target\.value;/);
  assert.match(fd, /data-first=\{readParam\("bill"\) \|\| choice \? "answer" : "map"\}/);
  assert.match(SRC("app/src/theme/workspace.css"), /\.ws-bar \{ background: var\(--hero-panel-bg\); top: 0; border-radius: 0; \}/);
});
