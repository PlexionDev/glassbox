/** Federal LIHTC expansion line (E-116): closed form, timing, determinism, non-negativity, components, bad inputs refused. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { lihtcDraws, range, splitByShare, type LihtcState } from "../../model/index.ts";

const years = [2027, 2028, 2029, 2030, 2031];
const lag = (k: number) => Array.from({ length: 7 }, (_, i) => (i === k ? 1 : 0));
const base: LihtcState = {
  addedCreditsPerYear: 4_000_000, lnCreditsPerHome2025: Math.log(20_000), lnCreditsPerHomeSd: 0.2, growth: 0.03, growthSd: 0.01,
  lag9: [0.05, 0.25, 0.4, 0.2, 0.06, 0.03, 0.01], lag4: [0.1, 0.3, 0.4, 0.15, 0.03, 0.01, 0.01], bondHomesPerYear: 500,
  bondUptake: { min: 0, mode: 0.15, max: 0.5 },
};

test("closed form with no spread and a two-year lag: homes in t = credits ÷ c(t − 2)", () => {
  const s: LihtcState = { ...base, lnCreditsPerHomeSd: 0, growthSd: 0, lag9: lag(2), bondHomesPerYear: 0 };
  const r = lihtcDraws(s, years, 5, 1);
  years.forEach((t, i) => {
    const want = t - 2 >= 2026 ? 4_000_000 / (20_000 * Math.exp(0.03 * (t - 2 - 2025))) : 0;
    for (const x of r.byYear[i]!) assert.ok(Math.abs(x - want) < 1e-6, `${t}: ${x} vs ${want}`);
  });
  // 2027 gets nothing with a two-year lag (allocations start in 2026).
  assert.ok(r.byYear[0]!.every((x) => x === 0));
});

test("bond component ramps by the cumulative lag shares and is zero with no uptake", () => {
  const s: LihtcState = { ...base, addedCreditsPerYear: 0, bondUptake: { min: 0.2, mode: 0.2, max: 0.2 }, lag4: lag(1) };
  const r = lihtcDraws(s, years, 3, 2);
  // 2027 = lag 1 from 2026: full flow 500 × 0.2 from then on.
  for (let i = 0; i < years.length; i++) for (const x of r.byYear[i]!) assert.ok(Math.abs(x - 100) < 1e-9);
  assert.ok(r.ninePercent.every((x) => x === 0));
  const none = lihtcDraws({ ...base, bondUptake: { min: 0, mode: 0, max: 0 } }, years, 50, 3);
  assert.ok(none.bondTest.every((x) => x === 0));
});

test("a lag of six years or more counts once, not every later year", () => {
  const s: LihtcState = { ...base, lnCreditsPerHomeSd: 0, growthSd: 0, growth: 0, lag9: lag(6), bondHomesPerYear: 0 };
  const r = lihtcDraws(s, [2032, 2033], 2, 1);
  assert.ok(Math.abs(r.byYear[0]![0]! - 200) < 1e-9 && Math.abs(r.byYear[1]![0]! - 200) < 1e-9);
});

test("same seed gives the same draws; another seed differs; never negative; totals add up", () => {
  const a = lihtcDraws(base, years, 2000, 7), b = lihtcDraws(base, years, 2000, 7), c = lihtcDraws(base, years, 2000, 8);
  assert.deepEqual(a.total, b.total);
  assert.notDeepEqual(a.total, c.total);
  for (let d = 0; d < 2000; d++) {
    const sum = a.byYear.reduce((t, y) => t + y[d]!, 0);
    assert.ok(Math.abs(sum - a.total[d]!) < 1e-6 && Math.abs(a.ninePercent[d]! + a.bondTest[d]! - a.total[d]!) < 1e-6 && a.total[d]! >= 0);
  }
  const r = range(a.total);
  assert.ok(r.p10 < r.p50 && r.p50 < r.p90);
  const parts = splitByShare(a.total, [0.5, 0.25, 0.25]);
  for (let d = 0; d < 20; d++) assert.ok(Math.abs(parts.reduce((t, p) => t + p[d]!, 0) - a.total[d]!) < 1e-6);
});

test("more credits never give fewer homes; higher credits per home never give more", () => {
  const a = lihtcDraws(base, years, 300, 5), more = lihtcDraws({ ...base, addedCreditsPerYear: 5_000_000 }, years, 300, 5);
  const dearer = lihtcDraws({ ...base, lnCreditsPerHome2025: Math.log(25_000) }, years, 300, 5);
  for (let d = 0; d < 300; d++) assert.ok(more.total[d]! >= a.total[d]! - 1e-9 && dearer.total[d]! <= a.total[d]! + 1e-9);
});

test("bad inputs refused", () => {
  assert.throws(() => lihtcDraws({ ...base, lag9: [0.5, 0.5] }, years, 5, 1));
  assert.throws(() => lihtcDraws({ ...base, lag4: [0.5, 0.6, 0, 0, 0, 0, 0] }, years, 5, 1));
  assert.throws(() => lihtcDraws({ ...base, bondUptake: { min: 0.3, mode: 0.2, max: 0.5 } }, years, 5, 1));
  assert.throws(() => lihtcDraws({ ...base, addedCreditsPerYear: -1 }, years, 5, 1));
});
