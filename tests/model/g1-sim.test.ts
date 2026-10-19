/**
 * G1 simulator prototype (D-209, E-155): synthetic data only. Calendar alignment (bridge year with observed quarters),
 * reproducibility, within-draw sums, pool alignment and missing residuals, common random numbers, scenario paths,
 * damping, partial pooling, the damping-rate estimator and its bootstrap SE, and origin safety.
 * Runs offline (tests/model/no-network.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { crnUniform, dampingWeight, estimatePhi, nationalGrowth, originSafe, partialPool, periodYears, phiBootstrapSe, simulate, type SimOptions } from "../../cli/g1-sim.ts";
import { OPTIONS, arSeries, gauss, syntheticParams } from "../../cli/g1-feasibility.ts";

const { params } = syntheticParams(3, 12);
const opts: SimOptions = { ...OPTIONS, draws: 300 };
const med = (x: Float64Array) => Float64Array.from(x).sort()[Math.floor(x.length / 2)]!;

test("calendar alignment: year 0 is the bridge year and holds its observed quarters, for 0 to 3 observed quarters", () => {
  for (const k of [0, 1, 2, 3] as const) {
    const p = syntheticParams(2, 4, 11, k).params;
    // Zero shocks and a flat path: every quarter equals exp(y0 + seasonal), so each year is the same known total.
    p.national.e = p.national.e.map(() => 0); p.national.g0 = 0;
    for (const s of p.states) { s.e = s.e.map(() => 0); s.u0 = 0; s.calib = 0; for (const c of s.counties) c.eta = c.eta.map(() => 0); }
    const r = simulate(p, { ...opts, draws: 2, observedQuarters: k });
    const s = p.states[1]!;
    const full = s.seasonal.reduce((a, f) => a + Math.exp(s.y0 + f), 0);
    const st = r.stateAnnual.get(s.id)!;
    assert.equal(st.length, opts.years);
    for (let y = 0; y < opts.years; y++) assert.ok(Math.abs(st[y]![0]! / full - 1) < 1e-12, `observed ${k}, year ${y}`);
    // The observed quarters themselves enter year 0 unchanged: doubling them adds exactly their sum.
    const p2 = structuredClone(p);
    p2.states[1]!.observed = s.observed.map((v) => 2 * v);
    const add = s.observed.reduce((a, v) => a + v, 0);
    assert.ok(Math.abs(simulate(p2, { ...opts, draws: 2, observedQuarters: k }).stateAnnual.get(s.id)![0]![0]! - full - add) < 1e-9 * full);
  }
});

test("simulator runs, outputs are finite and positive, and the same seed gives identical draws", () => {
  const a = simulate(params, opts), b = simulate(params, opts);
  for (const [k, arr] of a.countyAnnual) for (let y = 0; y < arr.length; y++) {
    assert.deepEqual(arr[y], b.countyAnnual.get(k)![y]);
    for (const v of arr[y]!) assert.ok(Number.isFinite(v) && v > 0);
  }
});

test("counties and districts sum to the state within every draw", () => {
  const s = params.states[1]!;
  const half = Object.fromEntries(s.counties.map((c) => [c.geoid, 0.5]));
  const r = simulate(params, { ...opts, districts: [{ id: "A", weights: half }, { id: "B", weights: half }] });
  const st = r.stateAnnual.get(s.id)!;
  for (let y = 0; y < st.length; y++) for (let d = 0; d < opts.draws; d++) {
    const sum = s.counties.reduce((a, c) => a + r.countyAnnual.get(c.geoid)![y]![d]!, 0);
    assert.ok(Math.abs(sum - st[y]![d]!) <= 1e-9 * st[y]![d]!);
    const ds = r.districtAnnual.get("A")![y]![d]! + r.districtAnnual.get("B")![y]![d]!;
    assert.ok(Math.abs(ds - st[y]![d]!) <= 1e-9 * st[y]![d]!);
  }
  const sumOfMedians = s.counties.reduce((a, c) => a + med(r.countyAnnual.get(c.geoid)![5]!), 0);
  assert.notEqual(Math.round(sumOfMedians), Math.round(med(st[5]!)));
});

test("pools: misaligned lengths throw; missing (NaN) residuals are replaced from the unit's own years; no NaN out", () => {
  const short = structuredClone(params);
  short.states[0]!.e = short.states[0]!.e.slice(4);
  assert.throws(() => simulate(short, opts), /4 x years/);
  const shortC = structuredClone(params);
  shortC.states[0]!.counties[0]!.eta = shortC.states[0]!.counties[0]!.eta.slice(1);
  assert.throws(() => simulate(shortC, opts), /one per year/);
  const gaps = structuredClone(params);
  gaps.states[0]!.e = gaps.states[0]!.e.map((v, k) => (k >= 100 ? NaN : v)); // a state's years dropped (sealed)
  gaps.states[0]!.counties[0]!.eta = gaps.states[0]!.counties[0]!.eta.map((v, y) => (y % 3 === 0 ? NaN : v));
  const r = simulate(gaps, opts);
  for (const arr of r.stateAnnual.get("00")!) for (const v of arr) assert.ok(Number.isFinite(v));
  for (const arr of r.countyAnnual.get(gaps.states[0]!.counties[0]!.geoid)!) for (const v of arr) assert.ok(Number.isFinite(v));
  // Units with complete pools are unaffected by another unit's gaps.
  assert.deepEqual(r.stateAnnual.get("01"), simulate(params, opts).stateAnnual.get("01"));
});

test("common random numbers: periods depend only on (seed, draw, block); other states unchanged by one state's edit", () => {
  const a = simulate(params, opts);
  const longer = periodYears(params, { ...opts, years: opts.years + 3 });
  for (let d = 0; d < opts.draws; d++) for (let y = 0; y < opts.years; y++) assert.equal(longer[d * (opts.years + 3) + y], a.periods[d * opts.years + y]);
  const changed = structuredClone(params);
  changed.states[0]!.lambda += 0.5;
  changed.states[0]!.counties.push({ ...changed.states[0]!.counties[0]!, geoid: "00999" });
  const b = simulate(changed, opts);
  for (const s of params.states.slice(1)) assert.deepEqual(a.stateAnnual.get(s.id), b.stateAnnual.get(s.id));
  // The national path is shared: changing it moves every state.
  const nat = structuredClone(params);
  nat.national.phi = 0.9;
  const c = simulate(nat, opts);
  for (const s of params.states) assert.notDeepEqual(a.stateAnnual.get(s.id), c.stateAnnual.get(s.id));
  assert.equal(crnUniform(1, 2, 3), crnUniform(1, 2, 3));
});

test("scenario mode: a downturn path starts in a bust year and then follows the historical sequence", () => {
  const down = periodYears(params, { ...opts, economy: "downturn" });
  for (let d = 0; d < opts.draws; d++) {
    const k0 = down[d * opts.years]!;
    assert.equal(params.phase[k0], "bust");
    for (let y = 1; y < opts.years && k0 + y < params.years; y++) assert.equal(down[d * opts.years + y], k0 + y);
  }
  const t = simulate(params, opts).stateAnnual.get("02")!, dn = simulate(params, { ...opts, economy: "downturn" }).stateAnnual.get("02")!;
  assert.ok(med(dn[1]!) < med(t[1]!));
  assert.ok(new Set(periodYears(params, opts)).size > params.years / 2); // typical uses the whole pool
});

test("damping: the origin's momentum enters step h with weight phi^h, and its growth effect fades in the simulator", () => {
  const p = structuredClone(params);
  p.national.e = p.national.e.map(() => 0);
  for (const s of p.states) { s.e = s.e.map(() => 0); s.phi = 0; s.u0 = 0; s.lambda = 1; }
  const path = (g0: number) => {
    let g = g0, y = 0;
    return Array.from({ length: 8 }, () => { g = nationalGrowth(p.national, g, y, 0); y += g; return g; });
  };
  const a = path(0.05), b = path(0);
  for (let h = 1; h <= 8; h++) assert.ok(Math.abs((a[h - 1]! - b[h - 1]!) / 0.05 - dampingWeight(p.national.phi, h)) < 1e-12);
  const hi = structuredClone(p); hi.national.g0 = 0.05;
  const lo = structuredClone(p); lo.national.g0 = 0;
  const rh = simulate(hi, { ...opts, draws: 1 }).stateAnnual.get("00")!, rl = simulate(lo, { ...opts, draws: 1 }).stateAnnual.get("00")!;
  const gap = (y: number) => Math.log(rh[y]![0]! / rl[y]![0]!);
  assert.ok(gap(0) > 0 && gap(1) - gap(0) > 0 && gap(5) - gap(4) < gap(1) - gap(0));
});

test("partial pooling: noisy units move further toward the mean, precise units keep their estimate, error falls", () => {
  const { trueBeta } = syntheticParams(1, 300, 5);
  const tb = trueBeta[0]!;
  const se2 = tb.map((_, i) => (0.05 + 0.6 * crnUniform(9, i, 0)) ** 2);
  const est = tb.map((b, i) => b + Math.sqrt(se2[i]!) * gauss(9, i, 1));
  const r = partialPool(est, se2);
  const order = se2.map((v, i) => [v, i] as const).sort((x, y) => x[0] - y[0]);
  assert.ok(r.weights[order[0]![1]]! > r.weights[order.at(-1)![1]]!);
  for (let i = 0; i < est.length; i++) assert.ok(Math.abs(r.pooled[i]! - r.mean) <= Math.abs(est[i]! - r.mean) + 1e-12);
  const mse = (x: number[]) => x.reduce((a, v, i) => a + (v - tb[i]!) ** 2, 0) / x.length;
  assert.ok(mse(r.pooled) < 0.5 * mse(est));
  assert.ok(r.tau2 > 0.04 && r.tau2 < 0.16); // true between-unit variance 0.09
  assert.deepEqual(partialPool([1, 1, 1], [0.1, 0.2, 0.3]).pooled, [1, 1, 1]);
});

test("damping-rate estimator at H = 20 on 148 quarters centres near the true rate; its bootstrap SE is positive", () => {
  const grid = Array.from({ length: 100 }, (_, i) => i / 100);
  const ests = Array.from({ length: 15 }, (_, r) => estimatePhi(arSeries(0.6, 148, 31, r), 0, Array.from({ length: 148 }, (_, i) => i), 20, grid)).sort();
  assert.ok(Math.abs(ests[7]! - 0.6) <= 0.12, `median ${ests[7]}`);
  const g = arSeries(0.6, 148, 31, 0);
  const se = phiBootstrapSe(g, 0, Array.from({ length: 148 }, (_, i) => i), 20, grid, 20, 8, 5);
  assert.ok(se > 0 && se < 0.5);
});

test("origin safety: unavailable rows dropped; a row with no availability date or a target after the origin is refused", () => {
  const rows = [{ available: "2015-06-01", periodEnd: "2014-12-31" }, { available: "2016-06-01", periodEnd: "2015-12-31" }];
  assert.equal(originSafe(rows, "2015-12-31").length, 1);
  assert.throws(() => originSafe([{ available: "2015-01-01", periodEnd: "2016-03-31" }], "2015-12-31"), /after origin/);
  assert.throws(() => originSafe([{ available: null, periodEnd: "2010-03-31" }], "2015-12-31"), /no availability date/);
});
