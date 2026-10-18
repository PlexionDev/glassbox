// The bundle pipeline (app/scripts/build-bundles.ts): states come from app/bundles.config.json, no-inspection
// states (D-157) are refused, and the economy block (D-169) is read when a run has it.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { allocate, economyResults, planStates, type BundlesConfig } from "../../app/scripts/build-bundles.ts";
import { loadMaskedStates } from "../../app/scripts/no-inspection-check.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as BundlesConfig;
const masked = loadMaskedStates(join(ROOT, "validation", "no_inspection.json"));

test("the configured states hold no no-inspection state, and the index matches the config", () => {
  const states = planStates(cfg, masked);
  assert.deepEqual(states.map((s) => s.abbr), ["PA", "NH"]);
  const index = JSON.parse(readFileSync(join(ROOT, "app", "public", "bundles", "index.json"), "utf8")) as { states: { abbr: string }[] };
  assert.deepEqual(index.states.map((s) => s.abbr), states.map((s) => s.abbr));
});

test("adding a state is configuration only; a masked state is refused before any run is read", () => {
  const plus = { ...cfg, states: [...cfg.states, { fips: "44", abbr: "RI", name: "Rhode Island" }] };
  assert.deepEqual(planStates(plus, masked).map((s) => s.abbr), ["PA", "NH", "RI"]);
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

test("district allocation weights county ranges by population share", () => {
  const counties = new Map([["42001", { p10: 10, p50: 20, p90: 40 }], ["42003", { p10: 100, p50: 200, p90: 400 }]]);
  assert.deepEqual(allocate([{ geoid: "42001", share_of_county: 1 }, { geoid: "42003", share_of_county: 0.25 }], counties), { p10: 35, p50: 70, p90: 140 });
  assert.throws(() => allocate([{ geoid: "42005", share_of_county: 1 }], counties), /no result/);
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
  assert.deepEqual(hb.separate_lines, ["adu_garage_conversion", "adu_interior_conversion", "adu_attached_addition", "adu_all_types"]);
  assert.ok(pa.choices!.filter((c) => c.kind === "bill").every((c) => c.bill), "every PA bill choice names its definition");
});
