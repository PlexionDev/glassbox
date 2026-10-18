/**
 * ADU transfer factor by partial pooling (E-100, D-137; D-136 one mechanism, place-specific inputs).
 *
 * What:   The factor that scales California's per-type ADU uptake levels to another state, per state and uptake type
 *         ("urban" / "not urban"), from a normal model on the log scale:
 *           log τ_type          ~ N(μ0, φ σ0²)            pooled factor of the type (prior = today's flat factor)
 *           log τ_state,type    ~ N(log τ_type, (1 − φ) σ0²)  each state around its type's pooled factor
 *           r_state,type        ~ N(log τ_state,type, u)   evidence cell: r = ln(observed ÷ California-estimated)
 *         with r = ln((observed + 0.5) ÷ (estimated + 0.5)) and u = s² ÷ places + 1 ÷ (observed + 0.5) (place noise s,
 *         E-065, over the cell's distinct places, plus count noise; the 0.5 keeps a cell with no ADUs usable).
 *         μ0 and σ0² are the mean and variance of ln(factor) under the flat factor's own distribution
 *         (adu_transfer_factor_outside_ca), so with no evidence anywhere every state keeps exactly today's factor.
 *         A state WITH evidence shrinks its own ratio toward the pool of the other states with weight
 *           w = (V₋ + (1 − φ)σ0²) ÷ (V₋ + (1 − φ)σ0² + u)
 *         (V₋ the variance of its type's pooled factor without it), i.e. n ÷ (n + k) with n its places and k ≈ s² ÷ the
 *         prior spread. A state WITHOUT evidence borrows its type's pooled factor (similarity rule, fixed in E-100 before
 *         any result: states are similar when their counties are of the same uptake type; no region or value class).
 * Draws:  per draw, ln τ = mean + (sd ÷ σ0) × (ln flat_d − μ0), so the flat factor's draw carries the shared uncertainty
 *         (pinning the flat factor pins the quantile) and w = 0 reproduces the flat factor exactly. Both types use the
 *         same flat draw, so a state's urban and not-urban factors move together in every draw (disclosed in E-100).
 * As of:  retrocasts (as-of runs) use no evidence cell (`admissibleCells`): the cells' estimates rest on today's California
 *         calibration and today's ACS, so none is pre-cutoff evidence; as-of runs keep their overlay's flat factor.
 * Why:    Paul's instruction (2026-10-17) under D-136: replace the one transfer factor for every non-California state with
 *         evidence-weighted state factors; the Oregon and New Hampshire cells differ by type (not urban about 1.1,
 *         urban 0.28–0.45) where the flat factor applies 0.65 to both.
 */

import { inverseCdf } from "./sobol.ts";
import type { Distribution } from "./rng.ts";

/** One evidence cell: a state's places of one uptake type (aggregates only; validation/adu_transfer.json `cells`). */
export interface AduTransferCell {
  state: string; // state FIPS
  type: string;
  places: number;
  observed: number;
  estimated: number;
  /** Last year of the cell's window (as-of runs use only cells that end before their as-of year). */
  lastYear: number;
}

export interface AduTransferPosterior {
  /** Mean and standard deviation of ln τ. */
  mean: number;
  sd: number;
  /** Shrinkage weight on the state's own ratio (0 = borrowed from the pool). */
  weight: number;
  /** "own" (the state has a cell of this type) or "borrowed" (its type's pooled factor). */
  source: "own" | "borrowed";
}

/** Mean and variance of ln X under an assumption distribution (midpoint rule over its quantiles; deterministic). */
export function logMoments(dist: Distribution, value: number, n = 20000): { mean: number; variance: number } {
  if (dist.type === "fixed") {
    if (!(value > 0)) throw new Error("logMoments: the value must be positive");
    return { mean: Math.log(value), variance: 0 };
  }
  let s = 0, s2 = 0;
  for (let i = 0; i < n; i++) {
    const x = inverseCdf(dist, value, (i + 0.5) / n);
    if (!(x > 0)) throw new Error("logMoments: the distribution must be positive");
    const l = Math.log(x);
    s += l;
    s2 += l * l;
  }
  const mean = s / n;
  return { mean, variance: Math.max(0, s2 / n - mean * mean) };
}

/** Variance of one cell's log ratio: place noise over its distinct places plus count noise. */
export function cellVariance(c: AduTransferCell, placeNoiseSd: number): number {
  if (!(c.places > 0) || !(c.observed >= 0) || !(c.estimated > 0)) throw new Error(`ADU transfer cell ${c.state} ${c.type}: places and estimated must be positive, observed non-negative`);
  return placeNoiseSd ** 2 / c.places + 1 / (c.observed + 0.5);
}

/** One cell's log ratio ln((observed + 0.5) ÷ (estimated + 0.5)). */
export function cellLogRatio(c: AduTransferCell): number {
  return Math.log((c.observed + 0.5) / (c.estimated + 0.5));
}

/** Evidence cells a run may use: every used cell in production; none as of a past date (see header). */
export function admissibleCells<T>(cells: T[], asOfRun: boolean): T[] {
  return asOfRun ? [] : cells;
}

/** Posterior of a type's pooled ln τ from the given cells (all of that type). */
function typePool(cells: AduTransferCell[], mu0: number, typeVar: number, stateVar: number, s: number): { mean: number; variance: number } {
  let prec = typeVar > 0 ? 1 / typeVar : Infinity, acc = typeVar > 0 ? mu0 / typeVar : mu0;
  if (!Number.isFinite(prec)) return { mean: mu0, variance: 0 };
  for (const c of cells) {
    const v = stateVar + cellVariance(c, s);
    prec += 1 / v;
    acc += cellLogRatio(c) / v;
  }
  return { mean: acc / prec, variance: 1 / prec };
}

/**
 * Posterior ln τ for `state` and `type` (E-100). `cells` are the admissible evidence cells (every state, every type);
 * `prior` the flat factor's log moments; `typeShare` φ, the share of the prior variance shared by a type across states;
 * `placeNoiseSd` s (E-065).
 */
export function pooledAduTransfer(state: string, type: string, cells: AduTransferCell[], prior: { mean: number; variance: number }, typeShare: number, placeNoiseSd: number): AduTransferPosterior {
  if (!(typeShare >= 0 && typeShare <= 1)) throw new Error("pooledAduTransfer: the type share must lie in [0, 1]");
  const typeVar = typeShare * prior.variance, stateVar = (1 - typeShare) * prior.variance;
  const same = cells.filter((c) => c.type === type);
  const own = same.filter((c) => c.state === state);
  if (own.length > 1) throw new Error(`pooledAduTransfer: more than one cell for ${state} ${type}`);
  if (!own.length) {
    const p = typePool(same, prior.mean, typeVar, stateVar, placeNoiseSd);
    return { mean: p.mean, sd: Math.sqrt(p.variance + stateVar), weight: 0, source: "borrowed" };
  }
  const c = own[0]!;
  const others = typePool(same.filter((x) => x.state !== state), prior.mean, typeVar, stateVar, placeNoiseSd);
  const priorVar = others.variance + stateVar, u = cellVariance(c, placeNoiseSd);
  const w = priorVar / (priorVar + u);
  return { mean: w * cellLogRatio(c) + (1 - w) * others.mean, sd: Math.sqrt(w * u), weight: w, source: "own" };
}

/** Per-draw factors: ln τ_d = mean + (sd ÷ σ0)(ln flat_d − μ0); σ0 = 0 (a fixed flat factor) gives exp(mean). */
export function transferDraws(post: AduTransferPosterior, flat: Float64Array, prior: { mean: number; variance: number }): Float64Array {
  const s0 = Math.sqrt(prior.variance);
  return Float64Array.from(flat, (x) => Math.exp(post.mean + (s0 > 0 ? (post.sd / s0) * (Math.log(x) - prior.mean) : 0)));
}
