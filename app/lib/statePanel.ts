/**
 * State panels (D-353; win plan N1 shown, N4; W4, W8): the contract for app/public/bundles/<abbr>/state_panel.json
 * (app/scripts/build-state-panels.ts) and the pure helpers the state page uses to put it on screen.
 *
 * What: the current-law baseline panel (state, counties and districts, five years and by year, and the state laws
 *       already in the baseline with their own effect lines) and the data panel (per input: available, used, missing
 *       and how each gap was filled). Every figure is read as stored with its run and JSON Pointer; the helpers only
 *       format, sort and look up. Missing values stay null and read "not available".
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { formatCount } from "./stats.ts";

export type Q = [number, number, number];
export interface PanelCite { run?: string; file?: string; ptr: string; q: Q }
export interface PanelCount { n: number; of: number; ptr: string; field: string; values: string[] }
export type Filled = "measured" | "borrowed" | "assumed" | "not filled";
export interface DataRow { id: string; input: string; available: string; used: string; missing: string; filled: string; how: string; counts?: Record<string, PanelCount> }
export interface LawLine { law: string; citation: string; status: string; clause?: string; effect_label: string; effect: PanelCite | null; in_trend: string; reach?: string }
export interface AreaLine { five_year: PanelCite; by_year: PanelCite[] }
export interface StatePanelFile {
  schema_version: string; decision: string; state: string; abbr: string; fips: string; about: string;
  runs: Record<string, { path: string; run_id: string; sha256: string; model_code_sha256: string; command: string }>;
  data_mode: { mode: "full" | "thin"; label: string; rule: string; measured_lots: PanelCount; confidence: string;
    /** D-432: the measured-lots count in plain words, saying which counties it counts (the fitted ones) and why the rest are not fitted. */
    counted: string;
    counties: { state: number; fitted: number; missing_year: string[]; no_permit_rows: string[]; source: string } };
  baseline: { years: number[]; state: AreaLine; counties: ({ geoid: string; name: string } & AreaLine)[];
    districts: { house: ({ district: string } & AreaLine)[]; senate: ({ district: string } & AreaLine)[] }; note: string };
  laws: LawLine[]; laws_note: string; data_panel: DataRow[]; ranges_note: string;
  /** D-360: what the single-family-only zoning share is in this state's run (assumed, borrowed or measured). */
  zoning_note?: string;
}

export const NOT_AVAILABLE = "no figure";
/** The states the state page lists: those whose bundle folder has a state panel (D-353). */
export const PANEL_STATES = ["IN", "KS", "OK", "NH"] as const;

export function parseStatePanel(x: unknown): StatePanelFile {
  const p = x as StatePanelFile;
  if (!p || typeof p !== "object" || p.schema_version?.split(".")[0] !== "0" || !p.baseline?.state?.five_year || !Array.isArray(p.data_panel)) throw new Error("state_panel.json: not a state panel (schema 0.x)");
  for (const c of [p.baseline.state.five_year, ...p.baseline.state.by_year]) if (!(c.q[0] <= c.q[1] && c.q[1] <= c.q[2])) throw new Error(`state_panel.json: range out of order at ${c.ptr}`);
  return p;
}

/** "26,678 homes (80% range 21,278 to 37,232)", or "not available". */
export function rangeText(c: PanelCite | null | undefined): string {
  if (!c) return NOT_AVAILABLE;
  return `${formatCount(c.q[1])} homes (80% range ${formatCount(c.q[0])} to ${formatCount(c.q[2])})`;
}
/** Where a figure comes from, for its hover and the sources line. */
export function citeText(p: StatePanelFile, c: PanelCite | null | undefined): string {
  if (!c) return "";
  if (c.file) return `${c.file}#${c.ptr}`;
  const r = c.run ? p.runs[c.run] : undefined;
  return r ? `run ${r.run_id} (${r.path}), ${c.ptr}` : c.ptr;
}
/** Counties by their five-year median, largest first (ties by name). */
export function rankedCounties(p: StatePanelFile): StatePanelFile["baseline"]["counties"] {
  return [...p.baseline.counties].sort((a, b) => b.five_year.q[1] - a.five_year.q[1] || a.name.localeCompare(b.name));
}
/**
 * D-480: the panel sentences as shown, with the withdrawn confidence words put plainly (bundles built before D-480
 * still carry "Low confidence for every lot-based scenario" and "; low confidence."; app/scripts/build-state-panels.ts
 * now writes these same words, so a rebuilt bundle passes through unchanged).
 */
export const THIN_LOTS = "Every lot-based scenario is built on statewide averages:";
export function panelPlain(s: string): string {
  return s.replace(/^Low confidence for every lot-based scenario:/, THIN_LOTS).replace(/; low confidence\.$/, "; a rough figure.");
}
export function filledClass(f: string): string {
  return f.split(",")[0]!.trim().replace(/\s+/g, "-");
}
