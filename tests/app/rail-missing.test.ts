// Paul's ruling (2026-11-30, item 2): while the rail stop layer is withdrawn, a transit-oriented figure that is zero in
// every draw is not shown anywhere: the state, county or district reads "Not available yet: rail stop data missing",
// with no number, no range and no 0, on screen, in printed documents and in any total. The committed bundles still carry
// rail stops, so these tests take them and remove the transit figures the way a rail-missing run publishes them
// (cli/run.ts todPublish), then check every reader.
import assert from "node:assert/strict";
import { test } from "node:test";
import { RAIL_NOT_AVAILABLE, railNoFigure } from "../../cli/withdrawn-inputs.ts";
import { answerSentence, parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { fiscalView, type FiscalBundle } from "../../app/lib/fiscal.ts";
import { funnelView } from "../../app/lib/funnel.ts";
import { overlayWorkspace, type LeverBlock, type LeversFile } from "../../app/lib/levers.ts";
import { blockReason, fromBlock } from "../../app/lib/ownScenario.ts";
import { answerLine, storyLines } from "../../app/lib/results.ts";
import { paAreaRows } from "../../app/lib/scope.ts";
import { forecastFor, type WorkspaceFile } from "../../app/lib/workspace.ts";
import { docHtml, figuresOf } from "../../app/lib/outputs/doc.ts";
import { DOC_KINDS, generate, makeCtx } from "../../app/lib/outputs/generate.ts";
import { bundles, CSS } from "../../app/scripts/build-outputs.ts";

const NA = RAIL_NOT_AVAILABLE;
const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
/** A zero shown as a figure: "0 homes", "0 (", "range 0", a lone 0 in a sentence. */
const ZERO = /(^|[^\d.,])0( homes|\s*\(|\s+to\s)|range 0\b|median 0\b/;

test("the rule: no figure only when rail stops are missing and every value is zero", () => {
  assert.equal(NA, "Not available yet: rail stop data missing");
  assert.equal(railNoFigure(true, { p10: 0, p50: 0, p90: 0 }), true);
  assert.equal(railNoFigure(true, [0, 0, 0, 0]), true);
  assert.equal(railNoFigure(true, { p10: 0, p50: 0, p90: 3 }), false, "a figure above zero in some draw is shown");
  assert.equal(railNoFigure(false, { p10: 0, p50: 0, p90: 0 }), false, "with rail stops present a zero is a real zero");
  assert.equal(railNoFigure(true, null), false);
  assert.doesNotMatch(NA, /[–—]|\b[DER]-\d/, "plain words: no dashes, no codes");
});

/** The PA answer bundle with the transit choice published as a rail-missing run publishes it. */
function answersNa(a: AnswersFile): AnswersFile {
  const out = clone(a);
  const c = out.choices.find((x) => x.scenario === "tod_benchmark")!;
  Object.assign(c, { not_available: NA, conditions: {}, by_year: [], top_counties: [], assumptions: [], sensitivity_measure: null, decisive: null, literature: null,
    math: { equation: c.math.equation, steps: [{ label: "Result", value: NA, source: "run JSON scenarios[tod_benchmark].not_available" }], notes: [] } });
  return out;
}

test("answer bundle: the transit choice reads the reason, with no figure and no 0", () => {
  const base = bundles({ kind: "state", id: null }).ans;
  const a = parseAnswers(answersNa(base));
  const c = a.choices.find((x) => x.scenario === "tod_benchmark")!;
  const s = answerSentence(a, c, "typical")!;
  assert.ok(s.endsWith(`${NA}.`), s);
  assert.doesNotMatch(s, /\d/, "no number at all in the sentence");
  // a choice cannot both be unavailable and carry a result
  const bad = answersNa(base);
  bad.choices.find((x) => x.scenario === "tod_benchmark")!.conditions = base.choices.find((x) => x.scenario === "tod_benchmark")!.conditions;
  assert.throws(() => parseAnswers(bad), /not available but carries a result/);
});

/** The PA workspace extract with the transit policy published as a rail-missing run publishes it. */
function workspaceNa(w: WorkspaceFile): WorkspaceFile {
  const out = clone(w);
  const none = { added_five_year: { typical: null, expansion: null, downturn: null }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null, not_available: NA };
  out.state.policy.tod = { added_by_year: {}, with_policy_by_year: {}, added_five_year: {}, with_policy_five_year: {}, not_available: NA };
  for (const c of Object.values(out.counties)) c.policy.tod = clone(none);
  for (const ch of ["house", "senate"] as const) for (const d of Object.values(out.districts[ch])) d.policy.tod = { ...clone(none), reached: false };
  return out;
}

test("workspace: state, county and district read the reason; area rows carry no value and are never 0", () => {
  const w = workspaceNa(bundles({ kind: "state", id: null }).ws);
  const county = Object.keys(w.counties)[0]!, house = Object.keys(w.districts.house)[0]!;
  for (const geo of [{ kind: "state", id: null }, { kind: "county", id: county }, { kind: "house", id: house }] as const) {
    const f = forecastFor(w, geo, "tod", "typical")!;
    assert.equal(f.notAvailable, NA, geo.kind);
    assert.equal(f.addedFive, null, geo.kind);
    assert.equal(f.reached, null, `${geo.kind}: never "not reached, 0 homes"`);
    const line = answerLine({ policy: "Transit-oriented density", q: null, current: null, area: "here", period: "2027 to 2031", kind: "official", economy: "typical", notAvailable: f.notAvailable });
    assert.ok(line.endsWith(`${NA}.`), line);
    assert.doesNotMatch(line, ZERO);
  }
  assert.deepEqual(storyLines({ policy: "Transit-oriented density", lotsText: null, built: null, area: "here", kind: "official", notAvailable: NA }), [`Transit-oriented density in here: ${NA}.`]);
  for (const level of ["county", "house", "senate"] as const) for (const measure of ["added", "share"] as const) {
    const rows = paAreaRows(w, {}, level, "tod", "typical", measure);
    assert.ok(rows.length > 0);
    for (const r of rows) {
      assert.equal(r.q, null, `${level} ${r.id}`);
      assert.equal(r.value, null, `${level} ${r.id}: no value, so no shading, ranking or sum`);
      assert.equal(r.note, NA, `${level} ${r.id}`);
    }
  }
});

test("printed outputs: every document says why, prints no transit figure and no 0 for it", () => {
  for (const geo of [{ kind: "state", id: null }, { kind: "county", id: "42003" }, { kind: "house", id: "012" }] as const) {
    const b = bundles(geo);
    const fiscal = clone(b.fiscal) as FiscalBundle;
    delete fiscal.scenarios.tod_benchmark;
    fiscal.scenarios_not_available = { tod_benchmark: NA };
    const f5 = b.f5 ? clone(b.f5) : undefined;
    const todF = (f5?.fa.bills as Record<string, { settings: Record<string, { not_available?: string }> }> | undefined)?.tod;
    if (todF?.settings.official) todF.settings.official.not_available = NA;
    const c = makeCtx({ ...b, ans: answersNa(b.ans), ws: workspaceNa(b.ws), fiscal, ...(f5 ? { f5 } : {}) }, { geo, policy: "tod", economy: "typical", user: {} });
    for (const kind of DOC_KINDS.map((d) => d.id).filter((k) => k !== "bill")) {
      const d = generate(c, kind);
      const text = docHtml(d, CSS).replace(/<style>[\s\S]*?<\/style>/, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");
      assert.match(text, /Not available yet: rail stop data missing/, `${kind} ${geo.kind}`);
      for (const n of figuresOf(d)) assert.doesNotMatch(n.ptr, /\/policy\/tod\//, `${kind} ${geo.kind}: no transit figure (${n.ptr})`);
      assert.doesNotMatch(text, /Added homes under[^.]*?:\s*0\b/, `${kind} ${geo.kind}`);
    }
  }
});

test("fiscal panel: the reason, not a budget built on 0 homes", () => {
  const fiscal = clone(bundles({ kind: "state", id: null }).fiscal) as FiscalBundle;
  delete fiscal.scenarios.tod_benchmark;
  fiscal.scenarios_not_available = { tod_benchmark: NA };
  const v = fiscalView(fiscal, "tod", { kind: "state", id: null }, "Pennsylvania");
  assert.deepEqual(v, { ok: false, why: NA });
});

test("funnel: an area with no station area while rail stops are missing gives the reason, no stage figures", () => {
  const b = bundles({ kind: "county", id: "42003" });
  if (!b.f5) return; // the funnel bundles are not in this build
  const fa = clone(b.f5.fa);
  const todF = (fa.bills as Record<string, { settings: Record<string, { not_available?: string }> }>).tod;
  if (!todF?.settings.official) return;
  todF.settings.official.not_available = NA;
  const v = funnelView({ index: b.f5.fi, area: fa, pIndex: b.f5.pi, pArea: b.f5.pa, policy: "tod", settingKey: "official", paths: { funnel: "f", pencils: "p" } });
  assert.deepEqual(v, { ok: false, message: `${NA}.` });
});

test("your settings: a stored lever run with no figure carries the reason into every area, never 0", () => {
  const w = bundles({ kind: "state", id: null }).ws;
  const county = Object.keys(w.counties)[0]!, house = Object.keys(w.districts.house)[0]!;
  const block: LeverBlock = { state: { added_by_year: {}, with_policy_by_year: {}, added_five_year: {}, with_policy_five_year: {} },
    counties: { [county]: null }, districts: { house: { [house]: { reached: false, added: null } }, senate: {} }, not_available: NA };
  const lv = { runs: { tod_r25: { path: "x", run_id: "r", sha256: "s", command: "c" } } } as unknown as LeversFile;
  const o = overlayWorkspace(w, lv, "tod", { kind: "exact", run: "tod_r25", scenario: "tod_benchmark", block });
  for (const geo of [{ kind: "state", id: null }, { kind: "county", id: county }, { kind: "house", id: house }] as const) {
    assert.equal(forecastFor(o, geo, "tod", "typical")!.notAvailable, NA, geo.kind);
    assert.equal(fromBlock(block, geo, "here"), null, geo.kind);
    assert.equal(blockReason(block, geo), NA, geo.kind);
  }
  // a bus-only state: the state has a figure, one county has none (area_not_available)
  const partial: LeverBlock = { state: { added_by_year: {}, with_policy_by_year: {}, added_five_year: { typical: { run: "tod_r25", ptr: "/x", q: [5, 9, 14] } }, with_policy_five_year: {} },
    counties: { [county]: null }, districts: { house: {}, senate: {} }, area_not_available: NA };
  const p = overlayWorkspace(w, lv, "tod", { kind: "exact", run: "tod_r25", scenario: "tod_benchmark", block: partial });
  assert.equal(forecastFor(p, { kind: "state", id: null }, "tod", "typical")!.notAvailable, null);
  assert.equal(forecastFor(p, { kind: "county", id: county }, "tod", "typical")!.notAvailable, NA);
  assert.equal(fromBlock(partial, { kind: "county", id: county }, "here"), null, "no fallback to the state figure for a county with no figure");
});
