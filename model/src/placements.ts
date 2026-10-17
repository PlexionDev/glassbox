/**
 * Manufactured homes placed: the net-homes line outside permit counts (E-088, D-124).
 *
 * What:   New manufactured homes placed for residential use in a state over the run's years, with a range, split to
 *         counties. Reported on its own labelled line beside net homes, never added to permits or to "new permitted".
 * Why:    Census building permits (BPS) leave out manufactured homes, so net homes (new permitted + long-term vacant
 *         returned, D-061) miss them. The Census Manufactured Housing Survey counts them as shipments to each state
 *         and placements (by region since 2014).
 * Method: Per draw d: homes per year = the state's mean 2021-2025 shipments × r_d × exp(e_d), held flat over the run's
 *         years; r_d ~ triangular(the region's lowest yearly placements ÷ shipments 2021-2025, the five-year pooled
 *         ratio, the highest yearly ratio); e_d ~ Normal(0, s), s = the spread of the log error of the same method
 *         across states in 2009-2013, the last years with published state placements
 *         (validation/manufactured_placements.json, pipeline/mh_placements.py). Its own random stream (run seed ×
 *         a fixed label), so no other draw changes. Counties: by their share of the state's mobile homes (ACS B25024).
 *         Independent of the permit draws (no correlation modeled).
 */

import { makeRng, sample } from "./rng.ts";

export interface PlacementBaseline {
  /** Mean annual manufactured-home shipments to the state, 2021-2025. */
  shipmentsPerYear: number;
  /** The region's placements ÷ shipments: lowest yearly, pooled five-year, highest yearly (2021-2025). */
  ratio: { min: number; mode: number; max: number };
  /** Standard deviation of ln(implied ÷ published) state placements, 2009-2013. */
  splitLogSd: number;
}

/** The stream label: changing it changes the placement draws only. */
export const PLACEMENT_STREAM = "mh_placements_baseline";

/** FNV-1a of a string (as params.ts), for this line's own random stream. */
function fnv(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

/** Manufactured homes placed in the state over `years` years, one value per draw (never negative). */
export function placementDraws(b: PlacementBaseline, years: number, draws: number, seed: number): Float64Array {
  if (!(b.ratio.min <= b.ratio.mode && b.ratio.mode <= b.ratio.max) || b.ratio.min < 0) throw new Error("placements: ratio needs 0 ≤ min ≤ mode ≤ max");
  if (!(b.splitLogSd >= 0) || !(b.shipmentsPerYear >= 0)) throw new Error("placements: shipments and spread must be ≥ 0");
  const rng = makeRng((seed ^ fnv(PLACEMENT_STREAM)) >>> 0);
  const tri = b.ratio.max > b.ratio.min ? { type: "triangular" as const, ...b.ratio } : { type: "fixed" as const };
  const out = new Float64Array(draws);
  for (let d = 0; d < draws; d++) {
    const r = sample(tri, b.ratio.mode, rng);
    const e = sample({ type: "normal", mean: 0, sd: b.splitLogSd }, 0, rng);
    out[d] = Math.max(0, b.shipmentsPerYear * r * Math.exp(e) * years);
  }
  return out;
}

/** Split state draws to counties by shares (normalised to 1; all zero shares give zeros). */
export function splitByShare(state: Float64Array, shares: number[]): Float64Array[] {
  const t = shares.reduce((a, x) => a + Math.max(0, x), 0);
  return shares.map((x) => Float64Array.from(state, (v) => (t > 0 ? (v * Math.max(0, x)) / t : 0)));
}

/** Draw-wise sum (net homes + placements): a separate total; the permit draws are read, never changed. */
export function addDraws(a: ArrayLike<number>, b: ArrayLike<number>): Float64Array {
  if (a.length !== b.length) throw new Error("addDraws: draw counts differ");
  return Float64Array.from({ length: a.length }, (_, d) => a[d]! + b[d]!);
}
