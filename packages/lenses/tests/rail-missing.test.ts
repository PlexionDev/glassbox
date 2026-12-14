// Paul's ruling (2026-11-30, item 2): a block the run publishes with no transit figure (rail stop data missing) has no
// homes figure and no district places in the lens impact; the reason is carried instead.
import assert from "node:assert/strict";
import { test } from "node:test";
import { publicImpact } from "../src/impact.ts";

const NA = "Not available yet: rail stop data missing";

test("lens impact: no homes figure and no district places for a block the run publishes with no figure", () => {
  const run = { state_fips: "42", baseline: { five_year_total: { p10: 1, p50: 2, p90: 3 } },
    scenarios: [{ scenario: "tod_benchmark", not_available: NA, increment_vs_baseline: { by_year: null, five_year_total: null }, counties: [], limits: [NA] }],
    district_increments: { lower: [{ district: "001", homes_added_five_year: { tod_benchmark: { reached: false, homes_added_five_year: null, not_available: NA } } }] } };
  const imp = publicImpact(run as never, { id: "pa.tod_benchmark", run: "pa", block: "tod_benchmark", kind: "scenario", label: "Transit-area benchmark", product: "midrise" } as never,
    { lenses: [] } as never);
  assert.equal(imp.homes_added, null);
  assert.equal(imp.not_available, NA);
  assert.equal(imp.districts, null);
});

// D-544 (states lane, group 2): a state whose run has no transit figure anywhere (Ohio, D-448) still loads as lens input;
// only the scenario's figures may be null, and a missing figure elsewhere is still refused.
test("run-file schema: a scenario with no figure (null) is accepted; a null baseline is not", async () => {
  const { validate } = await import("../src/jsonschema.ts");
  const { SCHEMAS } = await import("../src/inputs.ts");
  const ok = { state_fips: "39", baseline: { five_year_total: { p10: 1, p50: 2, p90: 3 } },
    scenarios: [{ scenario: "tod_benchmark", not_available: NA, increment_vs_baseline: { by_year: null, five_year_total: null },
      counties: [{ geoid: "39001", five_year_total: null, not_available: NA }] }] };
  const errs = validate(SCHEMAS.run as never, ok).filter((e: string) => /five_year_total/.test(e));
  assert.deepEqual(errs, []);
  const bad = { ...ok, baseline: { five_year_total: null } };
  assert.ok(validate(SCHEMAS.run as never, bad).some((e: string) => /baseline\/five_year_total/.test(e)));
});
