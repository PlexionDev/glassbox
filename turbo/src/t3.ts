/**
 * Turbocharger T3 (D-240, E-174): pure functions for the validation back-test. County option constants by BPS
 * structure type, fitted so the layer's current-law flows reproduce a county's own pre-origin mix (memo §8), the layer's
 * units by type at any margins, and the scores the pre-registration names (validation/turbo/t3_prereg.json). Not read by
 * production.
 */

import { CHOICE_OPTIONS, nestedShares, type NestScales } from "./choice.ts";
import type { OptionId } from "./options.ts";

export const SCORED_TYPES = ["u1", "u2", "u34"] as const;
export type ScoredType = (typeof SCORED_TYPES)[number];
/** The option whose share each type's constant moves (memo §8: one constant per BPS type, shared by its options). */
export const TYPE_OF: Partial<Record<OptionId, ScoredType>> = { new_sf: "u1", new_sf_rent: "u1", lot_split: "u1", duplex: "u2", fourplex: "u34" };

/** One lot cell at one draw: lots deciding this year, and each choice option's margin (null: infeasible or no margin)
 *  and units (in CHOICE_OPTIONS order). */
export interface CellDraw { deciding: number; margins: (number | null)[]; units: number[]; vacant?: boolean }
export type Alpha = Record<ScoredType, number>;

/** Units by type from the nested choice at one draw, with each type's constant added to its options' utility
 *  (V = m / s + α, so the margin passed on is m + s α); `extra` gives a constant to an option outside the scored types (an ADU). */
export function unitsByType(cells: CellDraw[], alpha: Alpha, allowed: (o: OptionId) => boolean, s: number, lam: NestScales,
                            extra: Partial<Record<OptionId, number>> = {}): Record<ScoredType | "adu" | "vacantFree", number> {
  const out = { u1: 0, u2: 0, u34: 0, adu: 0, vacantFree: 0 };
  for (const c of cells) {
    if (!(c.deciding > 0)) continue;
    const m: Partial<Record<OptionId, number | null>> = {};
    CHOICE_OPTIONS.forEach((o, i) => { const x = c.margins[i]; const t = TYPE_OF[o]; m[o] = x === null || x === undefined ? null : x + s * (t ? alpha[t] : extra[o] ?? 0); });
    const P = nestedShares(m, allowed, s, lam);
    for (const [o, p] of Object.entries(P) as [OptionId, number][]) {
      const t = TYPE_OF[o];
      const u = c.deciding * p * c.units[CHOICE_OPTIONS.indexOf(o)]!;
      if (o === "units_5_19" || o === "units_20p") { if (p > 0) throw new Error("5+ units chosen on a single-family lot (category 1)"); continue; }
      if (t) out[t] += u; else if (o === "adu") out.adu += u;
      if (c.vacant && o === "do_nothing") out.vacantFree += c.deciding * p; // vacant lots offered and not built on (T2's owner-channel limit)
    }
  }
  return out;
}

/** Constants that make the layer's current-law units by type match the targets (units a year) at one draw. Each type's
 *  constant moves by the log ratio of target to fitted units until every type is within tol (relative). A type with a
 *  zero or missing target is not allowed to reach −Infinity: targets are floored at `floor`. */
export function calibrate(cells: CellDraw[], target: Alpha, allowed: (o: OptionId) => boolean, s: number, lam: NestScales,
                          tol = 1e-4, maxIter = 150, floor = 0.05): { alpha: Alpha; converged: boolean; iterations: number } {
  const tg = { u1: Math.max(floor, target.u1), u2: Math.max(floor, target.u2), u34: Math.max(floor, target.u34) };
  const alpha: Alpha = { u1: 0, u2: 0, u34: 0 };
  for (let it = 1; it <= maxIter; it++) {
    const u = unitsByType(cells, alpha, allowed, s, lam);
    let worst = 0;
    for (const t of SCORED_TYPES) {
      if (!(u[t] > 0)) { alpha[t] += 5; worst = Infinity; continue; }
      const r = Math.log(tg[t] / u[t]);
      worst = Math.max(worst, Math.abs(r));
      alpha[t] += r * Math.min(1, lam.build_1_4); // a type's units move with α at an elasticity up to 1/λ inside its nest: a step of λ × log ratio does not overshoot
    }
    if (worst < tol) return { alpha, converged: true, iterations: it };
  }
  return { alpha, converged: false, iterations: maxIter };
}

/** Type-7 quantile of a sorted array. */
export function q7(sorted: ArrayLike<number>, p: number): number {
  const n = sorted.length, h = (n - 1) * p, lo = Math.floor(h), hi = Math.ceil(h);
  return sorted[lo]! + (sorted[hi]! - sorted[lo]!) * (h - lo);
}

/** 80% interval score on log(units + 1) (E-058, D-211): (u − l) + (2/α)(l − y)1(y < l) + (2/α)(y − u)1(y > u), α = 0.2. */
export function intervalScore80(y: number, p10: number, p90: number): number {
  const ly = Math.log(y + 1), l = Math.log(p10 + 1), u = Math.log(p90 + 1);
  return u - l + (ly < l ? 10 * (l - ly) : 0) + (ly > u ? 10 * (ly - u) : 0);
}

/** Log error log((actual + 1) ÷ (median + 1)); + means the estimate is low. */
export const logError = (y: number, m: number) => Math.log((y + 1) / (m + 1));

/** Mean of a paired difference with a state-clustered standard error (clusters by the given key). */
export function clusteredMean(d: number[], cluster: string[]): { mean: number; se: number; clusters: number } {
  const n = d.length;
  if (!n) return { mean: NaN, se: NaN, clusters: 0 };
  const mu = d.reduce((a, b) => a + b, 0) / n;
  const sums = new Map<string, number>();
  d.forEach((x, i) => sums.set(cluster[i]!, (sums.get(cluster[i]!) ?? 0) + (x - mu)));
  const G = sums.size;
  const v = G > 1 ? (G / (G - 1)) * [...sums.values()].reduce((a, s) => a + s * s, 0) / (n * n) : NaN;
  return { mean: mu, se: Math.sqrt(v), clusters: G };
}

/** D-211 no-worse check of a candidate against a comparator on one metric, lower is better unless `higherWorse` is false.
 *  `margin` is absolute (bias, coverage) or relative to the comparator's mean (interval score, when `relative`). Fails
 *  if worse by more than the margin, or worse by more than 2 state-clustered SEs of the paired change even inside it. */
export function noWorse(cand: number[], comp: number[], cluster: string[], margin: number, relative: boolean): { delta: number; se: number; limit: number; pass: boolean; clusters: number } {
  const d = cand.map((x, i) => x - comp[i]!);
  const { mean, se, clusters } = clusteredMean(d, cluster);
  const base = comp.reduce((a, b) => a + b, 0) / Math.max(1, comp.length);
  const limit = relative ? margin * Math.abs(base) : margin;
  // with one cluster the SE is undefined: the guard cannot be checked, so the gate fails (flagged by clusters < 2)
  return { delta: mean, se, limit, pass: mean <= limit && Number.isFinite(se) && !(mean > 2 * se), clusters };
}

/** A log error e defined on log(y + 1) applied to a level x: (x + 1) e^e − 1, floored at 0. */
export const applyLogNoise = (x: number, e: number) => Math.max(0, (x + 1) * Math.exp(e) - 1);

/** Deterministic seed from a row key (common random numbers: every arm of a row draws the same noise picks). */
export function keySeed(key: string): number {
  let h = 2166136261;
  for (let i = 0; i < key.length; i++) { h ^= key.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

/** The drawn pass-through k keeps its rank when the triangular centre moves: k' = F_new^-1(F_old(k)), range 0.5-1.0. */
export function remapK(k: number, centre: number, a = 0.5, c0 = 0.75, b = 1.0): number {
  if (centre === c0) return k;
  const u = k <= c0 ? ((k - a) ** 2) / ((b - a) * (c0 - a)) : 1 - ((b - k) ** 2) / ((b - a) * (b - c0));
  return u < (centre - a) / (b - a) ? a + Math.sqrt(u * (b - a) * (centre - a)) : b - Math.sqrt((1 - u) * (b - a) * (b - centre));
}

/** T3's anchor (as in cli/turbo-t3.ts, here for tests and T3b): calibrate with the owner channel limited to vacant lots
 *  offered and not built on, so the origin's 1-unit flow (choice + owner) and the 2 and 3-4 unit flows equal the targets. */
export function calibrateWithOwner(cells: CellDraw[], targets: Alpha, owner: number, s: number, lam: NestScales, allowed: (o: OptionId) => boolean) {
  let own = owner;
  let cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  let fixedPoint = false;
  for (let it = 0; it < 20; it++) {
    const lim = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree);
    if (Math.abs(lim - own) <= 1e-4 * Math.max(1, own)) { fixedPoint = true; break; }
    own = lim;
    cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  }
  own = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree);
  return { cal: { ...cal, converged: cal.converged && fixedPoint }, own };
}
