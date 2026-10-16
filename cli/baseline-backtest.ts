/**
 * Baseline back-test (docs/TUNING-PROGRAM.md Stage A5): does the baseline beat simple benchmarks out of sample?
 *
 * What:   For forecast origins 2014, 2016, 2018 and 2019, fits the baseline to each state's county permit history
 *         ending at the origin (same settings as a run: fit window, start level, damping, shock cap, persistence
 *         estimated from the state's counties), forecasts the next five years of permits per county, and compares
 *         with what was permitted. Benchmarks: (a) the last 5-year average × 5; (b) a 10-year linear trend
 *         extrapolated (floored at 0). Interest-rate conditions are held neutral (the conditions layer is not
 *         tested here). Errors are log((actual + 1) ÷ (estimate + 1)) on five-year county totals.
 * Why:    The baseline must beat naive benchmarks out of sample or we say so (program §3 A5); its 80% ranges
 *         should contain the actual five-year total 70–90% of the time, and its bias by county type should
 *         be within ±10%.
 * Inputs: data/processed/{permits_county_annual, acs5_housing, county_land_area}.parquet; assumptions/baseline.yaml.
 * Output: validation/baseline_backtest.json
 * Usage:  node cli/baseline-backtest.ts [--draws 1000]
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { alignCounties, estimatePersistence, param, runBaseline, type AssumptionFile, type PermitRecord } from "../model/index.ts";

const { values } = parseArgs({ options: {
  draws: { type: "string", default: "1000" },
  // Settings overrides for Stage A5 experiments (E-034, E-035); defaults = assumptions/baseline.yaml.
  origins: { type: "string", default: "2014,2016,2018,2019" },
  "start-level": { type: "string" },
  damping: { type: "string" }, // a fixed φ, e.g. 0 or 0.25
  "shock-scale": { type: "string" },
  out: { type: "string", default: "validation/baseline_backtest.json" },
  // E-036: a tuning-origin output (with rows) whose log errors by county type set each county's range width.
  "calibrate-from": { type: "string" },
  independence: { type: "string", default: "0" },
  // Writes the centred, sorted log errors by county type from this run (production ranges, E-036).
  "write-range-errors": { type: "string" },
  // Retrocast refits (D-072): an as-of data folder, so the back-test sees only data public before the cutoff.
  "data-dir": { type: "string", default: "data/processed" },
} });
const DRAWS = Number(values.draws);
const ORIGINS = values.origins!.split(",").map(Number);
const H = 5;
const DATA = values["data-dir"]!;

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? null : Number(x));
const med = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)]! : NaN; };

async function main(): Promise<void> {
  const base = parseYaml(readFileSync("assumptions/baseline.yaml", "utf8")) as AssumptionFile;
  const v = (id: string) => param(base, id).value;
  const damping = param(base, "trend_damping");
  const hw = v("mean_reversion_halfwidth");
  const permits = await read<{ geoid: string; state_fips: string; county_name: string; year: number; units_total: unknown }>(
    "permits_county_annual", ["geoid", "state_fips", "county_name", "year", "units_total"]);
  const acs = new Map((await read<{ geoid: string; housing_units: number | null }>("acs5_housing", ["geoid", "housing_units"])).map((r) => [r.geoid, r.housing_units ?? 0]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  // Retrocast refits (D-072): the as-of ACS covers only a few states, so county type comes from one national table of
  // 2010 Census homes and land (county_housing_units); a county missing from it is an error, never "rural" by default.
  const national = existsSync(`${DATA}/county_housing_units.parquet`)
    ? new Map((await read<{ geoid: string; housing_units: number; land_sqmi: number }>("county_housing_units", ["geoid", "housing_units", "land_sqmi"])).map((r) => [r.geoid, r]))
    : undefined;
  const unclassified = new Set<string>();
  const cls = (g: string) => {
    let d: number;
    if (national) {
      const r = national.get(g);
      // Known gaps, rural by construction: BPS statewide "county 000" rows (permits not assigned to a county) and Alaska
      // census areas renumbered after 2010 (all far below suburban density). Anything else is an error.
      if (!r) { if (!(g.endsWith("000") || g.startsWith("02"))) unclassified.add(g); return "rural"; }
      d = r.housing_units / Math.max(1e-9, r.land_sqmi);
    } else d = (acs.get(g) ?? 0) / Math.max(1e-9, land.get(g) ?? 0);
    return d >= 750 ? "urban" : d >= 75 ? "suburban" : "rural";
  };
  // Range calibration (E-036): centred, sorted log errors by county type from the tuning-origin run.
  let rangeErrors: ((g: string) => Float64Array | undefined) | undefined;
  if (values["calibrate-from"]) {
    const tr = JSON.parse(readFileSync(values["calibrate-from"], "utf8")) as { rows: { a: number; m: number; t: string }[] };
    const byType = new Map<string, Float64Array>();
    for (const [t, rs] of Map.groupBy(tr.rows, (r) => r.t)) {
      const e = rs.map((r) => Math.log((r.a + 1) / (r.m + 1))).sort((a, b) => a - b);
      const m = e[Math.floor(e.length / 2)]!;
      byType.set(t, Float64Array.from(e.map((x) => x - m)));
    }
    rangeErrors = (g: string) => byType.get(cls(g));
  }
  const actual = new Map<string, number>();
  for (const r of permits) actual.set(`${r.geoid}|${r.year}`, num(r.units_total) ?? NaN);

  type Row = { origin: number; geoid: string; state: string; type: string; actual: number; model: number; p10: number; p90: number; avg5: number; trend10: number };
  const rows: Row[] = [];
  const stateRows: { origin: number; state: string; actual: number; model: number; p10: number; p90: number; avg5: number }[] = [];
  for (const origin of ORIGINS) {
    for (const [st, recs] of Map.groupBy(permits.filter((r) => Number(r.year) <= origin), (r) => r.state_fips)) {
      const records: PermitRecord[] = recs.map((r) => ({ geoid: r.geoid, name: r.county_name, year: Number(r.year), units: num(r.units_total) }));
      const { input } = alignCounties(records, v("fit_window_years"));
      // A state without a full fit window before the origin is skipped (retrocast refits: Connecticut has no 1990s counties).
      if (input.counties.length < 2 || input.years.at(-1) !== origin || input.years.length < v("fit_window_years")) continue;
      const rho = estimatePersistence(input, v("fit_window_years")).rho;
      const res = runBaseline(input, {
        horizonYears: H, firstReportYear: origin + 1, fitWindowYears: v("fit_window_years"), startLevelYears: values["start-level"] ? Number(values["start-level"]) : v("start_level_years"),
        trendDamping: values.damping !== undefined ? { value: Number(values.damping), distribution: { type: "fixed" } } : { value: damping.value, distribution: damping.distribution },
        shockCapLog: v("shock_cap_log"), shockScale: values["shock-scale"] ? Number(values["shock-scale"]) : 1, rangeErrors, rangeIndependence: Number(values.independence),
        persistence: hw > 0 ? { value: rho, distribution: { type: "uniform", min: Math.max(0, rho - hw), max: Math.min(1, rho + hw) } } : { value: rho, distribution: { type: "fixed" } },
        draws: DRAWS, seed: v("seed"),
      });
      let sa = 0, sm = 0, s5 = 0;
      for (const [i, c] of res.counties.entries()) {
        const fut = Array.from({ length: H }, (_, k) => actual.get(`${c.geoid}|${origin + 1 + k}`) ?? NaN);
        if (fut.some((x) => !Number.isFinite(x))) continue;
        const hist = input.counties[i]!.units;
        const avg5 = (hist.slice(-5).reduce((a, b) => a + b, 0) / 5) * H;
        const last10 = hist.slice(-10), n = last10.length, xm = (n - 1) / 2, ym = last10.reduce((a, b) => a + b, 0) / n;
        const slope = last10.reduce((s, y, k) => s + (k - xm) * (y - ym), 0) / last10.reduce((s, _, k) => s + (k - xm) ** 2, 0);
        const trend10 = Array.from({ length: H }, (_, k) => Math.max(0, ym + slope * (n - 1 - xm + 1 + k))).reduce((a, b) => a + b, 0);
        const act = fut.reduce((a, b) => a + b, 0);
        rows.push({ origin, geoid: c.geoid, state: st, type: cls(c.geoid), actual: act, model: c.total.p50, p10: c.total.p10, p90: c.total.p90, avg5, trend10 });
        sa += act; sm += c.total.p50; s5 += avg5;
      }
      stateRows.push({ origin, state: st, actual: sa, model: res.state.total.p50, p10: res.state.total.p10, p90: res.state.total.p90, avg5: s5 });
    }
  }
  const le = (a: number, e: number) => Math.log((a + 1) / (e + 1));
  const summarize = (rs: Row[]) => {
    const em = rs.map((r) => le(r.actual, r.model)), e5 = rs.map((r) => le(r.actual, r.avg5)), et = rs.map((r) => le(r.actual, r.trend10));
    // Paired improvement of the model over the 5-year average, state-clustered SE.
    const byState = Map.groupBy(rs.map((r, i) => ({ s: `${r.origin}|${r.state}`, d: Math.abs(e5[i]!) - Math.abs(em[i]!) })), (x) => x.s);
    const sm = [...byState.values()].map((xs) => xs.reduce((a, b) => a + b.d, 0) / xs.length);
    const mean = sm.reduce((a, b) => a + b, 0) / sm.length;
    const se = Math.sqrt(sm.reduce((a, b) => a + (b - mean) ** 2, 0) / (sm.length - 1) / sm.length);
    return {
      counties: rs.length,
      median_abs_log_error: { model: +med(em.map(Math.abs)).toFixed(3), avg5: +med(e5.map(Math.abs)).toFixed(3), trend10: +med(et.map(Math.abs)).toFixed(3) },
      mean_abs_log_error: { model: +(em.reduce((a, b) => a + Math.abs(b), 0) / em.length).toFixed(3), avg5: +(e5.reduce((a, b) => a + Math.abs(b), 0) / e5.length).toFixed(3), trend10: +(et.reduce((a, b) => a + Math.abs(b), 0) / et.length).toFixed(3) },
      model_vs_avg5_mean_abs_improvement: +mean.toFixed(4), se_state_clustered: +se.toFixed(4),
      bias_median_signed: { model: +med(em).toFixed(3), avg5: +med(e5).toFixed(3) },
      coverage_80: +(rs.filter((r) => r.actual >= r.p10 && r.actual <= r.p90).length / rs.length).toFixed(3),
    };
  };
  if (unclassified.size) throw new Error(`county type unknown (not in county_housing_units) for ${unclassified.size} scored counties: ${[...unclassified].slice(0, 20).join(", ")}`);
  const out = {
    description: "Baseline back-test: five-year county permit totals from origins 2014, 2016, 2018, 2019; model vs last-5-year average and 10-year linear trend (Stage A5)",
    draws: DRAWS,
    all: summarize(rows),
    by_type: Object.fromEntries(["rural", "suburban", "urban"].map((t) => [t, summarize(rows.filter((r) => r.type === t))])),
    by_origin: Object.fromEntries(ORIGINS.map((o) => [o, summarize(rows.filter((r) => r.origin === o))])),
    statewide: {
      states: stateRows.length,
      median_abs_log_error: { model: +med(stateRows.map((r) => Math.abs(le(r.actual, r.model)))).toFixed(3), avg5: +med(stateRows.map((r) => Math.abs(le(r.actual, r.avg5)))).toFixed(3) },
      coverage_80: +(stateRows.filter((r) => r.actual >= r.p10 && r.actual <= r.p90).length / stateRows.length).toFixed(3),
      bias_median_signed: +med(stateRows.map((r) => le(r.actual, r.model))).toFixed(3),
    },
  };
  // Experiment outputs (any --out other than the default) carry per-county rows for paired comparisons.
  const extra = values.out === "validation/baseline_backtest.json" ? {} : { rows: rows.map((r) => ({ o: r.origin, g: r.geoid, s: r.state, t: r.type, a: r.actual, m: Math.round(r.model), p10: Math.round(r.p10), p90: Math.round(r.p90), avg5: Math.round(r.avg5) })) };
  if (values["write-range-errors"]) {
    const byType = Object.fromEntries([...Map.groupBy(rows, (r) => r.type)].map(([t, rs]) => {
      const e = rs.map((r) => le(r.actual, r.model)).sort((a, b) => a - b);
      const m = e[Math.floor(e.length / 2)]!;
      return [t, { n: e.length, median_removed: +m.toFixed(4), errors: e.map((x) => +(x - m).toFixed(4)) }];
    }));
    writeFileSync(values["write-range-errors"], JSON.stringify({ description: "Centred log errors of five-year county permit totals by county type, baseline back-test (origins " + ORIGINS.join(", ") + "); used to set baseline range width (E-036). Medians removed: width only.", by_type: byType }) + "\n");
  }
  writeFileSync(values.out!, JSON.stringify({ settings: { start_level: values["start-level"] ?? "yaml", damping: values.damping ?? "yaml", shock_scale: values["shock-scale"] ?? 1, calibrate_from: values["calibrate-from"] ?? null, independence: Number(values.independence), origins: ORIGINS }, ...out, ...extra }, null, 1) + "\n");
  console.log(JSON.stringify(out, null, 1));
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
