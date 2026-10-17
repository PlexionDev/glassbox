/**
 * Paired comparison of two baseline back-test outputs (E-062): candidate model vs production model, county by county.
 *
 * What:   Both files must be cli/baseline-backtest.ts outputs with per-county rows (--rows yes) on the same origins
 *         and counties. For each county-origin in both, the paired difference candidate − production of the absolute
 *         log error of the five-year median, the 80% interval score on log(units + 1) (Gneiting & Raftery 2007) and
 *         the inside-the-80%-range indicator; mean with an SE clustered by state over all origins (as E-058) and a
 *         state-block bootstrap 95% CI. Run both back-tests with --row-decimals 3: rows rounded to whole units move
 *         small counties' coverage and interval score (by about 0.02 in coverage pooled).
 * Why:    E-062's rule asks whether the re-centred baseline worsens the interval score or coverage beyond one SE.
 * Usage:  node cli/compare-backtests.ts --production <file> --candidate <file> [--out <file>]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { clusterBootstrapCI, clusteredMean, intervalScoreLog, logError } from "../model/index.ts";

const { values } = parseArgs({ options: { production: { type: "string" }, candidate: { type: "string" }, out: { type: "string" } } });
type R = { o: number; g: string; s: string; t: string; a: number; m: number; p10: number; p90: number };
const load = (f: string) => {
  const j = JSON.parse(readFileSync(f, "utf8")) as { rows?: R[] };
  if (!j.rows) throw new Error(`${f}: no per-county rows (run the back-test with --rows yes)`);
  return new Map(j.rows.map((r) => [`${r.o}|${r.g}`, r]));
};
if (!values.production || !values.candidate) throw new Error("--production and --candidate are both required");
const P = load(values.production), C = load(values.candidate);
const keys = [...P.keys()].filter((k) => C.has(k));
if (keys.length !== P.size || keys.length !== C.size) throw new Error(`rows differ: production ${P.size}, candidate ${C.size}, shared ${keys.length}`);
for (const k of keys) if (P.get(k)!.a !== C.get(k)!.a || P.get(k)!.s !== C.get(k)!.s) throw new Error(`${k}: actual or state differs between the files (different data?)`);

const metrics: Record<string, (r: R) => number> = {
  abs_log_error: (r) => Math.abs(logError(r.a, r.m)),
  interval_score_80: (r) => intervalScoreLog(r.a, r.p10, r.p90),
  coverage_80: (r) => (r.a >= r.p10 && r.a <= r.p90 ? 1 : 0),
};
const r4 = (x: number) => +x.toFixed(4);
const out = Object.fromEntries(Object.entries(metrics).map(([name, f]) => {
  const d = keys.map((k) => f(C.get(k)!) - f(P.get(k)!)), g = keys.map((k) => P.get(k)!.s);
  const m = clusteredMean(d, g), ci = clusterBootstrapCI(d, g, 2000, 62);
  const mean = (rs: Map<string, R>) => keys.reduce((s, k) => s + f(rs.get(k)!), 0) / keys.length;
  return [name, { production: r4(mean(P)), candidate: r4(mean(C)), candidate_minus_production: r4(m.mean), se_clustered_by_state: r4(m.se), states: m.clusters, n: m.n, bootstrap_ci95: [r4(ci[0]), r4(ci[1])] }];
}));
const res = { production: values.production, candidate: values.candidate, counties_x_origins: keys.length, paired: out };
if (values.out) writeFileSync(values.out, JSON.stringify(res, null, 1) + "\n");
console.log(JSON.stringify(res, null, 1));
