/**
 * Promise and delivery (f7/record): for each housing reform that became law and that Glassbox carries with its own
 * published figure, the forecast as published and, once permit data arrive, the actual permits beside it.
 *
 * What: the contract for app/public/bundles/promise.json (app/scripts/build-promise.ts) and the reader for the scoring
 *       log the forecast log lane writes (validation/forecast_scores.jsonl: one JSON object per line, append-only; the
 *       latest line per key wins; a missing file means nothing has been scored yet). `latestRows` keeps the latest line
 *       for each (forecast_id, run_id, terms_sha256, pointer, year); `deliveryFor` picks a state's rows. Nothing here
 *       scores anything: an actual is shown only when the log already holds it with status "scored".
 * Why:  every member is asked, two years later, "did your bill work?". The page keeps the promise next to the delivery,
 *       and says plainly when the delivery is due.
 * Inputs/outputs: plain values; no I/O.
 */
export type Q3 = [number, number, number];

/** One line of validation/forecast_scores.jsonl (fields this page reads; others are ignored). */
export interface ScoreRow {
  forecast_id: string; state: string; run_id: string; quantity: string; years: number[]; forecast_q: Q3; fixed: string;
  year: number | null; actual: number | null; actual_source: string | null; status: "waiting" | "scored"; due: string;
  scored_at: string | null; terms_sha256?: string | null; pointer?: string | null;
}

export function parseScoreLines(text: string): ScoreRow[] {
  return text.split("\n").filter((l) => l.trim()).map((l, i) => {
    const r = JSON.parse(l) as ScoreRow;
    if (typeof r.forecast_id !== "string" || !Array.isArray(r.forecast_q) || (r.status !== "waiting" && r.status !== "scored")) throw new Error(`forecast_scores.jsonl line ${i + 1}: unexpected shape`);
    if (r.status === "scored" && typeof r.actual !== "number") throw new Error(`forecast_scores.jsonl line ${i + 1}: scored with no actual`);
    return r;
  });
}

/** The latest line for each key: a "scored" line is appended after its "waiting" line, and nothing is rewritten. */
export function latestRows(rows: ScoreRow[]): ScoreRow[] {
  const m = new Map<string, ScoreRow>();
  for (const r of rows) m.set(JSON.stringify([r.forecast_id, r.run_id, r.terms_sha256 ?? null, r.pointer ?? null, r.year]), r);
  return [...m.values()];
}

/** A state's current-law path rows ("<st>-current-path"), the most recently fixed version only, five-year total first. */
export function deliveryFor(rows: ScoreRow[], state: string): ScoreRow[] {
  const mine = latestRows(rows).filter((r) => r.forecast_id === `${state.toLowerCase()}-current-path`);
  if (!mine.length) return [];
  const newest = mine.reduce((a, r) => (r.fixed > a ? r.fixed : a), "");
  const run = mine.filter((r) => r.fixed === newest).map((r) => r.run_id).sort()[0];
  return mine.filter((r) => r.fixed === newest && r.run_id === run).sort((a, b) => (a.year ?? 0) - (b.year ?? 0));
}

export interface PromiseLaw {
  id: string; state: string; state_name: string; law: string; citation: string; enacted: string | null; effective: string;
  reach: string; reading: string; source_url: string | null; lever: string;
  run_id: string; run_command: string; run_src: string; ledger_run_id: string; ledger_run_file: string; ledger_command: string | null;
  fixed: string; first_fixed: string; ledger: string; years: number[];
  part: { q: Q3; src: string; ptr: string };
  path: { q: Q3; src: string; ptr: string };
  not_validated: string;
  delivery: { source: string; rows: { year: number | null; forecast_q: Q3; actual: number | null; status: "waiting" | "scored"; due: string; run_id: string; fixed: string; actual_source: string | null }[] } | null;
}
export interface PromiseFile { schema_version: number; about: string; scores_file: string; scores_present: boolean; laws: PromiseLaw[] }

export function parsePromise(x: unknown): PromiseFile {
  const f = x as PromiseFile;
  if (!f || f.schema_version !== 1 || !Array.isArray(f.laws)) throw new Error("promise.json: unexpected shape");
  return f;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2032-12" as "December 2032". */
export function monthText(ym: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(ym);
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : "a date not yet set";
}

/** The plain line that says when the delivery is due, when the log holds no rows for the state yet. */
export function dueFallback(years: number[]): string {
  const a = years[0], b = years[years.length - 1];
  return `Actual permits for each year from ${a} to ${b} are added here when the Census Bureau publishes that year's annual building permit figures; the five-year total is complete once the ${b} figures are out. Nothing has been counted yet.`;
}
