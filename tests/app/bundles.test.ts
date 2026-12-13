// The bundle pipeline (app/scripts/build-bundles.ts): states come from app/bundles.config.json, no-inspection
// states (D-157) are refused, and the economy block (D-169) is read when a run has it.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { SHARE_GAP_LIMIT, districtFigures, economyLimits, economyResults, missingRunFlags, planStates, shareGap, type BundlesConfig } from "../../app/scripts/build-bundles.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { loadMaskedStates } from "../../app/scripts/no-inspection-check.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as BundlesConfig;
const masked = loadMaskedStates(join(ROOT, "validation", "no_inspection.json"));

test("the configured states hold no no-inspection state, and the index matches the config", () => {
  const states = planStates(cfg, masked);
  assert.deepEqual(states.slice(0, 5).map((s) => s.abbr), ["PA", "NH", "IN", "KS", "OK"]); // D-353: one full-data and two thin-data states
  // D-460 (states lane): every state and DC but Montana (held back) is configured
  assert.equal(states.length, 50);
  assert.ok(!states.some((s) => s.abbr === "MT"));
  const index = JSON.parse(readFileSync(join(ROOT, "app", "public", "bundles", "index.json"), "utf8")) as { states: { abbr: string }[] };
  // the index lists the configured states that have an answer bundle, in config order
  const order = states.map((s) => s.abbr);
  assert.deepEqual(index.states.map((s) => s.abbr), order.filter((a) => index.states.some((s) => s.abbr === a)));
});

test("adding a state is configuration only; a masked state is refused before any run is read", () => {
  const base = { ...cfg, states: cfg.states.slice(0, 5) };
  const plus = { ...base, states: [...base.states, { fips: "44", abbr: "RI", name: "Rhode Island" }] };
  assert.deepEqual(planStates(plus, masked).map((s) => s.abbr), ["PA", "NH", "IN", "KS", "OK", "RI"]);
  // D-460 (states lane): Montana is held back (a sealed test until after the product freeze) and refused like a masked state
  assert.throws(() => planStates({ ...base, states: [...base.states, { fips: "30", abbr: "MT", name: "Montana" }] }, masked), /held back/);
  for (const m of masked) {
    assert.throws(() => planStates({ ...cfg, states: [...cfg.states, { fips: m.fips, abbr: m.abbr, name: m.name }] }, masked), /no-inspection state/);
  }
  assert.throws(() => planStates({ ...cfg, states: [...cfg.states, cfg.states[0]!] }, masked), /listed twice/);
});

test("economy results: typical from the main block; expansion and downturn only when the run has them", () => {
  const q = (n: number) => ({ p10: n - 1, p50: n, p90: n + 1 });
  const run = { baseline: { five_year_total: q(100) }, scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: q(10) } }] };
  assert.deepEqual(Object.keys(economyResults(run, "adu_benchmark")), ["typical"]);
  const withBlock = { ...run, economic_conditions: { expansion: { baseline: { five_year_total: q(120) }, scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: q(14) } }] }, downturn: { baseline: { five_year_total: q(80) }, scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: q(6) } }, { scenario: "missing_middle_benchmark", five_year_total: q(999) }] } } };
  const r = economyResults(withBlock, "adu_benchmark");
  assert.deepEqual(Object.keys(r).sort(), ["downturn", "expansion", "typical"]);
  assert.equal(r.expansion!.five_year.p50, 14);
  assert.equal(r.downturn!.baseline_five_year.p50, 80);
  // a scenario level without increment_vs_baseline is never read as an increment
  assert.deepEqual(Object.keys(economyResults({ ...withBlock, scenarios: [...run.scenarios, { scenario: "missing_middle_benchmark", increment_vs_baseline: { five_year_total: q(5) } }] }, "missing_middle_benchmark")), ["typical"]);
});

test("economy results from the E-134 block: increments_five_year by scenario; typical must equal the main block", () => {
  const q = (n: number) => ({ p10: n - 1, p50: n, p90: n + 1 });
  const cond = (base: number, inc: number) => ({ baseline_five_year: q(base), increments_five_year: { adu_benchmark: q(inc) } });
  const run = {
    baseline: { five_year_total: { ...q(100), quantiles: { p05: 98 } } },
    scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: { ...q(10), quantiles: { p05: 8 } } } }],
    economy_conditions: { framing: "F", cycle_bias_disclosure: "C", increments: "I", limits: "L", conditions: { typical: cond(100, 10), expansion: cond(120, 10), downturn: cond(80, 10) } },
  };
  const r = economyResults(run, "adu_benchmark");
  assert.deepEqual(Object.keys(r), ["typical", "expansion", "downturn"]);
  assert.ok(r.typical!.five_year.quantiles, "typical keeps the main block's percentile grid");
  assert.equal(r.downturn!.baseline_five_year.p50, 80);
  assert.equal(r.expansion!.same_as_typical, true);
  assert.ok(r.expansion!.five_year.quantiles, "an increment the economy does not move keeps typical's grid");
  assert.deepEqual(Object.keys(economyResults(run, "single_stair_scenario")), []);
  assert.deepEqual(economyLimits(run), ["F", "I", "L"]);
  const e135 = { ...run, economy_conditions: { ...run.economy_conditions, downturn_stress_path: { label: "S", applies_to: ["adu_benchmark"], not_applied: "N" }, conditions: { ...run.economy_conditions.conditions, downturn: { ...cond(80, 7), stress_path: { label: "S", applies_to: ["adu_benchmark", "tod_benchmark (variants)"] } } } } };
  const d = economyResults(e135, "adu_benchmark").downturn!;
  assert.equal(d.stress_label, "S");
  assert.equal(d.same_as_typical, false);
  assert.deepEqual(economyLimits(e135), ["F", "I", "Downturn: S (adu_benchmark).", "Not stressed: N", "L"]);
  const bad = { ...run, economy_conditions: { ...run.economy_conditions, conditions: { ...run.economy_conditions.conditions, typical: cond(100, 13) } } };
  assert.throws(() => economyResults(bad, "adu_benchmark"), /differs from the main block/);
});

test("share gap between the run's district shares and the block crosswalk", () => {
  const lr = { upper: [{ district: "001", counties: [{ geoid: "42001", share_of_county: 0.5 }], variants: {}, panel_note: null, panel_note_with_reform: null }], lower: [] };
  assert.deepEqual(shareGap(lr, { senate: { "001": { "42001": 0.52, "42003": 0.01 } }, house: {} }), { max: 0.020000000000000018, pairs: 2, at: "senate 001, county 42001" });
});

test("district figures (D-205) come from the run's district_increments: own percentiles, detached line, pointer, not-reached; no balance (D-246)", () => {
  const r = (a: number, b: number, c: number) => ({ p10: a, p50: b, p90: c });
  const row = (d: string, all: ReturnType<typeof r> | null, det: ReturnType<typeof r> | null) => ({ district: d,
    homes_added_five_year: { adu_all_types: { reached: !!all, homes_added_five_year: all }, adu_benchmark: { reached: !!det, homes_added_five_year: det } },
    balance_2027_2031: { current_law: r(-9, -5, -1), adu_all_types: r(-8, -4, 0) } });
  const run = { run_id: "x", district_increments: { decision: "D-205", scenarios: ["adu_benchmark", "adu_all_types"], limits: [],
    checks: { districts_sum_to_state_per_draw: { "lower:adu_all_types": true, "upper:adu_all_types": true }, districts_not_reached: {} },
    lower: [row("001", r(4, 6, 9), r(1, 2, 3)), row("181", null, null)], upper: [row("01", r(7, 8, 12), r(2, 3, 4))] } };
  const f = districtFigures(run, "adu_all_types");
  assert.deepEqual(f.districts.house["001"], r(4, 6, 9));
  assert.deepEqual(f.districts.house["181"], r(0, 0, 0));
  assert.equal(f.detail.house["181"]!.reached, false);
  assert.deepEqual(f.detail.house["001"]!.detached, r(1, 2, 3));
  assert.equal("balance_with" in f.detail.senate["01"]!, false, "the not-assessed balance is not carried (D-246)");
  assert.equal("balance_current_law" in f.detail.senate["01"]!, false);
  assert.equal(f.detail.house["001"]!.source, "/district_increments/lower/0/homes_added_five_year/adu_all_types");
  assert.equal(f.perDraw, true);
  assert.equal(districtFigures(run, "adu_benchmark").perDraw, false, "a scenario the run did not check is not marked checked");
  assert.throws(() => districtFigures({ run_id: "y" }, "adu_all_types"), /no district_increments/);
  assert.throws(() => districtFigures(run, "tod_benchmark"), /has no tod_benchmark/);
});

test("run-flag check compares flag/value pairs, not substrings", () => {
  const cmd = "make setup && make data && node cli/run.ts --state 42 --economy typical --set middle_max_units=4 --shift -0.1 --scenario adu_benchmark";
  assert.deepEqual(missingRunFlags(cmd, ["--economy", "typical"]), []);
  assert.deepEqual(missingRunFlags(cmd, ["--economy", "downturn"]), ["--economy downturn"]);
  assert.deepEqual(missingRunFlags(cmd, ["--economy=typical", "--set", "middle_max_units=4"]), []);
  assert.deepEqual(missingRunFlags(cmd, ["--shift", "-0.1"]), []);
  assert.deepEqual(missingRunFlags(cmd, ["--scenario", "adu"]), ["--scenario adu"]);
  assert.deepEqual(missingRunFlags(cmd, ["--refit"]), ["--refit"]);
  assert.deepEqual(missingRunFlags("node cli/run.ts --state 42", ["--economy", "typical", "--approval-clock", "pa_sb1346"]), ["--economy typical", "--approval-clock pa_sb1346"]);
});

test("the committed PA district bundle loads with its shapes and district table", async () => {
  const dir = join(ROOT, "app", "public", "bundles", "pa", "districts");
  const reader = { json: async (p: string) => JSON.parse(readFileSync(join(dir, p), "utf8")) };
  const b = await loadBundle(reader, "manifest.json");
  assert.equal(b.geometry!.features.filter((f) => f.properties.chamber === "house").length, 203);
  assert.equal(b.geometry!.features.filter((f) => f.properties.chamber === "senate").length, 50);
  assert.equal(b.districts.length, 253);
  assert.ok(b.districts.every((d) => typeof d.population === "number" && d.population > 0));
  assert.match(b.manifest.note ?? "", /TIGER\/Line 2026/);
  assert.equal(SHARE_GAP_LIMIT, 0.05);
});

test("each bill choice runs its own bill's overlay command (D-175: HB 2186's run is its own, not a stand-in)", () => {
  for (const s of cfg.states) for (const c of [...(s.choices ?? []), ...(s.extra_choices ?? [])].filter((x) => x.kind === "bill" && x.bill)) {
    const def = JSON.parse(readFileSync(join(ROOT, "bills", "definitions", `${c.bill}.json`), "utf8"));
    const words = (def.overlay.command as string).split(" ");
    assert.deepEqual(words.slice(0, 4), ["node", "cli/run.ts", "--state", s.fips], c.id);
    assert.deepEqual(s.runs?.[c.run], words.slice(4), `${s.abbr} ${c.id}: run "${c.run}" flags are not ${def.bill}'s overlay`);
  }
  const pa = cfg.states.find((s) => s.abbr === "PA")!;
  const hb = pa.choices!.find((c) => c.id === "hb2186")!;
  assert.equal(hb.bill, "hb2186");
  assert.equal(hb.stand_in, undefined);
  assert.equal(hb.scenario, "adu_all_types");
  assert.deepEqual(hb.separate_lines, ["adu_detached", "adu_garage_conversion", "adu_interior_conversion", "adu_attached_addition"]);
  assert.ok(pa.choices!.filter((c) => c.kind === "bill").every((c) => c.bill), "every PA bill choice names its definition");
});

test("D-224: the long-run literature note sits beside the fee and parking results, numbers from the evidence base", async () => {
  const { k1Note, K1_SCENARIOS } = await import("../../app/scripts/build-bundles.ts");
  const t = k1Note();
  assert.match(t, /median of 3\.85 percent more homes/);
  assert.match(t, /against the model's median over its draws of 1\.38/); // D-488 (sigma lane): was 0.98 before σ's draws were centred on its fitted value
  assert.ok(K1_SCENARIOS.has("fee_benchmark") && K1_SCENARIOS.has("parking_benchmark"));
  for (const [st, n] of [["pa", 3], ["nh", 2]] as const) {
    const a = JSON.parse(readFileSync(join(ROOT, "app", "public", "bundles", st, "answers.json"), "utf8"));
    const withNote = a.choices.filter((c: { limits: string[] }) => c.limits.some((l) => l.startsWith("The long-run literature")));
    assert.equal(withNote.length, n, st);
    assert.ok(withNote.every((c: { scenario: string }) => K1_SCENARIOS.has(c.scenario)), st);
  }
});
