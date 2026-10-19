/**
 * G3 annual-median-holding small-count shape (E-165, D-221), synthetic data: every year's median and the five-year
 * median are held bit for bit; widths follow the annual size; years add to the total; deterministic.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyAnnualDispersion } from "../../model/g3/dispersion.ts";
import { normalInv } from "../../model/src/normal.ts";
import { makeRng } from "../../model/src/rng.ts";
import { quantile, range } from "../../model/src/stats.ts";

const D = 1000, H = 5;

function draws(median: number, sd: number, seed: number, zeroShare = 0): { total: Float64Array; years: Float64Array[] } {
  const rng = makeRng(seed);
  const years = Array.from({ length: H }, () => new Float64Array(D));
  const total = new Float64Array(D);
  for (let d = 0; d < D; d++) {
    const common = normalInv(Math.min(1 - 1e-9, Math.max(1e-9, rng())));
    for (let h = 0; h < H; h++) {
      const own = normalInv(Math.min(1 - 1e-9, Math.max(1e-9, rng())));
      const v = rng() < zeroShare ? 0 : (median / H) * Math.exp(sd * (0.7 * common + 0.3 * own));
      years[h]![d] = Math.round(v * 1000) / 1000;
      total[d]! += years[h]![d]!;
    }
  }
  return { total, years };
}
const sorted = (x: Float64Array) => Float64Array.from(x).sort();
const p50 = (x: Float64Array) => range(x).p50;
const upperMid = (x: Float64Array) => sorted(x)[Math.floor(D / 2)]!;

test("every year's median and the five-year median held bit for bit, for several sizes and medians", () => {
  for (const [m, sd, r] of [[12, 0.6, 0.5], [12, 0.6, 5], [40, 0.4, 1.5], [8, 0.9, 0.8]] as const) {
    const { total, years } = draws(m, sd, 7, 0.1);
    const yp = years.map(p50), yu = years.map(upperMid), tp = p50(total), tu = upperMid(total);
    applyAnnualDispersion(total, years, Array(H).fill(r));
    assert.equal(p50(total), tp);
    assert.equal(upperMid(total), tu);
    years.forEach((y, h) => { assert.equal(p50(y), yp[h]); assert.equal(upperMid(y), yu[h]); });
    for (let d = 0; d < D; d++) {
      const s = years.reduce((a, y) => a + y[d]!, 0);
      assert.ok(Math.abs(s - total[d]!) <= 1e-9 * Math.max(1, total[d]!));
      for (const y of years) assert.ok(y[d]! >= 0);
    }
  }
});

test("a smaller annual size gives wider annual ranges; size can differ by year", () => {
  const a = draws(15, 0.3, 11), b = draws(15, 0.3, 11);
  applyAnnualDispersion(a.total, a.years, Array(H).fill(5));
  applyAnnualDispersion(b.total, b.years, Array(H).fill(0.7));
  const w = (y: Float64Array) => { const s = sorted(y); return quantile(s, 0.9) - quantile(s, 0.1); };
  for (let h = 0; h < H; h++) assert.ok(w(b.years[h]!) > w(a.years[h]!), `year ${h + 1}`);
  const c = draws(15, 0.3, 11);
  applyAnnualDispersion(c.total, c.years, [5, 3, 2, 1.2, 0.7]);
  assert.ok(w(c.years[4]!) > w(c.years[0]!));
});

test("a year whose median is below 0.5 is left as is; deterministic; bad sizes refused", () => {
  const z = draws(2, 0.5, 3, 0.7);
  const before = z.years.map((y) => Float64Array.from(y));
  const res = applyAnnualDispersion(z.total, z.years, Array(H).fill(1));
  let skipped = 0;
  z.years.forEach((y, h) => { if (p50(before[h]!) < 0.5) { skipped++; assert.deepEqual(Array.from(y), Array.from(before[h]!)); } });
  assert.ok(skipped > 0, "the synthetic county should have years with a median below 0.5");
  assert.equal(typeof res.changed, "boolean");
  const a = draws(20, 0.5, 5), b = draws(20, 0.5, 5);
  applyAnnualDispersion(a.total, a.years, [1, 1, 1, 1, 1]);
  applyAnnualDispersion(b.total, b.years, [1, 1, 1, 1, 1]);
  assert.deepEqual(Array.from(a.total), Array.from(b.total));
  assert.throws(() => applyAnnualDispersion(a.total, a.years, [1, 1]));
  assert.throws(() => applyAnnualDispersion(a.total, a.years, [1, 1, 0, 1, 1]));
});

test("the five-year middle draws keep the champion's years exactly; odd draw counts hold too", () => {
  const { total, years } = draws(12, 0.7, 19, 0.05);
  const order = Array.from({ length: D }, (_, i) => i).sort((a, b) => total[a]! - total[b]! || a - b);
  const mids = [order[Math.floor((D - 1) / 2)]!, order[Math.floor(D / 2)]!];
  const before = mids.map((d) => years.map((y) => y[d]!));
  applyAnnualDispersion(total, years, Array(H).fill(0.6));
  mids.forEach((d, k) => assert.deepEqual(years.map((y) => y[d]!), before[k]));
  const odd = draws(12, 0.7, 23);
  const t = odd.total.slice(0, 999), ys = odd.years.map((y) => y.slice(0, 999));
  const tp = range(t).p50, yp = ys.map(p50);
  applyAnnualDispersion(t, ys, Array(H).fill(0.6));
  assert.equal(range(t).p50, tp);
  ys.forEach((y, h) => assert.equal(p50(y), yp[h]));
});
