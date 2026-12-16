/**
 * Forecast log (D-538): the page data written by pipeline/forecast_log_page.py from the append-only scores log
 * (validation/forecast_scores.jsonl), and the plain words the page shows. A hit and a miss get the same words' weight:
 * "Inside its range" and "Outside its range", one style.
 */
import { RANGE_CHANCE } from "./knownFacts.ts";
import { roundHomes } from "./stats.ts";

export type LogItem = {
  pointer: string; quantity: string; year: number | null; years: number[]; forecast_q: [number, number, number]; due: string;
  status: "waiting" | "scored"; actual: number | null; actual_source: string | null; scored_at: string | null;
  inside_80: boolean | null; wis_log: number | null; benchmark_q: [number, number, number] | null; benchmark_wis_log: number | null;
};
export type LogVersion = { run_id: string; file_sha256: string; fixed: string | null; items: LogItem[] };
export type LogState = { abbr: string; name: string; versions: LogVersion[] };
export type ForecastLogFile = {
  schema_version: string; source: string; terms: string; ledger: string; command: string; rule: string; counts: string;
  summary: { items: number; scored: number; waiting: number; inside: number; outside: number; next_due: string | null; states: number };
  held_back: string; not_here: string; states: LogState[];
};

export function parseForecastLog(x: unknown): ForecastLogFile {
  const f = x as ForecastLogFile;
  if (!f || !Array.isArray(f.states) || !f.summary) throw new Error("forecast_log.json: not a forecast log");
  return f;
}

/** Shown figures are rounded to the precision the tests support: nearest 10 under 1,000, nearest 100 under 100,000,
 * nearest 1,000 above; under 100 as whole numbers. */
// D-549: the house display rule for modelled home counts (app/lib/stats.ts roundHomes), so a forecast reads the same
// here as on every other page, including totals of a million or more.
export function roundShown(n: number): number {
  return roundHomes(n);
}
export const shown = (n: number): string => roundShown(n).toLocaleString("en-US");

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export function monthText(ym: string): string {
  const [y, m] = ym.split("-").map(Number);
  return `${MONTHS[(m ?? 1) - 1]} ${y}`;
}
export function dayText(d: string | null): string {
  if (!d) return "not recorded";
  const [y, m, day] = d.slice(0, 10).split("-").map(Number);
  return `${MONTHS[(m ?? 1) - 1]} ${day}, ${y}`;
}

export function rangeWords(q: [number, number, number]): string {
  return `Between ${shown(q[0])} and ${shown(q[2])} ${RANGE_CHANCE}; middle figure ${shown(q[1])}`;
}

/** The result in words: one style for hits and misses alike. */
export function resultWords(it: LogItem): string {
  if (it.status !== "scored" || it.actual === null) return `Waiting for the Census count (expected about ${monthText(it.due)})`;
  return `${it.inside_80 ? "Inside its range" : "Outside its range"}: actual ${shown(it.actual)}`;
}

export function benchmarkWords(it: LogItem): string {
  if (it.status !== "scored" || it.wis_log === null || it.benchmark_wis_log === null || !it.benchmark_q) return "Not scored yet";
  const better = it.wis_log < it.benchmark_wis_log ? "closer than" : it.wis_log > it.benchmark_wis_log ? "further off than" : "as close as";
  return `Score ${it.wis_log.toFixed(2)}, ${better} the three-year average rule (${it.benchmark_wis_log.toFixed(2)}; lower is better)`;
}

export function statusLine(f: ForecastLogFile): string {
  const s = f.summary;
  if (s.scored === 0) {
    return `${s.items.toLocaleString("en-US")} forecast figures for ${s.states} states and the District of Columbia are written down, earlier published versions included. None can be scored yet: `
      + `the first yearly figures come due with the Census annual state file expected about ${s.next_due ? monthText(s.next_due) : "next year"}, and the five-year totals once the 2031 count is posted.`;
  }
  return `${s.scored.toLocaleString("en-US")} of ${s.items.toLocaleString("en-US")} forecasts scored: ${s.inside} inside their range, ${s.outside} outside. `
    + `${s.waiting.toLocaleString("en-US")} still waiting for their Census counts.`;
}
