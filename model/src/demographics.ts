/**
 * Demographics: population to 2040, households, homes released by older owners, county balance (D-062).
 *
 * What:   Per county and draw:
 *           (1) a cohort-component projection by single year of age (0–85+) and sex: survival from
 *               state life tables (with a mortality-improvement factor), births from a fertility
 *               schedule scaled to the county, net migration by age and sex from what the county
 *               actually saw 2020–2025 (scaled by a migration factor);
 *           (2) households by householder age and tenure: projected population × headship rates
 *               observed in the ACS (held constant);
 *           (3) homes released by older owners per year: owner households by age band × an annual
 *               release rate (deaths, moves to care, moves to renting) × the share that reaches the
 *               market (some are inherited and kept, or demolished);
 *           (4) balance: households formed vs homes released vs new homes built.
 * Why:    Aging owners will free up homes in some counties faster than new households form;
 *         elsewhere the opposite. Releases count toward net homes, and the balance shows shortage or
 *         surplus where zoning reforms alone would not.
 * Method: pure functions; every parameter is in assumptions/demographics.yaml with a source and range.
 */

export const AGES = 86; // single years 0–84 plus 85+

export interface Population {
  /** [sex 0 = male, 1 = female][age 0–85] */
  male: Float64Array;
  female: Float64Array;
}

export interface CohortInputs {
  base: Population;
  /** Annual probability of dying at each age, by sex (state life table). */
  qxMale: Float64Array;
  qxFemale: Float64Array;
  /** Births per woman per year by age (single years 15–49 used), the national schedule. */
  fertility: Float64Array;
  /** County fertility relative to the national schedule (from recent births or child–woman ratio). */
  fertilityScale: number;
  /** Net migrants per person per year by age and sex (residual 2020–2025). */
  migrationMale: Float64Array;
  migrationFemale: Float64Array;
}

export interface CohortDraw {
  /** Multiplier on the observed migration rates. */
  migrationFactor: number;
  /** Multiplier on fertility. */
  fertilityFactor: number;
  /** Annual proportional decline in death rates. */
  mortalityImprovement: number;
}

const SEX_RATIO_AT_BIRTH = 1.05; // boys per girl (vital statistics constant)

/** One step of the cohort-component projection (one year). */
export function stepYear(p: Population, inp: CohortInputs, dr: CohortDraw, yearsFromBase: number): Population {
  const improve = (1 - dr.mortalityImprovement) ** yearsFromBase;
  const male = new Float64Array(AGES), female = new Float64Array(AGES);
  const survive = (pop: Float64Array, qx: Float64Array, mig: Float64Array, out: Float64Array) => {
    for (let a = AGES - 1; a >= 0; a--) {
      const s = 1 - Math.min(1, qx[a]! * improve);
      const moved = pop[a]! * (1 + mig[a]! * dr.migrationFactor);
      if (a === AGES - 1) out[a]! += moved * s; // 85+ stays in the open interval
      else out[a + 1]! += moved * s;
    }
  };
  survive(p.male, inp.qxMale, inp.migrationMale, male);
  survive(p.female, inp.qxFemale, inp.migrationFemale, female);
  let births = 0;
  for (let a = 15; a <= 49; a++) births += ((p.female[a]! + female[a]!) / 2) * inp.fertility[a]! * inp.fertilityScale * dr.fertilityFactor;
  const boys = (births * SEX_RATIO_AT_BIRTH) / (1 + SEX_RATIO_AT_BIRTH);
  male[0] = boys * (1 - Math.min(1, inp.qxMale[0]! * improve)) * (1 + inp.migrationMale[0]! * dr.migrationFactor);
  female[0] = (births - boys) * (1 - Math.min(1, inp.qxFemale[0]! * improve)) * (1 + inp.migrationFemale[0]! * dr.migrationFactor);
  return { male, female };
}

export function project(inp: CohortInputs, dr: CohortDraw, years: number): Population[] {
  const out: Population[] = [inp.base];
  for (let y = 1; y <= years; y++) out.push(stepYear(out[y - 1]!, inp, dr, y));
  return out;
}

/**
 * Net migration rates by age that reconcile a starting and an ending population over n years
 * with survival only (residual method): ending ≈ survived(start) × (1 + m)^n, solved per cohort.
 */
export function residualMigration(start: Float64Array, end: Float64Array, qx: Float64Array, years: number): Float64Array {
  const m = new Float64Array(AGES);
  for (let a = 0; a < AGES; a++) {
    const from = Math.max(0, a - years);
    let survived = start[from]!;
    for (let k = from; k < Math.min(a, from + years); k++) survived *= 1 - qx[k]!;
    if (a >= AGES - 1) {
      // 85+: everyone at 85−years and older ends up here
      survived = 0;
      for (let b = AGES - 1 - years; b < AGES; b++) { let s = start[b]!; for (let k = 0; k < years; k++) s *= 1 - qx[Math.min(AGES - 1, b + k)]!; survived += s; }
    }
    const ratio = survived > 0 ? end[a]! / survived : 1;
    m[a] = a < years ? 0 : Math.max(-0.2, Math.min(0.2, ratio ** (1 / years) - 1)); // children born in the window: no residual
  }
  return m;
}

export interface AgeBand { from: number; to: number }
export const OWNER_BANDS: Record<string, AgeBand> = { "65_74": { from: 65, to: 74 }, "75_84": { from: 75, to: 84 }, "85_plus": { from: 85, to: 85 } };

export function bandTotal(p: Population, band: AgeBand): number {
  let t = 0;
  for (let a = band.from; a <= Math.min(band.to, AGES - 1); a++) t += p.male[a]! + p.female[a]!;
  return t;
}

/**
 * Homes released by older owners in one year: Σ over bands of owner households × release rate × share
 * reaching the market. Owner households = band population × owner headship (from the ACS).
 */
export function releases(p: Population, ownerHeadship: Record<string, number>, releaseRate: Record<string, number>, shareToMarket: number): number {
  let r = 0;
  for (const [k, band] of Object.entries(OWNER_BANDS)) r += bandTotal(p, band) * (ownerHeadship[k] ?? 0) * (releaseRate[k] ?? 0);
  return r * shareToMarket;
}

/** Households: Σ over householder age bands of population × headship (owner + renter). */
export function households(p: Population, headship: { band: AgeBand; rate: number }[]): number {
  return headship.reduce((s, h) => s + bandTotal(p, h.band) * h.rate, 0);
}
