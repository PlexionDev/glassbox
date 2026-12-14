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
  // D-480 (coordinator, judging panel): what the back-tests measured for each level of range, beside every range
  hum: "validation/humming.json",
  // D-480 (coordinator): the fee benchmark's implied construction response per 1% cost cut, as the published run states it
  run: "docs/generated/runs/pa.json",
  e189: "validation/accuracy/e189_result.json",
  // D-458: no figure from validation/e200/ (the bust-year widening is left out of model version 6)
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
  // D-480: the measured hit rate of the published ranges by level, from committed, published validation results: state and
  // county five-year ranges on the rolling-origin back-test (humming criterion 1, the gating rows), counties that permit
  // fewer than 20 homes in the five years before (E-188 size band 1, years one to five) and counties so far this year (E-189)
  state_all_5y: { src: "hum", ptr: "/criteria/0/rows/12/coverage_80", rule: "pct", dp: 1 },
  // lane f6/headline: the same state ranges over all eight start years 2010 to 2019 (the figure docs/REPLICATION.md shows),
  // where the ranges of 2010 to 2014 used later outcomes; shown beside the origin-safe figure so the two are not confused
  state_all_origins_5y: { src: "hum", ptr: "/criteria/0/rows/22/coverage_80", rule: "pct", dp: 1 },
  county_all_5y: { src: "hum", ptr: "/criteria/0/rows/0/coverage_80", rule: "pct", dp: 1 },
  county_small_y1_5: { src: "e188", ptr: "/by_size_band/y1_5/1/freeze3/coverage_80", rule: "pct", dp: 1 },
  county_this_year: { src: "e189", ptr: "/county/arms/freeze3/coverage80", rule: "pct", dp: 1 },
  // D-480: the published figure is the median over the draws (D-230), with its 80% range; the lever panel reads these
  fee_response_p10: { src: "run", ptr: "/scenarios/4/implied_output_response_per_1pct_cost_cut/p10", rule: "dp2", dp: 2 },
  fee_response_p50: { src: "run", ptr: "/scenarios/4/implied_output_response_per_1pct_cost_cut/p50", rule: "dp2", dp: 2 },
  // D-535: counts and the remaining rows behind the calm-and-bust table (app/lib/rangeHold.ts); results already on record
  n_state_all_5y: { src: "hum", ptr: "/criteria/0/rows/12/n_obs", rule: "int" },
  states_state_all_5y: { src: "hum", ptr: "/criteria/0/rows/12/n_independent_cases", rule: "int" },
  n_county_all_5y: { src: "hum", ptr: "/criteria/0/rows/0/n_obs", rule: "int" },
  n_state_all_origins_5y: { src: "hum", ptr: "/criteria/0/rows/22/n_obs", rule: "int" },
  county_all_origins_5y: { src: "hum", ptr: "/criteria/0/rows/21/coverage_80", rule: "pct", dp: 1 },
  n_county_all_origins_5y: { src: "hum", ptr: "/criteria/0/rows/21/n_obs", rule: "int" },
  n_bust_state_y1_5: { src: "e188", ptr: "/humming_criteria/y1_5/freeze3/1_calibration/state/rows", rule: "int" },
  states_bust_y1_5: { src: "e188", ptr: "/humming_criteria/y1_5/freeze3/1_calibration/state/clusters", rule: "int" },
  n_bust_state_y2_6: { src: "e188", ptr: "/humming_criteria/y2_6/freeze3/1_calibration/state/rows", rule: "int" },
  n_bust_county_y1_5: { src: "e188", ptr: "/humming_criteria/y1_5/freeze3/1_calibration/county/rows", rule: "int" },
  n_bust_county_y2_6: { src: "e188", ptr: "/humming_criteria/y2_6/freeze3/1_calibration/county/rows", rule: "int" },
  fee_response_p90: { src: "run", ptr: "/scenarios/4/implied_output_response_per_1pct_cost_cut/p90", rule: "dp2", dp: 2 },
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
  if (rule === "dp2") return v.toFixed(2);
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
    figures[id] = { src: s.src, ptr: s.ptr, rule: s.rule, ...(s.dp !== undefined ? { dp: s.dp } : {}), text: shown(v, s.rule, s.dp), value: v };
  }
  return {
    schema_version: "0.1", decision: "D-360",
    about: "Figures shown beside ranges that no other bundle carries (app/scripts/build-display-figures.ts): each copied from a committed record with its JSON Pointer and rounding rule, checked by the Rules Gate's number check.",
    sources, figures,
  };
}

/** The widened (E-200) figures are written only with the widened ranges they describe, which the published bundles do not carry yet. */
export const WIDENED_ONLY = /^(?:widened_|state_fast_|state_other_)/;

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildDisplayFigures();
  if (!process.argv.includes("--widened")) {
    for (const id of Object.keys(doc.figures)) if (WIDENED_ONLY.test(id)) delete doc.figures[id];
    delete doc.sources["e200"];
  }
  writeFileSync(join(ROOT, "app", "public", "bundles", "display_figures.json"), JSON.stringify(doc) + "\n");
  console.log(`wrote app/public/bundles/display_figures.json: ${Object.keys(doc.figures).length} figures`);
}
