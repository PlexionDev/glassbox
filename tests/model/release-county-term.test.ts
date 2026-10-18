/** E-128 (D-158): the county release term — off when absent or zero, deterministic per county, capped. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { countyReleaseRates, releaseCountySd, RELEASE_RATE_CAP } from "../../cli/demographics-county.ts";

const N = 400;
const rel = { "65_74": new Float64Array(N).fill(0.02), "75_84": new Float64Array(N).fill(0.04), "85_plus": new Float64Array(N).fill(0.16) };

test("absent or zero county scales leave the drawn rates unchanged", () => {
  const off = countyReleaseRates(rel, releaseCountySd(new Map()), 7, "33001", N);
  for (const b of ["65_74", "75_84", "85_plus"] as const) assert.deepEqual(Array.from(off[b]), Array.from(rel[b]));
  const zeros = new Map(["65_74", "75_84", "85_plus"].map((b) => [`dg_release_county_sd_${b}`, new Float64Array(N)]));
  const z = countyReleaseRates(rel, releaseCountySd(zeros), 7, "33001", N);
  assert.deepEqual(Array.from(z["85_plus"]), Array.from(rel["85_plus"]));
});

test("the term is one z per county and draw shared by the bands, seeded by county, and capped", () => {
  const sd = new Map([["dg_release_county_sd_65_74", new Float64Array(N).fill(0.2)], ["dg_release_county_sd_75_84", new Float64Array(N).fill(0.2)],
    ["dg_release_county_sd_85_plus", new Float64Array(N).fill(0.1)]]);
  const a = countyReleaseRates(rel, releaseCountySd(sd), 7, "33001", N);
  const again = countyReleaseRates(rel, releaseCountySd(sd), 7, "33001", N);
  const other = countyReleaseRates(rel, releaseCountySd(sd), 7, "33003", N);
  assert.deepEqual(Array.from(a["65_74"]), Array.from(again["65_74"]));
  assert.notDeepEqual(Array.from(a["65_74"]), Array.from(other["65_74"]));
  for (let d = 0; d < N; d++) {
    const z1 = Math.log(a["65_74"][d]! / 0.02) / 0.2, z2 = Math.log(a["75_84"][d]! / 0.04) / 0.2, z3 = Math.log(a["85_plus"][d]! / 0.16) / 0.1;
    assert.ok(Math.abs(z1 - z2) < 1e-9 && Math.abs(z1 - z3) < 1e-9);
  }
  const logs = Array.from(a["65_74"], (x) => Math.log(x / 0.02) / 0.2);
  const mean = logs.reduce((s, x) => s + x, 0) / N;
  assert.ok(Math.abs(mean) < 0.2, `mean z ${mean}`);
  const big = countyReleaseRates({ ...rel, "85_plus": new Float64Array(N).fill(0.9) }, releaseCountySd(new Map([["dg_release_county_sd_85_plus", new Float64Array(N).fill(2)]])), 7, "33001", N);
  assert.ok(Math.max(...big["85_plus"]) <= RELEASE_RATE_CAP);
});
