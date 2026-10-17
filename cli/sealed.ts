/**
 * Sealed county-years for fits and back-tests (D-087): one list with pipeline/sealed.py, read from
 * validation/sealed_county_years.json. A county-year is sealed if its FIPS starts with `prefix` and year >= `from`.
 * Fits drop these rows when they load the county permit table and never read their values (counts only).
 */

import { readFileSync } from "node:fs";

export type SealedRule = { prefix: string; from: number; case_id: string; why: string };

export const SEALED_FILE = "validation/sealed_county_years.json";

export function sealedRules(file = SEALED_FILE): SealedRule[] {
  return (JSON.parse(readFileSync(file, "utf8")) as { counties: SealedRule[] }).counties;
}

/** Sealed by `rules`; `stateOnly` applies only state-wide rules (2-digit prefixes), for tables whose ids are not county FIPS. */
export function isSealed(geoid: string, year: number, rules: SealedRule[], stateOnly = false): boolean {
  return rules.some((r) => (!stateOnly || r.prefix.length === 2) && geoid.startsWith(r.prefix) && year >= r.from);
}

/** Rows without sealed county-years, and how many were dropped (a count only). */
export function dropSealed<T extends { geoid: string; year: unknown }>(rows: T[], rules = sealedRules(), stateOnly = false): { rows: T[]; dropped: number } {
  const kept = rows.filter((r) => !isSealed(r.geoid, Number(r.year), rules, stateOnly));
  return { rows: kept, dropped: rows.length - kept.length };
}
