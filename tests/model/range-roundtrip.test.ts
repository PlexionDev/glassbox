/**
 * Round-trip test of the range calibration (D-324; an internal accuracy review, 2026-11-07, measurement item M6).
 *
 * What:   Calibrate a county's draws on a pool of errors (model/src/baseline.ts calibrateDraws, the production rule), then
 *         recompute the error at the range ends with the scoring rule (model/src/forecastEval.ts logError,
 *         log((a + 1) / (f + 1))). A range built on the scale it is scored on gives back the pool's own quantiles: an
 *         actual at the p10 or p90 end has the pool's 10th or 90th percentile error relative to the median, except where
 *         the end would fall below zero permits (it is floored at 0, whose error is log(1 / (median + 1))).
 * Why:    The existing check ("quantiles of centred errors match the calibrateDraws rule") tests quantile arithmetic only.
 *         Production maps the ranges as median x exp(q) on errors measured as log((a + 1) / (f + 1)), so small counties
 *         get ranges that are too narrow on the scale they are scored on, and a median of 0 gets the range [0, 0].
 * Cases:  a large median (the two scales agree, a control that passes now), a small-count median (2) and a median of 0.
 * Status: the units fix C1 (E-188, D-326) is in calibrateDraws behind opts.mapping "log1p" (production keeps the
 *         freeze-3 mapping until the freeze-4 adoption), so the round trip below runs on the C1 mapping and passes for
 *         every case; the xfail mark and its strict guard are removed with it, as the guard required. A last test pins the
 *         freeze-3 default: on the old mapping the small-count cases still fail and a median of 0 still gets [0, 0].
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { calibrateDraws, centredSorted, logError, sortedQuantile } from "../../model/index.ts";

// A pool of log errors (fixed, hand-checkable); centred on its median, as production does.
const POOL = centredSorted([-1.2, -0.9, -0.6, -0.4, -0.2, 0, 0.1, 0.3, 0.5, 0.8, 1.1]);
const D = 2001;

/** Draws with median m and a spread, calibrated on POOL with the simulated ranking kept (independence 0, exact quantiles). */
function roundTrip(m: number, mapping: "log1p" | "multiplicative" = "log1p"): { lo: number; hi: number; qLo: number; qHi: number; med: number } {
  const total = Float64Array.from({ length: D }, (_, k) => (m === 0 ? 0 : m * Math.exp(0.3 * ((k + 0.5) / D - 0.5))));
  const years = [Float64Array.from(total, (x) => x / 2), Float64Array.from(total, (x) => x / 2)];
  calibrateDraws(total, years, POOL, 0, 1, { mapping });
  const s = Float64Array.from(total).sort();
  const med = sortedQuantile(s, 0.5);
  return { med, lo: logError(sortedQuantile(s, 0.1), med), hi: logError(sortedQuantile(s, 0.9), med), qLo: sortedQuantile(POOL, 0.1), qHi: sortedQuantile(POOL, 0.9) };
}

const TOL = 0.01;
/** The error the scoring rule can reach at an end: the pool quantile, or the floor at zero permits. */
const reach = (q: number, m: number) => Math.max(q, Math.log(1 / (m + 1)));
const roundTripHolds = (m: number, mapping: "log1p" | "multiplicative") => {
  const r = roundTrip(m, mapping);
  return Math.abs(r.lo - reach(r.qLo, m)) <= TOL && Math.abs(r.hi - reach(r.qHi, m)) <= TOL;
};

test("round trip, large median: the range ends give back the pool's 10th and 90th percentile errors (control)", () => {
  const r = roundTrip(5000);
  assert.ok(Math.abs(r.lo - r.qLo) <= TOL, `p10 end: ${r.lo} vs ${r.qLo}`);
  assert.ok(Math.abs(r.hi - r.qHi) <= TOL, `p90 end: ${r.hi} vs ${r.qHi}`);
});

test("round trip, small count (median 2) and median 0, on the C1 mapping (E-188)", () => {
  for (const m of [2, 0]) {
    const r = roundTrip(m);
    assert.ok(Math.abs(r.lo - reach(r.qLo, m)) <= TOL, `median ${m}, p10 end: log error ${r.lo} vs ${reach(r.qLo, m)}`);
    assert.ok(Math.abs(r.hi - reach(r.qHi, m)) <= TOL, `median ${m}, p90 end: log error ${r.hi} vs ${reach(r.qHi, m)}`);
  }
});

test("round trip with the explicit median passed in (C1: the county's M, not re-read from the draws)", () => {
  const D2 = 2001, m = 2;
  const total = Float64Array.from({ length: D2 }, (_, k) => 7 * Math.exp(0.3 * ((k + 0.5) / D2 - 0.5)));
  const years = [Float64Array.from(total, (x) => x / 2), Float64Array.from(total, (x) => x / 2)];
  calibrateDraws(total, years, POOL, 0, 1, { mapping: "log1p", median: m });
  const s = Float64Array.from(total).sort();
  assert.ok(Math.abs(sortedQuantile(s, 0.5) - m) < 1e-9);
  assert.ok(Math.abs(logError(sortedQuantile(s, 0.9), m) - sortedQuantile(POOL, 0.9)) <= TOL);
});

test("freeze-3 default mapping unchanged (production until adoption): the small-count cases still fail and a median of 0 gets [0, 0]", () => {
  assert.equal(roundTripHolds(5000, "multiplicative"), true);
  assert.equal(roundTripHolds(2, "multiplicative"), false);
  assert.equal(roundTripHolds(0, "multiplicative"), false);
  assert.equal(roundTripHolds(2, "log1p"), true);
  assert.equal(roundTripHolds(0, "log1p"), true);
  const z = roundTrip(0, "multiplicative");
  assert.equal(z.lo, 0);
  assert.equal(z.hi, 0);
  // the default call is the freeze-3 mapping
  const a = Float64Array.from({ length: 101 }, (_, k) => 3 + k / 50), b = Float64Array.from(a);
  const ya = [Float64Array.from(a)], yb = [Float64Array.from(b)];
  calibrateDraws(a, ya, POOL, 0, 1);
  calibrateDraws(b, yb, POOL, 0, 1, { mapping: "multiplicative" });
  assert.deepEqual(Array.from(a), Array.from(b));
});
