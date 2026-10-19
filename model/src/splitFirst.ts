/**
 * E-152 (D-200; candidate, not production unless adopted): 1–4 unit and 5+ unit permits forecast separately and summed.
 *
 * What:   For a state's county panel (total units by county and year) and each county-year's 5+ units:
 *           small  = total − 5+ (1–4 unit structures): the production county path (runBaseline on the small series,
 *                    persistence estimated on that panel, production anchor and centring; no range calibration yet);
 *           large  = the 5+ series pooled to one aggregate per group (state, chosen in E-152's diagnosis by a rule
 *                    stated before any outcome), forecast by runBaseline on the aggregate, then allocated to counties
 *                    by the E-120 share rule (model/src/metroFirst.ts allocateToCounties: recent share pulled toward the
 *                    15-year share by λ = k ÷ (k + the county's 5+ units in the start-level years): partial pooling,
 *                    D-136) with share-allocation noise;
 *           county = small + large in every draw and year, then the production range calibration (E-036 widths by
 *                    county type, `s.rangeErrors`) on the sum.
 * Why:    Paul (2026-10-19): "forecast 1–4 unit and 5+ unit permits separately, with the 5+ component pooled at state or
 *         metro level to absorb project lumpiness, aimed at the suburban and urban shortfall".
 * Note:   One mechanism for every county and state; no city-specific path (a --place run keeps production).
 */

import { mean, range } from "./stats.ts";
import { calibrateDraws, detrend, estimatePersistence, runBaseline, type BaselineInput, type BaselineResult, type BaselineSettings, type CountyBaseline } from "./baseline.ts";
import { allocateToCounties, buildGroups, type MetroFirstOptions } from "./metroFirst.ts";

export const SPLIT_FIRST_METHOD = "baseline-v1-split-5plus";

/** Split a total panel into 1–4 and 5+ panels; `large(geoid, year)` gives the county-year's 5+ units (missing = 0). */
export function splitPanels(input: BaselineInput, large: (geoid: string, year: number) => number): { small: BaselineInput; big: BaselineInput } {
  const big = { years: input.years, counties: input.counties.map((c) => ({ geoid: c.geoid, name: c.name, units: input.years.map((y, t) => Math.min(c.units[t]!, Math.max(0, large(c.geoid, y)))) })) };
  const small = { years: input.years, counties: input.counties.map((c, i) => ({ geoid: c.geoid, name: c.name, units: c.units.map((u, t) => u - big.counties[i]!.units[t]!) })) };
  return { small, big };
}

/** The persistence setting re-estimated on another panel, keeping the caller's half-width (uniform ρ ± hw) or fixed form. */
function persistenceOn(panel: BaselineInput, s: BaselineSettings): BaselineSettings["persistence"] {
  if (!s.persistence) return undefined;
  const rho = estimatePersistence(panel, s.fitWindowYears).rho;
  const d = s.persistence.distribution as { type: string; min?: number; max?: number };
  if (d.type === "uniform" && d.max !== undefined) {
    const hw = d.max - s.persistence.value;
    return { value: rho, distribution: { type: "uniform", min: Math.max(0, rho - hw), max: Math.min(1, rho + hw) } };
  }
  return { value: rho, distribution: { type: "fixed" } };
}

export interface SplitOptions extends MetroFirstOptions {
  /** Group of a county for the 5+ aggregate (E-152: its state). */
  groupOf: (geoid: string) => string;
}

export function runSplitFirst(input: BaselineInput, large: (geoid: string, year: number) => number, s: BaselineSettings, o: SplitOptions): BaselineResult {
  if (s.levelShift) throw new Error("runSplitFirst: an economic condition (--economy) is not combined with the E-152 candidate");
  const { small, big } = splitPanels(input, large);
  const noCal = { ...s, rangeErrors: undefined };
  const smallRun = runBaseline(small, { ...noCal, persistence: persistenceOn(small, s) }, { keepCountyYearDraws: true });
  const groups = buildGroups(big, o.groupOf);
  const gs: BaselineSettings = { ...noCal, persistence: persistenceOn(groups.input, s), ...(s.anchor ? { anchor: { ...s.anchor, drift: undefined } } : {}) };
  const groupRun = runBaseline(groups.input, gs, { keepCountyYearDraws: true });
  const bigRes = allocateToCounties(big, groups, groupRun, s, o);
  const H = smallRun.years.length, D = s.draws, W = s.fitWindowYears, L = s.startLevelYears;
  const stateYear = Array.from({ length: H }, () => new Float64Array(D));
  const counties: CountyBaseline[] = [];
  const countyTotalDraws: Float64Array[] = [], countyYearDraws: Float64Array[][] = [];
  input.counties.forEach((c, i) => {
    const yearDraws = Array.from({ length: H }, (_, h) => {
      const a = smallRun.countyYearDraws![i]![h]!, b = bigRes.countyYearDraws![i]![h]!;
      const x = new Float64Array(D);
      for (let d = 0; d < D; d++) x[d] = a[d]! + b[d]!;
      return x;
    });
    const total = new Float64Array(D);
    for (const yd of yearDraws) for (let d = 0; d < D; d++) total[d]! += yd[d]!;
    const errs = s.rangeErrors?.(c.geoid);
    if (errs && errs.length > 1) calibrateDraws(total, yearDraws, errs, s.rangeIndependence ?? 0, (s.seed ^ fnv(c.geoid)) >>> 0);
    for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateYear[h]![d]! += yearDraws[h]![d]!;
    const w = c.units.slice(-W);
    counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean: mean(w.slice(-L)), trendLog: detrend(w.map(Math.log1p)).trendLog, byYear: yearDraws.map(range), total: range(total) });
    countyTotalDraws.push(total);
    countyYearDraws.push(yearDraws);
  });
  const stateTotalDraws = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  return {
    method: SPLIT_FIRST_METHOD, years: smallRun.years, bridgeYears: smallRun.bridgeYears, fitYears: smallRun.fitYears, counties,
    state: { recentAnnualMean: counties.reduce((a, c) => a + c.recentAnnualMean, 0), byYear: stateYear.map(range), total: range(stateTotalDraws) },
    stateTotalDraws, countyTotalDraws, countyYearDraws,
  };
}

function fnv(x: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < x.length; i++) h = Math.imul(h ^ x.charCodeAt(i), 0x01000193);
  return h >>> 0;
}
