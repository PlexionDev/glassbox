/**
 * Market stock measures (D-246): validation/lenses/market_stock.json, the published input of the Market lens's
 * five-year balance (option D, the headship-gap range, with A, the vacancy gap, beside it).
 *
 * What:   For every county in the 50 states and DC (no-inspection states left out, D-157):
 *           A  vacancy gap: max(0, healthy vacancy × housing units − (vacant for rent + vacant for sale)), healthy
 *              vacancy = the model's demand_healthy_vacancy (assumptions/scenarios.yaml);
 *           D  headship gap: Σ over householder age bands of population × national householders per person − the
 *              county's householders, floored at zero, at two reference rates: d_low with current national rates
 *              (ACS 2020-2024; the nation is the 50 states and DC) and d_high with Census 2000 national rates;
 *         plus the renter units and rental vacancy rate the registered sanity rule (validation/lenses/
 *         market_sanity_rule.json) selects on. Age bands are Census 2000 H16's eight (55-64 one band).
 * Inputs: data/processed/acs5_housing.parquet, acs5_households_age.parquet (ACS 2020-2024 5-year, B25003, B25004,
 *         B25007, B01001) and census_2000_national_age.parquet (Census 2000 SF1 P12, H16); US Census Bureau, public
 *         domain. No download here.
 * Usage:  node tools/market-stock.ts [--data data/processed] [--data2000 <dir with census_2000_national_age.parquet>]
 *           [--out validation/lenses/market_stock.json]   (make lenses-market-stock)
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";

type Rec = Record<string, any>;
const { values } = parseArgs({ options: { data: { type: "string" }, data2000: { type: "string" }, out: { type: "string" } } });
const DATA = values.data ?? "data/processed";
const read = async (dir: string, f: string) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${f}.parquet`) })) as Rec[];
const n = (x: unknown) => (typeof x === "bigint" ? Number(x) : (x as number));

const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as Rec;
const healthy = n((scen["parameters"] as Rec[]).find((p) => p["id"] === "demand_healthy_vacancy")!["value"]);
const masked = new Set((JSON.parse(readFileSync("validation/no_inspection.json", "utf8")).states as Rec[]).map((s) => String(s["fips"])));

const BANDS: Record<string, string[]> = { "15_24": ["15_17", "18_19", "20", "21", "22_24"], "25_34": ["25_29", "30_34"], "35_44": ["35_39", "40_44"],
  "45_54": ["45_49", "50_54"], "55_64": ["55_59", "60_61", "62_64"], "65_74": ["65_66", "67_69", "70_74"], "75_84": ["75_79", "80_84"], "85_plus": ["85_plus"] };
const HH_BANDS: Record<string, string[]> = { "15_24": ["15_24"], "25_34": ["25_34"], "35_44": ["35_44"], "45_54": ["45_54"], "55_64": ["55_59", "60_64"],
  "65_74": ["65_74"], "75_84": ["75_84"], "85_plus": ["85_plus"] };

const byGeo = new Map<string, { hh: Record<string, number>; pop: Record<string, number> }>();
for (const r of await read(DATA, "acs5_households_age")) {
  if (r["table"] !== "b25007" && r["table"] !== "b01001") continue;
  const g = String(r["geoid"]);
  if (!g.startsWith("0400000US") && !g.startsWith("0500000US")) continue;
  const e = byGeo.get(g) ?? { hh: {}, pop: {} };
  const label = String(r["label"]);
  for (const band of Object.keys(BANDS)) {
    if (r["table"] === "b25007" && HH_BANDS[band]!.some((b) => label === `owner_${b}` || label === `renter_${b}`)) e.hh[band] = (e.hh[band] ?? 0) + n(r["estimate"]);
    if (r["table"] === "b01001" && BANDS[band]!.some((p) => label === `male_${p}` || label === `female_${p}`)) e.pop[band] = (e.pop[band] ?? 0) + n(r["estimate"]);
  }
  byGeo.set(g, e);
}
const STATES = new Set([...byGeo.keys()].filter((g) => g.startsWith("0400000US") && g !== "0400000US72").map((g) => g.slice(9)));
const nation = { hh: {} as Record<string, number>, pop: {} as Record<string, number> };
for (const [g, e] of byGeo) if (g.startsWith("0400000US") && STATES.has(g.slice(9))) for (const b of Object.keys(BANDS)) { nation.hh[b] = (nation.hh[b] ?? 0) + (e.hh[b] ?? 0); nation.pop[b] = (nation.pop[b] ?? 0) + (e.pop[b] ?? 0); }
const rateNow = Object.fromEntries(Object.keys(BANDS).map((b) => [b, nation.hh[b]! / nation.pop[b]!]));
const r2000rows = await read(values.data2000 ?? DATA, "census_2000_national_age");
const rate2000 = Object.fromEntries(r2000rows.map((r) => [String(r["age_band"]), n(r["householders"]) / n(r["population"])]));
for (const b of Object.keys(BANDS)) if (!(rate2000[b]! > 0 && rateNow[b]! > 0)) throw new Error(`no national rate for band ${b}`);
const gap = (e: { hh: Record<string, number>; pop: Record<string, number> }, rate: Record<string, number>) =>
  Math.max(0, Object.keys(BANDS).reduce((a, b) => a + (e.pop[b] ?? 0) * rate[b]! - (e.hh[b] ?? 0), 0));

const counties: Rec[] = [];
for (const r of await read(DATA, "acs5_housing")) {
  const g = String(r["geo_id"]);
  if (!g.startsWith("0500000US")) continue;
  const geoid = g.slice(9);
  if (!STATES.has(geoid.slice(0, 2)) || masked.has(geoid.slice(0, 2))) continue;
  const e = byGeo.get(g);
  if (!e) continue;
  const units = n(r["housing_units"]), avail = n(r["vacant_for_rent"]) + n(r["vacant_for_sale"]);
  const renterUnits = n(r["renter_occupied"]) + n(r["vacant_rented_not_occupied"]) + n(r["vacant_for_rent"]);
  counties.push({ geoid, housing_units: units, available_vacant: avail, gap_a: Math.round(Math.max(0, healthy * units - avail)),
    d_low: Math.round(gap(e, rateNow)), d_high: Math.round(gap(e, rate2000)),
    renter_units: renterUnits, rental_vacancy_rate: renterUnits > 0 ? +(n(r["vacant_for_rent"]) / renterUnits).toFixed(4) : null });
}
counties.sort((a, b) => String(a.geoid).localeCompare(String(b.geoid)));
const r6 = (x: number) => +x.toFixed(6);
const doc = {
  kind: "glassbox.market_stock", schema_version: 1, decision: "D-246",
  note: "Stock measures for the Market lens's five-year balance (option D with A beside it). Gaps in homes (households for D), floored at zero. No-inspection states are left out (D-157). Made by node tools/market-stock.ts.",
  healthy_vacancy: healthy,
  national_rates: { bands: Object.keys(BANDS), current_acs_2020_2024: Object.fromEntries(Object.entries(rateNow).map(([k, v]) => [k, r6(v)])), census_2000: Object.fromEntries(Object.entries(rate2000).map(([k, v]) => [k, r6(v)])) },
  sources: ["ACS 2020-2024 5-year (B25003, B25004, B25007, B01001), US Census Bureau, public domain", "Census 2000 Summary File 1 national record (P12, H16), US Census Bureau, public domain"],
  counties,
};
const out = values.out ?? "validation/lenses/market_stock.json";
writeFileSync(out, JSON.stringify(doc, null, 0).replace(/\},\{/g, "},\n{") + "\n");
console.log(`market stock: ${counties.length} counties -> ${out}; national householders per person 25-34: now ${rateNow["25_34"]!.toFixed(3)}, 2000 ${rate2000["25_34"]!.toFixed(3)}`);
