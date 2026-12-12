// Lane f7/handon (second judging round: house member item 3): the share card on the answer and district cards makes
// a one-page PDF and a PNG with the figure, the ruled range words, the label before the number, the bill name and
// status, the district and member, the source line and the run ID, every figure read from the committed bundles.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { shareCard, shareFileName, type ShareInput } from "../../app/lib/handOn.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { membersFor, type MembersFile } from "../../app/lib/members.ts";
import { layout, paint, pdfBytes, pdfText, type OnePage } from "../../app/lib/onePage.ts";
import { BANNED } from "../../app/lib/outputs/doc.ts";
import { RESULT_LABELS, lockedAdu, resultLabel } from "../../app/lib/resultLabels.ts";
import { formatCount } from "../../app/lib/stats.ts";
import { diedLine } from "../../app/src/components/hero/rulings.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as any;
const B = "app/public/bundles";
const adu = lockedAdu(J(`${B}/accuracy.json`));
const pa = parseAnswers(J(`${B}/pa/answers.json`)) as AnswersFile;
const made = new Date("2026-12-12T12:00:00Z");
const text = (p: OnePage) => p.blocks.map((b) => b.text).join("\n");
const input = (a: AnswersFile, id: string, extra: Partial<ShareInput> = {}): ShareInput =>
  ({ answers: a, choice: a.choices.find((c) => c.id === id)!, economy: "typical", adu, link: "http://localhost/?state=PA", made, modelVersion: "freeze-5", ...extra });

test("the state card: label before the figure, the ruled range words, bill status, source line and run ID", () => {
  const bills = J(`${B}/pa/bills.json`);
  const status = diedLine(bills, null, "PA", "sb1346");
  assert.ok(status && /^Died at the end of the 2025 to 2026 session; analyzed as a proposal/.test(status));
  const x = input(pa, "sb1346", { billStatus: status });
  const page = shareCard(x)!;
  const q = x.choice.conditions.typical!.five_year;
  const kinds = page.blocks.map((b) => b.kind);
  assert.ok(kinds.indexOf("label") < kinds.indexOf("figure"), "the label comes before the number");
  assert.equal(page.blocks.find((b) => b.kind === "title")!.text, "SB 1346 (Senate ADU bill)");
  assert.equal(page.blocks.find((b) => b.kind === "status")!.text, status);
  assert.equal(page.blocks.find((b) => b.kind === "label")!.text, resultLabel(x.choice, adu)!.text);
  assert.match(page.blocks.find((b) => b.kind === "figure")!.text, new RegExp(`^About ${formatCount(q.p50)} added homes in Pennsylvania`));
  assert.equal(page.blocks.find((b) => b.kind === "range")!.text, `Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`);
  const t = text(page);
  assert.ok(t.includes(pa.runs.sb1346!.run_id) && t.includes(pa.runs.sb1346!.model_code_sha256), "run ID and model code");
  assert.ok(t.includes("http://localhost/?state=PA"), "link back");
  assert.equal(shareFileName(x), "glassbox-pa-sb1346");
});

test("the district card: the district's own figure, the statewide figure, the member, the caveat; it matches the district bundle", () => {
  const draws = J(`${B}/pa/districts/draws.json`);
  const man = J(`${B}/pa/districts/manifest.json`);
  const mem = J(`${B}/members/pa.json`) as MembersFile;
  const q = draws.districts.senate["009"].sb1346;
  const names = membersFor(mem, "senate", "009").map((m) => m.name!).filter(Boolean);
  assert.ok(names.length >= 1);
  const runId = man.scenarios.find((s: any) => s.id === "sb1346").run_id;
  const page = shareCard(input(pa, "sb1346", { area: { name: "Senate District 9", level: "senate", q, members: names, membersAsOf: mem.as_of, runId } }))!;
  const t = text(page);
  assert.match(t, new RegExp(`About ${formatCount(q.p50)} added homes in Senate District 9`));
  assert.ok(t.includes(`Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`));
  const s = pa.choices.find((c) => c.id === "sb1346")!.conditions.typical!.five_year;
  assert.ok(t.includes(`Statewide, Pennsylvania: about ${formatCount(s.p50)} added homes`));
  assert.ok(t.includes(`Represented in the Senate by ${names.join(" and ")}`));
  assert.ok(t.includes("District ranges likely understate uncertainty"));
  assert.ok(t.includes(runId));
  // a district the bill does not reach says so, with no range
  const nr = shareCard(input(pa, "sb1346", { area: { name: "House District 181", level: "house", q: null, members: [], runId } }))!;
  assert.match(text(nr), /Not reached by SB 1346: 0 added homes in House District 181\./);
  assert.ok(!nr.blocks.some((b) => b.kind === "range"));
});

test("scenarios carry their exact label; missing middle is said as an upper end", () => {
  for (const [id, mech] of [["middle", "missing_middle"], ["fees", "fees"], ["tod", "tod"], ["hb2155", "parking"]] as const) {
    const c = pa.choices.find((x) => x.id === id)!;
    if (c.not_available) continue;
    const page = shareCard(input(pa, id))!;
    assert.equal(page.blocks.find((b) => b.kind === "label")!.text, RESULT_LABELS[mech], id);
  }
  assert.match(shareCard(input(pa, "hb2185"))!.blocks.find((b) => b.kind === "figure")!.text, /^The model's figure, read as an upper end: about /);
});

test("every state's every result makes a one-page card, in plain words, PDF and PNG from the same lines", () => {
  let n = 0;
  for (const st of readdirSync(join(ROOT, B))) {
    if (!existsSync(join(ROOT, B, st, "answers.json"))) continue;
    const a = parseAnswers(J(`${B}/${st}/answers.json`)) as AnswersFile;
    for (const c of a.choices) for (const e of ["typical", "downturn"] as const) {
      const page = shareCard({ ...input(a, c.id), economy: e });
      if (!page) { assert.ok(!c.conditions[e], `${st} ${c.id} ${e}`); continue; }
      n++;
      const t = text(page);
      assert.doesNotMatch(t, /[–—]|80%|\bP(10|50|90)\b|percentile/, `${st} ${c.id}`);
      for (const w of BANNED) assert.doesNotMatch(t, w, `${st} ${c.id}`);
      const laid = layout(page);
      assert.ok(laid.scale >= 0.6, `${st} ${c.id}`);
      if (st === "pa" || st === "nh") {
        const bytes = pdfBytes(page, made);
        const s = Buffer.from(bytes).toString("latin1");
        assert.equal((s.match(/\/Type \/Page\b/g) ?? []).length, 1, `${st} ${c.id}: one page`);
        assert.ok(s.startsWith("%PDF-1.4") && s.trimEnd().endsWith("%%EOF"));
        const drawn: string[] = [];
        paint({ fillStyle: "", font: "", textBaseline: "", fillRect() {}, fillText(x: string) { drawn.push(x); } }, page);
        assert.deepEqual(drawn, pdfText(bytes), `${st} ${c.id}: the PNG draws the PDF's lines`);
      }
    }
  }
  assert.ok(n > 40, `${n} cards`);
});

test("the PDF's xref offsets point at its objects", () => {
  const bytes = pdfBytes(shareCard(input(pa, "hb2186"))!, made);
  const s = Buffer.from(bytes).toString("latin1");
  const xref = Number(/startxref\n(\d+)/.exec(s)![1]);
  const rows = s.slice(xref).split("\n").slice(3, 10);
  rows.forEach((r, i) => assert.ok(s.startsWith(`${i + 1} 0 obj`, Number(r.slice(0, 10))), `object ${i + 1}`));
});

test("the cards are mounted on the answer card, the map's answer card and its district card", () => {
  const fd = readFileSync(join(ROOT, "app/src/components/hero/FrontDoor.tsx"), "utf8");
  assert.equal((fd.match(/<ShareCard /g) ?? []).length, 3);
  assert.match(readFileSync(join(ROOT, "app/src/components/AnswerCard.tsx"), "utf8"), /<ShareCard input=/);
  assert.match(readFileSync(join(ROOT, "app/src/components/hero/HeroPanel.tsx"), "utf8"), /\{share\}/);
});
