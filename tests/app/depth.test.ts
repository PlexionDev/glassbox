/**
 * D-535 (depth lane; funder item 3, house member item 4, senator item 6, econometrician item 5).
 *
 * 1. Five random working states: each shows a current-law baseline, figures for all five contest benchmarks, and House
 *    and Senate district figures with district maps (Nebraska: its one chamber; the District of Columbia: none). A
 *    benchmark the state's run publishes with no figure (Colorado's transit benchmark: rail stop data missing) counts
 *    only when the state's label names it with the run's own reason. The seed is printed so a failing draw can be
 *    repeated (DEPTH_SEED=<n>); every listed state is also checked, so any five pass.
 * 2. The workspace opens for every state the front page lists (bundles/index.json): the workspace lists it, reads it
 *    back from its address, the front page's Full result sends it there, and the files the workspace reads exist and load
 *    (public budgets where the index says the state has them; a state without them is labelled partial and says so).
 * 3. The A, B or C data grade: the rule, its thresholds and every listed state's grade worked out from its folder.
 * 4. The calm-and-bust table: every share and count is the committed record's, the start years named on screen are the
 *    records' own, and nothing was rescored (the figures come only from display_figures.json, built from the records).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { BENCHMARKS, CHAMBER_NOTES, GRADE_RULE, HELD_DETAIL, basisText, dataGradeOf, fiscalFolderOf, gradeFromMissing, gradeShort, menuName, type CoverageIndex, type IndexState } from "../../app/lib/coverage.ts";
import { parseFiscal } from "../../app/lib/fiscal.ts";
import { buildIndex } from "../../app/scripts/build-index.ts";
import { workspaceStates, levelsFor } from "../../app/lib/scope.ts";
import { parseView, POLICIES_BY_STATE } from "../../app/lib/workspace.ts";
import { fullResult } from "../../app/lib/hero.ts";
import { loadBundle, type BundleReader } from "../../app/lib/loader.ts";
import { parseAnswers } from "../../app/lib/answers.ts";
import { parseDisplayFigures } from "../../app/lib/displayFigures.ts";
import { BUST_ORIGINS_Y1_5, BUST_ORIGINS_Y2_6, CALM_ORIGINS, HOLD_HIGH, HOLD_LOW, holdSummary, rangeHold } from "../../app/lib/rangeHold.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const readJ = (p: string): J => JSON.parse(readFileSync(p, "utf8")) as J;
const index = readJ(join(B, "index.json")) as unknown as CoverageIndex;
const fileReader = (dir: string): BundleReader => ({
  json: async (p: string) => JSON.parse(readFileSync(join(dir, p), "utf8")),
  text: async (p: string) => readFileSync(join(dir, p), "utf8"),
} as unknown as BundleReader);

/** What a state falls short of, in plain words (empty when it shows everything). */
function shortfalls(s: IndexState): string[] {
  const out: string[] = [];
  const dir = join(B, s.folder);
  const a = existsSync(join(dir, "answers.json")) ? parseAnswers(readJ(join(dir, "answers.json"))) : null;
  if (!a) return ["no answer bundle"];
  if (!a.context?.baseline_five_year) out.push("no current-law baseline");
  const published = new Set<string>(); // benchmarks the run publishes with no figure, named on the state's label
  for (const b of BENCHMARKS) {
    const c = a.choices.find((x) => b.scenarios.includes(x.scenario) && !x.not_available && x.conditions.typical);
    const na = a.choices.find((x) => b.scenarios.includes(x.scenario) && x.not_available)?.not_available;
    if (!c && na && s.coverage?.scenarios.missing.some((m) => m.id === b.id && m.reason === na)) published.add(b.id);
    else if (!c) out.push(`no ${b.label} benchmark figure`);
  }
  const need = CHAMBER_NOTES[s.abbr]?.chambers ?? ["house", "senate"];
  if (need.length) {
    if (!existsSync(join(dir, "districts", "draws.json"))) out.push("no district bundle");
    else {
      const d = readJ(join(dir, "districts", "draws.json"));
      for (const ch of need) {
        const ds = Object.values((d.districts?.[ch] ?? {}) as Record<string, Record<string, unknown>>);
        if (!ds.length) out.push(`no ${ch} district figures`);
        // every state but Pennsylvania (whose districts carry its bills) carries all five benchmarks by district
        if (s.abbr !== "PA") for (const id of BENCHMARKS.map((x) => x.id)) if (!published.has(id) && ds.some((x) => !x[id])) out.push(`${ch} districts lack the ${id} benchmark`);
      }
      if (!existsSync(join(dir, "districts", "shapes.json"))) out.push("no district maps");
    }
  }
  return [...new Set(out)];
}

test("five random working states each show a baseline, all five benchmarks and House and Senate districts", () => {
  const seed = Number(process.env.DEPTH_SEED ?? Date.now() % 100000);
  let x = seed || 1;
  const rnd = () => ((x = (x * 48271) % 2147483647) / 2147483647);
  const pool = [...index.states];
  const five: IndexState[] = [];
  while (five.length < Math.min(5, index.states.length)) five.push(pool.splice(Math.floor(rnd() * pool.length), 1)[0]!);
  const report = five.map((s) => `${s.abbr}: ${shortfalls(s).join("; ") || "complete"}`);
  console.log(`depth check, seed ${seed}: ${report.join(" | ")}`);
  for (const s of five) assert.deepEqual(shortfalls(s), [], `${s.name} (seed ${seed})`);
});

test("every listed state passes the same check, so any five drawn pass", () => {
  assert.ok(index.states.length >= 5);
  for (const s of index.states) assert.deepEqual(shortfalls(s), [], s.name);
});

test("the workspace opens for every state the front page lists", async () => {
  const list = workspaceStates(index);
  for (const s of index.states) {
    assert.ok(list.some((w) => w.abbr === s.abbr), `${s.name} is in the workspace's State menu`);
    assert.equal(parseView(`?state=${s.abbr}`, 2031).state, s.abbr, `${s.name}: the workspace reads its address`);
    assert.ok(POLICIES_BY_STATE[s.abbr]?.includes("current"));
    assert.equal(fullResult("/", s.abbr, null, "typical", true).kind, "workspace", `${s.name}: Full result opens the workspace`);
    const dir = join(B, s.folder);
    assert.ok(existsSync(join(dir, "answers.json")), `${s.name}: answers.json`);
    parseAnswers(readJ(join(dir, "answers.json")));
    if (fiscalFolderOf(s.abbr, index)) parseFiscal(readJ(join(dir, "fiscal.json")));
    else {
      assert.ok(!existsSync(join(dir, "fiscal.json")), `${s.name}: has public budgets the index does not list`);
      assert.equal(s.coverage?.level, "partial", `${s.name}: no public budgets, so not complete`);
      assert.ok(s.coverage?.missing.includes("No public budgets panel."), `${s.name}: its label says it has no public budgets`);
    }
    if (s.abbr === "PA") for (const f of ["history.json", "workspace.json", "levers.json"]) assert.ok(existsSync(join(dir, f)), `PA: ${f}`);
    const levels = levelsFor(s.abbr, list);
    if (s.districts) {
      const b = await loadBundle(fileReader(join(dir, "districts")));
      for (const l of levels) if (l === "house" || l === "senate") assert.ok(b.districts.some((d) => d.chamber === l), `${s.name}: ${l} districts load`);
    } else assert.deepEqual(levels, ["states"]);
  }
  // a state without results still opens the national view, never the workspace
  for (const h of index.not_covered ?? []) assert.notEqual(fullResult("/", h.abbr, null, "typical", false).kind, "workspace", h.name);
  assert.equal(parseView("?state=MT", 2031).state, "PA", "Montana is held back: the workspace never opens it");
});

test("data grade: the rule in plain words, its thresholds, and each listed state's grade from its own folder", () => {
  assert.equal(gradeFromMissing(0), "A"); assert.equal(gradeFromMissing(1), "A");
  assert.equal(gradeFromMissing(2), "B"); assert.equal(gradeFromMissing(3), "C");
  assert.equal(gradeFromMissing(4), "C"); assert.equal(gradeFromMissing(5), "C");
  assert.match(GRADE_RULE, /A: all but at most one are used\. B: all but two are used\. C: three or more are not used\./);
  assert.match(GRADE_RULE, /District figures and figures for the five contest benchmarks are results, not data/);
  assert.match(GRADE_RULE, /include outcomes held back for future tests of the model/);
  assert.doesNotMatch(GRADE_RULE, /missing/, "a held kind is never called missing data");
  assert.match(GRADE_RULE, /not the state, its laws or its housing market/);
  // a kind that cannot apply is not counted as missing (the District of Columbia has no legislature)
  const dcCoverage = { level: "complete" as const, label: "Complete", scenarios: { with_figures: BENCHMARKS.map((b) => b.id), missing: [] }, chambers: [], districts_note: CHAMBER_NOTES.DC!.note, missing: [] };
  const dc = dataGradeOf({ abbr: "DC", coverage: dcCoverage, counties: { fitted: 1, of: 1 }, parcelCounties: 0, lawLedger: false, history: false, towns: 0 });
  assert.equal(dc.layers.find((l) => l.id === "districts")!.status, "n/a");
  assert.equal(dc.missing, 4); assert.equal(dc.grade, "C");
  // demofix: district and benchmark figures are results, shown and never counted; only local data inputs count
  assert.deepEqual(dc.layers.filter((l) => !l.counted).map((l) => l.id), ["districts", "benchmarks"]);
  const thin = dataGradeOf({ abbr: "KS", coverage: { ...dcCoverage, chambers: ["house", "senate"], districts_note: null }, counties: { fitted: 105, of: 105 }, parcelCounties: 0, lawLedger: true, history: false, towns: 0 });
  assert.equal(thin.layers.find((l) => l.id === "districts")!.status, "yes");
  assert.equal(thin.missing, 3, "no parcels, history and towns held: three of five local inputs not used");
  assert.equal(thin.grade, "C", "district maps and benchmark figures do not lift a thin state's grade");
  assert.equal(gradeShort(thin), "Data grade C: 2 of 5 kinds of local data used");
  assert.match(basisText(thin), /^uses each county's own permit history and the state's housing laws already in force; does not use eligible lots from county parcel records/);
  // outside Pennsylvania, history and town figures are held for testing, with the plain reason, not called missing
  for (const id of ["history", "towns"]) {
    const l = dc.layers.find((x) => x.id === id)!;
    assert.equal(l.status, "held"); assert.equal(l.detail, HELD_DETAIL); assert.doesNotMatch(l.detail, /missing/);
  }
  const pa0 = dataGradeOf({ abbr: "PA", coverage: dcCoverage, counties: { fitted: 1, of: 1 }, parcelCounties: 1, lawLedger: true, history: false, towns: 0 });
  assert.equal(pa0.layers.find((x) => x.id === "history")!.status, "no", "Pennsylvania's own permit rows are not held");
  // the committed grades are the ones the folders give
  const built = buildIndex(ROOT);
  for (const s of index.states) {
    assert.ok(s.grade, `${s.name} has a grade`);
    assert.deepEqual(s.grade, JSON.parse(JSON.stringify(built.states.find((x) => x.abbr === s.abbr)!.grade)));
    assert.equal(s.grade!.layers.length, 7);
    assert.equal(s.grade!.layers.filter((l) => l.counted).length, 5);
    assert.equal(s.grade!.missing, s.grade!.layers.filter((l) => l.counted && (l.status === "no" || l.status === "held")).length);
    assert.match(menuName(s), new RegExp(`data grade ${s.grade!.grade}\\)$`));
  }
  // facts about the files, checked one by one for the five states built before the rollout
  const g = Object.fromEntries(index.states.map((s) => [s.abbr, s.grade!.grade]));
  assert.equal(g.PA, "A", "Pennsylvania: every kind present");
  assert.equal(g.KS, "C", "Kansas: no county parcel data; only its county permits and its law list are local inputs");
  // the page shows what each grade is based on
  const ui = readFileSync(join(ROOT, "app/src/components/DataGrade.tsx"), "utf8");
  assert.match(ui, /Counted in the grade\?/); assert.match(ui, /data-grade-basis/);
  for (const s of index.states) {
    const dir = join(B, s.folder);
    const lay = Object.fromEntries(s.grade!.layers.map((l) => [l.id, l.status]));
    assert.equal(lay.law_ledger, existsSync(join(dir, "baseline_laws.json")) ? "yes" : "no", s.name);
    assert.equal(lay.history, existsSync(join(dir, "history.json")) ? "yes" : s.abbr === "PA" ? "no" : "held", s.name);
  }
});

test("calm and bust years: every share and count is the record's, and the start years on screen are the records' own", () => {
  const f = parseDisplayFigures(readJ(join(B, "display_figures.json")));
  const rows = rangeHold(f)!;
  assert.deepEqual(rows.map((r) => r.id), ["calm", "all", "bust1", "bust2"]);
  const hum = readJ(join(ROOT, "validation", "humming.json"));
  const e188 = readJ(join(ROOT, "validation", "accuracy", "e188_result.json"));
  const at = (doc: J, ptr: string) => ptr.split("/").slice(1).reduce((x: J, k) => x[k], doc);
  for (const r of rows) for (const c of [r.state, r.county]) {
    const [path, ptr] = c.cite.split("#");
    const doc = path === "validation/humming.json" ? hum : path === "validation/accuracy/e188_result.json" ? e188 : null;
    assert.ok(doc, `${r.id}: ${path} is a committed record`);
    assert.equal(at(doc!, ptr!), c.value, `${r.id}: ${c.cite}`);
    assert.equal(c.text, `${(100 * c.value).toFixed(1)}%`);
  }
  // the start years named on screen
  assert.deepEqual(hum.criteria[0].leak_free_origins.origins, CALM_ORIGINS);
  const pooled = (w: string) => Object.entries(e188.pools[w].by_origin as Record<string, J>).filter(([, v]) => typeof v.pools !== "string").map(([o]) => o);
  assert.deepEqual(pooled("h1_5"), BUST_ORIGINS_Y1_5);
  assert.deepEqual(pooled("h2_6"), BUST_ORIGINS_Y2_6);
  assert.equal(at(e188, "/humming_criteria/y1_5/freeze3/1_calibration/state/independent_periods"), 2);
  assert.equal(at(e188, "/humming_criteria/y2_6/freeze3/1_calibration/state/independent_periods"), 1);
  // plain wording where coverage is weaker: outside the band the reading says which way
  for (const r of rows) for (const c of [r.state, r.county]) {
    if (c.value < HOLD_LOW) assert.match(c.reading, /too narrow/);
    else if (c.value > HOLD_HIGH) assert.match(c.reading, /wider than needed/);
    else assert.equal(c.reading, "close to four in five");
  }
  const calm = rows.find((r) => r.id === "calm")!, bust = rows.find((r) => r.id === "bust2")!;
  assert.match(calm.state.reading, /wider than needed/);
  assert.match(bust.state.reading, /too narrow/);
  const text = [holdSummary(rows), ...rows.flatMap((r) => [r.label, r.years, r.note ?? "", r.state.reading, r.county.reading])].join(" ");
  assert.match(text, /nothing was rescored/);
  assert.doesNotMatch(text, /80%|[–—]/, "range wording: four in five, never 80%; no dashes");
});
