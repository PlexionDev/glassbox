/**
 * Sobol variance decomposition — which assumptions, alone and with others, drive a result (E-061, D-086).
 *
 * What:   First-order (S1) and total-order (ST) Sobol indices for a scalar output of many uncertain inputs,
 *         with bootstrap confidence intervals. S1 = share of the output's variance from an input alone;
 *         ST = share it is involved in, alone or through interactions. ST − S1 is its interaction share.
 * Why:    The one-at-a-time tornado and squared correlation leave most of the variance of the parking and fee
 *         results unexplained ("other"): those outputs are products of several uncertain factors, so the
 *         variance sits in interactions that one-at-a-time views cannot see.
 * Method: Saltelli (2010) design: two independent N × k matrices of uniforms A and B, plus k matrices A_B^(i)
 *         (A with column i taken from B); N (k + 2) model runs. Jansen (1999) estimators (Saltelli et al. 2010,
 *         Table 2, rows b and f):
 *           S1_i = (V − ½ mean[(f(B) − f(A_B^(i)))²]) / V,   ST_i = ½ mean[(f(A) − f(A_B^(i)))²] / V,
 *         V = variance of f over the 2N rows of A and B. Base rows are pseudo-random (seeded), not a
 *         quasi-random sequence; confidence intervals come from resampling base rows (percentile bootstrap).
 *         Uniforms map to each input through its inverse CDF (the same transform as rng.ts `sample`), and to a
 *         discrete input by equal-width bins; a normal input through the standard-normal quantile.
 * Sources: Saltelli A. et al. (2010), Computer Physics Communications 181(2):259–270; Jansen M.J.W. (1999),
 *         Computer Physics Communications 117(1–2):35–43.
 */

import { makeRng, type Distribution } from "./rng.ts";
import { normalInv } from "./normal.ts";
import { quantile } from "./stats.ts";

/** Inverse CDF of an assumption distribution at u ∈ [0, 1) (rng.ts `sample` with u supplied). */
export function inverseCdf(dist: Distribution, value: number, u: number): number {
  if (!(u >= 0 && u < 1)) throw new Error(`inverseCdf: u must be in [0, 1) (got ${u})`);
  switch (dist.type) {
    case "fixed":
      return value;
    case "uniform":
      return dist.min + (dist.max - dist.min) * u;
    case "triangular": {
      const { min, mode, max } = dist;
      const c = (mode - min) / (max - min);
      return u < c ? min + Math.sqrt(u * (max - min) * (mode - min)) : max - Math.sqrt((1 - u) * (max - min) * (max - mode));
    }
    case "two_piece_uniform": // D-384: as rng.ts sample()
      return u < 0.5 ? dist.min + (dist.median - dist.min) * (2 * u) : dist.median + (dist.max - dist.median) * (2 * u - 1);
    case "normal": {
      // Standard-normal quantile (normal.ts) scaled to the input: the pooled fee draws (fees_pool_z_*, E-101) and the
      // insurance-trend draw (ins_trend_z, E-136) are normal. u = 0 (probability 2⁻³² per uniform with rng.ts's 32-bit
      // generator) maps to half a generator step, so the quantile stays finite and inside the sampler's own tail.
      if (!(dist.sd > 0) || !Number.isFinite(dist.mean)) throw new Error("inverseCdf: a normal input needs a finite mean and sd > 0");
      return dist.mean + dist.sd * normalInv(u > 0 ? u : 2 ** -33);
    }
    case "lognormal": {
      if (!(dist.sdlog > 0) || !(dist.median > 0)) throw new Error("inverseCdf: a lognormal input needs median > 0 and sdlog > 0");
      return dist.median * Math.exp(dist.sdlog * normalInv(u > 0 ? u : 2 ** -33));
    }
  }
}

/** Index of an equally likely discrete choice for u ∈ [0, 1). */
export function discreteChoice(u: number, n: number): number {
  return Math.min(n - 1, Math.floor(u * n));
}

export interface SaltelliDesign {
  N: number;
  k: number;
  /** Rows to evaluate: A (N), B (N), then A_B^(1..k) (N each). */
  rows: number;
  /** Uniform for input i on every evaluation row. */
  column(i: number): Float64Array;
}

/** Saltelli A / B / A_B^(i) design with seeded pseudo-random uniforms. */
export function saltelliDesign(k: number, N: number, seed: number): SaltelliDesign {
  const rng = makeRng(seed >>> 0);
  const A = new Float64Array(N * k), B = new Float64Array(N * k);
  for (let n = 0; n < N; n++) for (let i = 0; i < k; i++) { A[n * k + i] = rng(); B[n * k + i] = rng(); }
  const rows = N * (k + 2);
  return {
    N, k, rows,
    column(i: number) {
      const out = new Float64Array(rows);
      for (let n = 0; n < N; n++) {
        out[n] = A[n * k + i]!;
        out[N + n] = B[n * k + i]!;
        for (let j = 0; j < k; j++) out[(2 + j) * N + n] = j === i ? B[n * k + i]! : A[n * k + i]!;
      }
      return out;
    },
  };
}

export interface SobolIndex {
  S1: number;
  ST: number;
  S1_ci95: [number, number];
  ST_ci95: [number, number];
}

/** Jansen S1 and ST for every input over the base rows `idx` (all rows when omitted). */
export function jansen(f: Float64Array, N: number, k: number, idx?: Int32Array): { S1: Float64Array; ST: Float64Array; variance: number } {
  const n = idx ? idx.length : N;
  const at = (m: number) => (idx ? idx[m]! : m);
  let s = 0, ss = 0;
  for (let m = 0; m < n; m++) { const a = f[at(m)]!, b = f[N + at(m)]!; s += a + b; ss += a * a + b * b; }
  const mean = s / (2 * n);
  const V = ss / (2 * n) - mean * mean;
  const S1 = new Float64Array(k), ST = new Float64Array(k);
  for (let i = 0; i < k; i++) {
    let s1 = 0, st = 0;
    for (let m = 0; m < n; m++) {
      const r = at(m), ab = f[(2 + i) * N + r]!;
      s1 += (f[N + r]! - ab) ** 2;
      st += (f[r]! - ab) ** 2;
    }
    S1[i] = V > 0 ? (V - s1 / (2 * n)) / V : 0;
    ST[i] = V > 0 ? st / (2 * n) / V : 0;
  }
  return { S1, ST, variance: V };
}

/** Indices with percentile-bootstrap 95% intervals (base rows resampled with replacement). */
export function sobolIndices(f: Float64Array, N: number, k: number, opts: { bootstrap?: number; seed?: number } = {}): { indices: SobolIndex[]; variance: number; mean: number } {
  if (f.length !== N * (k + 2)) throw new Error(`sobolIndices: expected ${N * (k + 2)} outputs, got ${f.length}`);
  const point = jansen(f, N, k);
  const B = opts.bootstrap ?? 1000;
  const rng = makeRng((opts.seed ?? 1) >>> 0);
  const s1 = Array.from({ length: k }, () => new Float64Array(B)), st = Array.from({ length: k }, () => new Float64Array(B));
  const idx = new Int32Array(N);
  for (let b = 0; b < B; b++) {
    for (let m = 0; m < N; m++) idx[m] = Math.floor(rng() * N);
    const r = jansen(f, N, k, idx);
    for (let i = 0; i < k; i++) { s1[i]![b] = r.S1[i]!; st[i]![b] = r.ST[i]!; }
  }
  const ci = (xs: Float64Array): [number, number] => { const s = Float64Array.from(xs).sort(); return [quantile(s, 0.025), quantile(s, 0.975)]; };
  let mean = 0;
  for (let m = 0; m < 2 * N; m++) mean += f[m]!;
  return {
    indices: Array.from({ length: k }, (_, i) => ({ S1: point.S1[i]!, ST: point.ST[i]!, S1_ci95: ci(s1[i]!), ST_ci95: ci(st[i]!) })),
    variance: point.variance,
    mean: mean / (2 * N),
  };
}
