/** Baseline v1: mean reversion (persistence ρ) and economic conditions. */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  applyConditions,
  conditionMultipliers,
  estimatePersistence,
  makeRng,
  runBaseline,
  type BaselineInput,
  type BaselineSettings,
} from "../../model/index.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);

/** Synthetic counties whose log permits follow an AR(1) around a flat trend with known ρ. */
function ar1Input(rho: number, counties = 60, seed = 1): BaselineInput {
  const rng = makeRng(seed);
  const normal = () => Math.sqrt(-2 * Math.log(1 - rng())) * Math.cos(2 * Math.PI * rng());
  return {
    years,
    counties: Array.from({ length: counties }, (_, c) => {
      let x = 0;
      const units = years.map(() => { x = rho * x + 0.2 * normal(); return Math.round(Math.expm1(Math.log1p(800) + x)); });
      return { geoid: String(c), name: `C${c}`, units };
    }),
  };
}

const settings: BaselineSettings = {
  horizonYears: 5, firstReportYear: 2027, fitWindowYears: 15, startLevelYears: 3,
  trendDamping: { value: 0, distribution: { type: "fixed" } }, shockCapLog: 0.8, draws: 4000, seed: 3,
};

test("persistence estimate recovers ρ from a synthetic panel (within sampling error)", () => {
  for (const rho of [0.3, 0.6, 0.9]) {
    const e = estimatePersistence(ar1Input(rho, 60, 21), 15);
    assert.ok(Math.abs(e.rho - rho) < 0.15, `true ${rho}, estimated ${e.rho.toFixed(2)}`);
    assert.ok(e.rho > e.raw, "bias correction raises the raw short-panel estimate");
  }
});

test("ρ = 1 reproduces the v0 random walk exactly; lower ρ narrows the range", () => {
  const inp = ar1Input(0.6);
  const v0 = runBaseline(inp, settings);
  const rw = runBaseline(inp, { ...settings, persistence: { value: 1, distribution: { type: "fixed" } } });
  assert.deepEqual(rw.state, v0.state);
  const ar = runBaseline(inp, { ...settings, persistence: { value: 0.5, distribution: { type: "fixed" } } });
  const width = (r: typeof ar) => r.state.byYear[4]!.p90 - r.state.byYear[4]!.p10;
  assert.ok(width(ar) < width(rw));
});

test("with mean reversion, shocks still average out in homes", () => {
  const inp = ar1Input(0.6, 1, 9);
  const r = runBaseline(inp, { ...settings, draws: 20000, persistence: { value: 0.5, distribution: { type: "fixed" } } }, { keepCountyDraws: true });
  const draws = r.countyTotalDraws![0]!;
  const meanPerYear = draws.reduce((s, v) => s + v, 0) / draws.length / 5;
  assert.ok(Math.abs(meanPerYear / r.counties[0]!.recentAnnualMean - 1) < 0.03);
});

const D = 500;
const flat = (x: number) => new Float64Array(D).fill(x);
const cond = (shift: number, drift: number) => ({ treasuryStart: 0.04, treasuryPath: [0, 1, 2, 3, 4].map(() => 0.04 + shift), costToValueDrift: drift, yearsToFirstReport: 3 });
const draws = { shareNow: flat(0.45), sigma: flat(0.35), premium: flat(0.035), passThrough: flat(0.5) };

test("conditions: unchanged rates and costs leave the baseline unchanged", () => {
  for (const m of conditionMultipliers(cond(0, 0), draws)) assert.ok(m.every((x) => Math.abs(x - 1) < 1e-12));
});

test("invariant: higher rates or faster cost growth never raise production; lower never reduce it", () => {
  const rng = makeRng(4);
  for (let i = 0; i < 500; i++) {
    const s = rng() * 0.02, g = rng() * 0.03;
    for (const m of conditionMultipliers(cond(s, 0), draws)) assert.ok(m.every((x) => x <= 1 + 1e-12));
    for (const m of conditionMultipliers(cond(-s, 0), draws)) assert.ok(m.every((x) => x >= 1 - 1e-12));
    for (const m of conditionMultipliers(cond(0, g), draws)) assert.ok(m.every((x) => x <= 1 + 1e-12));
  }
  // Cost drift compounds: later years are squeezed more.
  const m = conditionMultipliers(cond(0, 0.02), draws);
  assert.ok(m[4]![0]! < m[0]![0]!);
  // Zero pass-through: rate changes do nothing.
  for (const x of conditionMultipliers(cond(0.01, 0), { ...draws, passThrough: flat(0) })) assert.ok(Math.abs(x[0]! - 1) < 1e-12);
});

test("applyConditions multiplies every county-year draw and keeps counties summing to the state", () => {
  const b = runBaseline(ar1Input(0.5, 3), { ...settings, draws: D }, { keepCountyYearDraws: true });
  const half = Array.from({ length: 5 }, () => flat(0.5));
  const c = applyConditions(b, half);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(c.stateTotalDraws[d]! - 0.5 * b.stateTotalDraws[d]!) < 1e-6);
  const sum = c.countyYearDraws!.reduce((s, cy) => s + cy.reduce((t, yd) => t + yd[0]!, 0), 0);
  assert.ok(Math.abs(sum - c.stateTotalDraws[0]!) < 1e-6);
});
