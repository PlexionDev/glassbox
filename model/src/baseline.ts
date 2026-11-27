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
 *           mean reversion (v1) = shocks are deviations from the county's
 *                         trend line, and each year a share ρ of the current
 *                         deviation carries over (AR(1)): a bad year fades
 *                         instead of lasting forever. ρ is estimated from the
 *                         state's county panel (estimatePersistence); ρ = 1
 *                         is the v0 random walk.
 *         Interest-rate and cost conditions are applied on top (conditions.ts).
 *         Counties without permits for every year of the fit window are
 *         excluded and reported (see alignCounties), never zero-filled.
 */

import { makeRng, randInt, sample, type Distribution } from "./rng.ts";
import { mean, median, range, type Range } from "./stats.ts";
import { normalCdf, normalInv } from "./normal.ts";
import { anchorToMedian, calibrateDrawsTwoLevel, e188CountySeed } from "./e188.ts";

export const BASELINE_METHOD = "baseline-v1";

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
  /** Multiplier on resampled yearly shocks (range width; default 1 = history as observed). */
  shockScale?: number;
  /**
   * Range calibration (E-036): for a county, the sorted back-test log errors of its county type, centred on their
   * median. Its five-year draws are mapped by rank so the spread matches those errors around the simulated median
   * (width only; the median is unchanged). Absent = simulated spread as is.
   */
  rangeErrors?: (geoid: string) => Float64Array | undefined;
  /** How independent counties' range positions are (0 = follow the simulated ranking, 1 = independent); E-036. */
  rangeIndependence?: number;
  /** ρ: share of a year's deviation from trend that carries into the next (default 1 = random walk). */
  persistence?: { value: number; distribution: Distribution };
  /**
   * Centre of each county's simulated futures (E-062). "mean" (default, production): shocks are centred so the
   * draws average out in homes. "median": after simulation, each county's draws are scaled by one factor so the
   * median five-year total equals the no-shock path (start level carried by the trend at φ's stated value; with
   * φ = 0, the recent level × the horizon); left as simulated when that path or the simulated median is 0. Applied
   * before range calibration, which keeps the median only approximately (Q near the centre is about 0).
   */
  centre?: "mean" | "median";
  /**
   * E-105 (D-142) recent-level anchor, applied after simulation and before range calibration; absent = production.
   * Each county's draws (every year) are multiplied by exp(λ·d + w·gap) × exp(g·s):
   *   gap = log((no-shock five-year path + 1) ÷ (simulated five-year median + 1)), the centring gap (the median sits
   *         below the recent level because shocks are centred on the mean); w = weight (0 = production, 1 ≈ the median on
   *         the recent level as E-062, with +1 offsets: m·(T+1)/(m+1));
   *   d   = log((long-run + 1) ÷ (recent + 1)) − log(state long-run ÷ state recent): the county's 15-year (fit window)
   *         annual mean against its recent (start-level) mean, relative to the same ratio for all the state's
   *         counties (share reversion; leaves the state level);
   *   λ   = k ÷ (k + permits in the start-level years), k = poolingK: partial pooling toward the long-run share,
   *         strongest where the recent level rests on few permits (k = 0: none);
   *   g   = drift(geoid), an annual log drift (default 0), s = years from the last data year to the simulated year.
   *         E-143 (D-183): with driftShape { kind: "level", maxYears: Y } the factor is exp(g) (a flat level shift) for
   *         s <= Y and 1 beyond (no adjustment past the horizon the back-test covers); absent = exp(g·s).
   * A county whose simulated median is 0 is left as simulated. One mechanism for every county; places differ only
   * through their own permit history (and, for drift, their county type).
   */
  anchor?: { weight: number; poolingK: number; drift?: (geoid: string) => number; driftShape?: { kind: "level"; maxYears: number } };
  /**
   * E-134 (D-169) economic condition, a scenario layer the user chooses (absent = production, "typical"): a log level
   * shift per county (the phase's median back-test error for its county type), applied to every draw and year after
   * the anchor and before range calibration; the condition's own width errors come in through `rangeErrors`.
   */
  levelShift?: (geoid: string) => number;
  /**
   * E-188 freeze-4 candidate (D-326; off unless set, production stays at freeze-3): pointRule "e188" with
   * rangeModel "two_level". After the anchor and any level shift, each county's draws are rescaled so their median is
   * the explicit point rule M (median(geoid); model/src/e188.ts anchorToMedian, C1), then mapped with the county's
   * residual pool and the state's shared shock per draw (calibrateDrawsTwoLevel, C2 with C1). rangeErrors is not used
   * with it. mapping "multiplicative" is the no_C1 ablation.
   */
  e188?: { pointRule: "e188"; rangeModel: "two_level"; origin: number; median: (geoid: string) => number; residualQ: (geoid: string) => ArrayLike<number>;
    stateShock: ArrayLike<number>; mapping?: "log1p" | "multiplicative" };
  /**
   * D-336 (Paul, 2026-11-07, "Adopt register"): freeze-3's medians with the E-188 range layer (C1 and C2) only. Each
   * county is calibrated exactly as freeze-3 (rangeErrors), and its five-year median M is that calibrated run's P50. A
   * second draw set starts from the same simulated draws, rescaled so their median is M (anchorToMedian), and is mapped
   * with the county's residual pool and the state's shared shock per draw on log(x + 1) (calibrateDrawsTwoLevel; seeds as
   * E-188). Published county ranges: P50 from the freeze-3 draws (byte for byte), P10 and P90 from the D-336 draws.
   * D-341 (Paul, 2026-11-07, "Yes counties only"): state ranges stay freeze-3's (the freeze-3 draws' per-draw sums),
   * byte for byte, so county ranges no longer add to the state range. The draws that scenarios scale stay freeze-3's
   * (stateTotalDraws, countyYearDraws); the D-336 draws are returned in `d336`.
   */
  d336?: { origin: number; residualQ: (geoid: string) => ArrayLike<number>; stateShock: ArrayLike<number> };
  /**
   * E-200 (D-441, model version 6): range scales from the back-test windows that ran into a bust, by level, window and
   * the state's regime at the origin (validation/e200/range_scales.json; pipeline/e200_ranges.py calibrate). After
   * freeze-5's calibration, each county's five-year draws, and separately the state's, are moved away from their median
   * on log(x + 1) by the side's scale (widenDraws); every year of a draw takes its five-year factor. Published P50s stay
   * the freeze-5 draws' (d336Range); the draws that scenarios scale stay freeze-5's; the widened draws are in `e200`.
   */
  e200?: { state: RangeScale; county: (geoid: string) => RangeScale };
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
  /** D-336: the range draws (same shapes as above; county arrays only with the matching keep option) and the freeze-3
   *  ranges they replace, kept for the labelled comparison. Present only when settings.d336 is set. */
  d336?: RangeDraws;
  /** E-200: the widened range draws (state and counties widened separately) and the freeze-5 ranges they replace. The
   *  published state and county ranges take their ends from these; present only when settings.e200 is set. */
  e200?: RangeDraws;
}

/** A range layer's draws beside the scenario draws (D-336, E-200). `freeze3` holds the ranges they replace. */
export interface RangeDraws {
  stateTotalDraws: Float64Array;
  stateYearDraws: Float64Array[];
  countyTotalDraws?: Float64Array[];
  countyYearDraws?: Float64Array[][];
  freeze3: { state: { byYear: Range[]; total: Range }; counties: { geoid: string; byYear: Range[]; total: Range }[] };
}

/** E-200: the scale below the median (lo) and above it (hi); 1 leaves that side as it is. */
export interface RangeScale { lo: number; hi: number }

/** D-336 published range: the median from the freeze-3 range, the ends from the D-336 range. */
export const d336Range = (f3: Range, alt: Range): Range => ({ p10: alt.p10, p50: f3.p50, p90: alt.p90 });

/**
 * E-200 (D-441): widened copies of a set of five-year draws and its year draws. With m the draws' median, a draw x below
 * m becomes (m + 1) exp(lo log((x + 1) / (m + 1))) - 1, above m the same with hi (floored at 0); each year of a draw is
 * multiplied by the draw's five-year factor, so the years still add to the five-year draw. The order of the draws is
 * kept, so each quantile moves exactly as the registered rule moves a range end.
 */
export function widenDraws(total: ArrayLike<number>, years: ArrayLike<number>[], sc: RangeScale): { total: Float64Array; years: Float64Array[] } {
  if (!(sc.lo >= 1 && sc.hi >= 1)) throw new Error("E-200: range scales are at least 1 (ranges are only widened)");
  const m = range(total).p50;
  const t = Float64Array.from(total);
  const y = years.map((x) => Float64Array.from(x));
  for (let d = 0; d < t.length; d++) {
    const x = t[d]!;
    const k = x < m ? sc.lo : x > m ? sc.hi : 1;
    if (k === 1) continue;
    const w = Math.max(0, (m + 1) * Math.exp(k * Math.log((x + 1) / (m + 1))) - 1);
    if (x > 0) { const f = w / x; for (const yd of y) yd[d]! *= f; } else for (const yd of y) yd[d] = w / y.length;
    t[d] = w;
  }
  return { total: t, years: y };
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

/**
 * A county's log history: the trend used for projection (median yearly
 * change, robust to one-off surges, as in v0) and deviations from a
 * least-squares trend line (used for persistence and shocks).
 */
export function detrend(logs: number[]): { trendLog: number; dev: number[] } {
  const diffs = logs.slice(1).map((y, i) => y - logs[i]!);
  return { trendLog: median(diffs), dev: olsDetrend(logs) };
}

function olsDetrend(y: ArrayLike<number>): number[] {
  const n = y.length;
  const tm = (n - 1) / 2;
  let ym = 0;
  for (let t = 0; t < n; t++) ym += y[t]!;
  ym /= n;
  let sxy = 0, sxx = 0;
  for (let t = 0; t < n; t++) { sxy += (t - tm) * (y[t]! - ym); sxx += (t - tm) ** 2; }
  const b = sxy / sxx;
  return Array.from({ length: n }, (_, t) => y[t]! - ym - b * (t - tm));
}

function pooledLag1(series: ArrayLike<number>[]): number {
  let num = 0, den = 0;
  for (const x of series) for (let t = 1; t < x.length; t++) { num += x[t]! * x[t - 1]!; den += x[t - 1]! ** 2; }
  return den > 0 ? num / den : 0;
}

const biasCurveCache = new Map<number, Float64Array>();

/**
 * Expected pooled raw estimate for true ρ = 0, 0.02, …, 1 on detrended
 * series of length T, by seeded simulation (400 series per ρ). Short,
 * detrended histories make the raw estimate fall well below the truth
 * (e.g. ρ = 0.6 reads as ~0.31 at T = 15), and no textbook formula fits
 * that well, so the curve is simulated and inverted.
 */
function biasCurve(T: number): Float64Array {
  const hit = biasCurveCache.get(T);
  if (hit) return hit;
  const grid = new Float64Array(51);
  for (let g = 0; g <= 50; g++) {
    const rho = g / 50;
    const rng = makeRng(0xb1a5 + g);
    const normal = () => Math.sqrt(-2 * Math.log(1 - rng())) * Math.cos(2 * Math.PI * rng());
    const series = Array.from({ length: 400 }, () => {
      // Start from the stationary distribution (or a long burn-in when ρ = 1).
      let x = rho < 1 ? normal() / Math.sqrt(1 - rho * rho) : 0;
      return olsDetrend(Array.from({ length: T }, () => (x = rho * x + normal())));
    });
    grid[g] = pooledLag1(series);
  }
  biasCurveCache.set(T, grid);
  return grid;
}

/**
 * Persistence ρ of deviations from trend, pooled across a state's counties.
 * Raw estimate ρ̂ = Σ x_t·x_(t−1) / Σ x_(t−1)² on least-squares-detrended
 * log permits, then bias-corrected by inverting the simulated curve of
 * expected ρ̂ against true ρ (indirect inference; Gouriéroux, Monfort &
 * Renault 1993). Result in [0, 1].
 */
export function estimatePersistence(input: BaselineInput, fitWindowYears: number): { rho: number; raw: number; counties: number } {
  const series: number[][] = [];
  for (const c of input.counties) {
    const logs = c.units.slice(-fitWindowYears).map(Math.log1p);
    if (logs.every((v) => v === logs[0])) continue; // no variation (e.g. no permits)
    series.push(olsDetrend(logs));
  }
  const raw = pooledLag1(series);
  const curve = biasCurve(fitWindowYears);
  let rho: number;
  if (raw <= curve[0]!) rho = 0;
  else if (raw >= curve[50]!) rho = 1;
  else {
    let g = 0;
    while (curve[g + 1]! < raw) g++;
    rho = (g + (raw - curve[g]!) / (curve[g + 1]! - curve[g]!)) / 50;
  }
  return { rho, raw, counties: series.length };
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
  const rho = new Float64Array(D);
  const shockIdx = new Uint16Array(D * S);
  for (let d = 0; d < D; d++) {
    damping[d] = sample(s.trendDamping.distribution, s.trendDamping.value, rng);
    for (let t = 0; t < S; t++) shockIdx[d * S + t] = randInt(rng, nShocks);
  }
  // ρ gets its own stream so adding it leaves the other draws unchanged.
  const rhoRng = makeRng((s.seed ^ 0x5eed) >>> 0);
  for (let d = 0; d < D; d++) {
    rho[d] = s.persistence ? Math.min(1, Math.max(0, sample(s.persistence.distribution, s.persistence.value, rhoRng))) : 1;
  }

  const stateYear = Array.from({ length: H }, () => new Float64Array(D));
  const altStateYear = s.d336 ? Array.from({ length: H }, () => new Float64Array(D)) : undefined; // D-336 range draws
  const altCountyTotal: Float64Array[] = [], altCountyYear: Float64Array[][] = [];
  const f3Counties: { geoid: string; byYear: Range[]; total: Range }[] = [];
  if (s.d336 && s.e188) throw new Error("d336 and e188 are alternatives (D-336 keeps freeze-3's medians)");
  if (s.e200 && (s.d336 || s.e188)) throw new Error("e200 is an alternative to d336 and e188 (E-200 keeps freeze-5's medians)");
  if (s.d336 && s.d336.stateShock.length !== D) throw new Error("d336: one state shock per draw");
  const countyTotalDraws: Float64Array[] = [];
  const countyYearDraws: Float64Array[][] = [];
  const counties: CountyBaseline[] = [];
  let stateRecent = 0;
  // E-105 share reversion: state sums of recent and long-run (fit-window) annual means over the state's counties.
  let anchorRecent = 0, anchorLong = 0;
  if (s.anchor) {
    if (s.centre === "median") throw new Error("anchor and centre median are alternatives (E-105 nests E-062 at weight 1)");
    if (!(s.anchor.weight >= 0 && s.anchor.weight <= 1) || !(s.anchor.poolingK >= 0)) throw new Error("anchor: weight in 0–1, poolingK ≥ 0");
    for (const c of input.counties) { const w = c.units.slice(-W); anchorRecent += mean(w.slice(-s.startLevelYears)); anchorLong += mean(w); }
  }

  for (const c of input.counties) {
    const window = c.units.slice(-W);
    const logs = window.map(Math.log1p);
    const { trendLog, dev } = detrend(logs);
    const cap = s.shockCapLog;
    const recentAnnualMean = mean(window.slice(-s.startLevelYears));
    const start = Math.log1p(recentAnnualMean);
    stateRecent += recentAnnualMean;

    const yearDraws = Array.from({ length: H }, () => new Float64Array(D));
    const total = new Float64Array(D);
    const innov = new Float64Array(nShocks);
    const logMeanExp = new Float64Array(S);
    let lastRho = NaN;
    for (let d = 0; d < D; d++) {
      const r = rho[d]!;
      if (r !== lastRho) {
        // Innovations e_t = x_t − ρ·x_(t−1) of the detrended history, centred
        // and capped. Then make the simulated path average out in homes, not
        // just in logs: a shock j years old enters as ρ^j·e, so subtract
        // log E[exp(ρ^j·e)] for each one (shocks are drawn independently).
        for (let i = 0; i < nShocks; i++) innov[i] = dev[i + 1]! - r * dev[i]!;
        const m = mean(innov);
        const scale = s.shockScale ?? 1;
        for (let i = 0; i < nShocks; i++) innov[i] = Math.max(-cap, Math.min(cap, (innov[i]! - m) * scale));
        let rk = 1;
        for (let k = 0; k < S; k++) {
          let acc = 0;
          for (let i = 0; i < nShocks; i++) acc += Math.exp(rk * innov[i]!);
          logMeanExp[k] = Math.log(acc / nShocks);
          rk *= r;
        }
        lastRho = r;
      }
      let trendPath = start;
      let phiPow = 1;
      let x = 0;
      let correction = 0;
      for (let t = 0; t < S; t++) {
        phiPow *= damping[d]!; // φ^(t+1), counted from the first simulated year
        trendPath += phiPow * trendLog;
        x = r * x + innov[shockIdx[d * S + t]!]!;
        correction += logMeanExp[t]!; // shocks now aged 0..t
        const level = trendPath + x - correction;
        const h = t - B;
        if (h < 0) continue; // bridge year: simulated, not reported
        const units = Math.max(0, Math.expm1(level));
        yearDraws[h]![d] = units;
        total[d]! += units;
      }
    }
    if (s.centre === "median") {
      // No-shock path over the reported years at φ's stated value (E-062).
      let path = start, phiPow = 1, target = 0;
      for (let t = 0; t < S; t++) {
        phiPow *= s.trendDamping.value;
        path += phiPow * trendLog;
        if (t >= B) target += Math.max(0, Math.expm1(path));
      }
      const m = Float64Array.from(total).sort()[Math.floor(D / 2)]!;
      // A county with no recent permits (target 0) or a zero simulated median is left as simulated (no collapse).
      if (m > 0 && target > 0) {
        const f = target / m;
        for (let d = 0; d < D; d++) total[d]! *= f;
        for (const yd of yearDraws) for (let d = 0; d < D; d++) yd[d]! *= f;
      }
    }
    if (s.anchor) {
      let path = start, phiPow = 1, target = 0;
      for (let t = 0; t < S; t++) {
        phiPow *= s.trendDamping.value;
        path += phiPow * trendLog;
        if (t >= B) target += Math.max(0, Math.expm1(path));
      }
      const m = Float64Array.from(total).sort()[Math.floor(D / 2)]!;
      if (m > 0) {
        const longRun = mean(window);
        const k = s.anchor.poolingK;
        const lambda = k > 0 ? k / (k + s.startLevelYears * recentAnnualMean) : 0;
        const d = anchorRecent > 0 && anchorLong > 0 ? Math.log((longRun + 1) / (recentAnnualMean + 1)) - Math.log(anchorLong / anchorRecent) : 0;
        const base = Math.exp(lambda * d + s.anchor.weight * Math.log((target + 1) / (m + 1)));
        const g = s.anchor.drift?.(c.geoid) ?? 0;
        total.fill(0);
        for (let h = 0; h < H; h++) {
          const sY = B + 1 + h, sh = s.anchor.driftShape;
          const f = base * (sh ? (sY <= sh.maxYears ? Math.exp(g) : 1) : Math.exp(g * sY));
          const yd = yearDraws[h]!;
          for (let dd = 0; dd < D; dd++) { yd[dd]! *= f; total[dd]! += yd[dd]!; }
        }
      }
    }
    if (s.levelShift) {
      const f = Math.exp(s.levelShift(c.geoid));
      if (!Number.isFinite(f)) throw new Error(`levelShift: not finite for ${c.geoid}`);
      for (let d = 0; d < D; d++) total[d]! *= f;
      for (const yd of yearDraws) for (let d = 0; d < D; d++) yd[d]! *= f;
    }
    if (s.e188) {
      if (s.e188.pointRule !== "e188" || s.e188.rangeModel !== "two_level") throw new Error("e188: pointRule e188 with rangeModel two_level");
      const M = s.e188.median(c.geoid);
      if (!(M >= 0 && Number.isFinite(M))) throw new Error(`e188: median not finite and >= 0 for ${c.geoid}`);
      anchorToMedian(total, yearDraws, M);
      calibrateDrawsTwoLevel(total, yearDraws, M, s.e188.residualQ(c.geoid), s.e188.stateShock, e188CountySeed(s.seed, c.geoid, s.e188.origin), s.e188.mapping ?? "log1p");
    } else {
      // D-336: the simulated draws before freeze-3's calibration, for the D-336 range draws
      const altTotal = s.d336 ? Float64Array.from(total) : undefined;
      const altYears = s.d336 ? yearDraws.map((yd) => Float64Array.from(yd)) : undefined;
      const errs = s.rangeErrors?.(c.geoid);
      if (errs && errs.length > 1) calibrateDraws(total, yearDraws, errs, s.rangeIndependence ?? 0, (s.seed ^ hashGeoid(c.geoid)) >>> 0);
      if (s.d336) {
        const M = range(total).p50; // freeze-3's published five-year median for the county
        anchorToMedian(altTotal!, altYears!, M);
        calibrateDrawsTwoLevel(altTotal!, altYears!, M, s.d336.residualQ(c.geoid), s.d336.stateShock, e188CountySeed(s.seed, c.geoid, s.d336.origin), "log1p");
        for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) altStateYear![h]![d]! += altYears![h]![d]!;
        if (opts.keepCountyDraws) altCountyTotal.push(altTotal!);
        if (opts.keepCountyYearDraws) altCountyYear.push(altYears!);
        const f3 = { geoid: c.geoid, byYear: yearDraws.map(range), total: range(total) };
        f3Counties.push(f3);
        for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateYear[h]![d]! += yearDraws[h]![d]!;
        counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean, trendLog, byYear: altYears!.map((yd, h) => d336Range(f3.byYear[h]!, range(yd))),
          total: d336Range(f3.total, range(altTotal!)) });
        if (opts.keepCountyDraws) countyTotalDraws.push(total);
        if (opts.keepCountyYearDraws) countyYearDraws.push(yearDraws);
        continue;
      }
      if (s.e200) {
        // E-200: the county's widened range draws beside its freeze-5 draws (which scenarios keep scaling)
        const w = widenDraws(total, yearDraws, s.e200.county(c.geoid));
        if (opts.keepCountyDraws) altCountyTotal.push(w.total);
        if (opts.keepCountyYearDraws) altCountyYear.push(w.years);
        const f3 = { geoid: c.geoid, byYear: yearDraws.map(range), total: range(total) };
        f3Counties.push(f3);
        for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateYear[h]![d]! += yearDraws[h]![d]!;
        counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean, trendLog, byYear: w.years.map((yd, h) => d336Range(f3.byYear[h]!, range(yd))),
          total: d336Range(f3.total, range(w.total)) });
        if (opts.keepCountyDraws) countyTotalDraws.push(total);
        if (opts.keepCountyYearDraws) countyYearDraws.push(yearDraws);
        continue;
      }
    }
    for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateYear[h]![d]! += yearDraws[h]![d]!;
    counties.push({ geoid: c.geoid, name: c.name, recentAnnualMean, trendLog, byYear: yearDraws.map(range), total: range(total) });
    if (opts.keepCountyDraws) countyTotalDraws.push(total);
    if (opts.keepCountyYearDraws) countyYearDraws.push(yearDraws);
  }

  const stateTotalDraws = new Float64Array(D);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) stateTotalDraws[d]! += stateYear[h]![d]!;
  const f3State = { byYear: stateYear.map(range), total: range(stateTotalDraws) };
  let d336: BaselineResult["d336"];
  let e200: BaselineResult["e200"];
  let state: { byYear: Range[]; total: Range } = f3State;
  if (s.e200) {
    // E-200: the state's own widened draws (from its freeze-5 sums); county ranges no longer add to the state range
    const w = widenDraws(stateTotalDraws, stateYear, s.e200.state);
    state = { byYear: w.years.map((yd, h) => d336Range(f3State.byYear[h]!, range(yd))), total: d336Range(f3State.total, range(w.total)) };
    e200 = { stateTotalDraws: w.total, stateYearDraws: w.years, ...(opts.keepCountyDraws ? { countyTotalDraws: altCountyTotal } : {}),
      ...(opts.keepCountyYearDraws ? { countyYearDraws: altCountyYear } : {}), freeze3: { state: f3State, counties: f3Counties } };
  }
  if (altStateYear) {
    const altStateTotal = new Float64Array(D);
    for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) altStateTotal[d]! += altStateYear[h]![d]!;
    // D-341 (Paul, 2026-11-07, "Yes counties only"): state ranges stay freeze-3's (the freeze-3 draws' per-draw sums)
    d336 = { stateTotalDraws: altStateTotal, stateYearDraws: altStateYear, ...(opts.keepCountyDraws ? { countyTotalDraws: altCountyTotal } : {}),
      ...(opts.keepCountyYearDraws ? { countyYearDraws: altCountyYear } : {}), freeze3: { state: f3State, counties: f3Counties } };
  }

  return {
    method: BASELINE_METHOD,
    years: Array.from({ length: H }, (_, h) => firstReportYear + h),
    bridgeYears: Array.from({ length: B }, (_, b) => lastYear + 1 + b),
    fitYears: [fitYears[0]!, fitYears[fitYears.length - 1]!],
    counties,
    state: { recentAnnualMean: stateRecent, ...state },
    stateTotalDraws,
    ...(opts.keepCountyDraws ? { countyTotalDraws } : {}),
    ...(opts.keepCountyYearDraws ? { countyYearDraws } : {}),
    ...(d336 ? { d336 } : {}),
    ...(e200 ? { e200 } : {}),
  };
}

/** FNV-1a of a GEOID, to seed each county's independent stream. */
export function hashGeoid(g: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < g.length; i++) h = Math.imul(h ^ g.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

/**
 * Map a county's five-year draws onto a target spread by rank (E-036): draw d at rank u gets
 * median × exp(Q(u)), Q the empirical quantile of `errs` (sorted, centred); every year of that draw is scaled
 * by the same factor, so the draws stay paired with the scenarios and their year profile is kept.
 * E-188 C1 (D-326; off by default, freeze-3 unchanged): opts.mapping "log1p" maps on the scale the errors are measured
 * on, max(0, (median + 1) exp(Q(u)) - 1), and opts.median passes the county's explicit median M instead of
 * re-reading it from the draws.
 */
export function calibrateDraws(total: Float64Array, yearDraws: Float64Array[], errs: Float64Array, independence = 0, seed = 1,
  opts: { mapping?: "multiplicative" | "log1p"; median?: number } = {}): void {
  const D = total.length;
  const order = Array.from({ length: D }, (_, i) => i).sort((a, b) => total[a]! - total[b]!);
  const med = opts.median ?? Float64Array.from(total).sort()[Math.floor(D / 2)]!;
  const log1pMap = opts.mapping === "log1p";
  const n = errs.length;
  // Gaussian copula: the simulated rank, mixed with an independent normal so counties' widening is only partly
  // shared (w = independence); w = 0 keeps the simulated ranking.
  const rng = makeRng(seed);
  const w = Math.min(1, Math.max(0, independence));
  for (let k = 0; k < D; k++) {
    const d = order[k]!;
    let u = (k + 0.5) / D;
    if (w > 0) {
      const g = Math.sqrt(-2 * Math.log(1 - rng())) * Math.cos(2 * Math.PI * rng());
      u = normalCdf(Math.sqrt(1 - w) * normalInv(u) + Math.sqrt(w) * g);
    }
    const pos = u * (n - 1);
    const lo = Math.floor(pos), hi = Math.min(n - 1, lo + 1);
    const q = errs[lo]! + (errs[hi]! - errs[lo]!) * (pos - lo);
    const target = log1pMap ? Math.max(0, (med + 1) * Math.exp(q) - 1) : med * Math.exp(q);
    if (total[d]! > 0) {
      const f = target / total[d]!;
      for (const yd of yearDraws) yd[d]! *= f;
    } else {
      for (const yd of yearDraws) yd[d] = target / yearDraws.length;
    }
    total[d] = target;
  }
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
