/**
 * E-200 (D-441, model version 6): range scales for the current-law baseline. Checks that every published median is
 * freeze-5's, byte for byte; that the scenario draws stay freeze-5's; that the widened draws move each quantile exactly
 * as the registered rule moves a range end; that years still add to the five-year draw; that the state is widened from
 * its own draws; and that the condition multipliers carry the widened draws.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyConditions, range, runBaseline, widenDraws, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

function panel(): BaselineInput {
  const years = Array.from({ length: 15 }, (_, i) => 2006 + i);
  const shape = (base: number, amp: number) => years.map((_, i) => Math.max(0, Math.round(base * (1 + amp * Math.sin(i / 2)))));
  return { years, counties: [{ geoid: "10001", name: "A", units: shape(400, 0.4) }, { geoid: "10003", name: "B", units: shape(60, 0.6) }, { geoid: "10005", name: "C", units: shape(3, 1) }] };
}
const errs = Float64Array.from([-0.8, -0.3, 0, 0.2, 0.7]);
const settings = (over: Partial<BaselineSettings> = {}): BaselineSettings => ({
  horizonYears: 5, firstReportYear: 2021, fitWindowYears: 15, startLevelYears: 3, trendDamping: { value: 0, distribution: { type: "fixed" } }, shockCapLog: 0.8,
  persistence: { value: 0.5, distribution: { type: "uniform", min: 0.3, max: 0.7 } }, draws: 301, seed: 20261014, anchor: { weight: 1, poolingK: 0 },
  rangeErrors: () => errs, rangeIndependence: 1, ...over,
});
const e200 = { state: { lo: 1.6, hi: 1.2 }, county: () => ({ lo: 1.3, hi: 1 }) };
const L = (x: number) => Math.log1p(x);

test("E-200: medians and scenario draws are freeze-5's; county and state ends come from their own widened draws", () => {
  const f5 = runBaseline(panel(), settings(), { keepCountyDraws: true, keepCountyYearDraws: true });
  const a = runBaseline(panel(), settings({ e200 }), { keepCountyDraws: true, keepCountyYearDraws: true });
  assert.equal(a.state.total.p50, f5.state.total.p50);
  a.state.byYear.forEach((r, h) => assert.equal(r.p50, f5.state.byYear[h]!.p50));
  a.counties.forEach((c, i) => {
    assert.equal(c.total.p50, f5.counties[i]!.total.p50);
    c.byYear.forEach((r, h) => assert.equal(r.p50, f5.counties[i]!.byYear[h]!.p50));
  });
  assert.deepEqual(Array.from(a.stateTotalDraws), Array.from(f5.stateTotalDraws));
  a.countyYearDraws!.forEach((cy, i) => cy.forEach((yd, h) => assert.deepEqual(Array.from(yd), Array.from(f5.countyYearDraws![i]![h]!))));
  const w = a.e200!;
  assert.deepEqual([a.state.total.p10, a.state.total.p90], [range(w.stateTotalDraws).p10, range(w.stateTotalDraws).p90]);
  // the state is widened from its own freeze-5 sums, not summed from the widened counties
  assert.deepEqual(Array.from(w.stateTotalDraws), Array.from(widenDraws(f5.stateTotalDraws, [], e200.state).total));
  assert.ok(a.state.total.p10 < f5.state.total.p10 && a.state.total.p90 > f5.state.total.p90);
  // county hi = 1: the upper end stays freeze-5's
  a.counties.forEach((c, i) => assert.equal(c.total.p90, f5.counties[i]!.total.p90));
  assert.deepEqual(w.freeze3.state.total, f5.state.total);
});

test("E-200: widenDraws moves each draw as the rule moves a range end, keeps order, and years add to the five-year draw", () => {
  const total = Float64Array.from({ length: 101 }, (_, d) => 10 + d * 3);
  const years = [Float64Array.from(total, (x) => x * 0.4), Float64Array.from(total, (x) => x * 0.6)];
  const m = range(total).p50;
  const w = widenDraws(total, years, { lo: 2, hi: 1.5 });
  for (let d = 0; d < total.length; d++) {
    const k = total[d]! < m ? 2 : total[d]! > m ? 1.5 : 1;
    assert.ok(Math.abs(L(w.total[d]!) - (L(m) + k * (L(total[d]!) - L(m)))) < 1e-9 || w.total[d] === 0);
    assert.ok(Math.abs(w.years[0]![d]! + w.years[1]![d]! - w.total[d]!) < 1e-9);
    if (d) assert.ok(w.total[d]! >= w.total[d - 1]!);
  }
  assert.equal(range(w.total).p50, m);
  assert.throws(() => widenDraws(total, years, { lo: 0.9, hi: 1 }));
});

test("E-200: the condition multipliers carry the widened draws (state from its own widened draws)", () => {
  const a = runBaseline(panel(), settings({ e200 }), { keepCountyDraws: true, keepCountyYearDraws: true });
  const mult = a.years.map((_, h) => Float64Array.from({ length: 301 }, (_, d) => 1 + 0.01 * h + 0.0001 * d));
  const c = applyConditions(a, mult);
  const st = new Float64Array(301);
  a.e200!.stateYearDraws.forEach((yd, h) => yd.forEach((x, d) => (st[d]! += x * mult[h]![d]!)));
  assert.deepEqual([c.state.total.p10, c.state.total.p90], [range(st).p10, range(st).p90]);
  assert.equal(c.state.total.p50, range(c.stateTotalDraws).p50);
});
