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
 * Status: the round trip is EXPECTED TO FAIL on the current units (strict xfail): the units fix C1 is registered under
 *         E-188 (D-324) and will be implemented separately. The guard test below fails once the fix lands, so the xfail
 *         mark must then be removed in the same change.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { calibrateDraws, centredSorted, logError, sortedQuantile } from "../../model/index.ts";

const XFAIL = "xfail: units fix C1 registered under E-188, D-324";

// A pool of log errors (fixed, hand-checkable); centred on its median, as production does.
const POOL = centredSorted([-1.2, -0.9, -0.6, -0.4, -0.2, 0, 0.1, 0.3, 0.5, 0.8, 1.1]);
const D = 2001;

/** Draws with median m and a spread, calibrated on POOL with the simulated ranking kept (independence 0, exact quantiles). */
function roundTrip(m: number): { lo: number; hi: number; qLo: number; qHi: number; med: number } {
  const total = Float64Array.from({ length: D }, (_, k) => (m === 0 ? 0 : m * Math.exp(0.3 * ((k + 0.5) / D - 0.5))));
  const years = [Float64Array.from(total, (x) => x / 2), Float64Array.from(total, (x) => x / 2)];
  calibrateDraws(total, years, POOL, 0, 1);
  const s = Float64Array.from(total).sort();
  const med = sortedQuantile(s, 0.5);
  return { med, lo: logError(sortedQuantile(s, 0.1), med), hi: logError(sortedQuantile(s, 0.9), med), qLo: sortedQuantile(POOL, 0.1), qHi: sortedQuantile(POOL, 0.9) };
}

const TOL = 0.01;
/** The error the scoring rule can reach at an end: the pool quantile, or the floor at zero permits. */
const reach = (q: number, m: number) => Math.max(q, Math.log(1 / (m + 1)));
const roundTripHolds = (m: number) => {
  const r = roundTrip(m);
  return Math.abs(r.lo - reach(r.qLo, m)) <= TOL && Math.abs(r.hi - reach(r.qHi, m)) <= TOL;
};

test("round trip, large median: the range ends give back the pool's 10th and 90th percentile errors (control)", () => {
  const r = roundTrip(5000);
  assert.ok(Math.abs(r.lo - r.qLo) <= TOL, `p10 end: ${r.lo} vs ${r.qLo}`);
  assert.ok(Math.abs(r.hi - r.qHi) <= TOL, `p90 end: ${r.hi} vs ${r.qHi}`);
});

test(`round trip, small count (median 2) and median 0 [${XFAIL}]`, { todo: XFAIL }, () => {
  for (const m of [2, 0]) {
    const r = roundTrip(m);
    assert.ok(Math.abs(r.lo - reach(r.qLo, m)) <= TOL, `median ${m}, p10 end: log error ${r.lo} vs ${reach(r.qLo, m)}`);
    assert.ok(Math.abs(r.hi - reach(r.qHi, m)) <= TOL, `median ${m}, p90 end: log error ${r.hi} vs ${reach(r.qHi, m)}`);
  }
});

test(`strict xfail guard: the round trip still fails for median 2 and median 0 on the current units (remove the xfail mark when C1 lands; ${XFAIL})`, () => {
  assert.equal(roundTripHolds(2), false, "median 2 now round-trips: the units fix has landed, remove the xfail mark");
  assert.equal(roundTripHolds(0), false, "median 0 now round-trips: the units fix has landed, remove the xfail mark");
  const z = roundTrip(0);
  assert.equal(z.lo, 0); // today a median of 0 gets the range [0, 0]
  assert.equal(z.hi, 0);
});
