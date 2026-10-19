/**
 * G3 dispersion-only range shaping (D-212; docs/G3-DESIGN.md). Used only by the back-test behind --g3-params (off by
 * default; E-159, E-164, E-165, all rejected); production output is unchanged.
 *
 * What:   Reshapes one county's simulated draws (five-year totals and the years inside them) around a median that is
 *         held exactly: the two middle order statistics of the totals are left untouched, so the type-7 p50 (as
 *         stats.range reports it) and the upper-middle draw (as calibrateDraws uses) are bit-for-bit unchanged. Every
 *         other draw, at total rank u = (k + 0.5) / D, moves to a target quantile:
 *           "log" shape  M · exp(σ± · z(u)),   z the standard-normal quantile (or a supplied standardised error
 *                        quantile with z(0.5) = 0), σ+ above the median and σ− below it (asymmetric widths allowed);
 *           "nb" shape   the quantile of a negative binomial count (size r) whose mean μ is solved so that its
 *                        continuous median equals M; for small counts, with an explicit mass at zero
 *                        (u ≤ P(N = 0) maps to exactly 0). Continuous version: N − 0.5 + U on N ≥ 1 (mid-point
 *                        spreading inside each integer), so the quantile function is continuous above zero.
 *         A county whose median is below 0.5 homes is left unchanged (no scale to widen around).
 *         The tilt is multiplicative, so a year that is 0 in a draw stays 0.
 *         Targets are clipped at the middle draws so the order of the draws (their ranks) never changes. Each draw's
 *         years are first scaled by the same factor (production's year profile kept, as calibrateDraws does), then
 *         tilted by horizon: year h of a draw with normal score z = Φ⁻¹(u) gets weight ∝ exp(θ_h · z), renormalised so
 *         the draw's total is unchanged. With θ increasing in h, early years move less with the total (narrower) and
 *         late years more (wider); totals, and so the five-year median, are not touched by the tilt.
 * Why:    Paul (2026-10-19), G3: "hold the median fixed and condition county range width on permit scale, recent
 *         volatility, zero-year frequency, multifamily (5+ unit) share and reporting quality, with partial pooling";
 *         a range shape suited to small counts, width that starts narrower and grows with horizon, lumpiness-driven
 *         width, wider ranges under downturn conditions. The parameters (σ±, r, θ) come from the partially pooled fit
 *         in docs/G3-DESIGN.md; this module only applies them.
 * Random: none. The transform is deterministic given the champion's draws, so candidate and champion share every
 *         draw (common random numbers by construction).
 */
import { normalInv } from "../src/normal.ts";
import { quantile } from "../src/stats.ts";

export interface DispersionParams {
  shape: "log" | "nb" | "nb_annual";
  /** "nb_annual" (E-165): the negative binomial size for each forecast year; widths only, every year's median held. */
  sizes?: number[];
  /** "log": log-scale width above and below the median (per unit of z). */
  sigmaUp?: number;
  sigmaDown?: number;
  /** "log": standardised error quantile, z(0.5) = 0 (default: the standard normal quantile). */
  z?: (u: number) => number;
  /** "nb": negative binomial size (dispersion; smaller = wider). */
  size?: number;
  /** Horizon tilt per forecast year (log weight per unit of normal score); absent = no tilt. */
  theta?: number[];
  /** Downturn scenario only (Paul, 2026-10-19; D-212): a stress assumption, not a fitted relationship (labelled like
   *  E-043). Multiplies the downside log width σ− ("log" shape only). Absent or 1 = typical economy and every scored
   *  run; never fitted, never gated. */
  downturnStress?: number;
}

/** Negative binomial P(N = k) for mean mu and size r, k = 0..kmax. */
function nbPmf(mu: number, r: number, kmax: number): Float64Array {
  const p = r / (r + mu);
  const out = new Float64Array(kmax + 1);
  out[0] = Math.exp(r * Math.log(p));
  for (let k = 1; k <= kmax; k++) out[k] = out[k - 1]! * ((k - 1 + r) / k) * (1 - p);
  return out;
}

/** Continuous NB quantile function for mean mu and size r, built once (the pmf and CDF tabulated):
 *  0 on u ≤ P(0); else k − 0.5 + (u − F(k − 1)) / P(k) inside count k ≥ 1. */
export function nbQuantileFn(mu: number, r: number): (u: number) => number {
  if (mu <= 0) return () => 0;
  const kmax = Math.max(50, Math.ceil(mu + 40 * Math.sqrt(mu + (mu * mu) / r)));
  const pmf = nbPmf(mu, r, kmax);
  const cdf = new Float64Array(kmax + 1);
  let F = 0;
  for (let k = 0; k <= kmax; k++) { F += pmf[k]!; cdf[k] = F; }
  return (u) => {
    if (u <= cdf[0]!) return 0;
    let lo = 1, hi = kmax; // first k with u <= cdf[k]
    while (lo < hi) { const m = (lo + hi) >> 1; if (u <= cdf[m]!) hi = m; else lo = m + 1; }
    return lo - 0.5 + Math.min(1, (u - cdf[lo - 1]!) / pmf[lo]!);
  };
}

export function nbQuantile(u: number, mu: number, r: number): number {
  return nbQuantileFn(mu, r)(u);
}

/** The NB mean whose continuous median equals m (bisection on μ; the median rises with μ). The continuous quantile
 *  jumps from 0 to 0.5 at P(0), so medians in (0, 0.5) cannot be matched: m must be 0 or at least 0.5. */
export function nbMeanForMedian(m: number, r: number): number {
  if (m <= 0) return 0;
  if (m < 0.5) throw new Error(`nbMeanForMedian: a continuous NB median lies at 0 or at least 0.5 (got ${m})`);
  let lo = 0, hi = Math.max(1, 4 * m + 10);
  while (nbQuantile(0.5, hi, r) < m) hi *= 2;
  for (let i = 0; i < 200; i++) {
    const mid = (lo + hi) / 2;
    if (nbQuantile(0.5, mid, r) < m) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

/** Reshape in place; returns the indices of the two middle draws (left unchanged). */
export function applyDispersion(total: Float64Array, yearDraws: Float64Array[], p: DispersionParams): { iLo: number; iHi: number; changed: boolean } {
  const D = total.length;
  if (D < 3) throw new Error("applyDispersion needs at least 3 draws");
  const order = Array.from({ length: D }, (_, i) => i).sort((a, b) => total[a]! - total[b]! || a - b);
  const sorted = Float64Array.from(order, (i) => total[i]!);
  const M = quantile(sorted, 0.5);
  const kLo = Math.floor((D - 1) / 2), kHi = Math.floor(D / 2);
  const lowMid = sorted[kLo]!, highMid = sorted[kHi]!;
  // parameters are checked before any early return, so bad settings never pass silently
  if (p.shape === "log" && !((p.sigmaUp ?? 0) >= 0 && (p.sigmaDown ?? 0) >= 0)) throw new Error("sigmaUp and sigmaDown must be >= 0");
  if (p.shape === "nb" && !((p.size ?? NaN) > 0)) throw new Error("nb shape needs size > 0");
  const kappa = p.downturnStress ?? 1;
  if (!(Number.isFinite(kappa) && kappa >= 1)) throw new Error("downturnStress must be finite and >= 1 (a widening)");
  if (kappa !== 1 && p.shape !== "log") throw new Error("downturnStress applies to the log shape only (small-count counties keep their fitted shape)");
  const H = yearDraws.length;
  const theta = p.theta;
  if (theta && theta.length !== H) throw new Error(`theta has ${theta.length} years, draws have ${H}`);
  // Left unchanged (stated rule): a county whose median is below 0.5 homes. A zero (or sub-unit) median gives no
  // scale to widen around: every target would collapse onto it and erase the upper tail the champion has.
  if (M < 0.5) return { iLo: order[kLo]!, iHi: order[kHi]!, changed: false };
  const z = p.z ?? normalInv;
  let target: (u: number) => number;
  if (p.shape === "log") {
    const up = p.sigmaUp ?? 0, down = (p.sigmaDown ?? 0) * kappa;
    if (!(up >= 0 && down >= 0)) throw new Error("sigmaUp and sigmaDown must be >= 0");
    target = (u) => { const q = z(u); return M * Math.exp((q >= 0 ? up : down) * q); };
  } else {
    const r = p.size ?? NaN;
    if (!(r > 0)) throw new Error("nb shape needs size > 0");
    target = nbQuantileFn(nbMeanForMedian(M, r), r);
  }
  for (let k = 0; k < D; k++) {
    const d = order[k]!;
    const u = (k + 0.5) / D;
    let t = total[d]!;
    if (k < kLo) t = Math.min(target(u), lowMid);
    else if (k > kHi) t = Math.max(target(u), highMid);
    // scale the draw's years to the new total (production's year profile kept)
    if (t !== total[d]!) {
      if (total[d]! > 0) {
        const f = t / total[d]!;
        for (const yd of yearDraws) yd[d]! *= f;
      } else {
        for (const yd of yearDraws) yd[d] = t / H;
      }
      total[d] = t;
    }
    // horizon tilt: shares ∝ year value × exp(θ_h · z(u)), total unchanged
    if (theta && t > 0) {
      const zz = normalInv(u);
      let s = 0;
      const w = new Float64Array(H);
      for (let h = 0; h < H; h++) { w[h] = yearDraws[h]![d]! * Math.exp(theta[h]! * zz); s += w[h]!; }
      if (s > 0) for (let h = 0; h < H; h++) yearDraws[h]![d] = (t * w[h]!) / s;
    }
  }
  return { iLo: order[kLo]!, iHi: order[kHi]!, changed: true };
}

/**
 * G3 annual-median-holding small-count shape (E-165, D-221). Widths only: every year's median AND the five-year
 * median are held bit for bit (their middle order statistics are never changed, and no draw changes side of them).
 *   1. Each year h: draws at year-rank u move to the continuous negative binomial quantile with size sizes[h] and mean
 *      solved so its median equals that year's median, clipped at the year's two middle draws (kept exactly).
 *   2. Each draw's new total must stay on the side of the five-year middle values it was on: if it crossed, its years
 *      are pulled back toward the champion's, y + λ(y' − y), with λ in [0, 1] so the total lands on the middle value;
 *      the two five-year middle draws keep the champion's years. A convex step keeps every year on its own side of its
 *      year median, so no year median moves either.
 * No horizon tilt of the median. Deterministic; no random draws (common random numbers with the champion).
 */
export function applyAnnualDispersion(total: Float64Array, yearDraws: Float64Array[], sizes: number[]): { changed: boolean } {
  const D = total.length, H = yearDraws.length;
  if (sizes.length !== H) throw new Error(`sizes has ${sizes.length} years, draws have ${H}`);
  if (!sizes.every((r) => Number.isFinite(r) && r > 0)) throw new Error("every annual size must be finite and > 0");
  const kLo = Math.floor((D - 1) / 2), kHi = Math.floor(D / 2);
  const tOrder = Array.from({ length: D }, (_, i) => i).sort((a, b) => total[a]! - total[b]! || a - b);
  const tLo = total[tOrder[kLo]!]!, tHi = total[tOrder[kHi]!]!;
  const tMid = new Set([tOrder[kLo]!, tOrder[kHi]!]);
  const orig = yearDraws.map((y) => Float64Array.from(y));
  let changed = false;
  for (let h = 0; h < H; h++) {
    const y = yearDraws[h]!;
    const order = Array.from({ length: D }, (_, i) => i).sort((a, b) => y[a]! - y[b]! || a - b);
    const sorted = Float64Array.from(order, (i) => y[i]!);
    const m = quantile(sorted, 0.5);
    if (m < 0.5) continue; // a year median below half a home: that year left as is
    const lowMid = sorted[kLo]!, highMid = sorted[kHi]!;
    const target = nbQuantileFn(nbMeanForMedian(m, sizes[h]!), sizes[h]!);
    for (let k = 0; k < D; k++) {
      if (k === kLo || k === kHi) continue;
      const d = order[k]!, u = (k + 0.5) / D;
      y[d] = k < kLo ? Math.min(target(u), lowMid) : Math.max(target(u), highMid);
    }
    changed = true;
  }
  if (!changed) return { changed };
  for (let d = 0; d < D; d++) {
    let tNew = 0;
    for (let h = 0; h < H; h++) tNew += yearDraws[h]![d]!;
    const t0 = total[d]!;
    let lam = 1;
    if (tMid.has(d)) lam = 0;
    else if (t0 <= tLo && tNew > tLo) lam = (tLo - t0) / (tNew - t0);
    else if (t0 >= tHi && tNew < tHi) lam = (tHi - t0) / (tNew - t0);
    if (lam < 1) {
      const sumAt = (l: number) => { let t = 0; for (let h = 0; h < H; h++) { const y0 = orig[h]![d]!; t += y0 + l * (yearDraws[h]![d]! - y0); } return t; };
      // rounding guard: never let the pulled-back total land on the wrong side of the middle value
      // (fixed after E-165's scoring, D-221 erratum: the earlier factor turned negative from the 41st pass; never reached in the scored run, whose median guards would have stopped it)
      for (let i = 0; i < 40 && lam > 0 && (t0 <= tLo ? sumAt(lam) > tLo : sumAt(lam) < tHi); i++) lam = i < 30 ? lam * (1 - 1e-12 * 2 ** i) : 0;
      lam = Math.max(0, lam);
      for (let h = 0; h < H; h++) { const y0 = orig[h]![d]!; yearDraws[h]![d] = y0 + lam * (yearDraws[h]![d]! - y0); }
      tNew = 0;
      for (let h = 0; h < H; h++) tNew += yearDraws[h]![d]!;
    }
    total[d] = lam === 0 ? t0 : tNew; // a draw pulled all the way back (and the five-year middle draws) keeps the champion's years and total exactly
  }
  return { changed };
}
