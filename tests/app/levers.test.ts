// Levers and results (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 7 and 8; Phase F, D-350): modeled levers move the results;
// a change is "your assumptions" with one way back to official; unmodeled levers and the options are marked; every panel
// keeps its sources behind a toggle (hidden, not removed); on-screen words carry no internal codes.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { readLeversSync } from "../../app/scripts/levers-read.ts";
import {
  LEVER_GROUPS, NO_STORED_RUN, POLICY_LEVERS, commandFor, interpolate, ledger, leversQuery, overlayWorkspace, parseLevers, resolveLevers, resultLabel,
  type LeversFile, type Q,
} from "../../app/lib/levers.ts";
import { accuracyFor, MECHANISM, type AccuracyFile } from "../../app/lib/accuracy.ts";
import { caveats } from "../../app/lib/results.ts";
import { hasCode, plainCodes } from "../../app/lib/plain.ts";
import { E191_NOTE } from "../../app/lib/scope.ts";
import { forecastFor, triple, type WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const read = (p: string) => JSON.parse(readFileSync(join(PUB, p), "utf8"));
const lv = readLeversSync(join(PUB, "pa/levers.json"));
const ws = read("pa/workspace.json") as WorkspaceFile;
const acc = read("accuracy.json") as AccuracyFile;
const pa = parseAnswers(read("pa/answers.json"));
const STATE = { kind: "state" as const, id: null };

test("modeled levers move the results: state, counties and districts, through the same reader every panel uses", () => {
  const cases: [string, Parameters<typeof resolveLevers>[2]][] = [
    ["hb2185", { reach_population: "statewide", homes_per_lot: 2 }], ["hb2185", { reach_population: "statewide", mm_parking: "required" }], ["middle", { homes_per_lot: 3 }],
    ["fees", { fee_cut: 1 }], ["tod", { tod_radius: 0.25 }], ["hb2186", { adu_min_size: 1000 }], ["hb2186", { adu_reach: "excluded" }],
    ["hb2186", { adu_types: "detached" }],
  ];
  for (const [p, s] of cases) {
    const r = resolveLevers(lv, p as "hb2185", s);
    assert.equal(r.kind, "exact", `${p} ${JSON.stringify(s)}`);
    const off = triple(forecastFor(ws, STATE, p as "hb2185", "typical")!.addedFive);
    const w2 = overlayWorkspace(ws, lv, p as "hb2185", r);
    const mine = triple(forecastFor(w2, STATE, p as "hb2185", "typical")!.addedFive);
    assert.ok(off && mine && JSON.stringify(off) !== JSON.stringify(mine), `${p} ${JSON.stringify(s)}: the state figure moves`);
    const c0 = triple(forecastFor(ws, { kind: "county", id: "42003" }, p as "hb2185", "typical")!.addedFive);
    const c1 = triple(forecastFor(w2, { kind: "county", id: "42003" }, p as "hb2185", "typical")!.addedFive);
    assert.ok(c1 && JSON.stringify(c0) !== JSON.stringify(c1), `${p}: the county figure moves`);
    assert.ok(triple(forecastFor(w2, { kind: "house", id: "101" }, p as "hb2185", "typical")!.addedFive), `${p}: the district has a figure`);
  }
  // the 14-day deadline is a separate line, never added to the headline: off for SB 1346 drops the line only
  const off = resolveLevers(lv, "sb1346", { adu_clock: "off" });
  assert.equal(off.kind, "exact");
  if (off.kind === "exact") assert.equal(off.block.approval_clock, undefined);
  assert.ok(lv.blocks.official_sb1346!.adu_all_types!.approval_clock);
  // fewer homes per lot, a smaller fee cut, a bigger minimum ADU: fewer added homes (direction only)
  const med = (p: string, s: object) => { const r = resolveLevers(lv, p as "fees", s); return r.kind === "exact" ? (r.block.state.added_five_year.typical!.q as Q)[1] : NaN; };
  assert.ok(med("middle", { homes_per_lot: 2 }) < med("middle", { homes_per_lot: 5 }));
  assert.ok(med("fees", { fee_cut: 0.25 }) < med("fees", { fee_cut: 0.75 }));
  assert.ok(med("hb2186", { adu_min_size: 1000 }) < med("hb2186", { adu_min_size: 400 }));
});

test("between stored runs: a labelled straight-line estimate with its measured error; exact at stored settings", () => {
  const r = resolveLevers(lv, "fees", { fee_cut: 0.45 });
  assert.equal(r.kind, "approximate");
  if (r.kind !== "approximate") return;
  assert.deepEqual(r.estimate.between, ["fee_cut_25", "official_current"]);
  const a = lv.blocks.fee_cut_25!.fee_benchmark!.state.added_five_year.typical!.q as Q;
  const b = lv.blocks.official_current!.fee_benchmark!.state.added_five_year.typical!.q as Q;
  assert.ok(r.estimate.state[1] > a[1] && r.estimate.state[1] < b[1]);
  assert.ok(r.error && r.error.checks.length >= 2, "the error measured on held-out runs travels with the estimate");
  assert.match(resultLabel(r), /approximate/);
  const w2 = overlayWorkspace(ws, lv, "fees", r);
  assert.match(forecastFor(w2, STATE, "fees", "typical")!.addedFive!.ptr, /^estimate: straight line between stored runs/);
  // at a grid value the estimate is the stored run itself
  const g = interpolate(lv, "fee_cut", 0.75, "fee_benchmark");
  assert.deepEqual(g!.state, lv.blocks.fee_cut_75!.fee_benchmark!.state.added_five_year.typical!.q);
  // held-out settings are full runs, shown exact
  assert.equal(resolveLevers(lv, "fees", { fee_cut: 0.4 }).kind, "exact");
  // the error block is what the builder computes from the cites
  return import("../../app/scripts/build-levers.ts").then(({ emulatorError }) => assert.deepEqual(emulatorError(lv), lv.emulator));
});

test("your assumptions: marked, kept in the address, listed in the ledger, and one reset back to official", () => {
  const s = { homes_per_lot: 3 };
  const r = resolveLevers(lv, "hb2185", s);
  assert.match(resultLabel(r), /^Your assumptions/);
  assert.match(resultLabel(resolveLevers(lv, "hb2185", {})), /^Official/);
  assert.deepEqual(ledger("hb2185", s), [{ lever: "homes_per_lot", label: "Homes allowed per lot", from: "4 homes", to: "3 homes" }]);
  const q = leversQuery("hb2185", s);
  assert.equal(q, "lv=homes_per_lot:3");
  assert.deepEqual(parseLevers(`?policy=hb2185&${q}`), s);
  assert.equal(leversQuery("hb2185", { homes_per_lot: 4 }), "", "the official value is not a change");
  assert.equal(resolveLevers(lv, "hb2185", {}).kind, "official");
  assert.equal(overlayWorkspace(ws, lv, "hb2185", resolveLevers(lv, "hb2185", {})), ws, "reset: the published extract itself");
  assert.equal(resolveLevers(lv, "hb2186", { adu_clock: "on" }).kind, "none", "a combination the model refuses says so");
  // the screen marks every panel and has the reset (Workspace.tsx)
  const ui = readFileSync(join(ROOT, "app/src/components/workspace/Workspace.tsx"), "utf8");
  for (const panel of ["ws-answer", "ws-five", "ws-policy", "ws-res", "ws-map-title", "ws-timeline"]) assert.match(ui, new RegExp(panel));
  assert.ok((ui.match(/\{badge\}/g) ?? []).length >= 2, "the official or your-assumptions badge sits on the answer and five-year panels");
  assert.ok((ui.match(/\{yours && badge\}/g) ?? []).length >= 2, "and on the timeline and results when your assumptions are on");
  assert.match(ui, /data-reset="scope"/);
  assert.match(ui, /setPolicy = \(p: PolicyId\) => \{ setUser\(\{\}\)/, "changing the policy goes back to its official settings");
  assert.match(ui, /yoursTag/);
});

test("every lever in the spec is listed; unmodeled ones are marked coming later with a reason; options are not yet available", () => {
  const spec = ["ADUs per lot", "Smallest ADU", "Owner must live", "Homes allowed per lot", "Maximum stories", "Minimum lot size", "Setbacks",
    "Single-stair", "Parking per home", "fee cut", "Fees per home", "Approval deadline", "Philadelphia and Pittsburgh", "population", "transit stop",
    "frequency", "opt-out", "relief path", "design standards"];
  for (const s of spec) assert.ok(LEVER_GROUPS.some((d) => d.label.toLowerCase().includes(s.toLowerCase())), s);
  for (const d of LEVER_GROUPS) {
    assert.ok(d.evidence && d.source && d.plain, d.id);
    if (d.status === "live") {
      assert.ok(d.control, `${d.id}: a live lever has a control`);
      assert.ok(Object.values(POLICY_LEVERS).some((p) => p!.levers.includes(d.control!.lever)), `${d.id}: some policy uses it`);
    } else {
      assert.equal(d.control, undefined, `${d.id}: no control for a lever the model does not move`);
      assert.ok(d.why && typeof d.modelChange === "boolean", `${d.id}: says why and whether it needs a model change`);
    }
  }
  // coordinator ruling after D-396: every lever is live and the panel says so; the four options are candidate levers in
  // docs/CANDIDATE-LEVERS.md, not on screen
  assert.ok(LEVER_GROUPS.every((d) => d.status === "live"));
  const ui = readFileSync(join(ROOT, "app/src/components/workspace/LeverPanel.tsx"), "utf8");
  assert.match(ui, /All \$\{LEVER_GROUPS\.length\} levers live/);
  assert.doesNotMatch(ui, /not yet available|OPTIONS/);
  const doc = readFileSync(join(ROOT, "docs/CANDIDATE-LEVERS.md"), "utf8");
  for (const x of ["ADU grants", "Tax abatements", "residential code", "Pre-approved plans"]) assert.match(doc, new RegExp(x, "i"));
});

test("sources: every panel keeps its sources behind a toggle, hidden not removed; figures carry their source on hover", () => {
  const src = readFileSync(join(ROOT, "app/src/components/workspace/Sources.tsx"), "utf8");
  assert.match(src, /hidden=\{!open\}/, "the source lines are always in the page, only hidden");
  assert.match(src, /GlobalSourcesToggle/);
  const ui = readFileSync(join(ROOT, "app/src/components/workspace/Workspace.tsx"), "utf8");
  for (const panel of ["answer", "timeline", "five", "policy", "map", "funnel", "outputs"]) assert.match(ui, new RegExp(`<PanelSources panel="${panel}"`), panel);
  assert.match(ui, /<GlobalSourcesToggle \/>/);
  assert.doesNotMatch(ui, /scopedSrc|ws-src ws-scope-src/, "no source path printed in plain view");
  // D-433: the hover title names each code's record (namedCodes); the exact source string stays in data-src
  assert.match(ui, /title=\{namedCodes\(`\$\{what\}: \$\{citeSource\(wsE, c\)\}`\)\} data-src=\{citeSource\(wsE, c\)\}/, "each five-year figure carries its exact source");
  for (const f of ["Results.tsx", "LeverPanel.tsx", "Funnel.tsx", "ScopePanel.tsx"]) assert.match(readFileSync(join(ROOT, "app/src/components/workspace", f), "utf8"), /<PanelSources/, f);
});

test("plain words on screen: bundle sentences shown in the workspace carry no internal codes once put in plain words", () => {
  const texts: string[] = [E191_NOTE];
  for (const c of pa.choices) {
    texts.push(...caveats(c, "typical"), ...caveats(c, "downturn"), c.description);
    texts.push(...c.math.steps.flatMap((s) => [s.label, s.value]), ...c.assumptions.map((a) => a.label), ...(c.sensitivity_basis ? [c.sensitivity_basis] : []));
  }
  for (const it of acc.items) for (const v of Object.values(it.value)) if (typeof v === "string") texts.push(v);
  for (const t of texts) { const p = plainCodes(t); assert.equal(hasCode(p), false, `${t} -> ${p}`); assert.doesNotMatch(p, /[\u2013\u2014]/); }
  assert.equal(plainCodes("Sensitivity (D-287): blind tests"), "Sensitivity: blind tests");
  assert.equal(plainCodes("80% range 4,619 to 14,241"), "80% range 4,619 to 14,241", "figures are left alone");
});

test("accuracy: rows for the policy's kind of reform and, always, the two failed blind tests; extract equals a rebuild", async () => {
  const { buildAccuracy } = await import("../../app/scripts/build-accuracy.ts");
  assert.deepEqual(buildAccuracy(), acc);
  const adu = accuracyFor(acc, MECHANISM.adu_all_types!);
  assert.ok(adu.rows.some((r) => r.id === "ca_adu_2017") && adu.rows.some((r) => r.kind === "held-out reform"));
  assert.equal(adu.blind.length, 2);
  assert.ok(adu.blind.every((b) => b.verdict === "failed"));
  const mm = accuracyFor(acc, "missing_middle");
  assert.ok(mm.rows.some((r) => r.id === "portland_rip_2020" && r.inside === false), "a miss is shown, not dropped");
  assert.match(accuracyFor(acc, "tod").none ?? "", /No past/);
});

test("accuracy record (D-362): tuning cases apart from confirmatory ones, every check with its scored years, the post-freeze tests present", () => {
  const all = accuracyFor(acc, "missing_middle");
  const tuning = all.record.filter((r) => r.role === "tuning");
  assert.deepEqual(tuning.map((r) => r.id).sort(), ["austin_home_2023", "ca_adu_2017", "houston_lot_size_2013", "mpls_2040_2019", "nh_adu_2017", "portland_rip_2020"]);
  assert.ok(tuning.every((r) => !r.confirmatory), "a tuning case is never counted as a test");
  // D-428/D-429: Spokane is a tuning case in the record, shown as scored once: listed with the scored tests, never as a blind or confirmatory one
  const spokane = all.record.find((r) => r.id === "spokane_boca_2022");
  assert.equal(spokane?.role, "scored_once");
  assert.equal(spokane?.confirmatory, false);
  assert.deepEqual(all.tests.map((r) => r.id), ["E-188", "E-189", "E-191", "spokane_boca_2022"]);
  assert.ok(all.record.every((r) => r.window.length > 0), "every check states the years it scored");
  assert.ok(all.rows.every((r) => r.role && r.window), "every panel row carries its role and window");
  assert.equal(all.record.find((r) => r.id === "grand_rapids_housing_now_2018")?.inside, true, "Grand Rapids fell inside its 80% range");
  assert.match(all.record.find((r) => r.id === "E-189")?.benchmark ?? "", /no simple-benchmark arm/);
});

// D-396 (lane L items 2 and 3): the F5 grid's run files are recorded byte for byte (validation/d387/grid_record.json,
// tools/f5_grid_record.ts). The record always lists the whole current grid at one model code hash; when outputs/levers
// holds the grid, every run file equals its record and the lever file builds from them with every guard but the
// published-hash ones (the F5 lever file replaces levers.json at the freeze-5 regeneration, when those guards apply).
const { ALL_RUNS, CHECK_RUNS } = await import("../../app/scripts/lever-grid.ts");
const { RECORD, check, modelHash } = await import("../../tools/f5_grid_record.ts");
const record = JSON.parse(readFileSync(RECORD, "utf8")) as { model_code_sha256: string; runs: { id: string; model_code_sha256: string; sha256: string }[] };
// the F5 grid is in outputs/levers with the published lever runs since the freeze-5 regeneration (D-405)
const F5_RUNS = join(ROOT, "outputs");
const fullGrid = ALL_RUNS.every((r) => existsSync(join(F5_RUNS, "levers", r.id, "run_42.json")));
// D-405: between a model change and the grid made again at that code (freeze-5 step 2) the record is of the earlier code,
// so the run list is compared only when the record is of this checkout's model code
const recordCurrent = record.model_code_sha256 === modelHash();
test("the F5 grid record lists every run of the current grid at one model code hash", { skip: recordCurrent ? false : "the grid record is of an earlier model code; the grid is made again at this code (tools/f5_grid_record.ts --record)" }, () => {
  assert.deepEqual(record.runs.map((r) => r.id).sort(), [...ALL_RUNS, ...CHECK_RUNS].map((r) => r.id).sort());
  assert.ok(record.runs.every((r) => r.model_code_sha256 === record.model_code_sha256 && /^[0-9a-f]{64}$/.test(r.sha256)));
});
test("stored grid: every run file equals its record and the F5 lever file builds from them (when outputs/levers holds the whole grid)", { skip: fullGrid ? false : "the current lever grid (F5 runs included) is not all in outputs/levers (tools/f5_grid_record.ts --rebuild)" }, async () => {
  assert.deepEqual(check(F5_RUNS, record as never).filter((x) => ALL_RUNS.some((r) => x.startsWith(`${r.id}:`))), []);
  const { buildLevers } = await import("../../app/scripts/build-levers.ts");
  const f = buildLevers(F5_RUNS, { checkPublished: false });
  assert.equal(Object.keys(f.runs).length, ALL_RUNS.length);
});

// demofix (rehearsal): two changed levers whose combination has no stored run and no straight line (owner on site plus
// towns of 10,000 or more on HB 2186) must never show the official figure under a "your assumptions" label. Every panel
// reads no figure, with the reason in its place, and the policy panel offers the command that makes one.
test("an untested combination with no stored run shows no figure anywhere, the reason in its place", () => {
  const user = { owner_occupancy: "may_require", reach_population: "10000" } as Parameters<typeof resolveLevers>[2];
  const r = resolveLevers(lv, "hb2186", user);
  assert.equal(r.kind, "none");
  if (r.kind !== "none") return;
  assert.equal(r.reason, NO_STORED_RUN);
  const w2 = overlayWorkspace(ws, lv, "hb2186", r);
  for (const geo of [STATE, { kind: "county" as const, id: "42017" }, { kind: "house" as const, id: "029" }, { kind: "senate" as const, id: "010" }]) {
    for (const e of ["typical", "downturn", "expansion"] as const) {
      const f = forecastFor(w2, geo, "hb2186", e)!;
      assert.equal(triple(f.addedFive), null, `${geo.kind} ${e}: no added-homes figure`);
      assert.equal(triple(f.withPolicyFive), null, `${geo.kind} ${e}: no with-policy figure`);
      // D-550 follow-up: without its own closing full stop (the sentences quoting it add one)
      assert.equal(f.notAvailable, NO_STORED_RUN.replace(/\.$/, ""), `${geo.kind} ${e}: the reason stands in place of the figure`);
    }
  }
  // the official figure is untouched in the published extract, and current law still reads
  assert.ok(triple(forecastFor(ws, STATE, "hb2186", "typical")!.addedFive));
  assert.ok(triple(forecastFor(w2, STATE, "hb2186", "typical")!.currentFive));
  // the same holds for a combination the model refuses (a reason of its own)
  const refused = resolveLevers(lv, "hb2186", { adu_clock: "on" });
  assert.equal(refused.kind, "none");
  assert.equal(triple(forecastFor(overlayWorkspace(ws, lv, "hb2186", refused), STATE, "hb2186", "typical")!.addedFive), null);
  // the reproduce command for the combination is offered in the policy panel
  const cmd = commandFor("hb2186", user);
  assert.ok(cmd && /--owner-occupancy may-require/.test(cmd) && /--reach-population 10000/.test(cmd), String(cmd));
  const panel = readFileSync(join(ROOT, "app/src/components/workspace/LeverPanel.tsx"), "utf8");
  assert.match(panel, /resolved\.kind === "none" && resolved\.reason === NO_STORED_RUN && cmd/);
});
