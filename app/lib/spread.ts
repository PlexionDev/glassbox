/**
 * "How much do the choices matter?" (D-542): the plain words for the spread section of the Methods and evidence page.
 * Reads app/public/bundles/spread.json, which app/scripts/build-spread.ts copies from the committed side analysis
 * (validation/spread/result.json). Nothing here computes a model figure; every number is copied.
 */

import { formatCount } from "./stats.ts";

export const SPREAD_TITLE = "How much do the choices matter?";
export const SPREAD_LEAD =
  "A careful analyst could have made some choices differently: how many years of history to fit, how the starting level is set, how far the ADU rate borrows from other places, which lots a bill reaches. " +
  "Each choice was written down, with its source, before any run; the model was then run every reasonable way (or a random sample of them), exactly as it ships. " +
  "Each dot in the chart is one way of running it; the dark line is the published figure.";
export const SPREAD_STATUS = "Each of the four bills died at the end of the 2025 to 2026 session; analyzed as a proposal.";
/** Coordinator's ruling (2026-12-12): shown under the two ADU bills; the result cards keep "likely high" unchanged. */
export const ADU_RECORD_SENTENCE =
  "The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed.";
export const ADU_BILLS = ["hb2186", "sb1346"];
export const SPREAD_PAGE = "docs/SPREAD.md";

export interface SpreadHeadline {
  id: string;
  name: string;
  label: string | null;
  published_p50: number;
  min: number | null;
  max: number | null;
  percentile: number | null;
  edge: "low" | "high" | null;
  representative: number;
  done: number;
  planned: number;
  failed: number;
}

/** One state's other reasonable ways of running its current-law baseline (the production run left out). */
export interface SpreadState { published_p50: number; min: number; max: number; runs: number; below_published: number }

export interface SpreadFile {
  schema_version: string;
  source: string;
  source_sha256: string;
  chart: string;
  page: string;
  headlines: SpreadHeadline[];
  states: { count: number; with_runs: number; edges: Record<string, string>; runs_done: number; runs_planned: number } | null;
  disclosures: string[];
  state_lines?: Record<string, SpreadState>;
}

export function parseSpread(x: unknown): SpreadFile {
  const f = x as SpreadFile;
  if (!f || !Array.isArray(f.headlines) || typeof f.source_sha256 !== "string") throw new Error("spread.json: not a spread file");
  return f;
}

const n = (x: number) => Math.round(x).toLocaleString("en-US");

/** One plain sentence per headline: where the published median sits among the reasonable ways of running it. */
export function spreadSentence(h: SpreadHeadline): string {
  const lead = `${h.name}${h.label ? ` (${h.label})` : ""}: published median ${n(h.published_p50)}.`;
  if (h.percentile === null || h.min === null || h.max === null || h.done < 2) return `${lead} Not enough runs finished yet to place it.`;
  const pc = Math.round(100 * h.percentile);
  const where = h.edge === "low" ? "at the low edge: most reasonable ways of running it give more"
    : h.edge === "high" ? "at the high edge: most reasonable ways of running it give less"
    : h.percentile < 0.2 ? "just inside the low edge: most reasonable ways of running it give more, so it sits near the bottom of the spread"
    : h.percentile > 0.8 ? "just inside the high edge: most reasonable ways of running it give less, so it sits near the top of the spread"
    : "inside the spread, not at an edge";
  const done = h.done < h.planned ? ` (${h.done} of ${h.planned} planned runs finished${h.failed ? `, ${h.failed} could not run` : ""})` : h.failed ? ` (${h.failed} could not run)` : "";
  return `${lead} Medians across the ways of running it go from ${n(h.min)} to ${n(h.max)}; the published figure is above about ${pc}% of them, ${where}${done}.`;
}

/** Coordinator's ruling (2026-12-13): the one sentence beside each state's current-law figure, from its own runs.
 * Split so the page can anchor X and Y to the spread record; stateSpreadSentence joins the parts. */
export function stateSpreadParts(s: SpreadState): [string, string, string, string, string] {
  const x = formatCount(s.min), y = formatCount(s.max);
  if (s.below_published === s.runs) return ["Other reasonable modelling choices all give a lower figure than this one, between ", x, " and ", y, "; read it as the high end."];
  if (s.below_published === 0) return ["Other reasonable modelling choices all give a higher figure than this one, between ", x, " and ", y, "; read it as the low end."];
  const where = 2 * s.below_published > s.runs ? "this figure is above most of them" : 2 * s.below_published < s.runs ? "this figure is below most of them" : "this figure sits in the middle of them";
  return ["Other reasonable modelling choices give between ", x, " and ", y, `; ${where}.`];
}

export function stateSpreadSentence(s: SpreadState): string {
  return stateSpreadParts(s).join("");
}

export const STATE_SPREAD_WHY = "Why the choices matter, and which ones pull the figure most (the starting level, and county ranges moved together):";
