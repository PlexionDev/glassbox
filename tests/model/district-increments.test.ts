// D-205: per-district increments (cli/district-increments.ts).
import { strict as assert } from "node:assert";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { districtIncrements, outsidePlaceShares, type Shares } from "../../cli/district-increments.ts";

const D = 4;
const yd = (...v: number[]) => [Float64Array.from(v)]; // one year, D draws
// Two counties: A (no excluded place), B (holds excluded place P). Lower districts: 1 = all A, 2 = half of B (wholly inside P), 3 = other half of B.
const shares: Shares = {
  lower: [{ district: "1", parts: [{ county: "A", share: 1 }] }, { district: "2", parts: [{ county: "B", share: 0.5 }] }, { district: "3", parts: [{ county: "B", share: 0.5 }] }],
  upper: [{ district: "9", parts: [{ county: "A", share: 1 }, { county: "B", share: 1 }] }],
};
const outside = { lower: new Map([["B", new Map([["3", 1]])]]), upper: new Map([["B", new Map([["9", 1]])]]) };
const exclude = [{ place: "P", county: "B" }];
const scen = (id: string, applies: boolean) => ({ id, exclusionApplies: applies, counties: [{ geoid: "A" }, { geoid: "B" }],
  countyYearDraws: [yd(10, 20, 30, 40), yd(4, 8, 12, 16)] });
const base = { lower: new Map([["1", Float64Array.from([-5, -5, -5, -5])], ["2", Float64Array.from([-1, -2, -3, -4])], ["3", Float64Array.from([0, 0, 0, 0])]]), upper: new Map() };

test("allocation: exclusion zeroes districts wholly inside the place, TOD keeps ACS shares, districts add to the state per draw", () => {
  const out = districtIncrements({ shares, outside, exclude, scenarios: [scen("adu_benchmark", true), scen("tod_benchmark", false)], draws: D, baselineBalance2031: base }) as any;
  const row = (id: string) => out.lower.find((r: any) => r.district === id);
  assert.equal(row("2").homes_added_five_year.adu_benchmark.reached, false);
  assert.equal(row("2").homes_added_five_year.adu_benchmark.homes_added_five_year, null);
  assert.equal(row("3").homes_added_five_year.adu_benchmark.reached, true);
  assert.equal(row("2").homes_added_five_year.tod_benchmark.reached, true, "TOD is not reached by the exclusion: ACS shares");
  assert.deepEqual(out.checks.districts_not_reached, { "lower:adu_benchmark": ["2"] });
  for (const k of ["lower:adu_benchmark", "lower:tod_benchmark", "upper:adu_benchmark", "upper:tod_benchmark"]) assert.equal(out.checks.districts_sum_to_state_per_draw[k], true, k);
  // district 3 gets all of B under the exclusion; balance with = current law + increment
  const inc = row("3").homes_added_five_year.adu_benchmark.homes_added_five_year;
  assert.equal(inc.p50 >= 8 && inc.p50 <= 12, true);
  const bal = row("3").balance_2027_2031;
  assert.deepEqual(bal.current_law, { p10: 0, p50: 0, p90: 0 });
  assert.deepEqual(bal.adu_benchmark, inc);
  assert.equal(out.decision, "D-205");
});

test("the per-draw sum check fails when shares do not cover a county", () => {
  const partial: Shares = { lower: [{ district: "1", parts: [{ county: "A", share: 0.5 }] }], upper: [{ district: "9", parts: [{ county: "A", share: 1 }, { county: "B", share: 1 }] }] };
  const out = districtIncrements({ shares: partial, outside: { lower: new Map(), upper: new Map() }, exclude: [], scenarios: [scen("adu_benchmark", true)], draws: D }) as any;
  assert.equal(out.checks.districts_sum_to_state_per_draw["lower:adu_benchmark"], false);
  assert.equal(out.checks.districts_sum_to_state_per_draw["upper:adu_benchmark"], true);
});

const BLOCKS = "data/processed/districts/sld_block_assignment.parquet";
test("outside-place shares: Philadelphia leaves no district outside; Allegheny's shares outside Pittsburgh sum to one", { skip: !existsSync(BLOCKS) && "no block assignment" }, async () => {
  const o = await outsidePlaceShares("data/processed", [{ place: "4260000", county: "42101" }, { place: "4261000", county: "42003" }]);
  for (const ch of ["lower", "upper"] as const) {
    assert.equal([...(o[ch].get("42101")?.values() ?? [])].reduce((a, b) => a + b, 0), 0);
    assert.ok(Math.abs([...o[ch].get("42003")!.values()].reduce((a, b) => a + b, 0) - 1) < 1e-9);
  }
});
