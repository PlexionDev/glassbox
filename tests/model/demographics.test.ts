/** Demographics (D-062): cohort-component invariants, migration residual, releases. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { AGES, project, releases, residualMigration, stepYear, type CohortInputs } from "../../model/index.ts";

const flat = (v: number) => new Float64Array(AGES).fill(v);
const base = { male: flat(100), female: flat(100) };
const none: CohortInputs = { base, qxMale: flat(0), qxFemale: flat(0), fertility: flat(0), fertilityScale: 1, migrationMale: flat(0), migrationFemale: flat(0) };
const draw = { migrationFactor: 1, fertilityFactor: 1, mortalityImprovement: 0 };

test("no deaths, births or migration: everyone ages one year; 85+ accumulates", () => {
  const next = stepYear(base, none, draw, 1);
  assert.equal(next.male[0], 0);
  for (let a = 1; a < AGES - 1; a++) assert.equal(next.male[a], 100);
  assert.equal(next.male[AGES - 1], 200); // 84-year-olds join the 85+ group
});

test("deaths only shrink cohorts; mortality improvement slows that", () => {
  const withDeaths = { ...none, qxMale: flat(0.1), qxFemale: flat(0.1) };
  const a = stepYear(base, withDeaths, draw, 1), b = stepYear(base, withDeaths, { ...draw, mortalityImprovement: 0.02 }, 10);
  for (let x = 1; x < AGES - 1; x++) assert.ok(a.female[x]! <= 100 && b.female[x]! > a.female[x]!);
});

test("births follow fertility; the residual method recovers a known migration rate", () => {
  const fert = flat(0); for (let a = 15; a <= 49; a++) fert[a] = 0.05;
  const kids = stepYear(base, { ...none, fertility: fert }, draw, 1);
  assert.ok(Math.abs(kids.male[0]! + kids.female[0]! - 35 * 100 * 0.05) < 1e-9);
  const qx = flat(0.01), mig = flat(0.02);
  const inp = { ...none, qxMale: qx, qxFemale: qx, migrationMale: mig, migrationFemale: mig };
  const path = project(inp, draw, 5);
  const m = residualMigration(base.male, path[5]!.male, qx, 5);
  for (let a = 20; a < 80; a++) assert.ok(Math.abs(m[a]! - 0.02) < 0.002, `${a}: ${m[a]}`);
});

test("releases scale with owners, rates and the share reaching the market", () => {
  const r = releases(base, { "65_74": 0.5, "75_84": 0.5, "85_plus": 0.5 }, { "65_74": 0.025, "75_84": 0.05, "85_plus": 0.12 }, 0.7);
  // 65–74: 2,000 people, 75–84: 2,000, 85+: 200 → owners 1,000 / 1,000 / 100
  assert.ok(Math.abs(r - (1000 * 0.025 + 1000 * 0.05 + 100 * 0.12) * 0.7) < 1e-9);
});
