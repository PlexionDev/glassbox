/**
 * Seeded random numbers and parameter distributions.
 *
 * What:   A small, fast pseudo-random generator (mulberry32) and samplers for
 *         the distribution types allowed in assumptions/*.yaml.
 * Why:    Same seed ⇒ identical results (economic invariant, CLAUDE.md §4.6),
 *         in the browser and in Node, with no dependency.
 * Method: mulberry32 (Tommy Ettinger, public-domain method); inverse-CDF
 *         sampling for triangular; Box–Muller for normal; two-piece uniform (D-384) by one uniform: below 0.5 it
 *         maps onto [min, median], from 0.5 onto [median, max], so the draws' median is exactly `median`.
 */

export type Distribution =
  | { type: "fixed" }
  | { type: "uniform"; min: number; max: number }
  | { type: "triangular"; min: number; mode: number; max: number }
  | { type: "normal"; mean: number; sd: number }
  /** D-224 (E-166): median × exp(sdlog × z), z standard normal (Box–Muller, as normal: two uniforms per draw). */
  | { type: "lognormal"; median: number; sdlog: number }
  /** D-384 (F4 inputs: the frozen central is the median of the draws): half the mass uniform on [min, median], half
   *  uniform on [median, max]. min = median puts the lower half exactly at min. */
  | { type: "two_piece_uniform"; min: number; median: number; max: number };

export type Rng = () => number; // uniform on [0, 1)

export function makeRng(seed: number): Rng {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Integer in [0, n). */
export function randInt(rng: Rng, n: number): number {
  return Math.floor(rng() * n);
}

/** One draw of a parameter; `value` is used when the distribution is fixed. */
export function sample(dist: Distribution, value: number, rng: Rng): number {
  switch (dist.type) {
    case "fixed":
      return value;
    case "uniform":
      return dist.min + (dist.max - dist.min) * rng();
    case "triangular": {
      const { min, mode, max } = dist;
      const u = rng();
      const c = (mode - min) / (max - min);
      return u < c
        ? min + Math.sqrt(u * (max - min) * (mode - min))
        : max - Math.sqrt((1 - u) * (max - min) * (max - mode));
    }
    case "normal": {
      const u1 = 1 - rng(); // (0, 1]
      const u2 = rng();
      return dist.mean + dist.sd * Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    }
    case "lognormal": {
      const u1 = 1 - rng(); // (0, 1]
      const u2 = rng();
      return dist.median * Math.exp(dist.sdlog * Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2));
    }
    case "two_piece_uniform": {
      const u = rng();
      return u < 0.5 ? dist.min + (dist.median - dist.min) * (2 * u) : dist.median + (dist.max - dist.median) * (2 * u - 1);
    }
  }
}
