// G0 item 5 (D-206): state and district quantiles come from per-draw sums of counties, never from sums of county
// medians or interval endpoints.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { range, runBaseline, type BaselineInput, type BaselineSettings } from "../../model/index.ts";
import { districtIncrements } from "../../cli/district-increments.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);
const input: BaselineInput = { years, counties: [
  { geoid: "99001", name: "A", units: years.map((_, i) => Math.round(1000 * (1 + 0.2 * Math.sin(i)))) },
  { geoid: "99003", name: "B", units: years.map((_, i) => Math.round(300 * 1.04 ** i)) },
  { geoid: "99005", name: "C", units: years.map((_, i) => Math.round(20 + 10 * Math.cos(i))) } ] };
const settings: BaselineSettings = { horizonYears: 5, fitWindowYears: 15, startLevelYears: 3,
  trendDamping: { value: 0.5, distribution: { type: "uniform", min: 0, max: 1 } }, shockCapLog: 0.8, draws: 2000, seed: 7 };

test("state total = quantiles of the per-draw sum of county draws, not the sum of county quantiles", () => {
  const r = runBaseline(input, settings, { keepCountyYearDraws: true });
  const D = r.stateTotalDraws.length;
  const sum = new Float64Array(D);
  for (const cy of r.countyYearDraws!) for (const yd of cy) for (let d = 0; d < D; d++) sum[d]! += yd[d]!;
  for (let d = 0; d < D; d++) assert.ok(Math.abs(sum[d]! - r.stateTotalDraws[d]!) < 1e-6 * Math.max(1, sum[d]!));
  const a = range(sum), b = range(r.stateTotalDraws);
  for (const k of ["p10", "p50", "p90"] as const) assert.ok(Math.abs(a[k] - b[k]) < 1e-6 * b[k]);
  const p10sum = r.counties.reduce((a, c) => a + c.total.p10, 0);
  assert.ok(r.state.total.p10 > p10sum, "summing county p10s understates the state p10 (counties do not move together)");
});

test("district percentiles are the district's own draws", () => {
  const draws = [Float64Array.from([0, 10, 20, 30]), Float64Array.from([30, 20, 10, 0])];
  const out = districtIncrements({ shares: { lower: [{ district: "1", parts: [{ county: "A", share: 1 }, { county: "B", share: 1 }] }], upper: [] },
    outside: { lower: new Map(), upper: new Map() }, exclude: [], draws: 4,
    scenarios: [{ id: "s", exclusionApplies: true, counties: [{ geoid: "A" }, { geoid: "B" }], countyYearDraws: [[draws[0]!], [draws[1]!]] }] }) as any;
  // per draw the district holds 30 every time: its range is a point, while summed county p10s/p90s would give a wide range
  assert.deepEqual(out.lower[0].homes_added_five_year.s.homes_added_five_year, { p10: 30, p50: 30, p90: 30 });
});

// The one labelled exception: the app's eligible-lot context line, shown as "sum of county central values".
const ALLOWED = [/sum \+= x\.eligible_lots\?\.p50/];
test("no source sums percentiles across geographies (code scan; the labelled eligible-lot line excepted)", () => {
  for (const f of ["model/src/baseline.ts", "cli/district-increments.ts", "cli/run.ts", "app/scripts/build-bundles.ts"]) {
    for (const line of readFileSync(f, "utf8").split("\n")) {
      if (ALLOWED.some((a) => a.test(line))) continue;
      assert.ok(!/\.p(10|50|90)\s*\+=|\+=\s*[\w.?]*\.p(10|50|90)\b|\.p(10|50|90)\s*\+\s*[\w.?]+\.p(10|50|90)\b/.test(line), `${f}: ${line.trim()}`);
    }
  }
});
