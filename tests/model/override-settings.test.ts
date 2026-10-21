// D-252: a retrocast cannot silently pick up override settings (cli/override-settings.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { factsFor, OVERRIDE_LABEL, overridingPins, settingsFor } from "../../cli/override-settings.ts";

test("no overlay and no flag: production settings", () => {
  assert.deepEqual(settingsFor(undefined, undefined), { status: "production" });
  assert.deepEqual(settingsFor({ replaced: [], added: [] }, undefined), { status: "production" });
});

test("an overlay that replaces or adds a setting stops the run without the flag", () => {
  assert.throws(() => settingsFor({ replaced: ["mm_portland_rate_per_1000"], added: [] }, undefined), /D-252/);
  assert.throws(() => settingsFor({ replaced: [], added: ["adu_prior_mature_rate_urban"] }, "  "), /D-252/);
});

test("with the flag the run is stamped override, not production", () => {
  const s = settingsFor({ replaced: ["yield_dispersion", "mm_ramp_years"], added: ["place_sf_only_share"] }, "diagnostic");
  if (s.status === "production") assert.fail("stamped as production");
  assert.equal(s.status, OVERRIDE_LABEL);
  assert.equal(s.replaced.join(), "mm_ramp_years,yield_dispersion");
  assert.equal(s.reason, "diagnostic");
});

test("the flag with nothing to override is refused", () => {
  assert.throws(() => settingsFor(undefined, "why"), /changes no setting/);
});

test("a --set pin on an assumption is an override, except scenario definitions and the start year", () => {
  const defs = new Set(["middle_max_units"]);
  const all = new Set(["middle_max_units", "mm_portland_rate_per_1000", "horizon_start_year", "seed"]);
  assert.deepEqual(overridingPins(["middle_max_units", "horizon_start_year", "not_an_assumption"], defs, all), []);
  assert.deepEqual(overridingPins(["mm_portland_rate_per_1000", "middle_max_units"], defs, all), ["mm_portland_rate_per_1000"]);
  assert.throws(() => settingsFor({ replaced: [], added: [], pinned: ["mm_portland_rate_per_1000"] }, undefined), /pinned with --set: mm_portland_rate_per_1000/);
});

test("D-253: case facts are not overrides; pending fields and settings still are; a fresh case never takes the flag", () => {
  const facts = new Set(["parking_spaces_required_per_unit"]);
  const s = settingsFor({ replaced: ["parking_spaces_required_per_unit"], added: [] }, undefined, "overlay", { facts });
  assert.deepEqual(s, { status: "production", case_facts: ["parking_spaces_required_per_unit"] });
  assert.throws(() => settingsFor({ replaced: ["parking_spaces_required_per_unit"], added: ["place_sf_only_share"] }, undefined, "overlay", { facts }), /D-253/);
  assert.throws(() => settingsFor({ replaced: ["yield_dispersion"], added: [] }, "why", "overlay", { facts, fresh: true }), /never allowed for a fresh case/);
  assert.throws(() => settingsFor(undefined, "why", "overlay", { fresh: true }), /never allowed for a fresh case/);
});

test("D-253: pending fields are not facts for their case", () => {
  const dir = mkdtempSync(join(tmpdir(), "classes-"));
  const f = join(dir, "classes.json");
  writeFileSync(f, JSON.stringify({ facts: { parking_spaces_required_per_unit: "x", zone_list: "y" }, ambiguous_pending_paul: { "parking_spaces_required_per_unit@case_b": "z", zone_list: "w" } }));
  assert.ok(factsFor("case_a", f).has("parking_spaces_required_per_unit"));
  assert.ok(!factsFor("case_b", f).has("parking_spaces_required_per_unit"));
  assert.ok(!factsFor(undefined, f).has("zone_list"));
  // D-255: the repository's classes are final (nothing pending); the single-family-only share is a setting.
  assert.ok(!factsFor("raleigh_missing_middle_2021").has("place_sf_only_share"));
  assert.ok(factsFor("grand_rapids_housing_now_2018").has("parking_spaces_required_per_unit"));
});
