/**
 * Public impact summary (LENSES-MOTOR-BUILD.md §1, V5): homes against current law, districts, public cost only where the
 * run publishes public money, beneficiaries left to Paul's ruling, the block's own limits; every number re-read from
 * its run by the number validator, and a tampered number caught.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { BENEFICIARIES_NOTE, numbers, publicImpact, validateNumbers } from "../src/impact.ts";
import { reviewLenses, type Block, type Product } from "../src/lenses.ts";
import { loadRegister } from "../src/thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const CFG = readJson(join(PKG, "results.json")) as { products: Record<string, Product> };
const RUN = readJson(join(PKG, "fixtures/run/synthetic_run_42.json"));
const LAW = { reach: null, loopholes: null, durability: null };
const ADU: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" };

test("homes against current law, the run's limits and the lenses' bases; no public money, no beneficiaries", () => {
  const lens = reviewLenses(RUN, LAW, loadRegister(), ADU, CFG.products)[0]!;
  const i = publicImpact(RUN, ADU, lens);
  const t = RUN.scenarios.find((x: any) => x.scenario === "adu_benchmark").increment_vs_baseline.five_year_total;
  assert.deepEqual([i.homes_added!.p10.value, i.homes_added!.p50.value, i.homes_added!.p90.value], [t.p10, t.p50, t.p90]);
  assert.equal(i.public_cost_per_added_home, null);
  assert.equal(i.public_cost_note, "not estimated in this version");
  assert.equal(i.beneficiaries, null);
  assert.equal(i.beneficiaries_note, BENEFICIARIES_NOTE);
  assert.equal(BENEFICIARIES_NOTE, "not estimated in this version");
  assert.ok(i.limits.includes("Money: interim basis.") && i.limits.includes("Rules: limited."));
  assert.deepEqual(validateNumbers(i, { t: RUN }), []);
  assert.ok(numbers(i).length >= 3);
});

test("public money only where the run publishes it; districts listed as places with the homes the median adds", () => {
  const run = structuredClone(RUN);
  run.office_conversion_scenario = { headline_basis: "programme homes", homes_added_by_programme: { increment_vs_baseline: { five_year_total: { p10: 0, p50: 10, p90: 50 } } },
    public_money_per_home_induced: { p10: 1, p50: 2, p90: 3, definition: "grant per home" }, limits: "Not modeled: elsewhere." };
  run.district_increments = { lower: [
    { district: "001", homes_added_five_year: { office_conversion_scenario: { reached: true, homes_added_five_year: { p10: 0, p50: 4, p90: 9 } } } },
    { district: "002", homes_added_five_year: { office_conversion_scenario: { reached: false, homes_added_five_year: null } } }], upper: [] };
  const b: Block = { id: "t.oc", run: "t", block: "office_conversion_scenario", kind: "lever", label: "Office", product: "midrise" };
  const lens = { ...reviewLenses(RUN, LAW, loadRegister(), ADU, CFG.products)[0]!, id: "t.oc" };
  const i = publicImpact(run, b, lens);
  assert.equal(i.homes_added!.p90.value, 50);
  assert.equal(i.public_cost_per_added_home!.range.p50.value, 2);
  assert.equal(i.public_cost_per_added_home!.definition, "grant per home");
  assert.deepEqual(i.districts, [{ chamber: "lower", reached: 1, of: 2, most_homes: [{ district: "001", homes_p50: { value: 4, run: "t", pointer: "/district_increments/lower/0/homes_added_five_year/office_conversion_scenario/homes_added_five_year/p50" } }] }]);
  assert.ok(i.limits[0]!.startsWith("Not modeled"));
  assert.deepEqual(validateNumbers(i, { t: run }), []);
  const tampered = structuredClone(i); tampered.homes_added!.p50.value = 11;
  assert.equal(validateNumbers(tampered, { t: run }).length, 1, "the validator catches a number that differs from its run");
});
