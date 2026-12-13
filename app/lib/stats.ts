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

/** A whole number with thousands separators, unrounded beyond the nearest whole: for counts that are not modelled home
 *  figures (years of data, numbers of places, simulated futures, dollars) and for "show the math" arithmetic. */
export function formatWhole(n: number): string {
  const r = Math.round(n);
  return (r === 0 ? 0 : r).toLocaleString("en-US");
}

/**
 * The display rounding for home counts shown to people (D-537; four of five judges called figures such as 8,232 false
 * precision). Under 100: the whole number. Under 1,000: the nearest 10. Under 100,000: the nearest 100. From 100,000:
 * three significant figures. Ranges are rounded the same way, end by end. Data files, run files and replication
 * outputs keep full precision; R14 (tools/brief_check.py rule "homes") re-applies this rule to every shown figure.
 */
export function homesStep(n: number): number {
  const a = Math.floor(Math.abs(n) + 0.5);
  if (a < 100) return 1;
  if (a < 1000) return 10;
  if (a < 100000) return 100;
  return 10 ** (Math.floor(Math.log10(a)) - 2);
}
export function roundHomes(n: number): number {
  const step = homesStep(n);
  const r = Math.sign(n) * Math.floor(Math.abs(n) / step + 0.5) * step;
  return r === 0 ? 0 : r;
}

/** The rounding rule in words, stated once on the methods page (docs/MODEL_AND_ASSUMPTIONS.md) and in "About these labels". */
export const ROUNDING_RULE = "Home counts are rounded before they are shown, because the model is not precise to the last home: under 1,000 to the nearest 10, under 100,000 to the nearest 100, and above that to three significant figures (8,232 is shown as 8,200; 138,620 as 139,000). Both ends of a range are rounded the same way. Very small counts, under 100, are shown as whole numbers. Counts already recorded, such as past permits and past test results, are shown as recorded. The run files, the data files and the replication outputs keep every figure at full precision, and the number check re-reads each shown figure from its file and re-applies this rule.";

/** A modelled home count as shown on screen and in print: rounded by roundHomes, with thousands separators. */
export function formatCount(n: number): string {
  return formatWhole(roundHomes(n));
}
