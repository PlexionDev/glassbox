/**
 * Summary statistics for simulation draws.
 *
 * What:   Quantiles (P10/P50/P90), means, medians, and the share of draws that
 *         reach a goal ("odds").
 * Why:    Every result is reported as a range with odds, never a lone number
 *         (CLAUDE.md §0, §4.5).
 * Method: Quantiles use linear interpolation between order statistics
 *         (Hyndman & Fan type 7, the default in R and NumPy).
 */

export interface Range {
  p10: number;
  p50: number;
  p90: number;
}

export function quantile(sorted: ArrayLike<number>, q: number): number {
  const n = sorted.length;
  if (n === 0) throw new Error("quantile of empty sample");
  const h = (n - 1) * q;
  const lo = Math.floor(h);
  const hi = Math.min(lo + 1, n - 1);
  return sorted[lo]! + (h - lo) * (sorted[hi]! - sorted[lo]!);
}

export function range(draws: ArrayLike<number>): Range {
  const s = Float64Array.from(draws).sort();
  return { p10: quantile(s, 0.1), p50: quantile(s, 0.5), p90: quantile(s, 0.9) };
}

export function mean(xs: ArrayLike<number>): number {
  let s = 0;
  for (let i = 0; i < xs.length; i++) s += xs[i]!;
  return s / xs.length;
}

export function median(xs: ArrayLike<number>): number {
  return quantile(Float64Array.from(xs).sort(), 0.5);
}

/** Share of draws at or above `goal`. */
export function oddsAtLeast(draws: ArrayLike<number>, goal: number): number {
  let k = 0;
  for (let i = 0; i < draws.length; i++) if (draws[i]! >= goal) k++;
  return k / draws.length;
}
