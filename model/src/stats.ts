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

/** Quantile levels saved beside a range (E-108, D-146): p05 to p95 in 5-point steps (deciles p05-p95 in 10-point
 *  steps, p10-p90, and p25/p75), so 50% and any other central coverage is measurable from saved outputs. */
export const QUANTILE_LEVELS = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95] as const;

/** Key of a quantile level: 0.05 -> "p05", 0.5 -> "p50". */
export const quantileKey = (q: number): string => `p${String(Math.round(q * 100)).padStart(2, "0")}`;

/** The draws' quantiles at QUANTILE_LEVELS (same type-7 rule as `range`, so p10/p50/p90 equal `range`'s). */
export function quantiles(draws: ArrayLike<number>): Record<string, number> {
  const s = Float64Array.from(draws).sort();
  return Object.fromEntries(QUANTILE_LEVELS.map((q) => [quantileKey(q), quantile(s, q)]));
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
