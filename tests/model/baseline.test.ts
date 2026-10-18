/**
 * Baseline model: economic invariants (CLAUDE.md §4.6) and behaviour on
 * small synthetic inputs. Runs offline (tests/model/no-network.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { alignCounties, countyFlags, napkinCheck, runBaseline, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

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
  shockCapLog: 0.8,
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

test("forecast years follow the last year of history by default", () => {
  const r = runBaseline(input, settings);
  assert.deepEqual(r.years, [2026, 2027, 2028, 2029, 2030]);
  assert.deepEqual(r.bridgeYears, []);
});

test("a later start simulates bridge years without reporting them (D-019)", () => {
  const r = runBaseline(input, { ...settings, firstReportYear: 2027 });
  assert.deepEqual(r.years, [2027, 2028, 2029, 2030, 2031]);
  assert.deepEqual(r.bridgeYears, [2026]);
  assert.equal(r.state.byYear.length, 5);
  // Flat history, no trend: the bridge year changes nothing on average.
  const flat = { years, counties: [{ geoid: "1", name: "Flat", units: years.map(() => 500) }] };
  const f = runBaseline(flat, { ...settings, firstReportYear: 2027, trendDamping: { value: 0, distribution: { type: "fixed" } } });
  for (const y of f.state.byYear) assert.equal(Math.round(y.p50), 500);
  assert.throws(() => runBaseline(input, { ...settings, firstReportYear: 2025 }), /firstReportYear/);
  assert.throws(() => runBaseline(input, { ...settings, firstReportYear: 2030 }), /firstReportYear/);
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

test("a county missing a year is excluded and reported, never zero-filled", () => {
  // Review finding: Connecticut's 2022 county → planning-region switch left
  // county-years with no record; zero-filling collapsed the forecast to ~160 homes.
  const recs = [
    ...years.map((year) => ({ geoid: "1", name: "Whole", year, units: 100 })),
    ...years.filter((y) => y < 2022).map((year) => ({ geoid: "2", name: "Old county", year, units: 5000 })),
    ...years.filter((y) => y >= 2022).map((year) => ({ geoid: "3", name: "New region", year, units: 5000 })),
    { geoid: "4", name: "Null year", year: 2020, units: null },
    ...years.filter((y) => y !== 2020).map((year) => ({ geoid: "4", name: "Null year", year, units: 50 })),
  ];
  const { input: aligned, excluded } = alignCounties(recs, 15);
  assert.deepEqual(aligned.counties.map((c) => c.geoid), ["1"]);
  assert.deepEqual(excluded.map((e) => e.geoid), ["2", "3", "4"]);
  assert.deepEqual(excluded.find((e) => e.geoid === "4")!.missingYears, [2020]);
  assert.equal(aligned.years.length, 15);
  // Years before the fit window may be missing without excluding the county.
  const late = alignCounties(recs.filter((r) => !(r.geoid === "1" && r.year === 2010)), 15);
  assert.ok(late.input.counties.some((c) => c.geoid === "1"));
});

test("one huge surge does not set a county's whole range (shock cap)", () => {
  const base = years.map((_, i) => 3000 + 300 * Math.sin(i));
  const surge = base.map((u, i) => (years[i] === 2021 ? 25000 : u));
  const run = (units: number[], cap: number) =>
    runBaseline({ years, counties: [{ geoid: "p", name: "P", units }] }, { ...settings, shockCapLog: cap }).state.total;
  const capped = run(surge, 0.8);
  const uncapped = run(surge, 50);
  assert.ok(capped.p90 - capped.p10 < uncapped.p90 - uncapped.p10);
  assert.throws(() => run(base, 0), /shockCapLog/);
});

test("damping fades the trend over the horizon (φ^h)", () => {
  const grow = { years, counties: [{ geoid: "g", name: "G", units: years.map((_, i) => Math.round(100 * 1.1 ** i)) }] };
  const at = (phi: number) => runBaseline(grow, { ...settings, trendDamping: { value: phi, distribution: { type: "fixed" } } }).state.byYear.map((r) => r.p50);
  const half = at(0.5);
  const full = at(1);
  // With φ = 0.5 the yearly increase shrinks; with φ = 1 it holds steady (~10%).
  assert.ok(half[4]! / half[3]! < half[1]! / half[0]!);
  assert.ok(Math.abs(full[4]! / full[3]! - 1.1) < 0.02);
});

test("county review flags catch a county far from its recent pace", () => {
  const r = runBaseline(input, settings);
  assert.deepEqual(countyFlags(r), []);
  const odd = { ...r, counties: r.counties.map((c, i) => (i === 0 ? { ...c, recentAnnualMean: c.recentAnnualMean * 10 } : c)) };
  assert.deepEqual(countyFlags(odd).map((f) => f.geoid), ["99001"]);
});

test("centre median (E-062): each county's median five-year total equals the recent level × horizon at φ = 0; widths kept", () => {
  const s: BaselineSettings = { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } }, persistence: { value: 0.6, distribution: { type: "fixed" } } };
  const mean = runBaseline(input, s, { keepCountyDraws: true });
  const med = runBaseline(input, { ...s, centre: "median" }, { keepCountyDraws: true });
  for (const [i, c] of med.counties.entries()) {
    const target = c.recentAnnualMean * s.horizonYears;
    const m = Float64Array.from(med.countyTotalDraws![i]!).sort()[Math.floor(s.draws / 2)]!;
    assert.ok(Math.abs(m - target) <= 1e-9 * Math.max(1, target), `${c.geoid}: median ${m} vs ${target}`);
    // One factor per county: the p90/p10 ratio is unchanged.
    const a = mean.counties[i]!.total, b = c.total;
    if (a.p10 > 0) assert.ok(Math.abs(b.p90 / b.p10 - a.p90 / a.p10) < 1e-9 * (a.p90 / a.p10));
    if (target > 0) assert.ok(mean.counties[i]!.total.p50 < target, "mean-centred median sits below the recent level");
  }
});

test("anchor (E-105): weight 0, k 0, no drift leaves every draw unchanged", () => {
  const s: BaselineSettings = { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } } };
  const a = runBaseline(input, s, { keepCountyDraws: true });
  const b = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0 } }, { keepCountyDraws: true });
  for (const [i, t] of a.countyTotalDraws!.entries()) for (let d = 0; d < s.draws; d++) assert.ok(Math.abs(b.countyTotalDraws![i]![d]! - t[d]!) <= 1e-9 * Math.max(1, t[d]!));
});

test("anchor (E-105): weight 1 moves the median onto the recent level (+1 offsets); one factor per county", () => {
  const s: BaselineSettings = { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } }, persistence: { value: 0.6, distribution: { type: "fixed" } } };
  const a = runBaseline(input, s, { keepCountyDraws: true });
  const b = runBaseline(input, { ...s, anchor: { weight: 1, poolingK: 0 } }, { keepCountyDraws: true });
  for (const [i, c] of b.counties.entries()) {
    const m0 = Float64Array.from(a.countyTotalDraws![i]!).sort()[Math.floor(s.draws / 2)]!;
    if (m0 <= 0) { assert.deepEqual([...b.countyTotalDraws![i]!], [...a.countyTotalDraws![i]!], "zero median left as simulated"); continue; }
    const target = c.recentAnnualMean * s.horizonYears;
    const m = Float64Array.from(b.countyTotalDraws![i]!).sort()[Math.floor(s.draws / 2)]!;
    assert.ok(Math.abs(m - m0 * (target + 1) / (m0 + 1)) <= 1e-6 * target, `${c.geoid}: median ${m}`);
    const r0 = a.counties[i]!.total, r1 = c.total;
    assert.ok(Math.abs(r1.p90 / r1.p10 - r0.p90 / r0.p10) < 1e-9 * (r0.p90 / r0.p10));
  }
});

test("anchor (E-105): share pooling moves counties toward their long-run share; drift raises later years more", () => {
  const s: BaselineSettings = { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } } };
  const a = runBaseline(input, s);
  const b = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 1e9 } });
  // Growing county: recent share above its 15-year share, so pooling lowers it; the steady county gains.
  assert.ok(b.counties[1]!.total.p50 < a.counties[1]!.total.p50);
  assert.ok(b.counties[0]!.total.p50 > a.counties[0]!.total.p50);
  const g = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0, drift: () => 0.05 } });
  const ratio = (h: number) => g.counties[0]!.byYear[h]!.p50 / a.counties[0]!.byYear[h]!.p50;
  assert.ok(Math.abs(ratio(0) - Math.exp(0.05)) < 1e-6 && Math.abs(ratio(4) - Math.exp(0.25)) < 1e-6);
  assert.throws(() => runBaseline(input, { ...s, centre: "median", anchor: { weight: 1, poolingK: 0 } }));
});

test("anchor drift shape (E-143): a flat level shift for the first maxYears years after the data, none after", () => {
  const s: BaselineSettings = { ...settings, trendDamping: { value: 0, distribution: { type: "fixed" } } };
  const a = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0 } });
  const g = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0, drift: () => 0.05, driftShape: { kind: "level", maxYears: 3 } } });
  const ratio = (h: number) => g.counties[0]!.byYear[h]!.p50 / a.counties[0]!.byYear[h]!.p50;
  for (const h of [0, 1, 2]) assert.ok(Math.abs(ratio(h) - Math.exp(0.05)) < 1e-6);
  for (const h of [3, 4]) assert.ok(Math.abs(ratio(h) - 1) < 1e-9);
});

test("anchor drift shape (E-143): with a bridge year (headline case) years s = 2..5 are shifted and s = 6 is not", () => {
  const s: BaselineSettings = { ...settings, firstReportYear: years.at(-1)! + 2, trendDamping: { value: 0, distribution: { type: "fixed" } } };
  const a = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0 } });
  const g = runBaseline(input, { ...s, anchor: { weight: 0, poolingK: 0, drift: () => 0.05, driftShape: { kind: "level", maxYears: 5 } } });
  const ratio = (h: number) => g.counties[0]!.byYear[h]!.p50 / a.counties[0]!.byYear[h]!.p50;
  for (const h of [0, 1, 2, 3]) assert.ok(Math.abs(ratio(h) - Math.exp(0.05)) < 1e-6);
  assert.ok(Math.abs(ratio(4) - 1) < 1e-9);
});
