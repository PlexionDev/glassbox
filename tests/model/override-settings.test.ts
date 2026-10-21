// D-252: a retrocast cannot silently pick up override settings (cli/override-settings.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { OVERRIDE_LABEL, overridingPins, settingsFor } from "../../cli/override-settings.ts";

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
