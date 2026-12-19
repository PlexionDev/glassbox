/**
 * What better data would buy (D-538): app/public/bundles/data_value.json (pipeline/data_value.py). For each state and
 * reform, the one borrowed input that, measured in the state, would narrow the range the most, who would collect it and
 * a rough cost (an estimate). Figures are rounded for display.
 */
import { shown } from "./forecastLog.ts";

export type Q3 = { p10: number; p50: number; p90: number };
export type Measurable = {
  id: string; name: string; share: number; borrowed: string; measure: string; collector: string; collector_role: string;
  with: string | null; cost: string; range: Q3; narrowing: number;
};
export type DataValueRow = {
  state: string; choice: string; kind: string | null; label: string; read_first: string | null; status: string | null;
  range: Q3; panel_basis: string | null; best: Measurable | null; others: Measurable[];
  after_law: { id: string; name: string; share: number }[]; unexplained_share: number; sentence: string;
  checked_narrowing?: number;
};
export type DataValueState = { abbr: string; name: string; data_tier: string | null; rows: DataValueRow[] };
export type DataValueFile = {
  schema_version: string; method: string; cost_note: string; catalogue: string; command: string; check: string;
  sources: { state: string; run: string; run_id: string; path: string; sha256: string }[];
  states: DataValueState[]; kansas_check?: { reforms: number; within_10_points: number; text: string };
};

export function parseDataValue(x: unknown): DataValueFile {
  const f = x as DataValueFile;
  if (!f || !Array.isArray(f.states) || typeof f.method !== "string") throw new Error("data_value.json: not a data value file");
  return f;
}

export const rangeShort = (q: Q3): string => `${shown(q.p10)} to ${shown(q.p90)}`;

/** A share as a rounded percent: nearest 5, and "under 5%" for a small non-zero share. */
export function percentWords(x: number): string {
  const p = Math.round((x * 100) / 5) * 5;
  return p === 0 && x > 0 ? "under 5%" : `about ${p}%`;
}

export function lowerFirst(s: string): string {
  return s ? s[0]!.toLowerCase() + s.slice(1) : s;
}

/**
 * In the current bundle, a non-null panel_basis qualifies the population
 * used for the sensitivity calculation. It cannot be applied to the whole
 * headline range without a matching rerun. Unknown bases are withheld too.
 * Keep the original rows intact for audit and never substitute "no change".
 */
export function hasComparablePanel(r: DataValueRow): boolean {
  return r.panel_basis === null;
}

/** What cannot be settled by data collected today: inputs about how builders respond once a law is in force. */
export function afterLawWords(r: DataValueRow): string | null {
  if (!hasComparablePanel(r)) return null;
  const big = r.after_law.filter((x) => r.best === null || x.share > r.best.share);
  if (!big.length) return null;
  return `A larger part of this range turns on ${big.map((x) => lowerFirst(x.name)).join(" and ")}, which can only be learned once a law is in force.`;
}

export function restWords(r: DataValueRow): string {
  return `${percentWords(r.unexplained_share)} of the spread comes from the simulated futures themselves and from inputs acting together; no single dataset removes it.`;
}

export function stateRows(f: DataValueFile | null, abbr: string): DataValueState | null {
  return f?.states.find((s) => s.abbr === abbr) ?? null;
}
