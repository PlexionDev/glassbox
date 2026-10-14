/**
 * Baseline forecast v0 — homes likely to be permitted under current law.
 *
 * What:   For every county, five years of permitted housing units as a range
 *         (P10/P50/P90), summed to the state draw by draw.
 * Why:    Every scenario is reported "relative to current law"; this is that
 *         reference (CLAUDE.md §4.2).
 * Inputs: annual permits per county (Census BPS) on a common run of years;
 *         settings from assumptions/baseline.yaml.
 * Output: per-county and statewide ranges per year and for the five-year total,
 *         plus the statewide draws (for odds of reaching a goal).
 * Method: Work in log(units + 1), which keeps counts positive and treats a
 *         change from 100 to 120 like one from 1,000 to 1,200.
 *           start level = log of the average of the last few years
 *           trend       = median yearly change over the fit window × damping,
 *                         damping drawn per simulation (0 = flat, 1 = full trend)
 *           shocks      = each simulated year re-uses the deviation one real
 *                         historical year had from its county's average change;
 *                         the SAME historical year is used for every county in
 *                         a draw, so statewide booms and busts move together
 *                         (a residual bootstrap; Efron & Tibshirani 1993).
 *                         Shocks are centred so they average out in homes, not
 *                         just in logs: the expected path equals the trend path.
 *         v0 does not yet condition on interest rates or construction costs
 *         (added in v1); a one-off surge in the fit window (e.g. Philadelphia
 *         2021) is resampled like any other shock and widens that county's range.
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
  fitWindowYears: number;
  startLevelYears: number;
  trendDamping: { value: number; distribution: Distribution };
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
  years: number[];
  fitYears: [number, number];
  counties: CountyBaseline[];
  state: { recentAnnualMean: number; byYear: Range[]; total: Range };
  /** Statewide five-year total in every draw (paired across scenarios by seed). */
  stateTotalDraws: Float64Array;
  /** Per-county five-year totals by draw; only when `keepCountyDraws` is set (tests, audits). */
  countyTotalDraws?: Float64Array[];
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
  for (const c of counties) {
    if (c.units.length !== years.length) throw new Error(`${c.geoid}: ${c.units.length} values for ${years.length} years`);
    if (c.units.some((u) => !(u >= 0 && Number.isFinite(u)))) throw new Error(`${c.geoid}: units must be finite and ≥ 0`);
  }
}

export function runBaseline(
  input: BaselineInput,
  s: BaselineSettings,
  opts: { keepCountyDraws?: boolean } = {},
): BaselineResult {
  validateInput(input, s);
  const H = s.horizonYears;
  const D = s.draws;
  const W = s.fitWindowYears;
  const fitYears = input.years.slice(-W);
  const nShocks = W - 1; // one shock per year-over-year change in the window

  // Draw everything random up front, once, so every county (and later every
  // scenario) sees the same futures: paired draws.
  const rng = makeRng(s.seed);
  const damping = new Float64Array(D);
  const shockIdx = new Uint16Array(D * H);
  for (let d = 0; d < D; d++) {
    damping[d] = sample(s.trendDamping.distribution, s.trendDamping.value, rng);
    for (let h = 0; h < H; h++) shockIdx[d * H + h] = randInt(rng, nShocks);
  }

  const stateYear = Array.from({ length: H }, () => new Float64Array(D));
  const countyTotalDraws: Float64Array[] = [];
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
    const centred = diffs.map((x) => x - avgDiff);
    const meanNeutral = Math.log(mean(centred.map(Math.exp)));
    const resid = centred.map((x) => x - meanNeutral);
    const recentAnnualMean = mean(window.slice(-s.startLevelYears));
    const start = Math.log1p(recentAnnualMean);
    stateRecent += recentAnnualMean;

    const yearDraws = Array.from({ length: H }, () => new Float64Array(D));
    const total = new Float64Array(D);
    for (let d = 0; d < D; d++) {
      let level = start;
      for (let h = 0; h < H; h++) {
        level += damping[d]! * trendLog + resid[shockIdx[d * H + h]!]!;
        const units = Math.max(0, Math.expm1(level));
        yearDraws[h]![d] = units;
        stateYear[h]![d]! += units;
        total[d]! += units;
      }
    }
    counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean, trendLog, byYear: yearDraws.map(range), total: range(total) });
    if (opts.keepCountyDraws) countyTotalDraws.push(total);
  }

  const stateTotalDraws = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  const lastYear = input.years[input.years.length - 1]!;

  return {
    method: BASELINE_METHOD,
    years: Array.from({ length: H }, (_, h) => lastYear + 1 + h),
    fitYears: [fitYears[0]!, fitYears[fitYears.length - 1]!],
    counties,
    state: { recentAnnualMean: stateRecent, byYear: stateYear.map(range), total: range(stateTotalDraws) },
    stateTotalDraws,
    ...(opts.keepCountyDraws ? { countyTotalDraws } : {}),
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
