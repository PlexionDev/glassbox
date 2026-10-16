/**
 * Forecast evaluation scores for back-tests (E-058).
 *
 * What:   Log error, 80% interval score, pinball loss, MASE, an empirical quantile of centred errors, and the mean of
 *         paired differences with a standard error clustered by a group (state) and a cluster bootstrap CI.
 * Why:    A back-test claim ("beats the last-5-year average") needs a proper score for ranges as well as medians, and an
 *         SE that treats every forecast for one state as one cluster: a state's counties and its repeated origins
 *         share shocks, so counting them as independent overstates precision.
 * Method: Scores are on log(units + 1), the scale of the back-test's log errors, so a county of 50 homes and one of
 *         50,000 weigh alike.
 *           interval score (Gneiting & Raftery 2007, eq. 43), alpha = 0.2 for an 80% range:
 *             (U − L) + (2/alpha)(L − Y)⁺ + (2/alpha)(Y − U)⁺
 *           pinball loss at quantile tau: (Y − Q)(tau − 1[Y < Q])
 *           MASE (Hyndman & Koehler 2006): |actual − forecast| over the in-sample mean absolute one-step change,
 *             both in the same units (here a five-year total against 5 × the annual one-step change)
 *           clustered SE of a mean: sqrt(G/(G−1) · Σ_g (Σ_{i∈g} (d_i − d̄))²) / N (Liang & Zeger 1986, CR1 small-sample)
 *           cluster bootstrap: resample whole clusters with replacement, 2.5th and 97.5th percentiles of the mean.
 * Pure functions: no I/O.
 */

import { makeRng, randInt } from "./rng.ts";

/** Log error, + = forecast too low. */
export const logError = (actual: number, forecast: number): number => Math.log((actual + 1) / (forecast + 1));

/** 80% (alpha = 0.2) interval score on log(units + 1). Lower is better. */
export function intervalScoreLog(actual: number, lo: number, hi: number, alpha = 0.2): number {
  const y = Math.log1p(actual), l = Math.log1p(Math.max(0, lo)), u = Math.log1p(Math.max(0, hi));
  return (u - l) + (2 / alpha) * Math.max(0, l - y) + (2 / alpha) * Math.max(0, y - u);
}

/** Pinball (quantile) loss at quantile tau on log(units + 1). */
export function pinballLog(actual: number, q: number, tau: number): number {
  const y = Math.log1p(actual), f = Math.log1p(Math.max(0, q));
  return (y - f) * (tau - (y < f ? 1 : 0));
}

/** Mean absolute one-step change of a series (the in-sample naive error that scales MASE); NaN if fewer than 2 values. */
export function naiveScale(series: ArrayLike<number>): number {
  if (series.length < 2) return NaN;
  let s = 0;
  for (let t = 1; t < series.length; t++) s += Math.abs(series[t]! - series[t - 1]!);
  return s / (series.length - 1);
}

/** Linear-interpolated quantile of a SORTED array, the same rule calibrateDraws uses (position u·(n − 1)). */
export function sortedQuantile(sorted: ArrayLike<number>, u: number): number {
  const n = sorted.length;
  const pos = Math.min(1, Math.max(0, u)) * (n - 1);
  const lo = Math.floor(pos), hi = Math.min(n - 1, lo + 1);
  return sorted[lo]! + (sorted[hi]! - sorted[lo]!) * (pos - lo);
}

/** Errors sorted and centred on their median (element floor(n/2): the upper middle for even n, as production does): width only. */
export function centredSorted(errors: number[]): Float64Array {
  const e = [...errors].sort((a, b) => a - b);
  const m = e[Math.floor(e.length / 2)]!;
  return Float64Array.from(e.map((x) => x - m));
}

export interface ClusteredMean {
  n: number;
  clusters: number;
  mean: number;
  se: number;
}

/** Mean of d with a cluster-robust SE (CR1). Each observation belongs to clusters[i]. */
export function clusteredMean(d: ArrayLike<number>, clusters: ArrayLike<string>): ClusteredMean {
  const n = d.length;
  let sum = 0;
  for (let i = 0; i < n; i++) sum += d[i]!;
  const mean = sum / n;
  const g = new Map<string, number>();
  for (let i = 0; i < n; i++) g.set(clusters[i]!, (g.get(clusters[i]!) ?? 0) + (d[i]! - mean));
  const G = g.size;
  let ss = 0;
  for (const v of g.values()) ss += v * v;
  const se = G > 1 ? Math.sqrt((G / (G - 1)) * ss) / n : NaN;
  return { n, clusters: G, mean, se };
}

/** Percentile CI of the mean of d, resampling whole clusters with replacement (seeded). */
export function clusterBootstrapCI(d: ArrayLike<number>, clusters: ArrayLike<string>, reps = 2000, seed = 58, level = 0.95): [number, number] {
  const sums = new Map<string, { s: number; n: number }>();
  for (let i = 0; i < d.length; i++) {
    const c = sums.get(clusters[i]!) ?? { s: 0, n: 0 };
    c.s += d[i]!;
    c.n += 1;
    sums.set(clusters[i]!, c);
  }
  const keys = [...sums.keys()].sort();
  const S = keys.map((k) => sums.get(k)!.s), N = keys.map((k) => sums.get(k)!.n);
  const G = keys.length;
  const rng = makeRng(seed);
  const means = new Float64Array(reps);
  for (let r = 0; r < reps; r++) {
    let s = 0, n = 0;
    for (let j = 0; j < G; j++) { const k = randInt(rng, G); s += S[k]!; n += N[k]!; }
    means[r] = s / n;
  }
  means.sort();
  const a = (1 - level) / 2;
  return [sortedQuantile(means, a), sortedQuantile(means, 1 - a)];
}

export type Verdict = "beats" | "ties" | "loses";

/**
 * Pre-registered E-058 verdict for a paired difference d = benchmark score − model score (lower score = better, so
 * d > 0 favours the model): beats if d̄ > 1.96·SE and the CI excludes 0; loses if d̄ < −1.96·SE and the CI excludes 0.
 */
export function verdict(m: ClusteredMean, ci: [number, number]): Verdict {
  if (m.mean > 1.96 * m.se && ci[0] > 0) return "beats";
  if (m.mean < -1.96 * m.se && ci[1] < 0) return "loses";
  return "ties";
}
