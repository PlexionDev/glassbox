/**
 * Sealed county-years for fits and back-tests (D-087): one list with pipeline/sealed.py, read from
 * validation/sealed_county_years.json. A county-year is sealed if its FIPS starts with `prefix` and year >= `from`.
 * Fits drop these rows when they load the county permit table and never read their values (counts only).
 */

import { appendFileSync, mkdirSync, readFileSync } from "node:fs";
import { dirname } from "node:path";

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

/**
 * D-087 for archived raw files (pipeline/release_archive.py; same rule as pipeline/sealed.py active_seals): the seals
 * among `markers` still in force. "case:<id>" holds while the case is listed in validation/sealed_county_years.json;
 * any other marker (a sealed or locked folder) always holds. No opt-out.
 */
export function activeSeals(markers: string[], rules = sealedRules()): string[] {
  const live = new Set(rules.map((r) => r.case_id));
  return markers.filter((m) => !m.startsWith("case:") || live.has(m.slice(5))).sort();
}

/**
 * D-151: an explicit opt-out of the seal needs a reason; it is logged to stderr and outputs/logs/sealed_optouts.jsonl.
 */
export const OPTOUT_LOG = "outputs/logs/sealed_optouts.jsonl";

export function logOptOut(what: string, reason: string | undefined, logPath = OPTOUT_LOG): void {
  if (!reason || !reason.trim()) throw new Error(`${what}: including sealed county-years needs an explicit reason (D-151)`);
  const rec = { at: new Date().toISOString(), what, reason };
  console.error(`SEALED OPT-OUT (D-151): ${what}: ${reason}`);
  mkdirSync(dirname(logPath), { recursive: true });
  appendFileSync(logPath, JSON.stringify(rec) + "\n");
}

export type AggregateOptions = { includeSealed?: boolean; reason?: string; rules?: SealedRule[]; logPath?: string };

/**
 * D-151: sum `value` over county-year rows grouped by `key` (national, regional or state), with sealed county-years
 * excluded by default. Rows keep their county geoid and year so the seal applies to what is summed.
 */
export function aggregateCountyYears<T extends { geoid: string; year: unknown }>(rows: T[], key: (r: T) => string | undefined,
  value: (r: T) => number, level: string, opts: AggregateOptions = {}): { totals: Map<string, number>; dropped: number } {
  let use = rows, dropped = 0;
  if (opts.includeSealed) logOptOut(`${level} aggregate`, opts.reason, opts.logPath);
  else ({ rows: use, dropped } = dropSealed(rows, opts.rules ?? sealedRules()));
  const totals = new Map<string, number>();
  for (const r of use) {
    const k = key(r);
    if (k === undefined) continue;
    const x = value(r);
    if (Number.isFinite(x)) totals.set(k, (totals.get(k) ?? 0) + x);
  }
  return { totals, dropped };
}

export const nationalTotals = <T extends { geoid: string; year: unknown }>(rows: T[], value: (r: T) => number, opts?: AggregateOptions) =>
  aggregateCountyYears(rows, (r) => String(r.year), value, "national", opts);
export const stateTotals = <T extends { geoid: string; year: unknown }>(rows: T[], value: (r: T) => number, opts?: AggregateOptions) =>
  aggregateCountyYears(rows, (r) => `${r.geoid.slice(0, 2)}|${r.year}`, value, "state", opts);
export const regionalTotals = <T extends { geoid: string; year: unknown }>(rows: T[], regionOf: Record<string, string>, value: (r: T) => number, opts?: AggregateOptions) =>
  aggregateCountyYears(rows, (r) => { const g = regionOf[r.geoid.slice(0, 2)]; return g === undefined ? undefined : `${g}|${r.year}`; }, value, "regional", opts);
