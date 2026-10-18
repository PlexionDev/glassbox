/**
 * E-120 metro-first structure (model/src/metroFirst.ts): aggregation, shares, allocation consistency and noise.
 * Synthetic inputs only; runs offline.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  allocateToCounties, allocationShares, buildGroups, fitPoolingK, runBaseline, runMetroFirst, scaleGroupDraws, shareErrors,
  type BaselineInput, type BaselineSettings, type ShareRow,
} from "../../model/index.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);
const wobble = (base: number, growth: number, ph = 0) => years.map((_, i) => Math.round(base * (1 + growth) ** i * (1 + 0.15 * Math.sin(i * 1.7 + ph))));
const input: BaselineInput = {
  years,
  counties: [
    { geoid: "99001", name: "Core", units: wobble(1000, 0.02) },
    { geoid: "99003", name: "Suburb", units: wobble(400, 0.05, 1) },
    { geoid: "99005", name: "Rural A", units: wobble(12, -0.02, 2) },
    { geoid: "99007", name: "Rural B", units: wobble(30, 0, 3) },
    { geoid: "99009", name: "Empty", units: years.map(() => 0) },
  ],
};
const groupOf = (g: string) => (g === "99001" || g === "99003" ? "M1|99" : "R|99");
const s: BaselineSettings = {
  horizonYears: 5, fitWindowYears: 15, startLevelYears: 3, trendDamping: { value: 0, distribution: { type: "fixed" } },
  shockCapLog: 0.8, draws: 1000, seed: 11,
};

test("aggregates sum their counties year by year", () => {
  const g = buildGroups(input, groupOf);
  assert.deepEqual(g.input.counties.map((c) => c.geoid), ["M1|99", "R|99"]);
  assert.deepEqual(g.members, [[0, 1], [2, 3, 4]]);
  years.forEach((_, t) => assert.equal(g.input.counties[0]!.units[t], input.counties[0]!.units[t]! + input.counties[1]!.units[t]!));
});

test("shares sum to 1; k = 0 gives recent shares; large k moves small counties to their long-run share", () => {
  const recent = [100, 10, 0], longRun = [80, 20, 5];
  const s0 = allocationShares(recent, longRun, 3, 0);
  assert.ok(Math.abs(s0.reduce((a, b) => a + b, 0) - 1) < 1e-12);
  assert.ok(Math.abs(s0[0]! - 100 / 110) < 1e-12 && s0[2] === 0);
  const sk = allocationShares(recent, longRun, 3, 1e9);
  [80 / 105, 20 / 105, 5 / 105].forEach((x, i) => assert.ok(Math.abs(sk[i]! - x) < 1e-6));
  // A county without recent permits takes its long-run share at any k > 0 (lambda = 1).
  assert.ok(allocationShares(recent, longRun, 3, 1)[2]! > 0);
  // No permits at all in the group: equal shares.
  assert.deepEqual(allocationShares([0, 0], [0, 0], 3, 5), [0.5, 0.5]);
});

test("county draws add up to the aggregate draws exactly; state total is the aggregates' sum", () => {
  const g = buildGroups(input, groupOf);
  const run = runBaseline(g.input, s, { keepCountyYearDraws: true });
  const errs = Float64Array.from([-0.5, -0.2, 0, 0.2, 0.5]);
  const r = allocateToCounties(input, g, run, s, { poolingK: 50, shareErrors: () => errs });
  for (const [j, mem] of g.members.entries()) for (let h = 0; h < 5; h++) for (let d = 0; d < s.draws; d += 97) {
    const sum = mem.reduce((a, i) => a + r.countyYearDraws![i]![h]![d]!, 0);
    assert.ok(Math.abs(sum - run.countyYearDraws![j]![h]![d]!) < 1e-6 * (1 + sum));
  }
  assert.deepEqual(r.stateTotalDraws, run.stateTotalDraws);
  for (const c of r.counties) assert.ok(c.total.p10 <= c.total.p50 && c.total.p50 <= c.total.p90);
  assert.equal(r.counties.find((c) => c.geoid === "99009")!.total.p90, 0); // no permits in 15 years: nothing allocated
});

test("share noise widens a multi-county aggregate's counties and leaves a one-county aggregate alone", () => {
  const g2 = (x: string) => (x === "99001" ? "M1|99" : "R|99");
  const errs = Float64Array.from([-0.6, -0.3, 0, 0.3, 0.6]);
  const quiet = runMetroFirst(input, g2, s, { poolingK: 0 });
  const noisy = runMetroFirst(input, g2, s, { poolingK: 0, shareErrors: () => errs });
  const w = (r: typeof quiet, i: number) => Math.log((r.counties[i]!.total.p90 + 1) / (r.counties[i]!.total.p10 + 1));
  assert.ok(w(noisy, 2) > w(quiet, 2) + 0.1, "a small county of the remainder gets wider");
  assert.ok(w(noisy, 1) >= w(quiet, 1) - 1e-9, "the dominant county (renormalised) is not narrowed");
  assert.deepEqual(noisy.counties[0]!.total, quiet.counties[0]!.total, "a one-county aggregate has no share noise");
  // Deterministic.
  assert.deepEqual(runMetroFirst(input, g2, s, { poolingK: 0, shareErrors: () => errs }).stateTotalDraws, noisy.stateTotalDraws);
});

test("one-county aggregates with no share noise reproduce runBaseline", () => {
  const solo = runMetroFirst(input, (x) => `M${x}|99`, s, { poolingK: 100 });
  const base = runBaseline(input, s);
  solo.counties.forEach((c, i) => assert.deepEqual(c.total, base.counties[i]!.total));
});

test("share errors and the k fit: the fit picks the k with the smallest mean absolute error", () => {
  const rows: ShareRow[] = [];
  // Small counties revert to their long-run share: k > 0 must win.
  for (let g = 0; g < 30; g++) {
    rows.push({ group: `g${g}`, recent: 100, longRun: 100, actual: 500, groupActual: 600 });
    rows.push({ group: `g${g}`, recent: 2, longRun: 20, actual: 100, groupActual: 600 });
  }
  const fit = fitPoolingK(rows, 3, [0, 1, 10, 100, 1000]);
  assert.ok(fit.k >= 100, JSON.stringify(fit));
  const e0 = shareErrors(rows, 3, 0), ek = shareErrors(rows, 3, fit.k);
  const mae = (e: number[]) => e.reduce((a, x) => a + Math.abs(x), 0) / e.length;
  assert.ok(mae(ek) < mae(e0));
  assert.equal(e0.length, rows.length);
});

test("share errors come back in the order of the rows, even with groups interleaved", () => {
  const rows: ShareRow[] = [
    { group: "a", recent: 10, longRun: 10, actual: 50, groupActual: 100 },
    { group: "b", recent: 1, longRun: 1, actual: 9, groupActual: 10 },
    { group: "a", recent: 10, longRun: 10, actual: 50, groupActual: 100 },
    { group: "b", recent: 1, longRun: 1, actual: 1, groupActual: 10 },
  ];
  const e = shareErrors(rows, 3, 0);
  assert.ok(Math.abs(e[0]!) < 1e-12 && Math.abs(e[2]!) < 1e-12, "group a: shares exact");
  assert.ok(Math.abs(e[1]! - Math.log(10 / 6)) < 1e-12 && Math.abs(e[3]! - Math.log(2 / 6)) < 1e-12, "group b rows keep their own errors");
});

test("E-137 scaleGroupDraws: one state aggregate's median set to the target, relative spread kept, counties still add up", () => {
  const g = buildGroups(input, () => "S|99");
  const run = runBaseline(g.input, s, { keepCountyYearDraws: true });
  const before = run.counties[0]!.total;
  const target = 2 * before.p50;
  scaleGroupDraws(run, 0, target);
  const after = run.counties[0]!.total;
  assert.ok(Math.abs(after.p50 / target - 1) < 1e-9);
  assert.ok(Math.abs(after.p90 / after.p10 - before.p90 / before.p10) < 1e-9);
  assert.equal(run.state.total.p50, after.p50);
  const res = allocateToCounties(input, g, run, s, { poolingK: 0 });
  for (let d = 0; d < 50; d++) {
    const sum = res.countyTotalDraws!.reduce((a, c) => a + c[d]!, 0);
    assert.ok(Math.abs(sum - run.stateTotalDraws[d]!) < 1e-6 * Math.max(1, sum));
  }
});
