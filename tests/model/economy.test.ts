/**
 * E-134 (D-169): economic conditions (typical, expansion, downturn). The baseline's levelShift setting, the committed
 * conditions file, and the CLI guards. Runs offline (tests/model/no-network.ts).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { runBaseline, type BaselineInput, type BaselineSettings } from "../../model/index.ts";

const years = Array.from({ length: 16 }, (_, i) => 2010 + i);
const wobble = (base: number, growth: number) => years.map((_, i) => Math.round(base * (1 + growth) ** i * (1 + 0.15 * Math.sin(i * 1.7))));
const input: BaselineInput = {
  years,
  counties: [
    { geoid: "99001", name: "Steady", units: wobble(1000, 0) },
    { geoid: "99003", name: "Growing", units: wobble(400, 0.04) },
    { geoid: "99007", name: "Empty", units: years.map(() => 0) },
  ],
};
const settings: BaselineSettings = {
  horizonYears: 5, fitWindowYears: 15, startLevelYears: 3, shockCapLog: 0.8, draws: 2000, seed: 7,
  trendDamping: { value: 0, distribution: { type: "fixed" } },
};
const med = (x: Float64Array) => Float64Array.from(x).sort()[Math.floor(x.length / 2)]!;
const errs = (shift: number) => Float64Array.from({ length: 201 }, (_, i) => -1 + i / 100 - shift); // centred, sorted

test("levelShift absent and levelShift 0 give identical draws (typical = production)", () => {
  const a = runBaseline(input, { ...settings, rangeErrors: () => errs(0) }, { keepCountyYearDraws: true });
  const b = runBaseline(input, { ...settings, rangeErrors: () => errs(0), levelShift: () => 0 }, { keepCountyYearDraws: true });
  assert.deepEqual(a.stateTotalDraws, b.stateTotalDraws);
  assert.deepEqual(a.countyYearDraws, b.countyYearDraws);
});

test("levelShift s with centred phase errors: median x exp(s), quantiles M exp(s + q); zero counties stay zero", () => {
  const s = -0.58;
  const w = errs(0);
  const a = runBaseline(input, { ...settings, rangeErrors: () => w }, { keepCountyDraws: true });
  const b = runBaseline(input, { ...settings, rangeErrors: () => w, levelShift: (g) => (g === "99001" ? s : 0.19) }, { keepCountyDraws: true });
  for (const [i, c] of input.counties.entries()) {
    const m0 = med(a.countyTotalDraws![i]!), m1 = med(b.countyTotalDraws![i]!);
    if (m0 === 0) { assert.equal(m1, 0, `${c.geoid}: zero stays zero`); continue; }
    const f = Math.exp(c.geoid === "99001" ? s : 0.19);
    assert.ok(Math.abs(m1 / m0 - f) < 1e-6, `${c.geoid}: median ratio ${m1 / m0}`);
    // Every draw moves by the same factor (rank mapping kept: paired with the scenarios).
    for (let d = 0; d < settings.draws; d++) assert.ok(Math.abs(b.countyTotalDraws![i]![d]! - f * a.countyTotalDraws![i]![d]!) <= 1e-9 * Math.max(1, a.countyTotalDraws![i]![d]!));
  }
  assert.throws(() => runBaseline(input, { ...settings, levelShift: () => Number.POSITIVE_INFINITY }), /levelShift/);
});

test("committed conditions file: typical has no shift; phase medians reproduce the E-108b cycle bias; widths centred and sorted", () => {
  const f = JSON.parse(readFileSync("validation/economy_conditions.json", "utf8")) as { framing: string; source_rows: { rows_file_sha256: string };
    conditions: Record<string, { shift_by_type: Record<string, number>; by_type?: Record<string, { n: number; shift: number; width_errors: number[] }> }> };
  const cyc = JSON.parse(readFileSync("validation/baseline_cycle_bias.json", "utf8")) as { rows_file_sha256: string; windows: Record<string, Record<string, { median_signed_log_error: number; n_rows: number }>> };
  assert.equal(f.source_rows.rows_file_sha256, cyc.rows_file_sha256);
  assert.equal(f.framing, "Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from historical periods); it does not forecast the housing cycle.");
  assert.deepEqual(f.conditions.typical!.shift_by_type, { rural: 0, suburban: 0, urban: 0 });
  for (const [c, w] of [["downturn", "bust"], ["expansion", "expansion"]] as const) {
    let n = 0;
    for (const t of ["rural", "suburban", "urban"]) {
      const b = f.conditions[c]!.by_type![t]!;
      assert.equal(Number(b.shift.toFixed(3)), cyc.windows[w]![t]!.median_signed_log_error, `${c} ${t}`);
      assert.equal(b.shift, f.conditions[c]!.shift_by_type[t]);
      assert.equal(b.width_errors.length, b.n);
      assert.equal(b.n, cyc.windows[w]![t]!.n_rows);
      assert.ok(b.width_errors.every((x, i) => i === 0 || x >= b.width_errors[i - 1]!));
      const mid = b.n % 2 ? b.width_errors[(b.n - 1) / 2]! : (b.width_errors[b.n / 2 - 1]! + b.width_errors[b.n / 2]!) / 2;
      assert.ok(Math.abs(mid) <= 0.0001, `${c} ${t}: centred (${mid})`);
      n += b.n;
    }
    assert.equal(n, cyc.windows[w]!.overall!.n_rows);
  }
  assert.ok(f.conditions.downturn!.shift_by_type.rural! < 0 && f.conditions.expansion!.shift_by_type.rural! > 0);
});

test("CLI: --economy takes typical, expansion or downturn, current state runs only", () => {
  const run = (...a: string[]) => spawnSync("node", ["cli/run.ts", "--state", "33", ...a], { encoding: "utf8" });
  const bad = run("--economy", "boom");
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /--economy boom: use typical, expansion or downturn/);
  const asOf = run("--economy", "downturn", "--as-of", "2017-01-01");
  assert.notEqual(asOf.status, 0);
  assert.match(asOf.stderr, /--economy: current state runs only/);
  for (const extra of [["--place", "4261000", "--place-county", "42003"], ["--refit", "validation/retrocasts/nh_adu_2017"], ["--baseline-cycle-drift", "x.json"], ["--sobol", "x.json"]]) {
    const r = run("--economy", "expansion", ...extra);
    assert.notEqual(r.status, 0, extra.join(" "));
    assert.match(r.stderr, /--economy: current state runs only/, extra.join(" "));
  }
});
