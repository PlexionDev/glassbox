/**
 * Pure parts of the golden tests (cli/golden.ts): canonical form, headline summary, and the D-157 masking of what is
 * stored and printed for no-inspection states (validation/no_inspection.json). Split out so tests can seed a run with
 * sentinel values and check that no stored summary, status file or printed line carries them.
 */

import { isMasked, MASK_PREFIX, maskSummary, maskValue } from "./no-inspection.ts";

export type Run = Record<string, any>;

const DROP = new Set(["run_id", "reproduce"]);
/** Top-level report-only blocks: hashed separately (report_<fips>.json), never part of the run hash. Only add a key
 *  that is NEW to the run output: listing an existing key would silently drop it from the run hash. */
export const REPORT_ONLY = ["rent_price_effects", "long_range_context", "yearly_outputs"]; // yearly_outputs: D-318

/** Canonical form: keys sorted, numbers to 6 significant digits, volatile keys dropped. */
export function canon(x: unknown): unknown {
  if (typeof x === "number") return Number.isFinite(x) ? Number(x.toPrecision(6)) : String(x);
  if (Array.isArray(x)) return x.map(canon);
  if (x && typeof x === "object") {
    return Object.fromEntries(Object.keys(x).filter((k) => !DROP.has(k)).sort().map((k) => [k, canon((x as Record<string, unknown>)[k])]));
  }
  return x;
}

export const withoutReportOnly = (r: Run): Run => Object.fromEntries(Object.entries(r).filter(([k]) => !REPORT_ONLY.includes(k)));

/** Headline numbers shown when a golden test fails (where the change landed). */
export function summary(r: Run): Record<string, number | string> {
  const s: Record<string, number | string> = {
    baseline_p50: r.baseline.five_year_total.p50, baseline_p10: r.baseline.five_year_total.p10, baseline_p90: r.baseline.five_year_total.p90,
  };
  for (const sc of r.scenarios) s[`${sc.scenario}_five_year_p50`] = sc.increment_vs_baseline.five_year_total?.p50 ?? null; // D-448: null when the run shows no figure
  if (r.value_gap?.net_homes_five_year?.total) s.net_homes_p50 = r.value_gap.net_homes_five_year.total.p50;
  // E-088: manufactured homes placed, a separate line (not in permit counts); new keys, existing ones unchanged.
  const mh = r.value_gap?.net_homes_five_year?.manufactured_homes_placed_not_in_permit_counts;
  if (mh) { s.mh_placed_p50 = mh.five_year.p50; s.net_homes_with_mh_placed_p50 = r.value_gap.net_homes_five_year.total_with_manufactured_homes_placed.p50; }
  // E-116: the federal LIHTC expansion, a separate line (not in the permit baseline); new keys, existing ones unchanged.
  const lx = r.value_gap?.net_homes_five_year?.federal_lihtc_expansion_current_law_from_2026;
  if (lx) { s.lihtc_expansion_p50 = lx.five_year.p50; s.net_homes_with_lihtc_expansion_p50 = r.value_gap.net_homes_five_year.total_with_federal_lihtc_expansion.p50; }
  if (r.value_gap?.constraint_counts) for (const [k, v] of Object.entries(r.value_gap.constraint_counts)) s[`constraint_${k}`] = v as number;
  const dem = r.demographics?.counties as Run[] | undefined;
  if (dem?.length) s.demographic_counties = dem.length;
  s.napkin_ok = String(r.napkin_check.ok);
  return Object.fromEntries(Object.entries(s).map(([k, v]) => [k, typeof v === "number" ? Number(v.toPrecision(6)) : v]));
}

export const SUMMARY_MASK_NOTE = "D-157 no-inspection rule: each summary value is a salted SHA-256 (first 16 hex digits), not the value; compare, never invert";

/** The summary as stored in validation/golden/<mode>/run_<fips>.json: values for other states, hashes for masked ones. */
export function storedSummary(state: string, s: Record<string, unknown>): Record<string, unknown> {
  return isMasked(state) ? maskSummary(state, s) : s;
}

/** Extra fields stored beside a masked summary (the format marker); none for other states. */
export function summaryFormat(state: string): Record<string, string> {
  return isMasked(state) ? { summary_masked: SUMMARY_MASK_NOTE } : {};
}

export type Changed = Record<string, [unknown, unknown] | "changed (masked, D-157)">;

/**
 * Headline fields that moved between the stored summary and a new one. For masked states both sides are compared as
 * hashes (an old stored summary with raw values is hashed first) and only "changed" is reported, never a value.
 */
export function changedFields(state: string, old: Record<string, unknown>, now: Record<string, unknown>): Changed {
  const keys = Object.keys({ ...old, ...now });
  if (!isMasked(state)) {
    return Object.fromEntries(keys.filter((k) => old[k] !== now[k]).map((k) => [k, [old[k], now[k]] as [unknown, unknown]]));
  }
  const h = (src: Record<string, unknown>, k: string) => (k in src ? maskValue(state, k, src[k]) : undefined);
  return Object.fromEntries(keys.filter((k) => h(old, k) !== h(now, k)).map((k) => [k, "changed (masked, D-157)" as const]));
}

export type Result = { status: string; report?: string; changed?: Changed; seconds: number };

/** The lines cli/golden.ts prints. */
export function resultLines(results: Record<string, Result>): string[] {
  const out: string[] = [];
  for (const [st, r] of Object.entries(results)) {
    out.push(`${st}: ${r.status}; report-only blocks: ${r.report} (${r.seconds}s)${isMasked(st) ? " [no-inspection state, D-157: hashes and pass/fail only]" : ""}`);
    if (r.changed) {
      for (const [k, v] of Object.entries(r.changed)) out.push(Array.isArray(v) ? `    ${k}: ${v[0]} → ${v[1]}` : `    ${k}: ${v}`);
    }
  }
  return out;
}

export type Golden = { sha256: string; summary: Record<string, unknown>; experiment: string; summary_masked?: string; [k: string]: unknown };

/** D-157: a no-inspection state's stored summary still holding values (written before the rule). */
export const needsMasking = (st: string, g: Golden): boolean =>
  isMasked(st) && Object.values(g.summary).some((v) => !(typeof v === "string" && v.startsWith(MASK_PREFIX)));

/** The golden file with its summary replaced (hash already verified equal): values for other states, hashes for masked ones. */
export function rewrittenGolden(st: string, g: Golden, sum: Record<string, unknown>): Record<string, unknown> {
  const { summary: _old, summary_masked: _m, ...rest } = g;
  return { ...rest, ...summaryFormat(st), summary: storedSummary(st, sum) };
}

/** JSON.parse that, for a masked state, never lets the parser's message quote the file's text (D-157). */
export function parseRun(st: string, text: string, what: string): Run {
  try { return JSON.parse(text) as Run; } catch (e) {
    if (isMasked(st)) throw new Error(`${st}: ${what} is not valid JSON (message withheld, D-157)`);
    throw e;
  }
}
