/**
 * Baseline model: economic invariants (CLAUDE.md §4.6) and behaviour on
 * small synthetic inputs. Runs offline (tests/model/no-network.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { napkinCheck, runBaseline, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);
const wobble = (base: number, growth: number) =>
  years.map((_, i) => Math.round(base * (1 + growth) ** i * (1 + 0.15 * Math.sin(i * 1.7))));

const input: BaselineInput = {
  years,
  counties: [
    { geoid: "99001", name: "Steady", units: wobble(1000, 0) },
    { geoid: "99003", name: "Growing", units: wobble(400, 0.04) },
    { geoid: "99005", name: "Small", units: wobble(12, -0.02) },
    { geoid: "99007", name: "Empty", units: years.map(() => 0) },
  ],
};

const settings: BaselineSettings = {
  horizonYears: 5,
  fitWindowYears: 15,
  startLevelYears: 3,
  trendDamping: { value: 0.5, distribution: { type: "uniform", min: 0, max: 1 } },
  draws: 2000,
  seed: 7,
};

test("same seed gives identical results; a different seed differs", () => {
  const a = runBaseline(input, settings);
  const b = runBaseline(input, settings);
  assert.deepEqual(a.state, b.state);
  assert.deepEqual(a.stateTotalDraws, b.stateTotalDraws);
  const c = runBaseline(input, { ...settings, seed: 8 });
  assert.notDeepEqual(a.stateTotalDraws, c.stateTotalDraws);
});

test("P10 ≤ P50 ≤ P90 everywhere", () => {
  const r = runBaseline(input, settings);
  for (const x of [r.state.total, ...r.state.byYear, ...r.counties.flatMap((c) => [c.total, ...c.byYear])]) {
    assert.ok(x.p10 <= x.p50 && x.p50 <= x.p90, JSON.stringify(x));
  }
});

test("counties sum to the state in every draw", () => {
  const r = runBaseline(input, settings, { keepCountyDraws: true });
  const counties = r.countyTotalDraws!;
  for (let d = 0; d < settings.draws; d++) {
    const sum = counties.reduce((s, c) => s + c[d]!, 0);
    assert.ok(Math.abs(sum - r.stateTotalDraws[d]!) < 1e-6 * Math.max(1, sum));
  }
});

test("a county with no permits stays at zero; no draw is negative", () => {
  const r = runBaseline(input, settings, { keepCountyDraws: true });
  const empty = r.counties.findIndex((c) => c.name === "Empty");
  assert.deepEqual(r.counties[empty]!.total, { p10: 0, p50: 0, p90: 0 });
  for (const c of r.countyTotalDraws!) assert.ok(c.every((v) => v >= 0));
});

test("result does not depend on county order", () => {
  const a = runBaseline(input, settings);
  const b = runBaseline({ years, counties: [...input.counties].reverse() }, settings);
  assert.ok(Math.abs(a.state.total.p50 - b.state.total.p50) < 1e-6 * a.state.total.p50);
});

test("flat history with no trend forecasts about the recent pace", () => {
  const flat: BaselineInput = { years, counties: [{ geoid: "1", name: "Flat", units: years.map(() => 500) }] };
  const r = runBaseline(flat, { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } } });
  for (const y of r.state.byYear) assert.equal(Math.round(y.p50), 500);
});

test("shocks average out in homes: with no trend the mean path stays near the start level", () => {
  const r = runBaseline(input, { ...settings, draws: 20000, trendDamping: { value: 0, distribution: { type: "fixed" } } }, { keepCountyDraws: true });
  const steady = r.counties.findIndex((c) => c.name === "Steady");
  const draws = r.countyTotalDraws![steady]!;
  const meanPerYear = draws.reduce((s, v) => s + v, 0) / draws.length / settings.horizonYears;
  const start = r.counties[steady]!.recentAnnualMean;
  assert.ok(Math.abs(meanPerYear / start - 1) < 0.03, `mean ${meanPerYear} vs start ${start}`);
});

test("more trend damping never raises the median for a growing county", () => {
  const g = { years, counties: [input.counties[1]!] };
  const full = runBaseline(g, { ...settings, trendDamping: { value: 1, distribution: { type: "fixed" } } });
  const none = runBaseline(g, { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } } });
  assert.ok(full.state.total.p50 > none.state.total.p50);
});

test("forecast years follow the last year of history", () => {
  assert.deepEqual(runBaseline(input, settings).years, [2026, 2027, 2028, 2029, 2030]);
});

test("napkin check flags a forecast far from the recent pace", () => {
  const r = runBaseline(input, settings);
  assert.equal(napkinCheck(r).ok, true);
  assert.equal(napkinCheck({ ...r, state: { ...r.state, recentAnnualMean: r.state.recentAnnualMean / 10 } }).ok, false);
});

test("bad inputs are rejected", () => {
  assert.throws(() => runBaseline({ years: [2020, 2022], counties: [] }, settings), /consecutive/);
  assert.throws(() => runBaseline({ years, counties: [{ geoid: "x", name: "x", units: [1] }] }, settings), /values/);
  assert.throws(() => runBaseline({ years, counties: [{ geoid: "x", name: "x", units: years.map(() => -1) }] }, settings), /≥ 0/);
  assert.throws(() => runBaseline(input, { ...settings, fitWindowYears: 40 }), /fitWindowYears/);
});
