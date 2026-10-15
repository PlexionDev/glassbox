/**
 * `make app` (until the web app exists) — run the baseline and the benchmark
 * scenarios for one state and report them.
 *
 * What:   Reads the tables written by `make data`, runs the baseline forecast,
 *         then the ADU and development-fee benchmarks on the same simulated
 *         futures (paired draws), prints a plain-language summary and writes
 *         outputs/run_<state>.json.
 * Why:    The command contract must run the tool end to end; the web app
 *         (Experience phase) calls the same model functions.
 * Inputs: data/processed/{permits_county_annual, acs5_housing,
 *         treasury_yields_annual}.parquet; assumptions/*.yaml.
 * Output: outputs/run_<fips>.json. The run ID hashes the model version, every
 *         assumption file and every input table, so each number traces to one run.
 * Usage:  node cli/run.ts [--state 42]
 */

import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import {
  alignCounties,
  BASELINE_METHOD,
  countyFlags,
  drawParameters,
  napkinCheck,
  param,
  pencilAfterCostRatio,
  runAduBenchmark,
  runBaseline,
  runFeeBenchmark,
  validateAssumptions,
  type AssumptionFile,
  type CountyContext,
  type PermitRecord,
  type Range,
  type ScenarioResult,
} from "../model/index.ts";

const { values } = parseArgs({ options: { state: { type: "string", default: "42" } } });
const stateFips = values.state!.padStart(2, "0");
const REFERENCE_FIPS = "06"; // California: sibling evidence for the ADU scenario
const COST_YEARS = 5; // recent years of permit valuations used for cost scalers
const DATA = "data/processed";
const TABLES = ["permits_county_annual", "acs5_housing", "treasury_yields_annual"];

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? null : Number(x)); // BigInt → number; null stays null

interface PermitRow { geoid: string; state_fips: string; county_name: string; year: number; units_total: unknown; units_1: unknown; value_1: unknown; value_total: unknown }
interface AcsRow { geoid: string; units_1_detached: number | null; median_gross_rent_usd: number | null }
interface RateRow { year: number; ust_10y_pct: number | null; partial_year: boolean }

function loadAssumptions(): { files: AssumptionFile[]; texts: string } {
  const names = readdirSync("assumptions").filter((f) => f.endsWith(".yaml")).sort();
  let texts = "";
  const files = names.map((n) => {
    const text = readFileSync(`assumptions/${n}`, "utf8");
    texts += text;
    const file = parseYaml(text) as AssumptionFile;
    const errors = validateAssumptions(file, n);
    if (errors.length) throw new Error(errors.join("\n"));
    return file;
  });
  return { files, texts };
}

/** Valuation per home over the last COST_YEARS years of permits. */
function valuation(rows: PermitRow[], lastYear: number, units: "units_1" | "units_total", value: "value_1" | "value_total"): number {
  let u = 0, v = 0;
  for (const r of rows) if (Number(r.year) > lastYear - COST_YEARS) { u += num(r[units]) ?? 0; v += num(r[value]) ?? 0; }
  return u > 0 ? v / u : NaN;
}

const fmt = (x: number) => Math.round(x).toLocaleString("en-US");
const fmtRange = (r: Range) => `${fmt(r.p50)} (80% range ${fmt(r.p10)}–${fmt(r.p90)})`;
const roundRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });
const scenarioJson = (s: ScenarioResult) => ({
  scenario: s.scenario,
  increment_vs_baseline: { by_year: s.state.byYear.map(roundRange), five_year_total: roundRange(s.state.total) },
  counties: s.counties.map((c) => ({ geoid: c.geoid, name: c.name, five_year_total: roundRange(c.total) })),
  notes: s.notes,
});

async function main(): Promise<void> {
  const { files, texts } = loadAssumptions();
  const file = (version: string) => files.find((f) => f.version.startsWith(version))!;
  const base = file("baseline");
  const bench = file("benchmarks");
  const v = (f: AssumptionFile, id: string) => param(f, id).value;
  const damping = param(base, "trend_damping");
  const draws = v(base, "draws");
  const seed = v(base, "seed");

  // --- data
  const permits = await read<PermitRow>("permits_county_annual", ["geoid", "state_fips", "county_name", "year", "units_total", "units_1", "value_1", "value_total"]);
  const mine = permits.filter((r) => r.state_fips === stateFips);
  if (mine.length === 0) throw new Error(`no permit data for state FIPS ${stateFips} — run \`make data\``);
  const records: PermitRecord[] = mine.map((r) => ({ geoid: r.geoid, name: r.county_name, year: Number(r.year), units: num(r.units_total) }));
  const acs = new Map((await read<AcsRow>("acs5_housing", ["geoid", "units_1_detached", "median_gross_rent_usd"])).map((r) => [r.geoid, r]));
  const rates = (await read<RateRow>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]))
    .filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((a, b) => Number(a.year) - Number(b.year));
  const rateRow = rates[rates.length - 1]!;
  const treasury10y = rateRow.ust_10y_pct! / 100;

  // --- baseline
  const { input, excluded } = alignCounties(records, v(base, "fit_window_years"));
  if (input.counties.length === 0) {
    throw new Error(`no county has permits for every year ${input.years[0]}–${input.years[input.years.length - 1]}; geography changed (e.g. Connecticut's 2022 planning regions) — a county crosswalk is needed (planned)`);
  }
  const baseline = runBaseline(input, {
    horizonYears: v(base, "horizon_years"),
    firstReportYear: v(base, "horizon_start_year"),
    fitWindowYears: v(base, "fit_window_years"),
    startLevelYears: v(base, "start_level_years"),
    trendDamping: { value: damping.value, distribution: damping.distribution },
    shockCapLog: v(base, "shock_cap_log"),
    draws,
    seed,
  }, { keepCountyYearDraws: true });
  const napkin = napkinCheck(baseline);
  const flags = countyFlags(baseline);

  // --- county contexts for scenarios (same county order as the baseline)
  const lastYear = input.years[input.years.length - 1]!;
  const ref = permits.filter((r) => r.state_fips === REFERENCE_FIPS);
  const refValuation1 = valuation(ref, lastYear, "units_1", "value_1");
  const refAcs = acs.get(REFERENCE_FIPS);
  if (!refAcs?.median_gross_rent_usd || !Number.isFinite(refValuation1)) throw new Error("California reference data missing — run `make data`");
  const stateValuation1 = valuation(mine, lastYear, "units_1", "value_1");
  const stateValuationAll = valuation(mine, lastYear, "units_total", "value_total");
  const byCounty = Map.groupBy(mine, (r) => r.geoid);
  const missingAcs: string[] = [];
  const contexts: CountyContext[] = input.counties.map((c) => {
    const rows = byCounty.get(c.geoid) ?? [];
    const a = acs.get(c.geoid);
    if (!a?.units_1_detached || !a.median_gross_rent_usd) missingAcs.push(c.name);
    const v1 = valuation(rows, lastYear, "units_1", "value_1");
    const vAll = valuation(rows, lastYear, "units_total", "value_total");
    return {
      geoid: c.geoid,
      name: c.name,
      sfDetached: a?.units_1_detached ?? 0,
      medianGrossRent: a?.median_gross_rent_usd ?? 0,
      // Counties with no recent single-family permits use the state average.
      costScaler: (Number.isFinite(v1) ? v1 : stateValuation1) / refValuation1,
      valuationPerUnit: Number.isFinite(vAll) ? vAll : stateValuationAll,
    };
  });

  // --- scenarios (paired with baseline draws)
  const scen = file("scenarios");
  const params = drawParameters(files, scen.parameters.map((p) => p.id), draws, seed);
  const adu = runAduBenchmark({ counties: contexts, reference: { name: "California", medianGrossRent: refAcs.median_gross_rent_usd }, treasury10y, years: baseline.years, draws, params, minSqft: v(bench, "adu_min_size_sqft") });
  const feeBefore = v(bench, "fee_baseline_per_unit_usd");
  const cut = v(bench, "fee_cut_share");
  const fees = runFeeBenchmark({ counties: contexts, baselineCountyYear: baseline.countyYearDraws!, years: baseline.years, draws, params, feeBeforePerUnit: feeBefore, cutShare: cut });

  // Implied supply response to the fee cut at central values, statewide average costs (diagnostic).
  const sv = (id: string) => param(scen, id).value;
  const costBefore = (stateValuationAll * (1 + sv("soft_cost_share")) + feeBefore) / (1 - sv("land_share_of_cost"));
  const pctCostCut = (feeBefore * cut) / costBefore;
  const pctMore = pencilAfterCostRatio(sv("share_penciling_now"), costBefore / (costBefore - feeBefore * cut), sv("yield_dispersion")) / sv("share_penciling_now") - 1;
  const impliedResponse = pctMore / pctCostCut;

  const runId = createHash("sha256").update(BASELINE_METHOD).update(stateFips).update(texts);
  for (const t of TABLES) runId.update(readFileSync(`${DATA}/${t}.parquet`));
  const id = runId.digest("hex").slice(0, 12);

  const out = {
    run_id: id,
    method: { baseline: baseline.method, scenarios: scen.version },
    assumptions_versions: files.map((f) => f.version),
    state_fips: stateFips,
    outcome: "housing units authorized by building permits (Census BPS); scenarios are relative to current law",
    history_years: [input.years[0], lastYear],
    forecast_years: baseline.years,
    bridge_years_simulated_not_reported: baseline.bridgeYears,
    treasury_10y_used: { year: Number(rateRow.year), pct: Number(rateRow.ust_10y_pct!.toFixed(3)) },
    napkin_check: {
      ok: napkin.ok,
      ratio_to_recent_pace: Number(napkin.ratio.toFixed(3)),
      counties_flagged_for_review: flags.map((f) => ({ ...f, ratio: Number(f.ratio.toFixed(2)) })),
    },
    excluded_counties: excluded,
    counties_missing_acs: missingAcs,
    note: "County medians do not add up to the state median: each is the middle of its own range. State figures are summed draw by draw.",
    baseline: {
      recent_annual_mean: Math.round(baseline.state.recentAnnualMean),
      by_year: baseline.state.byYear.map(roundRange),
      five_year_total: roundRange(baseline.state.total),
      counties: baseline.counties.map((c) => ({ geoid: c.geoid, name: c.name, recent_annual_mean: Math.round(c.recentAnnualMean), five_year_total: roundRange(c.total), by_year: c.byYear.map(roundRange) })),
    },
    scenarios: [scenarioJson(adu), { ...scenarioJson(fees), implied_output_response_per_1pct_cost_cut_central: Number(impliedResponse.toFixed(2)) }],
  };
  mkdirSync("outputs", { recursive: true });
  const path = `outputs/run_${stateFips}.json`;
  writeFileSync(path, JSON.stringify(out, null, 2) + "\n");

  const [y0, y1] = [baseline.years[0], baseline.years[baseline.years.length - 1]];
  const pct = (r: Range) => `${((r.p50 / baseline.state.total.p50) * 100).toFixed(1)}%`;
  console.log(`\nPERMIT run ${id} — state FIPS ${stateFips}, ${y0}–${y1}`);
  console.log(`Baseline ${BASELINE_METHOD} fitted to permits ${baseline.fitYears[0]}–${baseline.fitYears[1]}; ${baseline.counties.length} counties; ${draws.toLocaleString()} paired simulated futures.`);
  if (excluded.length) console.log(`Excluded ${excluded.length} geographies without a full permit record (listed in the JSON).`);
  console.log(`\nUnder current law, about ${fmtRange(baseline.state.total)} homes are likely to be permitted ${y0}–${y1},`);
  console.log(`compared with ${fmt(baseline.state.recentAnnualMean)} a year recently.\n`);
  console.log(`ADU benchmark (one ≥${v(bench, "adu_min_size_sqft")} sq ft detached ADU per single-family lot, no parking):`);
  console.log(`  about ${fmtRange(adu.state.total)} additional homes over ${y0}–${y1} (${pct(adu.state.total)} of baseline).`);
  console.log(`Fee benchmark (fees cut from $${fmt(feeBefore)} to $${fmt(feeBefore * (1 - cut))} per home):`);
  console.log(`  about ${fmtRange(fees.state.total)} additional homes (${pct(fees.state.total)} of baseline);`);
  console.log(`  at central values this is ${impliedResponse.toFixed(1)}% more homes per 1% cut in development cost.`);
  for (const n of [...adu.notes, ...fees.notes]) console.log(`  note: ${n}`);
  console.log(`\nNapkin check: baseline median pace is ${napkin.ratio.toFixed(2)}× the recent pace — ${napkin.ok ? "within" : "OUTSIDE"} the 0.5–1.5× review band.`);
  if (flags.length) console.log(`Counties flagged for review: ${flags.map((f) => `${f.name} ${f.ratio.toFixed(2)}×`).join(", ")}`);
  console.log(`Treasury 10-year used: ${rateRow.ust_10y_pct!.toFixed(2)}% (${rateRow.year} average). Full result: ${path}\n`);
  if (!napkin.ok) process.exitCode = 2;
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
