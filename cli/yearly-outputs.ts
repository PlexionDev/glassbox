/**
 * Yearly outputs (D-318; docs/GLASSBOX-DASHBOARD-SPEC.md Phase G; Paul 2026-11-05): per year of the five-year window,
 * P10 / P50 / P90 for districts, counties, county bill results and the expansion and downturn economies, read from the
 * simulation draws the run already holds. Reporting only: no model code, assumption or parameter changes, and no existing
 * output changes (the run's `yearly_outputs` block is new).
 *
 * What:    for each unit (the state, each county, each House and Senate district, each economy) and each scenario: the
 *          current path by year, the added homes by year, and the bill line by year. The bill line's range is built per
 *          draw: draw d of the bill path is draw d of the current path plus draw d of the increment, whose draws are the
 *          per-draw difference (bill minus current path, paired draws). Its percentiles are taken over those draws; medians
 *          are never stacked.
 * Districts: the district split (cli/district-increments.ts, unchanged) weighs each county's five-year draw by the
 *          district part's weight for that draw. The same weights are read here by splitting one county at a time with the
 *          same function and inputs (the weights of a county depend only on that county's draws and the split's keyed
 *          random numbers), and applied to each year of that county's draws, so a district's years add to its five-year
 *          draw.
 * Check:   `YearlyCheck` adds the years draw by draw and compares the sum with the run's own five-year draws where the run
 *          keeps them (state, county bill results, districts, economies), and the rounded P10 / P50 / P90 of that sum with
 *          the published five-year figure (every unit). cli/yearly-check.ts compares the same figures with the committed
 *          outputs.
 */

import { range, type Range } from "../model/index.ts";
import type { Chamber, PlaceShares, ScenarioDraws, Shares } from "./district-increments.ts";

export type R = { p10: number; p50: number; p90: number };
export const r0 = (x: Range): R => ({ p10: Math.round(x.p10), p50: Math.round(x.p50), p90: Math.round(x.p90) });
/** Per-draw relative difference allowed between the sum of a unit's years and its five-year draw (floating-point order). */
export const DRAW_TOLERANCE = 1e-9;

/** Per-draw sum of yearly draws, in year order from zero (the order the model adds them). */
export function sumYears(years: Float64Array[], draws: number): Float64Array {
  const t = new Float64Array(draws);
  for (const yd of years) for (let d = 0; d < draws; d++) t[d]! += yd[d]!;
  return t;
}

/** Statewide yearly draws from county yearly draws ([county][year][draw]), counties added in order. */
export function stateYears(countyYear: Float64Array[][], years: number, draws: number): Float64Array[] {
  const s = Array.from({ length: years }, () => new Float64Array(draws));
  for (const cy of countyYear) for (let h = 0; h < years; h++) for (let d = 0; d < draws; d++) s[h]![d]! += cy[h]![d]!;
  return s;
}

/** The bill path by year, per draw: current path + increment (the increment's draws are the per-draw difference). */
export const plusYears = (a: Float64Array[], b: Float64Array[]): Float64Array[] => a.map((x, h) => Float64Array.from(x, (v, d) => v + b[h]![d]!));

const same = (a: R, b: R) => a.p10 === b.p10 && a.p50 === b.p50 && a.p90 === b.p90;

interface Family { units: number; draws_compared: number; draws_bitwise_equal: number; max_abs_diff: number; max_rel_diff: number; published_compared: number; published_mismatches: string[] }

/** Adds each unit's years and compares them with its five-year draws and its published five-year figure. */
export class YearlyCheck {
  private readonly fam = new Map<string, Family>();
  /** Yearly ranges of a unit and the five-year range of its per-draw sum; records the comparisons. */
  unit(family: string, label: string, yearly: Float64Array[], o: { five?: ArrayLike<number>; published?: R | null; alt?: Float64Array[]; altFive?: ArrayLike<number> } = {}): { by_year: R[]; five_year_from_years: R } {
    const draws = yearly[0]?.length ?? 0;
    const f = this.fam.get(family) ?? this.fam.set(family, { units: 0, draws_compared: 0, draws_bitwise_equal: 0, max_abs_diff: 0, max_rel_diff: 0, published_compared: 0, published_mismatches: [] }).get(family)!;
    f.units++;
    const sum = sumYears(yearly, draws);
    if (o.five) {
      if (o.five.length !== draws) throw new Error(`yearly check ${label}: ${o.five.length} five-year draws against ${draws}`);
      for (let d = 0; d < draws; d++) {
        const a = sum[d]!, b = o.five[d]!;
        if (a === b) f.draws_bitwise_equal++;
        const diff = Math.abs(a - b), rel = diff / Math.max(1, Math.abs(b));
        if (!(diff <= f.max_abs_diff)) f.max_abs_diff = diff;
        if (!(rel <= f.max_rel_diff)) f.max_rel_diff = rel;
      }
      f.draws_compared += draws;
    }
    // D-336: with range draws (alt), each P50 is the freeze-3 draws' and each P10 and P90 the D-336 draws'; the D-336
    // years are added and checked against their own five-year draws the same way.
    const altSum = o.alt ? sumYears(o.alt, draws) : undefined;
    if (altSum && o.altFive) {
      for (let d = 0; d < draws; d++) {
        const a = altSum[d]!, b = o.altFive[d]!;
        if (a === b) f.draws_bitwise_equal++;
        const diff = Math.abs(a - b), rel = diff / Math.max(1, Math.abs(b));
        if (!(diff <= f.max_abs_diff)) f.max_abs_diff = diff;
        if (!(rel <= f.max_rel_diff)) f.max_rel_diff = rel;
      }
      f.draws_compared += draws;
    }
    const mix = (x: R, a: R | undefined): R => (a ? { p10: a.p10, p50: x.p50, p90: a.p90 } : x);
    const five = mix(r0(range(sum)), altSum ? r0(range(altSum)) : undefined);
    if (o.published) {
      f.published_compared++;
      if (!same(five, o.published)) f.published_mismatches.push(`${label}: years add to ${JSON.stringify(five)}, published ${JSON.stringify(o.published)}`);
    }
    return { by_year: yearly.map((y, h) => mix(r0(range(y)), o.alt ? r0(range(o.alt[h]!)) : undefined)), five_year_from_years: five };
  }
  result() {
    const families = Object.fromEntries([...this.fam].map(([k, f]) => [k, { ...f, max_abs_diff: Number(f.max_abs_diff.toPrecision(3)), max_rel_diff: Number(f.max_rel_diff.toPrecision(3)) }]));
    const pass = [...this.fam.values()].every((f) => f.max_rel_diff <= DRAW_TOLERANCE && !f.published_mismatches.length);
    return {
      pass,
      rule: `draw by draw, the sum of a unit's yearly draws equals its five-year draw within a relative ${DRAW_TOLERANCE} (floating-point addition order; draws_bitwise_equal counts exact equality), where the run keeps the five-year draws; and for every unit the rounded P10, P50 and P90 of that sum equal the published five-year figure exactly`,
      families,
    };
  }
}

/** One county's district split, for the district yearly weights: the run's own districtIncrements call with every input
 *  the same except the shares (the districts that touch the county) and the scenarios (that county alone). */
export type Allocate = (shares: Shares, scenarios: ScenarioDraws[], sink: (ch: Chamber, id: string, district: string, v: Float64Array) => void) => void;

/** The districts a county's split can reach in a chamber: those with an ACS part in it or a 2020-block share outside or
 *  inside its basis places; a county in no district part (a BPS pseudo-county, shared by state population) reaches all. */
export function sharesTouching(shares: Shares, county: string, outside: PlaceShares, inside?: PlaceShares): Shares {
  const pick = (ch: Chamber) => {
    const inCrosswalk = shares[ch].some((x) => x.parts.some((p) => p.county === county));
    if (!inCrosswalk) return shares[ch];
    const o = outside[ch].get(county), i = inside?.[ch].get(county);
    return shares[ch].filter((x) => x.parts.some((p) => p.county === county) || o?.has(x.district) || i?.has(x.district));
  };
  return { lower: pick("lower"), upper: pick("upper") };
}

/**
 * Yearly district draws for one scenario: for each county, the split's per-draw weight of each district part
 * (part draw ÷ county five-year draw) times each year of the county's draws, added over the district's counties.
 * A county draw whose five years add to zero while a year is not zero has no weight to read; that stops the run.
 */
export function districtYearDraws(o: { shares: Shares; outside: PlaceShares; inside?: PlaceShares; scenario: ScenarioDraws; draws: number; allocate: Allocate }): Record<Chamber, Map<string, Float64Array[]>> {
  const s = o.scenario;
  const H = s.countyYearDraws[0]?.length ?? 0;
  const acc: Record<Chamber, Map<string, Float64Array[]>> = { lower: new Map(), upper: new Map() };
  for (const ch of ["lower", "upper"] as const) for (const x of o.shares[ch]) acc[ch].set(x.district, Array.from({ length: H }, () => new Float64Array(o.draws)));
  s.counties.forEach((c, i) => {
    const cy = s.countyYearDraws[i]!;
    if (cy.every((yd) => yd.every((v) => v === 0))) return; // no homes in any year: nothing to share out
    const t = sumYears(cy, o.draws);
    for (let d = 0; d < o.draws; d++) if (t[d] === 0 && cy.some((yd) => yd[d] !== 0))
      throw new Error(`yearly districts: ${s.id} county ${c.geoid} draw ${d}: the years add to 0 but a year is not 0, so the split weight cannot be read`);
    o.allocate(sharesTouching(o.shares, c.geoid, o.outside, o.inside), [{ ...s, counties: [c], countyYearDraws: [cy] }], (ch, id, district, v) => {
      if (id !== s.id) return;
      const a = acc[ch].get(district);
      if (!a) throw new Error(`yearly districts: district ${ch} ${district} not in the shares`);
      for (let d = 0; d < o.draws; d++) {
        if (t[d] === 0) continue;
        const w = v[d]! / t[d]!;
        for (let h = 0; h < H; h++) a[h]![d]! += w * cy[h]![d]!;
      }
    });
  });
  return acc;
}

export const HISTORY_NOTE = "ADUs in the permit history: not measured. The Census Building Permits Survey does not count ADUs as their own type, so the history shows single-family, 2 to 4 unit and 5 or more unit homes, and ADUs stay labelled \"not measured\".";
