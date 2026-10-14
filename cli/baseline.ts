/**
 * `make app` (Week 1) — run the baseline forecast for one state and report it.
 *
 * What:   Reads the permits table written by `make data`, runs the baseline
 *         model for one state, prints a plain-language summary and writes the
 *         full result to outputs/baseline_<state>.json.
 * Why:    The command contract must run the tool end to end from Week 1; the
 *         web app (Week 5) calls the same model functions.
 * Inputs: data/processed/permits_county_annual.parquet, assumptions/baseline.yaml.
 * Output: outputs/baseline_<fips>.json with a run ID: a hash of the model
 *         version, assumptions and input data, so every number traces to one run.
 * Usage:  node cli/baseline.ts [--state 42]
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import {
  BASELINE_METHOD,
  napkinCheck,
  param,
  runBaseline,
  validateAssumptions,
  type AssumptionFile,
  type BaselineInput,
  type Range,
} from "../model/index.ts";

const { values } = parseArgs({ options: { state: { type: "string", default: "42" } } });
const stateFips = values.state!.padStart(2, "0");
const PERMITS = "data/processed/permits_county_annual.parquet";
const ASSUMPTIONS = "assumptions/baseline.yaml";

interface PermitRow {
  geoid: string;
  state_fips: string;
  county_name: string;
  year: number;
  units_total: bigint | number;
}

async function loadInput(): Promise<BaselineInput> {
  const rows = (await parquetReadObjects({
    file: await asyncBufferFromFile(PERMITS),
    columns: ["geoid", "state_fips", "county_name", "year", "units_total"],
  })) as unknown as PermitRow[];
  const mine = rows.filter((r) => r.state_fips === stateFips);
  if (mine.length === 0) throw new Error(`no permit data for state FIPS ${stateFips} — run \`make data\``);
  const years = [...new Set(mine.map((r) => Number(r.year)))].sort((a, b) => a - b);
  const byCounty = new Map<string, { name: string; units: number[] }>();
  for (const r of mine) {
    const c = byCounty.get(r.geoid) ?? { name: r.county_name, units: new Array(years.length).fill(0) };
    c.units[years.indexOf(Number(r.year))] = Number(r.units_total); // a county missing in a year counts as 0 permits
    byCounty.set(r.geoid, c);
  }
  return {
    years,
    counties: [...byCounty].sort(([a], [b]) => a.localeCompare(b)).map(([geoid, c]) => ({ geoid, ...c })),
  };
}

const fmt = (x: number) => Math.round(x).toLocaleString("en-US");
const fmtRange = (r: Range) => `${fmt(r.p50)} (80% range ${fmt(r.p10)}–${fmt(r.p90)})`;
const roundRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });

async function main(): Promise<void> {
  const assumptionsText = readFileSync(ASSUMPTIONS, "utf8");
  const assumptions = parseYaml(assumptionsText) as AssumptionFile;
  const errors = validateAssumptions(assumptions, ASSUMPTIONS);
  if (errors.length) throw new Error(errors.join("\n"));
  const v = (id: string) => param(assumptions, id).value;
  const damping = param(assumptions, "trend_damping");

  const input = await loadInput();
  const result = runBaseline(input, {
    horizonYears: v("horizon_years"),
    fitWindowYears: v("fit_window_years"),
    startLevelYears: v("start_level_years"),
    trendDamping: { value: damping.value, distribution: damping.distribution },
    draws: v("draws"),
    seed: v("seed"),
  });
  const napkin = napkinCheck(result);

  const runId = createHash("sha256")
    .update(BASELINE_METHOD).update(stateFips).update(assumptionsText).update(readFileSync(PERMITS))
    .digest("hex").slice(0, 12);

  const out = {
    run_id: runId,
    method: result.method,
    assumptions_version: assumptions.version,
    state_fips: stateFips,
    outcome: "housing units authorized by building permits (Census BPS), relative to current law",
    history_years: [input.years[0], input.years[input.years.length - 1]],
    fit_years: result.fitYears,
    forecast_years: result.years,
    napkin_check: { ok: napkin.ok, ratio_to_recent_pace: Number(napkin.ratio.toFixed(3)) },
    state: {
      recent_annual_mean: Math.round(result.state.recentAnnualMean),
      by_year: result.state.byYear.map(roundRange),
      five_year_total: roundRange(result.state.total),
    },
    counties: result.counties.map((c) => ({
      geoid: c.geoid,
      name: c.name,
      recent_annual_mean: Math.round(c.recentAnnualMean),
      five_year_total: roundRange(c.total),
      by_year: c.byYear.map(roundRange),
    })),
  };
  mkdirSync("outputs", { recursive: true });
  const path = `outputs/baseline_${stateFips}.json`;
  writeFileSync(path, JSON.stringify(out, null, 2) + "\n");

  const [y0, y1] = [result.years[0], result.years[result.years.length - 1]];
  console.log(`\nPERMIT baseline (${BASELINE_METHOD}), state FIPS ${stateFips} — run ${runId}`);
  console.log(`Fitted to permits ${result.fitYears[0]}–${result.fitYears[1]}; ${result.counties.length} counties; ${v("draws").toLocaleString()} simulated futures.\n`);
  console.log(`Under current law, about ${fmtRange(result.state.total)} homes are likely to be permitted ${y0}–${y1},`);
  console.log(`compared with ${fmt(result.state.recentAnnualMean)} a year recently (${fmt(result.state.recentAnnualMean * result.years.length)} over five years at that pace).\n`);
  console.log("Year   P10      P50      P90");
  result.state.byYear.forEach((r, i) => console.log(`${result.years[i]}  ${fmt(r.p10).padStart(7)}  ${fmt(r.p50).padStart(7)}  ${fmt(r.p90).padStart(7)}`));
  const top = [...result.counties].sort((a, b) => b.total.p50 - a.total.p50).slice(0, 5);
  console.log("\nLargest counties (five-year total):");
  for (const c of top) console.log(`  ${c.name.padEnd(24)} ${fmtRange(c.total)}`);
  console.log(`\nNapkin check: median pace is ${napkin.ratio.toFixed(2)}× the recent pace — ${napkin.ok ? "within" : "OUTSIDE"} the 0.5–1.5× review band.`);
  console.log(`Full result: ${path}\n`);
  if (!napkin.ok) process.exitCode = 2;
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
