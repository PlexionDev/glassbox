/**
 * `make app` (until the web app exists) — run the baseline forecast for one state and report it.
 *
 * What:   Reads the permits table written by `make data`, runs the baseline
 *         model for one state, prints a plain-language summary and writes the
 *         full result to outputs/baseline_<state>.json.
 * Why:    The command contract must run the tool end to end from the Foundation
 *         phase; the web app (Experience phase) calls the same model functions.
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
  alignCounties,
  BASELINE_METHOD,
  countyFlags,
  napkinCheck,
  param,
  runBaseline,
  validateAssumptions,
  type AssumptionFile,
  type PermitRecord,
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

async function loadRecords(): Promise<PermitRecord[]> {
  const rows = (await parquetReadObjects({
    file: await asyncBufferFromFile(PERMITS),
    columns: ["geoid", "state_fips", "county_name", "year", "units_total"],
  })) as unknown as PermitRow[];
  const mine = rows.filter((r) => r.state_fips === stateFips);
  if (mine.length === 0) throw new Error(`no permit data for state FIPS ${stateFips} — run \`make data\``);
  // hyparquet returns 64-bit integers as BigInt; null stays null (a missing record, not zero).
  return mine.map((r) => ({
    geoid: r.geoid,
    name: r.county_name,
    year: Number(r.year),
    units: r.units_total == null ? null : Number(r.units_total),
  }));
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

  const { input, excluded } = alignCounties(await loadRecords(), v("fit_window_years"));
  if (input.counties.length === 0) {
    throw new Error(
      `no county has permits for every year ${input.years[0]}–${input.years[input.years.length - 1]}; ` +
        `geography changed (e.g. Connecticut's 2022 planning regions) — a county crosswalk is needed (planned)`,
    );
  }
  const result = runBaseline(input, {
    horizonYears: v("horizon_years"),
    firstReportYear: v("horizon_start_year"),
    fitWindowYears: v("fit_window_years"),
    startLevelYears: v("start_level_years"),
    trendDamping: { value: damping.value, distribution: damping.distribution },
    shockCapLog: v("shock_cap_log"),
    draws: v("draws"),
    seed: v("seed"),
  });
  const napkin = napkinCheck(result);
  const flags = countyFlags(result);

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
    bridge_years_simulated_not_reported: result.bridgeYears,
    napkin_check: {
      ok: napkin.ok,
      ratio_to_recent_pace: Number(napkin.ratio.toFixed(3)),
      counties_flagged_for_review: flags.map((f) => ({ ...f, ratio: Number(f.ratio.toFixed(2)) })),
    },
    excluded_counties: excluded,
    note: "County medians do not add up to the state median: each is the middle of its own range. State figures are summed draw by draw.",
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
  console.log(`Fitted to permits ${result.fitYears[0]}–${result.fitYears[1]}; ${result.counties.length} counties; ${v("draws").toLocaleString()} simulated futures.`);
  if (excluded.length) {
    console.log(`Excluded ${excluded.length} geographies without a full permit record (listed in the JSON): ${excluded.slice(0, 4).map((c) => c.name).join(", ")}${excluded.length > 4 ? ", …" : ""}`);
    console.log("State totals cover the included counties only.");
  }
  console.log("");
  console.log(`Under current law, about ${fmtRange(result.state.total)} homes are likely to be permitted ${y0}–${y1},`);
  console.log(`compared with ${fmt(result.state.recentAnnualMean)} a year recently (${fmt(result.state.recentAnnualMean * result.years.length)} over five years at that pace).\n`);
  console.log("Year   P10      P50      P90");
  result.state.byYear.forEach((r, i) => console.log(`${result.years[i]}  ${fmt(r.p10).padStart(7)}  ${fmt(r.p50).padStart(7)}  ${fmt(r.p90).padStart(7)}`));
  const top = [...result.counties].sort((a, b) => b.total.p50 - a.total.p50).slice(0, 5);
  console.log("\nLargest counties (five-year total; county medians do not sum to the state median):");
  for (const c of top) console.log(`  ${c.name.padEnd(24)} ${fmtRange(c.total)}`);
  console.log(`\nNapkin check: median pace is ${napkin.ratio.toFixed(2)}× the recent pace — ${napkin.ok ? "within" : "OUTSIDE"} the 0.5–1.5× review band.`);
  if (flags.length) console.log(`Counties flagged for review (median pace outside ⅓–3× their recent pace): ${flags.map((f) => `${f.name} ${f.ratio.toFixed(2)}×`).join(", ")}`);
  console.log(`Full result: ${path}\n`);
  if (!napkin.ok) process.exitCode = 2;
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
