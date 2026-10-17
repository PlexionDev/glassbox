/** Assumption files are complete and valid; the validator catches bad entries. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { parse } from "yaml";
import { param, validateAssumptions, type AssumptionFile } from "../../model/index.ts";

const files = readdirSync("assumptions").filter((f) => f.endsWith(".yaml"));

test("every assumptions/*.yaml file validates", () => {
  assert.ok(files.length >= 2);
  for (const f of files) {
    assert.deepEqual(validateAssumptions(parse(readFileSync(`assumptions/${f}`, "utf8")), f), []);
  }
});

test("every lever parameter file (assumptions/levers/*.yaml, read only with its flag) validates", () => {
  const levers = readdirSync("assumptions/levers").filter((f) => f.endsWith(".yaml"));
  assert.ok(levers.includes("commercial_by_right.yaml") && levers.includes("lot_size_caps.yaml"));
  for (const f of levers) {
    const file = parse(readFileSync(`assumptions/levers/${f}`, "utf8")) as AssumptionFile;
    assert.deepEqual(validateAssumptions(file, f), []);
    // Lever ids must not collide with the always-loaded assumptions.
    const core = new Set(files.flatMap((g) => (parse(readFileSync(`assumptions/${g}`, "utf8")) as AssumptionFile).parameters.map((q) => q.id)));
    for (const q of file.parameters) assert.ok(!core.has(q.id), `${f}: ${q.id} also in assumptions/*.yaml`);
  }
});

test("benchmark definitions match the challenge rules (manual check M6)", () => {
  const b = parse(readFileSync("assumptions/benchmarks.yaml", "utf8")) as AssumptionFile;
  const v = (id: string) => param(b, id).value;
  assert.equal(v("adu_min_size_sqft"), 600);
  assert.equal(v("adu_per_parcel"), 1);
  assert.equal(v("middle_min_units"), 2);
  assert.equal(v("middle_max_units"), 6);
  assert.equal(v("middle_max_stories"), 3);
  assert.equal(v("fee_baseline_per_unit_usd"), 50000);
  assert.equal(v("fee_cut_share"), 0.5);
  const h = parse(readFileSync("assumptions/baseline.yaml", "utf8")) as AssumptionFile;
  assert.equal(param(h, "horizon_years").value, 5);
});

test("validator reports missing fields, bad ranges and unknown ids", () => {
  const bad = {
    version: "t",
    parameters: [
      { id: "a", label: "A", value: 2, distribution: { type: "uniform", min: 0, max: 1 }, units: "u", source: "s", citation: "c", rationale: "r", last_reviewed: "2026-10-14" },
      { id: "b", value: 1, distribution: { type: "fixed" }, last_reviewed: "yesterday" },
    ],
  };
  const errs = validateAssumptions(bad, "t");
  assert.ok(errs.some((e) => e.includes("outside [0, 1]")));
  assert.ok(errs.some((e) => e.includes("t:b: missing 'source'")));
  assert.ok(errs.some((e) => e.includes("last_reviewed")));
  assert.throws(() => param(bad as AssumptionFile, "zzz"), /not found/);
});
