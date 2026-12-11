/**
 * D-439 (E-198 as amended): ledger laws inside the current-law path (model/src/lawLedger.ts). Structural checks
 * S1 to S8: no applied law gives the trend back; the path is the trend plus the parts; nothing before the effective
 * year; the ramp rule (fully ramped before the start years adds nothing, still ramping adds only the rest, after the
 * start years adds its own path); the same-lever rule; pending bills and mismatched stamps refused.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { assertLedgerLaws, futureDifference, inForceShare, ledgerStamp, overLaw, remainingLine, withLawLines, type BaselineResult, type LedgerLaw } from "../../model/index.ts";
import { range } from "../../model/src/stats.ts";

const YEARS = [2027, 2028, 2029, 2030, 2031];
const START = [2023, 2024, 2025];
const D = 4;
const path = (vals: number[]) => [vals.map((v) => new Float64Array(D).fill(v))]; // one county
const law = (over: Partial<LedgerLaw> = {}): LedgerLaw => ({ id: "X", law: "x", citation: "c", status: "enacted", treatment: "applied", effective_date: "2026-07-01",
  lever_flag: { flag: "lot-size-cap", value: "ks_sb418" }, ...over });

function trend(): BaselineResult {
  const cy = [YEARS.map((_, h) => Float64Array.from({ length: D }, (_, d) => 100 + h + d))];
  const tot = Float64Array.from({ length: D }, (_, d) => cy[0]!.reduce((t, y) => t + y[d]!, 0));
  return { method: "t", years: YEARS, bridgeYears: [2026], fitYears: [2011, 2025], counties: [{ geoid: "20001", name: "A", recentAnnualMean: 100, trendLog: 0, byYear: cy[0]!.map(range), total: range(tot) }],
    state: { recentAnnualMean: 100, byYear: cy[0]!.map(range), total: range(tot) }, stateTotalDraws: tot, countyYearDraws: cy };
}

test("S1: no law lines give the trend back unchanged", () => {
  const b = trend();
  assert.equal(withLawLines(b, []), b);
});

test("S2: the path is the trend plus every part, element by element; ranges recomputed", () => {
  const b = trend();
  const l1 = path([1, 2, 3, 4, 5]), l2 = path([10, 10, 10, 10, 10]);
  const w = withLawLines(b, [l1, l2]);
  for (let h = 0; h < 5; h++) for (let d = 0; d < D; d++) assert.equal(w.countyYearDraws![0]![h]![d], b.countyYearDraws![0]![h]![d]! + l1[0]![h]![d]! + l2[0]![h]![d]!);
  assert.equal(w.stateTotalDraws[0], b.stateTotalDraws[0]! + 15 + 50);
  assert.ok(w.state.total.p50 > b.state.total.p50);
  assert.equal(b.stateTotalDraws[0], 510); // the trend itself is untouched
});

test("S3 and S8: a law after the start years adds its own path from its effective year, nothing before", () => {
  const L = path([1, 2, 3, 4, 5]);
  const late = remainingLine(L, YEARS, START, "2029-01-01");
  assert.deepEqual([...late[0]!.map((y) => y[0])], [0, 0, 1, 2, 3]);
  const y2026 = remainingLine(L, YEARS, START, "2026-07-01"); // in force since mid-2026: one year along by 2027
  assert.deepEqual([...y2026[0]!.map((y) => y[0])], [2, 3, 4, 5, 5]);
  const half = remainingLine(L, YEARS, START, "2027-07-02");
  assert.ok(Math.abs(half[0]![0]![0]! - 0.5 * (183 / 365) * 2) < 1); // part of 2027 only
  assert.ok(half[0]![0]![0]! < 1 && half[0]![0]![0]! > 0);
});

test("S7: fully ramped before the start years with a flat path adds nothing; still ramping adds only the rest", () => {
  assert.deepEqual([...remainingLine(path([5, 5, 5, 5, 5]), YEARS, START, "2018-03-01")[0]!.map((y) => y[0])], [0, 0, 0, 0, 0]);
  // effective at the start of 2024: own increments 2023 0, 2024 L[0]=1, 2025 L[1]=2, so the start level shows 1
  const r = remainingLine(path([1, 2, 3, 4, 5]), YEARS, START, "2024-01-01");
  assert.deepEqual([...r[0]!.map((y) => y[0])], [3, 4, 4, 4, 4]); // L[3]-1, L[4]-1 onward
  for (const y of r[0]!) for (const u of y) assert.ok(u >= 0);
});

test("year-only dates count half of their year", () => {
  assert.equal(inForceShare("2025", 2025), 0.5);
  assert.equal(inForceShare("2025", 2024), 0);
  assert.equal(inForceShare("2025", 2026), 1);
});

test("same-lever rule: a scenario adds only what exceeds the law's part", () => {
  const s = path([5, 5, 1, 9, 0]), l = path([2, 7, 1, 4, 3]);
  assert.deepEqual([...overLaw(s, l)[0]!.map((y) => y[0])], [3, 0, 0, 5, 0]);
});

test("S5: pending bills, opt-in laws and duplicate levers are refused; different ledgers are not compared", () => {
  assert.throws(() => assertLedgerLaws([law({ status: "pending" })]), /pending bill never does/);
  assert.throws(() => assertLedgerLaws([law({ treatment: "not_modelled" })]), /only applied/);
  assert.throws(() => assertLedgerLaws([law(), law({ id: "Y" })]), /two applied laws/);
  const a = { stamp: ledgerStamp("20", "abc", [law()]), draws: Float64Array.of(3, 4) };
  const b = { stamp: ledgerStamp("20", "abc", []), draws: Float64Array.of(1, 1) };
  assert.throws(() => futureDifference(a, b), /different baseline laws/);
  assert.deepEqual([...futureDifference(a, { ...b, stamp: a.stamp })], [2, 3]);
});

test("the committed ledgers' applied laws pass the guard", () => {
  for (const s of ["pa", "nh", "ks"]) {
    const d = JSON.parse(readFileSync(`bills/ledger/${s}.json`, "utf8")) as { laws: LedgerLaw[] };
    assertLedgerLaws(d.laws.filter((l) => l.treatment === "applied"));
  }
});

test("an E-200 range layer gets the law lines too: ends from the widened draws plus the lines, median from the path (D-452)", () => {
  const b = trend();
  const wide = (k: number) => b.countyYearDraws!.map((c) => c.map((y) => Float64Array.from(y, (u) => u * k)));
  const acy = wide(1.5);
  const aY = acy[0]!.map((y) => Float64Array.from(y));
  const aT = Float64Array.from({ length: D }, (_, d) => aY.reduce((t, y) => t + y[d]!, 0));
  const withLayer: BaselineResult = { ...b, e200: { stateTotalDraws: aT, stateYearDraws: aY, countyYearDraws: acy, countyTotalDraws: [aT],
    freeze3: { state: b.state, counties: [] } } };
  const l = path([10, 10, 10, 10, 10]);
  const w = withLawLines(withLayer, [l]);
  assert.equal(w.e200!.stateTotalDraws[0], aT[0]! + 50);
  assert.equal(w.state.total.p10, range(w.e200!.stateTotalDraws).p10);
  assert.equal(w.state.total.p90, range(w.e200!.stateTotalDraws).p90);
  assert.equal(w.state.total.p50, range(w.stateTotalDraws).p50);
  assert.equal(w.counties[0]!.total.p90, range(w.e200!.countyTotalDraws![0]!).p90);
  assert.throws(() => withLawLines({ ...withLayer, e200: { ...withLayer.e200!, countyYearDraws: undefined } }, [l]), /county draws are missing/);
});
