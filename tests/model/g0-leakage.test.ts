// G0 item 4 (D-206, E-157): training outcomes must be observed by each forecast origin.
import { strict as assert } from "node:assert";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { calibrationPoolKeeps } from "../../cli/calibration-pool.ts";

test("rolling-origin pool keeps only rows whose five-year outcome window ended by the origin", () => {
  const origins = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019];
  for (const o of origins) {
    const kept = origins.filter((r) => calibrationPoolKeeps(r, o, 5, "rolling"));
    assert.ok(kept.every((r) => r + 5 <= o), `origin ${o}: a kept row's outcomes run past it`);
  }
  assert.deepEqual(origins.filter((r) => calibrationPoolKeeps(r, 2019, 5, "rolling")), [2010, 2011, 2012, 2013, 2014]);
  assert.deepEqual(origins.filter((r) => calibrationPoolKeeps(r, 2012, 5, "rolling")), []);
  // the non-overlapping (E-058 --loo) pool lets later origins in: the leak this test documents
  assert.deepEqual(origins.filter((r) => calibrationPoolKeeps(r, 2010, 5, "non-overlapping")), [2016, 2018, 2019]);
});

test("--as-of refuses the all-origin metro and split pools", () => {
  for (const flag of ["--baseline-metro", "--baseline-split"]) {
    const r = spawnSync("node", ["cli/run.ts", "--state", "42", "--as-of", "2017-01-01", flag, "x.json"], { encoding: "utf8" });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /--baseline-metro and --baseline-split pools are fitted on outcomes to 2024/);
  }
});
