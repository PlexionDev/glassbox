/**
 * Federal LIHTC expansion (current law from 2026): a separate labelled line beside net homes (E-116, D-149).
 *
 * What:   Homes added by the 2025 federal tax law's housing-credit changes (Pub. L. 119-21 sec. 70422), placed in
 *         service in each run year, with a range, split to counties. Reported on its own labelled line, never added to
 *         the permit baseline, "new_permitted" or net homes' "total".
 * Why:    The law is current law from 2026, but the permit baseline is fit on years with the earlier credit amounts,
 *         so it leaves the expansion out (lever file levers/lihtc_expansion.yaml, bias under).
 * Method: Two components, per draw d (inputs from validation/lihtc_expansion.json, pipeline/lihtc_expansion.py):
 *         9% credits (statute): the added credits a year are 0.12 / 1.12 of the state's 2026 per-capita or small-state
 *           amount (26 U.S.C. 42(h)(3)(C)(ii), (I); Rev. Proc. 2025-32: $3.416 per person, $3,953,600 minimum), held
 *           at the 2026 amount. Homes allocated in year y >= 2026 = added credits ÷ c_d(y), where c_d(y) = the state's
 *           ceiling credits per new-construction 9% home (HUD LIHTC database, allocation years 2011-2016, with the
 *           state's partially pooled level) carried to 2025 by the multifamily input-price index, × exp(z1 × sd) and
 *           grown after 2025 at g_d = g + z2 × g_sd a year. Homes placed in service in year t = Σ_y homes(y) × p9[t − y],
 *           p9 = the database's allocation-to-placed-in-service lag shares (lag 6 holds 6 years or more, placed at 6).
 *         4% bond test (judgment): from bonds issued after 2025 a building needs 25%, not 50%, of its basis bond
 *           financed. Homes placed in service in t = the state's recent bond-financed new-construction LIHTC homes a
 *           year × u_d × Σ_{k=0}^{t−2026} p4[k], u_d ~ triangular(min, mode, max), judgment (no usable published estimate).
 *         Own random stream (run seed × a fixed label), so no other draw changes; independent of the permit draws.
 *         z1 and z2 are drawn independently, although the fitted level and growth correlate (about 0.8): the range
 *         is somewhat too narrow (the line is not adopted, D-149).
 *         Gross: homes the credits finance, not net of homes that would have been built anyway (crowd-out not modeled).
 */

import { makeRng, sample } from "./rng.ts";

/** One state's inputs (validation/lihtc_expansion.json states[fips]). */
export interface LihtcState {
  /** Added 9% ceiling credits a year from 2026: (0.12 / 1.12) × max($3.416 × population, $3,953,600). */
  addedCreditsPerYear: number;
  /** ln of the state's ceiling credits per new-construction 9% home at 2025 costs (all lags), and its spread. */
  lnCreditsPerHome2025: number;
  lnCreditsPerHomeSd: number;
  /** Annual log growth of credits per home after 2025, and its standard error. */
  growth: number;
  growthSd: number;
  /** Allocation-to-placed-in-service lag shares, lags 0..6 (6 = six years or more); each sums to 1. */
  lag9: number[];
  lag4: number[];
  /** Recent bond-financed (4%) new-construction LIHTC homes placed in service a year in the state. */
  bondHomesPerYear: number;
  /** Judgment: added 4% homes as a share of that flow once the 25% test applies (triangular). */
  bondUptake: { min: number; mode: number; max: number };
}

/** The stream label: changing it changes this line's draws only. */
export const LIHTC_STREAM = "federal_lihtc_expansion_baseline";
/** First calendar year of the 2025 law's credit changes (sec. 70422(a)(2), (b)(2)). */
export const LIHTC_FIRST_YEAR = 2026;
/** The year the credits-per-home level is carried to (the input-price index's last full year). */
export const LIHTC_COST_YEAR = 2025;

function fnv(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

export interface LihtcDraws {
  /** Per run year (aligned to `years`), homes placed in service per draw: both components. */
  byYear: Float64Array[];
  /** Homes over all run years per draw: total, 9% component, 4% component. */
  total: Float64Array;
  ninePercent: Float64Array;
  bondTest: Float64Array;
}

function checkLags(p: number[], name: string): void {
  if (p.length !== 7 || p.some((x) => !(x >= 0)) || Math.abs(p.reduce((a, x) => a + x, 0) - 1) > 1e-6) throw new Error(`lihtc: ${name} needs 7 shares >= 0 summing to 1`);
}

/** Homes placed in service in each of `years` (calendar years), one value per draw (never negative). */
export function lihtcDraws(s: LihtcState, years: number[], draws: number, seed: number): LihtcDraws {
  checkLags(s.lag9, "lag9");
  checkLags(s.lag4, "lag4");
  const u = s.bondUptake;
  if (!(u.min >= 0 && u.min <= u.mode && u.mode <= u.max)) throw new Error("lihtc: bond uptake needs 0 <= min <= mode <= max");
  if (!(s.addedCreditsPerYear >= 0) || !(s.bondHomesPerYear >= 0) || !(s.lnCreditsPerHomeSd >= 0) || !(s.growthSd >= 0) || !Number.isFinite(s.lnCreditsPerHome2025))
    throw new Error("lihtc: credits, bond homes and spreads must be finite and >= 0");
  const rng = makeRng((seed ^ fnv(LIHTC_STREAM)) >>> 0);
  const tri = u.max > u.min ? { type: "triangular" as const, ...u } : { type: "fixed" as const };
  const byYear = years.map(() => new Float64Array(draws));
  const total = new Float64Array(draws), nine = new Float64Array(draws), bond = new Float64Array(draws);
  for (let d = 0; d < draws; d++) {
    const z1 = sample({ type: "normal", mean: 0, sd: 1 }, 0, rng);
    const z2 = sample({ type: "normal", mean: 0, sd: 1 }, 0, rng);
    const ud = sample(tri, u.mode, rng);
    const lnc = s.lnCreditsPerHome2025 + z1 * s.lnCreditsPerHomeSd, g = s.growth + z2 * s.growthSd;
    years.forEach((t, i) => {
      let h9 = 0, cum4 = 0;
      for (let y = LIHTC_FIRST_YEAR; y <= t; y++) {
        const k = t - y; // lag 6 stands for six years or more, placed at exactly six
        if (k > 6) continue;
        h9 += (s.addedCreditsPerYear / Math.exp(lnc + g * (y - LIHTC_COST_YEAR))) * s.lag9[k]!;
        cum4 += s.lag4[k]!;
      }
      const h4 = s.bondHomesPerYear * ud * cum4;
      byYear[i]![d] = Math.max(0, h9) + Math.max(0, h4);
      nine[d]! += Math.max(0, h9);
      bond[d]! += Math.max(0, h4);
    });
    total[d] = nine[d]! + bond[d]!;
  }
  return { byYear, total, ninePercent: nine, bondTest: bond };
}
