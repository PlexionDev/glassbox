/**
 * Law ledger lines inside the current-law path (model version 6; D-439, E-198 as amended before any run).
 *
 * What:   The enacted state laws a ledger (bills/ledger/<abbr>.json) applies are added to the baseline through the
 *         same lever code a scenario uses, counted from each law's effective date, keeping only the part of the law's
 *         own path that the path's start level does not already show:
 *           L[k]   the lever's increment in reported year k (k = 0..H-1), county by county and draw by draw, as the
 *                  scenario flag gives it (it ramps from the first reported year, as if the law took effect then);
 *           I(y)   the law's own increment in calendar year y = inForce(y) × L[min(H − 1, y − effective year)],
 *                  0 before the effective year, inForce the share of y the law is in force;
 *           S      the mean of I(y) over the start years (the last start_level_years permit years), what the
 *                  start level the path carries forward already shows;
 *           added  in reported year y, max(0, I(y) − S), element by element.
 *         A law fully ramped before the start years adds nothing; one still ramping adds only the rest of its ramp;
 *         one taking effect after them adds its own path. The ledger's laws are added to the trend (summed), and the
 *         baseline's ranges are recomputed from the summed draws; a range layer (the D-336 county ends, or the E-200
 *         widened ends of model version 6) gets the same lines added to its draws, so its ends move with the path.
 *         A scenario on a lever an applied law already moved reports max(0, its increment − the law's increment)
 *         (the larger setting binds), so a bill's effect is the future with it minus the future without it, with the
 *         same ledger laws in both. Pending bills never reach this module (bills/law_ledger.py refuses them, and
 *         assertLedgerLaws refuses any law not marked enacted and applied).
 * Why:    Checklist N1: the current-law path should carry enacted law, and bill effects must not double count it.
 * Inputs: the ledger's applied laws; each lever's county-year increment draws; the trend baseline.
 * Output: the law lines (each added path), the baseline with them, and the ledger stamp both runs of a comparison share.
 * Invariants (tested, tests/model/law-ledger.test.ts): no applied law gives the trend back unchanged (same object
 *         values); the path equals the trend plus the lines element by element; nothing before the effective year;
 *         a law fully ramped before the start years with a flat path adds nothing; one still ramping adds L[H−1] − S;
 *         one after the start years adds I(y) unchanged; every line ≥ 0; runs with different stamps are refused.
 */

import { d336Range, type BaselineResult } from "./baseline.ts";
import { range } from "./stats.ts";

/** Levers a ledger law may run through, by the CLI flag that runs each (bills/law_ledger.py LEVER_FLAGS). */
export const LAW_LEVERS = { "lot-size-cap": "lot_size_cap", "approval-clock": "approval_clock", "single-stair": "single_stair", "commercial-by-right": "commercial_by_right" } as const;
export type LawFlag = keyof typeof LAW_LEVERS;
/** The run block each lever's scenario writes (for the same-lever rule). */
export const LAW_LEVER_BLOCK: Record<LawFlag, string> = { "lot-size-cap": "lot_size_cap_scenario", "approval-clock": "approval_clock_scenario",
  "single-stair": "single_stair_scenario", "commercial-by-right": "commercial_by_right_scenario" };

export interface LedgerLaw {
  id: string;
  law: string;
  citation: string;
  status: string;
  treatment: string;
  /** "YYYY-MM-DD", or "YYYY" when the day was not retrieved (counted as in force for half of that year). */
  effective_date: string;
  lever_flag: { flag: LawFlag; value: string };
}

/** Refuses anything but enacted, applied laws with a known lever and date (a pending bill never enters the path). */
export function assertLedgerLaws(laws: LedgerLaw[]): void {
  const seen = new Set<string>();
  for (const l of laws) {
    if (l.status !== "enacted") throw new Error(`${l.id}: status ${l.status}; only enacted laws enter the current-law path (a pending bill never does)`);
    if (l.treatment !== "applied") throw new Error(`${l.id}: treatment ${l.treatment}; only applied ledger laws are run`);
    if (!(l.lever_flag?.flag in LAW_LEVERS)) throw new Error(`${l.id}: lever flag ${l.lever_flag?.flag} is not a ledger lever (${Object.keys(LAW_LEVERS).join(", ")})`);
    if (!/^\d{4}(-\d{2}-\d{2})?$/.test(l.effective_date)) throw new Error(`${l.id}: effective date ${l.effective_date} (YYYY-MM-DD or YYYY)`);
    if (seen.has(l.lever_flag.flag)) throw new Error(`${l.id}: two applied laws on ${l.lever_flag.flag}; one variant must carry both`);
    seen.add(l.lever_flag.flag);
  }
}

/** Share of calendar year y the law is in force: 0 before, 1 after, the remaining days of the effective year in it
 *  (a year-only date counts half of its year). */
export function inForceShare(effective: string, y: number): number {
  const ey = Number(effective.slice(0, 4));
  if (y < ey) return 0;
  if (y > ey) return 1;
  if (effective.length === 4) return 0.5;
  const start = Date.UTC(ey, 0, 1), end = Date.UTC(ey + 1, 0, 1);
  const e = Date.UTC(ey, Number(effective.slice(5, 7)) - 1, Number(effective.slice(8, 10)));
  return (end - e) / (end - start);
}

/**
 * The part of a law's own path the start level does not show (module header), [county][reported year][draw].
 * leverCY: the lever's increments for the reported years (index k = years after the first reported year).
 */
export function remainingLine(leverCY: Float64Array[][], years: number[], startYears: number[], effective: string): Float64Array[][] {
  const H = years.length, ey = Number(effective.slice(0, 4));
  const own = (cy: Float64Array[], y: number, d: number) => { const s = inForceShare(effective, y); return s > 0 ? s * cy[Math.min(H - 1, y - ey)]![d]! : 0; };
  return leverCY.map((cy) => {
    const D = cy[0]?.length ?? 0;
    const shown = Float64Array.from({ length: D }, (_, d) => startYears.reduce((t, y) => t + own(cy, y, d), 0) / startYears.length);
    return years.map((y) => Float64Array.from({ length: D }, (_, d) => Math.max(0, own(cy, y, d) - shown[d]!)));
  });
}

/** The same-lever rule: a scenario on a lever an applied law already moved adds max(0, scenario − law). */
export function overLaw(scenarioCY: Float64Array[][], lawCY: Float64Array[][]): Float64Array[][] {
  return scenarioCY.map((cy, i) => cy.map((yd, h) => Float64Array.from(yd, (u, d) => Math.max(0, u - lawCY[i]![h]![d]!))));
}

const addCY = (a: Float64Array[][], lines: Float64Array[][][]) => a.map((cy, i) => cy.map((yd, h) => Float64Array.from(yd, (u, d) => lines.reduce((t, l) => t + l[i]![h]![d]!, u))));
const stateYears = (cy: Float64Array[][], H: number, D: number) => Array.from({ length: H }, (_, h) => { const t = new Float64Array(D); for (const c of cy) for (let d = 0; d < D; d++) t[d]! += c[h]![d]!; return t; });
const totals = (years: Float64Array[]) => { const D = years[0]?.length ?? 0; const t = new Float64Array(D); for (const y of years) for (let d = 0; d < D; d++) t[d]! += y[d]!; return t; };

/**
 * The baseline with the law lines added ([county][reported year][draw], the trend's county order). With no lines it
 * returns the trend itself. Ranges are recomputed from the summed draws; where the trend carries D-336 range draws,
 * the same lines are added to them and the county ends come from them (state ranges stay the main draws', D-341).
 */
export function withLawLines(trend: BaselineResult, lines: Float64Array[][][]): BaselineResult {
  if (!lines.length) return trend;
  const cy0 = trend.countyYearDraws;
  if (!cy0) throw new Error("law lines: the baseline has no county-year draws");
  for (const l of lines) if (l.length !== cy0.length || l.some((c, i) => c.length !== cy0[i]!.length)) throw new Error("law lines: shape differs from the baseline's [county][year]");
  const H = trend.years.length, D = trend.stateTotalDraws.length;
  const cy = addCY(cy0, lines);
  const sY = stateYears(cy, H, D);
  // A range layer (D-336 county ends, or the E-200 widened ends of model version 6) gets the same law lines added to its
  // draws, so its ends move with the path; the medians stay the main draws' (D-341, D-441).
  const lawState = stateYears(lines.reduce((acc, l) => addCY(acc, [l]), cy0.map((c) => c.map((y) => new Float64Array(y.length)))), H, D);
  const layer = (rd: NonNullable<BaselineResult["d336"]>, needCounties: boolean) => {
    if (needCounties && !rd.countyYearDraws) throw new Error("law lines: the range layer's county draws are missing");
    const acy = rd.countyYearDraws ? addCY(rd.countyYearDraws, lines) : undefined;
    const aY = rd.stateYearDraws.map((yd, h) => Float64Array.from(yd, (u, d) => u + lawState[h]![d]!));
    return { ...rd, stateYearDraws: aY, stateTotalDraws: totals(aY), ...(acy ? { countyYearDraws: acy, countyTotalDraws: acy.map((c) => totals(c)) } : {}) };
  };
  const d336 = trend.d336 ? layer(trend.d336, true) : undefined;
  const e200 = trend.e200 ? layer(trend.e200, true) : undefined;
  const alt = d336 ?? e200;
  const counties = trend.counties.map((c, i) => {
    const byYear = cy[i]!.map(range), total = range(totals(cy[i]!));
    if (!alt) return { ...c, byYear, total };
    return { ...c, byYear: byYear.map((r, h) => d336Range(r, range(alt.countyYearDraws![i]![h]!))), total: d336Range(total, range(alt.countyTotalDraws![i]!)) };
  });
  const sTot = totals(sY);
  // D-341: with D-336 the state keeps the main draws' ranges; E-200 widens the state's own ends (D-441)
  const state = e200 ? { byYear: sY.map((yd, h) => d336Range(range(yd), range(e200.stateYearDraws[h]!))), total: d336Range(range(sTot), range(e200.stateTotalDraws)) }
    : { byYear: sY.map(range), total: range(sTot) };
  return { ...trend, counties, countyYearDraws: cy, stateTotalDraws: sTot, ...(trend.countyTotalDraws ? { countyTotalDraws: cy.map((c) => totals(c)) } : {}),
    state: { ...trend.state, ...state }, ...(d336 ? { d336 } : {}), ...(e200 ? { e200 } : {}) };
}

/** The ledger stamp: which laws, at which lever settings and dates, a run's current-law path carries. */
export function ledgerStamp(state: string, ledgerSha: string | null, laws: LedgerLaw[]): string {
  return `${state}|${ledgerSha ?? "none"}|${laws.map((l) => `${l.id}:${l.lever_flag.flag}=${l.lever_flag.value}@${l.effective_date}`).join(";")}`;
}

/** A bill's effect: the future with it minus the future without it, refused unless both carry the same ledger laws. */
export function futureDifference(withBill: { stamp: string; draws: Float64Array }, without: { stamp: string; draws: Float64Array }): Float64Array {
  if (withBill.stamp !== without.stamp) throw new Error(`the two futures carry different baseline laws (${withBill.stamp} vs ${without.stamp}); a bill's effect needs the same laws in both`);
  if (withBill.draws.length !== without.draws.length) throw new Error("the two futures have different draw counts");
  return Float64Array.from(withBill.draws, (u, d) => u - without.draws[d]!);
}
