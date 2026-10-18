/**
 * State answer bundle: the contract for the guided answer, scenario comparison, Show the math and
 * editable assumptions, plus the pure helpers that turn it into on-screen text.
 *
 * What: types for app/public/bundles/<abbr>/answers.json (written by app/scripts/build-bundles.ts from
 *       committed-format run JSON, outputs/app-runs/), and helpers: chance of exceeding a threshold from
 *       the run's quantile grid, the range-width confidence label, the guided-answer sentence and the
 *       "why" line.
 * Why:  every number on screen comes from one run and carries its run ID and command (CLAUDE.md §18).
 *       The helpers compute nothing new from the model: they read quantiles the run already wrote.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { formatCount } from "./stats.ts";

export const ANSWERS_SCHEMA_MAJOR = 0;

/** Economic conditions (D-169). A run that has no economy block offers "typical" only. */
export type Economy = "typical" | "expansion" | "downturn";
export const ECONOMIES: readonly Economy[] = ["typical", "expansion", "downturn"];
export const ECONOMY_LABEL: Record<Economy, string> = { typical: "Typical", expansion: "Expansion", downturn: "Downturn" };
export const ECONOMY_FRAMING = "Compares policies under a chosen economy; it does not forecast the cycle.";

export interface Quant {
  p10: number;
  p50: number;
  p90: number;
  /** p05 … p95 in steps of 5, when the run wrote them. */
  quantiles?: Record<string, number>;
}

export interface DataVersion {
  source: string;
  version: string;
  fetched_at?: string;
  table_sha256?: string;
}

/** Reproduce block of one run (CLAUDE.md §18 item 3). */
export interface RunRef {
  run_id: string;
  command: string;
  model_code_sha256: string;
  assumptions_versions: string[];
  data_mode: string;
  data_versions: DataVersion[];
  /** SHA-256 of the run JSON the bundle was built from. */
  run_json_sha256: string;
  draws: number | null;
  sensitivity_draws: number | null;
}

/** A figure reported on its own line, never added to the headline. */
export interface SeparateLine {
  id: string;
  label: string;
  five_year: Quant;
  note: string;
  /** Its own calculation chain for Show the math. */
  steps: MathStep[];
}

export interface MathStep {
  label: string;
  value: string;
  /** Where the value comes from: an assumption id, a data source, or a run field. */
  source?: string;
}

/** One row of the precomputed sensitivity panel (tornado), from the same run. */
export interface AssumptionRow {
  id: string;
  label: string;
  /** Evidence label: sourced / derived / judgment / rule / setting. */
  evidence: string;
  low_value: number;
  high_value: number;
  result_at_low: number;
  result_at_high: number;
  swing: number;
  /** Approximate share of the result's variance (squared correlation), when the run wrote it. */
  variance_share?: number;
}

export interface LiteratureBenchmark {
  /** Always "literature benchmark" on screen. */
  label: string;
  status: string;
  reason?: string;
  evidence_grade?: Record<string, string>;
  rent_change_pct?: Quant;
  value_change_pct?: Quant;
  reading?: string;
}

export interface Choice {
  id: string;
  kind: "bill" | "reform";
  label: string;
  description: string;
  /** Key into AnswersFile.runs. */
  run: string;
  scenario: string;
  measure: string;
  /** Headline counts the cost channel only (single-stair, D-126). */
  cost_only: boolean;
  /** Five-year increment over current law, per economy present in the run. */
  conditions: Partial<Record<Economy, { five_year: Quant; baseline_five_year: Quant }>>;
  by_year: Quant[];
  separate_lines: SeparateLine[];
  assumptions: AssumptionRow[];
  /** When the panel was computed on a different basis than the headline (e.g. without a bill overlay), what that basis is. */
  sensitivity_basis: string | null;
  /** The run's decisive-assumption panel: the median with that assumption pinned at listed values. */
  decisive: { assumption: string; why_decisive: string; pins: Record<string, number> } | null;
  math: { equation: string; steps: MathStep[]; notes: string[] };
  top_counties: { name: string; five_year: Quant }[];
  literature: LiteratureBenchmark | null;
  limits: string[];
}

export interface AnswersFile {
  schema_version: string;
  fixture: false;
  state: string;
  state_abbr: string;
  state_fips: string;
  created: string;
  forecast_years: number[];
  outcome: string;
  economies_available: Economy[];
  economy_note: string;
  runs: Record<string, RunRef>;
  context: {
    baseline_five_year: Quant;
    manufactured_placed_five_year: Quant | null;
    manufactured_steps: MathStep[];
    manufactured_note: string | null;
  };
  choices: Choice[];
  limits: string[];
  /** Folder of the district bundle (contract.ts), when the state has one. */
  districts: string | null;
}

export interface StateIndex {
  states: { abbr: string; name: string; fips: string; folder: string; districts: boolean }[];
}

// ---------------------------------------------------------------- helpers

/** Probability that the outcome exceeds x, read from the run's quantile grid (linear between grid points). */
export function chanceAbove(q: Quant, x: number): { p: number; bound: "exact" | "above" | "below" } {
  const grid: [number, number][] = Object.entries(q.quantiles ?? { p10: q.p10, p50: q.p50, p90: q.p90 })
    .map(([k, v]) => [Number(k.slice(1)) / 100, v] as [number, number])
    .filter(([p]) => Number.isFinite(p))
    .sort((a, b) => a[0] - b[0]);
  const first = grid[0]!, last = grid[grid.length - 1]!;
  if (x < first[1]) return { p: 1 - first[0], bound: "above" };
  if (x >= last[1]) return { p: 1 - last[0], bound: "below" };
  for (let i = 1; i < grid.length; i++) {
    const [pa, va] = grid[i - 1]!, [pb, vb] = grid[i]!;
    if (x < vb) {
      const t = vb === va ? 0 : (x - va) / (vb - va);
      return { p: 1 - (pa + t * (pb - pa)), bound: "exact" };
    }
  }
  return { p: 1 - last[0], bound: "below" };
}

/** "over 95%", "under 5%" or "about 70%" (nearest 5 points). */
export function formatChance(c: { p: number; bound: "exact" | "above" | "below" }): string {
  const pct = Math.round(c.p * 100);
  if (c.bound === "above") return `over ${pct}%`;
  if (c.bound === "below") return `under ${pct}%`;
  return `about ${Math.min(95, Math.max(5, Math.round(c.p * 20) * 5))}%`;
}

/** Threshold for the odds line: 1% of the homes likely permitted under current law (display rule). */
export function oddsThreshold(baseline: Quant): number {
  return Math.round(baseline.p50 * 0.01);
}

export type ConfidenceLevel = "higher" | "medium" | "low";
/**
 * Confidence label (display rule, stated on screen): the ratio of the 80% range's high end to its low end.
 * Up to 1.5 = higher, up to 3 = medium, above 3 (or a low end at zero) = low.
 */
export function confidence(q: Quant): { level: ConfidenceLevel; ratio: number | null; reason: string } {
  if (q.p10 <= 0) return { level: "low", ratio: null, reason: "the low end of the 80% range is zero" };
  const ratio = q.p90 / q.p10;
  const level: ConfidenceLevel = ratio <= 1.5 ? "higher" : ratio <= 3 ? "medium" : "low";
  return { level, ratio, reason: `the high end of the 80% range is ${ratio.toFixed(1)} times its low end` };
}

export function periodLabel(years: number[]): string {
  return years.length ? `${years[0]}–${years[years.length - 1]}` : "the five years";
}

export function quantFor(c: Choice, e: Economy): { five_year: Quant; baseline_five_year: Quant } | null {
  return c.conditions[e] ?? null;
}

/** A sentence as text and figures; each figure links to Show the math on screen. */
export type Part = string | { figure: string; label: string };
export const partsText = (ps: Part[]): string => ps.map((p) => (typeof p === "string" ? p : p.figure)).join("");

/** The guided answer in one sentence: range first, median, baseline in the same sentence, economy named. */
export function answerParts(a: AnswersFile, c: Choice, e: Economy): Part[] | null {
  const r = quantFor(c, e);
  if (!r) return null;
  const q = r.five_year;
  const what = c.cost_only ? "Additional homes likely to be permitted from the cost saving alone" : "Additional homes likely to be permitted";
  const under = c.kind === "bill" ? `${a.state} ${c.label}` : `the ${lowerFirst(c.label)} in ${a.state}`;
  return [
    `${what} over ${periodLabel(a.forecast_years)} under ${under}, relative to current law: 80% range `,
    { figure: formatCount(q.p10), label: "low end of the 80% range (P10)" }, " to ", { figure: formatCount(q.p90), label: "high end of the 80% range (P90)" },
    ", median ", { figure: formatCount(q.p50), label: "median (P50)" },
    `, under ${ECONOMY_LABEL[e].toLowerCase()} economic conditions.`,
  ];
}

export function answerSentence(a: AnswersFile, c: Choice, e: Economy): string | null {
  const p = answerParts(a, c, e);
  return p ? partsText(p) : null;
}

export function oddsSentence(c: Choice, e: Economy): string | null {
  const r = quantFor(c, e);
  if (!r) return null;
  const t = oddsThreshold(r.baseline_five_year);
  return `Chance of more than ${formatCount(t)} additional homes (1% of the ${formatCount(r.baseline_five_year.p50)} likely permitted under current law): ${formatChance(chanceAbove(r.five_year, t))}.`;
}

export function confidenceSentence(c: Choice, e: Economy): string | null {
  const r = quantFor(c, e);
  if (!r) return null;
  const k = confidence(r.five_year);
  return `Confidence: ${k.level}, because ${k.reason}.`;
}

/** The "why" line: the assumption with the largest swing in the precomputed panel. */
export function whyLine(c: Choice): string | null {
  const top = [...c.assumptions].sort((x, y) => y.swing - x.swing)[0];
  if (!top) return c.decisive ? `Why: ${c.decisive.why_decisive}.` : null;
  const basis = c.sensitivity_basis ? " (from a sensitivity panel computed without this bill's overlay)" : "";
  return `Why: the median moves most with ${lowerFirst(top.label)} (${top.evidence}); with it at the low end of its range the median is ${formatCount(top.result_at_low)}, at the high end ${formatCount(top.result_at_high)}${basis}.`;
}

function lowerFirst(s: string): string {
  return /^[A-Z][a-z]/.test(s) ? s[0]!.toLowerCase() + s.slice(1) : s;
}

/** Show-the-math steps for the figures the app derives from the run's quantiles (odds, confidence). */
export function derivedSteps(c: Choice, e: Economy): MathStep[] {
  const r = quantFor(c, e);
  if (!r) return [];
  const t = oddsThreshold(r.baseline_five_year);
  const ch = chanceAbove(r.five_year, t);
  const k = confidence(r.five_year);
  return [
    { label: "Odds threshold: 1% of the current-law median (display rule)", value: `1% × ${formatCount(r.baseline_five_year.p50)} = ${formatCount(t)}`, source: "baseline.five_year_total.p50" },
    { label: "Chance of more than the threshold", value: `${formatChance(ch)}, read from the 5th–95th percentile grid of the result with straight-line steps between grid points${ch.bound === "exact" ? "" : "; beyond the grid only a bound is given"}`, source: "increment_vs_baseline.five_year_total.quantiles" },
    { label: "Confidence label (display rule: high end ÷ low end of the 80% range; up to 1.5 higher, up to 3 medium, above 3 low)", value: k.ratio === null ? `low (${k.reason})` : `${formatCount(r.five_year.p90)} ÷ ${formatCount(r.five_year.p10)} = ${k.ratio.toFixed(2)} → ${k.level}` },
  ];
}

export function reproduceLine(r: RunRef): string {
  return `Run ${r.run_id}: ${r.command}`;
}

/** Light structural check of an answers file; throws with a reason. */
export function parseAnswers(raw: unknown): AnswersFile {
  const o = raw as Partial<AnswersFile> | null;
  if (!o || typeof o !== "object") throw new Error("answers: not an object");
  const major = Number(String(o.schema_version ?? "").split(".")[0]);
  if (major !== ANSWERS_SCHEMA_MAJOR) throw new Error(`answers: schema ${String(o.schema_version)} is not supported`);
  if (!Array.isArray(o.choices) || o.choices.length === 0) throw new Error("answers: no choices");
  if (!o.runs || typeof o.runs !== "object") throw new Error("answers: no runs");
  for (const c of o.choices) {
    if (!o.runs[c.run]) throw new Error(`answers: choice ${c.id} names run ${c.run}, which is not listed`);
    if (!c.conditions?.typical) throw new Error(`answers: choice ${c.id} has no typical-economy result`);
    const q = c.conditions.typical.five_year;
    if (!(q.p10 <= q.p50 && q.p50 <= q.p90)) throw new Error(`answers: choice ${c.id} has P10 > P50 or P50 > P90`);
  }
  if (!o.economies_available?.includes("typical")) throw new Error("answers: typical economy missing");
  return o as AnswersFile;
}
