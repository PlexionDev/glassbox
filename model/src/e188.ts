/**
 * E-188 freeze-4 candidate (docs/FREEZE-4-REGISTRATION.md, validation/accuracy/e188_registration.json; D-323, D-325,
 * implemented under D-326). Pure functions only; every setting below is fixed by the registration.
 *
 * What:   Point rules C3 (equal-weight combination of last1, last3 and avg5 in log(x + 1)), C4 (state-pooled damped
 *         momentum, k = 2 for years 1 to 5 and 2.5 for years 2 to 6), C5 (pull of the 1 to 4 unit series toward its
 *         normal level, beta fitted elsewhere by least absolute deviations) and the champion's county median
 *         M = F5(u14) + F4(u5); ranges C2 (county residual by county type and as-of size band, plus one state shock per
 *         state, origin and draw shared by the state's counties) mapped with C1 on log(x + 1).
 * Why:    An internal accuracy review (2026-11-07) found the held level biased by phase of the cycle and the ranges
 *         applied on the wrong scale; E-188 registers these five changes and the gate that decides them.
 * Off by default: nothing here runs unless a caller selects it (production stays at freeze-3, D-326).
 */

import { makeRng, randInt } from "./rng.ts";

/** k for the momentum term C4, by scored window (registration C4: half the undamped trend to the window's centre). */
export const E188_K = { y1_5: 2.0, y2_6: 2.5 } as const;
/** As-of five-year total (units_total over o-4..o) band edges, the D-207 bins: band 1 < 20; 2: 20..100; 3: over 100 to 1,000; 4: over 1,000. */
export function sizeBand(t5: number): 1 | 2 | 3 | 4 {
  return t5 < 20 ? 1 : t5 <= 100 ? 2 : t5 <= 1000 ? 3 : 4;
}
/** C2 pool floor: fewer rows than this and the next pool is used (band, then type, then all counties). */
export const E188_POOL_FLOOR = 200;

/** Recent levels of one annual series at an origin: last1 = X(o), last3 = mean X(o-2..o), avg5 = mean X(o-4..o). */
export interface Levels { last1: number; last3: number; avg5: number }

/** The ablations the registration names; each switches one component off (champion: all on). */
export type E188Variant = "champion" | "no_C1" | "no_C2" | "no_C3" | "no_C4" | "no_C5";
export const E188_VARIANTS: readonly E188Variant[] = ["champion", "no_C1", "no_C2", "no_C3", "no_C4", "no_C5"];

/** C3: log1p(F3) = (1/3)[log1p(5 last1) + log1p(5 last3) + log1p(5 avg5)], a five-year total. */
export function pointC3(x: Levels): number {
  return Math.expm1((Math.log1p(5 * x.last1) + Math.log1p(5 * x.last3) + Math.log1p(5 * x.avg5)) / 3);
}

/** The level a variant without C3 uses: 5 x last3. */
export const pointLast3 = (x: Levels): number => 5 * x.last3;

/** C4 signal: one-year growth of the state's total units, log((last1 + 1) / (last3 + 1)). */
export function stateMomentum(last1: number, last3: number): number {
  return Math.log((last1 + 1) / (last3 + 1));
}

/** C4: F4 = max(0, (F3 + 1) exp(k g) - 1). */
export function momentumShift(f3: number, k: number, g: number): number {
  return Math.max(0, (f3 + 1) * Math.exp(k * g) - 1);
}

/** C5 gap: log1p(last3 of u14) - log1p(N), N the county's normal annual u14 (undefined: no pull). */
export function normalGap(last3u14: number, normal: number | undefined): number {
  return normal === undefined ? 0 : Math.log1p(last3u14) - Math.log1p(normal);
}

/** C5: F5 = max(0, (F4 + 1) exp(beta gap) - 1). */
export function pullC5(f4: number, beta: number, gap: number): number {
  return Math.max(0, (f4 + 1) * Math.exp(beta * gap) - 1);
}

/** Inputs of the champion's county median at one origin and window. */
export interface E188PointInputs {
  u14: Levels;
  u5: Levels;
  /** The county's normal annual u14 (mean over 1990..o-3, at least 3 years), or undefined (no pull). */
  normal: number | undefined;
  /** State momentum g(j, o). */
  g: number;
  /** k for the window (E188_K). */
  k: number;
  /** C5 coefficient for the origin, window and variant (0 where none is fitted). */
  beta: number;
  /** D-327 (amendment 2, c5_gap "state_demeaned"): the median gap of the state's counties with a normal at the origin,
   * subtracted from the county's gap before the pull (absent or 0: the raw gap, as registered). */
  gapOffset?: number;
}

/** Point forecasts of one county by series: F3, F4 and F5 (u5 has no C5 term), and the county median M. */
export function e188Point(x: E188PointInputs, variant: E188Variant = "champion"): { f3u14: number; f3u5: number; f4u14: number; f4u5: number; f5u14: number; median: number } {
  const lvl = variant === "no_C3" ? pointLast3 : pointC3;
  const k = variant === "no_C4" ? 0 : x.k;
  const beta = variant === "no_C5" ? 0 : x.beta;
  const f3u14 = lvl(x.u14), f3u5 = lvl(x.u5);
  const f4u14 = momentumShift(f3u14, k, x.g), f4u5 = momentumShift(f3u5, k, x.g);
  const gap = x.normal === undefined ? 0 : normalGap(x.u14.last3, x.normal) - (x.gapOffset ?? 0);
  const f5u14 = pullC5(f4u14, beta, gap);
  return { f3u14, f3u5, f4u14, f4u5, f5u14, median: f5u14 + f4u5 };
}

/** FNV-1a 32-bit hash of a string (the repository's seed hash, as baseline.ts uses for county streams). */
export function fnv1a(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

/** Seed of a state's shock stream: seed XOR hash('e188|S|' + state + '|' + origin). */
export const e188StateSeed = (seed: number, state: string, origin: number): number => (seed ^ fnv1a(`e188|S|${state}|${origin}`)) >>> 0;
/** Seed of a county's residual stream: seed XOR hash('e188|r|' + geoid + '|' + origin). */
export const e188CountySeed = (seed: number, geoid: string, origin: number): number => (seed ^ fnv1a(`e188|r|${geoid}|${origin}`)) >>> 0;

/** A seeded random permutation of 0..D-1 (Fisher-Yates on the repository rng). */
export function seededPermutation(D: number, seed: number): Uint32Array {
  const p = Uint32Array.from({ length: D }, (_, i) => i);
  const rng = makeRng(seed);
  for (let i = D - 1; i > 0; i--) {
    const j = randInt(rng, i + 1);
    const t = p[i]!; p[i] = p[j]!; p[j] = t;
  }
  return p;
}

/** Linear interpolation of a sorted sample at u in [0, 1], position u (n - 1): the rule calibrateDraws uses. */
export function interpSorted(q: ArrayLike<number>, u: number): number {
  const n = q.length;
  if (n === 0) throw new Error("interpSorted: empty pool");
  const pos = u * (n - 1);
  const lo = Math.floor(pos), hi = Math.min(n - 1, lo + 1);
  return q[lo]! + (q[hi]! - q[lo]!) * (pos - lo);
}

/** The state shock S(j, d) = QS((pi_j(d) + 0.5) / D) for every draw, QS the sorted centred state errors. */
export function stateShockDraws(stateQ: ArrayLike<number>, D: number, seed: number): Float64Array {
  const pi = seededPermutation(D, seed);
  return Float64Array.from({ length: D }, (_, d) => interpSorted(stateQ, (pi[d]! + 0.5) / D));
}

/**
 * C1 with the explicit point rule (registration C1, "anchor"): the draws are rescaled by f = M / m so their median is M
 * (m = the simulated median, element floor(D / 2) as in runBaseline); with m = 0 every year of every draw becomes M / H.
 */
export function anchorToMedian(total: Float64Array, yearDraws: Float64Array[], median: number): void {
  const D = total.length, H = yearDraws.length;
  const m = Float64Array.from(total).sort()[Math.floor(D / 2)]!;
  if (m > 0) {
    const f = median / m;
    for (let d = 0; d < D; d++) total[d]! *= f;
    for (const yd of yearDraws) for (let d = 0; d < D; d++) yd[d]! *= f;
  } else {
    for (const yd of yearDraws) yd.fill(median / H);
    total.fill(median);
  }
}

/**
 * C2 with C1: draw d of county c gets the total max(0, (M + 1) exp(S(j, d) + r(c, d)) - 1), r(c, d) =
 * Qr((rho_c(d) + 0.5) / D) from the county's residual pool (sorted, centred) and its own seeded permutation rho_c;
 * every year of the draw is scaled by that total over the draw's simulated total (simulated total 0: total / H per year).
 * mapping "multiplicative" is the no_C1 ablation: M exp(S + r).
 */
export function calibrateDrawsTwoLevel(total: Float64Array, yearDraws: Float64Array[], median: number, residualQ: ArrayLike<number>, stateShock: ArrayLike<number>,
  seed: number, mapping: "log1p" | "multiplicative" = "log1p"): void {
  const D = total.length, H = yearDraws.length;
  if (stateShock.length !== D) throw new Error("calibrateDrawsTwoLevel: one state shock per draw");
  const rho = seededPermutation(D, seed);
  for (let d = 0; d < D; d++) {
    const x = stateShock[d]! + interpSorted(residualQ, (rho[d]! + 0.5) / D);
    const target = mapping === "log1p" ? Math.max(0, (median + 1) * Math.exp(x) - 1) : median * Math.exp(x);
    const sim = total[d]!;
    if (sim > 0) { const f = target / sim; for (const yd of yearDraws) yd[d]! *= f; }
    else for (const yd of yearDraws) yd[d] = target / H;
    total[d] = target;
  }
}

/** Phase of a scored window (registration phase_rule): bust if 3 or more window years lie in 1990-1991 or 2006-2011, expansion if none, turn otherwise. */
export function windowPhase(first: number, last: number): "bust" | "expansion" | "turn" {
  let n = 0;
  for (let y = first; y <= last; y++) if (y === 1990 || y === 1991 || (y >= 2006 && y <= 2011)) n++;
  return n >= 3 ? "bust" : n === 0 ? "expansion" : "turn";
}
