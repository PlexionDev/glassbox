// D-480 (Paul, 2026-12-10): the single "low / medium / high confidence" label is gone. Beside each result three short
// lines say what is known: the range, the data it is built on, and its track record (app/lib/knownFacts.ts). Checked
// here: every wording branch; the lines for every shipped bundle choice, read back from the grades the bundles already
// store (no bundle changes); the published wording in app/display_rules.json matches the code; and no on-screen text or
// generated brief carries "low confidence", "medium confidence", "high confidence" or a bare "Confidence:" label.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { derivedSteps, parseAnswers, zoningLine, type AnswersFile } from "../../app/lib/answers.ts";
import {
  AREA_NOTE, BASELINE_DATA, FACT_LABELS, KNOWN_PLAIN, LOT_WORDS, RANGE_CHANCE, TIER_WORDS, TRACK_WORDS, WORDING_RULES, YOURS_NOTE, ZONING_WORDS,
  OLD_RANGE_LIMIT, RANGE_LIMIT, plainLimit, type Backtests,
  baselineFacts, countWord, dataFact, dataFacts, knownFacts, plainReason, rangeFact, trackFact, trackFacts,
} from "../../app/lib/knownFacts.ts";
import { knownPlain } from "../../app/lib/results.ts";
import { heroAnswer } from "../../app/lib/hero.ts";
import { panelPlain, type StatePanelFile } from "../../app/lib/statePanel.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";
import { BACKTEST_IDS, backtests, parseDisplayFigures } from "../../app/lib/displayFigures.ts";
import { FEE_RESPONSE_IDS, LEVER_GROUPS, leverEvidence } from "../../app/lib/levers.ts";
import { buildDisplayFigures } from "../../app/scripts/build-display-figures.ts";
import { checkDoc, docHtml } from "../../app/lib/outputs/doc.ts";
import { generate, makeCtx } from "../../app/lib/outputs/generate.ts";
import { bundles, CSS } from "../../app/scripts/build-outputs.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const STATES = ["pa", "nh", "in", "ks", "ok"];
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const bundle = (st: string) => parseAnswers(J(join(PUB, st, "answers.json")));

/** The withdrawn label, in any case: a level word before "confidence", or "Confidence:" used as a label. */
const LABEL = /\b(?:low|medium|high)\s+confidence\b|\bconfidence\s*:/i;
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");
const noLabel = (where: string, s: string | null | undefined) => { if (s) assert.doesNotMatch(s, LABEL, `${where}: ${s.slice(0, 200)}`); };
const plainText = (where: string, s: string) => {
  noLabel(where, s);
  assert.doesNotMatch(s, /[–—]/, `${where}: a dash`);
  assert.doesNotMatch(s, /\b[DER]-\d{2,4}\b/, `${where}: a record code`);
  assert.doesNotMatch(s, BANNED, `${where}: a banned word`);
};

// ---------------------------------------------------------------- wording branches

test("range line: the range as a statement about the simulated futures, not a promised hit rate", () => {
  assert.equal(rangeFact({ p10: 4583, p90: 14160 }), "Between 4,583 and 14,160 in four of every five of the model's simulated futures.");
  assert.equal(RANGE_CHANCE, "in four of every five of the model's simulated futures");
});

test("data line: each ledger tier, worded as the ledger defines it, for reforms that count no lots", () => {
  assert.equal(dataFact({ tier: "T1", lots: null, zoning: null }), TIER_WORDS.T1);
  assert.equal(dataFact({ tier: "T2", lots: null, zoning: null }), "Built on statewide parcel or land-use maps; no statewide zoning map.");
  assert.equal(dataFact({ tier: "T3", lots: null, zoning: null }), "Built on county parcel data where counties publish it; no statewide map.");
  assert.equal(dataFact({ tier: "T4", lots: null, zoning: null }), "Built on national data and statewide averages; no usable state parcel data.");
  assert.equal(dataFact({ tier: "R", lots: null, zoning: null }), TIER_WORDS.R);
  assert.throws(() => dataFact({ tier: "T9", lots: null, zoning: null }), /no wording for data tier T9/);
});

test("data line: lot counts from county parcel records in every, most, a few or no counties", () => {
  assert.equal(dataFact({ tier: "T1", lots: { parcel: 10, of: 10 }, zoning: null }), LOT_WORDS.all);
  assert.equal(dataFact({ tier: "T1", lots: { parcel: 5, of: 10 }, zoning: null }), LOT_WORDS.most);
  assert.equal(dataFact({ tier: "T3", lots: { parcel: 4, of: 67 }, zoning: null }), "Built mostly on statewide averages; county parcel data in only a few counties.");
  assert.equal(dataFact({ tier: "T4", lots: { parcel: 0, of: 102 }, zoning: null }), "Built on statewide averages: lot counts are estimated from Census housing counts, not county parcel data.");
  assert.throws(() => dataFact({ tier: "T3", lots: { parcel: 0, of: 0 }, zoning: null }), /no counties/);
});

test("data line: the zoning share, borrowed or assumed, is added for missing middle", () => {
  assert.equal(dataFact({ tier: "T3", lots: { parcel: 4, of: 67 }, zoning: { kind: "borrowed", n: 61, of: 67 } }), `${LOT_WORDS.few} ${ZONING_WORDS.borrowed}`);
  assert.equal(dataFact({ tier: "T4", lots: { parcel: 0, of: 74 }, zoning: { kind: "assumed", n: 74, of: 74 } }), `${LOT_WORDS.none} ${ZONING_WORDS.assumed_most}`);
  assert.equal(dataFact({ tier: "T2", lots: { parcel: 6, of: 10 }, zoning: { kind: "assumed", n: 2, of: 10 } }), `${LOT_WORDS.most} ${ZONING_WORDS.assumed_some}`);
  assert.equal(dataFact({ tier: "T2", lots: { parcel: 6, of: 10 }, zoning: { kind: "assumed", n: 0, of: 10 } }), LOT_WORDS.most);
});

const BT: Backtests = { state: { all: "94.0%", wide: "74.9%", bust1: "64.4%", bust2: "48.9%" }, county: { all: "78.0%", bust1: "74.1%", small: "39.1%", year: "91.0%" } };
test("track record: the baseline's measured back-test hit rate, by level", () => {
  assert.equal(trackFact({ kind: "baseline", level: "state" }), "Back-tested against past permit history.");
  assert.equal(trackFact({ kind: "baseline", level: "state" }, { backtests: BT }), "Back-tested against past permit history: state ranges held the real count 94.0% of the time in back-tests whose ranges used only what was known at each start, and 74.9% across all back-tests, where some ranges used later outcomes; but only 64.4% over years one to five and 48.9% over years two to six when those years ran into a bust.");
  assert.equal(trackFact({ kind: "baseline", level: "county" }, { backtests: BT }), "Back-tested against past permit history: county ranges held the real count 78.0% of the time in back-tests whose ranges used only what was known at each start, 74.1% when the years ran into a bust, 39.1% for counties that permit fewer than twenty homes in five years, and 91.0% so far this year.");
  // a reform's line adds what the state ranges it rests on measured, and says its own range has no back-test
  assert.equal(trackFact({ kind: "none" }, { backtests: BT }), `${TRACK_WORDS.none} The range of added homes has no back-test of its own; the state current-law ranges it rests on held the real count 94.0% of the time in back-tests whose ranges used only what was known at each start (74.9% across all back-tests, where some ranges used later outcomes), but only 64.4% and 48.9% when the years ran into a bust.`);
});

test("track record: no past reform, and a lever's own check", () => {
  assert.equal(trackFact({ kind: "none" }), "Not yet tested against a past reform of this kind.");
  assert.equal(trackFact({ kind: "lever", confirmed: true }), TRACK_WORDS.lever_confirmed);
  assert.equal(trackFact({ kind: "lever", confirmed: false }), "Not yet tested against a past reform of this kind, and its rule has not passed a check on cases it was not fitted to.");
  assert.equal(trackFact({ kind: "retrocasts", cases: [], conclusive: 0, against: [], againstConclusive: false }), TRACK_WORDS.none);
});

test("track record: past reforms re-run, not yet conclusive, matched, or against the model", () => {
  const two = ["California ADU laws, 2017", "New Hampshire ADU law, 2017"];
  const t = (conclusive: number, against: string[] = [], againstConclusive = false, cases = two) => ({ kind: "retrocasts" as const, cases, conclusive, against, againstConclusive });
  assert.equal(trackFact(t(0)), "Checked against two past reforms (California ADU laws, 2017; New Hampshire ADU law, 2017); results not yet conclusive.");
  assert.equal(trackFact(t(0), { names: false }), "Checked against two past reforms; results not yet conclusive.");
  assert.equal(trackFact(t(0, [], false, ["X, 2019"])), "Checked against a past reform (X, 2019); result not yet conclusive.");
  assert.equal(trackFact(t(1, [], false, ["X, 2019"])), "Checked against a past reform (X, 2019) and matched its direction.");
  assert.equal(trackFact(t(1)), "Checked against two past reforms (California ADU laws, 2017; New Hampshire ADU law, 2017) and matched their direction, conclusively in one.");
  assert.equal(trackFact(t(2), { names: false }), "Checked against two past reforms and matched their direction.");
  const mm = ["Minneapolis 2040 plan, 2019", "Portland Residential Infill Project, 2020", "Austin HOME, 2023"];
  assert.equal(trackFact(t(0, [mm[1]!], false, mm)), "Checked against three past reforms (Minneapolis 2040 plan, 2019; Portland Residential Infill Project, 2020; Austin HOME, 2023); in one (Portland Residential Infill Project, 2020) the change seen went the other way from the model's, though not conclusively.");
  assert.equal(trackFact(t(0, [mm[1]!], true, mm), { names: false }), "Checked against three past reforms; in one the change seen went the other way from the model's.");
  assert.equal(countWord(3), "three");
  assert.throws(() => countWord(13), /no word/);
});

test("the three lines and the notes for areas and your own settings", () => {
  const b = baselineFacts({ p10: 120694, p90: 169533 }, BT);
  assert.deepEqual(b.lines.map((l) => l.label), [FACT_LABELS.range, FACT_LABELS.data, FACT_LABELS.track]);
  assert.equal(b.lines[0]!.text, "Between 120,694 and 169,533 in four of every five of the model's simulated futures.");
  assert.match(b.lines[2]!.text, /state ranges held the real count 94\.0%/);
  assert.equal(b.lines[1]!.text, BASELINE_DATA);
  const pa = bundle("pa");
  const hb = pa.choices.find((c) => c.id === "hb2186")!;
  assert.deepEqual(knownPlain(pa, hb, "typical", { state: false, kind: "official", range: [1, 2, 3] }), { facts: null, note: AREA_NOTE });
  assert.deepEqual(knownPlain(pa, hb, "typical", { state: true, kind: "exact", range: [1, 2, 3] }), { facts: null, note: YOURS_NOTE });
  assert.equal(knownPlain(pa, hb, "typical", { state: true, kind: "official", range: [10, 20, 30] }).facts!.lines[0]!.text, "Between 10 and 30 in four of every five of the model's simulated futures.");
  assert.equal(knownPlain(pa, null, "typical", { state: true, kind: "official", range: [10, 20, 30] }).facts!.lines[2]!.text, TRACK_WORDS.baseline);
  // a county's current-law range was back-tested as a county range; a district's was not
  assert.match(knownPlain(pa, null, "typical", { state: false, county: true, kind: "official", range: [10, 20, 30], backtests: BT }).facts!.lines[2]!.text, /county ranges held the real count 78\.0%/);
  assert.deepEqual(knownPlain(pa, null, "typical", { state: false, kind: "official", range: [10, 20, 30], backtests: BT }), { facts: null, note: AREA_NOTE });
});

// ---------------------------------------------------------------- the shipped bundles

test("Pennsylvania: the lines for the baseline, HB 2186, HB 2185 and the parking bill, from the stored grades", () => {
  const pa = bundle("pa");
  const by = (id: string) => knownFacts(pa, pa.choices.find((c) => c.id === id)!, "typical")!.lines.map((l) => l.text);
  const hb2186 = pa.choices.find((c) => c.id === "hb2186")!.conditions.typical!.five_year;
  assert.deepEqual(by("hb2186"), [rangeFact(hb2186), LOT_WORDS.few, "Checked against two past reforms (California ADU laws, 2017; New Hampshire ADU law, 2017); results not yet conclusive."]);
  assert.deepEqual(by("hb2185").slice(1), [`${LOT_WORDS.few} ${ZONING_WORDS.borrowed}`, "Checked against three past reforms (Minneapolis 2040 plan, 2019; Portland Residential Infill Project, 2020; Austin HOME, 2023); in one (Portland Residential Infill Project, 2020) the change seen went the other way from the model's, though not conclusively."]);
  assert.deepEqual(by("hb2155").slice(1), [TIER_WORDS.T3, TRACK_WORDS.none]);
  assert.deepEqual(by("fees").slice(1), [TIER_WORDS.T3, TRACK_WORDS.none]);
  // the specific "likely high" warnings stay where they were earned (missing middle), and nowhere else
  // D-480 (Paul, 2026-12-10): the display rules give missing middle, fees, parking and transit their label as the caution;
  // a bundle built before that still carries only the missing-middle caution (tests/app/result-labels.test.ts checks the rules)
  const caution = pa.display_rules.confidence.validation.mechanisms as Record<string, { headline_caution?: string }>;
  for (const c of pa.choices) {
    if (c.headline_caution && c.mechanism !== "missing_middle") assert.equal(c.headline_caution, caution[c.mechanism]?.headline_caution, c.id);
    if (c.mechanism === "missing_middle") assert.ok(c.headline_caution, c.id);
    if (!["missing_middle", "fees", "parking", "tod"].includes(c.mechanism)) assert.equal(c.headline_caution ?? null, null, c.id);
  }
});

test("every state and choice: three lines read back from the bundle's grades, in plain words", () => {
  let n = 0;
  const seen = new Set<string>();
  for (const st of STATES) {
    const a = bundle(st);
    for (const c of a.choices) {
      for (const e of ["typical", "expansion", "downturn"] as const) {
        const k = knownFacts(a, c, e);
        if (c.not_available || !c.conditions[e]) { assert.equal(k, null); continue; }
        assert.equal(k!.lines.length, 3);
        assert.equal(k!.lines[0]!.text, rangeFact(c.conditions[e]!.five_year), `${st} ${c.id} ${e}: the range line is the result's own 80% range`);
        for (const l of k!.lines) { plainText(`${st} ${c.id} ${e}`, l.text); seen.add(l.text.replace(/[\d,]+/g, "#")); }
        n++;
      }
      // the inputs are the stored grades' own: a lot count where the grade used one, a past-reform list where it did
      const d = dataFacts(a, c), t = trackFacts(a, c);
      assert.equal(d.lots !== null, a.display_rules.confidence.data.eligible_lot_mechanisms.includes(c.mechanism), `${st} ${c.id}`);
      if (c.confidence_inputs.validation.grade === "low" && t.kind === "retrocasts") assert.ok(t.against.length > 0, `${st} ${c.id}: graded low, so some case went against`);
      if (c.confidence_inputs.validation.grade === "medium" && t.kind === "retrocasts") assert.equal(t.against.length + t.conclusive, 0);
      for (const s of derivedSteps(a, c, "typical")) { noLabel(`${st} ${c.id} math`, s.label); noLabel(`${st} ${c.id} math`, s.value); }
      noLabel(`${st} ${c.id} zoning line`, zoningLine(c));
      noLabel(`${st} ${c.id} data reason`, plainReason(c.confidence_inputs.data.reason));
      assert.doesNotMatch(plainReason(c.confidence_inputs.data.reason), /\((?:high|medium|low)\)/, `${st} ${c.id}: no grade word`);
      const h = heroAnswer(a, c, "typical");
      if (h) { assert.equal(h.confidence, null, `${st} ${c.id}: no badge`); assert.deepEqual(h.known, knownFacts(a, c, "typical")); }
    }
  }
  assert.ok(n > 60, `results checked: ${n}`);
  assert.ok(seen.size >= 8, `distinct lines: ${seen.size}`);
});

test("the published wording (app/display_rules.json known_facts) is the wording the code uses", () => {
  const r = J(join(ROOT, "app", "display_rules.json")) as { confidence: { combine: string }; known_facts: { decision: string; plain: string; labels: unknown; range_chance: string; wording: unknown; area_note: string; yours_note: string } };
  assert.equal(r.known_facts.decision, "D-480");
  assert.equal(r.known_facts.plain, KNOWN_PLAIN);
  assert.deepEqual(r.known_facts.labels, FACT_LABELS);
  assert.equal(r.known_facts.range_chance, RANGE_CHANCE);
  assert.deepEqual(r.known_facts.wording, WORDING_RULES);
  assert.equal(r.known_facts.area_note, AREA_NOTE);
  assert.equal(r.known_facts.yours_note, YOURS_NOTE);
  assert.equal(r.confidence.combine, "not shown");
  for (const w of WORDING_RULES) { plainText(`wording ${w.line}`, w.text); plainText(`wording ${w.line} when`, w.when); }
  plainText("plain", KNOWN_PLAIN);
});

test("the state panels' thin-data and borrowed-zoning sentences are shown without the withdrawn words", () => {
  for (const st of ["in", "ks", "ok", "nh"]) {
    const p = J(join(PUB, st, "state_panel.json")) as StatePanelFile;
    noLabel(`${st} data mode`, panelPlain(p.data_mode.confidence));
    for (const r of p.data_panel) noLabel(`${st} ${r.id}`, panelPlain(r.how));
  }
  assert.equal(panelPlain("Low confidence for every lot-based scenario: lots, lot room and zoning are borrowed or assumed (labelled in the data panel)."), "Every lot-based scenario is built on statewide averages: lots, lot room and zoning are borrowed or assumed (labelled in the data panel).");
  assert.equal(panelPlain("Borrowed from same-state sibling places; low confidence."), "Borrowed from same-state sibling places; a rough figure.");
});

// ---------------------------------------------------------------- no withdrawn label anywhere on screen or in a brief

const walk = (d: string, ext: RegExp, out: string[] = []) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) walk(p, ext, out); else if (ext.test(f)) out.push(p); } return out; };
/** Source text with comments taken out (comments may name the withdrawn label to say it is gone). */
const code = (f: string) => readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\{\/\*[\s\S]*?\*\/\}/g, "").replace(/^\s*\/\/.*$/gm, "").replace(/\s\/\/ .*$/gm, "");

test("no on-screen text carries the withdrawn label: components, entries and the libraries they print from", () => {
  const files = [...walk(join(ROOT, "app", "src"), /\.tsx?$/), ...walk(join(ROOT, "app", "lib"), /\.ts$/)];
  assert.ok(files.length > 50);
  for (const f of files) {
    const src = code(f);
    for (const m of src.matchAll(/>([^<>{}]+)</g)) noLabel(`${f} JSX text`, m[1]);
    for (const m of src.matchAll(/"([^"\n]*)"|`([^`]*)`|'([^'\n]*)'/g)) {
      const t = m[1] ?? m[2] ?? m[3] ?? "";
      // the data-grade reason dataGrade() stores in the bundles at build time: never shown as stored, only through
      // plainReason(), which the bundle test above checks
      if (f.endsWith("app/lib/answers.ts") && t.startsWith("eligible-lot counts at high confidence in ")) continue;
      noLabel(`${f} string`, t);
    }
  }
  for (const f of walk(join(ROOT, "app"), /\.html$/).filter((f) => !f.includes("node_modules") && !f.includes("/dist/"))) noLabel(f, readFileSync(f, "utf8"));
});

test("no generated brief or output sample carries the withdrawn label", () => {
  const files = [...walk(join(ROOT, "docs", "generated"), /\.(?:html|md)$/), join(ROOT, "docs", "POLICY_SCENARIO_COMPARISON.md")];
  assert.ok(files.length > 50, `documents: ${files.length}`);
  for (const f of files) {
    const text = readFileSync(f, "utf8").replace(/<[^>]+>/g, " ");
    noLabel(f.slice(ROOT.length + 1), text);
  }
});

// ---------------------------------------------------------------- measured hit rates (judging panel, D-480)

const FIGS = parseDisplayFigures(J(join(PUB, "display_figures.json")));
const ptrGet = (doc: unknown, ptr: string) => ptr.split("/").slice(1).reduce((x: any, t) => x[t.replace(/~1/g, "/").replace(/~0/g, "~")], doc);

test("the measured hit rates come from committed, published validation results, as the figures file states them", () => {
  const bt = backtests(FIGS)!;
  assert.ok(bt, "the figures file carries every back-test figure");
  const want: Record<string, [string, string, string]> = {
    state_all_5y: ["validation/humming.json", "/criteria/0/rows/12/coverage_80", "94.0%"],
    county_all_5y: ["validation/humming.json", "/criteria/0/rows/0/coverage_80", "78.0%"],
    bust_state_y1_5: ["validation/accuracy/e188_result.json", "/humming_criteria/y1_5/freeze3/1_calibration/state/coverage_80", "64.4%"],
    bust_state_y2_6: ["validation/accuracy/e188_result.json", "/humming_criteria/y2_6/freeze3/1_calibration/state/coverage_80", "48.9%"],
    bust_county_y1_5: ["validation/accuracy/e188_result.json", "/humming_criteria/y1_5/freeze3/1_calibration/county/coverage_80", "74.1%"],
    county_small_y1_5: ["validation/accuracy/e188_result.json", "/by_size_band/y1_5/1/freeze3/coverage_80", "39.1%"],
    county_this_year: ["validation/accuracy/e189_result.json", "/county/arms/freeze3/coverage80", "91.0%"],
  };
  for (const [id, [path, ptr, text]] of Object.entries(want)) {
    const f = FIGS.figures[id]!;
    assert.equal(FIGS.sources[f.src]!.path, path, id);
    assert.equal(f.ptr, ptr, id);
    assert.equal(f.text, text, id);
    const v = ptrGet(J(join(ROOT, path)), ptr) as number;
    assert.equal(f.value, v, `${id}: the value the documents anchor on is the source's`);
    assert.equal(`${(100 * v).toFixed(1)}%`, text);
  }
  // the humming rows the pointers name are the gating five-year rows of each level
  const rows = (J(join(ROOT, "validation/humming.json")) as any).criteria[0].rows;
  assert.equal((J(join(ROOT, "validation/humming.json")) as any).criteria[0].id, 1);
  for (const [i, level] of [[0, "county"], [12, "state"]] as const) {
    assert.deepEqual([rows[i].level, rows[i].horizon, rows[i].breakdown, rows[i].gating], [level, "five-year total", "all", true]);
  }
  // every id backtests() reads is in the file, and the file is what the builder writes (the widened figures left out)
  for (const lv of Object.values(BACKTEST_IDS)) for (const id of Object.values(lv)) assert.ok(FIGS.figures[id], id);
  const built = buildDisplayFigures();
  for (const [id, f] of Object.entries(FIGS.figures)) assert.deepEqual(f, built.figures[id], id);
  assert.equal(backtests({ ...FIGS, figures: { ...FIGS.figures, widened_state_y1_5: FIGS.figures.bust_state_y1_5! } }), null, "not shown beside widened ranges");
});

test("no wording promises that real outcomes fall in the range four times in five", () => {
  const PROMISE = /one (?:outcome|chance) in five (?:it )?falls? outside|\b4 in 5 chance\b|about one in five falls outside/i;
  const files = [...walk(join(ROOT, "app", "src"), /\.tsx?$/), ...walk(join(ROOT, "app", "lib"), /\.ts$/)];
  for (const f of files) {
    const src = code(f).replace(OLD_RANGE_LIMIT, "");
    assert.doesNotMatch(src, PROMISE, f.slice(ROOT.length + 1));
  }
  for (const f of [...walk(join(ROOT, "docs", "generated", "outputs"), /\.(?:html|md)$/)]) assert.doesNotMatch(readFileSync(f, "utf8").replace(/<[^>]+>/g, " "), PROMISE, f.slice(ROOT.length + 1));
  assert.equal(plainLimit(OLD_RANGE_LIMIT), RANGE_LIMIT);
  assert.equal(plainLimit("Other limit."), "Other limit.");
  plainText("range limit", RANGE_LIMIT);
  assert.doesNotMatch(RANGE_LIMIT, /\d/, "quoted plainly in the documents");
});

test("the generated documents give each range the hit rate measured for its level, anchored on the figures file", () => {
  const memo = readFileSync(join(ROOT, "docs/generated/outputs/pa-hb2186-state/memo.html"), "utf8");
  for (const id of ["state_all_5y", "bust_state_y1_5", "bust_state_y2_6"]) assert.ok(memo.includes(`data-src="figs" data-path="/figures/${id}/value"`), id);
  const geo = { kind: "county", id: "42003" } as const;
  const c = makeCtx(bundles(geo), { geo, policy: "current", economy: "typical", user: {} });
  const d = generate(c, "memo");
  assert.deepEqual(checkDoc(d, c.r, { yours: false }), [], "every figure is anchored and matches its source");
  const county = docHtml(d, CSS);
  for (const id of Object.values(BACKTEST_IDS.county)) assert.ok(county.includes(`data-path="/figures/${id}/value"`), id);
  assert.match(county.replace(/<[^>]+>/g, ""), /county ranges held the real count 78\.0% of the time/);
  assert.match(memo, /glassbox-sources" content="[^"]*display_figures\.json/);
});

test("the fee response is read from the published run, never typed: one figure everywhere", () => {
  const run = J(join(ROOT, "docs/generated/runs/pa.json")) as any;
  const r = run.scenarios[4];
  assert.equal(r.scenario, "fee_benchmark");
  const q = r.implied_output_response_per_1pct_cost_cut;
  const [m, lo, hi] = FEE_RESPONSE_IDS.map((id) => FIGS.figures[id]!);
  assert.deepEqual([m!.value, lo!.value, hi!.value], [q.p50, q.p10, q.p90]);
  assert.deepEqual([m!.text, lo!.text, hi!.text], [q.p50, q.p10, q.p90].map((v: number) => v.toFixed(2)));
  const fee = LEVER_GROUPS.find((d) => d.id === "fee_amount")!;
  assert.ok(fee.evidence.includes("{fee_response}"), "the lever's text holds no typed figure");
  assert.equal(leverEvidence(fee, FIGS), fee.evidence.replace("{fee_response}", `median ${q.p50.toFixed(2)}% more homes per 1% cut, range ${q.p10.toFixed(2)} to ${q.p90.toFixed(2)}, in the published run`));
  assert.doesNotMatch(leverEvidence(fee, null), /\{|\d\.\d\d,/);
  const src = readFileSync(join(ROOT, "app/lib/levers.ts"), "utf8");
  assert.doesNotMatch(src, /about 1\.6\b/, "the hard-coded response is gone");
  plainText("fee evidence", leverEvidence(fee, FIGS));
});
