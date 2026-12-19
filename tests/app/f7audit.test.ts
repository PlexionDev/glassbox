// f7/audit (outside reviewer of the live site): the comparison's economy note says what the numbers do in each economy;
// the trace under a non-typical economy leads with that economy's own quantiles, source field and rounding; the
// shareable documents and the share card carry the card's label, status line, run ID and track-record sentence, and
// district documents the district caveat; New Hampshire's town records are described from one record; the sensitivity
// chart names its measure above the chart; no page promises every state while one is held back; the two grades are
// named apart; the comparison opens with a compact summary of medians and ranges.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { economyCompareNote, economyTraceSteps, parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { GRADE_RULE, gradeShort, paOnlyNote, type CoverageIndex } from "../../app/lib/coverage.ts";
import { heldOutLine, parseEvidence } from "../../app/lib/evidence.ts";
import { hearingBrief, shareCard, type ShareInput } from "../../app/lib/handOn.ts";
import { pdfBytes, pdfText } from "../../app/lib/onePage.ts";
import { docHtml } from "../../app/lib/outputs/doc.ts";
import { generate, makeCtx, type DocKind } from "../../app/lib/outputs/generate.ts";
import { RESULT_LABELS, lockedAdu, resultLabel } from "../../app/lib/resultLabels.ts";
import { DISTRICT_CAVEAT } from "../../app/lib/select.ts";
import { formatCount } from "../../app/lib/stats.ts";
import { bundles, CSS } from "../../app/scripts/build-outputs.ts";
import type { Geo, PolicyId } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const SRC = (p: string) => readFileSync(join(ROOT, p), "utf8");
const B = "app/public/bundles";
const pa = parseAnswers(J(`${B}/pa/answers.json`)) as AnswersFile;
const ev = parseEvidence(J(`${B}/evidence.json`));
const adu = lockedAdu(J(`${B}/accuracy.json`));
const STATUS = "died at the end of the 2025 to 2026 session; analyzed as a proposal";
const visible = (html: string) => html.replace(/<style>[\s\S]*?<\/style>/, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").replace(/ ([.,;)])/g, "$1");

test("item 1: the comparison's economy note says what each card's numbers do, and the numbers agree", () => {
  assert.doesNotMatch(SRC("app/src/components/Compare.tsx"), /ranges that do not depend on it \(ADU, missing middle and transit-oriented today\) stay as under typical/);
  assert.match(SRC("app/src/components/Compare.tsx"), /economyCompareNote\(/);
  for (const abbr of ["pa", "nh", "ca"]) {
    const a = parseAnswers(J(`${B}/${abbr}/answers.json`)) as AnswersFile;
    const cards = a.choices.filter((c) => !c.not_available);
    const exp = economyCompareNote(cards, "expansion"), down = economyCompareNote(cards, "downturn");
    const of = (mech: string) => cards.filter((c) => c.mechanism === mech);
    for (const mech of ["adu", "missing_middle", "tod"]) for (const c of of(mech)) {
      assert.deepEqual(c.conditions.expansion!.five_year, c.conditions.typical!.five_year, `${abbr} ${c.id}: same as typical under expansion`);
      assert.ok(c.conditions.downturn!.five_year.p50 < c.conditions.typical!.five_year.p50, `${abbr} ${c.id}: lower under downturn`);
    }
    assert.match(exp, /ADU, missing middle and transit-oriented ranges stay as under typical/, abbr);
    assert.match(exp, /Parking and fee ranges move with the current-law comparison, so they are higher than under typical\./, abbr);
    assert.doesNotMatch(down, /stay as under typical/, `${abbr}: no card stays as under typical in a downturn`);
    assert.match(down, /ADU, missing middle and transit-oriented ranges do not read the current-law comparison either, but they take a separate downturn stress path \(a stress assumption, not a fitted relationship\), so they are lower than under typical\./, abbr);
    assert.match(down, /Parking and fee ranges move with the current-law comparison, so they are lower than under typical\./, abbr);
    for (const t of [exp, down]) { assert.doesNotMatch(t, /[–—]|\b[DER]-\d/); assert.doesNotMatch(t, /80%/); }
  }
  // the reviewer's case: Pennsylvania's missing middle and transit in a downturn
  const mm = pa.choices.find((c) => c.id === "middle")!, tod = pa.choices.find((c) => c.id === "tod")!;
  assert.deepEqual([formatCount(mm.conditions.typical!.five_year.p50), formatCount(mm.conditions.downturn!.five_year.p50)], ["5,200", "2,400"]);
  assert.deepEqual([formatCount(tod.conditions.typical!.five_year.p50), formatCount(tod.conditions.downturn!.five_year.p50)], ["7,700", "4,600"]);
  assert.equal(economyCompareNote(pa.choices, "typical"), "");
});

test("item 2: under a downturn the trace leads with the downturn's own quantiles, field and rounding", () => {
  const fees = pa.choices.find((c) => c.id === "fees")!;
  const steps = economyTraceSteps(pa, fees, "downturn");
  const d = fees.conditions.downturn!;
  assert.match(steps[0]!.label, /under the downturn economy/);
  assert.equal(steps[0]!.value, `10th percentile ${d.five_year.p10.toLocaleString("en-US")}, shown as ${formatCount(d.five_year.p10)}; median 5,718, shown as 5,700; 90th percentile ${d.five_year.p90.toLocaleString("en-US")}, shown as ${formatCount(d.five_year.p90)}`);
  assert.match(steps[0]!.source!, /conditions\/downturn\/five_year, from the run JSON economy_conditions\.conditions\.downturn\.increments_five_year\.fee_benchmark/);
  assert.match(steps[1]!.value, /median 77,564, shown as 77,600/);
  assert.ok(!steps.some((s) => /10,193|138,064/.test(s.value)), "no typical-economy figure in the downturn's own steps");
  assert.match(steps[2]!.label, /Rounding from raw to shown/);
  assert.deepEqual(economyTraceSteps(pa, fees, "typical"), []);
  const show = SRC("app/src/components/ShowMath.tsx");
  assert.ok(show.indexOf("economyTraceSteps(answers, c, focus.economy!)") < show.indexOf("<h3>Equation"), "the economy's own figures come first");
  assert.match(show, /typical economy only/);
});

const DOCS: DocKind[] = ["report", "memo", "summary"];
const doc = (geo: Geo, policy: PolicyId, kind: DocKind) => visible(docHtml(generate(makeCtx(bundles(geo), { geo, policy, economy: "typical", user: {} }), kind), CSS));
test("item 4: memo, report and plain summary carry the card's label, status line, run ID and track record; district documents the caveat", () => {
  const held = heldOutLine(ev)!;
  assert.ok(held);
  for (const geo of [{ kind: "state", id: null }, { kind: "house", id: "012" }, { kind: "senate", id: "037" }] as Geo[]) for (const kind of DOCS) {
    const hb2186 = doc(geo, "hb2186", kind), hb2185 = doc(geo, "hb2185", kind);
    const at = `${kind} ${geo.kind}`;
    // the ADU label as the card gives it, its ratio read from the record
    const [lead] = resultLabel(pa.choices.find((c) => c.id === "hb2186")!, adu)!.text.split(", inside the registered band");
    assert.ok(hb2186.includes(lead!), `${at}: ADU label`);
    assert.ok(hb2186.includes("This check was scored once on an earlier model version; the current figures were not rescored."), at);
    assert.ok(hb2186.includes(held), `${at}: the card's track-record sentence`);
    assert.ok(hb2185.includes(`Read first: ${RESULT_LABELS.missing_middle}`), `${at}: missing-middle label word for word`);
    for (const [t, run] of [[hb2186, pa.runs.hb2186!.run_id], [hb2185, pa.runs.hb2185!.run_id]] as const) {
      assert.ok(t.includes(`Status: ${STATUS}.`), `${at}: status line`);
      assert.ok(kind === "memo" ? t.includes(` run ${run} (run file checksum`) : t.includes(`Published run ${run}.`), `${at}: run ID`);
      if (kind !== "memo") assert.equal(t.includes(DISTRICT_CAVEAT), geo.kind !== "state", `${at}: district caveat on district documents only`);
      assert.ok(t.indexOf(`Status: ${STATUS}`) < t.search(/would likely add about/), `${at}: the card's lines come before the answer`);
    }
  }
});

test("item 4: the share card and the hearing brief carry the label, status, run ID and track record in the rendered PDF", () => {
  const held = heldOutLine(ev)!;
  const status = `Died at the end of the 2025 to 2026 session; analyzed as a proposal.`;
  const x = (id: string, extra: Partial<ShareInput> = {}): ShareInput => ({ answers: pa, choice: pa.choices.find((c) => c.id === id)!, economy: "typical", adu, link: null, made: new Date("2026-12-19T12:00:00Z"), billStatus: status, evidence: held, ...extra });
  const draws = J(`${B}/pa/districts/draws.json`);
  for (const make of [shareCard, hearingBrief]) {
    for (const [id, area] of [["hb2186", null], ["hb2186", { name: "Senate District 9", level: "senate", q: draws.districts.senate["009"].hb2186, members: [] }], ["hb2185", null]] as const) {
      const page = make(x(id, { area: area as ShareInput["area"] }))!;
      const t = pdfText(pdfBytes(page, new Date("2026-12-19T12:00:00Z"))).join(" ").replace(/\s+/g, " ");
      const label = resultLabel(pa.choices.find((c) => c.id === id)!, adu)!.text;
      assert.ok(t.includes(label), `${make.name} ${id}: label`);
      assert.ok(t.includes(status), `${make.name} ${id}: status`);
      assert.ok(t.includes(pa.runs[id]!.run_id), `${make.name} ${id}: run ID`);
      assert.equal(t.includes(held), id === "hb2186", `${make.name} ${id}: track record beside the ADU label only`);
      if (area) assert.ok(t.includes(DISTRICT_CAVEAT), `${make.name}: district caveat`);
    }
  }
});

test("item 5: New Hampshire's town records are described from its own grade record", () => {
  const index = J(`${B}/index.json`) as CoverageIndex;
  const nh = index.states.find((s) => s.abbr === "NH")!.grade!;
  const towns = nh.layers.find((l) => l.id === "towns")!;
  assert.equal(towns.status, "yes");
  assert.match(towns.detail, /^\d[\d,]* towns and places$/);
  const note = paOnlyNote("New Hampshire", nh);
  assert.doesNotMatch(note, /town/i, "town records are used for New Hampshire, so the note never calls them held");
  assert.match(note, /Permit history by year is not used for New Hampshire/);
  assert.doesNotMatch(GRADE_RULE, /Outside Pennsylvania, the permit records by year and for towns are not used/);
  const ks = index.states.find((s) => s.abbr === "KS")!.grade!;
  assert.match(paOnlyNote("Kansas", ks), /Permit history by year and town permit records are not used for Kansas/);
  assert.match(gradeShort(nh), /^Data grade [ABC]: \d of 5 kinds of local data used$/);
});

test("items 6, 7, 8 and 9: chart heading, 49 states and DC, the two grades named apart, the comparison summary", () => {
  const res = SRC("app/src/components/workspace/Results.tsx");
  assert.ok(res.indexOf("data-sensitivity-heading") < res.indexOf("<Tornado"), "the heading sits above the chart");
  const hb = pa.choices.find((c) => c.id === "hb2186")!.sensitivity_measure!;
  assert.equal(`${hb.label.replace(/\s*\(.*\)\s*$/, "")} only, reference ${formatCount(hb.p50)}`, "Detached ADUs only, reference 3,300");
  const hero = J(`${B}/hero.json`);
  assert.equal(hero.baselines.length, 50, "49 states and DC on the national map");
  for (const f of ["app/src/components/GuidedAnswer.tsx", "app/src/components/NationalMap.tsx", "app/src/components/NotCovered.tsx", "app/src/entries/national.tsx", "app/index.html", "app/national/index.html", "app/lib/hero.ts", "app/lib/town/ui.ts"]) {
    assert.doesNotMatch(SRC(f), /For every state, the|[Ee]very state's (figures|current-law path|five-year count)|table of every state|works in every state|in every state, on a plain map|<caption>Every state/, f);
  }
  assert.match(SRC("app/src/components/GuidedAnswer.tsx"), /For each of 49 states and DC/);
  assert.match(SRC("app/src/components/EvidenceTables.tsx"), /<th scope="col">Evidence grade<\/th>/);
  assert.match(SRC("app/src/components/DataGrade.tsx"), /<th scope="col">Data grade<\/th>/);
  const cmp = SRC("app/src/components/Compare.tsx");
  assert.ok(cmp.indexOf("data-compare-summary") < cmp.indexOf("compare-picks"), "the summary comes before the picks and the cards");
  assert.match(cmp, /chosen\.filter\(\(c\) => c\.mechanism === "adu"\), \.\.\.chosen\.filter\(\(c\) => c\.mechanism !== "adu"\)/, "ADU first, the rest in the order picked");
  assert.doesNotMatch(cmp.slice(cmp.indexOf("data-compare-summary") - 2000, cmp.indexOf("data-compare-summary")), /\.sort\(/, "the summary rows are never ranked");
});
