/**
 * Withdrawn inputs (D-444): tables, or rows of a table, whose source the access gate now refuses and for which no
 * allowed official channel exists (validation/d444/input_withdrawals.json).
 *
 * What: withdrawnTables() and withdrawnFeeds() read the registration. They apply only when the registration says
 *       applied (set at the version 6 rerun) or a measurement run sets GLASSBOX_D444_APPLY=1; otherwise both are empty
 *       and every run reads its inputs as before. A withdrawn table is read as missing: the model's existing behaviour
 *       without it (flood shares 0, no labour-force term), each stated in the registration and labelled assumed.
 * Why:  nothing refused stays in a version 6 input (coordinator ruling, 2026-11-27).
 */
import { existsSync, readFileSync } from "node:fs";

export const WITHDRAWALS_FILE = "validation/d444/input_withdrawals.json";
type Reg = { applied: boolean; withdrawn: { table: string; feeds?: { feed_id: number }[] }[] };

function reg(): Reg | null {
  if (!existsSync(WITHDRAWALS_FILE)) return null;
  return JSON.parse(readFileSync(WITHDRAWALS_FILE, "utf8")) as Reg;
}

export function withdrawalsApplied(): boolean {
  const r = reg();
  return !!r && (r.applied || process.env.GLASSBOX_D444_APPLY === "1");
}

/** Tables withdrawn whole (a table withdrawn by rows, frequent_bus_stops, is not listed here). */
export function withdrawnTables(): Set<string> {
  const r = reg();
  if (!r || !withdrawalsApplied()) return new Set();
  // a measurement run may apply some withdrawals only, to report what moves by source (GLASSBOX_D444_ONLY=table,...)
  const only = process.env.GLASSBOX_D444_ONLY?.split(",").filter(Boolean);
  return new Set(r.withdrawn.filter((w) => !w.feeds && (!only || only.includes(w.table))).map((w) => w.table));
}

/** Feed ids whose stops are withdrawn from frequent_bus_stops. */
export function withdrawnFeeds(): Set<string> {
  const r = reg();
  if (!r || !withdrawalsApplied()) return new Set();
  return new Set(r.withdrawn.flatMap((w) => (w.feeds ?? []).map((f) => String(f.feed_id))));
}

/** Paul's ruling (2026-11-30, item 2): while the rail stop layer is withdrawn, a transit-oriented figure that is zero in
 *  every draw cannot be told apart from stations that are missing, so it is not shown: the geography (state, county,
 *  district, municipality or area) reads RAIL_NOT_AVAILABLE with no number, no range and no 0, and no total counts it. */
export const RAIL_NOT_AVAILABLE = "Not available yet: rail stop data missing";

/** True when the figure must read RAIL_NOT_AVAILABLE: the rail stop layer is missing and every value given (draws, or a
 *  range's ends and median) is zero. */
export function railNoFigure(railMissing: boolean, values: ArrayLike<number> | { p10: number; p50: number; p90: number } | null | undefined): boolean {
  if (!railMissing || !values) return false;
  const xs = "p50" in values ? [values.p10, values.p50, values.p90] : Array.from(values as ArrayLike<number>);
  return xs.every((x) => x === 0);
}

/** D-447/D-448: a state counts as "rail missing" when the NTD Facility Inventory lists rail stations for it and none has map
 *  coordinates (its coverage row). Some stations by address only (Pennsylvania, 19 of 363) is a partial gap, not missing;
 *  no row (no rail station listed) is not missing either. */
export function railAddressOnly(coverage: { stations: number; withCoordinates: number } | undefined): boolean {
  return !!coverage && coverage.stations > 0 && coverage.withCoordinates === 0;
}
