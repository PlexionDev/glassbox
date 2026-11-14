/**
 * D-387: the F5 levers in the app's lever library, on the real lever extract: app/scripts/build-levers.ts run on the
 * stored lever grid (GLASSBOX_LEVER_RUNS=<outputs dir holding levers/<id>/run_42.json>; skipped when absent, since the
 * stored runs are git-ignored). Before the freeze-5 regeneration the runs carry the new model code hash, so the build's
 * published-figure guards are off (checkPublished false); every other guard of the build runs. The reproduce command
 * test needs no runs.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { F5_OFFICIAL, LEVER_RUN_SETTINGS, POLICY_LEVERS, PROCESS_DETACHED, TIERS_HOMES, commandFor, effectiveSettings, resolveLevers, separateLines, type LeversFile, type Q, type Settings } from "../../app/lib/levers.ts";
import { ALL_RUNS, CHECK_RUNS, F5_GRID, F5_HELD_OUT } from "../../app/scripts/lever-grid.ts";

const RUNS = process.env.GLASSBOX_LEVER_RUNS;
const have = !!RUNS && existsSync(join(RUNS, "levers", "official_current", "run_42.json"));
const skip = have ? false : "stored F5 lever runs not present (GLASSBOX_LEVER_RUNS)";
let built: LeversFile | undefined;
const lv = async () => (built ??= (await import("../../app/scripts/build-levers.ts")).buildLevers(RUNS!, { checkPublished: false }));
type T = { p10: number; p50: number; p90: number };
const stateOf = (id: string, scenario: string): Q => {
  const d = JSON.parse(readFileSync(join(RUNS!, "levers", id, "run_42.json"), "utf8")) as { scenarios: { scenario: string; increment_vs_baseline: { five_year_total: T } }[]; adu_all_types_scenario?: { increment_vs_baseline: { five_year_total: T } } };
  const t = scenario === "adu_all_types" ? d.adu_all_types_scenario!.increment_vs_baseline.five_year_total : d.scenarios.find((x) => x.scenario === scenario)!.increment_vs_baseline.five_year_total;
  return [t.p10, t.p50, t.p90];
};

test("every F5 grid and held-out run has recorded settings; check-only runs have none and are not in the app's runs", () => {
  for (const r of [...F5_GRID, ...F5_HELD_OUT]) assert.ok(LEVER_RUN_SETTINGS[r.id], r.id);
  for (const r of CHECK_RUNS) { assert.equal(LEVER_RUN_SETTINGS[r.id], undefined, r.id); assert.ok(!ALL_RUNS.some((x) => x.id === r.id), r.id); }
  assert.equal(new Set(ALL_RUNS.map((r) => r.id)).size, ALL_RUNS.length);
  // no two app runs share a base and settings (the detached HB 2186 runs are the middle runs)
  const keys = [...F5_GRID, ...F5_HELD_OUT].map((r) => r.flags.join(" "));
  assert.equal(new Set(keys).size, keys.length);
});

test("each discrete setting resolves to its stored run, whose state figure is the one shown", { skip }, async () => {
  const f = await lv();
  const cases: [string, Settings, string, string][] = [
    ["hb2186", { adu_per_lot: "2" }, "f5_adu_per_lot_2_hb2186", "adu_all_types"], ["sb1346", { owner_occupancy: "may_require" }, "f5_owner_may_require_sb1346", "adu_all_types"],
    ["hb2186", { setbacks: "none" }, "f5_setbacks_none_hb2186", "adu_all_types"], ["middle", { max_stories: "2" }, "f5_max_stories_2_middle", "missing_middle_benchmark"],
    ["hb2185", { max_stories: "1" }, "f5_max_stories_1_hb2185", "missing_middle_benchmark"], ["hb2155", { parking_per_home: "1" }, "f5_parking_cap_1_parking", "parking_benchmark"],
    ["hb2185", { parking_per_home: "2" }, "f5_parking_cap_2_hb2185", "missing_middle_benchmark"], ["tod", { tod_frequency: "30" }, "f5_tod_stops_30", "tod_benchmark"],
    ["middle", { reach_population: "10000" }, "f5_reach_10000_current", "missing_middle_benchmark"], ["hb2155", { reach_population: "5000" }, "f5_reach_5000_current", "parking_benchmark"],
    ["sb1346", { reach_population: "20000" }, "f5_reach_20000_sb1346", "adu_all_types"], ["hb2185", { reach_population: "statewide" }, "f5_reach_statewide_hb2185", "missing_middle_benchmark"],
    ["hb2185", { opt_out: "floor", opt_out_share: 0.5 }, "f5_opt_floor_0p5_s1_hb2185", "missing_middle_benchmark"],
    ["hb2185", { reach_population: "statewide", opt_out: "no_floor", opt_out_share: 0.25 }, "f5_opt_no_floor_0p25_s1_hb2185sw", "missing_middle_benchmark"],
    ["hb2185", { reach_population: "statewide", homes_per_lot: 3 }, "mm_u3_market", "missing_middle_benchmark"],
    ["middle", { by_right: "hearing", relief_odds: 0.7 }, "f5_hearing_0p7_middle", "missing_middle_benchmark"],
    ["hb2186", { by_right: "hearing", relief_odds: 0.7, adu_types: "detached" }, "f5_hearing_0p7_middle", "adu_benchmark"],
    ["sb1346", { design_standards: "local_review", design_premium: 0.05, adu_types: "detached" }, "f5_local_review_0p05_sb1346_detached", "adu_benchmark"],
    ["fees", { fee_amount: 75000 }, "f5_fee_amount_75000", "fee_benchmark"],
  ];
  for (const [p, s, id, scen] of cases) {
    const r = resolveLevers(f, p as "hb2186", s);
    assert.equal(r.kind, "exact", `${p} ${JSON.stringify(s)}`);
    if (r.kind !== "exact") continue;
    assert.equal(r.run, id, `${p} ${JSON.stringify(s)}`);
    assert.deepEqual(r.block.state.added_five_year.typical!.q, stateOf(id, scen), `${p} ${JSON.stringify(s)}: the figure shown is the run's`);
  }
});

test("a hearing on every ADU type is refused; the tiers apply to HB 2185 only; a gated slider follows its emulator record", { skip }, async () => {
  const f = await lv();
  assert.deepEqual(resolveLevers(f, "hb2186", { by_right: "hearing", relief_odds: 0.7 }), { kind: "none", reason: PROCESS_DETACHED });
  assert.equal(resolveLevers(f, "middle", { reach_population: "hb2185" }).kind, "none");
  // freeze-5: under the 602(d) reading the homes per lot are set by town size
  assert.deepEqual(resolveLevers(f, "hb2185", { homes_per_lot: 3 }), { kind: "none", reason: TIERS_HOMES });
  const pass = (f.emulator.fee_amount as { thresholds_pass?: boolean } | undefined)?.thresholds_pass === true;
  assert.equal(resolveLevers(f, "fees", { fee_amount: 60000 }).kind, pass ? "approximate" : "none");
});

test("the what-if lines of their own read their stored runs; an opt-out shows the three-seed spread", { skip }, async () => {
  const f = await lv();
  for (const [s, id, scen] of [[{ min_lot_size: "5000" }, "f5_min_lot_size_5000", "lot_size_cap_scenario"], [{ single_stair: "6" }, "f5_single_stair_6", "single_stair_scenario"]] as const) {
    const [x] = separateLines(f, s as Settings);
    assert.equal(x?.run, id);
    const d = JSON.parse(readFileSync(join(RUNS!, "levers", id, "run_42.json"), "utf8")) as Record<string, { increment_vs_baseline: { five_year_total: T } }>;
    const t = d[scen]!.increment_vs_baseline.five_year_total;
    assert.deepEqual(x!.block.state.added_five_year.typical!.q, [t.p10, t.p50, t.p90]);
  }
  assert.deepEqual(separateLines(f, { min_lot_size: "none", single_stair: "off" }), []);
  const r = resolveLevers(f, "middle", { opt_out: "floor", opt_out_share: 0.5 });
  assert.equal(r.kind, "exact");
  if (r.kind === "exact") { assert.equal(r.run, "f5_opt_floor_0p5_s1_current"); assert.deepEqual(r.seedSpread?.runs, [1, 2, 3].map((sd) => `f5_opt_floor_0p5_s${sd}_current`)); }
});

test("the reproduce command carries each lever's flag only away from official", () => {
  // freeze-5: HB 2185's official command is its 602(d) reading, the bill file's own overlay command
  assert.doesNotMatch(commandFor("hb2185", {})!, /--max-stories|--parking-cap|--by-right/);
  assert.match(commandFor("hb2185", {})!, /--middle-parking market/); assert.match(commandFor("hb2185", {})!, /--reach-population hb2185/);
  assert.doesNotMatch(commandFor("hb2185", { reach_population: "statewide" })!, /--reach-population/);
  assert.match(commandFor("hb2185", { max_stories: "4" })!, /--max-stories 4/);
  assert.match(commandFor("hb2185", { parking_per_home: "0.5" })!, /--parking-cap 0.5/);
  assert.match(commandFor("hb2186", { owner_occupancy: "may_require" })!, /--owner-occupancy may-require/);
  const h = commandFor("hb2186", { by_right: "hearing", relief_odds: 0.6, adu_types: "detached" })!;
  assert.match(h, /--by-right hearing --relief-odds 0.6/);
  assert.doesNotMatch(h, /--adu-headline/);
  assert.match(commandFor("fees", { fee_amount: 75000 })!, /--set fee_baseline_per_unit_usd=75000/);
  assert.doesNotMatch(commandFor("fees", { fee_amount: F5_OFFICIAL.fee_amount })!, /fee_baseline/);
  assert.match(commandFor("middle", { opt_out: "no_floor", opt_out_share: 0.5 })!, /--opt-out no-floor --opt-out-share 0.5 --opt-out-seed 1/);
});

test("D-396 C1: every slider's straight line is anchored on its own runs only (other F5 keys at the policy's settings)", { skip }, async () => {
  const f = await lv();
  // the reviewer's case: a fee cut of 0.55 once took an opt-out run as its lower anchor (4,521)
  const r = resolveLevers(f, "fees", { fee_cut: 0.55 });
  assert.equal(r.kind, "approximate");
  if (r.kind === "approximate") {
    assert.deepEqual(r.estimate.between, ["official_current", "fee_cut_75"]);
    assert.notEqual(Math.round(r.estimate.state[1]), 4521);
  }
  const sliders: Partial<Record<keyof Settings, number[]>> = {};
  for (const id of f.grid) for (const k of ["fee_cut", "tod_radius", "adu_min_size", "fee_amount", "relief_odds", "design_premium"] as const) {
    const v = (f.runs[id]!.settings as Record<string, unknown>)[k];
    if (typeof v === "number") (sliders[k] ??= []).push(v);
  }
  let seen = 0;
  for (const [policy, p] of Object.entries(POLICY_LEVERS)) for (const [k, vs] of Object.entries(sliders) as [keyof Settings, number[]][]) {
    if (!p!.levers.includes(k)) continue;
    const u = [...new Set(vs)].sort((x, y) => x - y);
    const extra: Settings = k === "relief_odds" ? { by_right: "hearing" } : k === "design_premium" ? { design_standards: "local_review" } : {};
    for (let i = 0; i + 1 < u.length; i++) {
      const res = resolveLevers(f, policy as never, { ...extra, adu_types: "detached", [k]: (u[i]! + u[i + 1]!) / 2 } as Settings);
      if (res.kind !== "approximate") continue;
      seen++;
      const want = effectiveSettings(policy as never, { ...extra, adu_types: "detached" } as Settings) as Record<string, unknown>;
      for (const id of res.estimate.between) {
        const rec = f.runs[id]!.settings as Record<string, unknown>;
        for (const [key, off] of Object.entries(F5_OFFICIAL)) {
          if (key === k) continue;
          if ((key === "opt_out_share" || key === "opt_out_seed") && (rec.opt_out ?? "none") === "none") continue;
          if (key === "relief_odds" && (rec.by_right ?? "by_right") !== "hearing") continue;
          if (key === "design_premium" && (rec.design_standards ?? "objective") !== "local_review") continue;
          assert.equal(rec[key] ?? off, want[key] ?? off, `${policy} ${k}: anchor ${id} has ${key} ${String(rec[key])}`);
        }
        assert.ok(f.grid.includes(id), `${id} is a grid run`);
      }
    }
  }
  assert.ok(seen > 10, `straight-line results checked: ${seen}`);
});

test("D-396 M1: the app's emulator gate uses the pinned base and agrees with the checks tool", { skip }, async () => {
  const f = await lv();
  const checks = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "validation", "d387", "checks.json"), "utf8")) as {
    results: { lever: string; check: string; pass: boolean }[]; emulator: { lever: string; scenario: string; held_out: string; between: [string, string] }[];
  };
  for (const lever of ["fee_amount", "relief_odds", "design_premium"]) {
    const tool = checks.results.find((x) => x.lever === lever && /emulator thresholds/.test(x.check))!;
    assert.equal((f.emulator[lever] as { thresholds_pass?: boolean }).thresholds_pass, tool.pass, lever);
  }
  // where both measure the same held-out setting and scenario, they take the same two anchors
  let same = 0;
  for (const e of Object.values(f.emulator)) for (const c of e.checks) {
    const t = checks.emulator.find((x) => x.lever === e.lever && x.held_out === c.run && x.scenario === c.scenario);
    if (t) { assert.deepEqual(c.between, t.between, `${c.run} ${c.scenario}`); same++; }
  }
  assert.ok(same >= 15, `compared ${same}`);
});

test("D-396 minor 8: the app's opt-out caveat and evidence label equal the lever file", async () => {
  const { parse } = await import("yaml");
  const { LEVER_GROUPS, ASSUMPTION_DRIVEN } = await import("../../app/lib/levers.ts");
  const y = parse(readFileSync(join(import.meta.dirname, "..", "..", "assumptions", "levers", "opt_out.yaml"), "utf8")) as { disclosure: string; bias: string; bias_reason: string; evidence_label: string };
  const d = LEVER_GROUPS.find((x) => x.id === "opt_out")!;
  assert.equal(d.caveat, `${y.disclosure} Bias: ${y.bias}. ${y.bias_reason}`);
  assert.equal(y.evidence_label, ASSUMPTION_DRIVEN);
  assert.equal(d.evidence, ASSUMPTION_DRIVEN);
});

test("D-396 M2: the opt-out share snaps to the stored shares, each stored at three seeds; no straight line", async () => {
  const { LEVER_GROUPS, OPT_SHARES, parseLevers } = await import("../../app/lib/levers.ts");
  const c = LEVER_GROUPS.find((x) => x.id === "opt_out_share")!.control!;
  assert.ok(c.kind === "slider" && c.stops);
  assert.deepEqual(c.kind === "slider" ? c.stops : null, OPT_SHARES);
  for (const x of OPT_SHARES) for (const m of ["no_floor", "floor"]) for (const b of ["current", "hb2186", "sb1346", "hb2185"]) for (const sd of [1, 2, 3]) {
    const id = `f5_opt_${m}_${String(x).replace(".", "p")}_s${sd}_${b}`;
    assert.ok(F5_GRID.some((r) => r.id === id), id);
    assert.ok(LEVER_RUN_SETTINGS[id], id);
  }
  assert.ok(!F5_HELD_OUT.some((r) => r.id.startsWith("f5_opt_")));
  assert.deepEqual(parseLevers("?lv=opt_out:floor,opt_out_share:0.3"), { opt_out: "floor" });
  assert.deepEqual(parseLevers("?lv=opt_out:floor,opt_out_share:0.375"), { opt_out: "floor", opt_out_share: 0.375 });
});
