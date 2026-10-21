/**
 * Stock-based market-balance options (D-244, item 3): the numbers in docs/LENSES-MARKET-BALANCE-OPTIONS.md.
 *
 * What:   For California, Los Angeles County and two ordinary counties (Lancaster County, PA; Hillsborough County, NH),
 *         prints the model's 2027–2031 flow balance (current law, P50) and three stock-based alternatives:
 *           A  vacancy gap: homes needed to bring available vacancy (for rent + for sale, ACS 2020–2024) up to the
 *              model's healthy vacancy (assumptions/scenarios.yaml demand_healthy_vacancy, 4%), subtracted from the flow;
 *           B  vacancy lost since 2010: homes needed to restore the 2010 total vacancy rate (decennial 2010 and 2020),
 *              subtracted from the flow;
 *           C  both gaps, the larger one subtracted (a starting shortage measured two ways);
 *           D  headship gap: households the place would have if its householders by age formed households at the
 *              national rate (ACS 2020–2024, B25007 householders by age over B01001 population by age; the nation is
 *              the sum of the states and DC, Puerto Rico left out), subtracted from the flow.
 *         Proposal only: nothing here is read by the model or by any lens; the five-year balance stays not assessed.
 * Inputs: run files (full runs) and data/processed/acs5_housing.parquet, decennial_occupancy_county.parquet,
 *         acs5_households_age.parquet
 *         (US Census Bureau, public domain; already in the repo's data pipeline). No download.
 * Usage:  node tools/market-balance-options.ts --ca <run_06.json> --pa <run_42.json> --nh <run_33.json>
 */

import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";

type Rec = Record<string, any>;
const { values } = parseArgs({ options: { ca: { type: "string" }, pa: { type: "string" }, nh: { type: "string" }, data: { type: "string" } } });
const DATA = values.data ?? "data/processed";
const read = async (f: string) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${f}.parquet`) })) as Rec[];
const n = (x: unknown) => (typeof x === "bigint" ? Number(x) : (x as number));

const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as { parameters?: Rec[] } | Rec[];
const params = (Array.isArray(scen) ? scen : (scen.parameters ?? [])) as Rec[];
const healthy = n(params.find((p) => p["id"] === "demand_healthy_vacancy")?.["value"] ?? params.find((p) => p["id"] === "demand_healthy_vacancy")?.["central"]);
if (!(healthy > 0 && healthy < 0.2)) throw new Error("demand_healthy_vacancy not found in assumptions/scenarios.yaml");

const acs = await read("acs5_housing");
const dec = await read("decennial_occupancy_county");
const acsRow = (geoid: string) => acs.find((r) => r["geo_id"] === (geoid.length === 2 ? `0400000US${geoid}` : `0500000US${geoid}`));
const decSum = (pred: (r: Rec) => boolean, year: number) => dec.filter((r) => n(r["year"]) === year && pred(r)).reduce((a, r) => ({ u: a.u + n(r["housing_units"]), v: a.v + n(r["vacant"]) }), { u: 0, v: 0 });

// D: householders and population by age band (B25007 owner + renter; B01001 male + female).
const BANDS: Record<string, string[]> = { "15_24": ["15_17", "18_19", "20", "21", "22_24"], "25_34": ["25_29", "30_34"], "35_44": ["35_39", "40_44"], "45_54": ["45_49", "50_54"],
  "55_59": ["55_59"], "60_64": ["60_61", "62_64"], "65_74": ["65_66", "67_69", "70_74"], "75_84": ["75_79", "80_84"], "85_plus": ["85_plus"] };
const ages = (await read("acs5_households_age")).filter((r) => r["table"] === "b25007" || r["table"] === "b01001");
const byGeo = new Map<string, { hh: Record<string, number>; pop: Record<string, number> }>();
for (const r of ages) {
  const g = String(r["geoid"]);
  if (!g.startsWith("0400000US") && !g.startsWith("0500000US")) continue;
  const e = byGeo.get(g) ?? { hh: {}, pop: {} };
  const label = String(r["label"]);
  for (const [band, parts] of Object.entries(BANDS)) {
    if (r["table"] === "b25007" && (label === `owner_${band}` || label === `renter_${band}`)) e.hh[band] = (e.hh[band] ?? 0) + n(r["estimate"]);
    if (r["table"] === "b01001" && parts.some((p) => label === `male_${p}` || label === `female_${p}`)) e.pop[band] = (e.pop[band] ?? 0) + n(r["estimate"]);
  }
  byGeo.set(g, e);
}
const nation = { hh: {} as Record<string, number>, pop: {} as Record<string, number> };
for (const [g, e] of byGeo) if (g.startsWith("0400000US") && g !== "0400000US72") for (const b of Object.keys(BANDS)) { nation.hh[b] = (nation.hh[b] ?? 0) + (e.hh[b] ?? 0); nation.pop[b] = (nation.pop[b] ?? 0) + (e.pop[b] ?? 0); }
const headshipGap = (geoid: string) => {
  const e = byGeo.get(geoid.length === 2 ? `0400000US${geoid}` : `0500000US${geoid}`)!;
  return Object.keys(BANDS).reduce((a, b) => a + (e.pop[b] ?? 0) * (nation.hh[b]! / nation.pop[b]!) - (e.hh[b] ?? 0), 0);
};

const runs: Record<string, Rec> = Object.fromEntries((["ca", "pa", "nh"] as const).filter((k) => values[k]).map((k) => [k, JSON.parse(readFileSync(values[k]!, "utf8"))]));
const places = [
  { label: "California (statewide)", run: "ca", geoid: "06" },
  { label: "Los Angeles County, CA", run: "ca", geoid: "06037" },
  { label: "Lancaster County, PA", run: "pa", geoid: "42071" },
  { label: "Hillsborough County, NH", run: "nh", geoid: "33011" },
];

const fmt = (x: number) => Math.round(x).toLocaleString("en-US");
console.log(`healthy vacancy (assumptions/scenarios.yaml demand_healthy_vacancy): ${healthy}`);
console.log("| Place | Run | Flow balance 2027–2031 (P50) | Housing units (ACS) | Available vacancy (ACS) | A: vacancy gap | A: balance | Vacancy 2010 → 2020 (decennial) | B: vacancy lost | B: balance | C: balance | D: headship gap | D: balance |");
console.log("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |");
for (const p of places) {
  const run = runs[p.run];
  if (!run) continue;
  const lr = run["long_range_context"];
  const flow = n((p.geoid.length === 2 ? lr.state.baseline : lr.counties.find((c: Rec) => c.geoid === p.geoid).baseline).balance_2027_2031.p50);
  const a = acsRow(p.geoid)!;
  const units = n(a["housing_units"]), avail = n(a["vacant_for_rent"]) + n(a["vacant_for_sale"]);
  const gapA = Math.max(0, healthy * units - avail);
  const pred = (r: Rec) => (p.geoid.length === 2 ? String(r["state_fips"]) === p.geoid : String(r["geoid"]) === p.geoid);
  const d10 = decSum(pred, 2010), d20 = decSum(pred, 2020);
  const v10 = d10.v / d10.u, v20 = d20.v / d20.u;
  const gapB = Math.max(0, (v10 - v20) * d20.u);
  console.log(`| ${p.label} | ${run["run_id"]} | ${fmt(flow)} | ${fmt(units)} | ${(100 * avail / units).toFixed(1)}% | ${fmt(gapA)} | ${fmt(flow - gapA)} | ${(100 * v10).toFixed(1)}% → ${(100 * v20).toFixed(1)}% | ${fmt(gapB)} | ${fmt(flow - gapB)} | ${fmt(flow - Math.max(gapA, gapB))} | ${fmt(headshipGap(p.geoid))} | ${fmt(flow - Math.max(0, headshipGap(p.geoid)))} |`);
}
