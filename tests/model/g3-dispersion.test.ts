/**
 * G3 (D-212) synthetic-data tests for model/g3/dispersion.ts (not wired into any run): the five-year median is held
 * bit for bit, the draws keep their order, and each range shape behaves as designed (log widths, small-count
 * negative binomial with a zero mass, horizon tilt narrow early and wide late with totals unchanged).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyDispersion, nbMeanForMedian, nbQuantile } from "../../model/g3/dispersion.ts";
import { normalInv } from "../../model/src/normal.ts";
import { makeRng } from "../../model/src/rng.ts";
import { quantile, range } from "../../model/src/stats.ts";

const D = 1000, H = 5;

/** Synthetic champion draws: lognormal yearly values around a median path, correlated across years. */
function draws(median: number, sd: number, seed: number): { total: Float64Array; years: Float64Array[] } {
  const rng = makeRng(seed);
  const years = Array.from({ length: H }, () => new Float64Array(D));
  const total = new Float64Array(D);
  for (let d = 0; d < D; d++) {
    const common = normalInv(Math.min(1 - 1e-9, Math.max(1e-9, rng())));
    for (let h = 0; h < H; h++) {
      const own = normalInv(Math.min(1 - 1e-9, Math.max(1e-9, rng())));
      years[h]![d] = (median / H) * Math.exp(sd * (0.8 * common + 0.2 * own) * Math.sqrt(h + 1));
      total[d]! += years[h]![d]!;
    }
  }
  return { total, years };
}

const sortedOf = (x: Float64Array) => Float64Array.from(x).sort();
const logWidth = (x: Float64Array, a: number, b: number) => { const s = sortedOf(x); return Math.log(quantile(s, b) / quantile(s, a)); };

test("log shape: five-year median bit for bit, order kept (ties allowed where targets are clipped at the middle draws), widths follow sigma up and down", () => {
  for (const [up, down] of [[0.2, 0.2], [0.9, 0.4], [0.05, 1.2]] as const) {
    const { total, years } = draws(500, 0.4, 7);
    const before = Float64Array.from(total);
    const p50 = range(total).p50, upperMid = sortedOf(total)[Math.floor(D / 2)]!;
    const rankBefore = Array.from({ length: D }, (_, i) => i).sort((a, b) => before[a]! - before[b]! || a - b);
    applyDispersion(total, years, { shape: "log", sigmaUp: up, sigmaDown: down });
    assert.equal(range(total).p50, p50);
    assert.equal(sortedOf(total)[Math.floor(D / 2)], upperMid);
    for (let k = 1; k < D; k++) assert.ok(total[rankBefore[k]!]! >= total[rankBefore[k - 1]!]!, "a draw changed places");
    const s = sortedOf(total), M = quantile(s, 0.5);
    // upper and lower half widths match the targets (draw grid: u = (k + 0.5) / D)
    assert.ok(Math.abs(Math.log(quantile(s, 0.9) / M) - up * normalInv(0.9)) < 0.01 + 0.002 * up);
    assert.ok(Math.abs(Math.log(M / quantile(s, 0.1)) - down * normalInv(0.9)) < 0.01 + 0.002 * down);
    for (let d = 0; d < D; d++) {
      const sum = years.reduce((a, y) => a + y[d]!, 0);
      assert.ok(Math.abs(sum - total[d]!) <= 1e-9 * Math.max(1, total[d]!));
    }
  }
});

test("horizon tilt: totals unchanged, year 1 narrower and year 5 wider, years still add to the total", () => {
  const a = draws(500, 0.4, 11), b = draws(500, 0.4, 11);
  applyDispersion(a.total, a.years, { shape: "log", sigmaUp: 0.5, sigmaDown: 0.5 });
  applyDispersion(b.total, b.years, { shape: "log", sigmaUp: 0.5, sigmaDown: 0.5, theta: [-0.3, -0.15, 0, 0.15, 0.3] });
  assert.deepEqual(Array.from(b.total), Array.from(a.total));
  assert.equal(range(b.total).p50, range(a.total).p50);
  assert.ok(logWidth(b.years[0]!, 0.1, 0.9) < logWidth(a.years[0]!, 0.1, 0.9) - 0.05);
  assert.ok(logWidth(b.years[4]!, 0.1, 0.9) > logWidth(a.years[4]!, 0.1, 0.9) + 0.05);
  // the tilt itself adds growth: each year-on-year width step is larger than without it
  const wa = a.years.map((y) => logWidth(y, 0.1, 0.9)), wb = b.years.map((y) => logWidth(y, 0.1, 0.9));
  for (let h = 1; h < H; h++) assert.ok(wb[h]! - wb[h - 1]! > wa[h]! - wa[h - 1]!, `year ${h + 1}`);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(b.years.reduce((s, y) => s + y[d]!, 0) - b.total[d]!) <= 1e-9 * Math.max(1, b.total[d]!));
});

test("negative binomial small-count shape: median held, zero mass as the count model gives, wider for smaller size", () => {
  for (const m of [3, 8, 15]) {
    const widths: number[] = [];
    for (const r of [0.8, 3]) {
      const { total, years } = draws(m, 0.6, 3);
      const p50 = range(total).p50;
      applyDispersion(total, years, { shape: "nb", size: r });
      assert.equal(range(total).p50, p50);
      const mu = nbMeanForMedian(p50, r);
      assert.ok(Math.abs(nbQuantile(0.5, mu, r) - p50) < 1e-6);
      const p0 = Math.pow(r / (r + mu), r);
      const zeros = Array.from(total).filter((x) => x === 0).length / D;
      assert.ok(Math.abs(zeros - p0) <= 1 / D + 1e-12, `zeros ${zeros} vs P(0) ${p0}`);
      for (let d = 0; d < D; d++) {
        assert.ok(total[d]! >= 0);
        if (total[d] === 0) for (const y of years) assert.equal(y[d], 0);
      }
      const s = sortedOf(total);
      widths.push(quantile(s, 0.9) - quantile(s, 0.1));
    }
    assert.ok(widths[0]! > widths[1]!, `size 0.8 should be wider than size 3 at median ${m}`);
  }
});

test("a county with a median below 0.5 is left unchanged (upper tail kept); deterministic", () => {
  for (const shape of ["nb", "log"] as const) {
    const total = new Float64Array(D), years = Array.from({ length: H }, () => new Float64Array(D));
    for (let d = 0; d < D; d++) if (d % 3 === 0) { total[d] = 2 + (d % 7); years[0]![d] = total[d]!; }
    const before = Float64Array.from(total), beforeYears = years.map((y) => Float64Array.from(y));
    const res = applyDispersion(total, years, { shape, size: 1, sigmaUp: 1, sigmaDown: 1 });
    assert.equal(res.changed, false);
    assert.deepEqual(Array.from(total), Array.from(before));
    assert.deepEqual(years.map((y) => Array.from(y)), beforeYears.map((y) => Array.from(y)));
    assert.ok(range(total).p90 > 0);
  }
  assert.throws(() => nbMeanForMedian(0.3, 2));
  const a = draws(200, 0.5, 5), b = draws(200, 0.5, 5);
  applyDispersion(a.total, a.years, { shape: "log", sigmaUp: 0.6, sigmaDown: 0.3, theta: [-0.2, -0.1, 0, 0.1, 0.2] });
  applyDispersion(b.total, b.years, { shape: "log", sigmaUp: 0.6, sigmaDown: 0.3, theta: [-0.2, -0.1, 0, 0.1, 0.2] });
  assert.deepEqual(Array.from(a.total), Array.from(b.total));
  assert.deepEqual(a.years.map((y) => Array.from(y)), b.years.map((y) => Array.from(y)));
});

test("refuses bad parameters", () => {
  const { total, years } = draws(100, 0.3, 1);
  assert.throws(() => applyDispersion(total, years, { shape: "nb" }));
  assert.throws(() => applyDispersion(total, years, { shape: "log", sigmaUp: -1, sigmaDown: 0.2 }));
  assert.throws(() => applyDispersion(total, years, { shape: "log", sigmaUp: 0.2, sigmaDown: 0.2, theta: [0, 0] }));
});

test("downturn stress (scenario only): widens the downside only, median held, 1 = no change", () => {
  const base = draws(400, 0.4, 21), one = draws(400, 0.4, 21), st = draws(400, 0.4, 21);
  const prm = { shape: "log" as const, sigmaUp: 0.4, sigmaDown: 0.4 };
  applyDispersion(base.total, base.years, prm);
  applyDispersion(one.total, one.years, { ...prm, downturnStress: 1 });
  applyDispersion(st.total, st.years, { ...prm, downturnStress: 1.25 });
  assert.deepEqual(Array.from(one.total), Array.from(base.total));
  assert.equal(range(st.total).p50, range(base.total).p50);
  const s0 = sortedOf(base.total), s1 = sortedOf(st.total);
  assert.ok(Math.abs(Math.log(quantile(s1, 0.9) / quantile(s0, 0.9))) < 1e-12);
  assert.ok(quantile(s1, 0.1) < quantile(s0, 0.1));
  const M = quantile(s0, 0.5);
  assert.ok(Math.abs(Math.log(M / quantile(s1, 0.1)) / Math.log(M / quantile(s0, 0.1)) - 1.25) < 0.01);
  assert.throws(() => applyDispersion(draws(400, 0.4, 1).total, draws(400, 0.4, 1).years, { ...prm, downturnStress: 0.8 }));
  assert.throws(() => applyDispersion(draws(400, 0.4, 1).total, draws(400, 0.4, 1).years, { ...prm, downturnStress: Infinity }));
  assert.throws(() => applyDispersion(draws(8, 0.4, 1).total, draws(8, 0.4, 1).years, { shape: "nb", size: 2, downturnStress: 1.25 }));
});
