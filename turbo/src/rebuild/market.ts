/**
 * Builder economics rebuild, NEXT VERSION (R1 §1 fix 2): correlated costs and revenues. Not read by production.
 *
 * What:   One county-market factor per draw, z ~ N(0, 1). Each loaded input x keeps its approved marginal: its own draw
 *         is turned into a normal score e_x = Φ⁻¹(F_x(x)), mixed as √ρ_x z + √(1 − ρ_x) e_x, and mapped back through
 *         F_x⁻¹(Φ(·)) (a Gaussian copula). Two loaded inputs then have normal-score correlation √(ρ_x ρ_y), and every
 *         marginal is exactly the approved one. ρ = 0 returns the input draws unchanged (bit for bit).
 * Loads:  the 2-4 rent premium, the value premium and the hard-cost multiplier (hard_cost_vs_valuation). FHFA land enters
 *         at its point value with no approved spread, so it has no draw to load (documented in the R2 record).
 */

import { normalCdf, normalInv, makeRng, sample, type Distribution } from "../../../model/index.ts";

/** CDF of an assumptions distribution at x. */
export function cdf(dist: Distribution, value: number, x: number): number {
  switch (dist.type) {
    case "fixed": return x < value ? 0 : 1;
    case "uniform": return Math.min(1, Math.max(0, (x - dist.min) / (dist.max - dist.min)));
    case "triangular": {
      const { min: a, mode: c, max: b } = dist;
      if (x <= a) return 0;
      if (x >= b) return 1;
      return x <= c ? ((x - a) ** 2) / ((b - a) * (c - a)) : 1 - ((b - x) ** 2) / ((b - a) * (b - c));
    }
    case "normal": return normalCdf((x - dist.mean) / dist.sd);
    case "lognormal": return x <= 0 ? 0 : normalCdf(Math.log(x / dist.median) / dist.sdlog);
    case "two_piece_uniform": { // D-384: half the mass on each side of the median
      const { min: a, median: m, max: b } = dist;
      if (x < a) return 0;
      if (x >= b) return 1;
      return x < m ? 0.5 * (x - a) / (m - a) : 0.5 + 0.5 * (x - m) / (b - m);
    }
  }
}

/** Inverse CDF (the same inversion rng.ts sample() uses for triangular). */
export function inv(dist: Distribution, value: number, u: number): number {
  switch (dist.type) {
    case "fixed": return value;
    case "uniform": return dist.min + (dist.max - dist.min) * u;
    case "triangular": {
      const { min, mode, max } = dist;
      const c = (mode - min) / (max - min);
      return u < c ? min + Math.sqrt(u * (max - min) * (mode - min)) : max - Math.sqrt((1 - u) * (max - min) * (max - mode));
    }
    case "normal": return dist.mean + dist.sd * normalInv(u);
    case "lognormal": return dist.median * Math.exp(dist.sdlog * normalInv(u));
    case "two_piece_uniform": return u < 0.5 ? dist.min + (dist.median - dist.min) * (2 * u) : dist.median + (dist.max - dist.median) * (2 * u - 1);
  }
}

const clampU = (u: number) => Math.min(1 - 1e-12, Math.max(1e-12, u));

/** The county-market factor for `n` draws (its own stream, so no other draw moves). */
export function marketFactor(n: number, seed: number): Float64Array {
  const rng = makeRng((seed ^ 0x6d6b74) >>> 0);
  return Float64Array.from({ length: n }, () => sample({ type: "normal", mean: 0, sd: 1 }, 0, rng));
}

/** One input's draws, loaded on z with weight √ρ. ρ = 0 returns `x` itself. */
export function loadOnFactor(x: Float64Array, dist: Distribution, value: number, z: ArrayLike<number>, rho: number): Float64Array {
  if (!(rho >= 0 && rho <= 1)) throw new Error(`loading ρ must be in [0, 1] (got ${rho})`);
  if (rho === 0 || dist.type === "fixed") return x;
  const a = Math.sqrt(rho), b = Math.sqrt(1 - rho);
  return Float64Array.from(x, (v, i) => inv(dist, value, clampU(normalCdf(a * z[i]! + b * normalInv(clampU(cdf(dist, value, v)))))));
}

/** Pearson correlation. */
export function corr(x: ArrayLike<number>, y: ArrayLike<number>): number {
  const n = x.length;
  let mx = 0, my = 0;
  for (let i = 0; i < n; i++) { mx += x[i]!; my += y[i]!; }
  mx /= n; my /= n;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < n; i++) { const a = x[i]! - mx, b = y[i]! - my; sxy += a * b; sxx += a * a; syy += b * b; }
  return sxy / Math.sqrt(sxx * syy);
}

/** Two-sample Kolmogorov-Smirnov statistic and its asymptotic p-value. */
export function ks2(x: ArrayLike<number>, y: ArrayLike<number>): { D: number; p: number } {
  const a = Array.from(x).sort((p, q) => p - q), b = Array.from(y).sort((p, q) => p - q);
  let i = 0, j = 0, D = 0;
  while (i < a.length && j < b.length) {
    const v = Math.min(a[i]!, b[j]!);
    while (i < a.length && a[i]! <= v) i++;
    while (j < b.length && b[j]! <= v) j++;
    D = Math.max(D, Math.abs(i / a.length - j / b.length));
  }
  const ne = (a.length * b.length) / (a.length + b.length), lam = (Math.sqrt(ne) + 0.12 + 0.11 / Math.sqrt(ne)) * D;
  let p = 0;
  for (let k = 1; k <= 100; k++) p += 2 * (k % 2 ? 1 : -1) * Math.exp(-2 * k * k * lam * lam);
  return { D, p: Math.min(1, Math.max(0, p)) };
}
