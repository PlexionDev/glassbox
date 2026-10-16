/**
 * Economic conditions — interest rates and construction costs (baseline v1).
 *
 * What:   Multipliers on baseline production for each reported year and draw,
 *         from two explicit conditions: the 10-year Treasury path and how
 *         fast construction costs grow relative to home values.
 * Why:    CLAUDE.md §4.2 conditions the baseline on rates and costs. These are
 *         stated assumptions ("economic conditions" in the app), not extra
 *         random noise: the historical permit shocks the baseline resamples
 *         already contain past rate and cost swings, so adding random rate
 *         shocks on top would count them twice.
 * Method: Production scales with the share of projects that pencil (the same
 *         logic as the fee and parking scenarios). Relative to the rates and
 *         costs of the years that set the baseline's starting level:
 *           effective r_t = r_start + pass-through × (r_t − r_start)
 *           yield ratio_t = (r_start + premium) / (effective r_t + premium)
 *                           × (1 + cost-to-value drift)^(−years since start)
 *           multiplier_t  = P(shifted by yield ratio_t) / P_now.
 *         Higher rates or faster cost growth never raise production (tested).
 */

import { pencilAfterCostRatio } from "./benchmarks.ts";
import type { BaselineResult } from "./baseline.ts";
import { range } from "./stats.ts";

export interface Conditions {
  /** Average 10-year Treasury (decimal) over the years that set the starting level. */
  treasuryStart: number;
  /** Assumed 10-year Treasury (decimal) in each reported year. */
  treasuryPath: number[];
  /** Construction-cost growth minus home-value growth per year (decimal; 0.01 = costs outpace values by 1%/yr). */
  costToValueDrift: number;
  /** Years between the starting level's midpoint and the first reported year. */
  yearsToFirstReport: number;
}

export function conditionMultipliers(
  c: Conditions,
  draws: { shareNow: Float64Array; sigma: Float64Array; premium: Float64Array; passThrough: Float64Array },
): Float64Array[] {
  const D = draws.shareNow.length;
  return c.treasuryPath.map((rt, h) => {
    const m = new Float64Array(D);
    const yearsOut = c.yearsToFirstReport + h;
    for (let d = 0; d < D; d++) {
      const prem = draws.premium[d]!;
      const rEff = c.treasuryStart + draws.passThrough[d]! * (rt - c.treasuryStart);
      const ratio = ((c.treasuryStart + prem) / (rEff + prem)) * (1 + c.costToValueDrift) ** -yearsOut;
      const p = draws.shareNow[d]!;
      m[d] = pencilAfterCostRatio(p, ratio, draws.sigma[d]!) / p;
    }
    return m;
  });
}

/** Baseline with each county-year draw multiplied by the conditions; ranges recomputed. */
export function applyConditions(b: BaselineResult, mult: Float64Array[]): BaselineResult {
  if (!b.countyYearDraws) throw new Error("applyConditions needs a baseline run with keepCountyYearDraws");
  const H = b.years.length;
  const D = b.stateTotalDraws.length;
  const stateYear = Array.from({ length: H }, () => new Float64Array(D));
  const countyYearDraws = b.countyYearDraws.map((cy) =>
    cy.map((yd, h) => {
      const out = new Float64Array(D);
      for (let d = 0; d < D; d++) {
        out[d] = yd[d]! * mult[h]![d]!;
        stateYear[h]![d]! += out[d]!;
      }
      return out;
    }),
  );
  const stateTotalDraws = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  const counties = b.counties.map((c, i) => {
    const total = new Float64Array(D);
    for (const yd of countyYearDraws[i]!) for (let d = 0; d < D; d++) total[d]! += yd[d]!;
    return { ...c, byYear: countyYearDraws[i]!.map(range), total: range(total) };
  });
  return {
    ...b,
    counties,
    state: { ...b.state, byYear: stateYear.map(range), total: range(stateTotalDraws) },
    stateTotalDraws,
    countyYearDraws,
    countyTotalDraws: undefined,
  };
}

/**
 * Credit and demand channel for stress tests and what-ifs (E-044, E-046; Paul's override): baseline permits respond
 * to a job-growth shock (cumulative, every simulated year) and to a lending-tightening shock (net % of banks
 * tightening on construction lending, acting with a one-year lag, cumulative). Estimated 2006–2019 (job growth
 * +1.65, tightening −0.27 per 100 points); it did worse than no channel on 2020–2024, when the pandemic broke the
 * relation, so it is used only for changes a stress or what-if enters. With no shock every multiplier is exactly 1.
 * `bridgeYears` simulated years precede the H reported years; `tighteningByYear[s]` is the shock in simulated year s.
 */
export function channelMultipliers(H: number, bridgeYears: number, jobsShock: number, tighteningByYear: number[],
  betaJobs: Float64Array, betaCredit: Float64Array): Float64Array[] {
  const D = betaJobs.length;
  const out = Array.from({ length: H }, () => new Float64Array(D).fill(1));
  if (jobsShock === 0 && tighteningByYear.every((x) => x === 0)) return out;
  for (let h = 0; h < H; h++) {
    const s = bridgeYears + h; // simulated year of this reported year
    const jobYears = s + 1;
    let tight = 0;
    for (let k = 0; k < s; k++) tight += (tighteningByYear[k] ?? 0) / 100; // lagged one year
    for (let d = 0; d < D; d++) out[h]![d] = Math.exp(betaJobs[d]! * jobsShock * jobYears + betaCredit[d]! * tight);
  }
  return out;
}

