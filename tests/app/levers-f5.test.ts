/**
 * D-387: the F5 levers in the app's lever library: a stored run is found for each discrete setting, a run made before
 * D-387 counts as official on the new levers, a hearing or local review on every ADU type is refused (the shared lot
 * ledger carries no odds or review split), a gated slider shows no straight line unless its emulator checks passed,
 * and the reproduce command carries each lever's flag only away from its official value.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { F5_OFFICIAL, LEVER_RUN_SETTINGS, PROCESS_DETACHED, commandFor, findRun, resolveLevers, type LeverBlock, type LeversFile } from "../../app/lib/levers.ts";
import { ALL_RUNS, F5_GRID, F5_HELD_OUT } from "../../app/scripts/lever-grid.ts";

const block = (): LeverBlock => ({ state: { added_by_year: {}, with_policy_by_year: {}, added_five_year: { typical: { run: "x", ptr: "/", q: [1, 2, 3] } }, with_policy_five_year: {} }, counties: {}, districts: { house: {}, senate: {} } });
const file = (ids: string[], scen: Record<string, string[]>): LeversFile => ({
  schema_version: "t", about: "t", decision: "t", model_code_sha256: "t", draws: 5000, grid: ids, held_out: [], official: [],
  runs: Object.fromEntries(ids.map((id) => [id, { path: id, run_id: id, sha256: "", command: "", held_out: false, settings: LEVER_RUN_SETTINGS[id]! }])),
  blocks: Object.fromEntries(ids.map((id) => [id, Object.fromEntries((scen[id] ?? []).map((s) => [s, block()]))])), emulator: {},
});

test("every F5 grid and held-out run has recorded settings and a unique id", () => {
  for (const r of [...F5_GRID, ...F5_HELD_OUT]) assert.ok(LEVER_RUN_SETTINGS[r.id], r.id);
  assert.equal(new Set(ALL_RUNS.map((r) => r.id)).size, ALL_RUNS.length);
});

test("discrete settings find their stored run; runs made before D-387 count as official on the new levers", () => {
  const f = file(["official_current", "official_hb2185", "f5_parking_cap_1_parking", "f5_parking_cap_1_hb2185", "f5_max_stories_4_middle", "f5_tod_stops_30"],
    { f5_parking_cap_1_parking: ["parking_benchmark"], f5_parking_cap_1_hb2185: ["missing_middle_benchmark"], f5_max_stories_4_middle: ["missing_middle_benchmark"], f5_tod_stops_30: ["tod_benchmark"] });
  const p = resolveLevers(f, "hb2155", { parking_per_home: "1" });
  assert.equal(p.kind, "exact"); if (p.kind === "exact") assert.equal(p.run, "f5_parking_cap_1_parking");
  const h = resolveLevers(f, "hb2185", { parking_per_home: "1" });
  assert.equal(h.kind, "exact"); if (h.kind === "exact") assert.equal(h.run, "f5_parking_cap_1_hb2185");
  const m = resolveLevers(f, "middle", { max_stories: "4" });
  assert.equal(m.kind, "exact"); if (m.kind === "exact") assert.equal(m.run, "f5_max_stories_4_middle");
  assert.equal(findRun(f, "mm", { homes_per_lot: 6, mm_parking: "required", max_stories: F5_OFFICIAL.max_stories }), "official_current");
  const t = resolveLevers(f, "tod", { tod_frequency: "30" });
  assert.equal(t.kind, "exact");
});

test("a hearing or local review on every ADU type is refused; on detached ADUs it resolves", () => {
  const f = file(["official_current", "f5_hearing_0p7_hb2186_detached"], { f5_hearing_0p7_hb2186_detached: ["adu_benchmark"] });
  const all = resolveLevers(f, "hb2186", { by_right: "hearing", relief_odds: 0.7 });
  assert.deepEqual(all, { kind: "none", reason: PROCESS_DETACHED });
  const det = resolveLevers(f, "hb2186", { by_right: "hearing", relief_odds: 0.7, adu_types: "detached" });
  assert.equal(det.kind, "exact");
});

test("a gated slider shows no straight line unless its emulator checks passed", () => {
  const f = file(["official_current", "f5_fee_amount_25000", "f5_fee_amount_75000"], { official_current: ["fee_benchmark"], f5_fee_amount_25000: ["fee_benchmark"], f5_fee_amount_75000: ["fee_benchmark"] });
  assert.equal(resolveLevers(f, "fees", { fee_amount: 60000 }).kind, "none");
  const g = { ...f, emulator: { fee_amount: { lever: "fee_amount", checks: [], max_abs_rel_error_state: [0, 0, 0] as [number, number, number], thresholds_pass: true } } } as LeversFile;
  assert.equal(resolveLevers(g, "fees", { fee_amount: 60000 }).kind, "approximate");
});

test("the reproduce command carries each lever's flag only away from official", () => {
  assert.doesNotMatch(commandFor("hb2185", {})!, /--max-stories|--parking-cap|--reach-population|--by-right/);
  assert.match(commandFor("hb2185", { max_stories: "4" })!, /--max-stories 4/);
  assert.match(commandFor("hb2185", { parking_per_home: "0.5" })!, /--parking-cap 0.5/);
  assert.match(commandFor("hb2186", { owner_occupancy: "may_require" })!, /--owner-occupancy may-require/);
  const h = commandFor("hb2186", { by_right: "hearing", relief_odds: 0.6, adu_types: "detached" })!;
  assert.match(h, /--by-right hearing --relief-odds 0.6/);
  assert.doesNotMatch(h, /--adu-headline/);
  assert.match(commandFor("fees", { fee_amount: 75000 })!, /--set fee_baseline_per_unit_usd=75000/);
});
