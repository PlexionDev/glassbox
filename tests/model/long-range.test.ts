/** Long-range context block (E-094): balance accounting, flag rule, release-speed direction, district sums, parameter file. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  BANDS, LONG_RANGE_LABEL, LR_YEARS, countyBalance, flagOf, ownerGap, panelNote, releasesPath, speedMultipliersFrom, validateAssumptions, weightedSum,
  type AssumptionFile, type LongRangeCounty, type LongRangeSettings,
} from "../../model/index.ts";

const D = 4, K = 2, BASE = 2025, YEARS = 16; // households indexed 2025..2040
const fill = (f: (yi: number) => number) => Array.from({ length: YEARS }, (_, yi) => new Float64Array(K).fill(f(yi)));
/** A county whose households grow by `g(yi)` a year; baseline permits `b` a year 2027–2031. */
function county(hh: (yi: number) => number, b = 100, vacant = 0): LongRangeCounty {
  return {
    geoid: "00001", name: "A", households: fill(hh),
    owners: { "65_74": fill(() => 1000), "75_84": fill(() => 800), "85_plus": fill(() => 300) },
    releaseRates: { "65_74": new Float64Array(K).fill(0.025), "75_84": new Float64Array(K).fill(0.05), "85_plus": new Float64Array(K).fill(0.155) },
    shareToMarket: new Float64Array(K).fill(0.7),
    baselineYear: Array.from({ length: 5 }, () => new Float64Array(D).fill(b)),
    vacantPerYear: new Float64Array(D).fill(vacant),
  };
}
const MULT = speedMultipliersFrom({ "65_74": { min: 0.02, mode: 0.025, max: 0.035 }, "75_84": { min: 0.04, mode: 0.05, max: 0.065 }, "85_plus": { min: 0.12, mode: 0.155, max: 0.2 } });
const S: LongRangeSettings = {
  baseYear: BASE, runYears: [2027, 2028, 2029, 2030, 2031], draws: D, demoDraws: K, threshold: 0.667, speedMultipliers: MULT,
  constructionExtension: new Float64Array(D).fill(1), reformExtension: new Float64Array(D).fill(1), dissolutionShare: new Float64Array(D).fill(0.5),
};

test("balance = cumulative new homes + reform + vacant − net household growth since 2026; releases are not added", () => {
  const c = county((yi) => 10000 + 150 * yi, 100, 5);
  const reform = Array.from({ length: 5 }, () => new Float64Array(D).fill(20));
  const x = countyBalance(c, S, reform, "central");
  const i = LR_YEARS.indexOf(2036); // 10 years
  assert.equal(x.newHomes[i]![0], 1000);
  assert.equal(x.reform[i]![0], 200);
  assert.equal(x.vacant[i]![0], 50);
  assert.equal(x.netHouseholdGrowth[i]![0], 150 * 10);
  assert.equal(x.balance[i]![0], 1000 + 200 + 50 - 1500);
  assert.ok(releasesPath(c, S, "central")[0]![0]! > 0, "releases are reported");
});

test("after 2031 permits repeat the 2031 level × the extension factors", () => {
  const c = county(() => 10000);
  c.baselineYear[4] = new Float64Array(D).fill(200);
  const reform = Array.from({ length: 5 }, (_, h) => new Float64Array(D).fill(h === 4 ? 40 : 0));
  const s = { ...S, constructionExtension: new Float64Array(D).fill(0.5), reformExtension: new Float64Array(D).fill(2) };
  const x = countyBalance(c, s, reform, "central");
  const i31 = LR_YEARS.indexOf(2031), i32 = LR_YEARS.indexOf(2032);
  assert.equal(x.newHomes[i32]![0]! - x.newHomes[i31]![0]!, 100);
  assert.equal(x.reform[i32]![0]! - x.reform[i31]![0]!, 80);
});

test("flag rule: first likely-surplus year in 2030–2039 tips; with a 2027–2031 shortage it is the risk note", () => {
  // Households grow fast to 2031 then fall: shortage first, surplus later.
  const c = county((yi) => (yi <= 6 ? 10000 + 300 * yi : 10000 + 300 * 6 - 400 * (yi - 6)), 100);
  const f = flagOf(countyBalance(c, S, undefined, "central").balance, 0.667);
  assert.equal(f.short_term_shortage, true);
  assert.ok(f.first_likely_surplus_year !== null && f.first_likely_surplus_year >= 2032 && f.first_likely_surplus_year <= 2039);
  assert.equal(f.likely_tips_into_surplus_2030s, true);
  assert.equal(f.short_term_shortage_long_term_surplus_risk, true);
  assert.ok(panelNote(f, 0.667)!.includes(LONG_RANGE_LABEL));
  // Always short: no flag, no note.
  const g = flagOf(countyBalance(county((yi) => 10000 + 500 * yi), S, undefined, "central").balance, 0.667);
  assert.equal(g.status, "no likely surplus by 2040");
  assert.equal(panelNote(g, 0.667), null);
  // Surplus from the start: not "tipping in the 2030s".
  const h = flagOf(countyBalance(county(() => 10000), S, undefined, "central").balance, 0.667);
  assert.equal(h.status, "likely surplus before 2030");
  assert.equal(h.likely_tips_into_surplus_2030s, false);
  assert.equal(h.likely_surplus_sustained_from, 2027);
  assert.equal(h.dips_back_below_threshold, false);
});

test("sustained companion: a first crossing that falls back is marked, and the sustained year is later", () => {
  const p = [1, 1, 1, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1]; // 3 of 4 draws in surplus where 1, 1 of 4 where 0
  const b = p.map((x) => Float64Array.from(x ? [1, 1, 1, -1] : [1, -1, -1, -1]));
  const f = flagOf(b, 0.667);
  assert.equal(f.first_likely_surplus_year, 2027);
  assert.equal(f.dips_back_below_threshold, true);
  assert.equal(f.likely_surplus_sustained_from, 2033);
});

test("threshold: 2 of 4 draws in surplus is not 'likely'; 3 of 4 is", () => {
  const b = LR_YEARS.map(() => Float64Array.from([1, 1, -1, -1]));
  assert.equal(flagOf(b, 0.667).first_likely_surplus_year, null);
  const b3 = LR_YEARS.map(() => Float64Array.from([1, 1, 1, -1]));
  assert.equal(flagOf(b3, 0.667).first_likely_surplus_year, 2027);
});

test("release speed: faster releases lower household growth (raise the balance), slower ones raise it; central is unchanged", () => {
  const c = county((yi) => 10000 + 100 * yi);
  const central = countyBalance(c, S, undefined, "central").balance, fast = countyBalance(c, S, undefined, "faster").balance, slow = countyBalance(c, S, undefined, "slower").balance;
  for (let i = 0; i < LR_YEARS.length; i++) {
    assert.ok(fast[i]![0]! > central[i]![0]!);
    assert.ok(slow[i]![0]! < central[i]![0]!);
  }
  assert.ok(ownerGap(c, S, "central").every((a) => a.every((x) => x === 0)));
  assert.ok(MULT.slower["85_plus"] < 1 && MULT.faster["85_plus"] > 1);
  for (const b of BANDS) assert.ok(releasesPath(c, S, "faster")[3]![0]! > releasesPath(c, S, "central")[3]![0]! && MULT.faster[b] > 1);
  // Dissolution share 0: release speed does not change the balance (moves within the county keep a household).
  const s0 = { ...S, dissolutionShare: new Float64Array(D).fill(0) };
  assert.deepEqual(countyBalance(c, s0, undefined, "faster").balance, countyBalance(c, s0, undefined, "central").balance);
});

test("districts: population shares that add to 1 per county sum back to the county", () => {
  const x = countyBalance(county((yi) => 10000 + 120 * yi), S, undefined, "central").balance;
  const a = weightedSum([{ x, w: 0.3 }], LR_YEARS.length, D), b = weightedSum([{ x, w: 0.7 }], LR_YEARS.length, D);
  for (let i = 0; i < LR_YEARS.length; i++) for (let d = 0; d < D; d++) assert.ok(Math.abs(a[i]![d]! + b[i]![d]! - x[i]![d]!) < 1e-9);
});

test("parameter file validates, has a fixed 2/3 threshold and judgment ranges", () => {
  const f = parse(readFileSync("assumptions/reporting/long_range.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(f, "long_range.yaml"), []);
  const p = (id: string) => f.parameters.find((q) => q.id === id)!;
  assert.equal(p("lr_surplus_probability_threshold").value, 0.667);
  for (const id of ["lr_construction_extension_factor", "lr_reform_extension_factor", "lr_dissolution_share"]) assert.equal(p(id).evidence, "judgment");
});

test("D-165 high lock-in stress: central exits slowed (more households kept), releases × release × market; absent = unchanged", () => {
  const c = county(() => 10000, 100);
  const st = { ...S, stress: { release: 0.9, market: 0.95 } };
  assert.ok(ownerGap(c, S, "central").every((a) => a.every((x) => x === 0)), "no stress: no gap");
  const g = ownerGap(c, st, "central");
  assert.ok(g[g.length - 1]![0]! < 0, "slower exits leave more older-owner households");
  const r0 = releasesPath(c, S, "central")[0]![0]!, r1 = releasesPath(c, st, "central")[0]![0]!;
  assert.ok(Math.abs(r1 - r0 * 0.9 * 0.95) < 1e-9);
  const b0 = countyBalance(c, S, undefined, "central").balance, b1 = countyBalance(c, st, undefined, "central").balance;
  assert.ok(b1[b1.length - 1]![0]! < b0[b0.length - 1]![0]!, "kept households lower the balance");
  // Release-speed alternatives stay relative to the unstressed rates.
  assert.deepEqual(ownerGap(c, st, "slower"), ownerGap(c, S, "slower"));
});

test("D-165 stress parameter file validates; ranges triangular, multipliers within (0, 1], uplift within [0, 0.5)", () => {
  const f = parse(readFileSync("assumptions/reporting/stress_lockin.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(f, "stress_lockin.yaml"), []);
  const d = (id: string) => f.parameters.find((q) => q.id === id)!.distribution as { type: string; min: number; mode: number; max: number };
  for (const q of f.parameters) assert.equal((q.distribution as { type: string }).type, "triangular");
  for (const id of ["sl_release_rate_multiplier", "sl_share_to_market_multiplier"]) assert.ok(d(id).max <= 1 && d(id).min > 0 && d(id).min <= d(id).mode && d(id).mode <= d(id).max, id);
  assert.ok(d("sl_new_construction_uplift").min >= 0 && d("sl_new_construction_uplift").max < 0.5);
});

test("D-165 stress absent: balance identical to the settings without the option", () => {
  const c = county((yi) => 10000 + 120 * yi, 90, 3);
  assert.deepEqual(countyBalance(c, { ...S }, undefined, "central"), countyBalance(c, S, undefined, "central"));
  assert.deepEqual(releasesPath(c, { ...S, stress: undefined }, "central"), releasesPath(c, S, "central"));
});
