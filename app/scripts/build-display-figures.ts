/**
 * Builds app/public/bundles/display_figures.json (D-360): the figures shown beside a range that no other bundle carries.
 *
 * What: copies, never computes, from committed records the project already discloses:
 *         - the Census-basis sensitivity (validation/revision1/sensitivity.json, D-287): the "near" figures for
 *           Pennsylvania missing middle, HB 2185 and New Hampshire missing middle, as the record rounds them;
 *         - the held re-tuned alternative (E-074, D-228), rerun on the current model version (D-431): the missing-middle
 *           benchmark's central figure for each state, to two significant figures as everywhere else it is shown;
 *         - the bust-window coverage (validation/accuracy/e188_result.json, E-188, D-332): how often the published
 *           (freeze-3) state and county 80% ranges held the outcome over years one to five and two to six.
 *       Each figure keeps its source, JSON Pointer, rounding rule and the text shown; each source's SHA-256 is recorded.
 *       The Rules Gate's number check (tools/brief_check.py display_figures_problems) re-reads them all.
 * Run:  node app/scripts/build-display-figures.ts
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ROOT } from "./lever-grid.ts";
import type { DisplayFigure, DisplayFiguresFile } from "../lib/displayFigures.ts";

export const SOURCES = {
  sens: "validation/revision1/sensitivity.json",
  // D-431: E-074 rerun unchanged at the current model code (pipeline/e074_rerun.py), one run file per state
  e074pa: "validation/experiments/e074/rerun/run_42.json",
  e074nh: "validation/experiments/e074/rerun/run_33.json",
  e188: "validation/accuracy/e188_result.json",
  // E-200 (D-441): the same back-test rows after the widening (in-sample)
  e200: "validation/e200/calibration.json",
} as const;
type Src = keyof typeof SOURCES;
const SPEC: Record<string, { src: Src; ptr: string; rule: DisplayFigure["rule"]; dp?: number }> = {
  census_basis_pa_hb2185: { src: "sens", ptr: "/near/pa_hb2185", rule: "int" },
  census_basis_pa_middle: { src: "sens", ptr: "/near/pa_missing_middle", rule: "int" },
  census_basis_nh_middle: { src: "sens", ptr: "/near/nh_missing_middle", rule: "int" },
  // D-429: the median of the earlier model version each Census-basis figure was set beside (the same record), so the mark
  // can say which version it belongs to; the Census-basis rate was not rerun on the current model
  earlier_median_pa_hb2185: { src: "sens", ptr: "/frozen/pa_hb2185/p50", rule: "int" },
  earlier_median_pa_middle: { src: "sens", ptr: "/frozen/pa_missing_middle/p50", rule: "int" },
  earlier_median_nh_middle: { src: "sens", ptr: "/frozen/nh_missing_middle/p50", rule: "int" },
  retuned_pa_middle: { src: "e074pa", ptr: "/scenarios/1/increment_vs_baseline/five_year_total/p50", rule: "sig2" },
  retuned_nh_middle: { src: "e074nh", ptr: "/scenarios/1/increment_vs_baseline/five_year_total/p50", rule: "sig2" },
  bust_state_y1_5: { src: "e188", ptr: "/humming_criteria/y1_5/freeze3/1_calibration/state/coverage_80", rule: "pct", dp: 1 },
  bust_state_y2_6: { src: "e188", ptr: "/humming_criteria/y2_6/freeze3/1_calibration/state/coverage_80", rule: "pct", dp: 1 },
  bust_county_y1_5: { src: "e188", ptr: "/humming_criteria/y1_5/freeze3/1_calibration/county/coverage_80", rule: "pct", dp: 1 },
  bust_county_y2_6: { src: "e188", ptr: "/humming_criteria/y2_6/freeze3/1_calibration/county/coverage_80", rule: "pct", dp: 1 },
  widened_state_y1_5: { src: "e200", ptr: "/windows/h1_5/state/in_sample_production/coverage_80_after", rule: "pct", dp: 1 },
  widened_state_y2_6: { src: "e200", ptr: "/windows/h2_6/state/in_sample_production/coverage_80_after", rule: "pct", dp: 1 },
  widened_county_y1_5: { src: "e200", ptr: "/windows/h1_5/county/in_sample_production/coverage_80_after", rule: "pct", dp: 1 },
  widened_county_y2_6: { src: "e200", ptr: "/windows/h2_6/county/in_sample_production/coverage_80_after", rule: "pct", dp: 1 },
  // D-441 (coordinator ruling 1): the state ranges' measured back-test coverage by window and the state's pace at the start
  state_fast_y1_5: { src: "e200", ptr: "/windows/h1_5/state/by_cell/above/coverage_80_before", rule: "pct", dp: 1 },
  state_fast_y2_6: { src: "e200", ptr: "/windows/h2_6/state/by_cell/above/coverage_80_before", rule: "pct", dp: 1 },
  state_other_y1_5: { src: "e200", ptr: "/windows/h1_5/state/by_cell/all/coverage_80_before", rule: "pct", dp: 1 },
  state_other_y2_6: { src: "e200", ptr: "/windows/h2_6/state/by_cell/all/coverage_80_before", rule: "pct", dp: 1 },
};

export function at(doc: unknown, ptr: string): unknown {
  let x = doc as Record<string, unknown>;
  for (const t of ptr.split("/").slice(1)) {
    x = (x as Record<string, unknown>)?.[t.replace(/~1/g, "/").replace(/~0/g, "~")] as Record<string, unknown>;
    if (x === undefined) throw new Error(`pointer ${ptr} not found`);
  }
  return x;
}
/** The shown text under a rule: a whole number with separators, two significant figures, or a percent with dp decimals. */
export function shown(v: number, rule: DisplayFigure["rule"], dp = 0): string {
  if (rule === "int") return Math.round(v).toLocaleString("en-US");
  if (rule === "sig2") { const p = 10 ** (Math.floor(Math.log10(Math.abs(v))) - 1); return (Math.round(v / p) * p).toLocaleString("en-US"); }
  return `${(100 * v).toFixed(dp)}%`;
}

export function buildDisplayFigures(): DisplayFiguresFile {
  const sources: DisplayFiguresFile["sources"] = {};
  const docs: Partial<Record<Src, unknown>> = {};
  for (const [k, path] of Object.entries(SOURCES) as [Src, string][]) {
    const buf = readFileSync(join(ROOT, path));
    sources[k] = { path, sha256: createHash("sha256").update(buf).digest("hex") };
    docs[k] = JSON.parse(buf.toString("utf8"));
  }
  const figures: Record<string, DisplayFigure> = {};
  for (const [id, s] of Object.entries(SPEC)) {
    const v = at(docs[s.src], s.ptr);
    if (typeof v !== "number") throw new Error(`${id}: ${s.ptr} is not a number`);
    figures[id] = { src: s.src, ptr: s.ptr, rule: s.rule, ...(s.dp !== undefined ? { dp: s.dp } : {}), text: shown(v, s.rule, s.dp) };
  }
  return {
    schema_version: "0.1", decision: "D-360",
    about: "Figures shown beside ranges that no other bundle carries (app/scripts/build-display-figures.ts): each copied from a committed record with its JSON Pointer and rounding rule, checked by the Rules Gate's number check.",
    sources, figures,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildDisplayFigures();
  writeFileSync(join(ROOT, "app", "public", "bundles", "display_figures.json"), JSON.stringify(doc) + "\n");
  console.log(`wrote app/public/bundles/display_figures.json: ${Object.keys(doc.figures).length} figures`);
}
