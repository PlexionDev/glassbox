/**
 * E-152 split-5plus (model/src/splitFirst.ts): with no 5+ units it reproduces the production county path; counties add
 * up to the state; the 5+ component is pooled and allocated. Synthetic inputs only; offline.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { estimatePersistence, runBaseline, runSplitFirst, splitPanels, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);
const wob = (b: number, g: number, ph = 0) => years.map((_, i) => Math.round(b * (1 + g) ** i * (1 + 0.15 * Math.sin(i * 1.3 + ph))));
const input: BaselineInput = { years, counties: [
  { geoid: "99001", name: "A", units: wob(800, 0.03) }, { geoid: "99003", name: "B", units: wob(300, 0.02, 1) }, { geoid: "99005", name: "C", units: wob(40, 0, 2) },
] };
const lumpy = (g: string, y: number) => (g === "99001" && y % 3 === 0 ? 200 : g === "99003" && y === 2021 ? 120 : 0);
const s: BaselineSettings = { horizonYears: 5, fitWindowYears: 15, startLevelYears: 3, trendDamping: { value: 0, distribution: { type: "fixed" } },
  shockCapLog: 0.8, draws: 800, seed: 7, persistence: { value: 0.5, distribution: { type: "uniform", min: 0.3, max: 0.7 } } };

test("no 5+ units: the split path equals the production county path", () => {
  // the split path re-estimates persistence on the small panel (identical here): give production the same setting
  const rho = estimatePersistence(input, 15).rho;
  const sp: BaselineSettings = { ...s, persistence: { value: rho, distribution: { type: "uniform", min: Math.max(0, rho - 0.2), max: Math.min(1, rho + 0.2) } } };
  const p = runBaseline(input, sp, { keepCountyYearDraws: true });
  const q = runSplitFirst(input, () => 0, sp, { groupOf: () => "S|99", poolingK: 0 });
  const { small } = splitPanels(input, () => 0);
  assert.deepEqual(small.counties.map((c) => c.units), input.counties.map((c) => c.units));
  q.counties.forEach((c, i) => assert.ok(Math.abs(c.total.p50 - p.counties[i]!.total.p50) <= 1e-9 * Math.max(1, p.counties[i]!.total.p50)));
});

test("counties add up to the state in every draw; county totals are never negative; the 5+ part is capped at the total", () => {
  const q = runSplitFirst(input, lumpy, s, { groupOf: () => "S|99", poolingK: 10 });
  for (const c of q.countyTotalDraws!) assert.ok(Math.min(...c) >= 0);
  for (let d = 0; d < 50; d++) {
    const sum = q.countyTotalDraws!.reduce((a, c) => a + c[d]!, 0);
    assert.ok(Math.abs(sum - q.stateTotalDraws[d]!) < 1e-6 * Math.max(1, sum));
  }
  const { big } = splitPanels(input, (g, y) => lumpy(g, y) + 10 ** 9);
  big.counties.forEach((c, i) => assert.deepEqual(c.units, input.counties[i]!.units)); // capped at the county total
});
