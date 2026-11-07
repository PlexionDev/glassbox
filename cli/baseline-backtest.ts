/**
 * Baseline back-test (docs/TUNING-PROGRAM.md Stage A5; evaluation corrected in E-058): does the no-reform baseline
 * beat simple benchmarks out of sample, and are its ranges honest?
 *
 * What:   For each forecast origin (default 2014, 2016, 2018, 2019), fits the baseline to each state's county permit
 *         history ending at the origin (same settings as a run: fit window, start level, damping, shock cap,
 *         persistence estimated from the state's counties), forecasts the next five years of permits per county, and
 *         compares with what was permitted. Interest-rate conditions are held neutral (the conditions layer is not
 *         tested here). Errors are log((actual + 1) ÷ (estimate + 1)) on five-year county totals (+ = estimate low).
 *         Benchmarks (E-058): last-5-year average × 5; last-3-year average × 5; last year × 5; drift (last year plus
 *         h × the mean one-year change over the fit window, each year floored at 0); 10-year linear trend (floored at 0).
 *         Scores: mean and median absolute log error, MASE (scaled by the county's mean absolute one-year change in
 *         annual units over its fit window), 80% interval score and pinball loss at p10/p50/p90 on log(units + 1),
 *         coverage of the 80% range, median signed error (bias); by origin, county type and size band (five-year
 *         actual < 20, 20–100, > 100); bias also by calendar year. Paired differences benchmark − model carry an SE
 *         clustered by STATE (every county and every origin of a state in one cluster) and a state-block bootstrap
 *         95% CI; verdicts beats / ties / loses as pre-registered in E-058 (model/src/forecastEval.ts).
 *         Ranges: with --calibrate-from (a committed back-test output with rows under validation/), county widths come
 *         from its centred log errors by county type (the production method, E-036); with --loo, each scored origin
 *         uses only rows of other origins whose five-year outcome windows do not overlap its own (out of sample).
 *         Benchmarks get 80% intervals the same way from their own errors.
 * Why:    The baseline must beat naive benchmarks out of sample or we say so (program §3 A5); its 80% ranges should
 *         contain the actual five-year total 70–90% of the time, and its bias by county type should be within ±10%.
 * Inputs: data/processed/{permits_county_annual, acs5_housing, county_land_area}.parquet; assumptions/baseline.yaml;
 *         optionally --early-permits (BPS county files 1990–1999, as built by pipeline/retrocast.py early_permits)
 *         so origins 2010–2013 have full 15-year fit windows.
 * Output: validation/baseline_backtest.json (default), or --out.
 * Usage:  node cli/baseline-backtest.ts --out <file> [--draws 1000] [--origins 2014,2016,2018,2019]
 *           [--early-permits <parquet>] [--calibrate-from validation/<file>.json [--calibrate-origins a,b] [--loo]]
 *           [--centre mean|median] [--geography county|place]
 *         Sealed county-years (validation/sealed_county_years.json) are dropped at load BY DEFAULT (D-087; was
 *         --exclude-sealed, still accepted); --include-sealed only for reproducing pre-D-087 files, never for
 *         anything written under validation/. --geography place (city 2–4 unit refits): ids are not county FIPS, so
 *         only state-wide seals apply here and the caller drops sealed cities (pipeline/retrocast.py).
 *         E-058 commands (EP = data/asof/ca_adu_2017/permits_county_annual.parquet, O = 2010,2011,2012,2013,2014,2016,2018,2019):
 *           calibration input  --origins O --early-permits EP --exclude-sealed --rows yes   (writes validation/baseline_backtest.json)
 *           benchmark table    --origins O --early-permits EP --exclude-sealed --calibrate-from validation/baseline_backtest.json --loo
 *                              --rows no --out validation/baseline_benchmarks.json   (the pinned replication target, D-110)
 *           builder table      the benchmark-table command plus --builder-rule validation/builder_rule.json
 *                              --out validation/baseline_benchmarks_builder.json --humming-rows validation/baseline_humming_rows_builder.json
 *                              (E-138, D-178; `make humming` adds its builder entries to criteria 2 and 3)
 *           E-036 re-run       --origins 2018,2019 --early-permits EP --exclude-sealed --calibrate-from validation/baseline_backtest.json
 *                              --calibrate-origins 2014,2016 --rows no --out validation/baseline_backtest_calibrated.json
 *         E-063 production range widths (validation/baseline_range_errors.json; the E-036 command, sealed rows dropped):
 *                            --origins 2014,2016,2018,2019 --out outputs/e063_backtest.json --write-range-errors validation/baseline_range_errors.json
 *         E-062 (re-centred median; REJECTED, production stays --centre mean): commands in validation/experiments/e062_result.json.
 *         D-143 humming cells (`make humming` reads them): the benchmark-table command plus
 *                            --humming-rows validation/baseline_humming_rows.json. Reporting only: the main output is unchanged.
 *                            From the same draws: central ranges at 10–90% (quantiles (1 − L)/2 and (1 + L)/2, as p10/p90),
 *                            a mid-rank PIT ((draws below + ½ draws equal) ÷ draws), widths, per cell (level county/state;
 *                            five-year total or horizon year; all, county type, start year) with per-state counts for
 *                            cluster bootstraps; plus the state-origin rows with every benchmark point.
 *         E-138 (D-178): --builder-rule validation/builder_rule.json adds the builder-rule benchmark ("builder": last year × 5,
 *                            cut by the rule's fixed share when the national mortgage rate rose by at least its threshold in
 *                            the start year; pipeline/e138_builder_rule.py) to every table, the paired comparisons and the
 *                            humming state rows (last column), written to separate files (the builder table, above), so the
 *                            pinned E-058 table is unchanged (D-178, D-110); without the flag every output is as before. Its 80% range comes from the pool rows' last1 × the factor.
 *                            The rule file has factors for start years 1964-2019 only (MIRS ends in 2019): a later
 *                            origin, or a pool row from one, stops the run with an error rather than guessing a factor.
 *         E-108 (D-146): --row-quantiles adds each written row's five-year-total draw quantiles p05-p95 (q); reporting only.
 *         P0 (validation/eval_contract.json): --eval-forecasts <file> (with --humming-rows) saves every scored forecast for
 *                            pipeline/eval_recompute.py; reporting only.
 *         G3 (E-159, D-212): --g3-params <file> reshapes each county's final draws with model/g3/dispersion.ts using that
 *                            origin's fitted parameters (pipeline/g3_fit.py, fitted only on earlier outcomes); the five-year
 *                            median is held exactly; a county or origin without parameters is left as is. Off by default.
 *         D-324 (scoring v4; an internal accuracy review, 2026-11-07): the default output now bands by_size_band by the county's
 *                            as-of size at the origin (permits in the five years before it, as D-207; before, by the actual
 *                            outcome), maps retired county codes as production does (cli/county-successors.ts; current data only),
 *                            records every drop (dropped: states skipped, counties with a missing fit-window year, counties without
 *                            all outcome years, the fit-window permits they carried, successor counts), writes per-origin cell
 *                            clusters for origin-block intervals, and with --bridge-years 1 scores horizon years 2-6 (the published
 *                            horizon) with the rolling pool waiting one more year (o + 6 <= origin) and the drift and trend
 *                            benchmarks stepped to years 2-6. --calibrate-from takes a comma-separated list (one pool).
 *                            --pre-d324 reproduces every file written before D-324 byte for byte (the E-058, E-063, rolling,
 *                            builder and cycle commands above add it; `make replicate`, pipeline/eval_forecasts.py,
 *                            pipeline/cycle_bias.py and pipeline/eval_breakdowns.py pass it). The production width file and the
 *                            freeze-3 calibration input are rewritten only with it. Origins before 2005 are refused on every
 *                            data folder and geography (D-328): 1995-2004 is the held-out confirmation set (E-188). The D-324 runs:
 *                            pipeline/scoring_v4.py (make scoring-v4).
 *         E-188 (D-326; docs/FREEZE-4-IMPLEMENTATION.md): --e188 <pools .json.gz from pipeline/e188_pools.py> with --e188-rows
 *                            <out .jsonl.gz> scores the freeze-4 champion and its ablations beside freeze-3 on one simulation per state
 *                            and origin: the draws are simulated with production settings, freeze-3 is calibrated as production
 *                            does (identical to a run without --e188), and each E-188 arm takes the same draws' year profile with
 *                            its own median M (C3, C4, C5 from the pools file, checked against model/src/e188.ts) and ranges (C2
 *                            with C1; no_C1 multiplicative; no_C2 type-only pools of the champion's errors, independent counties).
 *                            The rows file holds, per county-origin and state-origin, the actual, each arm's point forecast and,
 *                            where every arm has an origin-safe pool, its five-year-total quantiles p10, p25, p50, p75, p90.
 *                            WA, NC, MI and MT are in no E-188 row or pool (the freeze-3 pool rows of those states are left out
 *                            with --e188). --e188 and --e188-fit-window cap the fit window at the years available (origins
 *                            before 2005 have fewer than 15). Origins before 2005 are refused unless the E-188 scoring unlock
 *                            is valid (cli/e188-unlock.ts; pipeline/e188_unlock.py). Read by pipeline/e188_gate.py.
 *         Changed in E-058: --independence defaults to range_independence in assumptions/baseline.yaml (was 0; it only
 *         matters with --calibrate-from), and --calibrate-from must be a file under validation/.
 */

import { execFileSync } from "node:child_process";
import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve, sep } from "node:path";
import { gzipSync } from "node:zlib";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { calibrationPoolKeeps } from "./calibration-pool.ts";
import { applyCountySuccessors, type SuccessorMap } from "./county-successors.ts";
import { applyAnnualDispersion, applyDispersion, type DispersionParams } from "../model/g3/dispersion.ts";
import { dropSealed, SEALED_FILE, sealedRules } from "./sealed.ts";
import { E188_FIRST_UNLOCKED_ORIGIN, e188AdoptedSpecification, e188UnlockProblem } from "./e188-unlock.ts";
import {
  alignCounties, centredSorted, clusterBootstrapCI, clusteredMean, countyTypeLookup, estimatePersistence, intervalScoreLog, logError,
  naiveScale, param, pinballLog, quantile, quantiles, range, runBaseline, sortedQuantile, verdict, type AssumptionFile, type PermitRecord,
  allocateToCounties, buildGroups, fitPoolingK, runSplitFirst, scaleGroupDraws, shareErrors, splitPanels, type BaselineInput, type BaselineSettings, type ShareRow,
  anchorToMedian, calibrateDraws, calibrateDrawsTwoLevel, e188CountySeed, e188Point, e188StateSeed, hashGeoid, stateShockDraws, type E188Variant,
} from "../model/index.ts";

const { values } = parseArgs({ options: {
  draws: { type: "string", default: "1000" },
  // Settings overrides for Stage A5 experiments (E-034, E-035); defaults = assumptions/baseline.yaml.
  origins: { type: "string", default: "2014,2016,2018,2019" },
  "start-level": { type: "string" },
  damping: { type: "string" }, // a fixed φ, e.g. 0 or 0.25, or "uniform" (φ uniform 0–1, the pre-E-034 setting)
  "shock-scale": { type: "string" },
  out: { type: "string", default: "validation/baseline_backtest.json" },
  // E-036: a back-test output with rows whose log errors by county type set each county's range width. E-058: it must be
  // a file under validation/; its SHA-256 and whether it is committed unchanged are written into the output.
  "calibrate-from": { type: "string" },
  // Origins of --calibrate-from rows to use (default: all of them).
  "calibrate-origins": { type: "string" },
  // E-058: leave-one-origin-out: each scored origin's widths from rows of origins whose outcome windows do not overlap it.
  loo: { type: "boolean", default: false },
  // G0 (D-206, E-157): rolling-origin pool, only rows whose outcome window ended by the scored origin
  "loo-rolling": { type: "boolean", default: false },
  // Default: range_independence from assumptions/baseline.yaml (production).
  independence: { type: "string" },
  // Writes the centred, sorted log errors by county type from this run (production ranges, E-036).
  "write-range-errors": { type: "string" },
  // Retrocast refits (D-072): an as-of data folder, so the back-test sees only data public before the cutoff.
  "data-dir": { type: "string", default: "data/processed" },
  // E-058: permits for years before the main table starts (BPS county files 1990–1999), for origins 2010–2013.
  "early-permits": { type: "string" },
  // D-087: sealed county-years (validation/sealed_county_years.json) are dropped when the permits are loaded, by
  // default; --exclude-sealed is kept as a no-op for the E-058 commands. --include-sealed: pre-D-087 reproduction only.
  "exclude-sealed": { type: "boolean", default: true },
  "include-sealed": { type: "boolean", default: false },
  // county (FIPS ids; every seal applies) or place (city 2–4 unit refits; only state-wide seals apply, cities pre-dropped).
  geography: { type: "string", default: "county" },
  // E-062: mean = production (shocks centred so the mean matches the recent level); median = each county's median
  // five-year total set to the no-shock path (the recent level when φ = 0).
  centre: { type: "string" }, // default: production (assumptions/baseline.yaml centre_on_median: 1 = median, else mean; E-115)
  // Per-county rows in the output: auto = only when --out is not the default (as before), yes, no.
  rows: { type: "string", default: "auto" },
  // Decimals kept in per-county rows' estimates (default 0, whole units, as in the calibration inputs). E-062's paired
  // comparison (cli/compare-backtests.ts) uses 3: rounding small counties' p10/p90 to whole units moves coverage.
  "row-decimals": { type: "string", default: "0" },
  // E-066: also write each row's annual actuals (ya) and annual model medians (ym), so a post-hoc candidate can report
  // bias by horizon year. Off by default (rows unchanged).
  "annual-rows": { type: "boolean", default: false },
  // E-108 (D-146): each written row also carries the model's five-year-total quantiles p05-p95 in 5-point steps (q, an
  // object), from the same draws as its p10/p90. Reporting only: no draw or existing field changes.
  "row-quantiles": { type: "boolean", default: false },
  bootstrap: { type: "string", default: "2000" },
  // E-105 (D-142): recent-level anchor settings (model/src/baseline.ts BaselineSettings.anchor), a JSON file
  // { "by_origin": { "<origin>": P }, "all": P } with P = { weight, pooling_k, drift?: { rural, suburban, urban } };
  // each origin uses by_origin[origin], else all. Absent = production.
  anchor: { type: "string" },
  // E-121 (D-155): price-to-cost cycle drift, a JSON file { "by_origin": { "<origin>": { "<county FIPS>": g } }, "all"?: {...} }:
  // an annual log drift g per county (unlisted: 0) applied through the anchor path (model/src/baseline.ts anchor drift,
  // draws x exp(g s), s = years since the last data year) on top of the production anchor, if any. Absent = production.
  "cycle-drift": { type: "string" },
  // E-105: also write each row's fit-window annual mean (lr) and its state's sums of recent and fit-window annual
  // means over the state's counties (rs, lrs), so candidate settings can be fitted from rows. Off by default.
  "anchor-rows": { type: "boolean", default: false },
  // E-105: add the statewide paired comparison (statewide.mean_abs_log_error, statewide.vs_model_mean_abs_log_error).
  // Off by default so the committed benchmark table, and the humming rows that hash it (D-143), regenerate unchanged.
  "statewide-pairs": { type: "boolean", default: false },
  // D-143 (`make humming`): calibration cells from the same draws, written to this file (see the header). Reporting only.
  "humming-rows": { type: "string" },
  // E-120 (D-154): metro-first candidate, a JSON config { delineations, pool_origins, k_grid, fixed_k?, share_bands,
  // group_bands } (model/src/metroFirst.ts; see the header). Absent = production. E-137 (D-177): groups "state" and
  // state_cycle (the state-first cycle candidate; see the MF type below).
  "metro-first": { type: "string" },
  // E-138 (D-178): add the builder-rule benchmark from this file (validation/builder_rule.json). Absent = the E-058 set only.
  "builder-rule": { type: "string" },
  // E-120: write the all-origin, all-state pools (k, share errors, aggregate widths) for cli/run.ts --baseline-metro.
  "write-metro-pools": { type: "string" },
  // E-152 (D-200): 1-4 and 5+ units forecast separately (model/src/splitFirst.ts), the 5+ series pooled by state and
  // allocated to counties by the E-120 shares; a JSON config { pool_origins, k_grid, share_bands } with k and the share
  // errors estimated out of sample (other states, non-overlapping windows). Absent = production.
  "split-5plus": { type: "string" },
  // E-152: write the all-origin, all-state split pools (k, 5+ share errors) for cli/run.ts --baseline-split.
  "write-split-pools": { type: "string" },
  // D-193 (sentiment track A, E-146..E-150): also score the first K forecast years alone (--short-years K, 1..5), so
  // origins whose five-year window is not complete yet (2021-2024) can be scored on the years they have. Writes, to this
  // file, one row per county, origin and year h <= K with that year's outcome (o, g, s, t, h, a, p10/p25/p50/p75/p90 of
  // the year's draws) and one row per state, origin and year h <= K (sum over the state's counties with that year's
  // outcome: a, n counties, m = median of the summed draws, p10/p25/p75/p90). Reporting only: no draw, row or summary of the
  // main output changes (golden outputs unaffected); the five-year rows are written to --out as before.
  "short-rows": { type: "string" },
  "short-years": { type: "string", default: "2" },
  // G1 (D-209, E-155): also write each state-origin row's five-year-total draw quantiles p05-p95 and the counties summed
  // (those with all five actual years), so a candidate can be paired on the same county set. Reporting only.
  "state-quantile-rows": { type: "string" },
  // G3 (E-159, D-212): per-origin, per-county dispersion parameters (pipeline/g3_fit.py); off by default, so every
  // existing output is unchanged without it.
  "g3-params": { type: "string" },
  // G1 (D-209): production geometry, one unreported bridge year (as cli/run.ts, D-019): targets are origin+2..origin+6.
  // Default 0 (targets origin+1..origin+5, every output as before).
  "bridge-years": { type: "string", default: "0" },
  // P0 evaluation contract (validation/eval_contract.json): with --humming-rows, also write every scored county-origin and
  // state-origin forecast (quantiles at the humming levels, PIT, benchmark points and ranges, unrounded) to this gzipped
  // JSON-lines file (git-ignored, under data/eval/). Reporting only: every other output is byte-identical.
  "eval-forecasts": { type: "string" },
  // D-324 (scoring v4): reproduce a file written before D-324 byte for byte. Without it (the default since D-324) the
  // size bands are by the county's as-of size at the origin (as D-207), retired county codes are mapped to their current
  // counties as in production (cli/county-successors.ts, validation/county_successors.json; current data only), the
  // output records every county and state the run drops (dropped), the humming cells carry per-origin clusters (for
  // origin-block intervals), and with --bridge-years 1 the drift and trend benchmarks step to horizon years 2 to 6.
  "pre-d324": { type: "boolean", default: false },
  // E-188 (D-326): the freeze-4 champion and ablations beside freeze-3 (see the header); off by default.
  e188: { type: "string" },
  "e188-rows": { type: "string" },
  "e188-fit-window": { type: "boolean", default: false },
} });
const DRAWS = Number(values.draws);
const ORIGINS = values.origins!.split(",").map(Number);
const H = 5;
const BRIDGE = Number(values["bridge-years"]);
if (![0, 1].includes(BRIDGE)) throw new Error("--bridge-years must be 0 or 1");
const DATA = values["data-dir"]!;
const PRE = values["pre-d324"]!;
const STEP = PRE ? 0 : BRIDGE; // benchmark horizon offset (D-324)
// D-324: origins 1995-2004 are the held-out confirmation set registered under E-188; the back-test does not run them.
const FIRST_ORIGIN = E188_FIRST_UNLOCKED_ORIGIN;
// D-326: the refusing reader (registration section 6): only a valid E-188 scoring unlock opens them (cli/e188-unlock.ts).
// D-328: the refusal no longer depends on --data-dir or --geography (an internal review, 2026-11-07: an as-of folder such
// as data/asof/ca_adu_2017 holds county years 1990-2015 and ran origins 1995-2004 with no unlock). Every origin before
// 2005 is refused on any data folder and geography unless the unlock is valid, before any file is read.
if (ORIGINS.some((o) => o < FIRST_ORIGIN)) {
  const why = e188UnlockProblem();
  if (why) throw new Error(`origins before ${FIRST_ORIGIN} are the held-out confirmation set (E-188, D-324): not run or scored here, on any data folder (refused: ${why})`);
}
const E188 = values.e188;
if (E188 && !values["e188-rows"]) throw new Error("--e188 needs --e188-rows <out .jsonl.gz>");
if (E188 && (values["split-5plus"] || values["metro-first"] || values["cycle-drift"] || values["g3-params"] || values.anchor || values.geography !== "county" || PRE)) {
  throw new Error("--e188: the production county path only (no --split-5plus, --metro-first, --cycle-drift, --g3-params, --anchor, --pre-d324; county geography)");
}
const E188_FIT = Boolean(E188) || values["e188-fit-window"]!;
const E188_FOUR = new Set(["53", "37", "26", "30"]); // WA, NC, MI, MT: never in an E-188 row or pool
const REPS = Number(values.bootstrap);
const EXCLUDE = !values["include-sealed"];
if (!/^[0-6]$/.test(values["row-decimals"]!)) throw new Error("--row-decimals must be an integer 0–6");
if (!["county", "place"].includes(values.geography!)) throw new Error("--geography must be county or place");
const PROD_CENTRE = ((): "mean" | "median" => {
  const q = (parseYaml(readFileSync("assumptions/baseline.yaml", "utf8")) as AssumptionFile).parameters.find((p) => p.id === "centre_on_median");
  return q && q.value === 1 ? "median" : "mean";
})();
const CENTRE = (values.centre ?? PROD_CENTRE) as "mean" | "median";
if (!["mean", "median"].includes(CENTRE)) throw new Error("--centre must be mean or median");
const inValidation = (f?: string) => f !== undefined && resolve(f).startsWith(resolve("validation") + sep);
if (!EXCLUDE && (inValidation(values.out) || inValidation(values["write-range-errors"]) || values["write-metro-pools"] !== undefined)) {
  throw new Error("--include-sealed output may not be written under validation/ (D-087: sealed county-years never reach a committed fit)");
}
// validation/baseline_backtest.json is the committed calibration input (E-058): only the E-058 command may rewrite it.
if (values["cycle-drift"] && (inValidation(values.out) || inValidation(values["write-range-errors"]))) {
  throw new Error("--cycle-drift (E-121 candidate) output may not be written under validation/");
}
if (values["cycle-drift"] && values["metro-first"]) throw new Error("--cycle-drift and --metro-first are separate candidates (E-121, E-120); not combined");
// D-324: the production width file and the freeze-3 calibration input are rewritten only as before (--pre-d324, years 1-5).
if (resolve(values["write-range-errors"] ?? "-") === resolve("validation/baseline_range_errors.json") && (!PRE || BRIDGE !== 0)) {
  throw new Error("validation/baseline_range_errors.json holds the production widths: rewrite it only with the E-063 command and --pre-d324 (D-324: unchanged until the registered change)");
}
if (values.out === "validation/baseline_backtest.json" && !PRE) throw new Error("validation/baseline_backtest.json is the freeze-3 calibration input: regenerate it only with the E-058 command and --pre-d324 (D-324)");
if (values.out === "validation/baseline_backtest.json" && !(values["early-permits"] && EXCLUDE && CENTRE === PROD_CENTRE && values.rows === "yes" && !values.anchor && !values["anchor-rows"] && !values["cycle-drift"] && !values["metro-first"])) {
  throw new Error("validation/baseline_backtest.json is the committed calibration input; regenerate it only with the E-058 command (see the header) or pass --out");
}

/**
 * Sealed outcome years (docs/TUNING-PROGRAM.md §3 E; D-087): the counties holding the fresh cases' places, from the
 * first sealed year on, one list with pipeline/sealed.py (validation/sealed_county_years.json). Spokane County and
 * Montana are sealed conservatively (the gate seals the city of Spokane and Montana's place files).
 */
const SEALED = sealedRules();

async function read<T>(file: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(file), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? null : Number(x));
const med = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)]! : NaN; };
const meanOfArr = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN);
const r3 = (x: number) => (Number.isFinite(x) ? +x.toFixed(3) : null);
const r4 = (x: number) => (Number.isFinite(x) ? +x.toFixed(4) : null);
const sha256 = (f: string) => createHash("sha256").update(readFileSync(f)).digest("hex");
function committedUnchanged(f: string): boolean {
  try {
    execFileSync("git", ["ls-files", "--error-unmatch", f], { stdio: "ignore" });
    execFileSync("git", ["diff", "--quiet", "HEAD", "--", f], { stdio: "ignore" });
    return true;
  } catch { return false; }
}

const ALL_FORECASTERS = ["model", "avg5", "last3", "last1", "drift", "trend10", "builder"] as const;
type F = (typeof ALL_FORECASTERS)[number];
// E-138 (D-178): the builder-rule benchmark joins only with --builder-rule (validation/builder_rule.json, frozen by
// pipeline/e138_builder_rule.py): last year x 5 x factor(start year), the factor < 1 after a large mortgage-rate rise.
type BuilderRule = { id: string; definition: string; threshold_points: number; cut: number; factor_by_start_year: Record<string, number> };
const BUILDER: BuilderRule | undefined = values["builder-rule"] ? JSON.parse(readFileSync(values["builder-rule"], "utf8")) as BuilderRule : undefined;
if (BUILDER) {
  if (BUILDER.id !== "builder" || !BUILDER.factor_by_start_year) throw new Error(`--builder-rule ${values["builder-rule"]}: not a builder-rule file (pipeline/e138_builder_rule.py fit)`);
  for (const [o, x] of Object.entries(BUILDER.factor_by_start_year)) if (typeof x !== "number" || !(x > 0 && x <= 1)) throw new Error(`--builder-rule: factor for ${o} must be in (0, 1]`);
}
const builderFactor = (origin: number): number => {
  const x = BUILDER?.factor_by_start_year[String(origin)];
  if (x === undefined) throw new Error(`--builder-rule ${values["builder-rule"]}: no factor for start year ${origin}`);
  return x;
};
const FORECASTERS: readonly F[] = ALL_FORECASTERS.filter((f) => f !== "builder" || BUILDER);
const BENCHMARKS = FORECASTERS.filter((f) => f !== "model");
const DEFINITIONS: Record<F, string> = {
  model: "production baseline: five-year median (p50); 80% range p10–p90",
  avg5: "last-5-year average × 5",
  last3: "last-3-year average × 5",
  last1: "last year × 5",
  drift: "drift: last year + h × mean one-year change over the 15-year fit window, each year floored at 0, summed",
  trend10: "10-year linear trend extrapolated, each year floored at 0, summed",
  builder: BUILDER?.definition ?? "",
};
/** Compact row keys (as in the E-036 rows: o, g, s, t, a, m, p10, p90, avg5). */
type OutRow = { o: number; g: string; s: string; t: string; a: number; m: number; p10: number; p90: number; avg5: number; last3?: number; last1?: number; drift?: number; trend10?: number; builder?: number; ya?: number[]; ym?: number[]; lr?: number; rs?: number; lrs?: number; q?: Record<string, number> };
const KEY: Record<F, keyof OutRow> = { model: "m", avg5: "avg5", last3: "last3", last1: "last1", drift: "drift", trend10: "trend10", builder: "last1" };

type Row = {
  origin: number; geoid: string; state: string; type: string; actual: number; scale: number;
  pt: Record<F, number>; lo: Partial<Record<F, number>>; hi: Partial<Record<F, number>>;
  yearsActual: number[]; yearsModel: number[]; longRun: number; stateRecent: number; stateLong: number; q?: Record<string, number>;
};
// drift: annual log drift by county type (E-105 C2); drift_state: by state FIPS (E-122, D-156); a county gets the sum.
type AnchorP = { weight: number; pooling_k: number; drift?: Record<string, number>; drift_state?: Record<string, number> };

async function main(): Promise<void> {
  const base = parseYaml(readFileSync("assumptions/baseline.yaml", "utf8")) as AssumptionFile;
  const v = (id: string) => param(base, id).value;
  const damping = param(base, "trend_damping");
  const hw = v("mean_reversion_halfwidth");
  const W = v("fit_window_years");
  type P = { geoid: string; state_fips: string; county_name: string; year: number; units_total: unknown; units_5p?: unknown };
  const cols = ["geoid", "state_fips", "county_name", "year", "units_total", ...(values["split-5plus"] ? ["units_5p"] : []), ...(E188 ? ["units_1", "units_2", "units_34", "units_5p"].filter((c) => !(values["split-5plus"] && c === "units_5p")) : [])];
  let permits = await read<P>(`${DATA}/permits_county_annual.parquet`, cols);
  let early: { file: string; sha256: string; years: [number, number] } | null = null;
  if (values["early-permits"]) {
    const first = permits.reduce((m, r) => Math.min(m, Number(r.year)), Infinity);
    const e = (await read<P>(values["early-permits"], cols)).filter((r) => Number(r.year) < first);
    early = { file: values["early-permits"], sha256: sha256(values["early-permits"]), years: [e.reduce((m, r) => Math.min(m, Number(r.year)), Infinity), first - 1] };
    permits = [...e, ...permits];
  }
  let sealedDropped = 0;
  if (EXCLUDE) {
    const d = dropSealed(permits, SEALED, values.geography === "place");
    permits = d.rows;
    sealedDropped = d.dropped; // a count only; the values are never read
  }
  // E-188: the 1-4 and 5+ unit series by county-year, before successor mapping (own rows), for the check of the pools
  // file's medians against model/src/e188.ts; the first data year caps the fit window (--e188-fit-window).
  const series14 = new Map<string, [number, number]>();
  if (E188) for (const r of permits as (P & { units_1?: unknown; units_2?: unknown; units_34?: unknown; units_5p?: unknown })[]) {
    const a = [r.units_1, r.units_2, r.units_34, r.units_5p].map(num);
    if (a.every((x) => x !== null && Number.isFinite(x))) series14.set(`${r.geoid}|${Number(r.year)}`, [a[0]! + a[1]! + a[2]!, a[3]!]);
  }
  const FIRST_DATA_YEAR = permits.reduce((m, r) => Math.min(m, Number(r.year)), Infinity);
  /** Fit window at an origin: W, or with --e188 / --e188-fit-window the years available when fewer (origins before 2005). */
  const Wof = (o: number) => (E188_FIT ? Math.max(3, Math.min(W, o - FIRST_DATA_YEAR + 1)) : W);
  // D-324: retired county codes mapped to their current counties as in production (D-239), after the seals are applied;
  // current data only (production leaves as-of runs unchanged), county geography only.
  let successorsApplied: { file: string; sha256: string; old_codes_mapped: string[]; county_years_mapped: number; county_years_not_mapped_current_county_has_own_row: number; mapped: Set<string> } | null = null;
  const SUCC_FILE = "validation/county_successors.json";
  if (!PRE && values.geography === "county" && resolve(DATA) === resolve("data/processed") && existsSync(SUCC_FILE)) {
    const states = (JSON.parse(readFileSync(SUCC_FILE, "utf8")) as { states?: Record<string, { successors?: SuccessorMap }> }).states ?? {};
    const succ: SuccessorMap = Object.assign({}, ...Object.values(states).map((x) => x.successors ?? {}));
    type SR = { geoid: string; name: string; year: number; units?: number | null; state_fips: string; units_5p: unknown };
    const recs: SR[] = permits.map((r) => ({ geoid: r.geoid, name: r.county_name, year: Number(r.year), units: num(r.units_total), state_fips: r.state_fips, units_5p: r.units_5p }));
    // Production maps units_total only; a mapped row's 5+ units are not known (null).
    const m = applyCountySuccessors<SR>(recs, succ, (b, from) => ({ ...b, state_fips: from.state_fips, units_5p: null }));
    permits = m.records.map((r) => ({ geoid: r.geoid, state_fips: r.state_fips, county_name: r.name, year: r.year, units_total: r.units, ...(r.units_5p !== undefined ? { units_5p: r.units_5p } : {}) }));
    successorsApplied = { file: SUCC_FILE, sha256: sha256(SUCC_FILE), old_codes_mapped: [...new Set(m.successorRows.map((x) => x.old))].sort(),
      county_years_mapped: new Set(m.successorRows.map((x) => `${x.new}|${x.year}`)).size, county_years_not_mapped_current_county_has_own_row: m.overlapSkipped.length,
      mapped: new Set(m.successorRows.map((x) => `${x.new}|${x.year}`)) };
  }
  const acs = new Map((await read<{ geoid: string; housing_units: number | null }>(`${DATA}/acs5_housing.parquet`, ["geoid", "housing_units"])).map((r) => [r.geoid, r.housing_units ?? 0]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>(`${DATA}/county_land_area.parquet`, ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  // County type (one rule with run.ts: model/src/eligibility.ts countyTypeLookup). Retrocast refits (D-072): the as-of
  // ACS covers only a few states, so the as-of build's county_housing_units gives every county its homes and land,
  // and a county without a row is an error, never "rural" by default.
  const national = existsSync(`${DATA}/county_housing_units.parquet`)
    ? (await read<{ geoid: string; housing_units: number; land_sqmi: number }>(`${DATA}/county_housing_units.parquet`, ["geoid", "housing_units", "land_sqmi"])).map((r) => ({ geoid: r.geoid, housingUnits: r.housing_units, landSqmi: r.land_sqmi }))
    : undefined;
  const cls = national ? countyTypeLookup(national, true)
    : countyTypeLookup([...new Set([...acs.keys(), ...land.keys()])].map((g) => ({ geoid: g, housingUnits: acs.get(g) ?? 0, landSqmi: land.get(g) ?? 0 })));

  // Range calibration (E-036; E-058 committed input and leave-one-origin-out).
  type CalRow = OutRow;
  let calRows: CalRow[] | undefined;
  let calibration: Record<string, unknown> | null = null;
  if (values["calibrate-from"]) {
    // D-324: a comma-separated list of files is one pool (each file under the 5 MB limit, RULES-GATE R4).
    const files = values["calibrate-from"].split(",");
    const keep = values["calibrate-origins"] ? new Set(values["calibrate-origins"].split(",").map(Number)) : undefined;
    calRows = [];
    for (const f of files) {
      if (!resolve(f).startsWith(resolve("validation") + sep)) throw new Error(`--calibrate-from ${f}: the calibration input must be a committed file under validation/ (E-058)`);
      const calFile = JSON.parse(readFileSync(f, "utf8")) as { rows?: CalRow[]; settings?: { sealed_excluded?: unknown; bridge_years?: number } };
      if (!calFile.rows) throw new Error(`--calibrate-from ${f}: no per-county rows; regenerate it with the E-058 command (see the header)`);
      if (EXCLUDE && !calFile.settings?.sealed_excluded) throw new Error(`--calibrate-from ${f}: its rows were not built with sealed county-years dropped (D-087)`);
      // D-324: widths for horizon years 2-6 come only from rows scored on years 2-6, and the reverse.
      if (!PRE && (calFile.settings?.bridge_years ?? 0) !== BRIDGE) throw new Error(`--calibrate-from ${f}: its rows were scored with --bridge-years ${calFile.settings?.bridge_years ?? 0}, this run uses ${BRIDGE}`);
      // E-188: WA, NC, MI and MT are in no E-188 pool, the freeze-3 benchmark's included (registration exclusions).
      calRows.push(...calFile.rows.filter((r) => (!keep || keep.has(r.o)) && !(E188 && E188_FOUR.has(r.s))));
    }
    const unchangedAll = files.map((f) => {
      const u = committedUnchanged(f);
      if (!u) console.error(`warning: ${f} is not committed unchanged; commit it so the output's SHA-256 names a reproducible input`);
      return u;
    });
    const one = files.length === 1;
    calibration = { file: one ? files[0] : files, sha256: one ? sha256(files[0]!) : files.map(sha256), committed_unchanged: unchangedAll.every(Boolean), origins_in_pool: [...new Set(calRows.map((r) => r.o))].sort(), mode: values["loo-rolling"] ? "rolling origin (only rows whose outcome window ended by the scored origin, D-206)" : values.loo ? "leave-one-origin-out (outcome windows not overlapping the scored origin)" : "all pool rows for every origin" };
  } else if (values.loo || values["loo-rolling"]) throw new Error("--loo and --loo-rolling need --calibrate-from");
  const independence = values.independence !== undefined ? Number(values.independence) : v("range_independence");
  /** Pool of calibration rows for a scored origin. */
  const poolFor = (origin: number) => {
    // D-324: with --bridge-years 1 a row's outcome window ends at o + H + 1, so the rolling rule waits one more year.
    const pool = calRows?.filter((r) => calibrationPoolKeeps(r.o, origin, H + (values["loo-rolling"] && !PRE ? BRIDGE : 0), values["loo-rolling"] ? "rolling" : values.loo ? "non-overlapping" : "all"));
    if (values["loo-rolling"] && pool && !pool.length && !E188) throw new Error(`--loo-rolling: no calibration rows end by origin ${origin} (outcome windows o + ${H + (PRE ? 0 : BRIDGE)} <= ${origin})`);
    return pool;
  };
  /** Centred, sorted errors by county type for a forecaster from a pool. */
  const widths = (pool: CalRow[], f: F) => {
    const out = new Map<string, Float64Array>();
    // E-138: the builder rule's pool errors from the pool rows' last-year benchmark times the rule's factor at their start year.
    const est = (r: CalRow) => (r[KEY[f]] as number) * (f === "builder" ? builderFactor(r.o) : 1);
    for (const [t, rs] of Map.groupBy(pool.filter((r) => r[KEY[f]] !== undefined), (r) => r.t)) out.set(t, centredSorted(rs.map((r) => logError(r.a, est(r)))));
    return out;
  };
  const pools: Record<string, unknown> = {};
  // Production anchor (E-117, D-150): anchor_weight / anchor_pooling_k in assumptions/baseline.yaml, and for
  // --geography place anchor_weight_place, when present (adopted in E-117: county 1, city 0); --anchor overrides it (its "place" entry for --geography place).
  const has = (id: string) => base.parameters.some((q) => q.id === id);
  const prodAnchor: AnchorP | undefined = has("anchor_weight")
    ? { weight: values.geography === "place" && has("anchor_weight_place") ? v("anchor_weight_place") : v("anchor_weight"), pooling_k: values.geography === "place" ? 0 : v("anchor_pooling_k") }
    : undefined;
  const anchorRaw = values.anchor ? JSON.parse(readFileSync(values.anchor, "utf8")) as { by_origin?: Record<string, AnchorP>; all?: AnchorP; place?: AnchorP } : undefined;
  const anchorFile = anchorRaw ? (values.geography === "place" && anchorRaw.place ? { all: { ...anchorRaw.place, pooling_k: anchorRaw.place.pooling_k ?? 0 } } : anchorRaw)
    : prodAnchor ? { all: prodAnchor } : undefined;
  const anchorFor = (origin: number) => {
    const p = anchorFile?.by_origin?.[String(origin)] ?? anchorFile?.all;
    if (anchorFile && !p) throw new Error(`--anchor ${values.anchor}: no settings for origin ${origin}`);
    if (p?.drift_state && values.geography === "place") throw new Error("--anchor drift_state needs county FIPS ids (--geography county)");
    return p ? { weight: p.weight, poolingK: p.pooling_k, drift: p.drift || p.drift_state
      ? (g: string) => (p.drift?.[cls(g)] ?? 0) + (p.drift_state?.[g.slice(0, 2)] ?? 0) : undefined } : undefined;
  };

  // E-121: the cycle drift on top of the (production or --anchor) anchor; weight 0 and no share pull when there is none.
  // E-143 (D-183): an optional "shape" { kind: "level", max_years: Y } makes the drift a flat level shift capped at Y years.
  const cycleFile = values["cycle-drift"] ? JSON.parse(readFileSync(values["cycle-drift"], "utf8")) as { by_origin?: Record<string, Record<string, number>>; all?: Record<string, number>; shape?: { kind: string; max_years: number } } : undefined;
  if (cycleFile?.shape && !(cycleFile.shape.kind === "level" && Number.isInteger(cycleFile.shape.max_years) && cycleFile.shape.max_years >= 1)) {
    throw new Error('--cycle-drift: shape must be { "kind": "level", "max_years": <integer >= 1> }');
  }
  const cycleShape = cycleFile?.shape ? { kind: "level" as const, maxYears: cycleFile.shape.max_years } : undefined;
  if (cycleFile) for (const m of [...Object.values(cycleFile.by_origin ?? {}), ...(cycleFile.all ? [cycleFile.all] : [])]) {
    for (const [g, x] of Object.entries(m)) if (typeof x !== "number" || !Number.isFinite(x)) throw new Error(`--cycle-drift: drift for ${g} is not a finite number`);
  }
  type AnchorS = ReturnType<typeof anchorFor>;
  const withCycleDrift = (a: AnchorS, origin: number): AnchorS => {
    if (!cycleFile) return a;
    const m = cycleFile.by_origin?.[String(origin)] ?? cycleFile.all;
    if (!m) throw new Error(`--cycle-drift ${values["cycle-drift"]}: no drift for origin ${origin}`);
    if (a?.drift) throw new Error("--cycle-drift: the anchor already has a drift (E-105 C2); not combined");
    return { ...(a ?? { weight: 0, poolingK: 0 }), drift: (g: string) => m[g] ?? 0, ...(cycleShape ? { driftShape: cycleShape } : {}) };
  };

  // E-188 (D-326): the pools file (pipeline/e188_pools.py) and the rows written for pipeline/e188_gate.py.
  // D-327 (amendment 2): state_regime / state_pick, the regime-conditioned state shock pools and each state's pick ("all" =
  // the full registered pool); gap_offset, each state's median C5 gap under c5_gap "state_demeaned".
  type E188Pools = { county: Record<string, { resolve: Record<string, string>; pools: Record<string, number[]> }>; type_e: Record<string, number[]>; state: Record<string, number[]>; pool_origins: number[];
    state_regime?: Record<string, Record<string, number[]>>; state_pick?: Record<string, string> };
  type E188Origin = { g: Record<string, number>; beta: Record<string, { value: number; fit_rows: number }>; rows: (string | number | null)[][]; pools?: E188Pools; gap_offset?: Record<string, number>;
    k_state?: Record<string, number> };  // D-327 trough guard: C4's k per state at this origin
  type E188Doc = { experiment: string; mode: string; window: string; h: number; k: number; bridge_years: number; row_columns: string[]; origins: Record<string, E188Origin> };
  const E188D: E188Doc | undefined = E188 ? JSON.parse(gunzipSync(readFileSync(E188)).toString("utf8")) as E188Doc : undefined;
  if (E188D) {
    if (E188D.experiment !== "E-188" || E188D.bridge_years !== BRIDGE || E188D.h !== H + BRIDGE) throw new Error(`--e188 ${E188}: not an E-188 pools file for --bridge-years ${BRIDGE}`);
    for (const o of ORIGINS) if (!E188D.origins[String(o)]) throw new Error(`--e188 ${E188}: no entry for origin ${o}`);
    // D-328: a confirmation run must use the pools of the adopted specification (pipeline/e188_unlock.py adopted_specification).
    if (ORIGINS.some((o) => o < FIRST_ORIGIN)) {
      const spec = e188AdoptedSpecification();
      const d = E188D as unknown as { amendment_2_alternative?: string; state_splice?: string; state_regime?: string; c5_gap?: string; c4_trough_guard?: string };
      const built = [d.amendment_2_alternative ?? "registered", d.state_splice ?? "registered", d.state_regime ?? "off", d.c5_gap ?? "raw", d.c4_trough_guard ?? "off"];
      const want = [spec.specification_id, spec.state_splice, spec.state_regime, spec.c5_gap, spec.c4_trough_guard];
      if (built.join(" / ") !== want.join(" / ")) {
        throw new Error(`--e188 ${E188}: pools built for ${built.join(" / ")}, but the adopted specification is ${want.join(" / ")}`);
      }
    }
    if (E188D.row_columns.join(",") !== "geoid,state,type,band,t5,M_champion,M_no_C3,M_no_C4,M_no_C5,normal_u14") throw new Error(`--e188 ${E188}: unexpected row columns`);
  }
  const E188_ARMS: E188Variant[] = ["champion", "no_C1", "no_C2", "no_C3", "no_C4", "no_C5"];
  const E188_BENCH = ["avg5", "last3", "last1", "drift", "trend10"] as const;
  const e188Out: string[] = [];
  const e188Check = { medians_checked: 0, counties_skipped_successor_years: 0, rows_without_pools_entry: 0, state_rows: 0, county_rows: 0, county_rows_with_ranges: 0 };
  const poolCache = new Map<string, Float64Array>();
  const poolArr = (key: string, xs: number[]) => poolCache.get(key) ?? poolCache.set(key, Float64Array.from(xs)).get(key)!;
  const actual = new Map<string, number>();
  for (const r of permits) actual.set(`${r.geoid}|${r.year}`, num(r.units_total) ?? NaN);
  // E-152: 5+ units by county-year (sealed county-years already dropped with the table).
  const large5 = new Map<string, number>();
  if (values["split-5plus"]) for (const r of permits) large5.set(`${r.geoid}|${r.year}`, num(r.units_5p) ?? 0);
  const largeOf = (g: string, y: number) => large5.get(`${g}|${y}`) ?? 0;

  const rows: Row[] = [];
  const stateRows: { origin: number; state: string; actual: number; model: number; p10: number; p90: number; pt: Record<F, number> }[] = [];
  // D-143 humming cells: coverage at central range levels 10–90%, mid-rank PIT and widths, accumulated per cell and per state.
  const HUMMING = values["humming-rows"];
  // P0 evaluation contract (--eval-forecasts): the forecasts behind the humming cells and the benchmark table, saved so
  // every score recomputes without a rerun (pipeline/eval_recompute.py). Reporting only: nothing else changes.
  const EVALF = values["eval-forecasts"];
  if (EVALF && !HUMMING) throw new Error("--eval-forecasts needs --humming-rows (the county-year draws it saves are kept for the humming cells)");
  const evalRows: Record<string, unknown>[] = [];
  /** A draw set at the outcome: the quantiles the humming cells use (central ranges at LEVELS, p10-p90 for widths) and
   *  the mid-rank PIT (the only outcome-dependent field; a quantile grid cannot reproduce the PIT of the draws). */
  const gridOf = (a: number, draws: ArrayLike<number>) => {
    const s = Float64Array.from(draws).sort();
    let below = 0, equal = 0;
    for (const x of s) { if (x < a) below++; else if (x === a) equal++; }
    const q = (u: number) => quantile(s, u);
    return { lo: LEVELS.map((L) => q((1 - L) / 2)), hi: LEVELS.map((L) => q((1 + L) / 2)), q10: q(0.1), q25: q(0.25), q50: q(0.5), q75: q(0.75), q90: q(0.9),
      pit: (below + 0.5 * equal) / s.length };
  };
  const G3P: { by_origin: Record<string, Record<string, DispersionParams>> } | undefined = values["g3-params"] ? JSON.parse(readFileSync(values["g3-params"], "utf8")) : undefined;
  if (G3P && (values["split-5plus"] || values["metro-first"])) throw new Error("--g3-params applies to the production county path only");
  let g3Applied = 0;
  const SHORT = values["short-rows"];
  const SHORT_K = Number(values["short-years"]);
  if (SHORT && !(Number.isInteger(SHORT_K) && SHORT_K >= 1 && SHORT_K <= H)) throw new Error("--short-years must be an integer 1..5");
  const shortRows: { o: number; g: string; s: string; t: string; h: number; a: number; p10: number; p25: number; p50: number; p75: number; p90: number }[] = [];
  const stateQ: { o: number; s: string; a: number; q: Record<string, number>; g: string[] }[] = [];
  const shortState: { o: number; s: string; h: number; a: number; n: number; m: number; p10: number; p25: number; p75: number; p90: number }[] = [];
  const LEVELS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9];
  type Cell = { n: number; hits: number[]; hist: number[]; w80: number[]; w50: number[]; r80: number[]; r50: number[]; folds: Set<string>; clusters: Map<string, number[]>; oclusters: Map<number, number[]> };
  const cells = new Map<string, Cell>();
  const evalDraws = (a: number, draws: ArrayLike<number>) => {
    const s = Float64Array.from(draws).sort();
    let below = 0, equal = 0;
    for (const x of s) { if (x < a) below++; else if (x === a) equal++; }
    const q = (u: number) => quantile(s, u);
    const p50 = Math.max(1, q(0.5));
    return {
      hits: LEVELS.map((L) => (a >= q((1 - L) / 2) && a <= q((1 + L) / 2) ? 1 : 0)),
      pit: (below + 0.5 * equal) / s.length,
      w80: q(0.9) - q(0.1), w50: q(0.75) - q(0.25), r80: (q(0.9) - q(0.1)) / p50, r50: (q(0.75) - q(0.25)) / p50,
    };
  };
  const addCell = (key: string, state: string, origin: number, e: ReturnType<typeof evalDraws>) => {
    const c = cells.get(key) ?? cells.set(key, { n: 0, hits: LEVELS.map(() => 0), hist: Array(10).fill(0), w80: [], w50: [], r80: [], r50: [], folds: new Set(), clusters: new Map(), oclusters: new Map() }).get(key)!;
    const bin = Math.min(9, Math.floor(e.pit * 10));
    const cl = c.clusters.get(state) ?? c.clusters.set(state, Array(1 + LEVELS.length + 10).fill(0)).get(state)!;
    // D-324: the same counts by origin, for origin-block (time-blocked) intervals
    const oc = c.oclusters.get(origin) ?? c.oclusters.set(origin, Array(1 + LEVELS.length + 10).fill(0)).get(origin)!;
    c.n++; cl[0]!++; oc[0]!++;
    e.hits.forEach((h, k) => { c.hits[k]! += h; cl[1 + k]! += h; oc[1 + k]! += h; });
    c.hist[bin]!++; cl[1 + LEVELS.length + bin]!++; oc[1 + LEVELS.length + bin]!++;
    c.w80.push(e.w80); c.w50.push(e.w50); c.r80.push(e.r80); c.r50.push(e.r50);
    c.folds.add(`${state}|${origin}`);
  };
  const skippedStates: Record<number, string[]> = {};
  // D-324: every county and state the run drops, by origin (counts and codes only; no outcome values).
  const dropped: Record<number, {
    states_skipped_without_full_fit_window: string[]; counties_dropped_missing_fit_window_year: number; counties_dropped_by_state: Record<string, number>;
    counties_dropped: string[]; counties_in_skipped_states: number; counties_fitted_without_all_outcome_years: number; counties_without_outcome_by_state: Record<string, number>;
    fit_window_units: number; fit_window_units_in_dropped_counties: number; fit_window_units_in_skipped_states: number;
  }> = {};
  let successorScoredRows = 0;
  const statewidePartial: Record<number, string[]> = {};
  /** Baseline settings of one state's run at an origin (production unless overridden on the command line). */
  const settingsFor = (origin: number, rho: number, rangeErrors: ((g: string) => Float64Array | undefined) | undefined): BaselineSettings => ({
    horizonYears: H, firstReportYear: origin + 1 + BRIDGE, fitWindowYears: Wof(origin), startLevelYears: values["start-level"] ? Number(values["start-level"]) : v("start_level_years"),
    trendDamping: values.damping === "uniform" ? { value: 0.5, distribution: { type: "uniform", min: 0, max: 1 } }
      : values.damping !== undefined ? { value: Number(values.damping), distribution: { type: "fixed" } } : { value: damping.value, distribution: damping.distribution },
    shockCapLog: v("shock_cap_log"), shockScale: values["shock-scale"] ? Number(values["shock-scale"]) : 1, rangeErrors, rangeIndependence: independence,
    persistence: hw > 0 ? { value: rho, distribution: { type: "uniform", min: Math.max(0, rho - hw), max: Math.min(1, rho + hw) } } : { value: rho, distribution: { type: "fixed" } },
    draws: DRAWS, seed: v("seed"), centre: CENTRE, anchor: withCycleDrift(anchorFor(origin), origin),
  });
  /** A state's aligned county panel at an origin, or undefined when it lacks a full fit window (skipped). */
  const stateInputs = (origin: number) => {
    const out: { st: string; input: BaselineInput | undefined; excluded: string[]; windowUnits: number; excludedUnits: number }[] = [];
    for (const [st, recs] of Map.groupBy(permits.filter((r) => Number(r.year) <= origin), (r) => r.state_fips)) {
      const records: PermitRecord[] = recs.map((r) => ({ geoid: r.geoid, name: r.county_name, year: Number(r.year), units: num(r.units_total) }));
      const { input, excluded } = alignCounties(records, Wof(origin));
      // D-324: what the counties dropped for a missing fit-window year carried in the window (a count, for the drop record).
      const ex = new Set(excluded.map((e) => e.geoid)), y0 = input.years[0] ?? Infinity;
      let windowUnits = 0, excludedUnits = 0;
      for (const r of records) if (r.year >= y0 && r.units != null && Number.isFinite(r.units)) { windowUnits += r.units; if (ex.has(r.geoid)) excludedUnits += r.units; }
      const meta = { excluded: [...ex].sort(), windowUnits, excludedUnits };
      if (input.counties.length < 2 || input.years.at(-1) !== origin || input.years.length < Wof(origin)) { out.push({ st, input: undefined, ...meta }); continue; }
      out.push({ st, input, ...meta });
    }
    return out;
  };
  const futureOf = (geoid: string, origin: number) => Array.from({ length: H }, (_, k) => actual.get(`${geoid}|${origin + 1 + BRIDGE + k}`) ?? NaN);

  // E-120 (D-154) metro-first candidate: aggregates (a metro area's counties inside one state; the state's non-metro
  // remainder) forecast by the baseline's method, then allocated to counties by pooled shares with share-allocation
  // noise. k, the share errors and the aggregate range widths are estimated out of sample for every scored state and
  // origin: rows of the pool origins whose five-year windows do not overlap the origin, from OTHER states only.
  // E-137 (D-177): groups "state" = one aggregate per state (no delineation); state_cycle = a JSON file
  // { by_origin: { "<origin>": { "<state FIPS>": { f, errors } } } }: the state cycle forecast as a log factor f on the state's
  // recent level (five-year median = 5 x the aggregate's mean annual units over the start-level years x exp(f)) and its
  // centred, sorted out-of-sample log errors (range widths); the state aggregate's draws are calibrated to those widths and
  // scaled so their median equals that median, then allocated to counties by the E-120 shares.
  type MF = { delineations?: string; groups?: "state"; state_cycle?: string; pool_origins: number[]; k_grid: number[]; fixed_k?: number; share_bands: number[]; group_bands: number[] };
  const MFC = values["metro-first"] ? JSON.parse(readFileSync(values["metro-first"], "utf8")) as MF : undefined;
  const SL = values["start-level"] ? Number(values["start-level"]) : v("start_level_years");
  const band = (x: number, cuts: number[]) => { let b = 0; while (b < cuts.length && x >= cuts[b]!) b++; return b; };
  let mf: undefined | {
    groupOf: (origin: number, st: string) => (g: string) => string;
    fold: (origin: number, st: string | null) => { k: number; fitMeanAbs: number; share: Map<number, Float64Array>; group: Map<number, Float64Array>; nShare: number; nGroup: number };
    folds: Map<string, { k: number }>; meta: Record<string, unknown>; fallbacks: { group: number; share: number };
    stateCycle?: (origin: number, st: string) => { f: number; errors: Float64Array };
  };
  if (MFC) {
    if (values.geography !== "county") throw new Error("--metro-first: county geography only");
    if (MFC.groups !== undefined && MFC.groups !== "state") throw new Error('--metro-first: groups must be "state" when given');
    if (MFC.state_cycle && MFC.groups !== "state") throw new Error("--metro-first: state_cycle needs groups \"state\"");
    if (!MFC.groups && !MFC.delineations) throw new Error("--metro-first: delineations needed unless groups is \"state\"");
    const del = MFC.groups === "state" ? undefined : JSON.parse(readFileSync(MFC.delineations!, "utf8")) as { origin_vintage: Record<string, string>; vintages: Record<string, Record<string, string>> };
    const groupOf = (origin: number, st: string) => {
      if (!del) return (_g: string) => `S|${st}`;
      const vin = del.origin_vintage[String(origin)] ?? (origin > 2025 ? del.origin_vintage["2025"] : undefined);
      const cb = vin ? del.vintages[vin] : undefined;
      if (!cb) throw new Error(`--metro-first: no delineation vintage for origin ${origin}`);
      return (g: string) => (cb[g] ? `M${cb[g]}|${st}` : `R|${st}`);
    };
    type GRow = { o: number; s: string; n3: number; e: number };
    type SRow = ShareRow & { o: number; s: string; n3: number };
    const gRows: GRow[] = [], sRows: SRow[] = [];
    for (const po of MFC.pool_origins) {
      for (const { st, input } of stateInputs(po)) {
        if (!input) continue;
        const gr = buildGroups(input, groupOf(po, st));
        const run = runBaseline(gr.input, settingsFor(po, estimatePersistence(gr.input, W).rho, undefined));
        gr.members.forEach((mem, j) => {
          const fut = mem.map((i) => futureOf(input.counties[i]!.geoid, po).reduce((a, b) => a + b, 0));
          if (fut.some((x) => !Number.isFinite(x))) return; // a member without all five outcome years: group not in the pool
          const A = fut.reduce((a, b) => a + b, 0);
          const rec = mem.map((i) => meanOfArr(input.counties[i]!.units.slice(-SL)));
          gRows.push({ o: po, s: st, n3: SL * rec.reduce((a, b) => a + b, 0), e: logError(A, run.counties[j]!.total.p50) });
          if (mem.length > 1) mem.forEach((i, m) => sRows.push({ o: po, s: st, group: `${po}|${gr.input.counties[j]!.geoid}`, recent: rec[m]!, longRun: meanOfArr(input.counties[i]!.units.slice(-W)), actual: fut[m]!, groupActual: A, n3: SL * rec[m]! }));
        });
      }
    }
    const cache = new Map<string, ReturnType<NonNullable<typeof mf>["fold"]>>();
    const folds = new Map<string, { k: number }>();
    const fold = (origin: number, st: string | null) => {
      const key = `${origin}|${st}`;
      const hit = cache.get(key);
      if (hit) return hit;
      const okO = (o: number) => st === null || (o !== origin && Math.abs(o - origin) >= H);
      const sr = sRows.filter((r) => okO(r.o) && r.s !== st), gr = gRows.filter((r) => okO(r.o) && r.s !== st);
      if (!sr.length || !gr.length) throw new Error(`--metro-first: empty pool for origin ${origin}, state ${st}`);
      const fit = MFC.fixed_k !== undefined ? { k: MFC.fixed_k, meanAbs: NaN } : fitPoolingK(sr, SL, MFC.k_grid);
      const se = shareErrors(sr, SL, fit.k); // in the order of sr
      const share = new Map<number, Float64Array>();
      for (const [b, es] of Map.groupBy(se.map((e, i) => ({ e, b: band(sr[i]!.n3, MFC.share_bands) })), (x) => x.b)) share.set(b, centredSorted(es.map((x) => x.e)));
      const group = new Map<number, Float64Array>();
      for (const [b, rs] of Map.groupBy(gr, (r) => band(r.n3, MFC.group_bands))) group.set(b, centredSorted(rs.map((r) => r.e)));
      const out = { k: fit.k, fitMeanAbs: fit.meanAbs, share, group, nShare: sr.length, nGroup: gr.length };
      cache.set(key, out);
      if (st !== null) folds.set(key, { k: fit.k });
      return out;
    };
    const sc = MFC.state_cycle ? JSON.parse(readFileSync(MFC.state_cycle, "utf8")) as { by_origin: Record<string, Record<string, { f: number; errors: number[] }>> } : undefined;
    if (sc) for (const [o, m] of Object.entries(sc.by_origin)) for (const [st, x] of Object.entries(m)) {
      if (!Number.isFinite(x.f) || !Array.isArray(x.errors) || x.errors.length < 2 || x.errors.some((e, i) => !Number.isFinite(e) || (i > 0 && e < x.errors[i - 1]!))) {
        throw new Error(`--metro-first state_cycle: origin ${o}, state ${st}: f must be finite, errors sorted finite numbers (>= 2)`);
      }
    }
    const stateCycle = sc ? (origin: number, st: string) => {
      const x = sc.by_origin[String(origin)]?.[st];
      if (!x) throw new Error(`--metro-first state_cycle: no entry for origin ${origin}, state ${st}`);
      return { f: x.f, errors: Float64Array.from(x.errors) };
    } : undefined;
    mf = { groupOf, fold, folds, stateCycle, fallbacks: { group: 0, share: 0 }, meta: { config: values["metro-first"], sha256: sha256(values["metro-first"]!), settings: MFC, ...(MFC.delineations ? { delineations_sha256: sha256(MFC.delineations) } : {}), ...(MFC.state_cycle ? { state_cycle_sha256: sha256(MFC.state_cycle) } : {}), pool_group_rows: gRows.length, pool_share_rows: sRows.length } };
    if (values["write-metro-pools"]) {
      const all = fold(-1, null);
      const ser = (m: Map<number, Float64Array>) => Object.fromEntries([...m].sort((a, b) => a[0] - b[0]).map(([b, e]) => [b, Array.from(e, (x) => +x.toFixed(4))]));
      writeFileSync(values["write-metro-pools"], JSON.stringify({
        description: "E-120 metro-first pools on all pool origins and all states (production values if adopted): pooling k, share-allocation errors by county recent-permit band, aggregate range widths by aggregate recent-permit band (centred, sorted log errors).",
        pool_origins: MFC.pool_origins, k: all.k, k_fit_mean_abs_share_error: +all.fitMeanAbs.toFixed(5), share_bands: MFC.share_bands, group_bands: MFC.group_bands,
        n_share_rows: all.nShare, n_group_rows: all.nGroup, sealed_excluded: { county_years_dropped: sealedDropped, file: SEALED_FILE }, delineations: MFC.delineations ?? null, delineations_sha256: MFC.delineations ? sha256(MFC.delineations) : null, ...(MFC.groups ? { groups: MFC.groups } : {}),
        share_errors: ser(all.share), group_errors: ser(all.group),
      }) + "\n");
    }
  }

  // E-152 (D-200) split-5plus candidate: k and the 5+ share-allocation errors out of sample for every scored state and
  // origin (rows of the pool origins whose windows do not overlap it, OTHER states only), as E-120's shares.
  // share_noise false: a reported-only diagnostic switch (post-result, E-152 review): no share-allocation noise.
  type SPCfg = { pool_origins: number[]; k_grid: number[]; share_bands: number[]; fixed_k?: number; share_noise?: boolean };
  const SPC = values["split-5plus"] ? JSON.parse(readFileSync(values["split-5plus"], "utf8")) as SPCfg : undefined;
  if (SPC && (values["metro-first"] || values["cycle-drift"])) throw new Error("--split-5plus is a separate candidate (E-152); not combined");
  if (SPC && values.geography !== "county") throw new Error("--split-5plus: county geography only");
  let sp: undefined | { fold: (origin: number, st: string | null) => { k: number; fitMeanAbs: number; share: Map<number, Float64Array>; nShare: number }; fallbacks: { share: number }; folds: Map<string, number> };
  if (SPC) {
    type SRow = ShareRow & { o: number; s: string; n3: number };
    const sRows: SRow[] = [];
    for (const po of SPC.pool_origins) {
      for (const { st, input } of stateInputs(po)) {
        if (!input) continue;
        const { big } = splitPanels(input, largeOf);
        const fut = big.counties.map((c) => Array.from({ length: H }, (_, k) => large5.get(`${c.geoid}|${po + 1 + k}`)));
        if (fut.some((f) => f.some((x) => x === undefined))) continue; // a county without all five outcome years: the state's group not in the pool
        const fn = fut as number[][];
        const A = fn.reduce((a, f) => a + f.reduce((x, y) => x + y, 0), 0);
        big.counties.forEach((c, i) => {
          const rec = meanOfArr(c.units.slice(-SL));
          sRows.push({ o: po, s: st, group: `${po}|${st}`, recent: rec, longRun: meanOfArr(c.units.slice(-W)), actual: fn[i]!.reduce((x, y) => x + y, 0), groupActual: A, n3: SL * rec });
        });
      }
    }
    const cache = new Map<string, ReturnType<NonNullable<typeof sp>["fold"]>>();
    const folds = new Map<string, number>();
    const fold = (origin: number, st: string | null) => {
      const key = `${origin}|${st}`;
      const hit = cache.get(key);
      if (hit) return hit;
      const sr = sRows.filter((r) => st === null || (r.s !== st && r.o !== origin && Math.abs(r.o - origin) >= H));
      if (!sr.length) throw new Error(`--split-5plus: empty pool for origin ${origin}, state ${st}`);
      const fit = SPC.fixed_k !== undefined ? { k: SPC.fixed_k, meanAbs: NaN } : fitPoolingK(sr, SL, SPC.k_grid);
      const se = shareErrors(sr, SL, fit.k);
      const share = new Map<number, Float64Array>();
      for (const [b, es] of Map.groupBy(se.map((e, i) => ({ e, b: band(sr[i]!.n3, SPC.share_bands) })), (x) => x.b)) share.set(b, centredSorted(es.map((x) => x.e)));
      const out = { k: fit.k, fitMeanAbs: fit.meanAbs, share, nShare: sr.length };
      cache.set(key, out);
      if (st !== null) folds.set(key, fit.k);
      return out;
    };
    sp = { fold, fallbacks: { share: 0 }, folds };
    if (values["write-split-pools"]) {
      const all = fold(-1, null);
      writeFileSync(values["write-split-pools"], JSON.stringify({
        description: "E-152 split-5plus pools on all pool origins and all states (production values if adopted): pooling k and the 5+ share-allocation errors by county recent-5+-permit band (centred, sorted log errors).",
        pool_origins: SPC.pool_origins, k: all.k, k_fit_mean_abs_share_error: +all.fitMeanAbs.toFixed(5), share_bands: SPC.share_bands, n_share_rows: all.nShare,
        sealed_excluded: { county_years_dropped: sealedDropped, file: SEALED_FILE }, group: "state",
        share_errors: Object.fromEntries([...all.share].sort((a, b) => a[0] - b[0]).map(([b, e]) => [b, Array.from(e, (x) => +x.toFixed(4))])),
      }) + "\n");
    }
  }

  for (const origin of ORIGINS) {
    const pool = poolFor(origin);
    const wByF = pool ? Object.fromEntries(FORECASTERS.map((f) => [f, widths(pool, f)])) as Record<F, Map<string, Float64Array>> : undefined;
    if (pool) pools[origin] = { origins: [...new Set(pool.map((r) => r.o))].sort(), n_by_type: Object.fromEntries([...(wByF!.model)].map(([t, e]) => [t, e.length])) };
    if (pool && pool.length === 0 && !E188) throw new Error(`origin ${origin}: no calibration rows outside its outcome window`);
    // E-188: an origin without an origin-safe pool has point forecasts only (no ranges for any arm).
    const rangeErrors = wByF && pool!.length ? (g: string) => wByF.model.get(cls(g)) : undefined;
    const drop = { states_skipped_without_full_fit_window: [] as string[], counties_dropped_missing_fit_window_year: 0, counties_dropped_by_state: {} as Record<string, number>,
      counties_dropped: [] as string[], counties_in_skipped_states: 0, counties_fitted_without_all_outcome_years: 0, counties_without_outcome_by_state: {} as Record<string, number>,
      fit_window_units: 0, fit_window_units_in_dropped_counties: 0, fit_window_units_in_skipped_states: 0 };
    dropped[origin] = drop;
    for (const { st, input, excluded, windowUnits, excludedUnits } of stateInputs(origin)) {
      drop.fit_window_units += windowUnits;
      // A state without a full fit window before the origin is skipped (retrocast refits: Connecticut has no 1990s counties).
      if (!input) {
        (skippedStates[origin] ??= []).push(st);
        drop.states_skipped_without_full_fit_window.push(st);
        drop.counties_in_skipped_states += new Set(permits.filter((r) => r.state_fips === st && Number(r.year) <= origin).map((r) => r.geoid)).size;
        drop.fit_window_units_in_skipped_states += windowUnits;
        continue;
      }
      if (excluded.length) {
        drop.counties_dropped_missing_fit_window_year += excluded.length;
        drop.counties_dropped_by_state[st] = excluded.length;
        drop.counties_dropped.push(...excluded);
        drop.fit_window_units_in_dropped_counties += excludedUnits;
      }
      let res;
      let e188Pre: { total: Float64Array[]; years: Float64Array[][] } | undefined;
      if (sp) {
        const f = sp.fold(origin, st);
        const rho = estimatePersistence(input, W).rho;
        res = runSplitFirst(input, largeOf, settingsFor(origin, rho, rangeErrors), { groupOf: () => `S|${st}`, poolingK: f.k,
          shareErrors: SPC!.share_noise === false ? undefined : (_g, n) => { const e = f.share.get(band(n, SPC!.share_bands)); if (!e) sp!.fallbacks.share++; return e; } });
      } else if (mf) {
        const f = mf.fold(origin, st);
        const gr = buildGroups(input, mf.groupOf(origin, st));
        const n3 = new Map(gr.input.counties.map((c) => [c.geoid, SL * meanOfArr(c.units.slice(-SL))]));
        const m = mf;
        const cyc = m.stateCycle?.(origin, st);
        const gw = cyc ? (_gid: string) => cyc.errors
          : (gid: string) => { const e = f.group.get(band(n3.get(gid)!, MFC!.group_bands)); if (!e) m.fallbacks.group++; return e; };
        const gs0 = settingsFor(origin, estimatePersistence(gr.input, W).rho, gw);
        // Aggregates are not counties: an anchor drift by county type would not apply to them (none in production).
        const gs: BaselineSettings = { ...gs0, ...(gs0.anchor ? { anchor: { ...gs0.anchor, drift: undefined } } : {}) };
        const run = runBaseline(gr.input, gs, { keepCountyYearDraws: true });
        // E-137: one aggregate (the state); its median set to the state cycle forecast H x recent level x exp(f)
        if (cyc) scaleGroupDraws(run, 0, H * meanOfArr(gr.input.counties[0]!.units.slice(-SL)) * Math.exp(cyc.f));
        res = allocateToCounties(input, gr, run, gs, { poolingK: f.k, shareErrors: (_g, n) => { const e = f.share.get(band(n, MFC!.share_bands)); if (!e) m.fallbacks.share++; return e; } });
      } else {
        const rho = estimatePersistence(input, Wof(origin)).rho;
        // E-188: simulate once without range calibration, keep the draws for the E-188 arms, then calibrate freeze-3 exactly
        // as runBaseline does (same errors, independence and seed), so every freeze-3 output equals a run without --e188.
        res = runBaseline(input, settingsFor(origin, rho, E188 ? undefined : rangeErrors), { keepCountyDraws: true, keepCountyYearDraws: Boolean(HUMMING) || Boolean(SHORT) || Boolean(G3P) || Boolean(E188) });
        if (E188) {
          e188Pre = { total: res.countyTotalDraws!.map((t) => Float64Array.from(t)), years: res.countyYearDraws!.map((ys) => ys.map((y) => Float64Array.from(y))) };
          if (rangeErrors) for (const [i, c] of res.counties.entries()) {
            const errs = rangeErrors(c.geoid);
            if (!(errs && errs.length > 1)) continue;
            calibrateDraws(res.countyTotalDraws![i]!, res.countyYearDraws![i]!, errs, independence, (v("seed") ^ hashGeoid(c.geoid)) >>> 0);
            c.total = range(res.countyTotalDraws![i]!);
            c.byYear = res.countyYearDraws![i]!.map((y) => range(y));
          }
        }
        const g3o = G3P?.by_origin[String(origin)];
        if (g3o) for (const [i, c] of res.counties.entries()) {
          const p = g3o[c.geoid];
          if (!p) continue;
          const pre = c.total.p50, preYears = c.byYear.map((y) => y.p50);
          if (p.shape === "nb_annual") applyAnnualDispersion(res.countyTotalDraws![i]!, res.countyYearDraws![i]!, p.sizes ?? []);
          else applyDispersion(res.countyTotalDraws![i]!, res.countyYearDraws![i]!, p);
          c.total = range(res.countyTotalDraws![i]!);
          if (c.total.p50 !== pre) throw new Error(`--g3-params: median moved for ${c.geoid} at ${origin}`);
          c.byYear = res.countyYearDraws![i]!.map((y) => range(y));
          if (p.shape === "nb_annual" && c.byYear.some((y, h) => y.p50 !== preYears[h])) throw new Error(`--g3-params: a year median moved for ${c.geoid} at ${origin}`);
          g3Applied++;
        }
      }
      if (SHORT) {
        const r3s = (x: number) => Math.round(x * 1000) / 1000;
        if (!res.countyYearDraws) throw new Error("--short-rows: county-year draws not kept (not supported with --metro-first)");
        const q4 = (d: Float64Array) => { const s = Float64Array.from(d).sort(); return { p10: r3s(sortedQuantile(s, 0.1)), p25: r3s(sortedQuantile(s, 0.25)), p50: r3s(sortedQuantile(s, 0.5)), p75: r3s(sortedQuantile(s, 0.75)), p90: r3s(sortedQuantile(s, 0.9)) }; };
        for (const [i, c] of res.counties.entries()) {
          for (let h = 0; h < SHORT_K; h++) {
            const y = actual.get(`${c.geoid}|${origin + 1 + BRIDGE + h}`);
            if (y === undefined || !Number.isFinite(y)) continue;
            shortRows.push({ o: origin, g: c.geoid, s: st, t: cls(c.geoid), h: h + 1, a: y, ...q4(res.countyYearDraws![i]![h]!) });
          }
        }
        for (let h = 0; h < SHORT_K; h++) {
          const yd = new Float64Array(DRAWS);
          let a = 0, n = 0;
          for (const [i, c] of res.counties.entries()) {
            const y = actual.get(`${c.geoid}|${origin + 1 + BRIDGE + h}`);
            if (y === undefined || !Number.isFinite(y)) continue;
            const cy = res.countyYearDraws![i]![h]!;
            for (let k = 0; k < DRAWS; k++) yd[k]! += cy[k]!;
            a += y; n++;
          }
          if (n) { const qq = q4(yd); shortState.push({ o: origin, s: st, h: h + 1, a, n, m: qq.p50, p10: qq.p10, p25: qq.p25, p75: qq.p75, p90: qq.p90 }); }
        }
      }
      const sl = v("start_level_years");
      const meanOf = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
      let stR = 0, stL = 0;
      for (const cs of input.counties) { const w = cs.units.slice(-Wof(origin)); stR += meanOf(w.slice(-sl)); stL += meanOf(w); }
      // E-188: this state's rows in the pools file, freeze-3 points (median of the draws before range calibration) and
      // per-draw state sums by arm over the state's E-188 rows.
      const e188Rows = new Map<string, (string | number | null)[]>(E188D ? E188D.origins[String(origin)]!.rows.filter((r) => r[1] === st).map((r) => [r[0] as string, r]) : []);
      const e188F3pt = e188Pre ? e188Pre.total.map((t) => range(t).p50) : [];
      const e188Sums = new Map<string, Float64Array>();
      const e188State = new Map<string, { a: number; n: number; pt: Record<string, number> }>();
      const e188Add = (_st: string, arm: string, d: Float64Array) => { const a = e188Sums.get(arm) ?? e188Sums.set(arm, new Float64Array(DRAWS)).get(arm)!; for (let k = 0; k < DRAWS; k++) a[k]! += d[k]!; };
      const e188Shocks = new Map<string, Float64Array>();
      // D-327: with the regime rule the state draws from its pick (its own regime's pool, or "all" below the 60-row floor).
      const e188Shock = (s0: string, o0: number, pv: string, P: E188Pools) => {
        const pick = P.state_pick ? (P.state_pick[s0] ?? "all") : "all";
        const pool = pick === "all" ? P.state[pv] : P.state_regime?.[pick]?.[pv];
        if (!pool) throw new Error(`--e188: no state shock pool ${pick} for ${s0} at ${o0} (${pv})`);
        return e188Shocks.get(pv) ?? e188Shocks.set(pv, stateShockDraws(poolArr(`S|${pv}|${o0}|${pick}`, pool), DRAWS, e188StateSeed(v("seed"), s0, o0))).get(pv)!;
      };
      const scored: number[] = [];
      const ssum = Object.fromEntries(FORECASTERS.map((f) => [f, 0])) as Record<F, number>;
      let sa = 0;
      for (const [i, c] of res.counties.entries()) {
        const fut = Array.from({ length: H }, (_, k) => actual.get(`${c.geoid}|${origin + 1 + BRIDGE + k}`) ?? NaN);
        if (fut.some((x) => !Number.isFinite(x))) continue;
        const hist = input.counties[i]!.units;
        const last10 = hist.slice(-10), n = last10.length, xm = (n - 1) / 2, ym = last10.reduce((a, b) => a + b, 0) / n;
        const slope = last10.reduce((s, y, k) => s + (k - xm) * (y - ym), 0) / last10.reduce((s, _, k) => s + (k - xm) ** 2, 0);
        const win = hist.slice(-Wof(origin)), yT = win.at(-1)!, d = (yT - win[0]!) / (win.length - 1);
        const pt: Record<F, number> = {
          model: c.total.p50,
          avg5: (hist.slice(-5).reduce((a, b) => a + b, 0) / 5) * H,
          last3: (hist.slice(-3).reduce((a, b) => a + b, 0) / 3) * H,
          last1: yT * H,
          // D-324: with --bridge-years 1 the drift and trend step to horizon years 2-6 (before D-324 they stayed on years 1-5).
          drift: Array.from({ length: H }, (_, k) => Math.max(0, yT + (k + 1 + STEP) * d)).reduce((a, b) => a + b, 0),
          trend10: Array.from({ length: H }, (_, k) => Math.max(0, ym + slope * (n - 1 - xm + 1 + k + STEP))).reduce((a, b) => a + b, 0),
          builder: BUILDER ? yT * H * builderFactor(origin) : NaN,
        };
        const t = cls(c.geoid);
        const lo: Partial<Record<F, number>> = { model: c.total.p10 }, hi: Partial<Record<F, number>> = { model: c.total.p90 };
        if (wByF) for (const f of BENCHMARKS) {
          const e = wByF[f].get(t);
          if (e && e.length > 1) { lo[f] = pt[f] * Math.exp(sortedQuantile(e, 0.1)); hi[f] = pt[f] * Math.exp(sortedQuantile(e, 0.9)); }
        }
        const act = fut.reduce((a, b) => a + b, 0);
        if (successorsApplied) for (let y = origin - Wof(origin) + 1; y <= origin + H + BRIDGE; y++) if (successorsApplied.mapped.has(`${c.geoid}|${y}`)) { successorScoredRows++; break; }
        rows.push({ origin, geoid: c.geoid, state: st, type: t, actual: act, scale: naiveScale(win), pt, lo, hi, yearsActual: fut, yearsModel: c.byYear.map((y) => y.p50), longRun: meanOf(win), stateRecent: stR, stateLong: stL, ...(values["row-quantiles"] ? { q: quantiles(res.countyTotalDraws![i]!) } : {}) });
        if (E188D && e188Pre) {
          const eo = E188D.origins[String(origin)]!;
          const row = e188Rows.get(c.geoid);
          if (row) {
            const [, , rt, rb, , mC, m3, m4, m5, normal] = row as [string, string, string, number, number, number, number, number, number, number | null];
            if (rt !== t) throw new Error(`--e188: county type of ${c.geoid} at ${origin} is ${rt} in the pools file and ${t} here`);
            const Mv: Record<E188Variant, number> = { champion: mC, no_C1: mC, no_C2: mC, no_C3: m3, no_C4: m4, no_C5: m5 };
            // the pools file's medians against model/src/e188.ts on this run's own series (counties without mapped years)
            const yrs = Array.from({ length: 5 }, (_, k) => origin - 4 + k);
            const ser = yrs.map((y) => series14.get(`${c.geoid}|${y}`));
            if (ser.every(Boolean) && !yrs.some((y) => successorsApplied?.mapped.has(`${c.geoid}|${y}`))) {
              const lv = (j: 0 | 1) => { const x = ser.map((p) => p![j]); return { last1: x[4]!, last3: (x[2]! + x[3]! + x[4]!) / 3, avg5: x.reduce((a, b) => a + b, 0) / 5 }; };
              const inp = { u14: lv(0), u5: lv(1), normal: normal ?? undefined, g: eo.g[st]!, k: eo.k_state?.[st] ?? E188D.k, gapOffset: eo.gap_offset?.[st] ?? 0 };
              for (const vv of ["champion", "no_C3", "no_C4", "no_C5"] as const) {
                const got = e188Point({ ...inp, beta: vv === "no_C5" ? 0 : eo.beta[vv]!.value }, vv).median;
                if (Math.abs(got - Mv[vv]) > 1e-6 * Math.max(1, Mv[vv])) throw new Error(`--e188: median of ${c.geoid} at ${origin} (${vv}) is ${Mv[vv]} in the pools file and ${got} by model/src/e188.ts`);
              }
              e188Check.medians_checked++;
            } else e188Check.counties_skipped_successor_years++;
            const P = eo.pools;
            const withRanges = Boolean(P && rangeErrors);
            const pts: Record<string, number> = { freeze3: e188F3pt[i]!, ...Mv };
            for (const b of E188_BENCH) pts[b] = pt[b];
            const qs: Record<string, number[]> = {};
            const qOf = (d: Float64Array) => { const so = Float64Array.from(d).sort(); return [0.1, 0.25, 0.5, 0.75, 0.9].map((u) => sortedQuantile(so, u)); };
            if (withRanges) {
              qs.freeze3 = qOf(res.countyTotalDraws![i]!);
              e188Add(st, "freeze3", res.countyTotalDraws![i]!);
              for (const arm of E188_ARMS) {
                const tot = Float64Array.from(e188Pre.total[i]!), yd = e188Pre.years[i]!.map((y) => Float64Array.from(y));
                const M = Mv[arm];
                anchorToMedian(tot, yd, M);
                if (arm === "no_C2") {
                  calibrateDraws(tot, yd, poolArr(`e|${origin}|${t}`, P!.type_e[t]!), independence, (v("seed") ^ hashGeoid(c.geoid)) >>> 0, { mapping: "log1p", median: M });
                } else {
                  const pv = arm === "no_C1" ? "champion" : arm;
                  const key = P!.county[pv]!.resolve[`${t}|${rb}`]!;
                  calibrateDrawsTwoLevel(tot, yd, M, poolArr(`${pv}|${origin}|${key}`, P!.county[pv]!.pools[key]!), e188Shock(st, origin, pv, P!),
                    e188CountySeed(v("seed"), c.geoid, origin), arm === "no_C1" ? "multiplicative" : "log1p");
                }
                qs[arm] = qOf(tot);
                e188Add(st, arm, tot);
              }
              // benchmark ranges by type from their own pool errors, mapped with C1 (criterion 2 under E-188)
              for (const b of E188_BENCH) {
                const e = wByF?.[b].get(t);
                if (e && e.length > 1) qs[b] = [0.1, 0.25, 0.5, 0.75, 0.9].map((u) => (u === 0.5 ? pt[b] : Math.max(0, (pt[b] + 1) * Math.exp(sortedQuantile(e, u)) - 1)));
              }
              e188Check.county_rows_with_ranges++;
            }
            e188Out.push(JSON.stringify({ k: "c", o: origin, g: c.geoid, s: st, t, b: rb, a: act, pt: pts, ...(withRanges ? { q: qs } : {}) }));
            e188Check.county_rows++;
            const sp2 = e188State.get(st) ?? e188State.set(st, { a: 0, n: 0, pt: {} }).get(st)!;
            sp2.a += act; sp2.n++;
            for (const [k2, x] of Object.entries(pts)) sp2.pt[k2] = (sp2.pt[k2] ?? 0) + x;
          } else e188Check.rows_without_pools_entry++;
        }
        if (HUMMING) {
          const e = evalDraws(act, res.countyTotalDraws![i]!);
          for (const k of ["county|total|all", `county|total|type=${t}`, `county|total|origin=${origin}`]) addCell(k, st, origin, e);
          for (let h = 0; h < H; h++) addCell(`county|h${h + 1}|all`, st, origin, evalDraws(fut[h]!, res.countyYearDraws![i]![h]!));
          if (EVALF) evalRows.push({ k: "c", o: origin, g: c.geoid, s: st, t, a: act, ya: fut, scale: naiveScale(win), pt, lo, hi,
            tot: gridOf(act, res.countyTotalDraws![i]!), h: fut.map((y, h) => gridOf(y, res.countyYearDraws![i]![h]!)) });
        }
        sa += act;
        scored.push(i);
        for (const f of FORECASTERS) if (f !== "model") ssum[f] += pt[f];
      }
      // Statewide: the model's draws summed over the same counties as the actual total (those with all five actual years),
      // so a county without outcomes (not reporting, restated or sealed) drops out of both sides.
      const sd = new Float64Array(DRAWS);
      for (const i of scored) { const td = res.countyTotalDraws![i]!; for (let k = 0; k < DRAWS; k++) sd[k]! += td[k]!; }
      const sr = range(sd);
      if (HUMMING && scored.length) {
        const e = evalDraws(sa, sd);
        for (const k of ["state|total|all", `state|total|origin=${origin}`]) addCell(k, st, origin, e);
        const sh: ReturnType<typeof gridOf>[] = [], sya: number[] = [];
        for (let h = 0; h < H; h++) {
          const yd = new Float64Array(DRAWS);
          let ya = 0;
          for (const i of scored) {
            const cy = res.countyYearDraws![i]![h]!;
            for (let k = 0; k < DRAWS; k++) yd[k]! += cy[k]!;
            ya += actual.get(`${res.counties[i]!.geoid}|${origin + 1 + BRIDGE + h}`)!;
          }
          addCell(`state|h${h + 1}|all`, st, origin, evalDraws(ya, yd));
          if (EVALF) { sh.push(gridOf(ya, yd)); sya.push(ya); }
        }
        if (EVALF) evalRows.push({ k: "s", o: origin, s: st, a: sa, ya: sya, counties: scored.length, p10: sr.p10, p50: sr.p50, p90: sr.p90,
          pt: { ...Object.fromEntries(BENCHMARKS.map((b) => [b, ssum[b]])), model: sr.p50 }, tot: gridOf(sa, sd), h: sh });
      }
      if (scored.length < res.counties.length) {
        (statewidePartial[origin] ??= []).push(`${st} (${scored.length}/${res.counties.length})`);
        dropped[origin]!.counties_fitted_without_all_outcome_years += res.counties.length - scored.length;
        dropped[origin]!.counties_without_outcome_by_state[st] = res.counties.length - scored.length;
      }
      if (E188D) for (const [s0, x] of e188State) {
        const qOf = (d: Float64Array) => { const so = Float64Array.from(d).sort(); return [0.1, 0.25, 0.5, 0.75, 0.9].map((u) => sortedQuantile(so, u)); };
        const q = Object.fromEntries([...e188Sums].map(([arm, d]) => [arm, qOf(d)]));
        e188Out.push(JSON.stringify({ k: "s", o: origin, s: s0, a: x.a, n: x.n, pt: x.pt, ...(e188Sums.size ? { q } : {}) }));
        e188Check.state_rows++;
      }
      ssum.model = sr.p50;
      if (scored.length) stateRows.push({ origin, state: st, actual: sa, model: sr.p50, p10: sr.p10, p90: sr.p90, pt: ssum });
      if (scored.length && values["state-quantile-rows"]) stateQ.push({ o: origin, s: st, a: sa, q: quantiles(sd), g: scored.map((i) => res.counties[i]!.geoid) });
    }
  }

  const BAND = (a: number) => (a < 20 ? "under_20" : a <= 100 ? "20_to_100" : "over_100");
  // D-324: bands by the county's as-of size at the origin, permits in the five years before it (the avg5 point, as D-207);
  // before D-324 (--pre-d324) by the actual five-year outcome, which conditions the breakdown on what it scores.
  const sizeOf = (r: Row) => (PRE ? r.actual : r.pt.avg5);
  const compare = (rs: Row[], score: (r: Row, f: F) => number | null, b: F) => {
    const ok = rs.filter((r) => score(r, b) !== null && score(r, "model") !== null);
    if (ok.length < 2) return null;
    const d = ok.map((r) => score(r, b)! - score(r, "model")!), g = ok.map((r) => r.state);
    const m = clusteredMean(d, g), ci = clusterBootstrapCI(d, g, REPS, 58);
    return { benchmark_minus_model: r4(m.mean), se_clustered_by_state: r4(m.se), states: m.clusters, n: m.n, bootstrap_ci95: [r4(ci[0]), r4(ci[1])], verdict: verdict(m, ci) };
  };
  const absErr = (r: Row, f: F) => Math.abs(logError(r.actual, r.pt[f]));
  const isc = (r: Row, f: F) => (r.lo[f] === undefined ? null : intervalScoreLog(r.actual, r.lo[f]!, r.hi[f]!));
  const summarize = (rs: Row[]) => {
    const fc = Object.fromEntries(FORECASTERS.map((f) => {
      const e = rs.map((r) => logError(r.actual, r.pt[f]));
      const mase = rs.filter((r) => r.scale > 0).map((r) => Math.abs(r.actual - r.pt[f]) / (H * r.scale));
      const withI = rs.filter((r) => r.lo[f] !== undefined);
      const cov = withI.map((r) => (r.actual >= r.lo[f]! && r.actual <= r.hi[f]! ? 1 : 0));
      const covSe = withI.length > 1 ? clusteredMean(cov, withI.map((r) => r.state)).se : NaN;
      return [f, {
        mean_abs_log_error: r3(avg(e.map(Math.abs))), median_abs_log_error: r3(med(e.map(Math.abs))), bias_median_signed: r3(med(e)),
        mase_mean: r3(avg(mase)), mase_median: r3(med(mase)),
        ...(withI.length ? {
          interval_score_80: r3(avg(withI.map((r) => isc(r, f)!))),
          pinball_p10_p50_p90: r3(avg(withI.map((r) => (pinballLog(r.actual, r.lo[f]!, 0.1) + pinballLog(r.actual, r.pt[f], 0.5) + pinballLog(r.actual, r.hi[f]!, 0.9)) / 3))),
          coverage_80: r3(avg(cov)), coverage_80_se_by_state: r3(covSe),
        } : { interval_score_80: null, pinball_p10_p50_p90: null, coverage_80: null }),
      }];
    }));
    return {
      counties: rs.length, states: new Set(rs.map((r) => r.state)).size, mase_counties: rs.filter((r) => r.scale > 0).length,
      forecasters: fc,
      vs_model: Object.fromEntries(BENCHMARKS.map((b) => [b, { mean_abs_log_error: compare(rs, (r, f) => absErr(r, f), b), interval_score_80: compare(rs, isc, b) }])),
    };
  };
  const by = <K extends string | number>(key: (r: Row) => K, keys: K[]) => Object.fromEntries(keys.map((k) => [k, summarize(rows.filter((r) => key(r) === k))]));
  const yearErr = new Map<number, number[]>(), hErr = new Map<number, number[]>(), thErr = new Map<string, number[]>();
  for (const r of rows) for (let h = 0; h < H; h++) {
    const e = logError(r.yearsActual[h]!, r.yearsModel[h]!);
    (yearErr.get(r.origin + 1 + BRIDGE + h) ?? yearErr.set(r.origin + 1 + BRIDGE + h, []).get(r.origin + 1 + BRIDGE + h)!).push(e);
    (hErr.get(h + 1) ?? hErr.set(h + 1, []).get(h + 1)!).push(e);
    const k = `${r.type}|${h + 1}`;
    (thErr.get(k) ?? thErr.set(k, []).get(k)!).push(e);
  }
  const four = [2014, 2016, 2018, 2019];
  const out = {
    description: `Baseline back-test: five-year county permit totals from origins ${ORIGINS.join(", ")}; production baseline vs simple benchmarks (Stage A5; evaluation per E-058)`,
    draws: DRAWS,
    definitions: { ...Object.fromEntries(FORECASTERS.map((f) => [f, DEFINITIONS[f]])),
      ...(PRE ? {} : { size_band: "by_size_band: the county's as-of size at the origin, permits in the five years before it (the avg5 point; D-207, D-324): under 20, 20 to 100, over 100", horizon_years: `years ${1 + BRIDGE} to ${H + BRIDGE} after the origin` }),
      errors: "log((actual + 1) ÷ (estimate + 1)); + = estimate too low", interval_score_80: "Gneiting & Raftery (2007) with alpha 0.2 on log(units + 1); lower is better", mase: "|actual − estimate| ÷ (5 × the county's mean absolute one-year change in annual units over its fit window)", vs_model: "paired benchmark − model score (> 0 = model better); SE clustered by state over all origins; state-block bootstrap 95% CI; verdict per E-058 (beats if > 1.96 SE and CI excludes 0)" },
    all: summarize(rows),
    by_origin: by((r) => r.origin, ORIGINS),
    ...(four.every((o) => ORIGINS.includes(o)) && ORIGINS.length > 4 ? { original_four_origins: summarize(rows.filter((r) => four.includes(r.origin))) } : {}),
    by_type: by((r) => r.type, ["rural", "suburban", "urban"]),
    by_size_band: by((r) => BAND(sizeOf(r)), ["under_20", "20_to_100", "over_100"]),
    bias: {
      by_origin: Object.fromEntries(ORIGINS.map((o) => { const rs = rows.filter((r) => r.origin === o); return [o, { window: `${o + 1 + STEP}${PRE ? "\u2013" : "-"}${o + H + STEP}`, n: rs.length, model: r3(med(rs.map((r) => logError(r.actual, r.pt.model)))), avg5: r3(med(rs.map((r) => logError(r.actual, r.pt.avg5)))) }]; })),
      by_calendar_year_annual: Object.fromEntries([...yearErr].sort((a, b) => a[0] - b[0]).map(([y, e]) => [y, { n: e.length, median_signed: r3(med(e)) }])),
      by_horizon_year_annual: Object.fromEntries([...hErr].sort((a, b) => a[0] - b[0]).map(([h, e]) => [h, { n: e.length, median_signed: r3(med(e)) }])),
      // E-062: model median signed error of annual permits by county type and horizon year; five-year totals by type.
      by_type_horizon_year_annual: Object.fromEntries(["rural", "suburban", "urban"].map((t) => [t, Object.fromEntries(Array.from({ length: H }, (_, h) => [h + 1, r3(med(thErr.get(`${t}|${h + 1}`) ?? []))]))])),
      by_type_five_year_total: Object.fromEntries(["rural", "suburban", "urban"].map((t) => [t, r3(med(rows.filter((r) => r.type === t).map((r) => logError(r.actual, r.pt.model))))])),
    },
    ...(PRE ? {} : { dropped: {
      description: "D-324: what the run drops, by origin: states without a full fit window (skipped), counties with a missing year in the fit window (alignCounties), counties fitted but scored on neither side for lack of all five outcome years, and the fit-window permits the dropped counties and skipped states carried (shares of all fit-window permits in the data). Sealed county-years are dropped at load before this (settings.sealed_excluded).",
      by_origin: Object.fromEntries(Object.entries(dropped).map(([o, d]) => [o, { ...d, share_of_fit_window_units_dropped: r4(d.fit_window_units_in_dropped_counties / d.fit_window_units), share_of_fit_window_units_in_skipped_states: r4(d.fit_window_units_in_skipped_states / d.fit_window_units) }])),
      county_successors: successorsApplied ? { decision: "D-239 (production rule), D-324 (back-test)", file: successorsApplied.file, sha256: successorsApplied.sha256, old_codes_mapped: successorsApplied.old_codes_mapped,
        county_years_mapped: successorsApplied.county_years_mapped, county_years_not_mapped_current_county_has_own_row: successorsApplied.county_years_not_mapped_current_county_has_own_row,
        scored_rows_with_a_mapped_county_year: successorScoredRows } : "not applied (--pre-d324, an as-of folder or --geography place)",
    } }),
    statewide: {
      states: stateRows.length,
      median_abs_log_error: Object.fromEntries(FORECASTERS.map((f) => [f, r3(med(stateRows.map((r) => Math.abs(logError(r.actual, r.pt[f])))))])),
      coverage_80: r3(avg(stateRows.map((r) => (r.actual >= r.p10 && r.actual <= r.p90 ? 1 : 0)))),
      coverage_80_by_origin: Object.fromEntries(ORIGINS.map((o) => [o, r3(avg(stateRows.filter((r) => r.origin === o).map((r) => (r.actual >= r.p10 && r.actual <= r.p90 ? 1 : 0))))])),
      bias_median_signed: r3(med(stateRows.map((r) => logError(r.actual, r.model)))),
      // E-105 (--statewide-pairs): paired benchmark − model absolute log error of statewide five-year totals, SE clustered by state.
      ...(values["statewide-pairs"] ? {
      mean_abs_log_error: Object.fromEntries(FORECASTERS.map((f) => [f, r3(avg(stateRows.map((r) => Math.abs(logError(r.actual, r.pt[f])))))])),
      vs_model_mean_abs_log_error: Object.fromEntries(BENCHMARKS.map((b) => {
        const dd = stateRows.map((r) => Math.abs(logError(r.actual, r.pt[b])) - Math.abs(logError(r.actual, r.pt.model))), g = stateRows.map((r) => r.state);
        if (dd.length < 2) return [b, null];
        const m = clusteredMean(dd, g), ci = clusterBootstrapCI(dd, g, REPS, 105);
        return [b, { benchmark_minus_model: r4(m.mean), se_clustered_by_state: r4(m.se), states: m.clusters, n: m.n, bootstrap_ci95: [r4(ci[0]), r4(ci[1])], verdict: verdict(m, ci) }];
      })),
      } : {}),
    },
  };
  const withRows = values.rows === "yes" || (values.rows === "auto" && values.out !== "validation/baseline_backtest.json");
  const RD = 10 ** Number(values["row-decimals"]), rd = (x: number) => Math.round(x * RD) / RD;
  const extra: { rows?: OutRow[] } = withRows ? { rows: rows.map((r): OutRow => ({ o: r.origin, g: r.geoid, s: r.state, t: r.type, a: r.actual, m: rd(r.pt.model), p10: rd(r.lo.model!), p90: rd(r.hi.model!), avg5: rd(r.pt.avg5), last3: rd(r.pt.last3), last1: rd(r.pt.last1), drift: rd(r.pt.drift), trend10: rd(r.pt.trend10), ...(BUILDER ? { builder: rd(r.pt.builder) } : {}), ...(values["annual-rows"] ? { ya: r.yearsActual, ym: r.yearsModel.map(rd) } : {}), ...(values["anchor-rows"] ? { lr: r4(r.longRun)!, rs: r4(r.stateRecent)!, lrs: r4(r.stateLong)! } : {}), ...(r.q ? { q: Object.fromEntries(Object.entries(r.q).map(([k, x]) => [k, rd(x)])) } : {}) })) } : {};
  if (values["write-range-errors"]) {
    const byType = Object.fromEntries([...Map.groupBy(rows, (r) => r.type)].map(([t, rs]) => {
      const e = rs.map((r) => logError(r.actual, r.pt.model)).sort((a, b) => a - b);
      const m = e[Math.floor(e.length / 2)]!;
      return [t, { n: e.length, median_removed: +m.toFixed(4), errors: e.map((x) => +(x - m).toFixed(4)) }];
    }));
    const sealedNote = EXCLUDE ? `; sealed county-years dropped at load (${sealedDropped}; ${SEALED_FILE}, D-087)` : "; sealed county-years NOT dropped (--include-sealed)";
    writeFileSync(values["write-range-errors"], JSON.stringify({ description: "Centred log errors of five-year county permit totals by county type, baseline back-test (origins " + ORIGINS.join(", ") + sealedNote + (CENTRE !== "mean" ? `; centre ${CENTRE}` : "") + "); used to set baseline range width (E-036). Medians removed: width only.", by_type: byType }) + "\n");
  }
  const settings = {
    start_level: values["start-level"] ?? "yaml", damping: values.damping ?? "yaml", shock_scale: values["shock-scale"] ?? 1, origins: ORIGINS,
    ...(CENTRE !== "mean" ? { centre: CENTRE } : {}),
    ...(anchorFile ? { anchor: values.anchor ? { file: values.anchor, sha256: sha256(values.anchor), settings: anchorFile } : { source: "assumptions/baseline.yaml anchor_* (production)", settings: anchorFile } } : {}),
    ...(cycleFile ? { cycle_drift: { file: values["cycle-drift"], sha256: sha256(values["cycle-drift"]!), ...(cycleShape ? { shape: cycleFile.shape } : {}) } } : {}),
    ...(BUILDER ? { builder_rule: { file: values["builder-rule"], sha256: sha256(values["builder-rule"]!), threshold_points: BUILDER.threshold_points, cut: BUILDER.cut } } : {}),
    calibration, ...(calibration ? { independence, pools } : {}),
    ...(sp ? { split_5plus: { config: values["split-5plus"], sha256: sha256(values["split-5plus"]!), settings: SPC, band_fallbacks_without_pool_errors: sp.fallbacks,
      k_by_fold_counts: Object.fromEntries([...Map.groupBy([...sp.folds.values()], (k) => k)].sort((a, b) => a[0] - b[0]).map(([k, xs]) => [k, xs.length])) } } : {}),
    ...(mf ? { metro_first: { ...mf.meta, band_fallbacks_without_pool_errors: mf.fallbacks, k_by_fold_counts: Object.fromEntries([...Map.groupBy([...mf.folds.values()], (x) => x.k)].sort((a, b) => a[0] - b[0]).map(([k, xs]) => [k, xs.length])), k_by_origin: Object.fromEntries(ORIGINS.map((o) => [o, Object.fromEntries([...Map.groupBy([...mf!.folds].filter(([key]) => key.startsWith(`${o}|`)).map(([, x]) => x), (x) => x.k)].map(([k, xs]) => [k, xs.length]))])) } } : {}),
    ...(PRE ? {} : { scoring: "D-324", bridge_years: BRIDGE }),
    early_permits: early, sealed_excluded: EXCLUDE ? { county_years_dropped: sealedDropped, file: SEALED_FILE, geography: values.geography, rules: SEALED.filter((s) => values.geography === "county" || s.prefix.length === 2).map((s) => `${s.why}: ${s.prefix}* from ${s.from}`) } : null,
    states_skipped_without_full_fit_window: skippedStates, statewide_states_summed_over_counties_with_outcomes: statewidePartial, bootstrap_reps: REPS,
    ...(G3P ? { g3: { params_file: values["g3-params"], params_sha256: sha256(values["g3-params"]!), county_origins_reshaped: g3Applied } } : {}),
  };
  // Rows one per line (the file stays small enough to commit as a calibration input).
  const head = JSON.stringify({ settings, ...out }, null, 1);
  writeFileSync(values.out!, (extra.rows ? `${head.slice(0, -2)},\n "rows": [\n${extra.rows.map((r) => JSON.stringify(r)).join(",\n")}\n ]\n}` : head) + "\n");
  if (values["state-quantile-rows"]) {
    writeFileSync(values["state-quantile-rows"], JSON.stringify({ description: "State-origin rows (G1 pairing, D-209): actual five-year total over the counties with all five actual years, the model's five-year-total draw quantiles p05-p95 summed over the same counties, and those counties.", rows: stateQ }) + "\n");
  }
  if (SHORT) {
    writeFileSync(SHORT, JSON.stringify({ description: `First ${SHORT_K} forecast years scored alone (D-193, --short-rows): county rows per year with an outcome (a actual; p10-p90 of the year's draws, p50 the median) and state rows per year (draws summed over the state's counties with that year's outcome). Sealed county-years dropped at load.`, settings, short_years: SHORT_K }, null, 1).slice(0, -2)
      + `,\n "county_rows": [\n${shortRows.map((r) => JSON.stringify(r)).join(",\n")}\n ],\n "state_rows": [\n${shortState.map((r) => JSON.stringify(r)).join(",\n")}\n ]\n}\n`);
  }
  if (HUMMING) {
    const r3h = (x: number) => Math.round(x * 1000) / 1000;
    const medOf = (xs: number[]) => r3h(quantile(Float64Array.from(xs).sort(), 0.5));
    const doc = {
      description: `Baseline back-test calibration cells for the humming report (D-143), from the production draws of the benchmark-table run (${values["loo-rolling"] ? "rolling-origin ranges: only outcomes observed by each origin, D-206" : "leave-one-origin-out ranges"}, sealed county-years dropped). Coverage of central ranges at 10-90%, mid-rank PIT histogram (10 bins), median widths (absolute units; relative = width / max(1, p50)), observations, folds (distinct state x start-year) and per-state counts [n, hits at each level, PIT bins] for cluster bootstraps; and state-origin rows with the benchmark points.`,
      settings, main_output: values.out, main_output_sha256: sha256(values.out!), levels: LEVELS,
      cells: Object.fromEntries([...cells].sort((a, b) => a[0].localeCompare(b[0])).map(([k, c]) => [k, {
        n: c.n, folds: c.folds.size, coverage: c.hits.map((h) => r3h(h / c.n)), pit_hist: c.hist,
        median_width_abs: { 50: medOf(c.w50), 80: medOf(c.w80) }, median_width_rel: { 50: medOf(c.r50), 80: medOf(c.r80) },
        clusters: Object.fromEntries([...c.clusters].sort((a, b) => a[0].localeCompare(b[0]))),
        ...(PRE ? {} : { origin_clusters: Object.fromEntries([...c.oclusters].sort((a, b) => a[0] - b[0])) }),
      }])),
      state_columns: ["o", "s", "a", "p10", "p50", "p90", ...BENCHMARKS],
      state_rows: stateRows.map((r) => [r.origin, r.state, r.actual, r3h(r.p10), r3h(r.model), r3h(r.p90), ...BENCHMARKS.map((b) => r3h(r.pt[b]))]),
    };
    writeFileSync(HUMMING, JSON.stringify(doc) + "\n");
  }
  if (EVALF) {
    mkdirSync(dirname(EVALF), { recursive: true });
    writeFileSync(EVALF, gzipSync(evalRows.map((r) => JSON.stringify(r)).join("\n") + "\n", { level: 9 }));
  }
  if (E188D) {
    const meta = { k: "meta", experiment: "E-188", decision: "D-326", label: E188D.mode === "development" ? "development (seen)" : E188D.mode, window: E188D.window,
      bridge_years: BRIDGE, k_momentum: E188D.k, origins: ORIGINS, draws: DRAWS, seed: v("seed"), pools_file: E188, pools_sha256: sha256(E188!), main_output: values.out,
      calibration, fit_window: Object.fromEntries(ORIGINS.map((o) => [o, Wof(o)])), arms: ["freeze3", ...E188_ARMS], benchmarks: E188_BENCH, quantiles: [0.1, 0.25, 0.5, 0.75, 0.9],
      checks: e188Check, sealed_excluded: { county_years_dropped: sealedDropped, file: SEALED_FILE }, excluded_states: [...E188_FOUR].sort(),
      points: "freeze3: the median of its draws before range calibration (5 x last3 through the anchor, D-150); champion and ablations: M from the pools file (checked against model/src/e188.ts); benchmarks as the back-test defines them",
      ranges: "only where every arm has an origin-safe pool: freeze-3 calibrated as production; E-188 arms per model/src/e188.ts on the same draws; benchmark ranges with C1 from their own pool errors by type" };
    mkdirSync(dirname(values["e188-rows"]!), { recursive: true });
    writeFileSync(values["e188-rows"]!, gzipSync([JSON.stringify(meta), ...e188Out].join("\n") + "\n", { level: 6 }));
    console.error(`--e188: ${e188Check.county_rows} county rows (${e188Check.county_rows_with_ranges} with ranges), ${e188Check.state_rows} state rows, ${e188Check.medians_checked} medians checked against model/src/e188.ts`);
  }
  console.log(JSON.stringify({ all: out.all.forecasters, vs_model: out.all.vs_model }, null, 1));
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
