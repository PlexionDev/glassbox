/**
 * P2 missing-middle cost diagnosis (docs/MODEL-V2-SPEC.md §P2; docs/P1-TRACE-AUDIT.md item 7, fix 7; D-244). Not yet a
 * registered experiment (next free number E-179). DIAGNOSIS ONLY: changes no model code, production output, golden or
 * experiment result; writes only --out.
 *
 * What:   Production missing middle scales Portland's hard cost per home by county 1-unit valuation ÷ Multnomah 1-unit
 *         valuation (cli/run.ts costScaler; model/src/benchmarks.ts). The proposed basis is the BPS valuation per home in
 *         2-4 unit buildings (units_2 + units_34), each county shrunk toward its state's 2-4 value by its 2-4 unit count,
 *         (u × county + w × state) ÷ (u + w), w = 30 (T1's rule, turbo/assumptions/t1_judgment.yaml t1_bps_shrink_units),
 *         over production's five-year cost window (COST_YEARS). Change factor per county = new scaler ÷ old scaler
 *         = (v24s_c ÷ v1_c) × (v1_ref ÷ v24s_ref).
 * Data:   development data only (defined here and recorded in the output's `development_data`): the current release
 *         with masked states and every county in any locked family dropped on identifiers (in every table read, as-of
 *         folders included), sealed county-years dropped (cli/sealed.ts), and the three missing-middle retrocasts' scored-window county-years
 *         dropped (Hennepin 2020-2024, Multnomah 2021-2025, Travis/Williamson/Hays 2024-2025). The reference (Multnomah) for
 *         the current release therefore comes from the Portland as-of folder (pre-reform, 2015-2019). Retrocast inputs come
 *         from each case's committed as-of folder (pre-reform data only). No forecast is run and no outcome is read.
 * Usage:  node tools/p2_mmcost_diagnose.ts --out validation/p2_mmcost/diagnosis.json
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { quantile } from "../model/index.ts";
import { dropSealed } from "../cli/sealed.ts";

const { values } = parseArgs({ options: { out: { type: "string" } } });
const COST_YEARS = 5; // cli/run.ts
const W = 30; // t1_bps_shrink_units
const MASKED = (JSON.parse(readFileSync("validation/no_inspection.json", "utf8")) as { states: { fips: string }[] }).states.map((s) => s.fips);
const locked = JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> };
const LOCKED = new Set(Object.values(locked.locked).flat().filter((g) => /^\d{5}$/.test(g)));
const SCORED: { prefix: string; from: number; to: number; case_id: string }[] = [
  { prefix: "27053", from: 2020, to: 2024, case_id: "mpls_2040_2019" },
  { prefix: "41051", from: 2021, to: 2025, case_id: "portland_rip_2020" },
  ...["48453", "48491", "48209"].map((p) => ({ prefix: p, from: 2024, to: 2025, case_id: "austin_home_2023" })),
];
const REF = "41051";

type Row = { geoid: string; state_fips: string; year: number; u1: number; v1: number; u24: number; v24: number };
const n = (x: unknown) => (x == null || x === "" ? 0 : Number(x) || 0);

async function load(file: string, keepState: (s: string) => boolean): Promise<Row[]> {
  // Identifiers first: masked-state and locked-county rows are marked from the identifiers; the value columns are read
  // for the whole table (hyparquet reads columns, not rows), but masked and locked rows are skipped before any value is
  // used, aggregated or written.
  const ids = (await parquetReadObjects({ file: await asyncBufferFromFile(file), columns: ["geoid", "state_fips", "year"] })) as Record<string, unknown>[];
  const keep = ids.map((r) => !MASKED.includes(String(r.state_fips)) && !LOCKED.has(String(r.geoid)) && keepState(String(r.state_fips)));
  const vals = (await parquetReadObjects({ file: await asyncBufferFromFile(file), columns: ["units_1", "value_1", "units_2", "units_34", "value_2", "value_34"] })) as Record<string, unknown>[];
  const out: Row[] = [];
  ids.forEach((r, i) => {
    if (!keep[i]) return;
    const v = vals[i]!;
    out.push({ geoid: String(r.geoid), state_fips: String(r.state_fips), year: Number(r.year), u1: n(v.units_1), v1: n(v.value_1), u24: n(v.units_2) + n(v.units_34), v24: n(v.value_2) + n(v.value_34) });
  });
  return out;
}

const per = (rows: Row[], k: "1" | "24") => {
  let u = 0, v = 0;
  for (const r of rows) { u += k === "1" ? r.u1 : r.u24; v += k === "1" ? r.v1 : r.v24; }
  return { perUnit: u > 0 ? v / u : NaN, units: u };
};
const shrunk = (cty: Row[], state: number) => { const x = per(cty, "24"); return x.units > 0 ? (x.units * x.perUnit + W * state) / (x.units + W) : state; };
const window = (rows: Row[], last: number) => rows.filter((r) => r.year > last - COST_YEARS && r.year <= last);
const q = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? { n: s.length, p10: +quantile(s, 0.1).toFixed(3), p50: +quantile(s, 0.5).toFixed(3), p90: +quantile(s, 0.9).toFixed(3), min: +s[0]!.toFixed(3), max: +s.at(-1)!.toFixed(3) } : { n: 0 }; };

/** Old and new scalers for one county against the reference, both from `rows` (one data release). */
function scalers(rows: Row[], last: number, geoid: string, refRows: Row[], refLast: number) {
  const w = window(rows, last), st = geoid.slice(0, 2);
  const stRows = w.filter((r) => r.state_fips === st), cty = w.filter((r) => r.geoid === geoid);
  const s1 = per(stRows, "1").perUnit, s24 = per(stRows, "24").perUnit;
  const v1 = Number.isFinite(per(cty, "1").perUnit) ? per(cty, "1").perUnit : s1;
  const rw = window(refRows, refLast), rst = rw.filter((r) => r.state_fips === "41"), rc = rw.filter((r) => r.geoid === REF);
  const r1 = per(rc, "1").perUnit, r24 = shrunk(rc, per(rst, "24").perUnit);
  const v24 = shrunk(cty, s24);
  return { years: `${last - COST_YEARS + 1}-${last}`, county_1unit: Math.round(v1), county_2_4_raw: Math.round(per(cty, "24").perUnit), county_2_4_units: per(cty, "24").units,
    county_2_4_shrunk: Math.round(v24), state_2_4: Math.round(s24), ref_1unit: Math.round(r1), ref_2_4_shrunk: Math.round(r24), ref_2_4_units: per(rc, "24").units,
    old_scaler: +(v1 / r1).toFixed(4), new_scaler: +(v24 / r24).toFixed(4), change_factor: +((v24 / r24) / (v1 / r1)).toFixed(4) };
}

// --- current release, development subset
const all = await load("data/processed/permits_county_annual.parquet", () => true);
const { rows: unsealed, dropped } = dropSealed(all);
const dev = unsealed.filter((r) => !LOCKED.has(r.geoid) && !SCORED.some((s) => r.geoid === s.prefix && r.year >= s.from && r.year <= s.to));
const last = Math.max(...dev.map((r) => r.year));
// Reference from the Portland as-of folder (pre-reform; the current release's Multnomah window is a scored window).
const pdx = dropSealed(await load("data/asof/portland_rip_2020/permits_county_annual.parquet", (s) => s === "41")).rows;
const pdxLast = Math.max(...pdx.map((r) => r.year));
const w = window(dev, last);
const counties = [...new Set(w.map((r) => r.geoid))].filter((g) => /^\d{5}$/.test(g) && !g.endsWith("000"));
const per_county = counties.map((g) => ({ geoid: g, ...scalers(dev, last, g, pdx, pdxLast) }));
const ratio24to1 = per_county.map((c) => c.county_2_4_shrunk / c.county_1unit);
const byState = (st: string) => per_county.filter((c) => c.geoid.startsWith(st));
const statesWithout24 = [...new Set(w.map((r) => r.state_fips))].filter((s) => !(per(w.filter((r) => r.state_fips === s), "24").units > 0));

// --- retrocast as-of folders (pre-reform inputs only; no forecast run, no outcome read)
const cases = [
  { case_id: "mpls_2040_2019", folder: "data/asof/mpls_2040_2019", county: "27053", state: "27" },
  { case_id: "austin_home_2023", folder: "data/asof/austin_home_2023", county: "48453", state: "48" },
  { case_id: "portland_rip_2020", folder: "data/asof/portland_rip_2020", county: "41051", state: "41" },
];
const retro = [];
for (const c of cases) {
  const rows = dropSealed(await load(`${c.folder}/permits_county_annual.parquet`, (s) => s === c.state || s === "41")).rows;
  const L = Math.max(...rows.map((r) => r.year));
  retro.push({ case_id: c.case_id, county: c.county, ...scalers(rows, L, c.county, rows, L) });
}

const out = {
  experiment: "not registered (P2 item 7 diagnosis; next free number E-179)",
  what: "Production missing-middle hard-cost scaler: county 1-unit BPS valuation ÷ Multnomah 1-unit (now) vs county 2-4 unit valuation per home shrunk toward the state ÷ Multnomah's on the same basis (proposed). Inputs only; no forecast run, no outcome read.",
  development_data: { release: "data/processed county permit table (current release)", masked_states_dropped_on_identifiers: MASKED, sealed_county_years_dropped_rows: dropped, // dropSealed above
    locked_counties_dropped: LOCKED.size, scored_window_county_years_dropped: SCORED, reference: `Multnomah 41051 from data/asof/portland_rip_2020 (${pdxLast - COST_YEARS + 1}-${pdxLast}; pre-reform)`, cost_window: `${last - COST_YEARS + 1}-${last}`, shrink_units: W },
  current_release: {
    counties: per_county.length,
    counties_with_no_2_4_units_in_window: per_county.filter((c) => c.county_2_4_units === 0).length,
    states_with_no_2_4_units_in_window: statesWithout24,
    ratio_2_4_to_1unit_valuation: q(ratio24to1),
    old_scaler: q(per_county.map((c) => c.old_scaler)), new_scaler: q(per_county.map((c) => c.new_scaler)), change_factor: q(per_county.map((c) => c.change_factor)),
    abs_log_change_median: +quantile(per_county.map((c) => Math.abs(Math.log(c.change_factor))).sort((a, b) => a - b), 0.5).toFixed(3),
    reference: { ref_1unit: per_county[0]?.ref_1unit, ref_2_4_shrunk: per_county[0]?.ref_2_4_shrunk, ref_2_4_units: per_county[0]?.ref_2_4_units },
    pennsylvania: { change_factor: q(byState("42").map((c) => c.change_factor)), counties: byState("42").filter((c) => ["42003", "42043", "42101", "42071"].includes(c.geoid)) },
    new_hampshire: { change_factor: q(byState("33").map((c) => c.change_factor)) },
  },
  retrocast_inputs: retro,
};
const text = JSON.stringify(out, null, 1) + "\n";
if (values.out) writeFileSync(values.out, text); else process.stdout.write(text);
