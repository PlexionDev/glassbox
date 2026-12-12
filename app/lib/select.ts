/** D-241 (Paul 2026-10-21): every district view and report carries this label until a within-county district split
 *  passes its pre-registered test (E-172 failed; E-181 passed and was adopted, D-269). */
export const DISTRICT_CAVEAT = "District ranges likely understate uncertainty";
/** D-241: the experiment id of the adopted within-county district split ("" = none); the label is lifted only for it. */
export const ADOPTED_DISTRICT_SPLIT: string = "E-181";
/** True unless every run behind the bundle carries the adopted district split. */
export function showDistrictCaveat(m: { allocation_experiment?: string }): boolean {
  return !(ADOPTED_DISTRICT_SPLIT !== "" && m.allocation_experiment === ADOPTED_DISTRICT_SPLIT);
}

/**
 * D-519: how district figures are made under the adopted split (E-181, D-269), in one string for every surface: the
 * district bundles' note (app/scripts/build-bundles.ts districtNote), the 3D map's district card and "How was this made?",
 * the workspace and the written outputs. The code that makes them is cli/district-increments.ts with
 * cli/district-split-e181.ts: each county's draw is split by where homes were built (Census building permits by place;
 * D-461's 2020 census block populations only spread a place's share over the districts its blocks fall in), with an
 * allocation error drawn per district, so a district's range is its own and medians do not add.
 */
export const DISTRICT_SPLIT = "each county's added homes, draw by draw, shared out to its districts by where homes were built in the county in recent years (Census building permits by place), with a range from how far that rule missed in an earlier period, so each range is the district's own and districts add to the state total in every draw; district medians do not add to the state median.";
/** D-519: what that split does not do. */
export const DISTRICT_SPLIT_LIMIT = "Homes are placed by where building happened before, not where eligible lots or transit stops are.";
/** D-519: the sentence the app shows. */
export const DISTRICT_SPLIT_LINE = `District figures: ${DISTRICT_SPLIT} ${DISTRICT_SPLIT_LIMIT}`;

/** Selectors: turn a validated bundle into the rows the pages show. */
import { CHAMBERS, type Bundle, type Chamber, type DifferenceDef, type DistrictDetail, type DistrictScenarioStat, type LongRangeDistrict, type Summary } from "./contract.ts";
import { summarize } from "./stats.ts";

export function districtIds(b: Bundle, chamber: Chamber): string[] {
  const byD = b.draws.districts[chamber];
  const ids = byD ? Object.keys(byD) : [];
  return ids.sort((x, y) => x.localeCompare(y, "en", { numeric: true }));
}

export function chambersPresent(b: Bundle): Chamber[] {
  return CHAMBERS.filter((c) => b.draws.districts[c] !== undefined);
}

export function districtName(b: Bundle, chamber: Chamber, id: string): string {
  return b.districts.find((d) => d.chamber === chamber && d.district === id)?.name ?? `${chamber === "house" ? "House" : "Senate"} district ${id}`;
}

export function statFor(b: Bundle, chamber: Chamber, id: string, scenario: string): DistrictScenarioStat {
  const per = b.draws.districts[chamber]?.[id]?.[scenario];
  if (per === undefined) throw new Error(`no series for ${chamber}/${id}/${scenario}`);
  const s: Summary = Array.isArray(per) ? summarize(per) : (per as Summary);
  return { district: id, chamber, scenario, ...s };
}

export function chamberStats(b: Bundle, chamber: Chamber): DistrictScenarioStat[] {
  return districtIds(b, chamber).flatMap((id) => b.manifest.scenarios.map((s) => statFor(b, chamber, id, s.id)));
}

export type MapMeasure = "p50" | "p10" | "p90" | "width";
export const MAP_MEASURES: { id: MapMeasure; label: string }[] = [
  { id: "p50", label: "Median" },
  { id: "p10", label: "Low end of the range (P10)" },
  { id: "p90", label: "High end of the range (P90)" },
  { id: "width", label: "Width of the range" },
];

export function measureValue(s: Summary, m: MapMeasure): number {
  return m === "width" ? s.p90 - s.p10 : s[m];
}

/** A district's long-range result (E-094), or null when the bundle has none for it. */
export function longRangeFor(b: Bundle, chamber: Chamber, id: string): LongRangeDistrict | null {
  return b.longRange?.districts[chamber]?.[id] ?? null;
}

/** D-205: a district's detail for one scenario (reached, detached line, balance, run-file pointer), or null when the bundle has none. */
export function detailFor(b: Bundle, chamber: Chamber, id: string, scenario: string): DistrictDetail | null {
  return b.draws.mode === "summaries" ? b.draws.detail?.[chamber]?.[id]?.[scenario] ?? null : null;
}

/** D-271: the bundle's paired differences (one bill minus another, draw by draw), or none. */
export function differencesOf(b: Bundle): DifferenceDef[] {
  return b.draws.mode === "summaries" && b.draws.differences ? (b.manifest.differences ?? []) : [];
}

/** D-271: a district's paired-difference summary, or null when the bundle has none for it. */
export function differenceFor(b: Bundle, id: string, chamber: Chamber, district: string): Summary | null {
  return b.draws.mode === "summaries" ? b.draws.differences?.[id]?.[chamber]?.[district] ?? null : null;
}

/** D-271: one colour scale per chamber for every bill and every measure (low end, median, high end, width), so
 *  shades compare across views: from the lowest P10 to the highest P90 of any bill in the chamber (districts the bill
 *  does not reach excluded). */
export function chamberScale(b: Bundle, chamber: Chamber): [number, number] {
  let lo = Infinity, hi = -Infinity;
  for (const id of districtIds(b, chamber)) for (const s of b.manifest.scenarios) {
    if (detailFor(b, chamber, id, s.id)?.reached === false) continue;
    const st = statFor(b, chamber, id, s.id);
    lo = Math.min(lo, st.p10, 0); hi = Math.max(hi, st.p90);
  }
  return Number.isFinite(lo) && Number.isFinite(hi) ? [lo, hi] : [0, 0];
}
