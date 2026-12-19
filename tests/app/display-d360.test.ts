// D-360: the display text beside answers, ranges, reach and state data panels. The answer sentence names its 80% range
// and the share outside it; uncertain reach is never shown as a settled 0; the caveats the workspace adds sit beside the
// stored ones without changing what the generated documents read; the state data panels say what is assumed; the data
// grade drops where zoning is assumed; every new sentence keeps the copy rules.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { readLeversSync } from "../../app/scripts/levers-read.ts";
import { dataGrade, parseAnswers, type DisplayRules } from "../../app/lib/answers.ts";
import {
  APPROVAL_NOTE, LENS_READS, MEDIANS_NOTE, MIDDLE_SHORT, MIDDLE_WHY_NOTE, OUTSIDE_RANGE, REACH_SHORT, TEARDOWN_NOTE, TOD_NOTE, TOD_SHORT, UNIFORM_NOTE,
  answerLine, caveatSet, workspaceCaveats,
} from "../../app/lib/results.ts";
import { REACH_READINGS, reachOf, uncertainReachText } from "../../app/lib/scope.ts";
import { COST_RESPONSE_NOTE, LEVER_GROUPS } from "../../app/lib/levers.ts";
import { bustCoverage, lowerEstimates, parseDisplayFigures } from "../../app/lib/displayFigures.ts";
import { REACH_NOTES, zoningNote } from "../../app/scripts/build-state-panels.ts";
import { PANEL_STATES, parseStatePanel } from "../../app/lib/statePanel.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const pa = parseAnswers(read("app/public/bundles/pa/answers.json"));
const choice = (id: string) => pa.choices.find((c) => c.id === id)!;
const figs = parseDisplayFigures(read("app/public/bundles/display_figures.json"));
const BANNED = /engine|predict|algorithm|smart|proprietary|guarantee|magic|black box|ai-powered/i;

test("the answer sentence names its range and says what it is, without promising a hit rate (D-480)", () => {
  const base = { area: "Pennsylvania", period: "2027 to 2031", economy: "typical" as const, kind: "official" as const };
  const a = answerLine({ ...base, policy: "HB 2185", q: [3530, 6364, 10398], current: null });
  // D-537: home counts shown to people are rounded by the display rule (6,364 shows as 6,400; 169,533 as 170,000)
  // D-561: ranges in the binding words, "between X and Y in four of every five of the model's simulated futures"
  assert.match(a, /about 6,400 homes .* relative to current law, between 3,500 and 10,400 in four of every five of the model's simulated futures\.$/);
  const c = answerLine({ ...base, policy: null, q: null, current: [120694, 138620, 169533] });
  assert.match(c, /between 121,000 and 170,000 in four of every five of the model's simulated futures/);
  assert.ok(OUTSIDE_RANGE.includes(RANGE_CHANCE) && a.includes(RANGE_CHANCE) && c.includes(RANGE_CHANCE));
  // a place the bill does not reach has no zero-width range; an uncertain reading says so
  assert.doesNotMatch(answerLine({ ...base, policy: "Transit", q: [0, 0, 0], current: null, reach: "not_reached" }), /between|range of/);
  assert.match(answerLine({ ...base, policy: "SB 1346", q: [0, 0, 0], current: null, reach: "uncertain", uncertainWhere: "Philadelphia and Pittsburgh" }), /uncertain reach.*question for counsel/);
});

test("uncertain reach: tied to the bundle config's reading and to the published zeros, never a settled 0", () => {
  const cfg = read("app/bundles.config.json");
  const pac = cfg.states.find((s: { abbr: string }) => s.abbr === "PA");
  const withReading = pac.districts.scenarios.filter((s: { reach_reading?: string }) => s.reach_reading).map((s: { choice: string }) => s.choice);
  const excluded = Object.entries(REACH_READINGS).filter(([, r]) => r!.modelled === "excluded").map(([k]) => k);
  assert.deepEqual(excluded, withReading);
  for (const id of withReading) assert.match(pac.districts.scenarios.find((s: { choice: string }) => s.choice === id).reach_reading, /question for counsel/);
  // the whole counties the reading leaves out are the ones the run excludes, and they read 0 in every economy stored
  const manifest = read("app/public/bundles/pa/districts/manifest.json");
  const ws = read("app/public/bundles/pa/workspace.json");
  for (const id of excluded) {
    const cmd = manifest.scenarios.find((s: { id: string }) => s.id === id).command as string;
    for (const g of REACH_READINGS[id as "sb1346"]!.counties) {
      assert.match(cmd, new RegExp(`--exclude-places [^ ]*:${g}`));
      assert.deepEqual(ws.counties[g].policy[id].added_five_year.typical.q, [0, 0, 0]);
      assert.equal(reachOf(id, { county: g, q: [0, 0, 0] }), "uncertain");
    }
  }
  assert.equal(reachOf("sb1346", { reached: false }), "uncertain");
  assert.equal(reachOf("tod", { reached: false }), "not_reached");
  assert.equal(reachOf("hb2186", { reached: true }), null);
  assert.match(uncertainReachText("sb1346"), /^uncertain reach: .*Philadelphia and Pittsburgh.*question for counsel$/);
  for (const r of Object.values(REACH_READINGS)) assert.match(r!.note, /question for counsel/);
  // every surface that used to print a settled 0 reads the uncertain status
  for (const f of ["src/components/DistrictMap.tsx", "src/components/ChamberView.tsx", "src/components/workspace/Timeline.tsx", "src/components/workspace/Workspace.tsx", "src/components/workspace/ScopePanel.tsx"])
    assert.match(readFileSync(join(ROOT, "app", f), "utf8"), /uncertain/, f);
});

test("workspace caveats: approval, teardowns, transit lean and reach beside the answer; the shared caveats are unchanged", () => {
  const mm = workspaceCaveats(choice("hb2185"), "typical")!;
  assert.equal(mm.short, MIDDLE_SHORT);
  assert.ok(mm.full.includes(APPROVAL_NOTE) && mm.full.includes(TEARDOWN_NOTE));
  const tod = workspaceCaveats(choice("tod"), "typical")!;
  assert.equal(tod.short, TOD_SHORT);
  assert.ok(tod.full.includes(TOD_NOTE));
  const adu = workspaceCaveats(choice("hb2186"), "typical", { reachNote: REACH_READINGS.hb2186!.note })!;
  assert.equal(adu.short, REACH_SHORT);
  assert.ok(adu.full.includes(REACH_READINGS.hb2186!.note));
  // the generated documents call caveatSet, which stays as it was
  assert.ok(!caveatSet(choice("hb2185"), "typical")!.full.includes(APPROVAL_NOTE));
  // D-480 gave transit its label as headline_caution, so its stored caveats are that label alone (D-463)
  assert.deepEqual(caveatSet(choice("tod"), "typical")!.full, [choice("tod").headline_caution]);
});

test("the missing-middle why line matches the limit that no small multi-home building pays off (the legacy Pencils line is removed, D-395)", () => {
  assert.match(MIDDLE_WHY_NOTE, /does not mean that such buildings pay off/);
  assert.match(LENS_READS.Market!, /no test of price against cost/);
});

test("lower estimates and bust-window coverage come from the checked figures file", () => {
  const hb = lowerEstimates(figs, "PA", "hb2185")!;
  assert.deepEqual(hb.map((r) => r.text), [`near ${figs.figures.census_basis_pa_hb2185!.text}`, `about ${figs.figures.retuned_pa_middle!.text}`]);
  assert.match(hb[1]!.note, /not on this bill/);
  // D-431: each lower estimate says which model version it is on (Census-basis earlier, re-tuned rerun on the current one)
  assert.match(hb[0]!.note, /earlier model version and not rerun on the current one/);
  assert.match(hb[1]!.note, /rerun on the current model version/);
  assert.match(lowerEstimates(figs, "NH", "middle")![1]!.note, /rerun on the current model version/);
  assert.ok(lowerEstimates(figs, "PA", "middle"));
  assert.ok(lowerEstimates(figs, "NH", "middle"));
  assert.equal(lowerEstimates(figs, "PA", "hb2186"), null);
  assert.equal(lowerEstimates(null, "PA", "hb2185"), null);
  const b = bustCoverage(figs)!;
  for (const id of ["bust_state_y1_5", "bust_state_y2_6", "bust_county_y1_5", "bust_county_y2_6"]) assert.ok(b.text.includes(figs.figures[id]!.text), id);
  assert.equal(b.cites.length, 4);
});

test("levers: homes per lot says 4 to 6 barely move the result (true of the stored runs); cost levers name the California fit", () => {
  const lv = readLeversSync(join(ROOT, "app/public/bundles/pa/levers.json")) as any;
  const p50 = (run: string) => lv.blocks[run].missing_middle_benchmark.state.added_five_year.typical.q[1] as number;
  for (const set of [["mm_u4_required", "mm_u5_required", "official_current"], ["f5_reach_statewide_hb2185", "mm_u5_market", "mm_u6_market"]]) {
    const v = set.map(p50);
    assert.ok((Math.max(...v) - Math.min(...v)) / Math.max(...v) < 0.01, set.join());
  }
  const hpl = LEVER_GROUPS.find((d) => d.id === "homes_per_lot")!;
  assert.match(hpl.caveat!, /4, 5 and 6 give nearly the same result/);
  assert.match(hpl.caveat!, /assumed not to bind/);
  // D-387: mm_parking's caveat also carries the ratified "disagrees with published evidence" limits line, then the note
  assert.equal(LEVER_GROUPS.find((d) => d.id === "fee_cut")!.caveat, COST_RESPONSE_NOTE);
  assert.ok(LEVER_GROUPS.find((d) => d.id === "mm_parking")!.caveat!.endsWith(COST_RESPONSE_NOTE));
  assert.match(COST_RESPONSE_NOTE, /California counties/);
});

test("state data panels: a parking row and a zoning note everywhere; Indiana is not labelled full data; Kansas reach from the register", () => {
  const register = read("validation/statute_register.json").statutes as { id: string; claims: { primary_text_says: string }[] }[];
  for (const s of PANEL_STATES) {
    const p = parseStatePanel(read(`app/public/bundles/${s.toLowerCase()}/state_panel.json`));
    const park = p.data_panel.find((r) => r.id === "parking")!;
    assert.equal(park.filled, "assumed", s);
    assert.match(park.used, /Pennsylvania/, s);
    assert.ok(p.zoning_note, s);
    const z = p.data_panel.find((r) => r.id === "zoning")!;
    if (/assumed/.test(z.filled)) { assert.match(p.zoning_note!, /set to one/); assert.match(p.ranges_note, /assumed zoning/); }
    else assert.match(p.zoning_note!, /No county's share is set to one/);
  }
  const ind = parseStatePanel(read("app/public/bundles/in/state_panel.json"));
  assert.notEqual(ind.data_mode.label, "Full data");
  // D-363: Indiana is thin data (its parcel rows were removed), so it carries the thin-data sentence
  assert.equal(ind.data_mode.mode, "thin");
  assert.match(ind.data_mode.confidence, /lots, lot room and zoning are borrowed or assumed/);
  const ks = parseStatePanel(read("app/public/bundles/ks/state_panel.json"));
  assert.equal(ks.laws.filter((l) => l.reach).length, 1);
  const says = register.find((r) => r.id === "KS-SB418-2026")!.claims.map((c) => c.primary_text_says).join(" ");
  for (const phrase of ["all political subdivisions", "null and void as applied", "opts in by ordinance"]) {
    assert.ok(says.includes(phrase.replace("opts in by ordinance", "opts in by ordinance")), phrase);
    assert.ok(REACH_NOTES["KS-SB418-2026"]!.includes(phrase), phrase);
  }
  assert.match(zoningNote({ own: 0, sibling: 0, assumed: 3, of: 3 }, "Z"), /every county of Z/);
});

test("data grade: assumed zoning lowers the missing-middle grade; the committed bundles carry it", () => {
  const rules = read("app/display_rules.json") as DisplayRules;
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }).grade, "high");
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }, { assumed: 10, of: 10 }).grade, "low");
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }, { assumed: 2, of: 10 }).grade, "medium");
  assert.equal(dataGrade(rules, "T2", "adu", { high: 10 }, { assumed: 10, of: 10 }).grade, "high");
  for (const s of ["in", "ks", "ok"]) {
    const a = read(`app/public/bundles/${s}/answers.json`);
    const mm = a.choices.find((c: { id: string }) => c.id === "middle");
    assert.equal(mm.confidence_inputs.data.grade, "low", s);
    assert.match(mm.confidence_inputs.data.reason, /zoning assumed, not measured/, s);
  }
  for (const s of ["pa", "nh"]) for (const c of read(`app/public/bundles/${s}/answers.json`).choices) assert.doesNotMatch(c.confidence_inputs.data.reason, /zoning assumed/, s);
});

test("new on-screen sentences: no dashes, no banned words", () => {
  const texts = [APPROVAL_NOTE, TEARDOWN_NOTE, TOD_NOTE, TOD_SHORT, REACH_SHORT, MEDIANS_NOTE, UNIFORM_NOTE, MIDDLE_WHY_NOTE,
    COST_RESPONSE_NOTE, ...Object.values(LENS_READS), ...Object.values(REACH_READINGS).map((r) => r!.note), uncertainReachText("sb1346"), ...Object.values(REACH_NOTES),
    LEVER_GROUPS.find((d) => d.id === "homes_per_lot")!.caveat!, bustCoverage(figs)!.text, ...lowerEstimates(figs, "PA", "hb2185")!.flatMap((r) => [r.label, r.note]),
    zoningNote({ own: 0, sibling: 0, assumed: 1, of: 2 }, "Z"), zoningNote({ own: 0, sibling: 2, assumed: 0, of: 2 }, "Z")];
  for (const t of texts) { assert.doesNotMatch(t, /[–—]/, t); assert.doesNotMatch(t, BANNED, t); }
});
