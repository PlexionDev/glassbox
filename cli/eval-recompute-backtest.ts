/**
 * P0 evaluation contract: recompute the baseline back-test's scores from its saved forecasts only (no model run).
 *
 * What:   Reads a forecasts file written by cli/baseline-backtest.ts --eval-forecasts (one JSON line per scored
 *         county-origin "c" and state-origin "s": actuals, unrounded model and benchmark points and 80% ranges, the
 *         quantiles at the humming levels and the mid-rank PIT) and rebuilds, with the formulas of cli/baseline-backtest.ts
 *         and model/src/forecastEval.ts: the benchmark table's `all`, `by_origin`, `by_type` and `statewide` blocks and the humming
 *         rows' `cells` and `state_rows`. pipeline/eval_recompute.py compares them with the committed files.
 * Why:    Every reported score must recompute from saved forecasts (docs/MODEL-V2-SPEC.md P0; validation/eval_contract.json).
 * Usage:  node cli/eval-recompute-backtest.ts --forecasts data/eval/<test>/forecasts.jsonl.gz [--with-builder]
 *         (prints JSON to stdout)
 */

import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { gunzipSync } from "node:zlib";
import { clusterBootstrapCI, clusteredMean, intervalScoreLog, logError, pinballLog, quantile, verdict } from "../model/index.ts";

const { values } = parseArgs({ options: { forecasts: { type: "string" }, "with-builder": { type: "boolean", default: false } } });
if (!values.forecasts) throw new Error("--forecasts <file> is required");

const H = 5, REPS = 2000;
const LEVELS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9];
const FORECASTERS = ["model", "avg5", "last3", "last1", "drift", "trend10", ...(values["with-builder"] ? ["builder"] : [])];
const BENCHMARKS = FORECASTERS.filter((f) => f !== "model");
// cli/baseline-backtest.ts helpers (same definitions)
const med = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)]! : NaN; };
const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN);
const r3 = (x: number) => (Number.isFinite(x) ? +x.toFixed(3) : null);
const r4 = (x: number) => (Number.isFinite(x) ? +x.toFixed(4) : null);
const r3h = (x: number) => Math.round(x * 1000) / 1000;

type Grid = { lo: number[]; hi: number[]; q10: number; q25: number; q50: number; q75: number; q90: number; pit: number };
type C = { k: "c"; o: number; g: string; s: string; t: string; a: number; ya: number[]; scale: number; pt: Record<string, number>; lo: Record<string, number>; hi: Record<string, number>; tot: Grid; h: Grid[] };
type S = { k: "s"; o: number; s: string; a: number; ya: number[]; counties: number; p10: number; p50: number; p90: number; pt: Record<string, number>; tot: Grid; h: Grid[] };
const recs = gunzipSync(readFileSync(values.forecasts)).toString("utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l) as C | S);
const rows = recs.filter((r): r is C => r.k === "c");
const states = recs.filter((r): r is S => r.k === "s");

// ---- benchmark table blocks (cli/baseline-backtest.ts summarize/compare)
const compare = (rs: C[], score: (r: C, f: string) => number | null, b: string) => {
  const ok = rs.filter((r) => score(r, b) !== null && score(r, "model") !== null);
  if (ok.length < 2) return null;
  const d = ok.map((r) => score(r, b)! - score(r, "model")!), g = ok.map((r) => r.s);
  const m = clusteredMean(d, g), ci = clusterBootstrapCI(d, g, REPS, 58);
  return { benchmark_minus_model: r4(m.mean), se_clustered_by_state: r4(m.se), states: m.clusters, n: m.n, bootstrap_ci95: [r4(ci[0]), r4(ci[1])], verdict: verdict(m, ci) };
};
const absErr = (r: C, f: string) => Math.abs(logError(r.a, r.pt[f]!));
const isc = (r: C, f: string) => (r.lo[f] === undefined ? null : intervalScoreLog(r.a, r.lo[f]!, r.hi[f]!));
const summarize = (rs: C[]) => ({
  counties: rs.length, states: new Set(rs.map((r) => r.s)).size, mase_counties: rs.filter((r) => r.scale > 0).length,
  forecasters: Object.fromEntries(FORECASTERS.map((f) => {
    const e = rs.map((r) => logError(r.a, r.pt[f]!));
    const mase = rs.filter((r) => r.scale > 0).map((r) => Math.abs(r.a - r.pt[f]!) / (H * r.scale));
    const withI = rs.filter((r) => r.lo[f] !== undefined);
    const cov = withI.map((r) => (r.a >= r.lo[f]! && r.a <= r.hi[f]! ? 1 : 0));
    const covSe = withI.length > 1 ? clusteredMean(cov, withI.map((r) => r.s)).se : NaN;
    return [f, {
      mean_abs_log_error: r3(avg(e.map(Math.abs))), median_abs_log_error: r3(med(e.map(Math.abs))), bias_median_signed: r3(med(e)),
      mase_mean: r3(avg(mase)), mase_median: r3(med(mase)),
      ...(withI.length ? {
        interval_score_80: r3(avg(withI.map((r) => isc(r, f)!))),
        pinball_p10_p50_p90: r3(avg(withI.map((r) => (pinballLog(r.a, r.lo[f]!, 0.1) + pinballLog(r.a, r.pt[f]!, 0.5) + pinballLog(r.a, r.hi[f]!, 0.9)) / 3))),
        coverage_80: r3(avg(cov)), coverage_80_se_by_state: r3(covSe),
      } : { interval_score_80: null, pinball_p10_p50_p90: null, coverage_80: null }),
    }];
  })),
  vs_model: Object.fromEntries(BENCHMARKS.map((b) => [b, { mean_abs_log_error: compare(rs, (r, f) => absErr(r, f), b), interval_score_80: compare(rs, isc, b) }])),
});
const origins = [...new Set(rows.map((r) => r.o))].sort((a, b) => a - b);
const statewide = {
  states: states.length,
  median_abs_log_error: Object.fromEntries(FORECASTERS.map((f) => [f, r3(med(states.map((r) => Math.abs(logError(r.a, r.pt[f]!)))))])),
  coverage_80: r3(avg(states.map((r) => (r.a >= r.p10 && r.a <= r.p90 ? 1 : 0)))),
  coverage_80_by_origin: Object.fromEntries(origins.map((o) => [o, r3(avg(states.filter((r) => r.o === o).map((r) => (r.a >= r.p10 && r.a <= r.p90 ? 1 : 0))))])),
  bias_median_signed: r3(med(states.map((r) => logError(r.a, r.p50)))),
};

// ---- humming cells (cli/baseline-backtest.ts evalDraws/addCell, from the saved quantiles and PIT)
type Cell = { n: number; hits: number[]; hist: number[]; w80: number[]; w50: number[]; r80: number[]; r50: number[]; folds: Set<string>; clusters: Map<string, number[]> };
const cells = new Map<string, Cell>();
const addCell = (key: string, state: string, origin: number, a: number, q: Grid) => {
  const c = cells.get(key) ?? cells.set(key, { n: 0, hits: LEVELS.map(() => 0), hist: Array(10).fill(0), w80: [], w50: [], r80: [], r50: [], folds: new Set(), clusters: new Map() }).get(key)!;
  const hits = LEVELS.map((_, k) => (a >= q.lo[k]! && a <= q.hi[k]! ? 1 : 0));
  const p50 = Math.max(1, q.q50);
  const bin = Math.min(9, Math.floor(q.pit * 10));
  const cl = c.clusters.get(state) ?? c.clusters.set(state, Array(1 + LEVELS.length + 10).fill(0)).get(state)!;
  c.n++; cl[0]!++;
  hits.forEach((h, k) => { c.hits[k]! += h; cl[1 + k]! += h; });
  c.hist[bin]!++; cl[1 + LEVELS.length + bin]!++;
  c.w80.push(q.q90 - q.q10); c.w50.push(q.q75 - q.q25); c.r80.push((q.q90 - q.q10) / p50); c.r50.push((q.q75 - q.q25) / p50);
  c.folds.add(`${state}|${origin}`);
};
for (const r of recs) {
  if (r.k === "c") {
    for (const key of ["county|total|all", `county|total|type=${r.t}`, `county|total|origin=${r.o}`]) addCell(key, r.s, r.o, r.a, r.tot);
    for (let h = 0; h < H; h++) addCell(`county|h${h + 1}|all`, r.s, r.o, r.ya[h]!, r.h[h]!);
  } else {
    for (const key of ["state|total|all", `state|total|origin=${r.o}`]) addCell(key, r.s, r.o, r.a, r.tot);
    for (let h = 0; h < H; h++) addCell(`state|h${h + 1}|all`, r.s, r.o, r.ya[h]!, r.h[h]!);
  }
}
const medOf = (xs: number[]) => r3h(quantile(Float64Array.from(xs).sort(), 0.5));
const humming = {
  levels: LEVELS,
  cells: Object.fromEntries([...cells].sort((a, b) => a[0].localeCompare(b[0])).map(([k, c]) => [k, {
    n: c.n, folds: c.folds.size, coverage: c.hits.map((h) => r3h(h / c.n)), pit_hist: c.hist,
    median_width_abs: { 50: medOf(c.w50), 80: medOf(c.w80) }, median_width_rel: { 50: medOf(c.r50), 80: medOf(c.r80) },
    clusters: Object.fromEntries([...c.clusters].sort((a, b) => a[0].localeCompare(b[0]))),
  }])),
  state_columns: ["o", "s", "a", "p10", "p50", "p90", ...BENCHMARKS],
  state_rows: states.map((r) => [r.o, r.s, r.a, r3h(r.p10), r3h(r.p50), r3h(r.p90), ...BENCHMARKS.map((b) => r3h(r.pt[b]!))]),
};

const by = (k: string) => summarize(rows.filter((r) => r.t === k));
console.log(JSON.stringify({ forecasts: { county_origins: rows.length, state_origins: states.length },
  benchmarks: { all: summarize(rows), by_origin: Object.fromEntries(origins.map((o) => [o, summarize(rows.filter((r) => r.o === o))])),
    by_type: { rural: by("rural"), suburban: by("suburban"), urban: by("urban") }, statewide }, humming }));
