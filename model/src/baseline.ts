/**
 * Baseline forecast v0 — homes likely to be permitted under current law.
 *
 * What:   For every county, five years of permitted housing units as a range
 *         (P10/P50/P90), summed to the state draw by draw.
 * Why:    Every scenario is reported "relative to current law"; this is that
 *         reference (CLAUDE.md §4.2).
 * Inputs: annual permits per county (Census BPS) on a common run of years;
 *         settings from assumptions/baseline.yaml.
 * Output: per-county and statewide ranges per reported year (default 2027–2031:
 *         data end in 2025 and no pending bill can take effect before 2027, so
 *         2026 is simulated as an unreported bridge year) and for the five-year total,
 *         plus the statewide draws (for odds of reaching a goal).
 * Method: Work in log(units + 1), which keeps counts positive and treats a
 *         change from 100 to 120 like one from 1,000 to 1,200.
 *           start level = log of the average of the last few years
 *           trend       = median yearly change over the fit window, damped:
 *                         year h of the forecast adds trend × φ^h (Gardner &
 *                         McKenzie 1985), φ drawn per simulation (0 = flat,
 *                         1 = the trend continues undamped)
 *           shocks      = each simulated year re-uses the deviation one real
 *                         historical year had from its county's average change;
 *                         the SAME historical year is used for every county in
 *                         a draw, so statewide booms and busts move together
 *                         (a residual bootstrap; Efron & Tibshirani 1993).
 *                         Shocks are capped at ± shockCapLog (one-off surges
 *                         such as Philadelphia's 2021 permit rush would
 *                         otherwise dominate), then centred so they average
 *                         out in homes, not just in logs.
 *         v0 does not yet condition on interest rates or construction costs
 *         (added in v1). Counties without permits for every year of the fit
 *         window are excluded and reported (see alignCounties), never zero-filled.
 */

import { makeRng, randInt, sample, type Distribution } from "./rng.ts";
import { mean, median, range, type Range } from "./stats.ts";

export const BASELINE_METHOD = "baseline-v0";

export interface CountySeries {
  geoid: string;
  name: string;
  /** Units permitted each year, aligned to BaselineInput.years. */
  units: number[];
}

export interface BaselineInput {
  /** Consecutive calendar years of history, oldest first. */
  years: number[];
  counties: CountySeries[];
}

export interface BaselineSettings {
  horizonYears: number;
  /**
   * First reported forecast year. Years between the last year of data and this
   * one are simulated as unreported "bridge" years so the reported window
   * starts when a policy could first take effect. Default: last data year + 1.
   */
  firstReportYear?: number;
  fitWindowYears: number;
  startLevelYears: number;
  /** φ: share of the trend that carries into each further year. */
  trendDamping: { value: number; distribution: Distribution };
  /** Largest yearly shock (in log units) resampled from history. */
  shockCapLog: number;
  draws: number;
  seed: number;
}

export interface CountyBaseline {
  geoid: string;
  name: string;
  /** Mean units permitted per year over the last `startLevelYears` of history. */
  recentAnnualMean: number;
  /** Median yearly change in log units over the fit window (before damping). */
  trendLog: number;
  byYear: Range[];
  total: Range;
}

export interface BaselineResult {
  method: string;
  /** Reported forecast years. */
  years: number[];
  /** Simulated but unreported years between the data and the reported window. */
  bridgeYears: number[];
  fitYears: [number, number];
  counties: CountyBaseline[];
  state: { recentAnnualMean: number; byYear: Range[]; total: Range };
  /** Statewide five-year total in every draw (paired across scenarios by seed). */
  stateTotalDraws: Float64Array;
  /** Per-county five-year totals by draw; only when `keepCountyDraws` is set (tests, audits). */
  countyTotalDraws?: Float64Array[];
  /** Per-county, per-reported-year draws ([county][year][draw]); for scenarios that scale the baseline. */
  countyYearDraws?: Float64Array[][];
}

export interface PermitRecord {
  geoid: string;
  name: string;
  year: number;
  /** null/undefined/NaN = no record for that county-year (not zero permits). */
  units: number | null | undefined;
}

export interface ExcludedCounty {
  geoid: string;
  name: string;
  missingYears: number[];
}

/**
 * Turn long-format permit records into aligned county series for the fit window.
 *
 * A county missing any year of the window (e.g. Connecticut's 2022 switch from
 * counties to planning regions) is EXCLUDED and listed — never zero-filled, which
 * would fabricate a collapse in permits.
 */
export function alignCounties(
  records: PermitRecord[],
  fitWindowYears: number,
): { input: BaselineInput; excluded: ExcludedCounty[] } {
  const allYears = [...new Set(records.map((r) => r.year))].sort((a, b) => a - b);
  const years = allYears.slice(-fitWindowYears);
  for (let i = 1; i < years.length; i++) {
    if (years[i] !== years[i - 1]! + 1) throw new Error(`permit history has a gap before ${years[i]}`);
  }
  const byCounty = new Map<string, { name: string; units: Map<number, number> }>();
  for (const r of records) {
    const c = byCounty.get(r.geoid) ?? { name: r.name, units: new Map() };
    if (r.units != null && Number.isFinite(r.units)) c.units.set(r.year, r.units);
    byCounty.set(r.geoid, c);
  }
  const counties: CountySeries[] = [];
  const excluded: ExcludedCounty[] = [];
  for (const [geoid, c] of [...byCounty].sort(([a], [b]) => a.localeCompare(b))) {
    const missingYears = years.filter((y) => !c.units.has(y));
    if (missingYears.length) excluded.push({ geoid, name: c.name, missingYears });
    else counties.push({ geoid, name: c.name, units: years.map((y) => c.units.get(y)!) });
  }
  return { input: { years, counties }, excluded };
}

export function validateInput(input: BaselineInput, s: BaselineSettings): void {
  const { years, counties } = input;
  for (let i = 1; i < years.length; i++) {
    if (years[i] !== years[i - 1]! + 1) throw new Error(`years must be consecutive (gap at ${years[i]})`);
  }
  if (s.fitWindowYears < 3 || s.fitWindowYears > years.length) {
    throw new Error(`fitWindowYears ${s.fitWindowYears} needs 3..${years.length} years of history`);
  }
  if (s.startLevelYears < 1 || s.startLevelYears > s.fitWindowYears) throw new Error("bad startLevelYears");
  if (!(s.horizonYears >= 1 && s.draws >= 1)) throw new Error("horizonYears and draws must be ≥ 1");
  if (!(s.shockCapLog > 0)) throw new Error("shockCapLog must be > 0");
  const lastYear = years[years.length - 1]!;
  if (s.firstReportYear !== undefined && !(s.firstReportYear > lastYear && s.firstReportYear <= lastYear + 3)) {
    throw new Error(`firstReportYear ${s.firstReportYear} must be 1–3 years after the last data year ${lastYear}`);
  }
  for (const c of counties) {
    if (c.units.length !== years.length) throw new Error(`${c.geoid}: ${c.units.length} values for ${years.length} years`);
    if (c.units.some((u) => !(u >= 0 && Number.isFinite(u)))) throw new Error(`${c.geoid}: units must be finite and ≥ 0`);
  }
}

export function runBaseline(
  input: BaselineInput,
  s: BaselineSettings,
  opts: { keepCountyDraws?: boolean; keepCountyYearDraws?: boolean } = {},
): BaselineResult {
  validateInput(input, s);
  const H = s.horizonYears;
  const lastYear = input.years[input.years.length - 1]!;
  const firstReportYear = s.firstReportYear ?? lastYear + 1;
  const B = firstReportYear - lastYear - 1; // unreported bridge years
  const S = B + H; // simulated years
  const D = s.draws;
  const W = s.fitWindowYears;
  const fitYears = input.years.slice(-W);
  const nShocks = W - 1; // one shock per year-over-year change in the window

  // Draw everything random up front, once, so every county (and later every
  // scenario) sees the same futures: paired draws.
  const rng = makeRng(s.seed);
  const damping = new Float64Array(D);
  const shockIdx = new Uint16Array(D * S);
  for (let d = 0; d < D; d++) {
    damping[d] = sample(s.trendDamping.distribution, s.trendDamping.value, rng);
    for (let t = 0; t < S; t++) shockIdx[d * S + t] = randInt(rng, nShocks);
  }

  const stateYear = Array.from({ length: H }, () => new Float64Array(D));
  const countyTotalDraws: Float64Array[] = [];
  const countyYearDraws: Float64Array[][] = [];
  const counties: CountyBaseline[] = [];
  let stateRecent = 0;

  for (const c of input.counties) {
    const window = c.units.slice(-W);
    const logs = window.map(Math.log1p);
    const diffs = logs.slice(1).map((y, i) => y - logs[i]!);
    const trendLog = median(diffs);
    const avgDiff = mean(diffs);
    // Centre the shocks so that, measured in homes (not logs), they average
    // out: E[exp(shock)] = 1. Without this, compounding skewed shocks pushes
    // the expected number of homes up every year even with no trend.
    const cap = s.shockCapLog;
    const centred = diffs.map((x) => Math.max(-cap, Math.min(cap, x - avgDiff)));
    const meanNeutral = Math.log(mean(centred.map(Math.exp)));
    const resid = centred.map((x) => x - meanNeutral);
    const recentAnnualMean = mean(window.slice(-s.startLevelYears));
    const start = Math.log1p(recentAnnualMean);
    stateRecent += recentAnnualMean;

    const yearDraws = Array.from({ length: H }, () => new Float64Array(D));
    const total = new Float64Array(D);
    for (let d = 0; d < D; d++) {
      let level = start;
      let phiPow = 1;
      for (let t = 0; t < S; t++) {
        phiPow *= damping[d]!; // φ^(t+1), counted from the first simulated year
        level += phiPow * trendLog + resid[shockIdx[d * S + t]!]!;
        const h = t - B;
        if (h < 0) continue; // bridge year: simulated, not reported
        const units = Math.max(0, Math.expm1(level));
        yearDraws[h]![d] = units;
        stateYear[h]![d]! += units;
        total[d]! += units;
      }
    }
    counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean, trendLog, byYear: yearDraws.map(range), total: range(total) });
    if (opts.keepCountyDraws) countyTotalDraws.push(total);
    if (opts.keepCountyYearDraws) countyYearDraws.push(yearDraws);
  }

  const stateTotalDraws = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateTotalDraws[d]! += stateYear[h]![d]!;

  return {
    method: BASELINE_METHOD,
    years: Array.from({ length: H }, (_, h) => firstReportYear + h),
    bridgeYears: Array.from({ length: B }, (_, b) => lastYear + 1 + b),
    fitYears: [fitYears[0]!, fitYears[fitYears.length - 1]!],
    counties,
    state: { recentAnnualMean: stateRecent, byYear: stateYear.map(range), total: range(stateTotalDraws) },
    stateTotalDraws,
    ...(opts.keepCountyDraws ? { countyTotalDraws } : {}),
    ...(opts.keepCountyYearDraws ? { countyYearDraws } : {}),
  };
}

/**
 * Napkin check (CLAUDE.md §15): the statewide median forecast per year should
 * stay within half to one-and-a-half times the recent pace. Outside that band
 * the result is flagged for review rather than published.
 */
export function napkinCheck(result: BaselineResult, low = 0.5, high = 1.5): { ok: boolean; ratio: number } {
  const perYear = result.state.total.p50 / result.years.length;
  const ratio = result.state.recentAnnualMean > 0 ? perYear / result.state.recentAnnualMean : 1;
  return { ok: ratio >= low && ratio <= high, ratio };
}

/**
 * County-level napkin check: counties whose median pace is far from their own
 * recent pace (outside low–high ×) are listed for review. Small counties swing
 * more, so the band is wider than the statewide one.
 */
export function countyFlags(result: BaselineResult, low = 1 / 3, high = 3): { geoid: string; name: string; ratio: number }[] {
  return result.counties
    .filter((c) => c.recentAnnualMean >= 1)
    .map((c) => ({ geoid: c.geoid, name: c.name, ratio: c.total.p50 / result.years.length / c.recentAnnualMean }))
    .filter((f) => f.ratio < low || f.ratio > high);
}
