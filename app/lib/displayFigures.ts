/**
 * Figures the workspace and the state pages show beside a range that are not in the answer, workspace or state-panel
 * bundles (D-360): the project's own lower estimates for missing middle, and how often state and county 80% ranges held
 * the outcome in back-tests whose windows ran into a bust. Contract for app/public/bundles/display_figures.json
 * (app/scripts/build-display-figures.ts) and the helpers that put it on screen.
 *
 * What: each figure is the text shown, the committed record it was read from (path and SHA-256), the JSON Pointer and the
 *       rounding rule; the Rules Gate's number check (tools/brief_check.py display_figures_problems) re-reads every one
 *       and fails on any difference. Nothing here is a model output of its own: each is a number the project already
 *       discloses in its records (the Census-basis sensitivity note, the held re-tuned alternative, the E-188 result).
 * Inputs/outputs: plain JSON values; no I/O.
 */

export interface DisplayFigure { src: string; ptr: string; rule: "int" | "sig2" | "pct"; dp?: number; text: string }
export interface DisplayFiguresFile {
  schema_version: string; decision: string; about: string;
  sources: Record<string, { path: string; sha256: string }>;
  figures: Record<string, DisplayFigure>;
}

export function parseDisplayFigures(x: unknown): DisplayFiguresFile {
  const d = x as DisplayFiguresFile;
  if (!d || typeof d !== "object" || d.schema_version?.split(".")[0] !== "0" || !d.figures || !d.sources) throw new Error("display_figures.json: not a display-figures file (schema 0.x)");
  return d;
}

/** One lower estimate shown beside a missing-middle range: what it is, the figure, where it comes from. */
export interface LowerEstimate { label: string; text: string; cite: string; note: string }
const cite = (f: DisplayFiguresFile, id: string) => { const x = f.figures[id]!; return `${f.sources[x.src]!.path}#${x.ptr}`; };

/**
 * The project's lower estimates for a missing-middle result (statewide only): the Census-basis uptake rate (untested on
 * unseen cases, and it ran low on four of the five cases checked) and the held re-tuned rate (run on the benchmark, so
 * beside a bill it is context). Null where none applies.
 */
export function lowerEstimates(f: DisplayFiguresFile | null, state: "PA" | "NH", policy: string): LowerEstimate[] | null {
  if (!f) return null;
  const census = state === "PA" ? (policy === "hb2185" ? "census_basis_pa_hb2185" : policy === "middle" ? "census_basis_pa_middle" : null) : policy === "middle" ? "census_basis_nh_middle" : null;
  const retuned = (policy === "hb2185" || policy === "middle") ? (state === "PA" ? "retuned_pa_middle" : policy === "middle" ? "retuned_nh_middle" : null) : null;
  if (!census || !retuned || !f.figures[census] || !f.figures[retuned]) return null;
  return [
    { label: "With a Census-basis uptake rate", text: `near ${f.figures[census]!.text}`, cite: cite(f, census),
      note: "untested on unseen cases; it ran low on most of the cases checked" },
    { label: "With the rate re-tuned to measured city outcomes", text: `about ${f.figures[retuned]!.text}`, cite: cite(f, retuned),
      note: policy === "hb2185" ? "held, not adopted; run on the missing-middle benchmark, not on this bill, so it is context here" : "held, not adopted" },
  ];
}

/** The bust-window coverage line beside a range (state ranges; county ranges in brackets). */
export function bustCoverage(f: DisplayFiguresFile | null): { text: string; cites: string[] } | null {
  if (!f) return null;
  const ids = ["bust_state_y1_5", "bust_state_y2_6", "bust_county_y1_5", "bust_county_y2_6"];
  if (!ids.every((id) => f.figures[id])) return null;
  const t = (id: string) => f.figures[id]!.text;
  return {
    text: `In back-tests whose windows ran into a bust, state 80% ranges held ${t("bust_state_y1_5")} of outcomes over years one to five and ${t("bust_state_y2_6")} over years two to six (county ranges ${t("bust_county_y1_5")} and ${t("bust_county_y2_6")}), so in a period that runs into a bust these ranges are likely too narrow. On later start years the state ranges held more.`,
    cites: ids.map((id) => cite(f, id)),
  };
}
