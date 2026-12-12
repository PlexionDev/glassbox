/**
 * D-460 (states lane; Paul, 2026-12-10): every state in bundles/index.json has the files its coverage label claims, its
 * numbers match its run files, and its districts add to the state; Montana stays out.
 *
 * Checks that need only committed files run everywhere: the index is the one build-index.ts writes from the folders;
 * each answer bundle's current-law path equals the state's published run (docs/generated/runs/<abbr>.json); each
 * district bundle's state totals equal the answer bundle's figures, its run's per-draw sum check passed and every
 * district carries every scenario. Where the run file is present (outputs/app-runs/, not committed), its SHA-256 must
 * equal the bundle's record and every choice's figures must equal the run's.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { buildIndex } from "../../app/scripts/build-index.ts";
import { coverageOf, coverageText, CHAMBER_NOTES } from "../../app/lib/coverage.ts";
import { economyResults } from "../../app/scripts/build-bundles.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const read = (p: string): J => JSON.parse(readFileSync(p, "utf8")) as J;
const index = read(join(B, "index.json"));

test("the committed index is the one the folders give (coverage worked out from the files)", () => {
  assert.deepEqual(index, JSON.parse(JSON.stringify(buildIndex(ROOT))));
  const all = [...index.states.map((s: J) => s.abbr), ...index.not_covered.map((s: J) => s.abbr)].sort();
  assert.equal(all.length, 51, "50 states and DC, each listed once");
  assert.equal(new Set(all).size, 51);
});

test("Montana is held back with its plain label and has no bundle", () => {
  assert.ok(!index.states.some((s: J) => s.abbr === "MT"));
  const mt = index.not_covered.find((s: J) => s.abbr === "MT");
  assert.equal(mt?.reason, "Montana's results are kept back for a later test of the model and are not shown yet.");
  assert.ok(!existsSync(join(B, "mt")));
});

for (const s of index.states as J[]) {
  test(`${s.abbr}: required files, numbers from its runs, districts add to the state`, () => {
    const dir = join(B, s.folder);
    const a = read(join(dir, "answers.json"));
    assert.equal(a.state_abbr, s.abbr);
    assert.equal(a.state_fips, s.fips);
    // the coverage label follows from the files
    const cov = s.coverage as J;
    assert.ok(cov && ["complete", "partial"].includes(cov.level));
    assert.ok(coverageText(cov as never).length > 0);
    if (cov.level === "complete") {
      assert.ok(existsSync(join(dir, "fiscal.json")), "complete needs public budgets");
      if (s.abbr !== "PA") assert.ok(existsSync(join(dir, "state_panel.json")), "complete needs the state data panel");
      assert.ok(cov.scenarios.with_figures.length >= 3, "complete needs three of the five benchmarks");
    }
    // current-law path: the published run's (R14 hero check reads the same file)
    const pub = join(ROOT, "docs/generated/runs", `${s.abbr.toLowerCase()}.json`);
    if (existsSync(pub)) {
      const b = read(pub).baseline.five_year_total;
      const c = a.context.baseline_five_year;
      assert.deepEqual([c.p10, c.p50, c.p90], [b.p10, b.p50, b.p90], `${s.abbr}: answers baseline differs from ${pub}`);
    }
    // where the run files are here, every figure is the run's
    for (const [key, ref] of Object.entries(a.runs as Record<string, J>)) {
      const f = join(ROOT, "outputs/app-runs", `${s.folder}-${key}`, `run_${s.fips}.json`);
      if (!existsSync(f)) continue;
      const text = readFileSync(f, "utf8");
      assert.equal(createHash("sha256").update(text).digest("hex"), ref.run_json_sha256, `${s.abbr} ${key}: run file differs from the bundle's record`);
      const run = JSON.parse(text) as J;
      for (const ch of (a.choices as J[]).filter((c) => c.run === key && !c.not_available)) {
        assert.deepEqual(ch.conditions.typical, economyResults(run, ch.scenario).typical, `${s.abbr} ${ch.id}: figures differ from the run`);
      }
    }
    // districts
    if (!s.districts) {
      assert.ok(CHAMBER_NOTES[s.abbr]?.chambers.length === 0 || cov.level === "partial", `${s.abbr}: no district bundle must be labelled`);
      return;
    }
    const m = read(join(dir, "districts", "manifest.json"));
    const d = read(join(dir, "districts", "draws.json"));
    assert.equal(d.per_draw_check.passed, true, `${s.abbr}: the run's districts do not add to the state in every draw`);
    const chambers = Object.keys(d.districts);
    const need = CHAMBER_NOTES[s.abbr]?.chambers ?? ["house", "senate"];
    assert.deepEqual(chambers.sort(), [...need].sort(), `${s.abbr}: chambers`);
    if (need.length === 1) assert.equal(m.unicameral, true);
    for (const sc of m.scenarios as J[]) {
      const ch = (a.choices as J[]).find((c) => c.id === sc.id)!;
      const t = ch.conditions.typical.five_year;
      assert.deepEqual(d.state_total[sc.id], { p10: t.p10, p50: t.p50, p90: t.p90 }, `${s.abbr} ${sc.id}: district state total differs from the answer`);
      for (const c of chambers) for (const [id, per] of Object.entries(d.districts[c] as Record<string, J>)) {
        const v = per[sc.id];
        assert.ok(v && v.p10 <= v.p50 && v.p50 <= v.p90, `${s.abbr} ${c} ${id} ${sc.id}: not an ordered range`);
        assert.ok(v.p10 <= t.p90, `${s.abbr} ${c} ${id} ${sc.id}: a district above the state`);
      }
    }
  });
}

test("coverage rules: complete, partial and not yet from the files alone", () => {
  const choice = (id: string, scenario: string) => ({ id, scenario, conditions: { typical: {} } });
  const answers = { choices: [choice("adu", "adu_benchmark"), choice("middle", "missing_middle_benchmark"), choice("tod", "tod_benchmark")], context: { baseline_five_year: {} } };
  const full = { abbr: "GA", answers, districtChambers: ["house", "senate"], shapes: true, fiscal: true, statePanel: true };
  assert.equal(coverageOf(full).level, "complete");
  assert.equal(coverageOf({ ...full, fiscal: false }).level, "partial");
  assert.equal(coverageOf({ ...full, districtChambers: ["house"] }).level, "partial");
  assert.equal(coverageOf({ ...full, answers: { ...answers, choices: answers.choices.slice(0, 2) } }).level, "partial");
  assert.equal(coverageOf({ ...full, answers: null }).level, "not yet");
  assert.equal(coverageOf({ ...full, abbr: "DC", districtChambers: null, shapes: false }).level, "complete");
  assert.equal(coverageOf({ ...full, abbr: "NE", districtChambers: ["senate"] }).level, "complete");
});
