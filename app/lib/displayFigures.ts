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

import { stateCoverageText } from "./plain.ts";
import type { Backtests } from "./knownFacts.ts";

export interface DisplayFigure { src: string; ptr: string; rule: "int" | "sig2" | "pct" | "dp2"; dp?: number; text: string; value?: number }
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
 * unseen cases, and it ran low on four of the five cases checked; worked out on the earlier model version) and the held
 * re-tuned rate (run on the benchmark, so beside a bill it is context; rerun on the current model version, D-431). Each
 * note says which model version its figure is on. Null where none applies.
 */
export function lowerEstimates(f: DisplayFiguresFile | null, state: "PA" | "NH", policy: string): LowerEstimate[] | null {
  if (!f) return null;
  const census = state === "PA" ? (policy === "hb2185" ? "census_basis_pa_hb2185" : policy === "middle" ? "census_basis_pa_middle" : null) : policy === "middle" ? "census_basis_nh_middle" : null;
  const retuned = (policy === "hb2185" || policy === "middle") ? (state === "PA" ? "retuned_pa_middle" : policy === "middle" ? "retuned_nh_middle" : null) : null;
  if (!census || !retuned || !f.figures[census] || !f.figures[retuned]) return null;
  return [
    { label: "With a Census-basis uptake rate", text: `near ${f.figures[census]!.text}`, cite: cite(f, census),
      note: "worked out on the earlier model version and not rerun on the current one; untested on unseen cases; it ran low on most of the cases checked" },
    { label: "With the rate re-tuned to measured city outcomes", text: `about ${f.figures[retuned]!.text}`, cite: cite(f, retuned),
      note: policy === "hb2185" ? "held, not adopted; rerun on the current model version; run on the missing-middle benchmark, not on this bill, so it is context here" : "held, not adopted; rerun on the current model version" },
  ];
}

/** D-429: the Census-basis estimate for a missing-middle result (statewide), as a value for the range drawing. */
export interface CensusMark { value: number; text: string; cite: string; earlierMedian: string | null }
export function censusBasis(f: DisplayFiguresFile | null, state: string, policy: string): CensusMark | null {
  if (!f) return null;
  const id = state === "PA" ? (policy === "hb2185" ? "census_basis_pa_hb2185" : policy === "middle" ? "census_basis_pa_middle" : null) : state === "NH" && policy === "middle" ? "census_basis_nh_middle" : null;
  const x = id ? f.figures[id] : undefined;
  if (!id || !x) return null;
  const value = Number(x.text.replace(/,/g, ""));
  const em = f.figures[id.replace("census_basis_", "earlier_median_")];
  return Number.isFinite(value) ? { value, text: x.text, cite: cite(f, id), earlierMedian: em ? em.text : null } : null;
}

/**
 * D-429: the three things drawn for a missing-middle range, so the 80% range is not read as the whole uncertainty: the
 * range itself, the Census-basis estimate as a mark, and the band between that estimate and the median, where the
 * project reads the true effect as likely lying (the method's own doubt, which the simulated futures do not carry).
 * Positions are shares of the drawing's scale (0 to the larger of the range's high end and the mark). Plain words only.
 */
export function middleBand(q: [number, number, number], m: CensusMark, scaleMax = 0): { max: number; band: [number, number]; outside: boolean; lines: { range: string; mark: string; band: string } } {
  const [lo, mid, hi] = q;
  const max = Math.max(1, hi, m.value, scaleMax);
  const band: [number, number] = [Math.min(m.value, mid), Math.max(m.value, mid)];
  const outside = m.value < lo || m.value > hi;
  return {
    max, band, outside,
    lines: {
      range: "Bar: the 80% range of the simulated futures, with the median as a tick.",
      mark: `Diamond: the Census-basis estimate, near ${m.text} homes, the same calculation with a Census-basis uptake rate, worked out on the earlier model version${m.earlierMedian ? ` (whose median was ${m.earlierMedian})` : ""} and not rerun on the current one (untested on unseen cases; it ran low on most of the cases checked)${outside ? "; it lies outside the 80% range" : ""}.`,
      band: "Shaded band: from the Census-basis estimate to the median, where the project reads the true effect as likely lying. Because the estimate comes from the earlier version, read the band as the size of this doubt, not as exact edges. The 80% range shows only the spread of the simulated futures, not this doubt about the method, so it is not the whole uncertainty.",
    },
  };
}

/** D-441: the state ranges' measured back-test coverage by window and pace (wording in app/lib/plain.ts); null until
 *  the display bundle carries the figures. */
export function stateCoverage(f: DisplayFiguresFile | null): { text: string; cites: string[] } | null {
  const ids = ["state_fast_y1_5", "state_fast_y2_6", "state_other_y1_5", "state_other_y2_6"];
  if (!f || !ids.every((id) => f.figures[id])) return null;
  const share = (id: string) => { const m = /^(\d+(?:\.\d+)?)%$/.exec(f.figures[id]!.text.trim()); return m ? Number(m[1]) / 100 : null; };
  return { text: stateCoverageText((id) => f.figures[id]!.text, share), cites: ids.map((id) => cite(f, id)) };
}

/** The figure ids backtests() reads, by level and line. */
export const BACKTEST_IDS = {
  state: { all: "state_all_5y", bust1: "bust_state_y1_5", bust2: "bust_state_y2_6" },
  county: { all: "county_all_5y", bust1: "bust_county_y1_5", small: "county_small_y1_5", year: "county_this_year" },
} as const;
/**
 * D-480: what the back-tests measured for the published ranges, by level, for the track-record line beside every range
 * (state and county five-year ranges on the rolling-origin back-test, in back-tests that ran into a bust, for counties
 * that permit few homes, and counties so far this year). Null when the file lacks any of them, or when it carries the
 * widened ranges' figures (then these are the earlier, unwidened ranges', not the shown ranges').
 */
export function backtests(f: DisplayFiguresFile | null): Backtests | null {
  if (!f || f.figures["widened_state_y1_5"]) return null;
  const t = (id: string) => f.figures[id]?.text;
  const s = BACKTEST_IDS.state, c = BACKTEST_IDS.county;
  const ids = [...Object.values(s), ...Object.values(c)];
  if (!ids.every((id) => t(id))) return null;
  return {
    state: { all: t(s.all)!, bust1: t(s.bust1)!, bust2: t(s.bust2)! },
    county: { all: t(c.all)!, bust1: t(c.bust1)!, small: t(c.small)!, year: t(c.year)! },
  };
}

/** The bust-window coverage line beside a range (state ranges; county ranges in brackets). */
export function bustCoverage(f: DisplayFiguresFile | null): { text: string; cites: string[] } | null {
  if (!f) return null;
  const ids = ["bust_state_y1_5", "bust_state_y2_6", "bust_county_y1_5", "bust_county_y2_6"];
  if (!ids.every((id) => f.figures[id])) return null;
  // E-200 (D-441): with the widened ranges' in-sample figures in the bundle, the line says what the widening did
  const wideIds = ["widened_state_y1_5", "widened_state_y2_6", "widened_county_y1_5", "widened_county_y2_6"];
  const wide = wideIds.every((id) => f.figures[id]);
  const t = (id: string) => f.figures[id]!.text;
  return {
    text: wide
      ? `In back-tests whose windows ran into a bust, the earlier state 80% ranges held ${t("bust_state_y1_5")} of outcomes over years one to five and ${t("bust_state_y2_6")} over years two to six (county ranges ${t("bust_county_y1_5")} and ${t("bust_county_y2_6")}). The ranges shown are widened by rules fitted on those same back-tests, so on them they now hold ${t("widened_state_y1_5")} and ${t("widened_state_y2_6")} (county ${t("widened_county_y1_5")} and ${t("widened_county_y2_6")}); that is a fit to outcomes already seen, not a test. The ranges of the homes a reform adds are not checked against any real outcome.`
      : `In back-tests whose windows ran into a bust, state 80% ranges held ${t("bust_state_y1_5")} of outcomes over years one to five and ${t("bust_state_y2_6")} over years two to six (county ranges ${t("bust_county_y1_5")} and ${t("bust_county_y2_6")}), so in a period that runs into a bust these ranges are likely too narrow. On later start years the state ranges held more.`,
    cites: [...ids, ...(wide ? wideIds : [])].map((id) => cite(f, id)),
  };
}
