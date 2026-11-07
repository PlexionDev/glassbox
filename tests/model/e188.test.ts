/**
 * E-188 freeze-4 candidate (D-326): the point rules C3, C4 and C5, the C2 two-level ranges with the C1 mapping, the
 * size bands, the seeded streams, and the equivalence of the settings path (runBaseline e188) with the back-test's
 * post-processing path. Synthetic inputs only; no permit data.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { e188UnlockProblem } from "../../cli/e188-unlock.ts";
import {
  anchorToMedian, calibrateDraws, calibrateDrawsTwoLevel, e188CountySeed, e188Point, e188StateSeed, E188_K, fnv1a, hashGeoid, interpSorted,
  momentumShift, pointC3, pullC5, runBaseline, seededPermutation, sizeBand, stateMomentum, stateShockDraws, windowPhase, type BaselineInput, type BaselineSettings,
} from "../../model/index.ts";

const close = (a: number, b: number, tol = 1e-9) => assert.ok(Math.abs(a - b) <= tol * Math.max(1, Math.abs(b)), `${a} vs ${b}`);

test("D-327 c5_gap state_demeaned: the pull uses the gap minus the state median; no normal still means no pull", () => {
  const x = { u14: { last1: 8, last3: 6, avg5: 5 }, u5: { last1: 20, last3: 10, avg5: 8 }, normal: 12, g: 0.1, k: 2, beta: -0.4 };
  const gap = Math.log1p(6) - Math.log1p(12);
  const p = e188Point({ ...x, gapOffset: 0.25 });
  close(p.f5u14, pullC5(p.f4u14, -0.4, gap - 0.25));
  close(e188Point({ ...x, gapOffset: gap }).median, p.f4u14 + p.f4u5); // a county at its state's median gap gets no pull
  close(e188Point({ ...x, gapOffset: 0 }).median, e188Point(x).median); // offset 0 = the registered raw gap
  close(e188Point({ ...x, normal: undefined, gapOffset: 0.25 }).median, p.f4u14 + p.f4u5);
});

test("C3: equal weights in log(x + 1) of 5 last1, 5 last3 and 5 avg5", () => {
  close(pointC3({ last1: 10, last3: 10, avg5: 10 }), 50);
  close(pointC3({ last1: 4, last3: 2, avg5: 1 }), Math.expm1((Math.log(21) + Math.log(11) + Math.log(6)) / 3));
  close(pointC3({ last1: 0, last3: 0, avg5: 0 }), 0);
});

test("C4: k fixed at 2 (years 1-5) and 2.5 (years 2-6); the shift floors at 0", () => {
  assert.deepEqual(E188_K, { y1_5: 2.0, y2_6: 2.5 });
  const g = stateMomentum(120, 100);
  close(g, Math.log(121 / 101));
  close(momentumShift(50, 2, g), 51 * Math.exp(2 * g) - 1);
  assert.equal(momentumShift(0, 2, -3), 0);
});

test("C5 applies to the 1-4 unit series only; no normal means no pull; variants switch one component off", () => {
  const x = { u14: { last1: 8, last3: 6, avg5: 5 }, u5: { last1: 20, last3: 10, avg5: 8 }, normal: 12, g: 0.1, k: 2, beta: -0.4 };
  const p = e188Point(x);
  const gap = Math.log1p(6) - Math.log1p(12);
  close(p.f5u14, pullC5(p.f4u14, -0.4, gap));
  close(p.median, p.f5u14 + p.f4u5);
  close(p.f4u5, momentumShift(pointC3(x.u5), 2, 0.1));
  close(e188Point({ ...x, normal: undefined }).median, p.f4u14 + p.f4u5);
  close(e188Point(x, "no_C3").f3u14, 30);
  close(e188Point(x, "no_C4").f4u14, pointC3(x.u14));
  close(e188Point(x, "no_C5").median, p.f4u14 + p.f4u5);
  assert.equal(e188Point(x, "no_C1").median, p.median);
  assert.equal(e188Point(x, "no_C2").median, p.median);
});

test("size bands by as-of five-year total, D-207 edges", () => {
  assert.deepEqual([0, 19.99, 20, 100, 100.5, 1000, 1000.5].map(sizeBand), [1, 1, 2, 2, 3, 3, 4]);
});

test("phase rule: bust if 3+ window years in 1990-1991 or 2006-2011, expansion if none, turn otherwise", () => {
  const p15 = (o: number) => windowPhase(o + 1, o + 5), p26 = (o: number) => windowPhase(o + 2, o + 6);
  assert.deepEqual([1995, 2000, 2001, 2002, 2003, 2004].map(p15), ["expansion", "expansion", "turn", "turn", "bust", "bust"]);
  assert.deepEqual([1995, 1999, 2000, 2001, 2002, 2004].map(p26), ["expansion", "expansion", "turn", "turn", "bust", "bust"]);
});

test("seeded streams: permutations are deterministic permutations; seeds follow the registered hash rule", () => {
  const a = seededPermutation(500, 7), b = seededPermutation(500, 7);
  assert.deepEqual(Array.from(a), Array.from(b));
  assert.deepEqual([...a].sort((x, y) => x - y), Array.from({ length: 500 }, (_, i) => i));
  assert.equal(e188StateSeed(20261014, "42", 2010), (20261014 ^ fnv1a("e188|S|42|2010")) >>> 0);
  assert.equal(e188CountySeed(20261014, "42003", 2010), (20261014 ^ fnv1a("e188|r|42003|2010")) >>> 0);
  assert.equal(fnv1a("42003"), hashGeoid("42003"));
});

test("state shock draws give back the pool's quantiles at (k + 0.5) / D", () => {
  const pool = Float64Array.from([-0.5, -0.2, 0, 0.1, 0.4]);
  const D = 1000;
  const S = Float64Array.from(stateShockDraws(pool, D, 3)).sort();
  for (const k of [0, 99, 499, 899, 999]) close(S[k]!, interpSorted(pool, (k + 0.5) / D));
});

test("C2 with C1: total = max(0, (M + 1) exp(S + r) - 1), year profile kept, zero draws spread over the years", () => {
  const D = 400, M = 3;
  const total = Float64Array.from({ length: D }, (_, d) => (d % 7 === 0 ? 0 : 1 + (d % 5)));
  const years = [Float64Array.from(total, (x) => x * 0.25), Float64Array.from(total, (x) => x * 0.75)];
  const S = Float64Array.from({ length: D }, (_, d) => -0.3 + 0.6 * (d / (D - 1)));
  const zero = Float64Array.from([0, 0, 0]);
  const before = Float64Array.from(total);
  calibrateDrawsTwoLevel(total, years, M, zero, S, 11);
  for (let d = 0; d < D; d++) {
    close(total[d]!, Math.max(0, (M + 1) * Math.exp(S[d]!) - 1));
    if (before[d]! > 0) close(years[1]![d]! / years[0]![d]!, 3);
    else { close(years[0]![d]!, total[d]! / 2); close(years[1]![d]!, total[d]! / 2); }
  }
  // no_C1 (multiplicative): M exp(S + r)
  const t2 = Float64Array.from(before), y2 = [Float64Array.from(before)];
  calibrateDrawsTwoLevel(t2, y2, M, zero, S, 11, "multiplicative");
  for (let d = 0; d < D; d++) close(t2[d]!, M * Math.exp(S[d]!));
  // a median of 0 gets a real range on the C1 mapping, [0, 0] on the multiplicative one
  const t0 = new Float64Array(D), y0 = [new Float64Array(D)];
  calibrateDrawsTwoLevel(t0, y0, 0, Float64Array.from([-0.5, 0, 0.5]), new Float64Array(D), 5);
  assert.ok(Math.max(...t0) > 0.5 && Math.min(...t0) === 0);
});

test("county residuals follow each county's own permutation; the state shock is shared by every county of the state", () => {
  const D = 2000;
  const S = stateShockDraws(Float64Array.from([-0.4, 0, 0.4]), D, e188StateSeed(1, "10", 2010));
  const r = Float64Array.from([-0.3, 0, 0.3]);
  const mk = () => ({ t: Float64Array.from({ length: D }, () => 1), y: [Float64Array.from({ length: D }, () => 1)] });
  const a = mk(), b = mk(), c = mk();
  calibrateDrawsTwoLevel(a.t, a.y, 10, r, S, e188CountySeed(1, "10001", 2010));
  calibrateDrawsTwoLevel(b.t, b.y, 10, r, S, e188CountySeed(1, "10003", 2010));
  calibrateDrawsTwoLevel(c.t, c.y, 10, Float64Array.from([0, 0, 0]), S, e188CountySeed(1, "10005", 2010));
  const corr = (x: Float64Array, y: Float64Array) => {
    const lx = Array.from(x, Math.log1p), ly = Array.from(y, Math.log1p);
    const mx = lx.reduce((s, v) => s + v, 0) / D, my = ly.reduce((s, v) => s + v, 0) / D;
    let sxy = 0, sxx = 0, syy = 0;
    for (let d = 0; d < D; d++) { sxy += (lx[d]! - mx) * (ly[d]! - my); sxx += (lx[d]! - mx) ** 2; syy += (ly[d]! - my) ** 2; }
    return sxy / Math.sqrt(sxx * syy);
  };
  // shared shock variance 0.4^2 * 2/3 against residual 0.3^2 * 2/3 each: expected correlation about 0.64
  const rho = corr(a.t, b.t);
  assert.ok(rho > 0.5 && rho < 0.75, `correlation ${rho}`);
  assert.ok(corr(c.t, Float64Array.from(S, (x) => (11) * Math.exp(x) - 1)) > 0.999);
});

test("anchorToMedian: the draws' median becomes M; a zero median gives M / H every year", () => {
  const t = Float64Array.from([1, 2, 3, 4, 5]), y = [Float64Array.from(t, (x) => x / 2), Float64Array.from(t, (x) => x / 2)];
  anchorToMedian(t, y, 30);
  close(Float64Array.from(t).sort()[2]!, 30);
  close(y[0]![4]! + y[1]![4]!, t[4]!);
  const z = new Float64Array(5), zy = [new Float64Array(5), new Float64Array(5)];
  anchorToMedian(z, zy, 8);
  assert.deepEqual(Array.from(z), [8, 8, 8, 8, 8]);
  assert.deepEqual(Array.from(zy[0]!), [4, 4, 4, 4, 4]);
});

function panel(): BaselineInput {
  const years = Array.from({ length: 15 }, (_, i) => 2006 + i);
  const shape = (base: number, amp: number) => years.map((_, i) => Math.max(0, Math.round(base * (1 + amp * Math.sin(i / 2)))));
  return { years, counties: [{ geoid: "10001", name: "A", units: shape(400, 0.4) }, { geoid: "10003", name: "B", units: shape(60, 0.6) }, { geoid: "10005", name: "C", units: shape(3, 1) }] };
}
const settings = (over: Partial<BaselineSettings> = {}): BaselineSettings => ({
  horizonYears: 5, firstReportYear: 2021, fitWindowYears: 15, startLevelYears: 3, trendDamping: { value: 0, distribution: { type: "fixed" } }, shockCapLog: 0.8,
  persistence: { value: 0.5, distribution: { type: "uniform", min: 0.3, max: 0.7 } }, draws: 300, seed: 20261014, anchor: { weight: 1, poolingK: 0 }, ...over,
});

test("freeze-3 path: runBaseline with rangeErrors equals the back-test's simulate-then-calibrate path (--e188 leaves freeze-3 unchanged)", () => {
  const errs = Float64Array.from([-0.8, -0.3, 0, 0.2, 0.7]);
  const a = runBaseline(panel(), settings({ rangeErrors: () => errs, rangeIndependence: 1 }), { keepCountyDraws: true, keepCountyYearDraws: true });
  const b = runBaseline(panel(), settings(), { keepCountyDraws: true, keepCountyYearDraws: true });
  b.counties.forEach((c, i) => calibrateDraws(b.countyTotalDraws![i]!, b.countyYearDraws![i]!, errs, 1, (20261014 ^ hashGeoid(c.geoid)) >>> 0));
  a.countyTotalDraws!.forEach((t, i) => assert.deepEqual(Array.from(t), Array.from(b.countyTotalDraws![i]!)));
});

test("E-188 settings path (runBaseline e188) equals the back-test's post-processing path, county by county", () => {
  const M: Record<string, number> = { "10001": 1900, "10003": 260, "10005": 0 };
  const rq = Float64Array.from([-0.6, -0.2, 0, 0.3, 0.9]);
  const S = stateShockDraws(Float64Array.from([-0.5, -0.1, 0, 0.2, 0.6]), 300, e188StateSeed(20261014, "10", 2020));
  const a = runBaseline(panel(), settings({ e188: { pointRule: "e188", rangeModel: "two_level", origin: 2020, median: (g) => M[g]!, residualQ: () => rq, stateShock: S } }), { keepCountyDraws: true });
  const b = runBaseline(panel(), settings(), { keepCountyDraws: true, keepCountyYearDraws: true });
  b.counties.forEach((c, i) => {
    anchorToMedian(b.countyTotalDraws![i]!, b.countyYearDraws![i]!, M[c.geoid]!);
    calibrateDrawsTwoLevel(b.countyTotalDraws![i]!, b.countyYearDraws![i]!, M[c.geoid]!, rq, S, e188CountySeed(20261014, c.geoid, 2020));
  });
  a.countyTotalDraws!.forEach((t, i) => assert.deepEqual(Array.from(t), Array.from(b.countyTotalDraws![i]!)));
  // the state total is the per-draw sum of the county draws
  const sum = new Float64Array(300);
  for (const t of a.countyTotalDraws!) for (let d = 0; d < 300; d++) sum[d]! += t[d]!;
  for (let d = 0; d < 300; d++) close(a.stateTotalDraws[d]!, sum[d]!, 1e-9);
  // the default (no e188) path is the freeze-3 path, unchanged
  const c = runBaseline(panel(), settings(), { keepCountyDraws: true });
  c.countyTotalDraws!.forEach((t, i) => assert.notDeepEqual(Array.from(t), Array.from(a.countyTotalDraws![i]!)));
});

// Post-score (D-332): the committed unlock names the scoring merge, so outside that commit the reader refuses with the reason
// cli/e188-unlock.ts gives for this checkout (before the score it was "does not exist"). The reason must be non-null.
const UNLOCK_REASON = e188UnlockProblem(process.cwd());
assert.ok(UNLOCK_REASON, "the E-188 unlock must not be valid in this checkout");
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const REFUSED = new RegExp(`held-out confirmation set \\(E-188, D-324\\): not run or scored here, on any data folder \\(refused: ${esc(UNLOCK_REASON)}\\)`);

test("refusing reader: the back-test refuses a confirmation origin without the E-188 scoring unlock", () => {
  const p = spawnSync("node", ["cli/baseline-backtest.ts", "--origins", "2000", "--out", "outputs/e188_refusal_test.json"], { encoding: "utf8" });
  assert.notEqual(p.status, 0);
  assert.match(p.stderr, REFUSED);
});

test("refusing reader (D-328): an as-of data folder, a place geography or an origin before 1995 does not bypass the refusal", () => {
  // data/asof/ca_adu_2017 holds county years 1990-2015; the refusal comes before any file is read, so nothing is computed.
  for (const args of [["--data-dir", "data/asof/ca_adu_2017", "--origins", "2000"], ["--data-dir", "data/asof/ca_adu_2017", "--origins", "2010,1999"],
    ["--data-dir", "data/asof/ca_adu_2017", "--origins", "1994"], ["--data-dir", "data/asof/ca_adu_2017", "--origins", "2001", "--geography", "place"],
    ["--data-dir", "data/asof/houston_lot_size_2013", "--origins", "2001,2003,2005,2006"]]) {
    const p = spawnSync("node", ["cli/baseline-backtest.ts", ...args, "--out", "outputs/e188_refusal_test.json"], { encoding: "utf8" });
    assert.notEqual(p.status, 0, args.join(" "));
    assert.match(p.stderr, REFUSED, args.join(" "));
  }
});
