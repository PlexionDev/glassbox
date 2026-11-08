/**
 * D-336 (Paul, 2026-11-07, "Adopt register"): freeze-3's medians with the E-188 range layer. Checks that every median a
 * run publishes is freeze-3's, byte for byte; that the scenario draws stay freeze-3's; that the range draws are the E-188
 * C2 draws centred on freeze-3's county medians; that the condition multipliers carry both draw sets; and that the
 * production pools file has the shape cli/run.ts reads.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { anchorToMedian, applyConditions, calibrateDrawsTwoLevel, e188CountySeed, range, runBaseline, stateShockDraws, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

function panel(): BaselineInput {
  const years = Array.from({ length: 15 }, (_, i) => 2006 + i);
  const shape = (base: number, amp: number) => years.map((_, i) => Math.max(0, Math.round(base * (1 + amp * Math.sin(i / 2)))));
  return { years, counties: [{ geoid: "10001", name: "A", units: shape(400, 0.4) }, { geoid: "10003", name: "B", units: shape(60, 0.6) }, { geoid: "10005", name: "C", units: shape(3, 1) }] };
}
const errs = Float64Array.from([-0.8, -0.3, 0, 0.2, 0.7]);
const settings = (over: Partial<BaselineSettings> = {}): BaselineSettings => ({
  horizonYears: 5, firstReportYear: 2021, fitWindowYears: 15, startLevelYears: 3, trendDamping: { value: 0, distribution: { type: "fixed" } }, shockCapLog: 0.8,
  persistence: { value: 0.5, distribution: { type: "uniform", min: 0.3, max: 0.7 } }, draws: 300, seed: 20261014, anchor: { weight: 1, poolingK: 0 },
  rangeErrors: () => errs, rangeIndependence: 1, ...over,
});
const rq = Float64Array.from([-1, -0.4, 0, 0.3, 0.9]);
const S = stateShockDraws(Float64Array.from([-0.6, -0.2, 0, 0.1, 0.5]), 300, 77);
const d336 = { origin: 2020, residualQ: () => rq, stateShock: S };

test("D-336, D-341: every median is freeze-3's; county ranges come from the D-336 draws; state ranges stay freeze-3's, byte for byte", () => {
  const f3 = runBaseline(panel(), settings(), { keepCountyDraws: true, keepCountyYearDraws: true });
  const a = runBaseline(panel(), settings({ d336 }), { keepCountyDraws: true, keepCountyYearDraws: true });
  assert.equal(a.state.total.p50, f3.state.total.p50);
  a.state.byYear.forEach((r, h) => assert.equal(r.p50, f3.state.byYear[h]!.p50));
  a.counties.forEach((c, i) => {
    assert.equal(c.total.p50, f3.counties[i]!.total.p50);
    c.byYear.forEach((r, h) => assert.equal(r.p50, f3.counties[i]!.byYear[h]!.p50));
  });
  // the scenario draws are freeze-3's
  assert.deepEqual(Array.from(a.stateTotalDraws), Array.from(f3.stateTotalDraws));
  a.countyYearDraws!.forEach((cy, i) => cy.forEach((yd, h) => assert.deepEqual(Array.from(yd), Array.from(f3.countyYearDraws![i]![h]!))));
  // county ends are the D-336 draws' own quantiles; the state's ranges are freeze-3's (D-341)
  const alt = a.d336!;
  a.counties.forEach((c, i) => assert.deepEqual([c.total.p10, c.total.p90], [range(alt.countyTotalDraws![i]!).p10, range(alt.countyTotalDraws![i]!).p90]));
  assert.notEqual(a.counties[0]!.total.p90, f3.counties[0]!.total.p90);
  assert.deepEqual(a.state, f3.state);
  // the freeze-3 ranges are kept for the comparison
  assert.deepEqual(alt.freeze3.state.total, f3.state.total);
});

test("D-336: the range draws are E-188's C2 draws on freeze-3's county median (anchor to M, then the two-level map)", () => {
  const f3 = runBaseline(panel(), settings(), { keepCountyDraws: true, keepCountyYearDraws: true });
  const raw = runBaseline(panel(), settings({ rangeErrors: undefined }), { keepCountyDraws: true, keepCountyYearDraws: true });
  const a = runBaseline(panel(), settings({ d336 }), { keepCountyDraws: true, keepCountyYearDraws: true });
  raw.counties.forEach((c, i) => {
    const t = Float64Array.from(raw.countyTotalDraws![i]!), y = raw.countyYearDraws![i]!.map((x) => Float64Array.from(x));
    const M = f3.counties[i]!.total.p50;
    anchorToMedian(t, y, M);
    calibrateDrawsTwoLevel(t, y, M, rq, S, e188CountySeed(20261014, c.geoid, 2020));
    assert.deepEqual(Array.from(a.d336!.countyTotalDraws![i]!), Array.from(t));
  });
});

test("D-336: conditions carry both draw sets and keep freeze-3's medians; P10 <= P50 <= P90", () => {
  const a = runBaseline(panel(), settings({ d336 }), { keepCountyYearDraws: true });
  const f3 = runBaseline(panel(), settings(), { keepCountyYearDraws: true });
  const mult = Array.from({ length: 5 }, (_, h) => Float64Array.from({ length: 300 }, (_, d) => 0.9 + 0.001 * ((d + h) % 50)));
  const c = applyConditions(a, mult), c3 = applyConditions(f3, mult);
  assert.equal(c.state.total.p50, c3.state.total.p50);
  c.counties.forEach((k, i) => assert.equal(k.total.p50, c3.counties[i]!.total.p50));
  assert.deepEqual(c.state, c3.state); // D-341: state ranges stay freeze-3's
  for (const r of [c.state.total, ...c.state.byYear, ...c.counties.map((k) => k.total)]) assert.ok(r.p10 <= r.p50 && r.p50 <= r.p90);
});

test("D-336: d336 and e188 are alternatives", () => {
  assert.throws(() => runBaseline(panel(), settings({ d336, e188: { pointRule: "e188", rangeModel: "two_level", origin: 2020, median: () => 1, residualQ: () => rq, stateShock: S } })), /alternatives/);
});

test("D-336 production pools: the shape cli/run.ts reads", { skip: !existsSync("validation/baseline_range_errors_d336.json") }, () => {
  const pf = JSON.parse(readFileSync("validation/baseline_range_errors_d336.json", "utf8"));
  assert.equal(pf.decision, "D-336");
  assert.equal(pf.window, "h2_6");
  assert.equal(pf.last_data_year, 2025);
  assert.equal(pf.state_splice, "ratio_1993");
  assert.equal(pf.state_regime, "last3_vs_normal");
  for (const t of ["rural", "suburban", "urban"]) for (const b of [1, 2, 3, 4]) assert.ok(pf.county_pools.pools[pf.county_pools.resolve[`${t}|${b}`]].length >= 200);
  assert.ok(Object.keys(pf.state_pick).length === 51);
  for (const [, p] of Object.entries(pf.state_pick)) assert.ok(p === "all" || pf.state_pool_regime[p as string]);
  assert.equal(pf.label, "County ranges: D-336 (adopted after the E-188 result, not independently confirmed; being tested on 2026 county permits, E-189). State ranges: freeze-3.");
});
