/**
 * Summary statistics for draws: median and 80% range (P10 to P90).
 * Linear interpolation between order statistics.
 */
import type { Summary } from "./contract.ts";

export function quantileSorted(sorted: readonly number[], p: number): number {
  if (sorted.length === 0) throw new Error("quantile of an empty series");
  const pos = (sorted.length - 1) * p;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  const a = sorted[lo] as number;
  const b = sorted[hi] as number;
  return a + (b - a) * (pos - lo);
}

export function summarize(draws: readonly number[]): Summary {
  const s = [...draws].sort((x, y) => x - y);
  return { p10: quantileSorted(s, 0.1), p50: quantileSorted(s, 0.5), p90: quantileSorted(s, 0.9) };
}

export function formatCount(n: number): string {
  return Math.round(n).toLocaleString("en-US");
}
