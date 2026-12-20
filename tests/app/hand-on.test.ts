// Lane f7/handon (second judging round: house member item 3): the share card on the answer and district cards makes
// a one-page PDF and a PNG with the figure, the ruled range words, the label before the number, the bill name and
// status, the district and member, the source line and the run ID, every figure read from the committed bundles.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { hearingBrief, printableLink, publicLink, reporterQuestions, shareCard, shareFileName, type ShareInput } from "../../app/lib/handOn.ts";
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
  ({ answers: a, choice: a.choices.find((c) => c.id === id)!, economy: "typical", adu, link: "https://glassbox.example.org/?state=PA", made, modelVersion: "freeze-5", ...extra });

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
  assert.ok(t.includes("https://glassbox.example.org/?state=PA"), "link back to the public address");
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

// ------------------------------------------------------------------ senator item 4: what a reporter will ask
const nSentences = (s: string) => s.split(/(?<=[.!?])\s+(?=[A-Z])/).length;

test("what a reporter will ask: three to five questions, two sentences at most, plain words, figures from the bundle", () => {
  for (const st of readdirSync(join(ROOT, B))) {
    if (!existsSync(join(ROOT, B, st, "answers.json"))) continue;
    const a = parseAnswers(J(`${B}/${st}/answers.json`)) as AnswersFile;
    for (const c of a.choices) {
      const qs = reporterQuestions(input(a, c.id));
      if (c.not_available) { assert.equal(qs.length, 1, `${st} ${c.id}`); continue; }
      assert.ok(qs.length >= 3 && qs.length <= 5, `${st} ${c.id}: ${qs.length}`);
      for (const x of qs) {
        assert.ok(nSentences(x.a) <= 2, `${st} ${c.id}: ${x.a}`);
        assert.doesNotMatch(`${x.q} ${x.a}`, /[\u2013\u2014]|80%|\bP(10|50|90)\b|percentile|\blimit \d|\b[0-9a-f]{12}\b|\b[DER]-\d/, `${st} ${c.id}`);
        for (const w of BANNED) assert.doesNotMatch(`${x.q} ${x.a}`, w, `${st} ${c.id}`);
      }
      const q = c.conditions.typical!.five_year;
      assert.ok(qs[0]!.a.includes(formatCount(q.p50)) && qs[0]!.a.includes(`Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`), `${st} ${c.id}`);
    }
  }
  const reach = (id: string) => reporterQuestions(input(pa, id)).find((x) => x.q === "Does it cover Philadelphia and Pittsburgh?")!.a;
  assert.match(reach("hb2186"), /^In the project's reading, yes/);
  assert.match(reach("sb1346"), /^In the project's reading, no/);
  const mm = reporterQuestions(input(pa, "hb2185"));
  assert.ok(mm.some((x) => x.a === "Yes, and it ran high. Treat the figure as an upper end; the real effect is likely lower."));
  const d = reporterQuestions(input(pa, "sb1346", { area: { name: "Senate District 9", level: "senate", q: { p10: 70, p50: 230, p90: 602 }, members: [] } }));
  assert.equal(d[0]!.a, `About 230 more homes over five years (2027 to 2031) than under current law. Between 70 and 600 ${RANGE_CHANCE}.`);
  assert.ok(d.some((x) => x.q === "Why don't the district figures add up to the state figure?"));
});

test("the questions sit under the answer card, the map's answer card and its district card", () => {
  const fd = readFileSync(join(ROOT, "app/src/components/hero/FrontDoor.tsx"), "utf8");
  assert.equal((fd.match(/<ReporterQuestions /g) ?? []).length, 3);
  assert.match(readFileSync(join(ROOT, "app/src/components/AnswerCard.tsx"), "utf8"), /<ReporterQuestions input=/);
  const rq = readFileSync(join(ROOT, "app/src/components/ReporterQuestions.tsx"), "utf8");
  assert.match(rq, /<details className=/);  // closed by default: no open attribute
  assert.doesNotMatch(rq, /<details[^>]*\bopen\b/);
  assert.match(rq, /<summary className="reporter-qs-title">What a reporter will ask/);
});

test("the hearing brief: state and district figures, member, label, three likely questions, run ID; one page", () => {
  const mem = J(`${B}/members/pa.json`) as MembersFile;
  const draws = J(`${B}/pa/districts/draws.json`);
  for (const ch of ["house", "senate"] as const) for (const [id, row] of Object.entries(draws.districts[ch]) as [string, any][]) {
    for (const bill of ["hb2186", "sb1346"]) {
      const names = membersFor(mem, ch, id).map((m) => m.name!).filter(Boolean);
      const det = draws.detail?.[ch]?.[id]?.[bill];
      const p = hearingBrief(input(pa, bill, { billStatus: "Died at the end of the 2025 to 2026 session; analyzed as a proposal.",
        area: { name: `${ch === "house" ? "House" : "Senate"} District ${Number(id)}`, level: ch, q: det?.reached === false ? null : row[bill], members: names, membersAsOf: mem.as_of } }))!;
      const qs = p.blocks.filter((b) => b.kind === "q");
      assert.equal(qs.length, 3, `${ch} ${id}`);
      const bytes = pdfBytes(p, made);
      assert.equal((Buffer.from(bytes).toString("latin1").match(/\/Type \/Page\b/g) ?? []).length, 1);
      const t = pdfText(bytes).join(" ");
      assert.ok(t.includes(pa.runs[bill]!.run_id) && t.includes("Three likely questions"), `${ch} ${id}`);
      if (names.length) assert.ok(text(p).includes(names[0]!), `${ch} ${id}`);
    }
  }
});

// coordinator check: nothing here orders policy results by figure across kinds of reform, and transit is never first
test("share cards, hearing briefs and reporter questions each carry one result: no ordering across reforms, in any state", () => {
  for (const f of ["app/lib/handOn.ts", "app/lib/onePage.ts", "app/src/components/ShareCard.tsx", "app/src/components/ReporterQuestions.tsx"]) {
    assert.doesNotMatch(readFileSync(join(ROOT, f), "utf8"), /\.sort\(|rankEffects|toSorted\(/, f);
  }
  let states = 0;
  for (const st of readdirSync(join(ROOT, B))) {
    if (!existsSync(join(ROOT, B, st, "answers.json"))) continue;
    states++;
    const a = parseAnswers(J(`${B}/${st}/answers.json`)) as AnswersFile;
    for (const c of a.choices) {
      const others = a.choices.filter((o) => o.id !== c.id && !c.label.includes(o.label)).map((o) => o.label);
      const card = shareCard(input(a, c.id));
      const brief = hearingBrief(input(a, c.id));
      const qs = reporterQuestions(input(a, c.id)).map((x) => `${x.q} ${x.a}`).join(" ");
      for (const t of [card ? text(card) : "", brief ? text(brief) : "", qs]) {
        for (const o of others) assert.ok(!t.includes(o), `${st} ${c.id}: names ${o}`);
      }
    }
  }
  assert.ok(states >= 2, `${states} states`);
});

// demofix (rehearsal): the printed hearing brief showed the browser's local address. A page handed to others prints the
// tool's public address when the build has one configured, else no link line ("made with Glassbox").
test("no printable output contains a local address: the share card, its image and the hearing brief", () => {
  const LOCAL = /localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0/i;
  const locals = ["http://localhost:4195/workspace/?state=PA", "http://127.0.0.1:5173/?state=PA", "http://[::1]:8080/", "http://app.localhost/", "file:///tmp/x.html", null];
  for (const link of locals) {
    for (const make of [shareCard, hearingBrief]) {
      const page = make(input(pa, "hb2186", { link }))!;
      const t = text(page);
      assert.doesNotMatch(t, LOCAL, `${make.name} with ${link}`);
      assert.doesNotMatch(pdfText(pdfBytes(page)).join("\n"), LOCAL, `${make.name} PDF with ${link}`);
      assert.match(t, /Made [A-Z][a-z]+ \d+, \d{4} with Glassbox\. Every figure opens to its calculation, assumptions and sources in the tool\./);
    }
  }
  for (const make of [shareCard, hearingBrief]) assert.ok(text(make(input(pa, "hb2186"))!).includes("https://glassbox.example.org/?state=PA"), "a public address prints");
  assert.equal(printableLink("https://localhost/x"), null);
  assert.equal(publicLink(undefined, "/", "/workspace/", "?state=PA"), null, "no public address configured: no link");
  assert.equal(publicLink("https://glassbox.example.org/", "/", "/workspace/", "?state=PA"), "https://glassbox.example.org/workspace/?state=PA");
  assert.equal(publicLink("https://x.org/glassbox", "/glassbox/", "/glassbox/workspace/", ""), "https://x.org/glassbox/workspace/");
  assert.equal(publicLink("http://localhost:4195", "/", "/", ""), null, "a local public address is never printed either");
  const ui = readFileSync(join(ROOT, "app/src/components/ShareCard.tsx"), "utf8");
  assert.doesNotMatch(ui, /window\.location\.href/, "the card never prints the browser's own address");
});

test("Full reports retain the actual policy, economy and area, with no fallback report for unsupported selections", async () => {
  const { reportQuery } = await import("../../app/lib/handOn.ts");
  const a = parseAnswers(J(B + "/pa/answers.json")) as AnswersFile;
  const selected = input(a, "hb2186");
  for (const [level, id, expected] of [["house", "029", "house:029"], ["senate", "037", "senate:037"], ["counties", "42003", "county:42003"]] as const) {
    const area = { level, name: "Selected", id, q: { p10: 5, p50: 10, p90: 15 }, members: [] };
    const url = new URLSearchParams(reportQuery({ ...selected, area, economy: "downturn" })!);
    assert.deepEqual(Object.fromEntries(url), { state: "PA", policy: "hb2186", geo: expected, economy: "downturn" });
    assert.equal(reportQuery({ ...selected, area: { ...area, id: undefined } }), null);
    assert.equal(reportQuery({ ...selected, area: { ...area, uncertainReach: true } }), null);
  }
  assert.equal(new URLSearchParams(reportQuery(selected)!).get("geo"), "state");
  assert.equal(reportQuery({ ...selected, answers: { ...a, state_abbr: "OH" } }), null);
  assert.equal(reportQuery({ ...selected, choice: { ...selected.choice, id: "unknown" } }), null);
});
