/**
 * Long-range context: household growth vs homes added, 2027–2040 (E-094, D-130). A reporting module, off the critical path.
 *
 * What:   For each county (and, by population shares, each legislative district and the state), the cumulative balance
 *         from 2027 to each year Y up to 2040, draw by draw:
 *             B(Y) = Σ_{t=2027..Y} [ new homes(t) + reform increment(t) + net vacant returns(t) ] − [ H(Y) − H(2026) ]
 *         where H is projected households (the D-062 cohort-component layer). Positive = more homes added since 2027 than
 *         households added (a surplus of additions); negative = a shortage. Today's backlog is not included: B starts at 0.
 * Accounting (D-062, confirmed by Paul): homes released by older owners are turnover of existing homes. Most come from
 *         households that end, which the household projection already subtracts, so they are NOT added to supply here
 *         (that would count each dissolved household twice). They are reported beside the balance against gross household
 *         formation (net growth + releases), which leaves the balance unchanged.
 * Release speed (stress test): slower aging-in-place releases (every owner release rate × the low end of its D-062 range
 *         ÷ its mode) and faster releases (× the high end ÷ the mode). The extra (or forgone) exits change households only
 *         where the household ends or leaves the county (a dissolution share, judgment); an owner who moves to a rental in
 *         the county still needs a home. The gap D in older-owner households follows a stock-flow rule:
 *             D(t) = D(t−1) × (1 − r̄(t)) + Σ_b (m_b − 1) × r_b × O_b(t),   H_alt(t) = H(t) − dissolution × D(t)
 *         (r̄ = owner-weighted base exit rate: removed households would have left at the base rate anyway).
 * After 2031: the run's permits stop at its five-year horizon. Later years hold each draw's 2031 level × an extension
 *         factor (judgment), separately for the baseline and the reform increment; net vacant returns keep their pace.
 * Flag (pre-registered, E-094): P(B(Y) ≥ 0) ≥ θ (θ = 2/3, "likely"). The first such year Y; "likely tips into surplus in
 *         the 2030s" when it falls in 2030–2039; "short-term shortage, possible long-term surplus" when also the 2027–2031
 *         balance has a negative median.
 * Method: pure functions; no I/O. Parameters in assumptions/reporting/long_range.yaml (own seeded draws).
 */

import { range, type Range } from "./stats.ts";

export const LONG_RANGE_LABEL = "long-range context, outside the 5-year horizon";
export const LR_FIRST_YEAR = 2027;
export const LR_LAST_YEAR = 2040;
export const TIP_WINDOW: [number, number] = [2030, 2039];
export const SHORT_TERM_LAST_YEAR = 2031;
export const BANDS = ["65_74", "75_84", "85_plus"] as const;
export type Band = (typeof BANDS)[number];
export type Speed = "central" | "slower" | "faster";
export const SPEEDS: Speed[] = ["central", "slower", "faster"];

export interface LongRangeCounty {
  geoid: string;
  name: string;
  /** Households per year from the demographic base year, per demographic draw: [yearIndex][k]. */
  households: Float64Array[];
  /** Owner households per release band: [band][yearIndex][k]. */
  owners: Record<Band, Float64Array[]>;
  /** Release rates per demographic draw. */
  releaseRates: Record<Band, Float64Array>;
  /** Share of released homes that reach the market, per demographic draw. */
  shareToMarket: Float64Array;
  /** Baseline permits per reported year, per main draw: [h][d] (h over runYears). */
  baselineYear: Float64Array[];
  /** Net vacant homes returned to use per year, per main draw. */
  vacantPerYear: Float64Array;
}

export interface LongRangeSettings {
  /** The demographic projection's base year (index 0 of households/owners). */
  baseYear: number;
  /** The run's reported years (2027–2031). */
  runYears: number[];
  draws: number;
  demoDraws: number;
  /** Per main draw. */
  constructionExtension: Float64Array;
  reformExtension: Float64Array;
  dissolutionShare: Float64Array;
  /** D-165 high lock-in stress (absent = none): the central path's owner exits are slowed by `release` (a gap D as in the
   *  release-speed test, every band) and its releases reaching the market scaled by release x market. */
  stress?: { release: number; market: number };
  /** Release-rate multipliers per alternative and band. */
  speedMultipliers: Record<"slower" | "faster", Record<Band, number>>;
  threshold: number;
}

export const LR_YEARS = Array.from({ length: LR_LAST_YEAR - LR_FIRST_YEAR + 1 }, (_, i) => LR_FIRST_YEAR + i);

/** Release-speed multipliers from a band's distribution: low end ÷ mode (slower), high end ÷ mode (faster). */
export function speedMultipliersFrom(dists: Record<Band, { min: number; mode: number; max: number }>): Record<"slower" | "faster", Record<Band, number>> {
  const m = (f: (d: { min: number; mode: number; max: number }) => number) => Object.fromEntries(BANDS.map((b) => [b, f(dists[b])])) as Record<Band, number>;
  return { slower: m((d) => d.min / d.mode), faster: m((d) => d.max / d.mode) };
}

/** The older-owner household gap D(t) per year in LR_YEARS, per demographic draw (0 for "central"). */
export function ownerGap(c: LongRangeCounty, s: LongRangeSettings, speed: Speed): Float64Array[] {
  const out = LR_YEARS.map(() => new Float64Array(s.demoDraws));
  if (speed === "central" && !s.stress) return out;
  const mult = speed === "central" ? (Object.fromEntries(BANDS.map((b) => [b, s.stress!.release])) as Record<Band, number>) : s.speedMultipliers[speed];
  for (let k = 0; k < s.demoDraws; k++) {
    let D = 0;
    LR_YEARS.forEach((y, i) => {
      const yi = y - s.baseYear;
      let owners = 0, exits = 0, extra = 0;
      for (const b of BANDS) {
        const o = c.owners[b][yi]![k]!, r = c.releaseRates[b][k]!;
        owners += o; exits += o * r; extra += (mult[b] - 1) * r * o;
      }
      const rbar = owners > 0 ? exits / owners : 0;
      D = D * (1 - rbar) + extra;
      out[i]![k] = D;
    });
  }
  return out;
}

/** Homes released by older owners reaching the market per year in LR_YEARS, per demographic draw (first order). */
export function releasesPath(c: LongRangeCounty, s: LongRangeSettings, speed: Speed): Float64Array[] {
  return LR_YEARS.map((y) => {
    const yi = y - s.baseYear, a = new Float64Array(s.demoDraws);
    for (let k = 0; k < s.demoDraws; k++) {
      let r = 0;
      for (const b of BANDS) r += (speed === "central" ? 1 : s.speedMultipliers[speed][b]) * c.releaseRates[b][k]! * c.owners[b][yi]![k]!;
      a[k] = speed === "central" && s.stress ? r * c.shareToMarket[k]! * s.stress.release * s.stress.market : r * c.shareToMarket[k]!;
    }
    return a;
  });
}

export interface Components {
  /** Cumulative from 2027 to each year in LR_YEARS, per main draw. */
  newHomes: Float64Array[];
  reform: Float64Array[];
  vacant: Float64Array[];
  netHouseholdGrowth: Float64Array[];
  balance: Float64Array[];
}

/** Cumulative components and balance for one county under one reform variant and one release speed. */
export function countyBalance(c: LongRangeCounty, s: LongRangeSettings, reformYear: Float64Array[] | undefined, speed: Speed, gap?: Float64Array[]): Components {
  const H = s.runYears.length, D = s.draws, n = LR_YEARS.length;
  const mk = () => Array.from({ length: n }, () => new Float64Array(D));
  const out: Components = { newHomes: mk(), reform: mk(), vacant: mk(), netHouseholdGrowth: mk(), balance: mk() };
  const g = gap ?? ownerGap(c, s, speed);
  const i2026 = LR_FIRST_YEAR - 1 - s.baseYear;
  for (let d = 0; d < D; d++) {
    const k = d % s.demoDraws;
    let nh = 0, rf = 0, vc = 0;
    LR_YEARS.forEach((y, i) => {
      const h = y - s.runYears[0]!;
      nh += h < H ? c.baselineYear[h]![d]! : c.baselineYear[H - 1]![d]! * s.constructionExtension[d]!;
      if (reformYear) rf += h < H ? reformYear[h]![d]! : reformYear[H - 1]![d]! * s.reformExtension[d]!;
      vc += c.vacantPerYear[d]!;
      const growth = c.households[y - s.baseYear]![k]! - c.households[i2026]![k]! - s.dissolutionShare[d]! * g[i]![k]!;
      out.newHomes[i]![d] = nh; out.reform[i]![d] = rf; out.vacant[i]![d] = vc; out.netHouseholdGrowth[i]![d] = growth;
      out.balance[i]![d] = nh + rf + vc - growth;
    });
  }
  return out;
}

export type FlagStatus = "likely surplus before 2030" | "likely tips into surplus in the 2030s" | "likely surplus first in 2040" | "no likely surplus by 2040";

export interface Flag {
  first_likely_surplus_year: number | null;
  status: FlagStatus;
  likely_tips_into_surplus_2030s: boolean;
  short_term_shortage: boolean;
  short_term_shortage_long_term_surplus_risk: boolean;
  /** Disclosed companion, not part of the registered rule (E-094 review): the first year from which P(surplus) ≥ θ in
   *  every year through 2040, or null; and whether P falls back below θ after the first likely-surplus year. */
  likely_surplus_sustained_from: number | null;
  dips_back_below_threshold: boolean;
}

/** The pre-registered rule (E-094) applied to a cumulative balance path (one array of draws per year in LR_YEARS). */
export function flagOf(balance: Float64Array[], threshold: number): Flag {
  const tol = 1e-9;
  const pSurplus = balance.map((b) => { let n = 0; for (let d = 0; d < b.length; d++) if (b[d]! >= -tol) n++; return n / b.length; });
  const idx = pSurplus.findIndex((p) => p >= threshold - 1e-12);
  const first = idx >= 0 ? LR_YEARS[idx]! : null;
  const tips = first !== null && first >= TIP_WINDOW[0] && first <= TIP_WINDOW[1];
  const shortTerm = range(balance[LR_YEARS.indexOf(SHORT_TERM_LAST_YEAR)]!).p50 < 0;
  const status: FlagStatus = first === null ? "no likely surplus by 2040" : first < TIP_WINDOW[0] ? "likely surplus before 2030" : tips ? "likely tips into surplus in the 2030s" : "likely surplus first in 2040";
  let sus = -1;
  for (let i = pSurplus.length - 1; i >= 0 && pSurplus[i]! >= threshold - 1e-12; i--) sus = i;
  const dips = idx >= 0 && pSurplus.slice(idx).some((p) => p < threshold - 1e-12);
  return { first_likely_surplus_year: first, status, likely_tips_into_surplus_2030s: tips, short_term_shortage: shortTerm, short_term_shortage_long_term_surplus_risk: shortTerm && tips,
    likely_surplus_sustained_from: sus >= 0 ? LR_YEARS[sus]! : null, dips_back_below_threshold: dips };
}

export function pSurplusPath(balance: Float64Array[]): number[] {
  return balance.map((b) => { let n = 0; for (let d = 0; d < b.length; d++) if (b[d]! >= -1e-9) n++; return Number((n / b.length).toFixed(3)); });
}

export const round0 = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });

/** Weighted sum of county arrays (districts, state): Σ w_c × x_c, year by year and draw by draw. */
export function weightedSum(parts: { x: Float64Array[]; w: number }[], years: number, draws: number): Float64Array[] {
  const out = Array.from({ length: years }, () => new Float64Array(draws));
  for (const { x, w } of parts) for (let i = 0; i < years; i++) { const a = x[i]!, o = out[i]!; for (let d = 0; d < draws; d++) o[d]! += w * a[d]!; }
  return out;
}

/** Plain-language note for the district panel (neutral wording; the app shows it only where the flag applies). */
export function panelNote(f: Flag, threshold: number): string | null {
  if (!f.short_term_shortage_long_term_surplus_risk) return null;
  return `Short-term shortage, possible long-term surplus (${LONG_RANGE_LABEL}): over 2027–2031, household growth exceeds homes added here in the median simulated future. By ${f.first_likely_surplus_year}, homes added since 2027 exceed household growth in at least ${(100 * threshold).toFixed(1)}% of simulated futures ("likely"), as projected household growth slows. Long-range projections are uncertain and ranges are wide; today's backlog is not counted.`;
}
