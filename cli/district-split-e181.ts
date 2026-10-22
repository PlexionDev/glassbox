/**
 * E-181 (P2.7, D-269): the split of a county total over its parts, by construction location with measured errors. Used
 * by the E-181 scorer (cli/district-allocation-e181.ts) and, only once E-181 is adopted, by the district results.
 *
 * residualSplit(T, m, grids, u): each part's expected homes x_j = T m_j / sum m (m: mean shares from where homes were
 * built before, pipeline/district_allocation_e181.py) is moved by a measured log error r_j read from the percentile grid
 * of its band of x_j at a uniform position u_j: z_j = max(0, (x_j + 1) e^r_j - 1). The z_j are then rescaled so the parts
 * add to T exactly in every draw. A part can get none of the county's homes when its error is low enough.
 */

import type { Rng } from "../model/index.ts";

/** Gamma(shape, 1) draw (Marsaglia and Tsang; shape < 1 by the boost U^(1/shape)); used by the benchmark (E-177). */
export function gamma(shape: number, rng: Rng): number {
  if (!(shape > 0)) return 0;
  if (shape < 1) return gamma(shape + 1, rng) * Math.pow(1 - rng(), 1 / shape);
  const d = shape - 1 / 3, c = 1 / Math.sqrt(9 * d);
  for (;;) {
    let x: number, v: number;
    do {
      const u1 = 1 - rng(), u2 = rng();
      x = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
      v = 1 + c * x;
    } while (v <= 0);
    v = v * v * v;
    const u = 1 - rng();
    if (Math.log(u) < 0.5 * x * x + d - d * v + d * Math.log(v)) return d * v;
  }
}

/** Percentiles 0, 1, ..., 100 of measured log errors ln(y + 1) - ln(x + 1) for one bin. */
export type Grid = number[];

/** The value of a percentile grid at uniform position u in [0, 1) (linear between grid points). */
export function gridAt(g: Grid, u: number): number {
  const h = u * (g.length - 1), lo = Math.floor(h), hi = Math.min(lo + 1, g.length - 1);
  return g[lo]! + (h - lo) * (g[hi]! - g[lo]!);
}

/** Bands of expected homes x for the grids: [0, 1), [1, 5), [5, 25), [25, 125), [125, inf). */
export const BAND_EDGES = [1, 5, 25, 125];
export const BANDS = BAND_EDGES.length + 1;
export const band = (x: number): number => BAND_EDGES.filter((e) => x >= e).length;

/** One draw of a county total T over parts with mean shares m (any positive scale). grids: one per band (for the
 *  county's building type and density class); u: one uniform per part. T <= 0, a single part, or every z_j zero: the
 *  parts get T m_j / sum m. */
export function residualSplit(T: number, m: number[], grids: Grid[], u: number[]): number[] {
  if (!m.length) return [];
  const S = m.reduce((t, x) => t + x, 0);
  if (!(S > 0)) return m.map(() => T / m.length);
  if (!(T > 0) || m.length === 1) return m.map((x) => (T * x) / S);
  const z = m.map((x, j) => {
    const e = (T * x) / S;
    return Math.max(0, (e + 1) * Math.exp(gridAt(grids[band(e)]!, u[j]!)) - 1);
  });
  const Z = z.reduce((t, x) => t + x, 0);
  return Z > 0 ? z.map((x) => (T * x) / Z) : m.map((x) => (T * x) / S);
}

/** One draw of a county's homes N over its units by component: component c gets mass_c x N, split over its units by
 *  residualSplit with the units' mean shares m and uniforms u (both indexed like the units). The scorer (masses = the
 *  component's share of m) and the district results (masses = the run's reach share, D-229) both call this. */
export function componentSplit(N: number, m: number[], comps: { idx: number[]; mass: number }[], grids: Grid[], u: number[]): number[] {
  const out = new Array<number>(m.length).fill(0);
  for (const c of comps) {
    const y = residualSplit(c.mass * N, c.idx.map((j) => m[j]!), grids, c.idx.map((j) => u[j]!));
    c.idx.forEach((j, i) => { out[j] = y[i]!; });
  }
  return out;
}
