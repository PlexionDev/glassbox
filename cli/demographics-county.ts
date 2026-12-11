/**
 * County demographics for a state run (D-062).
 *
 * What:   For each county: population by age and sex from 2025 to 2040 (cohort-component), households
 *         by householder age, homes released by older owners per year, and the balance of households
 *         formed vs homes released vs new homes permitted; plus pyramid data (5-year bands) for the
 *         state and each county.
 * Inputs: data/processed/{population_county_age_sex, life_tables_state, projection_inputs_national,
 *         acs5_households_age}.parquet; assumptions/demographics.yaml (via the run's draws).
 * Draws:  the projection runs on DEMO_DRAWS draws (it is the costly part); result arrays are reused
 *         cyclically across the main run's draws (draw d uses demographic draw d mod DEMO_DRAWS).
 * County release term (E-128, D-158): each county's release rates in draw d are the drawn rates × exp(s_b z), one
 *         z ~ N(0, 1) per county and draw shared by the bands, from the county's own stream (run seed XOR hash of
 *         "dg_release_county_term|<geoid>"); s_b = dg_release_county_sd_<band> (0 or absent = no term, no stream
 *         drawn, so earlier outputs are unchanged); rates capped at RELEASE_RATE_CAP (pipeline/release_backtest.py).
 */

import { existsSync } from "node:fs";
import { asyncBufferFromFile, parquetMetadataAsync, parquetReadObjects } from "hyparquet";
import { AGES, households as householdsOf, project, releases, residualMigration, type AgeBand, type CohortInputs, type Draws, type Population } from "../model/index.ts";
import { get, makeRng, sample, streamSeed } from "../model/index.ts";

export const DEMO_DRAWS = 500;
export const BASE_YEAR = 2025;
export const END_YEAR = 2040;
export const RELEASE_RATE_CAP = 0.95;
const RELEASE_BANDS = ["65_74", "75_84", "85_plus"] as const;

async function read<T>(dir: string, table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${table}.parquet`), columns })) as unknown as T[];
}

/**
 * Speed (E-028): read only the row groups whose geoid range can hold [lo, hi] (the tables are written sorted by
 * geoid, with min/max statistics); callers filter rows exactly as before, so the result is unchanged. Falls back
 * to a full read when statistics are missing.
 */
async function readGeoidRange<T>(dir: string, table: string, columns: string[], lo: string, hi: string): Promise<T[]> {
  const file = await asyncBufferFromFile(`${dir}/${table}.parquet`);
  const meta = await parquetMetadataAsync(file);
  const gi = meta.schema.slice(1).findIndex((s) => s.name === "geoid");
  const out: T[] = [];
  let start = 0;
  for (const g of meta.row_groups) {
    const n = Number(g.num_rows);
    const s = gi >= 0 ? g.columns[gi]?.meta_data?.statistics : undefined;
    const min = s?.min_value ?? s?.min, max = s?.max_value ?? s?.max;
    if (min === undefined || max === undefined) return read<T>(dir, table, columns);
    if (String(max) >= lo && String(min) <= hi) for (const r of (await parquetReadObjects({ file, columns, rowStart: start, rowEnd: start + n })) as unknown as T[]) out.push(r);
    start += n;
  }
  return out;
}

// Householder age bands of ACS B25007 (owner and renter), matched to single years of age.
const BANDS: Record<string, AgeBand> = {
  "15_24": { from: 15, to: 24 }, "25_34": { from: 25, to: 34 }, "35_44": { from: 35, to: 44 }, "45_54": { from: 45, to: 54 },
  "55_59": { from: 55, to: 59 }, "60_64": { from: 60, to: 64 }, "65_74": { from: 65, to: 74 }, "75_84": { from: 75, to: 84 }, "85_plus": { from: 85, to: 85 },
};

const sum = (p: Population, b: AgeBand) => { let t = 0; for (let a = b.from; a <= Math.min(b.to, AGES - 1); a++) t += p.male[a]! + p.female[a]!; return t; };
const total = (p: Population) => sum(p, { from: 0, to: AGES - 1 });

export interface CountyDemographics {
  geoid: string;
  /** Households per year 2025..2040, per demographic draw: [year][draw] */
  households: Float64Array[];
  /** Homes released by older owners reaching the market, per year, per demographic draw. */
  releases: Float64Array[];
  population: Float64Array[];
  /** Owner households by release band per year, per demographic draw: [band][year][draw] (E-094 long-range block). */
  owners: Record<"65_74" | "75_84" | "85_plus", Float64Array[]>;
  /** The release rates and share reaching the market used in each demographic draw (E-094 release-speed stress test). */
  releaseRates: Record<"65_74" | "75_84" | "85_plus", Float64Array>;
  shareToMarket: Float64Array;
  /** Central-path population by 5-year age band and sex for pyramid years. */
  pyramid: Record<number, { band: string; male: number; female: number }[]>;
}

/** County release term scales per band and draw (E-128); zeros when the parameters are absent. */
export function releaseCountySd(p: Draws): Record<(typeof RELEASE_BANDS)[number], Float64Array | undefined> {
  return Object.fromEntries(RELEASE_BANDS.map((b) => [b, p.has(`dg_release_county_sd_${b}`) ? get(p, `dg_release_county_sd_${b}`) : undefined])) as Record<(typeof RELEASE_BANDS)[number], Float64Array | undefined>;
}

/** One county's release rates in each demographic draw: drawn rates × exp(s_b z) (E-128), capped; the drawn rates when s is 0. */
export function countyReleaseRates(rel: Record<(typeof RELEASE_BANDS)[number], Float64Array>, sd: ReturnType<typeof releaseCountySd>, seed: number, geoid: string, draws: number): Record<(typeof RELEASE_BANDS)[number], Float64Array> {
  const on = RELEASE_BANDS.some((b) => sd[b]?.some((x) => x !== 0));
  const rng = on ? makeRng(streamSeed(seed, `dg_release_county_term|${geoid}`)) : undefined;
  const out = Object.fromEntries(RELEASE_BANDS.map((b) => [b, new Float64Array(draws)])) as Record<(typeof RELEASE_BANDS)[number], Float64Array>;
  for (let d = 0; d < draws; d++) {
    const z = rng ? sample({ type: "normal", mean: 0, sd: 1 }, 0, rng) : 0;
    for (const b of RELEASE_BANDS) {
      const s = sd[b]?.[d] ?? 0;
      out[b][d] = s === 0 ? rel[b][d]! : Math.min(RELEASE_RATE_CAP, rel[b][d]! * Math.exp(s * z));
    }
  }
  return out;
}

export async function countyDemographics(dir: string, stateFips: string, geoids: string[], p: Draws, seed = 0): Promise<{ counties: CountyDemographics[]; missing: string[] }> {
  const missing: string[] = [];
  const pop = (await readGeoidRange<{ geoid: string; year: number; age: number; sex: string; population: unknown }>(dir, "population_county_age_sex", ["geoid", "year", "age", "sex", "population"], stateFips, `${stateFips}~`))
    .filter((r) => r.geoid.startsWith(stateFips) && (Number(r.year) === 2020 || Number(r.year) === BASE_YEAR));
  const life = (await read<{ state_fips: string; sex: string; age: number; qx: number }>(dir, "life_tables_state", ["state_fips", "sex", "age", "qx"]))
    .filter((r) => r.state_fips === stateFips || r.state_fips === "00");
  const proj = (await read<{ series: string; scenario: string; year: number; age: number; sex: string; value: number }>(dir, "projection_inputs_national", ["series", "scenario", "year", "age", "sex", "value"]))
    .filter((r) => r.series === "fertility_rate" && Number(r.year) === BASE_YEAR);
  const hh = (await readGeoidRange<{ geoid: string; sumlev: string; label: string; estimate: number | null }>(dir, "acs5_households_age", ["geoid", "sumlev", "label", "estimate"], `0500000US${stateFips}`, `0500000US${stateFips}~`))
    .filter((r) => r.sumlev === "050" && r.geoid.slice(-5).startsWith(stateFips));

  const qx = (sex: "M" | "F") => {
    const rows = life.filter((r) => r.sex === sex && r.state_fips === stateFips);
    const use = rows.length ? rows : life.filter((r) => r.sex === sex && r.state_fips === "00");
    const out = new Float64Array(AGES);
    for (let a = 0; a < AGES; a++) {
      if (a < AGES - 1) out[a] = use.find((r) => Number(r.age) === a)?.qx ?? 0;
      else { // 85+: average of single-year death rates 85–100 weighted roughly by survivors
        const tail = use.filter((r) => Number(r.age) >= 85).sort((x, y) => Number(x.age) - Number(y.age));
        out[a] = tail.length ? tail.slice(0, 8).reduce((s, r) => s + r.qx, 0) / Math.min(8, tail.length) : 0.15;
      }
    }
    return out;
  };
  const qxM = qx("M"), qxF = qx("F");
  const fert = new Float64Array(AGES);
  for (const r of proj) if (Number(r.age) < AGES) fert[Number(r.age)] = r.value;

  const vec = (g: string, y: number, sex: string) => {
    const v = new Float64Array(AGES);
    for (const r of pop) if (r.geoid === g && Number(r.year) === y && r.sex === sex) v[Number(r.age)] = Number(r.population ?? 0);
    return v;
  };
  const mig = get(p, "dg_migration_factor"), fer = get(p, "dg_fertility_factor"), mort = get(p, "dg_mortality_improvement");
  const rel = { "65_74": get(p, "dg_release_rate_65_74"), "75_84": get(p, "dg_release_rate_75_84"), "85_plus": get(p, "dg_release_rate_85_plus") };
  const toMarket = get(p, "dg_share_released_to_market");
  const countySd = releaseCountySd(p);
  const years = END_YEAR - BASE_YEAR;

  const counties: CountyDemographics[] = [];
  for (const g of geoids) {
    const base: Population = { male: vec(g, BASE_YEAR, "M"), female: vec(g, BASE_YEAR, "F") };
    const start: Population = { male: vec(g, 2020, "M"), female: vec(g, 2020, "F") };
    if (total(base) === 0) { missing.push(g); continue; }
    // Headship by householder age band (owner + renter) and owner headship for the release bands.
    const lab = (l: string) => hh.find((r) => r.geoid.endsWith(g) && r.label === l)?.estimate ?? 0;
    const headship = Object.entries(BANDS).map(([k, band]) => ({ band, rate: sum(base, band) > 0 ? (lab(`owner_${k}`) + lab(`renter_${k}`)) / sum(base, band) : 0 }));
    const ownerHead = Object.fromEntries(["65_74", "75_84", "85_plus"].map((k) => [k, sum(base, BANDS[k]!) > 0 ? lab(`owner_${k}`) / sum(base, BANDS[k]!) : 0]));
    // County fertility: children 0–4 per woman 15–49 relative to what the national schedule implies.
    const kids = sum(base, { from: 0, to: 4 });
    let expected = 0; for (let a = 15; a <= 49; a++) expected += base.female[a]! * fert[a]! * 5;
    const inputs: CohortInputs = {
      base, qxMale: qxM, qxFemale: qxF, fertility: fert, fertilityScale: expected > 0 ? Math.min(2, Math.max(0.4, kids / expected)) : 1,
      migrationMale: residualMigration(start.male, base.male, qxM, BASE_YEAR - 2020),
      migrationFemale: residualMigration(start.female, base.female, qxF, BASE_YEAR - 2020),
    };
    const out: CountyDemographics = {
      geoid: g, households: Array.from({ length: years + 1 }, () => new Float64Array(DEMO_DRAWS)),
      releases: Array.from({ length: years + 1 }, () => new Float64Array(DEMO_DRAWS)),
      population: Array.from({ length: years + 1 }, () => new Float64Array(DEMO_DRAWS)), pyramid: {},
      owners: { "65_74": [], "75_84": [], "85_plus": [] }, shareToMarket: new Float64Array(DEMO_DRAWS),
      releaseRates: { "65_74": new Float64Array(DEMO_DRAWS), "75_84": new Float64Array(DEMO_DRAWS), "85_plus": new Float64Array(DEMO_DRAWS) },
    };
    for (const b of ["65_74", "75_84", "85_plus"] as const) out.owners[b] = Array.from({ length: years + 1 }, () => new Float64Array(DEMO_DRAWS));
    const cRates = countyReleaseRates(rel, countySd, seed, g, DEMO_DRAWS);
    for (let d = 0; d < DEMO_DRAWS; d++) {
      const path = project(inputs, { migrationFactor: mig[d]!, fertilityFactor: fer[d]!, mortalityImprovement: mort[d]! }, years);
      const rates = { "65_74": cRates["65_74"][d]!, "75_84": cRates["75_84"][d]!, "85_plus": cRates["85_plus"][d]! };
      path.forEach((pp, y) => {
        out.population[y]![d] = total(pp);
        out.households[y]![d] = householdsOf(pp, headship);
        out.releases[y]![d] = releases(pp, ownerHead, rates, toMarket[d]!);
        for (const b of ["65_74", "75_84", "85_plus"] as const) out.owners[b][y]![d] = sum(pp, BANDS[b]!) * ownerHead[b]!;
      });
      for (const b of ["65_74", "75_84", "85_plus"] as const) out.releaseRates[b][d] = rates[b];
      out.shareToMarket[d] = toMarket[d]!;
    }
    // Central path for pyramids (all factors at their central values).
    const median = (a: Float64Array) => Float64Array.from(a).sort()[Math.floor(a.length / 2)]!;
    const central = project(inputs, { migrationFactor: median(mig), fertilityFactor: median(fer), mortalityImprovement: median(mort) }, years);
    for (const y of [2025, 2030, 2035, 2040]) {
      const pp = central[y - BASE_YEAR]!;
      out.pyramid[y] = Array.from({ length: 18 }, (_, i) => {
        const b = { from: i * 5, to: i === 17 ? 85 : i * 5 + 4 };
        let m = 0, f = 0; for (let a = b.from; a <= Math.min(b.to, AGES - 1); a++) { m += pp.male[a]!; f += pp.female[a]!; }
        return { band: i === 17 ? "85+" : `${b.from}–${b.to}`, male: Math.round(m), female: Math.round(f) };
      });
    }
    counties.push(out);
  }
  return { counties, missing };
}


export interface Mismatch {
  geoid: string;
  /** Owner households by householder age band: total, with ≥ 2 more bedrooms than people ("room to spare"), with more people than bedrooms + 1 ("crowded"). */
  owners: Record<string, { households: number; room_to_spare: number; crowded: number }>;
  renters: Record<string, { households: number; room_to_spare: number; crowded: number }>;
  /** Owner households 65+ with room to spare, and young renter households (under 35) that are crowded. */
  older_owners_room_to_spare: number;
  young_renters_crowded: number;
}

/**
 * Bedroom mismatch (D-062): from the ACS PUMS crosstab of bedrooms × household size × householder age
 * (allocated to counties). "Room to spare" = bedrooms − people ≥ 2; "crowded" = people > bedrooms + 1
 * (studios count as one bedroom). 5+ bedrooms and 5+ people are top-coded, so both are lower bounds.
 */
export async function bedroomMismatch(dir: string, stateFips: string): Promise<Mismatch[]> {
  const rows = (await read<{ geoid: string; tenure: string; age_band: string; bedrooms: number; persons: number; households: number }>(
    dir, "pums_bedrooms_household_size", ["geoid", "tenure", "age_band", "bedrooms", "persons", "households"])).filter((r) => r.geoid.startsWith(stateFips));
  const out = new Map<string, Mismatch>();
  for (const r of rows) {
    const m = out.get(r.geoid) ?? out.set(r.geoid, { geoid: r.geoid, owners: {}, renters: {}, older_owners_room_to_spare: 0, young_renters_crowded: 0 }).get(r.geoid)!;
    const side = r.tenure === "owner_occupied" ? m.owners : m.renters;
    const cell = side[r.age_band] ?? (side[r.age_band] = { households: 0, room_to_spare: 0, crowded: 0 });
    const beds = Math.max(1, Number(r.bedrooms)), people = Number(r.persons), hh = Number(r.households);
    cell.households += hh;
    if (beds - people >= 2) cell.room_to_spare += hh;
    if (people > beds + 1) cell.crowded += hh;
    if (r.tenure === "owner_occupied" && ["65_74", "75_84", "85_plus"].includes(r.age_band) && beds - people >= 2) m.older_owners_room_to_spare += hh;
    if (r.tenure === "renter_occupied" && r.age_band === "under_35" && people > beds + 1) m.young_renters_crowded += hh;
  }
  const round = (o: Record<string, { households: number; room_to_spare: number; crowded: number }>) => {
    for (const k of Object.keys(o)) for (const f of ["households", "room_to_spare", "crowded"] as const) o[k]![f] = Math.round(o[k]![f]);
  };
  return [...out.values()].map((m) => (round(m.owners), round(m.renters), { ...m, older_owners_room_to_spare: Math.round(m.older_owners_room_to_spare), young_renters_crowded: Math.round(m.young_renters_crowded) }));
}


const PYRAMID_BANDS: { band: string; labels: string[] }[] = [
  ["0–4", ["under_5"]], ["5–9", ["5_9"]], ["10–14", ["10_14"]], ["15–19", ["15_17", "18_19"]], ["20–24", ["20", "21", "22_24"]],
  ["25–29", ["25_29"]], ["30–34", ["30_34"]], ["35–39", ["35_39"]], ["40–44", ["40_44"]], ["45–49", ["45_49"]], ["50–54", ["50_54"]],
  ["55–59", ["55_59"]], ["60–64", ["60_61", "62_64"]], ["65–69", ["65_66", "67_69"]], ["70–74", ["70_74"]], ["75–79", ["75_79"]],
  ["80–84", ["80_84"]], ["85+", ["85_plus"]],
].map(([band, labels]) => ({ band: band as string, labels: labels as string[] }));

/**
 * District pyramids (D-062): each state legislative district's ACS 2020–2024 population by age band and sex
 * (B01001, summed over the district's county parts), carried forward by its counties' projected change in
 * that band (central path, 2025 → year). Upper chamber = ACS summary level 610/612, lower = 620/622.
 */
export async function districtPyramids(dir: string, stateFips: string, counties: CountyDemographics[]): Promise<Record<string, { district: string; pyramid: Record<number, { band: string; male: number; female: number }[]> }[]>> {
  const rows = (await readGeoidRange<{ geoid: string; sumlev: string; table: string; label: string; estimate: number | null }>(dir, "acs5_households_age", ["geoid", "sumlev", "table", "label", "estimate"], "612", "622~"))
    .filter((r) => r.table === "b01001" && (r.sumlev === "612" || r.sumlev === "622") && r.geoid.slice(9, 11) === stateFips);
  const byCounty = new Map(counties.map((c) => [c.geoid, c.pyramid]));
  const out: Record<string, { district: string; pyramid: Record<number, { band: string; male: number; female: number }[]> }[]> = {};
  for (const [chamber, sumlev] of [["upper", "612"], ["lower", "622"]] as const) {
    const parts = Map.groupBy(rows.filter((r) => r.sumlev === sumlev), (r) => r.geoid);
    const districts = new Map<string, Record<number, { band: string; male: number; female: number }[]>>();
    for (const [geoid, lines] of parts) {
      const district = geoid.slice(11, 14), county = stateFips + geoid.slice(14, 17);
      if (district === "ZZZ") continue; // Census code for area not in any district (water, unassigned)
      const val = (sex: string, labels: string[]) => labels.reduce((s, l) => s + (lines.find((r) => r.label === `${sex}_${l}`)?.estimate ?? 0), 0);
      const cp = byCounty.get(county);
      const acc = districts.get(district) ?? districts.set(district, Object.fromEntries([2025, 2030, 2035, 2040].map((y) => [y, PYRAMID_BANDS.map((b) => ({ band: b.band, male: 0, female: 0 }))]))).get(district)!;
      for (const y of [2025, 2030, 2035, 2040]) {
        PYRAMID_BANDS.forEach((b, j) => {
          const base = cp?.[2025]?.[j], now = cp?.[y]?.[j];
          const fm = base && base.male > 0 && now ? now.male / base.male : 1, ff = base && base.female > 0 && now ? now.female / base.female : 1;
          acc[y]![j]!.male += val("male", b.labels) * fm;
          acc[y]![j]!.female += val("female", b.labels) * ff;
        });
      }
    }
    out[chamber] = [...districts.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([district, pyr]) => ({
      district, pyramid: Object.fromEntries(Object.entries(pyr).map(([y, bands]) => [y, bands.map((x) => ({ band: x.band, male: Math.round(x.male), female: Math.round(x.female) }))])),
    }));
  }
  return out;
}

/**
 * District shares of each county (E-094 long-range block): each state legislative district's 2020 Census population in
 * each county, from the 2020 block assignment the district runs already use (districts/sld_block_assignment.parquet;
 * D-081, D-229, D-381), divided by the county's 2020 population, so a county's shares add to 1 and districts add to the
 * state. D-461 (lead decision): these were the ACS county parts at summary levels 612 and 622, which follow the district
 * lines of the ACS geography; where a state redrew its lines afterwards they described the old plan (gaps against the
 * block counts up to 100 points in Mississippi). Blocks in no district ("ZZZ", or none for a chamber a state does not
 * have) are left out. Where the data has no block assignment (the committed fixture data), the ACS county parts are
 * used as before (acsCountyShares), and the run says so (district_increments.share_source).
 */
export async function districtCountyShares(dir: string, stateFips: string): Promise<Record<"upper" | "lower", { district: string; parts: { county: string; share: number; pop: number }[] }[]>> {
  const out = { upper: [], lower: [] } as Record<"upper" | "lower", { district: string; parts: { county: string; share: number; pop: number }[] }[]>;
  const path = `${dir}/districts/sld_block_assignment.parquet`;
  if (!existsSync(path)) return acsCountyShares(dir, stateFips);
  const file = await asyncBufferFromFile(path);
  const meta = await parquetMetadataAsync(file);
  const bi = meta.schema.slice(1).findIndex((s) => s.name === "block");
  type Row = { block: string; county: string; pop: number | bigint; sldu_district: string | null; sldl_district: string | null };
  const rows: Row[] = [];
  let start = 0;
  for (const g of meta.row_groups) {
    const n = Number(g.num_rows);
    const st = bi >= 0 ? g.columns[bi]?.meta_data?.statistics : undefined;
    const min = st?.min_value ?? st?.min, max = st?.max_value ?? st?.max;
    const hit = min === undefined || max === undefined || (String(max) >= stateFips && String(min) <= `${stateFips}~`);
    if (hit) for (const r of (await parquetReadObjects({ file, columns: ["block", "county", "pop", "sldu_district", "sldl_district"], rowStart: start, rowEnd: start + n })) as unknown as Row[]) if (r.block.startsWith(stateFips)) rows.push(r);
    start += n;
  }
  for (const [chamber, col] of [["upper", "sldu_district"], ["lower", "sldl_district"]] as const) {
    // the county's people in some district of this chamber (the denominator), so its shares add to 1
    const acc = new Map<string, Map<string, number>>(), countyPop = new Map<string, number>();
    for (const r of rows) {
      const d = r[col];
      if (!d || d === "ZZZ") continue;
      const m = acc.get(d) ?? acc.set(d, new Map()).get(d)!;
      m.set(r.county, (m.get(r.county) ?? 0) + Number(r.pop));
      countyPop.set(r.county, (countyPop.get(r.county) ?? 0) + Number(r.pop));
    }
    out[chamber] = [...acc.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([district, m]) => ({
      district, parts: [...m.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([county, pop]) => ({ county, share: countyPop.get(county)! > 0 ? pop / countyPop.get(county)! : 0, pop })),
    }));
  }
  return out;
}

/** The ACS county parts (summary levels 612 upper / 622 lower), the shares before D-461; used only where the data has no
 *  block assignment (the committed fixture data). */
async function acsCountyShares(dir: string, stateFips: string): Promise<Record<"upper" | "lower", { district: string; parts: { county: string; share: number; pop: number }[] }[]>> {
  const rows = (await readGeoidRange<{ geoid: string; sumlev: string; table: string; label: string; estimate: number | null }>(dir, "acs5_households_age", ["geoid", "sumlev", "table", "label", "estimate"], "612", "622~"))
    .filter((r) => r.table === "b01001" && r.label === "total" && (r.sumlev === "612" || r.sumlev === "622") && r.geoid.slice(9, 11) === stateFips);
  const out = { upper: [], lower: [] } as Record<"upper" | "lower", { district: string; parts: { county: string; share: number; pop: number }[] }[]>;
  for (const [chamber, sumlev] of [["upper", "612"], ["lower", "622"]] as const) {
    const parts = rows.filter((r) => r.sumlev === sumlev && r.geoid.slice(11, 14) !== "ZZZ")
      .map((r) => ({ district: r.geoid.slice(11, 14), county: stateFips + r.geoid.slice(14, 17), pop: Number(r.estimate ?? 0) }));
    const countyPop = new Map<string, number>();
    for (const p of parts) countyPop.set(p.county, (countyPop.get(p.county) ?? 0) + p.pop);
    const byDistrict = Map.groupBy(parts, (p) => p.district);
    out[chamber] = [...byDistrict.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([district, ps]) => ({
      district, parts: ps.map((p) => ({ county: p.county, share: countyPop.get(p.county)! > 0 ? p.pop / countyPop.get(p.county)! : 0, pop: p.pop })),
    }));
  }
  return out;
}
