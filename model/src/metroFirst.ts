/**
 * Metro-first baseline structure (E-120, D-154; candidate, not production unless adopted).
 *
 * What:   Forecast each aggregate first — a metropolitan area's counties inside one state, or the state's non-metro
 *         remainder — with the baseline's own method (runBaseline on the aggregate series), then allocate every draw
 *         to the aggregate's counties by their shares:
 *           recent share  r_i = recent annual mean_i ÷ Σ recent annual means (start-level years)
 *           long-run share l_i = fit-window annual mean_i ÷ Σ fit-window annual means
 *           share          s_i ∝ (1 − λ_i)·r_i + λ_i·l_i,  λ_i = k ÷ (k + permits in the start-level years)  (D-136:
 *                          pulled toward the long-run share where the recent level rests on few permits; k = 0: none)
 *         County ranges keep county-level noise: each draw d multiplies s_i by exp(ε_id), ε drawn from out-of-sample
 *         share-allocation errors (centred: width only), then the weights are renormalised within the aggregate so the
 *         counties add up to the aggregate's draw: aggregate uncertainty plus share-allocation error.
 * Why:    Paul (2026-10-17): "forecast at metro/state level first, then allocate to counties by their recent shares,
 *         so shared metro cycles are captured."
 * Inputs: the state's aligned county panel, a group for every county, the baseline settings for the aggregate run
 *         (its persistence estimated on the aggregate panel and its range widths per aggregate by the caller), k and
 *         the share-error pools.
 * Output: a BaselineResult for the counties (same order as the input), with county and county-year draws.
 * Note:   A one-county aggregate reproduces runBaseline on that county except for its range widths (the aggregate's).
 */

import { makeRng } from "./rng.ts";
import { mean, range } from "./stats.ts";
import { detrend, runBaseline, type BaselineInput, type BaselineResult, type BaselineSettings, type CountyBaseline } from "./baseline.ts";

export const METRO_FIRST_METHOD = "baseline-v1-metro-first";

export interface Groups {
  /** Aggregate series, one per group (geoid = group id). */
  input: BaselineInput;
  /** Indices into the county input of each group's members, in group order. */
  members: number[][];
}

/** Sum the counties of each group into one aggregate series (groups in order of first appearance). */
export function buildGroups(input: BaselineInput, groupOf: (geoid: string) => string): Groups {
  const order: string[] = [];
  const idx = new Map<string, number[]>();
  input.counties.forEach((c, i) => {
    const g = groupOf(c.geoid);
    if (!idx.has(g)) { idx.set(g, []); order.push(g); }
    idx.get(g)!.push(i);
  });
  const members = order.map((g) => idx.get(g)!);
  const counties = order.map((g, j) => ({
    geoid: g, name: g,
    units: input.years.map((_, t) => members[j]!.reduce((a, i) => a + input.counties[i]!.units[t]!, 0)),
  }));
  return { input: { years: input.years, counties }, members };
}

/** Allocation shares of a group's members (sum 1): recent share pulled toward the long-run share by λ = k/(k + n). */
export function allocationShares(recent: number[], longRun: number[], startLevelYears: number, k: number): number[] {
  const n = recent.length;
  const sr = recent.reduce((a, b) => a + b, 0), sl = longRun.reduce((a, b) => a + b, 0);
  const s = recent.map((r, i) => {
    const rs = sr > 0 ? r / sr : sl > 0 ? longRun[i]! / sl : 1 / n;
    const ls = sl > 0 ? longRun[i]! / sl : 1 / n;
    const lam = k > 0 ? k / (k + startLevelYears * r) : 0;
    return (1 - lam) * rs + lam * ls;
  });
  const tot = s.reduce((a, b) => a + b, 0);
  return tot > 0 ? s.map((x) => x / tot) : s.map(() => 1 / n);
}

/** One out-of-sample share row: a county of a multi-county group with its group's actual total. */
export interface ShareRow {
  group: string;
  /** Recent and fit-window annual means of the county. */
  recent: number;
  longRun: number;
  /** Five-year actual of the county and of its whole group. */
  actual: number;
  groupActual: number;
}

/** Share-allocation log errors log((a + 1) ÷ (s·A + 1)) of rows at pooling strength k, in the order of `rows` (shares within `group`). */
export function shareErrors(rows: ShareRow[], startLevelYears: number, k: number): number[] {
  const out = new Array<number>(rows.length);
  const by = Map.groupBy(rows.map((r, i) => ({ r, i })), (x) => x.r.group);
  for (const xs of by.values()) {
    const s = allocationShares(xs.map((x) => x.r.recent), xs.map((x) => x.r.longRun), startLevelYears, k);
    xs.forEach((x, j) => { out[x.i] = Math.log((x.r.actual + 1) / (s[j]! * x.r.groupActual + 1)); });
  }
  return out;
}

/** k on a grid minimising mean |share error|; ties go to the smaller k. */
export function fitPoolingK(rows: ShareRow[], startLevelYears: number, grid: number[]): { k: number; meanAbs: number } {
  let best = { k: grid[0]!, meanAbs: Infinity };
  for (const k of [...grid].sort((a, b) => a - b)) {
    const e = shareErrors(rows, startLevelYears, k);
    const m = e.reduce((a, x) => a + Math.abs(x), 0) / Math.max(1, e.length);
    if (m < best.meanAbs - 1e-12) best = { k, meanAbs: m };
  }
  return best;
}

export interface MetroFirstOptions {
  /** Pooling strength k of the share pull (permits). */
  poolingK: number;
  /** Centred, sorted share-allocation errors for a county (by its recent permits); absent or < 2 values = no share noise. */
  shareErrors?: (geoid: string, recentPermits: number) => Float64Array | undefined;
}

/**
 * Allocate an aggregate run's draws to counties. `groupRun` must be runBaseline on `groups.input` with
 * keepCountyYearDraws; its draws are not modified.
 */
export function allocateToCounties(input: BaselineInput, groups: Groups, groupRun: BaselineResult, s: BaselineSettings, o: MetroFirstOptions): BaselineResult {
  const W = s.fitWindowYears, L = s.startLevelYears;
  const gyd = groupRun.countyYearDraws;
  if (!gyd) throw new Error("allocateToCounties: the aggregate run needs keepCountyYearDraws");
  const H = groupRun.years.length, D = s.draws;
  const countyYear: Float64Array[][] = input.counties.map(() => Array.from({ length: H }, () => new Float64Array(D)));
  const totals: Float64Array[] = input.counties.map(() => new Float64Array(D));
  groups.members.forEach((mem, j) => {
    const recent = mem.map((i) => mean(input.counties[i]!.units.slice(-W).slice(-L)));
    const longRun = mem.map((i) => mean(input.counties[i]!.units.slice(-W)));
    const sh = allocationShares(recent, longRun, L, o.poolingK);
    const errs = mem.map((i, m) => (mem.length > 1 ? o.shareErrors?.(input.counties[i]!.geoid, L * recent[m]!) : undefined));
    const rngs = mem.map((i) => makeRng((s.seed ^ fnv(`share|${input.counties[i]!.geoid}`)) >>> 0));
    const w = new Float64Array(mem.length);
    for (let d = 0; d < D; d++) {
      let tot = 0;
      for (let m = 0; m < mem.length; m++) {
        const e = errs[m];
        let f = 1;
        if (e && e.length > 1) {
          const pos = rngs[m]!() * (e.length - 1);
          const lo = Math.floor(pos), hi = Math.min(e.length - 1, lo + 1);
          f = Math.exp(e[lo]! + (e[hi]! - e[lo]!) * (pos - lo));
        }
        w[m] = sh[m]! * f;
        tot += w[m]!;
      }
      for (let m = 0; m < mem.length; m++) {
        const q = tot > 0 ? w[m]! / tot : 1 / mem.length;
        const i = mem[m]!;
        for (let h = 0; h < H; h++) {
          const x = gyd[j]![h]![d]! * q;
          countyYear[i]![h]![d] = x;
          totals[i]![d]! += x;
        }
      }
    }
  });
  const counties: CountyBaseline[] = input.counties.map((c, i) => ({
    geoid: c.geoid, name: c.name, recentAnnualMean: mean(c.units.slice(-W).slice(-L)),
    trendLog: detrend(c.units.slice(-W).map(Math.log1p)).trendLog,
    byYear: countyYear[i]!.map(range), total: range(totals[i]!),
  }));
  return {
    method: METRO_FIRST_METHOD, years: groupRun.years, bridgeYears: groupRun.bridgeYears, fitYears: groupRun.fitYears, counties,
    state: { recentAnnualMean: counties.reduce((a, c) => a + c.recentAnnualMean, 0), byYear: groupRun.state.byYear, total: groupRun.state.total },
    stateTotalDraws: groupRun.stateTotalDraws, countyTotalDraws: totals, countyYearDraws: countyYear,
  };
}

/**
 * E-137 (D-177, candidate): scale aggregate j's draws (every year, every draw, one factor) so the median of its five-year
 * totals equals `median` (the state cycle forecast). Shape and relative width are kept; the result's summaries for the
 * group (and the state, when the run has one group) are recomputed. A run whose median total is 0 gets median ÷ years
 * added to every year of every draw instead (a level, no width).
 */
export function scaleGroupDraws(run: BaselineResult, j: number, median: number): void {
  const gyd = run.countyYearDraws?.[j];
  if (!gyd) throw new Error("scaleGroupDraws: the aggregate run needs keepCountyYearDraws");
  const H = gyd.length, D = gyd[0]!.length;
  const tot = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) tot[d]! += gyd[h]![d]!;
  const med = range(tot).p50;
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) gyd[h]![d] = med > 0 ? gyd[h]![d]! * (median / med) : gyd[h]![d]! + median / H;
  tot.fill(0);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) tot[d]! += gyd[h]![d]!;
  const ctd = run.countyTotalDraws?.[j];
  if (ctd) ctd.set(tot); // keepCountyDraws runs: the group's five-year totals follow the scaled years
  const c = run.counties[j]!;
  run.counties[j] = { ...c, byYear: gyd.map(range), total: range(tot) };
  if (run.counties.length === 1) {
    run.stateTotalDraws = tot;
    run.state = { ...run.state, byYear: gyd.map(range), total: range(tot) };
  }
}

/** Convenience: aggregate run then allocation (settings.persistence and rangeErrors apply to the aggregates). */
export function runMetroFirst(input: BaselineInput, groupOf: (geoid: string) => string, s: BaselineSettings, o: MetroFirstOptions): BaselineResult {
  const g = buildGroups(input, groupOf);
  const run = runBaseline(g.input, s, { keepCountyYearDraws: true });
  return allocateToCounties(input, g, run, s, o);
}

function fnv(x: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < x.length; i++) h = Math.imul(h ^ x.charCodeAt(i), 0x01000193);
  return h >>> 0;
}
