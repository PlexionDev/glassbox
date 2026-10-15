/**
 * Sensitivity — which assumptions matter most (CLAUDE.md §4.5).
 *
 * What:   Two views for any scenario:
 *         1. Tornado: re-run the scenario with one parameter pinned at its
 *            10th percentile, then its 90th, everything else still varying;
 *            the swing in the statewide median shows how much that one
 *            assumption moves the answer.
 *         2. Variance shares: across the main run's draws, the share of the
 *            spread in the statewide result that lines up with each
 *            parameter (squared correlation). The rest comes from the
 *            simulated futures and interactions.
 * Why:    Judges and legislators need to see which assumptions decide the
 *         answer, especially the ones labeled "judgment".
 * Method: one-at-a-time (tornado) and first-order correlation (shares) —
 *         simple, transparent, and stated as approximations.
 */

import type { Draws } from "./params.ts";
import { quantile } from "./stats.ts";

export interface TornadoBar {
  id: string;
  /** Parameter value at its 10th / 90th percentile. */
  lowValue: number;
  highValue: number;
  /** Statewide median result with the parameter pinned low / high. */
  resultAtLow: number;
  resultAtHigh: number;
  swing: number;
}

/** Copy of `params` with one parameter pinned to a single value in every draw. */
export function pinned(params: Draws, id: string, value: number): Draws {
  const out: Draws = new Map(params);
  const len = params.get(id)?.length ?? 0;
  out.set(id, new Float64Array(len).fill(value));
  return out;
}

function varies(xs: Float64Array): boolean {
  for (let i = 1; i < xs.length; i++) if (xs[i] !== xs[0]) return true;
  return false;
}

export function tornado(run: (p: Draws) => number, params: Draws, ids: string[]): TornadoBar[] {
  const bars: TornadoBar[] = [];
  for (const id of ids) {
    const xs = params.get(id);
    if (!xs || !varies(xs)) continue;
    const sorted = Float64Array.from(xs).sort();
    const lowValue = quantile(sorted, 0.1);
    const highValue = quantile(sorted, 0.9);
    const resultAtLow = run(pinned(params, id, lowValue));
    const resultAtHigh = run(pinned(params, id, highValue));
    bars.push({ id, lowValue, highValue, resultAtLow, resultAtHigh, swing: Math.abs(resultAtHigh - resultAtLow) });
  }
  return bars.sort((a, b) => b.swing - a.swing);
}

function correlation(x: ArrayLike<number>, y: ArrayLike<number>): number {
  const n = x.length;
  let mx = 0, my = 0;
  for (let i = 0; i < n; i++) { mx += x[i]!; my += y[i]!; }
  mx /= n; my /= n;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < n; i++) {
    const dx = x[i]! - mx, dy = y[i]! - my;
    sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
  }
  return sxx > 0 && syy > 0 ? sxy / Math.sqrt(sxx * syy) : 0;
}

export interface VarianceShare {
  id: string;
  /** Pearson correlation of the parameter with the statewide result across draws. */
  correlation: number;
  /** Squared correlation: approximate share of the result's spread tied to this parameter alone. */
  share: number;
}

export function varianceShares(params: Draws, outcome: Float64Array, ids: string[]): { shares: VarianceShare[]; other: number } {
  const shares = ids
    .filter((id) => params.has(id) && varies(params.get(id)!))
    .map((id) => {
      const r = correlation(params.get(id)!, outcome);
      return { id, correlation: r, share: r * r };
    })
    .sort((a, b) => b.share - a.share);
  const explained = shares.reduce((s, x) => s + x.share, 0);
  return { shares, other: Math.max(0, 1 - explained) };
}
