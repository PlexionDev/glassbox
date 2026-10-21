/**
 * Diagnosis of option D's sanity miss (D-246 follow-up), on development data only
 * (validation/lenses/market_d_diagnosis_dev.json): the 92 registered counties are left out before anything is computed.
 *
 * What:   For the development counties (and the deciles 2-3 proxy), tests each candidate cause:
 *           (a) the zero floor: how often the unfloored gap at current rates is below zero, and how much flooring moves;
 *           (b) county versus national household data: B25007 householders against occupied units (B25003), by county
 *               size; the band set used on both sides;
 *           (c) the 2000 benchmark: whether the upper gap can change the rule's test at all (P90 less the lower gap);
 *           (d) county level: gap per home against rental vacancy, deciles 1-10 of the development ranking;
 *           (e) other: the flow balance's P90 against the lower gap (how far D would have to move the range).
 * Inputs: validation/lenses/market_stock.json, market_sanity_result.json (only to exclude the 92),
 *         data/processed/acs5_households_age.parquet, acs5_housing.parquet, the current-law runs in outputs/lenses/states.
 * Output: validation/lenses/market_d_diagnosis.json. No sanity outcome is computed; nothing is changed.
 * Usage:  node tools/market-d-diagnosis.ts [--runs-dir outputs/lenses/states]
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";

type Rec = Record<string, any>;
const { values } = parseArgs({ options: { "runs-dir": { type: "string" }, data: { type: "string" } } });
const DATA = values.data ?? "data/processed";
const RUNS = values["runs-dir"] ?? "outputs/lenses/states";
const n = (x: unknown) => (typeof x === "bigint" ? Number(x) : (x as number));
const read = async (f: string) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${f}.parquet`) })) as Rec[];

const stock = JSON.parse(readFileSync("validation/lenses/market_stock.json", "utf8"));
const held = new Set((JSON.parse(readFileSync("validation/lenses/market_sanity_result.json", "utf8")).counties as Rec[]).map((c) => String(c.geoid)));
const rule = JSON.parse(readFileSync("validation/lenses/market_sanity_rule.json", "utf8"));
const floor = rule.selection.size_floor.renter_units_at_least as number;
const masked = new Set((JSON.parse(readFileSync("validation/no_inspection.json", "utf8")).states as Rec[]).map((s) => String(s["fips"])));
const rateNow: Record<string, number> = stock.national_rates.current_acs_2020_2024;

// Unfloored gap at current rates, and householders vs occupied units (B25007 total vs B25003 total).
const BANDS: Record<string, string[]> = { "15_24": ["15_17", "18_19", "20", "21", "22_24"], "25_34": ["25_29", "30_34"], "35_44": ["35_39", "40_44"],
  "45_54": ["45_49", "50_54"], "55_64": ["55_59", "60_61", "62_64"], "65_74": ["65_66", "67_69", "70_74"], "75_84": ["75_79", "80_84"], "85_plus": ["85_plus"] };
const HH: Record<string, string[]> = { "15_24": ["15_24"], "25_34": ["25_34"], "35_44": ["35_44"], "45_54": ["45_54"], "55_64": ["55_59", "60_64"], "65_74": ["65_74"], "75_84": ["75_84"], "85_plus": ["85_plus"] };
const geo = new Map<string, { hh: Record<string, number>; pop: Record<string, number>; hhTotal: number }>();
for (const r of await read("acs5_households_age")) {
  const g = String(r["geoid"]);
  if (!g.startsWith("0500000US") || (r["table"] !== "b25007" && r["table"] !== "b01001")) continue;
  const id = g.slice(9);
  if (held.has(id) || masked.has(id.slice(0, 2))) continue; // the 92 and the no-inspection states: never read
  const e = geo.get(id) ?? { hh: {}, pop: {}, hhTotal: 0 };
  const label = String(r["label"]);
  if (r["table"] === "b25007" && label === "total") e.hhTotal = n(r["estimate"]);
  for (const b of Object.keys(BANDS)) {
    if (r["table"] === "b25007" && HH[b]!.some((x) => label === `owner_${x}` || label === `renter_${x}`)) e.hh[b] = (e.hh[b] ?? 0) + n(r["estimate"]);
    if (r["table"] === "b01001" && BANDS[b]!.some((x) => label === `male_${x}` || label === `female_${x}`)) e.pop[b] = (e.pop[b] ?? 0) + n(r["estimate"]);
  }
  geo.set(id, e);
}
const occupied = new Map<string, number>();
for (const r of await read("acs5_housing")) { const g = String(r["geo_id"]); if (g.startsWith("0500000US") && !held.has(g.slice(9))) occupied.set(g.slice(9), n(r["occupied"])); }

// Development counties with a current-law run (baseline balance), the 92 excluded.
const runs = new Map<string, Rec | null>();
const flowOf = (geoid: string) => {
  const st = geoid.slice(0, 2);
  if (masked.has(st)) return null;
  if (!runs.has(st)) { const f = `${RUNS}/${st}/run_${st}.json`; runs.set(st, existsSync(f) ? JSON.parse(readFileSync(f, "utf8")) : null); }
  return (runs.get(st)?.["long_range_context"]?.counties as Rec[] | undefined)?.find((c) => String(c.geoid) === geoid)?.baseline?.balance_2027_2031 ?? null;
};
const dev = (stock.counties as Rec[]).filter((c) => !held.has(c.geoid)).map((c) => {
  const e = geo.get(c.geoid);
  const raw = e ? Object.keys(BANDS).reduce((a, b) => a + (e.pop[b] ?? 0) * rateNow[b]! - (e.hh[b] ?? 0), 0) : null;
  const fl = flowOf(c.geoid);
  return { ...c, raw_low: raw, hh_total: e?.hhTotal ?? null, occupied: occupied.get(c.geoid) ?? null, flow: fl };
}).filter((c) => c.flow && typeof c.flow.p90 === "number");

// The rule's own ranking: decile cuts by nearest rank over every eligible county's published rental vacancy rate (the
// 92 included only through their rate, already on record); deciles are then read for development counties only.
const isEligible = (c: Rec) => c.rental_vacancy_rate !== null && c.renter_units >= floor && c.geoid.slice(0, 2) !== "06" && !masked.has(c.geoid.slice(0, 2));
const allRates = (stock.counties as Rec[]).filter(isEligible).map((c) => c.rental_vacancy_rate as number).sort((a, b) => a - b);
const cuts = [...Array(10).keys()].map((k) => allRates[Math.max(0, Math.ceil(((k + 1) / 10) * allRates.length) - 1)]!);
const eligible = dev.filter(isEligible);
const sorted = [...eligible].sort((a, b) => a.rental_vacancy_rate - b.rental_vacancy_rate);
sorted.forEach((c) => (c.decile = cuts.findIndex((x) => c.rental_vacancy_rate <= x) + 1));
const proxy = sorted.filter((c) => c.decile === 2 || c.decile === 3);

const share = (xs: Rec[], f: (c: Rec) => boolean) => (xs.length ? +(xs.filter(f).length / xs.length).toFixed(3) : null);
const med = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)]! : null; };
const summary = (xs: Rec[]) => ({
  counties: xs.length,
  shortage_share_option_d: share(xs, (c) => c.flow.p90 - Math.min(c.d_low, c.d_high) < 0),
  shortage_share_flow_only: share(xs, (c) => c.flow.p90 < 0),
  // (a) zero floor
  raw_lower_gap_below_zero: share(xs, (c) => c.raw_low !== null && c.raw_low < 0),
  shortage_share_if_unfloored: share(xs, (c) => c.raw_low !== null && c.flow.p90 - c.raw_low < 0),
  // (c) 2000 benchmark: the test reads only the smaller gap
  upper_gap_below_lower: share(xs, (c) => c.d_high < c.d_low),
  shortage_share_if_upper_gap_used: share(xs, (c) => c.flow.p90 - Math.max(c.d_low, c.d_high) < 0),
  // (e) how far the range sits from zero: median flow P90 and median lower gap, per 1,000 homes
  median_flow_p90_per_1000_homes: med(xs.map((c) => (1000 * c.flow.p90) / c.housing_units)),
  median_lower_gap_per_1000_homes: med(xs.map((c) => (1000 * c.d_low) / c.housing_units)),
  median_flow_range_width_per_1000_homes: med(xs.map((c) => (1000 * (c.flow.p90 - c.flow.p10)) / c.housing_units)),
  // (b) county household data: B25007 householders against occupied units (should be equal), absolute gap in %
  median_householder_vs_occupied_gap_pct: med(xs.filter((c) => c.hh_total && c.occupied).map((c) => Math.abs(100 * (c.hh_total - c.occupied) / c.occupied))),
});
const byDecile = Object.fromEntries([...Array(10).keys()].map((k) => [String(k + 1), summary(sorted.filter((c) => c.decile === k + 1))]));
const bySize = { "5,000-19,999 renter units": summary(eligible.filter((c) => c.renter_units < 20000)), "20,000 or more renter units": summary(eligible.filter((c) => c.renter_units >= 20000)) };

const out = {
  kind: "glassbox.lens_diagnosis", scope: "validation/lenses/market_d_diagnosis_dev.json", held_out: held.size, run_at: new Date().toISOString(),
  development_counties_with_runs: dev.length, eligible_development_counties: eligible.length, decile_cuts: cuts,
  proxy_deciles_2_3: summary(proxy), by_rental_vacancy_decile: byDecile, eligible_by_size: bySize, all_development: summary(dev),
  record_held_out: { shortage_option_d: "26 of 92", shortage_flow_only: "10 of 92" },
};
writeFileSync("validation/lenses/market_d_diagnosis.json", JSON.stringify(out, null, 1) + "\n");
console.log(JSON.stringify({ proxy: out.proxy_deciles_2_3, deciles: Object.fromEntries(Object.entries(byDecile).map(([k, v]) => [k, [v.counties, v.shortage_share_option_d, v.shortage_share_flow_only, v.raw_lower_gap_below_zero, v.median_flow_p90_per_1000_homes, v.median_lower_gap_per_1000_homes]])), size: bySize }, null, 1));
